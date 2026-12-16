import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts import setup_agent as setup


class Update(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.sha = "a" * 40

    def test_release_selection(self):
        with patch.object(
            setup,
            "github",
            side_effect=[
                {"tag_name": "v0.2.0"},
                {"object": {"sha": self.sha, "type": "commit"}},
            ],
        ):
            self.assertEqual(setup.resolve_source("latest"), ("v0.2.0", self.sha))
        for selector in ("main", "v0.3.0"):
            with patch.object(
                setup,
                "github",
                return_value={"object": {"sha": self.sha, "type": "commit"}},
            ):
                self.assertEqual(setup.resolve_source(selector), (selector, self.sha))
        with self.assertRaises(ValueError):
            setup.resolve_source("../main")

    def test_bad_archive(self):
        for name, comment in [
            ("../bad", self.sha),
            ("file", "0" * 40),
            ("C:/bad", self.sha),
            ("a\\..\\bad", self.sha),
        ]:
            archive = self.base / "source.zip"
            with ZipFile(archive, "w") as out:
                out.comment = comment.encode()
                out.writestr("Syndesmos-" + self.sha + "/" + name, b"x")
            with self.assertRaises(ValueError):
                setup.unpack(archive, self.base / "stage", self.sha)

    def test_recovery(self):
        app = self.base / "agent"
        env = app / "venv"
        env.mkdir(parents=True)
        (env / "previous").write_bytes(b"healthy")
        (app / "clients.json").write_bytes(b"{}")
        (app / "owner").write_text(setup.MARKER, encoding="utf8")
        setup.preserve(app, {}, b"new")
        env.mkdir()
        (env / "broken").touch()
        setup.restore(app)
        self.assertEqual((env / "previous").read_bytes(), b"healthy")
        self.assertFalse((env / "broken").exists())

    def test_same_version_change_and_rollback(self):
        from types import SimpleNamespace

        app = self.base / "agent"
        env = app / "venv"
        env.mkdir(parents=True)
        (app / "owner").write_text(setup.MARKER, encoding="utf8")
        (app / "clients.json").write_bytes(b"{}")
        (env / "previous").touch()
        report = {
            "provenance": {"commit": "b" * 40, "version": "0.2.0"},
            "installed": True,
            "version": "0.2.0",
            "stata_requested": False,
            "executable": "exe",
        }
        args = SimpleNamespace(source="main", apply=None)

        def stage(archive, source, sha):
            (source / "scripts").mkdir(parents=True)
            (source / "scripts/setup_agent.py").touch()
            (source / "src/syndesmos").mkdir(parents=True)
            (source / "src/syndesmos/SKILL.md").write_bytes(b"skill")
            (source / "pyproject.toml").write_bytes(
                b'[project]\nname="syndesmos"\nversion="0.2.0"'
            )

        def install(*args, **kwargs):
            env.mkdir()
            (env / "new").touch()
            return b'{"version":"0.2.0"}'

        with (
            patch.object(setup, "resolve_source", return_value=("main", self.sha)),
            patch.object(setup, "unpack", stage),
            patch.object(setup, "download", return_value=b""),
            patch.object(setup, "invoke", side_effect=install) as installer,
            patch.object(setup, "runtime_version", return_value="0.2.0"),
            patch.object(
                setup, "verify_install", side_effect=ValueError("dependency")
            ) as verify,
        ):

            def run():
                return setup.update(args, app, {}, report, env / "python")

            self.assertEqual(run()["commit"], self.sha)
            installer.assert_not_called()
            args.apply = "b" * 40
            with self.assertRaisesRegex(ValueError, "changed"):
                run()
            args.apply = self.sha
            report.update(installed=False, version=None)
            with (
                patch.object(
                    setup,
                    "installed_package",
                    return_value=SimpleNamespace(version="0.3.0"),
                ),
                self.assertRaisesRegex(ValueError, "Downgrade"),
            ):
                run()
            with self.assertRaisesRegex(ValueError, "dependency"):
                run()
            self.assertTrue((env / "previous").exists())
            verify.side_effect = None
            verify.return_value = {}
            self.assertTrue(run()["changed"])
            self.assertTrue(report["installed"])
            self.assertFalse(run()["changed"])
            self.assertEqual(installer.call_count, 2)
            self.assertEqual(
                json.loads((app / "source.json").read_bytes())["commit"], self.sha
            )

    def test_preserve_modified_skill(self):
        with patch.object(Path, "home", return_value=self.base):
            path = self.base / ".agents/skills/syndesmos/SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"custom")
            with self.assertRaisesRegex(ValueError, "modified"):
                list(
                    setup.skill_files(
                        {"codex": {"locations": [str(path)], "digest": "0" * 64}}
                    )
                )
            self.assertEqual(path.read_bytes(), b"custom")

    def managed(self):
        app = self.base / "agent"
        env = app / "venv"
        env.mkdir(parents=True)
        (env / "previous").touch()
        (app / "owner").write_text(setup.MARKER, encoding="utf8")
        (app / "clients.json").write_bytes(b"{}")
        return app

    def test_failed_backup_does_not_block_retry(self):
        app = self.managed()
        original = Path.rename

        def locked(path, target):
            if path == app / "venv":
                raise PermissionError
            return original(path, target)

        for failure in (
            patch.object(setup.shutil, "copyfile", side_effect=OSError),
            patch.object(Path, "rename", locked),
        ):
            with failure, self.assertRaises(OSError):
                setup.preserve(app, {}, b"new")
            self.assertTrue((app / "venv/previous").is_file())
            self.assertFalse((self.base / "agent-rollback").exists())
        setup.preserve(app, {}, b"new")
        setup.restore(app)

    def test_interruption_before_moving_environment(self):
        app = self.managed()
        setup.preserve(app, {}, b"new")
        backup = self.base / "agent-rollback"
        (backup / "venv").rename(app / "venv")
        setup.restore(app)
        self.assertFalse(backup.exists())
        self.assertTrue((app / "venv/previous").is_file())

    def test_recovery_rejects_misdirected_receipt(self):
        app = self.managed()
        setup.preserve(app, {}, b"new")
        backup = self.base / "agent-rollback"
        other = self.base / "project/skills/syndesmos/SKILL.md"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"new")
        (backup / "clients.json").write_text(
            json.dumps({"codex": {"locations": [str(other)]}}), encoding="utf8"
        )
        with (
            patch.object(Path, "home", return_value=self.base),
            self.assertRaises(ValueError),
        ):
            setup.restore(app)
        self.assertEqual(other.read_bytes(), b"new")
        self.assertTrue((app / "venv/previous").exists())
        (backup / "clients.json").write_bytes(b"{}")
        setup.restore(app)
        self.assertFalse(backup.exists())

    def test_recovery_leaves_user_edits_and_refuses_redirected_backups(self):
        import hashlib

        app = self.managed()
        skill = self.base / ".agents/skills/syndesmos/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_bytes(b"old")
        records = {
            "codex": {
                "locations": [str(skill)],
                "digest": hashlib.sha256(b"old").hexdigest(),
            }
        }
        (app / "clients.json").write_text(json.dumps(records), encoding="utf8")
        with patch.object(Path, "home", return_value=self.base):
            setup.preserve(app, records, b"new")
            skill.write_bytes(b"custom")
            setup.restore(app)
            self.assertEqual(skill.read_bytes(), b"custom")
            skill.write_bytes(b"old")
            setup.preserve(app, records, b"new")
            skill.write_bytes(b"new")
            saved = self.base / "agent-rollback/codex"
            saved.unlink()
            try:
                saved.symlink_to(app / "owner")
            except OSError:
                return
            with self.assertRaises(ValueError):
                setup.restore(app)
            self.assertEqual(skill.read_bytes(), b"new")
