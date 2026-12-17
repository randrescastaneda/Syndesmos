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

    def setup_cli(self, *args, ok=True, script=SCRIPT, **settings):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        for key in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
            env.pop(key, None)
        env.update(settings)
        proc = subprocess.run(
            [sys.executable, "-I", script, *args, "--json"],
            cwd=self.home,
            capture_output=True,
            check=False,
            text=True,
            timeout=90,
            env=env,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr + proc.stdout)
        return json.loads(proc.stdout)

    def managed(self, exe, *args):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        for key in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
            env.pop(key, None)
        return json.loads(
            subprocess.check_output(
                [exe, *args, "--json"], cwd=self.home, env=env, timeout=30
            )
        )

    def test_mismatched_wheel_rejected_before_install(self):
        from importlib.metadata import version
        from zipfile import ZipFile

        for label in ("0.1.0", version("syndesmos")):
            path = self.home / f"syndesmos-{label}-py3-none-any.whl"
            with ZipFile(path, "w") as wheel:
                wheel.writestr(
                    "syndesmos-0.1.0.dist-info/METADATA",
                    "Name: syndesmos\nVersion: 0.1.0\n",
                )
            self.assertIn(
                "version", self.setup_cli("upgrade", "--wheel", path, ok=False)["error"]
            )
            self.assertFalse((self.home / ".syndesmos").exists())

    def check_shortcut(self):
        if os.name == "nt":
            shell = ["pwsh", "-NoProfile", "-NonInteractive", "-Command"]
            shortcut = r'function syndesmos { & "$HOME\.syndesmos\agent\venv\Scripts\syndesmos.exe" @args }'
            guard = 'if ($HOME -ne $env:USERPROFILE) { throw "Unexpected home" }'
        else:
            shell = ["bash", "--noprofile", "--norc", "-c"]
            shortcut = (
                'syndesmos() { "$HOME/.syndesmos/agent/venv/bin/syndesmos" "$@"; }'
            )
            guard = "set -e"
        for path in ("README.md", "docs/GETTING_STARTED.md"):
            self.assertIn(
                shortcut, (SCRIPT.parents[1] / path).read_text(encoding="utf8")
            )
        result = subprocess.check_output(
            [
                *shell,
                guard
                + "\n"
                + shortcut
                + "\nsyndesmos callers total --workspace survey --json",
            ],
            cwd=self.home,
            env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)),
            timeout=30,
        )
        self.assertEqual(
            [c["caller"] for c in json.loads(result)["callers"]], ["report", "baseline"]
        )

    @unittest.skipUnless(
        os.environ.get("SYNDESMOS_TEST_WHEEL"), "needs built core wheel"
    )
    def test_no_skill_changes_inside_projects(self):
        project = self.home / "project"
        project.mkdir()
        (project / "survey.py").write_bytes(b"x=1")
        options = ["--wheel", os.environ["SYNDESMOS_TEST_WHEEL"], "--client", "both"]
        for action, extra in (
            ("install", ["--project", project, "--workspace", "study"]),
            ("repair", []),
        ):
            error = self.setup_cli(
                action, *options, *extra, ok=False, CLAUDE_CONFIG_DIR=str(project)
            )
            self.assertIn("project", error["error"])
            self.assertFalse((project / "skills").exists())
            self.assertFalse((self.home / ".agents").exists())
            self.assertEqual(self.setup_cli("check")["managed_clients"], [])

    @unittest.skipUnless(
        os.environ.get("SYNDESMOS_TEST_WHEEL"), "needs built core wheel"
    )
    def test_sample_reinstall_and_explicit_skill_removal(self):
        wheel = Path(os.environ["SYNDESMOS_TEST_WHEEL"]).resolve()
        options = ["--wheel", wheel, "--sample", "--client", "codex"]
        config = self.home / ".codex/config.toml"
        config.parent.mkdir()
        config.write_bytes(b'[mcp_servers.syndesmos-survey]\ncommand = "other"\n')
        before = config.read_bytes()
        installed = self.setup_cli("install", *options)
        exe = installed["executable"]
        from importlib.metadata import version

        self.assertEqual(installed["version"], version("syndesmos"))
        self.assertEqual(installed["workspace"], "survey")
        self.check_shortcut()
        self.assertEqual(
            [
                c["line"]
                for c in self.managed(exe, "callers", "total", "--workspace", "survey")[
                    "callers"
                ]
            ],
            [13, 20],
        )
        self.managed(exe, "skill", "remove", "--client", "codex")
        self.setup_cli("repair", "--wheel", wheel)
        self.assertFalse((self.home / ".agents/skills/syndesmos/SKILL.md").exists())
        self.assertEqual(config.read_bytes(), before)
        self.setup_cli("uninstall")
        # A different ZIP extraction must lead back to the same sample root.
        import shutil

        previous = self.home / ".syndesmos/samples/survey/survey.py"
        self.assertTrue(previous.is_file())
        checkout = self.home / "fresh ZIP"
        (checkout / "scripts").mkdir(parents=True)
        shutil.copy2(SCRIPT, checkout / "scripts")
        (checkout / "src/syndesmos").mkdir(parents=True)
        shutil.copy2(SCRIPT.parents[1] / "src/syndesmos/updates.py", checkout / "src/syndesmos")
        shutil.copy2(SCRIPT.parents[1] / "pyproject.toml", checkout)
        shutil.copytree(
            SCRIPT.parents[1] / "examples/python", checkout / "examples/python"
        )
        self.setup_cli("install", *options, script=checkout / "scripts/setup_agent.py")
        self.assertEqual(config.read_bytes(), before)
        self.setup_cli("uninstall")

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
        self.assertEqual(result["managed_clients"], ["claude", "codex"])
        exe.write_bytes(b"")
        self.assertFalse(self.setup_cli("check")["installed"])
        self.setup_cli("repair", *options)
        self.assertTrue(self.setup_cli("check")["installed"])
        state = self.home / ".syndesmos"
        db = state / "workspaces/map-study.sqlite"
        snapshot = db.read_bytes()
        skill = self.home / ".agents/skills/syndesmos/SKILL.md"
        content = skill.read_bytes()
        receipt = state / "agent/clients.json"
        records = receipt.read_bytes()
        for damaged in (
            b"null",
            b'{"codex":{"locations":1}}',
            b'{"codex":{"locations":["/other"],"digest":"!"}}',
        ):
            receipt.write_bytes(damaged)
            proc = subprocess.run(
                [exe, "skill", "remove", "--client", "codex", "--json"],
                cwd=self.home,
                env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)),
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout)["status"], "conflict")
            self.assertEqual(skill.read_bytes(), content)
            self.assertEqual(receipt.read_bytes(), damaged)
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
        cfg.write_bytes(b"\xff\xfe")
        self.assertFalse(self.setup_cli("check")["installed"])
        cfg.unlink()
        self.assertFalse(self.setup_cli("check")["installed"])
        unrelated = db.with_name("map-unrelated.sqlite")
        unrelated.write_bytes(b"damaged map")
        self.setup_cli("repair", *options)
        self.assertEqual(unrelated.read_bytes(), b"damaged map")
        unrelated.unlink()
        self.assertEqual(skill.read_bytes(), content)
        package = next(
            (state / "agent/venv").glob("**/site-packages/syndesmos/__main__.py")
        )
        provenance = state / "agent/source.json"
        linked = self.home / "unrelated"
        linked.write_bytes(b"keep")
        provenance.hardlink_to(linked)
        self.setup_cli("check", ok=False)
        provenance.unlink()
        self.assertEqual(linked.read_bytes(), b"keep")
        for invalid in (b"null", b"{", b'{"commit": "invalid"}'):
            provenance.write_bytes(invalid)
            self.assertEqual(self.setup_cli("check")["provenance"], {})
        package.with_name("graph.py").unlink()
        self.assertFalse(self.setup_cli("check")["installed"])
        self.assertEqual(self.setup_cli("repair", *options)["provenance"], {})
        package.unlink()
        self.assertFalse(self.setup_cli("check")["installed"])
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

    def test_old_managed_connections_reported_before_any_change(self):
        app = self.home / ".syndesmos/agent"
        app.mkdir(parents=True)
        (app / "owner").write_bytes(b"syndesmos-agent-v1")
        receipt = app / "clients.json"
        original = b'{"codex":{"maps":["study"]}}'
        receipt.write_bytes(original)
        self.assertEqual(
            self.setup_cli("check")["legacy_connections"], {"codex": ["study"]}
        )
        for action in ("upgrade", "repair", "install", "uninstall"):
            self.assertIn("disconnect", self.setup_cli(action, ok=False)["error"])
            self.assertEqual(receipt.read_bytes(), original)
            self.assertFalse((app / "venv").exists())

    def test_usage_error_is_machine_readable(self):
        result = self.setup_cli("install", "--client", "unknown", ok=False)
        self.assertEqual(result["status"], "usage")
        self.assertFalse((self.home / ".syndesmos").exists())
