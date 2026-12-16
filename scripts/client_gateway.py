#!/usr/bin/env python3
"""Trusted public evaluator gateway. Never launches an agent or provides isolation."""
import hashlib
import json
import os
import pathlib
import re
import selectors
import subprocess
import sys
import time

from live_pilot import Transport
import pilot_session_contract as contract

MAX_PLAN=65536
MAX_RECEIPT=16384
MAX_REQUEST=128
MAX_REQUESTS=1024
MAX_RESPONSE=524288
MAX_WIRE=MAX_REQUEST*MAX_REQUESTS
COMPONENTS=(pathlib.Path(__file__),pathlib.Path(contract.__file__),
            pathlib.Path(sys.modules[Transport.__module__].__file__))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read_limited(path,limit):
    with open(path,"rb") as f:
        data=f.read(limit+1)
    if len(data)>limit:
        raise ValueError("file exceeds limit")
    return data

def load_plan(raw):
    p=contract.strict_json(raw)
    keys={"schema","run_id","repeat","domain","seed","budget","source_revision",
          "system_id","wall_ms","request_cap","request_bytes_cap","response_bytes_cap"}
    if type(p) is not dict or p.keys()!=keys or type(p["schema"]) is not int or p["schema"]!=1:
        raise ValueError("invalid gateway plan")
    for field in ("run_id","system_id"):
        if type(p[field]) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",p[field]):
            raise ValueError("invalid identity")
    if type(p["source_revision"]) is not str or not re.fullmatch(r"[0-9a-f]{40}",p["source_revision"]):
        raise ValueError("invalid declared revision")
    for key,lo,hi in (("repeat",0,65535),("wall_ms",1,60000),
                      ("request_cap",0,MAX_REQUESTS),("request_bytes_cap",0,MAX_WIRE),
                      ("response_bytes_cap",1,MAX_RESPONSE)):
        if type(p[key]) is not int or not lo<=p[key]<=hi:
            raise ValueError("invalid limit")
    contract.expected_transcript(p["domain"],p["seed"],p["budget"],[],require_terminal=False)
    return p

class Peer:
    """Bounded pipe IO with a shared monotonic deadline."""
    def __init__(self,reader,writer,deadline):
        self.reader=reader
        self.writer=writer
        self.deadline=deadline
    def ready(self,fd,mode):
        left=self.deadline-time.monotonic()
        if left<=0:
            raise TimeoutError("gateway deadline")
        with selectors.DefaultSelector() as sel:
            sel.register(fd,mode)
            if not sel.select(left):
                raise TimeoutError("gateway deadline")
    def receive(self):
        data=bytearray()
        while len(data)<MAX_REQUEST:
            self.ready(self.reader,selectors.EVENT_READ)
            try:
                block=os.read(self.reader,MAX_REQUEST-len(data))
            except BlockingIOError:
                continue
            if not block:
                raise RuntimeError("caller disconnected")
            data.extend(block)
            if b"\n" in data:
                if data.index(b"\n")!=len(data)-1:
                    raise RuntimeError("pipelined request bytes")
                return bytes(data)
        raise RuntimeError("request frame too large")
    def send(self,data):
        pos=0
        while pos<len(data):
            self.ready(self.writer,selectors.EVENT_WRITE)
            try:
                n=os.write(self.writer,data[pos:])
            except BlockingIOError:
                continue
            if n<=0:
                raise RuntimeError("caller write failed")
            pos+=n

def command(wire,index):
    if not wire.endswith(b"\n") or len(wire)>MAX_REQUEST:
        raise ValueError("invalid request frame")
    text=wire[:-1].decode("ascii",errors="strict")
    prefix=str(index)+" "
    if not text.startswith(prefix):
        raise ValueError("invalid request id")
    return text[len(prefix):]

def exchange(exe,p,reader,writer):
    start=time.monotonic_ns()
    deadline=start/1_000_000_000+p["wall_ms"]/1000
    peer=Peer(reader,writer,deadline)
    old=[os.get_blocking(reader),os.get_blocking(writer)]
    child=None
    transport=None
    requests=bytearray()
    commands=[]
    sent=0
    try:
        os.set_blocking(reader,False)
        os.set_blocking(writer,False)
        child=subprocess.Popen([str(exe),"1",p["domain"],p["seed"],str(p["budget"])],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL,bufsize=0)
        transport=Transport(child,deadline)
        while True:
            actual=transport.frame()
            expected=contract.expected_transcript(p["domain"],p["seed"],p["budget"],
                                                  commands,require_terminal=False)[-1]
            if not contract.exact(actual,expected):
                raise RuntimeError("evaluator response mismatch")
            if len(transport.raw)>p["response_bytes_cap"]:
                raise RuntimeError("response byte cap exceeded")
            terminal=actual["status"]!="running"
            if terminal:
                transport.finish()
            response=bytes(transport.raw[sent:])
            peer.send(response)
            sent+=len(response)
            if terminal:
                elapsed=time.monotonic_ns()-start
                if elapsed>p["wall_ms"]*1_000_000:
                    raise TimeoutError("gateway deadline")
                return bytes(requests),bytes(transport.raw),actual,elapsed
            if len(commands)>=p["request_cap"]:
                raise RuntimeError("request cap exceeded")
            wire=peer.receive()
            if len(requests)+len(wire)>p["request_bytes_cap"]:
                raise RuntimeError("request byte cap exceeded")
            commands.append(command(wire,len(commands)+1))
            contract.expected_transcript(p["domain"],p["seed"],p["budget"],commands,
                                         require_terminal=False)
            transport.send(wire)
            requests.extend(wire)
    finally:
        try:
            if child is not None:
                try:
                    if child.poll() is None:
                        child.kill()
                    child.wait(timeout=2)
                finally:
                    child.stdin.close()
                    child.stdout.close()
            if transport is not None:
                transport.close()
        finally:
            os.set_blocking(reader,old[0])
            os.set_blocking(writer,old[1])

