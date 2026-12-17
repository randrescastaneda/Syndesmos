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
                {"tag_name": "v0.2.0", "draft": False, "prerelease": False,
                 "published_at": "2026-12-17T00:00:00Z"},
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

    def test_default_update_cannot_replace_same_version_main(self):
        import hashlib
        import os
        from types import SimpleNamespace

        stable = "787b21a642d0bf2c680cbae13f2f407505b24ddb"
        main = "3f7cc3d9c16d6ed55d4c80ab0a0f7e08f6656eb6"
        app = self.managed()
        env = app / "venv"
        (app / "stata").write_bytes(b"stata")
        (self.base / "map.sqlite").write_bytes(b"notes and runs")
        paths = {
            key: self.base / folder / "skills/syndesmos/SKILL.md"
            for key, folder in (("codex", ".agents"), ("claude", ".claude"))
        }
        for path in paths.values():
            path.parent.mkdir(parents=True)

        def install_skills(sha):
            records = {}
            for key, path in paths.items():
                path.write_bytes(sha.encode())
                records[key] = {
                    "locations": [str(path)],
                    "digest": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            (app / "clients.json").write_text(json.dumps(records), encoding="utf8")

        install_skills(stable)
        version = "0.2.0"
        (app / "source.json").write_text(
            json.dumps(
                {
                    "repository": setup.REPO,
                    "selector": "v0.2.0",
                    "commit": stable,
                    "version": version,
                    "requirements": ["pin"],
                }
            ),
            encoding="utf8",
        )

        def stage(archive, source, sha):
            (source / "scripts").mkdir(parents=True)
            (source / "scripts/setup_agent.py").touch()
            (source / "src/syndesmos").mkdir(parents=True)
            (source / "src/syndesmos/SKILL.md").write_bytes(sha.encode())
            (source / "pyproject.toml").write_text(
                f'[project]\nname="syndesmos"\nversion="{version}"\n'
                '[project.optional-dependencies]\nstata=["pin"]\n',
                encoding="utf8",
            )

        def install(*args, cwd, **kwargs):
            env.mkdir()
            revision = (cwd / "src/syndesmos/SKILL.md").read_text(encoding="utf8")
            install_skills(revision)
            if revision != stable:
                (env / "context").touch()
            return json.dumps({"version": version})

        def run(source=None, apply=None, installed="0.2.0"):
            report = {
                "status": "ok",
                "installed": bool(installed),
                "version": installed,
                "executable": "exe",
                "stata_requested": True,
                "tools": {"git": "git"},
                "provenance": setup.read_provenance(app / "source.json"),
            }
            return setup.update(
                SimpleNamespace(source=source, apply=apply),
                app,
                json.loads((app / "clients.json").read_bytes()),
                report,
                env / "python",
            )

        def contents():
            return {p: p.read_bytes() for p in self.base.rglob("*") if p.is_file()}

        with (
            patch.object(Path, "home", return_value=self.base),
            patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(self.base / ".claude")),
            patch.object(
                setup, "resolve_source", return_value=("main", main)
            ) as resolve,
            patch.object(setup, "unpack", stage),
            patch.object(setup, "download", return_value=b""),
            patch.object(setup, "invoke", side_effect=install),
            patch.object(setup, "runtime_version", side_effect=lambda *_: version),
            patch.object(setup, "verify_install", return_value={}),
        ):
            self.assertFalse(run("main")["changed"])
            self.assertTrue(run("main", main)["changed"])
            self.assertEqual(run("main")["plan"], "Already current")
            self.assertTrue((env / "context").exists())
            for path in paths.values():
                self.assertEqual(path.read_bytes(), main.encode())
            resolve.return_value = ("v0.2.0", stable)
            before = contents()
            for source in (None, "latest"):
                for apply in (None, stable):
                    result = run(source, apply)
                    self.assertEqual(result["status"], "blocked")
                    self.assertIn("--source v0.2.0", result["next"])
                    self.assertEqual(result["previous"]["commit"], main)
                    self.assertEqual(contents(), before)
            with (
                patch.object(setup, "setup", return_value=result),
                patch.object(setup.sys, "stdout") as output,
            ):
                for flags in ([], ["--json"]):
                    with patch.object(
                        setup.sys, "argv", ["setup_agent.py", "update", *flags]
                    ):
                        self.assertEqual(setup.main(), 1)
                    printed = "".join(
                        call.args[0] for call in output.write.call_args_list
                    )
                    self.assertIn(main, printed)
                    self.assertIn(stable, printed)
                    self.assertIn("--source v0.2.0", printed)
                    if flags:
                        self.assertEqual(json.loads(printed)["status"], "blocked")
                    output.reset_mock()
            receipt = app / "source.json"
            partial = json.loads(receipt.read_bytes())
            del partial["requirements"]
            receipt.write_text(json.dumps(partial), encoding="utf8")
            self.assertEqual(run(apply=stable)["status"], "blocked")
            resolve.return_value = ("main", main)
            self.assertTrue(run("main", main)["changed"])
            resolve.return_value = ("v0.2.0", stable)
            self.assertFalse(run("v0.2.0")["changed"])
            self.assertTrue(run("v0.2.0", stable)["changed"])
            self.assertFalse((env / "context").exists())
            for path in paths.values():
                self.assertEqual(path.read_bytes(), stable.encode())
            self.assertEqual(run()["plan"], "Already current")
            resolve.return_value = ("main", main)
            run("main", main)
            resolve.return_value = ("main", self.sha)
            self.assertTrue(run("main", self.sha)["changed"])
            version = "0.3.0"
            resolve.return_value = ("v0.3.0", "c" * 40)
            self.assertTrue(run(apply="c" * 40)["changed"])
            resolve.return_value = ("v0.2.0", stable)
            version = "0.2.0"
            with self.assertRaisesRegex(ValueError, "Downgrade"):
                run(installed=None)
            resolve.return_value = ("v0.3.0", "c" * 40)
            version = "0.3.0"
            self.assertEqual((app / "stata").read_bytes(), b"stata")
            self.assertEqual((self.base / "map.sqlite").read_bytes(), b"notes and runs")
            (app / "source.json").write_bytes(b"{}")
            self.assertTrue(run(apply="c" * 40)["changed"])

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

    def test_automatic_installer_blocks_undeclared_paths_before_replacement(self):
        import tomllib
        from types import SimpleNamespace

        app = self.managed()
        baseline = (setup.ROOT / "pyproject.toml").read_text(encoding="utf8")
        version = tomllib.loads(baseline)["project"]["version"]
        parts = [int(v) for v in version.split(".")]
        parts[-1] += 1
        new = ".".join(map(str, parts))
        tag = "v" + new
        args = SimpleNamespace(action="automatic", source=tag, apply=None)
        report = dict(
            version=version,
            installed=True,
            provenance={},
            stata_requested=False,
            executable="exe",
            status="ok",
        )
        declaration = ""

        def stage(archive, source, sha):
            (source / "scripts").mkdir(parents=True)
            (source / "scripts/setup_agent.py").touch()
            (source / "src/syndesmos").mkdir(parents=True)
            (source / "src/syndesmos/SKILL.md").write_bytes(b"changed")
            (source / "pyproject.toml").write_text(
                baseline.replace(f'version = "{version}"', f'version = "{new}"')
                + declaration,
                encoding="utf8",
            )

        def install(*command, **kwargs):
            (app / "venv").mkdir()
            return json.dumps({"version": new})

        with (
            patch.object(setup, "github") as release,
            patch.object(setup, "resolve_source", return_value=(tag, self.sha)),
            patch.object(setup, "download", return_value=b""),
            patch.object(setup, "unpack", stage),
            patch.object(setup, "invoke", side_effect=install) as installer,
            patch.object(setup, "runtime_version", return_value=new),
            patch.object(setup, "verify_install", return_value={}),
        ):

            def run():
                return setup.update(args, app, {}, report.copy(), app / "venv/python")

            release.return_value = dict(
                tag_name=tag,
                draft=False,
                prerelease=True,
                published_at="2026-12-17T00:00:00Z",
            )
            with self.assertRaises(ValueError):
                run()
            release.return_value["prerelease"] = False
            self.assertEqual(run()["status"], "blocked")
            installer.assert_not_called()
            declaration = f'\n[tool.syndesmos]\nmaintenance-from = ["{version}"]\n'
            self.assertTrue(run()["changed"])
            self.assertEqual(installer.call_count, 1)
