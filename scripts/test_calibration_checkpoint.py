"""Actual public calibration checkpoint signing using disposable test keys."""
import copy
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import calibration_checkpoint as c

DB,ID,SOURCE,*paths=sys.argv[1:]
EXES=dict(zip(c.reg.EXE_NAMES,paths[:4]));GRADER=paths[4]
ENTRY=c.reg.inspect(DB,ID);EXPECTED=ENTRY["plan_sha256"]
SOURCE=pathlib.Path(SOURCE)

def keys(root,name):
    private=root/(name+".pem");public=root/(name+".der")
    c.openssl(["genpkey","-algorithm","ED25519","-out",str(private)])
    private.chmod(0o600)
    c.openssl(["pkey","-in",str(private),"-pubout","-outform","DER","-out",str(public)])
    return private,public,c.suite.sha(public.read_bytes())

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup)
        cls.root=pathlib.Path(cls.temp.name)
        cls.private,cls.public,cls.pin=keys(cls.root,"test-only")
        cls.other_private,cls.other_public,cls.other_pin=keys(cls.root,"other-test-only")
        cls.envelope=c.sign(DB,ID,SOURCE,cls.public,cls.pin,EXPECTED,cls.private,EXES,GRADER)
        cls.raw=c.encode(cls.envelope)
        cls.checkpoint=cls.root/"signed.json";cls.checkpoint.write_bytes(cls.raw)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=pathlib.Path(self.tmp.name)
    def verify(self,raw=None,pin=None,expected=None,key=None):
        return c.verify_bytes(self.raw if raw is None else raw,
                              self.public if key is None else key,
                              self.pin if pin is None else pin,
                              EXPECTED if expected is None else expected)
    def test_actual_signature_and_cli(self):
        result=c.verify(self.checkpoint,self.public,self.pin,EXPECTED)
        self.assertEqual(result["entry"],ENTRY)
        self.assertEqual(len(result["entry"]["report"]["verified_summary"]["runs"]),48)
        self.assertEqual(result["entry"]["report"]["source_snapshot"]["files"],242)
        cmd=[sys.executable,c.__file__,"verify",str(self.checkpoint),str(self.public),self.pin,EXPECTED]
        p=subprocess.run(cmd,capture_output=True,timeout=15)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(c.suite.strict.strict_json(p.stdout),result)
        cmd_sign=[sys.executable,c.__file__,"sign",str(DB),ID,str(SOURCE),
                  str(self.public),self.pin,EXPECTED,str(self.private),*paths]
        p=subprocess.run(cmd_sign,capture_output=True,timeout=30)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(p.stdout,self.raw)
        cmd[-1]="0"*64
        p=subprocess.run(cmd,capture_output=True,timeout=15)
        self.assertEqual(p.returncode,2);self.assertEqual(p.stdout,b"")
    def test_wrong_key_or_expected_reservation(self):
        with self.assertRaisesRegex(ValueError,"public key mismatch"):
            self.verify(key=self.other_public)
        with self.assertRaisesRegex(ValueError,"domain or key mismatch"):
            self.verify(key=self.other_public,pin=self.other_pin)
        with self.assertRaisesRegex(ValueError,"reservation mismatch"):
            self.verify(expected="0"*64)
        with self.assertRaisesRegex(ValueError,"hex"):
            self.verify(pin="x")
    def test_modified_payload_and_signature(self):
        variants=[]
        for mutate in (
            lambda q:q["payload"]["entry"]["plan"].update(attempt_id="different"),
            lambda q:q["payload"]["entry"]["report"]["verified_summary"]["runs"][0].update(passed=False),
            lambda q:q["payload"]["entry"].update(evidence_sha256="0"*64),
            lambda q:q["payload"]["entry"].update(report_sha256="0"*64),
            lambda q:q["payload"].update(kind="other-domain"),
            lambda q:q["payload"].update(algorithm="RSA"),
            lambda q:q.update(signature=("00" if q["signature"][:2]!="00" else "01")+q["signature"][2:]),
            lambda q:q.update(signature="ab"),
        ):
            q=copy.deepcopy(self.envelope);mutate(q);variants.append(q)
        for q in variants:
            with self.assertRaises(ValueError):self.verify(c.encode(q))
    def test_recomputed_hashes_without_key(self):
        q=copy.deepcopy(self.envelope);e=q["payload"]["entry"]
        e["report"]["source_snapshot"]["bytes"]+=1
        e["evidence_sha256"]=c.suite.sha(c.reg.canonical(e["report"]["source_snapshot"]))
        e["report_sha256"]=c.suite.sha(c.reg.canonical({"schema":1,"plan_sha256":EXPECTED,"ingest":e["report"]}))
        c.check_entry(e,EXPECTED)  # coherent hashes alone are not authentication
        with self.assertRaisesRegex(ValueError,"signature operation"):
            self.verify(c.encode(q))
    def test_other_valid_signer_not_trusted(self):
        q=copy.deepcopy(self.envelope)
        q["payload"]["public_key_sha256"]=self.other_pin
        msg=self.base/"message";msg.write_bytes(c.encode(q["payload"]))
        q["signature"]=c.openssl(["pkeyutl","-sign","-rawin","-inkey",str(self.other_private),"-in",str(msg)]).hex()
        self.assertEqual(self.verify(c.encode(q),key=self.other_public,pin=self.other_pin)["entry"],ENTRY)
        with self.assertRaisesRegex(ValueError,"domain or key mismatch"):
            self.verify(c.encode(q))
    def test_noncanonical_oversized_and_special_input(self):
        for raw in (self.raw+b" ",b'{"payload":{},"payload":{},"signature":""}\n',
                    b"x"*(c.MAX_CHECKPOINT+1)):
            with self.assertRaises(ValueError):self.verify(raw)
        alias=self.base/"alias";alias.symlink_to(self.checkpoint)
        with self.assertRaisesRegex(ValueError,"regular"):
            c.verify(alias,self.public,self.pin,EXPECTED)
        large=self.base/"large";large.write_bytes(b"x"*(c.MAX_CHECKPOINT+1))
        with self.assertRaisesRegex(ValueError,"byte limit"):
            c.verify(large,self.public,self.pin,EXPECTED)
    def test_sign_checks_actual_evidence_and_private_key(self):
        clone=self.base/"suite";shutil.copytree(SOURCE,clone)
        (clone/"summary.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError,"summary mismatch"):
            c.sign(DB,ID,clone,self.public,self.pin,EXPECTED,self.private,EXES,GRADER)
        with self.assertRaisesRegex(ValueError,"signature operation"):
            c.sign(DB,ID,SOURCE,self.public,self.pin,EXPECTED,self.other_private,EXES,GRADER)
        alias=self.base/"private";alias.symlink_to(self.private)
        with self.assertRaisesRegex(ValueError,"private key"):
            c.sign(DB,ID,SOURCE,self.public,self.pin,EXPECTED,alias,EXES,GRADER)
    def test_pending_invalid_and_schema_rejected(self):
        db=self.base/"pending.sqlite";c.reg.initialize(db)
        plan=c.reg.plan_for("pending",ENTRY["plan"]["declared_revision"],EXES,GRADER)
        digest=c.reg.reserve(db,plan)
        for status in ("pending","invalid"):
            with self.assertRaisesRegex(ValueError,"entry fields|verified registry"):
                c.sign(db,"pending",SOURCE,self.public,self.pin,digest,self.private,EXES,GRADER)
            if status=="pending":c.reg.invalid(db,plan,"execution_or_verification_failed")
        for mutate in (
            lambda e:e["plan"].update(schema=True),
            lambda e:e["plan"].update(official=True),
            lambda e:e["report"]["verified_summary"].update(schema=99),
        ):
            e=copy.deepcopy(ENTRY);mutate(e)
            with self.assertRaises(ValueError):c.check_entry(e,EXPECTED)
    def test_degenerate_pinned_key_rejected_before_signature(self):
        # The identity key has a signature that older OpenSSL accepts for
        # arbitrary messages. The correct fingerprint must not authorize it.
        key=self.base/"identity.der"
        identity=(1).to_bytes(32,"little")
        raw=c.SPKI_PREFIX+identity
        key.write_bytes(raw);pin=c.suite.sha(raw)
        for passed in (False,True):
            entry=copy.deepcopy(ENTRY)
            entry["report"]["verified_summary"]["runs"][0]["passed"]=passed
            entry["report_sha256"]=c.suite.sha(c.reg.canonical(
                {"schema":1,"plan_sha256":EXPECTED,"ingest":entry["report"]}))
            q={"payload":c.payload(entry,pin),
               "signature":(identity+bytes(32)).hex()}
            c.check_entry(entry,EXPECTED)
            with patch.object(c,"signature_verify",side_effect=AssertionError("signature invoked")) as verify:
                with self.assertRaisesRegex(ValueError,"identity"):
                    self.verify(c.encode(q),key=key,pin=pin)
                verify.assert_not_called()
            with self.assertRaisesRegex(ValueError,"identity"):
                c.sign(DB,ID,SOURCE,key,pin,EXPECTED,self.private,EXES,GRADER)

    def test_point_validation_canonical_subgroup(self):
        # Positive RFC 8032 section 7.1 public keys, and actual generated keys.
        positives=(
            "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
            "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
            self.public.read_bytes()[len(c.SPKI_PREFIX):].hex(),
            self.other_public.read_bytes()[len(c.SPKI_PREFIX):].hex(),
        )
        def encode_y(y,sign=0):
            return (y|(sign<<255)).to_bytes(32,"little")
        for raw in positives:
            c.validate_public_point(bytes.fromhex(raw))
        # Pure torsion, noncanonical y, negative zero x, noncurve point.
        negatives=[encode_y(y,sign) for y in (0,1,c.P-1,c.P,c.P+1,2**255-1) for sign in (0,1)]
        # Translate each genuine key by the order-two point (0,-1).
        # On the curve the translated point is (-x,-y), of order 2L.
        for raw in positives:
            v=int.from_bytes(bytes.fromhex(raw),"little")
            negatives.append(encode_y((- (v&((1<<255)-1)))%c.P,1-(v>>255)))
        # Find an encoding with nonsquare x² using Euler's criterion,
        # independently of the production square-root computation.
        for y in range(2,100):
            x2=(y*y-1)*pow((c.D*y*y+1)%c.P,c.P-2,c.P)%c.P
            if pow(x2,(c.P-1)//2,c.P)==c.P-1:
                negatives.append(encode_y(y));break
        else:self.fail("nonsquare fixture not found")
        for raw in negatives:
            with self.subTest(point=raw.hex()):
                key=self.base/"bad.der"
                der=c.SPKI_PREFIX+raw
                key.write_bytes(der)
                with self.assertRaises(ValueError):
                    c.public_key(key,c.suite.sha(der))

    def test_sign_timeout_and_failure(self):
        with patch.object(c.subprocess,"run",side_effect=subprocess.TimeoutExpired("openssl",10)):
            with self.assertRaisesRegex(ValueError,"timeout"):
                c.openssl(["version"])

if __name__=="__main__":unittest.main(argv=[sys.argv[0]])
