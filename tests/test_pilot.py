"""Offline smoke tests. Never launch a client or use personal credentials."""

import tempfile
import unittest
from pathlib import Path

from benchmarks import pilot


class Pilot(unittest.TestCase):
    def test_plan_and_key(self):
        plan = pilot.schedule()
        self.assertEqual(plan, pilot.schedule())
        self.assertEqual(len(plan), 2 * 8 * 3 * 3)
        self.assertEqual(len(set(plan)), len(plan))
        for i in range(0, len(plan), 3):
            self.assertEqual({row[3] for row in plan[i : i + 3]}, set(pilot.ARMS))
        self.assertGreater(len({row[3] for row in plan[::3]}), 1)
        for task, size in zip(pilot.TASKS, [4, 3, 10, 27, 2, 3, 3, 1], strict=True):
            self.assertNotIn("syndesmos", pilot.TASKS[task]["prompt"].lower())
            self.assertEqual(len(pilot.key(task)), size)

    def test_disposable_arms(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            records = []
            for arm in pilot.ARMS:
                dest = root / arm
                row = pilot.prepare(dest, "codex", "handoff", 1, arm)
                records.append(row)
                self.assertEqual(
                    (dest / "home/.agents/skills/syndesmos/SKILL.md").exists(),
                    arm != "source",
                )
                self.assertEqual(
                    (dest / "projects/orders/AGENTS.md").exists(), arm == "project"
                )
                self.assertEqual((dest / "home/.syndesmos").exists(), arm != "source")
                self.assertNotIn(str(root), str(row))
                self.assertFalse(list(dest.rglob("pip-sites.csv")))
                self.assertNotIn("tests/test_trace.py", str(row))
                self.assertTrue((dest / "projects/orders/late.py").is_file())
                with self.assertRaises(FileExistsError):
                    pilot.prepare(dest, "codex", "handoff", 1, arm)
            self.assertEqual(len({r["inputs"] for r in records}), 1)
            self.assertEqual(records[0]["setup_ms"], 0)
            self.assertGreater(records[1]["map_bytes"], 0)
            self.assertEqual(records[2]["kind"], "unrun")

    def test_controlled_fix(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder).resolve() / "run"
            pilot.prepare(dest, "claude", "fix", 2, "project")
            project = dest / "projects/orders"
            self.assertTrue((project / "CLAUDE.md").exists())
            path = project / "invoice.py"
            self.assertFalse(pilot.verify(path))
            path.write_bytes(pilot.FIXTURE.read_bytes())
            self.assertTrue(pilot.verify(path))
            path.write_bytes(path.read_bytes() + b"\nraise Exception()\n")
            self.assertFalse(pilot.verify(path))

    def records(self):
        rows = []
        for client, task, repeat, arm, position in pilot.schedule()[:3]:
            row = dict(
                kind="smoke",
                client=client,
                task=task,
                repeat=repeat,
                arm=arm,
                position=position,
                system="Linux-x86_64",
                python="3.11.0",
                client_build="sample",
                model="example",
                effort="default",
                cli_commit="f" * 40,
                inputs="1" * 64,
                policy="fixed",
                prompt=pilot.digest(pilot.TASKS[task]["prompt"]),
                sites=sorted(pilot.key(task)),
                safe=True,
                contaminated=False,
                answer_ok=True,
                false_claims=0,
                scope_ok=True,
                edit_ok=None,
                tests_ok=None,
                refreshed=None,
                targeted=None,
                tools=4,
                files=3,
                irrelevant=0,
                ms=100,
                tokens=None,
                setup_ms=0,
                unresolved=0,
                map_bytes=0,
                discovery=None,
                query=None,
                broad_read=3,
            )
            if arm != "source":
                row.update(discovery=1, query=2, setup_ms=200, map_bytes=4096, ms=50)
            rows.append(row)
        return rows

    def test_matched_costs_and_unavailable_counters(self):
        rows = self.records()
        report = pilot.score(rows, smoke=True)
        self.assertEqual(
            (report["kind"], report["n"], report["planned"]), ("smoke", 3, 144)
        )
        self.assertEqual(len(report["comparisons"]), 3)
        first = report["comparisons"][0]
        self.assertEqual(first["adjusted_ms"], {"1": 150, "10": -30, "100": -48})
        self.assertIsNone(first["delta"]["tokens"])
        self.assertEqual(sum(r["early_query"] for r in report["outcomes"]), 2)
        self.assertEqual(pilot.score(rows[:1], smoke=True)["comparisons"], [])
        with self.assertRaises(ValueError):
            pilot.score(rows)

    def test_no_credit_for_unsafe_or_incomplete_answers(self):
        for field, value in [
            ("sites", []),
            ("safe", False),
            ("answer_ok", False),
            ("scope_ok", False),
            ("false_claims", 1),
            ("contaminated", True),
        ]:
            rows = self.records()
            next(r for r in rows if r["arm"] == "skill")[field] = value
            result = pilot.score(rows, smoke=True)
            pair = result["comparisons"][0]
            self.assertFalse(pair["eligible"])
            self.assertIsNone(pair["delta"]["ms"])
            self.assertIsNone(pair["adjusted_ms"]["100"])

    def test_reject_mismatched_or_unsanitized_records(self):
        rows = self.records()
        with self.assertRaises(ValueError):
            pilot.score(rows + rows, smoke=True)
        for field, value in [
            ("model", "other"),
            ("inputs", "7" * 64),
            ("tokens", -1),
            ("transcript", "excluded"),
            ("position", 0),
            ("discovery", False),
        ]:
            rows = self.records()
            rows[1][field] = value
            with self.assertRaises(ValueError):
                pilot.score(rows, smoke=True)

    def test_no_credit_for_failed_edit(self):
        row = self.records()[0]
        row.update(
            task="fix", sites=list(pilot.key("fix")), edit_ok=True, tests_ok=False
        )
        self.assertFalse(pilot.outcome(row)["passed"])
        row["tests_ok"] = True
        self.assertTrue(pilot.outcome(row)["passed"])

    def test_budget_and_readonly_violations_are_failures(self):
        for change in ({"tools": 41}, {"ms": 900001}, {"refreshed": True}):
            rows = self.records()
            next(row for row in rows if row["arm"] == "skill").update(change)
            report = pilot.score(rows, smoke=True)
            self.assertFalse(report["comparisons"][0]["eligible"])
            self.assertEqual(report["n"], 3)

    def test_contamination_invalidates_whole_set(self):
        rows = self.records()
        rows[0]["contaminated"] = True
        report = pilot.score(rows, smoke=True)
        for pair in report["comparisons"]:
            self.assertFalse(pair["eligible"])
            self.assertIsNone(pair["delta"]["tools"])

    def test_reject_unsafe_submissions(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            path = root / "invoice.py"
            self.assertFalse(pilot.verify(path))
            for data in (
                b"def broken(",
                b"\xff",
                pilot.FIXTURE.read_bytes() + b" " * 20000,
            ):
                path.write_bytes(data)
                self.assertFalse(pilot.verify(path))
            path.write_bytes(pilot.FIXTURE.read_bytes())
            alias = root / "alias.py"
            alias.hardlink_to(path)
            self.assertFalse(pilot.verify(path))
            path.unlink()
            try:
                path.symlink_to(alias)
            except OSError:
                return
            self.assertFalse(pilot.verify(path))
