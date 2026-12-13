
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Compilation pipeline orchestrator.

Runs the full sequence: semantic analysis, constant substitution/folding,
dead-code elimination, local-variable liveness sharing, code generation,
and post-processing (peephole, jump threading, label cleanup).
"""

from ast_nodes import Program, ProcDecl, FuncDecl, IncbinDirective, StructDef, EnumDecl, AsmBlock, Declaration, ExprInit
from constsubst import subst_const
from symbols import GLOBAL_SCOPE, SymbolTable, ProcTable, FuncTable, StructRegistry, Symbol, SemType, StructInfo
from sema import DeclarationAnalyzer, StructAnalyzer, UnionAnalyzer, EnumAnalyzer
from sema_expr import ExprTypeChecker
from sema_proc import ProcAnalyzer
from sema_func import FuncAnalyzer
from codegen_expr import CodeGen
from codegen_loops import LoopPointer
from dce import dce_block
from asm_blocks import hide_asm_blocks, restore_asm_blocks
from errors import SemanticError, warn_once
from ast_walker import walk_expr, walk_stmt, walk_initializer, address_taken_names, map_identifiers
from interrupts import InterruptContexts
from write_analysis import WriteAnalysis
from collections import deque
from dataclasses import fields, is_dataclass, replace
from types import SimpleNamespace
from typing import Any, Callable, cast

# Pseudo-function names handled in codegen that are excluded from call-graph
# tracking (they take no real JSR and appear in no proc/func table).
_BUILTIN_CALLS: frozenset = frozenset({"LOW", "HIGH", "SIZEOF", "LOWW", "HIGHW"})


def _make_global_callbacks(ctx, global_symtab):
    """Return (on_identifier, on_call_expr) callbacks for the global-analysis pass.

    Both callbacks populate the mutable ctx dict:
        ctx['used_globals'] — symbol keys of referenced global variables
        ctx['func_calls']   — names of functions called in expressions
    """
    def on_ident(node):
        # Mark global usage (locals shadow automatically via scope lookup).
        key = global_symtab._key(node.name.removeprefix(GLOBAL_SCOPE))
        sym = global_symtab._symbols.get(key)
        if sym is not None and not getattr(sym, "proc_name", ""):
            ctx["used_globals"].add(key)

    def on_call(node):
        if node.name.upper() not in _BUILTIN_CALLS:
            ctx["func_calls"].add(node.name)

    return on_ident, on_call


def _walk_expr(expr, ctx, global_symtab):
    """Walk an expression, recording global variable usage and function call
    names into ctx['used_globals'] and ctx['func_calls'].

    Traversal is handled by walk_expr() in ast_walker.py; this wrapper
    supplies the Identifier and CallExpr callbacks for the global-analysis pass.
    """
    on_ident, on_call = _make_global_callbacks(ctx, global_symtab)
    walk_expr(expr, on_identifier=on_ident, on_call_expr=on_call)


def _walk_stmt(stmt, ctx, global_symtab):
    """Walk a statement tree, recording global variable usage and proc/func
    call names into ctx['used_globals'], ctx['proc_calls'], ctx['func_calls'].

    Traversal is handled by walk_stmt() in ast_walker.py; this wrapper
    supplies the Identifier, CallExpr, and CallStmt callbacks for the
    global-analysis pass.

    Names in ASM blocks count as used globals and called routines, so that what is
    used only from inline assembly is not pruned.
    """
    on_ident, on_call_e = _make_global_callbacks(ctx, global_symtab)

    def on_call_s(node):
        # Parser emits CallStmt for both proc calls and func calls used as
        # statements (return value discarded).  Add to both sets so prune_unused
        # finds functions that are only called this way.
        ctx["proc_calls"].add(node.name)
        ctx["func_calls"].add(node.name)

    def on_asm(names):
        ctx["used_globals"].update(n for n in names if n in global_symtab._symbols)
        ctx["proc_calls"].update(names)
        ctx["func_calls"].update(names)

    walk_stmt(stmt, on_call_stmt=on_call_s, on_identifier=on_ident, on_call_expr=on_call_e, on_asm=on_asm)


# Statements of a routine; the body of an #ASM routine is one ASM block.
def _routine_stmts(ast) -> list:
    """Used by the analyses that have to see calls and names in assembler text."""
    return ast.body + [AsmBlock(ast.asm_body)] if getattr(ast, "pure_asm", False) else ast.body


def _walk_initializer(init, ctx, global_symtab):
    """Walk an initializer, recording global variable usage and function call
    names into ctx['used_globals'] and ctx['func_calls'].

    Traversal is handled by walk_initializer() in ast_walker.py; this wrapper
    supplies the Identifier and CallExpr callbacks for the global-analysis pass.
    """
    on_ident, on_call = _make_global_callbacks(ctx, global_symtab)
    walk_initializer(init, on_identifier=on_ident, on_call_expr=on_call)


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
    """Prune unreachable procedures/functions and unused globals."""
    # Defensive checks: ensure analyzers returned valid results
    none_proc_indices = [i for i, p in enumerate(analyzed_procs) if p is None]
    if none_proc_indices:
        # Try to provide helpful context: map indices back to source PROC names when available
        proc_names = [ (program.procs[i].name if i < len(program.procs) and hasattr(program.procs[i], 'name') else None) for i in none_proc_indices ]
        raise RuntimeError(f"Internal compiler error: analyzed_procs contains None at indices {none_proc_indices}, corresponding to source procs {proc_names}")
    none_func_indices = [i for i, f in enumerate(analyzed_funcs) if f is None]
    if none_func_indices:
        func_names = [ (program.procs[i].name if i < len(program.procs) and hasattr(program.procs[i], 'name') else None) for i in none_func_indices ]
        raise RuntimeError(f"Internal compiler error: analyzed_funcs contains None at indices {none_func_indices}, corresponding to source procs {func_names}")

    proc_map = {p.ast.name: p for p in analyzed_procs if p is not None}
    func_map = {f.ast.name: f for f in analyzed_funcs if f is not None}
    all_proc_names = set(proc_map.keys())

    referenced_globals: set[str] = set()
    fixed_globals: set[str] = set(
        name
        for name, sym in list(global_symtab._symbols.items())
        if getattr(sym, "proc_name", "") == "" and sym.address is not None
    )

    ctx = {
        "used_globals": referenced_globals,
        "proc_calls": set(),
        "func_calls": set(),
    }

    # Seed with MAIN and any kept procs/constructors
    constructors = set(getattr(program, "constructors", []) or [])
    keep_procs = {p.ast.name for p in analyzed_procs if getattr(p.ast, "keep", False)}
    reachable_procs = set(["MAIN"]) | constructors | keep_procs
    reachable_funcs = set()

    # Global initializers and declarations may reference globals/funcs
    for decl in program.decls:
        # Skip items that are not variable declarations (e.g., EnumDecl, StructDef, directives)
        if not hasattr(decl, 'declarators'):
            continue
        for d in decl.declarators:
            if d.address is not None:
                _walk_expr(d.address, ctx, global_symtab)
            if d.array_size is not None:
                _walk_expr(d.array_size, ctx, global_symtab)
            if d.initializer is not None:
                _walk_initializer(d.initializer, ctx, global_symtab)
            # Declarator's own symbol should be kept if referenced via init above

    proc_queue = deque(sorted(reachable_procs))
    func_queue = deque()

    while proc_queue or func_queue:
        if proc_queue:
            pname = proc_queue.popleft()
            proc = proc_map.get(pname)
            if proc is None:
                continue
            # Local declarations can reference globals in initializers/addresses
            for decl in proc.ast.locals:
                for d in decl.declarators:
                    if d.address is not None:
                        _walk_expr(d.address, ctx, global_symtab)
                    if d.array_size is not None:
                        _walk_expr(d.array_size, ctx, global_symtab)
                    if d.initializer is not None:
                        _walk_initializer(d.initializer, ctx, global_symtab)
            for st in _routine_stmts(proc.ast):
                _walk_stmt(st, ctx, global_symtab)
            for called in ctx["proc_calls"]:
                if called not in reachable_procs:
                    reachable_procs.add(called)
                    proc_queue.append(called)
            for fcalled in ctx["func_calls"]:
                if fcalled not in reachable_funcs:
                    reachable_funcs.add(fcalled)
                    func_queue.append(fcalled)
            ctx["proc_calls"].clear()
            ctx["func_calls"].clear()
        else:
            fname = func_queue.popleft()
            func = func_map.get(fname)
            if func is None:
                continue
            # Local declarations can reference globals in initializers/addresses
            for decl in func.ast.locals:
                for d in decl.declarators:
                    if d.address is not None:
                        _walk_expr(d.address, ctx, global_symtab)
                    if d.array_size is not None:
                        _walk_expr(d.array_size, ctx, global_symtab)
                    if d.initializer is not None:
                        _walk_initializer(d.initializer, ctx, global_symtab)
            for st in _routine_stmts(func.ast):
                _walk_stmt(st, ctx, global_symtab)
            for called in ctx["proc_calls"]:
                if called not in reachable_procs:
                    reachable_procs.add(called)
                    proc_queue.append(called)
            for fcalled in ctx["func_calls"]:
                if fcalled not in reachable_funcs:
                    reachable_funcs.add(fcalled)
                    func_queue.append(fcalled)
            ctx["proc_calls"].clear()
            ctx["func_calls"].clear()

    # Filter globals to only used (referenced) or fixed-address or have initializers
    global_symtab._symbols = {
        name: sym
        for name, sym in global_symtab._symbols.items()
        if getattr(sym, "proc_name", "") != "" or name in referenced_globals or name in fixed_globals or getattr(sym, "init", None) is not None or getattr(sym, 'is_keep', False)
    }

    # Filter procs/funcs
    pruned_procs = [p for p in analyzed_procs if p.ast.name in reachable_procs or getattr(p.ast, 'keep', False)]
    pruned_funcs = [f for f in analyzed_funcs if f.ast.name in reachable_funcs or getattr(f.ast, 'keep', False)]

    removed_procs = sorted(
        name for name in all_proc_names
        if name not in reachable_procs and not (proc_map.get(name) and getattr(proc_map[name].ast, 'keep', False))
    )

    return pruned_procs, pruned_funcs, referenced_globals, removed_procs


import re as _re
_SOURCE_COMMENT_RE: _re.Pattern[str] = _re.compile(r'^;\s+\S+\.zap\s+\d+:')
_STRIP_MARKERS: frozenset[str] = frozenset({"; __ZAPC_FOOTER_BLOCK__"})


def _is_source_comment(ln: str) -> bool:
    """Return True if ln is a source-path comment emitted by gen_proc()."""
    return bool(_SOURCE_COMMENT_RE.match(ln))


def _format_assembly(lines: list[str], *, seg_zp: str = "ZEROPAGE", seg_bss: str = "BSS") -> list[str]:
    """Compact and reformat assembly output for readability."""
    flat: list[str] = []
    for line in lines:
        parts = line.splitlines()
        if not parts:
            flat.append("")
        else:
            flat.extend(parts)

    # Change 1: strip internal ; ZAP_EXPORTS comment from final output
    flat = [ln for ln in flat if not ln.strip().startswith("; ZAP_EXPORTS")]

    compact = [ln for ln in flat if ln.strip() != ""]

    def is_block_start(ln: str) -> bool:
        """Check whether a line starts a new assembly block."""
        stripped = ln.strip()
        return (
            stripped.startswith("; -- Procedure ") or   # procedures
            stripped.startswith("; -- Function ") or    # functions
            stripped.startswith(".segment ") or          # Change 2: all .segment directives
            stripped in _STRIP_MARKERS                   # Change 3: footer routine markers
        )

    out: list[str] = []
    in_asm_block: str | bool = False
    for ln in compact:
        stripped = ln.strip()

        # Track ASM_BLOCK regions — suppress blank-line insertion inside them.
        # Stay suppressed for the .segment restore line that follows ASM_BLOCK_END.
        _was_asm_cooldown: bool = (in_asm_block == "cooldown")
        if stripped == "; ASM_BLOCK_BEGIN":
            in_asm_block = "inside"
        elif stripped == "; ASM_BLOCK_END":
            in_asm_block = "cooldown"  # suppress blanks for the next .segment restore
        elif in_asm_block == "cooldown":
            in_asm_block = False

        # Change 3: footer block marker — insert 2 blank lines then discard the marker
        if stripped in _STRIP_MARKERS:
            if out:
                out.append("")
                out.append("")
            continue

        is_proc_or_func = (
            ln.startswith("; -- Procedure ") or
            ln.startswith("; -- Function ")
        )

        if is_block_start(ln) and out and not in_asm_block and not _was_asm_cooldown:
            # Change 4: if the last emitted line is a source-path comment and we're
            # about to open a procedure/function block, move the comment to sit
            # directly above the header (after the 2 blank lines + divider).
            if is_proc_or_func and _is_source_comment(out[-1]):
                src_comment = out.pop()
                out.append("")
                out.append("")
                out.append("; ---------------------------------------------------------------------------")
                out.append(src_comment)
                # No extra blanks — the comment now immediately precedes the header
            elif is_proc_or_func:
                out.append("")
                out.append("")
                out.append("; ---------------------------------------------------------------------------")
            else:
                out.append("")
                out.append("")

        out.append(ln)

    # Normalize bare #0 immediate to #$00 for consistent hex formatting
    out = [_re.sub(r'#0\b', '#$00', ln) for ln in out]
    return out


def _sym_size(sym: 'Symbol') -> int:
    """Return the storage size in bytes for a symbol.

    Covers arrays (total size), structs (struct_info.size), pointers (width),
    and plain scalars (width).  Used by share_locals_liveness and
    prioritize_locals_to_zp for slot-size calculations.
    """
    if sym.is_array:
        return sym.get_total_array_size()
    if sym.type.is_pointer:
        return sym.type.width
    if sym.type.is_struct and sym.type.struct_info:
        return sym.type.struct_info.size
    return sym.type.width


def _walk_stmt_locals(stmt, used: set[str], local_symtab):
    """Walk a statement, collecting referenced local symbol keys into `used`.

    Traversal is handled by walk_stmt() in ast_walker.py; this wrapper
    supplies the Identifier callback for the local-symbol-collection pass.
    """
    def on_ident(node):
        if local_symtab._key(node.name) in local_symtab._symbols:
            used.add(local_symtab._key(node.name))

    def on_asm(names):
        used.update(n.split("$", 1)[1] for n in names if n.startswith(f"{local_symtab._proc_name.upper()}$"))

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


def prune_unused_locals(analyzed_procs, analyzed_funcs):
    """Remove unused local symbols from analyzed procs and funcs."""
    def prune_one(body, locals_list, local_symtab, params):
        """Prune a single routine's locals based on usage in its body."""
        used: set[str] = set(p.name for p in params)  # always keep params

        for sym in locals_list:
            if sym.init is not None:
                _walk_initializer_locals(sym.init, used, local_symtab)

        for st in body:
            _walk_stmt_locals(st, used, local_symtab)

        def _should_keep(sym) -> bool:
            return (
                sym.name in used
                or sym.address is not None   # fixed-address locals
                or getattr(sym, 'is_keep', False)  # #keep locals (may only appear in ASM blocks)
            )

        new_symbols = {
            name: sym
            for name, sym in local_symtab._symbols.items()
            if _should_keep(sym)
        }
        local_symtab._symbols = new_symbols
        return [sym for sym in locals_list if _should_keep(sym)]

    for ap in analyzed_procs:
        ap.locals = prune_one(ap.ast.body, ap.locals, ap.symtab.local, ap.ast.params)

    for af in analyzed_funcs:
        af.locals = prune_one(af.ast.body, af.locals, af.symtab.local, af.ast.params)


