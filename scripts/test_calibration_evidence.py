"""Mutation checks on actual public calibration artifacts, no private assets."""
import pathlib
import shutil
import sys
import tempfile
import unittest
import public_calibration as c

ROOT,REV,*paths=sys.argv[1:]
EXES=dict(zip(("text","opaque-goal","bilateral","civilization"),paths[:4]))
GRADER=paths[4]
ROOT=pathlib.Path(ROOT)
MANIFEST=c.load((ROOT/"manifest.json").read_bytes())

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)/"suite"
        shutil.copytree(ROOT,self.root)

    def reject(self,pattern):
        with self.assertRaisesRegex(ValueError,pattern):
            c.verify(self.root,REV,EXES,GRADER)

    def edit_json(self,path,change):
        p=self.root/path
        obj=c.strict.strict_json(p.read_bytes())
        change(obj)
        p.write_bytes(c.encode(obj))

    def test_valid_and_frozen(self):
        r=c.verify(self.root,REV,EXES,GRADER)
        self.assertEqual(sum(x["passed"] for x in r["runs"] if x["policy"]=="reference"),24)
        self.assertEqual(sum(x["passed"] for x in r["runs"] if x["policy"]=="zero"),0)
        p=self.root/"manifest.json"
        p.write_bytes(p.read_bytes()+b" ")
        self.reject("frozen v1")

    def test_summary_tampering(self):
        self.edit_json("summary.json",lambda d:d["component_sha256"].update(grader="0"*64))
        self.reject("summary mismatch")

    def test_text_receipt_rehashed_in_summary(self):
        rel="abstract-1-reference/receipt.json"
        self.edit_json(rel,lambda d:d.update(run_id="wrong"))
        self.edit_json("summary.json",lambda d:d["runs"][0].update(
            receipt_sha256=c.file_sha(self.root/rel)))
        self.reject("text receipt mismatch")

    def test_valid_but_off_policy_text(self):
        case=next(x for x in MANIFEST["cases"] if x["id"]=="engineering-1")
        p=c.live_plan(case,REV,"reference")
        out=self.root/"engineering-1-reference"
        req=b"1 submit 16\n"
        expected=c.strict.expected_transcript("engineering",p["seed"],p["budget"],["submit 16"])
        self.assertEqual(expected[-1]["status"],"passed")
        resp=b"".join(c.encode(x) for x in expected)
        (out/"requests.txt").write_bytes(req)
        (out/"responses.jsonl").write_bytes(resp)
        self.edit_json("engineering-1-reference/receipt.json",lambda d:d.update(
            requests_sha256=c.sha(req),responses_sha256=c.sha(resp)))
        self.reject("text policy mismatch")

    def test_binary_policy_relabel(self):
        for case in MANIFEST["cases"]:
            fam=case["family"]
            if fam in c.strict.DOMAINS:continue
            p=c.binary_plan(case,REV,"reference")
            raw=(self.root/(case["id"]+"-reference")/"actions.bin").read_bytes()
            with self.subTest(case=case["id"]):
                with self.assertRaisesRegex(ValueError,"policy mismatch"):
                    c.verify_binary_policy(fam,"zero",p,raw)

    def test_binary_trace_mutation(self):
        p=self.root/"opaque-goal-1-reference/observations.bin"
        raw=p.read_bytes()
        p.write_bytes(bytes((raw[0]^1,))+raw[1:])
        self.reject("trace")

    def test_missing_receipt(self):
        (self.root/"abstract-1-reference/receipt.json").unlink()
        with self.assertRaises(FileNotFoundError):
            c.verify(self.root,REV,EXES,GRADER)

if __name__=="__main__":unittest.main(argv=[sys.argv[0]])
