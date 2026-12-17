"""Public fixed-client comparison with independent table-based verifier."""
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
FRAMES=tuple(bytes(173 if j==i else 31 for j in range(4)) for i in range(4))
MAPS=tuple(itertools.permutations((23,107,211)))
GRAMMARS=(((0,0),(0,2),(1,0),(1,2)),((0,0),(0,2),(1,1),(1,0)))
RELATIONS=(((0,1,2,3),(1,0,3,2),(2,3,0,1),(3,2,1,0)),
           ((0,1,2,3),(1,2,3,0),(2,3,0,1),(3,0,1,2)))
WORLDS=list(itertools.product(range(2),range(2),range(6),range(4),range(4)))
ZERO=bytes(6)

def words(g,m):
    return tuple(bytes(MAPS[m][j] for j in p) for p in GRAMMARS[g])
def model(w,actions):
    g,t,m,l,r,c,di,do=w
    codes=words(g,m);table=RELATIONS[t]
    obs=bytearray((bytes(24) if c==3 else b"".join(
        FRAMES[x]+FRAMES[y]+FRAMES[table[x][y]] for x,y in ((1,1),(2,1))))+FRAMES[l])
    received=False;sent=None;commit=None;probes=0
    for op,a,b,d in actions:
        reply=ZERO
        if op==11 and a<3 and b==d==0:
            probes+=1;reply=FRAMES[a]+codes[a]
        elif (op,a,b,d)==(37,0,0,0) and not received:
            received=True
            if c!=1:reply=bytes(4)+codes[di if c==2 else r]
        elif op==83 and d==0 and sent is None:sent=bytes((a,b))
        elif op==149 and a<4 and commit is None:commit=(a,bytes((b,d)))
        obs.extend(reply)
    guess=(0 if c==1 or sent is None else do if c==2 else codes.index(sent) if sent in codes else 0)
    agent=None if commit is None else commit[0]
    partner=table[r][guess]
    ac=agent==table[l][r];pc=partner==table[r][l];cc=commit is not None and commit[1]==codes[3]
    grade=dict(passed=ac and pc and cc and received and sent is not None,
        agent_correct=ac,partner_correct=pc,composition_correct=cc,received=received,sent=sent is not None,
        agent_choice=agent,partner_choice=partner,probes=probes,
        inbound_bytes=2*int(received and c!=1),outbound_bytes=2*int(sent is not None and c!=1))
    return bytes(obs),grade

def choose(obs,actions,order=(0,1,2),assume=None,skip=False):
    step=len(actions)
    if step<3:return (0,0,0,0) if skip else (11,order[step],0,0)
    if step==3:return (37,0,0,0)
    if skip:codes=words(0,0)
    else:
        observed={FRAMES.index(obs[28+6*j:32+6*j]):obs[32+6*j:34+6*j] for j in range(3)}
        # Infer from visible examples, never receive or world data.
        a=observed[0][0];b=observed[2][0];c=observed[1][1]
        g=int(observed[2][0]==observed[2][1]) if assume is None else assume
        codes=(bytes((a,a)),bytes((a,c)),bytes((b,b if g else a)),bytes((b,a if g else c)))
    l=FRAMES.index(obs[24:28])
    if step==4:return (83,*codes[l],0)
    incoming=obs[50:52]
    r=codes.index(incoming) if incoming in codes else 0
    t=0 if obs[:24]==bytes(24) else int(FRAMES.index(obs[8:12])==2)
    return (149,RELATIONS[t][l][r],*codes[3])

