"""Fault injection: lifecycle failures must not produce successful evidence."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

import born_client_run as br

def plan():
    return {"schema":1,"run_id":"fault","repeat":0,"domain":"causal","seed":"42",
            "budget":3,"source_revision":"a"*40,"system_id":"fixture",
            "wall_ms":1500,"request_cap":10,"request_bytes_cap":1280,
            "response_bytes_cap":16384}

class Tests(unittest.TestCase):
    def exercise(self,fault):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);src=root/"plan.json";src.write_text(json.dumps(plan()))
            out=root/"run"
            groups=[Mock(name="worker_group"),Mock(name="gateway_group")]
            worker,judge=Mock(),Mock()
            worker.poll.return_value=judge.poll.return_value=0
            worker.returncode=judge.returncode=0
            calls=[]
            kills=[0,0]
            def write(group,key,value):
                i=groups.index(group);kills[i]+=1;calls.append(("kill",i,kills[i]))
                if fault=="kill" and i==0 and kills[i]==1:raise OSError("injected kill failure")
            def populated(group):
                i=groups.index(group)
                if fault=="residual" and i==0 and kills[i]>=2:return True
                return False
            def counters(group,name):
                if fault=="counter" and group is groups[0] and name=="memory.events":
                    raise OSError("injected read failure")
                return {"usage_usec":10,"oom_kill":0,"max":0}
            def timeout(*,timeout):
                calls.append(("wait",0))
                raise subprocess.TimeoutExpired("fixture",timeout)
            if fault=="late":
                worker.wait.side_effect=[subprocess.TimeoutExpired("fixture",1),0]
                worker.kill.side_effect=lambda:calls.append(("launcher_kill",0))
            if fault=="judge":
                judge.wait.side_effect=[subprocess.TimeoutExpired("fixture",1),0]
            if fault=="reap":
                worker.wait.side_effect=timeout
                worker.kill.side_effect=OSError("injected launcher kill")
            # The real cleanup is exercised inside run; only kernel/process
            # interfaces are substituted. Advance clock for persistent residual.
            with patch.object(br.cg,"prepare",side_effect=groups),                  patch.object(br.subprocess,"Popen",side_effect=[worker,judge]),                  patch.object(br.cg,"write",side_effect=write),                  patch.object(br.cg,"populated",side_effect=populated),                  patch.object(br.cg,"counters",side_effect=counters),                  patch.object(br.cg,"integer",return_value=4096),                  patch.object(br.time,"monotonic",side_effect=range(100)):
                with self.assertRaisesRegex(RuntimeError,"invalid supervised fixture"):
                    br.run(root,sys.executable,sys.executable,src,out,"reference")
            self.assertFalse((out/"supervision.json").exists())
            evidence=json.loads((out/"cleanup.json").read_text())["groups"]
            self.assertEqual(kills,[2,2])
            self.assertTrue(evidence["gateway"]["removed"])
            groups[1].rmdir.assert_called_once()
            if fault=="residual":
                self.assertFalse(evidence["worker"]["removed"])
                groups[0].rmdir.assert_not_called()
            else:
                self.assertTrue(evidence["worker"]["removed"])
                groups[0].rmdir.assert_called_once()
            stages=[e["stage"] for g in evidence.values() for e in g["errors"]]
            if fault=="late":
                self.assertLess(calls.index(("launcher_kill",0)),calls.index(("kill",0,2)))
                self.assertIn("launcher_wait",stages)
            if fault=="judge":self.assertIn("launcher_wait",stages)
            if fault=="kill":self.assertIn("initial_kill",stages)
            if fault=="counter":self.assertIn("oom_kills",stages)
            if fault=="residual":self.assertIn("empty_check",stages)
            if fault=="reap":
                self.assertIn("launcher_kill",stages);self.assertIn("launcher_reap",stages)
                self.assertFalse(evidence["worker"]["launcher_reaped"])
    def test_faults(self):
        for fault in ("judge","late","kill","counter","residual","reap"):
            with self.subTest(fault=fault):self.exercise(fault)

if __name__=="__main__":
    unittest.main()
