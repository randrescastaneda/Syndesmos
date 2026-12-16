"""Track only client files and entries provisioned by setup_agent.py."""

import hashlib
import json
import sqlite3
import sys

from .bindings import edit, server, settings
from .hooks import connect
from .integrations import (
    CLIENTS,
    SKILL,
    apply,
    clients,
    original,
    receipt_path,
    skill_path,
)
from .sources import Failure
from .workspaces import named


def maintain(uninstall, client=None, workspace=None, reconcile=False):
    receipt = receipt_path()
    before = original(receipt)
    records = json.loads(before) if before is not None else {}
    if not isinstance(records, dict) or not records.keys() <= set(CLIENTS):
        raise ValueError("Unexpected client record")
    requested = clients(client) if client else ()
    targets = set(requested)
    if uninstall or reconcile:
        targets.update(records)
    changes = []
    content = SKILL.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    updated_skills = []
    result = {}
    for target in sorted(targets):
        explicit = target in requested
        record = records.setdefault(target, {"maps": []})
        skill = skill_path(target)
        path = settings(target)
        locations = [str(skill), str(path)]
        if record.setdefault("locations", locations) != locations:
            raise ValueError(f"Restore the original {target} settings location first")
        if explicit or "digest" in record:
            existing = original(skill)
            if existing is not None and existing != content:
                if hashlib.sha256(existing).hexdigest() != record.get("digest"):
                    raise ValueError(
                        f"Preserving modified skill at {skill}. Back it up and move it first"
                    )
            if existing is None or "digest" in record:
                changes.append((skill, existing, None if uninstall else content))
                # An interrupted upgrade may leave either skill version on disk.
                record.setdefault("digest", digest)
                updated_skills.append(record)
        owned = record["maps"]
        names = list(owned) if uninstall or reconcile else []
        if explicit and workspace and workspace not in names:
            names.append(workspace)
        result[target] = names
        if not names:
            continue
        initial = updated = original(path)
        for name in names:
            database = named(name)
            if not uninstall:
                with connect(database) as db:
                    for (root,) in db.execute("SELECT root FROM members"):
                        if path.is_relative_to(root) or skill.is_relative_to(root):
                            raise ValueError(
                                "Choose client settings outside the workspace"
                            )
            after = edit(
                target,
                path,
                updated,
                "syndesmos-" + name,
                server(database),
                not uninstall,
            )
            if after != updated and name not in owned:
                owned.append(name)
            updated = after
        changes.append((path, initial, updated))
    # Save ownership before writes so an interrupted install can be repaired.
    if not uninstall and records:
        pending = json.dumps(records, sort_keys=True).encode()
        apply([(receipt, before, pending)])
        for record in updated_skills:
            record["digest"] = digest
        changes.append((receipt, pending, json.dumps(records, sort_keys=True).encode()))
    apply(changes)
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(dict(clients=maintain(**json.loads(sys.argv[1])))))
    except (
        Failure,
        ValueError,
        OSError,
        KeyError,
        TypeError,
        RecursionError,
        sqlite3.Error,
    ) as exc:
        print(
            json.dumps(
                dict(error=str(exc) or "Check client settings and installation record")
            )
        )
