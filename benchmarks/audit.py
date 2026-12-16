"""Optional audit of pinned public projects. Never import or run their code."""

import argparse
import csv
import json
import os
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
from syndesmos.graph import label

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
        for (
            pid,
            file,
            line,
            name,
            tid,
            target,
            path,
            start,
            reason,
            owner,
        ) in conn.execute("""
            SELECT a.member,a.file,s.line,s.spelling,b.member,b.name,b.file,b.line,s.reason,a.name
            FROM sites s JOIN definitions a ON a.id=s.owner
            LEFT JOIN definitions b ON b.id=s.target WHERE s.kind='CALLS'
            ORDER BY s.occurrence"""):
            found[labels[pid], file, line, name].append(
                (labels.get(tid), target, path, start, reason, owner)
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
        if (
            row["group"] == "python"
            and row["file"] == "tests/test_derivation_evidence.py"
        ):
            if (
                row["status"] != "missing"
                and row["actual"][-1] != "inspect_example.<locals>.inspect"
            ):
                raise ValueError("Regression in nested Python call owner")
            allowed.add("uncertain")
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


def check_definition(conn, item):
    stored = conn.execute(
        "SELECT member,language,file,line,name,kind FROM definitions WHERE id=?",
        (item["id"],),
    ).fetchone()
    if stored != tuple(
        item[k] for k in ("project_id", "language", "file", "line", "name", "kind")
    ):
        raise ValueError("Definition disagrees with the map")


def pages(conn, db, command, name, section):
    snapshot = conn.execute("SELECT id FROM snapshot").fetchone()[0]
    offset = 0
    while True:
        page = cli(db, command, name, "--limit", "10", "--offset", str(offset))
        if page["snapshot"] != snapshot or page["definition"]["name"] != name:
            raise ValueError("Changed snapshot or wrong selection")
        check_definition(conn, page["definition"])
        yield page
        if command == "context" and not page["omitted"].get(section):
            return
        if command == "callers" and "next_offset" not in page:
            return
        if page.get("next_offset", 0) <= offset:
            raise ValueError("Missing or repeated page")
        offset = page["next_offset"]


def check_queries(db, names):
    with closing(sqlite3.connect(db)) as conn:
        for name in names:
            sites = Counter()
            for page in pages(conn, db, "callers", name, "callers"):
                target = page["definition"]
                sites.update(
                    (
                        r.get("project_id", target["project_id"]),
                        r["file"],
                        r["line"],
                        r["caller"],
                        r["target"],
                        r["origin"],
                    )
                    for r in page["callers"]
                )
            stored = conn.execute(
                """SELECT d.member,d.file,s.line,d.name,s.spelling,s.origin FROM sites s
                JOIN definitions d ON d.id=s.owner WHERE s.target=? AND s.kind='CALLS'""",
                (target["id"],),
            )
            if sites != Counter(stored):
                raise ValueError(f"Caller mismatch for {name}")


def check_candidates(db, name):
    """Check every named lead in this standalone map, even outside the reviewed set."""
    with closing(sqlite3.connect(db)) as conn:
        actual = Counter()
        for page in pages(conn, db, "context", name, "uncertain_callers"):
            actual.update(
                (r["file"], r["line"], r["caller"], r["reason"])
                for r in page["uncertain_callers"]
            )
        # Older maps store the literal spelling only.
        aliases = set()
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='candidate_names'"
        ).fetchone():
            aliases.update(
                r[0]
                for r in conn.execute(
                    "SELECT occurrence FROM candidate_names WHERE name=?", (name,)
                )
            )
        expected = (
            tuple(row[:4])
            for row in conn.execute(
                """SELECT d.file,s.line,d.name,s.reason,s.spelling,s.occurrence FROM sites s JOIN definitions d ON d.id=s.owner
                WHERE s.target IS NULL AND s.kind='CALLS' AND d.language=?""",
                (page["definition"]["language"],),
            )
            if row[4] == name or row[5] in aliases
        )
        if Counter(expected) != actual:
            raise ValueError(f"Named candidate mismatch for {name}")


