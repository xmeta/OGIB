#!/usr/bin/env python3
"""Shared external pipe gateway for three public binary task families.

Trusted evaluator only. No agent launch, privilege boundary or attestation.
Original task receipts and semantics are unchanged.
"""
import json
import os
import pathlib
import selectors
import stat
import subprocess
import sys
import time

import fc_opaque_wire as opaque
import fc_exchange_wire as bilateral
import civilization_wire as civilization
import pilot_session_contract as strict

MAX_PLAN=8192
MAX_RECEIPT=16384
ADAPTERS={
    "opaque-goal":(opaque,("permutation","start","goal","condition"),16,4,4,32),
    "bilateral":(bilateral,("mapping","local","remote","channel","budget"),4,4,32,36),
    "civilization":(civilization,("law","port","mapping","channel","disclosed","budget"),6,6,1504,54),
}

def load(raw):
    if len(raw)>MAX_PLAN:raise ValueError("oversized plan")
    p=strict.strict_json(raw)
    if type(p) is not dict or p.keys()!={"schema","family","task","wall_ms","action_bytes_cap","observation_bytes_cap"}:
        raise ValueError("invalid gateway plan")
    if type(p["schema"]) is not int or p["schema"]!=1 or type(p["family"]) is not str or p["family"] not in ADAPTERS:
        raise ValueError("invalid gateway version/family")
    mod,_,_,_,a,o=ADAPTERS[p["family"]]
    for k,lo,hi in (("wall_ms",1,60000),("action_bytes_cap",0,a),("observation_bytes_cap",1,o)):
        if type(p[k]) is not int or not lo<=p[k]<=hi:raise ValueError("invalid gateway limit")
    mod.load_plan(task_bytes(p))
    return p

