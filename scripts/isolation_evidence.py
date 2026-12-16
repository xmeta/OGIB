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

# V2: separately retained expected attempt identity, not authentication.
def manifest(plan,exe,launcher,policy,unit,judge_group,attempt_id):
    if policy not in ("reference","zero") or not valid_unit(unit):
        raise ValueError("invalid planned identity")
    if type(attempt_id) is not str or re.fullmatch(r"[0-9a-f]{32}",attempt_id) is None:
        raise ValueError("invalid attempt ID")
    if type(judge_group) is not str or not re.fullmatch(
            r"/sys/fs/cgroup/system.slice/ogib-fixture-[A-Za-z0-9_.-]+\.service/ogib-fixture-[a-zA-Z0-9_]+",judge_group):
        raise ValueError("invalid judge group")
    raw=gateway.read_limited(plan,gateway.MAX_PLAN)
    p=gateway.load_plan(raw)
    return {"schema":2,"kind":"trusted-measured-attempt-manifest","attempt_id":attempt_id,
            "run_id":p["run_id"],"repeat":p["repeat"],"policy":policy,
            "worker_unit":unit,"judge_group":judge_group,
            "plan_sha256":hashlib.sha256(raw).hexdigest(),"executable_sha256":sha(exe),
            "component_sha256":components(launcher)}

def canonical(x):
    import json
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def manifest_digest(m):
    return hashlib.sha256(canonical(m)).hexdigest()

def attempt_plan(plan,m):
    p=gateway.load_plan(gateway.read_limited(plan,gateway.MAX_PLAN))
    # Bind the gateway itself to the attempt even when logical plans repeat.
    p["run_id"]=m["attempt_id"]
    return canonical(p)

def envelope(m,kind,payload):
    return {"schema":2,"kind":kind,"attempt_id":m["attempt_id"],
            "manifest_sha256":manifest_digest(m),"payload":payload}

def unwrap(x,m,kind):
    exact_keys(x,{"schema","kind","attempt_id","manifest_sha256","payload"})
    if not gateway.contract.exact(x,envelope(m,kind,x["payload"])):
        raise ValueError("attempt binding mismatch")
    return x["payload"]

def expected_v2(out,plan,exe,launcher,policy,expected_manifest):
    out=pathlib.Path(out)
    def load(name):return gateway.contract.strict_json(gateway.read_limited(out/name,16384))
    if type(expected_manifest) is not dict:raise ValueError("expected manifest required")
    m=manifest(plan,exe,launcher,policy,expected_manifest.get("worker_unit"),
               expected_manifest.get("judge_group"),expected_manifest.get("attempt_id"))
    if not gateway.contract.exact(m,expected_manifest) or not gateway.contract.exact(load("manifest.json"),m):
        raise ValueError("manifest mismatch")
    effective=out/"attempt-plan.json"
    if gateway.read_limited(effective,gateway.MAX_PLAN)!=attempt_plan(plan,m):
        raise ValueError("attempt plan mismatch")
    sample=unwrap(load("isolation-v2.json"),m,"isolation")
    cleanup=unwrap(load("cleanup-v2.json"),m,"cleanup")
    validate_sample(sample);validate_cleanup(cleanup)
    if sample["unit"]!=m["worker_unit"] or cleanup["judge"]["group"]!=m["judge_group"]:
        raise ValueError("lifecycle identity mismatch")
    if not gateway.contract.exact(sample,load("isolation.json")) or not gateway.contract.exact(cleanup,load("cleanup.json")):
        raise ValueError("payload mismatch")
    v1=expected_record(out,effective,exe,launcher,policy)
    if not gateway.contract.exact(v1,load("combined.json")):
        raise ValueError("inner record mismatch")
    failure=load("failure.json")
    if not gateway.contract.exact(failure,{"schema":2,"attempt_id":m["attempt_id"],"primary_error":None}):
        raise ValueError("execution failure record")
    return {"schema":2,"kind":"trusted-measured-attempt","public_pilot":True,
            "attempt_id":m["attempt_id"],"manifest_sha256":manifest_digest(m),
            "status":v1["status"],"policy":policy,
            "isolation_sha256":sha(out/"isolation-v2.json"),
            "cleanup_sha256":sha(out/"cleanup-v2.json"),
            "failure_sha256":sha(out/"failure.json"),
            "combined_v1_sha256":sha(out/"combined.json"),
            "gateway_receipt_sha256":v1["gateway_receipt_sha256"]}

def verify_v2(out,plan,exe,launcher,policy,expected_manifest):
    expected=expected_v2(out,plan,exe,launcher,policy,expected_manifest)
    actual=gateway.contract.strict_json(gateway.read_limited(pathlib.Path(out)/"attempt.json",16384))
    if not gateway.contract.exact(actual,expected):raise ValueError("attempt record mismatch")
    return actual
