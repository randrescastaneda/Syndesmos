# Syndesmos documentation site

The public site is generated in `dist/site`. The private repository is the only source of truth. GitHub Actions validates pull requests and publishes every successful push to main. For a manual rebuild, run **Syndesmos website** on main under Actions. GitHub Pages must use **GitHub Actions** as its source.

From the checkout in a trusted Python 3.11+ environment, run

```sh
python -m pip install -e .
python scripts/check_foundation.py
python website/build.py
python website/check.py
node --check website/app.js
node --check website/knot.js
python -m http.server 8000 --directory dist/site
```

Open http://localhost:8000/ and test search, the language tabs, source highlighting, and deep links. Deploy only `dist/site`. The build replaces this directory. Relative URLs work under the repository path.

## What changes automatically

- The version comes from pyproject.toml and must match the installed CLI.
- Each build discovers commands and options from CLI help and runs the demo and Python callers query. The generated search index includes each guide section and command.
- The map uses excerpts of the synthetic Python survey, R report and two Stata do-files. The Stata walkthrough includes their manifest. The foundation check pins the relationships and line numbers that the illustrations explain. When changing these fixtures, update the check, illustrated relationships, and corresponding prose together.
- The first Get Started section contains the installation prompt. Keep it identical to the marked block in README.md and docs/AGENT_SETUP.md. The website check verifies that the complete text fits in one copyable snippet. A blank line ends a snippet.
- Editorial guides live in docs.txt, examples.txt and use-cases.txt. Update them with behavior changes. Start a section with two hashes, a stable slug and a title. Separate paragraphs with blank lines. Use a line starting with three colons for a code block label and a single newline before its code. Backticks mark inline code. Treat the guides as trusted HTML.

## Public content boundary

Only add public material to the website, synthetic examples and CLI help. Never include survey records, logs, private notes, repository-wide documentation, credentials, or SQLite files. The builder reads a fixed set of inputs and the checker verifies output filenames, internal links, anchors and example results. Keep the source repository private unless a separate release decision is made.

The deploy job alone gets Pages and OIDC permissions. It runs without a source checkout. A failing build leaves the last deployment in place. To roll back, revert the offending change on main and let the same workflow run again.
