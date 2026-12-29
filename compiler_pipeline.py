
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Compilation pipeline orchestrator.

Runs the full sequence: semantic analysis, constant substitution/folding,
dead-code elimination, local-variable liveness sharing, code generation,
and post-processing (regopt.py with -O1, jumps.py).
"""

import re
import sys
from ast_nodes import (
    AsmBlock, AssignStmt, BreakStmt, CallExpr, CallStmt, ContinueStmt, Declaration, EnumDecl, ForStmt,
    Identifier, IfStmt, IncbinDirective, ListInit, Program, RepeatUntilStmt, ReturnStmt, RoutineDecl, StructDef, SwitchStmt,
    SubscriptExpr, TypeNode, WhileStmt,
)
from constants import subst_const
from symbols import FOR_TEMP, GLOBAL_SCOPE, SymbolTable, for_temp_name, Symbol, SemType
from sema import analyze_declaration, analyze_enum, analyze_struct, check_initializers
from sema_expr import ExprTypeChecker, pointer_subscript
from sema_routine import AnalyzedRoutine, analyze_routine, declare_routine
from sema_shared import array_field_addresses, is_array_name
from codegen_expr import FOOTER_MARK, ROUTINE_MARK, CodeGen
from codegen_loops import LoopPointer, needs_variable
from dce import live_statements
from asm_blocks import ASM_BEGIN, ASM_END
from errors import CompileError, SemanticError, warn_once
from ast_walker import (BUILTIN_CALLS, PART_BUILTINS, address_taken_names, asm_names, called_names, map_bodies, map_identifiers, nodes, stmt_bodies,
                        symbols_in, transform_tree, variable_names)
from interrupts import InterruptContexts, save_fewer_registers
from jumps import finish_jumps, simplify_jumps
from write_analysis import WriteAnalysis
from compound_assign import evaluate_targets_once
from unused_values import leave_out_unused_values, warn_unused_values
from module_names import check_global_names
from routine_copies import make_routine_copies
from dataclasses import dataclass, field, fields, is_dataclass, replace
from itertools import combinations, count
from typing import Any, Callable, cast


# Global variables, and routines that are called or whose address is used, in statements and initializers.
def _uses(trees: list, global_symtab: SymbolTable) -> tuple[set[str], set[str]]:
    """Names in ASM blocks count for both, so that what only assembler uses is not left out; a local variable that hides a global
    one keeps it, too.  The second set also has names that are no routine (built-in functions, variables behind @)."""
    names: set[str] = {name.removeprefix(GLOBAL_SCOPE) for name in variable_names(trees)} | {
        name for node in nodes(trees) if isinstance(node, AsmBlock) for name in asm_names(node.text)}
    return names & {sym.name for sym in global_symtab if not sym.proc_name}, called_names(trees) | address_taken_names(trees)


# Statements of a routine; the body of an #ASM routine is one ASM block.
def _routine_stmts(ast) -> list:
    """Used by the analyses that have to see calls and names in assembler text."""
    return ast.body + [AsmBlock(ast.asm_body)] if ast.pure_asm else ast.body


# Put the default parameter values into all calls that omit arguments.
def _fill_default_args(program: Program, routines: list[AnalyzedRoutine], global_symtab: SymbolTable) -> None:
    """After this pass every call has all its arguments, so pruning, slot sharing and code
    generation need not know about default values.  Call nodes are changed in place (their
    identity is the key of the debug information).

    A default value belongs to the global scope: constants are replaced by their values and a
    global hidden by a local of the caller is written as ::name (ScopedSymbolTable.lookup)."""
    params = {r.ast.name: r.ast.params for r in routines}
    values: dict[tuple[str, int], Any] = {}

    def default_value(name: str, index: int, call) -> Any:
        """Default value of a parameter with the calls inside it completed."""
        key = (name, index)
        if key not in values:
            values[key] = None      # being evaluated
            value = params[name][index].default_value
            if value is not None:
                value = subst_const(value, global_symtab)
                fill_all(value, None)
            values[key] = value
        elif values[key] is None and params[name][index].default_value is not None:
            raise SemanticError(f"Default value of parameter '{params[name][index].name}' of '{name}' depends on itself", node=call)
        return values[key]

    def fill(call, local) -> None:
        """Complete the arguments of one call; local: symbols of the calling routine."""
        def qualified(node):
            """Global name hidden by a local one → ::name."""
            return replace(node, name=GLOBAL_SCOPE + node.name) if node.name in local else node

        for i, prm in enumerate(params.get(call.name, ())):
            if i < len(call.args) and call.args[i] is not None:
                continue
            value = default_value(call.name, i, call)
            if value is None:
                raise SemanticError(f"Parameter '{prm.name}' of '{call.name}' has no default value, the argument cannot be omitted", node=call)
            if local is not None:
                value = map_identifiers(value, qualified)
            call.args[i:i + 1] = [value]

    def fill_all(tree, local) -> None:
        """The calls in a tree; the walk goes into the arguments that a call got from here."""
        for node in nodes(tree):
            if isinstance(node, (CallExpr, CallStmt)):
                fill(node, local)

    for decl in program.decls:
        for d in getattr(decl, "declarators", ()):
            fill_all(d.initializer, None)
    for r in routines:
        fill_all([d.initializer for decl in r.ast.locals for d in decl.declarators] + r.ast.body, r.symtab.local)


# Leave out what nothing uses (MODIF-2, MODIF-3).
def prune_unused(program: Program, analyzed: list[AnalyzedRoutine], global_symtab: SymbolTable) -> tuple[list[AnalyzedRoutine], list[str]]:
    """A routine stays when MAIN, a constructor, a #KEEP routine or the initializer of a global reaches it; a global variable when
    one of them uses it, or when it has a fixed address, an initializer or #KEEP.  Constants have an initializer: the addresses and
    sizes of declarations (CONST-8) need no walk.  Result: the routines that stay and the names of the others."""
    routines = {r.ast.name: r.ast for r in analyzed}
    used, calls = _uses([d.initializer for decl in program.decls for d in getattr(decl, "declarators", ())], global_symtab)
    calls |= {"MAIN", *program.constructors, *(n for n, r in routines.items() if r.keep)}
    reachable: set[str] = set()
    while new := calls - reachable:
        reachable |= new
        for routine in (routines[name] for name in new if name in routines):
            more, called = _uses([d.initializer for decl in routine.locals for d in decl.declarators] + _routine_stmts(routine), global_symtab)
            used |= more
            calls |= called

    global_symtab.keep(lambda sym: sym.name in used or sym.address is not None or sym.init is not None or sym.is_keep)
    return [r for r in analyzed if r.ast.name in reachable], sorted(routines.keys() - reachable)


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
    for ln in (part for line in lines for part in line.splitlines()):          # (a blank line has no part)
        stripped = ln.strip()
        if stripped.startswith("; ZAP_EXPORTS"):
            continue
        if user is None and (stripped.startswith(".segment ") or stripped in (ROUTINE_MARK, FOOTER_MARK)):
            out += ["", "", *[_DIVIDER] * (stripped == ROUTINE_MARK)]
        user = "inside" if stripped == ASM_BEGIN else "behind" if stripped == ASM_END else None if user == "behind" else user
        if stripped not in (ROUTINE_MARK, FOOTER_MARK):
            out.append(ln)
    return out


# True when evaluating an initializer does more than give a value: a call of a routine, PEEK, a read of a volatile variable.
def _initializer_has_effect(init, symtab) -> bool:
    """As in C, such an initializer is evaluated also when its variable is never used."""
    return bool(called_names(init) - PART_BUILTINS) or any(sym.is_volatile for sym in symbols_in(init, symtab))    # (ports, too: VOL-6)


# Leave out the variables that nothing uses any more.
def prune_unused_variables(routines: list[AnalyzedRoutine], global_symtab: SymbolTable, writes: WriteAnalysis, kept: set[str]) -> None:
    """Behind unused_values.py.  An asm block uses `ROUTINE$NAME`, also in another routine.  kept: global variables that stay in any case; so
    do those that the compiler has made (without a node)."""
    used = {name.removeprefix(GLOBAL_SCOPE) for r in routines for name in variable_names([sym.init for sym in r.locals] + r.ast.body)}
    used |= variable_names([sym.init for sym in global_symtab]) | writes.taken | kept
    global_symtab.keep(lambda sym: sym.name in used or sym.is_const or sym.address is not None or not sym.node
                       or _initializer_has_effect(sym.init, global_symtab))
    for r in routines:
        used: set[str] = {p.name for p in r.ast.params} | variable_names([sym.init for sym in r.locals] + r.ast.body)
        used |= {sym.name for sym in r.locals if f"{r.ast.name}${sym.name}" in writes.taken or _initializer_has_effect(sym.init, r.symtab)}
        table: SymbolTable = r.symtab.local
        # (a local at a fixed address and one with #KEEP stay without a use)
        table.keep(lambda sym: sym.name in used or sym.address is not None or sym.is_keep)
        r.locals = [sym for sym in r.locals if sym.name in table]


# Locals (their ids) that an expression or an initializer reads.
def _used_locals(node, name_to_id: dict[str, str]) -> set[str]:
    """Keys of name_to_id are upper-case names; None and a string read nothing."""
    return {name_to_id[name] for name in variable_names(node) if name in name_to_id}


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
@dataclass
class _CallLiveness:
    """across: (caller, callee) → locals that must not share memory with those of the callee.
    needed: (caller, callee) → {local: statement}, those that are read after the call; a
    recursive call would overwrite them."""
    across: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    needed: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)

    def record(self, caller: str, callee: str, across: set[str], after: set[str] | None = None, st: Any = None) -> None:
        """One call; st is the statement that contains it."""
        self.across.setdefault((caller, callee), set()).update(across)
        for local in after or ():
            self.needed.setdefault((caller, callee), {}).setdefault(local, st)


# Locals in expressions that are read outside of the arguments of the calls of `callee`.
def _used_beside_call(exprs: list, callee: str, name_to_id: dict[str, str]) -> set[str]:
    """`n * f(n - 1)` → n, `f(n - 1)` → nothing.  Also for initial values."""

    def without_args(node: Any) -> Any:
        """Copy of an expression without the calls of callee."""
        if isinstance(node, CallExpr) and node.name == callee:
            return None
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

    def block(stmts: list, out: set[str], brk: set[str] | None, cont: set[str] | None) -> set[str]:
        """Live-in of a nested block."""
        return _liveness_block(stmts, out, name_to_id, valid_callees, call_live_across, caller_name, graph, class_key,
                               for_temp_map, brk, cont)

    def calls_in(node, across: set[str], after: set[str], st) -> None:
        """The calls of a condition: across: live during the call; after: live behind the condition."""
        for callee in called_names(node) & valid_callees:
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
        temps: set[str] = {name_to_id[n] for n in for_temp_map.get(id(st), ()) if n in name_to_id}
        pointers: set[str] = {t for t in temps if t.partition("::")[2].startswith((f"{FOR_TEMP}PTR_", f"{FOR_TEMP}OFS_"))}

        if isinstance(st, AsmBlock):
            live = set(name_to_id.values()) | live
            for callee in called_names(st) & valid_callees:
                call_live_across.record(caller_name, callee, live)

        elif isinstance(st, CallStmt):
            uses: set[str] = set().union(*(_used_locals(a, name_to_id) for a in st.args))
            # The statement's own callee and every call nested in its arguments
            # (e.g. f(a, g(b))): locals live after the statement and the argument
            # variables must not share slots with any of their locals.
            for callee in called_names(st) & valid_callees:
                # the arguments of the statement's own call are not needed any more
                nested: bool = any(callee in called_names(a) for a in st.args)
                call_live_across.record(caller_name, callee, live | uses,
                                        live | (_used_beside_call(st.args, callee, name_to_id) if nested else set()), st)
            live = live | uses

        elif isinstance(st, AssignStmt):
            uses = _used_locals(st.rhs, name_to_id) | (set() if isinstance(st.lhs, Identifier) else _used_locals(st.lhs, name_to_id))
            defs: set[str] = {name_to_id[st.lhs.name]} if isinstance(st.lhs, Identifier) and st.lhs.name in name_to_id else set()
            for callee in called_names(st) & valid_callees:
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
            branches = block(st.then_body, live, break_live, continue_live) | block(st.else_body, live, break_live, continue_live)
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
            for callee in (called_names(st.start) | called_names(st.end) | called_names(st.step)) & valid_callees:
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
        defs: set[str] = {name_to_id[sym.name]} if sym.name in name_to_id else set()
        calls = {node.name: node for node in nodes(sym.init) if isinstance(node, CallExpr)}      # (the node: the position for a warning)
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
        for name in sorted(writes.jsr[r.ast.name] & writes.declared):
            raise SemanticError(f"'{name}' is an interrupt handler (#INTERRUPT) and cannot be called (JSR in '{r.ast.name}')", node=r.ast)


# A routine called by an interrupt handler and by other code exists only once.
def _warn_shared_with_interrupt(contexts: InterruptContexts, touched: set[str], routines: list) -> None:
    """touched: routines that write their own variables or temporaries; the others do no harm."""
    for r in routines:
        name: str = r.ast.name
        other: int | None = contexts.shared.get(name)
        if other is None or name not in touched:
            continue
        handler: str = contexts.handlers[contexts.number(name) - 1]
        caller: str = f"by '{contexts.handlers[other - 1]}'" if other else "by the main program"
        warn_once(r.ast, f"'{name}' is called by the interrupt handler '{handler}' and {caller}: an interrupt during "
                         "the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)")


# Locals that are never live at the same time share a slot (Symbol.shared_slot).
def share_locals_liveness(routines: list[AnalyzedRoutine], for_temp_map: dict[int, set[str]], contexts: InterruptContexts,
                          writes: WriteAnalysis) -> None:
    """Routines that unknown code can call share nothing."""
    valid_callees = {r.ast.name for r in routines}

    def class_for(sym: Symbol) -> tuple:
        """Only locals of one class share a slot: pointers, arrays (of pointers or not), structs and the other scalars,
        each with one size, with the same #ZP or #BSS.  The class decides the segment (zero page or BSS) of the slot."""
        return sym.type.is_pointer, sym.is_array, sym.type.is_struct_value, sym.size, sym.force_zp, sym.force_bss

    # Locals of every routine.  Constants, fixed addresses, ports, static, volatile and #KEEP locals keep their own storage,
    # and so do locals whose address is taken (@x, @arr[i], @s.field) and those that an asm block of another routine names:
    # they can be used at any time, also in callees
    local_info: dict[str, Symbol] = {}
    local_class: dict[str, tuple] = {}
    routine_locals: dict[str, list[str]] = {}
    for r in routines:
        addr_taken: set[str] = address_taken_names(r.ast.body, r.locals)
        ids: list[str] = routine_locals.setdefault(r.ast.name, [])
        for sym in r.symtab.local:              # (parameters, locals and hidden variables)
            local_id = f"{r.ast.name}::{sym.name}"
            if not (sym.is_const or sym.is_static or sym.is_volatile or sym.is_keep
                    or r.ast.name in writes.called_from_anywhere or sym.name in addr_taken or f"{r.ast.name}${sym.name}" in writes.named_elsewhere):
                local_info[local_id] = sym
                local_class[local_id] = class_for(sym)
                ids.append(local_id)

    # Liveness + interference
    graph: dict[str, set[str]] = {}
    call_live_across = _CallLiveness()
    for r in routines:
        name_to_id = {local_id.partition("::")[2]: local_id for local_id in routine_locals[r.ast.name]}
        live_after_body = _liveness_block(_routine_stmts(r.ast), set(), name_to_id, valid_callees, call_live_across, r.ast.name,
                                          graph, local_class, for_temp_map=for_temp_map)
        _liveness_inits(r.locals, live_after_body, name_to_id, valid_callees, call_live_across, r.ast.name, graph, local_class)

    # Routines that a routine calls, also through others
    direct_calls: dict[str, set[str]] = {}
    for (caller, callee) in call_live_across.across:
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
    for (caller, callee), live_ids in call_live_across.across.items():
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
    for call in nodes([r.ast.body for r in routines]):
        if not isinstance(call, (CallExpr, CallStmt)):
            continue
        pids = param_ids.get(call.name, [])
        for j, arg in enumerate(call.args):
            for nested in called_names(arg) & valid_callees:
                for routine in {nested} | transitive_calls[nested]:
                    for earlier in pids[:j]:
                        for other in routine_locals[routine]:
                            _add_edge(earlier, other, graph, local_class)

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


