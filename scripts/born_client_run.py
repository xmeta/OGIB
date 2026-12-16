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

def atomic_json(path,record):
    tmp=path.with_suffix(".json.tmp")
    try:
        with tmp.open("x",encoding="utf-8") as f:
            json.dump(record,f,sort_keys=True,allow_nan=False);f.write("\n")
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)

def cleanup_group(group,launcher):
    """Best-effort independent cleanup steps, preserving all failures.

    First stop existing descendants to allow normal launcher reap. Close the
    only trusted producer of new members, then kill again to cover late clone.
    Never remove a group unless observed empty; rmdir is the final kernel check.
    """
    record={"group":str(group),"errors":[],"launcher_reaped":launcher is None,
            "empty":False,"removed":False,"cpu_usec":None,"memory_peak_bytes":None,
            "oom_kills":None,"pids_max_events":None}
    def attempt(stage,fn):
        try:return True,fn()
        except Exception as exc:
            record["errors"].append({"stage":stage,"error":type(exc).__name__+": "+str(exc)})
            return False,None
    attempt("initial_kill",lambda:cg.write(group,"cgroup.kill",1))
    if launcher is not None:
        ok,_=attempt("launcher_wait",lambda:launcher.wait(timeout=1))
        if not ok:
            attempt("launcher_kill",launcher.kill)
            ok,_=attempt("launcher_reap",lambda:launcher.wait(timeout=2))
        record["launcher_reaped"]=ok
    # Mandatory second kill, even if wait/reap failed.
    attempt("final_kill",lambda:cg.write(group,"cgroup.kill",1))
    def wait_empty():
        deadline=time.monotonic()+3
        while cg.populated(group):
            if time.monotonic()>=deadline:raise RuntimeError("group still populated")
            time.sleep(.01)
        return True
    ok,_=attempt("empty_check",wait_empty)
    record["empty"]=ok
    if ok:
        for key,fn in (
            ("cpu_usec",lambda:cg.counters(group,"cpu.stat")["usage_usec"]),
            ("memory_peak_bytes",lambda:cg.integer(group,"memory.peak")),
            ("oom_kills",lambda:cg.counters(group,"memory.events")["oom_kill"]),
            ("pids_max_events",lambda:cg.counters(group,"pids.events")["max"])):
            _,record[key]=attempt(key,fn)
        # Counter failures must not prevent removal of an empty group.
        record["removed"],_=attempt("remove",group.rmdir)
    return record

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
    group=judge_group=None
    worker=judge=None
    reason="exit"
    primary=None
    start=time.monotonic_ns()
    try:
        group=cg.prepare(parent,limits)
        # Separate evaluator lifecycle boundary, not part of worker budget.
        judge_group=cg.prepare(parent,cg.Limits(wall_ms=10000,cpu_usec=10000000,
            quota_usec=100000,memory_bytes=128*1024*1024,tasks=8))
        # Two anonymous pipes: worker requests -> gateway; gateway responses -> worker.
        # The launcher remains outside the worker group; clone3 child is born inside.
        a,b=os.pipe()
        try:
            c,d=os.pipe()
            try:
                worker=subprocess.Popen([str(launcher),str(group),policy],cwd=ROOT,
                    stdin=c,stdout=b,stderr=subprocess.DEVNULL,close_fds=True)
                judge=subprocess.Popen([str(launcher),str(judge_group),"gateway",
                    str(evaluator),str(plan_path),str(output/"gateway")],cwd=ROOT,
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
                if cg.populated(group) or cg.populated(judge_group):reason="residual_descendants"
                break
            time.sleep(.005)
    except BaseException as exc:
        primary=exc
    finally:
        # Each group is independently cleaned, even if the other failed.
        cleanup={}
        for name,target,process in (("worker",group,worker),("gateway",judge_group,judge)):
            if target is not None:
                try:
                    cleanup[name]=cleanup_group(target,process)
                except Exception as exc:
                    cleanup[name]={"group":str(target),"removed":False,
                        "errors":[{"stage":"cleanup","error":type(exc).__name__+": "+str(exc)}]}
        evidence={"schema":1,"kind":"trusted-born-client-cleanup","groups":cleanup,
                  "primary_error":None if primary is None else type(primary).__name__+": "+str(primary)}
        atomic_json(output/"cleanup.json",evidence)
    if primary is not None or len(cleanup)!=2 or any(
            x["errors"] or not x.get("removed") or not x.get("launcher_reaped") for x in cleanup.values()):
        raise RuntimeError("invalid supervised fixture: cleanup or execution failed; see cleanup.json") from primary
    cpu=cleanup["worker"]["cpu_usec"]
    peak=cleanup["worker"]["memory_peak_bytes"]
    oom=cleanup["worker"]["oom_kills"]
    pids=cleanup["worker"]["pids_max_events"]
    if cleanup["gateway"]["oom_kills"] or cleanup["gateway"]["pids_max_events"]:
        raise RuntimeError("invalid supervised fixture: evaluator group resource violation")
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
            "cleanup_sha256":sha(output/"cleanup.json"),
            "component_sha256":hashes,"limits":dataclasses.asdict(limits),
            "status":receipt["status"],"worker_cpu_usec":cpu,"worker_memory_peak_bytes":peak,
            "oom_kills":oom,"pids_max_events":pids,"wall_ns_including_cleanup":elapsed,
            "empty_after_cleanup":True,"worker_returncode":0,"gateway_returncode":0}
    atomic_json(output/"supervision.json",record)
    return record
