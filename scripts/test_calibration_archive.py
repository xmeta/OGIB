"""Public real-suite archive replay and malformed ZIP fixtures."""
import hashlib
import io
import pathlib
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile
import zlib
from unittest.mock import patch

import calibration_archive as a

ROOT,REV,*paths=sys.argv[1:]
ROOT=pathlib.Path(ROOT)
EXES=dict(zip(("text","opaque-goal","bilateral","civilization"),paths[:4]))
GRADER=paths[4]
EXPECTED=a.ingest.verify(ROOT,REV,EXES,GRADER)
FILES={str(p.relative_to(ROOT.parent)).replace(ROOT.name+"/","suite/",1):p
       for p in ROOT.rglob("*") if p.is_file()}

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        self.path=self.root/"test.zip"
    def pack(self,change=None,extra=(),method=zipfile.ZIP_DEFLATED,dirs=False):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore",UserWarning)
            with zipfile.ZipFile(self.path,"w",compression=method) as z:
                if dirs:
                    z.mkdir("suite")
                    for name in sorted({n.rsplit("/",1)[0] for n in FILES if n.count("/")==2}):
                        z.mkdir(name)
                    z.mkdir("bin")
                for n,p in FILES.items():
                    value=p.read_bytes()
                    item=(n,value) if change is None else change(n,value)
                    if item is not None:z.writestr(*item)
                for item in extra:z.writestr(*item)
    def verify(self):
        return a.verify(self.path,REV,EXES,GRADER)
    def reject(self,pattern):
        with self.assertRaisesRegex((ValueError,zipfile.BadZipFile,zlib.error),pattern):self.verify()
    def test_real_suite_stored_deflate_and_ignored_members(self):
        for method in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
            self.pack(extra=(("bin/binary_grade",b"not an executable"),("attempts.sqlite",b"not SQLite")),method=method,dirs=True)
            result=self.verify()
            self.assertEqual(result["ingest"],EXPECTED)
            self.assertEqual(result["ignored_members"],["attempts.sqlite","bin/binary_grade"])
            self.assertEqual(result["archive"]["sha256"],hashlib.sha256(self.path.read_bytes()).hexdigest())
            self.assertEqual(result["ingest"]["source_snapshot"]["files"],242)
    def test_streaming_zip_data_descriptors(self):
        class Streaming(io.BytesIO):
            def seek(self,*args):raise OSError("not seekable")
        stream=Streaming()
        with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for n,p in FILES.items():z.writestr(n,p.read_bytes())
        self.path.write_bytes(stream.getvalue())
        with zipfile.ZipFile(self.path) as z:
            self.assertTrue(all(i.flag_bits&8 for i in z.infolist()))
        self.assertEqual(self.verify()["ingest"],EXPECTED)
    def test_unsafe_names_duplicate_and_missing(self):
        for name in ("../outside","suite/../outside","/absolute","suite//bad","suite/./bad","suite\\bad","C:/bad","suite/manifest.json"):
            with self.subTest(name=name):
                self.pack(extra=((name,b"bad"),))
                self.reject("unsafe|duplicate|unexpected")
        self.pack(change=lambda n,v:None if n=="suite/manifest.json" else (n,v))
        self.reject("missing manifest")
        self.pack(change=lambda n,v:None if n=="suite/summary.json" else (n,v))
        self.reject("missing suite member")
        self.pack(extra=(("suite/unexpected",b"bad"),))
        self.reject("unexpected")
        self.assertFalse((self.root/"outside").exists())
    def test_special_types_and_oversize(self):
        for mode in (stat.S_IFLNK,stat.S_IFIFO,stat.S_IFCHR,stat.S_IFDIR):
            i=zipfile.ZipInfo("bin/binary_grade");i.create_system=3;i.external_attr=(mode|0o777)<<16
            self.pack(extra=((i,b"bad"),))
            self.reject("nonregular")
        self.pack(change=lambda n,v:(n,b"x"*(a.suite.MAX_SUMMARY+1)) if n=="suite/summary.json" else (n,v))
        self.reject("byte limit")
        self.pack()
        with patch.object(a,"MAX_TOTAL",10):
            self.reject("byte limit")
        with patch.object(a,"MAX_ARCHIVE",32):
            self.reject("archive size|byte limit")
        with patch.object(a,"MAX_MEMBERS",20):
            self.reject("directory")
    def test_bad_directory_and_local_metadata(self):
        self.pack()
        original=self.path.read_bytes()
        # False EOCD count, trailing data, invalid central filename byte.
        pos=len(original)-a.EOCD.size
        for delta in (1,-1):
            raw=bytearray(original);n=struct.unpack_from("<H",raw,pos+10)[0]+delta
            struct.pack_into("<HH",raw,pos+8,n,n)
            self.path.write_bytes(raw);self.reject("member count")
        self.path.write_bytes(original+b"x");self.reject("directory")
        cd=struct.unpack_from("<L",original,pos+16)[0]
        raw=bytearray(original);raw[cd+46]=0
        self.path.write_bytes(raw);self.reject("member name")
        raw=bytearray(original);raw[a.LOCAL.size]^=1
        self.path.write_bytes(raw);self.reject("local member name")
        raw=bytearray(original);raw[6]^=8
        self.path.write_bytes(raw);self.reject("local header")
        # A second central entry aliases the first local header.
        raw=bytearray(original)
        lengths=struct.unpack_from("<3H",raw,cd+28)
        second=cd+46+sum(lengths)
        struct.pack_into("<L",raw,second+42,struct.unpack_from("<L",raw,cd+42)[0])
        self.path.write_bytes(raw);self.reject("overlapping")
    def test_zip64_locator_rejected_before_zipfile(self):
        # A single ordinary central record contains a comment that looks
        # like a ZIP64 EOCD + locator. The two directories disagree.
        central=struct.Struct("<4s6H3L5H2L")
        def record(comment=0):
            return central.pack(b"PK\x01\x02",20,20,0,0,0,0,0,0,0,
                                1,0,comment,0,0,0,0)+b"x"
        local=a.LOCAL.pack(b"PK\x03\x04",20,0,0,0,0,0,0,0,1,0)+b"x"
        count=6001
        big=record()*(count-1)
        tail=record(76)
        offset=len(local)
        large_size=len(big)+len(tail)
        self.assertGreater(count,a.MAX_MEMBERS)
        self.assertGreater(large_size,a.MAX_CENTRAL)
        z64=struct.pack("<4sQ2H2L4Q",b"PK\x06\x06",44,45,45,0,0,
                        count,count,large_size,offset)
        locator=struct.pack("<4sLQL",b"PK\x06\x07",0,
                            offset+large_size,1)
        ordinary=a.EOCD.pack(b"PK\x05\x06",0,0,1,1,
                             len(tail)+len(z64)+len(locator),offset+len(big),0)
        raw=local+big+tail+z64+locator+ordinary
        self.path.write_bytes(raw)
        # Prove the real standard-library parser sees the alternative
        # oversized directory; only synthetic bounded data used here.
        with zipfile.ZipFile(self.path) as z:
            self.assertEqual(len(z.infolist()),count)
            self.assertEqual(z.start_dir,offset)
        # Both the preflight and the complete verifier fail before ZipFile
        # is constructed. Do not rely on post-allocation count checks.
        with patch.object(a.zipfile,"ZipFile",side_effect=AssertionError("parser called")) as parser:
            self.reject("ZIP64 end records")
            parser.assert_not_called()
        # Even a malformed locator with the exact signature is forbidden.
        broken=bytearray(raw);broken[-a.EOCD.size-16: -a.EOCD.size]=bytes(16)
        self.path.write_bytes(broken)
        with patch.object(a.zipfile,"ZipFile",side_effect=AssertionError("parser called")) as parser:
            self.reject("ZIP64 end records")
            parser.assert_not_called()
    def test_crc_and_declared_length(self):
        self.pack(method=zipfile.ZIP_STORED)
        raw=bytearray(self.path.read_bytes())
        with zipfile.ZipFile(self.path) as z:
            i=z.getinfo("suite/summary.json")
            start=a.spans(self.path,z.infolist(),a.preflight(self.path)[1])[i.filename]
        raw[start]^=1;self.path.write_bytes(raw)
        self.reject("CRC")
        # Direct strict inflater regression: a valid deflate stream has
        # more output than advertised, which must not be silently truncated.
        data=b"x"*10000;co=zlib.compressobj(wbits=-15)
        encoded=co.compress(data)+co.flush()
        self.path.write_bytes(encoded)
        i=zipfile.ZipInfo("synthetic");i.compress_type=zipfile.ZIP_DEFLATED
        i.compress_size=len(encoded);i.file_size=1;i.CRC=zlib.crc32(b"x")
        with self.assertRaisesRegex(ValueError,"oversized|length"):
            a.read(self.path,i,0,1)
        i.file_size=len(data);i.CRC=zlib.crc32(data)
        self.assertEqual(a.read(self.path,i,0,len(data)),data)
    def test_source_symlink_fifo_and_invalid_summary(self):
        self.pack()
        target=self.root/"actual.zip";self.path.rename(target);self.path.symlink_to(target)
        self.reject("regular")
        self.path.unlink()
        import os
        os.mkfifo(self.path)
        cmd=[sys.executable,a.__file__,REV,str(self.path),*paths]
        r=subprocess.run(cmd,capture_output=True,timeout=5)
        self.assertEqual(r.returncode,2);self.assertEqual(r.stdout,b"")
        self.path.unlink()
        self.pack(change=lambda n,v:(n,b"{}") if n=="suite/summary.json" else (n,v))
        self.reject("summary mismatch")

if __name__=="__main__":unittest.main(argv=[sys.argv[0]])
