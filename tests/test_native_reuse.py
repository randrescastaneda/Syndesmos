"""Changes in one input can alter links from another unchanged file."""

import os
import shutil
import sqlite3
import tempfile
import unittest
from collections import Counter
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from syndesmos import r_analyzer, store
from syndesmos.query import query
from syndesmos.sources import Failure


class Reuse(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        parent = Path(temp.name).resolve()
        self.root = parent / "source"
        self.root.mkdir()
        self.db = parent / "map"

    def compare(self, name):
        fresh = self.db.with_name("clean")
        fresh.unlink(missing_ok=True)
        store.run(fresh, self.root)
        with (
            closing(sqlite3.connect(self.db)) as a,
            closing(sqlite3.connect(fresh)) as b,
        ):
            for table in (*store.TABLES, "details", "candidate_names", "r_candidates"):
                sql = f"SELECT * FROM {table}"
                self.assertEqual(
                    Counter(a.execute(sql)), Counter(b.execute(sql)), table
                )
        for cmd, args in [
            ("search", {"name": name}),
            ("context", {"name": name}),
            ("graph", {"names": [name]}),
        ]:
            self.assertEqual(
                query(self.db, cmd, **args), query(fresh, cmd, **args), cmd
            )

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_r_relinks_unchanged_callers(self):
        a, b = self.root / "a.R", self.root / "b.R"
        a.write_bytes(b"f <- function(x) other(x)\n")
        b.write_bytes(b"#' Weighting\nother <- function(y) y + 12345\n")

        def refresh(*paths):
            with patch.object(r_analyzer, "parse", wraps=r_analyzer.parse) as parse:
                store.run(self.db, self.root)
                self.assertEqual(parse.call_count, int(bool(paths)))
                if paths:
                    self.assertCountEqual(parse.call_args.args[0], paths)
            self.compare("f")

        refresh("a.R", "b.R")
        refresh()
        original = b.read_bytes()
        b.write_bytes(original.replace(b"12345", b"67890"))
        refresh("b.R")
        b.write_bytes(original.replace(b"Weighting", b"Population"))
        refresh("b.R")
        self.assertEqual(
            query(self.db, "search", name="population")["results"][0]["name"], "other"
        )
        c = self.root / "c.r"
        c.write_bytes(original)
        refresh("c.r")
        self.assertEqual(query(self.db, "context", name="other")["status"], "ambiguous")
        c.unlink()
        refresh()
        b.rename(c)
        refresh("c.r")
        c.unlink()
        refresh()
        b.write_bytes(original)
        refresh("b.R")
        self.assertEqual(len(query(self.db, "callers", name="other")["callers"]), 1)
        with patch.object(r_analyzer, "version", return_value="new-version"):
            refresh("a.R", "b.R")
        with patch.object(r_analyzer, "version", return_value=None):
            refresh()
        refresh("a.R", "b.R")

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_r_namespace_only_and_rollback(self):
        (self.root / "R").mkdir()
        (self.root / "DESCRIPTION").write_bytes(b"Package: example\n")
        namespace = self.root / "NAMESPACE"
        namespace.write_bytes(b"export(other)\n")
        a, b = self.root / "R/a.R", self.root / "R/b.R"
        a.write_bytes(b"f <- function(x) example::other(x)\n")
        b.write_bytes(b'other <- function(y) paste("sensitivevalue",y)\n')
        store.run(self.db, self.root)
        before = query(self.db, "context", name="other")
        self.assertEqual(len(before["callers"]), 1)
        stat = namespace.stat()
        with patch.object(r_analyzer, "parse", side_effect=AssertionError):
            namespace.write_bytes(b"export(otXYZ)\n")
            os.utime(namespace, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            self.assertEqual(query(self.db, "status")["status"], "stale")
            store.run(self.db, reconcile=True)
            after = query(self.db, "context", name="other")
            self.assertFalse(after["callers"])
            self.assertEqual(
                after["uncertain_callers"][0]["reason"], "target not exported"
            )
            namespace.write_bytes(b"export(other)\n")
            store.run(self.db, reconcile=True)
            self.assertEqual(before, query(self.db, "context", name="other"))
        original = a.read_bytes()
        a.write_bytes(b"invalid(")
        with self.assertRaises(Failure):
            store.run(self.db, reconcile=True)
        a.write_bytes(original)
        self.assertEqual(before, query(self.db, "context", name="other"))
        a.write_bytes(original + b"\n")
        parse = r_analyzer.parse

        def edit(files):
            yield from parse(files)
            a.write_bytes(original)

        with (
            patch.object(r_analyzer, "parse", side_effect=edit),
            self.assertRaises(Failure),
        ):
            store.run(self.db, reconcile=True)
        self.assertEqual(before, query(self.db, "context", name="other"))
        self.assertNotIn(b"sensitivevalue", self.db.read_bytes())

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_damaged_r_facts_and_package_scope(self):
        folder = self.root / "R"
        folder.mkdir()
        (folder / "first.R").write_bytes(b"f <- function() other()")
        (folder / "second.R").write_bytes(b"other <- function() 1")
        (self.root / "example.R").write_bytes(b"other <- function() 2")
        store.run(self.db, self.root)
        self.assertEqual(query(self.db, "context", name="other")["status"], "ambiguous")
        (self.root / "DESCRIPTION").write_bytes(b"Package: example\n")
        with patch.object(r_analyzer, "parse", side_effect=AssertionError):
            store.run(self.db, reconcile=True)
        self.assertEqual(len(query(self.db, "callers", name="other")["callers"]), 1)
        self.compare("other")
        for index, bad in enumerate(
            (
                "payload='{broken'",
                "payload=NULL",
                "payload=cast(x'80' AS TEXT)",
                "file=cast(x'80' AS TEXT)",
                "member=NULL",
                "file=NULL",
            )
        ):
            with closing(sqlite3.connect(self.db)) as db:
                self.assertEqual(
                    db.execute("SELECT count(*) FROM file_facts").fetchone()[0], 2
                )
                db.execute(f"UPDATE file_facts SET {bad} WHERE file='R/second.R'")
                db.commit()
            (self.root / "NAMESPACE").write_bytes(b"#" * (index + 1))
            with patch.object(r_analyzer, "parse", wraps=r_analyzer.parse) as parse:
                store.run(self.db, reconcile=True)
                self.assertEqual(list(parse.call_args.args[0]), ["R/second.R"])
            self.compare("other")
            with closing(sqlite3.connect(self.db)) as db:
                self.assertEqual(
                    db.execute("SELECT count(*) FROM file_facts").fetchone()[0], 2
                )

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_cached_r_calls_follow_new_imports_and_local_names(self):
        source = self.root / "consumer.R"
        source.write_bytes(b"f <- function() other()")
        namespace = self.root / "NAMESPACE"
        namespace.write_bytes(b"importFrom(first,other)")
        store.run(self.db, self.root)

        def package():
            return query(self.db, "callees", name="f")["callees"][0]["package"]

        self.assertEqual(package(), "first")
        namespace.write_bytes(b"importFrom(second,other)")
        with patch.object(r_analyzer, "parse", side_effect=AssertionError):
            store.run(self.db, reconcile=True)
        self.assertEqual(package(), "second")
        local = self.root / "new.R"
        local.write_bytes(b"other <- function() 1")
        store.run(self.db, reconcile=True)
        self.assertEqual(package(), "")
        self.assertEqual(len(query(self.db, "callers", name="other")["callers"]), 1)
        local.unlink()
        store.run(self.db, reconcile=True)
        self.assertEqual(package(), "second")
        self.compare("f")