# Hidden variables of loops, before the liveness analysis, which gives them their places.
def _predeclare_for_loop_temps(routines: list[AnalyzedRoutine], cg: CodeGen) -> dict[int, set[str]]:
    """The bound and the step of a FOR loop that are neither a constant nor a variable the loop cannot change, and the hidden pointers
    and offsets of all loops (codegen_loops).  The keys are id(loop statement)."""
    for_temp_map: dict[int, set[str]] = {}
    count: int = 0

    def declare_temp(r, kind: str, type_base: str, is_pointer: bool = False, optional: bool = False) -> str:
        """kind: END, STEP, PTR or OFS.  optional: see Symbol.is_loop_pointer."""
        nonlocal count
        count += 1
        name: str = for_temp_name(kind, count)
        r.symtab.local.define(Symbol(name, SemType(type_base, is_pointer), proc_name=r.ast.name, is_loop_pointer=optional))
        return name

    for r in routines:
        cg.writes.enter(r)
        with cg.scope(r.symtab):
            for st in nodes(r.ast.body):
                if not isinstance(st, ForStmt):
                    continue
                for kind, operand in (("END", st.end), ("STEP", st.step)):
                    if operand is not None and needs_variable(operand, st, r.symtab, cg.writes):
                        width: int = max(cg.tc_check(e).sem_type.width for e in (st.var, operand))      # (a pointer counts as a WORD)
                        name = declare_temp(r, kind, {1: "BYTE", 2: "WORD", 4: "LONG"}[width])
                        for_temp_map.setdefault(id(st), set()).add(name)
        for st, hidden in cg.loops.plan(r):
            is_pointer: bool = isinstance(hidden, LoopPointer)
            hidden.name = declare_temp(r, "PTR" if is_pointer else "OFS", "BYTE", is_pointer=is_pointer, optional=True)
            for_temp_map.setdefault(id(st), set()).add(hidden.name)

    return for_temp_map


