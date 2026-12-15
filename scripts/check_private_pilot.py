"""Repeat the private pilot with pinned Git objects, disposable maps and synthetic prompts."""

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter

INPUTS = {
    "do2screen-py": ("4b53197dc69e45299aad4b618e89cf7400d6a2c2", ("src/do2screen/*.py",)),
    "pipdata": ("776ea813bd14abd081678925c5efe0aa9ea9e858", ("R/*.R", "DESCRIPTION", "NAMESPACE")),
    "pipload": ("336adbe7549b09b8470f4d017f614cb6409135ef", ("R/*.R", "DESCRIPTION", "NAMESPACE")),
    "cacheit": ("bd84847bb37f8ff79457e46e16c7cd27c9e93c20", ("*.ado",)),
}


def stage(source, destination):
    # Read pinned blobs only. Changes and untracked files never enter the pilot.
    revision, patterns = INPUTS[source.name]

    def git(*args):
        try:
            return subprocess.check_output(
                ["git", "--no-replace-objects", "-C", source, *args],
                stderr=subprocess.PIPE,
                timeout=20,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise SystemExit(
                f"Cannot read {source.name} at {revision}. Check Git, the parent directory "
                "and the pinned revisions in docs/PRIVATE_PILOT.md."
            ) from exc

    entries = git("ls-tree", "-rz", revision)
    for entry in entries.rstrip(b"\0").split(b"\0"):
        meta, raw = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        path = Path(raw.decode())
        if (
            kind != "blob"
            or mode not in ("100644", "100755")
            or path.is_absolute()
            or ".." in path.parts
        ):
            continue
        if not any(path.match(p) and len(path.parts) == len(Path(p).parts) for p in patterns):
            continue
        target = destination / path
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(git("cat-file", "blob", oid))


CASES = {
    "python": ("do2screen-py", "build_result", [("trace", "src/do2screen/trace.py", 142)]),
    "r": (
        "pipdata",
        "load_gmd_valid_inv",
        [
            ("pd_change_report", "R/pd_change_report.R", 20),
            ("pd_process_data", "R/pd_process_data.R", 110),
            ("pd_run_pipeline", "R/pd_run_pipeline.R", 474),
        ],
    ),
    "stata": (
        "cacheit",
        "cacheit_hash",
        [("cacheit", "cacheit.ado", line) for line in (198, 252, 257)],
    ),
}


def check(ok, message):
    if not ok:
        raise SystemExit(message)


def trial(home, language):
    project, symbol, expected = CASES[language]
    root = home / project
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
    db = home / (language + ".sqlite")

    def cli(*args, status="ok", payload=None):
        command = [sys.executable, "-I", "-m", "syndesmos", *args, "--db", db]
        if payload is None:
            command.append("--json")
        try:
            proc = subprocess.run(
                command, cwd=root, env=env, timeout=120, input=payload, capture_output=True
            )
            data = json.loads(proc.stdout)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise SystemExit(
                f"Could not run {language} {args[0]}. Check the installation with "
                "python -I -m syndesmos demo and see docs/PRIVATE_PILOT.md."
            ) from exc
        check(
            proc.returncode == (0 if status == "ok" else 1) and data.get("status", "ok") == status,
            f"{language} {args[0]} expected {status}, got {data.get('status')}",
        )
        return data

    build = ["index", "."]
    if language == "r":
        build.extend(["--project", home / "pipload"])
    start = perf_counter()
    initial = cli(*build)
    report = dict(
        language=language,
        cold_ms=round((perf_counter() - start) * 1000),
        db_bytes=db.stat().st_size,
        **initial["counts"],
    )
    check(not any(p["missing"] for p in initial["projects"]), "Install optional analyzers first")
    check(cli("status")["snapshot"] == initial["snapshot"], "Freshness failed")

    def sites(result):
        return sorted((r["caller"], r["file"], r["line"]) for r in result["callers"])

    def callers():
        return sites(cli("callers", symbol))

    check(callers() == expected, f"{language} caller mismatch")
    report["matched_sites"] = len(expected)
    if language == "stata":
        check(
            any(
                d["file"] == "cacheit.ado" and d["line"] == 591 and "dynamic" in d["reason"]
                for d in initial["diagnostics"]
            ),
            "Expected dynamic command at line 591",
        )

    payload = json.dumps(
        dict(
            cwd=str(root),
            hook_event_name="UserPromptSubmit",
            prompt=f"Who calls {symbol}? PROMPT_CANARY",
        )
    ).encode()
    timings = []
    for _ in range(31):
        start = perf_counter()
        response = cli("hook", payload=payload)
        timings.append((perf_counter() - start) * 1000)
        try:
            context = response["hookSpecificOutput"]["additionalContext"]
            summary = json.loads(context.partition("\n")[2])
        except (KeyError, ValueError) as exc:
            raise SystemExit(f"Missing or malformed {language} hook context") from exc
        check(
            "PROMPT_CANARY" not in context
            and len(context) <= 3000
            and summary["snapshot"] == initial["snapshot"]
            and any(
                item["name"] == symbol and sites(item) == expected for item in summary["symbols"]
            ),
            f"{language} context mismatch",
        )
    report.update(
        median_ms=round(statistics.median(timings[1:]), 1),
        p95_ms=round(sorted(timings[1:])[28], 1),
        context_chars=len(context),
    )
    if language == "r":
        extra = root / "R" / "pilot.R"
        extra.write_bytes(b"pilot_consumer <- function() pipload::load_gmd_valid_inv()\n")
        cli("callers", symbol, status="stale")
        cli(*build)
        check(
            callers() == sorted(expected + [("pilot_consumer", "R/pilot.R", 1)]),
            "New R caller missing",
        )
        extra.unlink()
        cli("status", status="stale")
        check(
            cli(*build)["snapshot"] == initial["snapshot"] and callers() == expected,
            "Refresh failed",
        )
        report["refresh"] = [3, 4, 3]
    print(json.dumps(report, sort_keys=True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "parent", type=Path, help="Directory containing the four pinned Git repositories"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        for name in INPUTS:
            stage(args.parent / name, home / name)
        for language in CASES:
            trial(home, language)


if __name__ == "__main__":
    main()
