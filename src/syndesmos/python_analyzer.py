"""Extract syntax once, then link within the selected Python project."""

import ast
import symtable
import warnings
from collections import Counter
from dataclasses import dataclass, field

from .model import Definition, Reference
from .sources import Failure
from .search import summary

VERSION = "python-ast/12"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass
class Facts:
    definitions: list = field(default_factory=list)
    calls: list = field(default_factory=list)
    unresolved: list = field(default_factory=list)
    imports: dict = field(default_factory=dict)
    modules: dict = field(default_factory=dict)
    bound: list = field(default_factory=list)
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


def dotted(expr):
    parts = []
    while isinstance(expr, ast.Attribute):
        parts.append(expr.attr)
        expr = expr.value
    if isinstance(expr, ast.Name):
        return ".".join([expr.id, *reversed(parts)])
    return ""


def import_names(node):
    """Return the bound name, optional substitution and explicit module restriction."""
    if isinstance(node, ast.Import):
        for item in node.names:
            yield (
                item.asname or item.name.split(".")[0],
                [0, item.name] if item.asname else None,
                item.name,
            )
    elif isinstance(node, ast.ImportFrom):
        for item in node.names:
            path = ".".join(filter(None, [node.module, item.name]))
            yield item.asname or item.name, [node.level, path], None


def metadata(node, documentation):
    meta = {"documentation": "off"}
    if documentation == "hash":
        doc = ast.get_docstring(node, clean=False)
        meta = {"documentation": "missing"}
        if doc:
            literal = node.body[0].value
            meta = summary(doc, literal.lineno)
            if literal.lineno == literal.end_lineno and "doc_line" in meta:
                # Escaped newlines still belong to this one physical line.
                meta["doc_line"] = literal.lineno
            elif meta.get("doc_line", 0) > literal.lineno and (
                len(doc) > 32768 or doc.count("\n") != literal.end_lineno - literal.lineno
            ):
                meta = {"documentation": "filtered"}
    if isinstance(node, FUNCTIONS):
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
    return meta


class Body(ast.NodeVisitor):
    def __init__(self, facts, owner, function, scope, documentation):
        self.documentation = documentation
        self.facts = facts
        self.caller = owner
        args = function.args.posonlyargs + function.args.args
        self.receiver = None
        static = any(
            isinstance(d, ast.Name) and d.id == "staticmethod"
            for d in function.decorator_list
        )
        if (
            scope is not None
            and not static
            and "." in owner
            and args
            and args[0].arg in ("self", "cls")
        ):
            name = args[0].arg
            symbol = scope.lookup(name)
            if not symbol.is_assigned() and not symbol.is_imported():
                self.receiver = name
        self.start = function.lineno
        self.scope = scope
        self.local = {}

    def statements(self, body):
        # Only direct, unconditional imports become available to later statements.
        # Count bindings in all branches before accepting any of those imports.
        bindings = ModuleBindings()
        if any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in body):
            for node in body:
                bindings.visit(node)
                # A nested scope can replace the imported value before a call.
                for item in ast.walk(node):
                    if isinstance(item, ast.Nonlocal):
                        bindings.counts.update(item.names)
        for node in body:
            for name, binding, module in import_names(node):
                if (
                    bindings.counts[name] != 1
                    or name not in self.scope.get_identifiers()
                ):
                    continue
                symbol = self.scope.lookup(name)
                if (
                    symbol.is_local()
                    and symbol.is_imported()
                    and not symbol.is_parameter()
                    and not symbol.is_assigned()
                ):
                    self.local[name] = [
                        binding or [0, name],
                        [module] if module else None,
                    ]
            self.visit(node)

    def visit_TypeAlias(self, node):
        self.unsupported(node)

    def unsupported(self, node):
        self.facts.unresolved.append((self.caller, node.lineno, "unsupported scope"))

    def visit_FunctionDef(self, node):
        # A nested body has its own identity. Preserve leads without claiming
        # which enclosing binding is captured or whether the body runs.
        name = f"{self.caller}.<locals>.{node.name}"
        self.facts.unresolved.append(
            (self.caller, node.lineno, "nested function scope")
        )
        self.facts.definitions.append(
            (
                name,
                node.lineno,
                "function",
                node.end_lineno,
                metadata(node, self.documentation),
            )
        )
        for header in [*node.decorator_list, node.args, node.returns]:
            if header:
                for call in ast.walk(header):
                    if isinstance(call, ast.Call):
                        self.facts.unresolved.append(
                            (self.caller, call.lineno, "nested function header")
                        )
        nested = Body(self.facts, name, node, None, self.documentation)
        for statement in node.body:
            nested.visit(statement)

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_Lambda = unsupported
    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = unsupported

    def visit_AnnAssign(self, node):
        # Local annotations are never evaluated as function-body expressions.
        self.visit(node.target)
        if node.value:
            self.visit(node.value)

    def visit_Call(self, node):
        target = dotted(node.func) or "<dynamic>"
        spelling = target
        local = None
        reason = "dynamic dispatch"
        if target != "<dynamic>":
            name, _, attr = target.partition(".")
            if self.scope is None:
                reason = "nested function binding"
            elif name == self.receiver and attr and "." not in attr:
                target = self.caller.split(".")[0] + "." + attr
                reason = ""
            elif name not in self.scope.get_identifiers():
                # The compiler can rename private names in class scopes.
                reason = "unrecognized binding"
            else:
                symbol = self.scope.lookup(name)
                if name in self.local:
                    local = self.local[name]
                    reason = ""
                elif not symbol.is_global():
                    reason = "local binding"
                elif symbol.is_assigned() or symbol.is_imported():
                    reason = "global rebinding"
                else:
                    reason = ""
        self.facts.calls.append(
            (self.caller, self.start, target, node.lineno, reason, local, spelling)
        )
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
    facts.bound = list(bindings.counts)
    for node in tree.body:
        for name, binding, module_path in import_names(node):
            if module_path:
                facts.modules.setdefault(name, []).append(module_path)
            if binding:
                facts.imports[name] = binding
    for key, count in bindings.counts.items():
        # Repeated imports of sibling modules bind the same package.
        if (
            key == "*"
            or (
                (key in facts.imports or key in facts.modules)
                and module.lookup(key).is_assigned()
            )
            or (
                count > 1
                and (key in facts.imports or count != len(facts.modules.get(key, ())))
            )
        ):
            facts.unsafe.append(key)
    for node in tree.body:
        for item in ast.walk(node):
            if isinstance(item, ast.Attribute) and isinstance(
                item.ctx, (ast.Store, ast.Del)
            ):
                path = dotted(item)
                root, _, rest = path.partition(".")
                if isinstance(node, ast.ClassDef) and root in ("self", "cls"):
                    path = node.name + "." + rest
                if path:
                    facts.unsafe.append(path)
            if isinstance(item, ast.Global):
                facts.unsafe.extend(item.names)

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
            meta = metadata(node, documentation)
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
                visitor = Body(facts, name, node, scope, documentation)
                visitor.statements(node.body)

    visit(tree.body, module)
    return facts