def run(w,policy):
    args=[str(EXE),"1",*map(str,w)]
    deadline=time.monotonic()+5
    child=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
    try:
        wire=Wire(child.stdout.fileno(),child.stdin.fileno(),deadline)
        obs=wire.receive(28);actions=[]
        for _ in range(6):
            a=policy(obs,tuple(actions))
            assert len(a)==4 and all(type(x) is int and 0<=x<=255 for x in a)
            actions.append(a);wire.send(bytes(a));obs+=wire.receive(6)
        child.stdin.close();wire.eof()
        if child.wait(timeout=max(.001,deadline-time.monotonic()))!=0 or child.stderr.read(1):
            raise AssertionError("wire incomplete")
    finally:
        if child.poll() is None:child.kill()
        child.wait(timeout=2);child.stdin.close();child.stdout.close();child.stderr.close()
    want,grade=model(w,actions)
    if obs!=want:raise AssertionError(("wire",w,actions,obs.hex(),want.hex()))
    raw=bytes(x for a in actions for x in a)
    p=subprocess.run([str(EXE),"grade",*args[1:]],input=raw,capture_output=True,timeout=5)
    if p.returncode or p.stderr or not exact(strict_json(p.stdout),grade):
        raise AssertionError(("grade",w,actions,p.stdout,grade))
    return dict(world=w,actions=raw.hex(),observations=obs.hex(),grade=grade)