def metrics(p,requests,responses,final,count,elapsed):
    return {"action_count":final["used"],"request_count":count,
            "request_bytes":len(requests),"response_bytes":len(responses),
            "exchange_wall_ns":elapsed,
            "cpu_ns":None,"gpu_ns":None,"peak_ram_bytes":None,
            "peak_vram_bytes":None,"external_cost_microusd":None,
            "persistent_storage_bytes":None,"agent_count":None}

def check_wires(p,requests,responses):
    if len(requests)>p["request_bytes_cap"] or len(responses)>p["response_bytes_cap"]:
        raise ValueError("byte cap exceeded")
    raw_commands=requests.split(b"\n")
    if raw_commands.pop()!=b"":
        raise ValueError("truncated requests")
    if len(raw_commands)>p["request_cap"]:
        raise ValueError("request cap exceeded")
    commands=[command(x+b"\n",i) for i,x in enumerate(raw_commands,1)]
    expected=contract.expected_transcript(p["domain"],p["seed"],p["budget"],commands)
    raw_responses=responses.split(b"\n")
    if raw_responses.pop()!=b"" or len(raw_responses)!=len(expected):
        raise ValueError("incomplete responses")
    for raw,want in zip(raw_responses,expected):
        if len(raw)+1>1024 or not contract.exact(contract.strict_json(raw),want):
            raise ValueError("invalid recorded response")
    return expected[-1],len(commands)

def receipt(p,raw,requests,responses,final,count,elapsed,exe_hash,components):
    return {"schema":1,"kind":"public-client-gateway","public_pilot":True,
            "run_id":p["run_id"],"repeat":p["repeat"],"declared_system_id":p["system_id"],
            "domain":p["domain"],"seed":p["seed"],"budget":p["budget"],
            "declared_source_revision":p["source_revision"],"status":final["status"],
            "plan_sha256":digest(raw),"requests_sha256":digest(requests),
            "responses_sha256":digest(responses),"executable_sha256":exe_hash,
            "component_sha256":components,"resources":metrics(p,requests,responses,final,count,elapsed)}

def run(executable,plan_path,output,reader,writer):
    raw=read_limited(plan_path,MAX_PLAN)
    p=load_plan(raw)
    exe=pathlib.Path(executable).resolve(strict=True)
    exe_hash=digest(exe.read_bytes())
    components={x.name:digest(x.read_bytes()) for x in COMPONENTS}
    out=pathlib.Path(output)
    out.mkdir(mode=0o700,exist_ok=False)
    (out/"plan.json").write_bytes(raw)
    requests,responses,final,elapsed=exchange(exe,p,reader,writer)
    if digest(exe.read_bytes())!=exe_hash or any(digest(x.read_bytes())!=components[x.name] for x in COMPONENTS):
        raise RuntimeError("trusted component changed")
    expected,count=check_wires(p,requests,responses)
    if not contract.exact(final,expected):
        raise RuntimeError("final mismatch")
    result=receipt(p,raw,requests,responses,final,count,elapsed,exe_hash,components)
    (out/"requests.txt").write_bytes(requests)
    (out/"responses.jsonl").write_bytes(responses)
    tmp=out/"receipt.json.tmp"
    try:
        with tmp.open("x",encoding="utf-8") as f:
            json.dump(result,f,sort_keys=True,allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,out/"receipt.json")
    finally:
        tmp.unlink(missing_ok=True)
    return result

def verify(output,expected_plan,expected_executable):
    """Offline consistency, not signature, wall-clock attestation or provenance.
    Caller supplies the original plan and trusted evaluator independently."""
    out=pathlib.Path(output)
    raw=read_limited(expected_plan,MAX_PLAN)
    if read_limited(out/"plan.json",MAX_PLAN)!=raw:
        raise ValueError("plan identity mismatch")
    p=load_plan(raw)
    req=read_limited(out/"requests.txt",MAX_WIRE)
    resp=read_limited(out/"responses.jsonl",MAX_RESPONSE)
    actual=contract.strict_json(read_limited(out/"receipt.json",MAX_RECEIPT))
    if type(actual) is not dict or type(actual.get("resources")) is not dict:
        raise ValueError("invalid receipt")
    elapsed=actual["resources"].get("exchange_wall_ns")
    if type(elapsed) is not int or not 0<=elapsed<=p["wall_ms"]*1_000_000:
        raise ValueError("invalid reported wall time")
    final,count=check_wires(p,req,resp)
    components={x.name:digest(x.read_bytes()) for x in COMPONENTS}
    expected=receipt(p,raw,req,resp,final,count,elapsed,
                     digest(pathlib.Path(expected_executable).read_bytes()),components)
    if not contract.exact(actual,expected):
        raise ValueError("receipt mismatch")
    return actual

def main():
    if len(sys.argv)!=4:
        print("usage: client_gateway.py TRUSTED_SESSION PLAN_JSON NEW_OUTPUT_DIR",file=sys.stderr)
        return 2
    try:
        run(*sys.argv[1:],sys.stdin.fileno(),sys.stdout.fileno())
        return 0
    except (OSError,ValueError,RuntimeError,RecursionError,subprocess.SubprocessError) as exc:
        print(f"invalid/incomplete public gateway: {exc}",file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
