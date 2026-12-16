#!/usr/bin/env python3
"""Trusted local evaluator demo only; not a sandbox or authenticated receipt."""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

from factory_contract import validate_grade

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
    value = validate_grade(result.stdout, result.returncode, frozen)
    if path.read_bytes() != frozen:
        raise RuntimeError("handoff bytes changed")
    receipt = {"schema": 2, "task": "factory-buffer-v1", "public_pilot": True,
               "artifact_bytes": len(frozen), "artifact_sha256": digest,
               "grade": value}
    # Publication is the completion marker. An interrupted write must not
    # publish a partial final JSON document. No crash-durability claim for dirs.
    temporary = output / "receipt.json.tmp"
    try:
        with temporary.open("x", encoding="utf-8") as file:
            json.dump(receipt, file, sort_keys=True, indent=2, allow_nan=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, output / "receipt.json")
    finally:
        temporary.unlink(missing_ok=True)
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
