# Roadmap

The [SYN-001 caller map](docs/FIRST_TASK.md) is complete. Next up is SYN-002. These are backlog identifiers, independent of GitHub issue numbers. Each row is a reviewable change or a small sequence of related changes. Move a task to complete only with a reproducible check.

| ID | Work | Depends on | Evidence of completion |
|---|---|---|---|
| SYN-000 | Design and reference examples | — | Foundation check passes and the first task has explicit acceptance criteria |
| SYN-001 | **Complete** · Python calls, persistence and fresh queries | 000 | [17 offline tests](tests/test_cli.py) passed with `python -m unittest discover -s tests -v` on Linux, Python 3.12.14 and SQLite 3.53.1. B01 matched lines 13, 16 and 20. Rebuilds matched fresh databases after edits, additions, renames and deletions. Parse and compile errors, forced writer exit and concurrent edits preserved the last snapshot. |
| SYN-002 | Shared adapter contract and scoped identities | 001 | Multiple projects, same-name symbols and simultaneous worktrees stay separate |
| SYN-003 | Native R package analysis | 002 | Namespaces and shorthand definitions work. Compare with the 53 pinned PIP sites |
| SYN-004 | Stata command and program resolution | 002 | Literal calls, file drivers and unknown macros reported with locations |
| SYN-005 | Stata lineage through do2screen-py and the registry | 004 | Ordered and unordered tests preserve distinct evidence and unresolved blocks |
| SYN-006 | Refresh across sibling projects | 003, 005 | Watcher, startup reconciliation and metadata changes match a clean rebuild |
| SYN-007 | Query service, CLI and read-only MCP | 006 | Caller, impact, trace and status responses agree across clients |
| SYN-008 | Codex and Claude Code integration | 007 | Relevant context reaches both agents without explicit prompting. Setup and removal verified |
| SYN-009 | Workflow notes and decision history | 007 | Reviewed notes retain attribution. Evidence changes trigger review |
| SYN-010 | Scenario-specific observations | 007 | Import synthetic Python, R and Stata traces and retain order without raw data |
| SYN-011 | Optional GitNexus comparison | 002 | Compare the same cases with and without enrichment. Native tests pass without it |
| SYN-012 | Release assessment | 008–010 | Reproducible benchmark report, packaging and privacy checks, user decision on visibility |

## Delivery gates

**First development milestone** · SYN-001 and SYN-002. A developer can inspect a current local graph and tell what it missed. There is no dependency on a desktop editor or a network service.

**Research preview** · SYN-003 through SYN-006. A single workspace can link packages and scripts in all three languages. Use the [pilot](docs/PILOT.md) to identify regressions. Add `pipfun` and `stamp` only with explicit revision pins and independently checked reference cases.

**Agent preview** · SYN-007 through SYN-010. A clean machine can register the supported clients, receive context, investigate a change and remove the integration. Record unsupported environments explicitly. SYN-011 may run in parallel after the shared contract stabilizes.

**Public release decision** · Review dependency terms and attribution, choose a project license, check the distribution name and review repository history for private material. Document performance, failures and installation on Mac and Windows. Confirm the core remains useful without optional providers. Changing visibility or publishing packages requires a separate release decision.

## Later candidates

Mata, dynamic R dispatch, Python and R variable lineage, visual exploration and additional languages should compete for priority based on measured failures in real workflows.
