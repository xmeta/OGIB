"""Compare actual Rust replay with the separate Python grade, not simulated Rust."""
import itertools
import json
import pathlib
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import binary_gateway as gateway
import binary_fixture_policy as policy
import grade_differential as diff

GRADER=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
EXES=dict(zip(gateway.ADAPTERS,(pathlib.Path(sys.argv.pop(1)).resolve(strict=True) for _ in range(3))))

def plan(family,**fields):
    task={"schema":1,"run_id":"grade-diff","source_revision":"a"*40,**fields}
    _,_,_,_,a,o=gateway.ADAPTERS[family]
    return {"schema":1,"family":family,"task":task,"wall_ms":5000,
            "action_bytes_cap":a,"observation_bytes_cap":o}
def trace(p,mode):
    actions=[];raw=b""
    while True:
        obs,done=gateway.prediction(p,raw)
        if done:return raw
        a=policy.choose("binary-"+p["family"]+"-"+mode,obs,actions)
        actions.append(a);raw+=a
def direct(p,raw):
    return diff.compare(GRADER,p,raw)
def civil_submit(law,rng,index):
    # Diverse valid graph sizes, disconnected structures, parallel links,
    # static/adaptive priority rules and incorrect scientific predictions.
    caps=[rng.randrange(1,9) for _ in range(6)]
    if index%4==0:caps=[4,3,3,1,1,2]
    pred=law if index%3 else law^1
    kinds=[0,1,2,3,3,3]
    rows=[(1,0,1,2,rng.randrange(2)),(1,0,1,2,law),
          (2,2,1,3,0),(2,2,1,4,0),(0,3,5,1,0),(0,4,5,1,0)]
    if index%4==1:rows=rows[:1]+rows[2:3]+rows[4:5]
    if index%4==2:rows.append((0,3,4,rng.randrange(1,5),0))
    if index%4==3:
        kinds.insert(5,3);caps.insert(5,2)
        rows=[(*row[:2],6,*row[3:]) if row[0]==0 else row for row in rows]
        rows.append((0,4,5,1,0))
        rows.append((0,5,6,1,0))
    m=len(rows);n=len(caps)
    graph=b"OGTG1"+bytes((pred,n,m))+bytes(x for pair in zip(kinds,caps) for x in pair)
    graph+=bytes(x for row in rows for x in row)
    def order():
        a=list(range(m));rng.shuffle(a);return bytes(a)
    nr=index%5
    control=b"OGPC1"+bytes((nr,))
    for j in range(nr):
        field=(index+j)%5
        idx=rng.randrange(n) if field==0 else rng.randrange(2) if field==1 else rng.randrange(m) if field==4 else 0
        threshold=rng.randrange(1,13 if field==0 else 9 if field==1 else 5 if field==2 else 2)
        control+=bytes((field,idx,threshold))+order()
    control+=order()
    if gateway.civilization.artifact(graph,control) is None:raise AssertionError("invalid generated design")
    return bytes((5,rng.randrange(2),17,93,len(graph),len(control)))+graph+control

