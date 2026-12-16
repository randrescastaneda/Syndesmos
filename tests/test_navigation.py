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
