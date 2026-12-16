"""Tiny offline checks for the opt-in comparison. Never open the public trees."""

import tracemalloc
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import audit, discovery
from syndesmos import store


class Discovery(unittest.TestCase):
    def test_separate_questions(self):
        cases = discovery.cases()
        dev = [row for row in cases if row["split"] == "development"]
        reserved = [row for row in cases if row["split"] == "heldout"]
        self.assertEqual((len(dev), len(reserved)), (4, 24))
        self.assertEqual(sum(not row["primary"] for row in reserved), 4)
        self.assertTrue(
            {row["question"] for row in dev}.isdisjoint(
                row["question"] for row in reserved
            )
        )

    def test_changed_version_invalidates_comparison(self):
        discovery.validate_pins(audit.PINS)
        with self.assertRaises(ValueError):
            discovery.validate_pins(dict(audit.PINS, cacheit="0" * 40))

    def test_expansion_has_no_access_to_answers(self):
        text = "household families weights party class"
        self.assertEqual(
            discovery.expand(text, set()),
            text + " households family weight parties classs",
        )
        self.assertEqual(discovery.expand("prices", {"prices"}), "prices")
        self.assertEqual(discovery.expand("pkg.prices", {"pkg.prices"}), "pkg.prices")
        long = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda"
        self.assertEqual(
            len(discovery.expand(long, set()).split()), len(long.split()) + 8
        )

    def test_grades_and_abstention(self):
        score = discovery.score
        result = score(["other", "b", "wrong"], "a", "b")
        self.assertEqual(result["grades"], [0, 1, 0])
        self.assertEqual(result["rank"], 2)
        self.assertEqual(result["recall"], 0.5)
        self.assertEqual(score(["a", "b"], "a", "b")["recall"], 1)
        self.assertEqual(score(["a"], "a", "")["grades"], [2])
        self.assertIsNone(score(["x", "y", "z", "a"], "a", "")["rank"])
        self.assertTrue(score([], "", "")["abstained"])
        self.assertFalse(score(["other"], "", "")["abstained"])
        self.assertIsNone(score([], "", "")["recall"])
        self.assertEqual(score([], "a", "")["recall"], 0)

    def test_tied_candidates_and_absent_word(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve() / "code"
            root.mkdir()
            db = root.parent / "map"
            for name in ("z", "a", "y", "b"):
                (root / (name + ".py")).write_bytes(
                    b'def price(): """Adjusted income."""'
                )
            store.run(db, root)
            expected = ["a.py:1:price", "b.py:1:price", "y.py:1:price"]
            for method in ("lexical", "expanded"):
                found = discovery.retrieve(db, "price", method)
                self.assertEqual(found["results"], expected)
                self.assertEqual(found["query"], "price")
                self.assertTrue(found["tie"])
                self.assertFalse(
                    discovery.retrieve(db, "nonexistent", method)["results"]
                )
                self.assertEqual(
                    discovery.retrieve(db, "income", method)["results"], expected
                )
            store.run(db, reconcile=True, documentation="off")
            self.assertFalse(discovery.retrieve(db, "income", "lexical")["results"])

    def test_summary_separates_absent_and_unanswered(self):
        rows = []
        for primary, alternative, items in [
            ("a", "b", ["x", "b"]),
            ("c", "", ["c"]),
            ("d", "", []),
            ("", "", ["x"]),
            ("", "", []),
        ]:
            rows.append(
                {
                    "category": "domain",
                    "lexical": discovery.score(items, primary, alternative),
                }
            )
        result = discovery.metrics(rows, "lexical")
        self.assertEqual(result["answerable"], 3)
        self.assertEqual(result["first"], 1)
        self.assertEqual(result["hits"], 2)
        self.assertEqual(result["primary_hits"], 1)
        self.assertEqual(result["recall"], 0.5)
        self.assertEqual(result["mrr"], 0.5)
        self.assertEqual(result["false_answers"], 1)
        self.assertEqual(result["absent"], 2)

    def test_reject_missing_label(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve() / "code"
            root.mkdir()
            db = root.parent / "map"
            (root / "source.py").write_bytes(b"def target(): pass")
            store.run(db, root)
            with self.assertRaises(ValueError):
                discovery.label_info(db, "source.py:2:target", "target")
            info = discovery.label_info(db, "source.py:1:target", "target")
            self.assertTrue(info["overlap"])
            self.assertEqual(info["documentation"], "missing")

    def test_edit_probe_and_timing(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve() / "code"
            root.mkdir()
            db = root.parent / "map"
            file = root / "source.py"
            file.write_bytes(b"def target(): pass")
            store.run(db, root)
            self.assertGreater(discovery.edit_probe(db, file), 0)
            tracing = tracemalloc.is_tracing()
            result = discovery.cost(db, ["target", "tally"])
            for method in discovery.METHODS:
                self.assertEqual(result[method]["n"], 6)
                self.assertGreaterEqual(
                    result[method]["p95_ms"], result[method]["median_ms"]
                )
                if not tracing:
                    self.assertGreater(result[method]["peak_python_bytes"], 0)
            if not tracing:
                tracemalloc.start()
                self.addCleanup(tracemalloc.stop)
            measured = discovery.cost(db, ["target"])
            self.assertTrue(tracemalloc.is_tracing())
            for method in discovery.METHODS:
                self.assertIsNone(measured[method]["peak_python_bytes"])

    def test_report_gains_and_regressions_separately(self):
        rows = [
            {
                "category": "exact",
                "lexical": discovery.score(["a"], "a", ""),
                "expanded": discovery.score(["other", "a"], "a", ""),
            },
            {
                "category": "domain",
                "lexical": discovery.score([], "b", ""),
                "expanded": discovery.score(["b"], "b", ""),
            },
            {
                "category": "domain",
                "lexical": discovery.score(["c"], "c", ""),
                "expanded": discovery.score([], "c", ""),
            },
        ]
        comparison = discovery.comparison(rows)
        self.assertEqual(comparison["gained"], 1)
        self.assertEqual(comparison["lost"], 1)
        self.assertEqual(comparison["exact_losses"], 1)
