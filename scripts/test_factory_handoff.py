"""Run with python3 scripts/test_factory_handoff.py TRUSTED_GRADER."""
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
import subprocess
from factory_handoff import handoff

GRADER = sys.argv.pop(1)
GOOD = "4f474942463105080909"
BAD = "4f474942463103040303"

class TestHandoff(unittest.TestCase):
    def test_pass_and_nominal_only_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, artifact, rc, shortages in [
                ("good", GOOD, 0, [0,0,0]), ("bad", BAD, 1, [0,7,9]),
            ]:
                out = pathlib.Path(tmp)/name
                self.assertEqual(handoff(GRADER, artifact, out), rc)
                payload = (out/"handoff.bin").read_bytes()
                self.assertEqual(payload, bytes.fromhex(artifact))
                r = json.loads((out/"receipt.json").read_text())
                self.assertEqual(r["artifact_sha256"], hashlib.sha256(payload).hexdigest())
                self.assertEqual(r["grade"]["passed"], rc == 0)
                self.assertEqual([s["unmet"] for s in r["grade"]["scenarios"]], shortages)
                self.assertEqual([len(s["ticks"]) for s in r["grade"]["scenarios"]], [8,8,8])
                with self.assertRaises(FileExistsError):
                    handoff(GRADER, GOOD, out)
    def test_invalid_and_infrastructure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            with self.assertRaises(ValueError):
                handoff(GRADER, GOOD+"00", root/"bad-length")
            self.assertFalse((root/"bad-length").exists())
            # Malformed magic reaches actual grader and is a valid rejected artifact.
            self.assertEqual(handoff(GRADER, "00"+GOOD[2:], root/"bad-magic"), 1)
            r = json.loads((root/"bad-magic"/"receipt.json").read_text())
            self.assertEqual(r["grade"]["rejection"], "format")
            with patch("factory_handoff.subprocess.run", return_value=subprocess.CompletedProcess([], 2, "", "")):
                with self.assertRaises(RuntimeError):
                    handoff(GRADER, GOOD, root/"infra")
            self.assertFalse((root/"infra"/"receipt.json").exists())
            with patch("factory_handoff.subprocess.run", return_value=subprocess.CompletedProcess([], 0, '{"schema":1,"passed":false}', "")):
                with self.assertRaises(RuntimeError):
                    handoff(GRADER, GOOD, root/"contradiction")
            self.assertFalse((root/"contradiction"/"receipt.json").exists())

if __name__ == "__main__":
    unittest.main()
