# Product requirements

**Status** · Proposed v1 contract. IDs are stable references for tasks and tests. See the [roadmap](ROADMAP.md) for sequencing.

## A complete session

After one setup, an economist opens a folder and asks an agent to change a price adjustment. Syndesmos identifies the checkout, finds likely entry points and injects a short list of affected callers and variables. The agent checks the relevant source and tests. An edit in another window triggers a refresh. If evidence changed during the task, the next answer states which snapshot it used.

## Required behavior

| ID | Requirement | Acceptance example |
|---|---|---|
| P01 | Discover projects within allowed roots, including plain folders, sibling packages and Git worktrees. | Two branches open at once produce separate answers. No project files are created by default. |
| P02 | Resolve definitions, possible callers, callees and impact paths. | Two callers of `total` appear with distinct files or lines. A repeated name returns disambiguation options. |
| P03 | Link explicit R namespace calls and declared imports to local packages when resolvable. | The [R example](examples/r/survey/R/report.R) reaches the shorthand definition in `prices`. An absent dependency remains an external reference. |
| P04 | Map Stata programs, file execution and variable lineage. | The [Stata workflow](examples/stata/driver.do) links to a local ado program and ordered files. The variable query reaches three external inputs. An arbitrary macro target stays unknown. |
| P05 | Refresh after create, edit, rename, deletion, pull, checkout and tool upgrades. | An old caller disappears after replacement. Edits made while the watcher was stopped are caught on reopening. |
| P06 | Supply context automatically in both agents. | A normal prompt with no tool name receives relevant evidence. Repeating installation adds no duplicate hooks. Removal preserves unrelated user settings. |
| P07 | Give a human and an agent the same graph answers. | CLI JSON and read-only MCP responses agree on snapshot, locations, kind and uncertainty. |
| P08 | Keep recorded runs separate from static predictions. | Two synthetic runs with and without CPI retain their own event sequences. Unobserved paths remain possible. |
| P09 | Explain purpose with provenance. | A revised assumption marks a dependent note for review. An automatically drafted explanation cannot replace a reviewed decision. |
| P10 | Respect privacy and resource budgets. | Excluded data, credential files and out-of-root symlinks never appear in indexes or context. A failed lookup returns promptly with an actionable status. |

## Target interaction

These commands describe the intended interface. Only the first task's subset is scheduled for initial implementation.

| Command | Intended result |
|---|---|
| `syndesmos index PATH` | Build or reconcile a local snapshot |
| `syndesmos status` | Identify the active project, freshness and analyzer coverage |
| `syndesmos callers NAME` / `callees NAME` | Direct relationships with supporting locations |
| `syndesmos impact NAME` | Bounded upstream paths, ambiguity and affected tests |
| `syndesmos trace VARIABLE` | Variable derivation, source order and dataset boundaries |
| `syndesmos explain NAME` | Purpose, evidence and conditional behavior |
| `syndesmos watch PATH` | Keep a workspace current independently of agent sessions |
| `syndesmos doctor` | Check available runtimes, adapters, hooks and graph health |

## Failure behavior

- Unknown name, ambiguous name, missing language support, partial scan and verified zero callers must be distinguishable.
- If a file cannot be parsed, report its path and coverage gap. Avoid implying full coverage.
- Return a bounded result and a way to continue when a graph is large. Never silently drop a branch.
- Allow users to disable automatic injection, exclude a project, inspect what was shared and remove its local cache.

## Priorities

Python, R and Stata have equal standing at v1. Begin with the smallest Python implementation to test persistence and lookup without requiring external tools. Complete the three-language tests before declaring the first cross-language milestone. Evaluate richer control flow, Mata and R/Python variable lineage after the core contracts stabilize.
