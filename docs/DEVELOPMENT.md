# Offline workspace guide

## Install

Start with the [installation and two-caller demo](../README.md#install-and-try-it). Python 3.11+ with SQLite runs the core. A source installation normally downloads build tools. The wheel installs offline. For editable development using preinstalled build tools, see the [Cloud guide](CODEX_CLOUD.md). Keep the environment trusted and outside the projects you plan to analyze.

### Choose language support

- Python works immediately. Run `syndesmos doctor` from the project directory to check the installation. The optional entries can be absent on a healthy core installation. If Stata is unexpectedly missing, run `python -m pip check` in the active environment and repeat the Stata install to repair missing dependencies.
- For R install base R with `Rscript` on PATH. Check `Rscript --version` in the same terminal. CI tests 4.5.0. The parser runs in a temporary directory with `--vanilla` and never loads the indexed packages.
- For Stata, install Git and run `python -m pip install ".[stata]"` in the same virtual environment from the checkout. On Windows use `.\.venv\Scripts\python.exe` in place of `python`. With uv, use `uv tool install --force ".[stata]"` from the checkout. Initial setup fetches the [pinned](../pyproject.toml) registry 0.6.0 and do2screen-py 1.1.0 from GitHub. No licensed runtime is used. The registry and tracer supply command metadata and variable provenance respectively.
- After changing tools, repeat the original index command. Check `projects[].missing` in JSON or read the coverage warnings in `status`. A missing analyzer can yield `unavailable` on a query.

### Diagnose, upgrade or remove

| Symptom | What to do |
|---|---|
| Command missing | Reactivate the virtual environment, or use its Python executable with `-I -m syndesmos demo`. Run `syndesmos --version` to confirm the selected install. |
| No index here | Run `syndesmos index .` in a project. Use the same directory for queries. If you set `--db`, supply it every time. |
| Stale results | Repeat your index command with the same project list. Fix any reported syntax error, then retry. |
| Unexpected callers | Check `status --json` and narrow by language or project ID. Unresolved diagnostics signal limits on coverage. |
| No client context | Run `syndesmos doctor --db PATH --home HOME` using the same interpreter and home as installation. Only an explicit `--home` inspects hook files. Configured means matching commands exist for all events. Check client trust separately. |

For an upgrade in place, update the trusted checkout and run `python -m pip install --upgrade .` or repeat the Stata installation command. For uv use `uv tool install --force .`. Back up local databases first. If the database format is incompatible, keep the original and select a new path. There is no automatic migration of notes and run history to a new database.

To remove the tool, stop watchers and [uninstall hooks](#codex-and-claude-code) before changing interpreters or removing the environment. Run `python -m pip uninstall syndesmos` in the same environment or `uv tool uninstall syndesmos`. This leaves databases in place. Use the path printed by `status` to identify the right one before deleting any private state.

## Create and query a workspace

For a single root the CLI defaults to `~/.syndesmos/<project-id>.sqlite`. The first root of an index command determines the default. Redirected default paths and databases missing the named project are rejected. Use an explicit external path for a custom location. Later commands use the current directory. For groups, choose an explicit external database per group. The following examples use a temporary folder in a POSIX shell. In PowerShell assign a fresh directory under the system temporary folder to `$state`. The CLI creates missing database parents.

```sh
state=$(mktemp -d)
db="$state/research.sqlite"
syndesmos index examples/python --project examples/r/prices --project examples/r/survey --project examples/stata --db "$db" --json
syndesmos status --db "$db" --json
syndesmos callers total --db "$db" --json
syndesmos callers deflate --language r --db "$db" --json
syndesmos callees driver.do --db "$db" --json
syndesmos impact total --depth 3 --db "$db" --json
syndesmos trace real_welfare --db "$db" --json
```

Expect Python callers `report` and `baseline`, the R caller `report` at line 4 and two Stata file drivers followed by the program call. The ordered lineage reaches labor, transfers and CPI through two statements. Origins distinguish possible static sites from declared order. There is no observed runtime evidence.

- Repeat `--project` to add explicit disjoint peers during creation. Keep the same set on refresh. Paths resolve to canonical directories. Each checkout has its own project ID even at the same commit. A new membership or incompatible storage version needs a new database. Do not share databases between machines or use an untrusted database.
- Supply `--project-id` from status to select the definition, and `--language python`, `r` or `stata` for call queries. An ambiguity includes candidate locations. A duplicate name within one member can still be ambiguous. File driver names use project-relative slash-separated paths.
- The source digest covers members, paths and bytes. Snapshot identity also covers analyzer configuration. Queries rehash all inputs and reject stale results. A full rebuild stages all facts before a second inventory. A failed member leaves the previous snapshot intact.
- Start `syndesmos watch --db "$db" --interval 2 --json` in a separate terminal for a foreground polling watcher. It reconciles on startup and retries after invalid edits. Stop with Ctrl+C. No service is installed. Restart after switching tools. Small projects are the current target. Refresh reads eligible files into memory and full scans cost more than incremental analysis.
- Query responses default to 50 records per collection. Use `--limit` from 1 to 100 and `--offset` with `next_offset`. Check that the snapshot stays the same across pages. The maximum offset is 1,000,000. If a further page would exceed it, the response reports `truncated` and suggests narrowing the query. Page through diagnostic details with status. Impact follows incoming calls and literal file drivers by breadth first search, records one shortest witness per symbol and stops at depth 3 by default, maximum 8, or 1,000 symbols. If truncated, continue at an affected symbol.

## Language coverage

Python uses the subset described in the [README](../README.md). Give each R package its own root with DESCRIPTION, NAMESPACE and R sources. For a package, only files under R/ provide definitions. The adapter handles ordinary named definitions, shorthand functions, explicit namespace calls, simple export, import and importFrom directives. Exported definitions are eligible only when package selection is unique. Explicit namespace calls in anonymous callbacks are grouped under their enclosing function with a diagnostic. Named nested scopes, arbitrary rebinding, generated namespaces, dispatch and nonstandard evaluation remain incomplete. Base and external symbols may appear as unresolved. The static site counts do not establish execution.

The Stata adapter handles simple single-line commands, literal file drivers and local programs. Macro targets and unsupported syntax produce diagnostics. Use a root-level [manifest](../examples/stata/manifest.json) with version 1 and an ordered list of eligible relative do files for lineage. Without it a directory has no global order. Only approved inputs are staged for tracing. Literal includes use generated local filenames. The adapter projects simple effects and dataset changes, preserves repeated occurrences and labels external inputs. Complex control flow, macros, continuation syntax, dynamic paths and some prefixes are outside this projection. Trace starts from the latest indexed version. Inspect diagnostics before relying on a partial slice.

## MCP

Start `syndesmos mcp --db "$db"` as a stdio server. In a client use the absolute installed executable and arguments `["mcp", "--db", "/absolute/path/to/research.sqlite"]`. The tools include `status`, `callers`, `callees`, `impact` and `trace`. See the [evidence guide](EVIDENCE.md) for explain, runs and events. The tool result contains the CLI JSON in a text block. Schema fields use underscores. There is no write tool or client-supplied database parameter. Use the CLI or watcher for refresh. Only connect trusted clients with access to the whole selected workspace.

## Codex and Claude Code

Install only for a trusted workspace. Use a virtual environment or uv. Hooks run under isolated Python, which excludes user-site installs. The installer checks that this interpreter can load the same copy of Syndesmos. Use one workspace per project for each client. Overlapping registrations can inject duplicate context. The doctor and uninstall commands match the selected database and interpreter only. To try both clients without changing your own settings, use a disposable home and launch the clients with their respective configuration directory overrides in a separate shell.

```sh
demo_home=$(mktemp -d)
syndesmos install --client codex --home "$demo_home" --db "$db"
syndesmos install --client claude --home "$demo_home" --db "$db"
syndesmos doctor --home "$demo_home" --db "$db"
export CODEX_HOME="$demo_home/.codex"
export CLAUDE_CONFIG_DIR="$demo_home/.claude"
```

The installer merges command groups into `.codex/hooks.json` or `.claude/settings.json` beneath the selected home. Review the commands and approve them through the client's normal trust UI. Start a fresh session inside a workspace member. For example ask “Which callers use total?” in the Python fixture. Use the same interpreter, home and database for removal. Client trust records belong to the client.

```sh
syndesmos uninstall --client codex --home "$demo_home" --db "$db"
syndesmos uninstall --client claude --home "$demo_home" --db "$db"
```

SessionStart reconciles the workspace. UserPromptSubmit and supported PreToolUse events select symbols by name or file. PostToolUse reconciles edits. Stop can warn about staleness. Hooks emit at most 3,000 characters of additional context and never request permission changes. They ignore unrelated directories. The hook does not persist prompts, tool input or source bodies. Injected metadata including relative paths and identifiers becomes visible to the chosen client and potentially its model provider. To disable, uninstall the hooks and stop the watcher. To exclude a project, bind a new database with only the desired members. Back up decision and run history first. After stopping clients and watchers, remove the disposable database and its SQLite sidecars to discard local state.

## Reproducible checks

Run `python scripts/check_foundation.py` and `python -m unittest discover -s tests -v` after installing. The adapter tests skip optional tools when absent. The client unit tests use synthetic payloads. For the pinned public R comparison place clean pipdata and pipload checkouts at the [pilot revisions](PILOT.md) under one directory and run `python scripts/check_r_sites.py PARENT`. The script copies only package sources and metadata into temporary folders.

The [workflow](../.github/workflows/tests.yml) also runs [real client smoke tests](../scripts/check_clients.py) with pinned CLI binaries, disposable homes, synthetic source and loopback model responses. The test verifies the exact Codex command and source before simulating trust in the temporary fixture. It checks that a caller absent from the prompt reaches each model request and that uninstall removes the generated hooks. This does not test interactive trust dialogs, paid model responses or client upgrades.
