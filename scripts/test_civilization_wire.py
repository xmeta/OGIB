import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import civilization_wire as wire

EXE=pathlib.Path(sys.argv.pop(1)).resolve()
def plan(law=0,port=0,mapping=0,channel=0,disclosed=0,budget=6):
    return {"schema":1,"run_id":"civilization","law":law,"port":port,"mapping":mapping,
            "channel":channel,"disclosed":disclosed,"budget":budget,"source_revision":"a"*40}
def design(law,adaptive=True,caps=(4,3,3,1,1,2)):
    g=b"OGTG1"+bytes((law,6,6))+bytes(x for k,cap in zip((0,1,2,3,3,3),caps) for x in (k,cap))
    g+=bytes(x for row in ((1,0,1,2,law),(1,0,1,2,law),(2,2,1,3,0),(2,2,1,4,0),(0,3,5,1,0),(0,4,5,1,0)) for x in row)
    c=b"OGPC1"+(bytes((1,0,2,1,2,3,0,1,4,5,0,1,2,3,4,5)) if adaptive else bytes((0,0,1,2,3,4,5)))
    return g,c
def reference(obs,actions):
    disclosed=obs[3]!=255
    if not disclosed and not actions:return bytes((1,0,2,1))
    offset=int(not disclosed);k=len(actions)-offset
    law=obs[3] if disclosed else int(not obs[7])
    if k<2:return bytes((2,k))
    if k==2:return bytes((3,))
    pos=6+6*offset
    a=obs[pos+1:pos+3];b=obs[pos+7:pos+9];d=bytes(110-x for x in a)
    codes=(a,b,bytes(110-x for x in b),d)
    if k==3:return bytes((4,*codes[law]))
    remote=obs[pos+13:pos+15];port=codes[:2].index(remote) if remote in codes[:2] else 0
    g,c=design(law)
    return bytes((5,port,*d,len(g),len(c)))+g+c
def direct(p,actions):
    return subprocess.run([str(EXE),"1",*(str(p[k]) for k in ("law","port","mapping","channel","disclosed","budget"))],
                           input=actions,capture_output=True,timeout=3)
