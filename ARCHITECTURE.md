# Architecture

People run the CLI (terminal commands) directly. A coding agent reads the [portable skill](src/syndesmos/SKILL.md) and runs those same commands with `--json`. Both paths reach the same analyzers and local SQLite database. The installer is separate because it must run before the package exists and after a damaged install.

## Why one interface

| Component | Decision |
|---|---|
| MCP tool server | Retired. All eight read operations forwarded to the same query code. Tool discovery and a restricted read surface helped clients without terminal access. Neither is required for the target clients. Use command help for discovery. The skill is guidance, not a permission sandbox. |
| Native plugins and prompt hooks | Retired. The plugins bundled a skill with another server declaration. Hooks also inspected prompts and reacted to edits. Dropping automatic injection avoids persistent settings, prompt handling and duplicate context. Agents request evidence explicitly. A focused query checks freshness and status adds coverage details. |
| Optional project guidance | An explicit `init` uses the same map selection and refresh logic. It checks marked sections in AGENTS.md and CLAUDE.md before changes. Only portable guidance belongs in the project. |
| Foreground watch | Retained for continuous refresh while files change outside the agent. It polls one selected map until interrupted. No automatic launch, service or startup settings. |
| Managed installation | Keeps Python isolated and works on Windows without shell activation. Tracks managed skills, selected extras and the last verified official update. Discovery reads local preferences. Only a separate release check or authorized installer contacts GitHub for updates. See [recovery](docs/MIGRATION.md). [Migration](docs/MIGRATION.md) uses the prior version for old settings. |
| Language tools | Python uses the standard library. R and Stata capabilities stay optional. The GitNexus comparison remains a separate benchmark, outside the product. |

## Project selection and writes

1. An explicit workspace name or database path takes priority. Otherwise inspect membership in local named and default databases. A unique matching folder or ancestor selects the map. Multiple matches require a choice. Unreadable metadata blocks implicit selection. Custom databases are always explicit. No second registry or project files are needed.
2. On first use, workspaces suggests a nearby project boundary or the current directory. Index the requested folder. Reject home and filesystem roots, overlapping members, redirected stores and databases inside a project. Bind project identity to the resolved path so checkouts stay separate.
3. Read eligible files without following links or running project code. Compare content fingerprints and tool versions. Reuse an unchanged snapshot (a saved map version). For a changed snapshot reuse Python, ordinary R and Stata program extraction by member, relative path, content and parser version. Python also keys on documentation settings. R and Stata read documentation separately on each rebuild. Stata file references retain only fingerprints of possible relative paths until matched against the current inventory. Verify the saved facts against a fingerprint of their key and contents before reuse. Reparse damaged entries and remove obsolete facts. Recompute R imports, exports, pipeline analysis, Stata file links and declared variable order. Relink the entire group. Snapshot-bound IDs require rewriting derived definitions and sites. On supported systems read through open directory handles and refuse links. Other systems use the portable path checks. Recheck before commit. A failed write rolls back. Queries check freshness before returning relationships.
   Optional Git labels live in the same database. Compare the checkout before
   and after analysis, then verify inputs before committing. Updating a label
   alone preserves the snapshot and history. Separate named maps distinguish
   linked worktrees. See [version selection](docs/DEVELOPMENT.md#compare-two-versions-of-a-project).
4. SQLite serializes writers. Graph updates replace derived tables only. Decisions and normalized run events stay separate and retain their original evidence. Refresh compares stored file fingerprints in the same transaction. It reports totals and up to 50 paths. See the [knowledge model](KNOWLEDGE_MODEL.md).

## Interpretation

Python reads syntax trees. R parses staged text in a clean Rscript process without loading the package. Stata uses the upstream command registry for programs and literal includes, and do2screen-py for variable dependencies under declared file order. [Coverage limits](docs/DEVELOPMENT.md) apply. Missing tools and unresolved constructs stay visible. The graph provides possible paths. A run describes one observation. A reviewed note records human intent.

One read transaction supplies context, search or graph after a single freshness check. The lexical ranker reads bounded metadata from SQLite and uses standard Python sets on every platform. No full-text extension, model or background process is needed. Graph uses the same definition selection and sites. Status, symbols and relationship queries expose bounded pages. Impact keeps one shortest path per upstream definition and stops at 1,000. Workspaces and build reports can grow with the project. Full source checks still cost time on large trees. Introduce more caching only with measured evidence and equivalent stale detection.

## Optional maintenance

The portable skill uses an optional local `updates_due` field on workspaces.
Analysis never runs a release check. A separate poll reserves the attempt in
`~/.syndesmos/updates.json` before a bounded, anonymous request to the official
latest release address. A three-second process limit covers slow name lookup
and response reads. Agents share the same preference, last attempt, notice
and one-use installation request. A local operating system lock excludes
competing writers and releases on exit. A second lock keeps recovery out
of a running staged installer. An interrupted replacement retains the existing
recovery directory. Use current installers for these protections.

The matching trusted installer consumes an Automatic request within 24 hours.
It resolves the published tag, verifies the commit archive, checks the exact
[maintenance declaration](docs/RELEASE.md#maintenance-eligibility-for-future-releases)
and compares build, Python, runtime and optional requirements before replacement.
This relies on the official publisher and GitHub, with no separate signing key.
As with manual updates, system Python runs outside the replaced environment.

Project maintenance uses the existing database membership, instruction planner
and reversible file edits. Preview reads settled maps without database writes.
Apply refreshes stale maps once per group and checks the resulting coverage.
The v0.3.1 reminder stays current. No additional registration store is needed.
