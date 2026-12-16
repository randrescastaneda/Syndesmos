import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from syndesmos import store
from syndesmos.query import query
from syndesmos.sources import Failure

FIXTURE = Path(__file__).resolve().parents[1] / "examples/r"


class RTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_standalone_and_grouped_callers(self):
        (self.a / "NAMESPACE").write_bytes(b"export(report)\n")
        (self.b / "R/reverse.R").write_bytes(b"back <- function() surveyfixture::report(1,2)\n")
        (self.b / "R/other.R").write_bytes(b"other <- function() elsewhere::deflate(1,2)\n")
        single = self.db.with_name("standalone")
        store.run(single, self.b)
        self.assertEqual(store.run(single, name="deflate")["callers"], [])
        self.build()
        self.assertEqual(store.run(self.db, name="report")["callers"][0]["caller"], "back")
        for exported in (True, False, True):
            (self.b / "NAMESPACE").write_bytes(b"export(deflate)\n" if exported else b"")
            store.run(self.db, reconcile=True)
            page = query(self.db, "context", name="deflate")
            fresh = self.db.with_name("rebuilt")
            fresh.unlink(missing_ok=True)
            store.run(fresh, self.a, projects=[self.b])
            self.assertEqual(page, query(fresh, "context", name="deflate"))
            self.assertEqual(len(page["callers"]), int(exported))
            self.assertEqual(len(page["uncertain_callers"]), int(not exported))
            if not exported:
                item = page["uncertain_callers"][0]
                self.assertEqual(
                    (item["file"], item["line"], item["reason"]),
                    ("R/report.R", 4, "target not exported"),
                )
                self.assertNotEqual(item["project_id"], page["definition"]["project_id"])
                self.assertEqual(
                    query(self.db, "callers", name="deflate")["relevant_gaps"]["uncertain_callers"],
                    1,
                )

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_ambiguous_package_candidates_have_exact_scope(self):
        peers = [self.b]
        for package in ("alternative", "unrelated"):
            peer = self.b.with_name(package)
            shutil.copytree(self.b, peer)
            (peer / "DESCRIPTION").write_text("Package: " + package + "\n", encoding="utf8")
            peers.append(peer)
        (self.a / "R/report.R").write_bytes(b"report <- function(x) deflate(x, 1)\n")
        for directive in (
            "importFrom(prices,deflate)\nimportFrom(alternative,deflate)",
            "import(prices)\nimport(alternative)",
        ):
            (self.a / "NAMESPACE").write_text(directive, encoding="utf8")
            store.run(self.db, self.a, projects=peers)
            matches = query(self.db, "context", name="deflate")["matches"]
            self.assertEqual(len(matches), 3)
            for match in matches:
                page = query(self.db, "context", name="@" + match["id"])
                self.assertFalse(page["callers"])
                wanted = (
                    [] if match["qualified_name"] == "unrelated.deflate" else ["ambiguous import"]
                )
                self.assertEqual([row["reason"] for row in page["uncertain_callers"]], wanted)
            self.assertEqual(len(query(self.db, "callees", name="report")["callees"]), 1)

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
    def test_base_name_after_import_resolution(self):
        (self.a / "NAMESPACE").write_bytes(b"import(prices)\nimportFrom(base,c)\n")
        (self.a / "R/report.R").write_bytes(
            b"report <- function(x) list(base::length(x), c(x), max(x), foreign::min(x))\n"
        )
        (self.b / "R/max.R").write_bytes(b"max <- function(x) 1\n")
        self.build()
        for exported in (False, True, False):
            (self.b / "NAMESPACE").write_bytes(b"export(max)\n" if exported else b"")
            store.run(self.db, reconcile=True)
            reasons = store.run(self.db, direction="status")["unresolved_by_reason"]
            self.assertEqual(reasons["base R name"], 3 if exported else 4)
            self.assertEqual(reasons["external package"], 1)
            self.assertEqual(len(store.run(self.db, name="max")["callers"]), int(exported))

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_status_distinguishes_base_names_without_hiding_local_calls(self):
        (self.a / "R/report.R").write_bytes(
            b"length <- function(x) 1\n"
            b"report <- function(x) list(length(x), c(x), max(x), unknown(), obj$fn())\n"
        )
        self.build()
        status = store.run(self.db, direction="status")
        reasons = status["unresolved_by_reason"]
        self.assertEqual(sum(reasons.values()), status["counts"]["unresolved"])
        self.assertEqual(reasons["base R name"], 3)
        self.assertEqual(reasons["unsupported R dispatch"], 1)
        self.assertEqual(reasons["unresolved target"], 1)
        self.assertEqual(
            [r["caller"] for r in store.run(self.db, name="length")["callers"]], ["report"]
        )

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_quoted_namespace_calls_are_not_confirmed(self):
        (self.a / "R/report.R").write_bytes(
            b"report <- function() {\n"
            b"  quote(nested(prices:::deflate(1, 2)))\n"
            b"  expression(prices::deflate(1, 2))\n"
            b"  prices:::deflate(1, 2)\n"
            b"}\n"
        )
        self.build()
        self.assertEqual([r["line"] for r in store.run(self.db, name="deflate")["callers"]], [4])
        rows = store.run(self.db, name="report", direction="callees")["callees"]
        self.assertEqual(
            [
                r["line"]
                for r in rows
                if r["target"] == "deflate" and r["reason"] == "quoted R expression"
            ],
            [2, 3],
        )

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_pipeline_driver_bindings_and_unsupported_forms(self):
        root = self.a.parent / "pipeline"
        root.mkdir()
        (root / "steps.R").write_bytes(
            b"work <- function(x) x\ntargets::tar_target(first, work(1))\n"
        )
        driver = root / "_targets.R"
        driver.write_bytes(
            b'source("./steps.R")\ntar_target <- other\n'
            b"list(tar_target(fake, work(1)), targets::tar_target(real, work(first), pattern = map(first)))\n"
            b"list(targets::tar_target(x, substitute(work(first))), targets::tar_target(y, bquote(work(first))), targets::tar_target(z, alist(work(first))))\n"
            b"list(tar_target(not_recognized, work(first))) + other()\n"
        )
        result = store.run(self.db, root)
        self.assertEqual(
            sorted(s["caller"] for s in store.run(self.db, name="work")["callers"]),
            ["first", "real"],
        )
        warnings = {(r["line"], r["reason"]) for r in result["diagnostics"]}
        self.assertIn((3, "unsupported targets pattern"), warnings)
        self.assertIn((5, "unsupported targets wrapper"), warnings)

    def test_unsupported_short_function_in_command(self):
        from syndesmos import r_targets
        from syndesmos.model import Analysis

        result = Analysis()
        tokens = [
            (1, i, kind, text)
            for i, (kind, text) in enumerate(
                [
                    ("SYMBOL_FUNCTION_CALL", "tar_target"),
                    ("'('", "-"),
                    ("SYMBOL", "a"),
                    ("','", "-"),
                    ("'\\\\'", "1:28"),
                    ("'('", "-"),
                    ("SYMBOL_FORMALS", "x"),
                    ("')'", "-"),
                    ("SYMBOL", "x"),
                    ("')'", "-"),
                ]
            )
        ]
        self.assertEqual(list(r_targets.declarations(tokens, "_targets.R", result, set())), [])
        self.assertEqual(result.diagnostics[0]["reason"], "unsupported targets declaration")

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_targets_package_and_shadowing(self):
        (self.b / "_targets.R").write_bytes(
            b"list(tar_target(ordinary, deflate(1, 2)), targets::tar_target(real, deflate(1, 2)))"
        )
        driver = self.b / "_targets.R"
        driver.write_bytes(b"tar_target <- function(name, command) NULL\n" + driver.read_bytes())
        store.run(self.db, self.b)
        result = store.run(self.db, name="deflate")
        self.assertEqual([s["caller"] for s in result["callers"]], ["real"])

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_targets_sources_and_unsupported_commands(self):
        root = self.a.parent / "pipeline"
        root.mkdir()
        (root / "steps.R").write_bytes(
            b"work <- function(x) x\nstages <- list(tar_target(imported, work(1)))\n"
        )
        (root / "other.R").write_bytes(b"tar_target(unrelated, work(1))\n")
        driver = root / "_targets.R"
        driver.write_bytes(
            b'source("steps.R")\n'
            b"list(tar_target(final, work(nested(imported, 2))),\n"
            b"     tar_target(dynamic(), work(1)),\n"
            b"     tar_target(example, quote(work(1))),\n"
            b"     tar_map(values, tar_target(generated, work(1))),\n"
            b"     other::tar_target(wrong, work(1)))\n"
        )
        store.run(self.db, root)
        self.assertEqual(
            sorted(s["caller"] for s in store.run(self.db, name="work")["callers"]),
            ["final", "imported"],
        )
        self.assertEqual(store.run(self.db, name="imported")["callers"], [])
        impact = store.run(self.db, name="imported", direction="impact")["impact"]
        self.assertEqual([(s["name"], s["kind"]) for s in impact], [("final", "DEPENDS_ON")])
        self.assertIn(
            "unsupported targets declaration",
            {r["reason"] for r in store.run(self.db, direction="status")["diagnostics"]},
        )
        driver.write_bytes(b"list(tar_target(invalid, work(1))")
        with self.assertRaises(Failure):
            store.run(self.db, reconcile=True)
        self.assertEqual(store.run(self.db, name="work")["status"], "stale")

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript unavailable")
    def test_targets_pipeline(self):
        root = self.a.parent / "pipeline"
        (root / "R").mkdir(parents=True)
        (root / "R/functions.R").write_bytes(
            b"load_raw <- function() 1\nclean_data <- function(raw) raw\n"
        )
        driver = root / "_targets.R"
        driver.write_bytes(
            b'library(targets)\nsource("R/functions.R")\n'
            b"list(\n  tar_target(raw, load_raw()),\n"
            b"  targets::tar_target(name = clean, command = clean_data(raw), format = other())\n)\n"
        )
        store.run(self.db, root)

        def callers(name):
            return [
                (s["caller"], s["file"], s["line"])
                for s in store.run(self.db, name=name)["callers"]
            ]

        self.assertEqual(callers("clean_data"), [("clean", "_targets.R", 5)])
        self.assertEqual(callers("load_raw"), [("raw", "_targets.R", 4)])
        self.assertEqual(
            [s["target"] for s in store.run(self.db, name="clean", direction="callees")["callees"]],
            ["clean_data"],
        )
        self.assertEqual(
            [s["name"] for s in store.run(self.db, name="load_raw", direction="impact")["impact"]],
            ["raw", "clean"],
        )
        driver.write_bytes(b"list(tar_target(fresh, clean_data(1)))\n")
        store.run(self.db, reconcile=True)
        self.assertEqual(callers("load_raw"), [])
        self.assertEqual(callers("clean_data"), [("fresh", "_targets.R", 1)])
        driver.unlink()
        store.run(self.db, reconcile=True)
        self.assertEqual(callers("clean_data"), [])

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
