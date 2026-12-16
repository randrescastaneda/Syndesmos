"""Read literal targets declarations from parsed R expressions. Never source files."""

import re
from pathlib import PurePosixPath

from .model import Definition, Reference

QUOTING = {"quote", "expression", "substitute", "bquote", "alist"}


def arguments(tokens):
    """Split one complete call on its own commas, including nested R indexing."""
    if len(tokens) < 3 or tokens[1][2] != "'('" or tokens[-1][2] != "')'":
        return []
    parts = []
    start, depth = 2, 0
    for i in range(start, len(tokens) - 1):
        kind = tokens[i][2]
        if kind == "','" and not depth:
            parts.append(tokens[start:i])
            start = i + 1
        elif kind in ("'('", "'{'", "'['", "LBB"):
            depth += 2 if kind == "LBB" else 1
        elif kind in ("')'", "'}'", "']'"):
            depth -= 1
            if depth < 0:
                return []
    return [*parts, tokens[start:-1]] if not depth else []


def declarations(tokens, file, result, local):
    if (
        len(tokens) > 2
        and tokens[0][2] == "SYMBOL"
        and tokens[1][2] in ("LEFT_ASSIGN", "EQ_ASSIGN")
    ):
        tokens = tokens[2:]
    if tokens[0][2:] in (("SYMBOL_FUNCTION_CALL", "list"), ("SYMBOL_FUNCTION_CALL", "c")):
        expressions = arguments(tokens)
        if not expressions or tokens[0][3] in local:
            result.warn(file, tokens[0][0], "unsupported targets wrapper")
            return
    else:
        expressions = [tokens]
    for expr in expressions:
        if not expr:
            continue
        if len(expr) > 2 and expr[0][3] == "targets" and expr[1][2] == "NS_GET":
            expr = expr[2:]
        elif expr[0][3] == "tar_target" and "tar_target" in local:
            result.warn(file, expr[0][0], "local tar_target binding")
            continue
        if expr[0][2:] != ("SYMBOL_FUNCTION_CALL", "tar_target"):
            if any(t[2] == "SYMBOL_FUNCTION_CALL" for t in expr):
                result.warn(file, expr[0][0], "outside named R function")
            continue
        fields = {}
        positional = []
        for part in arguments(expr):
            if part and part[0][2] == "SYMBOL_SUB":
                key = part[0][3]
                if key in fields:
                    fields.clear()
                    positional.clear()
                    break
                fields[key] = part[2:]
            else:
                positional.append(part)
        for key in ("name", "command"):
            if key not in fields and positional:
                fields[key] = positional.pop(0)
        name, command = fields.get("name", []), fields.get("command", [])
        if (
            len(name) != 1
            or name[0][2] != "SYMBOL"
            or name[0][3] == "-"
            or not command
            or any(
                ":" in t[3]  # The R parser gives both function spellings an end position.
                or t[2] in ("LEFT_ASSIGN", "RIGHT_ASSIGN", "EQ_ASSIGN", "FOR", "'~'")
                or (t[2] == "SYMBOL_FUNCTION_CALL" and t[3] in QUOTING)
                for t in command
            )
        ):
            result.warn(file, expr[0][0], "unsupported targets declaration")
            continue
        owner = Definition("r", file, name[0][3], expr[0][0], "target", expr[0][1])
        result.definitions.append(owner)
        result.ends[owner] = expr[-1][0]
        if "pattern" in fields or positional:
            result.warn(file, owner.line, "unsupported targets pattern", owner.name)
        yield owner, command


def drivers(files, expressions):
    """Only literal top-level source paths already in the approved inventory."""
    if "_targets.R" not in files:
        return set()
    selected = {"_targets.R"}
    lines = files["_targets.R"].decode("utf8", "replace").splitlines()
    for file, tokens, _ in expressions:
        if (
            file != "_targets.R"
            or len(tokens) != 4
            or tokens[0][2:] != ("SYMBOL_FUNCTION_CALL", "source")
            or tokens[2][2] != "STR_CONST"
        ):
            continue
        line, col = tokens[2][:2]
        if line <= len(lines):
            match = re.match(
                r"""(['"])([a-zA-Z0-9_./ -]+)\1""", lines[line - 1].expandtabs(8)[col - 1 :]
            )
            if match:
                path = str(PurePosixPath(match[2]))
                if path in files:
                    selected.add(path)
    return selected


def dependencies(steps, result):
    names = {owner.name for owner, _ in steps}
    for owner, command in steps:
        for i, (line, _, kind, name) in enumerate(command):
            if kind != "SYMBOL" or name not in names:
                continue
            if i and command[i - 1][2] in ("'$'", "'@'", "NS_GET", "NS_GET_INT"):
                continue
            result.references.append(
                Reference(
                    owner, name, line, kind="DEPENDS_ON", scope="project", target_kind="target"
                )
            )
