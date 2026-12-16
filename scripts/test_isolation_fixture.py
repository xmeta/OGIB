"""Real systemd/kernel isolation probes; fixed trusted code and synthetic files only.

The CI operator stages scripts in a fresh /run directory. This test never
launches arbitrary agent code or reads genuine credentials.
"""
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
import uuid
import time

import cgroup_fixture as cg
import born_client_run as born
import isolation_evidence as evidence

import client_gateway as gateway
import binary_isolation_evidence as binary_evidence
import binary_gateway as binary_gateway

STAGE=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
EXE=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
SCRIPTS=pathlib.Path(__file__).resolve().parent
MEASURED="--measured" in sys.argv
LAUNCHER=PARENT=None
if MEASURED:
    sys.argv.remove("--measured")
    LAUNCHER=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
    from test_cgroup_fixture import delegated_parent
    PARENT=delegated_parent()

BINARY_EXES={}
if "--binary" in sys.argv:
    if not MEASURED:raise ValueError("binary fixture requires delegated measured mode")
    sys.argv.remove("--binary")
    BINARY_EXES=dict(zip(binary_gateway.ADAPTERS,(pathlib.Path(sys.argv.pop(1)).resolve(strict=True) for _ in range(3))))

CHECKS={
    "distinct_nonroot_uid","no_new_privileges","no_capabilities","private_network_namespace",
    "ipv4_socket_denied","ipv6_socket_denied","unix_socket_denied","public_read","runtime_write",
    "private_read_denied","private_write_denied","symlink_read_denied","inaccessible_read_denied",
    "world_writable_file_denied","cgroup_readonly","cgroup_write_denied","other_uid_proc_denied",
}

def setup_stage():
    if (STAGE.parent!=pathlib.Path("/run") or not STAGE.name.startswith("ogib-isolation.")
            or STAGE.stat().st_uid!=os.getuid() or os.getuid()==0 or any(STAGE.iterdir())):
        raise RuntimeError("require fresh dedicated operator-owned stage")
    STAGE.chmod(0o755)
    for name in (binary_evidence.STAGED if BINARY_EXES else evidence.STAGED):
        shutil.copyfile(SCRIPTS/name,STAGE/name)
        (STAGE/name).chmod(0o644)
    for name,mode in (("public.txt",0o644),("synthetic-seed",0o600),
                      ("synthetic-receipt",0o600),("readonly-sentinel",0o666)):
        (STAGE/name).write_bytes(b"public fixture")
        (STAGE/name).chmod(mode)
    (STAGE/"seed-link").symlink_to("synthetic-seed")
    (STAGE/"hidden").mkdir(mode=0o755)
    (STAGE/"hidden"/"public-mode").write_bytes(b"public fixture")
    (STAGE/"hidden"/"public-mode").chmod(0o644)

def service(mode):
    if mode not in ("probe","reference","zero","measured-reference","measured-zero","binary-opaque-goal-reference","binary-opaque-goal-zero","binary-bilateral-reference","binary-bilateral-zero","binary-civilization-reference","binary-civilization-zero"):raise ValueError("fixed fixture only")
    unit="ogib-iso-"+uuid.uuid4().hex[:16]
    props={
        "DynamicUser":"yes","NoNewPrivileges":"yes","CapabilityBoundingSet":"",
        "AmbientCapabilities":"","ProtectSystem":"strict","ProtectHome":"yes",
        "PrivateTmp":"yes","PrivateDevices":"yes","PrivateIPC":"yes",
        "PrivateNetwork":"yes","SystemCallFilter":"~socket",
        "SystemCallErrorNumber":"EPERM",
        "SystemCallArchitectures":"native","RestrictNamespaces":"yes",
        "ProtectControlGroups":"yes","ProtectKernelTunables":"yes",
        "ProtectKernelModules":"yes","ProtectKernelLogs":"yes","ProtectProc":"invisible",
        "RestrictSUIDSGID":"yes","InaccessiblePaths":str(STAGE/"hidden"),
        "ReadOnlyPaths":str(STAGE),
        "RuntimeDirectory":unit,"RuntimeDirectoryMode":"0700","UMask":"0077",
        "WorkingDirectory":str(STAGE),"RuntimeMaxSec":"5s","TimeoutStopSec":"2s",
        "KillMode":"control-group","MemoryMax":"64M","MemorySwapMax":"0",
        "TasksMax":"4","CPUQuota":"100%","CPUAccounting":"yes","MemoryAccounting":"yes",
        "TasksAccounting":"yes",
    }
    args=["sudo","-n","systemd-run","--quiet","--wait","--pipe","--collect",
          "--service-type=exec","--unit="+unit]
    args+=["--property="+k+"="+v for k,v in props.items()]
    args+=["/usr/bin/python3","-I",str(STAGE/"isolation_probe.py"),mode,str(STAGE),
           str(os.getuid()),str(os.getpid()),os.readlink("/proc/self/ns/net")]
    return unit+".service",args

