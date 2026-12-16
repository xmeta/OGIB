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

import client_gateway as gateway

STAGE=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
EXE=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
SCRIPTS=pathlib.Path(__file__).resolve().parent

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
    for name in ("isolation_probe.py","born_client_policy.py","live_policies.py"):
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
    if mode not in ("probe","reference","zero"):raise ValueError("fixed fixture only")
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
        "TasksMax":"4","CPUQuota":"100%",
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
