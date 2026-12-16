"""Connect a fixed client born in a cgroup to the trusted public gateway.

Separate diagnostic record; existing gateway receipt semantics unchanged.
No arbitrary agent executable, no isolation or authenticated resource evidence.
"""
import dataclasses
import json
import os
import pathlib
import subprocess
import sys
import time
import hashlib

import cgroup_fixture as cg
import client_gateway as gateway

ROOT=pathlib.Path(__file__).resolve().parent.parent

def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()

def run(parent,launcher,evaluator,plan_path,output,policy,limits=cg.Limits(wall_ms=4000,cpu_usec=1000000)):
    if policy not in ("reference","zero","stall"):
        raise ValueError("unknown fixed policy")
    # Both binaries are operator-supplied trusted build outputs. No agent code.
    raw=gateway.read_limited(plan_path,gateway.MAX_PLAN)
    plan=gateway.load_plan(raw)
    limits.check()
    launcher=pathlib.Path(launcher).resolve(strict=True)
    evaluator=pathlib.Path(evaluator).resolve(strict=True)
    plan_path=pathlib.Path(plan_path).resolve(strict=True)
    output=pathlib.Path(output).resolve()
    components=[launcher,ROOT/"scripts/born_client_policy.py",ROOT/"scripts/live_policies.py",
                pathlib.Path(__file__),pathlib.Path(cg.__file__)]
    hashes={p.name:sha(p) for p in components}
    output.mkdir(mode=0o700,exist_ok=False)
    group=cg.prepare(parent,limits)
    worker=judge=None
    reason="exit"
    start=time.monotonic_ns()
    try:
        # Two anonymous pipes: worker requests -> gateway; gateway responses -> worker.
        # The launcher remains outside the worker group; clone3 child is born inside.
        a,b=os.pipe()
        try:
            c,d=os.pipe()
            try:
                worker=subprocess.Popen([str(launcher),str(group),policy],cwd=ROOT,
                    stdin=c,stdout=b,stderr=subprocess.DEVNULL,close_fds=True)
                judge=subprocess.Popen([sys.executable,str(ROOT/"scripts/client_gateway.py"),
                    str(evaluator),str(plan_path),str(output/"gateway")],
                    stdin=a,stdout=d,stderr=subprocess.DEVNULL,close_fds=True)
            finally:
                os.close(c);os.close(d)
        finally:
            os.close(a);os.close(b)
        while True:
            if cg.counters(group,"cpu.stat")["usage_usec"]>=limits.cpu_usec:
                reason="cpu_budget";break
            if time.monotonic_ns()-start>=limits.wall_ms*1000000:
                reason="wall_budget";break
            if worker.poll() is not None and judge.poll() is not None:
                if cg.populated(group):reason="residual_descendants"
                break
            time.sleep(.005)
    finally:
        # Kill only dedicated worker cgroup, then reap its trusted launcher.
        # Keep cleanup independent of gateway success and never publish on error.
        try:
            cg.write(group,"cgroup.kill",1)
            if worker is not None:
                try:worker.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    worker.kill();worker.wait(timeout=3)
                    raise RuntimeError("launcher did not reap")
        finally:
            if judge is not None:
                # Gateway has its own shorter deadline and direct evaluator cleanup.
                # Do not publish evidence if the gateway does not return normally.
                try:judge.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    judge.kill();judge.wait(timeout=3)
                    raise RuntimeError("gateway cleanup unverified")
            deadline=time.monotonic()+3
            while cg.populated(group):
                if time.monotonic()>=deadline:raise RuntimeError("worker group still populated")
                time.sleep(.01)
            cpu=cg.counters(group,"cpu.stat")["usage_usec"]
            peak=cg.integer(group,"memory.peak")
            oom=cg.counters(group,"memory.events")["oom_kill"]
            pids=cg.counters(group,"pids.events")["max"]
            group.rmdir()
    elapsed=time.monotonic_ns()-start
    if cpu>=limits.cpu_usec and reason=="exit":reason="cpu_budget"
    if oom and reason=="exit":reason="memory_oom"
    if pids and reason=="exit":reason="pids_denied"
    if reason!="exit" or worker.returncode!=0 or judge.returncode!=0:
        raise RuntimeError(f"invalid supervised fixture: {reason}, worker={worker.returncode}, gateway={judge.returncode}")
    if cpu==0 or peak==0:
        raise RuntimeError("no observed worker-group resource use")
    if any(sha(p)!=hashes[p.name] for p in components):
        raise RuntimeError("trusted component changed")
    if gateway.read_limited(plan_path,gateway.MAX_PLAN)!=raw:
        raise RuntimeError("plan changed")
    receipt=gateway.verify(output/"gateway",plan_path,evaluator)
    record={"schema":1,"kind":"trusted-born-client-diagnostic","policy":policy,
            "scope":"worker-cgroup-only","gateway_receipt_sha256":sha(output/"gateway/receipt.json"),
            "component_sha256":hashes,"limits":dataclasses.asdict(limits),
            "status":receipt["status"],"worker_cpu_usec":cpu,"worker_memory_peak_bytes":peak,
            "oom_kills":oom,"pids_max_events":pids,"wall_ns_including_cleanup":elapsed,
            "empty_after_cleanup":True,"worker_returncode":0,"gateway_returncode":0}
    tmp=output/"supervision.json.tmp"
    try:
        with tmp.open("x",encoding="utf-8") as f:
            json.dump(record,f,sort_keys=True,allow_nan=False);f.write("\n")
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,output/"supervision.json")
    finally:
        tmp.unlink(missing_ok=True)
    return record
