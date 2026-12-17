"""Detached Ed25519 attestation of a trusted public calibration registry entry.

Uses trusted OpenSSL 3 CLI and explicit out-of-band key/plan pins.
No production key provisioning, execution attestation or official score.
"""
import os
import pathlib
import re
import stat
import subprocess
import sys
import tempfile

import calibration_registry as reg
import calibration_ingest as ingest
import public_calibration as suite

MAX_CHECKPOINT=512*1024
SPKI_PREFIX=bytes.fromhex("302a300506032b6570032100")
DOMAIN="ogib-public-calibration-checkpoint-v1"

def hex_string(value,n):
    if type(value) is not str or not re.fullmatch("[0-9a-f]{"+str(n)+"}",value):
        raise ValueError("invalid hex identity")
    return value

def encode(value):
    raw=suite.encode(value)
    if len(raw)>MAX_CHECKPOINT:raise ValueError("checkpoint size")
    return raw

def check_entry(entry,expected):
    hex_string(expected,64)
    if type(entry) is not dict or set(entry)!={"schema","plan","plan_sha256","status",
            "evidence_sha256","report_sha256","reason","report"}:
        raise ValueError("checkpoint entry fields")
    if not suite.strict.exact(entry["schema"],1) or entry["status"]!="verified" or entry["reason"] is not None:
        raise ValueError("verified registry entry required")
    plan=entry["plan"];report=entry["report"]
    if type(plan) is not dict or type(report) is not dict:
        raise ValueError("checkpoint entry shape")
    required={"schema","kind","official","attempt_id","declared_revision","manifest_sha256",
              "component_sha256","helper_sha256"}
    version=plan.get("schema")
    if type(version) is not int or version not in (1,2) or set(plan)!=required|({"nonce"} if version==2 else set()):
        raise ValueError("reservation schema")
    if plan["kind"]!="public-calibration-attempt" or plan["official"] is not False:
        raise ValueError("public reservation required")
    reg.attempt_id(plan["attempt_id"]);suite.check_revision(plan["declared_revision"])
    if version==2:hex_string(plan["nonce"],32)
    if plan["manifest_sha256"]!=suite.FROZEN_MANIFEST_SHA256:
        raise ValueError("manifest identity")
    if entry["plan_sha256"]!=expected or suite.sha(reg.canonical(plan))!=expected:
        raise ValueError("expected reservation mismatch")
    if set(report)!={"schema","kind","official","source_snapshot","verified_summary"} or not suite.strict.exact(report["schema"],1) or report["kind"]!="public-calibration-bounded-ingest" or report["official"] is not False:
        raise ValueError("ingest report schema")
    summary=report["verified_summary"];inventory=report["source_snapshot"]
    if type(summary) is not dict or type(inventory) is not dict:
        raise ValueError("report shape")
    if (not suite.strict.exact(summary.get("schema"),2 if version==1 else 3)
            or (("attempt_binding" in summary) if version==1 else summary.get("attempt_binding")!=expected)
            or summary.get("official") is not False
            or summary.get("declared_revision")!=plan["declared_revision"]
            or summary.get("manifest_sha256")!=plan["manifest_sha256"]
            or not suite.strict.exact(summary.get("component_sha256"),plan["component_sha256"])):
        raise ValueError("report reservation mismatch")
    if (entry["evidence_sha256"]!=suite.sha(reg.canonical(inventory))
            or entry["report_sha256"]!=suite.sha(reg.canonical({"schema":1,"plan_sha256":expected,"ingest":report}))):
        raise ValueError("checkpoint report hash mismatch")
    return plan

def public_key(path,pin):
    hex_string(pin,64)
    # Trusted, separately provided public-key path; read only exact Ed25519
    # SubjectPublicKeyInfo DER (44 bytes), not PEM or archive-supplied key.
    with pathlib.Path(path).open("rb") as f:raw=f.read(45)
    if len(raw)!=44 or not raw.startswith(SPKI_PREFIX) or suite.sha(raw)!=pin:
        raise ValueError("trusted Ed25519 public key mismatch")
    return raw

