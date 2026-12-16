"""Unit checks plus explicit real-kernel integration on a delegated service."""
import os
import pathlib
import sys
import unittest
from unittest.mock import patch
from cgroup_fixture import Limits,ROOT,numbers,prepare,run,write

PARENT=None

class Unit(unittest.TestCase):
    def test_invalid_limits_and_fixture_fail_before_launch(self):
        for limits in (Limits(tasks=0),Limits(memory_bytes=1),Limits(wall_ms=True),
                       Limits(quota_usec=100001),Limits(cpu_usec=0)):
            with self.assertRaises(ValueError):limits.check()
        with patch("cgroup_fixture.subprocess.Popen") as launch:
            with self.assertRaises(ValueError):run(ROOT,"arbitrary")
            with self.assertRaises(ValueError):run(ROOT,"exit")
            launch.assert_not_called()
    def test_counter_parser(self):
        self.assertEqual(numbers("usage_usec 12\nuser_usec 10\n"),{"usage_usec":12,"user_usec":10})
        for bad in ["usage_usec -1","x 1\nx 2","x","x 1 2","x NaN"]:
            with self.assertRaises(ValueError):numbers(bad)

@unittest.skipUnless("--delegated" in sys.argv,"explicit dedicated cgroup required")
class Kernel(unittest.TestCase):
    def test_exit_and_cleanup(self):
        r=run(PARENT,"exit")
        self.assertEqual((r["reason"],r["returncode"]),("exit",0))
        self.assertTrue(r["empty_after_cleanup"])
        self.assertGreater(r["cgroup_cpu_usec"],0)
        self.assertGreater(r["cgroup_memory_peak_bytes"],0)
    def test_cpu_and_wall(self):
        r=run(PARENT,"cpu",Limits(wall_ms=4000,cpu_usec=100000))
        self.assertEqual(r["reason"],"cpu_budget")
        self.assertGreaterEqual(r["cgroup_cpu_usec"],100000)
        self.assertTrue(r["empty_after_cleanup"])
        r=run(PARENT,"sleep",Limits(wall_ms=700,cpu_usec=1000000))
        self.assertEqual(r["reason"],"wall_budget")
        self.assertTrue(r["empty_after_cleanup"])
    def test_descendant(self):
        r=run(PARENT,"descendant")
        self.assertEqual(r["reason"],"residual_descendants")
        self.assertTrue(r["residual_descendants"] and r["empty_after_cleanup"])
    def test_pids_and_memory(self):
        r=run(PARENT,"pids",Limits(tasks=1))
        self.assertEqual((r["reason"],r["returncode"]),("pids_denied",0))
        self.assertGreater(r["pids_max_events"],0)
        self.assertTrue(r["empty_after_cleanup"])
        r=run(PARENT,"memory",Limits(wall_ms=4000,cpu_usec=2000000))
        self.assertEqual(r["reason"],"memory_oom")
        self.assertGreater(r["oom_kills"],0)
        self.assertTrue(r["empty_after_cleanup"])

def delegated_parent():
    # Only inside a new operator-created service; never configure the root
    # cgroup, a runner-wide group, or a preexisting workload.
    unit=os.environ["OGIB_CGROUP_TEST_UNIT"]
    if not unit.startswith("ogib-fixture-") or not unit.endswith(".service"):
        raise RuntimeError("invalid dedicated test unit")
    rows=pathlib.Path("/proc/self/cgroup").read_text().splitlines()
    if len(rows)!=1 or not rows[0].startswith("0::/"):
        raise RuntimeError("require unified cgroup v2")
    parent=ROOT/rows[0][4:]
    if parent.name!=unit or ROOT not in parent.parents:
        raise RuntimeError("not in dedicated delegated service")
    if (parent/"cgroup.procs").read_text().split()!=[str(os.getpid())]:
        raise RuntimeError("unexpected service members")
    if not {"cpu","memory","pids"}<=set((parent/"cgroup.controllers").read_text().split()):
        raise RuntimeError("missing delegated controllers")
    own=parent/"supervisor"
    own.mkdir()
    write(own,"cgroup.procs",os.getpid())
    write(parent,"cgroup.subtree_control","+cpu +memory +pids")
    return parent

if __name__=="__main__":
    if "--delegated" in sys.argv:
        sys.argv.remove("--delegated")
        PARENT=delegated_parent()
    unittest.main()