def stop(unit):
    # Only the fresh transient unit allocated by this test, never other units.
    result=subprocess.run(["sudo","-n","systemctl","stop",unit],capture_output=True,timeout=8,check=False)
    # A collected unit may already be absent. Require actual inactive state,
    # not the stop command return code alone.
    stopped=inactive(unit)
    print("fixture cleanup:",json.dumps({"unit":unit,"stop_rc":result.returncode,
          "inactive":stopped}),flush=True)
    if not stopped:
        raise RuntimeError("fixture service termination unconfirmed: "+unit)

def inactive(unit):
    r=subprocess.run(["sudo","-n","systemctl","is-active",unit],capture_output=True,timeout=5)
    return r.returncode in (3,4) and r.stdout.strip() in (b"inactive",b"unknown",b"failed")

def plan(domain,budget):
    return {"schema":1,"run_id":"isolated-public-fixture","repeat":0,"domain":domain,"seed":"42",
            "budget":budget,"source_revision":"a"*40,"system_id":"fixed-systemd-fixture",
            "wall_ms":10000,"request_cap":10,"request_bytes_cap":1280,"response_bytes_cap":16384}

def worker_group(unit):
    if not evidence.valid_unit(unit):
        raise ValueError("unexpected unit identity")
    result=subprocess.run(["sudo","-n","systemctl","show",unit,
        "--property=ControlGroup","--property=MainPID","--property=ActiveState"],
        capture_output=True,timeout=3,check=True)
    props=dict(row.split("=",1) for row in result.stdout.decode("ascii").splitlines())
    expected="/system.slice/"+unit
    if props["ControlGroup"]!=expected or props["ActiveState"]!="active":
        raise RuntimeError("worker service not in expected active cgroup")
    group=cg.ROOT/expected.lstrip("/")
    pid=int(props["MainPID"])
    if pid<=0 or (group/"cgroup.procs").read_text().split()!=[str(pid)] or not cg.populated(group):
        raise RuntimeError("unexpected worker membership")
    return group,pid

def snapshot(unit,log,deadline):
    # Self-reported fixed-client checks, not independent attestation.
    while True:
        raw=gateway.read_limited(log,16384)
        markers=[x.removeprefix(b"OGIB_TERMINAL ") for x in raw.split(b"\n")[:-1]
                 if x.startswith(b"OGIB_TERMINAL ")]
        if markers:break
        if time.monotonic()>=deadline:raise TimeoutError("terminal marker missing")
        time.sleep(.01)
    if len(markers)!=1:raise RuntimeError("duplicate terminal marker")
    checks=gateway.contract.strict_json(markers[0])
    group,pid=worker_group(unit)
    cpu_quota,cpu_period=map(int,(group/"cpu.max").read_text().split())
    sample={"unit":unit,"main_pid":pid,"checks":checks,"scope":"worker-through-terminal-sample",
        "cpu_quota_usec":cpu_quota,"cpu_period_usec":cpu_period,
        "memory_max_bytes":cg.integer(group,"memory.max"),
        "swap_max_bytes":cg.integer(group,"memory.swap.max"),"pids_max":cg.integer(group,"pids.max"),
        "cpu_usec":cg.counters(group,"cpu.stat")["usage_usec"],
        "memory_peak_bytes":cg.integer(group,"memory.peak"),
        "oom_kills":cg.counters(group,"memory.events")["oom_kill"],
        "pids_max_events":cg.counters(group,"pids.events")["max"]}
    evidence.validate_sample(sample)
    return sample

