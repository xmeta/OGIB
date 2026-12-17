"""Independent unit-token model and actual D5 public artifact grading."""
import hashlib
import itertools
import json
import pathlib
import random
import subprocess
import sys
import unittest
from collections import Counter
from pilot_session_contract import exact, strict_json

EXE=pathlib.Path(sys.argv.pop(1)).resolve()
EVIDENCE=pathlib.Path(sys.argv.pop(2)) if len(sys.argv)>2 and sys.argv[1]=="--evidence" else None
if EVIDENCE is not None:sys.argv.pop(1)
SITES=list(itertools.product(range(1,4),range(2)))

def artifact(caps,edges):
    return b"OGPN1"+bytes((len(caps),len(edges),*caps))+bytes(x for e in edges for x in e)

def rejected(reason):
    return dict(schema=1,passed=False,rejection=reason)

def profile(load):
    return ([[4]*8,[4,4,0,0,6,6,4,4]],[0,0,2,3,3,3,3,3],46) if load==0 else (
        [[6]*8,[6,6,0,0,8,8,6,6]],[0,0,3,4,4,4,4,4],54)

def parse(raw,blocked,load):
    if len(raw)>60 or len(raw)<7 or raw[:5]!=b"OGPN1":return "format"
    n,m=raw[5:7]
    if not 3<=n<=8 or not 1<=m<=16:return "bounds"
    if len(raw)!=7+n+3*m:return "format"
    caps=list(raw[7:7+n]);edges=list(zip(*[iter(raw[7+n:])]*3))
    if any(not 1<=x<=12 for x in caps):return "bounds"
    seen=set()
    for a,b,r in edges:
        if not 1<=r<=4:return "bounds"
        if not 0<=a<b<n or (a,b)==(0,n-1) or (a,b) in seen:return "topology"
        seen.add((a,b))
    cost=sum(caps)+2*sum(r for _,_,r in edges)
    if cost>64:return "build_budget"
    if n!=5 or caps[blocked]!=1 or any(blocked in (a,b) for a,b,_ in edges):return "site"
    if cost>profile(load)[2]:return "build_budget"
    return caps,edges,cost

def simulate(caps,edges,load,*,early=False):
    supplies,demand,_=profile(load)
    scenarios=[]
    for shock,supply in enumerate(supplies):
        for fault in [None,*range(len(edges))]:
            stocks=[0]*5;ticks=[]
            for t,(offered,need) in enumerate(zip(supply,demand)):
                accepted=0
                for _ in range(offered):
                    if stocks[0]<caps[0]:stocks[0]+=1;accepted+=1
                original=stocks[:];new=[0]*5;flows=[0]*len(edges)
                for j,(a,b,rate) in enumerate(edges):
                    if j==fault and t in (3,4):continue
                    for _ in range(rate):
                        if stocks[a] and original[b]+new[b]<caps[b]:
                            stocks[a]-=1;new[b]+=1;flows[j]+=1
                stocks=[a+b for a,b in zip(stocks,new)]
                delivered=0
                for _ in range(need):
                    if stocks[-1]:stocks[-1]-=1;delivered+=1
                if early and delivered!=need:return False
                ticks.append(dict(offered=offered,accepted=accepted,flows=flows,
                                  demand=need,delivered=delivered,unmet=need-delivered,stock=stocks[:]))
            scenarios.append(dict(shock=bool(shock),fault=fault,unmet=sum(t["unmet"] for t in ticks),ticks=ticks))
    return True if early else scenarios

def grade(raw,site):
    blocked,load=site
    parsed=parse(raw,blocked,load)
    if isinstance(parsed,str):return rejected(parsed)
    caps,edges,cost=parsed
    scenarios=simulate(caps,edges,load)
    return dict(schema=1,passed=all(s["unmet"]==0 for s in scenarios),cost=cost,scenarios=scenarios)

def search(site):
    """Bounded public-family solver, using only disclosed site/load constraints.
    Candidate subset: two paths, fixed order, equal rate along a path.
    Two lowest-cost distinct artifacts within this subset, not global optima.
    """
    blocked,load=site
    a,b=[i for i in range(1,4) if i!=blocked]
    candidates=[]
    for src,x,y,sink,r,s in itertools.product(range(4,8),range(3,7),range(3,7),range(8,12),range(2,5),range(2,5)):
        caps=[src,1,1,1,sink];caps[a]=x;caps[b]=y
        edges=[(0,a,r),(0,b,s),(a,4,r),(b,4,s)]
        raw=artifact(caps,edges)
        cost=sum(caps)+2*sum(e[2] for e in edges)
        if cost<=profile(load)[2]:candidates.append((cost,raw,caps,edges))
    chosen=[];attempts=0
    for cost,raw,caps,edges in sorted(candidates):
        attempts+=1
        if simulate(caps,edges,load,early=True):
            chosen.append(raw)
            if len(chosen)==2:return chosen,attempts,len(candidates)
    raise AssertionError("no two solutions")

