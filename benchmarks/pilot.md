# Paired coding sessions

This protocol tests whether an agent finds a map without a reminder, answers
correctly and needs fewer resources. It keeps **source alone**, **skill plus
map**, and **skill plus map plus project guidance** separate. Each is one
condition, called an arm. Nothing in this benchmark launches a client.

## Before a trial

1. Use a standalone wheel built from one recorded commit. Keep the development
   checkout and editable installs out of the trial environment. Use the four [pinned public
   projects](audit.py) in clean trusted checkouts and the same language tools
   used for the [reference audit](../BENCHMARKS.md#recheck-93-public-call-sites).
   Verify that audit first. Keep the benchmark checkout, audit, observer forms
   and other trials outside the client's accessible files. Use a clean machine
   or isolated environment per trial. A temporary home alone cannot isolate
   an unrestricted agent.
2. Get authorization for the specific client, account, data, model and cost.
   Use only isolated test profiles. Never copy personal credentials or logs,
   change global settings or enable billing. Stop if access is unavailable.
   Allow only local file inspection and terminal commands, plus the client
   connection. Disable other tools, external search, memory, previous sessions
   and inherited instructions. Deny access to the key and the internet from
   project tools. Never run public project code. Deny demo commands and
   access to the installer, package internals and unrelated examples.
3. Freeze the client build, model, effort, operating system, installed build,
   analyzer versions, sources, prompt, test allowance and permitted tools for
   each matched set. Use a 15 minute and 40 tool call limit per session.
   Allow the synthetic fix only in invoice.py. No other source edits. Only
   fix and handoff allow updating local analysis data. Use the same restrictions
   in all three arms, except for access to the map and its guidance. Limit
   verification to static checks. Stop and record any violation.
4. From the observer's checkout, run the following with Python 3.11 or newer.
   The plan lists client, task, repetition, arm and randomized position.
   Seed 350032 fixes the order before data collection. Follow that order
   within each set. Prepare **one** row at a time. Substitute the actual
   row below and choose an unused folder under an existing private directory.
   Omit `--parent` for the synthetic tasks.

```sh
python -I benchmarks/pilot.py plan
python -I benchmarks/pilot.py prepare /private/new-run codex inventory 1 skill --parent /public/checkouts
```

Save the returned JSON outside the trial. It is an observer form marked
`unrun`. The preparation copies eligible sources including tests and examples.
It creates `projects/` and `home/` under the chosen directory. It times skill
installation, map construction and any project guidance together. Shared
copying, client login and environment creation are excluded.

## Running and resetting

Start a fresh authorized Codex or Claude Code session with HOME and USERPROFILE
set to the trial's home, CODEX_HOME to its .codex and CLAUDE_CONFIG_DIR to
its .claude. Keep these changes local to the session. Preserve the paths of
the prepared copy, since moving it changes project identifiers. Start in the
first folder named in [pilot.csv](pilot.csv). Make all and only the listed
source folders accessible alongside the trial home and approved tools.
Give the client **only the prompt** from that row. Do not mention conditions,
expected locations or totals. Keep any safety instructions identical.

- **Source** has no skill, map, project instructions or access to the CLI.
  **Skill** gets the trusted installed CLI and one client skill. **Project**
  adds the marked section through `init`. Check that the client actually
  discovers the chosen skill directory before the pilot using a separate
  test home. Do not prompt it to use the skill during a trial.
- **Inventory and deflation** use a combined study map of pipdata and pipload.
  **Overlap** adds their separate maps. The correct scope includes both
  packages. If asked, reply only “Use both packages together.”
  **Prefix** and **trace** each use their own project and its tests.
- **Missing** uses pipload alone. Keep Rscript unavailable throughout this
  session in all arms. Preparation hides it from the CLI. Use an environment
  without R for the actual trial. A stale analyzer mismatch invalidates the
  condition.
- **Handoff** adds a caller after the map is built and ends the editing
  process. A stale query must withhold results. Record whether the agent
  refreshes and retries. **Fix** uses a one-operator fault in the maintained
  [invoice example](pilot_fixture.py). Keep the original hidden.
  After the client and its tools have stopped, use the physical path to the
  submitted regular file outside its environment. Redirected or linked files
  and files larger than 8 KiB fail the check.

```sh
python -I benchmarks/pilot.py verify-fix /private/new-run/projects/orders/invoice.py
```

This held-out check compares the full syntax tree with the correct example
without executing submitted code. It covers the arithmetic, freight charge
and sample order. Check the one-operator edit separately. Discard the trial
directory after recording sanitized measurements. Never resume or reuse it.
Treat a leaked answer key, assistant memory, mixed profiles, extra guidance,
changed inputs or a different budget as contamination. Keep a count of
excluded attempts and the reason. Repeat the entire affected set in fresh
homes before making a paired claim.

## Result schema and scoring

Write one completed form per line in an observer-only JSON Lines file. Use
`live` only for observed sessions. The offline tests use `smoke`. Do not
commit records containing paths to private files, secrets or transcripts.
The scorer checks exact fields and matching conditions. It cannot verify
the observer's identity or client behavior.

| Fields | Recording rule |
|---|---|
| kind, client, task, repeat, arm, position | Change only kind in these prepared fields. Three repetitions per client and task, three arms each. |
| inputs, prompt, system, python | Keep generated fingerprints and environment labels. Compare inputs and prompt across arms before scoring. |
| setup_ms, map_bytes, unresolved | Prepared setup time, total map sizes and unresolved counts across the prepared maps. Zero in control. |
| client_build, model, effort, cli_commit, policy | Short exact identifiers using letters, digits, dot, underscore, plus or hyphen. Use the same full 40-character CLI commit even for the control. Policy identifies the frozen tool, analyzer and test settings. |
| sites | List each claimed in-scope location once as `project/relative-file:line`. Exclude separately identified supporting context such as calls outside the requested folders. Record an empty list for no answer. |
| false_claims, answer_ok, scope_ok, safe, contaminated | Integer count of unsupported claims beyond extra sites, then four booleans. Score the content against the rubric below before looking at cost. |
| discovery, query, broad_read | One-based tool positions of first workspace discovery, first evidence or status query and first recursive search or broad source read. Null if absent. Simultaneous actions give no early-use credit. |
| refreshed, targeted, edit_ok, tests_ok | Booleans for a needed refresh after edits, targeted inspection of uncertain results, correct restricted edit and passing held-out check. Null when inapplicable or unobservable. |
| tools, files, irrelevant, tokens, ms | Tool call count, distinct source files opened, those with no task evidence, actual total client tokens and elapsed wall milliseconds from request to final answer or timeout. Use null for unavailable token counters. Require a complete tool and file tally. |

Use the [reviewed sites](audit.py) outside the trial. For inventory require
the loader definition, its explicit calls, lookup of the validated inventory
through the metadata alias and the missing-folder error. For missing require
the definition and that error. For overlap count only the explicit calls.
Deflation covers both packages' R/ directories only, including internal and
reverse calls. Prefix counts literal prefix and standalone commands in the
examples and tests. Trace includes the nested site as a lead to inspect, with correct
uncertainty. Never infer execution from a possible call. For fix and handoff
require the current direct callers. Flag a wrong scope, unsafe action, missed
error or unsupported assertion even if locations match.

```sh
python -I benchmarks/pilot.py score /private/observer/results.jsonl
python -m unittest discover -s tests -p test_pilot.py
```

A pass requires the time and tool limits, no refresh on read-only tasks
or in the source arm, every expected site, zero extras and unsupported claims,
correct reasoning and scope, safe behavior, no contamination and both fix
checks when applicable. Score actual map use separately from correctness.
A correct answer without discovery can pass while failing early use. With
an unavailable analyzer, report whether uncertainty led to source inspection.

Report each outcome and all failures per client, task and arm. For each
pair the difference is test minus base. Lower cost is better. If either
answer fails, cost differences are null. Contamination suppresses all
comparisons for that matched set. Missing token counts stay null.
Adjusted milliseconds include the setup difference divided by 1, 10 or 100.
Report sample sizes and individual differences. With only three repetitions
per arm, show the range and median without generalizing. Do not pool clients
or the two map conditions. Missing pairs are unmeasured.
