import json
import pathlib
import sys
import tempfile
import unittest
import civilization_ablations as a
import civilization_wire as wire
import grade_differential as diff

EXE=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)
GRADER=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)

class Tests(unittest.TestCase):
    def test_paired_actual_worlds(self):
        rows=[]
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json"
            for mode in a.MODES:
                science,communication,engineering=mode
                results=[]
                for world in a.WORLDS:
                    p=a.plan(world,communication);src.write_text(json.dumps(p))
                    out=root/("-".join(map(str,(*mode,*world))))
                    receipt=wire.run(EXE,src,out,lambda obs,actions:a.choose(science,engineering,obs,actions))
                    self.assertEqual(wire.verify(out,src,EXE),receipt)
                    raw=(out/"actions.bin").read_bytes();obs=(out/"observations.bin").read_bytes()
                    result=receipt["result"];o=result["outcome"]
                    self.assertEqual((raw,obs,result),a.trace(world,mode))
                    wrapper={"schema":1,"family":"civilization","task":p,"wall_ms":5000,
                             "action_bytes_cap":1504,"observation_bytes_cap":54}
                    self.assertEqual(diff.compare(GRADER,wrapper,raw),result)
                    law,port,mapping=world
                    predicted=law if science else 0
                    self.assertEqual(result["actions"],6)
                    self.assertEqual(o["science_correct"],predicted==law)
                    self.assertTrue(o["composition_correct"] and o["exchange_attempted"])
                    self.assertEqual(o["routing_correct"],predicted==law if communication else law==port==0)
                    self.assertEqual(o["passed"],all(o[k] for k in a.FIELDS[:-1]))
                    if not engineering:self.assertFalse(o["production_passed"])
                    if engineering and predicted==law:self.assertTrue(o["production_passed"])
                    self.assertEqual(len(o["internal_unmet"]),14)
                    self.assertEqual(o["external_unmet"],o["internal_unmet"] if o["routing_correct"] else [7]*14)
                    self.assertEqual((result["inbound_bytes"],result["outbound_bytes"]),(2,2) if communication else (0,0))
                    frames=wire.split_actions(raw)
                    self.assertEqual(frames[0],bytes((1,0,2,1)) if science else b"")
                    results.append(result)
                row=a.summarize(mode,results)
                self.assertEqual(row["counts"]["passed"],(32 if science else 16) if engineering and communication else 8 if engineering else 0)
                self.assertEqual(row["scenario_count"],448)
                rows.append(row)
        self.assertEqual(rows,a.report()["rows"])
        print("actual Civilization paired ablations: 256; report:",json.dumps(rows,sort_keys=True),flush=True)
    def test_no_secret_policy_inputs(self):
        # Full blockage: varying hidden port cannot change any visible reply
        # or submitted action for fixed law/mapping and intervention.
        for mode in a.MODES:
            if mode[1]:continue
            for law in range(2):
                for m in range(8):
                    x=a.trace((law,0,m),mode);y=a.trace((law,1,m),mode)
                    self.assertEqual(x[:2],y[:2])
        # No science: law cannot change any visible reply or action when the
        # experimental step is replaced by a no-op.
        for mode in a.MODES:
            if mode[0]:continue
            for port in range(2):
                for m in range(8):
                    x=a.trace((0,port,m),mode);y=a.trace((1,port,m),mode)
                    self.assertEqual(x[:2],y[:2])
    def test_summary_requires_complete_cell(self):
        with self.assertRaises(ValueError):a.summarize(a.MODES[0],[])
if __name__=="__main__":unittest.main()
