# Syndesmos

**Understand what holds your code together.**

Syndesmos gives Codex and Claude Code a current, source-linked map of functions and selected data transformations across Python, R and Stata projects. A folder of scripts is enough. Git history adds context when it exists.

**Stage · Private agent preview.** The [workspace guide](docs/DEVELOPMENT.md) covers Python, native R package analysis, Stata programs and ordered variable lineage, polling refresh, read-only MCP tools and opt-in hooks for both clients. See [decision and run evidence](docs/EVIDENCE.md) to review attributed assumptions and compare scenario-specific events separately from static predictions. The [pilot](docs/PILOT.md) tested specific approaches independently.

## What should an agent know before it edits?

Suppose you ask it to change the way a survey adjusts for prices. The agent should be able to tell you which calculations use the adjustment, when a program skips it and what to test. Every answer should point back to a definition, a call site, a documented decision or a recorded run.

| Question | Evidence in this project |
|---|---|
| Does every report adjust for prices? | [Python](examples/python/survey.py) returns the unadjusted total when CPI is missing. |
| Which package performs the calculation? | [The R caller](examples/r/survey/R/report.R) explicitly invokes [the prices package](examples/r/prices/R/deflate.R). |
| Where does real welfare come from? | [The Stata manifest](examples/stata/manifest.json) orders two files that link the result to labor, transfers and CPI. |

These examples describe the same idea in three languages. A shared concept alone does not establish that one program calls another.

## Try the Python caller map

Use Python 3.11+ with SQLite. From the checkout, activate a development environment with pip and setuptools (64+ with wheel support). The runtime uses only the standard library. These shell commands install from local build tools and keep the demo project and database in a temporary directory.

```sh
python -m pip install --no-index --no-build-isolation -e .
demo=$(mktemp -d)
mkdir "$demo/sample project"
cp examples/python/survey.py "$demo/sample project/"
db="$demo/state/map.sqlite"
syndesmos index "$demo/sample project" --db "$db" --json
syndesmos status --db "$db" --json
syndesmos callers total --db "$db" --json
```

Expect four definitions and three static call sites. The two callers of `total` are `report` at line 13 and `baseline` at line 20. Use a writable database outside the selected projects. Choose a fresh path if an older development build created your index or if the CLI reports `incompatible`. SQLite may need to recover an interrupted transaction on the first query.

Run `python -m syndesmos` only from a trusted directory. Python can import a local file such as `ast.py` before the CLI starts. Inside an unfamiliar project, use `python -I -m syndesmos` from a trusted virtual environment with Syndesmos installed. Isolated mode excludes the working directory and ignores `PYTHONPATH`.

Change the copy and run `status` or `callers` again. Both rehash the selected paths and bytes and return `stale` until you repeat `index`. Each full rebuild replaces the snapshot in a single transaction after a second digest check. A parse failure reports the relative file and available line, leaving the previous snapshot intact.

### Reading results

JSON includes `schema_version`, `status`, `digest` and `diagnostics`. A stale digest identifies the stored snapshot. Errors without a snapshot result use null. Only `ok` exits zero. A known function can have an empty `callers` list. An unknown name returns `unknown`, and multiple definitions return `ambiguous` with candidate locations. Locations use relative paths and one-based lines.

- Static sites indicate possible calls. The analyzer reads source without importing it. It resolves bare calls in top-level function bodies to definitions in the same file, including async functions. Each occurrence counts separately.
- Check diagnostics for unresolved calls and unsupported scopes. The map excludes nested scopes, methods, comprehensions, decorators, defaults and import resolution. Dynamic dispatch and arbitrary rebinding remain outside its model. Counts of unresolved items include scope diagnostics. Results cover the selected subset only.
- Select a small project. Each query scans eligible files. Use `--limit` and `--offset` to page through matches and diagnostics. Discovery skips hidden entries, symlinks, common build and environment directories, and conventional credential names such as `secrets.py` and `credentials.py`. Filename filters cannot identify arbitrary private data. Keep sensitive inputs out of the selected folder. The database holds paths, hashes, identifiers and locations without source bodies.

## Start development

Read [AGENTS.md](AGENTS.md) and the [Codex Cloud guide](docs/CODEX_CLOUD.md). After the editable install, run both checks from the checkout.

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

The Greek *syndesmos* (σύνδεσμος) means [a bond that holds things together](https://www.billmounce.com/greek-dictionary/syndesmos). Keep development private until the release review. The project is independent of GitNexus. Its public license and distribution names remain open decisions.
