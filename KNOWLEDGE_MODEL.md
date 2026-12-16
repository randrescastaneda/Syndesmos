# Knowledge model

Every claim answers four questions. What relates to what? Where was it found? What kind of evidence supports it? Which version does it describe?

## Identity and storage

These are logical concepts. See [storage](src/syndesmos/store.py) for the implemented fields and [coverage limits](docs/DEVELOPMENT.md) for supported relationships.

| Record | Minimum fields | Meaning |
|---|---|---|
| Workspace | ID, allowed projects, policy digest | Scope of permitted lookups |
| Project | ID, workspace ID, checkout identity, package name if known | A particular working copy, including a plain folder |
| Snapshot | ID, project ID, source digest, analyzer versions, status, optional Git revision | A consistent set of facts |
| Source | Snapshot ID, relative path, content hash, language, parse status | Provenance for locations |
| Symbol | ID, snapshot ID, type, qualified name, scope, file and span | Function, program, package, test, dataset or variable version |
| Relationship | ID, source ID, target ID or unresolved spelling, kind, evidence ID, occurrence | One site or event. Retain duplicates at different sites. |
| Evidence | ID, origin, extractor, location, resolution, condition, snapshot | Justification and boundaries |
| Run and event | Run ID, scenario, snapshot, sequence, parent event, symbol | Observed order for a specific execution |
| Note | ID, subject, claim, author type, review state, supporting references and hashes | Intent, assumptions and change rationale |
| Diagnostic | Scope, category, reason and affected locations | Missing or conflicting coverage |

Use one-based inclusive source lines and slash-separated relative paths. Scope symbol IDs to project, language, lexical owner, definition and snapshot. Do not join on bare names. Track continuity across snapshots separately. An ambiguous rename is a candidate for review. For cross-project queries record the selected snapshot of each participant.

## What the CLI returns

A definition ID is specific to one workspace snapshot. The project ID, qualified
name, kind and inclusive range support inspection. A line-only declaration
uses the start line as its end. Python method names include their class.
A nested Python function includes its enclosing name and `.<locals>.`.
Its calls are named leads when the source provides a name. They do not
establish that the enclosing function called the target. Imported calls
keep their spelling at the call site and link to the final definition
when each import step is unambiguous.
Use `@ID` for a precise selection within a snapshot. Stata variable IDs
distinguish versions even when the same statement appears twice in the
declared order. A changed snapshot always rebuilds these versions from
the current script order and file links, including repeated visits to a file.
A script keeps its relative path as its qualified name. Search ranks evidence
for navigation. It never creates a relationship.

An [attached description](docs/DEVELOPMENT.md#search-attached-descriptions)
can supply a short summary from a Python docstring, adjacent R roxygen2
comments or a Stata program header. The index records the location and word hashes. Missing,
filtered, disabled and attached documentation are distinct. Parameters omit
defaults and values. Nested R functions keep their own parameters.
The summary filter skips likely credentials, including authorization lines.
Word hashes can still reveal a match to someone who guesses a term. Words in documentation and names remain untrusted.
Test candidates in context are static callers selected by filename.
Verify assertions before claiming coverage. Subject matches for notes can span duplicate names.

## Relationship vocabulary

| Kind | Direction | Interpretation |
|---|---|---|
| `DEFINES` | file → symbol | Declaration in source |
| `IMPORTS` | module → package or symbol | Dependency, possibly unused |
| `CALLS` | caller → callable | Possible invocation at a source site |
| `DEPENDS_ON` | R target → upstream target | A target name used in a command, shown in impact and diagrams |
| `EXECUTES_FILE` | program or file → file | Include or other source driver, with occurrence and driver type |
| `DERIVES_FROM` | output version → input version | Formula, condition or group dependency |
| `OBSERVED_CALL` | caller event → callee event | Recorded during a named run |
| `TESTS` | test → subject | Explicit assertion or other stated test evidence |
| `EXPLAINS` | note → subject | Purpose, assumption or decision with support |

Reverse `CALLS` for caller impact. Between R targets, impact also follows `DEPENDS_ON` in reverse. These steps do not count as function calls. Follow `DERIVES_FROM` forward to explain an output and backward to find affected outputs. Keep calls, lineage and test coverage separate unless a query explicitly requests a mixed path. Track visited IDs and cap depth, results and response size.

## Evidence rules

- **Static** includes direct syntax and possible resolutions. Store resolution as `exact`, `candidate`, `ambiguous` or `unresolved`. Exact identifies a target under the resolver's rules. A conditional call may never run.
- **Declared order** belongs to a driver, file list or manifest. Source order is useful for navigation. Neither establishes observed execution.
- **Observed** requires a run ID and scenario. Missing events can reflect partial instrumentation. Never generalize one run to all inputs.
- **Interpretation** cites documentation, tests, commits or a human decision. Preserve reviewed notes separately from generated drafts. Changed evidence sets a stale flag.
- **Unknown** preserves the original safe spelling or a redacted placeholder plus a reason. Never substitute a guessed target. Missing evidence is different from a verified empty result.

## Example of a static site

```json
{
  "kind": "CALLS",
  "caller": "surveyfixture::report",
  "target": "prices::deflate",
  "origin": "static",
  "resolution": "exact",
  "file": "survey/R/report.R",
  "line": 4,
  "condition": "Reached only when cpi is not NULL",
  "run_id": null
}
```

This human-readable projection uses [the paired R fixture](examples/r/survey/R/report.R) with the root at `examples/r`. The condition is a source-reviewed annotation. The production response also carries snapshot IDs and analyzer provenance.

## Variable identity matters

In the [Stata fixture](examples/stata/manifest.json), real_welfare derives from welfare and CPI. Welfare derives from labor and transfers. A later replacement of welfare creates a new version. The earlier output continues to refer to the earlier input version. Repeated includes have separate occurrence IDs. Loading a new dataset starts a new scope unless supported evidence links it to the previous one.
