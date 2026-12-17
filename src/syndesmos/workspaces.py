"""Use the existing snapshot as the only registry of project membership."""

import re
import sqlite3
from contextlib import closing
from pathlib import Path

from . import git_versions
from .store import database_path, member_id, open_snapshot
from .sources import Failure


def directory():
    folder = Path.home().resolve() / ".syndesmos/workspaces"
    if folder.resolve() != folder:
        raise Failure("invalid_path", "Refusing redirected workspace directory")
    return folder


def named(name):
    if not re.fullmatch("[a-z][a-z0-9_-]{0,39}", name):
        raise Failure(
            "usage", "Use 1-40 lowercase letters, digits, _ or - starting with a letter"
        )
    path = directory() / f"map-{name}.sqlite"
    if path.is_symlink():
        raise Failure("invalid_path", "Refusing redirected workspace")
    return path


def membership(path, listing=False, *, readonly=False):
    path, expected = database_path(path)
    # Even mode=ro may create temporary files for a write-ahead log.
    # Preview reads only settled membership, never an active journal.
    if readonly and any(Path(str(path) + suffix).exists() for suffix in ("-journal", "-wal")):
        raise Failure("conflict", "Close active map writers before preview")
    mode = "ro&immutable=1" if readonly else "rw"
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=0.5)
    ) as db:
        db.row_factory = sqlite3.Row
        # SQLite may need to roll back an interrupted writer before the first read.
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        open_snapshot(db, False, expected)
        ids = dict(db.execute("SELECT root, id FROM members ORDER BY root"))
        return ids, git_versions.projects(db) if listing else []


def project_hint(cwd):
    # Suggest a boundary, never silently expand the requested indexing scope.
    for path in (cwd, *cwd.parents):
        if path == path.parent or path == Path.home().resolve():
            break
        if any(
            (path / marker).exists()
            for marker in (".git", "pyproject.toml", "DESCRIPTION")
        ):
            return path
    return cwd


def discover(cwd, *, listing=False, readonly=False):
    folder = directory()
    paths = sorted(folder.glob("map-*.sqlite"))
    paths.extend(
        sorted(
            p
            for p in folder.parent.glob("*.sqlite")
            if re.fullmatch(r"[a-f0-9]{64}", p.stem)
        )
    )
    maps, diagnostics = [], []
    for path in paths:
        name = path.stem[4:] if path.parent == folder else None
        try:
            if name is not None:
                named(name)
            if path.is_file() and not path.is_symlink() and path.stat().st_size == 0:
                continue  # Initial build rolled back.
            projects, versions = membership(path, listing, readonly=readonly)
            roots = list(projects)
        except (Failure, OSError, sqlite3.Error) as exc:
            reason = f"Cannot read {path}. Inspect the map or select --workspace or --db explicitly."
            if not listing:
                if isinstance(exc, Failure):
                    raise Failure(exc.status, reason) from exc
                raise Failure("error", reason) from exc
            diagnostics.append(dict(reason=reason))
            continue
        current = any(cwd.is_relative_to(root) for root in roots)
        if listing or current:
            maps.append(
                dict(
                    name=name,
                    roots=roots,
                    project_ids=projects,
                    projects=versions,
                    db=str(path),
                    current=current,
                )
            )
    return maps, diagnostics


def select(root, projects=(), *, readonly=False):
    maps, _ = discover(root, readonly=readonly)
    if projects:
        roots = {root, *(p.expanduser().resolve() for p in projects)}
        maps = [m for m in maps if set(map(Path, m["roots"])) == roots]
    if len(maps) > 1:
        raise Failure(
            "ambiguous_workspace",
            "Choose --workspace NAME or --db PATH before continuing",
            choices=[m["name"] or m["db"] for m in maps],
        )
    if maps:
        return Path(maps[0]["db"]), maps[0]["name"], True
    return directory().parent / (member_id(root) + ".sqlite"), None, False


def list_maps():
    cwd = Path.cwd().resolve()
    maps, diagnostics = discover(cwd, listing=True)
    messages = [d["reason"] for d in diagnostics]
    for item in maps:
        label = item["name"] or item["db"]
        messages.append(
            ("* " if item["current"] else "  ")
            + label
            + "  "
            + ", ".join(f"{path} [{pid}]" for path, pid in item["project_ids"].items())
        )
        messages.extend(git_versions.labels(item["projects"]))
    project = project_hint(cwd)
    active = {
        r for m in maps if m["current"] for r in m["roots"] if cwd.is_relative_to(r)
    }
    if len(active) == 1:
        project = Path(next(iter(active)))
    return dict(
        status="error" if diagnostics else "ok",
        diagnostics=diagnostics,
        project=str(project) if len(active) <= 1 else None,
        workspaces=maps,
        messages=messages
        or [f"Try syndesmos index . or syndesmos register research . in {project}"],
    )
