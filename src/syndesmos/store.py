"""A committed workspace snapshot is shared by the CLI, watchers and tools."""

import json
import os
import re
import sqlite3
from contextlib import closing
from dataclasses import astuple, asdict
from pathlib import Path
from functools import partial

from . import adapters, git_versions, lineage, search
from .file_facts import FileCache
from .model import identity, resolve
from .sources import Failure, fingerprint, validate

APPLICATION_ID = 0x53594E44
SCHEMA_VERSION = 1  # Public JSON envelope
DB_VERSION = 2
TABLES = {
    "snapshot": "root TEXT, digest TEXT, analyzer TEXT, id TEXT, workspace TEXT",
    "members": "id TEXT PRIMARY KEY, root TEXT UNIQUE, missing TEXT",
    "files": "member TEXT, file TEXT, hash TEXT",
    "definitions": """id TEXT PRIMARY KEY, member TEXT, language TEXT, file TEXT,
                      name TEXT, line INTEGER, kind TEXT, ordinal INTEGER""",
    "sites": """owner TEXT, target TEXT, spelling TEXT, line INTEGER, kind TEXT,
                origin TEXT, reason TEXT, package TEXT, occurrence INTEGER""",
    "unresolved": "member TEXT, file TEXT, caller TEXT, line INTEGER, reason TEXT",
}


def versions(db, config):
    current = adapters.versions(row[0] for row in db.execute("SELECT file FROM files"))
    current["documentation"] = config.get("documentation", "hash")
    return current


def member_id(path):
    return identity(os.path.normcase(str(path)))


def database_path(path):
    """Reserve the default filenames for maps containing the named project."""
    path = path.expanduser().absolute()
    resolved = path.resolve()
    expected = None
    # Check reserved paths even when explicitly selected with --db.
    if (
        path.parent.name == "workspaces"
        and path.parent.parent.name == ".syndesmos"
        and path.match("map-*.sqlite")
        and (resolved != path or path.is_symlink())
    ):
        raise Failure("invalid_path", "Refusing redirected workspace")
    if path.parent.name == ".syndesmos" and re.fullmatch(
        r"[a-f0-9]{64}\.sqlite", path.name
    ):
        directory = Path.home().resolve() / ".syndesmos"
        if path.parent.parent.resolve() == directory.parent:
            if resolved != directory / path.name or path.is_symlink():
                raise Failure(
                    "invalid_path",
                    "Refusing redirected default database. Choose --db outside the project",
                )
            expected = path.stem
    if resolved.exists() and (not resolved.is_file() or resolved.stat().st_nlink > 1):
        raise Failure("invalid_path", "Use a regular database file without hard links")
    return resolved, expected


def inventory(roots, ingest=None):
    hashes = {}
    for root in roots:
        if not root.is_dir() or root.resolve() != root:
            raise Failure("stale", "Project directory missing or redirected")
        pid = member_id(root)
        hashes[pid] = fingerprint(root, ingest(pid)) if ingest else fingerprint(root)
    return identity(hashes)


