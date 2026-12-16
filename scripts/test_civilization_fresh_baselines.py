import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from itertools import product
import civilization_fresh_baselines as b
import civilization_wire as wire
import grade_differential as diff

EXE=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
GRADER=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
TRANSFER=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)

class Tests(unittest.TestCase):
    def test_exact_budget_and_allocation(self):
        r=b.report()
        self.assertEqual(r["wins_by_budget"],[0,0,0,8,16,28,32,32,32])
        self.assertEqual([x["wins"] for x in r["allocations"]],[44,24,64,52,84,84])
        for row in r["allocations"]:
            for a in row["allocations"]:
                self.assertEqual(sum(a),row["total"])
                self.assertGreaterEqual(min(a),row["minimum_per_target"])
        # Original Rust reference computed and independently verified by its
        # existing sequence verifier, not a transcription of historical rates.
        actual=subprocess.run([str(TRANSFER)],capture_output=True,timeout=30,check=True)
        old=[json.loads(line) for line in actual.stdout.splitlines()]
        self.assertEqual(old,[[96,15,9,96,60,38]]+[[0,15,9,96,60,38]]*3)
        print("fresh optimum:",json.dumps(r,sort_keys=True),flush=True)
        print("existing transfer reference:",old,flush=True)

    def test_actual_worlds_and_pairing(self):
        counts=[0]*9
        outcomes={}
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json"
            for h,w in product(range(9),b.WORLDS):
                p=b.plan(w,h);src.write_text(json.dumps(p))
                out=root/("-".join(map(str,(h,*w))))
                r=wire.run(EXE,src,out,b.choose)
                self.assertEqual(wire.verify(out,src,EXE),r)
                raw=(out/"actions.bin").read_bytes();obs=(out/"observations.bin").read_bytes()
                grade=r["result"]
                self.assertEqual((raw,obs,grade),b.trace(w,h))
                wrapper={"schema":1,"family":"civilization","task":p,"wall_ms":5000,
                         "action_bytes_cap":1504,"observation_bytes_cap":54}
                self.assertEqual(diff.compare(GRADER,wrapper,raw),grade)
                passed=bool(grade["outcome"] and grade["outcome"]["passed"])
                outcomes[h,w]=passed;counts[h]+=passed
        self.assertEqual(counts,b.report()["wins_by_budget"])
        # Every fixed allocation is evaluated on the same original paired
        # sequences, under all four shifts; targets start without carry.
        for row in b.report()["allocations"]:
            for alloc in row["allocations"]:
                for law_shift,map_shift in product(range(2),repeat=2):
                    n=sum(outcomes[h,(law^law_shift,port^(i%2),m^map_shift)]
                          for law,port,m in b.WORLDS for i,h in enumerate(alloc))
                    self.assertEqual(n,row["wins"])
        print("actual Civilization fresh trials: 288; wins:",counts,flush=True)

    def test_invalid_history(self):
        for obs,actions in ((bytes((0,0,1,255,0,1)),()),
                            (bytes((0,0,1,0,5,0)),()),
                            (bytes((0,0,1,255,5,0,2,0,0,4,0,0)),(b.PROBES[0],))):
            with self.assertRaises(ValueError):b.choose(obs,actions)
    def test_all_templates(self):
        for law,port,comp,action in b.SUBMITS:
            n=action[4];d=wire.artifact(action[6:6+n],action[6+n:])
            self.assertIsNotNone(d)
            self.assertTrue(wire.production(law,d)["production_passed"])
if __name__=="__main__":unittest.main()
