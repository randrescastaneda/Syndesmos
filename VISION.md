# Vision

A researcher should be able to open a project they have not touched for six months and ask an agent, “If I change this variable, what else changes?” Within the first response the agent should be able to identify a concrete chain of evidence, the most relevant files and the limits of its answer.

## The people we serve

- **Economists and researchers** need to reconstruct calculations across scripts and explain how inputs become published indicators.
- **Package maintainers** need to see callers beyond the package they happen to be editing.
- **Developers with multiple agents** need consistent answers across tools, branches and sessions without maintaining duplicate summaries.

## Three questions guide every feature

1. **What depends on this?** Keep distinct maps for possible calls, source-file inclusion, package use and variable derivation. Present a short path with inspectable source locations.
2. **What happened in a particular run?** Preserve the input scenario, order and observed events separately from static possibilities. Show any gaps in instrumentation.
3. **Why is it done this way?** Connect a decision, workflow note or test to the code it describes. Mark agent interpretations as proposals until reviewed.

## Product principles

**One setup per environment.** Discover projects under user-selected directories. Opening a new project should not require editing its files. Existing project instructions retain their authority.

**A small answer first.** Start with the few definitions, relationships and uncertainties relevant to the task. Retrieve source or a larger graph only when necessary. The map reduces repeated reading while keeping evidence accessible.

**Freshness is visible.** An outdated or incomplete index can be more misleading than an empty one. Include the revision or content snapshot, missing coverage and any unresolved targets.

**Local by default.** Core analysis runs on a laptop without an AI service or a Git host. Users choose what reaches a coding agent. Personal and institutional workspaces stay separate.

## Boundaries

Syndesmos will not execute unknown projects to discover dependencies, infer statistical validity from call structure or silently invent missing relationships. A public release must be useful with the native analyzers alone. Hosted collaboration, a graph editor and generalized data governance are outside the first release.

Success means better answers to realistic maintenance questions with fewer unnecessary file reads. [The evaluation plan](BENCHMARKS.md) measures both.