def imported_target(file, target, binding, modules, parsed):
    """Choose a single imported object or method without loading its module."""
    _, dot, rest = target.partition(".")
    (level, path), permitted = binding
    pieces = path.split(".")
    if level:
        parents = file.split("/")[:-level]
        if not parents and (
            level != len(file.split("/")) or "__init__.py" not in parsed
        ):
            return file, target, "relative import outside package"
        pieces = parents + pieces
    # A from-import fixes the module prefix preceding the imported name.
    minimum = len(pieces) - 1
    if dot:
        pieces.extend(rest.split("."))
    choices = []
    for i in range(max(0 if level else 1, minimum, len(pieces) - 2), len(pieces)):
        prefix = ".".join(pieces[:i])
        for candidate in sorted(modules.get(prefix, ())):
            parent = parsed[candidate]
            # A package attribute can hide a submodule even if the import
            # names the submodule explicitly, as in import pkg.trace.
            dynamic = "*" in parent.unsafe or "__getattr__" in parent.bound
            if permitted is not None and prefix not in permitted:
                # Loading a submodule sets the package attribute. An
                # initializer that itself imports it can then overwrite it.
                if (dynamic or pieces[i] in parent.imports) and any(
                    m.startswith(prefix + ".") for m in permitted
                ):
                    return file, target, "ambiguous module"
                continue
            if len(pieces) - i == 1 or dynamic or pieces[i] in parent.bound:
                choices.append((candidate, ".".join(pieces[i:])))
    if len(choices) != 1:
        return (
            file,
            target,
            "ambiguous module" if choices else "external or missing module",
        )
    return *choices[0], ""


def destination(file, target, modules, parsed, local):
    """Follow explicit imports across files, keeping cycles and conflicts visible."""
    seen = set()
    while (file, target) not in seen:
        facts = parsed[file]
        root = target.partition(".")[0]
        if any(
            (local is None or "." in k)
            and (k == "*" or target == k or target.startswith(k + "."))
            for k in facts.unsafe
        ):
            return file, target, "ambiguous definition" if seen else "ambiguous binding"
        if local is not None:
            binding, local = local, None
        elif root in facts.imports or root in facts.modules:
            binding = (facts.imports.get(root, (0, root)), facts.modules.get(root))
        else:
            return file, target, ""
        seen.add((file, target))
        file, target, reason = imported_target(file, target, binding, modules, parsed)
        if reason:
            return file, target, reason
    return file, target, "cyclic import"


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
        for caller, start, lookup, line, reason, local, spelling in facts.calls:
            owner = definitions[file, caller, start]
            target_file, target = file, lookup
            # A possible imported name helps find a nested call, but never
            # establishes a link through an unexamined enclosing scope.
            if reason == "nested function binding":
                possible_file, possible_name, gap = destination(
                    file, lookup, modules, parsed, None
                )
                if not gap and (possible_file, possible_name) in by_name:
                    target = possible_name
            elif not reason:
                target_file, target, reason = destination(
                    file, lookup, modules, parsed, local
                )
            kind = by_name.get((target_file, target))
            if not reason and not kind:
                reason = (
                    "dynamic or missing attribute"
                    if "." in spelling
                    else "unresolved target"
                )
            result.references.append(
                Reference(
                    owner,
                    target
                    if not reason or reason == "nested function binding"
                    else spelling,
                    line,
                    target_kind=kind or "function",
                    reason=reason,
                    target_file=target_file,
                    spelling=spelling,
                )
            )
