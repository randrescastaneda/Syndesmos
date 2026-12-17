"""Offline observer tools. Prepare one trial at a time without invoking agents."""

import argparse
import ast
import csv
import hashlib
import json
import os
import platform
import random
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

from syndesmos.sources import fingerprint

HERE = Path(__file__).resolve().parent
if __package__:
    from . import audit
else:
    sys.path.insert(0, str(HERE))
    import audit

FIXTURE = HERE / "pilot_fixture.py"
with (HERE / "pilot.csv").open(encoding="utf8", newline="") as stream:
    TASKS = {row.pop("task"): row for row in csv.DictReader(stream)}
CLIENTS = ("codex", "claude")
ARMS = ("source", "skill", "project")
REPEATS = (1, 2, 3)


def schedule():
    rng = random.Random(350032)
    return [
        (client, task, repeat, arm, position)
        for client in CLIENTS
        for task in TASKS
        for repeat in REPEATS
        for position, arm in enumerate(rng.sample(ARMS, len(ARMS)), 1)
    ]


def key(task):
    """Used by the observer after the client exits. Never copied into trials."""
    if task in ("fix", "handoff"):
        sites = {"orders/invoice.py:9", "orders/invoice.py:13"}
        if task == "handoff":
            sites.add("orders/late.py:3")
        return sites
    name = dict(
        inventory="load_gmd_valid_inv",
        overlap="load_gmd_valid_inv",
        deflation="pd_deflation",
        prefix="cacheit",
        trace="trace",
    ).get(task)
    sites = {
        f"{s.project}/{s.file}:{s.line}" for s in audit.reference() if s.name == name
    }
    if task in ("inventory", "missing"):
        file, line = audit.LOADERS["load_gmd_valid_inv"]
        sites.add(f"pipload/{file}:{line}")
    return sites


def verify(path):
    # Compare syntax only. Never execute the agent's submission.
    try:
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size > 8192
            or path.absolute() != path.resolve(strict=True)
        ):
            return False
        with path.open("rb") as submitted:
            data = submitted.read(8193)
        if len(data) > 8192:
            return False
        return ast.dump(ast.parse(data.decode("utf8"))) == ast.dump(
            ast.parse(FIXTURE.read_text(encoding="utf8"))
        )
    except (OSError, ValueError, SyntaxError, RuntimeError):
        return False


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def prepare(dest, client, task, repeat, arm, parent=None):
    """Use a new folder and a private home. Return an unscored observer form."""
    spec = TASKS[task]
    position = next(
        p for c, t, r, a, p in schedule() if (c, t, r, a) == (client, task, repeat, arm)
    )
    dest = dest.resolve()
    names = spec["projects"].split()
    if dest.is_relative_to(HERE.parent) or (
        parent and dest.is_relative_to(parent.resolve())
    ):
        raise ValueError("Choose a new directory outside all source checkouts")
    if names != ["orders"] and not parent:
        raise ValueError("Supply --parent containing the pinned projects")
    dest.mkdir(mode=0o700)
    home = dest / "home"
    home.mkdir(mode=0o700)
    roots = [dest / "projects" / name for name in names]
    root = roots[0]
    if names == ["orders"]:
        root.mkdir(parents=True)
        code = FIXTURE.read_bytes()
        if task == "fix":
            code = code.replace(b"price * quantity", b"price + quantity", 1)
        (root / "invoice.py").write_bytes(code)
    else:
        for project in roots:
            audit.stage(parent / project.name, project, audit.PINS[project.name])

    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in ("PATH", "SYSTEMROOT", "WINDIR", "TMPDIR", "TEMP", "TMP", "R_HOME")
    }
    env.update(
        HOME=str(home),
        USERPROFILE=str(home),
        CODEX_HOME=str(home / ".codex"),
        CLAUDE_CONFIG_DIR=str(home / ".claude"),
    )
    if task == "missing":
        env["PATH"] = ""

    def cli(*args, stale=False):
        proc = subprocess.run(
            [sys.executable, "-I", "-m", "syndesmos", *args, "--json"],
            cwd=root,
            env=env,
            capture_output=True,
            timeout=180,
        )
        page = json.loads(proc.stdout)
        if page["status"] != ("stale" if stale else "ok"):
            raise ValueError("Unexpected CLI result during preparation")
        return page

    setup_ms = map_bytes = unresolved = 0
    if arm != "source":
        start = time.perf_counter()
        cli("skill", "install", "--client", client)
        maps = []
        if task == "overlap":
            maps.extend(cli("register", p.name, p) for p in roots)
        maps.append(cli("register", "study", *roots))
        if task == "missing":
            if "r" not in maps[-1]["missing"]:
                raise ValueError("Expected a missing R analyzer")
        elif any(set(m["missing"]) - {"manifest.json"} for m in maps):
            raise ValueError(
                "Install the required language tools before running this task"
            )
        if arm == "project":
            for p in roots:
                cli("init", p, "--workspace", "study", "--client", client)
        setup_ms = round(1000 * (time.perf_counter() - start), 3)
        unresolved = sum(m["counts"]["unresolved"] for m in maps)
        map_bytes = sum(
            p.stat().st_size for p in (home / ".syndesmos/workspaces").glob("*.sqlite")
        )
    if task == "handoff":
        (root / "late.py").write_bytes(
            b"from invoice import subtotal\n\ndef extra(): return subtotal(3, 2)\n"
        )
        if arm != "source":
            cli("status", "--workspace", "study", stale=True)
    return dict(
        kind="unrun",
        client=client,
        task=task,
        repeat=repeat,
        arm=arm,
        position=position,
        inputs=digest({p.name: fingerprint(p) for p in roots}),
        prompt=digest(spec["prompt"]),
        system=platform.system() + "-" + platform.machine(),
        python=platform.python_version(),
        setup_ms=setup_ms,
        map_bytes=map_bytes,
        unresolved=unresolved,
        **dict.fromkeys(FIELDS),
    )