# Estimate how often every scalar variable is used; zero page is given out in this order.
def prioritize_for_zeropage(routines: list[AnalyzedRoutine]) -> None:
    """Every use counts 1, ten times more for every loop around it (at most three); a pointer that an asm block uses with
    (pointer),Y comes first of all, assembler needs it in zero page.  It decides only when zero page is too small: between
    pointers, and between the other variables that have no shared slot (global and static ones)."""
    def count(expr: Any, weight: int, symtab) -> None:
        """Variables in an expression."""
        for sym in symbols_in(expr, symtab):
            sym.zp_priority += weight

    def visit(stmts: list, depth: int, symtab) -> None:
        """Conditions of loops are evaluated in every pass, the start of FOR only once; its bound and step in every pass
        when they are variables (otherwise their hidden variable)."""
        here: int = 10 ** min(depth, 3)
        for st in stmts:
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
            else:
                count(map_bodies(st, lambda _body: []), inside, symtab)
            for body in stmt_bodies(st):
                visit(body, depth + loop, symtab)

    for r in routines:
        visit(_routine_stmts(r.ast), 0, r.symtab)


_ZP_FIRST: int = sys.maxsize    # zero-page priority of a pointer that an asm block uses with (pointer),Y


# #NOEXPORT variables, constants, procedures and functions of .module files → hidden in other files.
def _collect_private_names(program: Program, global_symtab: SymbolTable) -> None:
    """The parser hides types only in declarations."""
    is_module = program.debug["file_is_module"]
    for d in [*program.decls, *program.procs]:
        if getattr(d, "noexport", False):                   # (not the data of .incbin)
            global_symtab.private.update({x.name: x.filename for x in getattr(d, "declarators", [d]) if is_module[x.filename]})


