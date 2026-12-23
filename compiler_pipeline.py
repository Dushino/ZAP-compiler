
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Compilation pipeline orchestrator.

Runs the full sequence: semantic analysis, constant substitution/folding,
dead-code elimination, local-variable liveness sharing, code generation,
and post-processing (peephole, jump threading, label cleanup).
"""

import re
from ast_nodes import (Program, ProcDecl, FuncDecl, IncbinDirective, StructDef, EnumDecl, AsmBlock, Declaration, ExprInit, TypeNode,
                       ForStmt, Identifier, RepeatUntilStmt, UnOp, WhileStmt)
from constsubst import subst_const
from symbols import FOR_TEMP, GLOBAL_SCOPE, SymbolTable, for_temp_name, ProcTable, FuncTable, StructRegistry, Symbol, SemType, StructInfo
from sema import DeclarationAnalyzer, StructAnalyzer, EnumAnalyzer
from sema_expr import ExprTypeChecker
from sema_routine import RoutineAnalyzer
from sema_shared import array_field_addresses
from codegen_expr import FOOTER_MARK, ROUTINE_MARK, CodeGen
from codegen_loops import LoopPointer
from dce import dce_block
from asm_blocks import ASM_BEGIN, ASM_END, hide_asm_blocks, restore_asm_blocks
from errors import SemanticError, warn_once
from ast_walker import (BUILTIN_CALLS, PART_BUILTINS, walk_expr, walk_stmt, walk_initializer, address_taken_names, asm_names, map_identifiers,
                        stmt_bodies, stmt_exprs, transform_tree)
from interrupts import TEMPS, InterruptContexts, save_fewer_registers
from write_analysis import WriteAnalysis
from compound_assign import evaluate_targets_once
from module_names import check_global_names
from routine_copies import make_routine_copies
from dataclasses import fields, is_dataclass, replace
from itertools import combinations, count
from typing import Any, Callable, cast


# Callbacks of the walks of prune_unused().
def _make_global_callbacks(ctx, global_symtab):
    """Return (on_identifier, on_call, on_unary_expr).  They fill the sets of ctx:
        ctx['used_globals'] — symbol keys of referenced global variables
        ctx['calls']        — names of called routines and of routines whose address is used (@name); also names that are
                              no routine (built-in functions, variables behind @), which change nothing
    """
    def on_ident(node):
        # Mark global usage (locals shadow automatically via scope lookup).
        key = global_symtab._key(node.name.removeprefix(GLOBAL_SCOPE))
        sym = global_symtab._symbols.get(key)
        if sym is not None and not sym.proc_name:
            ctx["used_globals"].add(key)

    def on_call(node):
        ctx["calls"].add(node.name)

    def on_unary(node):
        if node.op == UnOp.ADDROF and isinstance(node.expr, Identifier):
            ctx["calls"].add(node.expr.name)

    return on_ident, on_call, on_unary


def _walk_stmt(stmt, ctx, global_symtab):
    """Walk a statement tree, recording global variable usage and the names of called routines.

    Names in ASM blocks count as used globals and called routines, so that what is
    used only from inline assembly is not pruned.
    """
    on_ident, on_call, on_unary = _make_global_callbacks(ctx, global_symtab)

    def on_asm(names):
        ctx["used_globals"].update(n for n in names if n in global_symtab._symbols)
        ctx["calls"].update(names)

    walk_stmt(stmt, on_call_stmt=on_call, on_identifier=on_ident, on_call_expr=on_call, on_unary_expr=on_unary, on_asm=on_asm)


# Statements of a routine; the body of an #ASM routine is one ASM block.
def _routine_stmts(ast) -> list:
    """Used by the analyses that have to see calls and names in assembler text."""
    return ast.body + [AsmBlock(ast.asm_body)] if getattr(ast, "pure_asm", False) else ast.body


# The same for an initializer.
def _walk_initializer(init, ctx, global_symtab):
    """Global variables and routines that it uses."""
    on_ident, on_call, on_unary = _make_global_callbacks(ctx, global_symtab)
    walk_initializer(init, on_identifier=on_ident, on_call_expr=on_call, on_unary_expr=on_unary)


# Put the default parameter values into all calls that omit arguments.
def _fill_default_args(program, procs, funcs, global_symtab):
    """After this pass every call has all its arguments, so pruning, slot sharing and code
    generation need not know about default values.  Call nodes are changed in place (their
    identity is the key of the debug information).

    A default value belongs to the global scope: constants are replaced by their values and a
    global hidden by a local of the caller is written as ::name (ScopedSymbolTable.lookup)."""
    params = {r.ast.name: r.ast.params for r in list(procs) + list(funcs)}
    values: dict[tuple[str, int], Any] = {}

    def default_value(name: str, index: int, call) -> Any:
        """Default value of a parameter with the calls inside it completed."""
        key = (name, index)
        if key not in values:
            values[key] = None      # being evaluated
            value = params[name][index].default_value
            if value is not None:
                value = subst_const(value, global_symtab)
                walk_expr(value, on_call_expr=lambda node: fill(node, None))
            values[key] = value
        elif values[key] is None and params[name][index].default_value is not None:
            raise SemanticError(f"Default value of parameter '{params[name][index].name}' of '{name}' depends on itself", node=call)
        return values[key]

    def fill(call, local) -> None:
        """Complete the arguments of one call; local: symbols of the calling routine."""
        def qualified(node):
            """Global name hidden by a local one → ::name."""
            return replace(node, name=GLOBAL_SCOPE + node.name) if local._key(node.name) in local._symbols else node

        for i, prm in enumerate(params.get(call.name, ())):
            if i < len(call.args) and call.args[i] is not None:
                continue
            value = default_value(call.name, i, call)
            if value is None:
                raise SemanticError(f"Parameter '{prm.name}' of '{call.name}' has no default value, the argument cannot be omitted", node=call)
            if local is not None:
                value = map_identifiers(value, qualified)
            call.args[i:i + 1] = [value]

    for decl in program.decls:
        for d in getattr(decl, "declarators", ()):
            walk_initializer(d.initializer, on_call_expr=lambda node: fill(node, None))
    for r in list(procs) + list(funcs):
        def on_call(node, local=r.symtab.local):
            """Call in the routine r."""
            fill(node, local)
        for decl in r.ast.locals:
            for d in decl.declarators:
                walk_initializer(d.initializer, on_call_expr=on_call)
        for st in r.ast.body:
            walk_stmt(st, on_call_stmt=on_call, on_call_expr=on_call)


def prune_unused(program, analyzed_procs, analyzed_funcs, global_symtab):
    """Leave out what nothing uses (MODIF-2, MODIF-3).  A routine stays when MAIN, a constructor, a #KEEP routine or the
    initializer of a global reaches it; a global variable when one of them uses it, or when it has a fixed address, an
    initializer or #KEEP.  Constants have an initializer: the addresses and sizes of declarations (CONST-8) need no walk.
    Result: the procedures and functions that stay, the used globals and the names of the routines that are left out."""
    routines = {r.ast.name: r.ast for r in [*analyzed_procs, *analyzed_funcs]}
    ctx: dict[str, set[str]] = {"used_globals": set(), "calls": {"MAIN", *program.constructors, *(n for n, r in routines.items() if r.keep)}}
    for decl in program.decls:
        for d in getattr(decl, "declarators", ()):
            _walk_initializer(d.initializer, ctx, global_symtab)
    reachable: set[str] = set()
    while new := ctx["calls"] - reachable:
        reachable |= new
        for routine in (routines[name] for name in new if name in routines):
            for decl in routine.locals:
                for d in decl.declarators:
                    _walk_initializer(d.initializer, ctx, global_symtab)
            for st in _routine_stmts(routine):
                _walk_stmt(st, ctx, global_symtab)

    used = ctx["used_globals"]
    global_symtab._symbols = {name: sym for name, sym in global_symtab._symbols.items()
                              if sym.proc_name or name in used or sym.address is not None or sym.init is not None or sym.is_keep}
    return ([p for p in analyzed_procs if p.ast.name in reachable], [f for f in analyzed_funcs if f.ast.name in reachable], used,
            sorted(name for name in routines if name not in reachable))


_DIVIDER: str = "; " + "-" * 75


# Places of local variables that are used above their routine → in front of the code.
def _move_equates_up(lines: list[str], seg_code: str) -> list[str]:
    """Arguments of a procedure that is defined later: ca65 has to know that the variable is in zero
    page when it reads the instruction, otherwise it takes the longer one."""
    start: int = next(i for i, ln in enumerate(lines) if ln.strip().startswith(f'.segment "{seg_code}"'))
    names: dict[str, int] = {equate[1]: i for i, line in enumerate(lines[start:], start)
                             if (equate := re.match(r"(\w+\$\w+)\s*= __LVSLOT_\d+\s*$", line))}
    early: set[int] = set()
    for i, line in enumerate(lines[start:], start):
        for name in re.findall(r"\w+\$\w+", line.partition(";")[0]):
            if names.get(name, -1) > i:
                early.add(names[name])
    moved = [lines[i] for i in sorted(early)]
    return lines[:start] + moved + [ln for i, ln in enumerate(lines[start:], start) if i not in early]


# The layout of the output: blank lines only in front of segments and routines.
def _format_assembly(lines: list[str]) -> list[str]:
    """Two blank lines in front of every `.segment` and in place of the markers of routines (with a divider) and of runtime
    routines at the end; no other blank lines, and none inside the text of a user or at the `.segment` behind it.  The comment
    with the exported names (for the optimiser) is left out."""
    out: list[str] = []
    user: str | None = None                 # "inside" the text of a user, "behind" it: on the line that follows its end
    for ln in (part for line in lines for part in line.splitlines()):
        stripped = ln.strip()
        if not stripped or stripped.startswith("; ZAP_EXPORTS"):
            continue
        if user is None and (stripped.startswith(".segment ") or stripped in (ROUTINE_MARK, FOOTER_MARK)):
            out += ["", "", *[_DIVIDER] * (stripped == ROUTINE_MARK)]
        user = "inside" if stripped == ASM_BEGIN else "behind" if stripped == ASM_END else None if user == "behind" else user
        if stripped not in (ROUTINE_MARK, FOOTER_MARK):
            out.append(ln)
    return out


def _walk_stmt_locals(stmt, used: set[str], local_symtab):
    """Walk a statement, collecting referenced local symbol keys into `used`.

    Traversal is handled by walk_stmt() in ast_walker.py; this wrapper
    supplies the Identifier callback for the local-symbol-collection pass.
    """
    def on_ident(node):
        if local_symtab._key(node.name) in local_symtab._symbols:
            used.add(local_symtab._key(node.name))

    def on_asm(names):
        used.update(n.partition("$")[2] for n in names if n.startswith(f"{local_symtab._proc_name.upper()}$"))

    walk_stmt(stmt, on_identifier=on_ident, on_asm=on_asm)


def _walk_initializer_locals(init, used: set[str], local_symtab):
    """Walk an initializer, collecting referenced local symbol keys into `used`.

    Traversal is handled by walk_initializer() in ast_walker.py; this wrapper
    supplies the Identifier callback for the local-symbol-collection pass.
    """
    def on_ident(node):
        if local_symtab._key(node.name) in local_symtab._symbols:
            used.add(local_symtab._key(node.name))

    walk_initializer(init, on_identifier=on_ident)


# True when evaluating an initializer does more than give a value: a call of a routine, PEEK, a read of a volatile variable.
def _initializer_has_effect(init, symtab) -> bool:
    """As in C, such an initializer is evaluated also when its variable is never used."""
    found: list[bool] = []

    def on_ident(node) -> None:
        try:
            sym = symtab.lookup(node.name)
        except SemanticError:               # the name of an enum in front of a member
            return
        found.append(sym.is_volatile)          # (also ports and fixed addresses, VOL-6)

    walk_initializer(init, on_call_expr=lambda node: found.append(node.name.upper() not in PART_BUILTINS), on_identifier=on_ident)
    return any(found)


def prune_unused_locals(analyzed_procs, analyzed_funcs):
    """Remove unused local symbols from analyzed procs and funcs."""
    def prune_one(body, locals_list, local_symtab, params, symtab):
        """Prune a single routine's locals based on usage in its body; a local whose initializer has an effect stays."""
        used: set[str] = set(p.name for p in params)  # always keep params

        for sym in locals_list:
            if sym.init is not None:
                _walk_initializer_locals(sym.init, used, local_symtab)
                if _initializer_has_effect(sym.init, symtab):
                    used.add(sym.name)

        for st in body:
            _walk_stmt_locals(st, used, local_symtab)

        def _should_keep(sym) -> bool:
            return (
                sym.name in used
                or sym.address is not None   # fixed-address locals
                or sym.is_keep               # #keep locals (may only appear in ASM blocks)
            )

        new_symbols = {
            name: sym
            for name, sym in local_symtab._symbols.items()
            if _should_keep(sym)
        }
        local_symtab._symbols = new_symbols
        return [sym for sym in locals_list if _should_keep(sym)]

    for ap in analyzed_procs:
        ap.locals = prune_one(ap.ast.body, ap.locals, ap.symtab.local, ap.ast.params, ap.symtab)

    for af in analyzed_funcs:
        af.locals = prune_one(af.ast.body, af.locals, af.symtab.local, af.ast.params, af.symtab)