def task_bytes(p):
    return json.dumps(p["task"],sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def prediction(p,actions):
    mod,*_=ADAPTERS[p["family"]]
    obs,result=mod.expected(p["task"],actions)
    terminal=result is not None if mod is opaque else result["status"]!="running"
    return obs,terminal

def component_hashes(p,exe):
    mod,*_=ADAPTERS[p["family"]]
    paths={pathlib.Path(x.__file__) for x in (mod,opaque,strict)}
    paths.add(pathlib.Path(__file__))
    return {"executable":opaque.sha(pathlib.Path(exe).read_bytes()),
            **{x.name:opaque.sha(x.read_bytes()) for x in paths}}

class Pipes:
    def __init__(self,deadline):
        self.deadline=deadline
    def left(self):
        left=self.deadline-time.monotonic()
        if left<=0:raise TimeoutError("exchange deadline")
        return left
    def reject_pending(self,fd):
        self.left()
        try:chunk=os.read(fd,1)
        except BlockingIOError:return
        raise ValueError("unsolicited bytes" if chunk else "premature EOF")
    def ready(self,fd,event,guard=None):
        with selectors.DefaultSelector() as sel:
            sel.register(fd,event)
            if guard is not None:sel.register(guard,selectors.EVENT_READ)
            events=sel.select(self.left())
            if not events:raise TimeoutError("exchange deadline")
            if guard is not None and any(key.fd==guard for key,_ in events):
                raise ValueError("unsolicited bytes or premature EOF")
    def receive(self,fd,n,guard=None):
        data=bytearray()
        while len(data)<n:
            self.ready(fd,selectors.EVENT_READ,guard)
            try:b=os.read(fd,n-len(data))
            except BlockingIOError:continue
            if not b:raise ValueError("truncated frame")
            data.extend(b)
        return bytes(data)
    def send(self,fd,data,guard=None):
        while data:
            if guard is not None:self.reject_pending(guard)
            self.ready(fd,selectors.EVENT_WRITE,guard)
            if guard is not None:self.reject_pending(guard)
            try:n=os.write(fd,data)
            except BlockingIOError:continue
            if n<=0:raise ValueError("short write")
            data=data[n:]
    def eof(self,fd):
        while True:
            self.ready(fd,selectors.EVENT_READ)
            try:b=os.read(fd,1)
            except BlockingIOError:continue
            if b:raise ValueError("trailing evaluator output")
            return

def action_frame(p,pipes,reader,evaluator_reader):
    family=p["family"]
    if family=="opaque-goal":return pipes.receive(reader,1,evaluator_reader)
    if family=="bilateral":return pipes.receive(reader,4,evaluator_reader)
    prefix=pipes.receive(reader,2,evaluator_reader)
    n=int.from_bytes(prefix,"big")
    if n>civilization.MAX_PAYLOAD:raise ValueError("oversized action")
    return prefix+pipes.receive(reader,n,evaluator_reader)

def exchange(exe,p,reader,writer):
    if reader==writer or any(not stat.S_ISFIFO(os.fstat(fd).st_mode) for fd in (reader,writer)):
        raise ValueError("distinct FIFO descriptors required")
    mod,keys,initial,reply,_,_=ADAPTERS[p["family"]]
    start=time.monotonic_ns();pipes=Pipes(start/1e9+p["wall_ms"]/1000)
    old={fd:os.get_blocking(fd) for fd in (reader,writer)}
    child=None;actions=b"";observations=b""
    try:
        for fd in old:os.set_blocking(fd,False)
        child=subprocess.Popen([str(exe),"1",*(str(p["task"][k]) for k in keys)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
        er=child.stdout.fileno();ew=child.stdin.fileno()
        os.set_blocking(er,False);os.set_blocking(ew,False)
        size=initial
        while True:
            want,terminal=prediction(p,actions)
            if len(observations)+size>p["observation_bytes_cap"]:
                raise ValueError("observation quota")
            actual=pipes.receive(er,size)
            observations+=actual
            if observations!=want:raise ValueError("evaluator response mismatch")
            if terminal:
                child.stdin.close()
                pipes.eof(er)
                if child.wait(timeout=pipes.left())!=0:raise ValueError("invalid evaluator exit")
                # Completion is transport only. No grade sent to caller.
                pipes.send(writer,actual)
                elapsed=time.monotonic_ns()-start
                if elapsed>p["wall_ms"]*1000000:raise TimeoutError("exchange deadline")
                return actions,observations,elapsed
            pipes.reject_pending(er)
            # Detect already queued client actions before releasing observation.
            # Best effort only; no atomic arrival/causality guarantee.
            pipes.send(writer,actual,reader)
            a=action_frame(p,pipes,reader,er)
            if len(actions)+len(a)>p["action_bytes_cap"]:raise ValueError("action quota")
            pipes.reject_pending(reader)
            # A valid prefix must predict exactly one further response.
            next_obs,_=prediction(p,actions+a)
            if len(next_obs)!=len(observations)+reply:raise ValueError("invalid action prefix")
            pipes.send(ew,a,er);actions+=a;size=reply
    finally:
        try:
            if child is not None:
                try:
                    if child.poll() is None:child.kill()
                    child.wait(timeout=2)
                finally:
                    child.stdin.close();child.stdout.close()
        finally:
            for fd,value in old.items():os.set_blocking(fd,value)

def make_receipt(p,raw,exe,actions,obs,elapsed):
    mod,*_=ADAPTERS[p["family"]]
    want,terminal=prediction(p,actions)
    if not terminal or want!=obs:raise ValueError("invalid terminal trace")
    if len(actions)>p["action_bytes_cap"] or len(obs)>p["observation_bytes_cap"]:
        raise ValueError("byte quota")
    if type(elapsed) is not int or not 0<=elapsed<=p["wall_ms"]*1000000:
        raise ValueError("invalid reported elapsed")
    hashes=component_hashes(p,exe);task=task_bytes(p)
    grade=mod.receipt(task,hashes["executable"] if mod is opaque else mod.components(exe),actions,obs)
    count=len(actions) if mod is opaque else len(actions)//4 if mod is bilateral else len(mod.split_actions(actions))
    return {"schema":1,"kind":"public-binary-gateway","public_pilot":True,
        "family":p["family"],"run_id":p["task"]["run_id"],"plan_sha256":opaque.sha(raw),
        "component_sha256":hashes,"task_receipt":grade,
        "resources":{"action_count":count,"action_bytes":len(actions),"observation_bytes":len(obs),
        "exchange_wall_ns":elapsed,"cpu_ns":None,"gpu_ns":None,"peak_ram_bytes":None,
        "peak_vram_bytes":None,"external_cost_microusd":None,"persistent_storage_bytes":None,"agent_count":None}}

def run(exe,plan,out,reader,writer):
    raw=opaque.limited(plan,MAX_PLAN);p=load(raw)
    exe=pathlib.Path(exe).resolve(strict=True);hashes=component_hashes(p,exe)
    out=pathlib.Path(out);out.mkdir(mode=0o700,exist_ok=False)
    (out/"plan.json").write_bytes(raw)
    actions,obs,elapsed=exchange(exe,p,reader,writer)
    if hashes!=component_hashes(p,exe) or raw!=opaque.limited(plan,MAX_PLAN):
        raise ValueError("trusted input changed")
    result=make_receipt(p,raw,exe,actions,obs,elapsed)
    (out/"actions.bin").write_bytes(actions);(out/"observations.bin").write_bytes(obs)
    tmp=out/"receipt.tmp"
    try:
        with tmp.open("x",encoding="utf-8") as f:
            json.dump(result,f,sort_keys=True,allow_nan=False);f.write("\n")
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,out/"receipt.json")
    finally:tmp.unlink(missing_ok=True)
    return result

def verify(out,plan,exe):
    out=pathlib.Path(out);raw=opaque.limited(plan,MAX_PLAN);p=load(raw)
    if opaque.limited(out/"plan.json",MAX_PLAN)!=raw:raise ValueError("plan mismatch")
    actual=strict.strict_json(opaque.limited(out/"receipt.json",MAX_RECEIPT))
    if type(actual) is not dict or type(actual.get("resources")) is not dict:raise ValueError("receipt schema")
    want=make_receipt(p,raw,exe,opaque.limited(out/"actions.bin",p["action_bytes_cap"]),
        opaque.limited(out/"observations.bin",p["observation_bytes_cap"]),actual["resources"].get("exchange_wall_ns"))
    if not strict.exact(actual,want):raise ValueError("receipt mismatch")
    return actual

def main():
    if len(sys.argv)!=4:return 2
    try:run(*sys.argv[1:],sys.stdin.fileno(),sys.stdout.fileno())
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        # Generic transport failure. No task metadata or grade on client stream.
        return 2
    return 0
if __name__=="__main__":sys.exit(main())