# Declaration of scalar constants (no storage, only compile-time values).
def _is_scalar_const(d) -> bool:
    """const byte / word / long / pointer without dimensions."""
    return d.is_const and not any(isinstance(x.initializer, ListInit) for x in d.declarators)


# Enums, struct definitions, constants and global variables: they may refer to each other in any order.
def _analyze_global_decls(program: Program, global_symtab: SymbolTable) -> None:
    """Enum values and array sizes of fields may contain constants, constants may contain enum
    members and SIZEOF() of types and of variables, sizes and addresses of variables contain constants.
    Items that fail are tried again as long as others succeed; then the first remaining one reports
    its error.  The initializers of variables are checked later (sema.check_initializers())."""
    declarations = [replace(d, declarators=[x]) for d in program.decls if isinstance(d, Declaration) for x in d.declarators]
    pending: list[tuple[Callable, Any]] = [(analyze_enum, d) for d in program.decls if isinstance(d, EnumDecl)]
    pending += [(analyze_struct, d) for d in program.procs if isinstance(d, StructDef)]
    pending += [(analyze_declaration, d) for d in sorted(declarations, key=lambda d: not _is_scalar_const(d))]
    while pending:
        failed: list[tuple[Callable, Any]] = []
        for analyze, node in pending:
            try:
                analyze(node, global_symtab)
            except SemanticError:
                failed.append((analyze, node))
        if len(failed) == len(pending):
            nodes = [node for _, node in failed]
            _check_circle(nodes)
            analyze, node = failed[_first_without_failed(nodes)]
            analyze(node, global_symtab)
        pending = failed


