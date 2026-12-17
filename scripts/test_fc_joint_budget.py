"""Finite full-action cross-check, actual budgeted wire, and archive."""
import hashlib
import itertools
import json
import pathlib
import subprocess
import sys
import time
import unittest
from collections import defaultdict
from fc_opaque_wire import Wire
from pilot_session_contract import exact, strict_json
from fc_joint_budget import Optimizer, CODES, PROBES, RECEIVE, NOOP

EXE=pathlib.Path(sys.argv.pop(1)).resolve()
EVIDENCE=pathlib.Path(sys.argv.pop(2)) if len(sys.argv)>2 and sys.argv[1]=="--evidence" else None
if EVIDENCE is not None:sys.argv.pop(1)
# Original v1 test model, loaded without altering its historical test file.
# It consumes only its executable CLI argument at import.
sys.argv.insert(1,str(EXE))
from test_fc_joint import model
EXPECTED=[
    [0,0,0,216,432,648,648],
    [0,0,0,72,72,72,72],
    [0,0,0,648,648,648,648],
    [0,0,0,72,216,216,216],
    [0,0,0,72,216,216,216],
    [0,0,0,72,144,216,216],
]
MIXED=[0,0,0,5184,10368,12960,12960]
ACTIONS=(*PROBES,RECEIVE,*((83,s) for s in CODES),*((149,x) for x in range(3)),NOOP)

def simulated(w,choose,h):
    actions=[];obs,_=model(w.raw,actions)
    for _ in range(h):
        actions.append(choose(obs,tuple(actions)))
        obs,g=model(w.raw,actions)
    obs,g=model(w.raw,actions)
    return actions,obs,g

def actual(w,choose,h,version="2"):
    args=[str(EXE),version,*map(str,w.raw)]
    if version=="2":args.append(str(h))
    deadline=time.monotonic()+5
    with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0) as child:
        try:
            wire=Wire(child.stdout.fileno(),child.stdin.fileno(),deadline)
            actions=[];obs=wire.receive(30)
            for _ in range(h):
                a=choose(obs,tuple(actions))
                wire.send(bytes(a));actions.append(a);obs+=wire.receive(4)
            child.stdin.close();wire.eof()
            if child.wait(timeout=max(.001,deadline-time.monotonic()))!=0 or child.stderr.read(1):
                raise AssertionError("invalid wire")
        finally:
            if child.poll() is None:child.kill()
            child.wait(timeout=2)
    want,g=model(w.raw,actions)
    if obs!=want:raise AssertionError("wire disagreement")
    raw=bytes(v for a in actions for v in a)
    p=subprocess.run([str(EXE),"grade",*args[1:]],input=raw,capture_output=True,timeout=5)
    if p.returncode or p.stderr or not exact(strict_json(p.stdout),g):
        raise AssertionError("grade disagreement")
    return dict(world=w.raw,budget=h,actions=raw.hex(),observations=obs.hex(),grade=g,weight=w.weight)

def full_tree(opt,belief,prefix,left):
    # Enumerate every semantic action class, including premature send/choice,
    # duplicate and no-op. No postponed-decision reduction, no memoization.
    if left==0:
        return sum(opt.worlds[i].weight for i in belief if model(opt.worlds[i].raw,prefix)[1]["passed"])
    scores=[]
    for a in ACTIONS:
        seq=prefix+(a,)
        groups=defaultdict(list)
        for i in belief:
            groups[model(opt.worlds[i].raw,seq)[0]].append(i)
        scores.append(sum(full_tree(opt,part,seq,left-1) for part in groups.values()))
    return max(scores)

