"""Actual public binary sessions; ephemeral test keys, no private assets."""
import copy
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import binary_challenge_checkpoint as c
from test_binary_gateway import EXES,plan,actions
from fc_opaque_wire import Wire

def keys(root,name):
    private=root/(name+".pem");public=root/(name+".der")
    c.crypto.openssl(["genpkey","-algorithm","ED25519","-out",str(private)])
    private.chmod(0o600)
    c.crypto.openssl(["pkey","-in",str(private),"-pubout","-outform","DER","-out",str(public)])
    return private,public,c.sha(public.read_bytes())

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        cls.root=pathlib.Path(cls.tmp.name)
        cls.private,cls.public,cls.pin=keys(cls.root,"test")
        cls.other_private,cls.other_public,cls.other_pin=keys(cls.root,"other")
        cls.runs={}
        for family in EXES:
            for i in range(2):
                root=cls.root/(family+"-"+str(i));root.mkdir()
                p=plan(family);template=c.gateway.encode({"schema":1,"kind":"public-binary-challenge","gateway":p})
                raw=c.prepare(template);src=root/"plan.json";src.write_bytes(raw);out=root/"out"
                exe=EXES[family]
                child=subprocess.Popen([sys.executable,c.gateway.__file__,str(exe),str(src),str(out)],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
                try:
                    w=Wire(child.stdout.fileno(),child.stdin.fileno(),time.monotonic()+10)
                    _,_,initial,reply,_,_=c.gateway.base.ADAPTERS[family]
                    frames=actions(family)
                    for j in range(len(frames)+1):
                        size=initial if j==0 else reply
                        data=w.receive(size+17)
                        if data[size]!=int(j==len(frames)):raise AssertionError("terminal")
                        w.send(data[size+1:]+(frames[j] if j<len(frames) else b""))
                    child.stdin.close();w.eof()
                    if child.wait(timeout=5)!=0:raise AssertionError(child.stderr.read())
                finally:
                    if child.poll() is None:child.kill()
                    child.wait(timeout=5)
                    for f in (child.stdin,child.stdout,child.stderr):f.close()
                expected=c.sha(raw)
                envelope=c.sign(out,expected,exe,cls.public,cls.pin,cls.private)
                signed=root/"signed.json";signed.write_bytes(c.encode(envelope))
                cls.runs[family,i]=(out,expected,exe,envelope,signed)
    def setUp(self):
        self.work=tempfile.TemporaryDirectory();self.addCleanup(self.work.cleanup)
        self.base=pathlib.Path(self.work.name)
    def check(self,record,*,source=None,expected=None,raw=None,key=None,pin=None):
        out,p,exe,e,signed=record
        return c.verify_bytes(c.encode(e) if raw is None else raw,
                out if source is None else source,p if expected is None else expected,exe,
                self.public if key is None else key,self.pin if pin is None else pin)
    def test_actual_six_signed_sessions(self):
        ids=set()
        for record in self.runs.values():
            out,p,exe,e,signed=record
            result=c.verify(signed,out,p,exe,self.public,self.pin)
            self.assertEqual(result,e["payload"])
            evidence=result["evidence"]
            self.assertEqual(evidence["inventory"]["files"],5)
            self.assertEqual(evidence["plan_sha256"],p)
            self.assertNotIn(evidence["run_id"],ids);ids.add(evidence["run_id"])
            self.assertEqual(evidence,c.replay(out,p,exe))
        self.assertEqual(len(ids),6)
    def test_cross_attempt_and_wrong_plan(self):
        for family in EXES:
            a,b=self.runs[family,0],self.runs[family,1]
            self.assertNotEqual(a[1],b[1])
            self.assertEqual((a[0]/"actions.bin").read_bytes(),(b[0]/"actions.bin").read_bytes())
            self.assertEqual((a[0]/"observations.bin").read_bytes(),(b[0]/"observations.bin").read_bytes())
            with self.assertRaisesRegex(ValueError,"expected plan"):
                self.check(a,source=b[0])
            with self.assertRaisesRegex(ValueError,"signed evidence mismatch"):
                self.check(a,source=b[0],expected=b[1])
    def test_rewritten_coherent_transcript(self):
        a=self.runs["bilateral",0];b=self.runs["bilateral",1]
        out,p,exe,e,_=a
        clone=self.base/"clone";shutil.copytree(out,clone)
        trace=(b[0]/"challenges.bin").read_bytes()
        (clone/"challenges.bin").write_bytes(trace)
        original=e["payload"]["evidence"]["receipt"]
        inner=original["gateway_receipt"]
        raw=(clone/"plan.json").read_bytes()
        receipt=c.gateway.receipt(c.gateway.load(raw),raw,exe,
              (clone/"actions.bin").read_bytes(),(clone/"observations.bin").read_bytes(),
              trace,inner["resources"]["exchange_wall_ns"])
        (clone/"receipt.json").write_bytes(c.gateway.encode(receipt)+b"\n")
        changed=c.replay(clone,p,exe)
        self.assertNotEqual(changed,e["payload"]["evidence"])
        with self.assertRaisesRegex(ValueError,"signed evidence mismatch"):
            self.check(a,source=clone)
        forged=copy.deepcopy(e);forged["payload"]["evidence"]=changed
        with self.assertRaisesRegex(ValueError,"signature operation"):
            self.check(a,source=clone,raw=c.encode(forged))
    def test_bad_key_signature_and_domain(self):
        a=self.runs["opaque-goal",0]
        with self.assertRaisesRegex(ValueError,"public key mismatch"):
            self.check(a,key=self.other_public)
        with self.assertRaisesRegex(ValueError,"domain or key"):
            self.check(a,key=self.other_public,pin=self.other_pin)
        for mutate in (
            lambda e:e["payload"].update(kind=c.crypto.DOMAIN),
            lambda e:e["payload"].update(algorithm="RSA"),
            lambda e:e["payload"].update(official=True),
            lambda e:e.update(signature="00"*64),
            lambda e:e["payload"]["evidence"].update(run_id="0"*32)):
            e=copy.deepcopy(a[3]);mutate(e)
            with self.assertRaises(ValueError):self.check(a,raw=c.encode(e))
        with self.assertRaisesRegex(ValueError,"signature operation"):
            c.sign(a[0],a[1],a[2],self.public,self.pin,self.other_private)
    def test_unsafe_files_and_bounds(self):
        out,p,exe,_,signed=self.runs["civilization",0]
        clone=self.base/"clone";shutil.copytree(out,clone)
        name=clone/"actions.bin";original=name.read_bytes()
        for kind in ("extra","missing","symlink","fifo","hardlink","oversized"):
            with self.subTest(kind=kind):
                if kind=="extra":target=clone/"extra";target.write_bytes(b"x")
                else:
                    target=name;target.unlink()
                    if kind=="symlink":target.symlink_to(out/"actions.bin")
                    elif kind=="fifo":os.mkfifo(target)
                    elif kind=="hardlink":
                        other=self.base/"other";other.write_bytes(original);os.link(other,target)
                    elif kind=="oversized":target.write_bytes(b"x"*1505)
                with self.assertRaises((ValueError,OSError)):c.replay(clone,p,exe)
                if target.exists() or target.is_symlink():target.unlink()
                if kind!="extra":name.write_bytes(original)
        bad=self.base/"checkpoint";bad.write_bytes(b"x"*(c.MAX_CHECKPOINT+1))
        with self.assertRaisesRegex(ValueError,"byte limit"):
            c.verify(bad,out,p,exe,self.public,self.pin)
        link=self.base/"alias";link.symlink_to(signed)
        with self.assertRaisesRegex(ValueError,"regular"):
            c.verify(link,out,p,exe,self.public,self.pin)
        self.assertEqual(c.replay(clone,p,exe),self.runs["civilization",0][3]["payload"]["evidence"])
    def test_cli_and_preparation(self):
        out,p,exe,e,signed=self.runs["opaque-goal",0]
        cmd=[sys.executable,c.__file__,"verify",str(signed),str(out),p,str(exe),str(self.public),self.pin]
        r=subprocess.run(cmd,capture_output=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(c.strict.strict_json(r.stdout),e["payload"])
        cmd[5]="0"*64
        r=subprocess.run(cmd,capture_output=True,timeout=15)
        self.assertEqual(r.returncode,2);self.assertEqual(r.stdout,b"")
        cmd=[sys.executable,c.__file__,"sign",str(out),p,str(exe),str(self.public),self.pin,str(self.private)]
        r=subprocess.run(cmd,capture_output=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(r.stdout,c.encode(e))
        template=out/"plan.json"
        r=subprocess.run([sys.executable,c.__file__,"prepare",str(template)],capture_output=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertNotEqual(c.sha(r.stdout),p)
        a=c.plan_check(r.stdout,c.sha(r.stdout));b=c.plan_check(template.read_bytes(),p)
        a["task"]["run_id"]=b["task"]["run_id"]
        self.assertEqual(a,b)

if __name__=="__main__":unittest.main()