# Locals (their ids) that an expression or an initializer reads.
def _used_locals(node, name_to_id: dict[str, str]) -> set[str]:
    """Keys of name_to_id are upper-case names; None and a string read nothing."""
    names: set[str] = set()
    walk_initializer(node, on_identifier=lambda ident: names.add(ident.name.upper()))
    return {name_to_id[n] for n in names if n in name_to_id}


# Routines that an expression or an initializer calls, also inside of arguments: f(g(x)) → F, G.
def _call_names(node) -> set[str]:
    """Also the built-in functions."""
    calls: set[str] = set()
    walk_initializer(node, on_call_expr=lambda call: calls.add(call.name))
    return calls


def _stmt_call_names(stmt) -> set[str]:
    """Return all function/procedure names called within a statement tree.

    Includes both CallStmt (proc/func calls used as statements) and CallExpr
    (function calls within sub-expressions).  Traversal via walk_stmt() in
    ast_walker.py.
    """
    calls: set[str] = set()
    walk_stmt(
        stmt,
        on_call_stmt=lambda node: calls.add(node.name),
        on_call_expr=lambda node: calls.add(node.name),
        on_asm=calls.update,        # (callers select the names that are routines)
    )
    return calls


def _add_interference(live_set: set[str], graph: dict[str, set[str]], class_key: dict[str, tuple]) -> None:
    """Add pairwise interference edges for a live set."""
    for a, b in combinations(live_set, 2):
        _add_edge(a, b, graph, class_key)


