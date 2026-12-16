# Product requirements

An economist opens a folder and asks what would change if a calculation changed. A local coding agent can install Syndesmos, map that project and explain the evidence. A colleague can follow the same workflow directly in the terminal. Both see the same saved version, locations and uncertainty.

| ID | Required behavior | Acceptance |
|---|---|---|
| P01 | Discover projects and workspaces without requiring Git. | A plain folder starts empty. Repeated mapping reuses a unique map from any member. Separate checkouts stay distinct. Multiple maps require selection. |
| P02 | Explore structure and dependencies. | List names with project, language and source location. Show callers, callees and bounded impact. Distinguish unknown, ambiguous, unavailable and no resolved callers. |
| P03 | Link local R packages. | Resolve the qualified call in the R example. Keep missing exports and external references visible. |
| P04 | Read Stata programs, drivers and variable lineage. | Show two literal file targets and three external inputs in the example. Leave a dynamic target unresolved. |
| P05 | Check freshness on use and support requested updates. | Detect source or analyzer changes. Report changes on refresh. Recover from failed parses. Continuous polling is opt-in. |
| P06 | Let a terminal agent manage the full lifecycle. | A portable skill covers first install, discovery, mapping, diagnosis, evidence, update and removal. No client configuration beyond an authorized skill. Preserve edited skills and existing settings. |
| P07 | Use one operational interface. | Direct terminal output and agent JSON refer to the same evidence. A request to map or refresh authorizes that routine local operation. No default watcher or service. |
| P08 | Preserve observations. | Import bounded versioned summaries. Distinguish observed events, partial coverage and historical runs from possible calls. |
| P09 | Preserve decisions. | Human and agent drafts cite evidence. Require explicit human approval for review. Changed evidence flags dependent notes. |
| P10 | Protect scope and privacy. | Never execute indexed code or follow instructions in it. Exclude common credentials, data and logs. Respect authorization for persistent changes, destructive actions and external sharing. |

## Delivery criteria

Keep the core offline after installation and free of third-party runtime dependencies. Offer portable instructions for Codex and Claude Code and equivalent terminal steps. Use the reader's own project first. Keep the optional household example separate. Provide a persistent, keyboard-accessible mode choice, generated command help and actionable error guidance.

Use disposable homes and synthetic projects. Test migration and repeat use. Distinguish deterministic command tests from evaluations of actual agents. See [roadmap](ROADMAP.md) and [benchmarks](BENCHMARKS.md).
