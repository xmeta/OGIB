"""End-to-end public wire protocol and receipt checks."""
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pilot_run import run
from pilot_session_contract import expected_transcript, strict_json, exact

EXE=str(pathlib.Path(sys.argv.pop(1)).resolve())
def session(domain,seed,budget,wire,version="1"):
    return subprocess.run([EXE,version,domain,str(seed),str(budget)],input=wire,
                          capture_output=True,timeout=10,check=False)
def response(result):
    return [strict_json(line) for line in result.stdout.splitlines()]

class Tests(unittest.TestCase):
    def test_all_domains_and_boundaries(self):
        cases=[
            ("abstract","0",1,["observe","submit 77"],"passed"),
            ("causal","42",3,["probe 0","probe 1","submit 30"],"passed"),
            ("memory","0",5,["advance"]*4+["submit 5"],"passed"),
            ("engineering","0",1,["submit 10"],"passed"),
            ("causal","0",2,["probe 0","probe 1"],"exhausted"),
            ("abstract","0",1,["probe 1"],"exhausted"),
            ("abstract","18446744073709551615",1,["submit 21"],"passed"),
            ("engineering","0",1,["submit 9"],"failed"),
            ("memory","0",0,[],"exhausted"),
        ]
        for d,s,b,requests,final in cases:
            with self.subTest(d=d,s=s,b=b,requests=requests):
                wire="".join(f"{i} {c}\n" for i,c in enumerate(requests,1)).encode()
                r=session(d,s,b,wire)
                self.assertEqual(r.returncode,0,r.stderr)
                actual=response(r)
                self.assertTrue(exact(actual,expected_transcript(d,s,b,requests)))
                self.assertEqual(actual[-1]["status"],final)

    def test_invalid_frames_and_incomplete(self):
        for wire in [b"",b"1 probe 0",b"2 observe\n",b"01 observe\n",b"1  observe\n",
                     b"1 observe\r\n",b"1 reset\n",b"1 submit 4294967296\n",
                     b"1 probe +1\n",b"1 \xff\n",b"x"*129+b"\n",
                     b"1 observe\n1 submit 77\n"]:
            with self.subTest(wire=wire):
                self.assertEqual(session("abstract",0,2,wire).returncode,2)
        wire="".join(f"{i} observe\n" for i in range(1,1025)).encode()
        self.assertEqual(session("abstract",0,1,wire).returncode,2)
        for seed,budget,version in [("18446744073709551616",1,"1"),("00",1,"1"),(0,257,"1"),(0,1,"2")]:
            self.assertEqual(session("abstract",seed,budget,b"",version).returncode,2)
        # Terminal response is final; a pipelined second submission is never executed.
        result=session("abstract",0,2,b"1 submit 77\n2 submit 0\n")
        self.assertEqual(result.returncode,0)
        self.assertEqual(len(response(result)),2)
        self.assertEqual(response(result)[-1]["status"],"passed")

    def test_manifest_binding_and_invalid_runs(self):
        plan={"schema":1,"run_id":"fixture","repeat":0,"domain":"causal","seed":"42",
              "budget":3,"source_revision":"a"*40,"requests":["probe 0","probe 1","submit 30"]}
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp); p=root/"input.json"; out=root/"run"
            p.write_text(json.dumps(plan))
            receipt=run(EXE,p,out)
            self.assertEqual(receipt["status"],"passed")
            for name in ("plan","requests","responses"):
                filename={"plan":"plan.json","requests":"requests.txt","responses":"responses.jsonl"}[name]
                self.assertEqual(receipt[name+"_sha256"],hashlib.sha256((out/filename).read_bytes()).hexdigest())
            self.assertEqual(receipt["executable_sha256"],hashlib.sha256(pathlib.Path(EXE).read_bytes()).hexdigest())
            self.assertEqual(strict_json((out/"receipt.json").read_bytes()),receipt)
            with self.assertRaises(FileExistsError):
                run(EXE,p,out)
            for i,change in enumerate([{"repeat":True},{"schema":2},{"requests":["probe 0"]},
                                       {"requests":plan["requests"]+["submit 0"]},{"seed":42}]):
                p.write_text(json.dumps(dict(plan,**change)))
                dest=root/f"invalid{i}"
                with self.assertRaises(ValueError):
                    run(EXE,p,dest)
                self.assertFalse((dest/"receipt.json").exists())
            p.write_text(json.dumps(dict(plan,repeat=1)))
            self.assertEqual(run(EXE,p,root/"repeat")["repeat"],1)
            # A trusted executable with incorrect/truncated output must not publish a score.
            with patch("pilot_run.subprocess.run",return_value=subprocess.CompletedProcess([],0,b'{}\n',b'')):
                with self.assertRaises(RuntimeError):
                    run(EXE,p,root/"bad-output")
            self.assertFalse((root/"bad-output"/"receipt.json").exists())
            with patch("pilot_run.os.replace",side_effect=OSError("injected")):
                with self.assertRaises(OSError):
                    run(EXE,p,root/"bad-publish")
            self.assertFalse((root/"bad-publish"/"receipt.json").exists())

    def test_strict_utf8_and_no_receipt_on_bad_encoding(self):
        plan={"schema":1,"run_id":"encoding","repeat":0,"domain":"memory","seed":"0",
              "budget":0,"source_revision":"a"*40,"requests":[]}
        response_text=json.dumps(expected_transcript("memory","0",0,[])[0])
        plan_text=json.dumps(plan)
        def malformed(text):
            # ASCII LF after each malformed response isolates encoding validation
            # from the runner's separate framing check.
            return [
                ("utf8-bom", b"\xef\xbb\xbf"+text.encode("utf-8")),
                ("utf16-le", text.encode("utf-16-le")),
                ("utf16-be", text.encode("utf-16-be")),
                ("utf16-bom", b"\xff\xfe"+text.encode("utf-16-le")),
                ("utf32-le", text.encode("utf-32-le")),
                ("utf32-be", text.encode("utf-32-be")),
                ("invalid-utf8", text.encode("utf-8")+b"\xff"),
                ("truncated-utf8", text.encode("utf-8")+b"\xe2\x82"),
            ]
        self.assertEqual(strict_json('{"text":"日本語"}'.encode("utf-8")), {"text":"日本語"})
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}'):
            with self.assertRaises(ValueError):
                strict_json(raw)
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp); p=root/"input.json"
            p.write_bytes(plan_text.encode("utf-8"))
            valid=response_text.encode("utf-8")+b"\n"
            with patch("pilot_run.subprocess.run",return_value=subprocess.CompletedProcess([],0,valid,b"")):
                self.assertEqual(run(EXE,p,root/"valid-response")["status"],"exhausted")
            for name,raw in malformed(response_text):
                with self.subTest(response_encoding=name):
                    dest=root/("response-"+name)
                    with patch("pilot_run.subprocess.run",return_value=subprocess.CompletedProcess([],0,raw+b"\n",b"")):
                        with self.assertRaises(ValueError):
                            run(EXE,p,dest)
                    self.assertFalse((dest/"receipt.json").exists())
                    self.assertFalse((dest/"receipt.json.tmp").exists())
            for name,raw in malformed(plan_text):
                with self.subTest(plan_encoding=name):
                    p.write_bytes(raw)
                    dest=root/("plan-"+name)
                    with patch("pilot_run.subprocess.run") as launch:
                        with self.assertRaises(ValueError):
                            run(EXE,p,dest)
                        launch.assert_not_called()
                    self.assertFalse(dest.exists())
            p.write_bytes(plan_text.encode("utf-8"))
            self.assertEqual(run(EXE,p,root/"actual-utf8")["status"],"exhausted")

if __name__=="__main__":
    unittest.main()
