"""Linux cgroup v2 resource-control prototype for fixed trusted fixtures only.

Never accepts arbitrary executable, script or command. Requires an operator-
delegated cgroup subtree. Not an agent sandbox, authentication, or security gate.
"""
import dataclasses
import os
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT=pathlib.Path("/sys/fs/cgroup")
FIXTURES=("exit","cpu","sleep","descendant","pids","memory")

@dataclasses.dataclass(frozen=True)
class Limits:
    wall_ms:int=1500
    cpu_usec:int=200000
    quota_usec:int=50000
    memory_bytes:int=48*1024*1024
    tasks:int=4
    def check(self):
        for value,lo,hi in ((self.wall_ms,50,10000),(self.cpu_usec,1000,10000000),
                            (self.quota_usec,1000,100000),(self.memory_bytes,16*1024*1024,128*1024*1024),
                            (self.tasks,1,8)):
            if type(value) is not int or not lo<=value<=hi:
                raise ValueError("invalid fixture limit")

def numbers(raw):
    result={}
    for row in raw.splitlines():
        fields=row.split()
        if len(fields)!=2 or fields[0] in result or not fields[1].isascii() or not fields[1].isdigit():
            raise ValueError("invalid cgroup counter")
        result[fields[0]]=int(fields[1])
    return result

def counters(group,name):
    return numbers((group/name).read_text(encoding="ascii"))

def write(group,name,value):
    # Do not create regular files if a kernel interface is missing.
    path=group/name
    if not path.is_file():
        raise RuntimeError("missing cgroup interface: "+name)
    with path.open("w",encoding="ascii") as f:
        f.write(str(value))
        f.flush()

def integer(group,name):
    value=(group/name).read_text(encoding="ascii").strip()
    if not value.isascii() or not value.isdigit():
        raise ValueError("invalid cgroup integer")
    return int(value)

def populated(group):
    value=counters(group,"cgroup.events")["populated"]
    if value not in (0,1):
        raise ValueError("invalid populated")
    return bool(value)

def prepare(parent,limits):
    limits.check()
    parent=pathlib.Path(parent).resolve(strict=True)
    if ROOT not in parent.parents:
        raise ValueError("require dedicated non-root cgroup parent")
    if not {"cpu","memory","pids"}<=set((parent/"cgroup.subtree_control").read_text().split()):
        raise RuntimeError("delegated controllers unavailable")
    group=pathlib.Path(tempfile.mkdtemp(prefix="ogib-fixture-",dir=parent))
    try:
        required=("cgroup.kill","cgroup.events","cgroup.procs","cpu.max","cpu.stat",
                  "memory.max","memory.swap.max","memory.peak","memory.events",
                  "pids.max","pids.events")
        if not all((group/name).is_file() for name in required):
            raise RuntimeError("required cgroup interface unavailable")
        if populated(group):
            raise RuntimeError("fresh group unexpectedly populated")
        for name,value in (("cpu.max",f"{limits.quota_usec} 100000"),
                           ("memory.max",limits.memory_bytes),("memory.swap.max",0),
                           ("pids.max",limits.tasks)):
            write(group,name,value)
            if (group/name).read_text().strip()!=str(value):
                raise RuntimeError("limit readback mismatch: "+name)
        # Read mandatory counters before any process is launched.
        counters(group,"cpu.stat")["usage_usec"]
        counters(group,"memory.events")["oom_kill"]
        counters(group,"pids.events")["max"]
        integer(group,"memory.peak")
        return group
    except BaseException:
        group.rmdir()
        raise

def terminate(group,child):
    # A fresh dedicated cgroup is the only kill target. Never fall back
    # to killing a parent group or arbitrary PID. Always reap direct child.
    error=None
    try:
        write(group,"cgroup.kill",1)
    except BaseException as exc:
        error=exc
    if child is not None:
        try:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=3)
        finally:
            child.stdin.close()
    end=time.monotonic()+3
    while populated(group):
        if time.monotonic()>=end:
            raise RuntimeError("cgroup did not empty")
        time.sleep(.01)
    if error is not None:
        raise RuntimeError("cgroup kill failed") from error

