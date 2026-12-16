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