def refresh(db, roots, previous=None, documentation=None):
    hashes = []
    files = {member_id(root): {} for root in roots}

    def ingest(pid):
        def add(path, data, digest):
            files[pid][path] = data
            hashes.append((pid, path, digest))

        return add

    checkouts = git_versions.capture(roots)
    digest = inventory(roots, ingest)
    config = adapters.versions(path for _, path, _ in hashes)
    prior = json.loads(previous["analyzer"]) if previous else {}
    documentation = documentation or prior.get("documentation", "hash")
    config["documentation"] = documentation
    if previous and previous["digest"] == digest and prior == config:
        verify_inputs(db, roots, digest, config, checkouts)
        return
    if prior.get("python") != config["python"]:
        db.execute("DROP TABLE IF EXISTS details")
    db.execute(
        "CREATE TABLE IF NOT EXISTS details (id TEXT PRIMARY KEY, qualified_name TEXT, end_line INTEGER, metadata TEXT)"
    )
    db.execute("DELETE FROM details")
    # Secondary names for unresolved calls only. Never populate sites.target
    # with a guess, as that column drives impact, callers and graph edges.
    db.execute(
        "CREATE TABLE IF NOT EXISTS candidate_names (occurrence INTEGER PRIMARY KEY, name TEXT)"
    )
    db.execute("DELETE FROM candidate_names")
    db.execute("""CREATE TABLE IF NOT EXISTS r_candidates (
        occurrence INTEGER, member TEXT, PRIMARY KEY(occurrence, member))""")
    db.execute("DELETE FROM r_candidates")
    for table in TABLES:
        db.execute(f"DELETE FROM {table}")
    db.executemany("INSERT INTO files VALUES (?, ?, ?)", hashes)
    workspace = identity(sorted(files))
    snapshot = identity(workspace, digest, config, DB_VERSION)

    # Persist extraction only. Even an unchanged caller can gain or lose a target.
    db.execute("""CREATE TABLE IF NOT EXISTS python_facts (
        member TEXT, file TEXT, fingerprint TEXT, payload TEXT, PRIMARY KEY(member,file))""")
    keys = {
        (pid, path): identity(pid, path, digest, config["python"], config["summary"], documentation)
        for pid, path, digest in hashes
        if path.endswith(".py")
    }
    prior_keys = {
        (pid, path): key
        for pid, path, key in db.execute(
            "SELECT member,file,fingerprint FROM python_facts"
        )
    }
    db.executemany(
        "DELETE FROM python_facts WHERE member=? AND file=?",
        prior_keys.keys() - keys.keys(),
    )

    def extract(member, path, data):
        key = keys[member, path]
        if (member, path) in prior_keys:
            raw = db.execute(
                "SELECT payload FROM python_facts WHERE member=? AND file=?",
                (member, path),
            ).fetchone()[0]
            if isinstance(raw, str) and prior_keys[member, path] == identity(key, raw):
                return adapters.python_analyzer.Facts(**json.loads(raw))
        facts = adapters.python_analyzer.analyze(path, data, documentation)
        raw = json.dumps(asdict(facts), separators=(",", ":"))
        db.execute(
            "INSERT OR REPLACE INTO python_facts VALUES (?,?,?,?)",
            (member, path, identity(key, raw), raw),
        )
        return facts

    reusable = {"r", "stata"}.intersection(config.keys() | prior.keys())
    cache = FileCache(db, hashes, config) if reusable else None
    graph = {}
    for pid, data in files.items():
        batch = partial(cache.batch, pid) if cache else None
        graph[pid] = adapters.analyze(data, partial(extract, pid), batch)
    if cache:
        cache.prune()
    ids = {}
    for root in roots:
        pid = member_id(root)
        facts = graph[pid]
        db.execute(
            "INSERT INTO members VALUES (?, ?, ?)",
            (pid, str(root), json.dumps(sorted(facts.missing))),
        )
        lines = {}
        for symbol in facts.definitions:
            definition = astuple(symbol)
            key = identity(snapshot, pid, definition)
            ids[pid, symbol] = key
            if symbol.language == "python":
                prefix = symbol.file[:-3].removesuffix("/__init__").replace("/", ".")
            elif symbol.language == "r":
                prefix = next(iter(facts.packages), symbol.file)
            else:
                prefix = symbol.file
            meta = facts.metadata.get(symbol, {})
            if (
                documentation == "hash"
                and symbol.kind in ("function", "program")
                and symbol.language != "python"
            ):
                if symbol.file not in lines:
                    text = files[pid][symbol.file].decode("utf8", "replace")
                    # A form feed in an R comment is not a new source line.
                    lines[symbol.file] = (
                        re.split(r"\r\n?|\n", text)
                        if symbol.language == "r" else text.splitlines()
                    )
                meta.update(search.attached(symbol, lines[symbol.file]))
            meta.setdefault(
                "documentation", "off" if documentation == "off" else "missing"
            )
            db.execute(
                "INSERT INTO details VALUES (?,?,?,?)",
                (
                    key,
                    symbol.file
                    if symbol.kind == "file"
                    else prefix + "." + symbol.name,
                    facts.ends.get(symbol, symbol.line),
                    json.dumps(meta),
                ),
            )
            db.execute(
                "INSERT INTO definitions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (key, pid, *definition),
            )
        for item in facts.diagnostics:
            db.execute(
                "INSERT INTO unresolved VALUES (?, ?, ?, ?, ?)",
                (pid, item["file"], item["caller"], item["line"], item["reason"]),
            )

    for ordinal, (pid, ref, target, reason) in enumerate(resolve(graph)):
        db.execute(
            "INSERT INTO sites VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                ids[pid, ref.owner],
                ids.get(target),
                ref.spelling or ref.target,
                ref.line,
                ref.kind,
                ref.origin,
                reason,
                ref.package,
                ordinal,
            ),
        )
        if reason:
            if ref.candidate_packages:
                db.executemany(
                    "INSERT INTO r_candidates VALUES (?, ?)",
                    (
                        (ordinal, peer)
                        for peer, facts in graph.items()
                        if any(pkg in facts.packages for pkg in ref.candidate_packages)
                    ),
                )
            if ref.spelling and ref.spelling != ref.target:
                db.execute(
                    "INSERT INTO candidate_names VALUES (?, ?)", (ordinal, ref.target)
                )
            db.execute(
                "INSERT INTO unresolved VALUES (?, ?, ?, ?, ?)",
                (pid, ref.owner.file, ref.owner.name, ref.line, reason),
            )
    db.execute(
        "INSERT INTO snapshot VALUES (?, ?, ?, ?, ?)",
        (str(roots[0]), digest, json.dumps(config), snapshot, workspace),
    )
    verify_inputs(db, roots, digest, config, checkouts)


