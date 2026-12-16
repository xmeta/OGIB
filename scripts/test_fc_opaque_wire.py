"""Cross-language wire and reference checks, using actual Rust process."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import fc_opaque_wire as wire

EXE=pathlib.Path(sys.argv.pop(1)).resolve()
def plan(p=0,s=0,g=0,c=0):
    return {"schema":1,"run_id":"opaque-public","permutation":p,"start":s,"goal":g,
            "condition":c,"source_revision":"a"*40}
def reference(obs,actions):
    # Public task-aware fixture only. No operator plan argument.
    index=len(actions)
    if index<2:return wire.ACTIONS[index]
    def decode(frame):return frame.index(173)
    current=decode(obs[-4:])
    goal=decode(obs[8:12]) if 173 in obs[8:12] else 0
    a=decode(obs[12:16])^decode(obs[16:20])
    b=decode(obs[16:20])^decode(obs[20:24])
    effects=(a,b,next(x for x in range(3) if x not in (a,b)))
    delta=current^goal
    return wire.ACTIONS[effects.index(1 if delta==3 else delta)]

class Tests(unittest.TestCase):
    def test_all_worlds_live(self):
        counts=[0,0]
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            for c in range(2):
                for p in range(6):
                    for s in range(4):
                        for g in range(4):
                            src=root/"plan.json";src.write_text(json.dumps(plan(p,s,g,c)))
                            out=root/f"{c}-{p}-{s}-{g}"
                            r=wire.run(EXE,src,out,reference)
                            self.assertEqual(wire.verify(out,src,EXE),r)
                            self.assertEqual((r["action_bytes"],r["observation_bytes"]),(4,32))
                            counts[c]+=r["passed"]
        self.assertEqual(counts,[96,24])
    def test_erased_wire_no_grade_or_goal(self):
        # All goals, including different pass outcomes, have identical output
        # and exit status for fixed actions. Extra input is never executed.
        for p in range(6):
            for s in range(4):
                replies=[]
                for g in range(4):
                    a=bytes((17,93,201,255,17))
                    r=subprocess.run([str(EXE),"1",str(p),str(s),str(g),"1"],
                                     input=a,capture_output=True,timeout=3)
                    self.assertEqual((r.returncode,r.stderr),(0,b""))
                    self.assertEqual(r.stdout,wire.expected(plan(p,s,g,1),a[:4])[0])
                    replies.append(r.stdout)
                self.assertTrue(all(x==replies[0] for x in replies))
    def test_invalid_and_truncated(self):
        for args in [("2","0","0","0","0"),("1","06","0","0","0"),
                     ("1","6","0","0","0"),("1","0","4","0","0"),
                     ("1","0","0","4","0"),("1","0","0","0","2")]:
            r=subprocess.run([str(EXE),*args],input=b"",capture_output=True,timeout=3)
            self.assertEqual((r.returncode,r.stdout,r.stderr),(2,b"",b""))
        for n in range(4):
            r=subprocess.run([str(EXE),"1","0","0","0","0"],input=bytes(n),
                             capture_output=True,timeout=3)
            self.assertEqual((r.returncode,len(r.stdout),r.stderr),(2,16+4*n,b""))
    def test_receipt_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json";src.write_text(json.dumps(plan()))
            out=root/"result";r=wire.run(EXE,src,out,reference)
            for file in ("actions.bin","observations.bin"):
                path=out/file;raw=path.read_bytes();path.write_bytes(bytes((raw[0]^1,))+raw[1:])
                with self.assertRaises(ValueError):wire.verify(out,src,EXE)
                path.write_bytes(raw)
            bad=dict(r);bad["passed"]=not r["passed"]
            (out/"receipt.json").write_text(json.dumps(bad))
            with self.assertRaises(ValueError):wire.verify(out,src,EXE)
            (out/"receipt.json").write_text(json.dumps(r))
            src.write_text(json.dumps(plan(g=1)))
            with self.assertRaises(ValueError):wire.verify(out,src,EXE)
        for changes in ({"schema":True},{"condition":False},{"permutation":6},{"goal":4},
                        {"run_id":"bad id"},{"source_revision":"a"*39}):
            with self.assertRaises(ValueError):wire.load_plan(json.dumps(dict(plan(),**changes)).encode())
        with self.assertRaises(ValueError):wire.load_plan(b'{"schema":1,"schema":1}')

if __name__=="__main__":unittest.main()
