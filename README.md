# Syndesmos

**Understand what holds your code together.**

Syndesmos will give Codex and Claude Code a current, source-linked map of functions, data transformations and decisions across Python, R and Stata projects. A folder of scripts is enough. Git history adds context when it exists.

**Stage · Design and test fixtures.** The product CLI, agent integrations and background indexer are still to build. The [pilot](docs/PILOT.md) tested specific approaches independently.

## What should an agent know before it edits?

Suppose you ask it to change the way a survey adjusts for prices. The agent should be able to tell you which calculations use the adjustment, when a program skips it and what to test. Every answer should point back to a definition, a call site, a documented decision or a recorded run.

| Question | Evidence in this project |
|---|---|
| Does every report adjust for prices? | [Python](examples/python/survey.py) returns the unadjusted total when CPI is missing. |
| Which package performs the calculation? | [The R caller](examples/r/survey/R/report.R) explicitly invokes [the prices package](examples/r/prices/R/deflate.R). |
| Where does real welfare come from? | [The Stata manifest](examples/stata/manifest.json) orders two files that link the result to labor, transfers and CPI. |

These examples describe the same idea in three languages. A shared concept alone does not establish that one program calls another.

## Start development

1. Read [AGENTS.md](AGENTS.md) and [the Codex Cloud guide](docs/CODEX_CLOUD.md).
2. From this directory run `python scripts/check_foundation.py`. Python 3.11+ with SQLite is sufficient. The check runs offline.
3. Begin [SYN-001](docs/FIRST_TASK.md). Its goal is a persistent, refreshable Python caller map that works in a plain folder.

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
