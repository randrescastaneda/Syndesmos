"""Project do2screen evidence onto ordered definitions without retaining text."""

import json
import tempfile
from graphlib import TopologicalSorter
from importlib.metadata import version
from pathlib import Path

from .model import Definition, Reference
from .sources import Failure
from .stata_analyzer import statements, unprefix


PROGRAM_GAP = "program definition excluded from ordered lineage"
STATEMENT_GAP = "statement excluded from ordered lineage"
PARTIAL_GAP = "partial do2screen coverage"
GAPS = (PROGRAM_GAP, STATEMENT_GAP, PARTIAL_GAP)


def tracer_version():
    try:
        installed = version("do2screen-py")
        if installed == "1.1.0":
            from do2screen import trace_files  # noqa: F401 - check the optional runtime
        return installed
    except (ImportError, OSError):
        return None


def order(files):
    try:
        data = json.loads(files["manifest.json"])
        if (
            not isinstance(data, dict)
            or set(data) != {"version", "files"}
            or type(data["version"]) is not int
            or data["version"] != 1
            or not isinstance(data["files"], list)
            or not data["files"]
            or not all(
                isinstance(p, str) and p in files and p.lower().endswith(".do")
                for p in data["files"]
            )
        ):
            raise ValueError
        return list(dict.fromkeys(data["files"]))
    except ValueError as exc:
        raise Failure(
            "parse_error", "Invalid Stata manifest or excluded input", file="manifest.json"
        ) from exc


def project(files, result, tmp):
    """Stage only simple effects and rewrite approved includes to generated names."""
    import stata_registry as registry

    paths = {p: tmp / f"part{i}.do" for i, p in enumerate(files) if p.lower().endswith(".do")}
    includes = {
        (s.owner.file, s.line): s.target for s in result.references if s.kind == "EXECUTES_FILE"
    }
    for file, path in paths.items():
        lines = []
        in_program = False
        for number, line in statements(files[file]):
            lines.append("")
            if not line:
                continue
            line = unprefix(line, registry)
            if not line:
                continue
            words = line.split()
            token = words[0]
            command = registry.canonical_command(token) if registry.is_command(token) else None
            if command == "program" and len(words) > 1 and words[1] not in ("drop", "list", "dir"):
                in_program = True
                result.warn(file, number, PROGRAM_GAP)
            if in_program:
                if command == "end":
                    in_program = False
                continue
            target = includes.get((file, number))
            if target in paths:
                lines[-1] = "do " + paths[target].name
                continue
            if (
                registry.is_command(token)
                and not registry.is_include(token)
                and not registry.is_prefix(token)
                and not any(x in line for x in (";", "///", "/*"))
                and (registry.variable_effect(token) != "none" or registry.command_role(token))
            ):
                lines[-1] = line
            else:
                result.warn(file, number, STATEMENT_GAP)
        path.write_text("\n".join(lines) + "\n", encoding="utf8")
    return paths


def collect(files, result):
    if "manifest.json" not in files or not any(p.lower().endswith(".do") for p in files):
        return
    ordered = order(files)
    if tracer_version() != "1.1.0" or "stata" in result.missing:
        result.missing.add("lineage")
        result.warn("manifest.json", None, "requires do2screen-py 1.1.0 and registry")
        return
    from do2screen import trace_files

    with tempfile.TemporaryDirectory() as tmp:
        paths = project(files, result, Path(tmp))
        sequence = [paths[name] for name in ordered]
        try:
            inventory = trace_files(sequence, "syndesmos_inventory")
            statements = {}
            dependencies = TopologicalSorter()
            for variable in inventory.variable_identities:
                trace = trace_files(sequence, variable.variable)
                # Include occurrence numbers are file visits, not statement order.
                previous = ()
                for event in trace.provenance_chunk.statements:
                    site = key(event.occurrence_sequence, event.range)
                    dependencies.add(site, *previous)
                    statements[site] = event
                    previous = (site,)
            ordered_sites = list(dependencies.static_order())
        except (ValueError, OSError, RuntimeError) as exc:
            raise Failure(
                "parse_error", "Cannot trace ordered Stata files", file="manifest.json"
            ) from exc
        if inventory.unresolved_blocks or inventory.project_diagnostics:
            result.warn("manifest.json", None, PARTIAL_GAP)
        versions = {}
        names = {path.name: name for name, path in paths.items()}
        for ordinal, site in enumerate(ordered_sites, 1):
            event = statements[site]
            file = names[Path(event.range.source).name]
            line = event.range.start_line
            for effect in event.effects:
                node = Definition("stata", file, effect.variable, line, "variable", ordinal)
                result.definitions.append(node)
                for item in event.inputs:
                    reason = item.status
                    parent = None
                    if item.definition is not None and item.status == "located":
                        parent = versions.get(
                            (item.variable, key(item.definition_occurrence, item.definition))
                        )
                        reason = "" if parent else "unresolved definition"
                    if item.dataset_boundary and not parent:
                        reason = "external after dataset boundary"
                    result.references.append(
                        Reference(
                            node,
                            item.variable,
                            line,
                            "DERIVES_FROM",
                            "project",
                            origin="declared",
                            target_kind="variable",
                            reason=reason,
                            version=parent,
                        )
                    )
                versions[effect.variable, key(event.occurrence_sequence, event.range)] = ordinal


def key(occurrence, location):
    return occurrence, location.start_line, location.start_column
