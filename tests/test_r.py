import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from syndesmos import store
from syndesmos.sources import Failure

FIXTURE = Path(__file__).resolve().parents[1] / "examples/r"


class RTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.a, self.b = base / "survey", base / "prices"
        self.db = base / "map"
        for path in (self.a, self.b):
            shutil.copytree(FIXTURE / path.name, path)

    def build(self):
        return store.run(self.db, self.a, projects=[self.b])

    def test_unavailable(self):
        with patch("shutil.which", return_value=None):
            self.assertTrue(self.build()["diagnostics"])
            self.assertEqual(
                store.run(self.db, name="deflate", language="r")["status"], "unavailable"
            )

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_explicit_internal_package_calls(self):
        (self.b / "NAMESPACE").write_bytes(b"")
        (self.a / "R/report.R").write_bytes(
            b"report <- function() {\n"
            b"  prices:::deflate(1, 2)\n"
            b"  prices::deflate(1, 2)\n"
            b"  absent:::deflate(1, 2)\n"
            b"  prices:::missing(1)\n"
            b"}\n"
        )
        self.build()
        sites = store.run(self.db, name="deflate")["callers"]
        self.assertEqual([(s["caller"], s["line"]) for s in sites], [("report", 2)])

        def reasons():
            rows = store.run(self.db, name="report", direction="callees")["callees"]
            return {r["line"]: r["reason"] for r in rows}

        self.assertEqual(
            reasons(),
            {2: "", 3: "target not exported", 4: "external package", 5: "unresolved target"},
        )
        (self.b / "NAMESPACE").write_bytes(b"export(deflate)\n")
        store.run(self.db, reconcile=True)
        self.assertEqual([s["line"] for s in store.run(self.db, name="deflate")["callers"]], [2, 3])
        duplicate = self.b.with_name("duplicate")
        shutil.copytree(self.b, duplicate)
        self.db = self.db.with_name("duplicate-map")
        store.run(self.db, self.a, projects=[self.b, duplicate])
        self.assertEqual(reasons()[2], "ambiguous package")

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_base_only_startup(self):
        with patch.dict(os.environ, R_DEFAULT_PACKAGES="NULL"):
            self.build()
            sites = store.run(self.db, name="deflate")["callers"]
            self.assertEqual([(s["caller"], s["line"]) for s in sites], [("report", 4)])
            self.assertEqual(os.environ["R_DEFAULT_PACKAGES"], "NULL")

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_r(self):
        self.build()
        sites = store.run(self.db, name="deflate")["callers"]
        self.assertEqual([(s["caller"], s["line"]) for s in sites], [("report", 4)])
        (self.b / "NAMESPACE").write_bytes(b"")
        self.assertEqual(store.run(self.db)["status"], "stale")
        self.build()
        self.assertEqual(store.run(self.db, name="deflate")["callers"], [])
        (self.b / "NAMESPACE").write_bytes(b"export(deflate)\n")
        (self.a / "NAMESPACE").write_bytes(b"importFrom(prices, deflate)\n")
        file = self.a / "R/test.R"
        file.write_bytes(b'stop("never evaluated")\nsecond <- function() deflate(1,2)\n')
        self.build()
        self.assertEqual(len(store.run(self.db, name="deflate")["callers"]), 2)
        file.write_bytes(b"broken <- function(")
        with self.assertRaises(Failure):
            self.build()
        self.assertEqual(store.run(self.db)["status"], "stale")

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_import_and_shadowing(self):
        (self.a / "NAMESPACE").write_bytes(b"import(prices)\n")
        (self.a / "R/report.R").write_bytes(
            b"report <- function() deflate(1, 2)\n"
            b"shadow <- function(deflate) deflate(1, 2)\n"
            b"outer <- function() { inner <- function() prices::deflate(1, 2) }\n"
        )
        self.build()
        sites = store.run(self.db, name="deflate")["callers"]
        self.assertEqual([s["caller"] for s in sites], ["report"])

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_local_bindings_and_redaction(self):
        (self.a / "R/report.R").write_text(
            "f <- function() 1\n"
            "shadow <- function() { f <- function() 2; f() }\n"
            "valid <- function() { h <- function(f) 2; f() }\n"
            "`non standard` <- function() 1\n"
            "other <- function() `another name`()\n",
            encoding="utf8",
        )
        self.build()
        sites = store.run(self.db, name="f")["callers"]
        self.assertEqual([s["caller"] for s in sites], ["valid"])
        self.assertEqual(store.run(self.db, name="-")["status"], "unknown")

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_package_ignores_test_doubles(self):
        (self.b / "tests").mkdir()
        (self.b / "tests/mock.R").write_bytes(b"deflate <- function() 2")
        self.build()
        self.assertEqual(store.run(self.db, name="deflate")["status"], "ok")


class RuntimeProbe(unittest.TestCase):
    def test_version_check_loads_only_base_r(self):
        from syndesmos.r_analyzer import runtime

        with patch("subprocess.check_output", return_value="4.5.0") as invoke:
            self.assertTrue(runtime("test-Rscript", 0).endswith("-4.5.0"))
            self.assertEqual(invoke.call_args.kwargs["env"]["R_DEFAULT_PACKAGES"], "NULL")
