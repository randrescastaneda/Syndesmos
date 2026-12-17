# Map-first review checklist

The stable v0.2.0 release is `787b21a642d0bf2c680cbae13f2f407505b24ddb`.
The original comparison below predates the [follow-up audit](../BENCHMARKS.md#recheck-93-public-call-sites).
Use the [v0.3.0 candidate](RELEASE.md) for the new commands.

| Requirement | Behavior and evidence |
|---|---|
| 1. Consult first | The [portable skill](../src/syndesmos/SKILL.md) and [optional project setup](DEVELOPMENT.md#optional-project-guidance) reuse existing discovery, explicit selection, stale checks and read-only boundaries. [First use](../tests/test_first_use.py) and [skill delivery](../tests/test_integrations.py) exercise the CLI. [Project tests](../tests/test_init.py) check opt-in instructions and recovery across sessions. |
| 2. Resolve and explain | On the pinned source, callers of resolve went from none to store.py line 124 and test_workspace.py lines 87 and 90. [Navigation tests](../tests/test_navigation.py) cover local imports, aliases, shadowing, classes, duplicate selection, per-site calls, a single inventory and test candidates. [R](../tests/test_r.py) and [Stata](../tests/test_stata.py) keep package, file, program and declared variable boundaries. |
| 3. Search | [Search](../src/syndesmos/search.py) ranks distinct query words, with extra weight for identifiers and parameters. Reasons and locations are inspectable. [Tests](../tests/test_navigation.py) exercise all three languages, documentation-only invalidation, privacy, opt-out and no overlap. The portable scorer runs without SQLite FTS5. |
| 4. Refresh | [Refresh benchmark](../benchmarks/refresh.py) and [clean comparisons](../tests/test_navigation.py) check file reuse and full relinking. [Rollback](../tests/test_cli.py), [worktrees](../tests/test_workspace.py), [watch](../tests/test_watch.py), [notes](../tests/test_notes.py) and [runs](../tests/test_runs.py) remain covered. A disposable v0.2.0 map returned stale, refreshed in place and retained a reviewed note and historical partial run. |
| 5. Draw | [Example and options](DEVELOPMENT.md#find-evidence) show grouping, filters, direction, repeated sites, cycles and limits. [Graph tests](../tests/test_navigation.py) compare callers, callees, impact, JSON and escaped Mermaid output. |
| 6. Update | [Managed update](MIGRATION.md#managed-updates-after-v020), [failure tests](../tests/test_update.py) and [wheel lifecycle](../tests/test_agent_setup.py) cover stable, tags, explicit main, moved commits, repeat use, rejected sources, edited skills and recovery. Disposable online v0.2.0 updates passed for two managed clients and separately for Stata registry 0.6.0 and do2screen-py 1.1.0. |
| 7. Verify | Use the [development checks](../README.md#start-development), [website checks](../website/README.md) and [measurements](../BENCHMARKS.md#map-first-comparison). The pinned pipdata and pipload run matched 53/53 sites, 45 pairs and 13 targets. The foundation check validates reference data separately. |

The installed development checkout passed 122 tests with the built wheel and
optional analyzers enabled, with no skips. The website build regenerated the
command reference and checked five pages, 184 links and 90 command lines.
Both source and wheel passed strict package checks.

Three independent reviews covered language analysis, navigation and managed
updates. The follow-up tests cover private and replaced Python bindings,
damaged saved facts, credential filtering, attached R documentation, graph
warnings, Stata assignment versions, missing modules and interrupted upgrades.
On the development checkout at `5a4499e`, the refreshed map identified
`refresh` at store.py line 204 and both test calls in test_workspace.py.

## Review in a disposable map

From the checkout with the development version installed, set MAP to an
unused database path outside this folder. Substitute its path for MAP below.

```sh
syndesmos index . --db MAP
syndesmos context resolve --depth 2 --db MAP --json
syndesmos graph resolve --direction both --depth 2 --format mermaid --db MAP
syndesmos search "household purchasing power" --db MAP --json
syndesmos search "deflate CPI real income" --db MAP --json
```

## Limits and deferred work

- Python links are static possibilities. A missing or dynamic consumer remains
  possible. See [language limits](DEVELOPMENT.md#check-missing-coverage).
  Test suggestions use caller paths and filenames. Context only lists current
  observations. History remains in runs and events.
- Relationship, graph and search queries still read all eligible contents. Changed maps still relink all
  sites and rewrite snapshot-bound rows. Ordinary R files and Stata programs reuse
  local facts. R pipelines and ordered Stata variable histories still use
  full analysis on changes. There is no incremental linking or model service.
- Search uses words only. The small expansion trial reached all four expected
  targets. No separate held-out semantic advantage was established. No model,
  semantic mode or model cache was implemented.
- Client guidance is voluntary. The disposable Codex and Claude homes had no
  signed-in sessions. No live agent trial or agent savings claim. Local checks
  ran on macOS with Python 3.14.4, SQLite 3.53.0 and R 4.6.2.
  GitHub also ran the original review revision `f6c62ec` on Windows and Linux.
- Managed online updates list known maps. Custom databases need an explicit
  path. Refresh is a separate authorized command. Direct offline wheel upgrades
  retain the previous manual recovery procedure.