def check_graph(db, name):
    with closing(sqlite3.connect(db)) as conn:
        full = check_projection(conn, db, name, 100)
        check_projection(conn, db, name, 1)
        return full


def check_projection(conn, db, name, limit):
    graph = cli(
        db,
        "graph",
        name,
        "--direction",
        "upstream",
        "--depth",
        "1",
        "--limit",
        str(limit),
    )
    nodes = {node["id"]: node["node"] for node in graph["nodes"]}
    start = graph["nodes"][0]["id"]
    if (
        graph["nodes"][0]["name"] != name
        or graph["direction"] != "upstream"
        or graph["depth"] != 1
    ):
        raise ValueError(f"Wrong graph selection for {name}")
    snapshot = conn.execute("SELECT id FROM snapshot").fetchone()[0]
    incoming = {
        r[0] for r in conn.execute("SELECT owner FROM sites WHERE target=?", (start,))
    }
    visible = {start} if limit == 1 else incoming | {start}
    truncated = len(incoming | {start}) > limit
    if (
        set(nodes) != visible
        or len(nodes) != len(graph["nodes"])
        or graph["truncated"] != truncated
        or graph["snapshot"] != snapshot
    ):
        raise ValueError(f"Incomplete graph for {name}")
    lines = ["flowchart LR", f"  %% snapshot {snapshot}"]
    for node in graph["nodes"]:
        check_definition(conn, node)
        gaps = conn.execute(
            """SELECT count(*) FROM unresolved u JOIN definitions d ON
            u.member=d.member AND u.file=d.file JOIN details m ON d.id=m.id
            WHERE d.id=? AND (u.caller=d.name OR (d.kind='file' AND u.caller IS NULL))
            AND u.line BETWEEN d.line AND m.end_line""",
            (node["id"],),
        ).fetchone()[0]
        if node["unresolved"] != gaps:
            raise ValueError("Wrong node warnings")
        title = f"{node['project_id'][:8]} {node['file']}:{node['line']} {node['name']}"
        if gaps:
            title += f" unresolved {gaps}"
        lines.append(f'  {node["node"]}["{label(title)}"]')
    expected = defaultdict(list)
    for a, b, kind, origin, line in conn.execute(
        "SELECT owner,target,kind,origin,line FROM sites ORDER BY occurrence"
    ):
        if a in nodes and b in nodes:
            expected[nodes[a], nodes[b], kind, origin].append(line)
    actual = {
        (e["source"], e["target"], e["kind"], e["origin"]): (e["count"], e["lines"])
        for e in graph["edges"]
    }
    if len(actual) != len(graph["edges"]) or actual != {
        k: (len(v), v[:5]) for k, v in expected.items()
    }:
        raise ValueError(f"Graph disagrees with sites for {name}")
    for (a, b, kind, origin), occurrences in expected.items():
        lines.append(f"  {a} -->|{origin} {kind} x{len(occurrences)}| {b}")
    warnings = conn.execute("SELECT count(*) FROM unresolved").fetchone()[0]
    warning = f"Workspace unresolved {warnings}"
    if graph["missing"]:
        warning += " - partial coverage"
    if truncated:
        warning += " - truncated"
    lines.append(f'  coverage["{warning}"]')
    if (
        graph["counts"]["unresolved"] != warnings
        or graph["mermaid"].splitlines() != lines
    ):
        raise ValueError(f"Diagram disagrees with graph for {name}")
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
    updated, counts = measured(db, "refresh")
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
    compare_clean(db, root, name)
    return {**counts, "modified": file}


def measured(db, *args):
    start = time.perf_counter()
    output = subprocess.check_output(
        [sys.executable, "-I", HERE / "refresh.py", "child", *args, "--db", db, "--json"]
    )
    elapsed = round((time.perf_counter() - start) * 1000, 2)
    reply, counts = map(json.loads, output.splitlines())
    counts["refresh_ms" if args[0] == "refresh" else "index_ms"] = elapsed
    counts["size"] = db.stat().st_size
    return reply, counts


