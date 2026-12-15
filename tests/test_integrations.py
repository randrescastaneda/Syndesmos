import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class Integrations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "test home"
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        for key in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
            self.env.pop(key, None)

    def cli(self, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, "-I", "-m", "syndesmos", *args, "--json"],
            cwd=self.home,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def test_skill(self):
        self.cli("skill", "install", "--client", "both")
        for folder in (".agents", ".claude"):
            file = self.home / folder / "skills/syndesmos/SKILL.md"
            self.assertTrue(file.read_text().startswith("---\nname: syndesmos\n"))
        self.assertFalse(self.cli("skill", "install", "--client", "both")["changed"])
        file.write_bytes(b"edited")
        self.assertIn(
            "modified", self.cli("skill", "status", "--client", "both")["messages"][1]
        )
        for action in ("install", "remove"):
            self.cli("skill", action, "--client", "both", ok=False)
            self.assertEqual(file.read_bytes(), b"edited")
        self.cli("skill", "remove", "--client", "codex")
        self.assertFalse((self.home / ".agents/skills/syndesmos/SKILL.md").exists())
