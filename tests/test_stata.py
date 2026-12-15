from importlib.util import find_spec
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from syndesmos import store
from syndesmos.sources import Failure

REGISTRY = find_spec("stata_registry")
TRACER = find_spec("do2screen")
FIXTURE = Path(__file__).resolve().parents[1] / "examples/stata"


class StataTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.root, self.db = base / "stata", base / "db"
        shutil.copytree(FIXTURE, self.root)

    def test_missing_registry(self):
        with patch("syndesmos.stata_analyzer.registry_version", return_value=None):
            store.run(self.db, self.root)
            self.assertEqual(store.run(self.db, name="price_check")["status"], "unavailable")

    @unittest.skipUnless(REGISTRY, "needs registry")
    def test_programs(self):
        result = store.run(self.db, self.root)
        calls = store.run(self.db, name="price_check")["callers"]
        self.assertEqual([(c["caller"], c["line"]) for c in calls], [("price_report", 2)])
        self.assertEqual(store.run(self.db, name="price_report")["callers"][0]["caller"], "driver.do")
        self.assertIn(("dynamic.do", 2), [(d["file"], d["line"]) for d in result["diagnostics"]])
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        self.assertEqual(db.execute(
            "SELECT spelling FROM sites WHERE kind='EXECUTES_FILE' AND target IS NOT NULL ORDER BY line"
        ).fetchall(), [("clean.do",), ("deflate.do",)])
        (self.root / "clean.do").unlink()
        self.assertEqual(store.run(self.db)["status"], "stale")
