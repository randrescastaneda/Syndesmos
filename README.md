# Syndesmos

See which reports depend on a calculation, trace a Stata variable to its inputs and keep the reasoning behind a decision. Syndesmos reads Python, R and Stata files without running them. It saves a local map with file names and line numbers. A plain folder is enough.

[Website](https://randrescastaneda.github.io/Syndesmos/) · [First project](docs/GETTING_STARTED.md) · [Working across projects](docs/DEVELOPMENT.md) · [Evidence](docs/EVIDENCE.md) · [Migration from v0.1](docs/MIGRATION.md)

**[Syndesmos v0.3.2](docs/RELEASE.md#v032-release-notes)** adds optional update notices and previews for existing projects.
The steps below install the [latest stable release](https://github.com/randrescastaneda/Syndesmos/releases/latest).
See [how to upgrade](docs/MIGRATION.md#managed-updates-after-v020).
For v0.1.0, check existing connections before upgrading.

## Use an AI agent

In local Codex or Claude Code with terminal access, ask “Install Syndesmos on my computer.” If your agent needs the project address, copy this request.

<!-- install-prompt -->
```text
Install Syndesmos on my computer from https://github.com/randrescastaneda/Syndesmos.
Use the latest stable release (v0.3.2 or newer). Never substitute main.
Verify the release and follow its packaged skill. Install the skill for this agent.
Report the installed version, run the demo and check which commands are available.
Stop if unavailable. Leave my projects and other settings alone.
```

Restart your agent if needed. Open your project and ask “Use Syndesmos to map my current project.” Then ask “Explain how this project works. Cite files and lines and tell me what you couldn't check.”

A skill is a guide an agent follows. Other agents with terminal access can read the [same guide](src/syndesmos/SKILL.md). A cloud session installs on the cloud machine. Results shared with an agent may reach its provider.

### Manage updates by asking your agent

**Once per computer and user environment**, install one copy. Codex, Claude Code
and other agents can share the same maps, decisions and preferences. A separate
cloud machine has its own copy. Copy any request below.

- “Check whether Syndesmos is up to date.”
- “Update Syndesmos to the latest stable version. Keep both skills and verify the result.”
- “Show me my Syndesmos update preferences.”
- “Choose Notify for Syndesmos. Tell me when a stable release is available.”
- “Postpone this notice for one day.” Or “Dismiss this version.”
- “Allow Automatic for approved maintenance updates only.” Or “Turn off automatic checks.”
- “Recover my interrupted Syndesmos update and verify the previous version.”
- “Use your terminal to install Syndesmos from the latest stable release of https://github.com/randrescastaneda/Syndesmos. Verify the download and follow src/syndesmos/SKILL.md from that release without adding a client skill.”

Off is the default, including after an upgrade. We recommend Notify. It lets
your agent check GitHub at most daily when you use Syndesmos. Automatic also
permits eligible maintenance installs. Both require your choice. No service runs
between sessions. See [preferences and safeguards](docs/MIGRATION.md#update-preferences).

**Once per project**, choose which agent reminders to add. Later you can ask
“Update this project's Syndesmos setup” or “Preview and update all my registered
Syndesmos projects. Refresh stale maps and report conflicts.” Changing the
software alone leaves projects untouched. For a custom map, supply its path.

### Ask ordinary questions

With a current map, try “What breaks if I change resolve?” or “Where do we
adjust household income for inflation?” The packaged skill asks agents
to check for a matching map first. The skill explains how to use the map.
Project instructions remind the agent when to consult it. To save that
reminder for later sessions,
ask “Set up this project with Syndesmos for Codex” or use
`syndesmos init . --preview` and then `syndesmos init .`. For Claude Code add `--client claude`. See [project setup and
removal](docs/DEVELOPMENT.md#optional-project-guidance).
Only this explicit setup edits project instructions. Clients decide whether
to follow them. Each checkout needs its own local map outside the project.

With v0.3.0 or newer, try the [new queries and diagram](docs/DEVELOPMENT.md#find-evidence)
and [managed update preview](docs/MIGRATION.md#managed-updates-after-v020).
These additions are unavailable in v0.2.0. See the [verification checklist](docs/MAP_FIRST.md).

## Use the terminal

Download **Source code (zip)** from the [release page](https://github.com/randrescastaneda/Syndesmos/releases/latest). Extract it and open the folder containing `pyproject.toml`. Use Python 3.11 or newer. No agent or Git account is required.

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

Look for “Demo passed”. The function gives the program a short name in this terminal. Repeat the function line in each new terminal or use the printed path. See the [first project guide](docs/GETTING_STARTED.md) for details.

In your own project run

```sh
syndesmos index .
syndesmos status
syndesmos symbols
```

Expect a map outside the project, counts, any missing language tools and a list of names. Replace NAME with one of those names. The first four questions below require v0.3.0 or newer. With v0.2.0, start with callers, callees or impact.

| Ask your agent | Terminal |
|---|---|
| Where should I start? | `syndesmos context` |
| What could a change affect? | `syndesmos context NAME --depth 2` |
| Where are price adjustments? | `syndesmos search "deflate CPI real income"` |
| Can I see the links? | `syndesmos graph NAME --direction both --depth 2 --format mermaid` |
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
