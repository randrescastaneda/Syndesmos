import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from syndesmos import store


class QueryTests(unittest.TestCase):
    def test_context_scope_summary_and_separate_status_pages(self):
        from syndesmos.query import query

        root = self.db.parent / "maps"
        root.mkdir()
        peers = [root / str(i) for i in range(4)]
        for peer in peers:
            peer.mkdir()
            (peer / "source.py").write_bytes(b"def fn(): missing()\n")
        db = root / "db"
        projects = store.run(db, peers[0], projects=peers[1:])["projects"]
        selected = projects[-1]["id"]
        for name in ("fn", None):
            page = query(
                db, "context", project_id=selected, limit=1, **({"name": name} if name else {})
            )
            self.assertEqual(page["projects"][0]["id"], selected)
            self.assertEqual(page["returned"]["projects"], 1)
            self.assertEqual(page["omitted"]["projects"], 3)
            self.assertNotIn("next_offset", page)
            self.assertIn("status", page["more_context"])
            self.assertIn("projects", page["more_context"])
            if not name:
                self.assertEqual(page["omitted"]["diagnostics"], 4)
                self.assertIn("status", page["expand"])

    def test_context_impact_cap_is_distinct_from_later_pages(self):
        from syndesmos.query import query

        self.file.write_text(
            "def f(): pass\ndef via(): f()\n"
            + "".join(f"def g{i}(): via()\n" for i in range(1001)),
            encoding="utf8",
        )
        store.run(self.db, self.file.parent)
        for offset in (0, 900):
            page = query(self.db, "context", name="f", offset=offset, limit=100)
            self.assertTrue(page["truncated"])
            self.assertIn("impact", page["more_context"])
            self.assertIn("1000", page["more_context"])
            self.assertEqual(page["omitted"].get("impact", 0), 900 - offset)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name) / "project"
        root.mkdir()
        self.file = root / "file.py"
        self.file.write_bytes(b"def f(): g()\ndef g(): f()\ndef h(): g()")
        self.db = root.parent / "map"
        store.run(self.db, root)

    def cli(self, *args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-m", "syndesmos", *args, "--db", self.db, "--json"],
                cwd=self.db.parent,
            )
        )

    def test_focused_queries_and_complete_status(self):
        from syndesmos.query import query

        for count in (300, 600):
            self.file.write_bytes(
                b"def target(): pass\ndef a(): target()\ndef b(): target()\ndef other():\n"
                + b"    missing(); missing()\n" * (count // 2)
            )
            original = store.run(self.db, self.file.parent)["diagnostics"]
            self.assertEqual(len(original), count)
            result = self.cli("callers", "target")
            self.assertEqual([s["caller"] for s in result["callers"]], ["a", "b"])
            self.assertEqual(result["diagnostics"], [])
            self.assertLess(len(json.dumps(result).encode()), 2100)
            self.assertEqual(result["counts"]["unresolved"], count)
            self.assertIn("status", result["more_context"])
            self.assertNotIn("next_offset", result)
            for command, args in [
                ("callers", {"name": "target", "offset": 1}),
                ("callers", {"name": "a"}),
                ("callees", {"name": "a"}),
                ("impact", {"name": "target"}),
                ("symbols", {}),
                ("search", {"name": "target"}),
                ("context", {"name": "target"}),
                ("context", {}),
                ("graph", {"names": ["target"]}),
            ]:
                with self.subTest(command=command):
                    page = query(self.db, command, limit=1, **args)
                    self.assertEqual(page["status"], "ok")
                    self.assertEqual(page["diagnostics"], [])
                    self.assertEqual(page["snapshot"], result["snapshot"])
            warnings = []
            while True:
                page = query(self.db, "status", offset=len(warnings), limit=37)
                warnings.extend(page["diagnostics"])
                self.assertEqual(page["unresolved_by_reason"], {"unresolved target": count})
                if "next_offset" not in page:
                    break
                self.assertEqual(page["next_offset"], len(warnings))
            self.assertEqual(warnings, original)

    def test_context_pages_are_read_only_and_keep_lookup_failures(self):
        from syndesmos.query import query

        self.file.write_bytes(b"def repeated(): pass\ndef idle(): pass\n")
        for i in range(3):
            (self.file.parent / f"user{i}.py").write_bytes(b"def repeated(): pass\n")
        store.run(self.db, self.file.parent)
        before = self.db.read_bytes()
        overview = query(self.db, "context", limit=1)
        self.assertEqual(overview["omitted"]["overview"], 3)
        self.assertNotIn("@ID", overview["expand"])
        page = query(self.db, "context", name="repeated", limit=2)
        self.assertEqual(page["status"], "ambiguous")
        self.assertEqual(page["returned"]["matches"], 2)
        self.assertEqual(page["omitted"]["matches"], 2)
        self.assertIn("--offset 2", page["expand"])
        self.assertEqual(
            query(self.db, "context", name="@" + page["matches"][0]["id"])["status"], "ok"
        )
        self.assertEqual(
            query(self.db, "context", name="repeated", language="stata")["status"], "unknown"
        )
        idle = query(self.db, "context", name="idle")
        self.assertEqual(idle["returned"]["callers"], 0)
        self.assertNotIn("next_offset", idle)
        self.assertEqual(self.db.read_bytes(), before)

    def test_material_warnings_have_a_focused_route(self):
        self.file.write_bytes(
            b"def api(): pass\ndef use(api): api()\ndef outside(): [api() for i in a]\n"
            b"def unrelated(): missing()\n"
        )
        store.run(self.db, self.file.parent)
        for command, name, key in [
            ("callers", "api", "uncertain_callers"),
            ("impact", "api", "uncertain_callers"),
            ("callees", "outside", "diagnostics"),
        ]:
            page = self.cli(command, name)
            self.assertEqual(page[command], [])
            self.assertEqual(page["relevant_gaps"], {key: 1})
            self.assertIn("context", page["more_context"])
            context = self.cli("context", "@" + page["definition"]["id"])
            self.assertEqual(len(context[key]), 1)

    def test_resolved_only_filters_before_pagination(self):
        self.file.write_bytes(
            b"def g(): pass\ndef f():\n" + b"    external()\n" * 60 + b"    g(); g()\n"
        )
        store.run(self.db, self.file.parent)
        all_calls = self.cli("callees", "f", "--limit", "100")["callees"]
        self.assertEqual(len(all_calls), 62)
        page = self.cli("callees", "f", "--resolved-only", "--limit", "1")
        self.assertEqual(page["callees"], all_calls[-2:-1])
        self.assertEqual(page["next_offset"], 1)
        self.assertEqual(page["filtered"], 60)
        last = self.cli("callees", "f", "--resolved-only", "--limit", "1", "--offset", "1")
        self.assertNotIn("next_offset", last)
        self.assertEqual(last["callees"], all_calls[-1:])

    def test_pagination_cycles(self):
        self.assertEqual(self.cli("callees", "f")["callees"][0]["target"], "g")
        impact = self.cli("impact", "f", "--depth", "2")
        self.assertEqual([item["name"] for item in impact["impact"]], ["g", "h"])
        page = self.cli("callers", "g", "--limit", "1")
        self.assertEqual(page["next_offset"], 1)
        self.assertEqual(self.cli("callers", "g", "--offset", "1")["callers"][0]["caller"], "h")

    def test_error_keeps_diagnostics(self):
        from syndesmos.query import query

        self.assertTrue(query(self.db.parent / "missing", "status", offset=2)["diagnostics"])

    def test_diagnostics_stay_bounded_on_late_pages_and_unknown_names(self):
        from syndesmos.query import query

        self.file.write_text("def f():\n" + "    missing()\n" * 120, encoding="utf8")
        original = store.run(self.db, self.file.parent)["diagnostics"]
        self.assertEqual(len(original), 120)
        late = query(self.db, "status", offset=110, limit=6)
        self.assertEqual(late["diagnostics"], original[110:116])
        self.assertEqual(late["next_offset"], 116)
        unknown = query(self.db, "callers", name="absent", limit=2, offset=10)
        self.assertEqual(unknown["status"], "unknown")
        self.assertEqual(unknown["diagnostics"], [])
        self.assertIn("more_context", unknown)

    def test_next_offset_respects_the_ceiling(self):
        from unittest.mock import patch

        from syndesmos.query import BOUNDS, query

        self.file.write_text("def f():\n" + "    missing()\n" * 8, encoding="utf8")
        store.run(self.db, self.file.parent)
        with patch.dict(BOUNDS, offset=(0, 4)):
            page = query(self.db, "status", limit=2, offset=2)
            self.assertEqual(page["next_offset"], 4)
            end = query(self.db, "status", limit=2, offset=4)
            self.assertNotIn("next_offset", end)
            self.assertTrue(end["truncated"])
            self.assertIn("offset", end["more_context"])
