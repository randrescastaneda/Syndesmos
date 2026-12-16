import tempfile
import unittest
from pathlib import Path

from syndesmos import store
from syndesmos.query import query


class Navigation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "src"
        self.db = self.root.parent / "map"
        self.put("pkg/model.py", "def resolve(): pass")
        self.put("pkg/store.py", "from .model import resolve\ndef refresh(): resolve()")

    def put(self, file, text):
        path = self.root / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf8")
        return path

    def test_relative(self):
        store.run(self.db, self.root)
        self.assertEqual(
            [x["caller"] for x in query(self.db, "callers", name="resolve")["callers"]],
            ["refresh"],
        )

    def test_exact_names_beat_partial_evidence(self):
        self.put(
            "a.py",
            '''def price_adjust_more(price_adjust): pass
def Price_Adjust(): pass
def helper(price_adjust):
    """Price adjust."""
def documented():
    """Price adjust."""
''',
        )
        self.put("pkg/prices.py", "def price_adjust(): pass\ndef _(): pass")
        self.put("pkg/consumer.py", "class Handler:\n    def run(self): pass")
        store.run(self.db, self.root)

        def find(name):
            return query(self.db, "search", name=name, limit=50)["results"]

        matches = find("  price_adjust  ")
        self.assertEqual(matches[0]["name"], "price_adjust")
        self.assertEqual(matches[0]["why"]["exact"], "name")
        self.assertEqual(find("Price_Adjust")[0]["name"], "Price_Adjust")
        self.assertNotIn("exact", find("PRICE_ADJUST")[0]["why"])
        docs = next(r for r in matches if r["name"] == "documented")
        self.assertEqual(docs["why"], {"documentation": ["adjust", "price"]})
        self.assertEqual(find("_")[0]["name"], "_")
        for phrase in ("pkg.prices.price_adjust", "pkg.consumer.Handler.run"):
            item = find(phrase)[0]
            self.assertEqual(item["qualified_name"], phrase)
            self.assertEqual(item["why"]["exact"], "qualified_name")
            self.assertEqual(
                query(self.db, "context", name="@" + item["id"])["definition"]["id"],
                item["id"],
            )
            self.assertEqual(
                query(self.db, "symbols", name=phrase)["symbols"][0]["id"], item["id"]
            )

    def test_exact_duplicates_and_filtered_pages(self):
        peer = self.root.parent / "peer"
        peer.mkdir()
        (peer / "same.py").write_bytes(b"def calculate(): pass")
        self.put("same.py", "def calculate(): pass\ndef calculate_more(): pass")
        self.put("other.py", "def calculate(): pass")
        store.run(self.db, self.root, projects=[peer])
        self.assertEqual(
            query(self.db, "context", name="calculate")["status"], "ambiguous"
        )
        for command, key in (("search", "results"), ("symbols", "symbols")):
            first = query(self.db, command, name="calculate", limit=2)
            self.assertEqual(first["next_offset"], 2)
            rest = query(self.db, command, name="calculate", limit=2, offset=2)
            items = first[key] + rest[key]
            self.assertEqual(
                items, query(self.db, command, name="calculate", limit=10)[key]
            )
            self.assertEqual([r["name"] for r in items[:3]], ["calculate"] * 3)
            self.assertEqual(len({r["id"] for r in items[:3]}), 3)
            self.assertEqual(len(items), 4 if command == "search" else 3)
            selected = query(
                self.db,
                command,
                name="calculate",
                project_id=store.member_id(peer),
                language="python",
            )
            self.assertEqual(len(selected[key]), 1)
            self.assertEqual(selected[key][0]["project_id"], store.member_id(peer))
            self.assertFalse(
                query(self.db, command, name="calculate", language="r")[key]
            )

    def test_explicit_reexports(self):
        from unittest.mock import patch

        from syndesmos import python_analyzer

        self.put("src/api/trace.py", "def trace(): pass")
        self.put("src/api/other.py", "def alternate(): pass")
        self.put("src/api/bridge.py", "from api.trace import trace as middle")
        init = self.put("src/api/__init__.py", "from .bridge import middle as trace")
        self.put(
            "src/api/client.py", "from . import trace as use\ndef relative(): use()"
        )
        self.put("client.py", "from api import trace as run\ndef consumer(): run()")
        self.put("direct.py", "from api.trace import trace\ndef direct(): trace()")
        self.put("qualified.py", "import api as lib\ndef qualified(): lib.trace()")
        store.run(self.db, self.root)

        def callers():
            return {
                s["caller"]: s["target"]
                for s in query(self.db, "callers", name="trace")["callers"]
            }

        original = {
            "relative": "use",
            "consumer": "run",
            "direct": "trace",
            "qualified": "lib.trace",
        }
        self.assertEqual(callers(), original)
        for text, target in [
            ("from .other import alternate as trace", "alternate"),
            ("__all__ = ['trace']", None),
            ("from .trace import trace", "trace"),
        ]:
            init.write_text(text, encoding="utf8")
            self.assertEqual(query(self.db, "status")["status"], "stale")
            with patch.object(
                python_analyzer, "analyze", wraps=python_analyzer.analyze
            ) as analyze:
                store.run(self.db, reconcile=True)
            self.assertEqual(analyze.call_count, 1)
            clean = self.db.with_name("clean")
            clean.unlink(missing_ok=True)
            store.run(clean, self.root)
            for cmd, kw in [
                ("context", {"name": "trace"}),
                ("impact", {"name": "trace"}),
                ("callers", {"name": "trace"}),
                ("callees", {"name": "consumer"}),
                ("graph", {"names": ["trace"], "flow": "both"}),
            ]:
                self.assertEqual(query(self.db, cmd, **kw), query(clean, cmd, **kw))
            site = query(self.db, "callees", name="consumer")["callees"][0]
            self.assertEqual(site["target"], "run")
            self.assertEqual(site["line"], 2)
            self.assertEqual(bool(site["reason"]), target is None)
            if target:
                self.assertEqual(
                    site["target_file"],
                    "src/api/trace.py" if target == "trace" else "src/api/other.py",
                )
            self.assertEqual(
                callers(), original if target == "trace" else {"direct": "trace"}
            )

    def test_package_attribute_competes_with_submodule(self):
        self.put("api/trace.py", "def trace(): pass")
        self.put(
            "use.py",
            """import api.trace
def dotted(): api.trace.trace()
def local():
    import api.trace
    api.trace.trace()
def via_package():
    from api import trace
    trace.trace()
def direct():
    from api.trace import trace
    trace()
""",
        )
        for init in (
            "from .trace import trace",
            "from .other import *",
            "def __getattr__(key): pass",
        ):
            self.put("api/__init__.py", init)
            store.run(self.db, self.root)
            self.assertEqual(
                [
                    r["caller"]
                    for r in query(self.db, "callers", name="trace")["callers"]
                ],
                ["direct"],
            )
            for caller in ("dotted", "local", "via_package"):
                self.assertIn(
                    "ambiguous",
                    query(self.db, "callees", name=caller)["callees"][0]["reason"],
                )

    def test_local_import_overrides_module_reassignment(self):
        self.put(
            "user.py",
            """run = None
run = other
def valid():
    from pkg.model import resolve as run
    run()
def invalid():
    import pkg.model as model
    model.resolve = other
    model.resolve()
""",
        )
        store.run(self.db, self.root)
        self.assertEqual(
            sorted(
                r["caller"]
                for r in query(self.db, "callers", name="resolve")["callers"]
            ),
            ["refresh", "valid"],
        )

    def test_nested_alias_leads(self):
        self.put(
            "other.py",
            """from pkg.model import resolve as run
import pkg.model as model
def outer():
    @run()
    def inner(arg=run()):
        run()
        model.resolve()
""",
        )
        store.run(self.db, self.root)
        leads = query(self.db, "context", name="resolve")["uncertain_callers"]
        self.assertEqual(
            [(r["line"], r["caller"], r["target"]) for r in leads],
            [
                (6, "outer.<locals>.inner", "run"),
                (7, "outer.<locals>.inner", "model.resolve"),
            ],
        )
        self.assertEqual(
            [r["caller"] for r in query(self.db, "callers", name="resolve")["callers"]],
            ["refresh"],
        )
        gaps = store.run(self.db, direction="status")["diagnostics"]
        self.assertTrue(
            {4, 5}.issubset({r["line"] for r in gaps if "header" in r["reason"]})
        )

    def test_reexport_uncertainty(self):
        self.put("src/api/impl.py", "def trace(): pass")
        self.put("src/api/bridge.py", "from api import trace")
        self.put("test.py", "from api import trace\ndef consumer(): trace()")
        for code, reason in [
            ("from .bridge import trace", "cyclic import"),
            ("from .impl import trace\ntrace = custom", "ambiguous definition"),
            (
                "from .impl import trace\ndef f(x=(trace := other)): pass",
                "ambiguous definition",
            ),
            ("from .impl import *", "ambiguous definition"),
            ("from nowhere import trace", "external or missing module"),
            ("def __getattr__(key): pass", "unresolved target"),
            ("from .impl import trace", "ambiguous module"),
        ]:
            with self.subTest(code=code):
                self.put("src/api/__init__.py", code)
                if reason == "ambiguous module":
                    self.put("api/__init__.py", "from .impl import trace")
                store.run(self.db, self.root)
                self.assertEqual(query(self.db, "callers", name="trace")["callers"], [])
                self.assertEqual(
                    query(self.db, "callees", name="consumer")["callees"][0]["reason"],
                    reason,
                )

    def test_local_imports_are_scoped_and_ordered(self):
        self.put("pkg/__init__.py", "from .model import resolve")
        self.put(
            "pkg/use.py",
            """
def consumer(flag):
    from pkg import resolve as run
    return run() if flag else None

def module_alias():
    import pkg.model as tools
    tools.resolve()
    tools.resolve()

def relative():
    from .model import resolve
    resolve()

def shadow(resolve):
    resolve()

def early():
    resolve()
    from pkg import resolve

def conditional(flag):
    if flag:
        from pkg import resolve
    resolve()

def changed():
    from pkg import resolve
    resolve = custom
    resolve()

def removed():
    from pkg import resolve
    del resolve
    resolve()

def competing():
    from pkg import resolve
    from elsewhere import resolve
    resolve()

def parameter(resolve):
    from pkg import resolve
    resolve()

def unrelated():
    run()

def captured():
    from pkg import resolve
    def replace():
        nonlocal resolve
        resolve = other
    replace()
    resolve()

def only_in_handler():
    try:
        failure()
    except Exception:
        from pkg import resolve
    resolve()
""",
        )
        store.run(self.db, self.root)
        linked = query(self.db, "callers", name="resolve")["callers"]
        self.assertEqual(
            [
                (r["caller"], r["target"], r["line"])
                for r in linked
                if r["file"] == "pkg/use.py"
            ],
            [
                ("consumer", "run", 4),
                ("module_alias", "tools.resolve", 8),
                ("module_alias", "tools.resolve", 9),
                ("relative", "resolve", 13),
            ],
        )
        context = query(self.db, "context", name="resolve", limit=100)
        self.assertEqual(
            {r["caller"] for r in context["uncertain_callers"]},
            {
                "shadow",
                "early",
                "conditional",
                "changed",
                "removed",
                "competing",
                "parameter",
                "only_in_handler",
                "captured",
            },
        )
        self.assertTrue(
            query(self.db, "callees", name="unrelated")["callees"][0]["reason"]
        )
        self.assertEqual(
            {s["name"] for s in context["impact"]},
            {"consumer", "module_alias", "relative", "refresh"},
        )
        for code in ("", "from .model import resolve"):
            self.put("pkg/__init__.py", code)
            store.run(self.db, reconcile=True)
            clean = self.db.with_name("clean")
            clean.unlink(missing_ok=True)
            store.run(clean, self.root)
            self.assertEqual(
                bool(
                    query(self.db, "callees", name="consumer")["callees"][0]["reason"]
                ),
                not code,
            )
            for name, flow in (("resolve", "upstream"), ("consumer", "downstream")):
                self.assertEqual(
                    query(self.db, "graph", names=[name], flow=flow),
                    query(clean, "graph", names=[name], flow=flow),
                )

    def test_nested_candidates_have_their_own_location_and_owner(self):
        source = self.put(
            "factories.py",
            """from pkg.model import resolve
def make_one():
    def inspect():
        resolve()
    return inspect
def make_two(resolve):
    @decorator
    def inspect(resolve):
        resolve()
def make_three():
    resolve = other
    async def inspect():
        resolve()
""",
        )
        store.run(self.db, self.root)
        seen = []
        for offset in range(3):
            page = query(self.db, "context", name="resolve", limit=1, offset=offset)
            self.assertEqual(len(page["uncertain_callers"]), 1)
            item = page["uncertain_callers"][0]
            self.assertEqual(item["file"], "factories.py")
            self.assertTrue(item["project_id"])
            self.assertIn("nested", item["reason"])
            seen.append((item["caller"], item["line"]))
            if offset < 2:
                self.assertEqual(page["next_offset"], offset + 1)
        self.assertEqual(
            seen,
            [
                ("make_one.<locals>.inspect", 4),
                ("make_two.<locals>.inspect", 9),
                ("make_three.<locals>.inspect", 13),
            ],
        )
        self.assertEqual(
            [r["caller"] for r in query(self.db, "callers", name="resolve")["callers"]],
            ["refresh"],
        )
        self.assertEqual(
            [r["name"] for r in query(self.db, "impact", name="resolve")["impact"]],
            ["refresh"],
        )
        for name, _ in seen:
            graph = query(self.db, "graph", names=[name], flow="downstream")
            self.assertEqual(graph["edges"], [])
            self.assertEqual(graph["nodes"][0]["unresolved"], 1)
        source.write_text(
            source.read_text(encoding="utf8").replace("resolve()", "changed()"),
            encoding="utf8",
        )
        self.assertEqual(query(self.db, "status")["status"], "stale")
        store.run(self.db, reconcile=True)
        self.assertEqual(
            query(self.db, "context", name="resolve")["uncertain_callers"], []
        )
        clean = self.db.with_name("clean")
        store.run(clean, self.root)
        self.assertEqual(
            query(self.db, "context", name="resolve"),
            query(clean, "context", name="resolve"),
        )

    def test_imports_and_methods(self):
        self.put(
            "test_flow.py",
            """import pkg.model as m
from pkg.model import resolve as run
from pkg import model
import pkg.model
class Suite:
    def helper(self): m.resolve()
    def test_flow(self):
        self.helper()
        run()
        model.resolve()
        pkg.model.resolve()
    def bad(self, run):
        run()
        self = other
        self.helper()
""",
        )
        store.run(self.db, self.root)
        self.assertEqual(len(query(self.db, "callers", name="resolve")["callers"]), 5)
        self.assertEqual(
            len(query(self.db, "callers", name="Suite.helper")["callers"]), 1
        )

    def test_collision_and_rebinding(self):
        self.put("pkg/model/__init__.py", "")
        self.put(
            "unsafe.py",
            "from pkg.model import resolve\nresolve = other\ndef bad(): resolve()",
        )
        self.put(
            "missing.py",
            "import external\ndef bad(obj): external.resolve(); obj.resolve()",
        )
        result = store.run(self.db, self.root)
        self.assertEqual(query(self.db, "callers", name="resolve")["callers"], [])
        self.assertGreaterEqual(result["counts"]["unresolved"], 4)
        (self.root / "pkg/model/__init__.py").unlink()
        self.put("pkg/model.py", "def resolve(): pass\nresolve = other")
        store.run(self.db, self.root)
        self.assertEqual(query(self.db, "callers", name="resolve")["callers"], [])

    def test_context(self):
        from unittest.mock import patch

        self.put(
            "test_a.py", "from pkg.store import refresh\ndef test_case(): refresh()"
        )
        self.put("other.py", "def resolve(): missing()")
        store.run(self.db, self.root)
        matches = query(self.db, "context", name="resolve")["matches"]
        with patch.object(store, "inventory", wraps=store.inventory) as reads:
            result = query(self.db, "context", name="@" + matches[1]["id"], depth=2)
            self.assertEqual(reads.call_count, 1)
        self.assertEqual(result["definition"]["qualified_name"], "pkg.model.resolve")
        self.assertEqual(result["definition"]["end_line"], 1)
        self.assertEqual(result["tests"][0]["file"], "test_a.py")
        self.assertEqual(result["callers"][0]["caller"], "refresh")
        self.assertFalse(result["diagnostics"])
        self.assertTrue(query(self.db, "context")["overview"])

    def test_lexical(self):
        file = self.put(
            "prices.py",
            '''def realIncome(priceIndex="PRIVATE_MARKER"):
    """Household purchasing power.
    password=PRIVATE_MARKER"""
    return 1
''',
        )
        store.run(self.db, self.root)

        def find(words):
            return query(self.db, "search", name=words)["results"]

        self.assertEqual(find("household purchasing power")[0]["name"], "realIncome")
        self.assertEqual(
            find("income index")[0]["why"],
            {"identifier": ["income"], "signature": ["index"]},
        )
        self.assertEqual(find("deflate CPI"), [])
        self.assertNotIn(b"PRIVATE_MARKER", self.db.read_bytes())
        self.assertNotIn(b"purchasing", self.db.read_bytes())
        file.write_bytes(file.read_bytes().replace(b"purchasing", b"spending"))
        self.assertEqual(query(self.db, "search", name="spending")["status"], "stale")
        store.run(self.db, reconcile=True)
        self.assertFalse(find("purchasing"))
        self.assertTrue(find("spending"))
        store.run(self.db, reconcile=True, documentation="off")
        self.assertFalse(find("spending"))
        self.assertTrue(find("income"))

    def test_optional_docs(self):
        self.put("cost.R", "#' Household consumption\ncost <- function(x) x")
        self.put("cost.ado", "/// Household spending\nprogram define budget\nend")
        index = store.run(self.db, self.root)
        matches = query(self.db, "search", name="household")["results"]
        for lang in ("r", "stata"):
            if lang not in index["missing"]:
                self.assertIn(lang, [item["language"] for item in matches])
        self.assertTrue(all(item["doc_line"] == 1 for item in matches))

    def test_incremental_matches_rebuild(self):
        from unittest.mock import patch
        from syndesmos import python_analyzer
        import os
        import sqlite3
        from contextlib import closing

        path = self.root / "pkg/model.py"
        store.run(self.db, self.root)

        def check(parses):
            with patch.object(
                python_analyzer, "analyze", wraps=python_analyzer.analyze
            ) as parse:
                store.run(self.db, reconcile=True)
                self.assertEqual(parse.call_count, parses)
            clean = self.db.with_name("clean")
            clean.unlink(missing_ok=True)
            store.run(clean, self.root)
            for command in ("context", "callers", "callees", "impact", "search"):
                self.assertEqual(
                    query(self.db, command, name="resolve"),
                    query(clean, command, name="resolve"),
                )
            with (
                closing(sqlite3.connect(self.db)) as a,
                closing(sqlite3.connect(clean)) as b,
            ):
                for table in (*store.TABLES, "details"):
                    sql = f"SELECT * FROM {table} ORDER BY rowid"
                    self.assertEqual(list(a.execute(sql)), list(b.execute(sql)))

        check(0)
        previous = path.stat()
        path.write_bytes(b"def resolve(): ... ")
        os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns))
        self.assertEqual(query(self.db, "context")["status"], "stale")
        check(1)
        extra = self.put("pkg/model/__init__.py", "def resolve(): pass")
        check(1)
        extra.unlink()
        check(0)
        path.rename(path.with_name("renamed.py"))
        check(1)
        self.put("pkg/model.py", "def resolve(): pass")
        check(1)

    def test_graph(self):
        self.put("pkg/model.py", "def resolve(): resolve(); resolve()")
        self.put("bad[click].py", "def x(): missing()")
        store.run(self.db, self.root)
        graph = query(self.db, "graph", names=["resolve"], flow="both", depth=2)
        self.assertEqual(sorted(edge["count"] for edge in graph["edges"]), [1, 2])
        self.assertEqual(
            sum(edge["count"] for edge in graph["edges"]),
            len(query(self.db, "callers", name="resolve")["callers"]),
        )
        downstream = query(self.db, "callees", name="resolve")["callees"]
        self.assertEqual(max(e["count"] for e in graph["edges"]), len(downstream))
        upstream = query(self.db, "impact", name="resolve")["impact"]
        self.assertEqual(
            {node["name"] for node in graph["nodes"]},
            {"resolve", *(item["name"] for item in upstream)},
        )
        self.assertEqual(
            len(query(self.db, "graph", names=["resolve"], flow="downstream")["nodes"]),
            1,
        )
        self.assertEqual(
            len(query(self.db, "graph", names=["refresh", "resolve"])["nodes"]), 2
        )
        self.assertTrue(query(self.db, "graph", limit=1)["truncated"])
        overview = query(self.db, "graph")
        self.assertNotIn("[click]", overview["mermaid"])
        self.assertIn("unresolved", overview["mermaid"])

    def test_package_root_and_attribute_rebinding(self):
        self.put("__init__.py", "")
        self.put("prices.py", "def cost(): pass")
        self.put("api.py", "from .prices import cost\ndef report(): cost()")
        self.put(
            "override.py",
            "import prices\nprices.cost = custom\ndef wrong(): prices.cost()",
        )
        store.run(self.db, self.root)
        self.assertEqual(
            [
                item["caller"]
                for item in query(self.db, "callers", name="cost")["callers"]
            ],
            ["report"],
        )

    def test_overview_offset_and_documentation(self):
        self.put("a.py", "def a():\n    '''Adjust inflation'''\n    missing()")
        store.run(self.db, self.root)
        first = query(self.db, "context", limit=1)
        second = query(self.db, "context", limit=1, offset=1)
        self.assertNotEqual(first["overview"][0]["file"], second["overview"][0]["file"])
        result = query(self.db, "context", name="a")
        self.assertEqual(result["definition"]["doc_line"], 2)
        self.assertEqual(result["diagnostics"][0]["reason"], "unresolved target")

    def test_directory_reader_matches_portable_scan(self):
        from syndesmos import sources
        from unittest.mock import patch

        self.put("pkg/hidden/pyvenv.cfg", "")
        self.put("pkg/hidden/bad.py", "invalid")
        self.put("pkg/credentials/token.py", "secret")
        self.put("pkg/other.R", "cost <- function(x) x")
        normal = list(sources.sources(self.root))
        self.assertEqual(len(normal), 3)
        with patch.object(sources, "DIRECTORY_READS", False):
            self.assertEqual(normal, list(sources.sources(self.root)))

    def test_focused_uncertainty(self):
        self.put("dependent.py", "def check(resolve): resolve()")
        store.run(self.db, self.root)
        result = query(self.db, "context", name="resolve")
        self.assertEqual(result["uncertain_callers"][0]["file"], "dependent.py")
        self.assertEqual(result["uncertain_callers"][0]["reason"], "local binding")
        self.assertEqual(len(result["callers"]), 1)

    def test_cli_navigation(self):
        import json
        import subprocess
        import sys

        store.run(self.db, self.root)

        def cli(*args):
            return subprocess.check_output(
                [sys.executable, "-I", "-m", "syndesmos", *args, "--db", self.db],
                text=True,
            )

        overview = json.loads(cli("context", "--json"))
        found = json.loads(cli("search", "resolve", "--json"))
        graph = json.loads(
            cli(
                "graph",
                "refresh",
                "resolve",
                "--direction",
                "both",
                "--depth",
                "2",
                "--json",
            )
        )
        self.assertEqual(graph["snapshot"], overview["snapshot"])
        self.assertEqual(found["results"][0]["id"], graph["nodes"][1]["id"])
        self.assertEqual(
            cli(
                "graph", "refresh", "resolve", "--depth", "2", "--format", "mermaid"
            ).strip(),
            graph["mermaid"],
        )

    def test_private_binding_is_uncertain_but_arguments_are_visited(self):
        self.put(
            "private_calls.py",
            """def value(): pass
class Box:
    def run(self, __callback): __callback(value())
""",
        )
        store.run(self.db, self.root)
        result = query(self.db, "callees", name="Box.run")
        self.assertEqual(
            [s["target"] for s in result["callees"] if not s["reason"]], ["value"]
        )
        self.assertTrue(result["callees"][0]["reason"])

    def test_imports_require_the_actual_module_and_unmodified_path(self):
        self.put("wrong.py", "import pkg.missing\ndef wrong(): pkg.model.resolve()")
        self.put(
            "patched.py",
            "import pkg.model\npkg.model.resolve = other\ndef patched(): pkg.model.resolve()",
        )
        self.put(
            "swapped.py",
            "import pkg.model\npkg.model = other\ndef swapped(): pkg.model.resolve()",
        )
        self.put(
            "valid.py",
            "import pkg.model\nimport pkg.store\ndef valid(): pkg.model.resolve()",
        )
        self.put("from_pkg.py", "from pkg import model\ndef user(): model.resolve()")
        self.put("pkg/__init__.py", "model = other")
        store.run(self.db, self.root)
        callers = query(self.db, "callers", name="resolve")["callers"]
        self.assertEqual(sorted(c["caller"] for c in callers), ["refresh", "valid"])

    def test_instance_assignment_is_scoped_to_one_class(self):
        self.put(
            "classes.py",
            """class One:
    def helper(self): pass
    def run(self): self.helper()
class Two:
    def helper(self): pass
    def set(self): self.helper = custom
    def run(self): self.helper()
""",
        )
        store.run(self.db, self.root)
        self.assertEqual(
            len(query(self.db, "callers", name="One.helper")["callers"]), 1
        )
        self.assertFalse(query(self.db, "callers", name="Two.helper")["callers"])

    def test_damaged_cache_is_rebuilt(self):
        import sqlite3
        from contextlib import closing

        store.run(self.db, self.root)
        for i, payload in enumerate(("{}", "[]", "invalid")):
            with closing(sqlite3.connect(self.db)) as db, db:
                db.execute(
                    "UPDATE python_facts SET payload=? WHERE file=?",
                    (payload, "pkg/store.py"),
                )
            self.put(f"added{i}.py", "")
            store.run(self.db, reconcile=True)
            self.assertEqual(
                query(self.db, "callers", name="resolve")["callers"][0]["caller"],
                "refresh",
            )

    def test_documentation_privacy_and_citations(self):
        self.put(
            "summary.py",
            'def a(): """Bearer abcdefghijklmnop"""\ndef b(): """\\n\\nAdjusted income"""',
        )
        store.run(self.db, self.root)
        self.assertFalse(query(self.db, "search", name="abcdefghijklmnop")["results"])
        self.assertEqual(
            query(self.db, "context", name="a")["definition"]["documentation"],
            "filtered",
        )
        self.assertEqual(
            query(self.db, "search", name="adjusted")["results"][0]["doc_line"], 2
        )

    def test_r_documentation_and_arguments_do_not_bleed(self):
        self.put(
            "report.R",
            """#' Purchasing adjustments
f <- function(x, transform=function(secretDefault) secretDefault, z=0) lapply(x, function(hiddenArg) hiddenArg); g <- function(y) y
""",
        )
        result = store.run(self.db, self.root)
        if "r" in result["missing"]:
            self.assertTrue(result["diagnostics"])
            return
        self.assertEqual(
            query(self.db, "context", name="f")["definition"]["parameters"],
            ["x", "transform", "z"],
        )
        self.assertEqual(
            [r["name"] for r in query(self.db, "search", name="purchasing")["results"]],
            ["f"],
        )

    def test_graph_gap_counts_and_ambiguous_selection(self):
        self.put("flow.py", "def outer():\n    def inner(): pass\n    unknown()\n")
        self.put("second.py", "def refresh(): pass")
        store.run(self.db, self.root)
        graph = query(self.db, "graph", names=["outer"])
        self.assertEqual(graph["nodes"][0]["unresolved"], 2)
        self.assertEqual(
            query(self.db, "context", limit=1)["omitted"]["diagnostics"], 2
        )
        ambiguous = query(self.db, "graph", names=["refresh"], limit=1)
        self.assertNotIn("next_offset", ambiguous)
        self.assertTrue(ambiguous["truncated"])
        self.assertIn("symbols", ambiguous["more_context"])

    def test_only_symbol_gaps_are_paged_in_context(self):
        self.put("gaps.py", "def local(): first(); second()\ndef noise(): distant()")
        store.run(self.db, self.root)
        for offset in (0, 1):
            page = query(self.db, "context", name="local", limit=1, offset=offset)
            self.assertEqual([d["caller"] for d in page["diagnostics"]], ["local"])
            self.assertEqual("next_offset" in page, offset == 0)
            self.assertIn("status", page["more_context"])

    def test_missing_analyzer_is_visible(self):
        from unittest.mock import patch

        self.put("input.R", "income <- function(x) x")
        with patch("syndesmos.r_analyzer.version", return_value=None):
            store.run(self.db, self.root)
            for command, args in (
                ("context", {}),
                ("graph", {}),
                ("search", {"name": "income"}),
            ):
                result = query(self.db, command, language="r", **args)
                self.assertEqual(result["status"], "unavailable")
                self.assertTrue(result["diagnostics"])
            self.assertTrue(query(self.db, "search", name="resolve")["results"])

    def test_machine_readable_graph_errors_and_terminal_ids(self):
        import json
        import subprocess
        import sys

        store.run(self.db, self.root)
        cli = [sys.executable, "-I", "-m", "syndesmos"]
        for flags in (
            ["--format", "json", "--direction", "invalid"],
            ["--format=json", "--workspace", "INVALID"],
        ):
            result = subprocess.run(
                [*cli, "graph", *flags], capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("status", json.loads(result.stdout))
        text = subprocess.check_output([*cli, "symbols", "--db", self.db], text=True)
        self.assertIn("@" + query(self.db, "symbols")["symbols"][0]["id"], text)