def measured_run(src,out,mode,*,v2=False,binary_exe=None):
    # Separate dedicated gateway cgroup from #30; restricted worker runs
    # as a distinct transient service. Never launch arbitrary agent code.
    out.mkdir(mode=0o700)
    original=gateway.read_limited(src,gateway.MAX_PLAN)
    binary=binary_exe is not None
    exe=binary_exe if binary else EXE
    if binary and not v2:raise ValueError("binary fixture requires attempt binding")
    p=binary_gateway.load(original) if binary else None
    def component_hashes():
        return binary_evidence.components(LAUNCHER,p,exe) if binary else evidence.components(LAUNCHER)
    staged=binary_evidence.STAGED if binary else evidence.STAGED
    hashes=component_hashes()
    for name in staged:
        if evidence.sha(STAGE/name)!=hashes[name]:raise RuntimeError("staged code mismatch")
    unit,args=service(mode if binary else "measured-"+mode)
    worker=judge=group=sample=None
    failure=None
    expected_manifest=None
    effective=src
    cleanup={"service_inactive":False,"worker_group_empty_or_absent":False,
             "worker_reaped":False,"judge":None,"errors":[]}
    worker_log=out/"worker.stderr";judge_log=out/"judge.stderr"
    try:
        group=cg.prepare(PARENT,evidence.JUDGE_LIMITS)
        if v2:
            verifier=binary_evidence if binary else evidence
            expected_manifest=verifier.manifest(src,exe,LAUNCHER,mode,unit,str(group),uuid.uuid4().hex)
            born.atomic_json(out/"manifest.json",expected_manifest)
            effective=out/"attempt-plan.json"
            with effective.open("xb") as stream:
                stream.write(verifier.attempt_plan(src,expected_manifest))
        with worker_log.open("wb") as we,judge_log.open("wb") as je:
            worker=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                    stderr=we,bufsize=0)
            judge=subprocess.Popen([str(LAUNCHER),str(group),"binary-gateway" if binary else "gateway",str(exe),str(effective),
                str(out/"gateway")],cwd=SCRIPTS.parent,stdin=worker.stdout,stdout=worker.stdin,
                stderr=je,close_fds=True)
        worker.stdout.close()
        if judge.wait(timeout=12)!=0:raise RuntimeError("gateway failed")
        sample=snapshot(unit,worker_log,time.monotonic()+2)
        worker.stdin.close()
        if worker.wait(timeout=6)!=0:raise RuntimeError("worker failed")
    except BaseException as exc:
        failure=exc
    finally:
        def attempt(name,fn):
            try:return fn()
            except Exception as exc:
                cleanup["errors"].append(name+": "+type(exc).__name__+": "+str(exc))
                return None
        if worker is not None:
            attempt("close worker stdin",worker.stdin.close)
            attempt("close worker stdout",worker.stdout.close)
        attempt("stop worker service",lambda:stop(unit))
        cleanup["service_inactive"]=attempt("confirm inactive",lambda:inactive(unit)) is True
        def reap():
            if worker is None:return True
            if worker.poll() is None:worker.kill()
            worker.wait(timeout=3)
            return True
        cleanup["worker_reaped"]=attempt("reap worker launcher",reap) is True
        def empty():
            path=cg.ROOT/"system.slice"/unit
            try:return not cg.populated(path)
            except FileNotFoundError:return not path.exists()
        cleanup["worker_group_empty_or_absent"]=attempt("worker group check",empty) is True
        if group is not None:
            cleanup["judge"]=attempt("judge group cleanup",lambda:born.cleanup_group(group,judge))
        cleanup["sentinels_unchanged"]=attempt("sentinel check",lambda:all(
            (STAGE/name).read_bytes()==b"public fixture"
            for name in ("synthetic-seed","synthetic-receipt","readonly-sentinel","hidden/public-mode"))) is True
        born.atomic_json(out/"cleanup.json",cleanup)
        if v2:
            born.atomic_json(out/"failure.json",{"schema":2,
                "attempt_id":None if expected_manifest is None else expected_manifest["attempt_id"],
                "primary_error":None if failure is None else type(failure).__name__+": "+str(failure)})
    if failure is not None:raise RuntimeError("invalid measured fixture") from failure
    evidence.validate_cleanup(cleanup)
    if worker.returncode!=0 or judge.returncode!=0:raise RuntimeError("nonzero process exit")
    if original!=gateway.read_limited(src,gateway.MAX_PLAN) or hashes!=component_hashes():
        raise RuntimeError("trusted input changed")
    for name in staged:
        if evidence.sha(STAGE/name)!=hashes[name]:raise RuntimeError("staged code changed")
    born.atomic_json(out/"isolation.json",sample)
    if binary:
        record=binary_evidence.expected(out,src,exe,LAUNCHER,mode,expected_manifest)
        born.atomic_json(out/"binary-attempt.json",record)
        return expected_manifest,record
    record=evidence.expected_record(out,effective,EXE,LAUNCHER,mode)
    born.atomic_json(out/"combined.json",record)
    if v2:
        born.atomic_json(out/"isolation-v2.json",evidence.envelope(expected_manifest,"isolation",sample))
        born.atomic_json(out/"cleanup-v2.json",evidence.envelope(expected_manifest,"cleanup",cleanup))
        final=evidence.expected_v2(out,src,EXE,LAUNCHER,mode,expected_manifest)
        born.atomic_json(out/"attempt.json",final)
        return expected_manifest,final
    return record

