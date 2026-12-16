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

from syndesmos import lineage, r_analyzer, stata_analyzer, store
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

    @unittest.skipUnless(stata_analyzer.registry_version() == "0.6.0", "needs registry")
    def test_reuse_stata_and_reselect_includes(self):
        folder = self.root / "sub"
        folder.mkdir()
        driver = folder / "run.do"
        driver.write_bytes(
            b'do clean\ndo clean\ncalc\ndo "secrets/sentinel.do"\ndo `dynamic\'\n'
        )
        program = self.root / "calc.ado"
        program.write_bytes(b"program define calc\nend")

        def refresh(parsed, include=None):
            with (
                patch.object(
                    stata_analyzer, "statements", wraps=stata_analyzer.statements
                ) as scan,
                patch.object(lineage, "project", side_effect=AssertionError),
            ):
                store.run(self.db, self.root)
                self.assertEqual(scan.call_count, parsed)
            page = query(self.db, "callees", name="sub/run.do")
            links = [
                r["target_file"]
                for r in page["callees"]
                if r["kind"] == "EXECUTES_FILE"
            ]
            self.assertEqual(links, [include, include] if include else [])
            self.compare("sub/run.do")

        refresh(2)
        refresh(0)
        program.write_bytes(b"program define calc\n    display 1234567\nend")
        refresh(1)
        other = self.root / "clean.do"
        other.write_bytes(b"calc")
        refresh(1, "clean.do")
        peer = folder / "clean.do"
        peer.write_bytes(b"calc")
        refresh(1)
        self.assertEqual(
            query(self.db, "status")["unresolved_by_reason"]["ambiguous source driver"],
            2,
        )
        other.unlink()
        refresh(0, "sub/clean.do")
        moved = folder / "moved.ado"
        program.rename(moved)
        refresh(1, "sub/clean.do")
        self.assertEqual(len(query(self.db, "callers", name="calc")["callers"]), 2)
        program.write_bytes(moved.read_bytes())
        refresh(1, "sub/clean.do")
        self.assertEqual(query(self.db, "context", name="calc")["status"], "ambiguous")
        moved.unlink()
        refresh(0, "sub/clean.do")
        self.assertNotIn(b"sentinel", self.db.read_bytes())
        with closing(sqlite3.connect(self.db)) as db:
            self.assertFalse(
                any(
                    "1234567" in payload
                    for (payload,) in db.execute("SELECT payload FROM file_facts")
                )
            )
        with patch.object(stata_analyzer, "registry_version", return_value=None):
            store.run(self.db, reconcile=True)
            self.assertEqual(
                query(self.db, "context", name="calc")["status"], "unavailable"
            )
        refresh(3, "sub/clean.do")

    @unittest.skipUnless(
        lineage.tracer_version() == "1.1.0"
        and stata_analyzer.registry_version() == "0.6.0",
        "needs Stata extras",
    )
    def test_manifest_replays_without_program_parsing(self):
        (self.root / "clean.do").write_bytes(b"gen welfare = labor + transfers")
        (self.root / "deflate.do").write_bytes(b"gen real_welfare = welfare / cpi")
        order = self.root / "manifest.json"
        first = b'{"version":1,"files":["clean.do","deflate.do"]}'
        order.write_bytes(first)
        store.run(self.db, self.root)

        def trace():
            return query(self.db, "trace", name="real_welfare")

        before = trace()
        self.assertEqual(before["external"], ["cpi", "labor", "transfers"])
        self.assertEqual(
            {r["input"] for r in before["lineage"] if r["variable"] == "real_welfare"},
            {"welfare", "cpi"},
        )
        order.write_bytes(b'{"version":1,"files":["deflate.do","clean.do"]}')
        with (
            patch.object(stata_analyzer, "statements", side_effect=AssertionError),
            patch.object(lineage, "project", wraps=lineage.project) as replay,
        ):
            store.run(self.db, reconcile=True)
            replay.assert_called_once()
        reordered = trace()
        self.assertEqual(reordered["external"], ["cpi"])
        self.assertEqual(
            [
                (v["input_version"], v["reason"])
                for v in reordered["lineage"]
                if v["input"] == "welfare"
            ],
            [(None, "unbound")],
        )
        self.compare("clean.do")
        order.write_bytes(b"{}")
        with self.assertRaises(Failure):
            store.run(self.db, reconcile=True)
        order.write_bytes(first)
        store.run(self.db, reconcile=True)
        self.assertEqual(trace(), before)
        self.compare("clean.do")

    @unittest.skipUnless(stata_analyzer.registry_version() == "0.6.0", "needs registry")
    def test_stata_version_damage_and_concurrent_edit(self):
        source = self.root / "demo.ado"
        other = self.root / "consumer.do"
        source.write_bytes(b"program define demo\nend")
        other.write_bytes(b"demo")
        store.run(self.db, self.root)
        before = query(self.db, "context", name="demo")
        versions = store.adapters.versions

        def updated(files):
            value = versions(files)
            value["stata"]["parser"] += 1
            return value

        with (
            patch.object(store.adapters, "versions", side_effect=updated),
            patch.object(
                stata_analyzer, "statements", wraps=stata_analyzer.statements
            ) as scan,
        ):
            self.assertEqual(query(self.db, "status")["status"], "stale")
            store.run(self.db, reconcile=True)
            self.assertEqual(scan.call_count, 2)
            self.compare("demo")
        store.run(self.db, reconcile=True)
        self.assertEqual(before, query(self.db, "context", name="demo"))
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE file_facts SET payload='[]' WHERE file='demo.ado'")
            db.commit()
        other.write_bytes(b"demo\ndemo")
        with patch.object(
            stata_analyzer, "statements", wraps=stata_analyzer.statements
        ) as scan:
            store.run(self.db, reconcile=True)
            self.assertEqual(scan.call_count, 2)
        self.compare("demo")
        original = other.read_bytes()
        before = query(self.db, "context", name="demo")
        other.write_bytes(b"unknown")
        scan = stata_analyzer.statements

        def modify(data):
            yield from scan(data)
            other.write_bytes(original)

        with (
            patch.object(stata_analyzer, "statements", side_effect=modify),
            self.assertRaises(Failure),
        ):
            store.run(self.db, reconcile=True)
        self.assertEqual(query(self.db, "context", name="demo"), before)
