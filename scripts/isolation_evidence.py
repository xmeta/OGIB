"""Offline consistency checks for the trusted measured public fixture.

Not an attestation of isolation, clock, kernel counters or execution.
"""
import dataclasses
import hashlib
import pathlib
import re
import client_gateway as gateway
import cgroup_fixture as cg
from live_policies import reference,zero

ROOT=pathlib.Path(__file__).resolve().parent
STAGED=("isolation_probe.py","born_client_policy.py","live_policies.py")
CHECKS={"distinct_nonroot_uid","no_new_privileges","no_capabilities","private_network_namespace",
        "ipv4_socket_denied","ipv6_socket_denied","unix_socket_denied","public_read","runtime_write",
        "private_read_denied","private_write_denied","symlink_read_denied","inaccessible_read_denied",
        "world_writable_file_denied","cgroup_readonly","cgroup_write_denied","other_uid_proc_denied"}
JUDGE_LIMITS=cg.Limits(wall_ms=10000,cpu_usec=10000000,quota_usec=100000,memory_bytes=128*1024*1024,tasks=8)
def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()

def components(launcher):
    return {**{name:sha(ROOT/name) for name in STAGED+("isolation_evidence.py","test_isolation_fixture.py",
        "born_client_run.py","cgroup_fixture.py")}, "launcher":sha(launcher)}

def valid_unit(unit):
    return type(unit) is str and re.fullmatch(r"ogib-iso-[0-9a-f]{16}\.service",unit) is not None

def exact_keys(x,keys):
    if type(x) is not dict or x.keys()!=keys:raise ValueError("invalid record fields")

def integer(x,lo=0,hi=(1<<64)-1):
    if type(x) is not int or not lo<=x<=hi:raise ValueError("invalid counter")

def validate_sample(s):
    exact_keys(s,{"unit","main_pid","checks","scope","cpu_quota_usec","cpu_period_usec",
        "memory_max_bytes","swap_max_bytes","pids_max","cpu_usec","memory_peak_bytes","oom_kills","pids_max_events"})
    if not valid_unit(s["unit"]) or s["scope"]!="worker-through-terminal-sample":
        raise ValueError("invalid worker sample scope")
    exact_keys(s["checks"],CHECKS)
    if not all(x is True for x in s["checks"].values()):raise ValueError("boundary not established")
    integer(s["main_pid"],1)
    for k in ("cpu_quota_usec","cpu_period_usec"):integer(s[k],1000,1000000)
    if s["cpu_quota_usec"]!=s["cpu_period_usec"]:raise ValueError("CPU quota mismatch")
    for k,v in (("memory_max_bytes",64*1024*1024),("swap_max_bytes",0),("pids_max",4),
                ("oom_kills",0),("pids_max_events",0)):
        if not gateway.contract.exact(s[k],v):raise ValueError("limit/event mismatch")
    integer(s["cpu_usec"],1);integer(s["memory_peak_bytes"],1,s["memory_max_bytes"])

def validate_cleanup(c):
    exact_keys(c,{"service_inactive","worker_group_empty_or_absent","worker_reaped",
                  "judge","errors","sentinels_unchanged"})
    if any(c[k] is not True for k in ("service_inactive","worker_group_empty_or_absent",
           "worker_reaped","sentinels_unchanged")) or not gateway.contract.exact(c["errors"],[]):
        raise ValueError("worker cleanup unconfirmed")
    j=c["judge"]
    exact_keys(j,{"group","errors","launcher_reaped","empty","removed","cpu_usec",
                  "memory_peak_bytes","oom_kills","pids_max_events"})
    if type(j["group"]) is not str or not re.fullmatch(
            r"/sys/fs/cgroup/system.slice/ogib-fixture-[A-Za-z0-9_.-]+\.service/ogib-fixture-[a-zA-Z0-9_]+",j["group"]):
        raise ValueError("unexpected judge group")
    if any(j[k] is not True for k in ("launcher_reaped","empty","removed")) or not gateway.contract.exact(j["errors"],[]):
        raise ValueError("judge cleanup unconfirmed")
    integer(j["cpu_usec"],1);integer(j["memory_peak_bytes"],1,JUDGE_LIMITS.memory_bytes)
    for k in ("oom_kills","pids_max_events"):
        if not gateway.contract.exact(j[k],0):raise ValueError("judge resource event")

def expected_record(out,plan,exe,launcher,policy):
    if policy not in ("reference","zero"):raise ValueError("invalid policy")
    out=pathlib.Path(out)
    def load(name):return gateway.contract.strict_json(gateway.read_limited(out/name,16384))
    sample=load("isolation.json");cleanup=load("cleanup.json")
    validate_sample(sample);validate_cleanup(cleanup)
    result=gateway.verify(out/"gateway",plan,exe)
    raw=gateway.read_limited(out/"gateway/requests.txt",gateway.MAX_WIRE).splitlines()
    frames=[gateway.contract.strict_json(x) for x in gateway.read_limited(
        out/"gateway/responses.jsonl",gateway.MAX_RESPONSE).splitlines()]
    fn=reference if policy=="reference" else zero
    for k,line in enumerate(raw,1):
        if line!=f"{k} {fn(frames[:k])}".encode("ascii"):
            raise ValueError("fixed policy mismatch")
    return {"schema":1,"kind":"trusted-measured-isolation-fixture","public_pilot":True,
            "policy":policy,"status":result["status"],"scope":"partial-worker-and-judge-cgroup-accounting",
            "component_sha256":components(launcher),"isolation_sha256":sha(out/"isolation.json"),
            "cleanup_sha256":sha(out/"cleanup.json"),"gateway_receipt_sha256":sha(out/"gateway/receipt.json"),
            "worker_cpu_usec":sample["cpu_usec"],"worker_memory_peak_bytes":sample["memory_peak_bytes"],
            "judge_cpu_usec":cleanup["judge"]["cpu_usec"],"judge_memory_peak_bytes":cleanup["judge"]["memory_peak_bytes"],
            "judge_configured_limits":dataclasses.asdict(JUDGE_LIMITS),
            "total_system_cpu_usec":None,"total_system_memory_peak_bytes":None,
            "gpu_ns":None,"external_cost_microusd":None}

def verify(out,plan,exe,launcher,policy):
    expected=expected_record(out,plan,exe,launcher,policy)
    actual=gateway.contract.strict_json(gateway.read_limited(pathlib.Path(out)/"combined.json",16384))
    if not gateway.contract.exact(actual,expected):raise ValueError("combined record mismatch")
    return actual
