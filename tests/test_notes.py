import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from syndesmos import store
from syndesmos.mcp import dispatch


class Notes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "sample project"
        self.root.mkdir()
        self.db = self.base / "db"
        self.source = self.root / "survey.py"
        self.source.write_bytes(b"def report(): pass\n")
        self.doc = self.root / "assumptions.md"
        self.doc.write_bytes(b"CPI can be missing. PRIVATE_BODY")
        self.initial = store.run(self.db, self.root)

    def cli(self, *args, status="ok"):
        result = subprocess.run(
            [sys.executable, "-m", "syndesmos", *args, "--db", self.db, "--json"],
            text=True,
            capture_output=True,
            cwd=self.base,
            timeout=10,
        )
        self.assertEqual(result.stderr, "")
        data = json.loads(result.stdout)
        self.assertEqual(data["status"], status, data)
        self.assertEqual(result.returncode == 0, status == "ok")
        return data

    def draft(self, subject, *args):
        return self.cli(
            "note", subject, "--author", "assistant", "--claim", "CPI can be missing.", *args
        )["note"]["id"]

    def approve(self, note):
        return self.cli("review", str(note), "--reviewer", "Analyst")["note"]

    def test_review_history_and_dependencies(self):
        a = self.draft("cpi", "--kind", "assumption", "--evidence", self.doc.name)
        approved = self.approve(a)
        self.assertEqual(approved["author_type"], "agent")
        self.assertEqual(approved["reviewer"], "Analyst")
        self.assertEqual(approved["state"], "reviewed")
        b = self.draft("report", "--depends-on", str(a), "--evidence", self.source.name)
        self.approve(b)
        c = self.draft("workflow", "--depends-on", str(b))
        self.approve(c)
        proposal = self.cli(
            "note",
            "cpi",
            "--author",
            "researcher",
            "--author-type",
            "human",
            "--kind",
            "assumption",
            "--claim",
            "CPI is required.",
            "--evidence",
            self.doc.name,
            "--replaces",
            str(a),
        )["note"]
        self.assertEqual(proposal["state"], "draft")
        self.assertEqual(self.cli("explain", "report")["notes"][0]["state"], "reviewed")
        self.approve(proposal["id"])
        old = self.cli("explain", "cpi")["notes"]
        self.assertEqual([n["state"] for n in old], ["reviewed", "superseded"])
        self.assertEqual(old[1]["claim"], approved["claim"])
        for subject in ["report", "workflow"]:
            response = self.cli("explain", subject)
            self.assertEqual(response["notes"][0]["state"], "needs_review")
            tool = dispatch(
                self.db, "tools/call", {"name": "explain", "arguments": {"name": subject}}
            )
            self.assertEqual(json.loads(tool["content"][0]["text"]), response)

    def test_evidence_refresh_and_recovery(self):
        note = self.draft("report", "--evidence", self.source.name, "--evidence", self.doc.name)
        self.approve(note)
        self.source.write_bytes(b"break")
        self.cli("index", self.root, status="parse_error")
        self.cli("explain", "report", status="stale")
        self.source.write_bytes(b"def report(): return 1")
        self.cli("index", self.root)
        history = self.cli("explain", "report")["notes"]
        self.assertEqual(history[0]["state"], "needs_review")
        self.assertEqual(history[0]["snapshot"], self.initial["snapshot"])
        self.assertFalse(b"PRIVATE_BODY" in self.db.read_bytes())
        draft = self.draft("new", "--evidence", self.doc.name)
        self.doc.unlink()
        self.cli("review", str(draft), "--reviewer", "Analyst", status="stale_evidence")

    def test_reject_invalid_inputs(self):
        (self.root / "secrets.py").write_bytes(b"private")
        (self.root / "alias.md").symlink_to(self.doc)
        for path in ["../outside.md", "alias.md", "secrets.py", "not-found.md", str(self.doc)]:
            self.cli(
                "note",
                "report",
                "--author",
                "bot",
                "--claim",
                "bad",
                "--evidence",
                path,
                status="invalid_evidence",
            )
        self.cli("explain", "report", status="unknown")
        with self.assertRaises(ValueError):
            dispatch(self.db, "tools/call", {"name": "review", "arguments": {}})

    def test_competing_revisions_and_hook_notice(self):
        from syndesmos.hooks import handle

        a = self.draft("cpi", "--evidence", self.doc.name)
        self.approve(a)
        first = self.draft("cpi", "--evidence", self.doc.name, "--replaces", str(a))
        second = self.draft("cpi", "--evidence", self.doc.name, "--replaces", str(a))
        self.approve(first)
        self.cli("review", str(second), "--reviewer", "Reviewer", status="conflict")
        self.doc.write_text("New assumption.", encoding="utf8")
        notice = handle(self.db.resolve(), dict(cwd=str(self.root), hook_event_name="Stop"))
        self.assertIn("review", notice["systemMessage"])
        self.assertNotIn("CPI", str(notice))
