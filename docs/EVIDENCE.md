# Workflow decisions and run evidence

The evidence commands use the same local SQLite workspace as the graph. Only the CLI writes evidence. MCP provides the matching read-only queries. Create notes with non-sensitive summaries, never raw prompts or survey data. All clients granted access to the database can read these summaries.

## SYN-009 · Explain a decision

After the [workspace setup](DEVELOPMENT.md), start with a single project. For a multi-project database add `--project-id` from status when creating a note. Subjects can name workflows as well as symbols.

```sh
db="$(mktemp -d)/map.sqlite"
syndesmos index examples/python --db "$db" --json
syndesmos note cpi --author assistant --kind assumption --claim "CPI may be absent." --evidence survey.py --db "$db" --json
syndesmos explain cpi --db "$db" --json
```

In a new database the first draft has ID 1. Inspect the claim and its evidence before approving. The reviewer name records local attribution and provides no identity verification. The following commands illustrate deliberate review and a dependent proposal.

```sh
syndesmos review 1 --reviewer Analyst --db "$db" --json
syndesmos note report --kind decision --author Analyst --author-type human --claim "Keep the unadjusted total when CPI is absent." --depends-on 1 --evidence survey.py --db "$db" --json
syndesmos explain report --db "$db" --json
```

- Every submission starts as a draft, including human submissions. The default author type is agent. Cite at least one eligible relative file, a reviewed note ID, or both. Repeat `--evidence` and `--depends-on` as needed. File evidence records SHA-256 digests without storing file bodies.
- To revise a decision, submit a new note for the same subject with `--replaces ID` and fresh evidence. The old claim remains reviewed until deliberate approval of the replacement. History retains both authors, timestamps and original snapshot IDs.
- Changing or removing cited evidence, or superseding a supporting assumption, marks reviewed dependents `needs_review`, including indirect dependents. Stale evidence cannot be approved. Refresh stale source snapshots first. Propose a new revision citing the updated evidence. The graph refresh never rewrites decisions.

## SYN-010 · Import a scenario

Prepare **normalized event summaries only**. Capture the snapshot ID when recording each run. Use a new ID for every run, even when several runs share a scenario. Here is a synthetic example for the single-project database above. In a real import, never substitute the latest snapshot for the one that produced the run.

```sh
python - "$db" <<'PY'
import json
import subprocess
import sys
from pathlib import Path

db = sys.argv[1]
snapshot = json.loads(subprocess.check_output(
    ["syndesmos", "status", "--db", db, "--json"]))["snapshot"]
for case, symbols in [("present", ["report", "total", "deflate"]),
                      ("absent", ["report", "total"])]:
    events = [
        {"sequence": i, "parent": None if i == 1 else 1, "file": "survey.py",
         "language": "python", "symbol": symbol}
        for i, symbol in enumerate(symbols, 1)
    ]
    summary = {"version": 1, "run_id": case, "scenario": "cpi-" + case,
               "coverage": "partial", "snapshot": snapshot, "events": events}
    path = Path(db).with_name(case + ".json")
    path.write_text(json.dumps(summary), encoding="utf8")
    subprocess.run(["syndesmos", "import-run", path, "--db", db, "--json"], check=True)
PY
syndesmos runs --scenario cpi-present --db "$db" --json
syndesmos events absent --db "$db" --json
syndesmos events present --db "$db" --json
syndesmos callers deflate --db "$db" --json
```

The first run recorded three events and the second recorded two. Both leave the possible static call from report to deflate intact. A missing event never proves an unreachable path. The importer trusts the declared coverage and never executes or instruments code.

- Inputs are UTF-8 JSON files of at most 1 MiB with exactly the six top-level fields above. Use case-sensitive run and scenario labels of 1–64 ASCII letters, digits, dots, hyphens or underscores starting with a letter or digit. Keep identifiers non-sensitive. Coverage must be `partial`, `complete` or `unknown`.
- Supply 1–5,000 events in order. Each event requires a contiguous one-based sequence, parent sequence or null, project-relative file, language (`python`, `r` or `stata`) and symbol. Optional `project_id` and one-based definition `line` disambiguate indexed symbols. A parent must precede its child. Repeated calls remain distinct. See the [three-language fixture](../tests/test_runs.py).
- Unknown fields, duplicate JSON keys, mismatched snapshots, duplicate run IDs and unresolved events reject the entire import. Only normalized metadata and canonical indexed locations persist. Exclude survey values, arguments, credentials and log bodies from the input.
- The outer response describes the current workspace. Each run keeps its original snapshot and reports `outdated` after the graph changes. After refreshing, historical events still resolve to their original recorded locations.
- MCP adds read-only `explain`, `runs` and `events` tools. Supply the subject or run ID in `name`. Only `runs` accepts the optional `scenario` filter. Use the standard query pagination flags. No evidence mutation is exposed over MCP.

The SQLite database stores decisions and runs separately from replaceable graph tables. Back it up privately with SQLite's backup API before removing or changing databases. Deleting it also removes the local review and observation history.
