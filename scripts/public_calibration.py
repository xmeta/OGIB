"""Curated public regression/calibration inventory; trusted fixed policies only."""
import hashlib
import json
import os
import pathlib
import re
import sys

import binary_gateway as gateway
import binary_fixture_policy as policy
import grade_differential as diff
import live_pilot
import live_policies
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
MAX_SUMMARY=65536
FROZEN_MANIFEST_SHA256="36a6a1e9ce913130f2513d6d0fa06c0a8da4b8b7d27a6758b45ab3b94aaf23d1"
def encode(obj):
    return (json.dumps(obj,sort_keys=True,ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
def sha(raw):return hashlib.sha256(raw).hexdigest()

def check_binding(binding):
    if binding is not None and (type(binding) is not str or not re.fullmatch(r"[0-9a-f]{64}",binding)):
        raise ValueError("attempt binding")

def run_id(case,mode,binding=None):
    check_binding(binding)
    if binding is None:return case["id"]+"-"+mode
    return sha(encode(["ogib-public-calibration-case-v1",binding,case["id"],mode]))

def live_plan(case,revision,mode,binding=None):
    return {"schema":1,"run_id":run_id(case,mode,binding),"repeat":0,
            "source_revision":revision,"domain":case["family"],"policy":mode+"-v1",**case["task"]}
def binary_plan(case,revision,mode,binding=None):
    fam=case["family"];_,_,_,_,a,o=gateway.ADAPTERS[fam]
    return {"schema":1,"family":fam,"wall_ms":5000,
            "action_bytes_cap":a,"observation_bytes_cap":o,
            "task":{"schema":1,"run_id":run_id(case,mode,binding),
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
    if sha(raw)!=FROZEN_MANIFEST_SHA256:raise ValueError("frozen v1 manifest changed")
    return m

def binary_choice(fam,mode,obs,raw):
    if fam=="opaque-goal":
        return policy.choose("binary-"+fam+"-"+mode,obs,[bytes((a,)) for a in raw])[0]
    if fam=="bilateral":
        return policy.choose("binary-"+fam+"-"+mode,obs,[raw[i:i+4] for i in range(0,len(raw),4)])
    # Civilization callback receives unframed payloads, unlike fixture
    # policy which returns length-prefixed frames. Frame exactly once.
    return policy.choose("binary-"+fam+"-"+mode,obs,raw)[2:]

def limited(path,limit):
    return gateway.opaque.limited(path,limit)

def file_sha(path):
    return sha(pathlib.Path(path).read_bytes())

def check_revision(revision):
    if type(revision) is not str or not re.fullmatch("[0-9a-f]{40}",revision):
        raise ValueError("revision")

def components(exes,grader):
    return {
        "executables":{name:file_sha(path) for name,path in exes.items()},
        "grader":file_sha(grader),
        "suite":file_sha(__file__),
        "binary_policy":file_sha(policy.__file__),
        "binary_gateway":file_sha(gateway.__file__),
        "differential":file_sha(diff.__file__),
    }

def verify_text(p,plan,out,exe):
    raw=encode(p)
    if limited(plan,live_pilot.MAX_PLAN)!=raw or limited(out/"plan.json",live_pilot.MAX_PLAN)!=raw:
        raise ValueError("text plan identity")
    req=limited(out/"requests.txt",128*live_pilot.MAX_REQUESTS)
    resp=limited(out/"responses.jsonl",live_pilot.MAX_RESPONSES)
    commands=[]
    for i,line in enumerate(req.decode("ascii").splitlines(keepends=True),1):
        prefix=str(i)+" "
        if not line.startswith(prefix) or not line.endswith("\n") or len(line)>128:
            raise ValueError("request frame")
        commands.append(line[len(prefix):-1])
    if req!=b"".join(f"{i} {cmd}\n".encode("ascii") for i,cmd in enumerate(commands,1)):
        raise ValueError("request encoding")
    frames=resp.splitlines(keepends=True)
    if any(not f.endswith(b"\n") or len(f)>live_pilot.MAX_FRAME for f in frames):
        raise ValueError("response frame")
    expected=strict.expected_transcript(p["domain"],p["seed"],p["budget"],commands)
    if not strict.exact([strict.strict_json(x) for x in frames],expected):
        raise ValueError("text trace")
    for i,cmd in enumerate(commands,1):
        if cmd!=live_policies.POLICIES[p["policy"]](expected[:i]):
            raise ValueError("text policy mismatch")
    want={"schema":1,"kind":"live-public-pilot","public_pilot":True,"protocol":1,
          "run_id":p["run_id"],"repeat":p["repeat"],"policy":p["policy"],
          "domain":p["domain"],"seed":p["seed"],"budget":p["budget"],
          "declared_source_revision":p["source_revision"],"executable_sha256":file_sha(exe),
          "component_sha256":{name:file_sha(path) for name,path in (
              ("harness",live_pilot.__file__),("policies",live_policies.__file__),("reference",strict.__file__))},
          "plan_sha256":sha(raw),"requests_sha256":sha(req),"responses_sha256":sha(resp),
          "status":expected[-1]["status"],"used":expected[-1]["used"]}
    actual=strict.strict_json(limited(out/"receipt.json",8192))
    if not strict.exact(actual,want):raise ValueError("text receipt mismatch")
    return want["status"],want["used"]

def verify_binary_policy(fam,mode,p,raw):
    mod=gateway.ADAPTERS[fam][0]
    frames=(tuple(raw[i:i+1] for i in range(len(raw))) if fam=="opaque-goal" else
            tuple(raw[i:i+4] for i in range(0,len(raw),4)) if fam=="bilateral" else
            tuple(mod.frame(a) for a in mod.split_actions(raw)))
    prefix=b""
    for frame in frames:
        obs,_=mod.expected(p["task"],prefix)
        chosen=binary_choice(fam,mode,obs,prefix if fam!="civilization" else tuple(mod.split_actions(prefix)))
        want=bytes((chosen,)) if fam=="opaque-goal" else chosen if fam=="bilateral" else mod.frame(chosen)
        if frame!=want:raise ValueError("binary policy mismatch")
        prefix+=frame
    if prefix!=raw:raise ValueError("binary framing")

def verify_case(case,mode,revision,exes,grader,root,binding=None):
    fam=case["family"];name=case["id"]+"-"+mode
    plan=root/(name+".json");out=root/name
    if fam in strict.DOMAINS:
        p=live_plan(case,revision,mode,binding)
        status,used=verify_text(p,plan,out,exes["text"])
        passed=status=="passed"
    else:
        p=binary_plan(case,revision,mode,binding)
        if limited(plan,4096)!=encode(p["task"]):raise ValueError("binary plan identity")
        mod=gateway.ADAPTERS[fam][0]
        receipt=mod.verify(out,plan,exes[fam])
        raw=limited(out/"actions.bin",p["action_bytes_cap"])
        verify_binary_policy(fam,mode,p,raw)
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
            "status":status,"actions":used,"receipt_sha256":sha(limited(out/"receipt.json",8192))}

def execute(case,mode,revision,exes,grader,root,binding=None):
    fam=case["family"];name=case["id"]+"-"+mode
    plan=root/(name+".json");out=root/name
    if fam in strict.DOMAINS:
        plan.write_bytes(encode(live_plan(case,revision,mode,binding)))
        live_pilot.run(exes["text"],plan,out)
    else:
        p=binary_plan(case,revision,mode,binding);plan.write_bytes(encode(p["task"]))
        mod=gateway.ADAPTERS[fam][0]
        mod.run(exes[fam],plan,out,lambda obs,raw:binary_choice(fam,mode,obs,raw))
    return verify_case(case,mode,revision,exes,grader,root,binding)

def report(m,raw,revision,hashes,rows,binding=None):
    check_binding(binding)
    result={"schema":2,"suite":m["suite"],"official":False,"declared_revision":revision,
            "manifest_sha256":sha(raw),"component_sha256":hashes,"cases":24,"runs":rows}
    if binding is not None:result.update(schema=3,attempt_binding=binding)
    return result

def verify(root,revision,exes,grader,binding=None):
    check_revision(revision);check_binding(binding)
    root=pathlib.Path(root)
    raw=limited(root/"manifest.json",MAX_MANIFEST);m=load(raw)
    hashes=components(exes,grader)
    rows=[verify_case(c,mode,revision,exes,grader,root,binding) for c in m["cases"] for mode in ("reference","zero")]
    if components(exes,grader)!=hashes:raise ValueError("suite components changed")
    want=report(m,raw,revision,hashes,rows,binding)
    if not strict.exact(strict.strict_json(limited(root/"summary.json",MAX_SUMMARY)),want):
        raise ValueError("suite summary mismatch")
    return want

def run(manifest,revision,exes,grader,root,binding=None):
    check_revision(revision);check_binding(binding)
    raw=limited(manifest,MAX_MANIFEST)
    m=load(raw);root=pathlib.Path(root);root.mkdir(mode=0o700,exist_ok=False)
    hashes=components(exes,grader)
    (root/"manifest.json").write_bytes(raw)
    rows=[execute(c,mode,revision,exes,grader,root,binding) for c in m["cases"] for mode in ("reference","zero")]
    if components(exes,grader)!=hashes:raise ValueError("suite components changed")
    result=report(m,raw,revision,hashes,rows,binding)
    # No aggregate score across incompatible families or controls.
    tmp=root/"summary.tmp"
    try:
        with tmp.open("xb") as fp:
            fp.write(encode(result));fp.flush();os.fsync(fp.fileno())
        os.replace(tmp,root/"summary.json")
    finally:tmp.unlink(missing_ok=True)
    return result

def main():
    if len(sys.argv)==9 and sys.argv[1]=="verify":
        _,rev,out,text,opaque,bilateral,civ,grader=sys.argv[1:]
        print(json.dumps(verify(out,rev,{"text":text,"opaque-goal":opaque,"bilateral":bilateral,"civilization":civ},grader),sort_keys=True))
        return
    if len(sys.argv)!=9:
        raise SystemExit("usage: public_calibration.py (MANIFEST|verify) REVISION DIR TEXT OPAQUE BILATERAL CIV GRADER")
    m,rev,out,text,opaque,bilateral,civ,grader=sys.argv[1:]
    result=run(m,rev,{"text":text,"opaque-goal":opaque,"bilateral":bilateral,"civilization":civ},grader,out)
    print(json.dumps(result,sort_keys=True))
    for fam,(domain,n,budget) in FAMILIES.items():
        rows=[x for x in result["runs"] if x["family"]==fam]
        print(f"{fam} {domain}: cases={n} budget={budget} reference={sum(x['passed'] for x in rows if x['policy']=='reference')}/{n} zero={sum(x['passed'] for x in rows if x['policy']=='zero')}/{n}")
if __name__=="__main__":main()
