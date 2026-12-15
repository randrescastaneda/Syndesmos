"""Foreground polling for one explicit, previously indexed workspace."""

import json
import math
import sqlite3
import time

from .sources import Failure
from .store import SCHEMA_VERSION, run


def reconcile(database):
    current = run(database)
    if current["status"] == "stale":
        return run(database, reconcile=True)
    return current


def watch(database, interval, as_json):
    if not math.isfinite(interval) or interval < 0.1:
        raise Failure("usage", "Choose a poll interval of at least 0.1 seconds")
    previous = None
    while True:
        try:
            state = reconcile(database)
            event = {key: state[key] for key in ("snapshot", "digest", "status")}
        except Failure as exc:
            if exc.status in ("missing", "invalid_path", "incompatible"):
                raise
            event = dict(status=exc.status, diagnostics=[exc.detail])
        except (OSError, sqlite3.Error):
            event = dict(status="error", diagnostics=[{"reason": "Cannot refresh workspace"}])
        event.setdefault("digest", None)
        event.setdefault("diagnostics", [])
        event["schema_version"] = SCHEMA_VERSION
        if event != previous:
            print(json.dumps(event) if as_json else event["status"], flush=True)
            previous = event
        time.sleep(interval)