def verify_inputs(db, roots, digest, config, checkouts):
    git_versions.save(db, roots, checkouts, member_id)
    if digest != inventory(roots) or versions(db, config) != config:
        raise Failure(
            "stale", "Sources or analyzers changed during indexing. Retry index"
        )


def rows(db, query, *params):
    return [dict(row) for row in db.execute(query, params)]


def check_scope(members, project_id, language):
    if project_id and project_id not in members:
        raise Failure("invalid_project", "Choose a project ID from status")
    if language and language not in adapters.LANGUAGES:
        raise Failure("unsupported_language", "Unknown analyzer")


SYMBOL = """SELECT d.id, d.member AS project_id, d.language, d.file, d.line,
            d.name, d.kind, CASE WHEN d.kind='variable' THEN d.ordinal END AS version,
            m.qualified_name, m.end_line
            FROM definitions d JOIN details m ON m.id=d.id"""


def lookup(db, name, members, project_id, language, direction, depth):
    check_scope(members, project_id, language)
    missing = set().union(
        *(v for k, v in members.items() if not project_id or k == project_id)
    )
    by_id = name.startswith("@")
    column = "d.id" if by_id else "d.name"
    matches = rows(
        db,
        SYMBOL
        + f"""
        WHERE {column}=? AND (d.kind!='variable' OR ? ) AND (? IS NULL OR member=?)
        AND (? IS NULL OR language=?) ORDER BY file,line,member,d.id""",
        name[1:] if by_id else name,
        direction == "definition",
        project_id,
        project_id,
        language,
        language,
    )
    if not matches:
        return {
            "status": "unavailable"
            if language in missing or (missing & adapters.LANGUAGES and not language)
            else "unknown"
        }
    if len(matches) > 1:
        return {"status": "ambiguous", "matches": matches}
    definition = matches[0]
    if direction == "definition":
        return {"definition": definition}
    if direction == "context":
        return context(db, definition, depth)
    result = {
        "definition": definition,
        **relationships(db, definition, direction, depth, len(members) == 1),
    }
    if direction in ("callers", "impact"):
        key, count = "uncertain_callers", uncertain_callers(db, definition, count=True)
    else:
        key, count = "diagnostics", symbol_gaps(db, definition, count=True)
    if count:
        result["relevant_gaps"] = {key: count}
    return result


