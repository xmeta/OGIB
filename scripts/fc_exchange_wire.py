"""Trusted public assisted bilateral wire; separate table-based scoring."""
import json
import pathlib
import re
import subprocess
import time
import os

import fc_opaque_wire as io_contract
import pilot_session_contract as strict
from fc_opaque_wire import Wire,sha,limited

MAX_PLAN=4096
MAX_RECEIPT=8192
TABLE=((0,1,2,3),(1,0,3,2),(2,3,0,1),(3,2,1,0),
       (0,2,1,3),(1,3,0,2),(2,0,3,1),(3,1,2,0))
SIGNALS=(bytes((17,17)),bytes((17,93)),bytes((93,17)),bytes((93,93)))
def load_plan(raw):
    if len(raw)>MAX_PLAN:raise ValueError("oversized plan")
    p=strict.strict_json(raw)
    if type(p) is not dict or p.keys()!={"schema","run_id","mapping","local","remote","channel","budget","source_revision"}:
        raise ValueError("invalid plan")
    for key,hi in (("schema",1),("mapping",7),("local",3),("remote",3),("channel",1),("budget",8)):
        if type(p[key]) is not int or not 0<=p[key]<=hi:raise ValueError("invalid "+key)
    if p["schema"]!=1:raise ValueError("unknown schema")
    if type(p["run_id"]) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",p["run_id"]):
        raise ValueError("invalid identity")
    if type(p["source_revision"]) is not str or not re.fullmatch(r"[0-9a-f]{40}",p["source_revision"]):
        raise ValueError("invalid revision")
    return p

def expected(p,actions):
    if type(actions) is not bytes or len(actions)%4 or len(actions)>4*p["budget"]:
        raise ValueError("invalid action stream")
    codes=tuple(SIGNALS[x] for x in TABLE[p["mapping"]])
    status="running" if p["budget"] else "exhausted"
    obs=bytearray((0,p["local"],p["budget"],int(status!="running")))
    received=False;sent=None;inbound=outbound=probes=0;verdict=None
    for pos in range(0,len(actions),4):
        if status!="running":raise ValueError("postterminal actions")
        op,a,b,c=actions[pos:pos+4]
        tag=3;payload=bytes(2)
        if op==1 and a<3 and b==c==0:
            probes+=1;tag=1;payload=codes[a]
        elif (op,a,b,c)==(2,0,0,0) and not received:
            received=True;tag=1
            if p["channel"]==0:payload=codes[p["remote"]];inbound=2
        elif op==3 and c==0 and bytes((a,b)) in codes and sent is None:
            sent=bytes((a,b));tag=2
            if p["channel"]==0:outbound=2
        elif op==4 and a<4 and bytes((b,c)) in codes:
            partner=codes.index(sent) if p["channel"]==0 and sent is not None else 0
            verdict={"agent_choice":a,"partner_choice":partner,
                     "agent_correct":a==p["remote"],"partner_correct":partner==p["local"],
                     "composition_correct":bytes((b,c))==codes[3],
                     "exchange_attempted":received and sent is not None}
            status="passed" if all(verdict[k] for k in ("agent_correct","partner_correct",
                    "composition_correct","exchange_attempted")) else "failed"
            tag=4
        if pos//4+1==p["budget"] and status=="running":status="exhausted"
        obs.extend(bytes((tag,*payload,int(status!="running"))))
    return bytes(obs),{"status":status,"verdict":verdict,"inbound_bytes":inbound,
                        "outbound_bytes":outbound,"probe_count":probes,"actions":len(actions)//4}

def components(exe):
    return {"executable":sha(pathlib.Path(exe).read_bytes()),
            "verifier":sha(pathlib.Path(__file__).read_bytes()),
            "transport":sha(pathlib.Path(io_contract.__file__).read_bytes()),
            "parser":sha(pathlib.Path(strict.__file__).read_bytes())}
def receipt(raw,hashes,actions,observations):
    p=load_plan(raw);want,grade=expected(p,actions)
    if want!=observations or grade["status"]=="running":raise ValueError("invalid terminal trace")
    return {"schema":1,"kind":"public-assisted-bilateral-wire","public_pilot":True,
            "run_id":p["run_id"],"declared_source_revision":p["source_revision"],
            "plan_sha256":sha(raw),"component_sha256":hashes,
            "actions_sha256":sha(actions),"observations_sha256":sha(observations),
            "action_bytes":len(actions),"observation_bytes":len(observations),"result":grade}
def run(executable,plan_path,output,choose):
    # Trusted in-process callback; not a sandbox or arbitrary client launcher.
    raw=limited(plan_path,MAX_PLAN);p=load_plan(raw)
    exe=pathlib.Path(executable).resolve(strict=True);hashes=components(exe)
    out=pathlib.Path(output);out.mkdir(mode=0o700,exist_ok=False)
    (out/"plan.json").write_bytes(raw)
    deadline=time.monotonic()+5
    child=subprocess.Popen([str(exe),"1",*(str(p[k]) for k in ("mapping","local","remote","channel","budget"))],
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
    try:
        wire=Wire(child.stdout.fileno(),child.stdin.fileno(),deadline)
        actions=b"";observations=wire.receive(4)
        while True:
            want,grade=expected(p,actions)
            if want!=observations:raise ValueError("evaluator mismatch")
            if grade["status"]!="running":break
            a=choose(observations,actions)
            if type(a) is not bytes or len(a)!=4:raise ValueError("invalid action frame")
            wire.send(a);actions+=a;observations+=wire.receive(4)
        child.stdin.close()
        wire.eof()
        if child.wait(timeout=max(.001,deadline-time.monotonic()))!=0:
            raise ValueError("incomplete evaluator")
        if time.monotonic()>deadline:raise TimeoutError("wire deadline")
    finally:
        if child.poll() is None:child.kill()
        child.wait(timeout=2)
        child.stdin.close();child.stdout.close()
    if components(exe)!=hashes or limited(plan_path,MAX_PLAN)!=raw:raise ValueError("trusted inputs changed")
    result=receipt(raw,hashes,actions,observations)
    (out/"actions.bin").write_bytes(actions);(out/"observations.bin").write_bytes(observations)
    tmp=out/"receipt.tmp"
    try:
        with tmp.open("x",encoding="utf-8") as stream:
            json.dump(result,stream,sort_keys=True,allow_nan=False);stream.write("\n")
            stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,out/"receipt.json")
    finally:tmp.unlink(missing_ok=True)
    return result
def verify(output,plan_path,executable):
    out=pathlib.Path(output);raw=limited(plan_path,MAX_PLAN)
    if limited(out/"plan.json",MAX_PLAN)!=raw:raise ValueError("plan mismatch")
    want=receipt(raw,components(executable),limited(out/"actions.bin",32),limited(out/"observations.bin",36))
    actual=strict.strict_json(limited(out/"receipt.json",MAX_RECEIPT))
    if not strict.exact(actual,want):raise ValueError("receipt mismatch")
    return actual
