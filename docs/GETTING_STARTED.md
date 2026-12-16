# Your first project

## Install and verify

**Agent** — “Install Syndesmos on my computer.” Use a local coding agent with permission to run terminal commands. The [installation request](../README.md#use-an-ai-agent) identifies the official download. To try an unreleased copy, ask “Install Syndesmos from this trusted source folder and add its skill to this agent. Verify the setup.”

**Terminal** — Choose **Source code (zip)** under Assets on the [release page](https://github.com/randrescastaneda/Syndesmos/releases/latest). Use version 0.2.0 or newer for this guide or a trusted copy of this revision. Extract it and keep it for maintenance. Open the folder containing `pyproject.toml`. Use Python 3.11 or newer with SQLite, the local database. If check reports an older install see [migration](MIGRATION.md) first.

On macOS or Linux

```sh
python3 -I scripts/setup_agent.py check
python3 -I scripts/setup_agent.py install
syndesmos() { "$HOME/.syndesmos/agent/venv/bin/syndesmos" "$@"; }
syndesmos doctor
```

In Windows PowerShell

```powershell
py -3 -I scripts/setup_agent.py check
py -3 -I scripts/setup_agent.py install
function syndesmos { & "$HOME\.syndesmos\agent\venv\Scripts\syndesmos.exe" @args }
syndesmos doctor
```

The installer checks a temporary example and prints “Demo passed” and the command path. The function line gives that path a short name in this terminal only. Repeat that line in new terminals or use the full path. Doctor reports optional tools even if your project doesn't need them. See [setup and maintenance](AGENT_SETUP.md) for offline installation and skills.

## Map your project

**Agent** — “Use Syndesmos to map my current project. Explain how it works and flag any gaps.”

**Terminal** — Open the folder containing your code, then run

```sh
syndesmos workspaces
syndesmos index .
syndesmos status
syndesmos symbols
```

The dot means the current folder. An asterisk marks maps containing it. A workspace is a group of one or more folders. A match reuses its map. If several match, choose one with `syndesmos refresh --workspace NAME` and use the same selection on queries. For an unnamed map use `--db "PATH"`. A fresh map reports file and definition counts. Symbols are names such as functions, programs or variables. Pick one and [investigate its dependencies](DEVELOPMENT.md).

## Optional example

A fictional household earns 80 and receives 20 in transfers. The report totals both, while the baseline ignores transfers. The name `survey` below is arbitrary. It has no special meaning. Use another unused name throughout if needed.

**Agent** — “Map the bundled examples/python folder as survey. Who calls total, and what does each caller count?”

**Terminal** — From the source folder run

```sh
syndesmos register survey examples/python
syndesmos callers total --workspace survey
```

Expect `report` at survey.py line 13 and `baseline` at line 20. The shorter built-in demo uses different lines and cleans up its files. See [recording a decision](EVIDENCE.md).
