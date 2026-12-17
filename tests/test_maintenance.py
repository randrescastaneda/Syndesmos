"""Network-independent release and shared preference tests."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import setup_agent


class Maintenance(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.enterContext(
            patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        )
        from syndesmos import updates

        self.updates = updates
        self.now = self.enterContext(patch("time.time", return_value=1000000))
        self.fetch = self.enterContext(
            patch.object(updates, "latest", return_value="v0.3.10")
        )

    def run_action(self, action):
        return self.updates.manage(action, "0.3.2")

    def test_shared_settings_off_and_explicit(self):
        self.assertEqual(self.run_action("poll")["mode"], "off")
        self.assertFalse((self.home / ".syndesmos").exists())
        self.fetch.assert_not_called()
        self.assertTrue(self.run_action("check")["available"])
        self.run_action("notify")
        result = subprocess.check_output(
            [sys.executable, "-I", "-m", "syndesmos", "updates", "status", "--json"]
        )
        self.assertEqual(json.loads(result)["mode"], "notify")
        self.assertFalse(self.run_action("poll")["checked"])
        self.assertEqual(self.fetch.call_count, 1)
        self.assertTrue(self.run_action("check")["checked"])
        self.run_action("off")
        self.now.return_value += 86400
        self.assertFalse(self.run_action("poll")["checked"])

    def test_notify_once_postpone_and_dismiss(self):
        self.run_action("notify")
        self.assertTrue(self.run_action("poll")["notify"])
        self.now.return_value += 86400
        self.assertFalse(self.run_action("poll")["notify"])
        self.run_action("postpone")
        self.now.return_value += 86400
        self.assertTrue(self.run_action("poll")["notify"])
        self.run_action("dismiss")
        self.now.return_value += 86400
        self.assertFalse(self.run_action("poll")["notify"])
        self.fetch.return_value = "v0.4.0"
        self.now.return_value += 86400
        self.assertTrue(self.run_action("poll")["notify"])

    def test_failed_checks_count_too(self):
        self.fetch.side_effect = TimeoutError
        self.run_action("automatic")
        self.assertEqual(self.run_action("poll")["outcome"], "unavailable")
        self.assertFalse(self.run_action("poll")["checked"])
        self.assertEqual(self.fetch.call_count, 1)
        self.assertEqual(self.run_action("check")["outcome"], "unavailable")

    def test_automatic_is_one_use_and_revocable(self):
        self.run_action("automatic")
        self.assertTrue(self.run_action("poll")["automatic"])
        self.assertFalse(self.run_action("poll")["automatic"])
        self.assertEqual(self.updates.claim("0.3.2"), "v0.3.10")
        self.assertIsNone(self.updates.claim("0.3.2"))
        self.now.return_value += 86400
        self.fetch.return_value = "v0.3.11"
        self.run_action("poll")
        self.run_action("off")
        self.assertIsNone(self.updates.claim("0.3.2"))
        self.run_action("automatic")
        self.fetch.return_value = "v0.4.0"
        self.now.return_value += 86400
        self.assertFalse(self.run_action("poll")["automatic"])
        self.assertIsNone(self.updates.claim("0.3.2"))

    def test_release_and_versions(self):
        data = dict(
            tag_name="v0.3.10",
            draft=False,
            prerelease=False,
            published_at="2026-12-17T00:00:00Z",
        )
        self.assertEqual(self.updates.stable(data), "v0.3.10")
        for change in (
            dict(draft=True),
            dict(prerelease=True),
            dict(published_at=None),
            dict(tag_name="main"),
            dict(tag_name="v0.3.11rc1"),
            dict(tag_name="v0.3.010"),
            dict(draft=0),
        ):
            with self.assertRaises(ValueError):
                self.updates.stable(data | change)
        for tag in ("v0.3.1", "v0.3.2", "v0.2.99"):
            self.fetch.return_value = tag
            self.assertFalse(self.run_action("check")["available"])

    def test_busy_writer(self):
        with self.updates.lock():
            p = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    setup_agent.ROOT / "scripts/setup_agent.py",
                    "install",
                    "--json",
                ],
                capture_output=True,
            )
            self.assertIn("busy", json.loads(p.stdout)["error"])
        self.run_action("notify")
        with self.updates.lock():
            self.assertFalse(self.run_action("poll")["checked"])
        self.fetch.assert_not_called()

    def test_maintenance_requires_explicit_exact_path_and_unchanged_requirements(self):
        import tomllib

        current = tomllib.loads(
            (setup_agent.ROOT / "pyproject.toml").read_text(encoding="utf8")
        )
        target = json.loads(json.dumps(current))
        version = current["project"]["version"]
        major, minor, patch_number = map(int, version.split("."))
        target["project"]["version"] = f"{major}.{minor}.{patch_number + 1}"
        target.pop("tool", None)
        eligible = setup_agent.eligible
        self.assertFalse(eligible(version, target))
        target["tool"] = {"syndesmos": {"maintenance-from": [version]}}
        self.assertTrue(eligible(version, target))
        self.assertFalse(eligible("0.3.1", target))
        for key, value in [
            ("dependencies", ["new"]),
            ("requires-python", ">=3.15"),
            ("version", f"{major}.{minor + 1}.0"),
            ("optional-dependencies", {}),
        ]:
            with patch.dict(target["project"], {key: value}):
                self.assertFalse(eligible(version, target))

    def test_workspace_signal_is_local_only(self):
        from syndesmos.workspaces import list_maps

        self.assertNotIn("updates_due", list_maps())
        self.run_action("notify")
        self.assertTrue(list_maps()["updates_due"])
        self.fetch.assert_not_called()
        self.run_action("poll")
        self.assertNotIn("updates_due", list_maps())
        self.now.return_value += 86400
        self.assertTrue(list_maps()["updates_due"])
        self.assertEqual(self.fetch.call_count, 1)

    def test_offline_retry_and_corrupt_settings(self):
        from syndesmos.workspaces import list_maps

        self.run_action("notify")
        self.fetch.side_effect = subprocess.TimeoutExpired("release", 3)
        self.run_action("poll")
        self.now.return_value += 86399
        self.assertFalse(self.run_action("poll")["checked"])
        self.updates.local("updates.json").write_bytes(b"broken")
        self.assertNotIn("updates_due", list_maps())
        self.assertEqual(self.fetch.call_count, 1)

    def test_invalid_or_expired_automatic_claim(self):
        self.run_action("automatic")
        self.run_action("poll")
        self.now.return_value += 86400
        self.assertIsNone(self.updates.claim("0.3.2"))
        self.fetch.return_value = "v0.3.12"
        self.run_action("poll")
        self.run_action("dismiss")
        self.assertIsNone(self.updates.claim("0.3.2"))

    def test_explicit_check_cannot_consume_automatic_attempt(self):
        self.run_action("automatic")
        self.run_action("check")
        self.now.return_value += 86400
        result = self.run_action("poll")
        self.assertFalse(result["notify"])
        self.assertTrue(result["automatic"])
        self.run_action("check")
        self.assertEqual(self.updates.claim("0.3.2"), "v0.3.10")
        self.now.return_value += 86400
        result = self.run_action("poll")
        self.assertFalse(result["automatic"])
        self.assertNotIn("Update available", str(result["messages"]))

    def test_plain_notices_and_skill_lock(self):
        self.run_action("notify")
        self.run_action("poll")
        self.run_action("dismiss")
        self.now.return_value += 86400
        self.assertNotIn("Update available", str(self.run_action("poll")["messages"]))
        with self.updates.lock():
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-m",
                    "syndesmos",
                    "skill",
                    "install",
                    "--client",
                    "codex",
                    "--json",
                ],
                capture_output=True,
                check=False,
            )
            self.assertEqual(json.loads(result.stdout)["status"], "conflict")
        self.assertFalse((self.home / ".agents").exists())

    def test_saved_source_cannot_bypass_interrupted_update(self):
        import shutil

        base = self.home / ".syndesmos"
        app = base / "agent"
        (app / "venv").mkdir(parents=True)
        (app / "clients.json").write_bytes(b"{}")
        (app / "owner").write_text(setup_agent.MARKER, encoding="utf8")
        setup_agent.preserve(app, {}, b"new")
        root = base / "sources/v0.3.2"
        root.mkdir(parents=True)
        shutil.copy2(setup_agent.ROOT / "pyproject.toml", root)
        args = setup_agent.make_parser().parse_args(["upgrade"])
        with (
            patch.object(setup_agent, "ROOT", root),
            patch.object(
                setup_agent,
                "invoke",
                side_effect=AssertionError("attempted installation"),
            ),
            self.assertRaisesRegex(ValueError, "recover"),
        ):
            setup_agent.setup(args)
