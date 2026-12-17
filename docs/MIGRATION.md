# Move from v0.1.0

The new version uses the terminal commands for both people and agents. It leaves your databases, decisions and run history in place. It no longer starts a tool server or reacts to prompts and edits.

**Agent** — “Check my Syndesmos installation for old connections. Show me what would change and ask before removing them or upgrading. Keep my maps and other settings. Verify my projects afterward.”

**Terminal** — From the new source folder run `python3 -I scripts/setup_agent.py check` (Windows uses `py -3` in place of `python3`). For the following cleanup use the **old** executable printed by check in place of `syndesmos`. Use the original environment for a standalone installation. Close other sessions first. Save a private backup of your settings and maps with all writers stopped.

1. The check lists managed connections under `legacy_connections` in JSON. Upgrade stops while any remain. For each one run e.g. `syndesmos disconnect --workspace research --client codex`. Substitute the listed name and client (`codex` or `claude`). Repeat for any connections added by hand. If the old environment is broken, repair with the **old** installer first.
2. Check for optional additions yourself. The installer never tracked these. For automatic actions (hooks), run the old `syndesmos uninstall --home "/path/to/home" --client codex --workspace research` with the original home and map selection. Use `--db PATH` for a custom map. Repeat for Claude with `--client claude`. This old command removes hooks only.
3. If you installed a plugin, use the client's plugin manager to remove only `syndesmos-research@syndesmos-research-local` and then its local marketplace `syndesmos-research-local`, substituting your name. Leave generated folders alone if unsure. For a standalone skill run the old `syndesmos skill remove --client codex` or use `claude`. The managed installer updates its own skills.
4. If a setting differs, stop and review it. Never replace an entire settings file. Keep edited skills separately. If a client reformatted an entry, remove only the verified Syndesmos entry in that client and repeat disconnect to clear ownership.
5. Repeat check. Run `python3 -I scripts/setup_agent.py upgrade` from the new source folder. For a standalone environment run `python -m pip install --upgrade .` there and reinstall any wanted skill. Restart the client. Use the new executable for `syndesmos workspaces` and `syndesmos status --workspace research`. Refresh if stale. No map conversion is needed.

For a rollback keep the old source, private backups and matching installer. Remove the new managed installation first, then reinstall the old version and explicitly restore only the connections you need.

## Managed updates after v0.2.0

