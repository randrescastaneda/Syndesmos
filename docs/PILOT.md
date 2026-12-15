# Evidence from the December 2026 pilot

The exploratory tools were run on public checkouts before this project began. The SQLite experiment combined custom R extraction, a CodeGraph projection for Python and a Sight adapter for Stata. The GitNexus experiment had its own database. The two stores were independent. Neither represents a shipped Syndesmos implementation.

## Pinned inputs

| Project | Revision | What was inspected |
|---|---|---|
| [pipdata](https://github.com/PIP-Technical-Team/pipdata/tree/776ea813bd14abd081678925c5efe0aa9ea9e858) | `776ea81` | R sources and package metadata |
| [pipload](https://github.com/PIP-Technical-Team/pipload/tree/336adbe7549b09b8470f4d017f614cb6409135ef) | `336adbe` | R sources and package metadata |
| [do2screen-py](https://github.com/randrescastaneda/do2screen-py/tree/4b53197dc69e45299aad4b618e89cf7400d6a2c2) | `4b53197` | Python 1.1.0 package and a synthetic trace |
| [stata-command-registry](https://github.com/randrescastaneda/stata-command-registry/tree/7d3d6a979b73d257f52a8e4fcbaa8fed6b7a20e2) | `7d3d6a9` | Dictionary 0.6.0 for project tracing |
| [cacheit](https://github.com/randrescastaneda/cacheit/tree/bd84847bb37f8ff79457e46e16c7cd27c9e93c20) | `bd84847` | Stata program, helper commands and tests |

## R package boundary

The [reference CSV](../benchmarks/pip-sites.csv) lists explicit pipload calls from pipdata. The pilot checked qualified names at source lines and compared the results with [saber](https://cran.r-project.org/package=saber) 0.8.0. For a new run, mount the two checkouts side by side, restrict analysis to package sources and metadata, and compare targets and individual locations before collapsing repeated sites.

| Analyzer | Distinct matching caller–target pairs | Interpretation |
|---|---|---|
| GitNexus 1.6.13-rc.260 | 45 / 45 | Successful on this particular namespace boundary. The engine reported incomplete generated flows and unverified source references. |
| saber 0.8.0 | 45 / 45 | Qualified calls found. Bare duplicates required care. Some shorthand function definitions were missed. |
| CodeGraph 1.6.7 | 0 / 45 | The stored calls table did not connect this pair of R packages. Python was evaluated separately. |

A temporary caller raised the number of known consumers of `load_gmd_valid_inv` from three to four and removal restored three. GitNexus's single-repository watcher and a separate polling helper for sibling packages were tested.

### A question worth preserving

[The ordinary pipeline](https://github.com/PIP-Technical-Team/pipdata/blob/776ea813bd14abd081678925c5efe0aa9ea9e858/R/pd_run_pipeline.R#L440-L478) loads the validated inventory when `inv` is null. Valid `recipes` take an earlier route. The other callers are `pd_process_data` and `pd_change_report`, the latter using a default argument. The [loader](https://github.com/PIP-Technical-Team/pipload/blob/336adbe7549b09b8470f4d017f614cb6409135ef/R/load_dlw_data.R#L323-L338) consults pipfun and stamp. These are source observations. No PIP data was loaded.

## Python and Stata

- A Python profile of `do2screen.trace` on two synthetic income statements recorded registry initialization and checking, parser construction, graph parsing and result assembly in that order. This describes one invocation.
- Given an explicit two-file order, do2screen-py traced real welfare to welfare and CPI, and welfare to labor and transfers. The package reads source text. That experiment did not run Stata.
- Sight 0.18.3 plus the pilot adapter found 39 program definitions including tests, 129 possible local calls, 46 dynamic command sites and seven file edges in cacheit. Four diagnostics affected two test files. [Line 591](https://github.com/randrescastaneda/cacheit/blob/bd84847bb37f8ff79457e46e16c7cd27c9e93c20/cacheit.ado#L591) shows why a macro-expanded command needs runtime evidence.

Use these cases to design tests. They establish neither general analyzer accuracy nor savings in AI usage.
