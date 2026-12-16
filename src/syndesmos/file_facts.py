"""Reuse unbound file facts inside the map's refresh transaction."""

import json

from .model import Analysis, Definition, Reference, identity


def encode(facts):
    # Keep a narrow list of fields. Do not save parser output, literals or
    # workspace decisions. Owners are offsets in this file's definition list.
    indexes = {d: i for i, d in enumerate(facts.definitions)}
    definitions = [
        (
            d.name,
            d.line,
            d.kind,
            d.ordinal,
            facts.ends.get(d),
            facts.metadata.get(d, {}).get("parameters"),
        )
        for d in facts.definitions
    ]
    calls = [
        (
            indexes[r.owner],
            (r.target, r.target_file) if r.kind == "EXECUTES_FILE" else r.target,
            r.line,
            r.scope,
            r.package,
            r.reason,
            r.kind,
            r.target_kind,
        )
        for r in facts.references
    ]
    warnings = [(d["line"], d["reason"], d["caller"]) for d in facts.diagnostics]
    return json.dumps(
        (definitions, calls, warnings, sorted(facts.r_base_names)),
        separators=(",", ":"),
    )


def decode(raw, language, path):
    definitions, calls, warnings, base = json.loads(raw)
    result = Analysis(r_base_names=set(base))
    for name, line, kind, ordinal, end, parameters in definitions:
        owner = Definition(language, path, name, line, kind, ordinal)
        result.definitions.append(owner)
        if end is not None:
            result.ends[owner] = end
        if parameters is not None:
            result.metadata[owner] = {"parameters": parameters}
    for i, target, line, scope, package, reason, kind, target_kind in calls:
        target_file = ""
        if kind == "EXECUTES_FILE":
            target, target_file = target
        result.references.append(
            Reference(
                result.definitions[i],
                target,
                line,
                kind,
                scope,
                package,
                reason=reason,
                target_kind=target_kind,
                target_file=target_file,
                candidate_packages=(package,) if package else (),
            )
        )
    for line, reason, caller in warnings:
        result.warn(path, line, reason, caller)
    return result


class FileCache:
    def __init__(self, db, hashes, versions):
        self.db = db
        self.hashes = {(member, path): digest for member, path, digest in hashes}
        self.versions = versions
        db.execute("""CREATE TABLE IF NOT EXISTS file_facts (
            member TEXT, file TEXT, fingerprint TEXT, payload TEXT,
            PRIMARY KEY(member,file))""")
        # Prune even rows whose member or path cannot be decoded.
        self.unused = {row[0] for row in db.execute("SELECT rowid FROM file_facts")}

    def batch(self, member, language, inputs, extract):
        keys = {}
        ready = {}
        missing = {}
        for path, data in inputs.items():
            key = identity(
                member,
                path,
                self.hashes[member, path],
                language,
                self.versions[language],
            )
            keys[path] = key
            row = self.db.execute(
                """SELECT CAST(fingerprint AS BLOB), CAST(payload AS BLOB), rowid
                   FROM file_facts WHERE member=? AND file=?""",
                (member, path),
            ).fetchone()
            if row:
                self.unused.discard(row[2])
            if row and row[1]:
                try:
                    raw = row[1].decode("ascii")
                    if identity(key, raw).encode("ascii") == row[0]:
                        ready[path] = decode(raw, language, path)
                        continue
                except (TypeError, ValueError, IndexError, KeyError, RecursionError):
                    pass
            missing[path] = data
        if missing:
            for path, facts in extract(missing).items():
                raw = encode(facts)
                self.db.execute(
                    "INSERT OR REPLACE INTO file_facts VALUES (?,?,?,?)",
                    (member, path, identity(keys[path], raw), raw),
                )
                ready[path] = facts
        return ready

    def prune(self):
        self.db.executemany(
            "DELETE FROM file_facts WHERE rowid=?", ((row,) for row in self.unused)
        )
