"""Conservative, line-oriented Stata program and source-driver extraction."""

import re
from dataclasses import replace
from importlib.metadata import version
from pathlib import PurePosixPath

from .model import Analysis, Definition, Reference, identity


def registry_version():
    try:
        installed = version("stata-registry")
        if installed == "0.6.0":
            from stata_registry import is_command  # noqa: F401 - check the optional runtime
        return installed
    except (ImportError, OSError):
        return None


def statements(data):
    """Keep physical lines aligned for both the driver and lineage analyzers."""
    block = continued = False
    for number, raw in enumerate(data.decode("utf8", "replace").splitlines(), 1):
        line = raw.strip()
        if block:
            block = "*/" not in line
            yield number, ""
        elif line.startswith("/*"):
            block = "*/" not in line
            yield number, ""
        elif not line or line.startswith(("*", "//")):
            yield number, ""
        elif continued or "///" in line or "/*" in line or line.startswith("#"):
            continued = "///" in line
            block = "/*" in line and "*/" not in line
            yield number, None
        else:
            yield number, line


def unprefix(line, registry, *, program_calls=False):
    grouped = False
    while line:
        words = line.split(maxsplit=1)
        prefix = words[0].rstrip(":")
        if not registry.is_prefix(prefix):
            # Group handling may expose a local call, never a built-in file
            # driver, program declaration or change of program scope.
            if grouped and registry.is_command(words[0]):
                return None
            break
        line = words[1] if len(words) == 2 else ""
        if not program_calls:
            continue
        if words[0].endswith("::"):
            return None
        if registry.command_role(prefix) == "group_prefix":
            # Prefix arguments (for example the variable in "by region:")
            # are not program names. Accept only a simple literal group list.
            if grouped or words[0].endswith(":"):
                return None
            group = re.match(r"[A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)*\s*:\s*", line)
            if not group:
                return None
            grouped = True
            line = line[group.end() :]
        elif not words[0].endswith(":") and registry.category(prefix) != "prefix_control":
            return None
    return line


def collect(files, result, batch=None):
    sources = {p: b for p, b in files.items() if p.lower().endswith((".ado", ".do"))}
    if not sources:
        return
    if registry_version() != "0.6.0":
        result.missing.add("stata")
        result.warn(min(sources), None, "requires stata-registry 0.6.0")
        return
    parts = batch("stata", sources, extract) if batch else extract(sources)
    available = {identity(path): path for path in sources}
    for path in sources:
        facts = parts[path]
        result.definitions.extend(facts.definitions)
        result.ends.update(facts.ends)
        result.diagnostics.extend(facts.diagnostics)
        for ref in facts.references:
            if ref.kind == "EXECUTES_FILE":
                choices = {available[key] for key in (ref.target, ref.target_file) if key in available}
                if len(choices) != 1:
                    reason = (
                        "ambiguous source driver"
                        if choices
                        else "missing or excluded source driver"
                    )
                    result.warn(path, ref.line, reason, ref.owner.name)
                    continue
                ref = replace(ref, target=choices.pop(), target_file="")
            result.references.append(ref)


def extract(sources):
    import stata_registry as registry

    parts = {}
    for path, data in sources.items():
        result = parts[path] = Analysis()
        script = Definition("stata", path, path, 1, "file")
        result.definitions.append(script)
        result.ends[script] = max(1, len(data.splitlines()))
        owner = script
        for number, line in statements(data):
            if line is None:
                result.warn(path, number, "unsupported Stata continuation or directive")
                continue
            if not line:
                continue
            command_line = unprefix(line, registry, program_calls=True)
            if command_line is None:
                result.warn(path, number, "unsupported prefix arguments", owner.name)
                continue
            words = command_line.split()
            if not words:
                continue
            first = words.pop(0)
            # A local program may wrap another command. Record only its literal
            # name, never the options, quoted text or the wrapped statement.
            match = re.match(r"[A-Za-z_]\w*(?=$|[,:](?![,:]))", first)
            if not match:
                result.warn(path, number, "dynamic or unsupported command", owner.name)
                continue
            name = match[0]
            if not registry.is_command(name):
                result.references.append(
                    Reference(owner, name, number, scope="project", target_kind="program")
                )
                continue
            if name != first:
                result.warn(path, number, "unsupported built-in command syntax", owner.name)
                continue
            command = registry.canonical_command(first)
            if command == "program" and words:
                if words[0] in ("define", "def"):
                    words.pop(0)
                if words and words[0] not in {"drop", "list", "dir"}:
                    name = words[0].rstrip(",")
                    if re.fullmatch(r"[A-Za-z_]\w*", name):
                        owner = Definition("stata", path, name, number, "program")
                        result.definitions.append(owner)
                    else:
                        result.warn(path, number, "dynamic program name")
            elif command == "end":
                if owner != script:
                    result.ends[owner] = number
                owner = script
            elif registry.is_include(command):
                match = re.match(r'(?:"([^"]+)"|([^\s,]+))', " ".join(words))
                literal = (match[1] or match[2]).replace("\\", "/") if match else ""
                target = PurePosixPath(literal)
                if (
                    not target.name
                    or not literal
                    or re.search(r"[$\x60:]", literal)
                    or target.is_absolute()
                    or ".." in target.parts
                ):
                    result.warn(path, number, "dynamic or external source driver", owner.name)
                    continue
                if not target.suffix:
                    target = target.with_suffix(".do")
                local = PurePosixPath(path).parent / target
                # Either interpretation may match a newly added file. Only store
                # fingerprints until a path is in the approved inventory.
                result.references.append(
                    Reference(
                        owner,
                        identity(str(target)),
                        number,
                        "EXECUTES_FILE",
                        scope="project",
                        target_kind="file",
                        target_file=identity(str(local)),
                    )
                )
        if owner != script:
            result.warn(path, owner.line, "unterminated program")
    return parts
