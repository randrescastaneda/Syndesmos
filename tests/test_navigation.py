import tempfile
import unittest
from pathlib import Path

from syndesmos import store
from syndesmos.query import query


class Navigation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "src"
        self.db = self.root.parent / "map"
        self.put("pkg/model.py", "def resolve(): pass")
        self.put("pkg/store.py", "from .model import resolve\ndef refresh(): resolve()")

    def put(self, file, text):
        path = self.root / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf8")
        return path

    def test_relative(self):
        store.run(self.db, self.root)
        self.assertEqual(
            [x["caller"] for x in query(self.db, "callers", name="resolve")["callers"]],
            ["refresh"],
        )

    def test_imports_and_methods(self):
        self.put(
            "test_flow.py",
            """import pkg.model as m
from pkg.model import resolve as run
from pkg import model
import pkg.model
class Suite:
    def helper(self): m.resolve()
    def test_flow(self):
        self.helper()
        run()
        model.resolve()
        pkg.model.resolve()
    def bad(self, run):
        run()
        self = other
        self.helper()
""",
        )
        store.run(self.db, self.root)
        self.assertEqual(len(query(self.db, "callers", name="resolve")["callers"]), 5)
        self.assertEqual(
            len(query(self.db, "callers", name="Suite.helper")["callers"]), 1
        )

    def test_collision_and_rebinding(self):
        self.put("pkg/model/__init__.py", "")
        self.put(
            "unsafe.py",
            "from pkg.model import resolve\nresolve = other\ndef bad(): resolve()",
        )
        self.put(
            "missing.py",
            "import external\ndef bad(obj): external.resolve(); obj.resolve()",
        )
        result = store.run(self.db, self.root)
        self.assertEqual(query(self.db, "callers", name="resolve")["callers"], [])
        self.assertGreaterEqual(result["counts"]["unresolved"], 4)
        (self.root / "pkg/model/__init__.py").unlink()
        self.put("pkg/model.py", "def resolve(): pass\nresolve = other")
        store.run(self.db, self.root)
        self.assertEqual(query(self.db, "callers", name="resolve")["callers"], [])

    def test_context(self):
        from unittest.mock import patch

        self.put(
            "test_a.py", "from pkg.store import refresh\ndef test_case(): refresh()"
        )
        self.put("other.py", "def resolve(): missing()")
        store.run(self.db, self.root)
        matches = query(self.db, "context", name="resolve")["matches"]
        with patch.object(store, "inventory", wraps=store.inventory) as reads:
            result = query(self.db, "context", name="@" + matches[1]["id"], depth=2)
            self.assertEqual(reads.call_count, 1)
        self.assertEqual(result["definition"]["qualified_name"], "pkg.model.resolve")
        self.assertEqual(result["definition"]["end_line"], 1)
        self.assertEqual(result["tests"][0]["file"], "test_a.py")
        self.assertEqual(result["callers"][0]["caller"], "refresh")
        self.assertFalse(result["diagnostics"])
        self.assertTrue(query(self.db, "context")["overview"])

    def test_lexical(self):
        file = self.put(
            "prices.py",
            '''def realIncome(priceIndex="PRIVATE_MARKER"):
    """Household purchasing power.
    password=PRIVATE_MARKER"""
    return 1
''',
        )
        store.run(self.db, self.root)

        def find(words):
            return query(self.db, "search", name=words)["results"]

        self.assertEqual(find("household purchasing power")[0]["name"], "realIncome")
        self.assertEqual(
            find("income index")[0]["why"],
            {"identifier": ["income"], "signature": ["index"]},
        )
        self.assertEqual(find("deflate CPI"), [])
        self.assertNotIn(b"PRIVATE_MARKER", self.db.read_bytes())
        self.assertNotIn(b"purchasing", self.db.read_bytes())
        file.write_bytes(file.read_bytes().replace(b"purchasing", b"spending"))
        self.assertEqual(query(self.db, "search", name="spending")["status"], "stale")
        store.run(self.db, reconcile=True)
        self.assertFalse(find("purchasing"))
        self.assertTrue(find("spending"))
        store.run(self.db, reconcile=True, documentation="off")
        self.assertFalse(find("spending"))
        self.assertTrue(find("income"))

    def test_optional_docs(self):
        self.put("cost.R", "#' Household consumption\ncost <- function(x) x")
        self.put("cost.ado", "/// Household spending\nprogram define budget\nend")
        index = store.run(self.db, self.root)
        matches = query(self.db, "search", name="household")["results"]
        for lang in ("r", "stata"):
            if lang not in index["missing"]:
                self.assertIn(lang, [item["language"] for item in matches])
        self.assertTrue(all(item["doc_line"] == 1 for item in matches))