def _expr_used_locals(expr, name_to_id: dict[str, str]) -> set[str]:
    """Return IDs of local variables referenced by an expression.

    Looks up each Identifier in name_to_id (keys are upper-cased names) and
    collects the corresponding slot IDs.  Traversal via walk_expr() in
    ast_walker.py.
    """
    used: set[str] = set()
    if expr is None:
        return used

    def on_ident(node):
        key = node.name.upper() if isinstance(node.name, str) else node.name
        local_id = name_to_id.get(key)
        if local_id:
            used.add(local_id)

    walk_expr(expr, on_identifier=on_ident)
    return used


def _init_used_locals(init, name_to_id: dict[str, str]) -> set[str]:
    """Return IDs of local variables referenced by an initializer.

    Traversal via walk_initializer() in ast_walker.py.
    """
    used: set[str] = set()
    if init is None:
        return used

    def on_ident(node):
        key = node.name.upper() if isinstance(node.name, str) else node.name
        local_id = name_to_id.get(key)
        if local_id:
            used.add(local_id)

    walk_initializer(init, on_identifier=on_ident)
    return used


def _expr_call_names(expr) -> set[str]:
    """Return all function/procedure names called within an expression.

    Includes nested calls (e.g. f(g(x)) returns both 'f' and 'g').
    Traversal via walk_expr() in ast_walker.py.
    """
    calls: set[str] = set()
    if expr is None:
        return calls
    walk_expr(expr, on_call_expr=lambda node: calls.add(node.name))
    return calls


def _init_call_names(init) -> set[str]:
    """Return all function/procedure names called within an initializer.

    Traversal via walk_initializer() in ast_walker.py.
    """
    calls: set[str] = set()
    if init is None:
        return calls
    walk_initializer(init, on_call_expr=lambda node: calls.add(node.name))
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
    live_list = list(live_set)
    for i in range(len(live_list)):
        a = live_list[i]
        for j in range(i + 1, len(live_list)):
            b = live_list[j]
            if class_key.get(a) != class_key.get(b):
                continue
            graph.setdefault(a, set()).add(b)
            graph.setdefault(b, set()).add(a)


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
    """`n * f(n - 1)` → n, `f(n - 1)` → nothing."""
    from ast_nodes import CallExpr, IntLiteral

    def without_args(node: Any) -> Any:
        """Copy of an expression with the calls of callee replaced by 0."""
        if isinstance(node, CallExpr) and node.name == callee:
            return IntLiteral(0)
        if isinstance(node, list):
            return [without_args(v) for v in node]
        if not is_dataclass(node) or isinstance(node, type):
            return node
        return replace(node, **{f.name: without_args(getattr(node, f.name)) for f in fields(node)})

    used: set[str] = set()
    for e in exprs:
        used |= _expr_used_locals(without_args(e), name_to_id)
    return used


