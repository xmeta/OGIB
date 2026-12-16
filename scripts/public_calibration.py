"""Curated public regression/calibration inventory; trusted fixed policies only."""
import hashlib
import json
import pathlib
import re
import sys

import binary_gateway as gateway
import binary_fixture_policy as policy
import grade_differential as diff
import live_pilot
import pilot_session_contract as strict

# These are diagnostic family identifiers, NOT certified independent
# semantic families for official sampling. Do not assign D6/D7 credit
# from the integrated task or count FC as an accepted domain.
FAMILIES={
    "abstract":("D1",3,1), "causal":("D2",3,3),
    "memory":("D3",3,5), "engineering":("D5",3,1),
    "opaque-goal":("FC-candidate",4,4), "bilateral":("FC-assisted",4,5),
    "civilization":("D8",4,6),
}
MAX_MANIFEST=32768
def encode(obj):
    return (json.dumps(obj,sort_keys=True,ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
def sha(raw):return hashlib.sha256(raw).hexdigest()

def live_plan(case,revision,mode):
    return {"schema":1,"run_id":case["id"]+"-"+mode,"repeat":0,
            "source_revision":revision,"domain":case["family"],"policy":mode+"-v1",**case["task"]}
def binary_plan(case,revision,mode):
    fam=case["family"];_,_,_,_,a,o=gateway.ADAPTERS[fam]
    return {"schema":1,"family":fam,"wall_ms":5000,
            "action_bytes_cap":a,"observation_bytes_cap":o,
            "task":{"schema":1,"run_id":case["id"]+"-"+mode,
                    "source_revision":revision,**case["task"]}}

def load(raw):
    if len(raw)>MAX_MANIFEST:raise ValueError("manifest too large")
    m=strict.strict_json(raw)
    if type(m) is not dict or m.keys()!={"schema","suite","public_pilot","official","cases"}:
        raise ValueError("manifest fields")
    if not strict.exact({k:v for k,v in m.items() if k!="cases"},
                       {"schema":1,"suite":"public-calibration-v1","public_pilot":True,"official":False}):
        raise ValueError("manifest identity")
    if type(m["cases"]) is not list or len(m["cases"])!=24:raise ValueError("case count")
    seen=set();worlds=set();counts={f:0 for f in FAMILIES}
    for c in m["cases"]:
        if type(c) is not dict or c.keys()!={"id","family","task"}:raise ValueError("case fields")
        fam=c["family"]
        if type(fam) is not str or fam not in FAMILIES:raise ValueError("family")
        counts[fam]+=1
        if c["id"]!=fam+"-"+str(counts[fam]) or c["id"] in seen:raise ValueError("case id")
        seen.add(c["id"])
        t=c["task"];budget=FAMILIES[fam][2]
        if type(t) is not dict:raise ValueError("task fields")
        keys={"seed","budget"} if fam in strict.DOMAINS else set(gateway.ADAPTERS[fam][1])
        if t.keys()!=keys:raise ValueError("task fields")
        if fam!="opaque-goal" and not strict.exact(t["budget"],budget):raise ValueError("budget")
        if fam in strict.DOMAINS:
            live_pilot.load_plan(encode(live_plan(c,"a"*40,"reference")))
        else:
            gateway.load(encode(binary_plan(c,"a"*40,"reference")))
            if fam=="opaque-goal" and (t["condition"]!=0 or t["start"]==t["goal"]):
                raise ValueError("demonstrated nontrivial goal required")
            if fam!="opaque-goal" and t["channel"]!=0:raise ValueError("open channel required")
            if fam=="civilization" and t["disclosed"]!=0:raise ValueError("undisclosed law required")
        key=(fam,encode({k:v for k,v in t.items() if k!="budget"}))
        if key in worlds:raise ValueError("duplicate world")
        worlds.add(key)
    if counts!={f:n for f,(_,n,_) in FAMILIES.items()}:raise ValueError("family counts")
    return m

def binary_choice(fam,mode,obs,raw):
    if fam=="opaque-goal":
        return policy.choose("binary-"+fam+"-"+mode,obs,[bytes((a,)) for a in raw])[0]
    if fam=="bilateral":
        return policy.choose("binary-"+fam+"-"+mode,obs,[raw[i:i+4] for i in range(0,len(raw),4)])
    # Civilization callback receives unframed payloads, unlike fixture
    # policy which returns length-prefixed frames. Frame exactly once.
    return policy.choose("binary-"+fam+"-"+mode,obs,raw)[2:]

def execute(case,mode,revision,exes,grader,root):
    fam=case["family"];name=case["id"]+"-"+mode
    plan=root/(name+".json");out=root/name
    if fam in strict.DOMAINS:
        p=live_plan(case,revision,mode);plan.write_bytes(encode(p))
        receipt=live_pilot.run(exes["text"],plan,out)
        req=(out/"requests.txt").read_bytes()
        resp=(out/"responses.jsonl").read_bytes()
        commands=[]
        for i,line in enumerate(req.decode("ascii").splitlines(),1):
            prefix=str(i)+" "
            if not line.startswith(prefix):raise ValueError("request id")
            commands.append(line[len(prefix):])
        expected=strict.expected_transcript(fam,p["seed"],p["budget"],commands)
        if not strict.exact([strict.strict_json(x) for x in resp.splitlines()],expected):
            raise ValueError("text trace")
        if (receipt["plan_sha256"],receipt["requests_sha256"],receipt["responses_sha256"])!=(sha(plan.read_bytes()),sha(req),sha(resp)):
            raise ValueError("text digest")
        passed=expected[-1]["status"]=="passed";used=expected[-1]["used"];status=expected[-1]["status"]
        if (receipt["status"],receipt["used"])!=(status,used):raise ValueError("text status")
    else:
        p=binary_plan(case,revision,mode);plan.write_bytes(encode(p["task"]))
        mod=gateway.ADAPTERS[fam][0]
        receipt=mod.run(exes[fam],plan,out,lambda obs,raw:binary_choice(fam,mode,obs,raw))
        if not strict.exact(mod.verify(out,plan,exes[fam]),receipt):raise ValueError("binary receipt")
        raw=(out/"actions.bin").read_bytes()
        grade=diff.compare(grader,p,raw)
        if fam=="opaque-goal":
            if not strict.exact(grade,{"passed":receipt["passed"]}):raise ValueError("opaque grade")
            passed=grade["passed"];used=4;status="passed" if passed else "failed"
        else:
            if not strict.exact(grade,receipt["result"]):raise ValueError("binary grade")
            status=grade["status"];used=grade["actions"]
            passed=status=="passed" if fam=="bilateral" else bool(grade["outcome"] and grade["outcome"]["passed"])
    if mode=="reference" and not passed:raise ValueError("reference failed: "+name)
    if not 0<=used<=FAMILIES[fam][2]:raise ValueError("action budget")
    return {"case":case["id"],"family":fam,"policy":mode,"passed":passed,
            "status":status,"actions":used,"receipt_sha256":sha((out/"receipt.json").read_bytes())}

def run(manifest,revision,exes,grader,root):
    if type(revision) is not str or not re.fullmatch("[0-9a-f]{40}",revision):raise ValueError("revision")
    with open(manifest,"rb") as fp:raw=fp.read(MAX_MANIFEST+1)
    m=load(raw);root=pathlib.Path(root);root.mkdir(mode=0o700,exist_ok=False)
    (root/"manifest.json").write_bytes(raw)
    rows=[execute(c,mode,revision,exes,grader,root) for c in m["cases"] for mode in ("reference","zero")]
    report={"schema":1,"suite":m["suite"],"official":False,"declared_revision":revision,
            "manifest_sha256":sha(raw),"cases":24,"runs":rows}
    # No aggregate score across incompatible families or controls.
    (root/"summary.json").write_bytes(encode(report))
    return report

def main():
    if len(sys.argv)!=9:
        raise SystemExit("usage: public_calibration.py MANIFEST REVISION NEW_DIR TEXT OPAQUE BILATERAL CIV GRADER")
    m,rev,out,text,opaque,bilateral,civ,grader=sys.argv[1:]
    result=run(m,rev,{"text":text,"opaque-goal":opaque,"bilateral":bilateral,"civilization":civ},grader,out)
    print(json.dumps(result,sort_keys=True))
    for fam,(domain,n,budget) in FAMILIES.items():
        rows=[x for x in result["runs"] if x["family"]==fam]
        print(f"{fam} {domain}: cases={n} budget={budget} reference={sum(x['passed'] for x in rows if x['policy']=='reference')}/{n} zero={sum(x['passed'] for x in rows if x['policy']=='zero')}/{n}")
if __name__=="__main__":main()
