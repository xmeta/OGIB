"""Real public-suite cross-attempt replay and binding regression tests."""
import copy
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import calibration_registry as reg

ROOT,DB,ID,LEGACY,REV,MANIFEST,*paths=sys.argv[1:]
ROOT=pathlib.Path(ROOT);LEGACY=pathlib.Path(LEGACY)
EXES=dict(zip(reg.EXE_NAMES,paths[:4]));GRADER=paths[4]
ENTRY=reg.reverify_bound(DB,ID,ROOT,EXES,GRADER)
BINDING=ENTRY["plan_sha256"]
CASES=reg.suite.load(pathlib.Path(MANIFEST).read_bytes())["cases"]

def read(p):
    return reg.suite.strict.strict_json(p.read_bytes())

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=pathlib.Path(self.tmp.name)

    def test_all_inner_ids_and_scores(self):
        self.assertEqual(ENTRY["plan"]["schema"],2)
        self.assertEqual(ENTRY["report"]["verified_summary"]["schema"],3)
        self.assertEqual(ENTRY["report"]["verified_summary"]["attempt_binding"],BINDING)
        ids=set()
        for case in CASES:
            for mode in ("reference","zero"):
                name=case["id"]+"-"+mode
                want=reg.suite.run_id(case,mode,BINDING)
                self.assertNotIn(want,ids);ids.add(want)
                plan=read(ROOT/(name+".json"))
                old=read(LEGACY/(name+".json"))
                self.assertEqual(plan["run_id"],want)
                self.assertEqual(read(ROOT/name/"receipt.json")["run_id"],want)
                self.assertEqual(read(ROOT/name/"plan.json"),plan)
                self.assertEqual(old["run_id"],name)
                plan["run_id"]=name
                self.assertEqual(plan,old)
                for p in (ROOT/name).iterdir():
                    if p.name not in ("plan.json","receipt.json"):
                        self.assertEqual(p.read_bytes(),(LEGACY/name/p.name).read_bytes())
        self.assertEqual(len(ids),48)
        old=reg.suite.verify(LEGACY,REV,EXES,GRADER)
        new=ENTRY["report"]["verified_summary"]
        def scores(s):
            return [{k:v for k,v in row.items() if k!="receipt_sha256"} for row in s["runs"]]
        self.assertEqual(scores(old),scores(new))
        self.assertEqual(len(ids),len(new["runs"]))
        self.assertEqual(ENTRY["report"]["source_snapshot"]["files"],242)

    def test_fresh_same_id_other_registry_and_replay(self):
        db=self.base/"other.sqlite";reg.initialize(db)
        other=self.base/"other"
        fresh=reg.run(db,ID,REV,MANIFEST,other,EXES,GRADER,bound=True)
        self.assertEqual(fresh["status"],"verified")
        self.assertNotEqual(fresh["plan"]["nonce"],ENTRY["plan"]["nonce"])
        self.assertNotEqual(fresh["plan_sha256"],BINDING)
        self.assertNotEqual(fresh["evidence_sha256"],ENTRY["evidence_sha256"])
        self.assertEqual(reg.reverify_bound(db,ID,other,EXES,GRADER),fresh)
        for case in CASES:
            for mode in ("reference","zero"):
                n=case["id"]+"-"+mode
                self.assertNotEqual(read(ROOT/(n+".json"))["run_id"],read(other/(n+".json"))["run_id"])
        for registry,src in ((DB,other),(db,ROOT)):
            with self.assertRaisesRegex(ValueError,"plan identity"):
                reg.reverify_bound(registry,ID,src,EXES,GRADER)
        # Substitution of a real bound report under a different reservation
        # must fail even at the trusted internal publication boundary.
        other_plan=reg.plan_for("pending",REV,EXES,GRADER,"a"*32)
        reg.reserve(db,other_plan)
        with self.assertRaisesRegex(ValueError,"does not match reservation"):
            reg.commit_verified(db,other_plan,ENTRY["report"])
        self.assertEqual(reg.inspect(db,"pending")["status"],"pending")

    def test_legacy_and_wrong_binding_fail_closed(self):
        with self.assertRaisesRegex(ValueError,"plan identity"):
            reg.ingest.verify(ROOT,REV,EXES,GRADER)
        with self.assertRaisesRegex(ValueError,"plan identity"):
            reg.reverify_bound(DB,ID,LEGACY,EXES,GRADER)
        wrong="0"*64 if BINDING!="0"*64 else "1"*64
        with self.assertRaisesRegex(ValueError,"plan identity"):
            reg.ingest.verify(ROOT,REV,EXES,GRADER,wrong)
        for value in ("",True,1,"A"*64,"a"*63,"a"*65):
            with self.assertRaisesRegex(ValueError,"binding"):
                reg.suite.check_binding(value)

    def test_cross_case_receipt_or_plan_swap(self):
        clone=self.base/"clone";shutil.copytree(ROOT,clone)
        for family in ("abstract","opaque-goal","bilateral","civilization"):
            a=family+"-1-reference";b=family+"-1-zero"
            receipt=clone/a/"receipt.json";original=receipt.read_bytes()
            receipt.write_bytes((clone/b/"receipt.json").read_bytes())
            with self.assertRaisesRegex(ValueError,"receipt"):
                reg.reverify_bound(DB,ID,clone,EXES,GRADER)
            receipt.write_bytes(original)
            plan=clone/(a+".json");original=plan.read_bytes()
            plan.write_bytes((LEGACY/(a+".json")).read_bytes())
            with self.assertRaisesRegex(ValueError,"plan identity"):
                reg.reverify_bound(DB,ID,clone,EXES,GRADER)
            plan.write_bytes(original)
        self.assertEqual(reg.reverify_bound(DB,ID,clone,EXES,GRADER),ENTRY)

    def test_relabel_summary_and_publish_failure(self):
        clone=self.base/"clone";shutil.copytree(ROOT,clone)
        summary=read(clone/"summary.json");summary["attempt_binding"]="0"*64
        (clone/"summary.json").write_bytes(reg.suite.encode(summary))
        with self.assertRaisesRegex(ValueError,"summary mismatch"):
            reg.reverify_bound(DB,ID,clone,EXES,GRADER)
        db=self.base/"registry.sqlite";reg.initialize(db)
        # Simulate an execution/transport mixup returning an old, intact
        # suite in the new output location. The actual verifier runs.
        def substitute(manifest,revision,exes,grader,output,binding):
            shutil.copytree(ROOT,output)
        with patch.object(reg.suite,"run",substitute):
            with self.assertRaisesRegex(ValueError,"plan identity"):
                reg.run(db,"wrong",REV,MANIFEST,self.base/"substitute",EXES,GRADER,bound=True)
        self.assertEqual(reg.inspect(db,"wrong")["status"],"invalid")

    def test_downgrade_and_nonce_validation(self):
        for value in (True,"","A"*32,"a"*31,"a"*33):
            with self.assertRaisesRegex(ValueError,"nonce"):
                reg.plan_for("x",REV,EXES,GRADER,value)
        plan=copy.deepcopy(ENTRY["plan"]);plan["schema"]=1
        with self.assertRaisesRegex(ValueError,"schema"):
            reg.binding_for(plan)
        plan=copy.deepcopy(ENTRY["plan"]);plan.pop("nonce")
        with self.assertRaisesRegex(ValueError,"nonce"):
            reg.binding_for(plan)
        report=copy.deepcopy(ENTRY["report"]);report["verified_summary"]["schema"]=2
        report["verified_summary"].pop("attempt_binding")
        with self.assertRaisesRegex(ValueError,"does not match reservation"):
            reg.validate_report(ENTRY["plan"],report)

if __name__=="__main__":unittest.main(argv=[sys.argv[0]])