def _liveness_block(
    statements: list,
    live_out: set[str],
    name_to_id: dict[str, str],
    valid_callees: set[str],
    call_live_across: _CallLiveness,
    caller_name: str,
    graph: dict[str, set[str]],
    class_key: dict[str, tuple],
    for_temp_map: dict[int, set[str]] | None = None,
    break_live: set[str] | None = None,
    continue_live: set[str] | None = None,
) -> set[str]:
    """Compute live-in set for a statement block and build interference graph."""
    from ast_nodes import (
        CallStmt, AssignStmt, ReturnStmt, IfStmt, WhileStmt, RepeatUntilStmt, ForStmt, SwitchStmt,
        BreakStmt, ContinueStmt, Identifier, AsmBlock
    )

    live: set[str] = set(live_out)

    def loop_pointers(st) -> set[str]:
        """Hidden pointers and offsets of a loop: set in front of it, needed until its end."""
        names = (for_temp_map or {}).get(id(st), set())
        return {name_to_id[n.upper()] for n in names if n.startswith(("FOR_PTR_", "FOR_OFS_")) and n.upper() in name_to_id}

    for st in reversed(statements):
        if isinstance(st, AsmBlock):
            live = set(name_to_id.values()) | live
            _add_interference(live, graph, class_key)
            for callee in _stmt_call_names(st) & valid_callees:
                call_live_across.record(caller_name, callee, live)
            continue

        if isinstance(st, CallStmt):
            uses: set[str] = set()
            for a in st.args:
                uses |= _expr_used_locals(a, name_to_id)
            # The statement's own callee and every call nested in its arguments
            # (e.g. f(a, g(b))): locals live after the statement and the argument
            # variables must not share slots with any of their locals.
            for callee in _stmt_call_names(st):
                if callee in valid_callees:
                    # the arguments of the statement's own call are not needed any more
                    nested: bool = any(callee in _expr_call_names(a) for a in st.args)
                    call_live_across.record(caller_name, callee, live | uses,
                                            live | (_used_beside_call(st.args, callee, name_to_id) if nested else set()), st)
            live = live | uses
            _add_interference(live, graph, class_key)
            continue

        if isinstance(st, AssignStmt):
            uses_rhs = _expr_used_locals(st.rhs, name_to_id)
            uses_lhs = set()
            if not isinstance(st.lhs, Identifier):
                uses_lhs = _expr_used_locals(st.lhs, name_to_id)

            defs: set[str] = set()
            if isinstance(st.lhs, Identifier):
                key = st.lhs.name.upper() if isinstance(st.lhs.name, str) else st.lhs.name
                if key in name_to_id:
                    defs.add(name_to_id[key])

            for callee in _stmt_call_names(st):
                if callee in valid_callees:
                    # Include both argument variables (uses_rhs) and lhs sub-expressions:
                    # all are live AT the call point and must not share slots with callee locals.
                    sides: list = [st.rhs] if defs or isinstance(st.lhs, Identifier) else [st.lhs, st.rhs]
                    call_live_across.record(caller_name, callee, live | uses_lhs | uses_rhs,
                                            (live - defs) | _used_beside_call(sides, callee, name_to_id), st)

            for d in defs:
                for l in live:
                    _add_edge(d, l, graph, class_key)
            live = (live - defs) | uses_rhs | uses_lhs
            _add_interference(live, graph, class_key)
            continue

        if isinstance(st, ReturnStmt):
            uses = _expr_used_locals(st.expr, name_to_id)
            call_names = _stmt_call_names(st)
            for callee in call_names:
                if callee in valid_callees:
                    call_live_across.record(caller_name, callee, uses, _used_beside_call([st.expr], callee, name_to_id), st)
            live = uses
            _add_interference(live, graph, class_key)
            continue

        if isinstance(st, IfStmt):
            then_in = _liveness_block(
                st.then_body,
                live,
                name_to_id,
                valid_callees,
                call_live_across,
                caller_name,
                graph,
                class_key,
                for_temp_map=for_temp_map,
                break_live=break_live,
                continue_live=continue_live,
            )
            else_in = live
            if st.else_body:
                else_in = _liveness_block(
                    st.else_body,
                    live,
                    name_to_id,
                    valid_callees,
                    call_live_across,
                    caller_name,
                    graph,
                    class_key,
                    for_temp_map=for_temp_map,
                    break_live=break_live,
                    continue_live=continue_live,
                )
            cond_uses = _expr_used_locals(st.cond, name_to_id)
            cond_calls = _expr_call_names(st.cond)
            cond_live_out = then_in | else_in
            for callee in cond_calls:
                if callee in valid_callees:
                    call_live_across.record(caller_name, callee, cond_live_out | cond_uses, cond_live_out | _used_beside_call([st.cond], callee, name_to_id), st)
            live = cond_uses | cond_live_out
            _add_interference(live, graph, class_key)
            continue

        if isinstance(st, WhileStmt):
            cond_uses = _expr_used_locals(st.cond, name_to_id)
            pointers = loop_pointers(st)
            loop_live_in = live | cond_uses | pointers  # the body need not be executed at all
            while True:
                body_in = _liveness_block(
                    st.body,
                    loop_live_in,
                    name_to_id,
                    valid_callees,
                    call_live_across,
                    caller_name,
                    graph,
                    class_key,
                    for_temp_map=for_temp_map,
                    break_live=live,
                    continue_live=loop_live_in,
                )
                if body_in <= loop_live_in:
                    break
                loop_live_in = loop_live_in | body_in
            cond_calls = _expr_call_names(st.cond)
            cond_live_out = body_in | live | pointers
            for callee in cond_calls:
                if callee in valid_callees:
                    call_live_across.record(caller_name, callee, cond_live_out | cond_uses, cond_live_out | _used_beside_call([st.cond], callee, name_to_id), st)
            live = loop_live_in
            _add_interference(live, graph, class_key)
            live = live - pointers
            continue

        if isinstance(st, RepeatUntilStmt):
            cond_uses = _expr_used_locals(st.cond, name_to_id)
            pointers = loop_pointers(st)
            loop_live_in = live | cond_uses | pointers  # at the condition (also after CONTINUE)
            while True:
                body_in = _liveness_block(
                    st.body,
                    loop_live_in,
                    name_to_id,
                    valid_callees,
                    call_live_across,
                    caller_name,
                    graph,
                    class_key,
                    for_temp_map=for_temp_map,
                    break_live=live,
                    continue_live=loop_live_in,
                )
                if body_in <= loop_live_in:
                    break
                loop_live_in = loop_live_in | body_in
            cond_calls = _expr_call_names(st.cond)
            cond_live_out = body_in | live | pointers
            for callee in cond_calls:
                if callee in valid_callees:
                    call_live_across.record(caller_name, callee, cond_live_out | cond_uses, cond_live_out | _used_beside_call([st.cond], callee, name_to_id), st)
            live = loop_live_in
            _add_interference(live, graph, class_key)
            live = live - pointers
            continue

        if isinstance(st, ForStmt):
            loop_uses = _expr_used_locals(st.start, name_to_id)
            loop_uses |= _expr_used_locals(st.end, name_to_id)
            if st.step is not None:
                loop_uses |= _expr_used_locals(st.step, name_to_id)
            
            # Model implicit assignment: for_end_temp = end_expr
            # This allows for_end_temp to share slots with end_expr locals after they're consumed
            for_end_defs: set[str] = set()
            if for_temp_map is not None:
                temp_names = for_temp_map.get(id(st))
                if temp_names:
                    for temp_name in temp_names:
                        # FOR_END_* temps are implicitly assigned from end expression
                        if "END" in temp_name.upper():
                            key = temp_name.upper() if isinstance(temp_name, str) else temp_name
                            if key in name_to_id:
                                for_end_defs.add(name_to_id[key])
                        else:
                            # FOR_STEP_* temps are used in loop body
                            key = temp_name.upper() if isinstance(temp_name, str) else temp_name
                            if key in name_to_id:
                                loop_uses.add(name_to_id[key])
            
            # Add edges from for_end_temp defs to live-out before assignment
            end_uses = _expr_used_locals(st.end, name_to_id)
            for d in for_end_defs:
                for l in live:
                    _add_edge(d, l, graph, class_key)
            # The for_end_temp is defined, but end_expr locals are used (don't remove them)
            # They may still be needed if referenced in loop body
            loop_uses = loop_uses | for_end_defs
            
            # Be conservative: treat loop var as used by control logic
            key = st.var.name.upper() if isinstance(st.var.name, str) else st.var.name
            if key in name_to_id:
                loop_uses.add(name_to_id[key])

            loop_calls = _expr_call_names(st.start) | _expr_call_names(st.end)
            if st.step is not None:
                loop_calls |= _expr_call_names(st.step)

            loop_live_in = live | loop_uses     # the body need not be executed at all
            while True:
                body_in = _liveness_block(
                    st.body,
                    loop_live_in,
                    name_to_id,
                    valid_callees,
                    call_live_across,
                    caller_name,
                    graph,
                    class_key,
                    for_temp_map=for_temp_map,
                    break_live=live,
                    continue_live=loop_live_in,
                )
                if body_in <= loop_live_in:
                    break
                loop_live_in = loop_live_in | body_in

            for callee in loop_calls:
                if callee in valid_callees:
                    call_live_across.record(caller_name, callee, loop_live_in | loop_uses, loop_live_in, st)

            live = loop_live_in
            _add_interference(live, graph, class_key)
            live = live - loop_pointers(st)
            continue

        if isinstance(st, SwitchStmt):
            # A branch without BREAK continues with the next one; without DEFAULT no branch
            # needs to be executed.
            merged: set[str] = set() if any(case.is_default for case in st.cases) else set(live)
            next_in = live
            for case in reversed(st.cases):
                next_in = _liveness_block(
                    case.body,
                    next_in,
                    name_to_id,
                    valid_callees,
                    call_live_across,
                    caller_name,
                    graph,
                    class_key,
                    for_temp_map=for_temp_map,
                    break_live=live,  # break inside a switch exits the switch
                    continue_live=continue_live,
                )
                merged |= next_in
            cond_uses = _expr_used_locals(st.expr, name_to_id)
            cond_calls = _expr_call_names(st.expr)
            for callee in cond_calls:
                if callee in valid_callees:
                    call_live_across.record(caller_name, callee, merged | cond_uses, merged | _used_beside_call([st.expr], callee, name_to_id), st)
            live = cond_uses | merged
            _add_interference(live, graph, class_key)
            continue

        if isinstance(st, BreakStmt):
            live = set(break_live or set())
            _add_interference(live, graph, class_key)
            continue

        if isinstance(st, ContinueStmt):
            live = set(continue_live or set())
            _add_interference(live, graph, class_key)
            continue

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
    for sym in reversed(locals_list):
        init = getattr(sym, "init", None)
        if init is None:
            continue

        uses = _init_used_locals(init, name_to_id)
        defs: set[str] = set()
        key = sym.name.upper() if isinstance(sym.name, str) else sym.name
        if key in name_to_id:
            defs.add(name_to_id[key])
        for callee in _init_call_names(init):
            if callee in valid_callees:
                call_live_across.record(caller_name, callee, live, live - defs, init)

        for d in defs:
            for l in live:
                _add_edge(d, l, graph, class_key)

        live = (live - defs) | uses
        _add_interference(live, graph, class_key)

    return live