def _add_edge(a: str, b: str, graph: dict[str, set[str]], class_key: dict[str, tuple]) -> None:
    """Add an interference edge between two compatible locals."""
    if a == b:
        return
    if class_key.get(a) != class_key.get(b):
        return
    graph.setdefault(a, set()).add(b)
    graph.setdefault(b, set()).add(a)


# Locals around the calls of every routine.
class _CallLiveness(dict[tuple[str, str], set[str]]):
    """(caller, callee) → locals that must not share memory with those of the callee.
    needed: (caller, callee) → {local: statement}, those that are read after the call; a
    recursive call would overwrite them."""

    def __init__(self) -> None:
        """No calls yet."""
        super().__init__()
        self.needed: dict[tuple[str, str], dict[str, Any]] = {}

    def record(self, caller: str, callee: str, across: set[str], after: set[str] | None = None, st: Any = None) -> None:
        """One call; st is the statement that contains it."""
        self.setdefault((caller, callee), set()).update(across)
        for local in after or ():
            self.needed.setdefault((caller, callee), {}).setdefault(local, st)


# Locals in expressions that are read outside of the arguments of the calls of `callee`.
def _used_beside_call(exprs: list, callee: str, name_to_id: dict[str, str]) -> set[str]:
    """`n * f(n - 1)` → n, `f(n - 1)` → nothing.  Also for initial values."""
    from ast_nodes import CallExpr, IntLiteral

    def without_args(node: Any) -> Any:
        """Copy of an expression with the calls of callee replaced by 0."""
        if isinstance(node, CallExpr) and node.name == callee:
            return IntLiteral(0)
        if isinstance(node, list):
            return [without_args(v) for v in node]
        if not is_dataclass(node):
            return node
        return replace(cast(Any, node), **{f.name: without_args(getattr(node, f.name)) for f in fields(node)})

    return set().union(*(_used_locals(without_args(e), name_to_id) for e in exprs))


def _liveness_block(
    statements: list,
    live_out: set[str],
    name_to_id: dict[str, str],
    valid_callees: set[str],
    call_live_across: _CallLiveness,
    caller_name: str,
    graph: dict[str, set[str]],
    class_key: dict[str, tuple],
    for_temp_map: dict[int, set[str]],
    break_live: set[str] | None = None,
    continue_live: set[str] | None = None,
) -> set[str]:
    """Compute live-in set for a statement block and build interference graph.  Two locals that are live at the same time
    interfere: the set that is live in front of every statement is a clique of the graph (definitions are not modelled
    apart from that: a parameter, the variable of a loop and an array have none)."""
    from ast_nodes import (
        CallStmt, AssignStmt, ReturnStmt, IfStmt, WhileStmt, RepeatUntilStmt, ForStmt, SwitchStmt,
        BreakStmt, ContinueStmt, Identifier, AsmBlock
    )

    def block(stmts: list, out: set[str], brk: set[str] | None, cont: set[str] | None) -> set[str]:
        """Live-in of a nested block."""
        return _liveness_block(stmts, out, name_to_id, valid_callees, call_live_across, caller_name, graph, class_key,
                               for_temp_map, brk, cont)

    def calls_in(node, across: set[str], after: set[str], st) -> None:
        """The calls of a condition: across: live during the call; after: live behind the condition."""
        for callee in _call_names(node) & valid_callees:
            call_live_across.record(caller_name, callee, across, after | _used_beside_call([node], callee, name_to_id), st)

    def loop(st, head: set[str]) -> tuple[set[str], set[str]]:
        """Live at the head of a loop (the body need not run at all) and live-in of its body, until nothing changes."""
        while True:
            body_in = block(st.body, head, live, head)
            if body_in <= head:
                return head, body_in
            head = head | body_in

    live: set[str] = set(live_out)
    for st in reversed(statements):
        temps: set[str] = {name_to_id[n.upper()] for n in for_temp_map.get(id(st), ()) if n.upper() in name_to_id}
        pointers: set[str] = {t for t in temps if t.partition("::")[2].startswith((f"{FOR_TEMP}PTR_", f"{FOR_TEMP}OFS_"))}

        if isinstance(st, AsmBlock):
            live = set(name_to_id.values()) | live
            for callee in _stmt_call_names(st) & valid_callees:
                call_live_across.record(caller_name, callee, live)

        elif isinstance(st, CallStmt):
            uses: set[str] = set().union(*(_used_locals(a, name_to_id) for a in st.args))
            # The statement's own callee and every call nested in its arguments
            # (e.g. f(a, g(b))): locals live after the statement and the argument
            # variables must not share slots with any of their locals.
            for callee in _stmt_call_names(st) & valid_callees:
                # the arguments of the statement's own call are not needed any more
                nested: bool = any(callee in _call_names(a) for a in st.args)
                call_live_across.record(caller_name, callee, live | uses,
                                        live | (_used_beside_call(st.args, callee, name_to_id) if nested else set()), st)
            live = live | uses

        elif isinstance(st, AssignStmt):
            uses = _used_locals(st.rhs, name_to_id) | (set() if isinstance(st.lhs, Identifier) else _used_locals(st.lhs, name_to_id))
            defs: set[str] = {name_to_id[st.lhs.name.upper()]} if isinstance(st.lhs, Identifier) and st.lhs.name.upper() in name_to_id else set()
            for callee in _stmt_call_names(st) & valid_callees:
                # Include both argument variables and lhs sub-expressions:
                # all are live AT the call point and must not share slots with callee locals.
                sides: list = [st.rhs] if isinstance(st.lhs, Identifier) else [st.lhs, st.rhs]
                call_live_across.record(caller_name, callee, live | uses, (live - defs) | _used_beside_call(sides, callee, name_to_id), st)
            for d in defs:
                for other in live:
                    _add_edge(d, other, graph, class_key)
            live = (live - defs) | uses

        elif isinstance(st, ReturnStmt):
            live = _used_locals(st.expr, name_to_id)
            calls_in(st.expr, live, set(), st)

        elif isinstance(st, IfStmt):
            branches = block(st.then_body, live, break_live, continue_live) | block(st.else_body or [], live, break_live, continue_live)
            uses = _used_locals(st.cond, name_to_id)
            calls_in(st.cond, branches | uses, branches, st)
            live = uses | branches

        elif isinstance(st, (WhileStmt, RepeatUntilStmt)):
            uses = _used_locals(st.cond, name_to_id)
            head, body_in = loop(st, live | uses | pointers)
            calls_in(st.cond, body_in | live | pointers | uses, body_in | live | pointers, st)
            live = head

        elif isinstance(st, ForStmt):
            # The bound and the step are read in every pass unless they are in hidden variables (temps), the variable
            # is counted in every pass (it has no definition here)
            uses = (_used_locals(st.start, name_to_id) | _used_locals(st.end, name_to_id) | _used_locals(st.step, name_to_id)
                    | _used_locals(st.var, name_to_id) | temps)
            head, _body_in = loop(st, live | uses)
            for callee in (_call_names(st.start) | _call_names(st.end) | _call_names(st.step)) & valid_callees:
                call_live_across.record(caller_name, callee, head, head, st)
            live = head

        elif isinstance(st, SwitchStmt):
            # A branch without BREAK continues with the next one; without DEFAULT no branch
            # needs to be executed.
            merged: set[str] = set() if any(case.is_default for case in st.cases) else set(live)
            next_in = live
            for case in reversed(st.cases):
                next_in = block(case.body, next_in, live, continue_live)    # break inside a switch exits the switch
                merged |= next_in
            uses = _used_locals(st.expr, name_to_id)
            calls_in(st.expr, merged | uses, merged, st)
            live = uses | merged

        elif isinstance(st, (BreakStmt, ContinueStmt)):
            # (sema allows them only inside of a loop, BREAK also inside of a switch)
            live = set(cast(set, break_live if isinstance(st, BreakStmt) else continue_live))

        _add_interference(live, graph, class_key)
        live = live - pointers                  # (set in front of the loop)

    return live


