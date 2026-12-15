import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class FirstUse(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.root = self.home / "sample project"
        self.root.mkdir()
        self.source = self.root / "sample.py"
        self.source.write_bytes(b"def total(): pass\ndef report(): total()\n")

    def cli(self, *args, cwd=None, success=True, isolated=True):
        proc = subprocess.run(
            [sys.executable, *(["-I"] if isolated else []), "-m", "syndesmos", *args],
            cwd=cwd or self.root,
            env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.stderr, "")
        self.assertEqual(proc.returncode, 0 if success else 1, proc.stdout)
        return proc.stdout

    def test_demo_help_and_doctor_do_not_create_state(self):
        self.assertIn("syndesmos demo", self.cli("--help"))
        self.assertIn("syndesmos", self.cli("--version"))
        self.assertIn("report", self.cli("demo"))
        self.assertEqual(len(json.loads(self.cli("demo", "--json"))["callers"]), 2)
        health = json.loads(self.cli("doctor", "--json"))
        self.assertEqual(health["status"], "ok")
        self.assertIn("sqlite", health["runtime"])
        self.assertEqual(set(health["optional"]), {"r", "stata", "lineage"})
        self.assertFalse((self.home / ".syndesmos").exists())
        self.assertIn("callers --help", self.cli("callers", success=False))

    def test_shortcuts_bind_to_the_selected_directory(self):
        self.cli("index", self.root, cwd=self.home)
        self.assertEqual(list(self.root.iterdir()), [self.source])
        self.assertIn("sample.py:2", self.cli("callers", "total"))
        self.assertEqual(len(list((self.home / ".syndesmos").glob("*.sqlite"))), 1)
        peer = self.home / "peer"
        peer.mkdir()
        self.assertIn("missing", self.cli("status", cwd=peer, success=False))
        self.cli("index", ".", cwd=peer)
        self.assertEqual(
            json.loads(self.cli("status", "--json", cwd=peer))["counts"]["files"], 0
        )
        self.assertEqual(json.loads(self.cli("status", "--json"))["counts"]["files"], 1)
        self.source.write_bytes(b"def total(): pass")
        self.assertIn("stale", self.cli("doctor", success=False))
        self.cli("index", ".")
        self.assertIn("No resolved callers", self.cli("callers", "total"))

    def test_doctor_inspects_only_requested_settings(self):
        db = self.home / "state.sqlite"
        self.cli("doctor", "--db", db, success=False)
        self.assertFalse(db.exists())
        self.cli("index", ".", "--db", db)
        self.cli("install", "--home", self.home, "--client", "codex", "--db", db)
        config = self.home / ".codex/hooks.json"
        before = config.read_bytes()
        info = json.loads(self.cli("doctor", "--home", self.home, "--db", db, "--json"))
        self.assertEqual(info["hooks"], {"codex": "configured", "claude": "absent"})
        self.assertNotIn("hooks", json.loads(self.cli("doctor", "--db", db, "--json")))
        self.assertEqual(config.read_bytes(), before)
        other = self.home / "different.sqlite"
        output = self.cli(
            "uninstall", "--home", self.home, "--client", "codex", "--db", other
        )
        self.assertIn("Other Syndesmos hooks remain", output)
        self.assertEqual(config.read_bytes(), before)
        config.write_text("PRIVATE", encoding="utf8")
        error = self.cli("doctor", "--home", self.home, "--db", db, success=False)
        self.assertNotIn("PRIVATE", error)
        self.assertIn("invalid", error)

    def test_default_database_cannot_be_swapped(self):
        import shutil

        from syndesmos.store import member_id

        self.cli("index", ".")
        peer = self.home / "peer"
        peer.mkdir()
        cache = self.home / ".syndesmos"
        a = cache / (member_id(self.root) + ".sqlite")
        b = cache / (member_id(peer) + ".sqlite")
        shutil.copyfile(a, b)
        for args in [
            ("callers", "total"),
            ("doctor",),
            (
                "note",
                "total",
                "--claim",
                "incorrect",
                "--author",
                "test",
                "--evidence",
                "sample.py",
            ),
            ("install", "--client", "codex", "--home", self.home),
        ]:
            data = json.loads(self.cli(*args, "--json", cwd=peer, success=False))
            self.assertEqual(data["status"], "root_mismatch")
            self.assertNotIn("sample.py", str(data))
        self.assertFalse((self.home / ".codex").exists())
        self.assertIn("report", self.cli("callers", "total", "--db", a, cwd=peer))

    def test_default_database_cannot_be_redirected(self):
        cache = self.home / ".syndesmos"
        target = self.home / "public"
        target.mkdir()
        try:
            cache.symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("symlink creation unavailable")
        self.assertIn("invalid_path", self.cli("index", ".", success=False))
        self.assertEqual(list(target.iterdir()), [])

    def test_paged_output_and_getting_started(self):
        self.assertIn("syndesmos demo", self.cli())
        peer = self.home / "peer"
        peer.mkdir()
        self.cli("index", ".", "--project", peer)
        project = next(
            p
            for p in json.loads(self.cli("status", "--json"))["projects"]
            if p["label"] == self.root.name
        )
        self.assertIn(project["id"], self.cli("status"))
        self.assertIn(project["id"], self.cli("callers", "total", "--limit", "1"))
        self.assertIn("offset", self.cli("callers", "total", "--offset", "1"))
        self.assertIn("unknown", self.cli("callers", "none", success=False))

    def test_install_errors_have_specific_guidance(self):
        args = ("--client", "codex", "--home", self.home)
        self.assertIn("syndesmos index", self.cli("install", *args, success=False))
        self.cli("index", ".")
        settings = self.home / ".codex/hooks.json"
        settings.parent.mkdir()
        settings.write_bytes(b"PRIVATE")
        for action in ("install", "uninstall"):
            error = self.cli(action, *args, success=False)
            self.assertIn("invalid_settings", error)
            self.assertNotIn("PRIVATE", error)
            self.assertEqual(settings.read_bytes(), b"PRIVATE")

    def test_unicode_paths_with_limited_console_encoding(self):
        from unittest.mock import patch

        self.source.rename(self.root / "数据.py")
        with patch.dict(os.environ, PYTHONIOENCODING="ascii"):
            self.cli("index", ".", isolated=False)
            self.assertIn("report", self.cli("callers", "total", isolated=False))

    def test_hook_install_checks_isolated_interpreter(self):
        from unittest.mock import patch

        from syndesmos import hooks, store
        from syndesmos.sources import Failure

        db = self.home / "test.db"
        store.run(db, self.root)
        with patch("syndesmos.hooks.sys.executable", str(self.home / "missing")):
            with self.assertRaisesRegex(Failure, "virtual environment"):
                hooks.configure(db, "claude", self.home, True)
            self.assertFalse((self.home / ".claude").exists())
