# Set up Syndesmos with a coding agent

Open a trusted checkout or extracted ZIP in a local coding agent with terminal access. A cloud session installs only on that cloud machine. Paste this request.

> From the Syndesmos root, run `python3 -I scripts/setup_agent.py check --json` (on Windows use `py -3`). If Python 3.11+ and SQLite are available, run the same command with `install` in place of `check`. Report the executable, demo result and optional analyzer availability. Leave PATH, projects, hooks and client settings alone.

The installer uses Python's venv and pip under `~/.syndesmos/agent`. No activation or administrator rights are needed. Expect `demo` to say `passed`. Use the printed executable in place of `syndesmos` below. Quote paths with spaces and use `&` before a quoted executable in PowerShell. Keep the checkout for maintenance.

The source install may download build tools. For a disconnected machine, supply `--wheel PATH` with a trusted Syndesmos core wheel. Add `--stata` to a source install for the pinned dependencies (Git and network required). R analysis uses Rscript on PATH. See [first steps](GETTING_STARTED.md) to try individual languages.

## Add guidance to a client

Run `syndesmos skill install --client both` for Codex and Claude Code or select `codex` or `claude`. Restart the client. Ask it to use the syndesmos skill to check coverage before investigating callers. The skill supplies instructions only. Use `skill status` or `skill remove` with the same client flag. Files live in the user skills folders under `~/.agents` and `~/.claude` (or CLAUDE_CONFIG_DIR). Modified copies are preserved.

## Register projects once

```sh
syndesmos register research "/path/to/analysis" "/path/to/helpers"
syndesmos workspaces
syndesmos status --workspace research
syndesmos callers total --workspace research
syndesmos refresh --workspace research
```

Replace the example paths and symbol. One folder is enough. Use disjoint folders, never your home directory. Names start with a lowercase letter and use up to 40 lowercase letters, digits, underscores or hyphens. The same folders can be registered again. Use a different name for different membership. The database under `~/.syndesmos/workspaces` stores membership, notes and observations. Refresh after edits. Existing `--db` and directory-based workflows remain available separately.