def _liveness_inits(
    locals_list: list,
    live_out: set[str],
    name_to_id: dict[str, str],
    valid_callees: set[str],
    call_live_across: _CallLiveness,
    caller_name: str,
    graph: dict[str, set[str]],
    class_key: dict[str, tuple],
) -> set[str]:
    """Compute live-in set contributed by initializers in reverse order."""
    live = set(live_out)
    for sym in reversed([s for s in locals_list if s.init is not None]):
        uses = _used_locals(sym.init, name_to_id)
        defs: set[str] = {name_to_id[sym.name.upper()]} if sym.name.upper() in name_to_id else set()
        calls: dict[str, Any] = {}          # name → the call, the position for a warning
        walk_initializer(sym.init, on_call_expr=lambda node: calls.setdefault(node.name, node))
        for callee, call in calls.items():
            if callee in valid_callees:
                call_live_across.record(caller_name, callee, live | uses, (live - defs) | _used_beside_call([sym.init], callee, name_to_id), call)
        for d in defs:
            for other in live:
                _add_edge(d, other, graph, class_key)
        live = (live - defs) | uses
    return live         # (pairs that are live together: every local written here gets edges to what is live behind it)


# Warning for recursive calls that destroy a local variable which is still needed.
def _warn_recursion(calls: _CallLiveness, transitive_calls: dict[str, set[str]], routines: dict[str, Any]) -> None:
    """Locals have fixed addresses.  Recursion without such a variable (`if n / f(n - 1)` as the
    last statement) works and is not reported."""
    for (caller, callee), needed in calls.needed.items():
        if caller not in transitive_calls.get(callee, set()):       # (also a routine that calls itself is in its set)
            continue
        by_statement: dict[int, tuple[Any, list[str]]] = {}
        for local_id, st in needed.items():
            node = st if st.line else routines[caller]
            by_statement.setdefault(id(node), (node, []))[1].append(local_id.split("::", 1)[1])
        for node, names in by_statement.values():
            names = [n for n in names if not n.startswith(FOR_TEMP)] or ["a hidden variable of a FOR loop"]
            names = list({"a stored index or pointer" if n.startswith("_ONCE_") else n for n in names})     # (compound_assign.py)
            warn_once(node, f"Recursive call of '{callee}' overwrites {', '.join(sorted(names))} of '{caller}', "
                            "which is needed after the call (local variables are not stored on a stack)")


# JSR to a procedure with #INTERRUPT in an ASM block (calls in ZAP are checked in sema_routine.py).
def _check_no_handler_called(writes: WriteAnalysis, routines: list) -> None:
    """The handler takes one byte more from the stack than JSR puts there.  JMP is allowed: a
    handler may continue in another one."""
    for r in routines:
        for name in sorted(writes.jsr[r.ast.name.upper()] & writes.declared):
            raise SemanticError(f"'{name}' is an interrupt handler (#INTERRUPT) and cannot be called (JSR in '{r.ast.name}')", node=r.ast)


# A routine called by an interrupt handler and by other code exists only once.
def _warn_shared_with_interrupt(contexts: InterruptContexts, touched: set[str], routines: list) -> None:
    """touched: routines that write their own variables or temporaries; the others do no harm."""
    for r in routines:
        name: str = r.ast.name.upper()
        other: int | None = contexts.shared.get(name)
        if other is None or name not in touched:
            continue
        handler: str = contexts.handlers[contexts.number(name) - 1]
        caller: str = f"by '{contexts.handlers[other - 1]}'" if other else "by the main program"
        warn_once(r.ast, f"'{name}' is called by the interrupt handler '{handler}' and {caller}: an interrupt during "
                         "the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)")


