"""Bounded Linux ingestion of public calibration evidence, never archive executables.

The input parent and operator-supplied verifier/binaries must be trusted.
No authentication, sandbox, atomic source snapshot or hostile-filesystem claim.
"""
import contextlib
import hashlib
import json
import os
import pathlib
import stat
import sys
import tempfile

import public_calibration as suite

MAX_TOTAL=20*1024*1024
MAX_ENTRIES=400
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
PIN_FLAGS=os.O_PATH|os.O_NOFOLLOW|os.O_CLOEXEC
READ_FLAGS=os.O_RDONLY|os.O_CLOEXEC|os.O_NONBLOCK

def identity(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

@contextlib.contextmanager
def directory(name,parent=None):
    fd=os.open(name,DIR_FLAGS,dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)

def entries(fd,expected):
    # Never allocate a list proportional to attacker-controlled directory size.
    found=set()
    with os.scandir(fd) as it:
        for e in it:
            if e.name not in expected or e.name in found:
                raise ValueError("unexpected evidence entry")
            found.add(e.name)
    if found!=set(expected):raise ValueError("missing evidence entry")

class Snapshot:
    def __init__(self):
        self.total=0;self.index={}
    def copy(self,fd,name,path,rel,cap):
        # Pin the inode without opening it for I/O (even a device/FIFO).
        # Only a validated regular inode is reopened through Linux procfs.
        pin=os.open(name,PIN_FLAGS,dir_fd=fd)
        try:
            before=os.fstat(pin)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:
                raise ValueError("evidence must be single-link regular file")
            if before.st_size>cap or self.total+before.st_size>MAX_TOTAL:
                raise ValueError("evidence byte limit")
            f=os.open("/proc/self/fd/"+str(pin),READ_FLAGS)
            try:
                opened=os.fstat(f)
                if identity(before)!=identity(opened):
                    raise ValueError("evidence changed before read")
                raw=bytearray()
                limit=min(cap,MAX_TOTAL-self.total)
                while len(raw)<=limit:
                    chunk=os.read(f,min(65536,limit+1-len(raw)))
                    if not chunk:break
                    raw.extend(chunk)
                after=os.fstat(f)
                if len(raw)>limit or len(raw)!=opened.st_size or identity(opened)!=identity(after):
                    raise ValueError("evidence changed or exceeded bound")
                if identity(after)!=identity(os.stat(name,dir_fd=fd,follow_symlinks=False)):
                    raise ValueError("evidence name changed")
            finally:
                os.close(f)
        finally:
            os.close(pin)
        if len(self.index)>=MAX_ENTRIES:raise ValueError("evidence entry limit")
        with path.open("xb") as dest:dest.write(raw)
        self.total+=len(raw)
        self.index[rel]={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
        return bytes(raw)

def snapshot(source,destination):
    """Copy only the exact schema-2 suite tree into a fresh private directory."""
    dest=pathlib.Path(destination)
    snap=Snapshot()
    source=pathlib.Path(source)
    if not source.name or source.name=="..":raise ValueError("named suite directory required")
    with directory(source) as root:
        start=identity(os.fstat(root))
        raw=snap.copy(root,"manifest.json",dest/"manifest.json","manifest.json",suite.MAX_MANIFEST)
        manifest=suite.load(raw)
        names={c["id"]+"-"+m:c for c in manifest["cases"] for m in ("reference","zero")}
        entries(root,{"manifest.json","summary.json",*names,*(n+".json" for n in names)})
        snap.copy(root,"summary.json",dest/"summary.json","summary.json",suite.MAX_SUMMARY)
        for n,c in names.items():
            text=c["family"] in suite.strict.DOMAINS
            cap=suite.live_pilot.MAX_PLAN if text else 4096
            snap.copy(root,n+".json",dest/(n+".json"),n+".json",cap)
            target=dest/n;target.mkdir(mode=0o700)
            with directory(n,root) as child:
                old=identity(os.fstat(child))
                files={"plan.json":cap,"receipt.json":8192}
                if text:
                    files.update({"requests.txt":128*suite.live_pilot.MAX_REQUESTS,
                                  "responses.jsonl":suite.live_pilot.MAX_RESPONSES})
                else:
                    _,_,_,_,a,o=suite.gateway.ADAPTERS[c["family"]]
                    files.update({"actions.bin":a,"observations.bin":o})
                entries(child,files)
                for name,limit in files.items():
                    snap.copy(child,name,target/name,n+"/"+name,limit)
                if old!=identity(os.fstat(child)) or old!=identity(os.stat(n,dir_fd=root,follow_symlinks=False)):
                    raise ValueError("evidence directory changed")
        if start!=identity(os.fstat(root)):raise ValueError("evidence root changed")
    return {"files":len(snap.index),"bytes":snap.total,"index":snap.index}

def verify(source,revision,exes,grader,binding=None):
    suite.check_revision(revision);suite.check_binding(binding)
    # Source data never becomes executable, including any adjacent bin/.
    # The grader and executables are explicitly trusted operator inputs.
    with tempfile.TemporaryDirectory(prefix="ogib-calibration-snapshot-") as tmp:
        inventory=snapshot(source,tmp)
        result=(suite.verify(tmp,revision,exes,grader) if binding is None else
                suite.verify(tmp,revision,exes,grader,binding))
        return {"schema":1,"kind":"public-calibration-bounded-ingest",
                "official":False,"source_snapshot":inventory,"verified_summary":result}

def main():
    if len(sys.argv)!=8:raise SystemExit("usage: calibration_ingest.py REVISION SUITE TEXT OPAQUE BILATERAL CIV GRADER")
    rev,root,text,opaque,bilateral,civ,grader=sys.argv[1:]
    try:
        result=verify(root,rev,{"text":text,"opaque-goal":opaque,"bilateral":bilateral,"civilization":civ},grader)
    except (OSError,ValueError,RuntimeError) as exc:
        print("invalid evidence: "+str(exc),file=sys.stderr)
        return 2
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return 0
if __name__=="__main__":sys.exit(main())