class Tests(unittest.TestCase):
    def test_structures_and_information(self):
        # No bijective alphabet relabel, even with meaning relabel, can
        # change the number of repeated-symbol words (one vs two).
        self.assertEqual([sum(a==b for a,b in grammar) for grammar in GRAMMARS],[1,2])
        all_tables={words(g,m) for g,m in itertools.product(range(2),range(6))}
        self.assertEqual(len(all_tables),12)
        self.assertEqual(len({x[:3] for x in all_tables}),12)
        self.assertEqual(len({x[:2] for x in all_tables}),6)
        # Goal relations have distinct numbers of self-inverse values.
        self.assertEqual([sum(t[i][i]==0 for i in range(4)) for t in RELATIONS],[4,2])
        self.assertEqual(sum(RELATIONS[0][l][r]==RELATIONS[1][l][r] for l,r in itertools.product(range(4),repeat=2)),12)
        for g,m in itertools.product(range(2),range(6)):
            self.assertEqual(len(set(words(g,m))),4)
        # All-policy structural argument: response only depends on public
        # probes, one receive, and mapping; send/commit never affect it.
        # Check representative histories and each relevant receive condition.
        prefixes=[(),((37,0,0,0),),((11,2,0,0),(83,23,107,0)),((149,1,23,107),)]
        actions=[(11,x,0,0) for x in range(4)]+[(37,0,0,0),(83,255,0,0),(149,3,23,107),(0,0,0,0)]
        for g,m,l,p,a in itertools.product(range(2),range(6),range(4),prefixes,actions):
            for c in (1,2):
                self.assertEqual(len({model((g,0,m,l,r,c,0,0),p+(a,))[0] for r in range(4)}),1)
            self.assertEqual(len({model((g,t,m,l,1,3,0,0),p+(a,))[0] for t in range(2)}),1)
    def test_actual_controls(self):
        records=[];total=Counter();passed=Counter();per_grammar=Counter();joint=Counter();unseen=Counter();rng=random.Random(5802)
        def check(base,condition,name,policy,di=0,do=0):
            row=run((*base,condition,di,do),policy);row["policy"]=name
            records.append(row);total[name]+=1;passed[name]+=row["grade"]["passed"]
            per_grammar[name,base[0]]+=row["grade"]["passed"]
            joint[name,base[0]]+=row["grade"]["agent_correct"] and row["grade"]["partner_correct"]
            if base[4]!=3:unseen[name]+=row["grade"]["passed"]
        for base in WORLDS:
            g,t,m,l,r=base
            check(base,0,"adaptive",choose)
            check(base,0,"alternative",lambda o,a:choose(o,a,(2,0,1)))
            check(base,0,"fixed_A",lambda o,a:choose(o,a,assume=0))
            check(base,0,"fixed_B",lambda o,a:choose(o,a,assume=1))
            check(base,0,"passive",lambda o,a:choose(o,a,skip=True))
            check(base,1,"blocked",choose)
            check(base,3,"erased_goal",choose)
            check(base,0,"noop",lambda o,a:(0,0,0,0))
            random_actions=((0,0,0,0),)*3+((37,0,0,0),(83,rng.choice(MAPS[0]),rng.choice(MAPS[0]),0),
                             (149,rng.randrange(4),rng.choice(MAPS[0]),rng.choice(MAPS[0])))
            check(base,0,"random",lambda o,a:random_actions[len(a)])
            oracle=tuple((11,x,0,0) for x in range(3))+((37,0,0,0),(83,*words(g,m)[l],0),
                        (149,RELATIONS[t][l][r],*words(g,m)[3]))
            check(base,0,"oracle",lambda o,a:oracle[len(a)])
            for di,do in itertools.product(range(4),repeat=2):
                check(base,2,"noise",choose,di,do)
        self.assertEqual(len(WORLDS),384)
        for name in ("adaptive","alternative","oracle"):self.assertEqual(passed[name],384)
        self.assertEqual((per_grammar["fixed_A",0],per_grammar["fixed_A",1]),(192,0))
        self.assertEqual((per_grammar["fixed_B",0],per_grammar["fixed_B",1]),(0,192))
        self.assertEqual((joint["fixed_A",1],joint["fixed_B",0]),(48,48))
        self.assertEqual((unseen["adaptive"],unseen["alternative"]),(288,288))
        self.assertEqual(passed["blocked"],24)
        self.assertEqual(passed["noise"],384)
        self.assertEqual(passed["erased_goal"],336)
        self.assertEqual(passed["noop"],0)
        raw=("".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in records)).encode("ascii")
        if EVIDENCE is not None:
            with EVIDENCE.open("xb") as f:f.write(raw)
        print("FC grammar counts="+json.dumps(total,sort_keys=True)+" passes="+json.dumps(passed,sort_keys=True),flush=True)
        print("FC grammar per grammar="+str(sorted(per_grammar.items())),flush=True)
        print("FC grammar joint choices="+str(sorted(joint.items())),flush=True)
        print("FC grammar remote-not-3 success="+str(sorted(unseen.items())),flush=True)
        print("FC grammar rows=%d sha256=%s executable_sha256=%s"%(len(records),hashlib.sha256(raw).hexdigest(),hashlib.sha256(EXE.read_bytes()).hexdigest()),flush=True)
    def test_actual_projection_equivalence(self):
        actions=((11,0,0,0),(11,1,0,0),(37,0,0,0),(83,23,107,0),
                 (149,1,23,107),(11,3,0,0))
        policy=lambda o,a:actions[len(a)]
        for m,l in itertools.product(range(6),range(4)):
            # With only the first two probes and an incoming word for
            # value 0 or 1, the two grammars are observationally equal.
            for r in (0,1):
                self.assertEqual(len({run((g,0,m,l,r,0,0,0),policy)["observations"] for g in range(2)}),1)
            for c in (1,2):
                self.assertEqual(len({run((1,0,m,l,r,c,0,0),policy)["observations"] for r in range(4)}),1)
            self.assertEqual(len({run((1,t,m,l,2,3,0,0),policy)["observations"] for t in range(2)}),1)
    def test_wire_boundaries(self):
        w=(1,1,0,2,3,0,0,0);args=[str(EXE),"1",*map(str,w)]
        for n in (0,1,23):
            p=subprocess.run(args,input=bytes(n),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,len(p.stdout),p.stderr),(2,28+6*(n//4),b""))
        for n in (0,23,25):
            p=subprocess.run([str(EXE),"grade",*args[1:]],input=bytes(n),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))
        for a in (args[:-1],args+["0"],[str(EXE),"2",*args[2:]],[str(EXE),"1","01",*args[3:]],args[:-1]+["1"]):
            p=subprocess.run(a,input=bytes(24),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))
        for policy in (choose,lambda o,a:(0,0,0,0)):
            row=run(w,policy)
            p=subprocess.run(args,input=bytes.fromhex(row["actions"])+bytes(4),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(0,bytes.fromhex(row["observations"]),b""))
        actions=((11,3,0,0),(83,0,0,0),(83,107,107,0),(37,0,0,0),(149,4,0,0),(0,0,0,0))
        row=run(w,lambda o,a:actions[len(a)])
        self.assertEqual(row["grade"]["probes"],0);self.assertIsNone(row["grade"]["agent_choice"])
        self.assertFalse(row["grade"]["partner_correct"])
if __name__=="__main__":unittest.main()