def share_locals_liveness(analyzed_procs, analyzed_funcs, for_temp_map: dict[int, set[str]], contexts: InterruptContexts,
                          own_storage: set[str]) -> dict[str, str]:
    """Locals that are never live at the same time share a slot (Symbol.shared_slot); the temporaries of the compiler share
    slots among themselves.  Result: temporary → its slot.  own_storage: routines whose variables are never shared (upper
    case)."""
    routines = [*analyzed_procs, *analyzed_funcs]
    valid_callees = {r.ast.name for r in routines}

    def class_for(sym: Symbol) -> tuple:
        """Only locals of one class share a slot: pointers, arrays (of pointers or not), structs and the other scalars,
        each with one size.  The class decides the segment (zero page or BSS) of the slot."""
        return sym.type.is_pointer, sym.is_array, sym.type.is_struct and not sym.type.is_pointer, sym.size

    # Locals of every routine.  Constants, fixed addresses, ports, static and volatile locals keep their own storage, and
    # so do locals whose address is taken (@x, @arr[i], @s.field): a pointer can reach them at any time, also in callees
    local_info: dict[str, Symbol] = {}
    local_class: dict[str, tuple] = {}
    routine_locals: dict[str, list[str]] = {}
    for r in routines:
        addr_taken: set[str] = address_taken_names(r.ast.body, r.locals)
        ids: list[str] = routine_locals.setdefault(r.ast.name, [])
        for sym in r.symtab.local:              # (parameters, locals and hidden variables)
            local_id = f"{r.ast.name}::{sym.name}"
            if not (sym.is_const or sym.is_static or sym.is_volatile or r.ast.name.upper() in own_storage
                    or sym.name.upper() in addr_taken):
                local_info[local_id] = sym
                local_class[local_id] = class_for(sym)
                ids.append(local_id)

    # The temporaries of the compiler, in zero page: they share slots only among themselves
    for temp_name in ("MATH_STACK", "MATH0", "MATH1", "TMP0", "TMP2", "TMP3", "TMP4"):
        temp_id = f"__SYSTEM__::{temp_name}"
        local_class[temp_id] = ("temp", TEMPS[temp_name])
        routine_locals.setdefault("__SYSTEM__", []).append(temp_id)

    # Liveness + interference
    graph: dict[str, set[str]] = {}
    call_live_across = _CallLiveness()
    for r in routines:
        name_to_id = {local_id.partition("::")[2].upper(): local_id for local_id in routine_locals[r.ast.name]}
        live_after_body = _liveness_block(_routine_stmts(r.ast), set(), name_to_id, valid_callees, call_live_across, r.ast.name,
                                          graph, local_class, for_temp_map=for_temp_map)
        _liveness_inits(r.locals, live_after_body, name_to_id, valid_callees, call_live_across, r.ast.name, graph, local_class)

    # Routines that a routine calls, also through others
    direct_calls: dict[str, set[str]] = {}
    for (caller, callee) in call_live_across.keys():
        direct_calls.setdefault(caller, set()).add(callee)
    transitive_calls: dict[str, set[str]] = {}
    for caller in valid_callees:
        reached: set[str] = set()
        todo: list[str] = [*direct_calls.get(caller, ())]
        while todo:
            if (callee := todo.pop()) not in reached:
                reached.add(callee)
                todo += direct_calls.get(callee, ())
        transitive_calls[caller] = reached

    _warn_recursion(call_live_across, transitive_calls, {r.ast.name: r.ast for r in routines})

    # Cross-call interference: locals live across a call interfere with callee locals
    # AND all transitively called locals.
    for (caller, callee), live_ids in call_live_across.items():
        for routine in {callee} | transitive_calls[callee]:
            for caller_id in live_ids:
                for callee_id in routine_locals[routine]:
                    _add_edge(caller_id, callee_id, graph, local_class)

    # All parameters of a routine are live at its entry, also those that it never reads: the caller stores all of them
    param_ids: dict[str, list[str]] = {}
    for r in routines:
        pids = param_ids[r.ast.name] = [pid for prm in r.ast.params if (pid := f"{r.ast.name}::{prm.name}") in local_info]
        _add_interference(set(pids), graph, local_class)

    # --- Cross-callee parameter interference (sibling-call protection) ---
    # When evaluating arguments for foo(a0, a1, ..., an), the codegen stores
    # each memory-param result into foo's parameter slots left-to-right.
    # If arg aj contains a call to bar(), bar's locals/params may share an
    # __LVSLOT with foo's earlier params (p0..pj-1).  We add interference
    # edges between foo's params that precede any call-containing arg and
    # the locals/params of every function called in that later arg.
    def _add_sibling_edges_for_call(call) -> None:
        """For a call foo(a0, ..., an), add interference edges for the
        sibling-call pattern: params of foo that precede a call-containing
        arg must interfere with all locals of functions called in that arg."""
        pids = param_ids.get(call.name, [])
        for j, arg in enumerate(call.args):
            for nested in _call_names(arg) & valid_callees:
                for routine in {nested} | transitive_calls[nested]:
                    for earlier in pids[:j]:
                        for other in routine_locals[routine]:
                            _add_edge(earlier, other, graph, local_class)

    for r in routines:
        for st in r.ast.body:
            walk_stmt(st, on_call_stmt=_add_sibling_edges_for_call, on_call_expr=_add_sibling_edges_for_call)

    # System temps MUST have mutual interference because they can be used
    # simultaneously during expression evaluation (e.g., __ARRCPY uses __TMP0, __TMP2, __TMP3 together)
    system_ids = routine_locals["__SYSTEM__"]
    _add_interference(set(system_ids), graph, local_class)

    # Interrupt handlers can come at any time: nothing of one context is shared with another
    groups: dict[int, list[str]] = {}
    for routine, ids in routine_locals.items():
        groups.setdefault(contexts.number(routine), []).extend(ids)
    for ids, others in combinations(groups.values(), 2):
        for a in ids:
            for b in others:
                _add_edge(a, b, graph, local_class)

    # Greedy coloring per class: the locals with the most conflicts first, each one gets the lowest color that none of its
    # neighbors has; the locals of one color share a slot (also a single one: one way of naming)
    by_class: dict[tuple, list[str]] = {}
    for local_id, key in local_class.items():
        by_class.setdefault(key, []).append(local_id)
    slots: list[list[str]] = []
    for ids in by_class.values():
        ids.sort(key=lambda i: len(graph.get(i, set())), reverse=True)
        color_of: dict[str, int] = {}
        for local_id in ids:
            taken: set[int] = {color_of[n] for n in graph.get(local_id, set()) if n in color_of}
            color_of[local_id] = next(c for c in count() if c not in taken)
        groups: dict[int, list[str]] = {}
        for local_id, color in color_of.items():
            groups.setdefault(color, []).append(local_id)
        slots += [groups[color] for color in sorted(groups)]
    slot_of: dict[str, str] = {local_id: f"__LVSLOT_{n}" for n, group in enumerate(slots, 1) for local_id in group}
    for local_id, sym in local_info.items():
        sym.shared_slot = slot_of[local_id]
    return {temp_id.partition("::")[2]: slot_of[temp_id] for temp_id in system_ids}


def _predeclare_for_loop_temps(analyzed_procs, analyzed_funcs, func_table, struct_registry, cg: CodeGen) -> dict[int, set[str]]:
    """Hidden variables of loops, before the liveness analysis, which gives them their places: the bound and the step of a FOR
    loop that are neither a constant nor a variable the loop cannot change (CodeGen.for_operand_needs_temp, the code
    generator takes them from here), and the hidden pointers and offsets of all loops (codegen_loops).  The keys are
    id(loop statement)."""
    for_temp_map: dict[int, set[str]] = {}
    count: int = 0

    def declare_temp(r, kind: str, type_base: str, is_pointer: bool = False, optional: bool = False) -> str:
        """kind: END, STEP, PTR or OFS.  optional: see Symbol.is_loop_pointer."""
        nonlocal count
        count += 1
        name: str = for_temp_name(kind, count)
        r.symtab.local.define(Symbol(name=name, type=SemType(type_base, is_pointer), is_const=False, const_value=None, is_array=False,
                                     init=None, address=None, is_volatile=False, proc_name=r.ast.name, array_dims=None,
                                     is_loop_pointer=optional))
        return name

    def scan_stmts(stmts: list, tc: ExprTypeChecker, r) -> None:
        """The FOR loops of the statements, also nested ones."""
        for st in stmts:
            if isinstance(st, ForStmt):
                var_t = tc.check(st.var).sem_type
                for kind, operand in (("END", st.end), ("STEP", st.step)):
                    if CodeGen.for_operand_needs_temp(operand, cast(SymbolTable, tc.symtab), st, cg.writes):
                        name = declare_temp(r, kind, CodeGen.for_temp_type(var_t, tc.check(operand).sem_type))
                        for_temp_map.setdefault(id(st), set()).add(name)
            for body in stmt_bodies(st):
                scan_stmts(body, tc, r)

    for routine in list(analyzed_procs) + list(analyzed_funcs):
        cg.writes.enter(routine)
        scan_stmts(routine.ast.body, ExprTypeChecker(routine.symtab, func_table, struct_registry), routine)
        for st, hidden in cg.loops.plan(routine):
            is_pointer: bool = isinstance(hidden, LoopPointer)
            hidden.name = declare_temp(routine, "PTR" if is_pointer else "OFS", "BYTE", is_pointer=is_pointer, optional=True)
            for_temp_map.setdefault(id(st), set()).add(hidden.name)

    return for_temp_map