# Warning for recursive calls that destroy a local variable which is still needed.
def _warn_recursion(calls: _CallLiveness, transitive_calls: dict[str, set[str]], routines: dict[str, Any]) -> None:
    """Locals have fixed addresses.  Recursion without such a variable (`if n / f(n - 1)` as the
    last statement) works and is not reported."""
    for (caller, callee), needed in calls.needed.items():
        if caller != callee and caller not in transitive_calls.get(callee, set()):
            continue
        by_statement: dict[int, tuple[Any, list[str]]] = {}
        for local_id, st in needed.items():
            node = st if getattr(st, "line", 0) else routines[caller]
            by_statement.setdefault(id(node), (node, []))[1].append(local_id.split("::", 1)[1])
        for node, names in by_statement.values():
            names = [n for n in names if not n.startswith("FOR_")] or names
            warn_once(node, f"Recursive call of '{callee}' overwrites {', '.join(sorted(names))} of '{caller}', "
                            "which is needed after the call (local variables are not stored on a stack)")


# A routine called by an interrupt handler and by other code exists only once.
def _warn_shared_with_interrupt(contexts: InterruptContexts, touched: set[str], routines: list, sources: dict) -> None:
    """touched: routines that write their own variables or temporaries; the others do no harm.
    sources: routine → (file, line, …) of its declaration."""
    for r in routines:
        name: str = r.ast.name.upper()
        other: int | None = contexts.shared.get(name)
        if other is None or name not in touched:
            continue
        handler: str = contexts.handlers[contexts.number(name) - 1]
        caller: str = f"by '{contexts.handlers[other - 1]}'" if other else "by the main program"
        place = sources.get(r.ast.name, ("", 1))
        warn_once(SimpleNamespace(filename=place[0], line=place[1], col=1), f"'{name}' is called by the interrupt handler '{handler}' and {caller}: an interrupt during "
                         "the call overwrites its variables (use a copy of the routine, or SEI / CLI around the call)")


def share_locals_liveness(analyzed_procs, analyzed_funcs, for_temp_map: dict[int, set[str]] | None = None,
                          contexts: InterruptContexts | None = None) -> dict[str, str]:
    """
    Perform liveness-based variable slot sharing.
    Returns a dict mapping system temp names to their assigned shared slots.
    """
    from symbols import Symbol

    def is_eligible(sym: Symbol) -> bool:
        """Check whether a symbol can participate in slot sharing."""
        if sym.is_const:
            return False
        if sym.address is not None:
            return False
        if sym.is_port:
            return False
        if sym.is_static:
            return False
        if sym.is_array and sym.get_total_array_size() == 0:
            return False
        return True

    def class_for(sym: Symbol) -> tuple | None:
        """Classify a symbol for compatibility in slot sharing."""
        size = _sym_size(sym)
        if size <= 0:
            return None
        if sym.type.is_pointer:
            if sym.is_array:
                return ("ptr_array", size)
            return ("ptr_scalar", size)
        if sym.is_array:
            return ("array", size)
        if sym.type.is_struct:
            return ("struct", size)
        if sym.type.base == "BYTE":
            return ("byte", size)
        return ("word", size)

    proc_names = {ap.ast.name for ap in analyzed_procs}
    func_names = {af.ast.name for af in analyzed_funcs}
    valid_callees = proc_names | func_names

    # Locals whose address is taken (@x, @arr[i], @s.field) can be accessed through
    # a pointer at any time (also inside callees), so they never share a slot.
    def _address_taken_names(routine) -> set[str]:
        """Return upper-case names of locals used as the root of an @ operand, and of
        VOLATILE locals — both are excluded from slot sharing."""
        names: set[str] = address_taken_names(routine.ast.body, routine.locals)
        for sym in routine.locals:
            # VOLATILE locals keep their own storage (they may be observed from outside)
            if getattr(sym, "is_volatile", False):
                names.add(sym.name.upper())
        return names

    addr_taken: dict[str, set[str]] = {
        r.ast.name: _address_taken_names(r) for r in list(analyzed_procs) + list(analyzed_funcs)
    }

    # Local identity mapping
    local_info: dict[str, Symbol] = {}
    local_class: dict[str, tuple] = {}
    routine_locals: dict[str, list[str]] = {}

    def _add_local(sym: Symbol, routine_name: str, ids: list[str]) -> None:
        """Register an eligible local symbol for liveness analysis."""
        if not is_eligible(sym):
            return
        if sym.name.upper() in addr_taken.get(routine_name, set()):
            return
        key = class_for(sym)
        if key is None:
            return
        local_id = f"{routine_name}::{sym.name}"
        if local_id in local_info:
            return
        local_info[local_id] = sym
        local_class[local_id] = key
        ids.append(local_id)

    for ap in analyzed_procs:
        ids: list[str] = []
        for sym in ap.locals:
            _add_local(sym, ap.ast.name, ids)
        local_tbl: Any | None = getattr(ap.symtab, "local", None)
        if local_tbl is not None:
            for sym in list(local_tbl):
                _add_local(sym, ap.ast.name, ids)
        routine_locals[ap.ast.name] = ids

    for af in analyzed_funcs:
        ids: list[str] = []
        for sym in af.locals:
            _add_local(sym, af.ast.name, ids)
        local_tbl: Any | None = getattr(af.symtab, "local", None)
        if local_tbl is not None:
            for sym in list(local_tbl):
                _add_local(sym, af.ast.name, ids)
        routine_locals[af.ast.name] = ids

    # Add system temporaries as shareable "locals"
    # These are compiler-generated temps used during expression evaluation
    from symbols import Symbol, SemType
    system_temps: list[tuple[str, int]] = [
        ("MATH_STACK", 32),
        ("MATH0", 4),
        ("MATH1", 4),
        ("TMP0", 2),
        ("TMP2", 2),
        ("TMP3", 2),
        ("TMP4", 2),
    ]
    
    system_ids: list[str] = []
    for temp_name, temp_size in system_temps:
        # Create a symbol for the system temp
        # Treat it as a byte array to get the correct size
        temp_sym = Symbol(
            name=temp_name,
            type=SemType(base="BYTE", is_pointer=False),
            is_const=False,
            const_value=None,
            is_array=True,
            array_len=temp_size,
            array_dims=[temp_size],
            init=None,
            address=None,
            is_volatile=False,
            proc_name="__SYSTEM__",
            is_generated=True,
        )
        temp_id = f"__SYSTEM__::{temp_name}"
        temp_key = ("array", temp_size)  # Treat as byte array with specific size
        local_info[temp_id] = temp_sym
        local_class[temp_id] = temp_key
        system_ids.append(temp_id)
    
    routine_locals["__SYSTEM__"] = system_ids

    if not local_info:
        return {}

    # Liveness + interference
    graph: dict[str, set[str]] = {}
    call_live_across = _CallLiveness()

    for ap in analyzed_procs:
        name_to_id = {
            local_id.split("::", 1)[1].upper(): local_id
            for local_id in routine_locals.get(ap.ast.name, [])
        }
        live_after_body = _liveness_block(
            _routine_stmts(ap.ast),
            set(),
            name_to_id,
            valid_callees,
            call_live_across,
            ap.ast.name,
            graph,
            local_class,
            for_temp_map=for_temp_map,
        )
        _liveness_inits(
            ap.locals,
            live_after_body,
            name_to_id,
            valid_callees,
            call_live_across,
            ap.ast.name,
            graph,
            local_class,
        )

    for af in analyzed_funcs:
        name_to_id = {
            local_id.split("::", 1)[1].upper(): local_id
            for local_id in routine_locals.get(af.ast.name, [])
        }
        live_after_body = _liveness_block(
            _routine_stmts(af.ast),
            set(),
            name_to_id,
            valid_callees,
            call_live_across,
            af.ast.name,
            graph,
            local_class,
            for_temp_map=for_temp_map,
        )
        _liveness_inits(
            af.locals,
            live_after_body,
            name_to_id,
            valid_callees,
            call_live_across,
            af.ast.name,
            graph,
            local_class,
        )

    # Build direct call graph
    direct_calls: dict[str, set[str]] = {}
    for (caller, callee) in call_live_across.keys():
        direct_calls.setdefault(caller, set()).add(callee)

    # Compute transitive closure of the call graph
    transitive_calls: dict[str, set[str]] = {}
    for caller in valid_callees:
        transitive_calls[caller] = set(direct_calls.get(caller, set()))

    changed = True
    while changed:
        changed = False
        for caller in valid_callees:
            current_callees = list(transitive_calls[caller])
            for callee in current_callees:
                for indirect_callee in transitive_calls.get(callee, set()):
                    if indirect_callee not in transitive_calls[caller]:
                        transitive_calls[caller].add(indirect_callee)
                        changed = True

    _warn_recursion(call_live_across, transitive_calls, {r.ast.name: r.ast for r in list(analyzed_procs) + list(analyzed_funcs)})

    # Cross-call interference: locals live across a call interfere with callee locals
    # AND all transitively called locals.
    for (caller, callee), live_ids in call_live_across.items():
        active_routines = {callee} | transitive_calls.get(callee, set())
        for routine in active_routines:
            callee_ids = routine_locals.get(routine, [])
            if not callee_ids:
                continue
            for caller_id in live_ids:
                for callee_id in callee_ids:
                    _add_edge(caller_id, callee_id, graph, local_class)

    # Parameter-to-parameter interference: all parameters of a function/procedure are simultaneously
    # live at function entry and must not share slots
    for ap in analyzed_procs:
        param_ids: list[str] = []
        for param in ap.ast.params:
            param_id = f"{ap.ast.name}::{param.name}"
            if param_id in local_info:
                param_ids.append(param_id)
        # Add mutual interference between all parameters
        for i, p1 in enumerate(param_ids):
            for p2 in param_ids[i + 1:]:
                _add_edge(p1, p2, graph, local_class)

    for af in analyzed_funcs:
        param_ids: list[str] = []
        for param in af.ast.params:
            param_id = f"{af.ast.name}::{param.name}"
            if param_id in local_info:
                param_ids.append(param_id)
        # Add mutual interference between all parameters
        for i, p1 in enumerate(param_ids):
            for p2 in param_ids[i + 1:]:
                _add_edge(p1, p2, graph, local_class)

    # --- Cross-callee parameter interference (sibling-call protection) ---
    # When evaluating arguments for foo(a0, a1, ..., an), the codegen stores
    # each memory-param result into foo's parameter slots left-to-right.
    # If arg aj contains a call to bar(), bar's locals/params may share an
    # __LVSLOT with foo's earlier params (p0..pj-1).  We add interference
    # edges between foo's params that precede any call-containing arg and
    # the locals/params of every function called in that later arg.
    # This is "belt and suspenders" — the codegen also uses deferred stores,
    # but the liveness layer prevents the allocator from creating conflicts
    # in the first place.

    from ast_nodes import CallExpr as _CE

    # Build callee → ordered param-ids map (only non-register params, indices ≥ 0)
    callee_param_ids: dict[str, list[str]] = {}
    for ap in analyzed_procs:
        pids = []
        for param in ap.ast.params:
            pid = f"{ap.ast.name}::{param.name}"
            if pid in local_info:
                pids.append(pid)
        callee_param_ids[ap.ast.name] = pids
    for af in analyzed_funcs:
        pids = []
        for param in af.ast.params:
            pid = f"{af.ast.name}::{param.name}"
            if pid in local_info:
                pids.append(pid)
        callee_param_ids[af.ast.name] = pids

    def _arg_call_names(expr) -> set[str]:
        """Gather function calls within an expression (excluding builtins)."""
        names: set[str] = set()
        if expr is None:
            return names
        walk_expr(expr, on_call_expr=lambda node: names.add(node.name))
        return names - _BUILTIN_CALLS

    def _add_sibling_edges_for_call(callee_name: str, args: list) -> None:
        """For a call foo(a0, ..., an), add interference edges for the
        sibling-call pattern: params of foo that precede a call-containing
        arg must interfere with all locals of functions called in that arg."""
        pids = callee_param_ids.get(callee_name, [])
        if not pids:
            return
        for j, arg in enumerate(args):
            nested_calls = _arg_call_names(arg)
            if not nested_calls:
                continue
            # All params at index < j must interfere with all locals/params
            # of the nested callees and their transitive callees.
            earlier_pids = pids[:j]
            if not earlier_pids:
                continue
            active_routines: set[str] = set()
            for nc in nested_calls:
                if nc in valid_callees:
                    active_routines.add(nc)
                    active_routines |= transitive_calls.get(nc, set())
            for routine in active_routines:
                callee_ids = routine_locals.get(routine, [])
                for ep in earlier_pids:
                    for cid in callee_ids:
                        _add_edge(ep, cid, graph, local_class)

    # Walk all routine bodies to find call expressions with nested calls
    def _walk_stmts_for_calls(stmts: list) -> None:
        """Walk statements and collect sibling-call interference."""
        from ast_nodes import CallStmt as _CS
        for st in stmts:
            walk_stmt(
                st,
                on_call_stmt=lambda node: _add_sibling_edges_for_call(node.name, node.args),
                on_call_expr=lambda node: _add_sibling_edges_for_call(node.name, node.args),
            )

    for ap in analyzed_procs:
        _walk_stmts_for_calls(ap.ast.body)
    for af in analyzed_funcs:
        _walk_stmts_for_calls(af.ast.body)

    # System temps MUST have mutual interference because they can be used
    # simultaneously during expression evaluation (e.g., __ARRCPY uses __TMP0, __TMP2, __TMP3 together)
    system_ids = routine_locals.get("__SYSTEM__", [])
    for i, t1 in enumerate(system_ids):
        for t2 in system_ids[i + 1:]:
            _add_edge(t1, t2, graph, local_class)

    # Interrupt handlers can come at any time: nothing of one context is shared with another
    if contexts is not None and contexts.handlers:
        groups: dict[int, list[str]] = {}
        for routine, ids in routine_locals.items():
            groups.setdefault(contexts.number(routine), []).extend(ids)
        for n, ids in groups.items():
            for m, others in groups.items():
                if n < m:
                    for a in ids:
                        for b in others:
                            _add_edge(a, b, graph, local_class)

    # Color per class
    by_class: dict[tuple, list[str]] = {}
    for local_id, key in local_class.items():
        by_class.setdefault(key, []).append(local_id)

    slot_counter = 0
    for key, ids in by_class.items():
        # Greedy coloring
        ids.sort(key=lambda i: len(graph.get(i, set())), reverse=True)
        color_of: dict[str, int] = {}
        for local_id in ids:
            neighbor_colors = {color_of[n] for n in graph.get(local_id, set()) if n in color_of}
            color = 0
            while color in neighbor_colors:
                color += 1
            color_of[local_id] = color

        # Group by color and assign shared slots where used by multiple locals
        color_groups: dict[int, list[str]] = {}
        for local_id, color in color_of.items():
            color_groups.setdefault(color, []).append(local_id)

        for _, group in sorted(color_groups.items()):
            # Assign shared slot to ALL locals in this color (even single-variable groups)
            # This provides consistent naming and better readability
            slot_counter += 1
            slot_label = f"__LVSLOT_{slot_counter}"
            for local_id in group:
                sym = local_info.get(local_id)
                if sym is not None:
                    sym.shared_slot = slot_label

    # Extract system temp slot mappings
    system_temp_slots: dict[str, str] = {}
    for temp_id in routine_locals.get("__SYSTEM__", []):
        # temp_id format: "__SYSTEM__::TEMPNAME"
        temp_name = temp_id.split("::", 1)[1]
        sym = local_info.get(temp_id)
        if sym and sym.shared_slot:
            system_temp_slots[temp_name] = sym.shared_slot

    # Remap BSS slots to avoid conflicts with ZP slots
    # Collect which slots are used for ZP vs BSS variables
    zp_slots: set[str] = set()
    bss_slots: set[str] = set()
    
    for local_id, sym in local_info.items():
        if sym and sym.shared_slot:
            # Decide if this variable goes to BSS or ZP (same logic as in gen_vars)
            # System temps always go to ZP
            # IMPORTANT: pointer check must precede struct check: struct-pointer has both flags set.
            use_bss = False
            if "__SYSTEM__" not in local_id:  # Regular locals, not system temps
                if sym.type.is_pointer:
                    pass  # pointers stay in ZP (use_bss stays False here; gen_vars respects in_zeropage)
                elif sym.is_array:
                    use_bss = True
                elif sym.type.is_struct:
                    use_bss = True
            
            if use_bss:
                bss_slots.add(sym.shared_slot)
            else:
                zp_slots.add(sym.shared_slot)
    
    # If any slot appears in both ZP and BSS, remap BSS variables to __BSSSLOT_N
    conflicting_slots = zp_slots & bss_slots
    if conflicting_slots:
        bss_slot_remap: dict[str, str] = {}
        for slot_label in sorted(conflicting_slots):
            new_label = slot_label.replace("__LVSLOT_", "__BSSSLOT_")
            bss_slot_remap[slot_label] = new_label
        
        # Update all BSS variables to use the new slot names
        for local_id, sym in local_info.items():
            if sym and sym.shared_slot and sym.shared_slot in bss_slot_remap:
                # System temps always stay in ZP, don't remap them
                use_bss = False
                if "__SYSTEM__" not in local_id:  # Regular locals, not system temps
                    if sym.type.is_pointer:
                        pass  # pointer stays in ZP
                    elif sym.is_array:
                        use_bss = True
                    elif sym.type.is_struct:
                        use_bss = True
                if use_bss:
                    sym.shared_slot = bss_slot_remap[sym.shared_slot]

    return system_temp_slots


