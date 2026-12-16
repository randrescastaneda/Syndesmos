# Syndesmos

**Understand what holds your code together.**

Syndesmos gives Codex and Claude Code a current, source-linked map of functions and selected data transformations across Python, R and Stata projects. A folder of scripts is enough.

**[Release v0.1.0](https://github.com/randrescastaneda/Syndesmos/releases/tag/v0.1.0).** The [workspace guide](docs/DEVELOPMENT.md) covers Python, native R package analysis, Stata programs and ordered variable lineage, polling refresh, read-only MCP tools and opt-in hooks for both clients. See [decision and run evidence](docs/EVIDENCE.md) to review attributed assumptions and compare scenario-specific events separately from static predictions. See the [private pilot](docs/PRIVATE_PILOT.md) for results on four pinned projects.

[Website and documentation](https://randrescastaneda.github.io/Syndesmos/) · [Worked examples](https://randrescastaneda.github.io/Syndesmos/examples.html) · [CLI reference](https://randrescastaneda.github.io/Syndesmos/reference.html)

## Install and try it

For manual setup, get the [latest release](https://github.com/randrescastaneda/Syndesmos/releases/latest) from GitHub. Under **Assets**, choose **Source code (zip)**. You can download it without a GitHub account. For v0.1.0, follow the [current installation guide](https://randrescastaneda.github.io/Syndesmos/docs.html#agent-install) even if the README inside the ZIP refers to the original private preview.

### Paste this into your local coding agent

Start in any folder. Your agent downloads the selected version, installs Syndesmos and tests the sample. A cloud session installs on the cloud machine.

<!-- install-prompt -->
```text
Install Syndesmos locally from https://github.com/randrescastaneda/Syndesmos
using the official release. No Git checkout is needed.
Never request tokens in chat.
Use the latest stable GitHub Release unless I specify an exact tag.
Stop on access errors or missing releases. Never substitute a branch.
Resolve the tag to a commit. Download its GitHub ZIP, check the ZIP comment
matches that commit and extract safely to a new folder under ~/.syndesmos/sources.
From the extracted root use Python 3.11+ with -I to run scripts/setup_agent.py check --json.
If a different version is installed, report it and stop. Otherwise run
scripts/setup_agent.py install --sample --json with the same Python and -I.
Add --client codex in Codex or --client claude in Claude Code. Configure only this client.
Leave my projects, PATH, hooks and trust settings alone. Preserve conflicting settings.
Verify the installed version matches the release. Use the returned executable to run
callers total --workspace survey. Expect report at survey.py:13 and baseline at survey.py:20.
Report version, commit, paths, test results and any restart or trust step.
```

To pin a version, add `Use exact tag v0.1.0` or choose another [release tag](https://github.com/randrescastaneda/Syndesmos/releases). See the [agent guide](docs/AGENT_SETUP.md) for GitHub downloads, client settings and maintenance.

### Install manually

**First time?** Follow the [step-by-step installation and test guide](docs/GETTING_STARTED.md) for Windows, macOS or Linux. It starts with a ZIP download and includes expected results for Python, R and Stata.

Use **Python 3.11 or later** with SQLite. From a trusted copy of this repository, run these commands. The core needs no R, Stata, GitNexus, API key or background service.

**macOS or Linux**

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
syndesmos demo
```

**Windows PowerShell** (no activation script needed)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
$syndesmos = (Resolve-Path .\.venv\Scripts\syndesmos.exe).Path
& $syndesmos demo
```

The demo uses a temporary project, finds `report` and `baseline` calling `total`, then cleans up. Run `syndesmos doctor` to see which optional analyzers are available. In PowerShell use `& $syndesmos` in place of `syndesmos` in the examples below.

**Already use uv?** Run `uv tool install .` from the checkout for a persistent isolated command. If the command is missing from PATH, run `uv tool update-shell` and reopen the terminal.

**Installing offline?** Download and extract the `syndesmos-wheel` artifact from a successful full [Tests run](https://github.com/randrescastaneda/Syndesmos/actions/workflows/tests.yml) on a reviewed main revision or release tag. Sign in to download Actions artifacts. New CI wheels expire after seven days. Never install a PR artifact as a release. From the extracted folder, use the virtual environment steps above and replace `install .` with `install --no-index --find-links . syndesmos`. Keep the environment after installation. In a new terminal, reactivate it on macOS or Linux, or set `$syndesmos` to the full path of the executable on Windows. See the [workspace guide](docs/DEVELOPMENT.md) for R, Stata, updates and removal.

## Map a project

For your own project, open a terminal in its directory, run `syndesmos index .` and then `syndesmos callers NAME` with an actual function name. Use `syndesmos status` to check coverage.

The source checkout also includes a small example. The offline wheel includes the built-in demo only. From the checkout, run the following commands.

```sh
cd examples/python
syndesmos index .
syndesmos callers total
syndesmos status
```

Expect four definitions, three static call sites and these two possible callers.

```text
survey.py:13  report -> total
survey.py:20  baseline -> total
```

Return to the checkout with `cd ../..`. The default database lives under `~/.syndesmos`. Its name depends on the absolute project directory. Run queries from that same directory, including after `index PATH`. The index command prints the database path. Use `--db PATH` on each command to select another database or work from anywhere. Keep databases outside the indexed directories and private, especially if you store notes or run histories.

- After edits, repeat `syndesmos index .` to refresh a stale map. A failed parse leaves the previous snapshot intact.
- For missing tools, run `syndesmos doctor`. For a list of commands use `syndesmos --help`. Add `--json` to obtain machine-readable results.
- Only run Python from a trusted environment. Inside an unfamiliar project use the installed command with a trusted PATH and no project entries in PYTHONPATH, or `python -I -m syndesmos` from your trusted virtual environment. Isolated mode excludes the working directory and ignores PYTHONPATH.

### Reading results

JSON includes `schema_version`, `status`, `digest` and `diagnostics`. A stale digest identifies the stored snapshot. Errors without a snapshot result use null. Only `ok` exits zero. A known function can have an empty `callers` list. An unknown name returns `unknown`, and multiple definitions return `ambiguous` with candidate locations. Locations use relative paths and one-based lines.

- Static sites indicate possible calls. The analyzer reads source without importing it. It resolves bare calls in top-level function bodies to definitions in the same file, including async functions. Each occurrence counts separately.
- Check diagnostics for unresolved calls and unsupported scopes. The map excludes nested scopes, methods, comprehensions, decorators, defaults and import resolution. Dynamic dispatch and arbitrary rebinding remain outside its model. Counts of unresolved items include scope diagnostics. Results cover the selected subset only.
- Select a small project. Each query scans eligible files. Use `--limit` and `--offset` to page through matches and diagnostics. Discovery skips hidden entries, symlinks, common build and environment directories, and conventional credential names such as `secrets.py` and `credentials.py`. Filename filters cannot identify arbitrary private data. Keep sensitive inputs out of the selected folder. The database holds paths, hashes, identifiers and locations without source bodies.

## What should an agent know before it edits?

Suppose you ask it to change the way a survey adjusts for prices. The agent should be able to tell you which calculations use the adjustment, when a program skips it and what to test. Every answer should point back to a definition, a call site, a documented decision or a recorded run.

| Question | Evidence in this project |
|---|---|
| Does every report adjust for prices? | [Python](examples/python/survey.py) returns the unadjusted total when CPI is missing. |
| Which package performs the calculation? | [The R caller](examples/r/survey/R/report.R) explicitly invokes [the prices package](examples/r/prices/R/deflate.R). |
| Where does real welfare come from? | [The Stata manifest](examples/stata/manifest.json) orders two files that link the result to labor, transfers and CPI. |

These examples describe the same idea in three languages. A shared concept alone does not establish that one program calls another.

## Start development

Read [AGENTS.md](AGENTS.md), [contributing and CI](CONTRIBUTING.md) and the [Codex Cloud guide](docs/CODEX_CLOUD.md). For development use `python -m pip install -e .` in the active environment, then run both checks from the checkout.

```sh
python scripts/check_foundation.py
python -m unittest discover -s tests -v
```

The foundation check validates reference data. The test suite exercises the [SYN-001 contract](docs/FIRST_TASK.md) in temporary projects. The [workspace specification](docs/SYN-002.md) describes identity and isolation. See the [roadmap](ROADMAP.md) for evidence and the next milestones.

## Design guide

| Document | What it decides |
|---|---|
| [Vision](VISION.md) | Who the project serves and why |
| [Product requirements](PRD.md) | User stories and acceptance criteria |
| [Architecture](ARCHITECTURE.md) | Local indexing, language adapters and agent integration |
| [Knowledge model](KNOWLEDGE_MODEL.md) | Identity, relationships, provenance and uncertainty |
| [Roadmap](ROADMAP.md) | Order of work and release gates |
| [Benchmarks](BENCHMARKS.md) | Correctness, refresh behavior and cost of agent tasks |
| [Agent guide](AGENTS.md) | How to make and verify changes here |

## Name and distribution

The Greek *syndesmos* (σύνδεσμος) means [a bond that holds things together](https://www.billmounce.com/greek-dictionary/syndesmos). See the [release assessment](docs/RELEASE.md) for installation results. The project is independent of GitNexus.

## License

Syndesmos is licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE) and [third-party notices](THIRD_PARTY_NOTICES.txt) for attribution.