class Tests(unittest.TestCase):
    def test_exact_curves_and_policy(self):
        for conditions in [(i,) for i in range(6)]+[tuple(range(6))]:
            opt=Optimizer(conditions)
            curve=opt.curve()
            expected=MIXED if len(conditions)>1 else [n*(1 if conditions==(2,) else 9) for n in EXPECTED[conditions[0]]]
            self.assertEqual(curve,expected)
            # Execute the actual policy against the prior v1 independent table
            # model at every horizon; no selected world passed to choose().
            for h in range(7):
                score=sum(w.weight for w in opt.worlds if simulated(w,opt.policy(h),h)[2]["passed"])
                self.assertEqual(score,curve[h])
            print("FC budget prior",conditions,"weighted optimal",curve,"denominator",sum(w.weight for w in opt.worlds),flush=True)

    def test_full_history_tree(self):
        checks=0
        for conditions in [(0,),(1,),(2,),(3,),(4,),(5,),tuple(range(6))]:
            opt=Optimizer(conditions)
            # Fixed initial projection (largest possible for erased/noise
            # retained in a small deterministic subset for brute force).
            full=next(iter(opt.initials.values()))
            # Spread selection across the prior, including the distinct
            # conditions and decoy values where they share this initial.
            n=min(18,len(full))
            belief=tuple(full[j*len(full)//n] for j in range(n))
            for h in range(5):
                self.assertEqual(full_tree(opt,belief,(),h),opt.solve(belief,0,False,h)[0])
                checks+=1
        self.assertEqual(checks,35)

    def test_actual_budget_wire_and_v1_compatibility(self):
        records=[]
        open_opt=Optimizer((0,))
        for h in range(7):
            count=0
            for w in open_opt.worlds:
                row=actual(w,open_opt.policy(h),h);row["prior"]="open";records.append(row)
                count+=row["grade"]["passed"]
                if h==6:
                    v1=actual(w,open_opt.policy(h),h,"1")
                    self.assertEqual(v1,{k:v for k,v in row.items() if k!="prior"})
            self.assertEqual(count,EXPECTED[0][h])
        mixed=Optimizer(tuple(range(6)))
        score=0
        by_condition=defaultdict(lambda:[0,0])
        for w in mixed.worlds:
            row=actual(w,mixed.policy(5),5);row["prior"]="mixed";records.append(row)
            score+=w.weight*row["grade"]["passed"]
            by_condition[w.raw[5]][0]+=row["grade"]["passed"];by_condition[w.raw[5]][1]+=1
        self.assertEqual(score,MIXED[5])
        raw=("".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in records)).encode("ascii")
        if EVIDENCE is not None:
            with EVIDENCE.open("xb") as f:f.write(raw)
        print("FC budget actual mixed h5 condition counts",dict(by_condition),flush=True)
        print("FC budget rows=%d sha256=%s executable_sha256=%s"%(len(records),hashlib.sha256(raw).hexdigest(),hashlib.sha256(EXE.read_bytes()).hexdigest()),flush=True)

    def test_wire_boundaries(self):
        args=[str(EXE),"2","1","4","3","2","1","0","0","0"]
        for h in range(7):
            # Zero budget returns initial bytes and a valid failure grade.
            a=args+[str(h)]
            p=subprocess.run(a,input=bytes(2*h),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,len(p.stdout),p.stderr),(0,30+4*h,b""))
            if h:
                p=subprocess.run(a,input=bytes(2*h-1),capture_output=True,timeout=5)
                self.assertEqual((p.returncode,len(p.stdout)),(2,30+4*(h-1)))
            for length in [2*h,2*h+1]+([2*h-1] if h else []):
                p=subprocess.run([str(EXE),"grade",*a[1:]],input=bytes(length),capture_output=True,timeout=5)
                self.assertEqual(p.returncode,0 if length==2*h else 2)
                if length==2*h:self.assertFalse(strict_json(p.stdout)["passed"])
                else:self.assertEqual(p.stdout,b"")
        for a in (args,args+["7"],args+["00"],args+["-1"],args+["6","0"],[str(EXE),"1",*args[2:],"6"]):
            p=subprocess.run(a,input=b"",capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))

if __name__=="__main__":unittest.main()
