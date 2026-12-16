"""Actual Rust process and controlled local fault fixtures (POSIX)."""
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

from live_pilot import run
from live_policies import reference
from pilot_session_contract import expected_transcript

EXE=pathlib.Path(sys.argv.pop(1)).resolve()

def plan(domain="causal",seed="42",budget=3,policy="reference-v1"):
    return {"schema":1,"run_id":"live","repeat":0,"domain":domain,"seed":seed,
            "budget":budget,"policy":policy,"source_revision":"a"*40}

class Tests(unittest.TestCase):
    def test_live_adaptation_and_receipts(self):
        cases=[
            ("abstract","0",1,"reference-v1","passed",1,"1 submit 77\n"),
            ("abstract","42",1,"reference-v1","passed",1,"1 submit 30\n"),
            ("causal","42",3,"reference-v1","passed",3,"1 probe 0\n2 probe 1\n3 submit 30\n"),
            ("memory","0",5,"reference-v1","passed",5,"1 advance\n2 advance\n3 advance\n4 advance\n5 submit 5\n"),
            ("engineering","0",1,"reference-v1","passed",1,"1 submit 10\n"),
            ("causal","42",2,"reference-v1","exhausted",2,"1 probe 0\n2 probe 1\n"),
            ("memory","0",0,"reference-v1","exhausted",0,""),
            ("abstract","0",1,"zero-v1","failed",1,"1 submit 0\n"),
        ]
        with tempfile.TemporaryDirectory() as temp:
            root=pathlib.Path(temp)
            for i,(d,s,b,p,status,used,wire) in enumerate(cases):
                with self.subTest(domain=d,seed=s,budget=b,policy=p):
                    src=root/"plan.json"; dest=root/str(i)
                    src.write_text(json.dumps(plan(d,s,b,p)),encoding="utf-8")
                    receipt=run(EXE,src,dest)
                    self.assertEqual((receipt["status"],receipt["used"]),(status,used))
                    self.assertEqual((dest/"requests.txt").read_bytes(),wire.encode())
                    self.assertEqual(receipt["policy"],p)
                    for key,file in [("plan","plan.json"),("requests","requests.txt"),("responses","responses.jsonl")]:
                        self.assertEqual(receipt[key+"_sha256"],hashlib.sha256((dest/file).read_bytes()).hexdigest())
                    self.assertEqual(receipt["executable_sha256"],hashlib.sha256(EXE.read_bytes()).hexdigest())
                    self.assertEqual(json.loads((dest/"receipt.json").read_text()),receipt)
                    self.assertFalse((dest/"receipt.json.tmp").exists())
            with self.assertRaises(FileExistsError):
                run(EXE,src,dest)

    def test_policy_observation_dependence(self):
        # Synthetic observations, no seed or private state.
        for y,b,t in [(9,2,7),(15,4,5)]:
            h=[{"observation":{"kind":"abstract","examples":[[0,b],[1,y]],"target":t}}]
            self.assertEqual(reference(h),f"submit {(y-b)*t+b}")

    def test_invalid_plan_never_launches(self):
        with tempfile.TemporaryDirectory() as temp:
            root=pathlib.Path(temp); src=root/"plan.json"
            for i,change in enumerate([{"policy":"unknown"},{"requests":[]},{"seed":42},
                                       {"budget":True},{"repeat":-1},{"schema":2}]):
                src.write_text(json.dumps(dict(plan(),**change)))
                dest=root/str(i)
                with patch("live_pilot.subprocess.Popen") as launch:
                    with self.assertRaises(ValueError):
                        run(EXE,src,dest)
                    launch.assert_not_called()
                self.assertFalse(dest.exists())

    def test_malformed_stalled_and_trailing_outputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root=pathlib.Path(temp); src=root/"plan.json"
            src.write_text(json.dumps(plan(budget=0)))
            terminal=(json.dumps(expected_transcript("causal","42",0,[])[0])+"\n").encode()
            cases=[
                ("bad-json","print('{}',flush=True)"),
                ("truncated","import os; os.write(1,b'{')"),
                ("oversize","import os; os.write(1,b'x'*4096)"),
                ("stall","import time; time.sleep(5)"),
                ("extra","import os; os.write(1,"+repr(terminal+b"{}\n")+")"),
                ("bad-exit","import os; os.write(1,"+repr(terminal)+"); raise SystemExit(7)"),
                ("bad-encoding","import os; os.write(1,b'\\xef\\xbb\\xbf'+"+repr(terminal)+")"),
            ]
            for name,body in cases:
                with self.subTest(name=name):
                    fixture=root/(name+".py"); dest=root/name
                    fixture.write_text("#!"+sys.executable+"\n"+body+"\n",encoding="utf-8")
                    fixture.chmod(0o700)
                    with self.assertRaises((RuntimeError,ValueError,TimeoutError)):
                        run(fixture,src,dest,timeout=0.5 if name=="stall" else 5)
                    self.assertFalse((dest/"receipt.json").exists())
            with patch("live_pilot.os.replace",side_effect=OSError("injected")):
                with self.assertRaises(OSError):
                    run(EXE,src,root/"publish-fail")
            self.assertFalse((root/"publish-fail"/"receipt.json").exists())

if __name__=="__main__":
    unittest.main()