def compare_clean(db, root, name, projects=()):
    clean = db.with_suffix(".rebuilt")
    clean.unlink(missing_ok=True)
    store.run(clean, root, projects=projects)
    with (
        closing(sqlite3.connect(db)) as actual,
        closing(sqlite3.connect(clean)) as fresh,
    ):
        for table in (*store.TABLES, "details", "candidate_names", "r_candidates"):
            if table in ("candidate_names", "r_candidates") and not fresh.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone():
                continue  # Older installations predate these optional tables.
            statement = f"SELECT * FROM {table}"
            if Counter(actual.execute(statement)) != Counter(fresh.execute(statement)):
                raise ValueError(f"Rebuild differs in {table} for {name}")
    for cmd in ("context", "search", "graph"):
        if cli(db, cmd, name) != cli(clean, cmd, name):
            raise ValueError(f"Rebuild differs for {cmd} {name}")


def check_export(temp, pair):
    name = "load_gmd_valid_inv"
    namespace = temp / "pipload" / "NAMESPACE"
    original = namespace.read_bytes()
    changed = original.replace(b"export(load_gmd_valid_inv)", b"export(load_gmd_valid_XYZ)")
    stat = namespace.stat()
    before = cli(pair, "context", name)
    if changed == original or len(before["callers"]) != 3:
        raise ValueError("Expected three consumers of the exported function")
    stages = []
    for data, expected in ((changed, 0), (original, 3)):
        namespace.write_bytes(data)
        os.utime(namespace, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        if store.run(pair, name=name)["status"] != "stale":
            raise ValueError("Missed a same-size NAMESPACE change")
        _, counts = measured(pair, "refresh")
        page = cli(pair, "context", name, "--limit", "100")
        if len(page["callers"]) != expected or counts["r_files"]:
            raise ValueError("Wrong exported caller count or unnecessary R parse")
        if not expected:
            warnings = [r for r in page["uncertain_callers"] if r["reason"] == "target not exported"]
            if len(warnings) != 3:
                raise ValueError("Missing export diagnostics")
        elif cli(pair, "context", name) != before:
            raise ValueError("Restoring the export changed the original snapshot")
        compare_clean(pair, temp / "pipdata", name, [temp / "pipload"])
        stages.append(dict(counts, callers=expected))
    return stages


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
        or git("status", "--porcelain", "--ignored", "--untracked-files=all")
        or any(
            entry and entry[:1] != b"H"
            for entry in git("ls-files", "-v", "-z").split(b"\0")
        )
    ):
        raise ValueError(f"Need a clean {root.name} at {revision}")


def check_stata(db):
    """Guard the full literal caller set and the existing test drivers."""
    expected = Counter((s.file, s.line) for s in reference() if s.group == "stata")
    drivers = [("run_tests.ado", 64, "test/test_utils.ado")]
    for file, lines in (
        ("run_tests.ado", (82, 91, 100)),
        ("test/run_tests.do", (24, 41, 58)),
    ):
        for line, suite in zip(lines, ("bugs", "core", "advanced"), strict=True):
            drivers.append((file, line, f"test/unit/test_units_{suite}.do"))
    with closing(sqlite3.connect(db)) as conn:
        programs = conn.execute(
            "SELECT count(*) FROM definitions WHERE kind='program'"
        ).fetchone()[0]
        actual_drivers = Counter(
            conn.execute("""
            SELECT a.file,s.line,b.file FROM sites s JOIN definitions a ON s.owner=a.id
            JOIN definitions b ON s.target=b.id WHERE s.kind='EXECUTES_FILE'""")
        )
    if programs != 39 or actual_drivers != Counter(drivers):
        raise ValueError("Stata program or file driver mismatch")
    callers = store.run(db, name="cacheit")["callers"]
    if Counter((s["file"], s["line"]) for s in callers) != expected:
        raise ValueError("Unexpected cacheit calls")
    return {"programs": programs, "drivers": len(drivers), "calls": len(callers)}


def stage(source, root, revision):
    """Copy eligible inputs only. Verify the pinned checkout around the copy."""
    from syndesmos.sources import sources

    check_pin(source, revision)
    for relative, data in sources(source):
        dest = root / relative
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(data)
    check_pin(source, revision)


