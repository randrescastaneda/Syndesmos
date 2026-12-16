"""Parse R in a vanilla subprocess. Never load the indexed package."""

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import replace
from functools import lru_cache
from itertools import groupby
from pathlib import Path

from . import r_targets
from .model import Analysis, Definition, Reference
from .sources import Failure

# Protocol contains identifiers and token locations only. Never evaluate expressions.
PARSER = r"""
base_names <- ls(baseenv(), all.names=TRUE)
for (path in list.files(pattern="[.]R$")) {
  parsed <- tryCatch(parse(path, keep.source=TRUE, encoding="UTF-8"), error=function(e) NULL)
  if (is.null(parsed)) { cat(path,"error\n",sep="\t"); next }
  d <- utils::getParseData(parsed)
  if (is.null(d)) next
  ranges <- d
  d <- d[d$terminal & d$token != "COMMENT", ]
  matches <- d$token == "SYMBOL_FUNCTION_CALL" & d$text %in% base_names
  d$token[matches] <- "BASE_FUNCTION_CALL"
  for (i in seq_len(nrow(d))) {
    text <- d$text[i]
    if (text == "\\") text <- "function"
    if (text == "function") {
      end <- ranges[ranges$id == d$parent[i], ]
      text <- paste(end$line2, end$col2, sep=":")
    }
    if (!grepl("^[a-zA-Z0-9_.]+$|^[0-9]+:[0-9]+$", text)) text <- "-"
    cat(path, d$line1[i], d$col1[i], d$token[i], text, sep="\t")
    cat("\n")
  }
  for (loc in attr(parsed, "srcref")) {
    cat(path, loc[1], loc[5], "span", loc[3], loc[6], sep="\t")
    cat("\n")
  }
}
"""


@lru_cache
def runtime(executable, modified):
    if not executable:
        return None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            version = subprocess.check_output(
                [executable, "--vanilla", "-e", "cat(as.character(getRversion()))"],
                cwd=tmp,
                # getRversion is in base. Avoid starting graphics, stats and methods on every query.
                env={**os.environ, "R_DEFAULT_PACKAGES": "NULL"},
                timeout=10,
                stderr=subprocess.DEVNULL,
                text=True,
            )
        return "r-parse/11-" + version if version else None
    except (OSError, subprocess.SubprocessError):
        return None


def rscript():
    # Search absolute PATH entries only. A Windows lookup may otherwise use cwd.
    for directory in os.get_exec_path():
        path = Path(directory)
        if path.is_absolute():
            found = shutil.which(str(path / ("Rscript.exe" if os.name == "nt" else "Rscript")))
            if found:
                return found
    return None


def version():
    executable = rscript()
    return runtime(executable, Path(executable).stat().st_mtime_ns) if executable else None