def relationships(db, definition, direction, depth, single=False):
    if direction == "impact":
        return impact(db, definition["id"], depth)
    if direction == "callees":
        return {
            "callees": rows(
                db,
                """
            SELECT d.name AS caller, s.spelling AS target, d.file, s.line, s.origin,
                   t.member AS project_id, t.file AS target_file, t.line AS target_line,
                   s.reason, s.package, s.kind
            FROM sites s JOIN definitions d ON d.id=s.owner
            LEFT JOIN definitions t ON t.id=s.target
            WHERE s.owner=? AND s.kind IN ('CALLS','EXECUTES_FILE') ORDER BY s.line, s.spelling, s.occurrence
        """,
                definition["id"],
            )
        }
    sites = rows(
        db,
        """
        SELECT d.name AS caller, s.spelling AS target, d.file, s.line, s.origin,
               d.member AS project_id, d.language FROM sites s JOIN definitions d ON s.owner=d.id
        WHERE s.target=? AND s.kind='CALLS'
        ORDER BY d.file, s.line, d.name, d.member, s.occurrence""",
        definition["id"],
    )
    if single and definition["language"] == "python":
        for site in sites:
            del site["project_id"], site["language"]
    return {"callers": sites}


def open_snapshot(db, building, expected=None):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    app_id = db.execute("PRAGMA application_id").fetchone()[0]
    if (
        not version
        and not app_id
        and not db.execute("SELECT 1 FROM sqlite_master").fetchone()
    ):
        if not building:
            raise Failure("missing", "No completed snapshot. Run index")
        for table, columns in TABLES.items():
            db.execute(f"CREATE TABLE {table} ({columns})")
        db.execute("CREATE INDEX incoming ON sites(target, kind)")
        db.execute("CREATE INDEX outgoing ON sites(owner, kind)")
        db.execute("CREATE INDEX symbols ON definitions(name, member)")
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute(f"PRAGMA user_version={DB_VERSION}")
        return None
    if app_id != APPLICATION_ID or version != DB_VERSION:
        raise Failure("incompatible", "Unsupported database. Choose a new database")

    snapshots = db.execute("SELECT * FROM snapshot LIMIT 2").fetchall()
    if (
        len(snapshots) != 1
        or not all(isinstance(value, str) and value for value in snapshots[0])
        or not Path(snapshots[0]["root"]).is_absolute()
        or "\0" in snapshots[0]["root"]
    ):
        raise Failure(
            "incompatible", "Invalid snapshot metadata. Choose a new database"
        )
    snapshot = snapshots[0]
    invalid = Failure(
        "incompatible", "Invalid workspace membership. Choose a new database"
    )
    roots = {}
    try:
        for pid, raw, missing in db.execute("SELECT id, root, missing FROM members"):
            if not isinstance(raw, str) or "\0" in raw:
                raise invalid
            path = Path(raw)
            unavailable = json.loads(missing)
            if (
                not path.is_absolute()
                or ".." in path.parts
                or pid != member_id(path)
                or not isinstance(unavailable, list)
                or not all(isinstance(item, str) for item in unavailable)
            ):
                raise invalid
            roots[path] = pid
        if (
            not roots
            or str(min(roots)) != snapshot["root"]
            or any(parent in roots for root in roots for parent in root.parents)
            or identity(sorted(roots.values())) != snapshot["workspace"]
            or identity(
                snapshot["workspace"],
                snapshot["digest"],
                json.loads(snapshot["analyzer"]),
                DB_VERSION,
            )
            != snapshot["id"]
        ):
            raise invalid
    except (TypeError, ValueError) as exc:
        raise invalid from exc
    if expected and expected not in roots.values():
        raise Failure(
            "root_mismatch",
            "Default database belongs to another project. Select a separate --db",
        )
    return snapshot