def ordered_stata(temp):
    """Replay declared order in a disposable copy of the shipped example."""
    from syndesmos.sources import sources

    root = temp / "ordered"
    for relative, data in sources(HERE.parent / "examples" / "stata"):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    db = temp / "ordered.sqlite"
    manifest = root / "manifest.json"
    original = manifest.read_bytes()
    changed = json.loads(original)
    changed["files"].reverse()
    results = {}
    for step, parses, replays in (
        ("cold", 5, 1), ("unchanged", 0, 0), ("reorder", 0, 1),
        ("restore", 0, 1), ("edit", 1, 1),
    ):
        if step == "reorder":
            manifest.write_text(json.dumps(changed), encoding="utf8")
        elif step == "restore":
            manifest.write_bytes(original)
        elif step == "edit":
            with (root / "price_report.ado").open("ab") as stream:
                stream.write(b"\n* Extra comment\n")
        args = ("index", root) if step == "cold" else ("refresh",)
        _, counts = measured(db, *args)
        if (counts["stata_files"], counts["lineage_replays"], counts["lineage_files"]) != (
            parses, replays, 4 * replays
        ):
            raise ValueError(f"Unexpected ordered file counts after {step}")
        trace = cli(db, "trace", "real_welfare")
        inputs = {r["input"]: r for r in trace["lineage"] if r["variable"] == "real_welfare"}
        if set(inputs) != {"welfare", "cpi"}:
            raise ValueError(f"Unexpected direct inputs after {step}")
        if step == "reorder":
            if inputs["welfare"]["reason"] != "unbound" or trace["external"] != ["cpi"]:
                raise ValueError("Reused a future definition after reordering scripts")
        elif trace["external"] != ["cpi", "labor", "transfers"]:
            raise ValueError(f"Wrong external inputs after {step}")
        results[step] = dict(counts, external=trace["external"])
    return results


def audit(parent, temp, strict=False):
    if (
        not r_analyzer.version()
        or stata_analyzer.registry_version() != "0.6.0"
        or lineage.tracer_version() != "1.1.0"
    ):
        raise ValueError("Incomplete coverage. Need Rscript and the pinned Stata tools")
    for project, rev in PINS.items():
        stage(parent / project, temp / project, rev)
    restricted = subprocess.run(
        [sys.executable, "-I", HERE.parent / "scripts/check_r_sites.py", parent],
        capture_output=True,
        check=False,
    )
    if restricted.returncode:
        raise ValueError("Restricted pipdata/pipload reference check failed")
    graphs, edits, sites = {}, {}, []
    builds = {}
    stata = None
    for project in PINS:
        root = temp / project
        db = temp / (project + ".sqlite")
        _, cold = measured(db, "index", root)
        _, unchanged = measured(db, "refresh")
        builds[project] = dict(cold=cold, unchanged=unchanged)
        name = EDITS[project][1]
        check_queries(db, [name])
        graphs[project] = check_graph(db, name)
        if project == "cacheit" and strict:
            stata = check_stata(db)
        if project in ("cacheit", "do2screen-py"):
            results = classify(db, [s for s in reference() if s.project == project])
            check_candidates(db, name)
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
    export = check_export(temp, pair) if strict else None
    for project, spec in EDITS.items():
        edits[project] = edit(temp / project, temp / (project + ".sqlite"), *spec)
        if strict and project in ("pipload", "pipdata"):
            if (edits[project]["r_files"], edits[project]["r_batches"]) != (1, 1):
                raise ValueError("Expected exactly one changed R file")
    if strict:
        phases = [builds["cacheit"]["cold"], builds["cacheit"]["unchanged"], edits["cacheit"]]
        if [c["stata_files"] for c in phases] != [13, 0, 1] or any(
            c["lineage_replays"] for c in phases
        ):
            raise ValueError("Unexpected parsing or ordered replay on cacheit")
    return {
        "ordered": ordered_stata(temp) if strict else None,
        "builds": builds,
        "export": export,
        "pins": PINS,
        "stata": stata,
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
            result = audit(args.parent.resolve(), Path(tmp).resolve(), args.strict)
        print(json.dumps(result, sort_keys=True))
        if args.strict:
            require_progress(result["sites"])
    except (ValueError, store.Failure) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
