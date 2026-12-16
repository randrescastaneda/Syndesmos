"""Portable lexical ranking. Never persist prose, defaults or source bodies."""

import json
import re

from .model import identity
from .sources import PRIVATE


def words(text):
    split = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return set(re.findall(r"[^\W_]+", split.casefold()))


def summary(text, line):
    # Only the first nonempty line. Reject values, links and credential-like prose.
    for offset, raw in enumerate(text[:512].splitlines()):
        if not raw.strip():
            continue
        if (
            PRIVATE.search(re.sub(r"[^\w]+", "-", raw))
            or re.search(r"(?i)\b(?:bearer|authorization)\b", raw)
            or not re.fullmatch(r"[\w .,?!()'-]{1,200}", raw)
            or any(c.isdigit() for c in raw)
        ):
            return {"documentation": "filtered"}
        return {
            "documentation": "attached",
            "doc_line": line + offset,
            "terms": sorted(
                identity(word) for word in words(raw) if 1 < len(word) <= 32
            ),
        }
    return {"documentation": "missing"}


def attached(symbol, lines):
    marker = "#'" if symbol.language == "r" else "///"
    start = symbol.line - 1
    if symbol.language == "r" and lines[start][: symbol.ordinal - 1].strip():
        return {"documentation": "missing"}
    while start and lines[start - 1].strip().startswith(marker):
        start -= 1
    if start == symbol.line - 1:
        return summary("", 0)
    text = lines[start].strip()[len(marker) :].strip().removeprefix("@title ")
    return summary(text, start + 1)


def rank(records, phrase):
    phrase = phrase.strip()
    terms = words(phrase)
    hashes = {t: identity(t) for t in terms}
    hits = []
    for row in records:
        record = row.copy()
        meta = json.loads(record.pop("metadata"))
        why = {}
        if phrase == record["name"]:
            why["exact"] = "name"
        elif phrase == record["qualified_name"]:
            why["exact"] = "qualified_name"
        fields = {
            "identifier": terms & words(record["name"]),
            "signature": terms & words(" ".join(meta.get("parameters", []))),
            "documentation": {
                t for t, h in hashes.items() if h in meta.get("terms", [])
            },
        }
        for key, found in fields.items():
            if found:
                why[key] = sorted(found)
        if not why:
            continue
        score = (
            10 * len(set.union(*fields.values()))
            + 3 * len(fields["identifier"])
            + len(fields["signature"])
        )
        meta.pop("terms", None)
        hits.append(dict(record, **meta, score=score, why=why))
    # Keep lexical scores comparable for phrases. Exactness takes priority
    # regardless of how many metadata fields contain the same words.
    tiers = {"name": 0, "qualified_name": 1, None: 2}
    hits.sort(
        key=lambda item: (
            tiers[item["why"].get("exact")],
            -item["score"],
            item["project_id"],
            item["file"],
            item["line"],
            item["name"],
            item["id"],
        )
    )
    return {
        "results": hits,
        "retrieval": "lexical",
        "expand": "Verify calls with context @ID. For Stata variables use graph @ID or trace NAME for the latest version.",
    }
