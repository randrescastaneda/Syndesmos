"""Release checks in disposable homes. Run from a clean, trusted Git checkout."""

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from unittest.mock import patch

from scripts import setup_agent as setup


def archive(revision):
    sha = subprocess.check_output(
        ["git", "rev-parse", revision + "^{commit}"], text=True, cwd=setup.ROOT
    ).strip()
    data = subprocess.check_output(
        ["git", "archive", "--format=zip", "--prefix=Syndesmos-" + sha + "/", sha],
        cwd=setup.ROOT,
    )
    return sha, data


def exercise(home, previous, target, published, stata):
    old_sha, data = archive(previous)
    package = home / "old.zip"
    package.write_bytes(data)
    source = home / "old"
    setup.unpack(package, source, old_sha)
    workspace = home / "project"
    workspace.mkdir()
    survey = workspace / "survey.py"
    survey.write_bytes((source / "examples/python/survey.py").read_bytes())
    config = home / ".claude.json"
    config.write_bytes(b'{"theme":"dark"}')

    def run(*args, allowed=("ok",)):
        proc = subprocess.run(
            [*args, "--json"],
            cwd=workspace,
            capture_output=True,
            check=False,
            timeout=1000,
        )
        result = json.loads(proc.stdout)
        assert result["status"] in allowed, result
        return result

    extras = ["--stata"] if stata else []
    before = run(
        sys.executable,
        "-I",
        source / "scripts/setup_agent.py",
        "install",
        "--client",
        "both",
        *extras,
    )
    assert "v" + before["version"] == previous
    exe = before["executable"]
    initial = run(exe, "register", "study", ".")
    note = run(
        exe,
        "note",
        "report",
        "--author",
        "agent",
        "--claim",
        "Test decision",
        "--evidence",
        "survey.py",
    )["note"]
    run(exe, "review", str(note["id"]), "--reviewer", "Test")
    events = [
        dict(
            sequence=i,
            parent=None if i == 1 else 1,
            file="survey.py",
            language="python",
            symbol=name,
        )
        for i, name in enumerate(("report", "total", "deflate"), 1)
    ]
    payload = home / "events.json"
    payload.write_text(
        json.dumps(
            dict(
                version=1,
                run_id="sample",
                scenario="base",
                snapshot=initial["snapshot"],
                coverage="partial",
                events=events,
            )
        ),
        encoding="utf8",
    )
    run(exe, "import-run", payload)
    original_events = run(exe, "events", "sample")["events"]
    db = home / ".syndesmos/workspaces/map-study.sqlite"
    original = db.read_bytes()

    def update(*args):
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["setup_agent.py", "update", *args, "--json"]),
            contextlib.redirect_stdout(output),
        ):
            code = setup.main()
        assert code == 0, output.getvalue()
        return json.loads(output.getvalue())

    sha, candidate = archive("HEAD")
    with contextlib.ExitStack() as stack:
        if not published:
            stack.enter_context(
                patch.object(setup, "resolve_source", return_value=(target, sha))
            )
            stack.enter_context(patch.object(setup, "download", return_value=candidate))
        plan = update()
        assert (
            plan["selected"] == target and plan["commit"] == sha and not plan["changed"]
        )
        result = update("--apply", sha)
        assert result["changed"] and result["version"] == target[1:]
        assert result["stata_requested"] == stata and result["managed_clients"] == [
            "claude",
            "codex",
        ]
        assert result["provenance"]["commit"] == sha and result["demo"] == "passed"
        assert update()["plan"] == "Already current"
    assert run(exe, "updates")["mode"] == "off"
    assert config.read_bytes() == b'{"theme":"dark"}' and db.read_bytes() == original
    (workspace / "added.py").write_bytes(b"def added(): pass")
    run(exe, "status", allowed=("stale",))
    result = run(exe, "projects", "--apply")
    assert result["maps"][0]["action"] == "refreshed"
    assert run(exe, "explain", "report")["notes"][0]["state"] == "reviewed"
    assert run(exe, "events", "sample")["events"] == original_events
    assert len(run(exe, "workspaces")["workspaces"]) == 1
    assert not (workspace / "AGENTS.md").exists()
    print(previous, "to", target, "Stata" if stata else "core", "passed", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--published", action="store_true", help="Use actual latest stable downloads"
    )
    parser.add_argument(
        "--stata", action="store_true", help="Exercise optional dependencies too"
    )
    args = parser.parse_args()
    target = (
        "v"
        + tomllib.loads((setup.ROOT / "pyproject.toml").read_text(encoding="utf8"))[
            "project"
        ]["version"]
    )
    for previous in ("v0.2.0", "v0.3.0", "v0.3.1"):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ):
            home = Path(folder).resolve()
            os.environ.update(HOME=str(home), USERPROFILE=str(home))
            for key in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
                os.environ.pop(key, None)
            exercise(home, previous, target, args.published, args.stata)


if __name__ == "__main__":
    main()
