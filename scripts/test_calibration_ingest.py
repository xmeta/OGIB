"""Actual bounded ingestion and hostile data-shape fixtures; no untrusted executables."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import calibration_ingest as ingest

ROOT,REV,*paths=sys.argv[1:]
EXES=dict(zip(("text","opaque-goal","bilateral","civilization"),paths[:4]))
GRADER=paths[4]
ROOT=pathlib.Path(ROOT)
ARGS=[REV,*paths]

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=pathlib.Path(self.tmp.name)
        self.root=self.base/"suite"
        shutil.copytree(ROOT,self.root)
    def verify(self):
        return ingest.verify(self.root,REV,EXES,GRADER)
    def reject(self,pattern=None):
        with self.assertRaises((OSError,ValueError)) as err:self.verify()
        if pattern:self.assertRegex(str(err.exception),pattern)
    def test_actual_clean_suite(self):
        r=self.verify();s=r["verified_summary"];inv=r["source_snapshot"]
        self.assertEqual(len(s["runs"]),48)
        self.assertEqual(inv["files"],242)
        self.assertEqual(inv["bytes"],sum(x["bytes"] for x in inv["index"].values()))
        self.assertEqual(inv["index"]["summary.json"]["sha256"],ingest.suite.file_sha(self.root/"summary.json"))
        self.assertEqual(s,ingest.suite.verify(self.root,REV,EXES,GRADER))
    def test_symlink_file_and_root(self):
        p=self.root/"manifest.json";target=self.base/"manifest"
        p.rename(target);p.symlink_to(target)
        self.reject("single-link regular")
        p.unlink();target.rename(p)
        alias=self.base/"alias";alias.symlink_to(self.root,target_is_directory=True)
        for source in (alias,str(alias)+"/",str(alias)+"/."):
            with self.assertRaises(OSError):ingest.verify(source,REV,EXES,GRADER)
    def test_symlink_directory(self):
        p=self.root/"abstract-1-reference";q=self.base/"other"
        p.rename(q);p.symlink_to(q,target_is_directory=True)
        self.reject()
    def test_hardlink(self):
        p=self.root/"abstract-1-reference/receipt.json"
        os.link(p,self.base/"alias")
        self.reject("single-link regular")
    def test_fifo_without_writer(self):
        p=self.root/"abstract-1-reference/responses.jsonl"
        p.unlink();os.mkfifo(p)
        # Separate process, hard deadline; do not hang on named pipe.
        cmd=[sys.executable,ingest.__file__,REV,str(self.root),*paths]
        r=subprocess.run(cmd,capture_output=True,timeout=5)
        self.assertEqual(r.returncode,2);self.assertEqual(r.stdout,b"")
        self.assertIn(b"single-link regular",r.stderr)
    def test_oversized_sparse_file(self):
        p=self.root/"abstract-1-reference/responses.jsonl"
        with p.open("wb") as f:f.truncate(ingest.suite.live_pilot.MAX_RESPONSES+1)
        self.reject("byte limit")
    def test_extra_root_and_child(self):
        p=self.root/"unregistered";p.mkdir()
        self.reject("unexpected")
        p.rmdir();(self.root/"abstract-1-reference"/"unexpected").write_bytes(b"")
        self.reject("unexpected")
    def test_missing_file(self):
        (self.root/"abstract-1-reference/receipt.json").unlink()
        self.reject("missing")
    def test_total_cap(self):
        with patch.object(ingest,"MAX_TOTAL",1024):self.reject("byte limit")
    def test_change_during_read(self):
        original=os.read
        done=False
        def mutate(fd,n):
            nonlocal done
            data=original(fd,n)
            if not done:
                done=True
                with (self.root/"manifest.json").open("ab") as f:f.write(b" ")
            return data
        with patch.object(ingest.os,"read",mutate):self.reject("changed")
    def test_inode_replacement_after_pin(self):
        original=os.open
        done=False
        def swap(path,flags,*args,**kw):
            nonlocal done
            if not done and flags==ingest.READ_FLAGS and str(path).startswith("/proc/self/fd/"):
                done=True
                p=self.root/"manifest.json"
                p.rename(self.base/"original")
                os.mkfifo(p)
            return original(path,flags,*args,**kw)
        with patch.object(ingest.os,"open",swap):
            self.reject("changed")
        self.assertTrue(done)
    def test_snapshot_no_source_reread(self):
        # Mutation after acquisition must not change the bytes actually scored.
        original=ingest.suite.verify
        def change_then_verify(root,*args):
            (self.root/"summary.json").write_bytes(b"corrupted")
            return original(root,*args)
        with patch.object(ingest.suite,"verify",change_then_verify):
            r=self.verify()
        self.assertEqual(len(r["verified_summary"]["runs"]),48)
        self.reject()
    def test_coherent_shape_but_invalid_score(self):
        p=self.root/"summary.json"
        d=ingest.suite.strict.strict_json(p.read_bytes())
        d["runs"][0]["passed"]=False
        p.write_bytes(ingest.suite.encode(d))
        self.reject("summary mismatch")

if __name__=="__main__":unittest.main(argv=[sys.argv[0]])