def _predeclare_for_loop_temps(analyzed_procs, analyzed_funcs, func_table, struct_registry, cg: CodeGen) -> dict[int, set[str]]:
    """Create stable temp names for FOR loop end/step values and for the hidden pointers of all
    loops.  The keys are id(loop statement)."""
    from ast_nodes import ForStmt, IfStmt, WhileStmt, RepeatUntilStmt, SwitchStmt, IntLiteral, Identifier
    from symbols import SemType, Symbol

    for_temp_map: dict[int, set[str]] = {}
    for_id = 0

    def next_for_name(base: str) -> str:
        """Generate a unique FOR temp name with a stable counter."""
        nonlocal for_id
        for_id += 1
        return f"FOR_{base}_{for_id}"

    def declare_temp(local_tbl: SymbolTable, proc_name: str, name: str, type_base: str, is_pointer: bool = False) -> None:
        """Declare a temp symbol in the local table if absent."""
        key = local_tbl._key(name)
        if key in local_tbl._symbols:
            return
        sym = Symbol(
            name=name,
            type=SemType(type_base, is_pointer),
            is_const=False,
            const_value=None,
            is_array=False,
            array_len=None,
            init=None,
            address=None,
            is_volatile=False,
            proc_name=proc_name,
            array_dims=None,
            is_loop_pointer=is_pointer,
        )
        local_tbl.define(sym)

    def scan_stmts(stmts: list, tc: ExprTypeChecker, local_tbl: SymbolTable, proc_name: str,
                   writes: WriteAnalysis) -> None:
        """Scan statements to predeclare FOR-loop temporaries."""
        for st in stmts:
            if isinstance(st, ForStmt):
                step_expr = st.step if st.step is not None else IntLiteral(1)

                var_t = tc.check(st.var)
                temp_names: set[str] = set()

                # Same predicate as codegen: FOR_END temp only when end is neither a
                # constant (immediate compare) nor a plain variable
                if CodeGen.for_operand_needs_temp(st.end, cast(SymbolTable, tc.symtab), st, writes):
                    end_t = tc.check(st.end)
                    end_is_word = (
                        var_t.sem_type.base == "WORD" or var_t.sem_type.is_pointer or
                        end_t.sem_type.base == "WORD" or end_t.sem_type.is_pointer
                    )
                    end_width = max(var_t.sem_type.width, end_t.sem_type.width)
                    end_type_base = "LONG" if end_width == 4 else ("WORD" if end_is_word else "BYTE")
                    end_name = next_for_name("END")
                    declare_temp(local_tbl, proc_name, end_name, end_type_base)
                    temp_names.add(end_name)

                # Same predicate as codegen (_gen_for): FOR_STEP temp only when step is neither
                # a constant nor a plain variable
                if CodeGen.for_operand_needs_temp(st.step, cast(SymbolTable, tc.symtab), st, writes):
                    step_t = tc.check(step_expr)
                    step_is_word = (
                        var_t.sem_type.base == "WORD" or var_t.sem_type.is_pointer or
                        step_t.sem_type.base == "WORD" or step_t.sem_type.is_pointer
                    )
                    step_width = max(var_t.sem_type.width, step_t.sem_type.width)
                    step_type_base = "LONG" if step_width == 4 else ("WORD" if step_is_word else "BYTE")
                    step_name = next_for_name("STEP")
                    declare_temp(local_tbl, proc_name, step_name, step_type_base)
                    temp_names.add(step_name)

                for_temp_map[id(st)] = temp_names
                scan_stmts(st.body, tc, local_tbl, proc_name, writes)
                continue

            if isinstance(st, IfStmt):
                scan_stmts(st.then_body, tc, local_tbl, proc_name, writes)
                if st.else_body:
                    scan_stmts(st.else_body, tc, local_tbl, proc_name, writes)
                continue

            if isinstance(st, WhileStmt):
                scan_stmts(st.body, tc, local_tbl, proc_name, writes)
                continue

            if isinstance(st, RepeatUntilStmt):
                scan_stmts(st.body, tc, local_tbl, proc_name, writes)
                continue

            if isinstance(st, SwitchStmt):
                for case in st.cases:
                    scan_stmts(case.body, tc, local_tbl, proc_name, writes)
                continue

    for routine in list(analyzed_procs) + list(analyzed_funcs):
        local_tbl: Any | None = getattr(routine.symtab, "local", None)
        if local_tbl is None:
            continue
        name: str = routine.ast.name
        tc = ExprTypeChecker(routine.symtab, func_table, struct_registry)
        cg.writes.enter(routine)
        scan_stmts(routine.ast.body, tc, local_tbl, name, cg.writes)
        for st, hidden in cg.loops.plan(routine):
            is_pointer: bool = isinstance(hidden, LoopPointer)
            hidden.name = next_for_name("PTR" if is_pointer else "OFS")
            declare_temp(local_tbl, name, hidden.name, "BYTE", is_pointer=is_pointer)
            for_temp_map.setdefault(id(st), set()).add(hidden.name)

    return for_temp_map


