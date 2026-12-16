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

    def test_connect(self):
        import tomllib

        self.register()
        codex = self.home / ".codex/config.toml"
        codex.parent.mkdir()
        first = b'# important\r\nmodel = "abc"\r\n'
        codex.write_bytes(first)
        claude = self.home / ".claude.json"
        claude.write_bytes(b'{"theme":"dark"}')
        flags = ["--client", "both", "--workspace", "research"]
        self.cli("connect", *flags)
        self.assertFalse(self.cli("connect", *flags)["changed"])
        key = "syndesmos-research"
        spec = tomllib.loads(codex.read_text())["mcp_servers"][key]
        config = json.loads(claude.read_bytes())
        self.assertEqual(config["mcpServers"][key]["args"], spec["args"])
        request = dict(
            jsonrpc="2.0", id=1, method="tools/call", params={"name": "status"}
        )
        answer = subprocess.check_output(
            [spec["command"], *spec["args"]],
            input=json.dumps(request).encode() + b"\n",
            env=self.env,
            cwd=self.home,
            timeout=10,
        )
        self.assertFalse(json.loads(answer)["result"]["isError"])
        saved = claude.read_bytes()
        config["mcpServers"][key]["command"] = "other"
        edited = json.dumps(config).encode()
        claude.write_bytes(edited)
        for action in ("connect", "disconnect"):
            self.cli(action, *flags, ok=False)
            self.assertEqual(claude.read_bytes(), edited)
            self.assertIn(key, codex.read_text())
        claude.write_bytes(saved)
        self.cli("disconnect", *flags)
        self.assertEqual(codex.read_bytes(), first)
        self.assertEqual(json.loads(claude.read_bytes()), {"theme": "dark"})
        self.assertFalse(self.cli("disconnect", *flags)["changed"])

    def test_plugin(self):
        self.register()
        result = self.cli("plugin", "research")
        root = Path(result["marketplace"])
        package = root / "plugins/syndesmos-research"
        self.assertTrue((package / "skills/syndesmos/SKILL.md").is_file())
        self.assertTrue((root / ".agents/plugins/marketplace.json").is_file())
        self.assertTrue((root / ".claude-plugin/marketplace.json").is_file())
        self.assertFalse(self.cli("plugin", "research")["changed"])
        file = package / ".mcp.json"
        file.write_bytes(b"custom")
        self.cli("plugin", "research", ok=False)
        self.assertEqual(file.read_bytes(), b"custom")

    def test_legacy_settings(self):
        self.register()
        legacy = self.home / ".claude/.config.json"
        legacy.parent.mkdir()
        legacy.write_bytes(b"{}")
        self.cli("connect", "--workspace", "research", "--client", "claude")
        self.assertIn("mcpServers", json.loads(legacy.read_bytes()))
        self.assertFalse((self.home / ".claude.json").exists())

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

    def test_plugin_boundaries(self):
        base = self.home / ".syndesmos/plugins"
        base.mkdir(parents=True)
        self.cli("register", "conflict", base)
        self.cli("plugin", "conflict", ok=False)
        self.assertEqual(list(base.iterdir()), [])
        project = self.home / "source"
        project.mkdir()
        self.cli("register", "con", project)
        root = Path(self.cli("plugin", "con")["marketplace"])
        self.assertNotEqual(root.name.lower(), "con")

    def test_codex_removes_marker(self):
        self.register()
        flags = ["--client", "codex", "--workspace", "research"]
        self.cli("connect", *flags)
        config = self.home / ".codex/config.toml"
        other = b'[mcp_servers.other]\r\ncommand = "true"\r\n'
        reformatted = config.read_bytes().split(b"\n", 2)[2].replace(b"\n", b"\r\n")
        config.write_bytes(reformatted + other)
        self.cli("disconnect", *flags)
        self.assertEqual(config.read_bytes(), other)

    def test_mcp_rejects_redirected_map_after_connection(self):
        self.register()
        self.cli("connect", "--workspace", "research", "--client", "claude")
        spec = json.loads((self.home / ".claude.json").read_bytes())["mcpServers"][
            "syndesmos-research"
        ]
        path = Path(spec["args"][-1])
        other = path.with_name("second.sqlite")
        path.rename(other)
        try:
            path.symlink_to(other)
        except OSError:
            self.skipTest("Symlinks unavailable")
        request = dict(
            jsonrpc="2.0", id=1, method="tools/call", params={"name": "status"}
        )
        response = subprocess.check_output(
            [spec["command"], *spec["args"]],
            input=json.dumps(request).encode() + b"\n",
            env=self.env,
            cwd=self.home,
            timeout=10,
        )
        result = json.loads(response)["result"]
        self.assertEqual(
            json.loads(result["content"][0]["text"])["status"], "invalid_path"
        )
