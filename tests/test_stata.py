import shutil
import sqlite3
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from syndesmos import store
from syndesmos.query import query
from syndesmos.sources import Failure

REGISTRY = find_spec("stata_registry")
TRACER = find_spec("do2screen")
FIXTURE = Path(__file__).resolve().parents[1] / "examples/stata"


class StataTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.root, self.db = base / "stata", base / "db"
        shutil.copytree(FIXTURE, self.root)

    def test_missing_registry(self):
        with patch("syndesmos.stata_analyzer.registry_version", return_value=None):
            store.run(self.db, self.root)
            self.assertEqual(store.run(self.db, name="price_check")["status"], "unavailable")

    @unittest.skipUnless(REGISTRY, "needs registry")
    def test_programs(self):
        result = store.run(self.db, self.root)
        calls = store.run(self.db, name="price_check")["callers"]
        self.assertEqual([(c["caller"], c["line"]) for c in calls], [("price_report", 2)])
        self.assertEqual(
            store.run(self.db, name="price_report")["callers"][0]["caller"], "driver.do"
        )
        self.assertIn(("dynamic.do", 2), [(d["file"], d["line"]) for d in result["diagnostics"]])
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        edges = store.run(self.db, name="driver.do", direction="callees")["callees"]
        self.assertEqual([s["kind"] for s in edges], ["EXECUTES_FILE", "EXECUTES_FILE", "CALLS"])
        self.assertEqual(
            db.execute(
                "SELECT spelling FROM sites WHERE kind='EXECUTES_FILE' AND target IS NOT NULL ORDER BY line"
            ).fetchall(),
            [("clean.do",), ("deflate.do",)],
        )
        impact = store.run(self.db, name="clean.do", direction="impact")["impact"]
        self.assertEqual([(s["name"], s["kind"]) for s in impact], [("driver.do", "EXECUTES_FILE")])
        (self.root / "clean.do").unlink()
        self.assertEqual(store.run(self.db)["status"], "stale")

    @unittest.skipUnless(REGISTRY and TRACER, "needs do2screen and registry")
    def test_group_without_declared_order(self):
        peer = self.root.parent / "unordered"
        peer.mkdir()
        (peer / "clean.do").write_bytes(b"gen real_welfare = other")
        store.run(self.db, self.root, projects=[peer])
        for arguments in (dict(direction="status"), dict(trace="real_welfare")):
            result = store.run(self.db, **arguments)
            projects = {p["label"]: p for p in result["projects"]}
            self.assertIn("manifest.json", projects["unordered"]["missing"])
            self.assertIn("manifest.json", result["missing"])
        self.assertEqual({r["project_id"] for r in result["lineage"]}, {projects["stata"]["id"]})

    @unittest.skipUnless(REGISTRY and TRACER, "needs do2screen and registry")
    def test_lineage(self):
        store.run(self.db, self.root)
        result = store.run(self.db, trace="real_welfare")
        self.assertEqual(result["external"], ["cpi", "labor", "transfers"])
        self.assertEqual(
            {(r["file"], r["variable"]) for r in result["lineage"]},
            {("clean.do", "welfare"), ("deflate.do", "real_welfare")},
        )
        (self.root / "clean.do").write_bytes(
            b"gen welfare = labor\nreplace welfare = welfare + extra\n"
        )
        store.run(self.db, self.root)
        result = store.run(self.db, trace="real_welfare")
        self.assertEqual(result["external"], ["cpi", "extra", "labor"])
        self.assertEqual(len(result["lineage"]), 5)
        (self.root / "deflate.do").write_bytes(
            b"use other, clear\ngen real_welfare = welfare / cpi\n"
        )
        store.run(self.db, self.root)
        result = store.run(self.db, trace="real_welfare")
        self.assertEqual(result["external"], ["cpi", "welfare"])
        (self.root / "manifest.json").write_bytes(b'{"version":1,"files":["../private.do"]}')
        with self.assertRaises(Failure):
            store.run(self.db, self.root)
        self.assertEqual(store.run(self.db)["status"], "stale")

    @unittest.skipUnless(REGISTRY and TRACER, "needs do2screen and registry")
    def test_repeated_includes(self):
        (self.root / "manifest.json").write_bytes(b'{"version":1,"files":["driver.do"]}')
        (self.root / "driver.do").write_bytes(b"gen x=a\ndo clean.do\ndo clean.do\ngen z=x\n")
        (self.root / "clean.do").write_bytes(b"replace x=x+b\n")
        store.run(self.db, self.root)
        trace = store.run(self.db, trace="z")
        self.assertEqual(trace["external"], ["a", "b"])
        self.assertEqual(
            [r["input_version"] for r in trace["lineage"] if r["input"] == "x"], [1, 2, 3]
        )

        graph = query(self.db, "graph", names=["z"])
        versions = [n for n in graph["nodes"] if n["name"] == "x"]
        self.assertEqual(sorted(n["version"] for n in versions), [1, 2, 3])
        self.assertIn("x v2", graph["mermaid"])
        self.assertIn("x v3", graph["mermaid"])
        self.assertIn("graph", query(self.db, "search", name="x")["expand"])

    @unittest.skipUnless(REGISTRY, "needs registry")
    def test_mixed_project_graph(self):
        (self.root/"DESCRIPTION").write_bytes(b"Package: prices")
        (self.root/"mixed.R").write_bytes(b"f <- function() 1")
        store.run(self.db,self.root)
        graph = query(self.db, "graph", names=["dynamic.do"])
        gaps = query(self.db, "context", name="dynamic.do", limit=100)["diagnostics"]
        self.assertTrue(any("dynamic" in item["reason"] for item in gaps))
        self.assertEqual(graph["nodes"][0]["unresolved"], len(gaps))
        self.assertEqual(graph["nodes"][0]["qualified_name"], "dynamic.do")
        program = query(self.db, "context", name="price_report")["definition"]
        self.assertEqual(program["qualified_name"], "price_report.ado.price_report")

    @unittest.skipUnless(REGISTRY and TRACER, "needs do2screen and registry")
    def test_ignore_comment_body(self):
        (self.root / "clean.do").write_bytes(b"/*\ngen welfare = hidden\n*/\ngen welfare = labor\n")
        store.run(self.db, self.root)
        self.assertNotIn(b"hidden", self.db.read_bytes())
        self.assertEqual(store.run(self.db, trace="real_welfare")["external"], ["cpi", "labor"])

    @unittest.skipUnless(REGISTRY and TRACER, "needs do2screen and registry")
    def test_program_bodies_and_prefixes(self):
        for code in (
            b"program define p\ngen welfare = hidden\nend\n",
            b"gen welfare = hidden\nquietly use other, clear\n",
        ):
            with self.subTest(code=code):
                (self.root / "clean.do").write_bytes(code)
                store.run(self.db, self.root)
                self.assertEqual(
                    store.run(self.db, trace="real_welfare")["external"], ["cpi", "welfare"]
                )

    @unittest.skipUnless(REGISTRY, "needs registry")
    def test_excluded_driver(self):
        (self.root / "driver.do").write_bytes(b'do "secrets/invoice.do"\ndo credentials.do')
        store.run(self.db, self.root)
        sites = store.run(self.db, name="driver.do", direction="callees")
        self.assertFalse(sites["callees"])
        for spelling in ("credentials.do", "invoice.do"):
            self.assertNotIn(spelling, str(sites))
            self.assertFalse(spelling.encode() in self.db.read_bytes())
        self.assertEqual(store.run(self.db, name="clean.do", direction="impact")["impact"], [])


class BrokenDependencies(unittest.TestCase):
    def test_installed_metadata_without_importable_packages(self):
        from syndesmos import adapters, setup_checks

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("sys.modules", {"stata_registry": None, "do2screen": None}),
            patch("syndesmos.stata_analyzer.version", return_value="0.6.0"),
            patch("syndesmos.lineage.version", return_value="1.1.0"),
        ):
            db = Path(tmp) / "db"
            info = setup_checks.doctor(db, explicit=False)
            self.assertIn("setup_agent.py install --stata", info["optional"]["stata"])
            tools = adapters.versions(["file.do", "manifest.json"])
            self.assertIsNone(tools["stata"]["registry"])
            self.assertIsNone(tools["lineage"])
            result = store.run(db, FIXTURE)
            self.assertEqual(result["projects"][0]["missing"], ["lineage", "stata"])
