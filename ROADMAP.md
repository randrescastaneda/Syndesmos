# Roadmap

The [workspace guide](docs/DEVELOPMENT.md) describes the private preview through SYN-008. See the [evidence guide](docs/EVIDENCE.md) for workflow decisions and scenario histories through SYN-010. These are backlog identifiers, independent of GitHub issue numbers. Each row is a reviewable change or a small sequence of related changes. Move a task to complete only with a reproducible check.

| ID | Work | Depends on | Evidence of completion |
|---|---|---|---|
| SYN-000 | Design and reference examples | — | Foundation check passes and the first task has explicit acceptance criteria |
| SYN-001 | **Complete** · Python calls, persistence and fresh queries | 000 | [17 offline tests](tests/test_cli.py) passed with `python -m unittest discover -s tests -v` on Linux, Python 3.12.14 and SQLite 3.53.1. B01 matched lines 13, 16 and 20. Rebuilds matched fresh databases after edits, additions, renames and deletions. Parse and compile errors, forced writer exit and concurrent edits preserved the last snapshot. |
| SYN-002 | **Complete** · Shared adapter contract and scoped identities | 001 | [Contract](docs/SYN-002.md) and [workspace tests](tests/test_workspace.py) cover actual Git worktrees, package collisions, stable snapshots and rollback. |
| SYN-003 | **Complete** · Native R package analysis | 002 | [Synthetic tests](tests/test_r.py) and [pinned comparison](scripts/check_r_sites.py) with R 4.5.0 matched 53/53 sites, 45 pairs and 13 targets. |
| SYN-004 | **Complete** · Stata command and program resolution | 002 | [Program tests](tests/test_stata.py) verify two literal file destinations, local program calls and unresolved macros against registry 0.6.0. |
| SYN-005 | **Complete** · Stata lineage | 004 | [Lineage tests](tests/test_stata.py) verify the three external inputs, replacements, repeated includes and dataset boundaries with do2screen-py 1.1.0. |
| SYN-006 | **Complete** · Refresh across sibling projects | 003, 005 | [Watcher test](tests/test_watch.py) reconciles startup edits, invalid syntax, additions and deletion with a fresh rebuild. Polling is explicit. |
| SYN-007 | **Complete** · Query service, CLI and read-only MCP | 006 | [Query tests](tests/test_query.py) compare CLI and stdio results, cycle handling, pagination, stale detection and forbidden writes. |
| SYN-008 | **Complete** · Codex and Claude Code integration | 007 | [Hook tests](tests/test_hooks.py) and [client checks](scripts/check_clients.py) cover disposable installation, prompt context, refresh and uninstall. Trust simulation uses a local model fixture. |
| SYN-009 | **Complete** · Workflow notes and decision history | 007 | [Tests](tests/test_notes.py) cover attribution, conflicting revisions, evidence hashes and indirect dependencies. |
| SYN-010 | **Complete** · Scenario-specific observations | 007 | [Tests](tests/test_runs.py) cover ordered Python, R and Stata events, CPI-present and CPI-absent scenarios, partial coverage, rejection of raw fields and historical snapshots. |
| SYN-011 | **Complete** · Optional GitNexus comparison | 002 | [Six reference pairs](docs/GITNEXUS.md) yielded five native matches and six with optional candidates. Provider tests use synthetic output without Node. |
| SYN-012 | **Assessment complete** · Release readiness | 008–010 | [Installation checks, benchmark results and privacy review](docs/RELEASE.md). Keep private pending license, distribution and visibility decisions. |
| SYN-013 | Agent-assisted installation and environment detection | 012 | Inspect prerequisites without writes, install in isolation and verify a demo |
| SYN-014 | Codex and Claude Code skills | 013 | Install and remove the shared skill without overwriting user edits |
| SYN-015 | Named workspace registration | 014 | Register a folder or siblings once, then query and refresh by name from any directory |
| SYN-016 | Automatic MCP configuration | 015 | Connect both clients to read-only tools and preserve unrelated settings |
| SYN-017 | Native plugin packaging | 016 | Validate private local packages for both clients using a shared engine |
| SYN-018 | Unified maintenance | 017 | Upgrade, repair and uninstall integrations while retaining workspace evidence |

## Delivery gates

**First development milestone** · SYN-001 and SYN-002. A developer can inspect a current local graph and tell what it missed. There is no dependency on a desktop editor or a network service.

**Research preview** · SYN-003 through SYN-006. A single workspace can link packages and scripts in all three languages. Use the [pilot](docs/PILOT.md) to identify regressions. Add `pipfun` and `stamp` only with explicit revision pins and independently checked reference cases.

**Agent preview** · SYN-007 through SYN-010. A clean machine can register the supported clients, receive context, investigate a change and remove the integration. Record unsupported environments explicitly. SYN-011 may run in parallel after the shared contract stabilizes.

**Private pilot** · [Installed CLI and hook results](docs/PRIVATE_PILOT.md) cover four pinned projects, seven selected call sites and the R refresh exercise. Use the [installation and test guide](docs/GETTING_STARTED.md) to measure first-use success with consenting analysts.

**Public release decision** · Review dependency terms and attribution, choose a project license, check the distribution name and review repository history for private material. Document performance, failures and installation on Mac and Windows. Confirm the core remains useful without optional providers. Changing visibility or publishing packages requires a separate release decision.

## Later candidates

Mata, dynamic R dispatch, Python and R variable lineage, visual exploration and additional languages should compete for priority based on measured failures in real workflows.
