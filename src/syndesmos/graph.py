"""A bounded projection of stored sites. No renderer or external resources."""

import re
from collections import defaultdict

from .sources import Failure
from .store import SYMBOL, check_scope, lookup, rows, symbol_gaps


def project(db, members, names, flow, depth, limit, project_id, language):
    check_scope(members, project_id, language)
    if flow not in ("both", "upstream", "downstream") or len(names) > limit:
        raise Failure("usage", "Choose a direction and at most --limit starting names")
    scope = (project_id, project_id, language, language)
    where = "(? IS NULL OR d.member=?) AND (? IS NULL OR d.language=?)"
    nodes = {}
    truncated = False
    if names:
        for name in names:
            match = lookup(db, name, members, project_id, language, "definition", depth)
            if "definition" not in match:
                return dict(match, selector=name)
            item = match["definition"]
            nodes[item["id"]] = item
        frontier = list(nodes)
        for distance in range(depth):
            following = []
            for key in frontier:
                for direction, source, target in (
                    ("upstream", "target", "owner"),
                    ("downstream", "owner", "target"),
                ):
                    if flow not in ("both", direction):
                        continue
                    for row in db.execute(
                        SYMBOL
                        + f""" JOIN sites s ON s.{target}=d.id
                        WHERE s.{source}=? AND {where}
                        ORDER BY d.member,d.file,s.line,d.id""",
                        (key, *scope),
                    ):
                        if row["id"] in nodes:
                            continue
                        if len(nodes) == limit:
                            truncated = True
                            break
                        nodes[row["id"]] = dict(row, distance=distance + 1)
                        following.append(row["id"])
            frontier = following
            if not frontier:
                break
    else:
        files = rows(
            db,
            f"""SELECT d.member AS project_id,d.language,d.file,count(*) AS definitions
          FROM definitions d WHERE {where} GROUP BY d.member,d.language,d.file
          ORDER BY definitions DESC,d.member,d.file LIMIT ?""",
            *scope,
            limit + 1,
        )
        truncated = len(files) > limit
        nodes = {(r["project_id"], r["file"]): r for r in files[:limit]}

    def key(row, side):
        return row[side] if names else (row[side + "_member"], row[side + "_file"])

    # Include cycles and repeated sites between visible nodes, once per occurrence.
    ids = {k: f"n{i}" for i, k in enumerate(nodes)}
    grouped = {}
    unresolved = defaultdict(int)
    params = tuple(nodes) if names else ()
    selected = (
        "WHERE s.owner IN (" + ",".join("?" for _ in params) + ")" if names else ""
    )
    for row in db.execute(
        f"""SELECT s.owner,s.target,s.kind,s.origin,s.line,
             a.member AS owner_member,a.file AS owner_file,
             b.member AS target_member,b.file AS target_file
             FROM sites s JOIN definitions a ON a.id=s.owner
             LEFT JOIN definitions b ON b.id=s.target {selected} ORDER BY s.occurrence""",
        params,
    ):
        a, b = key(row, "owner"), key(row, "target")
        if a not in nodes:
            continue
        if row["target"] is None:
            unresolved[a] += 1
            continue
        if b not in nodes:
            continue
        group = (ids[a], ids[b], row["kind"], row["origin"])
        if group not in grouped and len(grouped) >= limit * 3:
            truncated = True
            continue
        edge = grouped.setdefault(
            group,
            dict(
                source=ids[a],
                target=ids[b],
                kind=row["kind"],
                origin=row["origin"],
                count=0,
                lines=[],
            ),
        )
        edge["count"] += 1
        if len(edge["lines"]) < 5:
            edge["lines"].append(row["line"])
    if not names:
        unresolved = {
            (member, file): count
            for member, file, count in db.execute(
                "SELECT member,file,count(*) FROM unresolved GROUP BY member,file"
            )
        }
    for k, node in nodes.items():
        # A repeated Stata statement can define several versions at the same line.
        if names and node["kind"] != "variable":
            unresolved[k] = len(symbol_gaps(db, node))
        node.update(node=ids[k], unresolved=unresolved.get(k, 0))
    return dict(
        nodes=list(nodes.values()),
        edges=list(grouped.values()),
        grouping="symbol" if names else "file",
        direction=flow,
        depth=depth,
        truncated=truncated,
        expand="Up to five site lines per edge. Increase --limit or depth, or inspect context and status.",
    )


def label(text):
    # Only literal text inside quoted labels. No HTML, directives, links or escapes.
    return re.sub(r"[^a-zA-Z0-9 _./:-]", lambda m: f"U{ord(m[0]):04X}", text[:160])


def mermaid(result):
    lines = ["flowchart LR", f"  %% snapshot {result['snapshot']}"]
    for node in result["nodes"]:
        title = node["project_id"][:8] + " " + node["file"]
        if "name" in node:
            title += f":{node['line']} {node['name']}"
        if node.get("version") is not None:
            title += f" v{node['version']}"
        if node["unresolved"]:
            title += f" unresolved {node['unresolved']}"
        lines.append(f'  {node["node"]}["{label(title)}"]')
    for edge in result["edges"]:
        meaning = f"{edge['origin']} {edge['kind']} x{edge['count']}"
        lines.append(f"  {edge['source']} -->|{label(meaning)}| {edge['target']}")
    warning = f"Workspace unresolved {result['counts']['unresolved']}"
    if result["missing"]:
        warning += " - partial coverage"
    if result["truncated"]:
        warning += " - truncated"
    lines.append(f'  coverage["{warning}"]')
    return "\n".join(lines)
