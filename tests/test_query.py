import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from syndesmos import store


class QueryTests(unittest.TestCase):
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

    def test_pagination_cycles(self):
        self.assertEqual(self.cli("callees", "f")["callees"][0]["target"], "g")
        impact = self.cli("impact", "f", "--depth", "2")
        self.assertEqual([item["name"] for item in impact["impact"]], ["g", "h"])
        page = self.cli("callers", "g", "--limit", "1")
        self.assertEqual(page["next_offset"], 1)
        self.assertEqual(self.cli("callers", "g", "--offset", "1")["callers"][0]["caller"], "h")

    def test_mcp(self):
        with subprocess.Popen(
            [sys.executable, "-m", "syndesmos", "mcp", "--db", self.db],
            cwd=self.db.parent,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as proc:

            def rpc(method, **params):
                request = dict(jsonrpc="2.0", id=1, method=method, params=params)
                print(json.dumps(request), file=proc.stdin, flush=True)
                return json.loads(proc.stdout.readline())

            try:
                rpc("initialize", protocolVersion="2025-06-18")
                tools = rpc("tools/list")["result"]["tools"]
                self.assertEqual(
                    {t["name"] for t in tools},
                    {
                        "callers",
                        "callees",
                        "status",
                        "impact",
                        "trace",
                        "explain",
                        "runs",
                        "events",
                    },
                )
                for command in ("callers", "callees", "impact"):
                    result = rpc("tools/call", name=command, arguments={"name": "g"})["result"]
                    self.assertEqual(
                        json.loads(result["content"][0]["text"]), self.cli(command, "g")
                    )
                self.assertIn("error", rpc("tools/call", name="index", arguments={}))
                self.assertIn("error", rpc("tools/call", name="status", arguments={"db": "other"}))
                self.file.unlink()
                self.assertTrue(rpc("tools/call", name="status", arguments={})["result"]["isError"])
            finally:
                proc.stdin.close()
                proc.wait(timeout=10)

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
        self.assertEqual(unknown["diagnostics"], original[:2])
        self.assertIn("more_context", unknown)

    def test_next_offset_respects_the_schema_ceiling(self):
        from unittest.mock import patch

        from syndesmos.query import FIELDS, query

        self.file.write_text("def f():\n" + "    missing()\n" * 8, encoding="utf8")
        store.run(self.db, self.file.parent)
        with patch.dict(FIELDS["offset"], maximum=4):
            page = query(self.db, "status", limit=2, offset=2)
            self.assertEqual(page["next_offset"], 4)
            end = query(self.db, "status", limit=2, offset=4)
            self.assertNotIn("next_offset", end)
            self.assertTrue(end["truncated"])
            self.assertIn("offset", end["more_context"])
