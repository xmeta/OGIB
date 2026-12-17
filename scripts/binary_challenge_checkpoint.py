"""Signed replay of bounded public challenge gateway evidence.

Separate operator-held plan digest and trusted key required.
Not a durable reservation, live attestation or official evaluation.
"""
import os
import pathlib
import secrets
import stat
import subprocess
import sys
import tempfile

import binary_challenge_gateway as gateway
import calibration_checkpoint as crypto
import calibration_ingest as ingest

sha=gateway.base.opaque.sha
strict=gateway.base.strict
DOMAIN="ogib-public-binary-challenge-checkpoint-v1"
MAX_CHECKPOINT=64*1024

def prepare(raw):
    p=gateway.load(raw)
    p["task"]["run_id"]=secrets.token_hex(16)
    return gateway.encode({"schema":1,"kind":"public-binary-challenge","gateway":p})

def plan_check(raw,expected):
    crypto.hex_string(expected,64)
    if sha(raw)!=expected:raise ValueError("expected plan mismatch")
    p=gateway.load(raw)
    crypto.hex_string(p["task"]["run_id"],32)
    return p

def components(p,exe):
    return {**gateway.hashes(p,exe),
            pathlib.Path(__file__).name:sha(pathlib.Path(__file__).read_bytes()),
            **{pathlib.Path(m.__file__).name:sha(pathlib.Path(m.__file__).read_bytes())
               for m in (crypto,ingest,crypto.reg,crypto.suite)}}

def replay(source,expected,exe):
    # Read only the five exact allowlisted files via pinned regular inodes.
    # No evaluation artifact is executed. The local exe is operator trusted.
    exe=pathlib.Path(exe).resolve(strict=True)
    source=pathlib.Path(source)
    if not source.name or source.name=="..":raise ValueError("named evidence directory required")
    with tempfile.TemporaryDirectory(prefix="ogib-challenge-snapshot-") as tmp:
        dest=pathlib.Path(tmp);snap=ingest.Snapshot()
        with ingest.directory(source) as fd:
            start=ingest.identity(os.fstat(fd))
            raw=snap.copy(fd,"plan.json",dest/"plan.json","plan.json",gateway.MAX_PLAN)
            p=plan_check(raw,expected)
            before=components(p,exe)
            caps={"receipt.json":gateway.MAX_RECEIPT,"actions.bin":p["action_bytes_cap"],
                  "observations.bin":p["observation_bytes_cap"],"challenges.bin":gateway.MAX_TRACE}
            ingest.entries(fd,{"plan.json",*caps})
            for name,limit in caps.items():
                snap.copy(fd,name,dest/name,name,limit)
            if start!=ingest.identity(os.fstat(fd)):
                raise ValueError("evidence directory changed")
        result=gateway.verify(dest,dest/"plan.json",exe)
        if not strict.exact(before,components(p,exe)):
            raise ValueError("trusted components changed")
        return {"plan_sha256":expected,"run_id":p["task"]["run_id"],
                "component_sha256":before,"inventory":{"files":len(snap.index),
                "bytes":snap.total,"index":snap.index},"receipt":result}

def encode(value):
    raw=crypto.encode(value)
    if len(raw)>MAX_CHECKPOINT:raise ValueError("checkpoint size")
    return raw

def sign(source,expected,exe,key_path,pin,private_key):
    private=pathlib.Path(private_key).absolute()
    info=private.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or
            info.st_mode&0o077 or info.st_uid!=os.geteuid()):
        raise ValueError("private key must be private owned regular file")
    key=crypto.public_key(key_path,pin)
    body={"schema":1,"kind":DOMAIN,"algorithm":"Ed25519","official":False,
          "public_key_sha256":pin,"evidence":replay(source,expected,exe)}
    message=encode(body)
    with tempfile.TemporaryDirectory(prefix="ogib-challenge-sign-") as tmp:
        path=pathlib.Path(tmp)/"message";path.write_bytes(message)
        sig=crypto.openssl(["pkeyutl","-sign","-rawin","-inkey",str(private),"-in",str(path)])
    crypto.signature_verify(message,sig,key)
    result={"payload":body,"signature":sig.hex()}
    encode(result)
    return result

def verify_bytes(raw,source,expected,exe,key_path,pin):
    if len(raw)>MAX_CHECKPOINT:raise ValueError("checkpoint size")
    crypto.hex_string(expected,64)
    key=crypto.public_key(key_path,pin)
    envelope=strict.strict_json(raw)
    if type(envelope) is not dict or set(envelope)!={"payload","signature"} or encode(envelope)!=raw:
        raise ValueError("checkpoint encoding")
    body=envelope["payload"]
    if type(body) is not dict or set(body)!={"schema","kind","algorithm","official","public_key_sha256","evidence"}:
        raise ValueError("checkpoint fields")
    metadata={k:v for k,v in body.items() if k!="evidence"}
    if not strict.exact(metadata,{"schema":1,"kind":DOMAIN,"algorithm":"Ed25519",
                                  "official":False,"public_key_sha256":pin}):
        raise ValueError("checkpoint domain or key mismatch")
    sig=bytes.fromhex(crypto.hex_string(envelope["signature"],128))
    crypto.signature_verify(encode(body),sig,key)
    # Never trust identity, score or inventory from a signed report alone.
    # The actual supplied evidence must replay under the external plan pin.
    if not strict.exact(body["evidence"],replay(source,expected,exe)):
        raise ValueError("signed evidence mismatch")
    return body

def verify(path,source,expected,exe,key_path,pin):
    path=pathlib.Path(path)
    with tempfile.TemporaryDirectory(prefix="ogib-challenge-checkpoint-") as tmp:
        with ingest.directory(path.parent) as fd:
            raw=ingest.Snapshot().copy(fd,path.name,pathlib.Path(tmp)/"checkpoint",
                                       "checkpoint",MAX_CHECKPOINT)
        return verify_bytes(raw,source,expected,exe,key_path,pin)

def main():
    args=sys.argv[1:]
    try:
        if len(args)==2 and args[0]=="prepare":
            # Trusted local template. Caller retains emitted plan hash
            # separately before launching gateway. Output is exact plan bytes.
            sys.stdout.buffer.write(prepare(gateway.base.opaque.limited(args[1],gateway.MAX_PLAN)))
            return 0
        if len(args)==7 and args[0]=="sign":
            result=sign(*args[1:])
        elif len(args)==7 and args[0]=="verify":
            result=verify(*args[1:])
        else:
            raise ValueError("usage: prepare TEMPLATE | sign SUITE PLAN_SHA EXE PUB_DER KEY_SHA PRIVATE_PEM | verify CHECKPOINT SUITE PLAN_SHA EXE PUB_DER KEY_SHA")
        sys.stdout.buffer.write(encode(result));return 0
    except (OSError,ValueError,RuntimeError,TypeError,KeyError,subprocess.SubprocessError):
        print("challenge checkpoint rejected",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