class Tests(unittest.TestCase):
    def test_all_opaque_worlds(self):
        n=0
        for c,p,s,g in itertools.product(range(2),range(6),range(4),range(4)):
            q=plan("opaque-goal",permutation=p,start=s,goal=g,condition=c)
            for mode in ("reference","zero"):
                direct(q,trace(q,mode));n+=1
            direct(q,bytes((255,93,0,201)));n+=1
        self.assertEqual(n,576)
        print("opaque grade comparisons:",n,flush=True)
    def test_bilateral_worlds(self):
        n=0
        for c,m,a,b in itertools.product(range(2),range(8),range(4),range(4)):
            p=plan("bilateral",mapping=m,local=a,remote=b,channel=c,budget=5)
            direct(p,trace(p,"reference"));n+=1
            # early commit (correct or wrong), without exchange, and exhaustion
            direct(p,bytes((4,b,17,93)));n+=1
            p["task"]["budget"]=(m+a+b)%9
            direct(p,trace(p,"zero"));n+=1
        self.assertEqual(n,768)
        print("bilateral grade comparisons:",n,flush=True)
    def test_civilization_worlds_and_artifacts(self):
        n=0
        for d,c,law,port,m in itertools.product(range(2),range(2),range(2),range(2),range(8)):
            p=plan("civilization",law=law,port=port,mapping=m,channel=c,disclosed=d,budget=6-d)
            direct(p,trace(p,"reference"));n+=1
            p["task"]["budget"]=(m+law+port)%9
            direct(p,trace(p,"zero"));n+=1
        rng=random.Random(20261216)
        frame=gateway.civilization.frame
        for i in range(160):
            law=i%2
            p=plan("civilization",law=law,port=i//2%2,mapping=i%8,channel=i//8%2,disclosed=i//16%2,budget=4)
            submission=civil_submit(law,rng,i)
            raw=b"".join(map(frame,(bytes((3,)),bytes((4,17,93)),submission)))
            direct(p,raw);n+=1
            # Mutated magic or length must be scored as invalid, then exhaust.
            bad=bytearray(submission);bad[6]=255
            raw=b"".join(map(frame,(bytes(bad),b"",b"",b"")))
            direct(p,raw);n+=1
        self.assertEqual(n,576)
        print("civilization grade comparisons:",n,flush=True)
    def test_actual_wire_receipts(self):
        for family,fields in (
            ("opaque-goal",dict(permutation=5,start=2,goal=1,condition=0)),
            ("bilateral",dict(mapping=7,local=3,remote=2,channel=0,budget=5)),
            ("civilization",dict(law=1,port=1,mapping=7,channel=0,disclosed=0,budget=6))):
            p=plan(family,**fields)
            for mode in ("reference","zero"):
                with tempfile.TemporaryDirectory() as td:
                    root=pathlib.Path(td);src=root/"plan.json";out=root/"out"
                    src.write_text(json.dumps(p))
                    # Fixed trusted operator process, actual binary gateway.
                    from fc_opaque_wire import Wire
                    import time
                    proc=subprocess.Popen([sys.executable,gateway.__file__,str(EXES[family]),str(src),str(out)],
                        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
                    try:
                        w=Wire(proc.stdout.fileno(),proc.stdin.fileno(),time.monotonic()+10)
                        initial,reply=policy.SIZES[family]
                        obs=w.receive(initial);actions=[]
                        while not policy.terminal(family,obs,actions):
                            a=policy.choose("binary-"+family+"-"+mode,obs,actions)
                            w.send(a);actions.append(a);obs+=w.receive(reply)
                        w.eof();self.assertEqual(proc.wait(timeout=5),0)
                        diff.compare_receipt(GRADER,out,src,EXES[family])
                        # Deliberately wrong Rust grade must fail closed.
                        with patch.object(diff.subprocess,"run",return_value=subprocess.CompletedProcess([],0,b"{}",b"")):
                            with self.assertRaises(ValueError):diff.compare_receipt(GRADER,out,src,EXES[family])
                    finally:
                        if proc.poll() is None:proc.kill()
                        proc.wait(timeout=3)
                        proc.stdin.close();proc.stdout.close();proc.stderr.close()
    def test_raw_outcome_schema(self):
        p=plan("civilization",law=1,port=1,mapping=7,channel=0,disclosed=0,budget=6)
        raw=trace(p,"reference")
        keys=gateway.ADAPTERS["civilization"][1]
        # Use actual Rust output as the positive fixture, not a constructed
        # Python summary. Mutations exercise compare's actual parsing path.
        actual=subprocess.run([str(GRADER),"1","civilization",
            *(str(p["task"][k]) for k in keys)],input=raw,capture_output=True,timeout=5)
        self.assertEqual((actual.returncode,actual.stderr),(0,b""))
        good=json.loads(actual.stdout)
        expected=direct(p,raw)
        self.assertTrue(expected["outcome"]["passed"])
        def check(obj,valid):
            result=subprocess.CompletedProcess([],0,json.dumps(obj).encode(),b"")
            with patch.object(diff.subprocess,"run",return_value=result):
                if valid:self.assertEqual(direct(p,raw),expected)
                else:
                    with self.assertRaises(ValueError):direct(p,raw)
        check(good,True)
        for name in ("graph","policy"):
            for value in ("0"*64,None,False,{},expected["outcome"][name+"_sha256"]):
                with self.subTest(artifact=name,duplicate=value):
                    bad=json.loads(actual.stdout)
                    bad["outcome"][name+"_sha256"]=value
                    check(bad,False)
            for value in (None,True,{}, "a", "AB", "00 00", "zz", "00"*89):
                bad=json.loads(actual.stdout);bad["outcome"][name+"_hex"]=value
                check(bad,False)
            bad=json.loads(actual.stdout);del bad["outcome"][name+"_hex"]
            check(bad,False)
        bad=json.loads(actual.stdout);bad["outcome"]["extra"]=0;check(bad,False)
        bad=json.loads(actual.stdout);bad["extra"]=0;check(bad,False)
        bad=json.loads(actual.stdout);bad["outcome"]=None;check(bad,False)
        bad=json.loads(actual.stdout);bad["outcome"]["graph_cost"]=True;check(bad,False)
        bad=json.loads(actual.stdout);bad["outcome"]["internal_unmet"][0]+=1;check(bad,False)
        print("raw Rust outcome schema: 1 positive + 33 negative cases",flush=True)
    def test_reject_nonterminal_and_malformed(self):
        for family,args,raw in (
            ("opaque-goal",[0,0,0,0],b""),
            ("opaque-goal",[0,0,0,0],bytes(5)),
            ("bilateral",[0,0,0,0,1],bytes(3)),
            ("bilateral",[0,0,0,0,0],bytes(4)),
            ("civilization",[0,0,0,0,0,1],b"\x00\xbb"),
            ("civilization",[0,0,0,0,0,1],b"\x00\x04\x01"),
            ("civilization",[0,0,0,0,0,0],bytes(2))):
            r=subprocess.run([str(GRADER),"1",family,*map(str,args)],input=raw,capture_output=True,timeout=5)
            self.assertEqual((r.returncode,r.stdout,r.stderr),(2,b"",b""))
if __name__=="__main__":unittest.main()
