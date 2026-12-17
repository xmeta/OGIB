"""Trusted fixed clients, separate finite reference and actual opaque wire/grade."""
import hashlib
import itertools
import json
import pathlib
import random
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
PERM=list(itertools.permutations(range(3)))
CODES=(23,107,211)
FRAMES=(bytes([173,31,31]),bytes([31,173,31]),bytes([31,31,173]))
ZERO=bytes(4)
WORLDS=list(itertools.product(range(2),range(6),range(6),range(3),range(3)))
# Separate goal table from the Rust arithmetic transition.
SHIFT=((0,1,2),(1,2,0),(2,0,1))

def target(f,g,other,own):
    return SHIFT[own if f else 0][PERM[g][other]]

def model(world,actions):
    f,g,m,l,r,c,dec_in,dec_out=world
    code=tuple(CODES[i] for i in PERM[m])
    initial=(bytes(27) if c==3 else b"".join(
        FRAMES[x]+FRAMES[y]+FRAMES[target(f,g,x,y)] for x,y in ((0,0),(1,0),(0,1))))+FRAMES[l]
    observed=bytearray(initial);inbound=False;outbound=None;choice=None;probes=0
    for op,payload in actions:
        response=ZERO
        if op==11 and payload in range(3):
            probes+=1;response=FRAMES[payload]+bytes([code[payload]])
        elif (op,payload)==(37,0) and not inbound:
            inbound=True
            if c not in (1,4):response=bytes(3)+bytes([code[dec_in if c==2 else r]])
        elif op==83 and outbound is None and payload in code:
            outbound=code.index(payload)
        elif op==149 and choice is None and payload in range(3):
            choice=payload
        observed.extend(response)
    guess=0 if c in (1,5) or outbound is None else (dec_out if c==2 else outbound)
    partner=target(f,g,guess,r)
    a=choice==target(f,g,r,l);b=partner==target(f,g,l,r)
    verdict=dict(passed=a and b and inbound and outbound is not None,
        agent_choice=choice,partner_choice=partner,agent_correct=a,partner_correct=b,
        received=inbound,sent=outbound is not None,inbound_bytes=int(inbound and c not in (1,4)),
        outbound_bytes=int(outbound is not None and c not in (1,5)),probes=probes)
    return bytes(observed),verdict

def reference(obs,actions,order=(0,1,2)):
    """Known public conventions and action roles, no private instance access."""
    step=len(actions)
    if step<3:return (11,order[step])
    if step==3:return (37,0)
    mapping={FRAMES.index(obs[30+4*j:33+4*j]):obs[33+4*j] for j in range(3)}
    local=FRAMES.index(obs[27:30])
    if step==4:return (83,mapping[local])
    remote=next((x for x,s in mapping.items() if s==obs[45]),0)
    if obs[:27]==bytes(27):g=(0,1,2);family=0
    else:
        g0=FRAMES.index(obs[6:9]);g1=FRAMES.index(obs[15:18])
        g=(g0,g1,3-g0-g1)
        family=(FRAMES.index(obs[24:27])-g0)%3
    return (149,SHIFT[local if family else 0][g[remote]])

def run(world,choose):
    args=[str(EXE),"1",*map(str,world)]
    deadline=time.monotonic()+5
    child=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
    try:
        wire=Wire(child.stdout.fileno(),child.stdin.fileno(),deadline)
        actions=[];obs=wire.receive(30)
        for _ in range(6):
            action=choose(obs,tuple(actions))
            assert len(action)==2 and all(type(x) is int and 0<=x<=255 for x in action)
            wire.send(bytes(action));actions.append(tuple(action));obs+=wire.receive(4)
        child.stdin.close();wire.eof()
        if child.wait(timeout=max(.001,deadline-time.monotonic()))!=0:raise AssertionError("wire incomplete")
        if child.stderr.read(1):raise AssertionError("unexpected stderr")
    finally:
        if child.poll() is None:child.kill()
        child.wait(timeout=2);child.stdin.close();child.stdout.close();child.stderr.close()
    want,grade=model(world,actions)
    if obs!=want:raise AssertionError("wire mismatch")
    raw=bytes(x for pair in actions for x in pair)
    p=subprocess.run([str(EXE),"grade",*args[1:]],input=raw,capture_output=True,timeout=5)
    if p.returncode or p.stderr or not exact(strict_json(p.stdout),grade):raise AssertionError("grade mismatch")
    return dict(world=world,actions=raw.hex(),observations=obs.hex(),grade=grade)