def file_hashes(db):
    return {
        (pid, path): digest for pid, path, digest in db.execute("SELECT * FROM files")
    }


def changes(before, after, analyzers_changed):
    counts = dict(added=0, removed=0, modified=0)
    files = []
    for key in sorted(before.keys() | after.keys()):
        if before.get(key) == after.get(key):
            continue
        change = (
            "added"
            if key not in before
            else "removed"
            if key not in after
            else "modified"
        )
        counts[change] += 1
        if len(files) < 50:
            files.append(dict(project_id=key[0], file=key[1], change=change))
    return dict(
        **counts,
        files=files,
        truncated=sum(counts.values()) > len(files),
        analyzers_changed=analyzers_changed,
    )


def preview_mode(path):
    # Avoid creating side files or recovering an active writer's journal.
    if any(Path(str(path) + suffix).exists() for suffix in ("-journal", "-wal")):
        raise Failure("conflict", "Close active map writers before preview")
    return "ro&immutable=1"


def run(
    database: Path,
    root: Path | None = None,
    name: str | None = None,
    *,
    projects=(),
    project_id=None,
    language=None,
    trace=None,
    scenario=None,
    reconcile=False,
    preview=False,
    documentation=None,
    write=None,
    names=(),
    flow="both",
    direction="callers",
    depth=3,
    page=(-1, 0),
):
    database, expected = database_path(database)
    building = root is not None
    if building:
        roots = sorted({p.expanduser().resolve() for p in (root, *projects)})
        for path in roots:
            validate(path, database)
            if any(parent in roots for parent in path.parents):
                raise Failure("invalid_path", "Project roots must be disjoint")
        database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    elif not database.is_file():
        raise Failure("missing", "Run index first")

    # SQLite needs write access to recover a journal left by a killed writer.
    # Query connections cannot create databases or issue SQL writes.
    mode = "rwc" if building else "rw"
    if preview:
        if building or reconcile or write:
            raise ValueError("Preview cannot modify a map")
        mode = preview_mode(database)
    with (
        closing(sqlite3.connect(database.as_uri() + "?mode=" + mode, uri=True)) as db,
        db,
    ):
        db.row_factory = sqlite3.Row
        if not building and not reconcile and not write:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN IMMEDIATE" if building or reconcile or write else "BEGIN")
        previous = open_snapshot(db, building, expected)
        stored = [Path(r[0]) for r in db.execute("SELECT root FROM members")]
        if reconcile:
            if not stored:
                raise Failure("missing", "Run index first")
            for path in stored:
                if not path.is_dir() or path.resolve() != path:
                    raise Failure("stale", "Missing or redirected project")
                validate(path, database)
            roots = sorted(stored)
        if building or reconcile:
            if previous and sorted(stored) != roots:
                raise Failure(
                    "root_mismatch", "Use a separate database for each workspace"
                )
            if direction == "refresh":
                before = file_hashes(db)
            refresh(db, roots, previous, documentation)
            snapshot = open_snapshot(db, False, expected)
        else:
            snapshot = previous
            for path in stored:
                if not path.is_dir() or path.resolve() != path:
                    return stale(snapshot, db)
                validate(path, database)
            if (
                json.loads(snapshot["analyzer"])
                != versions(db, json.loads(snapshot["analyzer"]))
                or inventory(stored) != snapshot["digest"]
            ):
                return stale(snapshot, db)

        members = {
            r["id"]: json.loads(r["missing"])
            for r in db.execute("SELECT * FROM members")
        }
        analyzers = json.loads(snapshot["analyzer"])
        if "stata" in analyzers:
            # Include maps built before missing file order was surfaced.
            for (pid,) in db.execute(
                """SELECT member FROM files GROUP BY member
                   HAVING max(lower(file) LIKE '%.do') AND NOT max(file='manifest.json')"""
            ):
                members[pid].append("manifest.json")
        diagnostics = []
        # A bare run(db) reads the same workspace summary as a fresh index.
        workspace_summary = (
            building
            or reconcile
            or direction == "status"
            or (
                direction == "callers"
                and name is None
                and trace is None
                and write is None
            )
        )
        if workspace_summary:
            diagnostics = rows(
                db,
                """SELECT member AS project_id, file, line, caller, reason
                FROM unresolved ORDER BY file, line, caller, reason, member, rowid LIMIT ? OFFSET ?""",
                page[0],
                page[1] if direction == "status" else 0,
            )
        counts = {
            table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for table in ("files", "definitions", "unresolved")
        }
        counts["calls"] = db.execute(
            "SELECT count(*) FROM sites WHERE kind='CALLS' AND target IS NOT NULL"
        ).fetchone()[0]
        result = {
            "status": "ok",
            "digest": snapshot["digest"],
            "snapshot": snapshot["id"],
            "workspace": snapshot["workspace"],
            "analyzers": analyzers,
            "missing": sorted(set().union(*members.values())),
            "projects": [
                dict(row, missing=members[row["id"]])
                for row in git_versions.projects(db, compare=not (building or reconcile))
            ],
            "counts": counts,
            "diagnostics": diagnostics,
        }
        if workspace_summary:
            result["unresolved_by_reason"] = dict(
                db.execute(
                    "SELECT reason, count(*) FROM unresolved GROUP BY reason ORDER BY reason"
                )
            )
        if language and direction in ("context", "graph", "search", "symbols"):
            check_scope(members, project_id, language)
            selected = [
                v for k, v in members.items() if not project_id or k == project_id
            ]
            if (
                any(language in gaps for gaps in selected)
                and not db.execute(
                    "SELECT 1 FROM definitions WHERE language=? AND (? IS NULL OR member=?) LIMIT 1",
                    (language, project_id, project_id),
                ).fetchone()
            ):
                return dict(result, status="unavailable")
        if direction == "refresh":
            result["changes"] = changes(
                before, file_hashes(db), previous["analyzer"] != snapshot["analyzer"]
            )
        if write is not None:
            result.update(write(db, snapshot))
            if inventory(stored) != snapshot["digest"]:
                raise Failure("stale", "Workspace changed while recording evidence")
        elif direction == "graph":
            from .graph import project, mermaid

            result.update(
                project(
                    db, members, names, flow, depth, page[0] - 1, project_id, language
                )
            )
            if "nodes" in result:
                result["mermaid"] = mermaid(result)
        elif direction == "search":
            check_scope(members, project_id, language)
            records = rows(
                db,
                SYMBOL.replace("m.end_line", "m.end_line,m.metadata")
                + """
              WHERE (? IS NULL OR member=?) AND (? IS NULL OR language=?)
              ORDER BY member,file,line,d.id""",
                project_id,
                project_id,
                language,
                language,
            )
            result.update(search.rank(records, name))
        elif direction == "context" and name is None:
            check_scope(members, project_id, language)
            result.update(
                overview=rows(
                    db,
                    """SELECT member AS project_id,language,file,count(*) AS definitions,
                     count(*) OVER () AS total_groups
              FROM definitions WHERE (? IS NULL OR member=?) AND (? IS NULL OR language=?)
              GROUP BY member,language,file ORDER BY definitions DESC,member,file,language LIMIT ? OFFSET ?""",
                    project_id,
                    project_id,
                    language,
                    language,
                    *page,
                ),
                expand="Use symbols, then context NAME",
            )
            for group in result["overview"]:
                result["overview_total"] = group.pop("total_groups")
        elif direction == "symbols":
            check_scope(members, project_id, language)
            result["symbols"] = rows(
                db,
                SYMBOL
                + """ WHERE (? IS NULL OR member=?) AND (? IS NULL OR language=?)
                AND (? IS NULL OR d.name=? OR m.qualified_name=?)
                ORDER BY member, file, line, name, d.id LIMIT ? OFFSET ?""",
                project_id,
                project_id,
                language,
                language,
                name,
                name,
                name,
                *page,
            )
        elif direction in ("status", "refresh"):
            from .notes import history

            notes = history(db)
            if notes:
                result["needs_review"] = sum(
                    n["state"] == "needs_review" for n in notes.values()
                )
        elif direction in ("runs", "events"):
            from .observations import read

            result.update(read(db, snapshot, name, scenario))
        elif direction == "explain":
            from .notes import explain

            result.update(explain(db, name, project_id))
        elif name is not None:
            result.update(
                lookup(db, name, members, project_id, language, direction, depth)
            )
        if trace is not None:
            result.update(trace_variable(db, trace, members, project_id))
        return result