# Name of a global declaration that _analyze_global_decls analyses.
def _decl_name(d: Any) -> str:
    """An enum, a struct, a union or one declarator."""
    return (d.declarators[0] if isinstance(d, Declaration) else d).name


# Names that a declaration needs before it can be analysed.
def _needs(d: Any) -> set[str]:
    """Of a variable only its sizes and its address; of a struct also the types of its fields that are no pointers."""
    if isinstance(d, Declaration) and not _is_scalar_const(d):
        return variable_names(*(tree for x in d.declarators for tree in (x.array_sizes, x.address)))
    if isinstance(d, StructDef):
        return variable_names(d) | {f.type.base for f in d.fields if not f.type.is_pointer}
    return variable_names(d)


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


# p[i] with a pointer becomes (p + i)^ (PTR-7).
def _elements_behind_pointers(tree, symtab):
    """Behind the checks: from here on SubscriptExpr is an element of an array or an array field, and the name at the beginning of a target is
    the variable that is written."""
    tc = ExprTypeChecker(symtab)

    def rewrite(node):
        """The other form, or None."""
        if isinstance(node, SubscriptExpr) and not is_array_name(node.array, tc.check(node.array), symtab):
            return pointer_subscript(node)
        return None

    return transform_tree(tree, rewrite)