# Estimate how often every scalar variable is used; zero page is given out in this order.
def prioritize_for_zeropage(routines: list) -> None:
    """Every use counts 1, ten times more for every loop around it (at most three); a pointer that an asm block uses with
    (pointer),Y comes first of all, assembler needs it in zero page.  It decides only when zero page is too small: between
    pointers, and between the other variables that have no shared slot (global and static ones)."""
    def count(expr: Any, weight: int, symtab: SymbolTable) -> None:
        """Variables in an expression."""
        def on_identifier(node) -> None:
            try:
                symtab.lookup(node.name).zp_priority += weight
            except (KeyError, SemanticError):
                pass            # a routine or a type
        walk_expr(expr, on_identifier=on_identifier)

    def visit(stmts: list, depth: int, symtab: SymbolTable) -> None:
        """Conditions of loops are evaluated in every pass, the start of FOR only once; its bound and step in every pass
        when they are variables (otherwise their hidden variable)."""
        here: int = 10 ** min(depth, 3)
        for st in stmts:
            bodies = stmt_bodies(st)
            loop: bool = isinstance(st, (WhileStmt, RepeatUntilStmt, ForStmt))
            inside: int = 10 ** min(depth + loop, 3)
            if isinstance(st, ForStmt):
                for expr in (st.var, st.var, st.end, st.step):
                    count(expr, inside, symtab)
                count(st.start, here, symtab)
            elif isinstance(st, AsmBlock):
                indirect = {name for part in re.findall(r"\((\w[\w$]*)", st.text) for name in asm_names(part)}
                for name in asm_names(st.text):
                    count(Identifier(name.split("$")[-1]), _ZP_FIRST if name in indirect else here, symtab)
            elif bodies:
                for expr in stmt_exprs(st):
                    count(expr, inside, symtab)
            else:
                walk_stmt(st, on_identifier=lambda node: count(node, here, symtab))
            for body in bodies:
                visit(body, depth + loop, symtab)

    for r in routines:
        visit(_routine_stmts(r.ast), 0, r.symtab)


_ZP_FIRST: int = 10 ** 7        # zero-page priority of a pointer that an asm block uses with (pointer),Y


# #NOEXPORT variables, constants, procedures and functions of .module files → hidden in other files.
def _collect_private_names(program, global_symtab, proc_table, func_table) -> None:
    """The parser hides types only in declarations."""
    is_module = program.debug.get("file_is_module", {})
    for d in program.decls:
        if isinstance(d, Declaration) and d.noexport:
            global_symtab.private.update({x.name.upper(): x.filename for x in d.declarators if is_module.get(x.filename)})
    for p in list(program.decls) + list(program.procs):
        if isinstance(p, (ProcDecl, FuncDecl, EnumDecl, StructDef)) and p.noexport and is_module.get(p.filename):
            table = proc_table if isinstance(p, ProcDecl) else func_table if isinstance(p, FuncDecl) else global_symtab
            table.private[p.name.upper()] = p.filename


# Declaration of scalar constants (no storage, only compile-time values).
def _is_scalar_const(d) -> bool:
    """const byte / word / long / pointer without dimensions."""
    return d.is_const and all(isinstance(x.initializer, ExprInit) for x in d.declarators)    # (an array or struct has a list)


# Enums, struct definitions, constants and global variables: they may refer to each other in any order.
def _analyze_global_decls(program, global_symtab, struct_registry, decl_an) -> None:
    """Enum values and array sizes of fields may contain constants, constants may contain enum
    members and SIZEOF() of types and of variables, sizes and addresses of variables contain constants.
    Items that fail are tried again as long as others succeed; then the first remaining one reports
    its error.  The initializers of variables are checked later (check_initializers)."""
    enum_an = EnumAnalyzer(global_symtab)
    struct_an = StructAnalyzer(struct_registry, global_symtab)
    pending: list[tuple[Callable, Any]] = [(enum_an.analyze, d) for d in program.decls if isinstance(d, EnumDecl)]
    pending += [(struct_an.analyze, d) for d in program.procs if isinstance(d, StructDef)]
    declarations = [d for d in program.decls if isinstance(d, Declaration)]
    pending += [(decl_an.analyze, replace(d, declarators=[x])) for d in declarations if _is_scalar_const(d) for x in d.declarators]
    pending += [(decl_an.analyze, replace(d, declarators=[x])) for d in declarations if not _is_scalar_const(d) for x in d.declarators]
    while pending:
        failed: list[tuple[Callable, Any]] = []
        for analyze, node in pending:
            try:
                analyze(node)
            except SemanticError:
                failed.append((analyze, node))
        if len(failed) == len(pending):
            nodes = [node for _, node in failed]
            _check_circle(nodes)
            analyze, node = failed[_first_without_failed(nodes)]
            analyze(node)
        pending = failed


# Names of constants, types and variables that a part of the program mentions.
def _names_in(node: Any) -> set[str]:
    """Any node or list of nodes."""
    if isinstance(node, Identifier):
        return {node.name.upper()}
    if isinstance(node, (list, tuple)):
        return set().union(*map(_names_in, node))
    return set().union(*(_names_in(getattr(node, f.name)) for f in fields(node))) if is_dataclass(node) else set()


# Name of a global declaration that _analyze_global_decls analyses.
def _decl_name(d: Any) -> str:
    """An enum, a struct, a union or one declarator."""
    return (d.declarators[0] if isinstance(d, Declaration) else d).name.upper()


# Names that a declaration needs before it can be analysed.
def _needs(d: Any) -> set[str]:
    """Of a variable only its sizes and its address; of a struct also the types of its fields that are no pointers."""
    if isinstance(d, Declaration) and not _is_scalar_const(d):
        return _names_in([(x.array_sizes, x.address) for x in d.declarators])
    if isinstance(d, StructDef):
        return _names_in(d) | {f.type.base.upper() for f in d.fields if not f.type.is_pointer}
    return _names_in(d)


# The first of the declarations that failed that waits for none of the others: its own error is the cause.
def _first_without_failed(declarations: list) -> int:
    """There is one: when each one waits for another one, they wait in a circle, which _check_circle() has reported."""
    names = {_decl_name(d) for d in declarations}
    return next(k for k, d in enumerate(declarations) if not (_needs(d) - {_decl_name(d)}) & names)


# Declarations whose values depend on each other.
def _check_circle(declarations: list) -> None:
    """declarations: those that could not be analysed.  Without a circle the first one reports what is missing."""
    by_name = {_decl_name(d): d for d in declarations}
    uses = {name: sorted((_needs(d) & by_name.keys()) - {name} | ({name} if isinstance(d, (Declaration, StructDef)) and name in _needs(d) else set()))
            for name, d in by_name.items()}
    for first in by_name:
        path, seen = [(first, iter(uses[first]))], {first}
        while path:
            name = next(path[-1][1], None)
            if name is None:
                path.pop()
            elif name == first:
                d = by_name[first]
                circle = " -> ".join([n for n, _ in path] + [first])
                raise SemanticError(f"'{first}' depends on itself: {circle}", node=d.declarators[0] if isinstance(d, Declaration) else d)
            elif name not in seen:
                seen.add(name)
                path.append((name, iter(uses[name])))


# The name of an enum is a type with its base type, as in C: `Mode m`, `Mode ^p`, parameters, results, fields.
def _enum_types(program: Program) -> None:
    """Replaced in the declarations before anything else sees them; statements stay the same objects."""
    bases = {d.name.upper(): d.base.upper() for d in program.decls if isinstance(d, EnumDecl)}     # (without a base: byte)

    def base_type(node: Any) -> Any:
        """The replacement of a TypeNode, or None."""
        return replace(node, base=bases[node.base.upper()]) if isinstance(node, TypeNode) and node.base.upper() in bases else None

    moved: list = []
    program.decls = cast(list, transform_tree(program.decls, base_type, moved))
    program.procs = cast(list, transform_tree(program.procs, base_type, moved))


