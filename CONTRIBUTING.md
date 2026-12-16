# Contributing to Syndesmos

Read [AGENTS.md](AGENTS.md) before editing. Use small synthetic projects, temporary homes and an isolated Python environment with SQLite, venv and ensurepip. Never submit real records, credentials, raw logs, client settings or local indexes. Keep sensitive findings out of issues and PRs. Contact the maintainer privately.

## What runs

[Tests](.github/workflows/tests.yml) runs for PRs, pushes to main, version tags beginning with v and a digit, published releases and manual dispatch. Push a feature branch and open a PR to start automatic checks. Further pushes update that PR. Newer runs replace older ones for the same PR or branch and event. Tag and release runs have unique concurrency groups.

| Tier | Checks |
|---|---|
| Fast | Validate links, examples, the shared agent prompt, CI policy and Python syntax. Build the sdist and its wheel once, check metadata and verify the unpacked source. Lint workflows on full runs. |
| Integration | Test the same wheel offline on Python 3.11 across Linux, Windows and macOS, plus 3.13 through 3.15 on Linux. Check each platform's first-use instructions and 30-hook benchmark on 3.11. Windows and macOS also exercise both real clients with disposable settings. Linux 3.12 installs the wheel with R and Stata support and must pass without skips. |
| Extended | Manual runs, version tags and published releases add 3.13 and 3.15 on Windows and macOS and install and remove the sdist in a clean environment. Tags must match the package version. No job publishes a package. |

For PRs we compare the proposed merge against its base. For main we compare against the tip before the whole push. Only root Markdown, Markdown under docs and website files can take the fast path alone. Renames check both paths. Unknown or empty diffs run integration. A failed fast job blocks the matrix. Matrix failures leave other platforms running. Check summaries for counts and benchmark timings and the verbose logs for individual failures.

[Pages](.github/workflows/pages.yml) independently checks every PR targeting main and every main push. Follow the [website guide](website/README.md) to reproduce the generated examples, link, inventory and JavaScript checks. Only main pushes and manual runs on main deploy.

## Run locally

From the root in a fresh Python 3.12 environment, start with the [README checks](README.md#start-development). For a CI wheel, start with an empty dist directory and run the following from a trusted checkout. Use [actionlint](https://github.com/rhysd/actionlint) 1.7.12 for the first command.

```sh
actionlint
python scripts/check_foundation.py
python -m unittest discover -s tests -p test_ci.py -v
python -m unittest discover -s tests -p test_install_prompt.py -v
python -m compileall -q src scripts tests website
python -m pip install -c .github/ci-constraints.txt build setuptools wheel twine
python -m build --no-isolation
python -m twine check --strict dist/*.whl dist/*.tar.gz
```

Switch to a fresh environment for each target Python version. Keep the checkout as the working directory. The test runner sets SYNDESMOS_TEST_WHEEL for the two installer lifecycle tests.

```sh
python -m pip install --no-index --find-links dist syndesmos
python -m pip check
syndesmos demo
syndesmos doctor
python -m scripts.ci_tests
python scripts/check_preview.py
```

Repeat the [getting started guide](docs/GETTING_STARTED.md) in another clean environment. For release validation also install the single dist/*.tar.gz with pip, run pip check and the demo, then uninstall Syndesmos and confirm the module is gone.

For the Linux adapter run use R 4.5.0, Git and Python 3.12. In Bash use the wheel built above.

```sh
wheel=(dist/*.whl)
python -m pip install -c .github/ci-constraints.txt "${wheel[0]}[stata]"
python -m pip check
python -m scripts.ci_tests --adapters
```

For the optional real-client checks review the vendors' terms, then use Node 22 and npm in the wheel environment. The fixture uses a loopback model without service credentials.

```sh
npm ci --prefix .github/clients --no-audit --no-fund
python scripts/check_clients.py .github/clients
```

## Review boundaries

Treat PR code, build scripts, workflow edits, generated HTML and artifacts as untrusted. Use GitHub-hosted runners, read-only contents permission and no secrets. Never run a fork checkout from a privileged event. Only consume the wheel from the same validation run. Use successful, reviewed main or release runs for installation. Pip and npm cache downloads only. Keep private data out of caches, including caches on main that fork PRs can restore.

When updating dependencies, review upstream changes and terms. Verify full action commit IDs against the upstream releases, regenerate the client lockfile with all target platforms and rerun extended validation. Review the [publication checklist](docs/PUBLICATION.md) before releasing.
