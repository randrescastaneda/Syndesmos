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

    def cli(self, *args, cwd=None, success=True):
        proc = subprocess.run(
            [sys.executable, "-I", "-m", "syndesmos", *args],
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
        config.write_text("PRIVATE", encoding="utf8")
        error = self.cli("doctor", "--home", self.home, "--db", db, success=False)
        self.assertNotIn("PRIVATE", error)
        self.assertIn("invalid", error)
