# Benchmarks

The project must earn the cost of building and maintaining an index. Track technical accuracy separately from the effect on an agent's work.

See the [release checklist](docs/RELEASE.md) for verification and the [GitNexus comparison](docs/GITNEXUS.md) for optional enrichment.

## Reference cases

| Case | Expected evidence | Failure to catch |
|---|---|---|
| B01 · [Python](examples/python/survey.py) | `total` called by `report` at 13 and `baseline` at 20. `deflate` called by `report` at 16 | Treating a conditional call as observed |
| B02 · [R packages](examples/r/survey/R/report.R) | One explicit call at line 4 resolves to [prices](examples/r/prices/R/deflate.R) line 1 | Duplicating a bare call or missing shorthand syntax |
| B03 · [Stata programs](examples/stata/price_report.ado) | `price_report` calls `price_check` at line 2. Driver executes two scripts and invokes the program | Conflating files and program names |
| B04 · [Stata lineage](examples/stata/manifest.json) | `real_welfare` has immediate inputs `welfare` and `cpi`. External leaves are `labor`, `transfers` and `cpi` | Inferring global order from directory traversal |
| B05 · [Dynamic target](examples/stata/dynamic.do) | Unresolved local macro at line 2 with a diagnostic | Inventing a command |
| B06 · [Public PIP sites](benchmarks/pip-sites.csv) | 53 sites, 45 distinct pairs, 13 target names. See [pinned sources](docs/PILOT.md) | Treating pair counts as site counts |
| B07 · Refresh | Add, rename, modify and remove a caller. Change NAMESPACE without editing R files. Restart after an offline edit | Stale edges, duplicate sites or incorrect exports |
| B08 · Isolation | Two same-named packages in different worktrees. Excluded files and an escaping symlink | Wrong checkout or unintended disclosure |
| B09 · Agent context | Same question in both clients with the skill installed | Empty, stale, duplicated or oversized context |
| B10 · Runs and notes | Compare a CPI-present run and a CPI-absent run, then change an assumption | Mixing run histories or presenting stale intent as reviewed |

The initial checker validates the reference material only. Add analyzer tests as each capability lands. Work in temporary copies. The Stata files are parser inputs. Run any behavioral checks separately with controlled synthetic data in a licensed environment.

## Evaluation method

1. Freeze project revisions and hand-review the expected facts before scoring. Use separate development and held-out cases. Keep reference files outside the set of paths the agent can retrieve during a blinded trial.
2. Compare a source-only agent with the same agent plus Syndesmos. Add the GitNexus variant as a third arm where appropriate. Fix model, effort, prompt, allowed tools, checkout, input data and pass criteria. Start each trial in a clean session. Randomize arm order for each task.
3. Include explanation, impact analysis, bug repair and cross-package edits. Pilot with at least three independent trials per arm and task. Report per-task outcomes, sample sizes and uncertainty before drawing general conclusions.
4. Verify answers against source and held-out tests. Record unsupported claims separately from omissions. Check that a change preserves behavior on both sides of a branch.
5. Save a concise report with versions, operating system, revision, trial ID, arm, pass/fail, tool calls, files read, tokens when available, wall time, index time, index size and unresolved counts. Mark missing measurements as unavailable. Exclude secrets, prompts with private data and raw traces.

## Metrics and proposed gates

- Compare static sites by project, caller, qualified target, relative path and line, retaining multiplicity. Compute pair scores separately. Recall is matched reference facts divided by reference facts. Compute precision only after adjudicating extra predictions. Report unscorable cases.
- Require all applicable synthetic assertions to pass, including negative cases. For the pinned PIP boundary target 45 of 45 pairs and account for all 53 sites. The reference set covers only explicit qualified calls in one direction.
- Require incremental and clean results to agree after normalizing volatile metadata. Require zero cross-worktree leakage in isolation tests.
- Measure cold indexing separately from warm queries. Target p95 under 300 ms for a caller query on the reference setup and an initial 1,000-token context budget. Document hardware, tokenizer and corpus. These are design targets.
- Report paired changes in correctness, median token use, elapsed time and files opened. Include setup cost amortized over 1, 10 and 100 sessions. Accept efficiency gains only if task correctness is preserved. No agent savings have been demonstrated yet.

## Map-first comparison

Run from a full Git checkout with the development package installed. The
following opt-in commands use temporary maps. The first two run the same
instrumented CLI against each version. The shell example uses a temporary
source directory for the trusted release. Use an isolated installation of
that release on systems without these shell commands.

