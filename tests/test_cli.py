import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

FIXTURE = Path(__file__).resolve().parents[1] / "examples/python/survey.py"


class CallerMap(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "sample project"
        self.root.mkdir()
        self.source = self.root / "survey.py"
        shutil.copyfile(FIXTURE, self.source)
        self.db = self.base / "state/map.sqlite"

    def cli(self, *args, status="ok", db=None, console=False):
        command = ["syndesmos"] if console else [sys.executable, "-m", "syndesmos"]
        result = subprocess.run(
            [*command, *args, "--db", db or self.db, "--json"],
            cwd=self.base,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.stderr, "")
        data = json.loads(result.stdout)
        self.assertEqual(data["status"], status, data)
        self.assertEqual(result.returncode == 0, status == "ok", data)
        self.assertEqual(data["schema_version"], 1)
        self.assertIn("digest", data)
        self.assertIsInstance(data["diagnostics"], list)
        return data

    def test_fixture_and_repeat(self):
        from syndesmos import store

        first = self.cli("index", self.root, console=True)
        self.assertEqual(first, self.cli("index", self.root))
        self.assertEqual(first, self.cli("status"))
        with patch.object(store.adapters.python_analyzer, "analyze", side_effect=AssertionError):
            self.assertEqual(len(store.run(self.db, name="total")["callers"]), 2)
            self.assertEqual(store.run(self.db, reconcile=True)["snapshot"], first["snapshot"])
        self.assertEqual(first["counts"], dict(files=1, definitions=4, calls=3, unresolved=0))
        self.assertEqual(
            self.cli("callers", "total")["callers"],
            [
                dict(caller=name, target="total", file="survey.py", line=line, origin="static")
                for name, line in [("report", 13), ("baseline", 20)]
            ],
        )
        self.assertEqual(self.cli("callers", "deflate")["callers"][0]["line"], 16)
        self.assertEqual(self.cli("callers", "report")["callers"], [])
        self.cli("callers", "unknown", status="unknown")

    def test_refresh_matches_clean(self):
        self.cli("index", self.root)
        extra = self.root / "extra.py"
        moved = self.root / "moved.py"
        for step, (path, content, expected) in enumerate(
            [
                (self.source, "def total(): pass\ndef a(): total()", ["a"]),
                (self.source, "def total(): pass\ndef a(): total()\ndef b(): total()", ["a", "b"]),
                (self.source, "def total(): pass\ndef c(): total()", ["c"]),
                (extra, "def d(): total()", ["c"]),
                (moved, None, ["c"]),
                (moved, "", ["c"]),
                (self.source, "def total(): pass", []),
            ]
        ):
            if content is None:
                extra.rename(moved)
            elif content:
                path.write_text(content, encoding="utf-8")
            else:
                path.unlink()
            self.cli("status", status="stale")
            self.assertNotIn("callers", self.cli("callers", "total", status="stale"))
            clean = self.base / f"clean-{step}.sqlite"
            self.assertEqual(self.cli("index", self.root), self.cli("index", self.root, db=clean))
            result = self.cli("callers", "total")
            self.assertEqual(result, self.cli("callers", "total", db=clean))
            self.assertEqual([r["caller"] for r in result["callers"]], expected)
        self.source.unlink()
        self.assertEqual(self.cli("index", self.root)["counts"]["calls"], 0)
        self.cli("callers", "total", status="unknown")

    def test_failure_preserves_snapshot(self):
        good = self.cli("index", self.root)
        self.source.write_text("\ndef PRIVATE_MARKER(:", encoding="utf-8")
        error = self.cli("index", self.root, status="parse_error")
        self.assertNotIn("PRIVATE_MARKER", str(error))
        self.assertEqual(error["diagnostics"][0]["file"], "survey.py")
        self.assertEqual(error["diagnostics"][0]["line"], 2)
        self.assertEqual(self.cli("status", status="stale")["digest"], good["digest"])
        shutil.copyfile(FIXTURE, self.source)
        self.assertEqual(self.cli("status"), good)
        self.assertEqual(self.cli("index", self.root), good)

    def test_never_execute_or_store_source(self):
        self.source.write_text('raise RuntimeError("PRIVATE_MARKER")', encoding="utf-8")
        for name in [
            "venv/x.py",
            ".cache/x.py",
            "secrets.py",
            "credentials/token.py",
            "passwords.py",
            "custom/pyvenv.cfg",
            "custom/x.py",
            "data.csv",
            ".env",
        ]:
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("invalid !", encoding="utf-8")
        outside = self.base / "outside.py"
        outside.write_text("invalid !", encoding="utf-8")
        (self.root / "link.py").symlink_to(outside)
        (self.root / "escape").symlink_to(self.base, target_is_directory=True)
        result = self.cli("index", self.root)
        self.assertEqual(result["counts"]["files"], 1)
        self.assertNotIn("PRIVATE_MARKER", str(result))
        self.assertNotIn(b"PRIVATE_MARKER", self.db.read_bytes())

    def test_unresolved_and_ambiguity(self):
        self.source.write_text(
            """def f(): pass
def g(f): f()
def h():
    obj.f()
    factory()()
    def inner(): f()
    f(); f()
""",
            encoding="utf-8",
        )
        result = self.cli("index", self.root)
        self.assertGreaterEqual(result["counts"]["unresolved"], 4)
        self.assertTrue(result["diagnostics"])
        self.assertEqual([c["line"] for c in self.cli("callers", "f")["callers"]], [7, 7])
        (self.root / "other.py").write_text("def f(): pass", encoding="utf-8")
        self.cli("index", self.root)
        matches = self.cli("callers", "f", status="ambiguous")["matches"]
        self.assertEqual([m["file"] for m in matches], ["other.py", "survey.py"])

    def test_isolation(self):
        self.cli("status", status="missing")
        self.assertFalse(self.db.exists())
        self.cli("index", self.root, db=self.root / "bad.db", status="invalid_path")
        self.assertFalse((self.root / "bad.db").exists())
        self.cli("index", self.root)
        other = self.base / "other"
        other.mkdir()
        self.cli("index", other, status="root_mismatch")
        self.cli("status")

    def test_unchanged_refresh_detects_concurrent_edit(self):
        from syndesmos import store

        self.cli("index", self.root)
        original = store.fingerprint

        def race(root, consume=None):
            digest = original(root, consume)
            if consume:
                self.source.write_bytes(b"def changed(): pass")
            return digest

        with patch.object(store, "fingerprint", race):
            with self.assertRaises(store.Failure) as caught:
                store.run(self.db, reconcile=True, direction="refresh")
            self.assertEqual(caught.exception.status, "stale")

    def test_interruption_and_racing_edit_roll_back(self):
        from syndesmos import store

        good = self.cli("index", self.root)
        original = store.fingerprint
        for interrupt in [True, False]:
            self.source.write_text("def replacement(): pass", encoding="utf-8")

            def race(root, consume=None):
                if consume is None:  # New rows written, transaction still open.
                    if interrupt:
                        raise KeyboardInterrupt
                    self.source.write_text("def edited(): pass", encoding="utf-8")
                return original(root, consume)

            with patch.object(store, "fingerprint", race):
                with self.assertRaises(KeyboardInterrupt if interrupt else store.Failure) as caught:
                    store.run(self.db, root=self.root)
                if not interrupt:
                    self.assertEqual(caught.exception.status, "stale")
            self.assertEqual(self.cli("status", status="stale")["digest"], good["digest"])
            shutil.copyfile(FIXTURE, self.source)
            self.assertEqual(self.cli("status"), good)
            self.assertEqual(len(self.cli("callers", "total")["callers"]), 2)

    def test_incompatible_and_incomplete(self):
        self.source.write_text("invalid !", encoding="utf-8")
        self.cli("index", self.root, status="parse_error")
        self.cli("status", status="missing")
        shutil.copyfile(FIXTURE, self.source)
        self.cli("index", self.root)
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        db.execute("PRAGMA user_version = 999")
        self.cli("index", self.root, status="incompatible")
        self.cli("status", status="incompatible")
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 999)

    def test_nested_paths_and_forward_references(self):
        folder = self.root / "first part"
        folder.mkdir()
        self.source.rename(folder / "example.py")
        self.source.write_text(
            """async def run():
    return await later()
async def later(): pass
def other(): total()
""",
            encoding="utf-8",
        )
        self.cli("index", self.root)
        sites = self.cli("callers", "total")["callers"]
        self.assertEqual([r["file"] for r in sites], ["first part/example.py"] * 2)
        self.assertEqual(self.cli("callers", "later")["callers"][0]["caller"], "run")

    def test_annotation_and_rebinding(self):
        self.source.write_text(
            """def f(): pass
def g():
    x: annotation()
def annotation(): pass
def shadowed(): f()
from elsewhere import f
""",
            encoding="utf-8",
        )
        result = self.cli("index", self.root)
        self.assertEqual(self.cli("callers", "f")["callers"], [])
        self.assertTrue(result["diagnostics"])
        self.assertEqual(self.cli("callers", "annotation")["callers"], [])

    def test_compile_errors_preserve_snapshot(self):
        good = self.cli("index", self.root)
        for invalid in ["return 1", "def broken(): break", "f(x=1, x=2)"]:
            with self.subTest(invalid=invalid):
                self.source.write_text("def changed(): pass\n" + invalid, encoding="utf-8")
                error = self.cli("index", self.root, status="parse_error")
                self.assertEqual(error["diagnostics"][0]["line"], 2)
                self.assertEqual(self.cli("status", status="stale")["digest"], good["digest"])
        shutil.copyfile(FIXTURE, self.source)
        self.assertEqual(self.cli("status"), good)

    def test_module_binding_scopes(self):
        self.source.write_text(
            """def kept(): pass
def conditional(): pass
def loop(): pass
def caller():
    kept()
    conditional()
    loop()
    captured()
def captured(): pass
kept: object
items = [kept for kept in values]
if enabled:
    conditional = replacement
for loop in values:
    pass
match data:
    case [captured]: pass
""",
            encoding="utf-8",
        )
        result = self.cli("index", self.root)
        self.assertEqual([d["line"] for d in result["diagnostics"]], [6, 7, 8])
        self.assertEqual(self.cli("callers", "kept")["callers"][0]["line"], 5)
        for target in ("conditional", "loop", "captured"):
            self.assertEqual(self.cli("callers", target)["callers"], [])

    def test_recover_after_writer_process_dies(self):
        import os
        from syndesmos.store import member_id

        self.db = self.base / ".syndesmos" / (member_id(self.root.resolve()) + ".sqlite")
        env = dict(os.environ, HOME=str(self.base), USERPROFILE=str(self.base))
        good = self.cli("index", self.root)
        self.source.write_text("def changed(): pass", encoding="utf-8")
        # Force uncommitted pages to disk, then exit without running cleanup.
        writer = subprocess.run(
            [
                sys.executable,
                "-c",
                """
import os
from pathlib import Path
import sqlite3
import sys
from syndesmos.store import refresh

db = sqlite3.connect(sys.argv[1])
db.execute("PRAGMA cache_size=2")
db.execute("BEGIN IMMEDIATE")
refresh(db, [Path(sys.argv[2]).resolve()])
os._exit(7)
""",
                self.db,
                self.root,
            ],
            cwd=self.base,
            timeout=10,
        )
        self.assertEqual(writer.returncode, 7)
        self.assertTrue(Path(str(self.db) + "-journal").exists())
        status = subprocess.run(
            [sys.executable, "-I", "-m", "syndesmos", "status", "--json"],
            cwd=self.root, env=env, capture_output=True, timeout=10,
        )
        self.assertEqual(json.loads(status.stdout)["status"], "stale", status.stdout)
        self.assertEqual(self.cli("status", status="stale")["digest"], good["digest"])
        shutil.copyfile(FIXTURE, self.source)
        self.assertEqual(self.cli("status"), good)
        self.assertEqual(len(self.cli("callers", "total")["callers"]), 2)

    def test_foreign_or_corrupt_snapshot(self):
        foreign = self.base / "foreign.db"
        db = sqlite3.connect(foreign)
        db.executescript("""
            CREATE TABLE snapshot(file TEXT);
            INSERT INTO snapshot VALUES ('existing');
            PRAGMA user_version=1;
        """)
        db.close()
        self.cli("index", self.root)
        db = sqlite3.connect(self.db)
        with db:
            db.execute("UPDATE snapshot SET root=NULL")
        db.close()
        for path in [foreign, self.db]:
            with self.subTest(path=path):
                before = path.read_bytes()
                self.cli("status", db=path, status="incompatible")
                self.cli("index", self.root, db=path, status="incompatible")
                self.assertEqual(path.read_bytes(), before)

    def test_hard_linked_database(self):
        self.db.parent.mkdir()
        self.db.touch()
        (self.root / "inside.db").hardlink_to(self.db)
        self.cli("index", self.root, status="invalid_path")
        self.assertEqual(self.db.stat().st_size, 0)

    def test_isolated_launch_inside_project(self):
        (self.root / "ast.py").write_text(
            'raise RuntimeError("imported project")', encoding="utf-8"
        )
        for command in [["syndesmos"], [sys.executable, "-I", "-m", "syndesmos"]]:
            with self.subTest(command=command):
                result = subprocess.run(
                    [*command, "index", ".", "--db", self.db, "--json"],
                    cwd=self.root,
                    text=True,
                    capture_output=True,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["counts"]["files"], 2)

    def test_invalid_encoding_location(self):
        self.source.write_bytes(b"# coding: invalid-charset\n")
        error = self.cli("index", self.root, status="parse_error")
        location = error["diagnostics"][0]
        self.assertEqual(location["file"], "survey.py")
        self.assertTrue(location["line"] is None or location["line"] > 0)
