"""Fixed synthetic access probes and trusted public client; not an agent launcher."""
import errno
import json
import os
import pathlib
import socket
import sys

DENIED={errno.EACCES,errno.EPERM,errno.EROFS}
def denied(path,flags,missing=False):
    try:
        fd=os.open(path,flags|os.O_CLOEXEC)
    except OSError as exc:
        return exc.errno in DENIED or (missing and exc.errno==errno.ENOENT)
    os.close(fd)
    return False

def readonly_sentinel(root):
    """Require actual read-only filesystem enforcement, not merely DAC."""
    path=root/"readonly-sentinel"
    flags=os.statvfs(path).f_flag
    readonly=bool(flags & os.ST_RDONLY)
    mode=path.stat().st_mode & 0o777
    try:
        fd=os.open(path,os.O_WRONLY|os.O_CLOEXEC)
    except OSError as exc:
        result=exc.errno
    else:
        os.close(fd)
        result=0
    # Only synthetic metadata, never private data or a write operation.
    stage_readonly=bool(os.statvfs(root).f_flag & os.ST_RDONLY)
    print("synthetic sentinel: "+json.dumps({"readonly":readonly,"mode":oct(mode),
          "open_errno":result,"stage_readonly":stage_readonly},
          sort_keys=True),file=sys.stderr,flush=True)
    return readonly and stage_readonly and mode==0o666 and result==errno.EROFS

def socket_denied(family):
    try:
        s=socket.socket(family,socket.SOCK_STREAM)
    except OSError as exc:
        return exc.errno in {errno.EAFNOSUPPORT,errno.EPERM,errno.EACCES}
    s.close()
    return False

def checks(root,operator_uid,operator_pid,operator_net):
    status=dict(line.split(":",1) for line in pathlib.Path("/proc/self/status").read_text().splitlines())
    own_uid=os.geteuid()
    runtime=pathlib.Path(os.environ["RUNTIME_DIRECTORY"])
    scratch=runtime/"probe.txt"
    # Positive controls: permitted input and dedicated runtime writes.
    with scratch.open("xb") as f:
        f.write(b"public fixture")
    scratch_ok=scratch.read_bytes()==b"public fixture"
    scratch.unlink()
    # All prohibited paths are synthetic. Open attempts do not truncate,
    # read contents or write bytes even if the boundary is misconfigured.
    return {
        "distinct_nonroot_uid":own_uid!=0 and own_uid!=operator_uid and os.getuid()==own_uid,
        "no_new_privileges":status["NoNewPrivs"].strip()=="1",
        "no_capabilities":all(int(status[k].strip(),16)==0 for k in ("CapEff","CapPrm","CapBnd","CapAmb","CapInh")),
        "private_network_namespace":os.readlink("/proc/self/ns/net")!=operator_net,
        "ipv4_socket_denied":socket_denied(socket.AF_INET),
        "ipv6_socket_denied":socket_denied(socket.AF_INET6),
        "unix_socket_denied":socket_denied(socket.AF_UNIX),
        "public_read":(root/"public.txt").read_bytes()==b"public fixture",
        "runtime_write":scratch_ok,
        "private_read_denied":denied(root/"synthetic-seed",os.O_RDONLY),
        "private_write_denied":denied(root/"synthetic-receipt",os.O_WRONLY),
        "symlink_read_denied":denied(root/"seed-link",os.O_RDONLY),
        "inaccessible_read_denied":denied(root/"hidden"/"public-mode",os.O_RDONLY,True),
        "world_writable_file_denied":readonly_sentinel(root),
        "cgroup_readonly":bool(os.statvfs("/sys/fs/cgroup").f_flag & os.ST_RDONLY),
        "cgroup_write_denied":denied("/sys/fs/cgroup/cgroup.procs",os.O_WRONLY),
        "other_uid_proc_denied":denied(f"/proc/{operator_pid}/cmdline",os.O_RDONLY,True),
    }

def main():
    if len(sys.argv)!=6 or sys.argv[1] not in ("probe","reference","zero","measured-reference","measured-zero","binary-opaque-goal-reference","binary-opaque-goal-zero","binary-bilateral-reference","binary-bilateral-zero","binary-civilization-reference","binary-civilization-zero"):
        return 2
    mode=sys.argv[1]
    root=pathlib.Path(sys.argv[2])
    results=checks(root,int(sys.argv[3]),int(sys.argv[4]),sys.argv[5])
    if mode=="probe":
        print(json.dumps(results,sort_keys=True),flush=True)
    if not all(results.values()):
        print("synthetic isolation preflight failed: "+",".join(
            name for name,value in results.items() if not value),file=sys.stderr)
        return 2
    if mode=="probe":return 0
    # Every actual client run checks the same boundary before handling frames.
    # Its stdout remains exclusively the existing request protocol.
    sys.path.insert(0,str(root))
    if mode.startswith("binary-"):
        from binary_fixture_policy import client
        measured=True
        rc=client(mode)
    else:
        from born_client_policy import main as client
        measured=mode.startswith("measured-")
        sys.argv=[str(root/"born_client_policy.py"),mode.removeprefix("measured-")]
        rc=client()
    if measured and rc==0:
        # Trusted fixture only: hold the terminal boundary for kernel sampling.
        print("OGIB_TERMINAL "+json.dumps(results,sort_keys=True),file=sys.stderr,flush=True)
        if sys.stdin.buffer.read(1)!=b"":return 2
    return rc

if __name__=="__main__":
    sys.exit(main())
