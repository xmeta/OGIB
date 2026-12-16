"""Real Linux kernel + actual Rust gateway, only fixed trusted clients."""
import json
import pathlib
import sys
import tempfile
import unittest
from born_client_run import run
from cgroup_fixture import Limits
from test_cgroup_fixture import delegated_parent

LAUNCHER=pathlib.Path(sys.argv.pop(1)).resolve()
EXE=pathlib.Path(sys.argv.pop(1)).resolve()
PARENT=delegated_parent()

def plan(**kw):
    return dict({"schema":1,"run_id":"born-client","repeat":0,"domain":"causal","seed":"42",
                 "budget":3,"source_revision":"a"*40,"system_id":"trusted-born-client",
                 "wall_ms":1500,"request_cap":10,"request_bytes_cap":1280,
                 "response_bytes_cap":16384},**kw)

class Tests(unittest.TestCase):
    def test_actual_gateway_and_group(self):
        for domain,budget,policy,status in [
            ("causal",3,"reference","passed"),("abstract",1,"reference","passed"),
            ("memory",5,"reference","passed"),("engineering",1,"reference","passed"),
            ("abstract",1,"zero","failed"),("causal",2,"reference","exhausted")]:
            with self.subTest(domain=domain,status=status),tempfile.TemporaryDirectory() as td:
                root=pathlib.Path(td);src=root/"plan.json";out=root/"run"
                src.write_text(json.dumps(plan(domain=domain,budget=budget)))
                record=run(PARENT,LAUNCHER,EXE,src,out,policy)
                self.assertEqual(record["status"],status)
                self.assertGreater(record["worker_cpu_usec"],0)
                self.assertGreater(record["worker_memory_peak_bytes"],0)
                self.assertTrue(record["empty_after_cleanup"])
                self.assertEqual(json.loads((out/"supervision.json").read_text()),record)
                cleanup=json.loads((out/"cleanup.json").read_text())
                self.assertEqual(set(cleanup["groups"]),{"worker","gateway"})
                for g in cleanup["groups"].values():
                    self.assertTrue(g["empty"] and g["removed"] and g["launcher_reaped"])
                    self.assertEqual(g["errors"],[])
                self.assertFalse(list(PARENT.glob("ogib-fixture-*")))
    def test_stalled_worker_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json";out=root/"run"
            src.write_text(json.dumps(plan(wall_ms=1000)))
            with self.assertRaisesRegex(RuntimeError,"invalid supervised fixture"):
                run(PARENT,LAUNCHER,EXE,src,out,"stall",Limits(wall_ms=300,cpu_usec=1000000))
            self.assertFalse((out/"supervision.json").exists())
            cleanup=json.loads((out/"cleanup.json").read_text())
            self.assertTrue(all(g["removed"] for g in cleanup["groups"].values()))
            self.assertFalse(list(PARENT.glob("ogib-fixture-*")))
    def test_no_arbitrary_policy(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            with self.assertRaises(ValueError):run(PARENT,LAUNCHER,EXE,root/"missing",root/"run","arbitrary")
            self.assertFalse((root/"run").exists())

if __name__=="__main__":
    unittest.main()
