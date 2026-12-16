"""Binary fixture attempt evidence; offline consistency, not authentication."""
import hashlib
import pathlib
import re
import dataclasses

import isolation_evidence as iso
import binary_gateway as gateway
import binary_fixture_policy as policy
import pilot_session_contract as strict

ROOT=pathlib.Path(__file__).resolve().parent
STAGED=iso.STAGED+("binary_fixture_policy.py",)
def components(launcher,p,exe):
    return {**iso.components(launcher),
            "binary_fixture_policy.py":iso.sha(ROOT/"binary_fixture_policy.py"),
            "binary_isolation_evidence.py":iso.sha(pathlib.Path(__file__)),
            "gateway":gateway.component_hashes(p,exe)}
def manifest(src,exe,launcher,mode,unit,group,attempt):
    raw=gateway.opaque.limited(src,gateway.MAX_PLAN);p=gateway.load(raw)
    family,_=policy.parse_mode(mode)
    if family!=p["family"] or not iso.valid_unit(unit):raise ValueError("invalid fixture identity")
    if type(group) is not str or not re.fullmatch(
            r"/sys/fs/cgroup/system.slice/ogib-fixture-[A-Za-z0-9_.-]+\.service/ogib-fixture-[a-zA-Z0-9_]+",group):
        raise ValueError("invalid judge group")
    if type(attempt) is not str or not re.fullmatch(r"[0-9a-f]{32}",attempt):raise ValueError("invalid attempt ID")
    return {"schema":1,"kind":"trusted-binary-fixture-manifest","attempt_id":attempt,
            "family":family,"mode":mode,"logical_run_id":p["task"]["run_id"],"worker_unit":unit,
            "judge_group":group,"plan_sha256":hashlib.sha256(raw).hexdigest(),
            "component_sha256":components(launcher,p,exe)}
def attempt_plan(src,m):
    p=gateway.load(gateway.opaque.limited(src,gateway.MAX_PLAN))
    p["task"]["run_id"]=m["attempt_id"]
    return iso.canonical(p)

def expected(out,src,exe,launcher,mode,expected_manifest):
    out=pathlib.Path(out)
    def load(name):return strict.strict_json(gateway.opaque.limited(out/name,16384))
    if type(expected_manifest) is not dict:raise ValueError("expected manifest required")
    m=manifest(src,exe,launcher,mode,expected_manifest.get("worker_unit"),
               expected_manifest.get("judge_group"),expected_manifest.get("attempt_id"))
    if not strict.exact(m,expected_manifest) or not strict.exact(m,load("manifest.json")):
        raise ValueError("manifest mismatch")
    effective=out/"attempt-plan.json"
    if gateway.opaque.limited(effective,gateway.MAX_PLAN)!=attempt_plan(src,m):
        raise ValueError("attempt plan mismatch")
    sample=load("isolation.json");cleanup=load("cleanup.json")
    iso.validate_sample(sample);iso.validate_cleanup(cleanup)
    if sample["unit"]!=m["worker_unit"] or cleanup["judge"]["group"]!=m["judge_group"]:
        raise ValueError("lifecycle identity mismatch")
    if not strict.exact(load("failure.json"),{"schema":2,"attempt_id":m["attempt_id"],"primary_error":None}):
        raise ValueError("execution failure")
    r=gateway.verify(out/"gateway",effective,exe)
    p=gateway.load(attempt_plan(src,m))
    raw=gateway.opaque.limited(out/"gateway/actions.bin",p["action_bytes_cap"])
    obs=gateway.opaque.limited(out/"gateway/observations.bin",p["observation_bytes_cap"])
    family=m["family"];initial,reply=policy.SIZES[family]
    if family=="civilization":actions=[gateway.civilization.frame(a) for a in gateway.civilization.split_actions(raw)]
    else:
        n=1 if family=="opaque-goal" else 4
        actions=[raw[i:i+n] for i in range(0,len(raw),n)]
    history=[]
    for i,a in enumerate(actions):
        visible=obs[:initial+i*reply]
        if policy.terminal(family,visible,history) or policy.choose(mode,visible,history)!=a:
            raise ValueError("fixed policy mismatch")
        history.append(a)
    if not policy.terminal(family,obs,history):raise ValueError("incomplete fixed policy")
    grade=r["task_receipt"]
    passed=grade["passed"] if family=="opaque-goal" else (
        grade["result"]["status"]=="passed" if family=="bilateral" else
        grade["result"]["outcome"] is not None and grade["result"]["outcome"]["passed"])
    return {"schema":1,"kind":"trusted-measured-binary-attempt","public_pilot":True,
            "attempt_id":m["attempt_id"],"manifest_sha256":iso.manifest_digest(m),
            "family":family,"mode":mode,"passed":passed,
            "isolation_sha256":iso.sha(out/"isolation.json"),"cleanup_sha256":iso.sha(out/"cleanup.json"),
            "failure_sha256":iso.sha(out/"failure.json"),"gateway_receipt_sha256":iso.sha(out/"gateway/receipt.json"),
            "worker_cpu_usec":sample["cpu_usec"],"worker_memory_peak_bytes":sample["memory_peak_bytes"],
            "judge_cpu_usec":cleanup["judge"]["cpu_usec"],"judge_memory_peak_bytes":cleanup["judge"]["memory_peak_bytes"],
            "scope":"partial-worker-and-judge-cgroup-accounting",
            "judge_configured_limits":dataclasses.asdict(iso.JUDGE_LIMITS),
            "total_system_cpu_usec":None,"total_system_memory_peak_bytes":None,"gpu_ns":None,
            "external_cost_microusd":None}
def verify(out,src,exe,launcher,mode,expected_manifest):
    want=expected(out,src,exe,launcher,mode,expected_manifest)
    actual=strict.strict_json(gateway.opaque.limited(pathlib.Path(out)/"binary-attempt.json",16384))
    if not strict.exact(actual,want):raise ValueError("binary attempt mismatch")
    return actual