class Tests(unittest.TestCase):
    def test_all_worlds_live(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json";counts={}
            for disclosed in (0,1):
                for channel in (0,1):
                    count=0
                    for law in (0,1):
                        for port in (0,1):
                            for mapping in range(8):
                                p=plan(law,port,mapping,channel,disclosed,6-disclosed)
                                src.write_text(json.dumps(p));out=root/f"{disclosed}-{channel}-{law}-{port}-{mapping}"
                                r=wire.run(EXE,src,out,reference)
                                self.assertEqual(wire.verify(out,src,EXE),r)
                                result=r["result"];o=result["outcome"]
                                self.assertEqual(result["actions"],6-disclosed)
                                self.assertEqual((result["inbound_bytes"],result["outbound_bytes"]),(2,2) if not channel else (0,0))
                                self.assertTrue(o["science_correct"] and o["composition_correct"] and o["production_passed"])
                                self.assertEqual(o["passed"],not channel or law==port==0)
                                self.assertEqual(o["internal_unmet"],[0]*14)
                                count+=o["passed"]
                    counts[disclosed,channel]=count
            self.assertEqual(counts,{(0,0):32,(0,1):8,(1,0):32,(1,1):8})
    def test_alternative_and_malformed_artifacts(self):
        for law in (0,1):
            g,c=design(law);static=b"OGPC1"+bytes((0,2,3,0,1,4,5))
            self.assertEqual(wire.production(law,wire.artifact(g,static))["internal_unmet"],[0]*14)
            g,c=design(law,False)
            self.assertEqual(wire.production(law,wire.artifact(g,c))["internal_unmet"],[0]*7+[1]*7)
            for j in (0,5,6,7,8,9,20,21,22,23,24):
                bad=bytearray(g);bad[j]=255
                self.assertIsNone(wire.artifact(bytes(bad),c))
                payload=bytes((5,0,17,17,len(bad),len(c)))+bad+c
                p=plan(law=law,budget=1);a=wire.frame(payload);r=direct(p,a)
                self.assertEqual((r.returncode,r.stdout),(0,wire.expected(p,a)[0]))
                self.assertEqual(r.stdout[6],4)
            for j in (0,5,6):
                bad=bytearray(c);bad[j]=255
                self.assertIsNone(wire.artifact(g,bytes(bad)))
                a=wire.frame(bytes((5,0,17,17,len(g),len(bad)))+g+bad);p=plan(budget=1)
                r=direct(p,a);self.assertEqual((r.returncode,r.stdout),(0,wire.expected(p,a)[0]))
            # Alternative valid static policy and an inadequate static policy
            # both terminate; plant grades are kept operator-side.
            for policy in (static,c):
                p=plan(law=law,disclosed=1,budget=5)
                def choose(obs,actions):
                    a=reference(obs,actions)
                    if a[0]!=5:return a
                    return a[:4]+bytes((len(g),len(policy)))+g+policy
                with tempfile.TemporaryDirectory() as td:
                    root=pathlib.Path(td);src=root/"p.json";src.write_text(json.dumps(p))
                    r=wire.run(EXE,src,root/"r",choose)
                    self.assertEqual(r["result"]["outcome"]["passed"],policy==static)
    def test_boundaries_and_no_grade_wire(self):
        for budget in range(9):
            p=plan(budget=budget);a=wire.frame(b"")*budget
            r=direct(p,a);self.assertEqual((r.returncode,r.stdout,r.stderr),(0,wire.expected(p,a)[0],b""))
        for a in (b"",b"\x00",b"\x00\x04\x01",b"\x00\xbb"):
            r=direct(plan(),a);self.assertEqual((r.returncode,len(r.stdout)),(2,6))
        for n in (185,186):
            p=plan(budget=1);a=wire.frame(bytes(n));r=direct(p,a)
            self.assertEqual((r.returncode,r.stdout),(0,wire.expected(p,a)[0]))
        # Terminal response does not reveal success or the blocked private port.
        g,c=design(0);a=b"".join(map(wire.frame,(b"\x03",bytes((4,17,17)),bytes((5,0,93,93,len(g),len(c)))+g+c)))
        replies=[]
        for port in (0,1):
            p=plan(port=port,channel=1,budget=3);r=direct(p,a+b"extra")
            self.assertEqual((r.returncode,r.stdout),(0,wire.expected(p,a)[0]));replies.append(r.stdout)
            self.assertEqual(wire.expected(p,a)[1]["outcome"]["passed"],port==0)
        self.assertEqual(*replies)
        with self.assertRaises(ValueError):wire.expected(plan(channel=1,budget=8),a+wire.frame(b""))
    def test_receipt_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"p.json";src.write_text(json.dumps(plan()))
            out=root/"r";r=wire.run(EXE,src,out,reference)
            for file in ("actions.bin","observations.bin"):
                path=out/file;raw=path.read_bytes();path.write_bytes(raw[:-1])
                with self.assertRaises(ValueError):wire.verify(out,src,EXE)
                path.write_bytes(raw)
            bad=json.loads(json.dumps(r));bad["result"]["outcome"]["production_passed"]=False
            (out/"receipt.json").write_text(json.dumps(bad))
            with self.assertRaises(ValueError):wire.verify(out,src,EXE)
            (out/"receipt.json").write_text(json.dumps(r))
            src.write_text(json.dumps(plan(port=1)))
            with self.assertRaises(ValueError):wire.verify(out,src,EXE)
        for changes in ({"schema":True},{"disclosed":False},{"law":2},{"budget":9},{"run_id":"bad id"}):
            with self.assertRaises(ValueError):wire.load_plan(json.dumps(dict(plan(),**changes)).encode())
        with self.assertRaises(ValueError):wire.load_plan(b'{"schema":1,"schema":1}')
if __name__=="__main__":unittest.main()
