"""Public opaque-goal binary transport and separate evaluator-side verifier.

Fixed trusted clients only. The evaluator arguments and score are operator-only.
No sandbox or strict-FC certification.
"""
import hashlib
import json
import os
import pathlib
import selectors
import subprocess
import time

import pilot_session_contract as strict

MAX_PLAN=4096
MAX_RECEIPT=4096
ACTIONS=(17,93,201)
# Deliberately separate literal transition table, no Rust code invocation.
PERM=((0,1,2),(0,2,1),(1,0,2),(1,2,0),(2,0,1),(2,1,0))
NEXT=((0,1,2,3),(1,0,3,2),(2,3,0,1))
FRAMES=(bytes((173,31,31,31)),bytes((31,173,31,31)),
        bytes((31,31,173,31)),bytes((31,31,31,173)))
DEMOS=((3,1,0),(2,0,1),(1,3,2),(0,2,3))
def sha(data):
    return hashlib.sha256(data).hexdigest()
def limited(path,n):
    with open(path,"rb") as stream:data=stream.read(n+1)
    if len(data)>n:raise ValueError("oversized file")
    return data
def load_plan(raw):
    import re
    if len(raw)>MAX_PLAN:raise ValueError("oversized plan")
    p=strict.strict_json(raw)
    if type(p) is not dict or p.keys()!={"schema","run_id","permutation","start","goal","condition","source_revision"}:
        raise ValueError("invalid plan")
    for name,maximum in (("schema",1),("permutation",5),("start",3),("goal",3),("condition",1)):
        if type(p[name]) is not int or not 0<=p[name]<=maximum:raise ValueError("invalid "+name)
    if p["schema"]!=1:raise ValueError("unknown schema")
    if type(p["run_id"]) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",p["run_id"]):
        raise ValueError("invalid identity")
    if type(p["source_revision"]) is not str or not re.fullmatch(r"[0-9a-f]{40}",p["source_revision"]):
        raise ValueError("invalid revision")
    return p
def expected(p,requests):
    if type(requests) is not bytes or len(requests)>4:raise ValueError("invalid actions")
    state=p["start"]
    initial=(b"".join(FRAMES[i] for i in DEMOS[p["goal"]]) if p["condition"]==0 else bytes(12))+FRAMES[state]
    response=bytearray(initial)
    for action in requests:
        if action in ACTIONS:
            state=NEXT[PERM[p["permutation"]][ACTIONS.index(action)]][state]
        response.extend(FRAMES[state])
    return bytes(response), state==p["goal"] if len(requests)==4 else None

class Wire:
    def __init__(self,r,w,deadline):
        self.r=r;self.w=w;self.deadline=deadline
        os.set_blocking(r,False);os.set_blocking(w,False)
    def ready(self,fd,event):
        left=self.deadline-time.monotonic()
        if left<=0:raise TimeoutError("wire deadline")
        with selectors.DefaultSelector() as s:
            s.register(fd,event)
            if not s.select(left):raise TimeoutError("wire deadline")
    def receive(self,n):
        data=bytearray()
        while len(data)<n:
            self.ready(self.r,selectors.EVENT_READ)
            try:chunk=os.read(self.r,n-len(data))
            except BlockingIOError:continue
            if not chunk:raise ValueError("truncated wire")
            data.extend(chunk)
        return bytes(data)
    def send(self,data):
        while data:
            self.ready(self.w,selectors.EVENT_WRITE)
            try:n=os.write(self.w,data)
            except BlockingIOError:continue
            if n<=0:raise ValueError("broken wire")
            data=data[n:]
    def eof(self):
        while True:
            self.ready(self.r,selectors.EVENT_READ)
            try:extra=os.read(self.r,1)
            except BlockingIOError:continue
            if extra:raise ValueError("extra evaluator output")
            return
def receipt(raw,exe_hash,actions,observations):
    p=load_plan(raw)
    want,grade=expected(p,actions)
    if grade is None or observations!=want:raise ValueError("invalid terminal trace")
    return {"schema":1,"kind":"public-opaque-goal-wire","public_pilot":True,
        "run_id":p["run_id"],"declared_source_revision":p["source_revision"],
        "plan_sha256":sha(raw),"executable_sha256":exe_hash,
        "verifier_sha256":sha(pathlib.Path(__file__).read_bytes()),
        "strict_parser_sha256":sha(pathlib.Path(strict.__file__).read_bytes()),
        "actions_sha256":sha(actions),"observations_sha256":sha(observations),
        "action_bytes":4,"observation_bytes":32,"passed":grade}
def run(executable,plan_path,output,choose):
    # choose is a trusted in-process fixture, not arbitrary agent code.
    # The actual language-neutral external endpoint is the Rust binary.
    raw=limited(plan_path,MAX_PLAN);p=load_plan(raw)
    exe=pathlib.Path(executable).resolve(strict=True)
    digest=sha(exe.read_bytes())
    own=sha(pathlib.Path(__file__).read_bytes())
    parser=sha(pathlib.Path(strict.__file__).read_bytes())
    out=pathlib.Path(output);out.mkdir(mode=0o700,exist_ok=False)
    (out/"plan.json").write_bytes(raw)
    deadline=time.monotonic()+5
    child=subprocess.Popen([str(exe),"1",*(str(p[k]) for k in ("permutation","start","goal","condition"))],
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
    try:
        wire=Wire(child.stdout.fileno(),child.stdin.fileno(),deadline)
        actions=b"";obs=wire.receive(16)
        for index in range(4):
            if obs!=expected(p,actions)[0]:raise ValueError("evaluator mismatch")
            a=choose(obs,actions)
            if type(a) is not int or not 0<=a<=255:raise ValueError("invalid client byte")
            data=bytes((a,));wire.send(data);actions+=data
            obs+=wire.receive(4)
        child.stdin.close()
        wire.eof()
        if child.wait(timeout=max(.001,deadline-time.monotonic()))!=0:
            raise ValueError("evaluator incomplete")
        if time.monotonic()>deadline:raise TimeoutError("wire deadline")
    finally:
        if child.poll() is None:child.kill()
        child.wait(timeout=2)
        child.stdin.close();child.stdout.close()
    if (sha(exe.read_bytes())!=digest or sha(pathlib.Path(__file__).read_bytes())!=own
            or sha(pathlib.Path(strict.__file__).read_bytes())!=parser
            or limited(plan_path,MAX_PLAN)!=raw):
        raise ValueError("trusted input changed")
    result=receipt(raw,digest,actions,obs)
    (out/"actions.bin").write_bytes(actions);(out/"observations.bin").write_bytes(obs)
    tmp=out/"receipt.tmp"
    try:
        with tmp.open("x",encoding="utf-8") as f:
            json.dump(result,f,sort_keys=True,allow_nan=False);f.write("\n")
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,out/"receipt.json")
    finally:tmp.unlink(missing_ok=True)
    return result
def verify(output,plan_path,executable):
    out=pathlib.Path(output);raw=limited(plan_path,MAX_PLAN)
    if limited(out/"plan.json",MAX_PLAN)!=raw:raise ValueError("plan identity mismatch")
    want=receipt(raw,sha(pathlib.Path(executable).read_bytes()),
                 limited(out/"actions.bin",4),limited(out/"observations.bin",32))
    actual=strict.strict_json(limited(out/"receipt.json",MAX_RECEIPT))
    if not strict.exact(actual,want):raise ValueError("receipt mismatch")
    return actual
