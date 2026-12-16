"""Analyzer output and deterministic scoped resolution. No filesystem access."""

import json
from collections import defaultdict
from dataclasses import dataclass, field, replace
from hashlib import sha256


def identity(*parts):
    return sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class Definition:
    language: str
    file: str
    name: str
    line: int
    kind: str = "function"
    ordinal: int = 0


@dataclass(frozen=True)
class Reference:
    owner: Definition
    target: str
    line: int
    kind: str = "CALLS"
    scope: str = "file"
    package: str = ""
    origin: str = "static"
    reason: str = ""
    target_kind: str = "function"
    version: int | None = None
    target_file: str = ""
    spelling: str = ""
    candidate_packages: tuple[str, ...] = ()


@dataclass
class Analysis:
    definitions: list[Definition] = field(default_factory=list)
    references: list[Reference] = field(default_factory=list)
    diagnostics: list[dict] = field(default_factory=list)
    packages: dict[str, set[str]] = field(default_factory=dict)
    imports: set[str] = field(default_factory=set)
    r_base_names: set[str] = field(default_factory=set)
    metadata: dict = field(default_factory=dict)
    ends: dict = field(default_factory=dict)
    missing: set[str] = field(default_factory=set)

    def warn(self, file, line, reason, caller=None):
        self.diagnostics.append(dict(file=file, line=line, caller=caller, reason=reason))


def resolve(graph):
    """Yield source member, occurrence, optional destination and failure reason."""
    index = defaultdict(list)
    packages = defaultdict(list)
    for member, facts in graph.items():
        for package in facts.packages:
            packages[package].append(member)
        for d in facts.definitions:
            index[member, d.language, d.kind, d.name].append(d)

    for member, facts in graph.items():
        for ref in facts.references:
            reason = ref.reason
            destination = member
            if ref.scope == "imports" and not reason:
                available = [
                    package
                    for package in sorted(facts.imports)
                    if any(ref.target in graph[pid].packages[package] for pid in packages[package])
                ]
                if available:
                    ref = replace(ref, candidate_packages=tuple(available))
                if len(available) != 1 or len(packages[available[0]]) != 1:
                    reason = "ambiguous import" if available else "unresolved import"
                else:
                    destination = packages[available[0]][0]
            if ref.package and not reason:
                choices = packages[ref.package]
                if not choices:
                    reason = "external package"
                elif len(choices) > 1:
                    reason = "ambiguous package"
                else:
                    destination = choices[0]
                    if (
                        ref.scope != "internal"
                        and ref.target not in graph[destination].packages[ref.package]
                    ):
                        reason = "target not exported"
            candidates = index[destination, ref.owner.language, ref.target_kind, ref.target]
            if not ref.package and ref.scope == "file":
                candidates = [d for d in candidates if d.file == (ref.target_file or ref.owner.file)]
            if ref.version is not None:
                candidates = [d for d in candidates if d.ordinal == ref.version]
            if not reason and len(candidates) != 1:
                reason = "ambiguous target" if candidates else "unresolved target"
            # A familiar R name is only a hint after normal lookup fails.
            if ref.owner.language == "r" and ref.target in facts.r_base_names and (
                reason == "unresolved import"
                or (reason == "unresolved target" and not ref.package and ref.scope == "project")
                or (reason == "external package" and ref.package == "base")
            ):
                reason = "base R name"
            yield member, ref, None if reason else (destination, candidates[0]), reason
