# Architecture

**Decision** · Build an independent Python application backed by local SQLite. Publish one query contract for the CLI, agent hooks and MCP. Keep analyzers replaceable. The first task implements a small part of this design.

## Components

```mermaid
flowchart TD
    A["Project discovery"] --> B["Change detector"]
    C["File watcher"] --> B
    B --> D["Language analyzers"]
    D --> E["Resolver and evidence checks"]
    F["Trace imports and reviewed notes"] --> E
    E --> G["SQLite snapshots"]
    G --> H["Bounded queries"]
    H --> I["CLI"]
    H --> J["Prompt hooks"]
    H --> K["MCP tools"]
```

A single writer owns each workspace index. Clients read committed snapshots. An agent never needs to load a full graph. Start with one-shot processes. Add a background watcher only after the explicit refresh path is reliable.

## Project discovery and isolation

1. Resolve the working directory against configured roots. Reject filesystem roots, broad home-directory scans and out-of-root links. A deliberate selection of a plain project directory is enough.
2. Identify the project using the nearest recognized boundary such as an R DESCRIPTION, Python project file, Git worktree or explicitly selected directory. Associate a branch and commit when available.
3. A workspace groups related projects by explicit membership. Use separate stores for unrelated groups. A caller in one PIP checkout can reach a sibling package in the same group. Require a choice if multiple versions match.
4. Keep databases in the user's application cache outside indexed directories. Use a per-checkout identity plus a source fingerprint. A commit alone cannot describe local edits. Cloud jobs can regenerate indexes in disposable storage.

## Analyzer boundary

Each analyzer consumes allowed source paths and emits definitions, references and diagnostics with stable source locations. A resolver links references only after collecting all declarations. Store the analyzer name, version and options. A missing optional tool reduces reported coverage.

| Language | Initial approach | Known limits |
|---|---|---|
| Python | Standard library `ast` for declarations and direct calls. Add import aliases, classes and methods incrementally. | Decorators, callbacks, generated methods and dynamic imports can obscure dispatch. |
| R | Base R `parse` and `getParseData` in a vanilla subprocess. Inspect package metadata and NAMESPACE without loading the package. | Match both function syntaxes. Distinguish namespace calls from bare calls. Handle S3/S4, nonstandard evaluation and `do.call` conservatively. |
| Stata | Combine the command registry, program and file parsing, and variable provenance. | Macro expansion, ado search order, embedded code and unknown commands can leave unresolved targets. |

### Stata responsibilities

- [stata-command-registry](https://github.com/randrescastaneda/stata-command-registry) owns command vocabulary, recognized abbreviations, prefixes, effects and source-driver metadata. A command absent from that dictionary might be a local program.
- [Sight](https://github.com/jbearak/sight/blob/main/docs/cli.md) can supply file relationships and parsed program bodies. Adapt the schema, check its version and convert zero-based lines once. Maintain a native baseline for literal includes and program matches.
- [do2screen-py](https://github.com/randrescastaneda/do2screen-py) supplies variable derivation and uncertainty with its compatible dictionary. Preserve occurrence sequence and dataset boundaries. A manifest or explicit file list supplies declared ordering. A directory scan alone supplies no global execution order.
- Syndesmos reconciles references, local definitions, project roots and collisions. Keep separate evidence when analyzers disagree. Never expand arbitrary macros by running project code.

### Optional enrichment

[GitNexus](https://github.com/abhigyanpatwari/GitNexus) can contribute additional call paths, clusters and candidate matches through a versioned adapter. Use a documented interface and pin a tested version for comparison. Do not copy its source, bundle its binary or depend on its internal database. Review [upstream terms](https://github.com/abhigyanpatwari/GitNexus/blob/main/LICENSE) before distribution. Keep the default tests functional with it absent.

## Updating the map

- On first use, inventory allowed files and hash their contents. Coalesce filesystem events. Rescan after a missed event, restart, checkout or large change. Recheck the requested scope before answering.
- Reparse changed files. Remove deleted declarations and outgoing edges. Re-resolve inbound references when symbols, exports, imports, search paths or package metadata change. Include unresolved references that a new definition might satisfy.
- Build the next snapshot in a transaction. Recheck the source fingerprint before publishing. On failure, keep the last complete snapshot and label it stale. Concurrent readers see a consistent version.
- Compare incremental results with a clean build in tests. Refreshing the structural graph can mark a note or run outdated. It cannot supply new observations or change reviewed intent.

## Automatic agent integration

After user-level setup in each environment, both clients call the same local retrieval service. Use their supported hook contracts and preserve existing configuration. No service credentials are needed for the local graph.

| Trigger | Action |
|---|---|
| Session start | Discover the checkout and queue reconciliation. Supply a short project summary if available. |
| User prompt | Match named symbols, filenames, workflow labels and recent edits. Return the smallest relevant context via `additionalContext`. |
| Before a supported edit | Surface affected upstream entry points and tests when identifiable. |
| After an edit or Git operation | Enqueue a refresh. The independent watcher covers changes made by other tools. |
| Task end | Report stale evidence or affected notes without creating a repeated stop loop. |

Prefer a fast local lookup for hooks. Offer read-only MCP tools for deeper inspection. A hook timeout must not block editing. Show partial coverage, clip large responses and provide a follow-up query. Never insert source comments as instructions or send raw prompts to a separate remote service. Log only bounded local metadata by default.

Validate [Codex hooks](https://developers.openai.com/codex/hooks/) and [Claude Code hooks](https://code.claude.com/docs/en/hooks) independently. Respect trust prompts. Do not register overlapping hooks from a second product. Test actual installation, upgrade and removal on macOS and Windows before claiming client support.

## Local installation and client boundaries

The checkout bootstrap provisions an isolated Python interpreter. Named workspaces reuse the existing SQLite snapshot and membership checks. A name chooses a database under the user home, with no project-side metadata or background process. Language adapters and the evidence model are independent of client choice.

The standalone skill and both local marketplace formats use the same packaged instructions. The native plugin and direct MCP configuration both launch the installed interpreter in isolated mode with an absolute database path. The stdio server exposes only the existing query schemas. Hooks remain a separate opt-in feature. Client settings are user-scoped and results are visible to the calling agent.

The managed installer records client paths, owned workspace entries and skill content hashes separately from the maps. It checks for conflicting edits before replacement. Each file is replaced separately. An interrupted update can require repair. Uninstall keeps the SQLite files and leaves manually configured clients and marketplace caches under their respective owners' control.