def run(parent,fixture,limits=Limits()):
    if fixture not in FIXTURES:
        raise ValueError("only fixed trusted fixtures permitted")
    group=prepare(parent,limits)
    child=None
    start=time.monotonic_ns()
    reason="exit"
    residual=False
    try:
        # The child executes only a trusted bootstrap before membership.
        # No workload starts until the parent has checked membership.
        child=subprocess.Popen([sys.executable,"-I",str(pathlib.Path(__file__).resolve()),"--child",fixture],
                               stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                               close_fds=True)
        write(group,"cgroup.procs",child.pid)
        if str(child.pid) not in (group/"cgroup.procs").read_text().split():
            raise RuntimeError("child membership unverified")
        if time.monotonic_ns()-start>=limits.wall_ms*1000000:
            raise TimeoutError("bootstrap deadline")
        child.stdin.write(b"G")
        child.stdin.flush()
        while True:
            usage=counters(group,"cpu.stat")["usage_usec"]
            if usage>=limits.cpu_usec:
                reason="cpu_budget";break
            if time.monotonic_ns()-start>=limits.wall_ms*1000000:
                reason="wall_budget";break
            if child.poll() is not None:
                residual=populated(group)
                if residual:reason="residual_descendants"
                break
            time.sleep(.005)
        terminate(group,child)
        # Include all remaining cgroup activity until cleanup is complete.
        cpu=counters(group,"cpu.stat")["usage_usec"]
        mem=integer(group,"memory.peak")
        oom=counters(group,"memory.events")["oom_kill"]
        pids=counters(group,"pids.events")["max"]
        if reason=="exit" and cpu>=limits.cpu_usec:reason="cpu_budget"
        if oom:reason="memory_oom"
        elif pids and reason=="exit":reason="pids_denied"
        return {"schema":1,"kind":"trusted-cgroup-fixture","fixture":fixture,
                "reason":reason,"returncode":child.returncode,
                "wall_ns_including_cleanup":time.monotonic_ns()-start,
                "cgroup_cpu_usec":cpu,"cgroup_memory_peak_bytes":mem,
                "oom_kills":oom,"pids_max_events":pids,
                "residual_descendants":residual,"empty_after_cleanup":not populated(group),
                "limits":dataclasses.asdict(limits)}
    finally:
        # Failure to confirm cleanup propagates as an invalid run.
        # Do not remove a populated group or publish a success record.
        if child is not None and (child.poll() is None or populated(group)):
            terminate(group,child)
        elif child is not None and not child.stdin.closed:
            child.stdin.close()
        if populated(group):
            raise RuntimeError("refuse populated group removal")
        group.rmdir()

def child_fixture(name):
    if name not in FIXTURES or sys.stdin.buffer.read(1)!=b"G":
        return 2
    if name=="cpu":
        end=time.monotonic()+3
        while time.monotonic()<end:
            pass
    elif name=="sleep":
        time.sleep(5)
    elif name=="descendant":
        if os.fork()==0:
            time.sleep(5)
            os._exit(0)
    elif name=="pids":
        try:
            pid=os.fork()
        except OSError as e:
            import errno
            return 0 if e.errno==errno.EAGAIN else 3
        if pid==0:os._exit(0)
        os.waitpid(pid,0)
        return 4
    elif name=="memory":
        # Small, bounded trusted allocation. Expected to exceed 48 MiB.
        data=bytearray(80*1024*1024)
        for i in range(0,len(data),4096):data[i]=1
        return 4
    return 0

if __name__=="__main__":
    sys.exit(child_fixture(sys.argv[2]) if len(sys.argv)==3 and sys.argv[1]=="--child" else 2)
