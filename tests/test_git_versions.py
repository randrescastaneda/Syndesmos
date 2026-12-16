"""Git labels are additional evidence, independent of source freshness."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir, closing
from pathlib import Path
from unittest.mock import patch

from syndesmos import store


class GitVersions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / "project"
        self.root.mkdir()
        self.db = self.home / "db"
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        self.git("init", "-q", "-b", "baseline")
        self.code = self.root / "code.py"
        self.code.write_bytes(b"def work(): pass\ndef old(): work()\n")
        self.git("add", "code.py")
        self.git("commit", "-qm", "original")
        self.first = self.git("rev-parse", "HEAD")

    def git(self, *args, cwd=None):
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "core.autocrlf=false",
                *args,
            ],
            cwd=cwd or self.root,
            env=self.env,
            text=True,
        ).strip()

    def cli(self, *args, plain=False):
        data = subprocess.check_output(
            [
                sys.executable,
                "-I",
                "-m",
                "syndesmos",
                *args,
                *([] if plain else ["--json"]),
            ],
            cwd=self.root,
            env=self.env,
            text=True,
        )
        return data if plain else json.loads(data)

    def test_saved_version_and_same_source_commit(self):
        result = store.run(self.db, self.root)
        saved = result["projects"][0]["git"]
        self.assertEqual(saved["branch"], "baseline")
        self.assertEqual(saved["commit"], self.first)
        self.assertIs(saved["dirty"], False)
        self.assertNotIn(str(self.root), str(saved))
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE git_versions SET data='{}'")
        self.assertIn("warning", store.run(self.db)["projects"][0]["git"])
        self.assertEqual(store.run(self.db, reconcile=True), result)
        self.git("commit", "--allow-empty", "-qm", "metadata only")
        query = store.run(self.db, name="work")
        self.assertEqual(query["status"], "ok")
        self.assertEqual(query["projects"][0]["git"]["commit"], self.first)
        self.assertIn("changed", query["projects"][0]["git"]["warning"])
        (self.root / "local.txt").write_bytes(b"local")
        refreshed = store.run(self.db, reconcile=True)
        self.assertEqual(refreshed["snapshot"], result["snapshot"])
        current = refreshed["projects"][0]["git"]
        self.assertEqual(current["commit"], self.git("rev-parse", "HEAD"))
        self.assertIs(current["dirty"], True)
        self.assertNotIn("warning", current)
        self.git("add", "local.txt")
        self.assertTrue(
            store.run(self.db, reconcile=True)["projects"][0]["git"]["dirty"]
        )
        self.git("commit", "-qm", "clean")
        self.code.write_bytes(b"def changed(): pass\n")
        stale = store.run(self.db, name="work")
        self.assertEqual(stale["status"], "stale")
        self.assertNotIn("callers", stale)
        self.assertIn("changed", stale["projects"][0]["git"]["warning"])
        self.assertTrue(
            store.run(self.db, reconcile=True)["projects"][0]["git"]["dirty"]
        )

    def test_named_worktrees(self):
        other = self.home / "second checkout"
        self.git("worktree", "add", "-q", "-b", "feature", str(other))
        (other / "code.py").write_bytes(b"def work(): pass\ndef new(): work()\n")
        self.git("commit", "-qam", "feature", cwd=other)
        head = self.git("rev-parse", "HEAD", cwd=other)
        self.cli("register", "base", self.root)
        self.cli("register", "variant", other)
        a = self.cli("callers", "work", "--workspace", "base")
        b = self.cli("callers", "work", "--workspace", "variant")
        self.assertEqual([row["caller"] for row in a["callers"]], ["old"])
        self.assertEqual([row["caller"] for row in b["callers"]], ["new"])
        base, variant = a["projects"][0], b["projects"][0]
        self.assertNotEqual(base["id"], variant["id"])
        self.assertEqual(base["git"]["repository"], variant["git"]["repository"])
        self.assertEqual(variant["git"]["branch"], "feature")
        self.assertEqual(variant["git"]["commit"], head)
        self.assertIn(
            head, self.cli("callers", "work", "--workspace", "variant", plain=True)
        )
        self.git("checkout", "-q", "--detach", self.first, cwd=other)
        maps = {m["name"]: m for m in self.cli("workspaces")["workspaces"]}
        self.assertEqual(maps["base"]["projects"][0]["git"], base["git"])
        self.assertIn("changed", maps["variant"]["projects"][0]["git"]["warning"])
        detached = self.cli("refresh", "--workspace", "variant")["projects"][0]["git"]
        self.assertIsNone(detached["branch"])
        self.assertEqual(detached["commit"], self.first)
        self.assertIn(self.first, self.cli("workspaces", plain=True))
        self.assertEqual(self.git("rev-parse", "HEAD"), self.first)

    def test_legacy_and_missing_git(self):
        original = store.run(self.db, self.root)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("DROP TABLE git_versions")
        self.assertEqual(store.run(self.db)["status"], "ok")
        self.assertEqual(store.run(self.db, reconcile=True), original)
        with patch.dict(os.environ, {"PATH": ""}):
            query = store.run(self.db, name="work")
            self.assertEqual(query["status"], "ok")
            self.assertIn("warning", query["projects"][0]["git"])
            updated = store.run(self.db, reconcile=True)
            self.assertNotIn("commit", updated["projects"][0]["git"])
            self.assertEqual(updated["snapshot"], original["snapshot"])

    def test_no_project_commands_or_external_git_overrides(self):
        self.git("config", "core.fsmonitor", "touch ran-monitor")
        self.git("config", "filter.local.clean", "touch ran-filter")
        (self.root / ".gitattributes").write_text(
            "*.py filter=local\n", encoding="utf8"
        )
        self.code.write_bytes(b"def change(): pass\n")
        with patch.dict(os.environ, {"GIT_DIR": str(self.home / "missing")}):
            result = store.run(self.db, self.root)
        version = result["projects"][0]["git"]
        self.assertEqual(version["commit"], self.first)
        self.assertIsNone(version["dirty"])
        self.assertIn("warning", version)
        self.assertFalse((self.root / "ran-monitor").exists())
        self.assertFalse((self.root / "ran-filter").exists())

    def test_plain_and_initial_branch(self):
        plain = self.home / "plain"
        plain.mkdir()
        self.assertNotIn("git", store.run(self.db, plain)["projects"][0])
        self.git("init", "-q", "-b", "empty", cwd=plain)
        initial = store.run(self.db, reconcile=True)["projects"][0]["git"]
        self.assertEqual(initial["branch"], "empty")
        self.assertIsNone(initial["commit"])
        self.assertIs(initial["dirty"], False)

    def test_git_switch_during_build_rolls_back(self):
        from syndesmos.sources import Failure

        original = store.run(self.db, self.root)
        verify = store.verify_inputs

        def switch(*args):
            self.git("checkout", "-qb", "other")
            verify(*args)

        self.code.write_bytes(b"def change(): pass\n")
        with (
            patch.object(store, "verify_inputs", switch),
            self.assertRaises(Failure) as error,
        ):
            store.run(self.db, reconcile=True)
        self.assertEqual(error.exception.status, "stale")
        self.git("checkout", "-q", "baseline", "--", "code.py")
        restored = store.run(self.db)
        self.assertEqual(restored["snapshot"], original["snapshot"])
        self.assertIn("changed", restored["projects"][0]["git"]["warning"])

    def test_project_subdirectory_and_selected_paging(self):
        sub = self.root / "sub"
        sub.mkdir()
        (sub / "inner.py").write_bytes(b"def inner(): pass\n")
        (self.root / "third").mkdir()
        grouped = self.cli("register", "group", sub, self.root / "third")
        projects = {p["label"]: p for p in grouped["projects"]}
        self.assertTrue(projects["sub"]["git"]["dirty"])
        self.assertFalse(projects["third"]["git"]["dirty"])
        for project in projects.values():
            response = self.cli(
                "symbols",
                "--workspace",
                "group",
                "--project-id",
                project["id"],
                "--limit",
                "1",
            )
            self.assertEqual(response["projects"], [project])

    def test_check_for_source_edits_after_git_status(self):
        from syndesmos import git_versions
        from syndesmos.sources import Failure

        original = store.run(self.db, self.root)
        save = git_versions.save

        def edit(*args):
            save(*args)
            self.code.write_bytes(b"def late(): pass\n")

        with (
            patch.object(git_versions, "save", edit),
            self.assertRaises(Failure) as error,
        ):
            store.run(self.db, reconcile=True)
        self.assertEqual(error.exception.status, "stale")
        self.assertEqual(store.run(self.db)["digest"], original["digest"])
        self.assertEqual(store.run(self.db)["status"], "stale")

    def test_only_use_absolute_program_locations(self):
        from syndesmos.git_versions import checkout

        other = self.home / "other"
        other.mkdir()
        local = other / ("git.exe" if os.name == "nt" else "git")
        local.write_bytes(b"")
        local.chmod(0o755)
        (other / ".git").mkdir()
        (other / "bin").mkdir()
        nested = other / "bin" / local.name
        nested.write_bytes(b"")
        nested.chmod(0o755)
        with chdir(other), patch("subprocess.check_output", return_value=b"") as call:
            for entry in (".", str(other), str(other / "bin")):
                with patch.dict(os.environ, {"PATH": entry}):
                    self.assertIn("warning", checkout(self.root, changes=True))
            self.assertFalse(call.called)

        with (
            patch.dict(os.environ, {"PRIVATE_TEST": "never pass"}),
            patch("subprocess.check_output", return_value=b"") as read,
        ):
            checkout(self.root, changes=False)
            self.assertFalse("PRIVATE_TEST" in read.call_args.kwargs["env"])

    def test_label_the_visible_result_on_short_pages(self):
        from syndesmos.query import query

        peers = [self.root / name / "pkg" for name in ("one", "two")]
        for peer in peers:
            peer.mkdir(parents=True)
        a, b = sorted(peers, key=store.member_id)
        (a / "a.py").write_bytes(b"def first(): pass\n")
        (b / "b.py").write_bytes(b"def ztarget(): pass\n")
        full = store.run(self.db, a, projects=[b])
        from syndesmos.git_versions import labels

        for label, row in zip(labels(full["projects"]), full["projects"], strict=True):
            self.assertIn(row["id"], label)
        for command, options in [
            ("search", {"name": "ztarget"}),
            ("graph", {"names": ["ztarget"]}),
            ("symbols", {"name": "ztarget"}),
            ("symbols", {"offset": 1}),
            ("context", {"offset": 1}),
        ]:
            with self.subTest(command=command, options=options):
                result = query(self.db, command, limit=1, **options)
                self.assertEqual(result["status"], "ok")
                self.assertEqual(
                    [p["id"] for p in result["projects"]], [store.member_id(b)]
                )
        (a / "a.py").unlink()
        stale = query(
            self.db, "callers", name="first", project_id=store.member_id(b), limit=1
        )
        self.assertEqual(stale["status"], "stale")
        self.assertEqual([p["id"] for p in stale["projects"]], [store.member_id(b)])
        self.assertEqual(query(self.db, "status", limit=1)["next_offset"], 1)

    def test_trace_and_notes_keep_the_visible_project(self):
        from syndesmos.query import query

        for command, section in (("trace", "lineage"), ("explain", "notes")):
            response = dict(
                status="ok",
                counts={"unresolved": 0},
                missing=[],
                projects=[{"id": "a"}, {"id": "b"}],
                **{section: [{"project_id": "b"}]},
            )
            with patch("syndesmos.query.run", return_value=response):
                page = query(self.db, command, name="income", limit=1)
                self.assertEqual(page["projects"], [{"id": "b"}])
