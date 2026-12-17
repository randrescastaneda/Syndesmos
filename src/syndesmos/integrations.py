"""Local client integrations. The analyzer and query layers do not depend on these."""

import json
import os
import re
import sys
import tempfile
from pathlib import Path

from .sources import Failure

CLIENTS = ("codex", "claude")
SKILL = Path(__file__).with_name("SKILL.md")


def clients(client):
    return CLIENTS if client == "both" else (client,)


def original(path):
    if path.resolve() != path or path.is_symlink():
        raise Failure("invalid_path", f"Refusing redirected path {path}")
    if any(parent.exists() and not parent.is_dir() for parent in path.parents):
        raise Failure("invalid_path", f"Check parent directories for {path}")
    if path.exists() and not path.is_file():
        raise Failure("invalid_path", f"Expected a regular file at {path}")
    return path.read_bytes() if path.exists() else None


def apply(changes, *, preserve_mode=False):
    changed = False
    for path, before, after in changes:
        if before == after:
            continue
        if preserve_mode and before is not None and not path.stat().st_mode & 0o222:
            raise Failure("conflict", f"Preserving read-only file {path.name}")
        if after is None:
            if original(path) != before:
                raise Failure("conflict", f"File changed during removal {path}")
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
            staged = Path(stream.name)
            try:
                with stream:
                    stream.write(after)
                if original(path) != before:
                    raise Failure("conflict", f"File changed during update {path}")
                if preserve_mode and before is not None:
                    staged.chmod(path.stat().st_mode & 0o777)
                staged.replace(path)
            finally:
                staged.unlink(missing_ok=True)
        changed = True
    return changed


def skill_path(target):
    base = Path.home().resolve() / (".agents" if target == "codex" else ".claude")
    if target == "claude" and os.environ.get("CLAUDE_CONFIG_DIR"):
        base = Path(os.environ["CLAUDE_CONFIG_DIR"]).expanduser()
        if not base.is_absolute():
            raise Failure("invalid_path", "Set CLAUDE_CONFIG_DIR to an absolute path")
    return base / "skills/syndesmos/SKILL.md"


def receipt_path():
    return Path.home().resolve() / ".syndesmos/agent/clients.json"


def check_skill_paths(targets):
    from .workspaces import discover

    maps, _ = discover(Path.cwd().resolve(), listing=True)
    for target in sorted(targets):
        path = skill_path(target).resolve()
        if any(path.is_relative_to(root) for item in maps for root in item["roots"]):
            raise Failure("conflict", "Choose a skill location outside mapped projects")


def client_records(before):
    try:
        records = json.loads(before)
        if isinstance(records, dict) and records.keys() <= set(CLIENTS):
            for record in records.values():
                if not isinstance(record, dict) or record.get("maps"):
                    break
                locations = record.get("locations")
                if (
                    not isinstance(locations, list)
                    or not locations
                    or any(
                        not isinstance(x, str) or not Path(x).is_absolute()
                        for x in locations
                    )
                ):
                    break
                if "digest" in record and not re.fullmatch(
                    "[a-f0-9]{64}", str(record["digest"])
                ):
                    break
            else:
                return records
    except (ValueError, RecursionError):
        pass
    raise Failure(
        "conflict", "Review the managed installation record before continuing"
    )


def forget(client):
    """An explicit removal also withdraws permission to restore it during repair."""
    receipt = receipt_path()
    if Path(sys.executable).parent.parent.resolve() != receipt.parent / "venv":
        return []
    before = original(receipt)
    if before is None:
        return []
    records = client_records(before)
    for target in clients(client):
        if target not in records:
            continue
        record = records[target]
        if record["locations"][0] == str(skill_path(target)):
            del records[target]
    return [(receipt, before, json.dumps(records, sort_keys=True).encode())]


def skill(client, action):
    if action == "status":
        return _skill(client, action)
    from .updates import lock

    try:
        with lock():
            if (Path.home() / ".syndesmos/agent-rollback").exists():
                raise Failure("conflict", "Recover the interrupted update first")
            return _skill(client, action)
    except ValueError as exc:
        raise Failure("conflict", str(exc)) from exc


def _skill(client, action):
    if action != "status":
        check_skill_paths(clients(client))
    content = SKILL.read_bytes()
    changes, messages, skills = [], [], {}
    for target in clients(client):
        path = skill_path(target)
        before = original(path)
        state = (
            "absent"
            if before is None
            else "installed"
            if content == before
            else "modified"
        )
        if action != "status":
            if state == "modified":
                raise Failure(
                    "conflict",
                    f"Preserving modified skill at {path}. Back it up and move it first",
                )
            changes.append((path, before, content if action == "install" else None))
            state = "installed" if action == "install" else "absent"
        skills[target] = dict(state=state, path=str(path))
        messages.append(f"{target} skill {state} at {path}")
    if action == "remove":
        changes.extend(forget(client))
    return dict(status="ok", messages=messages, skills=skills, changed=apply(changes))
