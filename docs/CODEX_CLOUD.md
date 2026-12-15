# Start in Codex Cloud

## Prepare the environment

1. Select the private `randrescastaneda/Syndesmos` repository in a Codex Cloud environment with access to its default branch. For the first task this is the only repository needed. If absent, check the GitHub connection's repository scope and the environment's repository selection.
2. Use Python 3.11 or newer with the standard `sqlite3` module. Verify that pip and an offline build backend such as setuptools are present if testing an editable installation. No R installation, Stata license, API key, MCP server, provider or live survey data is needed for the first task.
3. From the project root, run the following as an initial validation. It also works in a plain extracted folder.

```sh
python --version
python -c "import sqlite3; print(sqlite3.sqlite_version)"
python scripts/check_foundation.py
```

The final command should print `Foundation OK` with the reference counts. It validates documentation and fixtures. There is no product CLI at this stage. Keep network access off during core analysis and tests. Prepare any required build tools at environment setup time.

## First task to send

> Implement [SYN-001](FIRST_TASK.md) in this checkout. Read AGENTS.md first. Run the foundation check, add failing tests, then build the smallest offline Python call index and CLI that meet all acceptance criteria. Exercise edits, deletion, failure recovery and a non-Git path with spaces. Run the full tests. Update the roadmap and README with verified behavior and return a reviewable diff, test results and remaining limits. Leave publication and global agent settings untouched.

## Later tasks

- Use separate tasks for independent adapters after SYN-002. Agree on the shared data contract before concurrent implementation. Integrate schema changes in one branch first.
- Add a pinned R runtime for the R adapter and pinned registry and tracer dependencies for Stata analysis. Use a licensed local installation for actual Stata execution tests. Keep synthetic samples in this project.
- Cloud tasks have isolated working files. Commit the evidence and instructions needed for the next task. Rebuild local indexes when a new environment lacks them.
- Simulate hook event input and output in cloud tests. Verify actual prompt injection, trust review, watcher lifecycle and uninstall on local macOS and Windows in both clients.

## References

[Codex Cloud environments](https://help.openai.com/en/articles/20001545-using-codex-cloud) · [Project instructions](https://developers.openai.com/codex/guides/agents-md/) · [Codex hooks](https://developers.openai.com/codex/hooks/) · [Claude Code hooks](https://code.claude.com/docs/en/hooks)
