"""Optional audit of pinned public projects. Never import or run their code."""

import argparse
import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from typing import NamedTuple

from syndesmos import lineage, r_analyzer, stata_analyzer, store

HERE = Path(__file__).resolve().parent
PINS = {
    "pipdata": "776ea813bd14abd081678925c5efe0aa9ea9e858",
    "pipload": "336adbe7549b09b8470f4d017f614cb6409135ef",
    "cacheit": "bd84847bb37f8ff79457e46e16c7cd27c9e93c20",
    "do2screen-py": "a888d108b52e9000fa370afed0387b6e0e51ac34",
}
LOADERS = {
    "as_pip": ("R/pip_class.R", 7),
    "assign_pipclass": ("R/pip_class.R", 31),
    "as_pipmd": ("R/pip_class.R", 75),
    "as_pipgd": ("R/pip_class.R", 93),
    "load_aux_data": ("R/load_aux_data.R", 10),
    "load_pip_data": ("R/load_pip_data.R", 48),
    "load_pip_master_inventory": ("R/load_pip_data.R", 327),
    "load_dlw_data": ("R/load_dlw_data.R", 54),
    "load_gmd_valid_inv": ("R/load_dlw_data.R", 323),
    "load_gmd_valid_report": ("R/load_dlw_data.R", 373),
    "pip_read": ("R/pip_read-write.R", 48),
    "pip_write": ("R/pip_read-write.R", 151),
    "survey_id_to_vars": ("R/utils.R", 84),
}


class Site(NamedTuple):
    group: str
    project: str
    file: str
    line: int
    package: str
    name: str
    target_file: str
    target_line: int


