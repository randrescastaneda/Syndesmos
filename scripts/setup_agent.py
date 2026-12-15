"""Install a private Syndesmos environment from a trusted checkout or local wheel."""

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "syndesmos-agent-v1"


def invoke(command, hint, timeout=120):
    try:
        proc = subprocess.run(command, capture_output=True, cwd=ROOT, timeout=timeout, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(hint) from exc
    return proc.stdout


def setup(args):
    if sys.version_info < (3, 11):
        raise ValueError("Use Python 3.11 or later")
    base = Path.home().resolve() / ".syndesmos"
    app = base / "agent"
    marker = app / "owner"
    env = app / "venv"
    windows = os.name == "nt"
    bin_dir = env / ("Scripts" if windows else "bin")
    python = bin_dir / ("python.exe" if windows else "python")
    command = bin_dir / ("syndesmos.exe" if windows else "syndesmos")
    if app.resolve() != app or marker.is_symlink() or env.resolve() != env:
        raise ValueError("Refusing redirected installation path")
    tools = {name: shutil.which(name) for name in ("git", "uv", "Rscript", "codex", "claude")}
    report = dict(
        status="ok",
        python=sys.version.split()[0],
        sqlite=sqlite3.sqlite_version,
        tools=tools,
        executable=str(command),
        installed=command.is_file(),
    )
    if args.action == "check":
        return report
    if app.exists() and (not marker.is_file() or marker.read_text(encoding="utf8") != MARKER):
        raise ValueError("Refusing to change an unmanaged installation directory")
    if args.wheel:
        wheel = args.wheel.expanduser().resolve()
        if not wheel.is_file() or not wheel.match("syndesmos-*.whl") or args.stata:
            raise ValueError("Use a local Syndesmos core wheel without --stata")
    if args.stata and not tools["git"]:
        raise ValueError("Install Git for Stata support or omit --stata")
    if not app.exists():
        base.mkdir(mode=0o700, exist_ok=True)
        app.mkdir(mode=0o700)
        marker.write_text(MARKER, encoding="utf8")
    if not python.is_file():
        invoke(
            [sys.executable, "-I", "-m", "venv", env],
            "Install Python with venv and ensurepip support",
        )
    if not command.is_file() or args.stata or args.wheel:
        source = (
            ["--no-index", "--no-deps", wheel]
            if args.wheel
            else [".[stata]" if args.stata else "."]
        )
        invoke(
            [
                python,
                "-I",
                "-m",
                "pip",
                "--isolated",
                "install",
                "--disable-pip-version-check",
                *source,
            ],
            "Installation failed. Check build tools and network access, or supply --wheel for offline core setup",
            600,
        )
    hint = "Installation verification failed. Check the managed Python environment"
    demo = json.loads(invoke([command, "demo", "--json"], hint))
    if [row["caller"] for row in demo.get("callers", [])] != ["report", "baseline"]:
        raise ValueError(hint)
    doctor = json.loads(invoke([command, "doctor", "--json"], hint))
    report.update(installed=True, demo="passed", optional=doctor["optional"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "install"))
    parser.add_argument("--wheel", type=Path, help="Offline core wheel")
    parser.add_argument("--stata", action="store_true", help="Install the pinned Stata analyzers")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = setup(args)
    except (OSError, ValueError, RuntimeError) as exc:
        result = dict(status="error", error=str(exc))
    if args.json:
        print(json.dumps(result))
    else:
        for key, value in result.items():
            print(key, value)
    return int(result["status"] != "ok")


if __name__ == "__main__":
    raise SystemExit(main())