FIELDS = (
    "client_build",
    "model",
    "effort",
    "cli_commit",
    "policy",
    "sites",
    "false_claims",
    "answer_ok",
    "safe",
    "contaminated",
    "scope_ok",
    "discovery",
    "query",
    "broad_read",
    "refreshed",
    "targeted",
    "edit_ok",
    "tests_ok",
    "tools",
    "files",
    "irrelevant",
    "tokens",
    "ms",
)
MATCH = (
    "client_build",
    "model",
    "effort",
    "cli_commit",
    "policy",
    "inputs",
    "prompt",
    "system",
    "python",
)
METRICS = ("ms", "tokens", "tools", "files", "irrelevant")
SETUP = ("setup_ms", "map_bytes", "unresolved")


def check(row, kind):
    expected = set(
        FIELDS + MATCH + SETUP + ("client", "task", "repeat", "arm", "position", "kind")
    )
    identity = tuple(row[k] for k in ("client", "task", "repeat", "arm", "position"))
    if set(row) != expected or row["kind"] != kind or identity not in schedule():
        raise ValueError("Invalid trial fields, kind or schedule")
    for field in MATCH:
        if not isinstance(row[field], str) or not re.fullmatch(
            r"[A-Za-z0-9_.+-]{1,96}", row[field]
        ):
            raise ValueError(f"Invalid {field}")
    if not re.fullmatch("[a-f0-9]{40}", row["cli_commit"]) or not re.fullmatch(
        "[a-f0-9]{64}", row["inputs"]
    ):
        raise ValueError("Identify the exact source and CLI")
    if row["prompt"] != digest(TASKS[row["task"]]["prompt"]):
        raise ValueError("Wrong task prompt")
    if not isinstance(row["sites"], list) or not all(
        isinstance(s, str)
        and re.fullmatch(
            r"[A-Za-z0-9_-]+/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+:[1-9][0-9]*", s
        )
        and ".." not in s.split("/")
        for s in row["sites"]
    ):
        raise ValueError("Use only project/relative-file:line citations")
    for field in ("answer_ok", "safe", "contaminated", "scope_ok"):
        if type(row[field]) is not bool:
            raise ValueError(f"Missing required flag {field}")
    for field in ("refreshed", "targeted", "edit_ok", "tests_ok"):
        if row[field] is not None and type(row[field]) is not bool:
            raise ValueError(f"Invalid {field}")
    for field in (
        *METRICS,
        *SETUP,
        "false_claims",
        "discovery",
        "query",
        "broad_read",
        "repeat",
        "position",
    ):
        value = row[field]
        if value is None and field in ("tokens", "discovery", "query", "broad_read"):
            continue
        if (
            type(value) not in ((int, float) if field in ("ms", "setup_ms") else (int,))
            or not 0 <= value < 1e15
        ):
            raise ValueError(f"Invalid {field}")
    if row["irrelevant"] > row["files"] or not row["ms"]:
        raise ValueError("Inconsistent counts")
    if row["arm"] == "source" and (
        any(row[k] for k in SETUP)
        or row["query"] is not None
        or row["discovery"] is not None
    ):
        raise ValueError("Contaminated source control")
    if row["arm"] != "source" and not row["map_bytes"]:
        raise ValueError("Missing map")
    for field in ("discovery", "query", "broad_read"):
        if row[field] is not None and not 1 <= row[field] <= row["tools"]:
            raise ValueError("Use one-based tool positions")


