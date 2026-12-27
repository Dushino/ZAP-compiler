
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Walks through the syntax tree: every analysis that looks for something in expressions, statements or initializers asks nodes()
or one of the functions made of it.  The names in the tree are in upper case (tokenizer.py); `::` (symbols.GLOBAL_SCOPE) in front of
a name marks a global one that a local one hides (default values of parameters, CALL-10): it stays in the results."""

import re
from dataclasses import fields, is_dataclass, replace
from functools import lru_cache
from typing import Any, Callable, Iterator, cast

from ast_nodes import (
    AsmBlock, AssignStmt, CallExpr, CallStmt, FieldAccess, ForStmt, Identifier, IfStmt, RepeatUntilStmt, SubscriptExpr, SwitchStmt, UnaryExpr, UnOp, WhileStmt,
)
from errors import SemanticError
from symbols import Symbol

_POSITION: tuple[str, ...] = ("line", "col", "filename")


# Names of the fields of a class of nodes, None for any other type.
@lru_cache(maxsize=None)
def _parts(cls: type) -> tuple[str, ...] | None:
    """Without the position in the source."""
    return tuple(f.name for f in fields(cls) if f.name not in _POSITION) if is_dataclass(cls) else None


# The nodes of a tree, from the outside inwards and in the order of the source.
def nodes(*trees: Any) -> Iterator[Any]:
    """trees: statements, expressions, initializers, lists of them or None."""
    waiting: list = list(reversed(trees))
    while waiting:
        node = waiting.pop()
        if isinstance(node, list):
            waiting += reversed(node)
        elif parts := _parts(type(node)):
            yield node
            waiting += [getattr(node, name) for name in reversed(parts)]


# Every name in a program: declared, called or used.
def all_names(*trees: Any) -> set[str]:
    """What a name that the compiler makes must not be (also not one that is only used: that is an error of the user)."""
    return {node.name for node in nodes(*trees) if isinstance(getattr(node, "name", None), str)}


# Names of the variables in expressions and statements; also of the enum in front of a member and of a type in SIZEOF().
def variable_names(*trees: Any) -> set[str]:
    """Names in ASM blocks are not among them, see asm_names()."""
    return {node.name for node in nodes(*trees) if isinstance(node, Identifier)}


# The variables in expressions and statements with their symbols, one for every time that they are mentioned.
def variables_in(tree: Any, symtab: Any) -> Iterator[tuple[Identifier, Symbol]]:
    """Names that are no variable (an enum in front of a member, a type in SIZEOF(), a routine behind @) are left out."""
    for node in nodes(tree):
        if isinstance(node, Identifier):
            try:
                yield node, symtab.lookup(node.name)
            except SemanticError:
                pass


# Only their symbols.
def symbols_in(tree: Any, symtab: Any) -> Iterator[Symbol]:
    """See variables_in()."""
    return (sym for _, sym in variables_in(tree, symtab))


# Names of the routines that expressions and statements call, also inside of arguments: f(g(x)) → F, G.
def called_names(*trees: Any) -> set[str]:
    """Also the built-in functions and every name in an ASM block (JSR _F): the callers select the names that they mean."""
    found: set[str] = set()
    for node in nodes(*trees):
        if isinstance(node, (CallExpr, CallStmt)):
            found.add(node.name)
        elif isinstance(node, AsmBlock):
            found |= asm_names(node.text)
    return found


# Names whose address is taken with @, as a whole or a part of them.
def address_taken_names(*trees: Any) -> set[str]:
    """@a, @a[i], @a.f; the address behind a pointer (@p^) takes that of no variable."""
    return {name for node in nodes(*trees) if isinstance(node, UnaryExpr) and node.op == UnOp.ADDROF and (name := root_name(node.expr))}


# The variable that a target or the operand of @ is a part of, None behind a pointer.
def root_name(place: Any) -> str | None:
    """`a[i].f` → A."""
    while isinstance(place, (FieldAccess, SubscriptExpr)):
        place = place.object if isinstance(place, FieldAccess) else place.array
    return place.name if isinstance(place, Identifier) else None


# Copy of an expression with every name of a variable or type mapped.
def map_identifiers(node: Any, fn: Callable) -> Any:
    """fn(Identifier) returns the replacement; every other node is copied (default values of parameters, one copy per call)."""
    if isinstance(node, Identifier):
        return fn(node)
    if isinstance(node, list):
        return [map_identifiers(v, fn) for v in node]
    if not is_dataclass(node):
        return node
    return replace(cast(Any, node), **{f.name: map_identifiers(getattr(node, f.name), fn) for f in fields(node)})   # (a node, no class)


# Rebuild a tree of dataclasses and lists from the bottom: fn(node) gives a replacement or None.
def transform_tree(tree, fn: Callable):
    """Unchanged parts stay the same objects, and a node that is there twice stays one: the target of a compound assignment."""
    known: dict[int, Any] = {}

    def visit(node):
        """The new node."""
        if isinstance(node, list):
            new_list = [visit(x) for x in node]
            return node if all(a is b for a, b in zip(new_list, node)) else new_list
        if not is_dataclass(node):
            return node
        if id(node) not in known:
            changes = {f.name: value for f in fields(node) if (value := visit(getattr(node, f.name))) is not getattr(node, f.name)}
            new = replace(cast(Any, node), **changes) if changes else node        # (a node, no class)
            result = fn(new)
            known[id(node)] = new if result is None else result
        return known[id(node)]

    return visit(tree)


# ZAP names in assembler text: _NAME (global, procedure) and _PROC$NAME (local), upper case.
def asm_names(text: str) -> set[str]:
    """Comments are skipped.  The names are returned without the leading underscore."""
    found: set[str] = set()
    for line in text.splitlines():
        found.update(re.findall(r"(?<![A-Z0-9_$@.])_([A-Z][A-Z0-9_$]*)", line.partition(";")[0].upper()))
    return found


# The initializers of local declarations as assignments, in their order: they run in front of the body at every call.
def initializer_statements(declarations) -> list:
    """For the analyses that walk statements (calls, names).  A static local gets its value once, at the start of the
    program: its initializer is left out."""
    return [AssignStmt(Identifier(d.name, line=d.line, col=d.col, filename=d.filename), d.initializer, line=d.line, col=d.col, filename=d.filename)
            for decl in declarations if not decl.is_static for d in decl.declarators if d.initializer is not None]


# Built-in functions that neither write memory nor call user code.
PART_BUILTINS: frozenset[str] = frozenset({'LOW', 'HIGH', 'LOWW', 'HIGHW', 'SIZEOF'})   # a part of a value, or a constant
PURE_BUILTINS: frozenset[str] = PART_BUILTINS | {'PEEK'}
BUILTIN_CALLS: frozenset[str] = PURE_BUILTINS | {'POKE'}       # no routine is called for them


# Comparable form of an expression: its position in the source does not matter.
def expr_key(node: Any) -> Any:
    """Equal for equal expressions."""
    if isinstance(node, (list, tuple)):
        return tuple(expr_key(v) for v in node)
    parts = _parts(type(node))
    return node if parts is None else (type(node).__name__, *(expr_key(getattr(node, name)) for name in parts))


# True when the statements may change the variable `name`.
def stmts_may_write(name: str, stmts: list, pointers: bool, calls: Callable[[str], bool], direct: bool) -> bool:
    """Direct writes: an assignment whose target is a part of the variable, a FOR loop with it as loop variable or an ASM block.
    pointers: POKE and a store through a pointer may change it, too; calls(routine): so may a call of the routine (see
    write_analysis.py).  `@name` in the statements makes the variable taken, so that the callers pass pointers=True and calls
    that return True.  direct=False (for a scalar variable) leaves out the assignments `name = …`.  Conservative: True when unsure."""
    for node in nodes(stmts):
        if isinstance(node, AsmBlock):
            return True
        if isinstance(node, AssignStmt):
            root = root_name(node.lhs)
            if root == name and direct or pointers and root is None:
                return True
        if isinstance(node, ForStmt) and node.var.name == name:
            return True
        if isinstance(node, (CallExpr, CallStmt)) and node.name not in PURE_BUILTINS and (pointers if node.name == "POKE" else calls(node.name)):
            return True
    return False


# Statement lists nested in a compound statement.
def stmt_bodies(st) -> list:
    """then/else, loop bodies and case bodies."""
    if isinstance(st, IfStmt):
        return [st.then_body, st.else_body]
    if isinstance(st, (WhileStmt, RepeatUntilStmt, ForStmt)):
        return [st.body]
    if isinstance(st, SwitchStmt):
        return [c.body for c in st.cases]
    return []


# The statement with fn(body) in place of every list of statements in it.
def map_bodies(st, fn: Callable[[list], list]):
    """The counterpart of stmt_bodies(); any other statement stays as it is."""
    if isinstance(st, IfStmt):
        return replace(st, then_body=fn(st.then_body), else_body=fn(st.else_body))
    if isinstance(st, (WhileStmt, RepeatUntilStmt, ForStmt)):
        return replace(st, body=fn(st.body))
    if isinstance(st, SwitchStmt):
        return replace(st, cases=[replace(case, body=fn(case.body)) for case in st.cases])
    return st
