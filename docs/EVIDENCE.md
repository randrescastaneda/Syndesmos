# Workflow decisions and run evidence

The evidence commands use the same local SQLite workspace as the graph. People and agents use the same commands. Create notes with non-sensitive summaries, never raw prompts or survey data. All clients granted access to the database can read these summaries.

## Explain a decision

**Agent** — “In the optional survey example, draft the assumption that CPI may be absent. Cite survey.py. Show me the claim and wait for my approval. After I approve it, draft the dependent rule for missing CPI.”

**Terminal** — Use the [optional household example](GETTING_STARTED.md#optional-example).

After the [workspace setup](DEVELOPMENT.md), start with a single project. For a multi-project database add `--project-id` from the path shown by `syndesmos workspaces` when creating a note. Subjects can name workflows as well as symbols.

```sh
syndesmos note cpi --author Analyst --author-type human --kind assumption --claim "CPI may be absent." --evidence survey.py --workspace survey --json
syndesmos explain cpi --workspace survey --json
```

In a new database the first draft has ID 1. Inspect the claim and its evidence before approving. The reviewer name records local attribution and provides no identity verification. The following commands illustrate deliberate review and a dependent proposal.

```sh
syndesmos review 1 --reviewer Analyst --workspace survey --json
syndesmos note report --kind decision --author Analyst --author-type human --claim "Keep the unadjusted total when CPI is absent." --depends-on 1 --evidence survey.py --workspace survey --json
syndesmos explain report --workspace survey --json
```

- Every submission starts as a draft, including human submissions. The default author type is agent. Cite at least one eligible relative file, a reviewed note ID, or both. Repeat `--evidence` and `--depends-on` as needed. File evidence records SHA-256 digests without storing file bodies.
- To revise a decision, submit a new note for the same subject with `--replaces ID` and fresh evidence. The old claim remains reviewed until deliberate approval of the replacement. History retains both authors, timestamps and original snapshot IDs.
- Changing or removing cited evidence, or superseding a supporting assumption, marks reviewed dependents `needs_review`, including indirect dependents. Stale evidence cannot be approved. Refresh stale source snapshots first. Propose a new revision citing the updated evidence. The graph refresh never rewrites decisions.

## Import a scenario

**Agent** — “Import the two sanitized summaries present.json and absent.json into survey. Compare the recorded events with possible calls to deflate and flag any gaps.”

**Terminal** — Use the commands below with existing summaries or create two synthetic files for practice.

Prepare **normalized event summaries only**. Capture the snapshot ID when recording each run. Use a new ID for every run, even when several runs share a scenario. For practice create present.json outside the project using the snapshot from status. Create absent.json by changing run_id to absent and scenario to cpi-absent and removing the last event. These fictional records are for the example only.

```json
{
  "version": 1, "run_id": "present", "scenario": "cpi-present",
  "snapshot": "REPLACE_WITH_EXAMPLE_SNAPSHOT", "coverage": "partial",
  "events": [
    {"sequence":1,"parent":null,"language":"python","file":"survey.py","symbol":"report"},
    {"sequence":2,"parent":1,"language":"python","file":"survey.py","symbol":"total"},
    {"sequence":3,"parent":1,"language":"python","file":"survey.py","symbol":"deflate"}
  ]
}
```

In a real import, never substitute the latest snapshot for the one that produced the run.

```sh
syndesmos status --workspace survey --json
syndesmos import-run present.json --workspace survey
syndesmos import-run absent.json --workspace survey
syndesmos runs --scenario cpi-present --workspace survey --json
syndesmos events absent --workspace survey --json
syndesmos events present --workspace survey --json
syndesmos callers deflate --workspace survey --json
```

The first run recorded three events and the second recorded two. Both leave the possible static call from report to deflate intact. A missing event never proves an unreachable path. The importer trusts the declared coverage and never executes or instruments code.

- Inputs are UTF-8 JSON files of at most 1 MiB with exactly the six top-level fields above. Use case-sensitive run and scenario labels of 1–64 ASCII letters, digits, dots, hyphens or underscores starting with a letter or digit. Keep identifiers non-sensitive. Coverage must be `partial`, `complete` or `unknown`.
- Supply 1–5,000 events in order. Each event requires a contiguous one-based sequence, parent sequence or null, project-relative file, language (`python`, `r` or `stata`) and symbol. Optional `project_id` and one-based definition `line` disambiguate indexed symbols. A parent must precede its child. Repeated calls remain distinct. See the [three-language fixture](../tests/test_runs.py).
- Unknown fields, duplicate JSON keys, mismatched snapshots, duplicate run IDs and unresolved events reject the entire import. Only normalized metadata and canonical indexed locations persist. Exclude survey values, arguments, credentials and log bodies from the input.
- The outer response describes the current workspace. Each run keeps its original snapshot and reports `outdated` after the graph changes. After refreshing, historical events still resolve to their original recorded locations.

The SQLite database stores decisions and runs separately from replaceable graph tables. Back it up privately with SQLite's backup API before removing or changing databases. Deleting it also removes the local review and observation history.