def reference():
    with (HERE / "pip-sites.csv").open(encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            name = row["target"].split("::")[1]
            yield Site(
                "pip",
                "pipdata",
                row["file"],
                int(row["line"]),
                "pipload",
                name,
                *LOADERS[name],
            )
    for project, file, line in [
        ("pipdata", "R/pd_deflate_pipeline.R", 617),
        ("pipdata", "R/pd_deflation.R", 534),
        ("pipload", "R/load_pip_deflated_data.R", 165),
    ]:
        yield Site(
            "reverse",
            project,
            file,
            line,
            "pipdata",
            "pd_deflation",
            "R/pd_deflation.R",
            424,
        )
    for file, lines in {
        "cacheit_examples.ado": [32, 41, 45, 60, 66, 78, 81],
        "test/test_utils.ado": [332],
        "test/unit/test_units_bugs.do": [201],
        "test/unit/test_units_core.do": [220],
    }.items():
        for line in lines:
            yield Site(
                "stata", "cacheit", file, line, "cacheit", "cacheit", "cacheit.ado", 18
            )
    for file, lines in {
        "src/do2screen/cli.py": [177],
        "tests/differential/test_differential.py": [28],
        "tests/test_issue_12.py": [34, 42, 51, 60],
        "tests/test_issue_15.py": [17, 66, 74],
        "tests/test_issue_17.py": [38, 44, 60, 72, 84, 101, 118, 121],
        "tests/test_tricky_harmonization.py": [37],
        "tests/test_variable_names.py": [12],
        "tests/test_issue_10.py": [102],
        "tests/test_registry.py": [173],
        "tests/test_trace.py": [321, 340, 341, 374, 377],
        "tests/test_derivation_evidence.py": [17],
    }.items():
        for line in lines:
            yield Site(
                "python",
                "do2screen-py",
                file,
                line,
                "do2screen-py",
                "trace",
                "src/do2screen/trace.py",
                99,
            )


def classify(db, expected):
    # Restrict extra-site judgments to independently reviewed name/location pairs.
    found = defaultdict(list)
    with closing(sqlite3.connect(db)) as conn:
        labels = {
            key: Path(path).name
            for key, path in conn.execute("SELECT id,root FROM members")
        }
        for pid, file, line, name, tid, target, path, start, reason in conn.execute("""
            SELECT a.member,a.file,s.line,s.spelling,b.member,b.name,b.file,b.line,s.reason
            FROM sites s JOIN definitions a ON a.id=s.owner
            LEFT JOIN definitions b ON b.id=s.target WHERE s.kind='CALLS'
            ORDER BY s.occurrence"""):
            found[labels[pid], file, line, name].append(
                (labels.get(tid), target, path, start, reason)
            )
    results = []
    for site in expected:
        matches = found[site.project, site.file, site.line, site.name]
        for i, item in enumerate(matches or [None]):
            if i:
                state = "extra"
            elif not item:
                state = "missing"
            elif item[0] is None:
                state = "uncertain"
            elif item[:4] == site[4:]:
                state = "resolved"
            else:
                state = "wrong-target"
            results.append({**site._asdict(), "status": state, "actual": item})
    return results


def require_progress(results):
    if Counter(Site(*(r[key] for key in Site._fields)) for r in results) != Counter(
        reference()
    ):
        raise ValueError("Reference sites missing or repeated")
    for row in results:
        allowed = {"resolved"}
        if row["group"] == "stata" and row["line"] not in (201, 332):
            allowed.update(("missing", "uncertain"))
        if row["group"] == "python" and row["file"].startswith("tests/"):
            allowed.add("uncertain")
            if row["file"] == "tests/test_derivation_evidence.py":
                allowed.add("missing")
        if row["status"] not in allowed:
            raise ValueError(
                f"Regression at {row['file']}:{row['line']} ({row['status']})"
            )


def cli(db, *args):
    result = subprocess.run(
        [sys.executable, "-I", "-m", "syndesmos", *args, "--db", db, "--json"],
        capture_output=True,
        check=False,
    )
    reply = json.loads(result.stdout)
    if result.returncode or reply["status"] != "ok":
        raise ValueError(f"{args[0]} failed: {reply['status']}")
    return reply


def check_queries(db, names):
    with closing(sqlite3.connect(db)) as conn:
        snapshot = conn.execute("SELECT id FROM snapshot").fetchone()[0]
        for name in names:
            offset = 0
            sites = []
            while True:
                page = cli(
                    db, "callers", name, "--limit", "10", "--offset", str(offset)
                )
                if page["snapshot"] != snapshot:
                    raise ValueError("Changed snapshot")
                target = page["definition"]
                if target["name"] != name:
                    raise ValueError(f"Wrong definition for {name}")
                sites.extend(
                    (
                        r.get("project_id", target["project_id"]),
                        r["file"],
                        r["line"],
                        r["caller"],
                    )
                    for r in page["callers"]
                )
                if "next_offset" not in page:
                    break
                if page["next_offset"] <= offset:
                    raise ValueError("Repeated page")
                offset = page["next_offset"]
            stored = conn.execute(
                """SELECT d.member,d.file,s.line,d.name FROM sites s
                JOIN definitions d ON d.id=s.owner WHERE s.target=? AND s.kind='CALLS'""",
                (target["id"],),
            )
            if Counter(sites) != Counter(stored):
                raise ValueError(f"Caller mismatch for {name}")


def check_candidates(db, name, results):
    """Check named leads across every page of a standalone map."""
    expected = Counter(
        (r["file"], r["line"], r["actual"][-1])
        for r in results
        if r["status"] == "uncertain"
    )
    actual = Counter()
    offset = 0
    with closing(sqlite3.connect(db)) as conn:
        snapshot = conn.execute("SELECT id FROM snapshot").fetchone()[0]
    while True:
        page = cli(db, "context", name, "--limit", "10", "--offset", str(offset))
        if page["snapshot"] != snapshot:
            raise ValueError("Changed snapshot")
        actual.update(
            (r["file"], r["line"], r["reason"]) for r in page["uncertain_callers"]
        )
        if not page["omitted"].get("uncertain_callers"):
            break
        if page.get("next_offset", 0) <= offset:
            raise ValueError("Missing candidate page")
        offset = page["next_offset"]
    if expected != actual:
        raise ValueError(f"Named candidate mismatch for {name}")


def check_graph(db, name):
    graph = cli(
        db, "graph", name, "--direction", "upstream", "--depth", "1", "--limit", "100"
    )
    diagram = graph["mermaid"].splitlines()
    nodes = {node["id"]: node["node"] for node in graph["nodes"]}
    start = graph["nodes"][0]["id"]
    if graph["nodes"][0]["name"] != name or graph["direction"] != "upstream":
        raise ValueError(f"Wrong graph selection for {name}")
    expected = defaultdict(list)
    with closing(sqlite3.connect(db)) as conn:
        if graph["snapshot"] != conn.execute("SELECT id FROM snapshot").fetchone()[0]:
            raise ValueError("Graph snapshot changed")
        incoming = {
            r[0]
            for r in conn.execute("SELECT owner FROM sites WHERE target=?", (start,))
        }
        if set(nodes) != incoming | {start} or graph["truncated"]:
            raise ValueError(f"Incomplete graph for {name}")
        for a, b, kind, origin, line in conn.execute(
            "SELECT owner,target,kind,origin,line FROM sites ORDER BY occurrence"
        ):
            if a in nodes and b in nodes:
                expected[nodes[a], nodes[b], kind, origin].append(line)
        warnings = conn.execute("SELECT count(*) FROM unresolved").fetchone()[0]
    actual = {
        (e["source"], e["target"], e["kind"], e["origin"]): (e["count"], e["lines"])
        for e in graph["edges"]
    }
    if len(actual) != len(graph["edges"]) or actual != {
        k: (len(v), v[:5]) for k, v in expected.items()
    }:
        raise ValueError(f"Graph disagrees with sites for {name}")
    arrows = Counter(
        f"  {a} -->|{origin} {kind} x{len(lines)}| {b}"
        for (a, b, kind, origin), lines in expected.items()
    )
    warning = f"Workspace unresolved {warnings}" + (
        " - partial coverage" if graph["missing"] else ""
    )
    if (
        arrows != Counter(s for s in diagram if " -->|" in s)
        or diagram[-1] != f'  coverage["{warning}"]'
    ):
        raise ValueError(f"Diagram disagrees with graph for {name}")
    small = cli(
        db, "graph", name, "--direction", "upstream", "--depth", "1", "--limit", "1"
    )
    if (
        small["snapshot"] != graph["snapshot"]
        or small["truncated"] != (len(nodes) > 1)
        or (" - truncated" in small["mermaid"]) != small["truncated"]
    ):
        raise ValueError(f"Wrong truncation warning for {name}")
    return {
        "nodes": len(nodes),
        "groups": len(expected),
        "occurrences": sum(map(len, expected.values())),
        "warnings": warnings,
    }


def edit(root, db, file, name, addition):
    before = store.run(db, name=name)["callers"]
    with (root / file).open("ab") as stream:
        stream.write(("\n" + addition + "\n").encode())
    if store.run(db, name=name)["status"] != "stale":
        raise ValueError(f"Missed edit to {file}")
    start = time.perf_counter()
    output = subprocess.check_output(
        [
            sys.executable,
            "-I",
            HERE / "refresh.py",
            "child",
            "refresh",
            "--db",
            db,
            "--json",
        ]
    )
    elapsed = round((time.perf_counter() - start) * 1000, 2)
    updated, counts = map(json.loads, output.splitlines())
    changes = updated["changes"]
    if (changes["added"], changes["modified"], changes["removed"]) != (
        0,
        1,
        0,
    ) or changes["files"][0]["file"] != file:
        raise ValueError(f"Wrong changed files for {file}")
    after = store.run(db, name=name)["callers"]
    if len(after) != len(before) + 1 or not any(
        r["caller"] == "audit_probe" and r["file"] == file for r in after
    ):
        raise ValueError(f"Missing new caller of {name}")
    clean = db.with_suffix(".rebuilt")
    store.run(clean, root)
    with (
        closing(sqlite3.connect(db)) as actual,
        closing(sqlite3.connect(clean)) as fresh,
    ):
        for table in (*store.TABLES, "details"):
            statement = f"SELECT * FROM {table}"
            if Counter(actual.execute(statement)) != Counter(fresh.execute(statement)):
                raise ValueError(f"Rebuild differs in {table} for {name}")
    return {
        **counts,
        "modified": file,
        "refresh_ms": elapsed,
        "size": db.stat().st_size,
    }


EDITS = {
    "pipdata": (
        "R/pd_deflation.R",
        "pd_deflation",
        "audit_probe <- function() pd_deflation()",
    ),
    "pipload": (
        "R/load_dlw_data.R",
        "load_gmd_valid_inv",
        "audit_probe <- function() load_gmd_valid_inv()",
    ),
    "cacheit": (
        "cacheit_examples.ado",
        "cacheit",
        "program define audit_probe\n    cacheit clean\nend",
    ),
    "do2screen-py": ("src/do2screen/trace.py", "trace", "def audit_probe(): trace()"),
}


def check_pin(root, revision):
    def git(*args):
        run = subprocess.run(
            ["git", "-C", root, *args], capture_output=True, check=False
        )
        if run.returncode:
            raise ValueError(f"Cannot verify {root.name} at {revision}")
        return run.stdout.strip()

    if (
        not root.is_dir()
        or git("rev-parse", "HEAD") != revision.encode()
        or git("rev-parse", "--show-prefix")
        or git("status", "--porcelain", "--ignored")
    ):
        raise ValueError(f"Need a clean {root.name} at {revision}")


def audit(parent, temp):
    from syndesmos.sources import sources

    if (
        not r_analyzer.version()
        or stata_analyzer.registry_version() != "0.6.0"
        or lineage.tracer_version() != "1.1.0"
    ):
        raise ValueError("Incomplete coverage. Need Rscript and the pinned Stata tools")
    for project, rev in PINS.items():
        check_pin(parent / project, rev)
    restricted = subprocess.run(
        [sys.executable, "-I", HERE.parent / "scripts/check_r_sites.py", parent],
        capture_output=True,
        check=False,
    )
    if restricted.returncode:
        raise ValueError("Restricted pipdata/pipload reference check failed")
    graphs, edits, sites = {}, {}, []
    for project in PINS:
        # Copy only eligible inputs. The index never reads Git metadata or datasets.
        root = temp / project
        for relative, data in sources(parent / project):
            dest = root / relative
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(data)
        db = temp / (project + ".sqlite")
        cli(db, "index", root)
        name = EDITS[project][1]
        check_queries(db, [name])
        graphs[project] = check_graph(db, name)
        if project in ("cacheit", "do2screen-py"):
            results = classify(db, [s for s in reference() if s.project == project])
            check_candidates(db, name, results)
            sites.extend(results)
    pair = temp / "paired.sqlite"
    cli(pair, "index", temp / "pipdata", "--project", temp / "pipload")
    sites.extend(
        classify(pair, [s for s in reference() if s.group in ("pip", "reverse")])
    )
    check_queries(pair, [*LOADERS, "pd_deflation"])
    with closing(sqlite3.connect(pair)) as conn:
        pairs = Counter(
            conn.execute("""
            SELECT a.name,b.name,a.file,s.line FROM sites s
            JOIN definitions a ON s.owner=a.id JOIN definitions b ON s.target=b.id
            WHERE s.package='pipload' AND a.member!=b.member AND s.kind='CALLS'""")
        )
    with (HERE / "pip-sites.csv").open(encoding="utf8") as stream:
        reference_pairs = Counter(
            (
                r["caller"].split("::")[1],
                r["target"].split("::")[1],
                r["file"],
                int(r["line"]),
            )
            for r in csv.DictReader(stream)
        )
    if pairs != reference_pairs:
        raise ValueError("Full paired checkout disagrees with the 53 explicit R sites")
    graphs["paired"] = check_graph(pair, "load_gmd_valid_inv")
    for project, spec in EDITS.items():
        edits[project] = edit(temp / project, temp / (project + ".sqlite"), *spec)
    return {
        "pins": PINS,
        "restricted": restricted.stdout.decode().strip(),
        "paired": {
            "sites": pairs.total(),
            "pairs": len({site[:2] for site in pairs}),
            "targets": len({site[1] for site in pairs}),
        },
        "summary": {
            group: Counter(r["status"] for r in sites if r["group"] == group)
            for group in ("pip", "reverse", "stata", "python")
        },
        "graphs": graphs,
        "edits": edits,
        "sites": sites,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "parent", type=Path, help="Folder containing the four clean pinned projects"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Reject losses against the reviewed reference",
    )
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result = audit(args.parent.resolve(), Path(tmp).resolve())
        print(json.dumps(result, sort_keys=True))
        if args.strict:
            require_progress(result["sites"])
    except (ValueError, store.Failure) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
