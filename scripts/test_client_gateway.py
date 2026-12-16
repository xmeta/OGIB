"""Real Rust evaluator over a public client pipe; no agent execution."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

from client_gateway import verify,load_plan
EXE=pathlib.Path(sys.argv.pop(1)).resolve()
GATEWAY=pathlib.Path(__file__).with_name("client_gateway.py")

def plan(**kw):
    return dict({"schema":1,"run_id":"client","repeat":0,"domain":"causal","seed":"42",
                 "budget":3,"source_revision":"a"*40,"system_id":"python-fixture",
                 "wall_ms":10000,"request_cap":10,"request_bytes_cap":1280,
                 "response_bytes_cap":16384},**kw)

class Tests(unittest.TestCase):
    def start(self,root,p):
        src=root/"plan.json"
        src.write_text(json.dumps(p),encoding="utf-8")
        out=root/"run"
        child=subprocess.Popen([sys.executable,str(GATEWAY),str(EXE),str(src),str(out)],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.addCleanup(child.stdin.close)
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.stderr.close)
        self.addCleanup(lambda: (child.kill() if child.poll() is None else None,child.wait(timeout=5)))
        return child,src,out
    def line(self,child):
        return json.loads(child.stdout.readline())
    def send(self,child,wire):
        child.stdin.write(wire);child.stdin.flush()
    def test_observation_driven_client_and_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root=pathlib.Path(temp)
            child,src,out=self.start(root,plan())
            initial=self.line(child)
            target=initial["observation"]["target"]
            self.assertEqual(initial["id"],0)
            self.send(child,b"1 probe 0\n")
            b=self.line(child)["observation"]["value"]
            self.send(child,b"2 probe 1\n")
            y=self.line(child)["observation"]["value"]
            self.send(child,f"3 submit {(y-b)*target+b}\n".encode())
            self.assertEqual(self.line(child)["status"],"passed")
            self.assertEqual(child.wait(timeout=15),0)
            r=verify(out,src,EXE)
            self.assertEqual(r["resources"]["action_count"],3)
            self.assertEqual(r["resources"]["request_count"],3)
            self.assertEqual(r["resources"]["request_bytes"],len((out/"requests.txt").read_bytes()))
            self.assertEqual(r["resources"]["response_bytes"],len((out/"responses.jsonl").read_bytes()))
            self.assertIsNone(r["resources"]["cpu_ns"])
            self.assertIsNone(r["resources"]["external_cost_microusd"])
            self.assertGreater(r["resources"]["exchange_wall_ns"],0)
            for key,value in [("request_count",99),("cpu_ns",0),("exchange_wall_ns",10**15)]:
                bad=json.loads(json.dumps(r));bad["resources"][key]=value
                (out/"receipt.json").write_text(json.dumps(bad))
                with self.assertRaises(ValueError):verify(out,src,EXE)
            (out/"receipt.json").write_text(json.dumps(r))
            raw=(out/"requests.txt").read_bytes()
            (out/"requests.txt").write_bytes(raw.replace(b"probe 0",b"probe 1"))
            with self.assertRaises(ValueError):verify(out,src,EXE)
            (out/"requests.txt").write_bytes(raw)
            src.write_text(json.dumps(plan(repeat=1)))
            with self.assertRaises(ValueError):verify(out,src,EXE)
    def test_terminal_cases(self):
        for p,wire,status in [(plan(budget=0),None,"exhausted"),
                              (plan(budget=1),b"1 submit 0\n","failed"),
                              (plan(budget=1),b"1 probe 0\n","exhausted")]:
            with self.subTest(status=status),tempfile.TemporaryDirectory() as temp:
                child,src,out=self.start(pathlib.Path(temp),p)
                first=self.line(child)
                if wire is not None:
                    self.send(child,wire);first=self.line(child)
                self.assertEqual(first["status"],status)
                self.assertEqual(child.wait(timeout=15),0)
                self.assertEqual(verify(out,src,EXE)["status"],status)
    def test_limits_and_disconnect(self):
        for p,wire in [(plan(request_cap=0),None),
                       (plan(request_bytes_cap=1),b"1 probe 0\n"),
                       (plan(),b"2 probe 0\n"),
                       (plan(),b"1 "+b"x"*126),
                       (plan(),b"1 probe 0\n2 probe 1\n"),
                       (plan(),b"1 probe 0\r\n"),
                       (plan(response_bytes_cap=1),None),
                       (plan(wall_ms=250),None)]:
            with tempfile.TemporaryDirectory() as temp:
                child,src,out=self.start(pathlib.Path(temp),p)
                if wire is not None:
                    self.line(child);self.send(child,wire)
                self.assertEqual(child.wait(timeout=15),2)
                self.assertFalse((out/"receipt.json").exists())
        with tempfile.TemporaryDirectory() as temp:
            child,src,out=self.start(pathlib.Path(temp),plan())
            self.line(child);child.stdin.close()
            self.assertEqual(child.wait(timeout=15),2)
            self.assertFalse((out/"receipt.json").exists())
    def test_remaining_domains_and_observe_quota(self):
        for domain,budget in [("abstract",1),("memory",5),("engineering",1)]:
            with self.subTest(domain=domain),tempfile.TemporaryDirectory() as temp:
                child,src,out=self.start(pathlib.Path(temp),plan(domain=domain,budget=budget))
                first=self.line(child)
                self.send(child,b"1 observe\n")
                observed=self.line(child)
                self.assertEqual(observed["used"],0)
                self.assertEqual(observed["observation"],first["observation"])
                index=2
                obs=observed["observation"]
                if domain=="abstract":
                    b=obs["examples"][0][1];a=obs["examples"][1][1]-b
                    answer=a*obs["target"]+b
                elif domain=="engineering":answer=obs["demand"]+1
                else:
                    values={}
                    for _ in range(4):
                        event=obs["event"]
                        values[event[0]]=event[1]
                        self.send(child,f"{index} advance\n".encode())
                        obs=self.line(child)["observation"];index+=1
                    answer=values[obs["target_key"]]
                self.send(child,f"{index} submit {answer}\n".encode())
                self.assertEqual(self.line(child)["status"],"passed")
                self.assertEqual(child.wait(timeout=15),0)
                resources=verify(out,src,EXE)["resources"]
                self.assertEqual(resources["action_count"],budget)
                self.assertEqual(resources["request_count"],budget+1)
        with tempfile.TemporaryDirectory() as temp:
            child,src,out=self.start(pathlib.Path(temp),plan(request_cap=1))
            self.line(child);self.send(child,b"1 observe\n")
            self.assertEqual(self.line(child)["used"],0)
            self.assertEqual(child.wait(timeout=15),2)
            self.assertFalse((out/"receipt.json").exists())
    def test_plan_validation(self):
        for change in [{"schema":True},{"budget":True},{"request_cap":1025},
                       {"wall_ms":0},{"response_bytes_cap":0},{"request_bytes_cap":-1},
                       {"system_id":"a b"},{"repeat":65536},{"seed":42}]:
            with self.assertRaises(ValueError):load_plan(json.dumps(plan(**change)).encode())
        with self.assertRaises(ValueError):load_plan(b'{"schema":1,"schema":1}')
        with self.assertRaises(ValueError):load_plan(b"\xef\xbb\xbf"+json.dumps(plan()).encode())

if __name__=="__main__":
    unittest.main()
