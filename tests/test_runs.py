import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from syndesmos import store
from syndesmos.mcp import dispatch

ROOT = Path(__file__).resolve().parents[1]


class RunTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.db = self.base / "db"
        self.root = self.base / "project"
        self.root.mkdir()
        self.source = self.root / "survey.py"
        self.source.write_bytes((ROOT / "examples/python/survey.py").read_bytes())
        self.current = store.run(self.db, self.root)

    def cli(self, *args, status="ok"):
        proc = subprocess.run(
            [sys.executable, "-m", "syndesmos", *args, "--db", self.db, "--json"],
            cwd=self.base,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.stderr, "")
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], status, data)
        self.assertEqual(proc.returncode == 0, status == "ok")
        return data

    def submit(self, payload, status="ok"):
        path = self.base / "events.json"
        path.write_text(json.dumps(payload), encoding="utf8")
        return self.cli("import-run", path, status=status)

    def sample(self, label="present"):
        return dict(
            version=1,
            run_id=label,
            scenario="cpi-" + label,
            snapshot=self.current["snapshot"],
            coverage="partial",
            events=[
                dict(
                    sequence=i,
                    parent=1 if i > 1 else None,
                    file="survey.py",
                    language="python",
                    symbol=s,
                )
                for i, s in enumerate(["report", "total", "deflate"], 1)
            ],
        )

    def test_scenarios_and_history(self):
        self.submit(self.sample())
        absent = self.sample("absent")
        absent["events"].pop()
        self.submit(absent)
        self.submit(absent, status="duplicate_run")
        self.assertEqual(len(self.cli("runs")["runs"]), 2)
        self.assertEqual(self.cli("events", "absent")["run"]["coverage"], "partial")
        self.assertEqual(len(self.cli("events", "absent")["events"]), 2)
        present = self.cli("events", "present")
        self.assertEqual([e["symbol"] for e in present["events"]], ["report", "total", "deflate"])
        self.assertEqual([e["parent"] for e in present["events"]], [None, 1, 1])
        self.assertEqual(self.cli("callers", "deflate")["callers"][0]["origin"], "static")
        tool = dispatch(self.db, "tools/call", {"name": "events", "arguments": {"name": "present"}})
        self.assertEqual(json.loads(tool["content"][0]["text"]), present)
        self.source.write_bytes(b"def changed(): pass")
        store.run(self.db, self.root)
        old = self.cli("events", "present")
        self.assertTrue(old["run"]["outdated"])
        self.assertEqual(old["events"], present["events"])
        self.submit(self.sample("third"), status="snapshot_mismatch")

    def test_invalid_or_raw_event_rejected_atomically(self):
        for invalid in [
            dict(sequence=1),
            dict(parent=3),
            dict(parent=0),
            dict(parent=True),
            dict(arguments="RAW_MARKER"),
            dict(file="../x.py"),
            dict(symbol="unknown"),
        ]:
            payload = self.sample()
            payload["events"][-1].update(invalid)
            with self.subTest(invalid=invalid):
                data = self.submit(payload, status="invalid_run")
                self.assertNotIn("RAW_MARKER", str(data))
                self.assertEqual(self.cli("runs")["runs"], [])
        self.assertFalse(b"RAW_MARKER" in self.db.read_bytes())

    def test_language_evidence(self):
        import shutil
        from importlib.util import find_spec

        if not shutil.which("Rscript") or not find_spec("stata_registry"):
            self.skipTest("needs Rscript and Stata registry")
        self.db = self.base / "multilingual"
        examples = ROOT / "examples"
        roots = [examples / "r/survey", examples / "r/prices", examples / "stata"]
        index = store.run(self.db, self.root, projects=roots)
        payload = self.sample()
        payload["snapshot"] = index["snapshot"]
        payload["events"].extend(
            [
                dict(language="r", file="R/report.R", symbol="report", sequence=4, parent=None),
                dict(language="r", file="R/deflate.R", symbol="deflate", sequence=5, parent=4),
                dict(
                    language="stata",
                    file="price_report.ado",
                    symbol="price_report",
                    sequence=6,
                    parent=None,
                ),
                dict(
                    language="stata",
                    file="price_report.ado",
                    symbol="price_check",
                    sequence=7,
                    parent=6,
                ),
            ]
        )
        self.submit(payload)
        events = self.cli("events", "present", "--limit", "4", "--offset", "3")["events"]
        self.assertEqual([e["language"] for e in events], ["r", "r", "stata", "stata"])
        self.assertEqual([e["parent"] for e in events], [None, 4, None, 6])
        self.assertEqual(len({e["project_id"] for e in events}), 3)

    def test_ambiguous_members_and_repeated_calls(self):
        peer = self.base / "peer"
        peer.mkdir()
        (peer / "survey.py").write_bytes(self.source.read_bytes())
        self.db = self.base / "peers.sqlite"
        self.current = store.run(self.db, self.root, projects=[peer])
        data = self.sample()
        self.submit(data, status="invalid_run")
        project_id = self.current["projects"][0]["id"]
        for event in data["events"]:
            event["project_id"] = project_id
        data["events"].append(dict(data["events"][1], sequence=4))
        self.submit(data)
        observed = self.cli("events", "present")["events"]
        self.assertEqual(observed[1]["symbol_id"], observed[-1]["symbol_id"])
        self.assertEqual([e["sequence"] for e in observed], [1, 2, 3, 4])
        self.assertEqual(self.cli("runs", "--scenario", "different")["runs"], [])
        self.assertEqual(self.cli("runs", "--scenario", "cpi-present")["runs"][0]["event_count"], 4)
        self.cli("events", "unknown", status="unknown")