The v0.2.0 installer has no `update` command. To upgrade from that version,
get **Source code (zip)** from the [official release](https://github.com/randrescastaneda/Syndesmos/releases/latest)
(v0.3.0 or newer). Verify the release tag and commit, extract the
complete ZIP into a new trusted folder and run the commands below **there**.
An agent can resolve the release tag, fetch the commit ZIP and verify its
comment against the full commit as described in [agent setup](AGENT_SETUP.md).
Keep the old folder for recovery. Avoid installers found in the project.

Updating to v0.3.2 refreshes managed skills and leaves project instructions
alone. To adopt the reminder, run `syndesmos workspaces` in the project
first and check the matching roots. Preview with
`syndesmos init . --client codex --preview`. For Claude Code select
`--client claude`. If several maps match, add `--workspace NAME`. For a
custom map use `--db PATH`. The preview shows the map action. Check the
proposed changes, then repeat without `--preview`, keeping the same map
selection. An unchanged v0.3.0 section shows `update`.
Setup stops for edited or duplicate sections. Use v0.3.1 or newer to
manage the new reminder. [Project setup and removal](DEVELOPMENT.md#optional-project-guidance)
describe how to keep the map when removing instructions.

A direct `upgrade` installs from the local folder. A managed `update` fetches
the selected official source. Neither action refreshes project maps.
After upgrading, `doctor` can report a stale map because the analysis tools
changed. Check `syndesmos status --json` in the project. If stale and
authorized, run `syndesmos refresh` and repeat the query. Keep any map
selector. You do not need to reinstall to refresh a map.

Use a trusted copy of the new installer outside mapped folders. Close running
clients and use the system Python, since the managed Python may be replaced.
On Windows substitute `py -3` for `python3`. Check first, then preview.

```sh
python3 -I scripts/setup_agent.py check --json
python3 -I scripts/setup_agent.py update --json
python3 -I scripts/setup_agent.py update --apply SHA --json
```

Replace SHA with the full commit printed by the preview. Latest means the
official stable release. For a published exact tag repeat `--source v0.3.1`
on preview and apply. Use
`--source main` on both commands only by explicit choice. Downgrades
are blocked. The updater checks GitHub's tag or branch and commit ZIP comment
over HTTPS, validates paths, checks package metadata and runs the selected
installer in a private folder. This trusts GitHub and the publisher. There
is no separate signing key. A matching version without a recorded commit
needs one verified replacement. An incomplete record still protects a known
commit from an accidental switch and cannot skip verification. An unreadable source record also requires
verification. The check compares the launcher, Python modules and packaged
skill with the file hashes recorded at installation. Missing or changed
modules require repair even when the demo works. A healthy repeat skips
installation. Modified client skills block replacement.

A routine stable update stops with `blocked` when a recorded build has the
same version and a different commit. This protects development commands on
main. Giving only `--apply SHA` or choosing `--source latest` also stops.
To intentionally return to v0.2.0 from a different 0.2.0 build, use both
commands below. Check that the preview shows the intended version and replace
SHA with the full commit it shows. This switch can remove development commands.

```sh
python3 -I scripts/setup_agent.py update --source v0.2.0 --json
python3 -I scripts/setup_agent.py update --source v0.2.0 --apply SHA --json
```

Managed `update` or `automatic` keeps the old environment until dependency, Stata revision (when
enabled), demo, doctor and skill checks pass. A failed `update` restores it.
After a hard interruption check `recovery_available` and run
`python3 -I scripts/setup_agent.py recover` with no other installer running.
Recovery restores the previous Python environment first. It checks saved
skills against the original locations and contents and preserves later
user edits. If it reports a conflict, keep the backup, check the reported
paths and retry recovery once the original locations are available.
If the interruption happened before replacement began, recovery simply
clears the pending backup. Run check again before retrying the update.

Direct `upgrade` from a local folder and `upgrade --wheel PATH` with a
trusted offline core wheel both reinstall in place and clear the recorded
GitHub commit. Back up first and keep the old installer for manual recovery.
Standalone installations stay in their original environment. Old connections still need the v0.1 procedure above.

Default and named map paths are listed for review. Custom paths require
`--db PATH`. Run status, then refresh only the selected authorized map. Changed
analyzer versions make old maps stale on their next query. Refresh rebuilds
derived data in place and retains notes, reviews and observed runs.

## Update preferences

Start with the [copyable requests](../README.md#manage-updates-by-asking-your-agent).
If an agent has older instructions, ask it to fetch and verify the latest
official stable ZIP, read its src/syndesmos/SKILL.md, and use that installer
for a managed update. This works from v0.2.0, v0.3.0 and v0.3.1. No map
conversion or change of preferences is required. Restart clients after updating.

| Once per user environment | Terminal |
|---|---|
| Show local preferences | `syndesmos updates status` |
| Check now, even in Off | `syndesmos updates check` |
| Keep all automatic checks off (default) | `syndesmos updates off` |
| Choose Notify (recommended) | `syndesmos updates notify` |
| Grant standing permission for eligible updates | `syndesmos updates automatic` |
| Remind me after a day or dismiss this version | `syndesmos updates postpone` or `syndesmos updates dismiss` |

Agents check at the end of eligible sessions using `syndesmos updates poll`.
It skips checks less than 24 hours apart, including after network failures.
Explicit checks still show a dismissed release. The request goes to GitHub's
public latest release address with a fixed program name. It sends no account,
project, local version or usage information. Like any direct request, GitHub
can see the network address. An unavailable check cannot establish freshness.
The last known version may be old. Normal analysis stays offline.

Automatic permits one attempt per new maintenance notice. While the installation
is idle, the agent uses system Python and the trusted matching source to run
`python3 -I scripts/setup_agent.py automatic --json`. The installer checks
the one-use permission, exact release and publisher's declaration. It blocks
a change from 0.3 to 0.4 or a change in declared requirements. A missing
declaration requires manual review. Automatic trusts the publisher's review
of compatibility, permissions, migration and expense. Installation downloads
software and build requirements as for a manual update. Use the managed update
procedure above after confirming any such changes. Switching to Off cancels
a pending attempt. Uninstall resets preferences. A busy installer requires a
later retry. For interruption follow the recovery steps above.

## Existing project setup

From a member folder preview `syndesmos projects`, then use
`syndesmos projects --apply`. Add `--workspace NAME` for an ambiguous
selection or `--db PATH` for a custom map. Only this member's instructions
change. Refresh covers the entire group when stale. For all registered maps
preview `syndesmos projects --all`, then explicitly authorize
`syndesmos projects --all --apply`. Both use existing membership.
No home search is performed. Custom databases outside the usual locations
require separate selection. Use `init` for a first map.

Both files are checked by default. Only recognized sections change.
A conflict in either selected file skips instruction edits for that member.
Counts are per registration. A shared folder's reminders are handled once.
Unchanged v0.3.1 reminders already match. Missing sections are reported.
Add `--client codex`, `--client claude` or `--client both` to both
commands to also create requested sections. Partial results list conflicts
or failures alongside successful and skipped projects. Check missing tools
and unresolved calls even on fresh maps. Use `--json` for structured results.
