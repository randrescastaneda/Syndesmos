"""Resolve direct calls only inside top-level Python function bodies."""

import ast
import symtable
import warnings
from collections import Counter
from dataclasses import dataclass, field

from .model import Definition, Reference
from .sources import Failure

VERSION = "python-ast/2"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass
class Facts:
    definitions: list[tuple[str, int]] = field(default_factory=list)
    calls: list[tuple[str, int, str, int]] = field(default_factory=list)
    unresolved: list[tuple[str | None, int, str]] = field(default_factory=list)


class ModuleBindings(ast.NodeVisitor):
    """Count bindings of candidate names without crossing a lexical scope."""

    def __init__(self, functions):
        self.counts = Counter({node.name: 0 for node in functions})

    def bind(self, name):
        if name in self.counts:
            self.counts[name] += 1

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
    def __init__(self, facts, names, function, scope):
        self.facts = facts
        self.names = names
        self.caller = function.name
        self.start = function.lineno
        self.scope = scope

    def visit_TypeAlias(self, node):
        self.unsupported(node)

    def unsupported(self, node):
        self.facts.unresolved.append((self.caller, node.lineno, "unsupported scope"))

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = visit_Lambda = unsupported
    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = unsupported

    def visit_AnnAssign(self, node):
        # Local annotations are never evaluated as function-body expressions.
        self.visit(node.target)
        if node.value:
            self.visit(node.value)

    def visit_Call(self, node):
        reason = "dynamic or qualified target"
        if isinstance(node.func, ast.Name):
            target = node.func.id
            symbol = self.scope.lookup(target)
            if not symbol.is_global():
                reason = "local binding"
            elif not self.names[target]:
                reason = "no same-module definition"
            elif self.names[target] > 1 or symbol.is_assigned() or symbol.is_imported():
                reason = "ambiguous definition"
            else:
                self.facts.calls.append((self.caller, self.start, target, node.lineno))
                reason = None
        if reason:
            self.facts.unresolved.append((self.caller, node.lineno, reason))
        self.generic_visit(node)


def analyze(path, data):
    try:
        # Do not let parser warnings echo lines from a private project.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(data, filename=path)
            # AST parsing alone permits e.g. a return outside a function.
            # Discard the code object without executing any project code.
            compile(tree, path, "exec", dont_inherit=True)
            module = symtable.symtable(data, path, "exec")
            return extract(tree, module)
    except RecursionError as error:
        raise Failure("parse_error", "Python source too deeply nested", file=path) from error
    except (SyntaxError, ValueError, OverflowError) as error:
        raise Failure(
            "parse_error",
            "Cannot parse Python",
            file=path,
            line=getattr(error, "lineno", None) or None,
        ) from error


def extract(tree, module):

    facts = Facts()
    functions = [node for node in tree.body if isinstance(node, FUNCTIONS)]
    facts.definitions = [(node.name, node.lineno) for node in functions]
    bindings = ModuleBindings(functions)
    bindings.visit(tree)
    names = bindings.counts
    for name in names:
        if module.lookup(name).is_imported():
            names[name] += 1

    scopes = {(s.get_name(), s.get_lineno()): s for s in module.get_children()}
    for node in tree.body:
        if isinstance(node, FUNCTIONS):
            headers = [*node.decorator_list, node.args]
            if node.returns:
                headers.append(node.returns)
            for header in headers:
                for call in ast.walk(header):
                    if isinstance(call, ast.Call):
                        facts.unresolved.append((None, call.lineno, "outside function body"))
            scope = scopes.get((node.name, node.lineno))
            if scope is None or getattr(node, "type_params", None):
                facts.unresolved.append((node.name, node.lineno, "unsupported generic scope"))
                continue
            visitor = Body(facts, names, node, scope)
            for statement in node.body:
                visitor.visit(statement)
        elif isinstance(node, ast.ClassDef):
            facts.unresolved.append((None, node.lineno, "unsupported class scope"))
        else:
            for call in ast.walk(node):
                if isinstance(call, ast.Call):
                    facts.unresolved.append((None, call.lineno, "outside function body"))
    return facts


def collect(files, result):
    for file, data in files.items():
        if not file.endswith(".py"):
            continue
        facts = analyze(file, data)
        definitions = {
            (name, line): Definition("python", file, name, line) for name, line in facts.definitions
        }
        result.definitions.extend(definitions.values())
        for caller, start, target, line in facts.calls:
            result.references.append(Reference(definitions[caller, start], target, line))
        for caller, line, reason in facts.unresolved:
            result.warn(file, line, reason, caller)
