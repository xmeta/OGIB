#!/usr/bin/env python3
"""Opt-in public binary gateway with per-observation challenge echoes.

Trusted evaluator only. No actor authentication, sandbox or live attestation.
The historical gateway and task formats remain unchanged.
"""
import json
import os
import pathlib
import secrets
import stat
import subprocess
import sys
import time

import binary_gateway as base

TOKEN=16
MAX_ACTIONS=8
MAX_TRACE=2*TOKEN*(MAX_ACTIONS+1)
MAX_PLAN=base.MAX_PLAN+1024
MAX_RECEIPT=base.MAX_RECEIPT+4096

def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def load(raw):
    if len(raw)>MAX_PLAN:raise ValueError("challenge plan size")
    p=base.strict.strict_json(raw)
    if type(p) is not dict or p.keys()!={"schema","kind","gateway"} or not base.strict.exact(
            {"schema":p["schema"],"kind":p["kind"]},{"schema":1,"kind":"public-binary-challenge"}):
        raise ValueError("challenge plan schema")
    return base.load(encode(p["gateway"]))

def hashes(p,exe):
    return {**base.component_hashes(p,exe),
            pathlib.Path(__file__).name:base.opaque.sha(pathlib.Path(__file__).read_bytes())}

def exchange(exe,p,reader,writer):
    endpoints=[os.fstat(fd) for fd in (reader,writer)]
    if (any(not stat.S_ISFIFO(s.st_mode) for s in endpoints)
            or (endpoints[0].st_dev,endpoints[0].st_ino)==(endpoints[1].st_dev,endpoints[1].st_ino)):
        raise ValueError("separate FIFO pipes required")
    _,keys,initial,reply,_,_=base.ADAPTERS[p["family"]]
    start=time.monotonic_ns();pipes=base.Pipes(start/1e9+p["wall_ms"]/1000)
    old={fd:os.get_blocking(fd) for fd in (reader,writer)}
    child=None;actions=b"";observations=b"";trace=b"";seen=set()
    try:
        for fd in old:os.set_blocking(fd,False)
        child=subprocess.Popen([str(exe),"1",*(str(p["task"][k]) for k in keys)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
        er=child.stdout.fileno();ew=child.stdin.fileno()
        os.set_blocking(er,False);os.set_blocking(ew,False)
        size=initial
        while True:
            want,terminal=base.prediction(p,actions)
            if len(observations)+size>p["observation_bytes_cap"]:
                raise ValueError("observation quota")
            actual=pipes.receive(er,size);observations+=actual
            if observations!=want:raise ValueError("evaluator response mismatch")
            if terminal:
                child.stdin.close()
                pipes.eof(er)
                if child.wait(timeout=pipes.left())!=0:raise ValueError("invalid evaluator exit")
            else:
                pipes.reject_pending(er)
            # Generate only after verifying this observation. No nonce is
            # passed to the task process; the adapter is transport-only.
            token=secrets.token_bytes(TOKEN)
            if token in seen or len(seen)>=MAX_ACTIONS+1:
                raise ValueError("challenge reuse or count")
            seen.add(token)
            # Raw observation, one control byte, then challenge. The echo
            # is required even at terminal, before receipt publication.
            pipes.send(writer,actual+bytes((int(terminal),))+token,reader)
            echo=pipes.receive(reader,TOKEN,None if terminal else er)
            if echo!=token:raise ValueError("challenge mismatch")
            trace+=token+echo
            if terminal:
                # Exactly one terminal echo, then client write EOF. Reject
                # trailing client data and wait within the original deadline.
                pipes.eof(reader)
                elapsed=time.monotonic_ns()-start
                if elapsed>p["wall_ms"]*1000000:raise TimeoutError("exchange deadline")
                return actions,observations,trace,elapsed
            a=base.action_frame(p,pipes,reader,er)
            if len(actions)+len(a)>p["action_bytes_cap"]:raise ValueError("action quota")
            pipes.reject_pending(reader)
            next_obs,_=base.prediction(p,actions+a)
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

def receipt(p,raw,exe,actions,observations,trace,elapsed):
    # Existing deterministic task replay, without claiming that it
    # independently proves timing or the origin of recorded challenges.
    inner=base.make_receipt(p,encode(p),exe,actions,observations,elapsed)
    rounds=inner["resources"]["action_count"]+1
    if not 1<=rounds<=MAX_ACTIONS+1 or len(trace)!=2*TOKEN*rounds:
        raise ValueError("challenge transcript length")
    seen=set()
    for i in range(rounds):
        sent=trace[2*TOKEN*i:2*TOKEN*i+TOKEN]
        echoed=trace[2*TOKEN*i+TOKEN:2*TOKEN*(i+1)]
        if sent in seen or sent!=echoed:raise ValueError("invalid challenge transcript")
        seen.add(sent)
    return {"schema":1,"kind":"public-binary-challenge-receipt","official":False,
            "plan_sha256":base.opaque.sha(raw),"component_sha256":hashes(p,exe),
            "challenge_sha256":base.opaque.sha(trace),"gateway_receipt":inner,
            "transport":{"rounds":rounds,"challenge_bytes":TOKEN,
                         "client_bytes":len(actions)+TOKEN*rounds,
                         "evaluator_to_client_bytes":len(observations)+(TOKEN+1)*rounds}}

def run(exe,plan,out,reader,writer):
    raw=base.opaque.limited(plan,MAX_PLAN);p=load(raw)
    exe=pathlib.Path(exe).resolve(strict=True);before=hashes(p,exe)
    out=pathlib.Path(out);out.mkdir(mode=0o700,exist_ok=False)
    (out/"plan.json").write_bytes(raw)
    actions,obs,trace,elapsed=exchange(exe,p,reader,writer)
    if before!=hashes(p,exe) or raw!=base.opaque.limited(plan,MAX_PLAN):
        raise ValueError("trusted input changed")
    result=receipt(p,raw,exe,actions,obs,trace,elapsed)
    for name,data in (("actions.bin",actions),("observations.bin",obs),("challenges.bin",trace)):
        (out/name).write_bytes(data)
    tmp=out/"receipt.tmp"
    try:
        with tmp.open("xb") as f:
            f.write(encode(result)+b"\n");f.flush();os.fsync(f.fileno())
        os.replace(tmp,out/"receipt.json")
    finally:tmp.unlink(missing_ok=True)
    return result

def verify(out,plan,exe):
    out=pathlib.Path(out);raw=base.opaque.limited(plan,MAX_PLAN);p=load(raw)
    if base.opaque.limited(out/"plan.json",MAX_PLAN)!=raw:raise ValueError("plan mismatch")
    actual=base.strict.strict_json(base.opaque.limited(out/"receipt.json",MAX_RECEIPT))
    if type(actual) is not dict:raise ValueError("receipt shape")
    try:elapsed=actual["gateway_receipt"]["resources"]["exchange_wall_ns"]
    except (KeyError,TypeError):raise ValueError("receipt resources")
    want=receipt(p,raw,exe,base.opaque.limited(out/"actions.bin",p["action_bytes_cap"]),
        base.opaque.limited(out/"observations.bin",p["observation_bytes_cap"]),
        base.opaque.limited(out/"challenges.bin",MAX_TRACE),elapsed)
    if not base.strict.exact(actual,want):raise ValueError("receipt mismatch")
    return want

def main():
    if len(sys.argv)!=4:return 2
    try:run(*sys.argv[1:],sys.stdin.fileno(),sys.stdout.fileno())
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):return 2
    return 0
if __name__=="__main__":sys.exit(main())
