# SYN-001 · A persistent Python caller map

**Complete** · See the [offline acceptance suite](../tests/test_cli.py) and [installation instructions](../README.md).

**User outcome** · An economist can find every direct caller of a named function in one Python file, change the file and query it again from a new process without Git or a running server.

**Scope** · Implement P01, P02, P05 and P10 for an explicit local directory containing simple Python modules. Use the [Python fixture](../examples/python/survey.py) as the first case. Support same-module top-level named functions and direct bare calls. Explicitly diagnose unsupported targets. Full imports, nested scope resolution, other analyzers, MCP, watchers and installer integration have later tasks.

## Deliverables

- A minimal `pyproject.toml`, `src/syndesmos` package, `python -m syndesmos` entry and `syndesmos` console command. Use Python 3.11+, `ast`, `sqlite3` and standard-library runtime dependencies only.
- An offline test suite in `tests`, a short working example in the README and evidence for the completed roadmap row.
- A versioned SQLite store outside the project. Accept an explicit `--db` on all three commands so test runs never touch a real cache. Keep the selected root bound to the index. Reject a different root with a clear diagnostic in this first slice.

## Interface to implement

The following commands use two separate temporary directories. Copy the Python fixture to the first. Use the second for the database.

```sh
syndesmos index "sample project" --db "state/map.sqlite" --json
syndesmos status --db "state/map.sqlite" --json
syndesmos callers total --db "state/map.sqlite" --json
```

Return one JSON object on stdout in JSON mode, including for handled errors. Use stable ordering by relative file, line and name. Include schema version, status, snapshot digest and diagnostics. The caller result must contain these two records when the fixture is the only input.

```json
[
  {"caller":"report","target":"total","file":"survey.py","line":13,"origin":"static"},
  {"caller":"baseline","target":"total","file":"survey.py","line":20,"origin":"static"}
]
```

## Acceptance checks

1. A fresh process can answer from SQLite. Repeating an unchanged build gives identical facts, source digest and counts. Include at least one module that would raise if imported.
2. A temporary folder with spaces and no Git metadata works. Ignore virtual environments, hidden caches, credentials, non-Python files and escaping symlinks. Store no source bodies or file contents in diagnostics.
3. Modify, add, rename and delete a caller in a temporary copy. Before reindexing, status reports staleness and callers refuses to present stale results as current. Explicit reindex must match a clean build with no ghost edges. A full transactional refresh is sufficient here.
4. A syntax error or interrupted build cannot publish a partial snapshot as current. Keep the last good snapshot and report the failing relative path and line if known. Demonstrate recovery after a fix.
5. A known function with zero callers returns success and an empty list. Unknown names, ambiguous matches and stale indexes return distinct machine-readable statuses with nonzero exits. Retain unresolved dynamic calls separately.
6. Run the [foundation check](../scripts/check_foundation.py) and `python -m unittest discover -s tests -v`. Verify command execution in separate processes from outside the checkout. Include actual output summaries in the handoff.

**Stop at this boundary.** The task is complete when the above is reproducible and the limits are documented. SYN-002 owns cross-project identity and the shared adapter contract.
