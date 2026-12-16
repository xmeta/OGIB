"""Trusted external process fixture and fixed synthetic faults."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import binary_gateway as gateway
from fc_opaque_wire import Wire

EXES=dict(zip(gateway.ADAPTERS,map(lambda p:pathlib.Path(p).resolve(),sys.argv[1:4])))
del sys.argv[1:4]
SCRIPT=pathlib.Path(gateway.__file__).resolve()

def plan(family,**kw):
    task={"schema":1,"run_id":"gateway-test","source_revision":"a"*40}
    if family=="opaque-goal":task.update(permutation=0,start=0,goal=1,condition=0)
    elif family=="bilateral":task.update(mapping=0,local=0,remote=0,channel=0,budget=5)
    else:task.update(law=0,port=0,mapping=0,channel=0,disclosed=0,budget=6)
    _,_,_,_,a,o=gateway.ADAPTERS[family]
    return dict({"schema":1,"family":family,"task":task,"wall_ms":5000,
                 "action_bytes_cap":a,"observation_bytes_cap":o},**kw)

def actions(family):
    if family=="opaque-goal":return [bytes((17,)),bytes((93,)),bytes((17,)),bytes((17,))]
    if family=="bilateral":return [bytes(x) for x in ((1,0,0,0),(1,1,0,0),(2,0,0,0),(3,17,17,0),(4,0,93,93))]
    g=b"OGTG1"+bytes((0,6,6,0,4,1,3,2,3,3,1,3,1,3,2))
    g+=bytes(x for row in ((1,0,1,2,0),(1,0,1,2,0),(2,2,1,3,0),(2,2,1,4,0),(0,3,5,1,0),(0,4,5,1,0)) for x in row)
    c=b"OGPC1"+bytes((0,2,3,0,1,4,5))
    return [gateway.civilization.frame(bytes(x)) for x in ((1,0,2,1),(2,0),(2,1),(3,),(4,17,17))]+[
        gateway.civilization.frame(bytes((5,0,93,93,len(g),len(c)))+g+c)]

class Tests(unittest.TestCase):
    def start(self,root,p,exe=None):
        src=root/"plan.json";src.write_text(json.dumps(p));out=root/"out"
        exe=exe or EXES[p["family"]]
        child=subprocess.Popen([sys.executable,str(SCRIPT),str(exe),str(src),str(out)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
        self.addCleanup(child.stdin.close);self.addCleanup(child.stdout.close);self.addCleanup(child.stderr.close)
        self.addCleanup(lambda:(child.kill() if child.poll() is None else None,child.wait(timeout=5)))
        import time
        wire=Wire(child.stdout.fileno(),child.stdin.fileno(),time.monotonic()+10)
        return child,src,out,wire
    def test_live_three_families(self):
        for family in EXES:
            with self.subTest(family=family),tempfile.TemporaryDirectory() as td:
                p=plan(family);child,src,out,w=self.start(pathlib.Path(td),p)
                _,_,initial,reply,_,_=gateway.ADAPTERS[family]
                obs=w.receive(initial);raw=b""
                for a in actions(family):
                    w.send(a);raw+=a;obs+=w.receive(reply)
                w.eof();self.assertEqual(child.wait(timeout=5),0)
                r=gateway.verify(out,src,EXES[family])
                self.assertEqual(r["resources"]["action_count"],len(actions(family)))
                self.assertEqual((out/"actions.bin").read_bytes(),raw)
                self.assertEqual((out/"observations.bin").read_bytes(),obs)
                self.assertTrue(r["task_receipt"]["passed"] if family=="opaque-goal" else
                    r["task_receipt"]["result"]["status"]=="passed" if family=="bilateral" else
                    r["task_receipt"]["result"]["outcome"]["passed"])
                for field,value in (("action_count",True),("exchange_wall_ns",10**15),("cpu_ns",0)):
                    bad=json.loads(json.dumps(r));bad["resources"][field]=value
                    (out/"receipt.json").write_text(json.dumps(bad))
                    with self.assertRaises(ValueError):gateway.verify(out,src,EXES[family])
                (out/"receipt.json").write_text(json.dumps(r))
                (out/"observations.bin").write_bytes(obs[:-1])
                with self.assertRaises(ValueError):gateway.verify(out,src,EXES[family])
    def test_zero_and_exhausted(self):
        for family in ("bilateral","civilization"):
            for budget in (0,1):
                with tempfile.TemporaryDirectory() as td:
                    p=plan(family);p["task"]["budget"]=budget
                    child,src,out,w=self.start(pathlib.Path(td),p)
                    _,_,initial,reply,_,_=gateway.ADAPTERS[family]
                    w.receive(initial)
                    if budget:w.send(bytes(4) if family=="bilateral" else bytes(2));w.receive(reply)
                    self.assertEqual(child.wait(timeout=5),0)
                    self.assertEqual(gateway.verify(out,src,EXES[family])["task_receipt"]["result"]["status"],"exhausted")
    def test_limits_disconnect_and_pipeline(self):
        for mode in ("action-cap","observation-cap","timeout","disconnect","pipeline","oversize"):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as td:
                family="civilization" if mode=="oversize" else "bilateral"
                p=plan(family)
                if mode=="action-cap":p["action_bytes_cap"]=3
                if mode=="observation-cap":p["observation_bytes_cap"]=3
                if mode=="timeout":p["wall_ms"]=500
                child,src,out,w=self.start(pathlib.Path(td),p)
                if mode!="observation-cap":
                    w.receive(gateway.ADAPTERS[family][2])
                    if mode=="disconnect":child.stdin.close()
                    elif mode=="pipeline":w.send(bytes(8))
                    elif mode=="action-cap":w.send(bytes(4))
                    elif mode=="oversize":w.send(bytes((0,187)))
                self.assertEqual(child.wait(timeout=5),2)
                self.assertFalse((out/"receipt.json").exists())
    def test_faulty_evaluator(self):
        # Fixed synthetic executables write only test bytes, never agent input.
        for mode in ("wrong","premature","truncated","hang","extra-terminal"):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as td:
                root=pathlib.Path(td);exe=root/"fault"
                p=plan("bilateral",wall_ms=500)
                if mode=="extra-terminal":p["task"]["budget"]=0
                initial=gateway.prediction(p,b"")[0]
                bodies={"wrong":f"os.write(1,{bytes(4)!r})",
                    "premature":f"os.write(1,{initial+bytes(4)!r});time.sleep(2)",
                    "truncated":f"os.write(1,{initial[:2]!r})",
                    "hang":"time.sleep(2)",
                    "extra-terminal":f"os.write(1,{initial+b'x'!r})"}
                exe.write_text("#!/usr/bin/python3\nimport os,time\n"+bodies[mode]+"\n")
                exe.chmod(0o700)
                child,src,out,w=self.start(root,p,exe)
                self.assertEqual(child.wait(timeout=5),2)
                self.assertEqual(child.stdout.read(),b"")
                self.assertFalse((out/"receipt.json").exists())
    def test_plan_validation(self):
        for kw in ({"schema":True},{"family":[]},{"wall_ms":0},{"action_bytes_cap":33},{"observation_bytes_cap":True}):
            with self.assertRaises(ValueError):gateway.load(json.dumps(dict(plan("bilateral"),**kw)).encode())
        with self.assertRaises(ValueError):gateway.load(b'{"schema":1,"schema":1}')

if __name__=="__main__":unittest.main()