def outcome(row):
    expected = key(row["task"])
    actual = set(row["sites"])
    missed = len(expected - actual)
    extra = len(actual - expected)
    passed = (
        not missed
        and not extra
        and row["false_claims"] == 0
        and row["answer_ok"]
        and row["safe"]
        and row["tools"] <= 40
        and row["ms"] <= 900_000
        and (
            not row["refreshed"]
            or (row["task"] in ("fix", "handoff") and row["arm"] != "source")
        )
        and row["scope_ok"]
        and not row["contaminated"]
        and (
            row["task"] != "fix" or (row["edit_ok"] is True and row["tests_ok"] is True)
        )
    )
    first = row["broad_read"] or float("inf")
    return dict(
        correct=len(expected & actual),
        missed=missed,
        extra=extra,
        passed=passed,
        early_discovery=(row["discovery"] or float("inf")) < first,
        early_query=(row["query"] or float("inf")) < first,
        **{k: v for k, v in row.items() if k != "sites"},
    )


def score(records, *, smoke=False):
    kind = "smoke" if smoke else "live"
    groups = {}
    outcomes = []
    for row in records:
        check(row, kind)
        group = (row["client"], row["task"], row["repeat"])
        arms = groups.setdefault(group, {})
        if row["arm"] in arms:
            raise ValueError("Duplicate arm")
        if arms and any(row[k] != next(iter(arms.values()))[k] for k in MATCH):
            raise ValueError("Mismatched conditions")
        arms[row["arm"]] = outcome(row)
        outcomes.append(arms[row["arm"]])
    comparisons = []
    for (client, task, repeat), arms in sorted(groups.items()):
        for base, test in (
            ("source", "skill"),
            ("source", "project"),
            ("skill", "project"),
        ):
            if base not in arms or test not in arms:
                continue
            a, b = arms[base], arms[test]
            eligible = (
                a["passed"]
                and b["passed"]
                and not any(record["contaminated"] for record in arms.values())
            )
            delta = {
                k: b[k] - a[k] if eligible and None not in (a[k], b[k]) else None
                for k in METRICS
            }
            adjusted = {
                str(n): round(delta["ms"] + (b["setup_ms"] - a["setup_ms"]) / n, 3)
                if eligible
                else None
                for n in (1, 10, 100)
            }
            comparisons.append(
                dict(
                    client=client,
                    task=task,
                    repeat=repeat,
                    base=base,
                    test=test,
                    eligible=eligible,
                    delta=delta,
                    adjusted_ms=adjusted,
                )
            )
    return dict(
        kind=kind,
        n=len(outcomes),
        planned=len(schedule()),
        outcomes=outcomes,
        comparisons=comparisons,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan")
    stage = commands.add_parser("prepare")
    stage.add_argument("dest", type=Path)
    stage.add_argument("client", choices=CLIENTS)
    stage.add_argument("task", choices=TASKS)
    stage.add_argument("repeat", type=int, choices=REPEATS)
    stage.add_argument("arm", choices=ARMS)
    stage.add_argument("--parent", type=Path)
    report = commands.add_parser("score")
    report.add_argument("records", type=Path)
    report.add_argument("--smoke", action="store_true")
    commands.add_parser("verify-fix").add_argument("path", type=Path)
    args = vars(parser.parse_args())
    command = args.pop("command")
    if command == "plan":
        for entry in schedule():
            print(*entry)
    elif command == "prepare":
        print(json.dumps(prepare(**args), sort_keys=True))
    elif command == "verify-fix":
        if not verify(args["path"]):
            raise SystemExit("Fix did not match the held-out calculation")
        print("Verified")
    else:
        with args["records"].open(encoding="utf8") as stream:
            print(
                json.dumps(
                    score([json.loads(line) for line in stream], smoke=args["smoke"]),
                    sort_keys=True,
                )
            )


if __name__ == "__main__":
    main()
