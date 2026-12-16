import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class FirstUse(unittest.TestCase):
    def test_uncertain_pages_keep_the_selected_map_and_snapshot(self):
        fixture = Path(__file__).resolve().parents[1] / "examples/caller-review"
        self.source.write_bytes((fixture / "calls.py").read_bytes())
        (self.root / "other.py").write_bytes((fixture / "other.py").read_bytes())
        self.cli("register", "focused", ".")
        self.cli("register", "duplicate", ".")
        self.assertEqual(
            json.loads(self.cli("context", "api", "--json", success=False))["status"],
            "ambiguous_workspace",
        )
        base = [
            "--workspace",
            "focused",
            "--language",
            "python",
            "--depth",
            "2",
            "--limit",
            "3",
        ]
        first = json.loads(self.cli("context", "api", *base, "--json"))
        symbol = "@" + first["definition"]["id"]
        base.extend(["--project-id", first["definition"]["project_id"]])
        matches = json.loads(
            self.cli("context", "preview", *base, "--json", success=False)
        )
        self.assertEqual(matches["status"], "ambiguous")
        self.assertEqual(len(matches["matches"]), 2)
        selected = next(m for m in matches["matches"] if m["file"] == self.source.name)
        unsupported = json.loads(
            self.cli("context", "@" + selected["id"], *base, "--json")
        )
        self.assertEqual(unsupported["diagnostics"][0]["reason"], "unsupported scope")
        self.assertEqual(
            json.loads(
                self.cli("callers", "linked", "--workspace", "focused", "--json")
            )["callers"],
            [],
        )
        pages = []
        for offset, size, left in ((0, 3, 4), (3, 3, 1), (6, 1, 0)):
            page = json.loads(
                self.cli("context", symbol, *base, "--offset", str(offset), "--json")
            )
            self.assertEqual(page["snapshot"], first["snapshot"])
            self.assertEqual(page["returned"]["uncertain_callers"], size)
            self.assertEqual(page["omitted"].get("uncertain_callers", 0), left)
            self.assertEqual(len(page["callers"]), int(offset == 0))
            if left:
                self.assertIn("context", page["expand"])
                self.assertIn("--offset " + str(offset + 3), page["expand"])
                self.assertEqual(page["next_offset"], offset + 3)
            else:
                self.assertNotIn("next_offset", page)
            pages.extend(r["line"] for r in page["uncertain_callers"])
        self.assertEqual(pages, list(range(13, 38, 4)))
        self.assertIn("--offset 3", self.cli("context", symbol, *base))
        self.source.write_bytes(self.source.read_bytes() + b"def added(api): api()\n")
        stale = json.loads(
            self.cli("context", symbol, *base, "--offset", "3", "--json", success=False)
        )
        self.assertEqual(stale["status"], "stale")
        self.cli("refresh", "--workspace", "focused")
        latest = json.loads(self.cli("context", "api", *base, "--json"))
        self.assertNotEqual(latest["snapshot"], first["snapshot"])
        self.assertEqual(latest["omitted"]["uncertain_callers"], 5)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.root = self.home / "sample project"
        self.root.mkdir()
        self.source = self.root / "sample.py"
        self.source.write_bytes(b"def total(): pass\ndef report(): total()\n")

    def cli(self, *args, cwd=None, success=True, isolated=True):
        proc = subprocess.run(
            [sys.executable, *(["-I"] if isolated else []), "-m", "syndesmos", *args],
            cwd=cwd or self.root,
            env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.stderr, "")
        self.assertEqual(proc.returncode, 0 if success else 1, proc.stdout)
        return proc.stdout

    def test_exact_unused_name_and_search_order(self):
        self.source.write_bytes(
            b"def cost_index_more(cost_index): pass\ndef Cost_index(): pass\ndef cost_index(): pass"
        )
        self.cli("index", ".")
        exact = json.loads(self.cli("symbols", "cost_index", "--json"))["symbols"]
        self.assertEqual([(r["file"], r["line"]) for r in exact], [("sample.py", 3)])
        self.assertIn("@" + exact[0]["id"], self.cli("symbols", "cost_index"))
        self.assertFalse(json.loads(self.cli("symbols", "cost%", "--json"))["symbols"])
        self.assertEqual(len(json.loads(self.cli("symbols", "--json"))["symbols"]), 3)
        self.assertEqual(
            json.loads(self.cli("context", "@" + exact[0]["id"], "--json"))["callers"],
            [],
        )
        output = self.cli("search", "cost_index")
        result = json.loads(self.cli("search", "cost_index", "--json"))["results"]
        self.assertEqual(result[0]["id"], exact[0]["id"])
        positions = [output.index(r["id"]) for r in result]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("exact", self.cli("search", "--help").lower())

    def test_demo_help_and_doctor_do_not_create_state(self):
        self.assertIn("syndesmos demo", self.cli("--help"))
        self.assertIn("syndesmos", self.cli("--version"))
        self.assertIn("report", self.cli("demo"))
        self.assertEqual(len(json.loads(self.cli("demo", "--json"))["callers"]), 2)
        health = json.loads(self.cli("doctor", "--json"))
        self.assertEqual(health["status"], "ok")
        self.assertIn("sqlite", health["runtime"])
        self.assertEqual(set(health["optional"]), {"r", "stata", "lineage"})
        self.assertFalse((self.home / ".syndesmos").exists())
        self.assertIn("callers --help", self.cli("callers", success=False))

    def test_shortcuts_bind_to_the_selected_directory(self):
        self.cli("index", self.root, cwd=self.home)
        self.assertEqual(list(self.root.iterdir()), [self.source])
        self.assertIn("sample.py:2", self.cli("callers", "total"))
        self.assertEqual(len(list((self.home / ".syndesmos").glob("*.sqlite"))), 1)
        peer = self.home / "peer"
        peer.mkdir()
        self.assertIn("missing", self.cli("status", cwd=peer, success=False))
        self.cli("index", ".", cwd=peer)
        self.assertEqual(
            json.loads(self.cli("status", "--json", cwd=peer))["counts"]["files"], 0
        )
        self.assertEqual(json.loads(self.cli("status", "--json"))["counts"]["files"], 1)
        self.source.write_bytes(b"def total(): pass")
        self.assertIn("stale", self.cli("doctor", success=False))
        self.cli("index", ".")
        self.assertIn("No resolved callers", self.cli("callers", "total"))

    def test_doctor_does_not_create_requested_database(self):
        db = self.home / "state.sqlite"
        self.cli("doctor", "--db", db, success=False)
        self.assertFalse(db.exists())
        self.cli("index", ".", "--db", db)

    def test_default_database_cannot_be_swapped(self):
        import shutil

        from syndesmos.store import member_id

        self.cli("index", ".")
        peer = self.home / "peer"
        peer.mkdir()
        cache = self.home / ".syndesmos"
        a = cache / (member_id(self.root) + ".sqlite")
        b = cache / (member_id(peer) + ".sqlite")
        shutil.copyfile(a, b)
        for args in [
            ("callers", "total"),
            ("doctor",),
            (
                "note",
                "total",
                "--claim",
                "incorrect",
                "--author",
                "test",
                "--evidence",
                "sample.py",
            ),
        ]:
            data = json.loads(self.cli(*args, "--json", cwd=peer, success=False))
            self.assertEqual(data["status"], "root_mismatch")
            self.assertNotIn("sample.py", str(data))
        self.assertFalse((self.home / ".codex").exists())
        self.assertIn("report", self.cli("callers", "total", "--db", a, cwd=peer))

    def test_default_database_cannot_be_redirected(self):
        cache = self.home / ".syndesmos"
        target = self.home / "public"
        target.mkdir()
        try:
            cache.symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("symlink creation unavailable")
        self.assertIn("invalid_path", self.cli("index", ".", success=False))
        self.assertEqual(list(target.iterdir()), [])

    def test_paged_output_and_getting_started(self):
        self.assertIn("syndesmos demo", self.cli())
        peer = self.home / "peer"
        peer.mkdir()
        self.cli("index", ".", "--project", peer)
        project = next(
            p
            for p in json.loads(self.cli("status", "--json"))["projects"]
            if p["label"] == self.root.name
        )
        self.assertIn(project["id"], self.cli("status"))
        self.assertIn(project["id"], self.cli("callers", "total", "--limit", "1"))
        self.assertIn("offset", self.cli("callers", "total", "--offset", "1"))
        self.assertIn("unknown", self.cli("callers", "none", success=False))

    def test_unicode_paths_with_limited_console_encoding(self):
        from unittest.mock import patch

        self.source.rename(self.root / "数据.py")
        with patch.dict(os.environ, PYTHONIOENCODING="ascii"):
            self.cli("index", ".", isolated=False)
            self.assertIn("report", self.cli("callers", "total", isolated=False))

    def test_first_map_and_named_discovery_from_a_subfolder(self):
        sub = self.root / "src"
        sub.mkdir()
        (self.root / "pyproject.toml").write_bytes(b"")
        state = json.loads(self.cli("workspaces", "--json", cwd=sub))
        self.assertEqual(state["project"], str(self.root))
        self.assertEqual(state["workspaces"], [])
        self.assertFalse((self.home / ".syndesmos").exists())
        initial = json.loads(self.cli("index", ".", "--json"))
        self.assertEqual(initial, json.loads(self.cli("index", ".", "--json")))
        self.assertEqual(
            initial["snapshot"],
            json.loads(self.cli("status", "--json", cwd=sub))["snapshot"],
        )
        self.assertTrue(
            json.loads(self.cli("workspaces", "--json"))["workspaces"][0]["current"]
        )
        self.cli("register", "other", ".")
        for args in [("status",), ("index", "."), ("refresh",), ("callers", "total")]:
            failure = json.loads(self.cli(*args, "--json", success=False))
            self.assertEqual(failure["status"], "ambiguous_workspace")
            self.assertEqual(len(failure["diagnostics"][0]["choices"]), 2)
            if args[0] == "index":
                self.assertIn(
                    "refresh --workspace", failure["diagnostics"][0]["reason"]
                )
        self.assertIn("report", self.cli("callers", "total", "--workspace", "other"))

    def test_agent_and_manual_queries_reuse_the_same_group(self):
        peer = self.home / "second"
        peer.mkdir()
        second = peer / "peer.py"
        second.write_bytes(b"def helper(): pass")
        self.cli("register", "study", ".", peer)
        self.cli("index", ".", cwd=peer)
        self.assertFalse(list((self.home / ".syndesmos").glob("*.sqlite")))
        self.assertIn(
            "sample.py:2", self.cli("callers", "total", "--workspace", "study")
        )
        actual = json.loads(self.cli("callers", "total", "--json", cwd=peer))
        self.assertEqual(actual["callers"][0]["line"], 2)
        self.assertEqual(
            actual,
            json.loads(self.cli("callers", "total", "--workspace", "study", "--json")),
        )
        page = json.loads(self.cli("symbols", "--limit", "1", "--json"))
        self.assertEqual(len(page["symbols"]), 1)
        self.assertEqual(page["next_offset"], 1)
        item = page["symbols"][0]
        result = json.loads(
            self.cli(
                "symbols",
                "--project-id",
                item["project_id"],
                "--language",
                "python",
                "--json",
            )
        )
        self.assertTrue(all(r["file"] == item["file"] for r in result["symbols"]))
        self.assertIn("helper", self.cli("symbols"))
        second.unlink()
        self.source.write_bytes(b"def changed(): pass")
        (peer / "added.py").write_bytes(b"def new(): pass")
        self.assertIn("refresh --workspace study", self.cli("status", success=False))
        changes = json.loads(self.cli("refresh", "--json"))["changes"]
        self.assertEqual(
            {k: changes[k] for k in ("added", "removed", "modified")},
            dict(added=1, removed=1, modified=1),
        )
        self.assertEqual(
            sorted(row["file"] for row in changes["files"]),
            ["added.py", "peer.py", "sample.py"],
        )
        self.assertEqual(
            json.loads(self.cli("refresh", "--json"))["changes"]["files"], []
        )
        self.assertNotIn("helper", self.cli("symbols"))

    def test_missing_child_cannot_refresh_parent(self):
        self.cli("register", "parent", ".")
        self.assertEqual(
            json.loads(self.cli("index", "missing", "--json", success=False))["status"],
            "invalid_path",
        )

    def test_stata_requires_declared_order(self):
        (self.root / "make.do").write_bytes(b"gen amount = wage")
        self.cli("index", ".")
        result = json.loads(self.cli("trace", "amount", "--json", success=False))
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("manifest.json", str(result["diagnostics"]))

    def test_symbols_page_keeps_missing_coverage(self):
        peer = self.home / "peer"
        peer.mkdir()
        (peer / "tool.R").write_bytes(b"example <- function() 1")
        from unittest.mock import patch

        with patch.dict(os.environ, PATH=""):
            self.cli("register", "group", ".", peer)
            result = json.loads(self.cli("symbols", "--limit", "1", "--json"))
            self.assertIn("r", result["missing"])
            self.assertEqual(result["diagnostics"], [])
            self.assertIn("status", result["more_context"])
            self.assertIn("incomplete", self.cli("symbols", "--limit", "1"))

    def test_custom_map_guidance_preserves_selector(self):
        custom = self.home / "private map.sqlite"
        self.cli("register", "study", ".")
        self.cli("index", ".", "--db", custom)
        self.source.write_bytes(b"def updated(): pass")
        for flags in ((), ("--json",)):
            output = self.cli("status", "--db", custom, *flags, success=False)
            self.assertIn("refresh --db", output)
            self.assertNotIn(str(custom), output)
        self.cli("refresh", "--db", custom)
        self.assertIn(
            "stale", self.cli("status", "--workspace", "study", success=False)
        )
        self.assertIn(
            "status --db", self.cli("callers", "wrong", "--db", custom, success=False)
        )

    def test_paths_identify_same_named_siblings(self):
        paths = [self.home / label / "project" for label in ("a", "b")]
        for root in paths:
            root.mkdir(parents=True)
            (root / "data.py").write_bytes(b"def calculate(): pass")
        self.cli("register", "pair", *paths)
        mapping = json.loads(self.cli("workspaces", "--json"))["workspaces"][0][
            "project_ids"
        ]
        listing = self.cli("workspaces")
        for root in paths:
            self.assertIn(mapping[str(root)], listing)
            self.cli(
                "callers",
                "calculate",
                "--workspace",
                "pair",
                "--project-id",
                mapping[str(root)],
            )