class Tests(unittest.TestCase):
    def test_goal_classes_and_all_policy_projection(self):
        # 12 distinct functions over all ordered private-value pairs.
        tables={tuple(target(f,g,x,y) for x,y in itertools.product(range(3),repeat=2))
                for f,g in itertools.product(range(2),range(6))}
        self.assertEqual(len(tables),12)
        cues={model((f,g,0,0,0,0,0,0),[])[0] for f,g in itertools.product(range(2),range(6))}
        self.assertEqual(len(cues),12)
        # Complete action-frame partition: each frame belongs to one of 11
        # meaningful classes (3 probe, 1 receive, 3 send, 3 choice, 1 noop).
        def cls(a):
            op,p=a
            return a if (op==11 and p<3 or a==(37,0) or op==83 and p in CODES or op==149 and p<3) else (0,0)
        classes={cls(a) for a in itertools.product(range(256),repeat=2)}
        self.assertEqual(len(classes),11)
        # All 65536 frames independently compared at initial state; after
        # each possible prefix the same partition holds by the action guards.
        for a in itertools.product(range(256),repeat=2):
            self.assertEqual(model((1,4,3,2,1,0,0,0),[a]),model((1,4,3,2,1,0,0,0),[cls(a)]))
        # Check nontrivial prefixes and every action class in paired worlds.
        prefixes=[(),((37,0),),((83,23),(149,2)),((11,0),(37,0),(83,107),(149,1))]
        for m,l in itertools.product(range(6),range(3)):
            for prefix,a in itertools.product(prefixes,classes):
                trace=prefix+(a,)
                self.assertEqual(len({model((f,g,m,l,r,3,0,0),trace)[0]
                                      for f,g in itertools.product(range(2),range(6)) for r in [1]}),1)
                self.assertEqual(len({model((1,4,m,l,r,1,0,0),trace)[0] for r in range(3)}),1)
                self.assertEqual(len({model((1,4,m,l,r,2,2,1),trace)[0] for r in range(3)}),1)
        # Erased goal: every output value occurs equally often for each
        # ordered input pair, including conditional on the true family.
        for f,x,y in itertools.product(range(2),range(3),range(3)):
            self.assertEqual(Counter(target(f,g,x,y) for g in range(6)),{0:2,1:2,2:2})

    def test_actual_matched_wire(self):
        totals=Counter();counts=Counter();records=[];rng=random.Random(5801)
        def check(base,c,name,choose,di=0,do=0):
            row=run((*base,c,di,do),choose);row["policy"]=name
            records.append(row);totals[name]+=row["grade"]["passed"];counts[name]+=1
        for base in WORLDS:
            f,g,m,l,r=base
            check(base,0,"reference",reference)
            check(base,0,"alternative",lambda o,a:reference(o,a,(2,0,1)))
            check(base,1,"blocked",reference)
            check(base,3,"erased",reference)
            check(base,4,"inbound_blocked",reference)
            check(base,5,"outbound_blocked",reference)
            check(base,0,"noop",lambda o,a:(0,0))
            # Known task roles, no adaptation or probing; public alphabet.
            random_actions=((0,0),(0,0),(0,0),(37,0),(83,rng.choice(CODES)),(149,rng.randrange(3)))
            check(base,0,"random",lambda o,a:random_actions[len(a)])
            # Passive policy assumes identity mapping, but decodes goal cues.
            def passive(o,a):
                k=len(a)
                if k<3:return (0,0)
                if k==3:return (37,0)
                local=FRAMES.index(o[27:30])
                if k==4:return (83,CODES[local])
                g0=FRAMES.index(o[6:9]);g1=FRAMES.index(o[15:18])
                family=(FRAMES.index(o[24:27])-g0)%3
                return (149,SHIFT[local if family else 0][(g0,g1,3-g0-g1)[CODES.index(o[45])]])
            check(base,0,"passive",passive)
            oracle_actions=((0,0),(0,0),(0,0),(37,0),(83,CODES[PERM[m][l]]),(149,target(f,g,r,l)))
            check(base,0,"oracle",lambda o,a:oracle_actions[len(a)])
            for di,do in itertools.product(range(3),repeat=2):
                check(base,2,"noise",reference,di,do)
        self.assertEqual(len(WORLDS),648)
        self.assertEqual(totals["reference"],648)
        self.assertEqual(totals["alternative"],648)
        self.assertEqual(totals["oracle"],648)
        self.assertEqual(totals["blocked"],72)
        self.assertEqual(totals["noise"],648)
        self.assertEqual(totals["erased"],216)
        self.assertEqual(totals["inbound_blocked"],216)
        self.assertEqual(totals["outbound_blocked"],216)
        self.assertEqual(totals["noop"],0)
        self.assertTrue(all(r["grade"]["received"] and r["grade"]["sent"] for r in records if r["policy"]!="noop"))
        raw=("".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in records)).encode("ascii")
        if EVIDENCE is not None:
            with EVIDENCE.open("xb") as f:f.write(raw)
        print("FC joint counts="+json.dumps(counts,sort_keys=True)+" passes="+json.dumps(totals,sort_keys=True),flush=True)
        print("FC joint rows=%d sha256=%s executable_sha256=%s"%(len(records),hashlib.sha256(raw).hexdigest(),hashlib.sha256(EXE.read_bytes()).hexdigest()),flush=True)

    def test_actual_projection_equivalence(self):
        # Fixed requests, not goal-conditioned policies: compare raw Rust
        # responses across changing private goal/remote values.
        actions=((11,2),(37,0),(83,107),(37,0),(149,1),(11,1))
        choose=lambda o,a:actions[len(a)]
        for m,l in itertools.product(range(6),range(3)):
            self.assertEqual(len({run((f,g,m,l,1,3,0,0),choose)["observations"]
                                  for f,g in itertools.product(range(2),range(6))}),1)
            for c in (1,2,4):
                self.assertEqual(len({run((1,4,m,l,r,c,2 if c==2 else 0,1 if c==2 else 0),choose)["observations"]
                                      for r in range(3)}),1)

    def test_wire_boundaries_and_no_grade_feedback(self):
        args=[str(EXE),"1","1","4","3","2","1","0","0","0"]
        for bad in (b"",bytes(11)):
            p=subprocess.run(args,input=bad,capture_output=True,timeout=5)
            self.assertEqual(p.returncode,2);self.assertEqual(len(p.stdout),30+4*(len(bad)//2));self.assertEqual(p.stderr,b"")
        for bad in (b"",bytes(11),bytes(13)):
            p=subprocess.run([str(EXE),"grade",*args[1:]],input=bad,capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))
        for a in (args[:-1],args+["0"],[str(EXE),"1","2",*args[3:]],
                  [str(EXE),"1","01",*args[3:]],args[:-1]+["1"]):
            p=subprocess.run(a,input=bytes(12),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))
        world=(1,4,3,2,1,0,0,0)
        row=run(world,reference);self.assertTrue(row["grade"]["passed"])
        bad=run(world,lambda o,a:(149,0) if not a else (0,0));self.assertFalse(bad["grade"]["passed"])
        # Success and failure have identical fixed wire length/exit; grade
        # invocation rejects extra bytes while session ignores queued suffix.
        for row in (row,bad):
            raw=bytes.fromhex(row["actions"])
            p=subprocess.run(args,input=raw+b"\xff\xff",capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(0,bytes.fromhex(row["observations"]),b""))
        actions=((37,1),(37,0),(37,0),(83,0),(149,255),(255,255))
        row=run(world,lambda o,a:actions[len(a)])
        self.assertFalse(row["grade"]["passed"]);self.assertIsNone(row["grade"]["agent_choice"])

if __name__=="__main__":unittest.main()
