"""Live public Rust endpoints and fixed synthetic transport faults."""
import copy
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import binary_challenge_gateway as g
from test_binary_gateway import EXES,plan,actions
from fc_opaque_wire import Wire

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
    def start(self,p,exe=None):
        root=pathlib.Path(tempfile.mkdtemp(dir=self.root))
        src=root/"plan.json";out=root/"out"
        src.write_bytes(g.encode({"schema":1,"kind":"public-binary-challenge","gateway":p}))
        child=subprocess.Popen([sys.executable,g.__file__,str(exe or EXES[p["family"]]),str(src),str(out)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
        def cleanup():
            if child.poll() is None:child.kill()
            child.wait(timeout=5)
            for f in (child.stdin,child.stdout,child.stderr):f.close()
        self.addCleanup(cleanup)
        return child,src,out,Wire(child.stdout.fileno(),child.stdin.fileno(),time.monotonic()+10)
    def receive(self,w,size,terminal):
        data=w.receive(size+1+g.TOKEN)
        self.assertEqual(data[size],int(terminal))
        return data[:size],data[size+1:]
    def fail(self,child,out):
        self.assertEqual(child.wait(timeout=5),2)
        self.assertFalse((out/"receipt.json").exists())
    def test_live_three_families(self):
        for family in EXES:
            with self.subTest(family=family):
                p=plan(family);child,src,out,w=self.start(p)
                _,_,initial,reply,_,_=g.base.ADAPTERS[family]
                frames=actions(family);raw=b"";obs=b"";tokens=[]
                for i in range(len(frames)+1):
                    o,t=self.receive(w,initial if not i else reply,i==len(frames))
                    obs+=o;tokens.append(t)
                    if i<len(frames):
                        w.send(t+frames[i]);raw+=frames[i]
                    else:
                        w.send(t);child.stdin.close()
                w.eof();self.assertEqual(child.wait(timeout=5),0)
                r=g.verify(out,src,EXES[family])
                self.assertEqual((out/"actions.bin").read_bytes(),raw)
                self.assertEqual((out/"observations.bin").read_bytes(),obs)
                self.assertEqual((out/"challenges.bin").read_bytes(),b"".join(t+t for t in tokens))
                self.assertEqual(len(set(tokens)),len(tokens))
                self.assertEqual(r["transport"],{"rounds":len(tokens),"challenge_bytes":16,
                    "client_bytes":len(raw)+16*len(tokens),"evaluator_to_client_bytes":len(obs)+17*len(tokens)})
                self.assertEqual((obs,True),g.base.prediction(p,raw))
                inner=r["gateway_receipt"]
                expected=g.base.make_receipt(p,g.encode(p),EXES[family],raw,obs,inner["resources"]["exchange_wall_ns"])
                self.assertEqual(inner,expected)
                grade=inner["task_receipt"]
                self.assertTrue(grade["passed"] if family=="opaque-goal" else grade["result"]["status"]=="passed" if family=="bilateral" else grade["result"]["outcome"]["passed"])
                trace=out/"challenges.bin";original=trace.read_bytes()
                for bad in (original[:-1],bytes([original[0]^1])+original[1:],original[:32]+original[:32]+original[64:]):
                    trace.write_bytes(bad)
                    with self.assertRaises(ValueError):g.verify(out,src,EXES[family])
                trace.write_bytes(original)
                altered=copy.deepcopy(r);altered["transport"]["client_bytes"]+=1
                (out/"receipt.json").write_bytes(g.encode(altered))
                with self.assertRaisesRegex(ValueError,"receipt mismatch"):g.verify(out,src,EXES[family])
    def test_zero_budget_terminal_ack(self):
        for family in ("bilateral","civilization"):
            p=plan(family);p["task"]["budget"]=0
            child,src,out,w=self.start(p)
            _,t=self.receive(w,g.base.ADAPTERS[family][2],True)
            w.send(t);child.stdin.close();w.eof()
            self.assertEqual(child.wait(timeout=5),0)
            r=g.verify(out,src,EXES[family]);self.assertEqual(r["transport"]["rounds"],1)
            self.assertEqual(r["gateway_receipt"]["task_receipt"]["result"]["status"],"exhausted")
    def test_maximum_budget_and_transport_bytes(self):
        for family in ("bilateral","civilization"):
            p=plan(family);p["task"]["budget"]=8
            child,src,out,w=self.start(p)
            _,_,initial,reply,action_cap,obs_cap=g.base.ADAPTERS[family]
            action=bytes(4) if family=="bilateral" else g.base.civilization.frame(bytes(186))
            for i in range(9):
                _,t=self.receive(w,initial if not i else reply,i==8)
                w.send(t+action if i<8 else t)
            child.stdin.close();w.eof();self.assertEqual(child.wait(timeout=5),0)
            r=g.verify(out,src,EXES[family])
            self.assertEqual(r["gateway_receipt"]["task_receipt"]["result"]["status"],"exhausted")
            self.assertEqual(len((out/"challenges.bin").read_bytes()),g.MAX_TRACE)
            self.assertEqual(r["transport"]["client_bytes"],action_cap+144)
            self.assertEqual(r["transport"]["evaluator_to_client_bytes"],obs_cap+153)
    def test_timeout_reaps_direct_evaluator(self):
        p=plan("bilateral",wall_ms=1000)
        initial=g.base.prediction(p,b"")[0]
        marker=self.root/"child.pid";exe=self.root/"sleeping-evaluator"
        exe.write_text("#!/usr/bin/python3\nimport os,time,pathlib\n"
            +f"pathlib.Path({str(marker)!r}).write_text(str(os.getpid()))\n"
            +f"os.write(1,{initial!r})\ntime.sleep(60)\n")
        exe.chmod(0o700)
        child,src,out,w=self.start(p,exe)
        self.receive(w,4,False)
        self.fail(child,out)
        pid=int(marker.read_text())
        with self.assertRaises(ProcessLookupError):os.kill(pid,0)
    def test_wrong_stale_and_truncated_echo(self):
        for mode in ("wrong","stale","partial","disconnect"):
            with self.subTest(mode=mode):
                child,src,out,w=self.start(plan("bilateral",wall_ms=1000))
                _,t=self.receive(w,4,False)
                if mode=="wrong":w.send(bytes([t[0]^1])+t[1:]+bytes(4))
                elif mode=="stale":
                    w.send(t+actions("bilateral")[0])
                    _,next_token=self.receive(w,4,False);self.assertNotEqual(t,next_token)
                    w.send(t+bytes(4))
                elif mode=="partial":w.send(t[:8]);child.stdin.close()
                else:child.stdin.close()
                self.fail(child,out)
    def test_terminal_faults(self):
        for mode in ("wrong","extra","no-eof","no-echo","partial"):
            with self.subTest(mode=mode):
                p=plan("bilateral",wall_ms=400);p["task"]["budget"]=0
                child,src,out,w=self.start(p)
                _,t=self.receive(w,4,True)
                if mode=="wrong":w.send(bytes([t[0]^1])+t[1:]);child.stdin.close()
                elif mode=="extra":w.send(t+b"x");child.stdin.close()
                elif mode=="no-eof":w.send(t)
                elif mode=="partial":w.send(t[:8]);child.stdin.close()
                else:child.stdin.close()
                self.fail(child,out)
    def test_queued_client_actions_and_caps(self):
        for mode in ("pipeline","action-cap","observation-cap","oversize"):
            with self.subTest(mode=mode):
                family="civilization" if mode=="oversize" else "bilateral"
                p=plan(family,wall_ms=1000)
                if mode=="action-cap":p["action_bytes_cap"]=3
                if mode=="observation-cap":p["observation_bytes_cap"]=3
                child,src,out,w=self.start(p)
                if mode!="observation-cap":
                    _,t=self.receive(w,g.base.ADAPTERS[family][2],False)
                    w.send(t+(bytes(8) if mode=="pipeline" else b"\x00\xbb" if mode=="oversize" else bytes(4)))
                self.fail(child,out)
    def test_evaluator_faults_no_challenge(self):
        for mode in ("wrong","truncated","hang","premature","extra-terminal","exit"):
            with self.subTest(mode=mode):
                p=plan("bilateral",wall_ms=400)
                if mode in ("extra-terminal","exit"):p["task"]["budget"]=0
                initial=g.base.prediction(p,b"")[0]
                bodies={"wrong":f"os.write(1,{bytes(4)!r})",
                    "truncated":f"os.write(1,{initial[:2]!r})",
                    "hang":"time.sleep(2)",
                    "premature":f"os.write(1,{initial+bytes(4)!r});time.sleep(2)",
                    "extra-terminal":f"os.write(1,{initial+b'x'!r})",
                    "exit":f"os.write(1,{initial!r});sys.exit(1)"}
                exe=self.root/("fault-"+mode)
                exe.write_text("#!/usr/bin/python3\nimport os,time,sys\n"+bodies[mode]+"\n");exe.chmod(0o700)
                child,src,out,w=self.start(p,exe)
                self.fail(child,out);self.assertEqual(child.stdout.read(),b"")
    def test_reused_challenge_fails_and_restores_blocking(self):
        # Run the real exchange with deterministic test-only RNG injection.
        # Separate client thread supplies exactly one valid frame.
        import threading
        rd,tx=os.pipe();rx,wr=os.pipe()
        for fd in (rd,tx,rx,wr):self.addCleanup(os.close,fd)
        token=b"q"*16;seen=[]
        def client():
            try:
                wire=Wire(rx,tx,time.monotonic()+2)
                seen.append(wire.receive(21))
                wire.send(token+actions("bilateral")[0])
            except OSError as e:seen.append(e)
        th=threading.Thread(target=client);th.start()
        try:
            with patch.object(g.secrets,"token_bytes",return_value=token):
                with self.assertRaisesRegex(ValueError,"challenge reuse"):
                    g.exchange(EXES["bilateral"],plan("bilateral",wall_ms=1000),rd,wr)
        finally:th.join(timeout=2)
        self.assertFalse(th.is_alive());self.assertEqual(seen,[g.base.prediction(plan("bilateral"),b"")[0]+b"\x00"+token])
        self.assertTrue(os.get_blocking(rd));self.assertTrue(os.get_blocking(wr))
    def test_plan_and_same_pipe_rejected(self):
        p=plan("bilateral")
        for bad in (p,{"schema":True,"kind":"public-binary-challenge","gateway":p},
                    {"schema":1,"kind":"other","gateway":p}):
            with self.assertRaises(ValueError):g.load(g.encode(bad))
        rd,wr=os.pipe()
        try:
            with self.assertRaisesRegex(ValueError,"separate FIFO"):
                g.exchange(EXES["bilateral"],p,rd,wr)
        finally:os.close(rd);os.close(wr)

if __name__=="__main__":unittest.main()
