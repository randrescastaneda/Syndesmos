# Private pilot · Installation and analyst workflows

The pilot exercised the installed CLI and prompt hooks on four pinned public projects. Each trial used isolated homes, synthetic prompts and a fresh installation of Syndesmos. No survey records, user settings, model service or live Stata session were involved. These are automated checks. A human usability study remains open.

## Can an analyst get started?

- A clean virtual environment in a path containing spaces installed the offline core wheel. The temporary demo, indexing and caller lookup worked without optional analyzers. The [quick start](../README.md#install-and-try-it) also covers a persistent uv install and Windows PowerShell.
- A user-site install could run the demo but failed under the isolated interpreter used by hooks. The installer now catches that mismatch before writing settings and recommends a virtual environment or uv.
- With the two pinned Stata packages installed without their dependencies, doctor suggested a repair and indexing reported missing coverage in JSON. Installing PyYAML and Pydantic and refreshing restored the expected three external inputs for the synthetic example.
- [First-use tests](../tests/test_first_use.py) also exercise missing maps, malformed client settings, Unicode output, swapped maps, paging and disjoint projects. The [client check](../scripts/check_clients.py) uses real CLI binaries, disposable homes and local model responses.

## Selected caller checks

| Project | Selected target | Expected source evidence | Result |
|---|---|---|---|
| do2screen-py | `build_result` | `trace` in src/do2screen/trace.py at line 142 | 1/1 |
| pipdata and pipload | `load_gmd_valid_inv` | `pd_change_report` at 20, `pd_process_data` at 110 and `pd_run_pipeline` at 474 | 3/3 |
| cacheit | `cacheit_hash` | Three calls in cacheit.ado at 198, 252 and 257 | 3/3 |

The R workspace rejected stale results after a temporary caller was added and again after removal. Rebuilding changed the site count from three to four and back to three, restoring the original snapshot. The separate [pinned comparison](../scripts/check_r_sites.py) matched 53 of 53 explicit qualified sites across 45 pairs and 13 targets. The macro-expanded Stata command at line 591 remained unresolved.

## Cost of a prompt

The table shows the first trial per build on Linux, AMD EPYC 9V74, Python 3.12.14, SQLite 3.53.1, R 4.5.0, registry 0.6.0 and do2screen-py 1.1.0. Each row uses one cold index, one warmup and 30 timed prompt hook processes per build. Times include interpreter startup and freshness checks. P95 is the 29th sorted observation. Cold index, median and context sizes below are for the follow-up build.

| Workspace | Files | Cold index | Merged PR #4 p95 (`aee311a`) | Follow-up p95 (`a66fc8a`) | Median | Context characters |
|---|---:|---:|---:|---:|---:|---:|
| Python | 13 | 183 ms | 107.7 ms | 100.6 ms | 81.7 ms | 569 |
| R | 76 | 5,758 ms | 393.2 ms | 201.7 ms | 138.2 ms | 1,139 |
| Stata | 7 | 177 ms | 188.8 ms | 113.4 ms | 85.6 ms | 1,070 |

The first R run exceeded the [300 ms target](../BENCHMARKS.md). The follow-up loads only base R for the version check and retrieves one diagnostic page plus a lookahead row from SQLite. All three samples then met the target. Timing varies by machine and load. The R workspace still takes seconds to rebuild. Use the foreground watcher for repeated edits.

A second paired run with the final pilot script checked all seven locations in both CLI and hook results. R p95 went from 351.3 to 179.0 ms. Python measured 107.1 and 105.9 ms, and Stata measured 116.4 and 167.4 ms. The samples support the R change. Neither of the other languages showed a substantial, consistent improvement.

The first follow-up databases occupied 270,336, 4,399,104 and 143,360 bytes respectively. The analyzers produced 846, 10,157 and 393 unresolved diagnostics, including unsupported syntax and external references. The seven hand-checked sites cover specific questions. They give no general precision or recall estimate. Run `syndesmos status --json` for coverage and use the reported next offset for additional pages.

## Repeat privately

1. Follow the [workspace setup](DEVELOPMENT.md) with base R and the Stata extra installed. Run `syndesmos doctor`. Ensure the selected Python can run `python -I -m syndesmos demo`.
2. Use a trusted parent directory containing Git repositories named `do2screen-py`, `pipdata`, `pipload` and `cacheit` with the [pinned commits](PILOT.md#pinned-inputs) available. The script reads committed blobs for the Python package, R package sources and metadata, and top-level Stata ado files. It ignores local Git replacements and stages only those files in temporary directories. The separate R comparison needs clean checkouts at the two pinned revisions.
3. Run the following from the trusted Syndesmos checkout, replacing PARENT with the directory from step 2.

```sh
python scripts/check_private_pilot.py PARENT
python scripts/check_r_sites.py PARENT
```

The [pilot script](../scripts/check_private_pilot.py) checks exact caller locations in the CLI and hook context, snapshot identity, a prompt privacy marker and the context length bound. It prints aggregate measurements and removes temporary maps. To compare builds, run the same script with each build's installed Python interpreter.

The next useful study is a private first session with analysts on their own machines. Measure time to first correct answer, recovery from missing tools and successful hook removal. Collect only consented, non-sensitive feedback. The [public release gates](RELEASE.md#privacy-and-release-gates) remain in effect.
