"""Verify documentation, synthetic examples and pinned labels without running project code."""
from __future__ import annotations

import ast
import csv
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def check(ok: bool, detail: str) -> None:
    if not ok:
        raise SystemExit(f"Foundation check failed: {detail}")


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def docs() -> int:
    pages = sorted(ROOT.glob("*.md")) + sorted((ROOT / "docs").rglob("*.md"))
    required = {"VISION", "PRD", "ARCHITECTURE", "KNOWLEDGE_MODEL", "ROADMAP",
                "BENCHMARKS", "AGENTS", "README", "CLAUDE", "docs/CODEX_CLOUD",
                "docs/GETTING_STARTED", "docs/PILOT"}
    for key in required:
        check(ROOT / (key + ".md") in pages, f"missing {key}")
    for page in pages:
        content = page.read_text(encoding="utf-8")
        check(content.startswith("# "), f"title in {page.name}")
        check(content.count("```") % 2 == 0, f"unterminated code block in {page.name}")
        for block in re.findall(r"```json\n(.*?)\n```", content, re.S):
            json.loads(block)
        for link in re.findall(r"\]\(([^)]+)\)", content):
            if link.startswith(("https://", "#")):
                continue
            path = (page.parent / link.split("#")[0]).resolve()
            check(path.is_relative_to(ROOT) and path.exists(), f"{page.name} -> {link}")
    return len(pages)


def examples() -> None:
    tree = ast.parse(read("examples/python/survey.py"))
    calls = sorted((f.name, c.func.id, c.lineno) for f in tree.body
                   if isinstance(f, ast.FunctionDef) for c in ast.walk(f)
                   if isinstance(c, ast.Call) and isinstance(c.func, ast.Name))
    check(calls == [("baseline", "total", 20), ("report", "deflate", 16),
                    ("report", "total", 13)], "Python fixture call sites")
    check("prices::deflate" in read("examples/r/survey/R/report.R").splitlines()[3],
          "R caller")
    check(read("examples/r/prices/R/deflate.R").startswith("deflate <- " + chr(92) + "("),
          "R shorthand")
    manifest = json.loads(read("examples/stata/manifest.json"))
    check(manifest == {"version": 1, "files": ["clean.do", "deflate.do"]}, "Stata order")
    check([read("examples/stata/" + f).strip() for f in manifest["files"]] ==
          ["gen welfare = labor + transfers", "gen real_welfare = welfare / cpi"], "lineage")
    check(read("examples/stata/price_report.ado").splitlines()[1].strip() == "price_check",
          "Stata program call")
    check(read("examples/stata/dynamic.do").splitlines()[1].startswith(chr(96)), "macro")


def labels() -> None:
    with (ROOT / "benchmarks/pip-sites.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    sites = {(r["caller"], r["target"], r["file"], int(r["line"])) for r in rows}
    check(len(rows) == len(sites) == 53, "PIP sites")
    check(len({(a, b) for a, b, _, _ in sites}) == 45, "PIP pairs")
    check(len({b for _, b, _, _ in sites}) == 13, "PIP targets")
    check(all(a.startswith("pipdata::") and b.startswith("pipload::") and
              p.startswith("R/") and n > 0 for a, b, p, n in sites), "PIP schema")
    check({a for a, b, _, _ in sites if b == "pipload::load_gmd_valid_inv"} ==
          {"pipdata::pd_run_pipeline", "pipdata::pd_change_report", "pipdata::pd_process_data"},
          "PIP inventory callers")


if __name__ == "__main__":
    check(sys.version_info >= (3, 11), "use Python 3.11 or newer")
    count = docs()
    examples()
    labels()
    print(f"Foundation OK | {count} docs | Python, R, Stata | 53 sites, 45 pairs, "
          f"13 targets | SQLite {sqlite3.sqlite_version}")
