# Set up Syndesmos with a coding agent

Open a trusted checkout or extracted ZIP in a local coding agent with terminal access. A cloud session installs only on that cloud machine. Paste this request.

> From the Syndesmos root, run `python3 -I scripts/setup_agent.py check --json` (on Windows use `py -3`). If Python 3.11+ and SQLite are available, run the same command with `install` in place of `check`. Report the executable, demo result and optional analyzer availability. Leave PATH, projects, hooks and client settings alone.

## Try it with your agent

For a complete first test, choose **one** client. Close other sessions that might write its settings. From the Syndesmos folder run this command for Codex on macOS or Linux.

```sh
python3 -I scripts/setup_agent.py install --client codex --workspace survey --project examples/python
```

For Windows PowerShell use the same options with the Windows Python launcher.

```powershell
py -3 -I scripts/setup_agent.py install --client codex --workspace survey --project examples/python
```

Replace `codex` with `claude` for Claude Code, or `both` to configure both. The command installs the skill, registers only the bundled Python sample and adds a user-level read-only MCP server. It leaves hooks, watchers and trust decisions alone. Results can reach your agent's model provider. Use only projects you are authorized to share in this way.

Restart your client, review its trust prompts and ask this question.

> Use the syndesmos skill and the survey workspace. Check status, then find the callers of total. Give the file and line for each.

Expect **report** at `survey.py:13` and **baseline** at `survey.py:20`. If your agent cannot find the tools, run `codex mcp get syndesmos-survey` or `claude mcp get syndesmos-survey`. Check the client home, folder trust and whether the client needs restarting.

For your own project, use a new workspace name, replace the sample path with the quoted folder and repeat `--project` for each sibling. Omit the project flag for a previously registered name. Use `--client` alone for skill guidance without connecting a project.

## Where it lives

The installer uses Python's venv and pip under `~/.syndesmos/agent`. No activation or administrator rights are needed. Expect `demo` to say `passed`. Use the printed executable in place of `syndesmos` below. Quote paths with spaces and use `&` before a quoted executable in PowerShell. Keep the checkout for maintenance.

The source install may download build tools. For a disconnected machine, supply `--wheel PATH` with a trusted Syndesmos core wheel. Add `--stata` to a source install for the pinned dependencies (Git and network required). R analysis uses Rscript on PATH. See [first steps](GETTING_STARTED.md) to try individual languages.

## Upgrade, repair or uninstall

Close the clients and run from a trusted checkout. On Windows substitute `py -3` for `python3`.

| Goal | Command |
|---|---|
| Inspect the environment | `python3 -I scripts/setup_agent.py check` |
| Install code from an updated checkout | `python3 -I scripts/setup_agent.py upgrade` |
| Reinstall and restore missing managed files | `python3 -I scripts/setup_agent.py repair` |
| Remove managed client entries, skill and Python environment | `python3 -I scripts/setup_agent.py uninstall` |

The managed folder is reserved for this installer. Keep its `clients.json` ownership record intact. Upgrade and repair use the original client locations and remember the Stata option. For an offline core install give them the new or original `--wheel PATH`. Review an edited file and move your copy somewhere safe before retrying a conflict. If the runtime is damaged, repair it before removing managed integrations. Existing workspaces, observations and notes stay in `~/.syndesmos`. They can be used again after reinstalling.

The remaining sections cover **manual options**. Skip these after the one-command setup. Remove any manually installed plugins, standalone integrations and [optional hooks](DEVELOPMENT.md) separately before uninstalling their runtime. Avoid connecting the same map twice. If Codex reformats a generated block, review it and use `codex mcp remove syndesmos-research` for the example below.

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

## Connect read-only tools

Close other client sessions and run `syndesmos connect --workspace research --client both`. Select just `codex` or `claude` if preferred. This adds a user-level stdio server named `syndesmos-research` to Codex's config.toml or Claude Code's .claude.json (or existing legacy .config.json). Custom CODEX_HOME and CLAUDE_CONFIG_DIR are respected. Use only trusted absolute client directories. Claude JSON is reformatted. Conflicting entries stop the update.

Restart the client and check `codex mcp get syndesmos-research` or `claude mcp get syndesmos-research`. Try asking “Use Syndesmos to check research coverage and show the callers of total with file and line.” Tool results are visible to your agent and potentially its provider in any session with access. Connect only approved projects. No hooks or watchers are enabled. Use `disconnect` with the same flags to remove the matching entry.

## Optional native plugin

For clients with marketplace support choose this route **instead of installing the standalone skill and connecting MCP**. After registration, run `syndesmos plugin research`. This generates a private local marketplace containing the skill and stdio declaration. The engine stays in its virtual environment. Keep the generated files local because they contain absolute paths. Review the manifests and use the pair of commands for your client, replacing MARKETPLACE_PATH with the printed directory.

```sh
codex plugin marketplace add "MARKETPLACE_PATH"
codex plugin add syndesmos-research@syndesmos-research-local
```

```sh
claude plugin marketplace add "MARKETPLACE_PATH"
claude plugin install syndesmos-research@syndesmos-research-local
```

Restart and verify with `codex plugin list` or `claude plugin list`. Client trust controls still apply. Remove with `codex plugin remove syndesmos-research@syndesmos-research-local` or `claude plugin uninstall syndesmos-research@syndesmos-research-local` and then `codex plugin marketplace remove syndesmos-research-local` or `claude plugin marketplace remove syndesmos-research-local`. The local files remain for inspection.
