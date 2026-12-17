"""Trusted public clients and independent table-based repair replay."""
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
MAPS=tuple(itertools.permutations((23,107,211)))
CODES=MAPS[0]
FRAMES=(bytes((173,31,31)),bytes((31,173,31)),bytes((31,31,173)))
ZERO=bytes(4)
WORLDS=list(itertools.product(range(6),range(6),range(3),range(3),range(3)))

def model(w,actions):
    old,new,l,early,r,c=w
    obs=bytearray(b"".join(FRAMES[v]+bytes((MAPS[old][v],)) for v in range(3))+FRAMES[l])
    received=sent=False;partner=choice=first=None;sends=echoes=0
    for k,(op,a) in enumerate(actions):
        late=k>=2
        code=MAPS[new if late else old]
        reply=ZERO
        if (op,a)==(37,0):
            if late:received=True
            if c!=2:reply=bytes(3)+bytes((code[r if late else early],))
        elif op==83 and a in CODES:
            selection=code.index(a) if c!=2 else None
            if late:
                sent=True;sends+=1;partner=selection
                if first is None and selection is not None:first=selection!=l
            if c==0:
                reply=FRAMES[selection]+bytes(1)
                if late:echoes+=1
        elif op==149 and a in range(3) and late and choice is None:choice=a
        obs.extend(reply)
    if sent and c==2:partner=0
    ac=choice==r;pc=partner==l
    return bytes(obs),dict(passed=ac and pc and received and sent,
        agent_correct=ac,partner_correct=pc,received=received,sent=sent,
        agent_choice=choice,partner_choice=partner,first_wrong=first,
        repaired=first is True and pc,sends=sends,echoes=echoes)

def choose(obs,actions,kind="adaptive"):
    k=len(actions);local=FRAMES.index(obs[12:15])
    old=tuple(obs[4*v+3] for v in range(3))
    if k==0:return (37,0)
    if k==1:return (83,old[local])
    if k==2:return (83,old[local])
    if k==3:
        other=next(s for s in CODES if s!=actions[2][1])
        return (83,other if kind!="alternate" else next(s for s in reversed(CODES) if s!=actions[2][1]))
    if k==4:return (37,0)
    incoming=obs[34] # initial15 + 5*4 - 1
    # Decode the *actual interpreted value* of each of the two sends.
    if kind in ("adaptive","alternate") and obs[23:26] in FRAMES and obs[27:30] in FRAMES:
        learned={FRAMES.index(obs[23:26]):actions[2][1],
                 FRAMES.index(obs[27:30]):actions[3][1]}
        learned[next(v for v in range(3) if v not in learned)]=next(s for s in CODES if s not in learned.values())
        code=tuple(learned[v] for v in range(3))
        return (83,code[local]) if k==5 else (149,code.index(incoming))
    if kind=="stale":
        return (83,old[local]) if k==5 else (149,old.index(incoming) if incoming in old else 0)
    # No interpretation feedback: same-symbol strategy attains the bound.
    return (83,incoming if incoming in CODES else old[local]) if k==5 else (149,local if incoming in CODES else 0)

