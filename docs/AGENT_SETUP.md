# Install Syndesmos with a coding agent

Paste the prompt below into **local Codex or Claude Code** with terminal access. Start in any folder. The agent downloads the source, installs the engine, adds the skill and connects the sample through a read-only MCP server. You can also use another coding agent for the CLI alone.

While the repository is private you need an account with access to [randrescastaneda/Syndesmos](https://github.com/randrescastaneda/Syndesmos). Sign in through GitHub if prompted. A cloud session installs on the cloud machine. Close other client sessions that may write settings. The MCP server is user-scoped and results can reach your agent's provider.

## Copy this prompt

<!-- install-prompt -->
```text
Install Syndesmos locally from https://github.com/randrescastaneda/Syndesmos
using the official GitHub release. If access is restricted, use my existing
GitHub access. Never request tokens in chat.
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

**For a specific version**, add `Use exact tag v0.1.0. Stop if it is unavailable.` You can select another tag from [GitHub Releases](https://github.com/randrescastaneda/Syndesmos/releases).

**For the engine alone**, add “Omit --client and --sample. Verify with the built-in demo and leave client settings untouched.”

## After installation

Restart the client and review its trust prompts. Ask “Use the syndesmos skill and the survey workspace. Check status, then find callers of total with file and line.” Expect **report** at `survey.py:13` and **baseline** at `survey.py:20`. If tools are missing, check `codex mcp get syndesmos-survey` or `claude mcp get syndesmos-survey` and confirm the client home and folder trust.

Keep the extracted folder for maintenance. The installer copies the example to `~/.syndesmos/samples/survey` so reinstalling from another ZIP keeps the same project path. If an existing project already uses the name `survey`, add `--workspace survey_test` to the sample install and use that new name for the query. Never attach a personal project to test the connection.

The `installed` flag from `check` covers the engine. The `managed_clients` list shows which clients the installer tracks. If a client conflict interrupted setup, review the conflicting file and repeat the same install command after resolving it. A development build may also report 0.1.0. For a pre-release checkout, use `upgrade` from the release folder before adding integrations.

The managed executable lives separately under `~/.syndesmos/agent`. To add your own project later, follow [Register projects once](#register-projects-once). Choose a new workspace name.

## How an agent retrieves a release ZIP

For a public release the [manual download](GETTING_STARTED.md) works without signing in. For automated setup, use a GitHub connector with file download access or an authenticated GitHub CLI. No Git checkout is required. Here is the equivalent CLI procedure for an agent using `gh`.

1. Confirm repository access with `gh repo view randrescastaneda/Syndesmos`. If needed, let the user sign in via the official GitHub flow. Keep credentials out of commands, URLs and chat.
2. For the default request, read GitHub's designated latest stable release with `gh api repos/randrescastaneda/Syndesmos/releases/latest --jq .tag_name`. Stop if access fails or no stable release is available. An explicit tag skips this step.
3. For a release or an explicit tag, resolve the tag through `gh api repos/randrescastaneda/Syndesmos/commits/refs/tags/TAG --jq .sha` using the exact tag with URL encoding as needed. Check that its tag reference exists with `gh api repos/randrescastaneda/Syndesmos/git/ref/tags/TAG`. Never fall back from a specific version.
4. Download by the full 40-character commit ID. Use a binary-safe stream, especially in Windows PowerShell. The following Python snippet runs with Python 3.11+ in isolated mode. Save it as `fetch.py` in a temporary directory and run `python3 -I fetch.py COMMIT_ID` with the resolved commit. On Windows use `py -3`. It prints the directory to use for setup.

```python
import io
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sha = sys.argv[1]
if not re.fullmatch("[0-9a-f]{40}", sha):
    raise ValueError("Expected a full GitHub commit ID")
repo = "repos/randrescastaneda/Syndesmos"
data = subprocess.check_output(["gh", "api", "--hostname", "github.com", f"{repo}/zipball/{sha}"], timeout=120)
with zipfile.ZipFile(io.BytesIO(data)) as archive:
    if archive.comment != sha.encode("ascii"):
        raise ValueError("GitHub archive does not match the selected commit")
    base = Path.home().resolve() / ".syndesmos" / "sources"
    if base.resolve() != base:
        raise ValueError("Refusing a redirected source directory")
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix=sha[:12] + "-", dir=base))
    for entry in archive.infolist():
        path = dest / entry.filename
        if not path.resolve().is_relative_to(dest) or ".." in path.parts:
            raise ValueError("Unexpected archive path")
    archive.extractall(dest)
    (root,) = dest.iterdir()
    if not (root / "scripts/setup_agent.py").is_file():
        raise ValueError("This version lacks the agent installer")
    print(root)
```

The ZIP comment checks which revision GitHub supplied. Authentication and the official GitHub HTTPS endpoint establish the source. A ZIP comment alone cannot authenticate an archive from a third party. For an existing installation compare `--version` on the returned executable with the selected `pyproject.toml`. Use the [maintenance procedure](#upgrade-repair-or-uninstall) for an intentional version change. Leave existing sample paths in place.

## Manual setup from a local copy

If you already have a trusted copy, open its root and use the command for your platform. These commands configure Codex and the bundled sample. Replace `codex` with `claude` for Claude Code or `both` for both clients.

```sh
python3 -I scripts/setup_agent.py install --client codex --sample
```

```powershell
py -3 -I scripts/setup_agent.py install --client codex --sample
```

For your own project replace `--sample` with `--workspace research --project "/path/to/project"`. Repeat `--project` for each sibling. Omit the project flag for a previously registered name. Use `--client` alone for skill guidance without connecting a project.

## Where it lives

The installer uses Python's venv and pip under `~/.syndesmos/agent`. No activation or administrator rights are needed. Expect `demo` to say `passed`. Use the printed executable in place of `syndesmos` below. Quote paths with spaces and use `&` before a quoted executable in PowerShell. Keep the checkout for maintenance.

The source install may download build tools. For a disconnected machine, supply `--wheel PATH` with a trusted Syndesmos core wheel. Add `--stata` to a source install for the pinned dependencies (Git and network required). R analysis uses Rscript on PATH. See [first steps](GETTING_STARTED.md) to try individual languages.

## Upgrade, repair or uninstall

Close the clients and run from the source folder the agent kept. For an upgrade, ask the agent to download the desired version to a fresh folder using the same GitHub checks and run the upgrade command there. On Windows substitute `py -3` for `python3`.

| Goal | Command |
|---|---|
| Inspect the environment | `python3 -I scripts/setup_agent.py check` |
| Install code from a new version | `python3 -I scripts/setup_agent.py upgrade` |
| Reinstall and restore missing managed files | `python3 -I scripts/setup_agent.py repair` |
| Remove managed client entries, skill and Python environment | `python3 -I scripts/setup_agent.py uninstall` |

An ordinary install updates only the selected client and map. Use the managed executable for `disconnect` or `skill remove` so repair honors that choice. The managed folder is reserved for this installer. Keep its `clients.json` ownership record intact. Upgrade and repair use the original client locations and remember the Stata option. For an offline core install give them the new or original `--wheel PATH`. Review an edited file and move your copy somewhere safe before retrying a conflict. If the runtime is damaged, repair it before removing managed integrations. Existing workspaces, observations and notes stay in `~/.syndesmos`. They can be used again after reinstalling.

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
