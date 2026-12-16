#!/usr/bin/env python3
"""Trusted offline fixture runner; not an untrusted-agent executor."""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
from pilot_session_contract import expected_transcript, exact, strict_json

def digest(data):
    return hashlib.sha256(data).hexdigest()

def run(executable, plan_path, output):
    # Bound plan read. Exact file bytes, not reserialization, are retained.
    with open(plan_path,"rb") as f:
        raw = f.read(65537)
    if len(raw)>65536:
        raise ValueError("plan too large")
    plan = strict_json(raw)
    fields = {"schema","run_id","repeat","domain","seed","budget","source_revision","requests"}
    if type(plan) is not dict or plan.keys()!=fields or type(plan["schema"]) is not int or plan["schema"]!=1:
        raise ValueError("invalid plan fields/schema")
    if type(plan["run_id"]) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",plan["run_id"]):
        raise ValueError("invalid run id")
    if type(plan["repeat"]) is not int or not 0<=plan["repeat"]<=65535:
        raise ValueError("invalid repetition")
    if type(plan["source_revision"]) is not str or not re.fullmatch(r"[0-9a-f]{40}",plan["source_revision"]):
        raise ValueError("invalid declared source revision")
    expected = expected_transcript(plan["domain"],plan["seed"],plan["budget"],plan["requests"])
    requests = "".join(f"{i} {cmd}\n" for i,cmd in enumerate(plan["requests"],1)).encode("ascii")
    exe = pathlib.Path(executable).resolve(strict=True)
    binary_hash = digest(exe.read_bytes())
    out = pathlib.Path(output)
    out.mkdir(mode=0o700,exist_ok=False)
    (out/"plan.json").write_bytes(raw)
    (out/"requests.txt").write_bytes(requests)
    result = subprocess.run([str(exe),"1",plan["domain"],plan["seed"],str(plan["budget"])],
                            input=requests,capture_output=True,timeout=15,check=False)
    # Bound parsing, not subprocess collection; executable must be trusted.
    if result.returncode!=0 or len(result.stdout)>524288:
        raise RuntimeError("session infrastructure or protocol failure")
    if not result.stdout.endswith(b"\n") or not exact([strict_json(x) for x in result.stdout.split(b"\n")[:-1]],expected):
        raise RuntimeError("session transcript mismatch")
    if digest(exe.read_bytes())!=binary_hash:
        raise RuntimeError("session executable changed")
    (out/"responses.jsonl").write_bytes(result.stdout)
    final = expected[-1]
    receipt = {"schema":1,"public_pilot":True,"protocol":1,
               "run_id":plan["run_id"],"repeat":plan["repeat"],
               "domain":plan["domain"],"seed":plan["seed"],"budget":plan["budget"],
               "declared_source_revision":plan["source_revision"],
               "executable_sha256":binary_hash,"plan_sha256":digest(raw),
               "requests_sha256":digest(requests),"responses_sha256":digest(result.stdout),
               "status":final["status"],"used":final["used"]}
    tmp=out/"receipt.json.tmp"
    try:
        with tmp.open("x",encoding="utf-8") as f:
            json.dump(receipt,f,sort_keys=True,indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,out/"receipt.json")
    finally:
        tmp.unlink(missing_ok=True)
    return receipt

def main():
    if len(sys.argv)!=4:
        print("usage: pilot_run.py TRUSTED_SESSION PLAN_JSON NEW_OUTPUT_DIR",file=sys.stderr)
        return 2
    try:
        receipt=run(*sys.argv[1:])
        print(json.dumps(receipt,sort_keys=True))
        return 0
    except (OSError,ValueError,RuntimeError,RecursionError,subprocess.SubprocessError) as exc:
        print(f"invalid or incomplete run: {exc}",file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
