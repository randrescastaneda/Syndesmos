"""Extract syntax once, then link within the selected Python project."""

import ast
import symtable
import warnings
from collections import Counter
from dataclasses import dataclass, field

from .model import Definition, Reference
from .sources import Failure
from .search import summary

VERSION = "python-ast/6"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass
class Facts:
    definitions: list = field(default_factory=list)
    calls: list = field(default_factory=list)
    unresolved: list = field(default_factory=list)
    imports: dict = field(default_factory=dict)
    unsafe: list = field(default_factory=list)


class ModuleBindings(ast.NodeVisitor):
    """Count bindings of candidate names without crossing a lexical scope."""

    def __init__(self):
        self.counts = Counter()

    def bind(self, name):
        if name:
            self.counts[name] += 1

    def visit_Import(self, node):
        for item in node.names:
            self.bind(item.asname or item.name.split(".")[0])

    visit_ImportFrom = visit_Import

    def visit_FunctionDef(self, node):
        self.bind(node.name)

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        pass

    def visit_comprehension(self, node):
        # The iteration target belongs to the comprehension, not the module.
        self.visit(node.iter)
        for condition in node.ifs:
            self.visit(condition)

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.bind(node.id)

    def visit_AnnAssign(self, node):
        if node.value is not None:
            self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        self.bind(node.name)
        self.generic_visit(node)

    visit_MatchAs = visit_MatchStar = visit_ExceptHandler

    def visit_MatchMapping(self, node):
        self.bind(node.rest)
        self.generic_visit(node)


class Body(ast.NodeVisitor):
    def __init__(self, facts, owner, function, scope):
        self.facts = facts
        self.caller = owner
        args = function.args.posonlyargs + function.args.args
        self.receiver = None
        static = any(
            isinstance(d, ast.Name) and d.id == "staticmethod"
            for d in function.decorator_list
        )
        if not static and "." in owner and args and args[0].arg in ("self", "cls"):
            name = args[0].arg
            symbol = scope.lookup(name)
            if not symbol.is_assigned() and not symbol.is_imported():
                self.receiver = name
        self.start = function.lineno
        self.scope = scope

    def visit_TypeAlias(self, node):
        self.unsupported(node)

    def unsupported(self, node):
        self.facts.unresolved.append((self.caller, node.lineno, "unsupported scope"))

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = visit_Lambda = (
        unsupported
    )
    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = unsupported

    def visit_AnnAssign(self, node):
        # Local annotations are never evaluated as function-body expressions.
        self.visit(node.target)
        if node.value:
            self.visit(node.value)

    def visit_Call(self, node):
        parts = []
        expr = node.func
        while isinstance(expr, ast.Attribute):
            parts.append(expr.attr)
            expr = expr.value
        target, reason = "<dynamic>", "dynamic dispatch"
        if isinstance(expr, ast.Name):
            name = expr.id
            target = ".".join([name, *reversed(parts)])
            symbol = self.scope.lookup(name)
            if name == self.receiver and len(parts) == 1:
                if target not in self.facts.unsafe:
                    target = self.caller.split(".")[0] + "." + parts[0]
                    reason = ""
            elif not symbol.is_global():
                reason = "local binding"
            elif symbol.is_assigned() or symbol.is_imported():
                reason = "global rebinding"
            else:
                reason = ""
        self.facts.calls.append((self.caller, self.start, target, node.lineno, reason))
        self.generic_visit(node)


def analyze(path, data, documentation="hash"):
    try:
        # Do not let parser warnings echo lines from a private project.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(data, filename=path)
            # AST parsing alone permits e.g. a return outside a function.
            # Discard the code object without executing any project code.
            compile(tree, path, "exec", dont_inherit=True)
            module = symtable.symtable(data, path, "exec")
            return extract(tree, module, documentation)
    except RecursionError as error:
        raise Failure(
            "parse_error", "Python source too deeply nested", file=path
        ) from error
    except (SyntaxError, ValueError, OverflowError) as error:
        raise Failure(
            "parse_error",
            "Cannot parse Python",
            file=path,
            line=getattr(error, "lineno", None) or None,
        ) from error


