"""Trusted public actual suite and SQLite durability/identity fault fixtures."""
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import calibration_registry as reg

ROOT,REV,MANIFEST,*paths=sys.argv[1:]
EXES=dict(zip(reg.EXE_NAMES,paths[:4]));GRADER=paths[4]
ROOT=pathlib.Path(ROOT)
REPORT=reg.ingest.verify(ROOT,REV,EXES,GRADER)

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=pathlib.Path(self.tmp.name);self.db=self.base/"registry.sqlite"
        reg.initialize(self.db)
    def plan(self,id):return reg.plan_for(id,REV,EXES,GRADER)
    def test_actual_run_reopen(self):
        result=reg.run(self.db,"actual",REV,MANIFEST,self.base/"actual",EXES,GRADER)
        self.assertEqual(result["status"],"verified")
        self.assertEqual(len(result["report"]["verified_summary"]["runs"]),48)
        self.assertEqual(result,reg.inspect(self.db,"actual"))
        self.assertEqual(reg.ingest.verify(self.base/"actual",REV,EXES,GRADER),result["report"])
        with self.assertRaisesRegex(ValueError,"already reserved"):
            reg.run(self.db,"actual",REV,MANIFEST,self.base/"retry",EXES,GRADER)
        self.assertFalse((self.base/"retry").exists())
    def test_exact_duplicate_and_cross_reservation(self):
        a=self.plan("a");b=self.plan("b")
        reg.reserve(self.db,a);reg.reserve(self.db,b)
        self.assertTrue(reg.commit_verified(self.db,a,REPORT))
        self.assertFalse(reg.commit_verified(self.db,b,REPORT))
        self.assertEqual(reg.inspect(self.db,"b")["reason"],"duplicate_evidence")
        with self.assertRaisesRegex(ValueError,"terminal"):reg.commit_verified(self.db,a,REPORT)
        c=self.plan("c");reg.reserve(self.db,c)
        changed={**c,"declared_revision":"0"*40}
        with self.assertRaisesRegex(ValueError,"does not match"):reg.commit_verified(self.db,changed,REPORT)
        with self.assertRaisesRegex(ValueError,"identity mismatch"):reg.invalid(self.db,{**c,"helper_sha256":{}},"execution_or_verification_failed")
        self.assertEqual(reg.inspect(self.db,"c")["status"],"pending")
    def test_failed_run_consumes_identity(self):
        out=self.base/"exists";out.mkdir()
        with self.assertRaises(FileExistsError):reg.run(self.db,"failed",REV,MANIFEST,out,EXES,GRADER)
        self.assertEqual(reg.inspect(self.db,"failed")["status"],"invalid")
        with self.assertRaisesRegex(ValueError,"already reserved"):reg.reserve(self.db,self.plan("failed"))
    def test_component_change(self):
        actual=reg.plan_for
        calls=0
        def changed(*a):
            nonlocal calls
            calls+=1
            p=actual(*a)
            if calls>1:p["helper_sha256"]={}
            return p
        with patch.object(reg,"plan_for",changed):
            with self.assertRaisesRegex(ValueError,"components changed"):
                reg.run(self.db,"changed",REV,MANIFEST,self.base/"changed",EXES,GRADER)
        self.assertEqual(reg.inspect(self.db,"changed")["status"],"invalid")
    def test_concurrent_reservation(self):
        code="import sys,calibration_registry as r; r.reserve(sys.argv[1],r.suite.strict.strict_json(sys.argv[2].encode()))"
        argv=[sys.executable,"-c",code,str(self.db),reg.canonical(self.plan("race")).decode()]
        env={**os.environ,"PYTHONPATH":str(pathlib.Path(reg.__file__).parent)}
        a=subprocess.Popen(argv,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        b=subprocess.Popen(argv,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            a.communicate(timeout=10);b.communicate(timeout=10)
            self.assertEqual(sorted((a.returncode,b.returncode)),[0,1])
        finally:
            for p in (a,b):
                if p.poll() is None:p.kill();p.wait(timeout=2)
        self.assertEqual(reg.inspect(self.db,"race")["status"],"pending")
    def test_crash_pending_and_uncommitted_rollback(self):
        plan=self.plan("crash")
        code="""import os,sys,calibration_registry as r
p=r.suite.strict.strict_json(sys.argv[2].encode())
r.reserve(sys.argv[1],p)
with r.connection(sys.argv[1]) as db:
 db.execute('BEGIN IMMEDIATE')
 db.execute("INSERT INTO outcomes(id,status,reason) VALUES(?,'invalid','execution_or_verification_failed')",(p['attempt_id'],))
 os._exit(79)
"""
        env={**os.environ,"PYTHONPATH":str(pathlib.Path(reg.__file__).parent)}
        p=subprocess.run([sys.executable,"-c",code,str(self.db),reg.canonical(plan).decode()],env=env,timeout=10)
        self.assertEqual(p.returncode,79)
        self.assertEqual(reg.inspect(self.db,"crash")["status"],"pending")
        with self.assertRaisesRegex(ValueError,"already reserved"):reg.reserve(self.db,plan)
    def test_append_only_and_schema(self):
        p=self.plan("a");reg.reserve(self.db,p);reg.commit_verified(self.db,p,REPORT)
        with reg.connection(self.db) as db:
            for query in ("DELETE FROM attempts","UPDATE attempts SET plan_sha='bad'",
                          "DELETE FROM outcomes","UPDATE outcomes SET reason='bad'"):
                with self.assertRaises(sqlite3.IntegrityError):db.execute(query)
            db.execute(f"PRAGMA user_version={reg.SCHEMA+1}")
        with self.assertRaisesRegex(ValueError,"schema"):reg.inspect(self.db,"a")
    def test_replace_and_upsert_cannot_rewrite_or_transfer(self):
        # Actual production schema. Test with recursive triggers enabled
        # through the wrapper and explicitly disabled on a separate SQLite
        # connection, not just the application's normal INSERT statements.
        a=self.plan("a");b=self.plan("b")
        reg.reserve(self.db,a);reg.reserve(self.db,b)
        self.assertTrue(reg.commit_verified(self.db,a,REPORT))
        original=reg.inspect(self.db,"a")
        pending=reg.inspect(self.db,"b")
        digest=original["evidence_sha256"]
        attacks=(
            ("INSERT OR REPLACE INTO attempts VALUES('a',X'02','newhash')",()),
            ("REPLACE INTO attempts VALUES('a',X'02','newhash')",()),
            ("INSERT OR REPLACE INTO outcomes(id,status,reason) VALUES('a','invalid','duplicate_evidence')",()),
            ("INSERT OR REPLACE INTO outcomes VALUES('b','verified',?,X'02','hash2',NULL)",(digest,)),
            ("INSERT INTO attempts VALUES('a',X'02','hash') ON CONFLICT(id) DO UPDATE SET plan=excluded.plan",()),
            ("INSERT INTO outcomes VALUES('b','verified',?,X'02','hash2',NULL) ON CONFLICT(evidence_sha) DO UPDATE SET id=excluded.id",(digest,)),
            ("INSERT OR IGNORE INTO attempts VALUES('a',X'02','hash')",()),
        )
        def reject(db):
            before=tuple(db.execute("SELECT * FROM attempts ORDER BY id"))+tuple(db.execute("SELECT * FROM outcomes ORDER BY id"))
            for query,args in attacks:
                with self.subTest(query=query,recursive=db.execute("PRAGMA recursive_triggers").fetchone()):
                    with self.assertRaisesRegex(sqlite3.IntegrityError,"append-only registry"):
                        db.execute(query,args)
                    self.assertEqual(before,tuple(db.execute("SELECT * FROM attempts ORDER BY id"))+tuple(db.execute("SELECT * FROM outcomes ORDER BY id")))
            # No hidden rowid unique key is available for REPLACE.
            for table in ("attempts","outcomes"):
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute(f"SELECT rowid FROM {table}")
        with reg.connection(self.db) as db:
            self.assertEqual(db.execute("PRAGMA recursive_triggers").fetchone(),(1,))
            reject(db)
        with sqlite3.connect(self.db,isolation_level=None) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA recursive_triggers=OFF")
            self.assertEqual(db.execute("PRAGMA recursive_triggers").fetchone(),(0,))
            reject(db)
        self.assertEqual(reg.inspect(self.db,"a"),original)
        self.assertEqual(reg.inspect(self.db,"b"),pending)
        # Valid new reservation, duplicate handling, and multiple NULL
        # evidence digests for distinct invalid outcomes still work.
        self.assertFalse(reg.commit_verified(self.db,b,REPORT))
        c=self.plan("c");reg.reserve(self.db,c)
        reg.invalid(self.db,c,"execution_or_verification_failed")
        self.assertEqual(reg.inspect(self.db,"b")["reason"],"duplicate_evidence")
        self.assertEqual(reg.inspect(self.db,"c")["status"],"invalid")
        self.assertEqual(reg.inspect(self.db,"a"),original)
    def test_pre_release_schema_rejected_without_migration(self):
        with reg.connection(self.db) as db:
            db.execute("PRAGMA user_version=1")
        with self.assertRaisesRegex(ValueError,"schema"):
            reg.inspect(self.db,"missing")
    def test_init_and_path_boundaries(self):
        with self.assertRaises(FileExistsError):reg.initialize(self.db)
        with self.assertRaises(FileNotFoundError):reg.inspect(self.base/"missing","a")
        alias=self.base/"alias";alias.symlink_to(self.db)
        with self.assertRaises(ValueError):reg.inspect(alias,"a")
        for id in ("","../x","a"*65,"a b"):
            with self.assertRaises(ValueError):self.plan(id)
        self.db.chmod(0o644)
        with self.assertRaises(ValueError):reg.inspect(self.db,"a")
    def test_report_corruption_detected(self):
        p=self.plan("a");reg.reserve(self.db,p);reg.commit_verified(self.db,p,REPORT)
        # Privileged database writer is outside threat model. Detect simple
        # inconsistent changes; not an authentication claim.
        with reg.connection(self.db) as db:
            db.execute("DROP TRIGGER immutable_outcomes_update")
            db.execute("UPDATE outcomes SET report_sha='bad'")
        with self.assertRaisesRegex(ValueError,"integrity"):reg.inspect(self.db,"a")
if __name__=="__main__":unittest.main(argv=[sys.argv[0]])
