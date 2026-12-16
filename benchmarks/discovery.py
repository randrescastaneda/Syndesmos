"""Opt-in comparison of word matching and rule-based query expansion."""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sqlite3
import statistics
import sys
import tempfile
import time
import tracemalloc
from contextlib import closing
from pathlib import Path

from syndesmos import search, store
from syndesmos.query import query


HERE = Path(__file__).resolve().parent
METHODS = ("lexical", "expanded")
LANGUAGE = {
    "pipdata": "r",
    "pipload": "r",
    "cacheit": "stata",
    "do2screen-py": "python",
}
CASES = "bd1b7d6f5017cc2c20c9f1c7ac472d98413cc5bd2aac56dcf44daa495f737e98"


def validate_pins(pins):
    # The shared audit can move to a different release independently.
    digest = hashlib.sha256(json.dumps(pins, sort_keys=True).encode()).hexdigest()
    if digest != "7ea13832a8982a3dd51edbce29c1418aba306b50af5b55a47ddefe4fc989a280":
        raise ValueError("Source revisions differ from the predeclared comparison")


def cases():
    text = (HERE / "discovery.csv").read_text(encoding="utf8")
    if hashlib.sha256(text.encode()).hexdigest() != CASES:
        raise ValueError("Questions differ from the predeclared comparison")
    return list(csv.DictReader(io.StringIO(text)))


def expand(question, names):
    """Apply the frozen spelling rules without using labels or project names."""
    if question.strip() in names:
        return question
    words = re.findall(r"\b[a-z]+\b", question.lower())
    seen = set(words)
    extra = []
    for word in words:
        if len(word) < 4:
            continue
        if word.endswith("ies"):
            variant = word[:-3] + "y"
        elif word.endswith("y") and word[-2] not in "aeiou":
            variant = word[:-1] + "ies"
        elif word.endswith("s") and not word.endswith("ss"):
            variant = word[:-1]
        else:
            variant = word + "s"
        if variant not in seen:
            seen.add(variant)
            extra.append(variant)
            if len(extra) == 8:
                break
    return " ".join([question, *extra])


def key(item):
    return f"{item['file']}:{item['line']}:{item['name']}"


def retrieve(db, question, method):
    start = time.perf_counter()
    if method == "expanded":
        with closing(sqlite3.connect(db)) as conn:
            names = {
                v
                for pair in conn.execute(
                    "SELECT name, qualified_name FROM definitions JOIN details USING(id)"
                )
                for v in pair
            }
        question = expand(question, names)
    elif method != "lexical":
        raise ValueError("Unknown method")
    result = query(db, "search", name=question, limit=3)
    if result["status"] != "ok":
        raise ValueError("Cannot search this map")
    elapsed = (time.perf_counter() - start) * 1000
    items = result["results"]
    values = [(r["why"].get("exact"), r["score"]) for r in items]
    return dict(
        query=question,
        results=list(map(key, items)),
        tie=len(set(values)) < len(values),
        ms=round(elapsed, 3),
    )


def score(results, primary, alternative):
    labels = {primary: 2} if primary else {}
    if alternative:
        labels[alternative] = 1
    grades = [labels.get(name, 0) for name in results[:3]]
    rank = next((n for n, grade in enumerate(grades, 1) if grade), None)
    return dict(
        grades=grades,
        rank=rank,
        abstained=not results,
        recall=len(set(results[:3]) & labels.keys()) / len(labels) if labels else None,
    )


def label_info(db, label, question):
    """Check source labels and report actual overlap separately from ranking."""
    file, line, name = label.rsplit(":", 2)
    with closing(sqlite3.connect(db)) as conn:
        conn.row_factory = sqlite3.Row
        matches = store.rows(
            conn,
            store.SYMBOL.replace("m.end_line", "m.end_line,m.metadata")
            + " WHERE d.file=? AND d.line=? AND d.name=?",
            file,
            int(line),
            name,
        )
    if len(matches) != 1:
        raise ValueError(f"Expected one labeled target at {label}")
    target = matches[0]
    return dict(
        qualified_name=target["qualified_name"],
        documentation=json.loads(target["metadata"])["documentation"],
        overlap=bool(search.rank(matches, question)["results"]),
    )


def metrics(rows, method):
    all_scores = [row[method] for row in rows]
    valid = [s for s in all_scores if s["recall"] is not None]
    absent = [s for s in all_scores if s["recall"] is None]
    return dict(
        answerable=len(valid),
        first=sum(s["rank"] == 1 for s in valid),
        hits=sum(bool(s["rank"]) for s in valid),
        primary_hits=sum(2 in s["grades"] for s in valid),
        recall=statistics.mean(s["recall"] for s in valid) if valid else None,
        mrr=statistics.mean(1 / s["rank"] if s["rank"] else 0 for s in valid)
        if valid
        else None,
        absent=len(absent),
        false_answers=sum(not s["abstained"] for s in absent),
        exact_first=sum(
            row["category"] == "exact" and row[method]["rank"] == 1 for row in rows
        ),
    )


