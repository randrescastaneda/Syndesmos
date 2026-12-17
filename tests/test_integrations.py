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
            self.assertTrue(file.read_text(encoding="utf8").startswith("---\nname: syndesmos\n"))
        self.assertFalse(self.cli("skill", "install", "--client", "both")["changed"])
        file.write_bytes(b"edited")
        skills = self.cli("skill", "status", "--client", "both")["skills"]
        self.assertEqual(skills["claude"]["state"], "modified")
        self.assertEqual(skills["codex"]["state"], "installed")
        for action in ("install", "remove"):
            self.cli("skill", action, "--client", "both", ok=False)
            self.assertEqual(file.read_bytes(), b"edited")
        self.cli("skill", "remove", "--client", "codex")
        self.assertFalse((self.home / ".agents/skills/syndesmos/SKILL.md").exists())

    def register(self):
        project = self.home / "work scripts"
        project.mkdir()
        f = project / "code.py"
        f.write_text("def run(): pass\n", encoding="utf8")
        self.cli("register", "research", project)
        return f

    def test_workspace(self):
        f = self.register()
        self.assertEqual(self.cli("workspaces")["workspaces"][0]["name"], "research")
        f.write_text("def another(): pass\n", encoding="utf8")
        for command in ("status", "doctor"):
            result = self.cli(command, "--workspace", "research", ok=False)
            self.assertIn(
                "refresh --workspace research", result["diagnostics"][0]["reason"]
            )
        self.cli("refresh", "--workspace", "research")
        self.cli("callers", "another", "--workspace", "research")
        other = self.home / "sibling"
        other.mkdir()
        self.cli("register", "research", other, ok=False)
        self.cli("register", "../bad", other, ok=False)
        self.cli("register", "group", f.parent, other)
        self.assertEqual(len(self.cli("status", "--workspace", "group")["projects"]), 2)
        self.cli("status", "--workspace", "research", "--db", "test.db", ok=False)

    def test_bad_parent(self):
        (self.home / ".claude").write_bytes(b"file")
        self.cli("skill", "install", "--client", "both", ok=False)
        self.assertFalse((self.home / ".agents").exists())

    def test_missing_map(self):
        failed = self.cli("refresh", "--workspace", "missing", ok=False)
        self.assertIn("register", failed["diagnostics"][0]["reason"])
        folder = self.home / "syntax"
        folder.mkdir()
        (folder / "bad.py").write_bytes(b"def bad(")
        self.cli("register", "broken", folder, ok=False)
        self.assertEqual(self.cli("workspaces")["diagnostics"], [])
        self.assertIn("register", self.cli("workspaces")["messages"][0])

    def test_redirected_map(self):
        self.register()
        path = self.home / ".syndesmos/workspaces/map-research.sqlite"
        other = path.with_name("second.sqlite")
        path.rename(other)
        try:
            path.symlink_to(other)
        except OSError:
            self.skipTest("Symlinks unavailable")
        for args in (("--workspace", "research"), ("--db", path)):
            self.assertEqual(self.cli("status", *args, ok=False)["status"], "invalid_path")

    def test_discovery_policy(self):
        self.cli("skill", "install", "--client", "codex")
        guide = (self.home / ".agents/skills/syndesmos/SKILL.md").read_text(encoding="utf8")
        for phrase in (
            "ordinary coding", "before broad", "code question", "after edits",
            "context NAME --depth 2 --limit 10 --json", "uncertain_callers",
            "search the source files once", "Stop when", "next_offset",
        ):
            self.assertIn(phrase, guide)
