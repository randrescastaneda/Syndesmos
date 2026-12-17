# Installation and maintenance

Start with the [installation request](../README.md#use-an-ai-agent) or [terminal steps](GETTING_STARTED.md). Both use the same installer. The agent runs commands on your behalf. The map works offline after setup. Installing from source generally needs internet access.

## Add an agent

**Agent** — “Add the Syndesmos skill to this agent and verify it. Leave other settings alone.”

**Terminal** — Run `python3 -I scripts/setup_agent.py install --client codex` from the trusted source folder. Replace `python3` with `py -3` on Windows. Choose `claude` for Claude Code, or `both` when you want both. Check `syndesmos skill status --client codex`. Restart that agent. The only agent file added is `skills/syndesmos/SKILL.md` under `~/.agents` or `~/.claude` (or the absolute CLAUDE_CONFIG_DIR). Other terminal agents can read the [portable skill](../src/syndesmos/SKILL.md).

The managed environment lives under `~/.syndesmos/agent`. Keep its ownership record intact. Check reports the command as unavailable if it differs from the installed copy. Use repair to restore it. Keep skill locations outside mapped projects. If either location conflicts, setup leaves both skills alone. For a separate Python environment use `python -m pip install .` then `syndesmos skill install --client codex` if wanted. A standalone skill must be removed with the matching old version before replacing it.

## Choose a version or work offline

**Agent** — “Install the latest stable Syndesmos release. Verify the download and tell me the version.” To pin a version add “Use exact tag v0.3.1. Stop if unavailable.” For offline use ask “Install from this local core wheel and matching extracted source.”

**Terminal** — Choose a matching [release ZIP](https://github.com/randrescastaneda/Syndesmos/releases). For offline setup obtain the wheel (a ready-to-install Python package) from a reviewed main or tag [Tests run](https://github.com/randrescastaneda/Syndesmos/actions/workflows/tests.yml). Sign in to download the syndesmos-wheel artifact within seven days. Extract it and use `python3 -I scripts/setup_agent.py install --wheel "PATH.whl"`. This option covers the core only. Setup checks that both the package name and its internal version match the extracted source. Never install an unreviewed pull request artifact as a release.

For agent downloads resolve the official release tag to a commit, download GitHub’s ZIP by commit and verify its ZIP comment against that ID. Reject absolute paths, links and traversal. Extract privately to a new folder. Stop on a mismatch. Never request tokens in chat or silently switch to a branch. See the [skill](../src/syndesmos/SKILL.md) for isolated invocation.

## Maintain a managed installation

Version 0.3.0 adds managed update preview. The v0.2.0 installer
does not have that command. See [how to obtain a newer installer](MIGRATION.md#managed-updates-after-v020).
Managed `update` or `automatic` saves the previous installation for automatic recovery.
For a direct `upgrade`, back up first and extract the new release. Installing
from the local folder or a wheel clears the recorded commit and requires
manual recovery if it fails. Use the same version for repair. Use [migration](MIGRATION.md) for v0.1.0 before any changes.

| Ask your agent | Terminal | Expected result |
|---|---|---|
| Check my installation without changing it. | `python3 -I scripts/setup_agent.py check` | Paths, version and managed clients |
| Upgrade Syndesmos and verify my maps. | `python3 -I scripts/setup_agent.py upgrade` from the new version | Demo passes and managed skills update |
| Repair the current installation. | `python3 -I scripts/setup_agent.py repair` from the matching version | Missing owned files restored |
| Remove the Codex skill only. | `syndesmos skill remove --client codex` | Repair respects removal via the managed command |
| Uninstall Syndesmos and keep my maps. | `python3 -I scripts/setup_agent.py uninstall` | Managed environment and owned skills removed |

Back up an edited skill privately before moving it aside. Review changes before replacing it. Repeat `--wheel PATH` for offline repair or upgrade. Check version and run `syndesmos doctor` after setup, then refresh affected maps. For a standalone environment ask the agent to use that environment or run `python -m pip install --upgrade .`, `python -m pip install --force-reinstall .` or `python -m pip uninstall syndesmos` there. Remove standalone skills first. Keep source downloads and databases private.
