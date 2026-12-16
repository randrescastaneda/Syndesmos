# Publication review

The maintainer chose to keep the original repository and its history and to license Syndesmos under [Apache-2.0](../LICENSE). This review describes the repository at `9f50780`, before the CI changes.

## Update after the visibility change

GitHub lists the repository as public. At `5435794`, the [platform and adapter checks](https://github.com/randrescastaneda/Syndesmos/actions/runs/49819365443) and [Pages build and deployment](https://github.com/randrescastaneda/Syndesmos/actions/runs/49819365193) passed. The earlier billing block below describes an older run. The [current installation guide](https://randrescastaneda.github.io/Syndesmos/docs.html#agent-install) supersedes the preview instructions in the original v0.1.0 ZIP. The tag still points to `540371d`.

## Original findings and decisions

| Area | Evidence and action |
|---|---|
| Identity | The maintainer accepts publication of existing author, committer and tagger metadata, including personal and institutional email addresses. No history rewrite is planned. |
| Pilot and examples | [Pilot inputs](PILOT.md) and [private pilot](PRIVATE_PILOT.md) refer to pinned public sources and disclose project names, selected functions, revisions and performance. The only historical data file identified was [the benchmark](../benchmarks/pip-sites.csv), with 53 source locations across 45 pairs and 13 targets. No survey observations were identified. Confirm approval for the institutional references, labels and pilot results, including their inclusion in the source archive. Retain applicable upstream notices if redistributing substantial portions. |
| Distribution | The [license](../LICENSE) and [notices](../NOTICE) ship with the wheel and source distribution. Confirm rights to code, docs, logos and artwork, including third-party marks on the site. Verify distribution names. PyPI returned 404 for syndesmos and stata-registry at review, which reserves neither name. Direct Git dependencies in the Stata extra prevent a PyPI upload even though Twine accepts the metadata. Resolve indexed dependency versions or separate that install path before uploading. GitHub source distribution can proceed independently once authorized. |
| Existing release | The sole release v0.1.0 resolves to `540371d` and has no uploaded assets. Its notes and tagged installation guide describe private access. Keep the historical tag fixed. Review the release notes and point public users to a newly validated version when authorized. |
| Repository settings | The main branch API reported no protection or required contexts. The rulesets list was empty. The github-pages environment allowed the main branch only. Detailed protection, Pages settings, self-hosted runner inventory, default workflow permissions and fork approval settings were inaccessible to this integration. Verify those settings before opening contributions. |
| Hosted verification | The last pre-review website build passed. GitHub blocked deployment and its retries at the billing check. Confirm successful hosted platform tests and a trusted Pages deployment before relying on the release. Check Pages availability and environment restrictions again after any visibility change. |

## Audit scope

The full clone passed Git integrity checks. Seven remote branch tips, the six PR heads (already represented by branches) and one annotated tag yielded 62 reachable commits including seven merges, 320 distinct file blobs and 99 current tracked files. Review covered tree names, all blob contents, commit and tag metadata, six PR bodies, release text and the available issue and inline review comment lists. No inaccessible or previously deleted objects are covered.

For 61 Actions runs, 63 attempt archives were available, including two empty retries. The audit read 890 nonempty log entries. It verified every downloaded artifact ZIP against GitHub's SHA-256 digest and inspected the nested contents of 30 wheels and two Pages archives. No private datasets, raw analyst logs, credentials, personal workstation paths or proprietary client binaries were identified in those outputs.

Gitleaks 8.30.1 scanned Git diffs and the unpacked content separately. Additional checks covered key headers, token assignments, credential URLs, email, filesystem paths, internal references and sensitive extensions. Matches included a disposable client authentication marker, a reserved test email domain and website checks for forbidden paths. No live credential was identified. Pattern matching cannot establish consent, ownership or an absence of secrets.

Before publication repeat the review on the final refs and new Actions output. Use redacted output, keep raw material private and rotate any confirmed credentials immediately. Review repository discussions, external links and any newly added release assets. Do not assume short retention on new artifacts affects old artifacts or logs.

## Licensing options

The [Apache License, Version 2.0](../LICENSE) includes an explicit patent grant and permits commercial reuse. The table summarizes the alternatives considered.

| Option | Trade-off |
|---|---|
| MIT | Simple permissive reuse with copyright and permission notices. No express patent grant. A good choice if minimal administration is the priority. |
| Apache-2.0 | Permissive, explicit patent terms, preserve notices and identify modified files. Compatible with GPLv3, generally incompatible with GPLv2-only combinations. |
| BSD-3-Clause | Permissive with a specific non-endorsement clause. No express patent grant. |
| MPL-2.0 | File-level copyleft preserves access to changes in covered files upon distribution. More obligations for downstream modifications. |
| GPL-3.0 | Stronger reciprocal source obligations for distributed derivative works. Choose if downstream openness outweighs permissive integration. |

The core uses Python's standard library and SQLite. The wheel includes neither R nor Stata. R runs separately under its own GPL terms. Licensed Stata execution is unnecessary. Both optional Git dependencies are pinned to MIT revisions. Reviewed Python transitives use MIT (PyYAML, Pydantic, pydantic-core, annotated-types and typing-inspection) or PSF-2.0 (typing-extensions). These terms generally allow use with the options above. Preserve required notices for any copies. The pinned pipdata and pipload sources have MIT notices for the World Bank, dated 2025 and 2020 respectively. The cacheit source also carries MIT terms.

Codex CLI (Apache-2.0) and Claude Code (vendor terms) are test installations only. Keep them out of distributions. Keep [GitNexus](GITNEXUS.md) separate under its noncommercial terms. The review found no advisories in PyPI metadata for 39 installed registry package versions in the build and adapter environment or in npm audit of the client lockfile. This excludes Git-only dependencies, runner software and unpublished vulnerabilities.

## Before accepting external PRs

Require review of changes to workflows, pinned actions, dependency manifests, install scripts and HTML. Protect main, restrict creation of release tags and review all required check names before enabling rules. Require approval for untrusted fork runs, disable write tokens and secrets for forks, and keep PRs off persistent self-hosted runners. Confirm private vulnerability reporting is available and publish a reporting channel. Verify the Pages environment remains restricted to main. Test a harmless fork PR before inviting contributors. See [contributor checks](../CONTRIBUTING.md) for the workflow boundaries.
