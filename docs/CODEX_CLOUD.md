# Start in Codex Cloud

## Prepare the environment

1. Select the `randrescastaneda/Syndesmos` repository in a Codex Cloud environment with access to its default branch. For the first task this is the only repository needed. If absent, check the GitHub connection's repository scope and the environment's repository selection.
2. Use Python 3.11 or newer with the standard `sqlite3` module. Verify that pip and an offline build backend such as setuptools are present if testing an editable installation. No R installation, Stata license, API key, MCP server, provider or live survey data is needed for the first task.
3. From the project root, run the following as an initial validation. It also works in a plain extracted folder.

```sh
python --version
python -c "import sqlite3; print(sqlite3.sqlite_version)"
python scripts/check_foundation.py
```

The final command should print `Foundation OK` with the reference counts. It validates documentation and fixtures. Keep core analysis and tests offline.

## Install and verify the Python CLI

In a fresh cloud checkout with setuptools and wheel support already available, reuse those build tools in a local environment. Activate the environment again in each new shell.

```sh
python -m venv --system-site-packages .venv
. .venv/bin/activate
python -m pip install --no-index --no-build-isolation -e .
python -m unittest discover -s tests -v
```

The [SYN-001 tests](../tests/test_cli.py) invoke the installed commands from outside the checkout. See the [README](../README.md) for a manual example and [first task](FIRST_TASK.md) for the acceptance criteria. No background service is needed. Check the [roadmap](../ROADMAP.md) before starting the next task.

## Workspace preview

Follow the [workspace guide](DEVELOPMENT.md) for R 4.5.0, the optional Stata dependencies and explicit refresh. CI runs the offline suite on three operating systems, an adapter job with the optional dependencies, and disposable client checks in the Windows and macOS jobs. See [contributing](../CONTRIBUTING.md) for the matrix and local commands. Review skipped tests when running locally.

## Later tasks

- Use the [shared contract](SYN-002.md) when adding adapters. Integrate schema changes in one branch first.
- Keep the runtime, registry and tracer pins reproducible. Use a licensed local installation for actual Stata execution tests. Keep synthetic samples in this project.
- Cloud tasks have isolated working files. Commit the evidence and instructions needed for the next task. Rebuild local indexes when a new environment lacks them.
- Simulate hook event input and output in cloud tests. Verify actual prompt injection, trust review, watcher lifecycle and uninstall on local macOS and Windows in both clients.

## References

[Codex Cloud environments](https://help.openai.com/en/articles/20001545-using-codex-cloud) · [Project instructions](https://developers.openai.com/codex/guides/agents-md/) · [Codex hooks](https://developers.openai.com/codex/hooks/) · [Claude Code hooks](https://code.claude.com/docs/en/hooks)
