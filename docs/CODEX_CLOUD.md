# Development in Codex Cloud

Use Python 3.11 or newer with SQLite. From the trusted checkout follow [the development checks](../README.md#start-development). For offline work with local build tools already present, install with `python -m pip install --no-index --no-build-isolation -e .`. Review skipped tests. See [contributing](../CONTRIBUTING.md) for wheel lifecycle and language checks.

A cloud environment is separate from the user's computer. Use temporary homes and test projects. Do not install a skill into a real client or share local maps. Keep optional dependencies pinned and never run indexed code.
