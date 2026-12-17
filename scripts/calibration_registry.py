"""Trusted operator's durable public suite-attempt registry.

No external report import, untrusted execution, signature or official score.
SQLite and its parent directory are operator-controlled local storage.
"""
import contextlib
import json
import os
import pathlib
import re
import secrets
import sqlite3
import stat
import sys

import calibration_ingest as ingest
import public_calibration as suite

APP_ID=0x4f474942
SCHEMA=2
MAX_RECORD=256*1024
EXE_NAMES=("text","opaque-goal","bilateral","civilization")
DDL=(
    """CREATE TABLE attempts(
        id TEXT PRIMARY KEY NOT NULL,
        plan BLOB NOT NULL,
        plan_sha TEXT NOT NULL) WITHOUT ROWID""",
    """CREATE TABLE outcomes(
        id TEXT PRIMARY KEY NOT NULL REFERENCES attempts(id),
        status TEXT NOT NULL CHECK(status IN ('verified','invalid')),
        evidence_sha TEXT UNIQUE,
        report BLOB,
        report_sha TEXT,
        reason TEXT,
        CHECK((status='verified' AND evidence_sha IS NOT NULL AND report IS NOT NULL
               AND report_sha IS NOT NULL AND reason IS NULL) OR
              (status='invalid' AND evidence_sha IS NULL AND report IS NULL
               AND report_sha IS NULL AND reason IS NOT NULL))) WITHOUT ROWID""",
)
for table in ("attempts","outcomes"):
    for op in ("UPDATE","DELETE"):
        DDL+=(f"CREATE TRIGGER immutable_{table}_{op.lower()} BEFORE {op} ON {table} "
              "BEGIN SELECT RAISE(ABORT,'append-only registry'); END",)
# REPLACE can delete conflicting rows without firing DELETE triggers when
# recursive_triggers is off. Check all unique keys before conflict handling,
# including on ordinary external connections. WITHOUT ROWID eliminates an
# otherwise hidden integer key that could also cause a replacement.
DDL+=(
    """CREATE TRIGGER immutable_attempts_insert BEFORE INSERT ON attempts
       WHEN EXISTS(SELECT 1 FROM attempts WHERE id=NEW.id)
       BEGIN SELECT RAISE(ABORT,'append-only registry'); END""",
    """CREATE TRIGGER immutable_outcomes_insert BEFORE INSERT ON outcomes
       WHEN EXISTS(SELECT 1 FROM outcomes WHERE id=NEW.id)
         OR (NEW.evidence_sha IS NOT NULL AND
             EXISTS(SELECT 1 FROM outcomes WHERE evidence_sha=NEW.evidence_sha))
       BEGIN SELECT RAISE(ABORT,'append-only registry'); END""",
)

def canonical(obj):
    raw=suite.encode(obj)
    if len(raw)>MAX_RECORD:raise ValueError("registry record too large")
    return raw