def prioritize_locals_to_zp(analyzed_procs, analyzed_funcs) -> None:
    """Analyze load/store frequency for scalar locals and prioritize to ZP.
    
    Allocation priority:
    1. All pointers/pointer-arrays → ZP (mandatory for fast dereferencing)
    2. High-frequency scalar locals → ZP (space permitting)
    3. Arrays, fixed-address, static → always BSS
    
    Frequency scoring accounts for:
    - Loop nesting depth (inner loops heavily weighted)
    - Combined load/store operations
    """
    from symbols import Symbol
    from ast_nodes import Identifier, WhileStmt, RepeatUntilStmt, ForStmt
    
    def count_local_accesses(node, symtab: SymbolTable, proc_name: str) -> dict[str, int]:
        """Count loop-weighted frequency for each local scalar.
        
        Variables in loops get exponentially higher weights:
        - Base (outside loops): weight = 1
        - Loop depth 1: weight = 10x
        - Loop depth 2: weight = 100x
        - Loop depth 3+: weight = 1000x+
        """
        freq = {}
        
        def visit(n, loop_depth=0):
            """Walk the AST and accumulate loop-weighted access counts."""
            nonlocal freq
            if n is None:
                return
            
            if hasattr(n, '__class__'):
                name = n.__class__.__name__
                
                # Calculate weight factor based on loop depth
                # Exponential growth model: weight = 10^loop_depth
                weight_factor = 10 ** max(0, loop_depth)
                
                # Count identifier references (loads)
                if name == 'Identifier':
                    try:
                        sym = symtab.lookup(n.name)
                        if sym and sym.proc_name and not sym.is_array and not sym.is_port and sym.address is None:
                            local_id = f"{proc_name}::{sym.name}"
                            freq[local_id] = freq.get(local_id, 0) + weight_factor
                    except:
                        pass
                
                # Detect loop constructs and increase depth for their bodies
                if name in ('WhileStmt', 'RepeatUntilStmt', 'ForStmt'):
                    # Visit condition/init at current depth
                    if name in ('WhileStmt', 'RepeatUntilStmt'):
                        condition = getattr(n, 'cond', None)
                        if condition:
                            visit(condition, loop_depth)
                        # Visit body with increased depth
                        body = getattr(n, 'body', None)
                        if body:
                            if isinstance(body, list):
                                for stmt in body:
                                    visit(stmt, loop_depth + 1)
                            else:
                                visit(body, loop_depth + 1)
                    elif name == 'ForStmt':
                        # Visit init, condition, step at current depth
                        for attr in ['init', 'condition', 'step']:
                            child = getattr(n, attr, None)
                            if child:
                                visit(child, loop_depth)
                        # Visit body with increased depth
                        body = getattr(n, 'body', None)
                        if body:
                            if isinstance(body, list):
                                for stmt in body:
                                    visit(stmt, loop_depth + 1)
                            else:
                                visit(body, loop_depth + 1)
                    return  # Don't double-process children below
                
                # Recursively visit other children at same depth
                for attr in ['left', 'right', 'operand', 'condition', 'then_stmt', 'else_stmt', 
                             'init', 'body', 'expr', 'base', 'index', 'object', 'args', 'value']:
                    child = getattr(n, attr, None)
                    if child is not None:
                        if isinstance(child, list):
                            for item in child:
                                visit(item, loop_depth)
                        else:
                            visit(child, loop_depth)
        
        visit(node)
        return freq
    
    # Collect frequency for all locals
    total_freq = {}
    
    for proc in analyzed_procs:
        freq = count_local_accesses(proc.ast.body, proc.symtab, proc.ast.name)
        total_freq.update(freq)
    
    for func in analyzed_funcs:
        freq = count_local_accesses(func.ast.body, func.symtab, func.ast.name)
        total_freq.update(freq)
    
    # Allocate high-frequency locals to ZP
    # Priority order:
    # 1. All pointers (mandatory for fast dereferencing) → ZP
    # 2. High-frequency scalars (by frequency score) → ZP
    # 3. Arrays, fixed-address, static → always BSS
    
    # Collect candidates for ZP allocation
    zp_candidates = []  # List of (proc_name, sym) tuples
    
    for proc in analyzed_procs:
        for sym in proc.locals:
            # Skip ineligible symbols
            if sym.is_const or sym.is_array or sym.address is not None or sym.is_port or sym.is_static:
                continue
            
            # Pointers get priority (always allocate to ZP)
            is_pointer = sym.type.is_pointer
            local_id = f"{proc.ast.name}::{sym.name}"
            freq = total_freq.get(local_id, 0)
            
            zp_candidates.append((sym, proc.ast.name, is_pointer, freq, _sym_size(sym)))
    
    for func in analyzed_funcs:
        for sym in func.locals:
            # Skip ineligible symbols
            if sym.is_const or sym.is_array or sym.address is not None or sym.is_port or sym.is_static:
                continue
            
            is_pointer = sym.type.is_pointer
            local_id = f"{func.ast.name}::{sym.name}"
            freq = total_freq.get(local_id, 0)
            
            zp_candidates.append((sym, func.ast.name, is_pointer, freq, _sym_size(sym)))
    
    # Sort candidates: pointers first (by frequency), then non-pointers by frequency
    # Key: (not is_pointer, -freq, -size) puts pointers first, then sorts by desc frequency
    zp_candidates.sort(key=lambda x: (not x[2], -x[3], -x[4]))
    
    # Estimate available ZP space (256 bytes total minus system vars)
    # System: MATH_STACK(8), MATH0(4), MATH1(2), TMP0-4(10) = 24 bytes
    # Fixed vars: typically ~0-50 bytes depending on config
    # Conservative estimate: 150 bytes available for local allocation
    zp_available = 150  # bytes
    zp_used = 0
    
    # Mark symbols that fit in ZP
    for sym, proc_name, is_pointer, freq, size in zp_candidates:
        if zp_used + size <= zp_available:
            sym.zp_priority = freq  # Mark with frequency score as priority
            zp_used += size
        else:
            sym.zp_priority = -1  # Mark as "not allocated to ZP"


# #NOEXPORT variables, constants and functions of .module files → hidden in other files.
def _collect_private_names(program, global_symtab, func_table) -> None:
    """Procedures carry the same information in ProcSymbol, types are hidden from the parser."""
    is_module = (getattr(program, "debug", None) or {}).get("file_is_module") or {}
    for d in program.decls:
        if isinstance(d, Declaration) and d.noexport:
            global_symtab.private.update({x.name.upper(): x.filename for x in d.declarators if is_module.get(x.filename)})
    for p in program.procs:
        if isinstance(p, FuncDecl) and p.noexport and is_module.get(p.filename):
            func_table.private[p.name.upper()] = p.filename


# Declaration of scalar constants (no storage, only compile-time values).
def _is_scalar_const(d) -> bool:
    """const byte / word / long / pointer without dimensions."""
    return (isinstance(d, Declaration) and d.is_const
            and all(isinstance(x.initializer, ExprInit) and x.array_size is None and not x.array_sizes for x in d.declarators))


