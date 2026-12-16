"""Local client integrations. The analyzer and query layers do not depend on these."""

import json
import os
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


def apply(changes):
    changed = False
    for path, before, after in changes:
        if before == after:
            continue
        if after is None:
            if original(path) != before:
                raise Failure("conflict", f"File changed during removal {path}")
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                staged = Path(stream.name)
                stream.write(after)
            try:
                if original(path) != before:
                    raise Failure("conflict", f"File changed during update {path}")
                staged.replace(path)
            finally:
                staged.unlink(missing_ok=True)
        changed = True
    return changed


def client_dir(client):
    key = "CODEX_HOME" if client == "codex" else "CLAUDE_CONFIG_DIR"
    path = Path(
        os.environ.get(key) or Path.home().resolve() / ("." + client)
    ).expanduser()
    if not path.is_absolute():
        raise Failure("invalid_path", f"Set {key} to an absolute path")
    return path


def skill_path(target):
    base = (
        Path.home().resolve() / ".agents" if target == "codex" else client_dir(target)
    )
    return base / "skills/syndesmos/SKILL.md"


def receipt_path():
    return Path.home().resolve() / ".syndesmos/agent/clients.json"


def forget(client, workspace=None):
    """An explicit removal also withdraws permission to restore it during repair."""
    receipt = receipt_path()
    if Path(sys.executable).parent.parent.resolve() != receipt.parent / "venv":
        return []
    before = original(receipt)
    if before is None:
        return []
    records = json.loads(before)
    for target in clients(client):
        if target not in records:
            continue
        record = records[target]
        if workspace is None:
            if record["locations"][0] != str(skill_path(target)):
                continue
            record.pop("digest", None)
        else:
            from .bindings import settings

            if record["locations"][1] != str(settings(target)):
                continue
            if workspace in record["maps"]:
                record["maps"].remove(workspace)
        if not record["maps"] and "digest" not in record:
            del records[target]
    return [(receipt, before, json.dumps(records, sort_keys=True).encode())]


def skill(client, action):
    content = SKILL.read_bytes()
    changes, messages = [], []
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
        messages.append(f"{target} skill {state} at {path}")
    if action == "remove":
        changes.extend(forget(client))
    return dict(status="ok", messages=messages, changed=apply(changes))
