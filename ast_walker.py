
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""ast_walker.py — Generic AST traversal for the ZAP compiler.

Provides three recursive walker functions that visit every node in an
expression, statement, or initializer tree.  Callers supply callbacks for
the semantically-interesting nodes; this module handles all structural
recursion.

    walk_expr(expr, *, on_identifier=None, on_call_expr=None, on_unary_expr=None)
    walk_stmt(stmt, *, on_call_stmt=None, on_identifier=None, on_call_expr=None, on_unary_expr=None)
    walk_initializer(init, *, on_identifier=None, on_call_expr=None, on_unary_expr=None)

Callback signatures
-------------------
on_identifier(node: Identifier) -> None
    Called for every Identifier leaf.  No further recursion from this node.

on_call_expr(node: CallExpr) -> None
    Called for every CallExpr before its argument list is walked.

on_call_stmt(node: CallStmt) -> None
    Called for every CallStmt before its argument list is walked.

on_unary_expr(node: UnaryExpr) -> None
    Called for every UnaryExpr (e.g. @x address-of) before its operand is walked.

All callbacks default to None (no-op).  The walker always recurses fully
regardless of which callbacks are provided.

Adding new AST node types
-------------------------
When a new expression node type is added to the language, add a branch to
walk_expr().  When a new statement node type is added, add a branch to
walk_stmt().  No other file needs to change to pick up the new traversal in
all consumers (prune_unused, prune_unused_locals, liveness analysis, etc.).
"""

import re
from dataclasses import fields, is_dataclass, replace
from typing import Any, Callable


# Copy of an expression with every name of a variable or type mapped.
def map_identifiers(node: Any, fn: Callable) -> Any:
    """fn(Identifier) returns the replacement; nodes without a change are kept as they are."""
    from ast_nodes import Identifier
    if isinstance(node, Identifier):
        return fn(node)
    if isinstance(node, list):
        return [map_identifiers(v, fn) for v in node]
    if not is_dataclass(node) or isinstance(node, type):
        return node
    old = {f.name: getattr(node, f.name) for f in fields(node)}
    new = {k: map_identifiers(v, fn) for k, v in old.items()}
    return replace(node, **new) if any(new[k] is not old[k] and new[k] != old[k] for k in old) else node


# Rebuild a tree of dataclasses and lists from the bottom: fn(node) gives a replacement or None.
def transform_tree(node, fn: Callable, moved: list):
    """Unchanged parts stay the same objects; moved collects (old, new) of the rebuilt nodes."""
    if isinstance(node, list):
        new_list = [transform_tree(x, fn, moved) for x in node]
        return node if all(a is b for a, b in zip(new_list, node)) else new_list
    if isinstance(node, tuple):
        new_tuple = tuple(transform_tree(x, fn, moved) for x in node)
        return node if all(a is b for a, b in zip(new_tuple, node)) else new_tuple
    if not is_dataclass(node) or isinstance(node, type):
        return node
    changes = {}
    for f in fields(node):
        if not f.init:
            continue
        value = getattr(node, f.name)
        new_value = transform_tree(value, fn, moved)
        if new_value is not value:
            changes[f.name] = new_value
    new = replace(node, **changes) if changes else node
    result = fn(new)
    if result is not None:
        new = result
    if new is not node:
        moved.append((node, new))
    return new


def walk_expr(
    expr,
    *,
    on_identifier: Callable | None = None,
    on_call_expr: Callable | None = None,
    on_unary_expr: Callable | None = None,
) -> None:
    """Recursively visit every node in an expression tree.

    Handled node types (in dispatch order):
        IntLiteral, StringLiteral  — base cases, no recursion
        Identifier                 — calls on_identifier if provided
        FieldAccess                — recurses into .object
        CallExpr                   — calls on_call_expr if provided, then recurses into .args
        BinaryExpr                 — recurses into .left and .right
        UnaryExpr                  — recurses into .expr
        DerefExpr                  — recurses into .pointer
        SubscriptExpr              — recurses into .array and .index
        StructLiteral              — recurses into its values and nested lists
    """
    from ast_nodes import (
        IntLiteral, StringLiteral, Identifier, BinaryExpr, UnaryExpr,
        DerefExpr, SubscriptExpr, CallExpr, FieldAccess, StructLiteral, InitValue,
    )

    if expr is None:
        return

    kw = dict(on_identifier=on_identifier, on_call_expr=on_call_expr, on_unary_expr=on_unary_expr)

    if isinstance(expr, (IntLiteral, StringLiteral)):
        return

    if isinstance(expr, Identifier):
        if on_identifier is not None:
            on_identifier(expr)
        return

    if isinstance(expr, FieldAccess):
        # Recurse into the object (e.g. the struct variable in global.field).
        walk_expr(expr.object, **kw)
        return

    if isinstance(expr, CallExpr):
        if on_call_expr is not None:
            on_call_expr(expr)
        for a in expr.args:
            walk_expr(a, **kw)
        return

    if isinstance(expr, BinaryExpr):
        walk_expr(expr.left, **kw)
        walk_expr(expr.right, **kw)
        return

    if isinstance(expr, UnaryExpr):
        if on_unary_expr is not None:
            on_unary_expr(expr)
        walk_expr(expr.expr, **kw)
        return

    if isinstance(expr, DerefExpr):
        walk_expr(expr.pointer, **kw)
        return

    if isinstance(expr, SubscriptExpr):
        walk_expr(expr.array, **kw)
        walk_expr(expr.index, **kw)
        return

    if isinstance(expr, StructLiteral):
        for v in expr.values:
            (walk_initializer if isinstance(v, InitValue) else walk_expr)(v, **kw)
        return


# ZAP names in assembler text: _NAME (global, procedure) and _PROC$NAME (local), upper case.
def asm_names(text: str) -> set[str]:
    """Comments are skipped.  The names are returned without the leading underscore."""
    found: set[str] = set()
    for line in text.splitlines():
        found.update(re.findall(r"(?<![A-Z0-9_$@.])_([A-Z][A-Z0-9_$]*)", line.split(";", 1)[0].upper()))
    return found


def walk_stmt(
    stmt,
    *,
    on_call_stmt: Callable | None = None,
    on_identifier: Callable | None = None,
    on_call_expr: Callable | None = None,
    on_unary_expr: Callable | None = None,
    on_asm: Callable | None = None,
) -> None:
    """Recursively visit every node in a statement tree.

    on_call_stmt and on_call_expr/on_identifier are forwarded to nested
    walk_stmt and walk_expr calls respectively throughout the full tree.

    Handled statement types:
        BreakStmt, ContinueStmt    — no sub-expressions, no-op
        AsmBlock                   — calls on_asm(asm_names(text)) if provided
        CallStmt                   — calls on_call_stmt if provided, recurses into .args
        AssignStmt                 — recurses into .lhs and .rhs
        ReturnStmt                 — recurses into .expr
        IfStmt                     — recurses into .cond, .then_body, .else_body
        WhileStmt                  — recurses into .cond, .body
        RepeatUntilStmt            — recurses into .body, .cond
        ForStmt                    — recurses into .var, .start, .end, .step, .body
        SwitchStmt                 — recurses into .expr, case .labels, case .body
    """
    from ast_nodes import (
        CallStmt, AssignStmt, ReturnStmt, IfStmt, WhileStmt, RepeatUntilStmt,
        ForStmt, SwitchStmt, BreakStmt, ContinueStmt, AsmBlock,
    )

    if isinstance(stmt, AsmBlock):
        if on_asm is not None:
            on_asm(asm_names(stmt.text))
        return

    # Keyword arguments forwarded to every recursive call.
    kw_expr = dict(on_identifier=on_identifier, on_call_expr=on_call_expr, on_unary_expr=on_unary_expr)
    kw_stmt = dict(on_call_stmt=on_call_stmt, on_asm=on_asm, **kw_expr)

    if isinstance(stmt, (BreakStmt, ContinueStmt)):
        return

    if isinstance(stmt, CallStmt):
        # Parser emits CallStmt for both proc calls and func calls used as
        # statements (return value discarded).
        if on_call_stmt is not None:
            on_call_stmt(stmt)
        for a in stmt.args:
            walk_expr(a, **kw_expr)
        return

    if isinstance(stmt, AssignStmt):
        walk_expr(stmt.lhs, **kw_expr)
        walk_expr(stmt.rhs, **kw_expr)
        return

    if isinstance(stmt, ReturnStmt):
        walk_expr(stmt.expr, **kw_expr)
        return

    if isinstance(stmt, IfStmt):
        walk_expr(stmt.cond, **kw_expr)
        for s in stmt.then_body:
            walk_stmt(s, **kw_stmt)
        if stmt.else_body:
            for s in stmt.else_body:
                walk_stmt(s, **kw_stmt)
        return

    if isinstance(stmt, WhileStmt):
        walk_expr(stmt.cond, **kw_expr)
        for s in stmt.body:
            walk_stmt(s, **kw_stmt)
        return

    if isinstance(stmt, RepeatUntilStmt):
        for s in stmt.body:
            walk_stmt(s, **kw_stmt)
        walk_expr(stmt.cond, **kw_expr)
        return

    if isinstance(stmt, ForStmt):
        walk_expr(stmt.var, **kw_expr)
        walk_expr(stmt.start, **kw_expr)
        walk_expr(stmt.end, **kw_expr)
        if stmt.step is not None:
            walk_expr(stmt.step, **kw_expr)
        for s in stmt.body:
            walk_stmt(s, **kw_stmt)
        return

    if isinstance(stmt, SwitchStmt):
        walk_expr(stmt.expr, **kw_expr)
        for case in stmt.cases:
            for label in case.labels:
                walk_expr(label, **kw_expr)
            for s in case.body:
                walk_stmt(s, **kw_stmt)
        return


# The expressions of an initializer, nested lists included; a string and no initializer have none.
def initializer_exprs(init) -> list:
    """ExprInit gives its expression, a plain expression itself."""
    from ast_nodes import ExprInit, ListInit, StringInit
    if init is None or isinstance(init, StringInit):
        return []
    if isinstance(init, ListInit):
        return [e for v in init.values for e in initializer_exprs(v)]
    return [init.expr if isinstance(init, ExprInit) else init]


# The initializers of local declarations as assignments, in their order: they run in front of the body at every call.
def initializer_statements(declarations) -> list:
    """For the analyses that walk statements (calls, names).  A static local gets its value once, at the start of the
    program: its initializer is left out."""
    from ast_nodes import AssignStmt, Identifier
    return [AssignStmt(Identifier(d.name, line=d.line, col=d.col, filename=d.filename), e, line=d.line, col=d.col, filename=d.filename)
            for decl in declarations if not getattr(decl, "is_static", False)
            for d in getattr(decl, "declarators", ()) for e in initializer_exprs(d.initializer)]


def walk_initializer(
    init,
    *,
    on_identifier: Callable | None = None,
    on_call_expr: Callable | None = None,
    on_unary_expr: Callable | None = None,
) -> None:
    """Recursively visit every expression node reachable from an initializer.

    ListInit.values may contain ExprInit, ListInit, StringInit wrappers, or
    plain expression nodes — all cases are handled.

    Handled initializer types:
        ExprInit     — recurses into .expr
        ListInit     — recurses into each value (unwrapping InitValue wrappers)
        StringInit   — no sub-expressions, no-op
    """
    from ast_nodes import ExprInit, ListInit, StringInit

    if init is None:
        return

    kw = dict(on_identifier=on_identifier, on_call_expr=on_call_expr, on_unary_expr=on_unary_expr)

    if isinstance(init, ExprInit):
        walk_expr(init.expr, **kw)
        return

    if isinstance(init, ListInit):
        for v in init.values:
            if isinstance(v, ExprInit):
                walk_expr(v.expr, **kw)
            elif isinstance(v, ListInit):
                walk_initializer(v, **kw)
            elif isinstance(v, StringInit):
                pass  # no sub-expressions
            else:
                # Plain expression value (array literal shorthand).
                walk_expr(v, **kw)
        return

    # StringInit has no sub-expressions to visit.


# Built-in functions that neither write memory nor call user code.
PART_BUILTINS: frozenset[str] = frozenset({'LOW', 'HIGH', 'LOWW', 'HIGHW', 'SIZEOF'})   # a part of a value, or a constant
_PURE_BUILTINS: frozenset[str] = PART_BUILTINS | {'PEEK'}
BUILTIN_CALLS: frozenset[str] = _PURE_BUILTINS | {'POKE'}       # no routine is called for them


# Names (upper-case) of variables used as the root of an @ operand in a routine.
def address_taken_names(stmts: list, locals_: list | None = None) -> set[str]:
    """Walks the statements and the initializers of locals_ (Symbols with .init)."""
    from ast_nodes import UnOp, Identifier, SubscriptExpr, FieldAccess
    names: set[str] = set()

    def _on_unary(node) -> None:
        if node.op != UnOp.ADDROF:
            return
        cur = node.expr
        while True:
            if isinstance(cur, Identifier):
                names.add(cur.name.upper())
                return
            if isinstance(cur, SubscriptExpr):
                cur = cur.array
            elif isinstance(cur, FieldAccess) and not getattr(cur, "is_deref", False):
                cur = cur.object
            else:
                return

    for st in stmts:
        walk_stmt(st, on_unary_expr=_on_unary)
    for sym in locals_ or []:
        walk_initializer(getattr(sym, "init", None), on_unary_expr=_on_unary)
    return names


# Comparable form of an expression: its position in the source does not matter.
def expr_key(node: Any) -> Any:
    """Names are compared without case."""
    if isinstance(node, (list, tuple)):
        return tuple(expr_key(v) for v in node)
    if not is_dataclass(node) or isinstance(node, type):
        return node.upper() if isinstance(node, str) else node
    return (type(node).__name__, *(expr_key(getattr(node, f.name)) for f in fields(node)
                                   if f.name not in ("line", "col", "filename")))


# True when the statements may change the variable `name` (case-insensitive).
def stmts_may_write(name: str, stmts: list, pointers: bool, calls: Callable[[str], bool], direct: bool = True) -> bool:
    """Direct writes: an assignment whose target is rooted at the variable, a FOR loop
    with it as loop variable, `@name` (its address escapes) or an ASM block.
    pointers: POKE and a store through a pointer may change it, too; calls(routine): so may a
    call of the routine (see write_analysis.py).  direct=False leaves out the assignments
    `name = …`.  Conservative: True when unsure."""
    from ast_nodes import (
        AssignStmt, CallStmt, ForStmt, IfStmt, WhileStmt, RepeatUntilStmt, SwitchStmt,
        AsmBlock, Identifier, SubscriptExpr, FieldAccess, DerefExpr, UnOp,
    )
    target = name.upper()
    found = [False]

    def _root(lhs):
        """(root identifier name or None, written through a pointer?)"""
        cur = lhs
        indirect = False
        while True:
            if isinstance(cur, Identifier):
                return cur.name.upper(), indirect
            if isinstance(cur, DerefExpr):
                return None, True
            if isinstance(cur, FieldAccess):
                if getattr(cur, "is_deref", False):
                    return None, True
                cur = cur.object
            elif isinstance(cur, SubscriptExpr):
                cur = cur.array
            else:
                return None, True

    def _on_call(node) -> None:
        callee = node.name.upper()
        if callee not in _PURE_BUILTINS and (pointers if callee == "POKE" else calls(node.name)):
            found[0] = True

    def _on_unary(node) -> None:
        if node.op == UnOp.ADDROF and isinstance(node.expr, Identifier) and node.expr.name.upper() == target:
            found[0] = True

    def _visit(st) -> None:
        if found[0]:
            return
        if isinstance(st, AsmBlock):
            found[0] = True
            return
        if isinstance(st, AssignStmt):
            root, indirect = _root(st.lhs)
            # a subscript of a pointer variable is a store through that pointer
            plain = isinstance(st.lhs, Identifier) and not direct
            if root == target and not plain or (pointers and (indirect or root is None)):
                found[0] = True
                return
        if isinstance(st, ForStmt) and isinstance(st.var, Identifier) and st.var.name.upper() == target:
            found[0] = True
            return
        if isinstance(st, CallStmt):
            _on_call(st)
        # expressions of this statement (calls, @name); nested statements recursively
        if isinstance(st, (IfStmt, WhileStmt, RepeatUntilStmt, ForStmt, SwitchStmt)):
            for e in stmt_exprs(st):
                walk_expr(e, on_call_expr=_on_call, on_unary_expr=_on_unary)
            for body in stmt_bodies(st):
                for s in body:
                    _visit(s)
        else:
            walk_stmt(st, on_call_expr=_on_call, on_unary_expr=_on_unary)

    for st in stmts:
        _visit(st)
        if found[0]:
            return True
    return found[0]


# Expressions owned directly by a compound statement (not those of nested statements).
def stmt_exprs(st) -> list:
    """Condition / selector / bounds of IF, WHILE, REPEAT, FOR and SWITCH."""
    from ast_nodes import IfStmt, WhileStmt, RepeatUntilStmt, ForStmt, SwitchStmt
    if isinstance(st, (IfStmt, WhileStmt, RepeatUntilStmt)):
        return [st.cond]
    if isinstance(st, ForStmt):
        return [e for e in (st.var, st.start, st.end, st.step) if e is not None]
    if isinstance(st, SwitchStmt):
        return [st.expr] + [lab for c in st.cases for lab in c.labels]
    return []


# Statement lists nested in a compound statement.
def stmt_bodies(st) -> list:
    """then/else, loop bodies and case bodies."""
    from ast_nodes import IfStmt, WhileStmt, RepeatUntilStmt, ForStmt, SwitchStmt
    if isinstance(st, IfStmt):
        return [st.then_body] + ([st.else_body] if st.else_body else [])
    if isinstance(st, (WhileStmt, RepeatUntilStmt, ForStmt)):
        return [st.body]
    if isinstance(st, SwitchStmt):
        return [c.body for c in st.cases]
    return []
