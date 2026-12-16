"""Track only skills provisioned by setup_agent.py."""

import hashlib
import json
import sys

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


def maintain(uninstall, client=None, reconcile=False):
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
        record = records.setdefault(target, {})
        skill = skill_path(target)
        # Older receipts also stored the client config path. Never touch it.
        if record.setdefault("locations", [str(skill)])[0] != str(skill):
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
        record.pop("maps", None)
        record["locations"] = [str(skill)]
        result[target] = str(skill)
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
        IndexError,
        TypeError,
        RecursionError,
    ) as exc:
        print(
            json.dumps(
                dict(error=str(exc) or "Check client settings and installation record")
            )
        )