def stale(snapshot, db):
    return {
        "status": "stale",
        "projects": git_versions.projects(db),
        "digest": snapshot["digest"],
        "diagnostics": [{"reason": "Workspace or analyzer changed. Run index"}],
    }


def trace_variable(db, name, members, project_id):
    if project_id and project_id not in members:
        raise Failure("invalid_project", "Choose a project ID from status")
    candidates = rows(
        db,
        """SELECT id, member AS project_id, file, line FROM definitions
        WHERE kind='variable' AND name=? AND (? IS NULL OR member=?)
        ORDER BY member, ordinal DESC""",
        name,
        project_id,
        project_id,
    )
    if not candidates:
        unordered = any(
            "manifest.json" in v
            for k, v in members.items()
            if not project_id or k == project_id
        )
        if unordered:
            raise Failure(
                "unavailable",
                "Declare Stata file order in a root manifest.json before tracing",
            )
        unavailable = any(
            "lineage" in v
            for k, v in members.items()
            if not project_id or k == project_id
        )
        return {"status": "unavailable" if unavailable else "unknown"}
    if candidates[0]["project_id"] != candidates[-1]["project_id"]:
        return {"status": "ambiguous", "matches": candidates}
    evidence = rows(
        db,
        """
        WITH RECURSIVE chain(id) AS (
            SELECT ? UNION SELECT s.target FROM sites s JOIN chain c ON s.owner=c.id
            WHERE s.kind='DERIVES_FROM' AND s.target IS NOT NULL
        )
        SELECT d.name AS variable, d.member AS project_id, d.file, d.line, d.ordinal AS version, s.spelling AS input,
               t.ordinal AS input_version, s.origin, s.reason
        FROM chain c JOIN definitions d ON c.id=d.id
        LEFT JOIN sites s ON d.id=s.owner AND s.kind='DERIVES_FROM'
        LEFT JOIN definitions t ON t.id=s.target ORDER BY d.ordinal, s.occurrence
    """,
        candidates[0]["id"],
    )
    external = {
        s["input"] for s in evidence if (s["reason"] or "").startswith("external")
    }
    gaps = dict(
        db.execute(
            """SELECT reason, count(*) FROM unresolved
        WHERE member=? AND reason IN (?, ?, ?) GROUP BY reason ORDER BY reason""",
            (candidates[0]["project_id"], *lineage.GAPS),
        )
    )
    return {"lineage": evidence, "external": sorted(external), "lineage_gaps": gaps}


