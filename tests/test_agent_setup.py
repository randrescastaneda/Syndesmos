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
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        for key in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
            env.pop(key, None)
        proc = subprocess.run(
            [sys.executable, "-I", SCRIPT, *args, "--json"],
            cwd=self.home,
            capture_output=True,
            text=True,
            timeout=90,
            env=env,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr + proc.stdout)
        return json.loads(proc.stdout)

    def test_check_does_not_install(self):
        result = self.setup_cli("check")
        self.assertEqual(result["status"], "ok")
        self.assertIn("git", result["tools"])
        self.assertIn("sqlite", result)
        self.assertFalse((self.home / ".syndesmos").exists())

    def test_readable_check(self):
        result = subprocess.check_output(
            [sys.executable, "-I", SCRIPT, "check"],
            cwd=self.home,
            env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)),
            text=True,
        )
        self.assertIn("Ready to install", result)
        self.assertIn("scripts/setup_agent.py install", result)
        self.assertNotIn("{", result)

    def test_unowned_runtime(self):
        runtime = self.home / ".syndesmos" / "agent"
        runtime.mkdir(parents=True)
        marker = runtime / "other"
        marker.write_bytes(b"user file")
        self.assertIn("unmanaged", self.setup_cli("install", ok=False)["error"])
        self.assertEqual(list(runtime.iterdir()), [marker])

    @unittest.skipUnless(
        os.environ.get("SYNDESMOS_TEST_WHEEL"), "needs built core wheel"
    )
    def test_lifecycle(self):
        wheel = Path(os.environ["SYNDESMOS_TEST_WHEEL"]).resolve()
        project = self.home / "survey"
        project.mkdir()
        (project / "source.py").write_bytes(b"def total(): pass\n")
        config = self.home / ".claude.json"
        config.write_bytes(b'{"theme":"dark"}')
        options = ["--wheel", wheel]
        result = self.setup_cli(
            "install",
            *options,
            "--client",
            "both",
            "--workspace",
            "study",
            "--project",
            project,
        )
        exe = Path(result["executable"])
        self.assertTrue(exe.is_file())
        state = self.home / ".syndesmos"
        db = state / "workspaces/map-study.sqlite"
        snapshot = db.read_bytes()
        skill = self.home / ".agents/skills/syndesmos/SKILL.md"
        content = skill.read_bytes()
        receipt = state / "agent/clients.json"
        records = receipt.read_bytes()
        receipt.unlink()
        self.setup_cli("uninstall", ok=False)
        self.assertTrue(exe.is_file())
        receipt.write_bytes(records)
        skill.unlink()
        self.setup_cli("install")
        self.assertFalse(skill.exists())
        if os.name != "nt":
            exe.chmod(0o600)
            self.assertFalse(self.setup_cli("check")["installed"])
        cfg = state / "agent/venv/pyvenv.cfg"
        cfg.write_text("include-system-site-packages = true", encoding="utf8")
        self.assertFalse(self.setup_cli("check")["installed"])
        cfg.unlink()
        self.assertFalse(self.setup_cli("check")["installed"])
        self.setup_cli("repair", *options)
        self.assertEqual(skill.read_bytes(), content)
        self.setup_cli("upgrade", *options)
        skill.write_bytes(b"changed")
        self.setup_cli("uninstall", ok=False)
        self.assertTrue(exe.exists())
        skill.write_bytes(content)
        self.setup_cli("uninstall")
        self.assertFalse(exe.exists())
        self.assertFalse(skill.exists())
        self.assertEqual(json.loads(config.read_bytes()), {"theme": "dark"})
        self.assertEqual(db.read_bytes(), snapshot)
        self.setup_cli("uninstall")