def parse(files):
    tokens = {path: [] for path in files}
    base = {path: set() for path in files}
    names = {}
    with tempfile.TemporaryDirectory() as tmp:
        for i, (path, data) in enumerate(files.items()):
            name = f"{i}.R"
            names[name] = path
            (Path(tmp) / name).write_bytes(data)
        try:
            output = subprocess.check_output(
                # Pass our parser verbatim. Some Rscript launchers unescape -e arguments.
                [rscript(), "--vanilla", "-"],
                input=PARSER,
                cwd=tmp,
                env={**os.environ, "R_DEFAULT_PACKAGES": "NULL"},
                timeout=90,
                stderr=subprocess.DEVNULL,
                encoding="utf8",
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise Failure("parse_error", "R parser failed") from exc
    for row in output.splitlines():
        name, *items = row.split("\t")
        path = names[name]
        if items == ["error"]:
            raise Failure("parse_error", "Cannot parse R", file=path)
        line, col, kind, text, *rest = items
        if kind == "span":
            start, end = (int(line), int(col)), (int(text), int(rest[0]))
            yield path, [t for t in tokens[path] if start <= t[:2] <= end], base[path]
        else:
            if kind == "BASE_FUNCTION_CALL":
                base[path].add(text)
                kind = "SYMBOL_FUNCTION_CALL"
            tokens[path].append((int(line), int(col), kind, text))


def collect(files, result, batch=None):
    inputs = {p: data for p, data in files.items() if p.lower().endswith(".r")}
    if not inputs:
        return
    if not version():
        result.missing.add("r")
        result.warn(min(inputs), None, "Rscript unavailable")
        return
    description = files.get("DESCRIPTION", b"").decode("utf8", "replace")
    namespace = files.get("NAMESPACE", b"").decode("utf8", "replace")
    package = re.search(r"(?m)^Package:\s*([\w.]+)", description)
    imports, exports = {}, set()
    for directive, args in re.findall(
        r"(?m)^\s*(export|importFrom|import)\s*\(([^)]*)\)", namespace
    ):
        names = [n.strip(" \t\n\r'\"") for n in args.split(",")]
        if directive == "export":
            exports.update(names)
        elif directive == "import":
            result.imports.update(names)
        else:
            for name in names[1:]:
                imports.setdefault(name, set()).add(names[0])
    if package:
        result.packages[package[1]] = exports

        inputs = {p: data for p, data in inputs.items() if p.startswith("R/") or p == "_targets.R"}

    if "_targets.R" in inputs:
        # Source directives, declarations and shadowing span pipeline files.
        # Keep the existing full parse here instead of storing parsed expressions.
        expressions = list(parse(inputs))
        drivers = r_targets.drivers(inputs, expressions)
        pipeline = Analysis()
        syntax(expressions, pipeline, package, drivers)
        parts = [pipeline]
    else:
        saved = batch("r", inputs, extract) if batch else extract(inputs)
        parts = [saved[path] for path in sorted(inputs)]

    local = {d.name for part in parts for d in part.definitions if d.kind == "function"}
    for facts in parts:
        result.r_base_names.update(facts.r_base_names)
        result.definitions.extend(facts.definitions)
        result.metadata.update(facts.metadata)
        result.ends.update(facts.ends)
        result.diagnostics.extend(facts.diagnostics)
        for ref in facts.references:
            if ref.scope == "unbound":
                packages = () if ref.target in local else tuple(sorted(imports.get(ref.target, ())))
                use_imports = ref.target not in local and not packages and result.imports
                ref = replace(
                    ref,
                    scope="imports" if use_imports else "project",
                    package=packages[0] if len(packages) == 1 else "",
                    candidate_packages=packages,
                    reason=ref.reason or ("ambiguous import" if len(packages) > 1 else ""),
                )
            result.references.append(ref)


def extract(inputs):
    # The R helper emits all expressions for a file together, including
    # no expressions at all for empty or comment-only files.
    parts = {path: Analysis() for path in inputs}
    if inputs:
        for path, expressions in groupby(parse(inputs), key=lambda item: item[0]):
            syntax(expressions, parts[path])
    return parts


def syntax(expressions, result, package=None, drivers=()):
    functions = []
    declarations = []
    bindings = set()
    for file, tokens, names_in_base in expressions:
        result.r_base_names.update(names_in_base)
        if not tokens:
            continue
        if file in drivers and len(tokens) >= 3:
            if tokens[0][2] == "SYMBOL" and tokens[1][2] in ("LEFT_ASSIGN", "EQ_ASSIGN"):
                bindings.add(tokens[0][3])
            if tokens[-1][2] == "SYMBOL" and tokens[-2][2] == "RIGHT_ASSIGN":
                bindings.add(tokens[-1][3])
        if (
            len(tokens) < 3
            or tokens[0][2] != "SYMBOL"
            or tokens[1][2] not in ("LEFT_ASSIGN", "EQ_ASSIGN")
            or ":" not in tokens[2][3]
        ):
            if file in drivers:
                declarations.append((file, tokens))
            elif any(t[2] == "SYMBOL_FUNCTION_CALL" for t in tokens):
                result.warn(file, tokens[0][0], "outside named R function")
            continue
        if package and file == "_targets.R":
            result.warn(file, tokens[0][0], "pipeline function outside package R folder")
            continue
        if tokens[0][3] == "-":
            result.warn(file, tokens[0][0], "unsupported R identifier")
            continue
        definition = Definition("r", file, tokens[0][3], tokens[0][0], ordinal=tokens[0][1])
        result.definitions.append(definition)
        result.ends[definition] = int(tokens[2][3].split(":")[0])
        result.metadata[definition] = {"parameters": []}
        functions.append((definition, tokens))

    bindings.update(d.name for d, _ in functions)
    steps = [
        step
        for file, tokens in declarations
        for step in r_targets.declarations(tokens, file, result, bindings)
    ]
    r_targets.dependencies(steps, result)
    for owner, tokens in functions + steps:
        bound = set()
        quoted = 0
        callback_end = (0, 0)
        nested_end = (0, 0)
        for i, (line, col, kind, target) in enumerate(tokens):
            if kind == "'('" and (
                quoted
                or (
                    i
                    and tokens[i - 1][2] == "SYMBOL_FUNCTION_CALL"
                    and tokens[i - 1][3] in r_targets.QUOTING
                )
            ):
                quoted += 1
            elif quoted and kind == "')'":
                quoted -= 1
            if (line, col) <= nested_end:
                continue
            if i > 2 and ":" in target and tokens[i - 1][2] in ("LEFT_ASSIGN", "EQ_ASSIGN"):
                nested_end = tuple(map(int, target.split(":")))
                result.warn(owner.file, line, "nested named R function", owner.name)
                continue
            if i > 2 and ":" in target:
                callback_end = max(callback_end, tuple(map(int, target.split(":"))))
                result.warn(
                    owner.file,
                    line,
                    "anonymous callback grouped under enclosing function",
                    owner.name,
                )
            if not quoted and (line, col) > callback_end:
                if kind == "SYMBOL_FORMALS":
                    bound.add(target)
                    parameters = result.metadata[owner]["parameters"]
                    if target != "-" and len(parameters) < 32:
                        parameters.append(target)
                if i > 2 and kind in ("LEFT_ASSIGN", "EQ_ASSIGN") and tokens[i - 1][2] == "SYMBOL":
                    bound.add(tokens[i - 1][3])
            if kind != "SYMBOL_FUNCTION_CALL":
                continue
            scope = "project"
            packages = set()
            reason = ""
            if target == "-":
                reason = "unsupported R identifier"
            elif i >= 2 and tokens[i - 1][2] in ("NS_GET", "NS_GET_INT"):
                if tokens[i - 1][2] == "NS_GET_INT":
                    scope = "internal"
                packages.add(tokens[i - 2][3])
            elif (i and tokens[i - 1][2] in ("'$'", "'@'")) or target == "do.call":
                reason = "unsupported R dispatch"
            elif (line, col) <= callback_end:
                reason = "callback scope"
            elif target in bound:
                reason = "local binding"
            else:
                scope = "unbound"
            if quoted:
                reason = "quoted R expression"
            result.references.append(
                Reference(
                    owner,
                    target,
                    line,
                    scope=scope,
                    package=next(iter(packages)) if len(packages) == 1 else "",
                    candidate_packages=tuple(sorted(packages)),
                    reason=reason,
                )
            )
