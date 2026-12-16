#!/usr/bin/env python3
"""Trusted local evaluator demo only; not a sandbox or authenticated receipt."""
import hashlib
import json
import pathlib
import re
import subprocess
import sys

def handoff(grader, artifact_hex, output):
    if not re.fullmatch(r"[0-9a-fA-F]{20}", artifact_hex):
        raise ValueError("artifact must be exactly 10 bytes in hex")
    frozen = bytes.fromhex(artifact_hex)
    output = pathlib.Path(output)
    # Do not reuse an earlier run directory or follow an existing leaf symlink.
    output.mkdir(mode=0o700, exist_ok=False)
    path = output / "handoff.bin"
    with path.open("xb") as file:
        file.write(frozen)
    digest = hashlib.sha256(frozen).hexdigest()
    result = subprocess.run([str(pathlib.Path(grader).resolve(strict=True)), frozen.hex()],
                            capture_output=True, text=True, timeout=10, check=False)
    if result.returncode not in (0, 1):
        raise RuntimeError(f"grader infrastructure error: {result.returncode}")
    value = json.loads(result.stdout)
    if (not isinstance(value, dict) or type(value.get("schema")) is not int
            or value["schema"] != 1 or type(value.get("passed")) is not bool
            or value["passed"] != (result.returncode == 0)):
        raise RuntimeError("inconsistent grader envelope")
    if path.read_bytes() != frozen:
        raise RuntimeError("handoff bytes changed")
    receipt = {"schema": 1, "task": "factory-buffer-v1", "public_pilot": True,
               "artifact_bytes": len(frozen), "artifact_sha256": digest,
               "grade": value}
    with (output / "receipt.json").open("x", encoding="utf-8") as file:
        json.dump(receipt, file, sort_keys=True, indent=2)
        file.write("\n")
    return result.returncode

def main():
    if len(sys.argv) != 4:
        print("usage: factory_handoff.py TRUSTED_GRADER ARTIFACT_HEX NEW_OUTPUT_DIR", file=sys.stderr)
        return 2
    try:
        return handoff(*sys.argv[1:])
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"invalid invocation or evaluation error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