def openssl(args):
    try:
        p=subprocess.run(["openssl",*args],stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("OpenSSL timeout") from exc
    if p.returncode!=0:raise ValueError("OpenSSL signature operation failed")
    return p.stdout

def payload(entry,pin):
    return {"schema":1,"kind":DOMAIN,"algorithm":"Ed25519",
            "public_key_sha256":pin,"entry":entry}

def signature_verify(message,signature,key):
    if len(signature)!=64:raise ValueError("signature length")
    with tempfile.TemporaryDirectory(prefix="ogib-checkpoint-verify-") as tmp:
        root=pathlib.Path(tmp)
        (root/"message").write_bytes(message)
        (root/"signature").write_bytes(signature)
        (root/"public.der").write_bytes(key)
        openssl(["pkeyutl","-verify","-rawin","-pubin","-keyform","DER",
                 "-inkey",str(root/"public.der"),"-in",str(root/"message"),
                 "-sigfile",str(root/"signature")])

def verify_bytes(raw,key_path,pin,expected):
    if len(raw)>MAX_CHECKPOINT:raise ValueError("checkpoint size")
    key=public_key(key_path,pin)
    envelope=suite.strict.strict_json(raw)
    if type(envelope) is not dict or set(envelope)!={"payload","signature"} or encode(envelope)!=raw:
        raise ValueError("checkpoint encoding")
    body=envelope["payload"]
    if type(body) is not dict or set(body)!={"schema","kind","algorithm","public_key_sha256","entry"}:
        raise ValueError("checkpoint payload fields")
    if (not suite.strict.exact(body["schema"],1) or body["kind"]!=DOMAIN
            or body["algorithm"]!="Ed25519" or body["public_key_sha256"]!=pin):
        raise ValueError("checkpoint domain or key mismatch")
    sig=bytes.fromhex(hex_string(envelope["signature"],128))
    # Authenticate the canonical payload before treating its entry as valid.
    signature_verify(encode(body),sig,key)
    check_entry(body["entry"],expected)
    return body

def verify(path,key_path,pin,expected):
    # The checkpoint itself is untrusted; reuse bounded pinned acquisition.
    source=pathlib.Path(path)
    if not source.name:raise ValueError("named checkpoint required")
    with tempfile.TemporaryDirectory(prefix="ogib-checkpoint-input-") as tmp:
        with ingest.directory(source.parent) as fd:
            raw=ingest.Snapshot().copy(fd,source.name,pathlib.Path(tmp)/"checkpoint",
                                       "checkpoint",MAX_CHECKPOINT)
        return verify_bytes(raw,key_path,pin,expected)

def checked_record(db,id,source,expected,exes,grader):
    entry=reg.inspect(db,id)
    plan=check_entry(entry,expected)
    if plan["schema"]==2:
        # Never silently fall back to historical fixed-ID verification.
        if not suite.strict.exact(reg.reverify_bound(db,id,source,exes,grader),entry):
            raise ValueError("registered entry changed")
    else:
        rev=plan["declared_revision"]
        if not suite.strict.exact(plan,reg.plan_for(id,rev,exes,grader)):
            raise ValueError("registered components changed")
        report=ingest.verify(source,rev,exes,grader)
        if not suite.strict.exact(report,entry["report"]):
            raise ValueError("registered evidence mismatch")
        if not suite.strict.exact(plan,reg.plan_for(id,rev,exes,grader)):
            raise ValueError("registered components changed")
    if not suite.strict.exact(reg.inspect(db,id),entry):
        raise ValueError("registered entry changed")
    return entry

def sign(db,id,source,key_path,pin,expected,private_key,exes,grader):
    # Private key must be explicitly supplied by trusted operator. No key
    # search, generation, network service, copy or private-key output.
    private=pathlib.Path(private_key).absolute()
    info=private.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or
            info.st_mode&0o077 or info.st_uid!=os.geteuid()):
        raise ValueError("private key must be private owned regular file")
    key=public_key(key_path,pin)
    entry=checked_record(db,id,source,expected,exes,grader)
    body=payload(entry,pin);message=encode(body)
    with tempfile.TemporaryDirectory(prefix="ogib-checkpoint-sign-") as tmp:
        path=pathlib.Path(tmp)/"message";path.write_bytes(message)
        signature=openssl(["pkeyutl","-sign","-rawin","-inkey",str(private),
                           "-in",str(path)])
    # Reject a wrong private key/algorithm before publishing anything.
    signature_verify(message,signature,key)
    envelope={"payload":body,"signature":signature.hex()}
    encode(envelope)
    return envelope

def main():
    args=sys.argv[1:]
    try:
        if len(args)==5 and args[0]=="verify":
            _,path,key,pin,expected=args
            result=verify(path,key,pin,expected)
        elif len(args)==13 and args[0]=="sign":
            _,db,id,source,key,pin,expected,private,*paths=args
            result=sign(db,id,source,key,pin,expected,private,
                        dict(zip(reg.EXE_NAMES,paths[:4])),paths[4])
        else:
            raise ValueError("usage: calibration_checkpoint.py verify CHECKPOINT PUB_DER KEY_SHA PLAN_SHA | sign DB ID SUITE PUB_DER KEY_SHA PLAN_SHA PRIVATE_PEM TEXT OPAQUE BILATERAL CIV GRADER")
        sys.stdout.buffer.write(encode(result));return 0
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,reg.sqlite3.Error) as exc:
        print("checkpoint rejected: "+str(exc),file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
