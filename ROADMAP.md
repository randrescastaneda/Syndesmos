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

## Release verification

The [PR 8 review](https://github.com/randrescastaneda/Syndesmos/pull/8) added [recovery and concurrent edit checks](tests/test_cli.py), [project selection and missing coverage checks](tests/test_first_use.py), [version, skill location and terminal shortcut tests](tests/test_agent_setup.py) and [command reference checks](website/README.md#what-changes-automatically).

Follow the [release checklist](docs/RELEASE.md) for each version. Keep natural-language trials in authorized Codex and Claude Code sessions separate from automated checks. Verify first use, selection among overlapping maps, missing tools and approval boundaries.

## Next priorities

Measure full-scan and discovery costs on larger projects before adding caching. Prioritize wider Python resolution, dynamic R calls or additional variable lineage using observed failures.
