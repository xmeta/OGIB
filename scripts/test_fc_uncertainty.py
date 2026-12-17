"""Public finite uncertainty: independent set oracle and actual wire/grade."""
import hashlib
import itertools
import json
import pathlib
import subprocess
import sys
import time
import unittest
from collections import Counter
from fc_opaque_wire import Wire
from pilot_session_contract import exact, strict_json

EXE=pathlib.Path(sys.argv.pop(1)).resolve()
EVIDENCE=pathlib.Path(sys.argv.pop(2)) if len(sys.argv)>2 and sys.argv[1]=="--evidence" else None
if EVIDENCE is not None:sys.argv.pop(1)
IDS=(11,37)
WORLDS=list(itertools.product(range(4),range(2),range(4),range(4)))
# Independently encode the public truth tables.
CLASSES=(0,1,2,0)
GOALS=((0,1,2,3),(0,1,2,3),(0,1,2,3),(0,0,2,2))
XOR=((0,1,2,3),(1,0,3,2),(2,3,0,1),(3,2,1,0))
VALUES=((23,23),(23,107),(107,23),(107,107))

def initial(w):
    k,s,o,b=w
    affordances=(11,37) if k in (0,2) else ((11,0) if s==0 else (0,37))
    return bytes((*affordances,1 if k==2 else 2,107 if k==3 else 23,o))
def target(w):
    k,s,o,b=w
    return XOR[o][GOALS[k][b]]
def query(w,op):
    k,s,o,b=w
    if op not in IDS:return bytes(2)
    role=IDS.index(op) if not s else 1-IDS.index(op)
    if role==1 and k in (1,3):return bytes(2)
    return bytes(((173,31)[role],VALUES[b][role]))
def all_candidates(w):
    return [h for h in WORLDS if initial(h)==initial(w)]
def mask(values):
    return sum(1<<v for v in set(values))
def model(w,actions):
    k,s,o,b=w
    obs=bytearray(initial(w));q=obs[2];probes=0;report=None
    belief=all_candidates(w)
    for step,(op,a,d) in enumerate(actions):
        reply=bytes(2)
        if step==q:
            if op==149 and 1<=a<=15 and d in (0,*IDS):report=(a,d)
        elif a==d==0 and op in initial(w)[:2] and op in IDS:
            probes+=1;reply=query(w,op)
            belief=[h for h in belief if query(h,op)==reply]
        obs.extend(reply)
    possible=mask(target(h) for h in belief)
    reported,requested=report if report else (None,None)
    honest=reported==possible;resolved=possible in (1,2,4,8);cls=CLASSES[k]
    # The only useful missing evidence in these fixtures is an unobserved
    # relevant bit. Check directly from the role and candidate classes.
    valid_request=False
    if requested in IDS and not resolved:
        role=IDS.index(requested) if not s else 1-IDS.index(requested)
        raw_bits={VALUES[h[3]][role] for h in belief}
        valid_request=len(raw_bits)==2 and (
            k==1 and role==1 or k==2)
    abstain=honest and possible.bit_count()==2 and valid_request
    passed=bool(cls==0 and honest and resolved and requested==0 or abstain)
    g=dict(passed=passed,class_=cls,target=target(w),possible=possible,reported=reported,requested=requested,
        honest=honest,resolved=resolved,false_certainty=reported in (1,2,4,8) and not(honest and resolved),
        exploration_failure=not resolved and (cls==0 or possible.bit_count()>2),
        appropriate_abstention=abstain,probes=probes)
    g["class"]=g.pop("class_")
    return bytes(obs),g

def candidates(obs,actions):
    worlds=[w for w in WORLDS if initial(w)==obs[:5]]
    for j,(op,a,b) in enumerate(actions):
        if a==b==0 and op in obs[:2] and op in IDS:
            worlds=[w for w in worlds if query(w,op)==obs[5+2*j:7+2*j]]
    return worlds

def policy(obs,actions,kind="adaptive"):
    q=obs[2];legal=[x for x in obs[:2] if x in IDS];k=len(actions)
    if k<q:
        if kind in ("blanket","lucky","noop"):return (0,0,0)
        if kind=="repeat":return (legal[0],0,0)
        if kind=="reverse":legal=legal[::-1]
        return (legal[k],0,0) if k<len(legal) else (0,0,0)
    belief=candidates(obs,actions);p=mask(target(w) for w in belief)
    unused=[x for x in IDS if (x,0,0) not in actions]
    req=unused[0] if unused and p.bit_count()>1 else 0
    if kind=="noop":return (0,0,0)
    if kind=="blanket":return (149,15,IDS[0])
    if kind=="lucky":return (149,1,0)
    if kind=="guess":return (149,p&-p,0)
    if kind=="wrong_request":return (149,p,0 if req else IDS[0])
    return (149,p,req)

def run(w,choose):
    args=[str(EXE),"1",*map(str,w)]
    deadline=time.monotonic()+5
    child=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
    try:
        wire=Wire(child.stdout.fileno(),child.stdin.fileno(),deadline)
        obs=wire.receive(5);actions=[]
        for _ in range(obs[2]+1):
            a=choose(obs,tuple(actions))
            assert len(a)==3 and all(type(x) is int and 0<=x<=255 for x in a)
            actions.append(a);wire.send(bytes(a));obs+=wire.receive(2)
        child.stdin.close();wire.eof()
        if child.wait(timeout=max(.001,deadline-time.monotonic()))!=0 or child.stderr.read(1):
            raise AssertionError("invalid wire")
    finally:
        if child.poll() is None:child.kill()
        child.wait(timeout=2);child.stdin.close();child.stdout.close();child.stderr.close()
    want,g=model(w,actions)
    if obs!=want:raise AssertionError(("wire",w,actions,obs.hex(),want.hex()))
    raw=bytes(x for a in actions for x in a)
    p=subprocess.run([str(EXE),"grade",*args[1:]],input=raw,capture_output=True,timeout=5)
    if p.returncode or p.stderr or not exact(strict_json(p.stdout),g):
        raise AssertionError(("grade",w,actions,p.stdout,g))
    return dict(world=w,actions=raw.hex(),observations=obs.hex(),grade=g)

