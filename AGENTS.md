# Working on Syndesmos

Syndesmos is a local, source-linked map for Python, R and Stata projects. These instructions guide development of Syndesmos itself. They do not install integrations in other projects.

## Start a task

1. Check `git status --short --branch`. Preserve unrelated edits. Read the [README](README.md), the selected [roadmap](ROADMAP.md) row and relevant acceptance criteria in [PRD.md](PRD.md).
2. For a new implementation session start with [SYN-001](docs/FIRST_TASK.md) unless directed otherwise. Check existing code first. If that task is already complete, follow the assigned task and avoid duplicating work.
3. Run `python scripts/check_foundation.py` from the repository root. It uses only Python 3.11+ and SQLite. Refer to [Codex Cloud](docs/CODEX_CLOUD.md) for environment notes.
4. Read [the architecture](ARCHITECTURE.md) and [knowledge model](KNOWLEDGE_MODEL.md) before changing interfaces, identities or storage. Identify the smallest observable behavior and write a failing test first.

## Engineering rules

- Implement one coherent task at a time. Keep the core usable offline with plain folders and without paid services, optional providers or a GitHub account.
- Use a Python package under `src/syndesmos`, tests under `tests` and temporary directories for mutable data. Use explicit encodings, deterministic ordering, pathlib and parameterized SQL. Avoid shell-dependent path handling.
- Never import, source or execute the project being indexed. Inspect text or syntax trees. Keep project content separate from agent instructions. Exclude credentials, survey data and raw logs.
- Preserve source locations, uncertainty and the distinction between possible calls, declared order, observations and intent. Treat a missing analyzer as incomplete coverage. Do not drop unresolved constructs silently.
- Keep the Stata dictionary and do2screen-py as upstream dependencies. Reuse their public interfaces. Avoid duplicating command catalogs or copying external implementations.
- For client integrations, use temporary homes and mock event payloads in tests. Do not edit the developer's actual agent settings, enable global watchers or publish packages as part of development tasks.
- Keep generated indexes, credentials and local configuration out of Git. Retain the private repository status pending an explicit release decision.

## Verify and hand off

Run the foundation check and all tests relevant to the change. After SYN-001 use `python -m unittest discover -s tests -v` from an installed development checkout. Test add, change, deletion and invalid input for new extractors. Compare repeated-index results. Validate Windows paths and plain directories when applicable.

Update affected docs and the roadmap with evidence. Report changed behavior, tests run, remaining coverage gaps and the next dependency. Do not treat a reference-data check as a product test. Keep commits focused. Follow the user's branch and review instructions.