# Enums, struct definitions and scalar constants: they may refer to each other in any order.
def _analyze_compile_time_decls(program, global_symtab, struct_registry, decl_an) -> None:
    """Enum values and array sizes of fields may contain constants, constants may contain enum
    members and SIZEOF().  Items that fail are tried again as long as others succeed; then the
    first remaining one reports its error."""
    enum_an = EnumAnalyzer(global_symtab)
    struct_an = StructAnalyzer(struct_registry, enum_symtab=global_symtab)
    union_an = UnionAnalyzer(struct_registry, enum_symtab=global_symtab)
    pending: list[tuple[Callable, Any]] = [(enum_an.analyze, d) for d in program.decls if isinstance(d, EnumDecl)]
    pending += [((union_an if d.is_union else struct_an).analyze, d) for d in program.procs if isinstance(d, StructDef)]
    pending += [(decl_an.analyze, replace(d, declarators=[x])) for d in program.decls if _is_scalar_const(d) for x in d.declarators]
    while pending:
        failed: list[tuple[Callable, Any]] = []
        for analyze, node in pending:
            try:
                analyze(node)
            except SemanticError:
                failed.append((analyze, node))
        if len(failed) == len(pending):
            failed[0][0](failed[0][1])
        pending = failed


def compile_program(program: Program, *, target_6502: bool = False, command_line: str | None = None, defined_symbols: set[str] | None = None, enable_peephole: bool = False, seg_zp: str = "ZEROPAGE", seg_bss: str = "BSS", seg_code: str = "CODE", module_mode: bool = False, zp_start: int = 0) -> str:
    """Run the full compile pipeline from AST to assembly output."""
    # --- symbol tables ---
    global_symtab = SymbolTable()
    proc_table = ProcTable()
    func_table = FuncTable()
    struct_registry = StructRegistry()
    global_symtab.struct_registry = struct_registry     # SIZEOF() in constant expressions
    _collect_private_names(program, global_symtab, func_table)

    # --- declarations ---
    decl_an = DeclarationAnalyzer(
        global_symtab,
        struct_registry,
        func_table,
        global_symtab=None,
        debug_info=getattr(program, "debug", None),
    )
    _analyze_compile_time_decls(program, global_symtab, struct_registry, decl_an)
    for d in program.decls:
        if not isinstance(d, EnumDecl) and not _is_scalar_const(d):
            decl_an.analyze(d)

    # --- debug info ---
    debug = getattr(program, "debug", None) or {}

    def _map_debug_line(fname: str | None, line: int | None) -> int | None:
        """Map cleaned-source line numbers back to original file lines."""
        if fname and isinstance(line, int):
            orig_map = (debug.get("orig_line_map_per_file") or {}).get(fname)
            if orig_map and 1 <= line <= len(orig_map):
                return orig_map[line - 1]
        return line

    def _attach_source_text(err, fname: str | None) -> None:
        """Attach original source text to an error when available."""
        if not fname:
            return
        orig_src = (debug.get("orig_source_lines_per_file") or {}).get(fname)
        if orig_src:
            err.source_text = "\n".join(orig_src)
            return
        file_lines = (debug.get("file_lines") or {}).get(fname)
        if file_lines:
            err.source_text = "\n".join(file_lines)

    # Check for collisions with .define symbols
    if defined_symbols:
        for name in list(global_symtab._symbols.keys()):
            if name in defined_symbols or name.upper() in defined_symbols:
                gdecl = debug.get("global_decl_src") or {}
                info = gdecl.get(name)
                if info:
                    fname, line, col, _text = info
                    mapped_line = _map_debug_line(fname, line)
                    e = SemanticError(f"Variable '{name}' conflicts with .define symbol", line=mapped_line, col=col)
                    e.filename = fname
                    _attach_source_text(e, fname)
                    raise e
                # Fallback using AST node location
                raise SemanticError(f"Variable '{name}' conflicts with .define symbol", line=1, col=1)

    # --- expression type checker ---
    expr_tc = ExprTypeChecker(global_symtab, func_table, struct_registry)

    # --- procedures and functions ---
    proc_an = ProcAnalyzer(proc_table, debug_info=debug, struct_registry=struct_registry, func_table=func_table)
    func_an = FuncAnalyzer(func_table, expr_tc, debug_info=debug, struct_registry=struct_registry, proc_table=proc_table)
    analyzed_procs = []
    analyzed_funcs = []
    
    # first pass: register all proc/func signatures
    for p in program.procs:
        if isinstance(p, ProcDecl):
            proc_an.analyze_decl(p)
            # Check for collision with existing global variables
            if global_symtab._key(p.name) in global_symtab._symbols:
                proc_src = debug.get("proc_src") or {}
                info = proc_src.get(p.name)
                if info:
                    fname, line, col, _text = info
                    mapped_line = _map_debug_line(fname, line)
                    e = SemanticError(f"Procedure '{p.name}' conflicts with existing variable", line=mapped_line, col=col)
                    e.filename = fname
                    _attach_source_text(e, fname)
                    raise e
                raise SemanticError(f"Procedure '{p.name}' conflicts with existing variable", node=p)
            # Check for collision with .define symbols
            if defined_symbols and p.name.upper() in defined_symbols:
                proc_src = debug.get("proc_src") or {}
                info = proc_src.get(p.name)
                if info:
                    fname, line, col, _text = info
                    mapped_line = _map_debug_line(fname, line)
                    e = SemanticError(f"Procedure '{p.name}' conflicts with .define symbol", line=mapped_line, col=col)
                    e.filename = fname
                    _attach_source_text(e, fname)
                    raise e
                raise SemanticError(f"Procedure '{p.name}' conflicts with .define symbol", node=p)
        elif isinstance(p, FuncDecl):
            func_an.analyze_decl(p)
            # Check for collision with existing global variables
            if global_symtab._key(p.name) in global_symtab._symbols:
                proc_src = debug.get("proc_src") or {}
                info = proc_src.get(p.name)
                if info:
                    fname, line, col, _text = info
                    mapped_line = _map_debug_line(fname, line)
                    e = SemanticError(f"Function '{p.name}' conflicts with existing variable", line=mapped_line, col=col)
                    e.filename = fname
                    _attach_source_text(e, fname)
                    raise e
                raise SemanticError(f"Function '{p.name}' conflicts with existing variable", node=p)
            # Check for collision with .define symbols
            if defined_symbols and p.name.upper() in defined_symbols:
                proc_src = debug.get("proc_src") or {}
                info = proc_src.get(p.name)
                if info:
                    fname, line, col, _text = info
                    mapped_line = _map_debug_line(fname, line)
                    e = SemanticError(f"Function '{p.name}' conflicts with .define symbol", line=mapped_line, col=col)
                    e.filename = fname
                    _attach_source_text(e, fname)
                    raise e
                raise SemanticError(f"Function '{p.name}' conflicts with .define symbol", node=p)
    
    # Initializers of globals (they may call functions, which are known now)
    for d in program.decls:
        if isinstance(d, Declaration):
            decl_an.check_initializers(d)

    # Check for collision with built-in keywords (POKE, PEEK, LOW, HIGH, etc.)
    _BUILTIN_NAMES = {"LOW", "HIGH", "LOWW", "HIGHW", "SIZEOF", "POKE", "PEEK"}
    for p in program.procs:
        if isinstance(p, (ProcDecl, FuncDecl)) and p.name.upper() in _BUILTIN_NAMES:
            raise SemanticError(f"'{p.name}' is a built-in keyword and cannot be used as a procedure or function name", node=p)

    # Ensure main() procedure exists (required for initialization code).
    # Skipped in --module mode: module files are library components and never
    # define main() — requiring it would always produce a spurious error.
    if not module_mode:
        try:
            proc_table.lookup("MAIN")
        except (KeyError, SemanticError):
            # Give a stable fallback location if main() is missing
            raise SemanticError("Program must have a 'main()' procedure", line=1, col=1)
    
    # second pass: analyze bodies
    for p in program.procs:
        if isinstance(p, ProcDecl):
            ap = proc_an.analyze_proc(p, global_symtab)
            if ap is None:
                raise RuntimeError(f"Internal compiler error: Proc analyzer returned None for procedure '{p.name}'")
            analyzed_procs.append(ap)
        elif isinstance(p, FuncDecl):
            af = func_an.analyze_func(p, global_symtab)
            if af is None:
                raise RuntimeError(f"Internal compiler error: Func analyzer returned None for function '{p.name}'")
            analyzed_funcs.append(af)

    # --- codegen ---
    # reuse func_table from analysis (already has all functions registered)
    tc = ExprTypeChecker(global_symtab, func_table, struct_registry)
    _fill_default_args(program, analyzed_procs, analyzed_funcs, global_symtab)
    pruned_procs, pruned_funcs, used_globals, removed_procs = prune_unused(
        program, analyzed_procs, analyzed_funcs, global_symtab
    )
    analyzed_procs, analyzed_funcs = pruned_procs, pruned_funcs

    # Add generated return buffers for struct-returning functions.
    # Must be done AFTER prune_unused so these generated globals are not pruned.
    func_return_buffers: dict[str, tuple[str, StructInfo]] = {}
    for af in analyzed_funcs:
        ret_sem = af.ret_type
        if ret_sem.is_struct and not ret_sem.is_pointer and ret_sem.struct_info is not None:
            buf_name = f"RETBUF_{af.ast.name}"
            try:
                global_symtab.define(
                    Symbol(
                        name=buf_name,
                        type=SemType(
                            base=ret_sem.base,
                            is_pointer=False,
                            is_struct=True,
                            struct_info=ret_sem.struct_info,
                        ),
                        is_const=False,
                        const_value=None,
                        is_array=False,
                        array_len=None,
                        init=None,
                        address=None,
                        proc_name="",
                        array_dims=None,
                        is_generated=True,
                    )
                )
            except SemanticError:
                # If it already exists, reuse it
                pass
            sym = global_symtab.lookup(buf_name)
            func_return_buffers[af.ast.name] = (sym.asm_name(), ret_sem.struct_info)

    # Build parameter specs for procedures and functions (name -> [(param, width, default_value)])
    def _build_param_specs_procs(procs):
        """Build procedure parameter specs for code generation."""
        specs: dict[str, list[tuple[str, int, object, SemType]]] = {}
        for ap in procs:
            params: list[tuple[str, int, object, SemType]] = []
            for prm in ap.ast.params:
                base_name: str = prm.type.base.upper()
                is_struct = struct_registry.is_defined(base_name) if struct_registry else False
                struct_info = struct_registry.lookup(base_name) if is_struct else None
                sem_type = SemType(
                    base=prm.type.base,
                    is_pointer=prm.type.is_pointer,
                    is_struct=is_struct,
                    struct_info=struct_info
                )
                params.append((prm.name, sem_type.width, prm.default_value, sem_type))
            specs[ap.ast.name] = params
        return specs

    def _build_param_specs_funcs(funcs):
        """Build function parameter specs for code generation."""
        specs: dict[str, list[tuple[str, int, object, SemType]]] = {}
        for af in funcs:
            params: list[tuple[str, int, object, SemType]] = []
            for prm in af.ast.params:
                base_name: str = prm.type.base.upper()
                is_struct = struct_registry.is_defined(base_name) if struct_registry else False
                struct_info = struct_registry.lookup(base_name) if is_struct else None
                sem_type = SemType(
                    base=prm.type.base,
                    is_pointer=prm.type.is_pointer,
                    is_struct=is_struct,
                    struct_info=struct_info
                )
                params.append((prm.name, sem_type.width, prm.default_value, sem_type))
            specs[af.ast.name] = params
        return specs

    proc_param_specs = _build_param_specs_procs(analyzed_procs)
    func_param_specs = _build_param_specs_funcs(analyzed_funcs)

    cg = CodeGen(
        global_symtab,
        tc,
        is_65c02=not target_6502,
        used_globals=used_globals,
        debug_info=getattr(program, "debug", None),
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
    cg.pure_asm_funcs = {cg.asm_symbol_name(af.ast.name).upper() for af in analyzed_funcs if getattr(af.ast, 'pure_asm', False)}
    # Recompute exports to reflect pruned (removed) procs/funcs and globals
    original_exports = set(getattr(program, 'exports', set()) or set())
    final_proc_names = set(ap.ast.name for ap in analyzed_procs)
    final_func_names = set(af.ast.name for af in analyzed_funcs)
    final_global_names = set(sym.name for sym in global_symtab)
    cg.exports = {name for name in original_exports if (name in final_proc_names or name in final_func_names or name in final_global_names)}

    # Populate fixed-address labels EARLY (before code generation) to protect hardware variables
    # from peephole optimization. Fixed-address variables may have side effects on read/write.
    for sym in global_symtab:
        if hasattr(sym, "address") and sym.address is not None:
            cg.fixed_address_labels.add(sym.asm_name())
    for proc in analyzed_procs:
        for sym in proc.locals:
            if hasattr(sym, "address") and sym.address is not None:
                cg.fixed_address_labels.add(sym.asm_name())
    for func in analyzed_funcs:
        for sym in func.locals:
            if hasattr(sym, "address") and sym.address is not None:
                cg.fixed_address_labels.add(sym.asm_name())

    prune_unused_locals(analyzed_procs, analyzed_funcs)

    cg.gen_file_header()

    # globals init
    cg.gen_globals_header()
    for sym in global_symtab:
        cg.gen_init(sym)
    
    # Collect and initialize static local variables (initialized once at program start)
    static_locals = []
    for proc in analyzed_procs:
        for sym in proc.locals:
            if sym.is_static:
                static_locals.append(sym)
    for func in analyzed_funcs:
        for sym in func.locals:
            if sym.is_static:
                static_locals.append(sym)
    
    for sym in static_locals:
        cg.gen_init(sym, is_global_init=True)
    
    # Emit module constructor calls (after all global/static inits), in dependency order
    for ctor in getattr(program, 'constructors', []) or []:
        cg.emit(f"\tJSR {cg.asm_symbol_name(ctor)}")

    cg.gen_globals_footer()

    # Apply DCE to all procs and funcs, passing stmt_src for source mapping preservation
    original_debug = getattr(program, "debug", {})
    _dce_stmt_src: dict[int, tuple] | None = None
    if original_debug:
        _dce_stmt_src = original_debug.get("stmt_src", {})

    for p in program.procs:
        if isinstance(p, ProcDecl):
            ap = next((ap for ap in analyzed_procs if ap.ast.name == p.name), None)
            if ap:
                ap.ast = ProcDecl(
                    name=ap.ast.name,
                    params=ap.ast.params,
                    locals=ap.ast.locals,
                    body=dce_block(ap.ast.body, _dce_stmt_src),
                    keep=getattr(ap.ast, 'keep', False),
                    noexport=getattr(ap.ast, 'noexport', False),
                    export=getattr(ap.ast, 'export', False),
                    pure_asm=getattr(ap.ast, 'pure_asm', False),
                    asm_body=getattr(ap.ast, 'asm_body', ''),
                )
        elif isinstance(p, FuncDecl):
            af = next((af for af in analyzed_funcs if af.ast.name == p.name), None)
            if af:
                af.ast = FuncDecl(
                    name=af.ast.name,
                    ret_type=af.ast.ret_type,
                    params=af.ast.params,
                    locals=af.ast.locals,
                    body=dce_block(af.ast.body, _dce_stmt_src),
                    keep=getattr(af.ast, 'keep', False),
                    noexport=getattr(af.ast, 'noexport', False),
                    export=getattr(af.ast, 'export', False),
                    pure_asm=getattr(af.ast, 'pure_asm', False),
                    asm_body=getattr(af.ast, 'asm_body', ''),
                )

    # Predeclare for-loop temps so liveness can track them safely
    cg.writes = WriteAnalysis(list(analyzed_procs) + list(analyzed_funcs), list(global_symtab))
    roots: set[str] = {"MAIN"} | {str(c).upper() for c in getattr(program, 'constructors', None) or []}
    for sym in list(global_symtab) + [s for r in list(analyzed_procs) + list(analyzed_funcs) for s in r.locals if s.is_static]:
        roots |= {name.upper() for name in _init_call_names(sym.init)}
    cg.contexts = InterruptContexts(cg.writes, roots)
    cg.long_functions = {cg.asm_symbol_name(af.ast.name).upper(): af.ast.name for af in analyzed_funcs
                         if af.ret_type.is_long}
    for_temp_map = _predeclare_for_loop_temps(analyzed_procs, analyzed_funcs, func_table, struct_registry, cg)
    # Give CodeGen the map so _get_for_temp_name uses the same IDs as the pre-declarations
    cg.for_temp_map = for_temp_map

    # Liveness-based local sharing (after DCE updates)
    system_temp_slots = share_locals_liveness(analyzed_procs, analyzed_funcs, for_temp_map=for_temp_map, contexts=cg.contexts)
    
    # Update CodeGen with system temp slot assignments
    cg.system_temp_slots = system_temp_slots
    
    # ZP prioritization (analyze frequency for optimal ZP allocation)
    prioritize_locals_to_zp(analyzed_procs, analyzed_funcs)
    
    # Assign zero-page variables before code emission so optimizations can rely on sym.in_zeropage
    cg.assign_zeropage(analyzed_procs, analyzed_funcs)
    if cg.contexts.handlers:
        cg.measure_contexts(list(analyzed_procs) + list(analyzed_funcs))
        cg.assign_zeropage(analyzed_procs, analyzed_funcs)
    
    # Now generate code with updated stmt_src
    for p in program.procs:
        if isinstance(p, IncbinDirective):
            cg.emit(f'.incbin "{p.filename}"')
            continue
            
        if isinstance(p, ProcDecl):
            ap = next((ap for ap in analyzed_procs if ap.ast.name == p.name), None)
            if ap:
                cg.gen_routine(ap)
        elif isinstance(p, FuncDecl):
            af = next((af for af in analyzed_funcs if af.ast.name == p.name), None)
            if af:
                cg.gen_routine(af)
    _warn_shared_with_interrupt(cg.contexts, cg.touches_memory, list(analyzed_procs) + list(analyzed_funcs), cg.proc_src)

    # Keep code legal
    cg.legalize_illegal_ops()

    # Build variable block (now that dynamic temps are known)
    vars_block = cg.gen_vars_block(analyzed_procs, analyzed_funcs)

    # Insert vars in front of the first CODE segment to keep ZP symbols ahead of use
    try:
        code_start = next(i for i, ln in enumerate(cg.code) if ln.strip().startswith(f'.segment "{seg_code}"'))
    except StopIteration:
        code_start = 0
    cg.code = cg.code[:code_start] + vars_block + cg.code[code_start:]

    cg.gen_file_footer()

    # Keep code legal
    cg.legalize_illegal_ops()
    # Apply peephole optimizations only when explicitly enabled
    if enable_peephole:
        # regopt.py (values and liveness of registers, flags, memory) and the control-flow
        # passes open opportunities for each other: alternate until nothing changes.
        from regopt import optimize_registers
        volatile_labels = cg.volatile_labels | cg.port_labels | cg.fixed_address_labels
        procedures = {cg.asm_symbol_name(ap.ast.name) for ap in analyzed_procs}
        for _ in range(6):
            before = cg.code
            cg.code = optimize_registers(cg.code, is_65c02=cg.is_65c02, volatile_labels=volatile_labels,
                                         procedures=procedures)
            cg.code, asm_blocks = hide_asm_blocks(cg.code, cg._instr_byte_size)
            cg.peephole_optimize()
            cg.code = restore_asm_blocks(cg.code, asm_blocks)
            if [ln.strip() for ln in cg.code] == [ln.strip() for ln in before]:
                break
    # Branch inversion: Bxx skip; JMP target; skip: → B~xx target (always safe,
    # runs unconditionally — saves 3 bytes per inverted branch).
    cg.code, asm_blocks = hide_asm_blocks(cg.code, cg._instr_byte_size)
    cg.code = cg._branch_inversion(cg.code)
    # Post-process assembly text: thread redundant jump chains, then remove
    # labels that became unreferenced as a result.
    from jump_threading import jump_threading
    from label_cleanup import cleanup_labels
    cg.code = restore_asm_blocks(jump_threading(cg.code), asm_blocks)
    cg.code = cleanup_labels(cg.code)
    cg.code = _format_assembly(cg.code, seg_zp=seg_zp, seg_bss=seg_bss)
    return "\n".join(cg.code)

