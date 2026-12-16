import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from syndesmos import store
from syndesmos.model import Analysis, Definition, Reference, resolve
from syndesmos.sources import Failure


class Workspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.a, self.b = self.base / "first", self.base / "second"
        self.db = self.base / "map.db"
        self.a.mkdir()
        self.b.mkdir()

    def build(self):
        return store.run(self.db, self.a, projects=[self.b])

    def test_worktrees(self):
        def git(*args):
            # Restoring the same commit must restore identical source bytes.
            subprocess.run(
                ["git", "-C", self.a, "-c", "core.autocrlf=false", *args],
                check=True,
                capture_output=True,
            )

        git("init", "-q")
        (self.a / "x.py").write_text("def f(): pass\ndef g(): f(); f()", encoding="utf8")

        def commit():
            git("add", "x.py")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                "commit",
                "-m",
                "sample",
            )

        commit()
        git("worktree", "add", "--detach", str(self.b))
        git("checkout", "--detach", "HEAD")
        first = self.build()
        self.assertEqual(first, store.run(self.db, self.b, projects=[self.a]))
        self.assertNotIn(str(self.base), str(first))
        result = store.run(self.db, name="f")
        self.assertEqual(result["status"], "ambiguous")
        ids = {m["project_id"] for m in result["matches"]}
        self.assertEqual(len(ids), 2)
        for pid in ids:
            sites = store.run(self.db, name="f", project_id=pid)["callers"]
            self.assertEqual([s["project_id"] for s in sites], [pid, pid])
        # Switch the revision of one member without touching the second.
        (self.a / "x.py").write_bytes(b"def changed(): pass\n")
        commit()
        self.assertEqual(store.run(self.db, name="f")["status"], "stale")
        self.assertNotEqual(self.build(), first)
        self.assertEqual(len(store.run(self.db, name="f")["callers"]), 2)
        git("checkout", "--detach", "HEAD^")
        self.assertEqual(store.run(self.db, name="f")["status"], "stale")
        self.assertEqual(self.build(), first)
        (self.b / "x.py").write_text("def f(): pass", encoding="utf8")
        self.assertEqual(store.run(self.db, name="f")["status"], "stale")
        self.assertEqual(self.build(), store.run(self.base / "fresh", self.a, projects=[self.b]))

    def test_membership(self):
        first = self.build()
        (self.base / "ignored.py").write_bytes(b"!")
        self.assertEqual(store.run(self.db), first)
        for root, extra, db in [
            (self.a, [], self.db),
            (self.base, [self.a], self.base.parent / "bad"),
            (self.a, [self.b], self.b / "bad"),
        ]:
            with self.assertRaises(Failure):
                store.run(db, root, projects=extra)
        with patch.object(store, "versions", return_value={"python": "next"}):
            self.assertEqual(store.run(self.db)["status"], "stale")
        (self.b / "bad.py").write_bytes(b"break")
        with self.assertRaises(Failure):
            self.build()
        (self.b / "bad.py").unlink()
        self.assertEqual(first, store.run(self.db))
        self.b.rename(self.base / "new")
        self.assertEqual(store.run(self.db)["status"], "stale")
        self.b.symlink_to(self.base / "new", target_is_directory=True)
        self.assertEqual(store.run(self.db)["status"], "stale")

    def test_resolution(self):
        target = Definition("r", "a.R", "f", 1)
        other = Definition("python", "a.py", "f", 1)
        peer = Analysis([target, other], packages={"prices": {"f"}})
        owner = Definition("r", "b.R", "g", 1)
        ref = Reference(owner, "f", 2, package="prices")
        local = Analysis([owner], [ref, ref, Reference(owner, "f", 3)])
        graph = {"a": peer, "b": local}
        sites = list(resolve(graph))
        self.assertEqual([s[2] for s in sites], [("a", target), ("a", target), None])
        graph["c"] = Analysis(packages={"prices": set()})
        self.assertEqual(next(resolve(graph))[3], "ambiguous package")

    def test_filters_and_multilanguage_identity(self):
        (self.a / "x.py").write_bytes(b"def f(): pass")
        (self.b / "x.py").write_bytes(b"def f(): pass")
        (self.b / "f.R").write_bytes(b"f <- function() NULL")
        with patch("shutil.which", return_value=None):
            built = self.build()
            self.assertEqual(store.run(self.db, name="f", language="r")["status"], "unavailable")
            self.assertEqual(store.run(self.db, name="f", language="python")["status"], "ambiguous")
            for arguments, status in [
                ({"language": "unknown"}, "unsupported_language"),
                ({"project_id": "unknown"}, "invalid_project"),
            ]:
                with self.assertRaises(Failure) as error:
                    store.run(self.db, name="f", **arguments)
                self.assertEqual(error.exception.status, status)
            single = store.run(self.base / "peer", self.a)
            self.assertNotEqual(built["workspace"], single["workspace"])
            self.assertNotEqual(built["digest"], single["digest"])

    def test_corrupt_membership(self):
        import sqlite3

        from syndesmos.watch import reconcile

        self.build()
        for edit in [
            "DELETE FROM members WHERE root=?",
            "UPDATE members SET root=NULL WHERE root=?",
            "UPDATE members SET missing='bad' WHERE root=?",
        ]:
            with self.subTest(edit=edit):
                db = sqlite3.connect(self.db)
                db.execute(edit, (str(self.b.resolve()),))
                db.commit()
                db.close()
                before = self.db.read_bytes()
                for action in (lambda: store.run(self.db), lambda: reconcile(self.db), self.build):
                    with self.assertRaises(Failure) as exc:
                        action()
                    self.assertEqual(exc.exception.status, "incompatible")
                self.assertEqual(self.db.read_bytes(), before)
                self.db.unlink()
                self.build()