def comparison(rows):
    a, b = METHODS
    gained = sum(not row[a]["rank"] and bool(row[b]["rank"]) for row in rows)
    lost = sum(not row[b]["rank"] and bool(row[a]["rank"]) for row in rows)
    regressions = sum(
        row["category"] == "exact" and row[a]["rank"] == 1 and row[b]["rank"] != 1
        for row in rows
    )
    return dict(
        gained=gained,
        lost=lost,
        exact_losses=regressions,
        **{method: metrics(rows, method) for method in METHODS},
    )


def run_questions(db, questions):
    output = []
    for i, row in enumerate(questions):
        # Alternate order. Only the question and map can affect retrieval.
        phrase = row["question"]
        order = METHODS if i % 2 == 0 else reversed(METHODS)
        found = {m: retrieve(db, phrase, m) for m in order}
        labels = {
            k: label_info(db, k, phrase)
            for k in (row["primary"], row["alternatives"])
            if k
        }
        for hit in found.values():
            hit.update(score(hit["results"], row["primary"], row["alternatives"]))
        output.append(dict(row, labels=labels, **found))
    return output


def cost(db, phrases):
    # Warm once, then alternate order. Measure allocations separately.
    timings = {m: [] for m in METHODS}
    for method in METHODS:
        retrieve(db, phrases[0], method)
    for i, phrase in enumerate(phrases * 3):
        for method in METHODS if i % 2 == 0 else reversed(METHODS):
            timings[method].append(retrieve(db, phrase, method)["ms"])
    output = {}
    for method, samples in timings.items():
        peak = None
        if not tracemalloc.is_tracing():
            tracemalloc.start()
            try:
                for phrase in phrases:
                    retrieve(db, phrase, method)
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        output[method] = dict(
            n=len(samples),
            median_ms=statistics.median(samples),
            p95_ms=sorted(samples)[math.ceil(0.95 * len(samples)) - 1],
            peak_python_bytes=peak,
        )
    return output


def edit_probe(db, path):
    """After scoring, change just one line of a disposable test definition."""
    template = {
        ".R": "#' {}\ndiscovery_probe <- function() NULL",
        ".ado": "/// {}\nprogram define discovery_probe\nend",
        ".py": 'def discovery_probe():\n    """{}"""',
    }[path.suffix]
    prefix = path.read_bytes() + b"\n\n"
    old, new = "surveyoldword", "surveynewword"
    for word in (old, new):
        path.write_bytes(prefix + template.format(word).encode() + b"\n")
        start = time.perf_counter()
        store.run(db, reconcile=True, documentation="hash")
        elapsed = (time.perf_counter() - start) * 1000
        for method in METHODS:
            result = retrieve(db, word, method)["results"]
            if len(result) != 1 or not result[0].endswith(":discovery_probe"):
                raise ValueError("Missing documentation match")
            if word == new and retrieve(db, old, method)["results"]:
                raise ValueError("Stale documentation match")
    return round(elapsed, 3)


def summarize(rows):
    held = [r for r in rows if r["split"] == "heldout"]
    return dict(
        development=comparison([r for r in rows if r["split"] == "development"]),
        heldout=comparison(held),
        by_language={
            lang: comparison([r for r in held if LANGUAGE[r["project"]] == lang])
            for lang in sorted(set(LANGUAGE.values()))
        },
        multiple=comparison([r for r in held if r["alternatives"]]),
    )


def evaluate(parent, temp, audit):
    validate_pins(audit.PINS)
    questions = cases()
    if set(audit.PINS) != set(LANGUAGE) or {r["project"] for r in questions} != set(
        audit.PINS
    ):
        raise ValueError("Inconsistent project set")
    projects = {}
    rows = {"hash": [], "off": []}
    for project, revision in audit.PINS.items():
        root = temp / project
        audit.stage(parent / project, root, revision)
        db = temp / (project + ".sqlite")
        start = time.perf_counter()
        index = store.run(db, root, documentation="hash")
        elapsed = (time.perf_counter() - start) * 1000
        if index["status"] != "ok" or set(index["missing"]) - {"manifest.json"}:
            raise ValueError(f"Incomplete analyzers for {project}")
        project_cases = [row for row in questions if row["project"] == project]
        rows["hash"].extend(run_questions(db, project_cases))
        results = dict(
            revision=revision,
            missing=index["missing"],
            cold_ms=round(elapsed, 3),
            db_bytes=db.stat().st_size,
            warm=cost(db, [row["question"] for row in project_cases]),
        )
        store.run(db, reconcile=True, documentation="off")
        rows["off"].extend(run_questions(db, project_cases))
        results["edit_ms"] = edit_probe(db, root / audit.EDITS[project][0])
        projects[project] = results
    return dict(
        cases_sha256=CASES,
        projects=projects,
        semantic="unmeasured",
        summary={policy: summarize(output) for policy, output in rows.items()},
        questions=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "parent", type=Path, help="Folder containing four clean pinned checkouts"
    )
    args = parser.parse_args()
    # Isolated Python omits the script directory. Use only the sibling helper.
    sys.path.insert(0, str(HERE))
    import audit

    with tempfile.TemporaryDirectory() as folder:
        print(
            json.dumps(
                evaluate(args.parent.resolve(), Path(folder).resolve(), audit),
                sort_keys=True,
                indent=2,
            )
        )