# The name of an enum is a type with its base type, as in C: `Mode m`, `Mode ^p`, parameters, results, fields.
def _enum_types(program: Program) -> None:
    """Replaced in the declarations before anything else sees them; statements stay the same objects."""
    bases = {d.name: d.base for d in program.decls if isinstance(d, EnumDecl)}     # (without a base: byte)

    def base_type(node: Any) -> Any:
        """The replacement of a TypeNode, or None."""
        return replace(node, base=bases[node.base]) if isinstance(node, TypeNode) and node.base in bases else None

    program.decls = cast(list, transform_tree(program.decls, base_type))
    program.procs = cast(list, transform_tree(program.procs, base_type))


# Global and static variables whose last values somebody wants to see behind the end of the program (--keep-globals).
def _wanted_variables(names: str, routines: list[AnalyzedRoutine], global_symtab: SymbolTable) -> set[str]:
    """names: NAME and ROUTINE.NAME with commas, `*`: all of them, empty: none.  The result has ROUTINE$NAME."""
    known = {sym.name for sym in global_symtab if not sym.is_const} | {f"{r.ast.name}${sym.name}" for r in routines for sym in r.locals if sym.is_static}
    if names == "*":
        return known
    wanted = [name.strip().upper() for name in names.split(",") if name.strip()]
    for name in wanted:
        if name.replace(".", "$") not in known:
            raise CompileError(f"--keep-globals: the program has no global or static variable '{name}'", filename="<cli>")
    return {name.replace(".", "$") for name in wanted}


