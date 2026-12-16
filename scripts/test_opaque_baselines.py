"""Exact reference recurrence and actual Rust transport tests."""
import itertools
import json
import pathlib
import sys
import tempfile
import unittest
from fractions import Fraction

import opaque_baselines as b
import fc_opaque_wire as wire
import binary_fixture_policy as policy
import grade_differential as diff

EXE=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
GRADER=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)

def plan(p,g,s,c):
    return {"schema":1,"run_id":"public-baselines","source_revision":"a"*40,
            "permutation":p,"start":s,"goal":g,"condition":c}

def brute(history,actions,c,h):
    # Separate table verifier partitions full observable histories, not
    # the DP's compressed permutation/goal/state tuple. No memoization.
    candidates=[plan(p,g,s,c) for p,g,s in itertools.product(range(6),range(4),range(4))
                if wire.expected(plan(p,g,s,c),actions)[0]==history]
    def solve(ps,prefix,left):
        if not left:
            return sum(wire.expected(p,prefix)[0][-4:].index(173)==p["goal"] for p in ps)
        scores=[]
        for a in (0,17,93,201):
            seq=prefix+bytes((a,));parts={}
            for p in ps:parts.setdefault(wire.expected(p,seq)[0],[]).append(p)
            scores.append(sum(solve(part,seq,left-1) for part in parts.values()))
        return max(scores)
    return solve(candidates,actions,h)

class Tests(unittest.TestCase):
    def test_exact_curves(self):
        result=b.report()
        self.assertEqual(len(result["rows"]),10)
        for row in result["rows"]:
            r={k:Fraction(v["numerator"],v["denominator"]) for k,v in row["rates"].items()}
            h=row["horizon"];erased=row["condition"]=="erased"
            self.assertEqual(r["belief-optimal"],Fraction(24 if erased else (24,40,56,80,96)[h],96))
            for k in ("noop","random-known-ids","random-all-bytes"):self.assertEqual(r[k],Fraction(1,4))
            self.assertLessEqual(r["greedy"],r["belief-optimal"])
            self.assertLessEqual(r["belief-optimal"],r["full-information-oracle"])
        print("exact opaque baseline report:",json.dumps(result,sort_keys=True),flush=True)
    def test_independent_history_tree(self):
        checks=0
        for c in (0,1):
            initials={wire.expected(plan(p,g,s,c),b"")[0]
                      for p,g,s in itertools.product(range(6),range(4),range(4))}
            for obs in sorted(initials):
                for h in range(5):
                    self.assertEqual(b.optimal(b.posterior(obs,b""),h)[0],brute(obs,b"",c,h))
                    checks+=1
        self.assertEqual(checks,100)
    def test_actual_four_step_policies(self):
        counts={}
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json"
            for c in (0,1):
                for p,g,s in itertools.product(range(6),range(4),range(4)):
                    task=plan(p,g,s,c);src.write_text(json.dumps(task))
                    for strategy in ("noop","greedy","belief-optimal","reference"):
                        def choose(obs,actions):
                            if strategy=="reference":
                                return policy.choose("binary-opaque-goal-reference",obs,[bytes((a,)) for a in actions])[0]
                            return b.choose(strategy,obs,actions)
                        out=root/f"{c}-{p}-{g}-{s}-{strategy}"
                        r=wire.run(EXE,src,out,choose)
                        self.assertEqual(wire.verify(out,src,EXE),r)
                        raw=(out/"actions.bin").read_bytes();obs=(out/"observations.bin").read_bytes()
                        if strategy!="reference":self.assertEqual((raw,obs,r["passed"]),b.trace(strategy,(p,g,s),bool(c),4))
                        wrapper={"schema":1,"family":"opaque-goal","task":task,"wall_ms":5000,
                                 "action_bytes_cap":4,"observation_bytes_cap":32}
                        self.assertEqual(diff.compare(GRADER,wrapper,raw),{"passed":r["passed"]})
                        counts[c,strategy]=counts.get((c,strategy),0)+r["passed"]
        for c in (0,1):
            row=b.report()["rows"][5*c+4]
            for k in ("noop","greedy","belief-optimal"):
                v=row["rates"][k]
                self.assertEqual(Fraction(counts[c,k],96),Fraction(v["numerator"],v["denominator"]))
            self.assertEqual(counts[c,"reference"],24 if c else 96)
        print("actual opaque baseline trials: 768; passes:",sorted(counts.items()),flush=True)
    def test_invalid_histories(self):
        obs=b.initial(0,0,False)
        for o,a in ((obs[:-1],b""),(obs,b"\x11"),(bytes(16),b""),(obs+bytes(4),b"\x11"),
                    (obs+b.FRAMES[0],b"\xff")):
            with self.assertRaises(ValueError):b.posterior(o,a)
        for h in (-1,5,True,0):
            with self.assertRaises(ValueError):b.choose("greedy",obs,b"",h)
        with self.assertRaises(ValueError):b.choose("unknown",obs,b"")
if __name__=="__main__":unittest.main()
