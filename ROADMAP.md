# Roadmap

## Implemented

| Milestone | Evidence |
|---|---|
| SYN-000 to 002 · Local snapshots and project identity | [Python and rollback](tests/test_cli.py), [worktrees and isolation](tests/test_workspace.py) |
| SYN-003 to 005 · R and Stata | [R packages](tests/test_r.py), [Stata programs and ordered lineage](tests/test_stata.py), [pinned comparison](docs/PILOT.md) |
| SYN-006 to 010 · Refresh, queries, decisions and observations | [Foreground refresh](tests/test_watch.py), [queries](tests/test_query.py), [notes](tests/test_notes.py), [runs](tests/test_runs.py) |
| SYN-011 to 019 · Comparison, distribution and setup | [Optional benchmark](docs/GITNEXUS.md), [installer lifecycle](tests/test_agent_setup.py), [skills and named maps](tests/test_integrations.py). The v0.1 integrations were superseded by SYN-020. |
| SYN-020 · One CLI for people and agents | [Architecture](ARCHITECTURE.md), [skill](src/syndesmos/SKILL.md), [first use, discovery, ambiguity, symbols and change summaries](tests/test_first_use.py), [migration](docs/MIGRATION.md) |
| SYN-021 · Agent and Terminal documentation | [Generated reference and guide checks](website/README.md), [installation request](tests/test_install_prompt.py), [CI scope](tests/test_ci.py) |
| SYN-022 · Map-first navigation, lexical search, Python reuse and graph | [Import collisions, saved facts and graph coverage](tests/test_navigation.py), [Stata versions](tests/test_stata.py), [checks and measurements](docs/MAP_FIRST.md) |
| SYN-023 · Verified managed updates | [Same-version protection, interrupted updates and recovery](tests/test_update.py), [installed file checks](tests/test_agent_setup.py), [migration](docs/MIGRATION.md) |
| SYN-024 · Cross-language checks | [93 public call sites, five diagrams and four refreshed maps](BENCHMARKS.md#recheck-93-public-call-sites), [offline examples](tests/test_audit.py) |
| SYN-025 · Stata program punctuation | [Literal command and ambiguity checks](tests/test_stata.py), [ten cacheit calls and seven drivers](BENCHMARKS.md#recheck-93-public-call-sites) |
| SYN-026 · Python imports and nested functions | [Re-exports, local bindings and nested ownership](tests/test_navigation.py), [26 links and one named lead](BENCHMARKS.md#recheck-93-public-call-sites) |
| SYN-027 · R package and pipeline callers | [Internal calls and targets steps](tests/test_r.py), [supported forms and limits](docs/DEVELOPMENT.md) |
| SYN-028 · Focused query output | [Warnings, filters and complete pages](tests/test_query.py), [measured sizes](BENCHMARKS.md#focused-answers-and-warning-cost) |
| SYN-029 · Incomplete caller lists | [All candidate pages](tests/test_first_use.py), [grouped and standalone maps](docs/DEVELOPMENT.md#compare-a-standalone-map-with-a-grouped-map) |
| SYN-030 · Exact definitions and search | [Duplicate names and filtered pages](tests/test_navigation.py), [four public targets](BENCHMARKS.md#exact-definitions), [questions for later evaluation](benchmarks/discovery-protocol.md) |
| SYN-031 · Attached descriptions | [Formats and limits](docs/DEVELOPMENT.md#search-attached-descriptions), [privacy and refresh tests](tests/test_documentation.py), [coverage](BENCHMARKS.md#attached-descriptions) |
| SYN-032 · Purpose-based search evaluation | [Decision and measurements](BENCHMARKS.md#search-decision), [questions](benchmarks/discovery.csv), [offline scoring checks](tests/test_discovery.py) |
| SYN-033 · R file reuse | [Rebuild and rollback checks](tests/test_native_reuse.py), [export changes and costs](BENCHMARKS.md#r-file-reuse), [pipeline limits](docs/DEVELOPMENT.md#check-missing-coverage) |
| SYN-034 · Stata file reuse and ordered variables | [File selection and recovery](tests/test_native_reuse.py), [repeated includes](tests/test_stata.py), [replay counts](BENCHMARKS.md#stata-file-reuse) |
| SYN-035 · Refresh costs | [Measurements and decision](BENCHMARKS.md#remaining-refresh-costs), [work counts](tests/test_refresh_profile.py), [revision switches](tests/test_workspace.py) |
| SYN-036 · Git versions | [Saved versions and separate worktree maps](docs/DEVELOPMENT.md#compare-two-versions-of-a-project), [switches and recovery](tests/test_git_versions.py) |
| SYN-037 · Optional project guidance | [Two sessions and removal](docs/DEVELOPMENT.md#optional-project-guidance), [fresh checkout, interrupted edit and recovery](tests/test_init.py) |
| SYN-038 · Paired client evaluation | [Protocol, tasks and scoring](benchmarks/pilot.md), [offline checks](tests/test_pilot.py), [live measurements outstanding](BENCHMARKS.md#paired-client-pilot) |
| SYN-039 · v0.3.0 release | [Notes and publication gates](docs/RELEASE.md), [upgrade selection and recovery](docs/MIGRATION.md#managed-updates-after-v020), [same-version safeguards](tests/test_update.py) |
| SYN-040 · Focused agent guidance | [Read-only verification and stopping rule](src/syndesmos/SKILL.md), [installed skill](tests/test_integrations.py), [project reminder and v0.3.0 compatibility](tests/test_init.py) |
| SYN-041 · v0.3.1 release | [Release notes](docs/RELEASE.md#v031-release-notes), [updating project reminders](docs/MIGRATION.md#managed-updates-after-v020) |
| SYN-042 · v0.3.2 maintenance | [Shared policy](tests/test_maintenance.py), [installer](tests/test_update.py), [registered projects](tests/test_init.py), [three upgrade paths](scripts/check_upgrade.py), [publication](docs/RELEASE.md#v032-release-notes) |

## Release verification

The [PR 8 review](https://github.com/randrescastaneda/Syndesmos/pull/8) added [recovery and concurrent edit checks](tests/test_cli.py), [project selection and missing coverage checks](tests/test_first_use.py), [version, skill location and terminal shortcut tests](tests/test_agent_setup.py) and [command reference checks](website/README.md#what-changes-automatically).

Follow the [release checklist](docs/RELEASE.md) for each version. Keep natural-language trials in authorized Codex and Claude Code sessions separate from automated checks. Verify first use, selection among overlapping maps, missing tools and approval boundaries.

## Next priorities

Run the prepared client pilot in isolated sessions when account access is available. Keep ordinary search until broader evidence justifies a change.
