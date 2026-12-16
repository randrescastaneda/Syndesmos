# Historical pilot on four pinned projects

These v0.1 results concern selected callers. They do not establish general accuracy or agent behavior.

## Selected caller checks

| Project | Selected target | Expected source evidence | Result |
|---|---|---|---|
| do2screen-py | `build_result` | `trace` in src/do2screen/trace.py at line 142 | 1/1 |
| pipdata and pipload | `load_gmd_valid_inv` | `pd_change_report` at 20, `pd_process_data` at 110 and `pd_run_pipeline` at 474 | 3/3 |
| cacheit | `cacheit_hash` | Three calls in cacheit.ado at 198, 252 and 257 | 3/3 |

The R workspace rejected stale results after a temporary caller was added and again after removal. Rebuilding changed the site count from three to four and back to three, restoring the original snapshot. The separate [pinned comparison](../scripts/check_r_sites.py) matched 53 of 53 explicit qualified sites across 45 pairs and 13 targets. The macro-expanded Stata command at line 591 remained unresolved.

## Repeat privately

1. Follow the [workspace setup](DEVELOPMENT.md) with base R and the Stata extra installed. Run `syndesmos doctor`. Ensure the selected Python can run `python -I -m syndesmos demo`.
2. Use a trusted parent directory containing Git repositories named `do2screen-py`, `pipdata`, `pipload` and `cacheit` with the [pinned commits](PILOT.md#pinned-inputs) available. The script reads committed blobs for the Python package, R package sources and metadata, and top-level Stata ado files. It ignores local Git replacements and stages only those files in temporary directories. The separate R comparison needs clean checkouts at the two pinned revisions.
3. Run the following from the trusted Syndesmos checkout, replacing PARENT with the directory from step 2.

```sh
python scripts/check_private_pilot.py PARENT
python scripts/check_r_sites.py PARENT
```

The [current script](../scripts/check_private_pilot.py) checks seven CLI locations, snapshot identity and R refresh. It times repeated caller queries and removes temporary maps.