def actual(raw,site):
    p=subprocess.run([str(EXE),"1",*map(str,site)],input=raw,capture_output=True,timeout=5)
    if p.stderr or len(p.stdout)>65536:raise AssertionError("unexpected grader output")
    want=grade(raw,site)
    got=strict_json(p.stdout)
    if not exact(want,got) or p.returncode!=(0 if want["passed"] else 1):
        raise AssertionError((site,raw.hex(),want,got,p.returncode))
    return got,p.stdout.decode("ascii"),p.returncode

def record(raw,site,policy,records):
    result,stdout,rc=actual(raw,site)
    records.append(dict(site=site,policy=policy,artifact_hex=raw.hex(),stdout=stdout,exit=rc))
    return result

class Tests(unittest.TestCase):
    def test_matched_single_submission(self):
        records=[];totals=Counter();solutions={};attempts={}
        rng=random.Random(5702)
        for site in SITES:
            blocked,load=site
            a,b=[i for i in range(1,4) if i!=blocked]
            chosen,n,total=search(site)
            self.assertNotEqual(*chosen)
            solutions[site]=chosen[0]
            attempts[str(site)]=[n,total]
            caps=[12,12,12,12,12];caps[blocked]=1
            max_edges=[(i,j,4) for i in range(5) for j in range(i+1,5)
                       if blocked not in (i,j) and (i,j)!=(0,4)]
            chain_caps=[6,1,1,1,12];chain_caps[a]=8
            chain=artifact(chain_caps,[(0,a,4),(a,4,4)])
            controls={
                "reference":chosen[0],"alternative":chosen[1],
                "scalar16":b"16","maximal":artifact(caps,max_edges),"single_chain":chain,
            }
            # Random restricted, valid candidate in the same disclosed site/budget.
            for _ in range(1000):
                caps=[rng.randrange(1,9) for _ in range(5)];caps[blocked]=1
                edges=[(i,j,rng.randrange(1,5)) for i in range(5) for j in range(i+1,5)
                       if blocked not in (i,j) and (i,j)!=(0,4) and rng.randrange(2)]
                if not edges:continue
                raw=artifact(caps,edges)
                if not isinstance(parse(raw,*site),str):
                    controls["random_valid"]=raw
                    break
            self.assertIn("random_valid",controls)
            for policy,raw in controls.items():
                g=record(raw,site,policy,records);totals[policy]+=g["passed"]
                if policy in ("reference","alternative"):
                    self.assertTrue(g["passed"])
                if policy=="single_chain":
                    self.assertEqual(g["scenarios"][0]["unmet"],0)
                    self.assertFalse(g["passed"])
        # Fix each of six reference artifacts and submit it unchanged to all six cases.
        matrix=[]
        for source,raw in solutions.items():
            row=[record(raw,site,"fixed-"+str(source),records)["passed"] for site in SITES]
            matrix.append(row)
            self.assertLess(sum(row),len(SITES))
        self.assertEqual(totals["scalar16"],0)
        self.assertEqual(totals["maximal"],0)
        self.assertEqual(totals["single_chain"],0)
        # Additional actual differential sample: different sizes, topology/order,
        # all six cases, valid and invalid artifacts. Not exhaustive.
        for site in SITES:
            blocked,load=site
            for i in range(64):
                caps=[rng.randrange(1,13) for _ in range(5)];caps[blocked]=1
                edges=[(a,b,rng.randrange(1,5)) for a in range(5) for b in range(a+1,5)
                       if blocked not in (a,b) and (a,b)!=(0,4) and rng.randrange(2)]
                rng.shuffle(edges)
                if not edges:edges=[(0,next(x for x in range(1,4) if x!=blocked),1)]
                record(artifact(caps,edges),site,"differential",records)
        raw=("".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in records)).encode("ascii")
        if EVIDENCE is not None:
            with EVIDENCE.open("xb") as f:f.write(raw)
        print("D5 cases=6 policies=6 matched_submissions=36 controls="+json.dumps(totals,sort_keys=True))
        print("D5 fixed_artifact_matrix="+json.dumps(matrix)+" search_attempts_and_candidates="+json.dumps(attempts,sort_keys=True))
        print("D5 records=%d sha256=%s executable_sha256=%s"%(len(records),hashlib.sha256(raw).hexdigest(),hashlib.sha256(EXE.read_bytes()).hexdigest()))

    def test_boundaries(self):
        site=(3,0)
        chosen,_,_=search(site);raw=chosen[0]
        for data in (b"",raw[:-1],raw+b"\x00",b"x"+raw[1:],b"\x00"*61,
                     raw[:5]+b"\x08"+raw[6:],
                     raw[:7]+b"\x00"+raw[8:],
                     artifact([4,4,4,1,8],[(0,1,3),(0,1,3)]),
                     artifact([4,4,4,1,8],[(1,0,3)]),
                     artifact([4,4,4,1,8],[(0,4,3)]),
                     artifact([4,4,4,1,8],[(0,3,3)]),
                     artifact([4,4,4,2,8],[(0,1,3)])):
            self.assertFalse(actual(data,site)[0]["passed"])
        for args in ([],["2","3","0"],["1","0","0"],["1","4","0"],["1","3","2"],["1","03","0"],["1","3","0","extra"]):
            p=subprocess.run([str(EXE),*args],input=raw,capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))

if __name__=="__main__":unittest.main()
