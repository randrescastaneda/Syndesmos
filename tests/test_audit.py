"""Offline checks for the optional public project comparison."""

import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import audit
from syndesmos import store


class Audit(unittest.TestCase):
    def test_inventory(self):
        sites = list(audit.reference())
        self.assertEqual(len(sites), 93)
        self.assertEqual(len(set(sites)), 93)
        self.assertEqual(
            Counter(site.group for site in sites),
            {"pip": 53, "reverse": 3, "stata": 10, "python": 27},
        )
        all_found = [{**site._asdict(), "status": "resolved"} for site in sites]
        audit.require_progress(all_found)
        all_found[0]["status"] = "uncertain"
        with self.assertRaisesRegex(ValueError, "Regression"):
            audit.require_progress(all_found)
        with self.assertRaisesRegex(ValueError, "missing"):
            audit.require_progress(all_found[1:])

    def test_evidence_and_duplicates(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "example"
            root.mkdir()
            path = root / "file.py"
            db = root.parent / "map"
            path.write_bytes(
                b"def f(): pass\ndef use(): f(); f()\ndef unsure(f): f()\n"
            )
            store.run(db, root)
            expected = [
                audit.Site(
                    "example", "example", "file.py", n, "example", "f", "file.py", 1
                )
                for n in (2, 3, 4)
            ]
            results = audit.classify(db, expected)
            self.assertEqual(
                Counter(item["status"] for item in results),
                {"resolved": 1, "extra": 1, "uncertain": 1, "missing": 1},
            )
            self.assertEqual(
                audit.classify(db, [expected[0]._replace(target_line=7)])[0]["status"],
                "wrong-target",
            )
            audit.check_queries(db, ["f"])
            audit.check_candidates(db, "f", results)
            with self.assertRaisesRegex(ValueError, "candidate"):
                audit.check_candidates(db, "f", [])
            audit.check_graph(db, "f")
            with self.assertRaises(ValueError):
                audit.require_progress(results)

    def test_change_and_rebuild(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "example"
            root.mkdir()
            db = root.parent / "map"
            (root / "file.py").write_bytes(b"def f(): pass\n")
            store.run(db, root)
            result = audit.edit(root, db, "file.py", "f", "def audit_probe(): f()")
            self.assertEqual(result["parses"], 1)
            self.assertEqual(result["modified"], "file.py")
            with self.assertRaisesRegex(ValueError, "caller"):
                audit.edit(root, db, "file.py", "f", "def unrelated(): pass")