def compile_program(program: Program, *, target_6502: bool, command_line: str, defined_symbols: set[str], enable_peephole: bool, seg_zp: str,
                    seg_bss: str, seg_code: str, module_mode: bool, zp_start: int) -> str:
    """Run the full compile pipeline from AST to assembly output."""
    _enum_types(program)
    check_global_names(program)
    # #COPY: own copies of routines for the interrupt handlers that call them
    make_routine_copies(program)

    # --- symbol tables ---
    global_symtab = SymbolTable()
    proc_table = ProcTable()
    func_table = FuncTable()
    struct_registry = StructRegistry()
    global_symtab.struct_registry = struct_registry     # SIZEOF() in constant expressions
    _collect_private_names(program, global_symtab, proc_table, func_table)

    # --- declarations ---
    decl_an = DeclarationAnalyzer(
        global_symtab,
        struct_registry,
        func_table,
        global_symtab=None,
    )
    _analyze_global_decls(program, global_symtab, struct_registry, decl_an)

    # --- debug info ---
    debug = program.debug

    # Error at the declaration of a global name (debug_map: global_decl_src or proc_src of the parser).
    def _declaration_error(message: str, debug_map: str, name: str) -> SemanticError:
        """At the place of the name, which the parser recorded (file, line, column, text)."""
        filename, line, col, _text = debug[debug_map][name]
        e = SemanticError(message, line=line, col=col)
        e.filename = filename
        return e

    # Names of .define and -D (upper case, as the keys of the symbols): LEX-3
    for name, sym in global_symtab._symbols.items():
        if name in defined_symbols:
            raise _declaration_error(f"{'Constant' if sym.is_const else 'Variable'} '{name}' conflicts with .define symbol", "global_decl_src", name)

    # --- procedures and functions ---
    routine_an = RoutineAnalyzer(proc_table, func_table, global_symtab, struct_registry=struct_registry)
    analyzed_procs = []
    analyzed_funcs = []

    # first pass: register all proc/func signatures
    for p in program.procs:
        if isinstance(p, (ProcDecl, FuncDecl)):
            routine_an.analyze_decl(p)
            if p.name.upper() in defined_symbols:
                kind: str = "Procedure" if isinstance(p, ProcDecl) else "Function"
                raise _declaration_error(f"{kind} '{p.name}' conflicts with .define symbol", "proc_src", p.name)

    global_symtab.routines = (proc_table, func_table)
    # Initializers of globals (they may call functions and use addresses of routines, which are known now); an array field
    # used as a value is its address (array_field_addresses()), also in the symbol, from which the code generator takes it
    global_tc = ExprTypeChecker(global_symtab, func_table, struct_registry)
    for k, d in enumerate(program.decls):
        if isinstance(d, Declaration):
            d = program.decls[k] = cast(Declaration, array_field_addresses(d, global_tc, []))
            for x in d.declarators:
                sym = global_symtab.lookup(x.name)
                if sym.init is not None:
                    sym.init = x.initializer
            decl_an.check_initializers(d)

    # Check for collision with built-in keywords (POKE, PEEK, LOW, HIGH, etc.)
    for p in program.procs:
        if isinstance(p, (ProcDecl, FuncDecl)) and p.name.upper() in BUILTIN_CALLS:
            raise SemanticError(f"'{p.name}' is a built-in keyword and cannot be used as a procedure or function name", node=p)

    # Ensure main() procedure exists (required for initialization code).
    # Skipped in --module mode: module files are library components and never
    # define main() — requiring it would always produce a spurious error.
    if not module_mode and not proc_table.defines("MAIN"):
        raise SemanticError("Program must have a 'main()' procedure", line=1, col=1)

    # second pass: analyze bodies
    for p in program.procs:
        if isinstance(p, (ProcDecl, FuncDecl)):
            analyzed = routine_an.analyze(p)
            (analyzed_procs if isinstance(p, ProcDecl) else analyzed_funcs).append(analyzed)
    stmt_src: dict[int, tuple] = debug["stmt_src"]
    for old, new in routine_an.moved:           # statements with array fields as values (array_field_addresses())
        if id(old) in stmt_src:
            stmt_src[id(new)] = stmt_src[id(old)]

    # --- codegen ---
    # reuse func_table from analysis (already has all functions registered)
    tc = ExprTypeChecker(global_symtab, func_table, struct_registry)
    _fill_default_args(program, analyzed_procs, analyzed_funcs, global_symtab)
    # Dead branches go before the pruning (PROG-1): a routine that only they call is left out, too
    for r in [*analyzed_procs, *analyzed_funcs]:
        r.ast = replace(r.ast, body=dce_block(r.ast.body, stmt_src))
    all_routines = [*analyzed_procs, *analyzed_funcs]
    pruned_procs, pruned_funcs, used_globals, removed_procs = prune_unused(
        program, analyzed_procs, analyzed_funcs, global_symtab
    )
    analyzed_procs, analyzed_funcs = pruned_procs, pruned_funcs

    # Add generated return buffers for struct-returning functions.
    # Must be done AFTER prune_unused so these generated globals are not pruned.
    func_return_buffers: dict[str, tuple[str, StructInfo]] = {}
    for af in analyzed_funcs:
        if af.ret_type.is_struct and not af.ret_type.is_pointer:
            buf = Symbol(name=f"_RETBUF_{af.ast.name}", type=af.ret_type, is_const=False, const_value=None, is_array=False, init=None,
                         address=None, proc_name="", array_dims=None)     # (a name of the user cannot start with `_`)
            global_symtab.define(buf)
            func_return_buffers[af.ast.name] = (buf.asm_name(), cast(StructInfo, af.ret_type.struct_info))

    # Parameters of every routine for the code generator: name → [(name, width, default value, type)]
    def _param_specs(routines) -> dict[str, list[tuple[str, int, object, SemType]]]:
        """The type of a parameter from its declaration."""
        specs: dict[str, list[tuple[str, int, object, SemType]]] = {}
        for r in routines:
            types = [SemType(base=prm.type.base, is_pointer=prm.type.is_pointer, is_struct=struct_registry.is_defined(prm.type.base.upper()),
                             struct_info=struct_registry.lookup(prm.type.base.upper())) for prm in r.ast.params]
            specs[r.ast.name] = [(prm.name, t.width, prm.default_value, t) for prm, t in zip(r.ast.params, types)]
        return specs

    proc_param_specs = _param_specs(analyzed_procs)
    func_param_specs = _param_specs(analyzed_funcs)

    cg = CodeGen(
        global_symtab,
        tc,
        is_65c02=not target_6502,
        used_globals=used_globals,
        debug_info=program.debug,
        command_line=command_line,
        proc_param_specs=proc_param_specs,
        func_param_specs=func_param_specs,
        pruned_procs=removed_procs,
        struct_registry=struct_registry,
        func_return_buffers=func_return_buffers,
        system_temp_slots={},  # Will be updated after liveness analysis
        seg_zp=seg_zp,
        seg_bss=seg_bss,
        seg_code=seg_code,
        zp_start=zp_start,
    )
    for sym in global_symtab:
        cg.check_constant_data(sym)
    for routine in all_routines:
        with cg.scope(routine.symtab):
            for sym in routine.locals:
                cg.check_constant_data(sym)
    cg.pure_asm_funcs = {cg.asm_symbol_name(af.ast.name).upper() for af in analyzed_funcs if getattr(af.ast, 'pure_asm', False)}
    cg.flag_functions = {cg.asm_symbol_name(af.ast.name).upper() for af in analyzed_funcs if not getattr(af.ast, 'pure_asm', False)
                         and af.ret_type.base.upper() == "BYTE" and not af.ret_type.is_pointer}
    # What code outside of this program can use.  The output is one assembler file without .export, so only
    # #KEEP and #EXPORT say that somebody unknown may call a routine or read a variable; a module that is
    # checked alone has unknown callers for all its exported names.
    outside = {r.ast.name for r in list(analyzed_procs) + list(analyzed_funcs) if r.ast.keep or r.ast.export}
    outside |= {sym.name for sym in global_symtab if sym.is_keep or sym.export}
    if module_mode:
        outside |= program.exports & (
            {r.ast.name for r in list(analyzed_procs) + list(analyzed_funcs)} | {sym.name for sym in global_symtab})
    cg.exports = outside

    # Volatile memory (VOL-1; sema marks variables at a fixed address and ports volatile, VOL-6) and ports, known before any
    # code is generated and before the loops are planned: copies of blocks keep their order there, the optimisers do not
    # track it, an access to a port is never moved to another address or done twice (read-modify-write)
    variables: list[Symbol] = [*global_symtab, *(s for r in [*analyzed_procs, *analyzed_funcs] for s in [*r.locals, *r.symtab.local])]
    cg.volatile_labels = {sym.asm_name() for sym in variables if sym.is_volatile}
    cg.port_labels = {sym.asm_name() for sym in variables if sym.is_port}

    prune_unused_locals(analyzed_procs, analyzed_funcs)

    cg.gen_file_header()

    # globals init
    cg.gen_globals_header()
    for sym in global_symtab:
        cg.gen_init(sym)
    
    # Collect and initialize static local variables (initialized once at program start)
    for routine in list(analyzed_procs) + list(analyzed_funcs):
        with cg.scope(routine.symtab):          # (names in the initializer)
            for sym in routine.locals:
                if sym.is_static:
                    cg.gen_init(sym, is_global_init=True)

    # Emit module constructor calls (after all global/static inits), in dependency order
    for ctor in program.constructors:
        cg.emit(f"\tJSR {cg.asm_symbol_name(ctor)}")

    cg.gen_globals_footer()

    # The target of `a[f()] += 1` is evaluated once; hidden variables of loops are declared below, so
    # that the liveness analysis can track all of them
    cg.writes = WriteAnalysis(list(analyzed_procs) + list(analyzed_funcs), list(global_symtab))
    cg.continued_stmts = evaluate_targets_once(
        list(analyzed_procs) + list(analyzed_funcs), lambda r: ExprTypeChecker(r.symtab, func_table, struct_registry),
        cg.writes, cg.stmt_src)
    roots: set[str] = {"MAIN"} | {str(c).upper() for c in program.constructors}
    for sym in list(global_symtab) + [s for r in list(analyzed_procs) + list(analyzed_funcs) for s in r.locals if s.is_static]:
        roots |= {name.upper() for name in _call_names(sym.init)}
    _check_no_handler_called(cg.writes, list(analyzed_procs) + list(analyzed_funcs))
    cg.contexts = InterruptContexts(cg.writes, roots)
    cg.optimize = enable_peephole
    cg.long_functions = {cg.asm_symbol_name(af.ast.name).upper(): af.ast.name for af in analyzed_funcs
                         if af.ret_type.is_long}
    for_temp_map = _predeclare_for_loop_temps(analyzed_procs, analyzed_funcs, func_table, struct_registry, cg)
    # Give CodeGen the map so _get_for_temp_name uses the same IDs as the pre-declarations
    cg.for_temp_map = for_temp_map

    # Liveness-based local sharing (after DCE updates)
    system_temp_slots = share_locals_liveness(analyzed_procs, analyzed_funcs, for_temp_map=for_temp_map, contexts=cg.contexts,
                                                own_storage=cg.writes.called_from_anywhere)
    
    # Update CodeGen with system temp slot assignments
    cg.system_temp_slots = system_temp_slots
    
    # Who gets zero page when there is not enough of it
    prioritize_for_zeropage(list(analyzed_procs) + list(analyzed_funcs))
    
    # Assign zero-page variables before code emission so optimizations can rely on sym.in_zeropage
    cg.place_in_zeropage(list(analyzed_procs), list(analyzed_funcs))
    
    # Now generate code with updated stmt_src
    for p in program.procs:
        if isinstance(p, IncbinDirective):
            cg.emit_incbin(p.filename)
            continue
            
        if isinstance(p, ProcDecl):
            ap = next((ap for ap in analyzed_procs if ap.ast.name == p.name), None)
            if ap:
                cg.gen_routine(ap)
        elif isinstance(p, FuncDecl):
            af = next((af for af in analyzed_funcs if af.ast.name == p.name), None)
            if af:
                cg.gen_routine(af)
    _warn_shared_with_interrupt(cg.contexts, cg.touches_memory, list(analyzed_procs) + list(analyzed_funcs))

    # Keep code legal
    cg.legalize_illegal_ops()

    # Build variable block (now that dynamic temps are known)
    vars_block = cg.gen_vars_block(analyzed_procs, analyzed_funcs)

    # Insert vars in front of the first CODE segment (GLOBAL_START) to keep ZP symbols ahead of use
    code_start: int = next(i for i, ln in enumerate(cg.code) if ln.strip().startswith(f'.segment "{seg_code}"'))
    cg.code = cg.code[:code_start] + vars_block + cg.code[code_start:]

    cg.gen_file_footer()
    # Apply peephole optimizations only when explicitly enabled
    if enable_peephole:
        # regopt.py (values and liveness of registers, flags, memory) and the control-flow
        # passes open opportunities for each other: alternate until nothing changes (a chain of
        # known conditions needs a round for each of them) or a code comes back a second time.
        from regopt import optimize_registers
        volatile_labels = cg.volatile_labels
        procedures = {cg.asm_symbol_name(ap.ast.name) for ap in analyzed_procs}
        handlers = {cg.asm_symbol_name(ap.ast.name) for ap in analyzed_procs if ap.ast.interrupt}
        private, scratch = cg.contexts.private_labels(cg.writes, list(analyzed_procs) + list(analyzed_funcs), list(global_symtab))
        seen: set[tuple[str, ...]] = set()
        while (state := tuple(ln.strip() for ln in cg.code)) not in seen:
            seen.add(state)
            cg.code = optimize_registers(cg.code, is_65c02=cg.is_65c02, volatile_labels=volatile_labels,
                                         procedures=procedures, handlers=handlers, private=private, scratch=scratch)
            cg.code, asm_blocks = hide_asm_blocks(cg.code, cg._instr_byte_size)
            cg.peephole_optimize()
            cg.code = restore_asm_blocks(cg.code, asm_blocks)
        if handlers:
            cg.code = save_fewer_registers(cg.code, handlers, cg.is_65c02)
    # Branch inversion: Bxx skip; JMP target; skip: → B~xx target (always safe,
    # runs unconditionally — saves 3 bytes per inverted branch).
    cg.code, asm_blocks = hide_asm_blocks(cg.code, cg._instr_byte_size)
    cg.code = cg._branch_inversion(cg.code)
    # Post-process assembly text: thread redundant jump chains, then remove
    # labels that became unreferenced as a result.
    from jump_threading import jump_threading
    from label_cleanup import cleanup_labels
    cg.code = restore_asm_blocks(cg.short_jumps(jump_threading(cg.code)), asm_blocks)
    cg.code = _move_equates_up(cleanup_labels(cg.code), seg_code)
    cg.code = _format_assembly(cg.code)
    return "\n".join(cg.code)

