"""Run with python3 scripts/test_factory_handoff.py TRUSTED_GRADER."""
import copy
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
import subprocess
from factory_handoff import handoff
from factory_contract import expected_grade, validate_grade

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
                self.assertEqual(r["schema"], 2)
                self.assertEqual(r["artifact_sha256"], hashlib.sha256(payload).hexdigest())
                self.assertFalse((out/"receipt.json.tmp").exists())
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

    def test_full_contract_rejects_malformed_or_wrong_grades(self):
        valid = expected_grade(bytes.fromhex(GOOD))
        cases = [
            ("missing", GOOD, 0, {"schema":1,"passed":True}),
            ("wrong_artifact", BAD, 0, valid),
            ("empty", GOOD, 0, {"schema":1,"passed":True,"build_cost":999,"scenarios":[]}),
            ("false_rejection", GOOD, 1, {"schema":1,"passed":False,"rejection":"bounds"}),
            ("unknown_rejection", "00"+GOOD[2:], 1, {"schema":1,"passed":False,"rejection":"unknown"}),
        ]
        for name, mutate in [
            ("bool_cost", lambda x: x.update(build_cost=True)),
            ("float_cost", lambda x: x.update(build_cost=41.0)),
            ("wrong_schema", lambda x: x.update(schema=2)),
            ("bool_schema", lambda x: x.update(schema=True)),
            ("mixed_rejection", lambda x: x.update(rejection="format")),
            ("unknown_field", lambda x: x.update(extra=0)),
            ("duplicate_scenario", lambda x: x["scenarios"].__setitem__(1, x["scenarios"][0])),
            ("missing_scenario", lambda x: x["scenarios"].pop()),
            ("wrong_id", lambda x: x["scenarios"][1].update(id="unknown")),
            ("missing_tick", lambda x: x["scenarios"][0]["ticks"].pop()),
            ("wrong_total", lambda x: x["scenarios"][0].update(produced=999)),
            ("negative_stock", lambda x: x["scenarios"][0]["ticks"][0].update(raw_stock=-1)),
            ("bool_tick", lambda x: x["scenarios"][0]["ticks"][0].update(unmet=False)),
            ("wrong_flow", lambda x: x["scenarios"][0]["ticks"][0].update(delivered=2)),
        ]:
            malformed = copy.deepcopy(valid)
            mutate(malformed)
            cases.append((name, GOOD, 0, malformed))
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for name, artifact, rc, value in cases:
                with self.subTest(name=name):
                    out = root/name
                    with patch("factory_handoff.subprocess.run", return_value=subprocess.CompletedProcess([], rc, json.dumps(value), "")):
                        with self.assertRaises(RuntimeError):
                            handoff(GRADER, artifact, out)
                    self.assertFalse((out/"receipt.json").exists())
            for name, stdout in [
                ("duplicate_key", '{"schema":1,"schema":1,'+json.dumps(valid)[1:]),
                ("nan", json.dumps(valid).replace('"build_cost": 41', '"build_cost": NaN')),
                ("oversize", " "*65537),
                ("invalid_json", "{"),
            ]:
                with self.subTest(name=name):
                    out = root/name
                    with patch("factory_handoff.subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout, "")):
                        with self.assertRaises(RuntimeError):
                            handoff(GRADER, GOOD, out)
                    self.assertFalse((out/"receipt.json").exists())

    def test_real_bounds_budget_and_atomic_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for name, artifact, reason in [
                ("bounds", "4f474942463100080909", "bounds"),
                ("budget", "4f4749424631080c0a0a", "build_budget"),
            ]:
                out = root/name
                self.assertEqual(handoff(GRADER, artifact, out), 1)
                self.assertEqual(json.loads((out/"receipt.json").read_text())["grade"]["rejection"], reason)
            out = root/"interrupted"
            def partial_write(value, file, **kwargs):
                file.write('{"partial":')
                raise OSError("injected write failure")
            with patch("factory_handoff.json.dump", side_effect=partial_write):
                with self.assertRaises(OSError):
                    handoff(GRADER, GOOD, out)
            self.assertFalse((out/"receipt.json").exists())
            self.assertFalse((out/"receipt.json.tmp").exists())
            out = root/"replace-failure"
            with patch("factory_handoff.os.replace", side_effect=OSError("injected publication failure")):
                with self.assertRaises(OSError):
                    handoff(GRADER, GOOD, out)
            self.assertFalse((out/"receipt.json").exists())
            self.assertFalse((out/"receipt.json.tmp").exists())

    def test_exhaustive_cross_language_differential(self):
        # Exercise the actual compiled grader, including its JSON encoder and
        # exit codes, for every bounded design, even those over build budget.
        counts = {"pass": 0, "fail": 0, "build_budget": 0}
        minimum = 49
        for machines in range(1, 9):
            for raw_cap in range(4, 13):
                for finished_cap in range(2, 11):
                    for target in range(1, finished_cap + 1):
                        artifact = b"OGIBF1" + bytes((machines, raw_cap, finished_cap, target))
                        result = subprocess.run([GRADER, artifact.hex()], capture_output=True,
                                                text=True, timeout=10, check=False)
                        grade = validate_grade(result.stdout, result.returncode, artifact)
                        if "rejection" in grade:
                            counts[grade["rejection"]] += 1
                        elif grade["passed"]:
                            counts["pass"] += 1
                            minimum = min(minimum, grade["build_cost"])
                        else:
                            counts["fail"] += 1
        self.assertEqual(counts, {"pass": 28, "fail": 3575, "build_budget": 285})
        self.assertEqual(minimum, 41)

if __name__ == "__main__":
    unittest.main()