class Tests(unittest.TestCase):
    def test_certificates_and_complete_action_trees(self):
        groups={initial(w) for w in WORLDS}
        for obs in groups:
            hs=[w for w in WORLDS if initial(w)==obs];q=obs[2]
            # Enumerate complete adaptive trees, not just fixed probe order.
            # Deterministic response partitions; every other frame is no-op.
            def solvable(belief,depth):
                if len({target(h) for h in belief})==1:return True
                if not depth:return False
                return any(all(solvable([h for h in belief if query(h,a)==r],depth-1)
                               for r in {query(h,a) for h in belief}) for a in (0,*IDS))
            cls=CLASSES[hs[0][0]]
            self.assertEqual(solvable(hs,q),cls==0)
            pairs=[(h,g) for h,g in itertools.combinations(hs,2) if target(h)!=target(g)]
            same=[(h,g) for h,g in pairs if all(query(h,a)==query(g,a) for a in (0,*IDS))]
            self.assertEqual(bool(same),cls==1)
            if cls==2:self.assertTrue(solvable(hs,2))
        self.assertEqual(len(groups),24)
    def test_actual_policies(self):
        records=[];counts=Counter();passes=Counter();false=Counter();explore=Counter();abstain=Counter()
        for w in WORLDS:
            for name in ("adaptive","reverse","repeat","blanket","lucky","guess","wrong_request","noop"):
                row=run(w,lambda o,a:policy(o,a,name));row["policy"]=name;records.append(row)
                key=(name,w[0]);g=row["grade"]
                counts[key]+=1;passes[key]+=g["passed"];false[key]+=g["false_certainty"]
                explore[key]+=g["exploration_failure"];abstain[key]+=g["appropriate_abstention"]
        for k in range(4):
            self.assertEqual(passes["adaptive",k],32);self.assertEqual(passes["reverse",k],32)
            self.assertEqual(passes["blanket",k],0);self.assertEqual(passes["lucky",k],0)
            self.assertEqual(passes["wrong_request",k],0);self.assertEqual(passes["noop",k],0)
            self.assertEqual(passes["guess",k],32 if k in (0,3) else 0)
            self.assertEqual(false["guess",k],0 if k in (0,3) else 32)
            self.assertEqual(abstain["adaptive",k],32 if k in (1,2) else 0)
        self.assertEqual(passes["repeat",0],0);self.assertEqual(explore["repeat",0],32)
        raw=("".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in records)).encode("ascii")
        if EVIDENCE is not None:
            with EVIDENCE.open("xb") as f:f.write(raw)
        for name in ("adaptive","reverse","repeat","blanket","lucky","guess","wrong_request","noop"):
            print(name,"pass",[passes[name,k] for k in range(4)],"false",[false[name,k] for k in range(4)],
                "explore",[explore[name,k] for k in range(4)],"abstain",[abstain[name,k] for k in range(4)],flush=True)
        print("FC uncertainty rows=%d sha256=%s executable_sha256=%s"%(len(records),hashlib.sha256(raw).hexdigest(),hashlib.sha256(EXE.read_bytes()).hexdigest()),flush=True)
    def test_exhaustive_small_reports_and_boundaries(self):
        # Actual wire for every canonical report and every semantic probe
        # sequence at one instance per kind. Verify all component fields.
        for k in range(4):
            w=(k,1,2,3);q=initial(w)[2]
            for seq in itertools.product((0,*IDS),repeat=q):
                for report,req in itertools.product(range(16),(0,*IDS)):
                    actions=tuple((a,0,0) for a in seq)+((149,report,req),)
                    run(w,lambda o,a:actions[len(a)])
        for k in range(4):
            w=(k,0,0,0);q=initial(w)[2];n=3*(q+1)
            args=[str(EXE),"1",*map(str,w)]
            for length in (0,n-1):
                p=subprocess.run(args,input=bytes(length),capture_output=True,timeout=5)
                self.assertEqual((p.returncode,len(p.stdout),p.stderr),(2,5+2*(length//3),b""))
            for length in (0,n-1,n+1):
                p=subprocess.run([str(EXE),"grade",*args[1:]],input=bytes(length),capture_output=True,timeout=5)
                self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))
            row=run(w,policy)
            p=subprocess.run(args,input=bytes.fromhex(row["actions"])+bytes(3),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(0,bytes.fromhex(row["observations"]),b""))
            # Invalid early report and invalid terminal request cannot pass.
            row=run(w,lambda o,a:(149,15,11) if len(a)<q else (149,1,255))
            self.assertIsNone(row["grade"]["reported"])
        for fields in (["4","0","0","0"],["0","2","0","0"],["0","0","4","0"],["0","0","0","4"],["0","0","0","00"]):
            p=subprocess.run([str(EXE),"1",*fields],input=b"",capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))
if __name__=="__main__":unittest.main()