def attempt_id(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",value):
        raise ValueError("invalid attempt identity")
    return value

def db_path(path):
    p=pathlib.Path(path)
    info=p.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_mode&0o077 or info.st_uid!=os.geteuid():
        raise ValueError("registry must be a private owned single-link regular file")
    return p.absolute()

@contextlib.contextmanager
def connection(path,initializing=False):
    p=db_path(path)
    db=sqlite3.connect(p.as_uri()+"?mode=rw",uri=True,timeout=5,isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA recursive_triggers=ON")
        if (db.execute("PRAGMA foreign_keys").fetchone()!=(1,) or
            db.execute("PRAGMA recursive_triggers").fetchone()!=(1,)):
            raise ValueError("registry requires foreign keys and recursive triggers")
        db.execute("PRAGMA synchronous=FULL")
        if db.execute("PRAGMA journal_mode").fetchone()!=("delete",):
            raise ValueError("registry requires DELETE journal")
        if not initializing and (db.execute("PRAGMA application_id").fetchone()!=(APP_ID,)
              or db.execute("PRAGMA user_version").fetchone()!=(SCHEMA,)):
            raise ValueError("unknown registry schema")
        yield db
    finally:
        db.close()

@contextlib.contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:db.execute("ROLLBACK")
        raise

def initialize(path):
    # Exclusive creation: never replace an existing registry or reset IDs.
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    os.close(fd)
    with connection(path,True) as db,transaction(db):
        for sql in DDL:db.execute(sql)
        db.execute(f"PRAGMA application_id={APP_ID}")
        db.execute(f"PRAGMA user_version={SCHEMA}")
    parent=os.open(pathlib.Path(path).absolute().parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(parent)
    finally:os.close(parent)

def plan_for(id,revision,exes,grader,nonce=None):
    attempt_id(id);suite.check_revision(revision)
    if set(exes)!=set(EXE_NAMES):raise ValueError("wrong executable set")
    components=suite.components(exes,grader)
    # Bind all local Python modules in the verification path in addition to
    # the historical summary's component set. The interpreter/OS is trusted,
    # not attested.
    mods=(suite,suite.gateway,suite.policy,suite.diff,suite.live_pilot,
          suite.live_policies,suite.strict,suite.gateway.opaque,
          suite.gateway.bilateral,suite.gateway.civilization,ingest)
    helpers={pathlib.Path(m.__file__).name:suite.file_sha(m.__file__) for m in mods}
    helpers[pathlib.Path(__file__).name]=suite.file_sha(__file__)
    plan={"schema":1,"kind":"public-calibration-attempt","official":False,
            "attempt_id":id,"declared_revision":revision,
            "manifest_sha256":suite.FROZEN_MANIFEST_SHA256,
            "component_sha256":components,"helper_sha256":helpers}
    if nonce is not None:
        if type(nonce) is not str or not re.fullmatch(r"[0-9a-f]{32}",nonce):
            raise ValueError("attempt nonce")
        plan.update(schema=2,nonce=nonce)
    return plan

def binding_for(plan):
    if type(plan.get("schema")) is not int:raise ValueError("attempt plan schema")
    if plan["schema"]==1 and "nonce" not in plan:return None
    if plan["schema"]!=2 or type(plan.get("nonce")) is not str or not re.fullmatch(r"[0-9a-f]{32}",plan["nonce"]):
        raise ValueError("attempt plan schema or nonce")
    return suite.sha(canonical(plan))

def validate_report(plan,report):
    summary=report["verified_summary"]
    binding=binding_for(plan)
    if (not suite.strict.exact(summary.get("schema"),2 if binding is None else 3)
            or (("attempt_binding" in summary) if binding is None else
                summary.get("attempt_binding")!=binding)
            or summary["declared_revision"]!=plan["declared_revision"]
            or summary["manifest_sha256"]!=plan["manifest_sha256"]
            or not suite.strict.exact(summary["component_sha256"],plan["component_sha256"])):
        raise ValueError("verified report does not match reservation")

def reserve(path,plan):
    id=attempt_id(plan["attempt_id"]);binding_for(plan);raw=canonical(plan)
    with connection(path) as db,transaction(db):
        if db.execute("SELECT 1 FROM attempts WHERE id=?",(id,)).fetchone():
            raise ValueError("attempt already reserved")
        db.execute("INSERT INTO attempts VALUES(?,?,?)",(id,raw,suite.sha(raw)))
    return suite.sha(raw)

def reserved(db,id,plan):
    row=db.execute("SELECT plan,plan_sha FROM attempts WHERE id=?",(id,)).fetchone()
    raw=canonical(plan)
    if row!=(raw,suite.sha(raw)):raise ValueError("reservation identity mismatch")
    if db.execute("SELECT 1 FROM outcomes WHERE id=?",(id,)).fetchone():
        raise ValueError("attempt already terminal")

def invalid(path,plan,reason):
    if reason not in ("execution_or_verification_failed","duplicate_evidence"):
        raise ValueError("invalid reason")
    id=plan["attempt_id"]
    with connection(path) as db,transaction(db):
        reserved(db,id,plan)
        db.execute("INSERT INTO outcomes(id,status,reason) VALUES(?,'invalid',?)",(id,reason))

def commit_verified(path,plan,report):
    # Internal trusted call only. Public CLI never accepts a report file.
    validate_report(plan,report)
    inventory=report["source_snapshot"]
    evidence=suite.sha(canonical(inventory))
    raw=canonical({"schema":1,"plan_sha256":suite.sha(canonical(plan)),"ingest":report})
    id=plan["attempt_id"]
    duplicate=False
    with connection(path) as db,transaction(db):
        reserved(db,id,plan)
        if db.execute("SELECT 1 FROM outcomes WHERE evidence_sha=?",(evidence,)).fetchone():
            db.execute("INSERT INTO outcomes(id,status,reason) VALUES(?,'invalid','duplicate_evidence')",(id,))
            duplicate=True
        else:
            db.execute("INSERT INTO outcomes(id,status,evidence_sha,report,report_sha) VALUES(?,'verified',?,?,?)",
                       (id,evidence,raw,suite.sha(raw)))
    return not duplicate

def run(path,id,revision,manifest,output,exes,grader,*,bound=False):
    # Validate trusted input before consuming an identity; after reservation
    # every failed run consumes it. No resume or ID reuse.
    raw=suite.limited(manifest,suite.MAX_MANIFEST);suite.load(raw)
    nonce=secrets.token_hex(16) if bound else None
    plan=plan_for(id,revision,exes,grader,nonce) if bound else plan_for(id,revision,exes,grader)
    binding=binding_for(plan)
    reserve(path,plan)
    try:
        if bound:
            suite.run(manifest,revision,exes,grader,output,binding)
            report=ingest.verify(output,revision,exes,grader,binding)
            current=plan_for(id,revision,exes,grader,nonce)
        else:
            suite.run(manifest,revision,exes,grader,output)
            report=ingest.verify(output,revision,exes,grader)
            current=plan_for(id,revision,exes,grader)
        validate_report(plan,report)
        if not suite.strict.exact(plan,current):
            raise ValueError("registered components changed")
    except Exception:
        invalid(path,plan,"execution_or_verification_failed")
        raise
    # A publication failure leaves a pending reservation unless the
    # transaction committed. Never claim verified from a standalone receipt.
    if not commit_verified(path,plan,report):
        raise ValueError("duplicate evidence")
    return inspect(path,id)

def inspect(path,id):
    attempt_id(id)
    with connection(path) as db:
        row=db.execute("""SELECT a.plan,a.plan_sha,o.status,o.evidence_sha,
            o.report,o.report_sha,o.reason FROM attempts a LEFT JOIN outcomes o
            ON a.id=o.id WHERE a.id=?""",(id,)).fetchone()
    if row is None:raise ValueError("unknown attempt")
    raw,sha,status,evidence,report,report_sha,reason=row
    plan=suite.strict.strict_json(raw)
    if canonical(plan)!=raw or suite.sha(raw)!=sha or plan["attempt_id"]!=id:
        raise ValueError("reservation integrity mismatch")
    binding_for(plan)
    result={"schema":1,"plan":plan,"plan_sha256":sha,"status":status or "pending",
            "evidence_sha256":evidence,"report_sha256":report_sha,"reason":reason}
    if status=="verified":
        payload=suite.strict.strict_json(report)
        if (canonical(payload)!=report or suite.sha(report)!=report_sha or payload["plan_sha256"]!=sha
                or suite.sha(canonical(payload["ingest"]["source_snapshot"]))!=evidence):
            raise ValueError("stored report integrity mismatch")
        validate_report(plan,payload["ingest"])
        result["report"]=payload["ingest"]
    return result

def reverify_bound(path,id,source,exes,grader):
    entry=inspect(path,id)
    plan=entry["plan"];binding=binding_for(plan)
    if entry["status"]!="verified" or binding is None:
        raise ValueError("verified bound attempt required")
    if not suite.strict.exact(plan,plan_for(id,plan["declared_revision"],exes,grader,plan["nonce"])):
        raise ValueError("registered components changed")
    report=ingest.verify(source,plan["declared_revision"],exes,grader,binding)
    if not suite.strict.exact(report,entry["report"]):
        raise ValueError("registered evidence mismatch")
    if not suite.strict.exact(plan,plan_for(id,plan["declared_revision"],exes,grader,plan["nonce"])):
        raise ValueError("registered components changed")
    return entry

def main():
    args=sys.argv[1:]
    try:
        if len(args)==2 and args[0]=="init":
            initialize(args[1]);return 0
        if len(args)==3 and args[0]=="inspect":
            result=inspect(args[1],args[2])
        elif len(args)==11 and args[0] in ("run","run-bound"):
            mode,db,id,rev,manifest,out,text,opaque,bilateral,civ,grader=args
            result=run(db,id,rev,manifest,out,dict(zip(EXE_NAMES,(text,opaque,bilateral,civ))),grader,bound=mode=="run-bound")
        elif len(args)==9 and args[0]=="reverify-bound":
            _,db,id,source,text,opaque,bilateral,civ,grader=args
            result=reverify_bound(db,id,source,dict(zip(EXE_NAMES,(text,opaque,bilateral,civ))),grader)
        else:raise ValueError("usage: calibration_registry.py init DB | inspect DB ID | (run|run-bound) DB ID REVISION MANIFEST OUTPUT TEXT OPAQUE BILATERAL CIV GRADER | reverify-bound DB ID SUITE TEXT OPAQUE BILATERAL CIV GRADER")
        print(json.dumps(result,sort_keys=True,allow_nan=False))
        return 0
    except (OSError,ValueError,RuntimeError,sqlite3.Error) as exc:
        print("registry failure: "+str(exc),file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
