# Syndesmos

See which reports depend on a calculation, trace a Stata variable to its inputs and keep the reasoning behind a decision. Syndesmos reads Python, R and Stata files without running them. It saves a local map with file names and line numbers. A plain folder is enough.

[Website](https://randrescastaneda.github.io/Syndesmos/) · [First project](docs/GETTING_STARTED.md) · [Working across projects](docs/DEVELOPMENT.md) · [Evidence](docs/EVIDENCE.md) · [Migration from v0.1](docs/MIGRATION.md)

**Version guide** · This checkout describes 0.2.0. Until that release is available, use a trusted copy of this revision to try these instructions. The v0.1.0 download has the older interface.

## Use an AI agent

In local Codex or Claude Code with terminal access, ask “Install Syndesmos on my computer.” If your agent needs the project address, copy this request.

<!-- install-prompt -->
```text
Install Syndesmos on my computer from https://github.com/randrescastaneda/Syndesmos.
Use the latest stable release with the CLI-only design (0.2.0 or newer).
Follow its packaged skill, install it for this agent and verify setup.
Stop if unavailable. Leave my projects and other settings alone.
```

Restart your agent if needed. Open your project and ask “Use Syndesmos to map my current project.” Then ask “Explain how this project works. Cite files and lines and tell me what you couldn't check.”

A skill is a guide an agent follows. Other agents with terminal access can read the [same guide](src/syndesmos/SKILL.md). A cloud session installs on the cloud machine. Results shared with an agent may reach its provider.

## Use the terminal

From the extracted source folder use Python 3.11 or newer. Run `python3 -I scripts/setup_agent.py install` on macOS or Linux, or `py -3 -I scripts/setup_agent.py install` in Windows PowerShell. Look for “Demo passed”. The [first project guide](docs/GETTING_STARTED.md) shows how to use the printed command path. No agent or Git account is required.

In your own project run

```sh
syndesmos index .
syndesmos status
syndesmos symbols
```

Expect a map outside the project, counts, any missing language tools and a list of names. Replace NAME with one of those names.

| Ask your agent | Terminal |
|---|---|
| Which functions use NAME? | `syndesmos callers NAME` |
| What does NAME call? | `syndesmos callees NAME` |
| What would happen if I changed NAME? | `syndesmos impact NAME` |
| Update the map and tell me what changed. | `syndesmos refresh` |
| Which maps include this folder? | `syndesmos workspaces` |
| Check my setup and explain missing coverage. | `syndesmos doctor` |

Calls are possibilities. See the [language limits](docs/DEVELOPMENT.md) before interpreting an empty result. Try the optional [household income example](docs/GETTING_STARTED.md#optional-example) or see the [generated command reference](https://randrescastaneda.github.io/Syndesmos/reference.html).

## Start development

Read [AGENTS.md](AGENTS.md) and [Contributing](CONTRIBUTING.md). In a separate Python environment run

```sh
python -m pip install -e .
python scripts/check_foundation.py
python -m unittest discover -s tests -v
```

The first check validates the reference examples. The tests exercise the product. See [requirements](PRD.md), [architecture](ARCHITECTURE.md), [knowledge model](KNOWLEDGE_MODEL.md), [roadmap](ROADMAP.md) and [benchmarks](BENCHMARKS.md).

[Apache License 2.0](LICENSE) · [Notice](NOTICE) · [Third-party notices](THIRD_PARTY_NOTICES.txt)