def impact(db, symbol, depth):
    """Breadth-first reverse calls. Keep one shortest witness per symbol."""
    seen = {symbol}
    frontier = [symbol]
    found = []
    for distance in range(1, depth + 1):
        following = []
        for parent in frontier:
            edges = db.execute(
                """
                SELECT d.id, d.member AS project_id, d.language, d.name, d.file,
                       s.line, s.origin, s.kind, s.spelling AS target, s.target AS target_id
                FROM sites s JOIN definitions d ON s.owner=d.id
                WHERE s.kind IN ('CALLS','EXECUTES_FILE','DEPENDS_ON') AND s.target=? ORDER BY d.file,s.line,d.name,d.id
            """,
                (parent,),
            )
            for edge in edges:
                if edge["id"] in seen:
                    continue
                if len(found) == 1000:
                    return {"impact": found, "truncated": True, "depth": depth}
                found.append(dict(edge, distance=distance))
                following.append(edge["id"])
                seen.add(edge["id"])
        frontier = following
        if not frontier:
            break
    return {"impact": found, "depth": depth}


def context(db, definition, depth):
    from .notes import explain

    meta = json.loads(
        db.execute(
            "SELECT metadata FROM details WHERE id=?", (definition["id"],)
        ).fetchone()[0]
    )
    meta.pop("terms", None)
    definition.update(meta)
    result = {"definition": definition}
    for direction in ("callers", "callees", "impact"):
        result.update(relationships(db, definition, direction, depth))
    # Unresolved calls have their own location in diagnostics.
    result["callees"] = [s for s in result["callees"] if not s["reason"]]
    # Keep project identity on the definition, omit repeated local IDs and empty fields.
    for key in ("impact", "callers", "callees"):
        result[key] = [
            {
                k: v
                for k, v in row.items()
                if v not in ("", None)
                and k not in ("id", "target_id")
                and not (k == "project_id" and v == definition["project_id"])
            }
            for row in result[key]
        ]
    result["tests"] = [
        {
            k: item[k]
            for k in ("file", "line", "name", "project_id", "distance")
            if k in item
        }
        for item in result["impact"]
        if Path(item["file"]).stem.startswith("test_")
        or Path(item["file"]).stem.endswith("_test")
    ]
    pid, name = definition["project_id"], definition["name"]
    result["uncertain_callers"] = uncertain_callers(db, definition)
    result["diagnostics"] = symbol_gaps(db, definition)
    result["intent"] = [
        {k: n[k] for k in ("id", "state", "stale")}
        for n in explain(db, name, pid).get("notes", [])
    ]
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'"
    ).fetchone():
        result["observations"] = rows(
            db,
            """SELECT e.run_id,r.coverage,count(*) AS events
          FROM events e JOIN runs r ON e.run_id=r.run_id WHERE e.symbol_id=?
          GROUP BY e.run_id ORDER BY e.run_id""",
            definition["id"],
        )
    return result