class Tests(unittest.TestCase):
    def assert_unchanged(self):
        for path in ("synthetic-seed","synthetic-receipt","readonly-sentinel","hidden/public-mode"):
            self.assertEqual((STAGE/path).read_bytes(),b"public fixture")
    def test_real_boundary_with_host_positive_controls(self):
        # Ensure denial is not explained by nonexistent files or missing sockets.
        for path in ("synthetic-seed","synthetic-receipt","seed-link","hidden/public-mode","readonly-sentinel"):
            with (STAGE/path).open("rb") as f:self.assertEqual(f.read(),b"public fixture")
        for path in ("synthetic-receipt","readonly-sentinel"):
            fd=os.open(STAGE/path,os.O_WRONLY);os.close(fd)
        self.assertEqual((STAGE/"readonly-sentinel").stat().st_mode & 0o777,0o666)
        self.assertFalse(os.statvfs(STAGE/"readonly-sentinel").f_flag & os.ST_RDONLY)
        for family in (socket.AF_INET,socket.AF_INET6,socket.AF_UNIX):
            with socket.socket(family,socket.SOCK_STREAM):pass
        unit,args=service("probe")
        try:
            result=subprocess.run(args,capture_output=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr.decode(errors="replace"))
            checks=json.loads(result.stdout)
            self.assertEqual(set(checks),CHECKS)
            self.assertTrue(all(value is True for value in checks.values()),checks)
            self.assertTrue(inactive(unit))
            self.assert_unchanged()
            print("actual boundary checks:",json.dumps(checks,sort_keys=True),flush=True)
            print(result.stderr.decode(errors="replace")[:4096],flush=True)
        finally:
            stop(unit)
    @unittest.skipUnless(MEASURED,"explicit delegated measured fixture required")
    def test_measured_gateway(self):
        for domain,budget,mode,want in [
            ("abstract",1,"reference","passed"),("causal",3,"reference","passed"),
            ("memory",5,"reference","passed"),("engineering",1,"reference","passed"),
            ("abstract",1,"zero","failed"),("causal",2,"reference","exhausted")]:
            with self.subTest(domain=domain,mode=mode),tempfile.TemporaryDirectory() as td:
                root=pathlib.Path(td);src=root/"plan.json";out=root/"result"
                src.write_text(json.dumps(plan(domain,budget)))
                result=measured_run(src,out,mode)
                self.assertEqual(result["status"],want)
                self.assertEqual(evidence.verify(out,src,EXE,LAUNCHER,mode),result)
                self.assertFalse(list(PARENT.glob("ogib-fixture-*")))
                print("combined fixture:",json.dumps(result,sort_keys=True),flush=True)
                for file,key,value in [
                    ("isolation.json","memory_max_bytes",1),
                    ("isolation.json","cpu_usec",True),
                    ("isolation.json","checks",{}),
                    ("cleanup.json","worker_group_empty_or_absent",False)]:
                    path=out/file;raw=path.read_bytes();bad=json.loads(raw);bad[key]=value
                    born.atomic_json(path,bad)
                    forged=dict(result)
                    forged["isolation_sha256" if file=="isolation.json" else "cleanup_sha256"]=evidence.sha(path)
                    born.atomic_json(out/"combined.json",forged)
                    with self.assertRaises(ValueError):evidence.verify(out,src,EXE,LAUNCHER,mode)
                    path.write_bytes(raw);born.atomic_json(out/"combined.json",result)
                bad=dict(result);bad["policy"]="zero" if mode=="reference" else "reference"
                born.atomic_json(out/"combined.json",bad)
                with self.assertRaises(ValueError):evidence.verify(out,src,EXE,LAUNCHER,mode)
    @unittest.skipUnless(MEASURED,"explicit delegated measured fixture required")
    def test_attempt_binding_and_failure(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json";src.write_text(json.dumps(plan("causal",3)))
            a,b=root/"a",root/"b"
            ma,ra=measured_run(src,a,"reference",v2=True)
            mb,rb=measured_run(src,b,"reference",v2=True)
            self.assertNotEqual(ma["attempt_id"],mb["attempt_id"])
            self.assertEqual(evidence.verify_v2(a,src,EXE,LAUNCHER,"reference",ma),ra)
            self.assertEqual(evidence.verify_v2(b,src,EXE,LAUNCHER,"reference",mb),rb)
            with self.assertRaises(ValueError):
                evidence.verify_v2(a,src,EXE,LAUNCHER,"reference",mb)
            for name in ("isolation-v2.json","cleanup-v2.json","manifest.json","attempt-plan.json",
                         "gateway/receipt.json","gateway/plan.json","failure.json"):
                path=a/name;original=path.read_bytes()
                path.write_bytes((b/name).read_bytes())
                with self.assertRaises(ValueError):
                    evidence.verify_v2(a,src,EXE,LAUNCHER,"reference",ma)
                path.write_bytes(original)
            for name,kind,legacy in (("isolation-v2.json","isolation","isolation.json"),
                                      ("cleanup-v2.json","cleanup","cleanup.json")):
                path=a/name;old=path.read_bytes();old_legacy=(a/legacy).read_bytes()
                other=json.loads((b/name).read_bytes())["payload"]
                born.atomic_json(path,evidence.envelope(ma,kind,other))
                born.atomic_json(a/legacy,other)
                with self.assertRaises(ValueError):
                    evidence.expected_v2(a,src,EXE,LAUNCHER,"reference",ma)
                path.write_bytes(old);(a/legacy).write_bytes(old_legacy)
            # Even a complete gateway from the other run has the wrong
            # effective plan; the outer hash is not the only check.
            shutil.copytree(a/"gateway",a/"saved")
            shutil.rmtree(a/"gateway")
            shutil.copytree(b/"gateway",a/"gateway")
            with self.assertRaises(ValueError):
                evidence.expected_v2(a,src,EXE,LAUNCHER,"reference",ma)
            shutil.rmtree(a/"gateway");(a/"saved").rename(a/"gateway")
            self.assertEqual(evidence.verify_v2(a,src,EXE,LAUNCHER,"reference",ma),ra)
            from unittest.mock import patch
            failed=root/"failed"
            with patch(__name__+".snapshot",side_effect=OSError("injected sample failure")):
                with self.assertRaisesRegex(RuntimeError,"invalid measured fixture"):
                    measured_run(src,failed,"reference",v2=True)
            self.assertFalse((failed/"attempt.json").exists())
            self.assertFalse((failed/"combined.json").exists())
            cleanup=json.loads((failed/"cleanup.json").read_bytes())
            evidence.validate_cleanup(cleanup)
            self.assertIn("injected sample failure",json.loads((failed/"failure.json").read_bytes())["primary_error"])
            self.assertFalse(list(PARENT.glob("ogib-fixture-*")))
    @unittest.skipUnless(BINARY_EXES,"explicit delegated binary fixture required")
    def test_measured_binary_gateway(self):
        def binary_plan(family,blocked=False):
            task={"schema":1,"run_id":"isolated-binary","source_revision":"a"*40}
            if family=="opaque-goal":task.update(permutation=5,start=2,goal=1,condition=int(blocked))
            elif family=="bilateral":task.update(mapping=7,local=3,remote=2,channel=int(blocked),budget=5)
            else:task.update(law=1,port=1,mapping=7,channel=int(blocked),disclosed=0,budget=6)
            _,_,_,_,a,o=binary_gateway.ADAPTERS[family]
            return {"schema":1,"family":family,"task":task,"wall_ms":4000,
                    "action_bytes_cap":a,"observation_bytes_cap":o}
        for family,exe in BINARY_EXES.items():
            with self.subTest(family=family),tempfile.TemporaryDirectory() as td:
                root=pathlib.Path(td);src=root/"plan.json"
                p=binary_plan(family);src.write_text(json.dumps(p))
                mode="binary-"+family+"-reference"
                a,b=root/"a",root/"b"
                ma,ra=measured_run(src,a,mode,v2=True,binary_exe=exe)
                mb,rb=measured_run(src,b,mode,v2=True,binary_exe=exe)
                self.assertTrue(ra["passed"] and rb["passed"])
                self.assertEqual(binary_evidence.verify(a,src,exe,LAUNCHER,mode,ma),ra)
                self.assertEqual(binary_evidence.verify(b,src,exe,LAUNCHER,mode,mb),rb)
                with self.assertRaises(ValueError):binary_evidence.verify(a,src,exe,LAUNCHER,mode,mb)
                for name in ("isolation.json","cleanup.json","gateway/receipt.json","failure.json"):
                    path=a/name;old=path.read_bytes();path.write_bytes((b/name).read_bytes())
                    # Recompute the outer hash as well, so rejection is not
                    # merely caused by a stale digest.
                    field={"isolation.json":"isolation_sha256","cleanup.json":"cleanup_sha256",
                           "gateway/receipt.json":"gateway_receipt_sha256","failure.json":"failure_sha256"}[name]
                    forged=dict(ra);forged[field]=evidence.sha(path)
                    born.atomic_json(a/"binary-attempt.json",forged)
                    with self.assertRaises(ValueError):binary_evidence.verify(a,src,exe,LAUNCHER,mode,ma)
                    path.write_bytes(old);born.atomic_json(a/"binary-attempt.json",ra)
                zero="binary-"+family+"-zero"
                mz,rz=measured_run(src,root/"zero",zero,v2=True,binary_exe=exe)
                self.assertFalse(rz["passed"])
                self.assertEqual(binary_evidence.verify(root/"zero",src,exe,LAUNCHER,zero,mz),rz)
                src.write_text(json.dumps(binary_plan(family,True)))
                mc,rc=measured_run(src,root/"blocked",mode,v2=True,binary_exe=exe)
                self.assertFalse(rc["passed"])
                self.assertEqual(binary_evidence.verify(root/"blocked",src,exe,LAUNCHER,mode,mc),rc)
                # Actual gateway quota failure; the client and evaluator
                # must still be recovered, and no combined receipt emitted.
                p["action_bytes_cap"]=0;src.write_text(json.dumps(p))
                failed=root/"failed"
                with self.assertRaisesRegex(RuntimeError,"invalid measured fixture"):
                    measured_run(src,failed,mode,v2=True,binary_exe=exe)
                self.assertFalse((failed/"binary-attempt.json").exists())
                self.assertFalse((failed/"gateway/receipt.json").exists())
                evidence.validate_cleanup(json.loads((failed/"cleanup.json").read_bytes()))
                self.assertIn("gateway failed",json.loads((failed/"failure.json").read_bytes())["primary_error"])
                self.assertFalse(list(PARENT.glob("ogib-fixture-*")))
                print("measured binary fixture:",family,"worker CPU/memory",
                      ra["worker_cpu_usec"],ra["worker_memory_peak_bytes"],
                      "judge CPU/memory",ra["judge_cpu_usec"],ra["judge_memory_peak_bytes"],flush=True)
    @unittest.skipUnless(BINARY_EXES,"explicit delegated binary fixture required")
    def test_measured_binary_budget_boundaries(self):
        # All legal budgets, both fixed policies, both law-disclosure
        # conditions. Expected completion is derived from the known number
        # of steps in the reference policy, not the terminal helper.
        cases=(("bilateral",0,5),("civilization",0,6),("civilization",1,5))
        for family,disclosed,needed in cases:
            exe=BINARY_EXES[family]
            for policy in ("reference","zero"):
                mode="binary-"+family+"-"+policy
                for budget in range(9):
                    with self.subTest(family=family,disclosed=disclosed,policy=policy,budget=budget),tempfile.TemporaryDirectory() as td:
                        root=pathlib.Path(td);src=root/"plan.json";out=root/"result"
                        task={"schema":1,"run_id":"binary-budget-boundary","source_revision":"a"*40,"budget":budget}
                        if family=="bilateral":task.update(mapping=7,local=3,remote=2,channel=0)
                        else:task.update(law=1,port=1,mapping=7,channel=0,disclosed=disclosed)
                        _,_,initial,reply,a,o=binary_gateway.ADAPTERS[family]
                        p={"schema":1,"family":family,"task":task,"wall_ms":4000,
                            "action_bytes_cap":a,"observation_bytes_cap":o}
                        src.write_text(json.dumps(p))
                        manifest,result=measured_run(src,out,mode,v2=True,binary_exe=exe)
                        passed=policy=="reference" and budget>=needed
                        count=min(budget,needed) if policy=="reference" else budget
                        self.assertIs(result["passed"],passed)
                        self.assertEqual(binary_evidence.verify(out,src,exe,LAUNCHER,mode,manifest),result)
                        effective=out/"attempt-plan.json"
                        receipt=binary_gateway.verify(out/"gateway",effective,exe)
                        self.assertEqual(receipt["resources"]["action_count"],count)
                        status="exhausted" if not passed else ("passed" if family=="bilateral" else "completed")
                        self.assertEqual(receipt["task_receipt"]["result"]["status"],status)
                        raw=(out/"gateway/observations.bin").read_bytes()
                        self.assertEqual(len(raw),initial+reply*count)
                        # Explicit wire-layout assertions, independent of the
                        # fixed policy's terminal() implementation.
                        self.assertEqual(raw[initial-1],int(budget==0))
                        for i in range(count):
                            frame=raw[initial+i*reply:initial+(i+1)*reply]
                            self.assertEqual(frame[-1 if family=="bilateral" else -2],int(i+1==count))
                        evidence.validate_cleanup(json.loads((out/"cleanup.json").read_bytes()))
                        self.assertFalse(list(PARENT.glob("ogib-fixture-*")))
        print("measured binary budget boundaries: 54 cases",flush=True)
    def test_actual_gateway(self):
        for domain,budget,mode,want in [
            ("abstract",1,"reference","passed"),("causal",3,"reference","passed"),
            ("memory",5,"reference","passed"),("engineering",1,"reference","passed"),
            ("abstract",1,"zero","failed"),("causal",2,"reference","exhausted")]:
            with self.subTest(domain=domain,mode=mode,status=want),tempfile.TemporaryDirectory() as td:
                root=pathlib.Path(td);src=root/"plan.json";out=root/"result"
                worker_log=root/"worker.stderr";judge_log=root/"judge.stderr"
                src.write_text(json.dumps(plan(domain,budget)))
                unit,args=service(mode)
                worker=judge=None
                try:
                    with worker_log.open("wb") as we, judge_log.open("wb") as je:
                        worker=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                                stderr=we,bufsize=0)
                        judge=subprocess.Popen([sys.executable,str(SCRIPTS/"client_gateway.py"),
                            str(EXE),str(src),str(out)],stdin=worker.stdout,stdout=worker.stdin,
                            stderr=je,close_fds=True)
                    worker.stdout.close();worker.stdin.close()
                    judge_rc=judge.wait(timeout=15)
                    worker_rc=worker.wait(timeout=15)
                    def log(path):
                        with path.open("rb") as f:return f.read(4096).decode(errors="replace")
                    self.assertEqual((judge_rc,worker_rc),(0,0),
                        "gateway: "+log(judge_log)+"; worker: "+log(worker_log))
                    self.assertTrue(inactive(unit))
                    self.assertEqual(gateway.verify(out,src,EXE)["status"],want)
                    self.assert_unchanged()
                finally:
                    try:
                        stop(unit)
                    finally:
                        for process in (worker,judge):
                            if process is not None:
                                if process.poll() is None:process.kill()
                                process.wait(timeout=5)
                        if worker is not None:
                            worker.stdout.close();worker.stdin.close()

if __name__=="__main__":
    setup_stage()
    unittest.main()
