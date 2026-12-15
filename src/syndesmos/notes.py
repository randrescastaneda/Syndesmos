"""Append-only proposals, explicit review and dependency-aware evidence checks."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .sources import SKIP, Failure, allowed


def now():
    return datetime.now(timezone.utc).isoformat()


def evidence_hash(db, member, root, file):
    """Use the verified index for sources. Hash explicit Markdown citations on demand."""
    indexed = db.execute(
        "SELECT hash FROM files WHERE member=? AND file=?", (member, file)
    ).fetchone()
    if indexed:
        return indexed[0]
    path = Path(file)
    if (
        path.suffix.lower() != ".md"
        or path.anchor
        or ":" in file
        or "\\" in file
        or path.as_posix() != file
        or not all(allowed(p) and p.lower() not in SKIP for p in path.parts)
    ):
        return None
    try:
        doc = root / path
        if doc.resolve() != doc or not doc.is_file() or doc.stat().st_size > 2_000_000:
            return None
        if any((p / "pyvenv.cfg").exists() for p in doc.parents if p.is_relative_to(root)):
            return None
        return hashlib.sha256(doc.read_bytes()).hexdigest()
    except (OSError, RuntimeError, ValueError):
        return None


def history(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='notes'").fetchone():
        return {}
    roots = {pid: Path(root) for pid, root in db.execute("SELECT id, root FROM members")}
    records = [dict(row) for row in db.execute("SELECT * FROM notes ORDER BY id")]
    replaced = {r["replaces"] for r in records if r["reviewer"]}
    items = {}
    hashes = {}
    # Dependencies can point only to earlier approved IDs. Evaluate once, in order.
    for note in records:
        pid = note["project_id"]
        note["origin"] = "interpretation"
        note["evidence"] = json.loads(note["evidence"])
        note["depends_on"] = json.loads(note["depends_on"])
        changed = []
        for file, digest in note["evidence"].items():
            if (pid, file) not in hashes:
                hashes[pid, file] = evidence_hash(db, pid, roots[pid], file)
            if hashes[pid, file] != digest:
                changed.append(file)
        note["changed_files"] = changed
        note["changed_dependencies"] = [
            i for i in note["depends_on"] if items[i]["state"] != "reviewed"
        ]
        note["stale"] = bool(changed or note["changed_dependencies"])
        if note["id"] in replaced:
            note["state"] = "superseded"
        elif not note["reviewer"]:
            note["state"] = "draft"
        else:
            note["state"] = "needs_review" if note["stale"] else "reviewed"
        items[note["id"]] = note
    return items


def explain(db, subject, project_id):
    if project_id and not db.execute("SELECT 1 FROM members WHERE id=?", (project_id,)).fetchone():
        raise Failure("invalid_project", "Choose a project ID from status")
    notes = [
        n
        for n in reversed(history(db).values())
        if n["subject"] == subject and (not project_id or n["project_id"] == project_id)
    ]
    return {"notes": notes} if notes else {"status": "unknown"}


def text(value, limit=128):
    if not value.strip() or len(value) > limit or not value.isprintable():
        raise Failure("invalid_note", "Use a non-empty single line within the length limit")
    return value.strip()


def propose(
    db,
    snapshot,
    *,
    subject,
    author,
    claim,
    kind="decision",
    author_type="agent",
    project_id=None,
    evidence=(),
    depends_on=(),
    replaces=None,
):
    roots = {pid: Path(root) for pid, root in db.execute("SELECT id, root FROM members")}
    if not project_id and len(roots) == 1:
        project_id = next(iter(roots))
    if project_id not in roots:
        raise Failure("invalid_project", "Specify --project-id from status")
    subject = text(subject)
    if not 1 <= len(evidence) + len(depends_on) <= 16:
        raise Failure("invalid_evidence", "Cite 1 to 16 files or reviewed decisions")
    records = history(db)
    prior = records.get(replaces)
    if replaces is not None and (
        not prior
        or prior["state"] not in ("reviewed", "needs_review")
        or prior["subject"] != subject
        or prior["project_id"] != project_id
    ):
        raise Failure("invalid_note", "Choose a current reviewed revision of this subject")
    dependencies = sorted(set(depends_on))
    if any(i not in records or records[i]["state"] != "reviewed" for i in dependencies):
        raise Failure("invalid_evidence", "Dependencies must be current reviewed notes")
    ancestors = set(dependencies)
    for i in reversed(records):
        if i in ancestors:
            ancestors.update(records[i]["depends_on"])
    if replaces in ancestors:
        raise Failure("invalid_evidence", "Replacement depends on the revision it supersedes")
    hashes = {}
    for file in evidence:
        digest = evidence_hash(db, project_id, roots[project_id], file)
        if not digest:
            raise Failure(
                "invalid_evidence", "Cite an indexed file or eligible relative Markdown path"
            )
        hashes[file] = digest
    db.execute("""CREATE TABLE IF NOT EXISTS notes (
         id INTEGER PRIMARY KEY, project_id TEXT NOT NULL, subject TEXT NOT NULL, kind TEXT,
         claim TEXT, author TEXT, author_type TEXT, created_at TEXT, snapshot TEXT,
         evidence TEXT, depends_on TEXT, replaces INTEGER, reviewer TEXT, reviewed_at TEXT,
         review_snapshot TEXT)""")
    cursor = db.execute(
        """INSERT INTO notes(project_id,subject,kind,claim,author,author_type,
            created_at,snapshot,evidence,depends_on,replaces) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            project_id,
            subject,
            kind,
            text(claim, 2000),
            text(author),
            author_type,
            now(),
            snapshot["id"],
            json.dumps(hashes, sort_keys=True),
            json.dumps(dependencies),
            replaces,
        ),
    )
    return {"note": history(db)[cursor.lastrowid]}


def review(db, snapshot, *, note_id, reviewer):
    records = history(db)
    note = records.get(note_id)
    if not note or note["state"] != "draft":
        raise Failure("invalid_note", "Choose an unreviewed draft")
    if note["stale"]:
        raise Failure("stale_evidence", "Propose a new draft referencing current evidence")
    if note["replaces"] and records[note["replaces"]]["state"] == "superseded":
        raise Failure("conflict", "Another revision was approved. Review the latest history")
    db.execute(
        "UPDATE notes SET reviewer=?, reviewed_at=?, review_snapshot=? WHERE id=?",
        (text(reviewer), now(), snapshot["id"], note_id),
    )
    return {"note": history(db)[note_id]}
