# Workflow decisions and run evidence

The evidence commands use the same local SQLite workspace as the graph. Only the CLI writes evidence. MCP provides the matching read-only queries. Create notes with non-sensitive summaries, never raw prompts or survey data. All clients granted access to the database can read these summaries.

## SYN-009 · Explain a decision

After the [workspace setup](DEVELOPMENT.md), start with a single project. For a multi-project database add `--project-id` from status when creating a note. Subjects can name workflows as well as symbols.

```sh
db="$(mktemp -d)/map.sqlite"
syndesmos index examples/python --db "$db" --json
syndesmos note cpi --author assistant --kind assumption --claim "CPI may be absent." --evidence survey.py --db "$db" --json
syndesmos explain cpi --db "$db" --json
```

In a new database the first draft has ID 1. Inspect the claim and its evidence before approving. The reviewer name records local attribution and provides no identity verification. The following commands illustrate deliberate review and a dependent proposal.

```sh
syndesmos review 1 --reviewer Analyst --db "$db" --json
syndesmos note report --kind decision --author Analyst --author-type human --claim "Keep the unadjusted total when CPI is absent." --depends-on 1 --evidence survey.py --db "$db" --json
syndesmos explain report --db "$db" --json
```

- Every submission starts as a draft, including human submissions. The default author type is agent. Cite at least one eligible relative file, a reviewed note ID, or both. Repeat `--evidence` and `--depends-on` as needed. File evidence records SHA-256 digests without storing file bodies.
- To revise a decision, submit a new note for the same subject with `--replaces ID` and fresh evidence. The old claim remains reviewed until deliberate approval of the replacement. History retains both authors, timestamps and original snapshot IDs.
- Changing or removing cited evidence, or superseding a supporting assumption, marks reviewed dependents `needs_review`, including indirect dependents. Stale evidence cannot be approved. Refresh stale source snapshots first. Propose a new revision citing the updated evidence. The graph refresh never rewrites decisions.
