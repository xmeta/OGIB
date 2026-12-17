"""Independent finite model and actual trusted Rust stdio diagnostic tests."""
import hashlib
import itertools
import json
import pathlib
import random
import subprocess
import sys
import time
import unittest
from collections import Counter, defaultdict
from live_pilot import Transport
from pilot_session_contract import exact

EXE = pathlib.Path(sys.argv.pop(1)).resolve()
EVIDENCE = pathlib.Path(sys.argv.pop(2)) if len(sys.argv)>2 and sys.argv[1]=="--evidence" else None
if EVIDENCE is not None: sys.argv.pop(1)
P = 17
TARGET_PAIRS = list(itertools.combinations(range(7, 11), 2))
WORLDS = list(itertools.product(range(P), repeat=3))

def value(world, x):
    return sum(coefficient * x**power for power, coefficient in enumerate(reversed(world))) % P

def predict(points, targets):
    # Lagrange interpolation; independent of evaluator polynomial arithmetic.
    return tuple(sum(y * product((t-u)*pow((x-u)%P,-1,P) % P
                                 for u,_ in points if u!=x)
                     for x,y in points) % P for t in targets)

def product(values):
    result=1
    for v in values: result=result*v%P
    return result

def envelope(i, state, used, obs, err=None):
    return dict(protocol=1,id=i,status=state,used=used,observation=obs,error=err)

def run(world, targets, budget, choose):
    args=[str(EXE),"1",*map(str,(*world,*targets,budget))]
    with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          bufsize=0) as child:
        wire=Transport(child,time.monotonic()+5)
        state="running" if budget else "exhausted"
        used=0
        initial=dict(kind="causal-heldout-v1",targets=list(targets),probe_max=6,modulus=P)
        expected=envelope(0,state,used,initial if budget else dict(kind="terminal"))
        history=[]
        try:
            observed=wire.frame()
            if not exact(observed,expected): raise AssertionError((observed,expected))
            history.append((None,observed))
            for i in range(1,1025):
                if state!="running": break
                cmd=choose(tuple(history))
                parts=cmd.split()
                err=None
                if parts==["observe"]:
                    obs=initial
                else:
                    used+=1
                    if parts[0]=="probe" and len(parts)==2 and 0<=int(parts[1])<=6:
                        obs=dict(kind="value",value=value(world,int(parts[1])))
                    elif parts[0]=="submit" and len(parts)==3 and all(0<=int(v)<P for v in parts[1:]):
                        state="passed" if tuple(map(int,parts[1:]))==tuple(value(world,t) for t in targets) else "failed"
                        obs=dict(kind="terminal")
                    else:
                        obs=None
                        err="invalid_action"
                    if used==budget and state=="running": state="exhausted"
                expected=envelope(i,state,used,obs,err)
                wire.send(f"{i} {cmd}\n".encode("ascii"))
                observed=wire.frame()
                if not exact(observed,expected): raise AssertionError((cmd,observed,expected))
                history.append((cmd,observed))
            if state=="running": raise AssertionError("nonterminal")
            wire.finish()
            if child.stderr.read(): raise AssertionError("unexpected stderr")
            return state,used,history,bytes(wire.raw)
        finally:
            wire.close()
            if child.poll() is None: child.kill()

def reference(probes):
    def choose(history):
        n=len(history)-1
        if n<len(probes): return f"probe {probes[n]}"
        points=[(int(cmd.split()[1]),r["observation"]["value"]) for cmd,r in history[1:]]
        return "submit %d %d"%predict(points,history[0][1]["observation"]["targets"])
    return choose

def scripted(commands):
    return lambda history: commands[len(history)-1]