def compile_program(program: Program, *, target_6502: bool, command_line: str, defined_symbols: set[str], enable_peephole: bool, seg_zp: str,
                    seg_bss: str, seg_code: str, module_mode: bool, zp_start: int, keep_globals: str = "") -> str:
    """Run the full compile pipeline from AST to assembly output.  keep_globals: value of the option, see _wanted_variables()."""
    _enum_types(program)
    check_global_names(program)
    # #COPY: own copies of routines for the interrupt handlers that call them
    make_routine_copies(program)

    # --- declarations ---
    global_symtab = SymbolTable()
    _collect_private_names(program, global_symtab)
    _analyze_global_decls(program, global_symtab)
    declared = [p for p in program.procs if isinstance(p, RoutineDecl)]
    for r in declared:
        if r.name in BUILTIN_CALLS:
            raise SemanticError(f"'{r.name}' is a built-in keyword and cannot be used as a procedure or function name", node=r)
        declare_routine(r, global_symtab)

    # Names of .define and -D (upper case, as all names): LEX-3
    named = [("Constant" if d.is_const else "Variable", x) for d in program.decls if isinstance(d, Declaration) for x in d.declarators]
    for kind, node in named + [(r.kind.capitalize(), r) for r in declared]:
        if node.name in defined_symbols:
            raise SemanticError(f"{kind} '{node.name}' conflicts with .define symbol", node=node)

    # Initializers of globals (they may call functions and use addresses of routines, which are known now); an array field
    # used as a value is its address (array_field_addresses()), also in the symbol, from which the code generator takes it
    global_tc = ExprTypeChecker(global_symtab)
    for k, d in enumerate(program.decls):
        if isinstance(d, Declaration):
            d = program.decls[k] = cast(Declaration, array_field_addresses(d, global_tc))
            for x in d.declarators:
                global_symtab.lookup(x.name).init = x.initializer
            check_initializers(d, global_symtab)

    # A module is no program
    if not module_mode and "MAIN" not in global_symtab.routines:
        raise SemanticError("Program must have a 'main()' procedure", line=1, col=1)

    # --- procedures and functions ---
    analyzed: list[AnalyzedRoutine] = [analyze_routine(r, global_symtab) for r in declared]
    _fill_default_args(program, analyzed, global_symtab)
    warn_unused_values(analyzed)
    # Dead branches go before the pruning (PROG-1): a routine that only they call is left out, too
    for r in analyzed:
        r.ast = replace(r.ast, body=_elements_behind_pointers(live_statements(r.ast.body, r.symtab), r.symtab))
    for scope, symbols in [(global_symtab, global_symtab), *((r.symtab, r.symtab.local) for r in analyzed)]:
        for sym in symbols:
            sym.init = _elements_behind_pointers(sym.init, scope)
    wanted = _wanted_variables(keep_globals, analyzed, global_symtab)
    routines, left_out = prune_unused(program, analyzed, global_symtab)

    # Buffers for the results of struct functions (behind the pruning, which would leave them out)
    for r in routines:
        if r.ret_type is not None and r.ret_type.is_struct_value:
            r.result = Symbol(f"_RETBUF_{r.ast.name}", r.ret_type)              # (a name of the user cannot start with `_`)
            global_symtab.define(r.result)

    cg = CodeGen(global_symtab, routines, is_65c02=not target_6502, optimize=enable_peephole, source_lines=program.debug["lines"],
                 seg_zp=seg_zp, seg_bss=seg_bss, seg_code=seg_code, zp_start=zp_start)
    cg.check_constants(global_symtab, global_symtab)
    for r in analyzed:
        cg.check_constants(r.symtab, r.locals)
    # What code outside of this program can use.  The output is one assembler file without .export, so only
    # #KEEP and #EXPORT say that somebody unknown may call a routine or read a variable; a module that is
    # checked alone has unknown callers for all its exported names.
    outside = {r.ast.name for r in routines if r.ast.keep or r.ast.export}
    outside |= {sym.name for sym in global_symtab if sym.is_keep or sym.export}
    outside |= {f"{r.ast.name}${sym.name}" for r in routines for sym in r.locals if sym.is_keep}
    if module_mode:
        outside |= program.exports & (
            {r.ast.name for r in routines} | {sym.name for sym in global_symtab})
    cg.exports = outside

    # Volatile memory (VOL-1; sema marks variables at a fixed address and ports volatile, VOL-6) and ports, known before any
    # code is generated and before the loops are planned: copies of blocks keep their order there, the optimisers do not
    # track it, an access to a port is never moved to another address or done twice (read-modify-write)
    variables: list[Symbol] = [*global_symtab, *(s for r in routines for s in r.symtab.local)]
    cg.variables = {sym.asm_name(): sym for sym in variables}
    cg.volatile_labels = {sym.asm_name() for sym in variables if sym.is_volatile}
    cg.port_labels = {sym.asm_name() for sym in variables if sym.is_port}
    cg.fixed_labels = {sym.asm_name(): (sym.address, sym.address + sym.size) for sym in variables if sym.address is not None}

    everything = WriteAnalysis(routines, list(global_symtab))
    leave_out_unused_values(routines, global_symtab, everything, outside, wanted, cg)
    prune_unused_variables(routines, global_symtab, everything, outside | wanted)
    cg.gen_file_header(command_line, left_out)
    cg.gen_start(program.constructors)

    # The target of `a[f()] += 1` is evaluated once; hidden variables of loops are declared below, so
    # that the liveness analysis can track all of them
    cg.writes = WriteAnalysis(routines, list(global_symtab))
    evaluate_targets_once(routines, cg.writes)
    roots: set[str] = {"MAIN"} | {c for c in program.constructors}
    for sym in list(global_symtab) + [s for r in routines for s in r.locals if s.is_static]:
        roots |= called_names(sym.init)
    _check_no_handler_called(cg.writes, routines)
    cg.contexts = InterruptContexts(cg.writes, roots)
    cg.for_temp_map = _predeclare_for_loop_temps(routines, cg)
    share_locals_liveness(routines, cg.for_temp_map, cg.contexts, cg.writes)
    prioritize_for_zeropage(routines)
    cg.place_in_zeropage()

    for p in program.procs:
        if isinstance(p, IncbinDirective):
            cg.emit_incbin(p.filename)
        elif p.name in cg.routines:
            cg.gen_routine(cg.routines[p.name])
    _warn_shared_with_interrupt(cg.contexts, cg.touches_memory, routines)

    # The variables in front of the first line of the code (GLOBAL_START), so that ca65 knows what is in zero page
    code_start: int = cg.code.index("GLOBAL_START:") - 1
    header, cg.code = cg.code[:code_start], cg.code[code_start:]
    cg.code = header + cg.gen_vars_block() + cg.code
    cg.gen_file_footer()
    if enable_peephole:
        # regopt.py (values and liveness of registers, flags, memory) and jumps.py open opportunities for each other:
        # alternate until nothing changes (a chain of known conditions needs a round for each of them) or a code comes
        # back a second time.
        from regopt import optimize_registers
        volatile_labels = cg.volatile_labels | cg.peeked_labels
        results = {cg.asm_symbol_name(r.ast.name): 0 if r.ret_type is None else r.ret_type.width for r in routines}
        handlers = {cg.asm_symbol_name(r.ast.name) for r in routines if r.ast.interrupt}
        private, scratch = cg.contexts.private_labels(cg.writes, routines, list(global_symtab))
        transient = {sym.asm_name() for sym in cg.symbols if sym.is_transient}
        seen: set[tuple[str, ...]] = set()
        while (state := tuple(ln.strip() for ln in cg.code)) not in seen:
            seen.add(state)
            cg.code = simplify_jumps(optimize_registers(cg.code, is_65c02=cg.is_65c02, volatile_labels=volatile_labels,
                                                        results=results, private=private, scratch=scratch, transient=transient))
        if handlers:
            cg.code = save_fewer_registers(cg.code, handlers, cg.is_65c02)
        cg.code = cg.code[cg.code.index("GLOBAL_START:") - 1:]
        cg.code = header + cg.gen_vars_block() + cg.code        # (many variables are only in registers now)
    cg.code = _move_equates_up(finish_jumps(cg.code, cg.is_65c02), seg_code)
    cg.code = _format_assembly(cg.code)
    return "\n".join(cg.code)

