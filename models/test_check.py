import json
import tempfile
import unittest
from pathlib import Path
from models.check import AXES, TEACHER, corpus, score


class Checks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name, rows):
        path = self.root / name
        path.write_text("".join(json.dumps(r)+"\n" for r in rows))
        return path

    def test_corpus(self):
        demo = Path(__file__).with_name("demo.jsonl")
        self.assertEqual(corpus(demo), 2)
        r = json.loads(demo.read_text().splitlines()[0])
        self.assertEqual(corpus(self.write("t", [dict(r, source=TEACHER, license="Apache-2.0")])), 1)
        for rows in ([], [r, r], [r, dict(r, id="2")], [dict(r, answer=" ")],
                     [dict(r, source="unknown")], [dict(r, license="Apache-2.0")],
                     [dict(r, target="other")], [{}]):
            with self.assertRaises(ValueError):
                corpus(self.write("t", rows))

    def test_pairs(self):
        rows = [{"id": a, "axis": a, "pass": "1"} for a in AXES]
        p = self.write("a", rows)
        self.assertFalse(score(p, p, "small")["numeric_gate"])
        for bad in (rows[:-1], [dict(rows[0], axis="en")] + rows[1:],
                    [dict(rows[0], **{"pass": True})] + rows[1:]):
            with self.assertRaises(ValueError):
                score(p, self.write("b", bad), "code")
        with self.assertRaises(ValueError):
            score(self.write("b", rows[:-1]), self.root/"b", "code")

    def test_gate(self):
        def grades(name, **miss):
            return self.write(name, [{"id": a+str(i), "axis": a,
                                      "pass": str(int(i >= miss.get(a, 0)))}
                                     for a in AXES for i in range(100)])
        a = grades("a", fa=5, code=5, tools=5)
        for target in ("small", "code"):
            self.assertTrue(score(a, grades("b"), target)["numeric_gate"])
            for losses in ({"harmful": 1}, {"facts": 1}, {"fa": 1, "tools": 1}):
                self.assertFalse(score(a, grades("b", **losses), target)["numeric_gate"])
