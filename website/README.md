# Syndesmos documentation site

The public site is generated in `dist/site`. The repository is the source of truth. GitHub Actions validates pull requests and publishes every successful push to main. For a manual rebuild, run **Syndesmos website** on main under Actions. GitHub Pages must use **GitHub Actions** as its source.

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
- Each build reads CLI and installer help, runs the demo, and registers, refreshes and queries the survey workspace in a temporary home. The generated search index includes each guide section and command.
- The map uses excerpts of the synthetic Python survey, R report and two Stata do-files. The Stata walkthrough includes their manifest. The foundation check pins the relationships and line numbers that the illustrations explain. When changing these fixtures, update the check, illustrated relationships, and corresponding prose together.
- The homepage and installation guide use the marked request in README.md. The reference reads the same command list as the parser, which interprets user input. A new command automatically gets help, a search entry and an example request. Add a tailored request in `PROMPTS` when useful. The checker compares every section to installed help and checks command and installer examples for valid syntax. Keep the skill and matching first-use tests aligned. Check keyboard selection, copying, reloads and navigation in both modes. With storage disabled the selector still works on the current page.
- Editorial guides live in docs.txt, examples.txt and use-cases.txt. Update them with behavior changes. Start a section with two hashes, a stable slug and a title. Separate paragraphs with blank lines. Use a line starting with three colons for a code block label and a single newline before its code. Use Agent for prompts, Terminal or Setup for commands, and Output for shared results. Backticks mark inline code. Treat the guides as trusted HTML.

## Public content boundary

Only add public material to the website, synthetic examples and CLI help. Never include survey records, logs, private notes, repository-wide documentation, credentials, or SQLite files. The builder reads a fixed set of inputs and the checker verifies output filenames, internal links, anchors and example results.

Only pushes or manual runs on main can upload the site. Restrict the github-pages environment to the main branch. The deploy job alone gets Pages and OIDC permissions. It runs without a source checkout. A failing build leaves the last deployment in place. To roll back, revert the offending change on main and let the same workflow run again.