def extract(tree, module, documentation):
    facts = Facts()
    bindings = ModuleBindings()
    bindings.visit(tree)
    facts.unsafe = [k for k, v in bindings.counts.items() if v > 1 or k == "*"]
    for item in ast.walk(tree):
        if (
            isinstance(item, ast.Attribute)
            and isinstance(item.ctx, (ast.Store, ast.Del))
            and isinstance(item.value, ast.Name)
        ):
            facts.unsafe.append(item.value.id + "." + item.attr)
        if isinstance(item, ast.Global):
            facts.unsafe.extend(item.names)
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for item in node.names:
                if isinstance(node, ast.Import):
                    root = item.name.split(".")[0]
                    facts.imports[item.asname or root] = [
                        0,
                        item.name if item.asname else root,
                    ]
                else:
                    path = ".".join(filter(None, [node.module, item.name]))
                    facts.imports[item.asname or item.name] = [node.level, path]

    def visit(body, table, prefix=""):
        scopes = {(s.get_name(), s.get_lineno()): s for s in table.get_children()}
        for node in body:
            if not isinstance(node, (*FUNCTIONS, ast.ClassDef)):
                for call in ast.walk(node):
                    if isinstance(call, ast.Call):
                        facts.unresolved.append(
                            (None, call.lineno, "outside function body")
                        )
                continue
            name = prefix + node.name
            scope = scopes.get((node.name, node.lineno))
            is_class = isinstance(node, ast.ClassDef)
            kind = "class" if is_class else "method" if prefix else "function"
            doc = ast.get_docstring(node, clean=False)
            meta = (
                summary(doc or "", node.body[0].lineno)
                if documentation == "hash"
                else {"documentation": "off"}
            )
            if not is_class:
                args = node.args
                meta["parameters"] = [
                    a.arg
                    for a in (
                        *args.posonlyargs,
                        *args.args,
                        args.vararg,
                        *args.kwonlyargs,
                        args.kwarg,
                    )
                    if a
                ][:32]
            facts.definitions.append((name, node.lineno, kind, node.end_lineno, meta))
            headers = [*node.decorator_list]
            if is_class:
                headers.extend([*node.bases, *node.keywords])
            else:
                headers.append(node.args)
                if node.returns:
                    headers.append(node.returns)
            for header in headers:
                for call in ast.walk(header):
                    if isinstance(call, ast.Call):
                        facts.unresolved.append(
                            (None, call.lineno, "outside function body")
                        )
            if scope is None or getattr(node, "type_params", None):
                facts.unresolved.append(
                    (name, node.lineno, "unsupported generic scope")
                )
            elif is_class:
                if prefix:
                    facts.unresolved.append((name, node.lineno, "nested class"))
                    continue
                bound = ModuleBindings()
                for statement in node.body:
                    bound.visit(statement)
                facts.unsafe.extend(
                    name + "." + k for k, v in bound.counts.items() if v > 1
                )
                visit(node.body, scope, name + ".")
            else:
                visitor = Body(facts, name, node, scope)
                for statement in node.body:
                    visitor.visit(statement)

    visit(tree.body, module)
    return facts


def collect(files, result, extract_file=None):
    modules = {}
    definitions = {}
    parsed = {}
    for file, data in files.items():
        if not file.endswith(".py"):
            continue
        facts = parsed[file] = (extract_file or analyze)(file, data)
        path = file[:-3].split("/")
        if path[-1] == "__init__":
            path.pop()
        modules.setdefault(".".join(path), set()).add(file)
        if path[:1] == ["src"]:
            modules.setdefault(".".join(path[1:]), set()).add(file)
        for name, line, kind, end, meta in facts.definitions:
            definition = Definition("python", file, name, line, kind)
            result.definitions.append(definition)
            result.metadata[definition] = meta
            result.ends[definition] = end
            definitions[file, name, line] = definition
        for caller, line, reason in facts.unresolved:
            result.warn(file, line, reason, caller)

    by_name = {(d.file, d.name): d.kind for d in definitions.values()}
    for file, facts in parsed.items():
        for caller, start, spelling, line, reason in facts.calls:
            owner = definitions[file, caller, start]
            root, dot, rest = spelling.partition(".")
            target, destination = spelling, file
            if not reason and any(k in facts.unsafe for k in (root, spelling, "*")):
                reason = "ambiguous binding"
            if not reason and root in facts.imports:
                level, path = facts.imports[root]
                pieces = path.split(".") + (rest.split(".") if dot else [])
                if level:
                    parents = file.split("/")[:-level]
                    if not parents and (
                        level != len(file.split("/")) or "__init__.py" not in parsed
                    ):
                        reason = "relative import outside package"
                    pieces = parents + pieces
                choices = [
                    (p, ".".join(pieces[i:]))
                    for i in range(0 if level else 1, len(pieces))
                    for p in sorted(modules.get(".".join(pieces[:i]), ()))
                    if len(pieces) - i <= 2
                ]
                # An initializer is a competing owner only if it actually binds this name.
                choices = [
                    (p, n)
                    for p, n in choices
                    if "." not in n or (p, n.split(".")[0]) in by_name
                ]
                if len(choices) == 1:
                    destination, target = choices[0]
                elif not reason:
                    reason = (
                        "ambiguous module" if choices else "external or missing module"
                    )
            unsafe = parsed[destination].unsafe
            if not reason and any(
                k in unsafe for k in ("*", target, target.split(".")[0])
            ):
                reason = "ambiguous definition"
            kind = by_name.get((destination, target))
            if not reason and not kind:
                reason = "dynamic or missing attribute" if dot else "unresolved target"
            result.references.append(
                Reference(
                    owner,
                    target if not reason else spelling,
                    line,
                    target_kind=kind or "function",
                    reason=reason,
                    target_file=destination,
                )
            )
