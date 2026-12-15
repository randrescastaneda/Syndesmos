# SYN-011 · GitNexus comparison

Keep GitNexus optional and outside the application. In this synthetic check its cross-file Python candidate was useful. The CLI reported all five references as unverified and supplied no checked sites. A candidate still needs source review. The comparison never promotes a pair to a verified site or writes it to a workspace.

## Result

At Syndesmos base `1b65afd` on Linux, Python 3.12, R 4.5.0, registry 0.6.0, Node 24.22.3 and GitNexus 1.6.13-rc.260, a single cold trial produced the following matches. Each key includes both relative file paths and both symbol names. The six expected pairs are explicit in the [comparison](../scripts/compare_gitnexus.py).

| Static pairs | Native | GitNexus | Union |
|---|---:|---:|---:|
| B01 · Same-file Python | 3/3 | 3/3 | 3/3 |
| Python · A second file imports total | 0/1 | 1/1 | 1/1 |
| B02 · R report to prices::deflate | 1/1 | 1/1 | 1/1 |
| B03 · Stata price_report to price_check | 1/1 | 0/1 | 1/1 |
| Extra pairs | 0 | 0 | 0 |

Native indexing and lookup took 0.863 s. Provider startup, version check, indexing and query added 5.095 s. The isolated npm dependency tree occupied about 602 MiB on this host. These single observations cover different work and a tiny input. They establish neither general performance nor agent savings. File execution, variable lineage, site multiplicity and runtime order are outside this comparison. See the [original pilot](PILOT.md) for separate results on public R packages.

## Reproduce the optional trial

Use the [workspace dependencies](DEVELOPMENT.md) and a compatible Node installation. Check [upstream terms](https://github.com/abhigyanpatwari/GitNexus/blob/main/LICENSE) first. The npm release declares PolyForm Noncommercial 1.0.0. Only run this comparison where those terms permit. The native application and its tests require no GitNexus installation.

From a trusted checkout in a POSIX shell, use a disposable directory for the separate installation.

```sh
tools=$(mktemp -d)
npm install --prefix "$tools" --no-audit --no-fund --save-exact gitnexus@1.6.13-rc.260
python scripts/compare_gitnexus.py "$tools/node_modules/.bin/gitnexus"
```

The script stages fixed synthetic files in a temporary directory, gives the provider a temporary home, disables Git discovery, full-text indexing and instruction injection, and uses the published analyze and cypher commands. It checks the CLI version, table structure and row count. A format change requires revalidation. No internal provider database is read. Remove the separate tools directory when done.