```sh
baseline=$(mktemp -d)
git archive v0.2.0 | tar -xf - -C "$baseline"
PYTHONPATH="$baseline/src" python benchmarks/refresh.py
python benchmarks/refresh.py --require-reuse
python benchmarks/questions.py
```

The review run compared v0.2.0 with `5a4499e` on macOS arm64 using
Python 3.14.4. The fixture used 1,000 tiny Python files,
each with one recursive call. Times include starting a process, loading the
CLI, source checks and JSON. Query times are median and 95th percentile of
20 warm calls. Each other row is one run. Reads and bytes count eligible
source content only and were identical in both versions.

| Operation | v0.2.0 ms | 5a4499e ms | Reads / bytes | Python parses before → after | Sites relinked in each |
|---|---:|---:|---:|---:|---:|
| Cold index | 290.8 | 245.2 | 2,000 / 59,560 | 1,000 → 1,000 | 1,000 |
| Callers, median / 95th | 159.8 / 204.9 | 138.2 / 227.9 | 1,000 / 29,780 | 0 → 0 | 0 |
| Unchanged refresh | 255.0 | 224.6 | 2,000 / 59,560 | 0 → 0 | 0 |
| One changed body | 246.8 | 206.5 | 2,000 / 59,560 | 1,000 → 1 | 1,000 |

The final database grew from 897,024 to 1,564,672 bytes after the edit. Timings varied
between runs. The median query was faster in this run and the 95th percentile
was slower. The reliable improvement was the number of parses. Refresh
reads twice for final validation. SQLite query plans used the existing
incoming, outgoing and symbols indexes. No extra lookup indexes were needed.

### Simulated questions

[The script](benchmarks/questions.py) stages only Python sources and tests
plus the household fixture from the audit revision. It runs no staged code.
One deterministic strategy reads each file matching a broad text search
and filters sites by spelling. The other uses context or expanded search
followed by context and reads the cited files. It counts a file as irrelevant
when it contains no expected site. Both get the same domain terms.
Tokens count returned evidence plus entire opened files, using optional
`--tokens` with tiktoken 0.14.0 and o200k_base. No model was asked to answer.
The source scan runs in-process and map queries include CLI startup. A
separate cold map build took 164.6 ms.

| Request and strategy | Correct / expected | Missed / extra | Irrelevant files | Tokens | ms |
|---|---:|---:|---:|---:|---:|
| Change resolve, source | 3 / 3 | 0 / 0 | 14 | 30,069 | 4.3 |
| Change resolve, map | 3 / 3 | 0 / 0 | 0 | 6,925 | 77.2 |
| Adjust income for inflation, source | 1 / 1 | 0 / 0 | 5 | 10,413 | 6.5 |
| Adjust income for inflation, map | 1 / 1 | 0 / 0 | 0 | 1,582 | 165.8 |

On the development checkout the initial resolve context alone measured
947 tokens. Four paraphrases with no matching target words found
0/4 targets in the first three results. Supplying hand-selected domain terms
found 4/4. This small example measures literal retrieval and the effect of
query wording. It cannot establish semantic quality, agent behavior or savings.

## Recheck 93 public call sites

This optional comparison uses four clean, separate Git folders under one
parent. Use the exact versions below, including their tests and examples.
Keep them outside Syndesmos and its Python environment. Follow the licenses
in the linked sources. The comparison stores no third-party source in this
repository.

