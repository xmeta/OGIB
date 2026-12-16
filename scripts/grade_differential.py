"""Operator-only differential replay. Never forward these grades to clients."""
import pathlib
import subprocess

import binary_gateway as gateway
import pilot_session_contract as strict
from fc_opaque_wire import sha

def compare(grader,p,raw):
    # Revalidate the complete public wrapper plan and byte bound.
    import json
    p=gateway.load(json.dumps(p,ensure_ascii=True,allow_nan=False).encode("ascii"))
    family=p["family"]
    mod,keys,*_=gateway.ADAPTERS[family]
    if type(raw) is not bytes or len(raw)>p["action_bytes_cap"]:
        raise ValueError("invalid action bytes")
    obs,grade=mod.expected(p["task"],raw)
    terminal=grade is not None if family=="opaque-goal" else grade["status"]!="running"
    if not terminal or len(obs)>p["observation_bytes_cap"]:raise ValueError("invalid terminal trace")
    result=subprocess.run([str(pathlib.Path(grader).resolve(strict=True)),"1",family,
        *(str(p["task"][k]) for k in keys)],input=raw,capture_output=True,timeout=5)
    if result.returncode!=0 or result.stderr or len(result.stdout)>8192:
        raise ValueError("Rust grade replay failed")
    actual=strict.strict_json(result.stdout)
    if family=="opaque-goal":grade={"passed":grade}
    if family=="civilization":
        if type(actual) is not dict or "outcome" not in actual:raise ValueError("Rust outcome schema")
        outcome=actual["outcome"]
        if outcome is not None:
            # Validate raw keys before normalization: no producer-supplied
            # digest may be silently overwritten, even if it is correct.
            if type(outcome) is not dict or grade["outcome"] is None:
                raise ValueError("Rust outcome schema")
            keys=(set(grade["outcome"])-{"graph_sha256","policy_sha256"})|{"graph_hex","policy_hex"}
            if outcome.keys()!=keys:raise ValueError("Rust raw outcome fields")
            for name in ("graph","policy"):
                text=outcome.pop(name+"_hex")
                if type(text) is not str or len(text)>176:raise ValueError("Rust artifact encoding")
                artifact=bytes.fromhex(text)
                if artifact.hex()!=text:raise ValueError("Rust artifact encoding")
                outcome[name+"_sha256"]=sha(artifact)
    if not strict.exact(actual,grade):
        raise ValueError("grade disagreement: "+repr((actual,grade)))
    return grade

def compare_receipt(grader,out,plan,exe):
    # Existing gateway verification still required; the Rust replay is an
    # additional check, not a replacement for the actual live wire evidence.
    out=pathlib.Path(out)
    r=gateway.verify(out,plan,exe)
    p=gateway.load(gateway.opaque.limited(plan,gateway.MAX_PLAN))
    raw=gateway.opaque.limited(out/"actions.bin",p["action_bytes_cap"])
    grade=compare(grader,p,raw)
    expected=({"passed":r["task_receipt"]["passed"]} if p["family"]=="opaque-goal"
              else r["task_receipt"]["result"])
    if not strict.exact(grade,expected):raise ValueError("receipt disagreement")
    return grade
