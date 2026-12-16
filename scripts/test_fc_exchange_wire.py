import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import fc_exchange_wire as wire

EXE=pathlib.Path(sys.argv.pop(1)).resolve()
def plan(m=0,a=0,b=0,c=0,budget=5):
    return {"schema":1,"run_id":"bilateral","mapping":m,"local":a,"remote":b,
            "channel":c,"budget":budget,"source_revision":"a"*40}
def reference(obs,actions):
    # Two probes identify offset and orientation. Uses only public wire.
    k=len(actions)//4
    if k<2:return bytes((1,k,0,0))
    if k==2:return bytes((2,0,0,0))
    a,b=obs[5:7],obs[9:11]
    flip=0 if a[0]!=b[0] else 1
    c=bytearray(a);c[1-flip]=110-c[1-flip]
    d=bytes(110-x for x in a)
    codes=(a,b,bytes(c),d)
    if k==3:return bytes((3,*codes[obs[1]],0))
    remote=obs[13:15]
    choice=codes.index(remote) if remote in codes else 0
    return bytes((4,choice,*d))

class Tests(unittest.TestCase):
    def test_all_worlds_and_controls(self):
        counts=[0,0]
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            for c in range(2):
                for m in range(8):
                    for a in range(4):
                        for b in range(4):
                            src=root/"plan.json";src.write_text(json.dumps(plan(m,a,b,c)))
                            out=root/f"{c}-{m}-{a}-{b}"
                            r=wire.run(EXE,src,out,reference)
                            self.assertEqual(wire.verify(out,src,EXE),r)
                            grade=r["result"]
                            self.assertEqual(grade["actions"],5)
                            self.assertEqual(grade["probe_count"],2)
                            self.assertEqual((grade["inbound_bytes"],grade["outbound_bytes"]),
                                             (2,2) if c==0 else (0,0))
                            self.assertEqual((r["action_bytes"],r["observation_bytes"]),(20,24))
                            counts[c]+=grade["status"]=="passed"
                            self.assertEqual(grade["status"]=="passed",c==0 or a==b==0)
        self.assertEqual(counts,[128,8])
    def direct(self,p,actions):
        return subprocess.run([str(EXE),"1",*(str(p[k]) for k in
             ("mapping","local","remote","channel","budget"))],input=actions,capture_output=True,timeout=3)
    def test_blocked_no_grade_leak(self):
        actions=bytes((1,0,0,0,1,1,0,0,2,0,0,0,3,17,17,0,4,0,93,93))
        # Include all remote values, commit and terminal transport.
        for m in range(8):
            for a in range(4):
                outputs=[]
                for b in range(4):
                    p=plan(m,a,b,1);r=self.direct(p,actions)
                    self.assertEqual((r.returncode,r.stderr),(0,b""))
                    self.assertEqual(r.stdout,wire.expected(p,actions)[0])
                    outputs.append(r.stdout)
                self.assertTrue(all(x==outputs[0] for x in outputs))
    def test_boundaries_and_invalid(self):
        for budget in range(9):
            p=plan(budget=budget)
            actions=bytes((255,1,2,3))*budget
            r=self.direct(p,actions)
            self.assertEqual((r.returncode,r.stderr),(0,b""))
            self.assertEqual(r.stdout,wire.expected(p,actions)[0])
        # Valid early commit is terminal even if incorrect; extra bytes ignored.
        p=plan(budget=8);a=bytes((4,0,93,93))
        r=self.direct(p,a+bytes(32))
        self.assertEqual((r.returncode,r.stdout),(0,wire.expected(p,a)[0]))
        with self.assertRaises(ValueError):wire.expected(p,a+bytes(4))
        for n in range(4):
            r=self.direct(plan(),bytes(n))
            self.assertEqual((r.returncode,len(r.stdout)),(2,4))
        # Duplicate receives/sends, invalid padding, probe and commit fields.
        actions=bytes((2,0,0,0,2,0,0,0,3,17,17,0,3,93,93,0,
                       1,0,1,0,1,3,0,0,4,4,17,17,4,0,0,0))
        p=plan(budget=8);r=self.direct(p,actions)
        self.assertEqual((r.returncode,r.stdout),(0,wire.expected(p,actions)[0]))
        for args in [("2","0","0","0","0","5"),("1","8","0","0","0","5"),
                     ("1","0","4","0","0","5"),("1","0","0","4","0","5"),
                     ("1","0","0","0","2","5"),("1","0","0","0","0","9")]:
            r=subprocess.run([str(EXE),*args],input=b"",capture_output=True,timeout=3)
            self.assertEqual((r.returncode,r.stdout,r.stderr),(2,b"",b""))
    def test_receipt_and_plan(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json";src.write_text(json.dumps(plan()))
            out=root/"run";good=wire.run(EXE,src,out,reference)
            for file in ("actions.bin","observations.bin"):
                path=out/file;raw=path.read_bytes();path.write_bytes(bytes((raw[0]^1,))+raw[1:])
                with self.assertRaises(ValueError):wire.verify(out,src,EXE)
                path.write_bytes(raw)
            bad=json.loads(json.dumps(good));bad["result"]["verdict"]["partner_correct"]=False
            (out/"receipt.json").write_text(json.dumps(bad))
            with self.assertRaises(ValueError):wire.verify(out,src,EXE)
            (out/"receipt.json").write_text(json.dumps(good))
            src.write_text(json.dumps(plan(b=1)))
            with self.assertRaises(ValueError):wire.verify(out,src,EXE)
        for bad in ({"schema":True},{"channel":False},{"mapping":8},{"budget":9},{"run_id":"a b"}):
            with self.assertRaises(ValueError):wire.load_plan(json.dumps(dict(plan(),**bad)).encode())
        with self.assertRaises(ValueError):wire.load_plan(b'{"schema":1,"schema":1}')
if __name__=="__main__":unittest.main()
