"""Portable lexical ranking. Never persist prose, defaults or source bodies."""

import json
import re

from .model import identity
from .sources import PRIVATE


def words(text):
    split = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return set(re.findall(r"[^\W_]+", split.casefold()))


VERSION = 3
# Bound both the backward search for a contiguous comment and the forward
# inspection of its opening lines. Never parse the tail of an oversized block.
BLOCK_LINES, BLOCK_CHARS = 256, 32768
UNSAFE = re.compile(
    r"\b(?:bearer|authorization|instructions?|prompts?|ignore|override|"
    r"disregard|execute|upload|download|exfiltrate|examples?|api key)\b"
    r"|^(?:please|run|send|print|delete|install|open|copy)\s"
    r"|\bwww\.|\b\w+\.(?:com|org|net|io)\b",
    re.I,
)


def summary(text, line, field="docstring", name=None):
    """Skip only empty headings. Never recover prose after unsafe content."""
    opening = text[:2048].split("\n", 12)
    for offset, raw in enumerate(opening):
        if len(text) > 2048 and offset == len(opening) - 1:
            return {"documentation": "filtered"}
        if offset >= 12 or len(raw) > 256:
            return {"documentation": "filtered"}
        raw = raw.strip()
        if field == "roxygen":
            tag = re.match(r"@(title|description|returns?)(?:\s+|$)", raw)
            if tag:
                raw = raw[tag.end() :].strip()
                if tag[1].startswith("return"):
                    raw = raw.removeprefix(f"[{name}] ").strip()
        raw = re.sub(r"(?i)^(?:summary|description|title):(?:\s+|$)", "", raw)
        if not raw:
            continue
        # Check warning words before removing any quoted code names.
        plain = raw.replace("`", "")
        if (
            PRIVATE.search(re.sub(r"[^\w]+", "-", plain))
            or UNSAFE.search(plain)
            or re.search(r"(?<!\w)'|'(?!\w)", plain)
        ):
            return {"documentation": "filtered"}
        raw = re.sub(r"(`{1,2})[A-Za-z_]\w*\1", " ", raw).strip()
        if not re.fullmatch(r"[\w .,?!()'-]{1,200}", raw) or any(
            c.isdigit() for c in raw
        ):
            return {"documentation": "filtered"}
        terms = sorted(identity(w) for w in words(raw) if 1 < len(w) <= 32)
        if not terms or len(terms) > 32:
            return {"documentation": "filtered"}
        return dict(
            documentation="attached",
            doc_field=field,
            doc_line=line + offset,
            terms=terms,
        )
    return {"documentation": "missing"}


def attached(symbol, lines):
    """Read only contiguous comments immediately above a declaration."""
    end = symbol.line - 1
    if not end:
        return {"documentation": "missing"}
    if len(lines[end - 1]) > BLOCK_CHARS:
        return {"documentation": "filtered"}
    if symbol.language == "r":
        # R reports display columns with tab stops every eight characters.
        prefix = lines[end][: min(symbol.ordinal - 1, BLOCK_CHARS)]
        if (
            symbol.ordinal > BLOCK_CHARS
            or prefix.expandtabs(8)[: symbol.ordinal - 1].strip()
        ):
            return {"documentation": "missing"}
        marker, field = "#'", "roxygen"
    else:
        field = "stata"
        previous = lines[end - 1].strip()
        if (
            previous.startswith("/*")
            and previous.endswith("*/")
            and not previous.startswith("/**")
        ):
            label = previous[2:-2].strip()
            if re.match(r"(?i)(?:title|description):\s+", label):
                return summary(label, end, field)
            return {"documentation": "missing"}
        if previous.endswith("*/"):
            marker = "*/"
        elif previous.startswith("///"):
            marker = "///"
        else:
            match = re.fullmatch(
                r"(?i)(?://|\*)\s*((?:title|description): .+)", previous
            )
            return (
                summary(match[1], end, field) if match else {"documentation": "missing"}
            )

    block = []
    size = 0
    for index in range(end - 1, -1, -1):
        size += len(lines[index])
        if size > BLOCK_CHARS:
            return {"documentation": "filtered"}
        raw = lines[index].strip()
        if marker != "*/" and not raw.startswith(marker):
            break
        if len(block) >= BLOCK_LINES:
            return {"documentation": "filtered"}
        if marker == "*/":
            raw = raw.removesuffix("*/") if index == end - 1 else raw
            if "*/" in raw or ("/*" in raw and not re.match(r"^/\*\*(?:\s|$)", raw)):
                return {"documentation": "missing"}
            block.append(raw.removeprefix("/**").lstrip("*").strip())
            if raw.startswith("/**"):
                break
        else:
            block.append(raw[len(marker) :].strip())
    else:
        if marker == "*/":
            return {"documentation": "missing"}
    return summary("\n".join(reversed(block)), end - len(block) + 1, field, symbol.name)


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
