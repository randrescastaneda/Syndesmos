# Install and test Syndesmos

**Your first test** finds the two functions that call `total` in a small Python example. You need Python 3.11 or newer and internet access for installation. You can skip Git, R, Stata, Codex and Claude Code for this test. Nothing here changes your agent settings.

**Using a local coding agent?** Skip the manual steps below. [Copy the installation prompt](AGENT_SETUP.md#copy-this-prompt) and let the agent handle the download, setup and sample test.

## 1. Download the project

Public source downloads work without a GitHub account. Open the [latest release](https://github.com/randrescastaneda/Syndesmos/releases/latest) and select **Source code (zip)** under Assets. Extract it to a folder you plan to keep. The v0.1.0 ZIP still contains the original preview instructions. Follow this guide or the [live installer guide](https://randrescastaneda.github.io/Syndesmos/docs.html#agent-install) for current steps.

Open the extracted folder that contains **pyproject.toml** and **examples**. On Windows, right-click inside the folder and choose **Open in Terminal** using PowerShell. On macOS or Linux, open Terminal, type `cd` followed by a space, drag the folder into the window and press Enter.

## 2. Check Python

Run `python --version` on Windows or `python3 --version` on macOS or Linux. If the command is missing or the version is older than 3.11, [install Python](https://www.python.org/downloads/) and reopen the terminal. On Windows, if `py -3 --version` works instead, use `py -3` for the first line of the Windows block below.

## 3. Install and run the demo

Use only the block for your system. The final dot in `pip install .` tells Python to install the copy you downloaded. Keep this terminal open for the remaining steps.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
$syn = (Resolve-Path .\.venv\Scripts\syndesmos.exe).Path
& $syn demo
& $syn doctor
```

**macOS or Linux**

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
syndesmos demo
syndesmos doctor
```

**Success** means the demo prints `report -> total` and `baseline -> total` on lines 5 and 8. The demo cleans up its temporary files. A message from `doctor` saying **No index here** is expected. Optional R or Stata installation hints are fine.

## 4. Test the included survey example

Run these commands from the same folder. They create a local map of the example and look up callers without running the survey code.

**Windows PowerShell**

```powershell
& $syn index examples/python --db .venv/sample.sqlite
& $syn callers total --db .venv/sample.sqlite
```

**macOS or Linux**

```sh
syndesmos index examples/python --db .venv/sample.sqlite
syndesmos callers total --db .venv/sample.sqlite
```

You should see four definitions, three possible calls and these two results. This example has more lines than the demo.

```text
survey.py:13  report -> total
survey.py:20  baseline -> total
```

**You can stop here.** To check that the map notices edits, add a blank line to the end of [survey.py](../examples/python/survey.py) and save it. Repeat the callers command. Expect `stale`. Repeat both commands to refresh the map and see the callers again.

## 5. Try your own project

In the same terminal, change into a small, trusted folder of Python scripts. Replace the example path and `my_function` with your folder and a top-level function defined in one of its files. Start with a function called in that same file.

**Windows PowerShell**

```powershell
Set-Location "C:\path\to\my project"
& $syn index .
& $syn callers my_function
```

**macOS or Linux**

```sh
cd "/path/to/my project"
syndesmos index .
syndesmos callers my_function
```

Without `--db`, the map lives under `.syndesmos` in your home directory. Run queries from the same project folder. Repeat `index .` after edits. Keep sensitive files out of the selected folder and keep the map private.

## Optional tests for R and Stata

Return to the extracted Syndesmos folder first. On Windows replace each `syndesmos` below with `& $syn`.

**R** · Install [base R](https://cran.r-project.org/) and check that `Rscript --version` works in the terminal.

```sh
syndesmos index examples/r/survey --project examples/r/prices --db .venv/r.sqlite
syndesmos callers deflate --language r --db .venv/r.sqlite
```

Look for `report -> deflate` at line 4. Diagnostics for external calls on line 3 are expected.

**Stata** · Install [Git](https://git-scm.com/downloads) first. In PowerShell run `.\.venv\Scripts\python.exe -m pip install ".[stata]"`. On macOS or Linux run `python -m pip install ".[stata]"` with the environment active. This downloads the two analysis packages. You do not need a licensed Stata installation.

```sh
syndesmos index examples/stata --db .venv/stata.sqlite
syndesmos trace real_welfare --db .venv/stata.sqlite
```

Look for `cpi`, `labor` and `transfers` in the external inputs.

## When you come back

Open a terminal in the extracted folder. On Windows rerun the `$syn = ...` line from step 3. On macOS or Linux run `. .venv/bin/activate`. You can now use the installed command without reinstalling. See [troubleshooting, upgrades and removal](DEVELOPMENT.md#diagnose-upgrade-or-remove) or [optional client setup](DEVELOPMENT.md#codex-and-claude-code).
