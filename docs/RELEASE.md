# Release checklist

## v0.3.0 candidate notes

The candidate identifies itself as 0.3.0 in the package, CLI and generated
reference. The public stable release remains v0.2.0 until publication.
Install from the official stable release by default. For candidate testing
use the exact reviewed revision in a separate environment.

- Ask focused questions with `context`, `search`, `symbols NAME` and `graph`.
  Inspect uncertain callers and page through omitted evidence. Use
  `status --json` for wider warnings. Search stays local and word based.
- Use `init . --preview` for optional project guidance. Separate worktree
  maps identify the saved Git branch, commit and local changes when available.
  New sessions still need authorization to build or refresh a map.
- Refresh reuses analysis of unchanged Python files, ordinary R files and
  Stata programs. It checks source contents and relinks changed maps.
  R pipelines and ordered Stata variable histories still need fresh analysis.
  The [public audit](../BENCHMARKS.md#recheck-93-public-call-sites) covers
  53 qualified R calls, three additional R calls, ten literal Stata calls
  and 27 Python uses. Of those Python uses, 26 resolve and one nested call
  remains uncertain. Dynamic calls and missing tools can still hide links.
  [Agent trials](../BENCHMARKS.md#paired-client-pilot) are pending.
- Managed updates support preview, commit verification, an unchanged repeat
  and recovery. A routine stable update blocks an unexpected replacement of
  a different build at the same version. No v0.2.0 commands were removed.
  See [migration](MIGRATION.md) for older connections, edited skills and maps.

The core works offline. R analysis needs Rscript. The optional Stata install
uses Git and the selected release's exact requirements. For this candidate
they are [stata-registry 0.6.0](https://github.com/randrescastaneda/stata-command-registry/commit/7d3d6a979b73d257f52a8e4fcbaa8fed6b7a20e2)
and [do2screen-py 1.1.0](https://github.com/randrescastaneda/do2screen-py/commit/4b53197dc69e45299aad4b618e89cf7400d6a2c2).
Check the installed package records against both hashes and run
`python -m pip check` using the managed Python. No Stata license is needed.

## Candidate verification

Use the full reviewed commit and check results recorded in the preparation
pull request linked to [issue 34](https://github.com/randrescastaneda/Syndesmos/issues/34).
Repeat verification if the source changes. Build the source archive and wheel
from a clean copy with `python -m build` and run `python -m twine check --strict dist/*`.
Check the installed version, `context --help`, `demo`, `doctor`, and both
client skills in disposable homes. Generate and check the website. Verify
that the command reference includes context, search and graph.

Exercise a managed upgrade from the authentic v0.2.0 source with both
skills, then separately with Stata support. Before publication, substitute
a local archive of the reviewed commit for the release download only in
the test. Check moved-source rejection, edited skills, interruption recovery
and rollback after an injected failure. Repeat the update to verify no change.
A previously reviewed note and imported run must survive an authorized
refresh. Verify stale results are withheld first. Record simulations separately
from live downloads, client sessions and public verification.

## Publication requires separate approval

After authorization, tag only the reviewed commit as v0.3.0 and publish the
release with the notes above. Never move an existing tag. Check both tag
and release workflows, including the extended platform tests. Verify the
latest release and official ZIP resolve to the intended commit. Test a clean
stable install, a stable update from v0.2.0 and a same-version repeat.
Confirm the public site, download and installed help agree. Record public
verification in issue 34 before closing it.

## Checks for every release

Match the release tag to the version in `pyproject.toml`. Keep previous releases and tags intact. Explain removed commands and link the migration guide in the release notes.

1. Follow [contributor checks](../CONTRIBUTING.md). Verify the source archive, offline wheel, Windows, macOS, Linux, R and optional Stata jobs. Inspect skipped tests and the generated site. Check [publication boundaries](PUBLICATION.md).
2. In disposable homes try both clean installation and [v0.1 migration](MIGRATION.md). Keep a note, run and unrelated setting. Verify repeated mapping, repair, upgrade and removal. Confirm no changes to project files or other settings.
3. In separate authorized sessions with actual Codex and Claude Code, try the [README requests](../README.md). Compare cited paths, lines, map selection, diagnostics and decisions with direct commands. Confirm agents stop for ambiguous scopes and human approval. Record environment and outcomes separately from deterministic tests.
4. Verify latest stable and exact-tag downloads, matching version and ZIP comment, and safe failure for unavailable tags. Never silently substitute a branch. Repeat checks on a reviewed release candidate and verify public installation after authorized publication.
