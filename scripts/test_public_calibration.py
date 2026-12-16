import copy
import pathlib
import unittest
import public_calibration as c

MANIFEST=pathlib.Path(__file__).resolve().parents[1]/"tasks/public/calibration-v1.json"
class Tests(unittest.TestCase):
    def test_manifest(self):
        m=c.load(MANIFEST.read_bytes())
        self.assertEqual(len(m["cases"]),24)
        self.assertEqual(len({x["family"] for x in m["cases"]}),7)
    def test_mutations(self):
        m=c.load(MANIFEST.read_bytes())
        def reject(fn):
            q=copy.deepcopy(m);fn(q)
            with self.assertRaises(ValueError):c.load(c.encode(q))
        reject(lambda q:q.update(official=True))
        reject(lambda q:q.update(schema=True))
        reject(lambda q:q.update(hidden=True))
        reject(lambda q:q["cases"].pop())
        reject(lambda q:q["cases"][1].update(id=q["cases"][0]["id"]))
        reject(lambda q:q["cases"][1].update(task=q["cases"][0]["task"]))
        reject(lambda q:q["cases"][0]["task"].update(budget=True))
        reject(lambda q:q["cases"][0]["task"].update(seed="01"))
        reject(lambda q:q["cases"][0]["task"].update(seed="18446744073709551616"))
        reject(lambda q:q["cases"][0]["task"].update(extra=1))
        reject(lambda q:q["cases"][12]["task"].update(condition=1))
        reject(lambda q:q["cases"][16]["task"].update(channel=1))
        reject(lambda q:q["cases"][20]["task"].update(disclosed=1))
        with self.assertRaises(ValueError):c.load(b" "*32769)
        with self.assertRaises(ValueError):c.load(MANIFEST.read_bytes().replace(b'"schema": 1',b'"schema": 1, "schema": 1',1))
if __name__=="__main__":unittest.main()
