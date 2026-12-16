"""Offline checks for the optional public project comparison."""

import subprocess
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import audit
from syndesmos import store


class Audit(unittest.TestCase):
    def test_inventory(self):
        sites = list(audit.reference())
        self.assertEqual(len(sites), 93)
        self.assertEqual(len(set(sites)), 93)
        self.assertEqual(
            Counter(site.group for site in sites),
            {"pip": 53, "reverse": 3, "stata": 10, "python": 27},
        )
        all_found = [{**site._asdict(), "status": "resolved"} for site in sites]
        nested = next(
            r for r in all_found if r["file"] == "tests/test_derivation_evidence.py"
        )
        nested["actual"] = (None, None, None, None, "", "inspect_example")
        with self.assertRaisesRegex(ValueError, "owner"):
            audit.require_progress(all_found)
        nested["actual"] = (*nested["actual"][:-1], "inspect_example.<locals>.inspect")
        audit.require_progress(all_found)
        stata = next(r for r in all_found if r["group"] == "stata")
        stata["status"] = "missing"
        with self.assertRaisesRegex(ValueError, "Regression"):
            audit.require_progress(all_found)
        stata["status"] = "resolved"
        imported = next(r for r in all_found if r["file"] == "tests/test_trace.py")
        nested["status"] = "uncertain"
        audit.require_progress(all_found)
        for row, state in ((imported, "uncertain"), (nested, "missing")):
            old = row["status"]
            row["status"] = state
            with self.assertRaisesRegex(ValueError, "Regression"):
                audit.require_progress(all_found)
            row["status"] = old
        all_found[0]["status"] = "uncertain"
        with self.assertRaisesRegex(ValueError, "Regression"):
            audit.require_progress(all_found)
        with self.assertRaisesRegex(ValueError, "missing"):
            audit.require_progress(all_found[1:])

    def test_evidence_and_duplicates(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "example"
            root.mkdir()
            path = root / "file.py"
            db = root.parent / "map"
            path.write_bytes(
                b"def f(): pass\ndef use(): f(); f()\ndef unsure(f): f()\n\ndef other(f): f()\n"
            )
            store.run(db, root)
            expected = [
                audit.Site(
                    "example", "example", "file.py", n, "example", "f", "file.py", 1
                )
                for n in (2, 3, 4)
            ]
            results = audit.classify(db, expected)
            self.assertEqual(
                Counter(item["status"] for item in results),
                {"resolved": 1, "extra": 1, "uncertain": 1, "missing": 1},
            )
            self.assertEqual(
                audit.classify(db, [expected[0]._replace(target_line=7)])[0]["status"],
                "wrong-target",
            )
            audit.check_queries(db, ["f"])
            audit.check_candidates(db, "f")
            audit.check_graph(db, "f")
            with self.assertRaises(ValueError):
                audit.require_progress(results)

    def test_reject_inaccurate_output(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "example"
            root.mkdir()
            db = root.parent / "map"
            (root / "file.py").write_bytes(
                b"def f(): pass\ndef use(): f()\ndef maybe(f): f()\n"
            )
            store.run(db, root)
            for cmd, field, check in (
                ("callers", "file", lambda: audit.check_queries(db, ["f"])),
                ("callers", "target", lambda: audit.check_queries(db, ["f"])),
                ("context", "caller", lambda: audit.check_candidates(db, "f")),
                ("graph", "node", lambda: audit.check_graph(db, "f")),
                ("graph", "warning", lambda: audit.check_graph(db, "f")),
                ("graph", "label", lambda: audit.check_graph(db, "f")),
            ):
                page = audit.cli(
                    db,
                    cmd,
                    "f",
                    *(
                        ["--direction", "upstream", "--depth", "1"]
                        if cmd == "graph"
                        else []
                    ),
                )
                if field == "file":
                    page["definition"]["file"] = "wrong.py"
                elif field == "target":
                    page["callers"][0]["target"] = "wrong"
                elif field == "caller":
                    page["uncertain_callers"][0]["caller"] = "wrong"
                elif field == "node":
                    page["nodes"][0]["unresolved"] = 999
                elif field == "warning":
                    page["counts"]["unresolved"] = 999
                else:
                    page["mermaid"] = page["mermaid"].replace("file.py", "wrong.py")
                with (
                    self.subTest(field=field),
                    patch.object(audit, "cli", return_value=page),
                    self.assertRaisesRegex(
                        ValueError, "Definition|Caller|candidate|node warnings|Diagram"
                    ),
                ):
                    check()

    def test_untracked_file_with_custom_git_status(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args):
                return (
                    subprocess.check_output(["git", "-C", root, *args]).strip().decode()
                )

            git("init", "-q")
            (root / "sample.py").touch()
            git("add", "sample.py")
            git(
                "-c",
                "user.name=Tester",
                "-c",
                "user.email=test@example.org",
                "commit",
                "--no-gpg-sign",
                "--allow-empty",
                "-qm",
                "example",
            )
            rev = git("rev-parse", "HEAD")
            git("config", "status.showUntrackedFiles", "no")
            audit.check_pin(root, rev)
            git("update-index", "--assume-unchanged", "sample.py")
            (root / "sample.py").write_bytes(b"other")
            with self.assertRaisesRegex(ValueError, "clean"):
                audit.check_pin(root, rev)
            (root / "sample.py").write_bytes(b"")
            git("update-index", "--no-assume-unchanged", "sample.py")
            audit.check_pin(root, rev)
            (root / "extra.py").touch()
            with self.assertRaisesRegex(ValueError, "clean"):
                audit.check_pin(root, rev)

    def test_change_and_rebuild(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "example"
            root.mkdir()
            db = root.parent / "map"
            (root / "file.py").write_bytes(b"def f(): pass\n")
            store.run(db, root)
            result = audit.edit(root, db, "file.py", "f", "def audit_probe(): f()")
            self.assertEqual(result["parses"], 1)
            self.assertEqual(result["modified"], "file.py")
            with self.assertRaisesRegex(ValueError, "caller"):
                audit.edit(root, db, "file.py", "f", "def unrelated(): pass")