| Folder | Revision |
|---|---|
| pipdata | [776ea81](https://github.com/PIP-Technical-Team/pipdata/tree/776ea813bd14abd081678925c5efe0aa9ea9e858) |
| pipload | [336adbe](https://github.com/PIP-Technical-Team/pipload/tree/336adbe7549b09b8470f4d017f614cb6409135ef) |
| cacheit | [bd84847](https://github.com/randrescastaneda/cacheit/tree/bd84847bb37f8ff79457e46e16c7cd27c9e93c20) |
| do2screen-py | [a888d10](https://github.com/randrescastaneda/do2screen-py/tree/a888d108b52e9000fa370afed0387b6e0e51ac34) |

From a clean Syndesmos checkout with Rscript and the package installed
with its Stata extras, substitute the parent folder for PARENT and run

```sh
python -I benchmarks/audit.py PARENT --strict
```

The command uses the installed registry 0.6.0 and do2screen-py 1.1.0.
The separate do2screen-py 1.2.0 folder is read as text only. Missing tools,
unexpected versions and edited folders stop the check. Temporary copies
contain only eligible files. The check runs offline.
Use fresh, complete folders. The check refuses even ignored files and
files that Git has been told to omit from normal change checks.

Read the JSON summary and the individual sites. The [reference](benchmarks/audit.py)
uses file, line, project and expected definition independently of the map.
Extra occurrences are checked at reviewed names and locations only. Strict
mode rejects wrong targets, duplicates and losses from the reviewed baseline.
An uncertain name is a lead for inspection. It counts separately from a link.
The command also checks all pages of the named Python and Stata leads
against the saved map, including any outside the 93 reviewed locations.

Two installations reproduced these results on the code from 3f7cc3d.

| Group | Linked | Named but uncertain | Missing |
|---|---:|---:|---:|
| Explicit pipdata calls into pipload | 53 | 0 | 0 |
| Grouped pd_deflation | 3 | 0 | 0 |
| cacheit | 2 | 0 | 8 |
| trace | 1 | 25 | 1 |

After the Stata punctuation fix, strict mode requires all ten cacheit calls
at the reviewed lines to link to `cacheit.ado` line 18 exactly once. It checks
for extra calls to the same program, 39 program definitions and the original
seven file links. Omit `--strict` to inspect earlier results.

Following explicit Python re-exports added 18 links to the original one.
Imports inside functions added seven more. The last call, at
`tests/test_derivation_evidence.py:17`, belongs to
`inspect_example.<locals>.inspect`. It is now a named lead. Strict mode
requires 92 links across all four groups and permits uncertainty only at
that nested call. A missing call fails the check.

The restricted R comparison and full paired map each had 45 distinct
caller and target pairs across 13 targets. All five caller diagrams agreed
with the saved map. Each one-file edit produced a stale warning and then
the same evidence as a clean rebuild. These selected cases cannot estimate
accuracy across a language.

Compare the `sites` and `graphs` sections between runs. The `edits` section
reports file reads, Python files parsed (`parses`), R inputs and batches,
Stata program files, sites checked for links, final database bytes and
one elapsed time per refresh including startup. Treat times as descriptive.
Regular tests use [small local examples](tests/test_audit.py).

## Focused answers and warning cost

These are default `callers NAME --json` answers on four separate maps of
the full [reviewed checkouts](#recheck-93-public-call-sites). The small Python
example defines `target`, two functions that call it once each and a separate
function with 300 lines calling an unknown name. The first comparison uses
3f7cc3d. The second includes the caller fixes through 8ede4bf. The last
changes the answers without changing those caller counts.

Each size is **UTF-8 bytes / tokens**. Tokens are units of text measured
with the optional tiktoken 0.14.0 o200k_base encoding. Total size includes
the closing newline. Warning size is measured separately on
`json.dumps(response["diagnostics"])`. Local project IDs can change token counts.

| Project and name | Calls at 3f7cc3d → now | 3f7cc3d total | Its warnings | Before shortening | Its warnings | Focused total |
|---|---:|---:|---:|---:|---:|---:|
| pipdata · pd_deflation | 2 → 2 | 10674 / 4054 | 9176 / 3458 | 10675 / 4063 | 9176 / 3458 | 1565 / 612 |
| pipload · load_gmd_valid_inv | 0 → 0 | 10338 / 4325 | 9269 / 3880 | 10339 / 4327 | 9269 / 3880 | 1136 / 466 |
| cacheit · cacheit | 2 → 10 | 10860 / 4315 | 9307 / 3696 | 12604 / 5012 | 9296 / 3694 | 3374 / 1334 |
| do2screen-py · trace | 1 → 26 | 10236 / 4286 | 9011 / 3794 | 13995 / 5361 | 9011 / 3794 | 5163 / 1613 |
| Small example · target | 2 → 2 | 9780 / 3822 | 8595 / 3352 | 9781 / 3875 | 8595 / 3402 | 1252 / 505 |

Each answer previously repeated 50 workspace warnings. The focused
answers return zero unrelated rows, with the empty list taking 2 bytes
and 1 token. The two longer answers retain all 10 and 26 sites.
[Automated checks](tests/test_query.py) bound bytes, verify row counts and
recover all warnings through status, including duplicates. They require
no tokenizer or external project.

## Exact definitions

Build one fresh map per [pinned project](benchmarks/audit.py), including
tests. Run `syndesmos search NAME --db MAP --json` with the default three
results and again with `--limit 100`. Count positions from one. Check the
file and line with `context @ID` on the same map. The initial ranks at
`3f7cc3d` were unchanged through #42.

| Project | Name | Target | Before | With exact matching |
|---|---|---|---:|---:|
| pipdata | pd_deflation | R/pd_deflation.R:424 | 9 | 1 |
| pipload | load_gmd_valid_inv | R/load_dlw_data.R:323 | 1 | 1 |
| cacheit | cacheit | cacheit.ado:18 | 2 | 1 |
| do2screen-py | trace | src/do2screen/trace.py:99 | 5 | 1 |

The four simulated purpose questions in `python benchmarks/questions.py`
still found 0/4 targets with the original wording and 4/4 after adding
domain words. The [separate evaluation](benchmarks/discovery-protocol.md)
sets aside new questions to test discovery when the name is unknown.

## Attached descriptions

Use one disposable map per [pinned project](benchmarks/audit.py) with tests,
Rscript, the Stata registry and default documentation enabled. Join
`definitions` to `details` by `id`, exclude `kind = 'file'` and count the
`documentation` value in the metadata. Each cell shows attached / filtered /
missing definitions. The two projects with Stata scripts lacked an ordered
manifest for variable tracing. That gap does not prevent program lookup.

| Project | #16 | Through #43 | Revised reader |
|---|---:|---:|---:|
| pipdata | 132 / 39 / 299 | 132 / 39 / 299 | 129 / 42 / 299 |
| pipload | 44 / 20 / 6 | 44 / 20 / 6 | 49 / 16 / 5 |
| cacheit | 0 / 0 / 39 | 0 / 0 / 39 | 0 / 0 / 39 |
| do2screen-py | 129 / 57 / 504 | 130 / 58 / 524 | 133 / 55 / 524 |

The nested Python work added 22 definitions before this change. Of the same
definitions mapped through #43, 13 gained summaries and eight lost them
under stricter instruction and quoted value filters. One empty R heading now leads to a
filtered parameter tag. The four exact lookups still ranked first.

- R now cites the matching return description at `R/load_dlw_data.R:315`
  for `load_gmd_valid_inv`. Several pipdata titles beginning with commands
  like “Print” were filtered. The helper at `R/aaa.R:106` lacks a summary.
- Python now finds `build_parser` at `src/do2screen/cli.py:33` by words on
  line 34 after dropping an inline code name. The next description at
  line 91 remains filtered. `is_numeric` in `grammar.py` has no docstring.
- The setup heading above `cacheit.ado:18` and the intervening command
  before line 881 cannot establish purpose. The separate `cacheit.sthlp`
  names the main program and describes several subcommands. A common file
  stem cannot reliably assign its prose to one definition. Help files
  remain outside the inventory. The [Stata examples](tests/test_documentation.py)
  check explicit program summaries and detached text.

## Search decision

**Keep the existing word search.** Adding singular and plural forms gained
zero correct answers on the reserved questions. The [predeclared minimum](benchmarks/discovery-protocol.md)
was three. There was no approved local model available to test matching
by meaning. Its accuracy, cost, version and license are unmeasured. No
model was downloaded and no model integration is recommended on this evidence.

Use the [same four checkouts and installed tools](#recheck-93-public-call-sites)
and a file outside those trees. Run from the Syndesmos root.

```sh
python -I benchmarks/discovery.py PARENT > discovery.json
```

The [program](benchmarks/discovery.py) verifies revisions, the frozen
[questions](benchmarks/discovery.csv) and unique target locations. It
searches one map per project with a limit of three, using the same query
function as the CLI. Both methods see the same saved evidence. The second
adds at most eight word forms to one query, skipping exact names. The
simple spelling rules can produce nonwords. Labels never supply search
terms. JSON includes the queries, ordered paths and lines, grades, first
relevant rank, word overlap, availability of documentation, costs and
totals. A tie means two returned items have the same exactness and score.
The usual project, file, line, name and ID order breaks ties. Two runs
agreed on every result, grade and summary, excluding timing.

### Results with documentation

Both methods had the following results on the reserved set. First and
top three count questions with any accepted result. Recall averages the
fraction of accepted definitions found per answerable question. Mean
reciprocal rank gives 1, ½ or ⅓ for the first accepted result, zero for
a miss. A primary definition earns grade 2 and an alternative earns 1.

| Language | First | Top three | Recall | Mean reciprocal rank | Unrelated answers on absent cases |
|---|---:|---:|---:|---:|---:|
| R | 7/10 | 8/10 | 0.750 | 0.750 | 1/2 |
| Python | 3/5 | 4/5 | 0.600 | 0.667 | 0/1 |
| Stata | 1/5 | 3/5 | 0.600 | 0.400 | 0/1 |
| Combined | 11/20 | 15/20 | 0.675 | 0.642 | 1/4 |

- Both methods retrieved the primary target on all 15 hits and kept all
  four exact names first. Neither gained or lost a hit. For eight questions
  with two accepted targets, five had a hit and seven of 16 targets were found.
- Expansion added 53 words across 20 answerable questions and changed six
  result lists. Four of five misses originally had no results. Expansion
  returned unrelated results for two of these. The five misses shared no
  searchable word with any accepted target. For the four cases without a
  responsible answer, both methods returned unrelated R functions for
  “translate interviews into Japanese” and nothing for the other three.
- With documentation disabled both found 12/20 and placed 7/20 first,
  with no false answers on absent cases. Expansion gained one and lost one.
  In separate one-line edits both methods found the new summary word and
  stopped finding the old one in every project.
- The four development examples scored 0/4 at `3f7cc3d` and 1/4 after
  the documentation changes. Both methods found “validated inventory”
  first. Their results are excluded from the 24 reserved questions.

These are judgments from one source reader, recorded before tuning.
Some questions share definitions. One answer changes the overall hit rate
by five percentage points and the Python or Stata rate by twenty. The
sample cannot establish language-wide accuracy. A search hit gives a
candidate to inspect and does not establish a dependency.

### Costs on this run

Times are milliseconds on one Mac with Python 3.14.4. Each fresh map had
a single build. Edit time covers a documentation-only change after adding
a test definition in a temporary copy. Warm times include map verification
and expansion, excluding interpreter startup. Each method ran the seven
project questions three times in alternating order after warmup. The 95th
percentile is the 20th sorted time out of 21.

| Project | Build | Edit | Map bytes | Ordinary median / 95th | Expanded median / 95th | Peak Python bytes ordinary / expanded |
|---|---:|---:|---:|---:|---:|---:|
| pipdata | 1782 | 1655 | 4042752 | 7.47 / 7.73 | 7.93 / 8.16 | 825844 / 921852 |
| pipload | 357 | 361 | 675840 | 2.50 / 2.65 | 2.56 / 2.66 | 178438 / 195882 |
| cacheit | 64 | 12 | 299008 | 1.26 / 1.60 | 1.45 / 1.63 | 185709 / 200585 |
| do2screen-py | 192 | 50 | 2633728 | 7.94 / 9.50 | 8.76 / 11.17 | 1049673 / 1326969 |

Expansion changes only the question. Both methods share one build, update
and map with zero model bytes. A separate pass measured peak Python
allocations with `tracemalloc`. Native memory is outside this measure.
If another measurement is active, peak bytes are reported as `null` and
that measurement continues unchanged.
These timings are descriptive. The retrieval threshold failed independently
of cost. No project code was executed. Missing Stata order manifests limit
variable tracing in two trees and do not prevent definition search.

## R file reuse

Run the [strict audit](#recheck-93-public-call-sites). It measures a new
map, an unchanged refresh and one appended caller in separate processes.
`builds` and `edits` include startup, source reads, actual R inputs, bytes,
parser batches, sites checked and map size. Runtime version checks are
excluded from parser counts. Times below are one observation each in
milliseconds on a Mac with Python 3.14.4 and R 4.6.2. Compare file counts
across machines. The earlier `3f7cc3d` also parsed 42 and 30 R files on edits.

| Map and version | Build / unchanged / edit ms | R files in those steps | Bytes sent to R on edit | Edited map bytes |
|---|---:|---:|---:|---:|
| pipdata through #45 | 2262 / 233 / 2218 | 42 / 0 / 42 | 765735 | 4026368 |
| pipdata with reuse | 2015 / 196 / 476 | 42 / 0 / 1 | 46737 | 4689920 |
| pipload through #45 | 639 / 189 / 642 | 30 / 0 / 30 | 176007 | 675840 |
| pipload with reuse | 597 / 145 / 316 | 30 / 0 / 1 | 11342 | 811008 |

Each build and edit used one R batch. Unchanged refreshes used none.
Every step read 232 files for pipdata or 92 for pipload, counting the
final consistency check. The respective maps checked 9503 and 1405 sites
at creation, zero on unchanged refresh, and 9504 and 1406 after the edit.
Larger maps store names, arguments, source locations and unlinked calls.
They exclude raw R expressions and literal values. Projects with a
`_targets.R` driver still parse all eligible R files on changed snapshots.

On the full paired map the audit changed only the export of
`load_gmd_valid_inv` in pipload, keeping length and modification time.
The map detected both changes. Three callers became three “target not
exported” warnings. Restoring the file recovered all three callers and the
original snapshot. Each refresh parsed zero R files, read 324 inputs
and checked 10908 sites. Both matched fresh builds for stored relationships,
diagnostics, context, search and graph. The 53 explicit sites, 45 pairs,
13 targets and the reverse call at `R/load_pip_deflated_data.R:165` remain
covered. The [small tests](tests/test_native_reuse.py) also check recovery
after invalid syntax, concurrent edits, damaged data and a missing Rscript.

## Stata file reuse

The [strict audit](#recheck-93-public-call-sites) counts Stata program file
analysis separately from staging do-files for variable tracing. It also
records reads, linked sites and bytes. Run `syndesmos doctor --json` to
verify registry 0.6.0 and do2screen-py 1.1.0. No Stata runtime is used.

| cacheit | Build / unchanged / edit ms | Program files in those steps | Build / edited bytes |
|---|---:|---:|---:|
| Through #46 | 160 / 97 / 156 | 13 / 0 / 13 | 299008 / 303104 |
| With reuse | 141 / 103 / 136 | 13 / 0 / 1 | 368640 / 372736 |

The #16 baseline also processed all 13 after an edit. This one Mac run
includes command startup. Treat timings as illustrative. Each operation
read 26 inputs across two freshness passes. The build checked 323 sites,
the unchanged refresh zero and the edit 324. The edit passed 2758 bytes
to program analysis. All 39 programs, ten reference calls and seven file
links matched. The project supplies no order manifest, so no variable
sequence was replayed.

In [the ordered example](examples/stata/manifest.json), the build checked
five program files and staged four do-files for one replay. The
`lineage_replays` count measures project-level rebuilds. For this example
one rebuild uses three calls to do2screen, one to inventory the variables
and one each to trace `welfare` and `real_welfare`. An unchanged
refresh did neither. A one-file program edit checked one program file.
Changing the order checked zero program files. Each change replayed the
ordered analysis once across the four staged do-files. The map used 90112
bytes. Separate processes took 213 ms to build, 126 ms for an unchanged
refresh, 191 ms after a program edit and 182 ms after reordering.

The direct inputs to `real_welfare` are `welfare` and `cpi`. External inputs
are `labor`, `transfers` and `cpi`. Reversing the order made `welfare`
unbound at the point of use. Restoring the order recovered the original
answers. [Repeated file references](tests/test_stata.py) preserve separate
variable versions even after editing just the included script.

## Remaining refresh costs

With an installed checkout, Rscript and the [pinned projects](benchmarks/audit.py),
run `python -I benchmarks/profile_refresh.py /path/to/checkouts`. The directory
must contain clean pipdata and do2screen-py checkouts. The script copies only
eligible files, edits those temporary copies and runs the installed CLI.
The third project has 1,000 recursive Python functions in separate files.
The synthetic edit keeps size and timestamp. The real edits append a comment
to pd_deflation.R or trace.py. Each addition and deletion affects one file.

The [raw measurements](benchmarks/refresh-sample.csv) compare `e6bb412` with
the same code preparing each definition once. To reproduce the first run,
use this script with the earlier package installed. The machine was an Apple
M5 Pro with 48 GiB, macOS arm64 (Darwin 25.6), Python 3.14.4, SQLite 3.53
and R 4.6.2. Times below are milliseconds before → after. Each refresh
is one instrumented run. Each lookup shows the median / 95th percentile
of 20 separate ordinary CLI processes including startup, on the same map.
The 300 ms caller target is a reference for this setup.

| Project | Cold | Unchanged | Edit | Add | Delete | Callers | Context |
|---|---:|---:|---:|---:|---:|---:|---:|
| Synthetic | 288 → 255 | 195 → 182 | 255 → 226 | 223 → 202 | 240 → 214 | 143/177 → 148/184 | 144/159 → 135/152 |
| do2screen-py | 368 → 348 | 97 → 93 | 131 → 136 | 135 → 133 | 140 → 132 | 97/102 → 91/96 | 95/102 → 93/98 |
| pipdata | 1920 → 1820 | 175 → 213 | 496 → 516 | 418 → 405 | 273 → 276 | 176/187 → 213/225 | 175/199 → 177/195 |

Rechecking the earlier `refresh.py` comparison on the same machine gave
the following values. Database sizes can vary across temporary directories.

| Version | Edit parses | Edit ms | Edited database bytes | Caller median / 95th ms |
|---|---:|---:|---:|---:|
| v0.2.0 | 1,000 | 264 | 884,736 | 149 / 179 |
| PR 16 (`3f7cc3d`) | 1 | 233 | 1,556,480 | 139 / 199 |
| PR 47 (`49765d3`) | 1 | 319 | 1,597,440 | 140 / 168 |

**Decision.** Use the same prepared values for the definition identifier
and the database row. This halves conversions on edits from 2,000 to 1,000,
1,492 to 746 and 940 to 470 respectively. Time inside that step went from
2.01 to 0.99, 1.42 to 0.77 and 0.95 to 0.51 ms. Whole-command times vary
too much to infer a general speedup. No state survives the operation.

- The synthetic edit spent 111 ms checking contents, including 108 ms
  finding and reading files, and 66 ms starting the instrumented process.
  One Python file was analyzed. Each lookup read 1,000 files. Refresh read
  2,000 including the final check for concurrent edits. Retain both passes
  to catch changes even with restored timestamps or untracked files.
- The R edit spent 230 ms parsing one file and 77 ms checking tool versions.
  Skipping these checks could reuse evidence from a different analyzer.
- Unchanged refresh and both queries wrote zero rows, parsed zero files
  and relinked zero sites on all three projects. Edits relinked 1,000,
  3,176 and 9,503 sites. Identifiers depend on the whole snapshot. Even
  unchanged callers can gain or lose targets. Keep rebuilding current rows
  in one transaction and retain the separate history of notes and runs.
- SQLite query plans in the report show indexed lookups by name and
  incoming and outgoing relationships. Broader checks still scan tables
  including files and unresolved sites. These runs provide no case for
  another index or a background process.

The detailed times overlap. Inventory includes the source scan (including
directory enumeration), hashing and bookkeeping. Verification includes a
second inventory and tool checks. Database timings cover the write statements
and exclude commit. Startup ends after the measurement imports. JSON timing
covers encoding the answer. The instrumented process also collects query
plans and counts, so use the separate warm samples for lookup comparisons.
Empty timing fields mean the step did not run. Sizes and read volumes are
in bytes. The `parses` field counts Python files and `r_files` counts R files.

## Paired client pilot

The [protocol and result schema](benchmarks/pilot.md) cover eight
[ordinary requests](benchmarks/pilot.csv). The [offline observer tool](benchmarks/pilot.py)
prepares one session at a time. Its [smoke tests](tests/test_pilot.py)
exercise matching, withholding efficiency credit and detection of contamination.

**Live results on 16 December 2026.** Both disposable profiles reported
no login. No isolated client credentials were available. No client was asked
to perform a task. All eight tasks in all three conditions remain outstanding
for both clients. Each requires three independent repetitions.

| Client build | Source | Skill and map | Plus project instructions |
|---|---:|---:|---:|
| Codex 0.177.4 | 0/24 | 0/24 | 0/24 |
| Claude Code 2.1.347 | 0/24 | 0/24 | 0/24 |

Live compliance, correctness, token use, tool counts, latency and savings
are unknown. Installation and login checks cannot establish any of these.
The offline preparation on `cea2c10` matched source fingerprints across
all three conditions for each of the eight tasks, using the pinned public
copies and the invoice example. This includes a missing R analyzer,
overlapping maps and a stale handoff.

For comparison, running `benchmarks/questions.py --tokens` against a fresh
installation of `3f7cc3d` with tiktoken 0.14.0 measured 30,069 versus 6,920
tokens of returned evidence for resolve and 10,413 versus 1,577 for inflation.
Both approaches found the three and one expected sites respectively. The
map totals vary slightly across temporary paths and generated identifiers.
These are simulated retrieval costs only.
