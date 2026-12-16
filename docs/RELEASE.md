# SYN-012 · Private preview assessment

**Keep the preview private.** The tested wheel supports a first local session without runtime downloads. Public distribution still needs decisions on licensing, history disclosure, package metadata and the distribution name. No package has been published.

## Installation and correctness

Use the [quick start](../README.md#install-and-try-it) and [troubleshooting guide](DEVELOPMENT.md). Run `syndesmos demo` for a disposable check. Run `syndesmos doctor` before selecting additional languages. A user can map a project with `syndesmos index .` and query it from that directory without managing a database path. Neither command installs hooks.

| Check | Evidence |
|---|---|
| Core install | Source archive and pure Python wheel built successfully. Both passed strict Twine metadata checks. A new Linux environment with spaces in its path installed the wheel with `--no-index`, passed pip check, demo, doctor, B01 and uninstall. 43 tests passed and 11 optional tests skipped. |
| Full install | 54 tests passed on Linux with Python 3.12.14, SQLite 3.53.1, R 4.5.0, registry 0.6.0 and do2screen-py 1.1.0. Independent uv 0.13.9 tool installs worked for both core and Stata. The latter recovered all three external inputs. pipx refused this cloud host's directory ownership. |
| B01–B05 | [Python](../tests/test_cli.py), [R](../tests/test_r.py) and [Stata](../tests/test_stata.py) tests cover the conditional call, explicit namespace, file drivers, ordered lineage and unknown macros. No project or licensed Stata code was run. |
| B06 | [Pinned R comparison](../scripts/check_r_sites.py) matched 53 of 53 sites, 45 pairs and 13 targets at the [pilot revisions](PILOT.md). Other call forms and directions are outside that score. |
| B07–B08 | Refresh, invalid edits, restart, worktree isolation, excluded names and link tests passed. Rebuilds scan all eligible files. |
| B09 | Both real CLI clients accepted synthetic context through disposable settings and a loopback model. [CI](../.github/workflows/tests.yml) covers wheel installation on Linux, macOS and Windows with Python 3.11 and 3.13 and client tests on macOS and Windows. Manual trust dialogs, client upgrades and hosted model behavior remain untested. |
| B10 | [Notes](../tests/test_notes.py) and [recorded scenarios](../tests/test_runs.py) retained separate evidence and flagged stale decisions. Reviewer identity and run coverage are user supplied. |

### Reproduce from a clean trusted checkout

Use Python 3.11+ with build and twine installed for packaging. Use separate, empty output and virtual environment directories. The packaging checks need build tools and may need network access. Never include local client settings, private examples or raw logs in a release build.

```sh
python -m build
python -m twine check --strict dist/*.whl dist/*.tar.gz
python -m venv .verify
. .verify/bin/activate
python -m pip install --no-index --find-links dist syndesmos
python -m pip check
syndesmos demo
syndesmos doctor
python scripts/check_foundation.py
python -m unittest discover -s tests -v
python scripts/check_preview.py
```

See [adapter and client checks](DEVELOPMENT.md#reproducible-checks) to repeat optional tests. The [GitNexus comparison](GITNEXUS.md) is separate.

## First-use cost

Trial [49629915388](https://github.com/randrescastaneda/Syndesmos/actions/runs/49629915388) used revision `8adb63c` and the installed wheel. Each hosted runner measured one cold B01 index and 30 separate prompt hook processes after one warmup. Timings include Python startup, SQLite and freshness checks. The [script](../scripts/check_preview.py) reports nearest-rank p95, checks both callers and checks for leakage of synthetic markers from the prompt, a credentials filename and a data file.

| Runner | Python | First index (ms) | Median hook (ms) | p95 hook (ms) |
|---|---|---:|---:|---:|
| ubuntu-latest | 3.11.18 | 84.62 | 87.20 | 103.42 |
| macos-latest | 3.11.9 | 125.04 | 122.71 | 171.48 |
| windows-latest | 3.11.9 | 180.44 | 102.82 | 113.01 |

Each database occupied 53,248 bytes with one eligible Python file, four definitions, three calls and zero unresolved items. Each context had 617 characters. Hosted CPU details were unavailable. A separate Linux trial on AMD EPYC 9V74, Python 3.12.14 at `e6587d5`, measured 99.29 ms cold, 102.57 ms median and 146.71 ms p95. That sample contained 226 tokens with tiktoken 0.14.0 and o200k_base. Use `--tokens` with tiktoken and its vocabulary available to repeat the token count. Snapshot hashes can change the count.

These samples meet the [proposed budgets](../BENCHMARKS.md) on the tiny fixture. They do not predict performance for larger workspaces. Controlled, blinded agent trials on held-out tasks remain outstanding. Tool calls, model tokens, files opened and task savings for those trials are unavailable.

## Privacy and release gates

The following assessment records the original preview. See the [publication review](PUBLICATION.md) for the subsequent audit and outstanding decisions.

- **History.** A local scan through `8adb63c` covered 29 reachable commits and 165 distinct file blobs. No matches for conventional credential, data, log or index filenames, private key headers, selected provider token patterns or embedded URL passwords. This limited check cannot clear arbitrary content. Author metadata includes personal and institutional email addresses. Review consent, reference data rights, all reachable history and any future artifacts before public access. The repository remains private.
- **Local data.** Keep the database and backups private. Notes and recorded event labels can contain sensitive text. Connected clients may send context to a model provider. The native core works offline, with no automatic registration. Only inspect trusted databases. Never publish a local workspace as a demonstration.
- **Attribution.** Core runtime uses the Python standard library and SQLite. R is an external tool. The [registry](https://github.com/randrescastaneda/stata-command-registry/blob/7d3d6a979b73d257f52a8e4fcbaa8fed6b7a20e2/LICENSE) and [tracer](https://github.com/randrescastaneda/do2screen-py/blob/4b53197dc69e45299aad4b618e89cf7400d6a2c2/LICENSE) carry MIT notices for R.Andrés Castañeda, 2026. Retain these notices with any redistributed copies. The wheel bundles neither dependency. Review transitive dependencies before redistribution. GitNexus declares PolyForm Noncommercial 1.0.0 and stays outside the distribution.
- **Publishing.** The [Stata extra](../pyproject.toml) uses direct Git URLs. PyPI rejects direct references even in extras. Move these to a separate installation path or obtain compatible indexed releases before attempting a public upload. PyPI returned 404 for syndesmos and stata-registry during review. This reserves neither name. Recheck availability and naming rights. Choose a project license and obtain an explicit visibility and publication decision first.

## Version selection for agent installs

The [copyable prompt](AGENT_SETUP.md#copy-this-prompt) uses an official GitHub download with authentication when required. The default selects GitHub’s latest stable release. To reproduce the first private release, request `v0.1.0` explicitly. A missing tag, denied access or a failed API request must stop the install. A release marked as a prerelease requires an explicit tag.

For each release, choose a reviewed commit after the platform and client checks pass. Match the tag `vX.Y.Z` to the package version in `pyproject.toml`. Create an annotated tag and publish a GitHub Release only when authorized. Run the extended Tests workflow on the candidate before tagging. Verify tag validation before publishing. The release event validates again after publication and cannot block it retroactively. Mark the preferred stable version as latest. GitHub generates its source ZIP automatically. Keep existing tags fixed and issue a new version for changes.

Repeat the [agent setup](AGENT_SETUP.md) from empty directories with both the default request and the exact tag. Check the resolved commit, installed `--version`, both survey callers and client discovery. A private GitHub Release retains repository access controls.