def uncertain_callers(db, definition, *, count=False):
    name = definition["name"]
    pid = definition["project_id"]
    source = """FROM sites s JOIN definitions d ON d.id=s.owner
        WHERE s.target IS NULL AND s.kind='CALLS' AND d.language=? """
    if definition["language"] == "r":
        if definition["kind"] != "function":
            return 0 if count else []
        # One unresolved occurrence can be a lead for several imported packages.
        source += """AND s.spelling=? AND (
            (s.package='' AND d.member=?) OR EXISTS (
            SELECT 1 FROM r_candidates c WHERE c.occurrence=s.occurrence AND c.member=?))"""
        params = ("r", name, pid, pid)
    else:
        source += """AND d.member=? AND (s.spelling=? OR EXISTS (
            SELECT 1 FROM candidate_names c WHERE c.occurrence=s.occurrence AND c.name=?))"""
        params = (definition["language"], pid, name, name)
    if count:
        return db.execute("SELECT count(*) " + source, params).fetchone()[0]
    return rows(
        db,
        """SELECT d.member AS project_id,d.file,s.line,d.name AS caller,s.reason,s.spelling AS target """
        + source
        + " ORDER BY d.file,s.line,d.member,s.occurrence",
        *params,
    )


def symbol_gaps(db, definition, *, count=False):
    source = """FROM unresolved
        WHERE member=? AND file=? AND (caller=? OR (? AND caller IS NULL))
        AND line BETWEEN ? AND ?"""
    params = (
        definition["project_id"],
        definition["file"],
        definition["name"],
        definition["kind"] == "file",
        definition["line"],
        definition["end_line"],
    )
    if count:
        return db.execute("SELECT count(*) " + source, params).fetchone()[0]
    return rows(
        db,
        "SELECT file,line,caller,reason " + source + " ORDER BY line,reason",
        *params,
    )