class Tests(unittest.TestCase):
    def test_finite_information_bounds(self):
        # Enumerate the actual finite hypothesis space; grouping by observed
        # values is independent of the Rust state machine.
        tables=[tuple(value(w,x) for x in range(11)) for w in WORLDS]
        self.assertEqual(len(tables),4913)
        for triple in itertools.combinations(range(7),3):
            self.assertEqual(len({tuple(row[x] for x in triple) for row in tables}),4913)
        for targets in TARGET_PAIRS:
            output=[tuple(row[x] for x in targets) for row in tables]
            self.assertEqual(len(set(output)),289)
            for n in (0,1,2):
                for probes in itertools.combinations(range(7),n):
                    groups=defaultdict(list)
                    for row,out in zip(tables,output):
                        groups[tuple(row[x] for x in probes)].append(out)
                    self.assertEqual(len(groups),P**n)
                    for possibilities in groups.values():
                        self.assertEqual(len(possibilities),P**(3-n))
                        self.assertEqual(len(set(possibilities)),P**min(2,3-n))
                        self.assertEqual(set(Counter(possibilities).values()),{P**max(0,1-n)})

    def test_actual_wire_controls(self):
        rng=random.Random(5701)
        worlds=[(0,0,0),(0,16,16),(16,0,0),(16,16,16)]
        worlds+=rng.sample([w for w in WORLDS if w not in worlds],61)
        totals=defaultdict(int)
        records=[]
        for i,world in enumerate(worlds):
            targets=TARGET_PAIRS[i%len(TARGET_PAIRS)]
            policies={
                "reference": reference((0,1,2)),
                "alternative": reference((6,3,1)),
                "direct_target": scripted([f"probe {targets[0]}",f"probe {targets[1]}","probe 7","submit 0 0"]),
                "constant": scripted(["probe 0","probe 0","probe 0","submit 0 0"]),
                "random": scripted([f"probe {rng.randrange(7)}" for _ in range(3)]+[f"submit {rng.randrange(P)} {rng.randrange(P)}"]),
                "two_probe": reference((0,1)),
            }
            for name,choose in policies.items():
                if name=="two_probe":
                    # Use two distinct observations and a repeated third probe;
                    # hypothesize a linear law, not the true quadratic coefficient.
                    def choose(h):
                        if len(h)<=3: return ("probe 0","probe 1","probe 1")[len(h)-1]
                        b=h[1][1]["observation"]["value"]
                        a=h[2][1]["observation"]["value"]-b
                        return "submit %d %d"%tuple((a*t+b)%P for t in h[0][1]["observation"]["targets"])
                state,used,history,raw=run(world,targets,4,choose)
                self.assertEqual(used,4)
                totals[name]+=state=="passed"
                records.append(dict(case=i,world=world,targets=targets,budget=4,policy=name,
                    requests="".join(f"{j} {cmd}\n" for j,(cmd,_) in enumerate(history[1:],1)),
                    responses=raw.decode("ascii"),status=state,used=used))
                if name=="direct_target":
                    self.assertTrue(all(r["error"]=="invalid_action" and r["observation"] is None for _,r in history[1:4]))
                if name in ("reference","alternative"): self.assertEqual(state,"passed")
            state,used,history,raw=run(world,targets,3,reference((0,1,2)))
            self.assertEqual((state,used),("exhausted",3))
            records.append(dict(case=i,world=world,targets=targets,budget=3,policy="reference",
                requests="".join(f"{j} {cmd}\n" for j,(cmd,_) in enumerate(history[1:],1)),
                responses=raw.decode("ascii"),status=state,used=used))
        self.assertEqual(totals["direct_target"],totals["constant"])
        raw=("".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in records)).encode("ascii")
        if EVIDENCE is not None:
            with EVIDENCE.open("xb") as f: f.write(raw)
        print("D2 trace rows=%d sha256=%s executable_sha256=%s"%(len(records),hashlib.sha256(raw).hexdigest(),hashlib.sha256(EXE.read_bytes()).hexdigest()))
        print("D2 held-out public wire cases=65 matched-cap-and-use trials=390 controls="+json.dumps(totals,sort_keys=True)+" budget3_exhausted=65")

    def test_boundary_and_malformed(self):
        world=(2,3,4); targets=(7,10)
        self.assertEqual(run(world,targets,0,scripted([]))[:2],("exhausted",0))
        self.assertEqual(run(world,targets,1,scripted(["probe 4294967295"]))[:2],("exhausted",1))
        self.assertEqual(run(world,targets,1,scripted(["submit 17 0"]))[:2],("exhausted",1))
        self.assertEqual(run(world,targets,1,scripted(["submit 0 0"]))[:2],("failed",1))
        self.assertEqual(run(world,targets,1,scripted(["observe","probe 0"]))[:2],("exhausted",1))
        args=[str(EXE),"1","2","3","4","7","10","4"]
        for bad in (b"",b"1 probe 7",b"2 probe 0\n",b"1 probe 00\n",b"1 submit 1\n",b"1 probe -1\n",b"1 probe 4294967296\n",b"1 observe\r\n",b"1 "+b"a"*128+b"\n",b"1 \xff\n"):
            p=subprocess.run(args,input=bad,capture_output=True,timeout=5)
            self.assertEqual(p.returncode,2,bad)
            self.assertEqual(len(p.stdout.splitlines()),1,bad)
        for args_tail in (["17","0","0","7","8","4"],["0","0","0","7","7","4"],["0","0","0","6","8","4"],["0","0","0","7","8","9"],["00","0","0","7","8","4"]):
            p=subprocess.run([str(EXE),"1",*args_tail],input=b"",capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout),(2,b""))
        p=subprocess.run(args,input=b"".join(f"{i} observe\n".encode() for i in range(1,1025)),capture_output=True,timeout=5)
        self.assertEqual(p.returncode,2)
        self.assertEqual(len(p.stdout.splitlines()),1025)
        p=subprocess.run(args,input=b"1 submit 0 0\n2 probe 0\n",capture_output=True,timeout=5)
        self.assertEqual(p.returncode,0)
        self.assertEqual(len(p.stdout.splitlines()),2)

if __name__=="__main__": unittest.main()