def run(w,policy):
    args=[str(EXE),"1",*map(str,w)]
    deadline=time.monotonic()+5
    child=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
    try:
        wire=Wire(child.stdout.fileno(),child.stdin.fileno(),deadline)
        obs=wire.receive(15);actions=[]
        for _ in range(7):
            a=policy(obs,tuple(actions))
            assert len(a)==2 and all(type(x) is int and 0<=x<=255 for x in a)
            wire.send(bytes(a));actions.append(a);obs+=wire.receive(4)
        child.stdin.close();wire.eof()
        if child.wait(timeout=max(.001,deadline-time.monotonic()))!=0 or child.stderr.read(1):
            raise AssertionError("wire incomplete")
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
    def test_actual_matched_controls(self):
        records=[];total=Counter();passed=Counter();changed=Counter();wrong=Counter();repaired=Counter()
        rng=random.Random(5803)
        def check(base,c,name,policy):
            row=run((*base,c),policy);row["policy"]=name;records.append(row)
            g=row["grade"];total[name]+=1;passed[name]+=g["passed"]
            if base[0]!=base[1]:changed[name]+=g["passed"]
            wrong[name]+=g["first_wrong"] is True;repaired[name]+=g["repaired"] and g["passed"]
        for base in WORLDS:
            old,new,l,early,r=base
            check(base,0,"adaptive",choose)
            check(base,0,"alternate",lambda o,a:choose(o,a,"alternate"))
            check(base,0,"stale",lambda o,a:choose(o,a,"stale"))
            check(base,0,"ignore_echo",lambda o,a:choose(o,a,"ignore"))
            check(base,1,"no_echo",choose)
            check(base,2,"blocked",choose)
            check(base,0,"noop",lambda o,a:(0,0))
            random_actions=((37,0),(83,rng.choice(CODES)),(83,rng.choice(CODES)),
                            (83,rng.choice(CODES)),(37,0),(83,rng.choice(CODES)),(149,rng.randrange(3)))
            check(base,0,"random",lambda o,a:random_actions[len(a)])
        self.assertEqual(len(WORLDS),972)
        self.assertEqual(passed["adaptive"],972);self.assertEqual(passed["alternate"],972)
        self.assertEqual(changed["adaptive"],810)
        self.assertEqual((wrong["adaptive"],repaired["adaptive"]),(648,648))
        self.assertEqual((passed["stale"],changed["stale"]),(216,54))
        self.assertEqual(passed["ignore_echo"],324);self.assertEqual(passed["no_echo"],324)
        self.assertEqual(passed["blocked"],108);self.assertEqual(passed["noop"],0)
        raw=("".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in records)).encode("ascii")
        if EVIDENCE is not None:
            with EVIDENCE.open("xb") as f:f.write(raw)
        print("FC repair counts",dict(total),"passes",dict(passed),"changed passes",dict(changed),
              "first wrong",dict(wrong),"repaired and passed",dict(repaired),flush=True)
        print("FC repair rows=%d sha256=%s executable_sha256=%s"%(len(records),hashlib.sha256(raw).hexdigest(),hashlib.sha256(EXE.read_bytes()).hexdigest()),flush=True)
    def test_information_bound(self):
        # Even with old mapping, local, early value and actual incoming symbol,
        # every final pair of choices has at most 1/3 success under independent
        # uniform new mapping/remote. Prior early actions add no information.
        for old,l,early,s in itertools.product(range(6),range(3),range(3),CODES):
            belief=[(m,r) for m,r in itertools.product(range(6),range(3)) if MAPS[m][r]==s]
            self.assertEqual(len(belief),6)
            best=max(sum(MAPS[m].index(send)==l and r==choice for m,r in belief)
                     for send,choice in itertools.product(CODES,range(3)))
            self.assertEqual(best,2)
        # Check full traces in blocked condition across late remote and mapping;
        # no-echo worlds with identical incoming symbols have equal histories.
        actions=((37,0),(83,23),(83,23),(83,107),(37,0),(83,211),(149,0))
        for old,l,early in itertools.product(range(6),range(3),range(3)):
            self.assertEqual(len({model((old,m,l,early,r,2),actions)[0]
                                  for m,r in itertools.product(range(6),range(3))}),1)
            for s in CODES:
                self.assertEqual(len({model((old,m,l,early,r,1),actions)[0]
                                      for m,r in itertools.product(range(6),range(3)) if MAPS[m][r]==s}),1)
        # Two distinct symbol echoes determine all six maps.
        for s,t in itertools.permutations(CODES,2):
            self.assertEqual(len({(p.index(s),p.index(t)) for p in MAPS}),6)
    def test_actual_projection_and_boundaries(self):
        actions=((37,0),(83,23),(83,23),(83,107),(37,0),(83,211),(149,0))
        policy=lambda o,a:actions[len(a)]
        for c in (1,2):
            for s in CODES:
                self.assertEqual(len({run((0,m,1,2,r,c),policy)["observations"]
                                      for m,r in itertools.product(range(6),range(3)) if MAPS[m][r]==s}),1)
        w=(0,3,0,1,2,0);args=[str(EXE),"1",*map(str,w)]
        for n in (0,1,13):
            p=subprocess.run(args,input=bytes(n),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,len(p.stdout),p.stderr),(2,15+4*(n//2),b""))
        for n in (0,13,15):
            p=subprocess.run([str(EXE),"grade",*args[1:]],input=bytes(n),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))
        for a in (args[:-1],args+["0"],[str(EXE),"2",*args[2:]],
                  [str(EXE),"1","01",*args[3:]],args[:-1]+["3"]):
            p=subprocess.run(a,input=bytes(14),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b""))
        for policy in (choose,lambda o,a:(0,0)):
            row=run(w,policy)
            p=subprocess.run(args,input=bytes.fromhex(row["actions"])+bytes(2),capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(0,bytes.fromhex(row["observations"]),b""))
        row=run(w,lambda o,a:(149,0) if not a else (83,0))
        self.assertIsNone(row["grade"]["agent_choice"]);self.assertFalse(row["grade"]["sent"])
if __name__=="__main__":unittest.main()
