"""Finite exact baselines, actual Rust sessions and independent wire checks."""
import json
import pathlib
import sys
import tempfile
import unittest
from itertools import product
from fractions import Fraction
from functools import lru_cache

import bilateral_baselines as b
import fc_exchange_wire as wire
import grade_differential as diff

EXE=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
GRADER=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)

def plan(c,m,a,r,h):
    return {"schema":1,"run_id":"bilateral-baseline","source_revision":"a"*40,
            "mapping":m,"local":a,"remote":r,"channel":c,"budget":h}

def history_tree(c,a,h):
    # Distinct full-history recursion using the wire verifier, including
    # all 24 canonical actions and invalid representative. Commit terminates.
    plans=tuple(plan(c,m,a,r,h) for m,r in b.WORLDS)
    @lru_cache(maxsize=None)
    def solve(indices,raw):
        if len(raw)//4==h:return 0
        best=0
        for action in b.ACTIONS+(b.NOOP,):
            seq=raw+action;parts={};score=0
            for i in indices:
                obs,result=wire.expected(plans[i],seq)
                if result["status"]=="running":parts.setdefault(obs,[]).append(i)
                elif result["status"]=="passed":score+=1
            score+=sum(solve(tuple(v),seq) for v in parts.values())
            best=max(best,score)
        return best
    return solve(tuple(range(32)),b"")

class Tests(unittest.TestCase):
    def test_curves_and_controls(self):
        report=b.report()
        for c in b.CHANNELS:
            rows=[r for r in report["rows"] if r["channel"]==c]
            wins=[r["optimal_wins"] for r in rows]
            ceiling={"open":128,"blocked":8,"inbound-only":32,"outbound-only":32}[c]
            self.assertEqual(wins[:3],[0]*3)
            self.assertEqual(wins[5:],[ceiling]*4)
            self.assertEqual(wins,sorted(wins))
            for r in rows:
                n=r["budget"]
                actual=sum(b.trace(c,a,w,n)[2] for a in range(4) for w in b.WORLDS)
                self.assertEqual(actual,r["optimal_wins"])
                random=Fraction(r["random"]["numerator"],r["random"]["denominator"])
                self.assertLessEqual(random,Fraction(actual,128))
                if n<3:self.assertEqual(random,0)
                # At three steps exactly one receive/send/commit ordering
                # (two orders of receive/send), one correct commit and send
                # (or four sends when outgoing is blocked and local=0).
                if n==3:self.assertEqual(random,Fraction(2,24**3))
        print("exact bilateral baseline report:",json.dumps(report,sort_keys=True),flush=True)
    def test_independent_wire_history_tree(self):
        # h<=3 checked without pruning; h>=5 reaches analytical ceiling.
        # h=4 attainment is tested by all-world real policy traces.
        for c,ch in enumerate(b.CHANNELS[:2]):
            for a,h in product(range(4),range(4)):
                self.assertEqual(b.optimal(ch,a,b.WORLDS,False,-1,h)[0],history_tree(c,a,h))
    def test_wire_all_budgets(self):
        for c,ch in enumerate(b.CHANNELS[:2]):
            for h,a,(m,r) in product(range(9),range(4),b.WORLDS):
                raw,obs,passed=b.trace(ch,a,(m,r),h)
                actual,grade=wire.expected(plan(c,m,a,r,h),raw)
                self.assertEqual((actual,grade["status"]=="passed"),(obs,passed))
    def test_actual_rust(self):
        counts={}
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json"
            for c,ch in enumerate(b.CHANNELS[:2]):
                for h,a,(m,r) in product((3,4,5),range(4),b.WORLDS):
                    p=plan(c,m,a,r,h);src.write_text(json.dumps(p))
                    out=root/f"{c}-{h}-{m}-{a}-{r}"
                    result=wire.run(EXE,src,out,lambda obs,raw:b.choose(ch,obs,raw))
                    self.assertEqual(wire.verify(out,src,EXE),result)
                    raw=(out/"actions.bin").read_bytes();obs=(out/"observations.bin").read_bytes()
                    passed=result["result"]["status"]=="passed"
                    self.assertEqual((raw,obs,passed),b.trace(ch,a,(m,r),h))
                    wrapper={"schema":1,"family":"bilateral","task":p,"wall_ms":5000,
                             "action_bytes_cap":32,"observation_bytes_cap":36}
                    self.assertEqual(diff.compare(GRADER,wrapper,raw),result["result"])
                    counts[ch,h]=counts.get((ch,h),0)+passed
            self.assertEqual(counts,{(c,h):b.row(c,h)["optimal_wins"] for c in b.CHANNELS[:2] for h in (3,4,5)})
        print("actual bilateral baseline trials: 768; wins:",sorted(counts.items()),flush=True)
    def test_invalid_history(self):
        for obs,raw in ((bytes((0,0,0,1)),b""),(bytes((0,4,5,0)),b""),
                        (bytes((0,0,5,0,1,0,0,0)),b.PROBES[0]),
                        (bytes((0,0,5,0,4,0,0,1)),b.COMMITS[0])):
            with self.assertRaises(ValueError):b.choose("open",obs,raw)
        with self.assertRaises(ValueError):b.choose("unknown",bytes((0,0,5,0)),b"")
if __name__=="__main__":unittest.main()
