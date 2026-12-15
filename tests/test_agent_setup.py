import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/setup_agent.py"


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "analyst home"
        self.home.mkdir()

    def setup_cli(self, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, "-I", SCRIPT, *args, "--json"],
            cwd=self.home,
            capture_output=True,
            text=True,
            timeout=90,
            env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)),
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr + proc.stdout)
        return json.loads(proc.stdout)

    def test_check_does_not_install(self):
        result = self.setup_cli("check")
        self.assertEqual(result["status"], "ok")
        self.assertIn("git", result["tools"])
        self.assertIn("sqlite", result)
        self.assertFalse((self.home / ".syndesmos").exists())

    def test_unowned_runtime(self):
        runtime = self.home / ".syndesmos" / "agent"
        runtime.mkdir(parents=True)
        marker = runtime / "other"
        marker.write_bytes(b"user file")
        self.assertIn("unmanaged", self.setup_cli("install", ok=False)["error"])
        self.assertEqual(list(runtime.iterdir()), [marker])
