# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Values that nobody reads (PROG-11, the warning: PROG-12): an assignment to a variable whose value is not used behind it is left out, with
the computation of the value; when that does something else (a call, volatile data, PEEK), only the assignment goes.

One walk through every routine from its end to its beginning.  A variable is needed at a place when a statement that can run behind it
reads the variable before it gets another value.  A value counts as read only when the statement that reads it stays:
`x += 1` alone in a loop does not keep x.  Loops are walked until nothing changes, the set only grows.

  * local variables and parameters are not needed any more where their routine ends;
  * a global or static variable is needed there, and wherever a routine is called, when some routine reads the value of others: when it is
    needed at the beginning of a routine, behind a call of a routine that can change it or behind an asm block.  The walks find these
    variables (_Walk.outside) and are repeated with them until there is no new one;
  * arrays, volatile variables, those with a fixed address, with #KEEP or #EXPORT, those whose address is used, that an
    asm block names or that an interrupt handler reads always count as needed.
"""

from collections.abc import Callable
from dataclasses import replace
from typing import cast

from ast_nodes import AsmBlock, AssignStmt, BreakStmt, CallExpr, CallStmt, ContinueStmt, Expr, ForStmt, Identifier, IfStmt, RepeatUntilStmt, ReturnStmt, SwitchStmt, WhileStmt
from ast_walker import BUILTIN_CALLS, PART_BUILTINS, address_taken_names, called_names, map_bodies, nodes, symbols_in, variable_names
from codegen_expr import CodeGen
from errors import warn_once
from sema_routine import AnalyzedRoutine
from symbols import GLOBAL_SCOPE, Symbol, SymbolTable
from write_analysis import WriteAnalysis

_Names = frozenset[str]
_NOTHING: _Names = frozenset()


class _Walk:
    """One routine."""

    def __init__(self, own: _Names, others: _Names, shared: _Names, changed: dict[str, _Names], has_effect: Callable[[Expr], bool]) -> None:
        """own: variables that end with the routine; others: global and static ones; shared: those of them that others can read;
        changed: routine called here → those of the others that it can change."""
        self.own, self.others, self.shared, self.changed_by, self.has_effect = own, others, shared, changed, has_effect
        self.known = own | others
        self.outside: _Names = _NOTHING     # global and static variables whose value comes from outside: from a caller or a called routine
        self.stored: set[int] = set()       # assignments whose value is read, FOR loops whose variable is read behind them
        self.runs: set[int] = set()         # assignments and IF statements that do something
        self.unset: dict[int, _Names] = {}  # loop → variables that are not needed where it begins

    # Walk through all statements.
    def routine(self, stmts: list) -> None:
        """What is needed at the beginning comes from the caller, or from the call before."""
        first = self.block(stmts, self.shared, _NOTHING, _NOTHING)
        self.outside |= first & self.others         # (block() changes it, too)

    # Variables needed in front of expressions.
    def _before(self, live: _Names, *exprs: Expr | None) -> _Names:
        """live: needed behind them.  The names in expressions that are only an address or a type count, too."""
        live |= self.known & variable_names(*exprs)
        for name in called_names(*exprs) - BUILTIN_CALLS:
            live = self._before_call(live, self.changed_by[name])
        return live

    # Variables needed in front of a call.
    def _before_call(self, live: _Names, changed: _Names) -> _Names:
        """changed: what the routine can change; the value that is needed behind the call can come from there."""
        self.outside |= live & changed
        return live | self.shared

    # Variables needed in front of statements.
    def block(self, stmts: list, live: _Names, at_break: _Names, at_continue: _Names) -> _Names:
        """live: needed behind them; at_break, at_continue: where these statements go."""
        for st in reversed(stmts):
            live = self._statement(st, live, at_break, at_continue)
        return live

    # Variables needed in front of a statement.
    def _statement(self, st, live: _Names, at_break: _Names, at_continue: _Names) -> _Names:
        """The other statements (messages) change nothing."""
        if isinstance(st, AssignStmt):
            return self._assignment(st, live)
        if isinstance(st, CallStmt):
            live = self._before(live, *st.args)
            return live if st.name in BUILTIN_CALLS else self._before_call(live, self.changed_by[st.name])
        if isinstance(st, AsmBlock):
            return self.own | self._before_call(live & self.others, self.others)         # (it can also jump to another block)
        if isinstance(st, ReturnStmt):
            return self._before(self.shared, st.expr)
        if isinstance(st, BreakStmt):
            return at_break
        if isinstance(st, ContinueStmt):
            return at_continue
        if isinstance(st, IfStmt):
            branches = self.block(st.then_body, live, at_break, at_continue) | self.block(st.else_body, live, at_break, at_continue)
            if not self.has_effect(st.cond) and all(map(self.left_out, [*st.then_body, *st.else_body])):
                return live
            self.runs.add(id(st))
            return self._before(branches, st.cond)
        if isinstance(st, (WhileStmt, RepeatUntilStmt)):
            test = self._before(live, st.cond)
            while not (first := self.block(st.body, test, live, test)) <= test:
                test = self._before(test | first, st.cond)
            self.unset[id(st)] = self.known - (test | first)
            return test if isinstance(st, WhileStmt) else first
        if isinstance(st, ForStmt):
            # the bound and the step can be read in every pass
            test = self._before(live, st.var, st.end, st.step)
            while not (first := self.block(st.body, test, live, test)) <= test:
                test = self._before(test | first, st.end, st.step)
            self.unset[id(st)] = self.known - test
            if st.var.name in live or st.var.name not in self.known:
                self.stored.add(id(st))
            return self._before(test - {st.var.name}, st.start)
        if isinstance(st, SwitchStmt):
            # a branch without BREAK continues with the next one; without DEFAULT no branch needs to run
            first, needed = live, _NOTHING if any(case.is_default for case in st.cases) else live
            for case in reversed(st.cases):
                first = self.block(case.body, first, live, at_continue)
                needed |= first
            return self._before(needed, st.expr)
        return live

    # Variables needed in front of an assignment.
    def _assignment(self, st: AssignStmt, live: _Names) -> _Names:
        """An element, a field or data behind a pointer is always needed."""
        if not isinstance(st.lhs, Identifier) or st.lhs.name not in self.known:
            self.stored.add(id(st))
            return self._before(live, st.lhs, st.rhs)
        if st.lhs.name in live:
            self.stored.add(id(st))
            return self._before(live - {st.lhs.name}, st.rhs)
        if self.has_effect(st.rhs):
            self.runs.add(id(st))
            return self._before(live, st.rhs)
        return live

    # True for an assignment that nothing needs, and an IF with only such ones.
    def left_out(self, st) -> bool:
        """Every other statement stays (an empty loop can be a delay)."""
        return isinstance(st, (AssignStmt, IfStmt)) and id(st) not in self.stored | self.runs

    # The statements that stay.
    def result(self, stmts: list) -> list:
        """A call whose result nobody reads is a statement of its own."""
        new: list = []
        for st in stmts:
            if self.left_out(st):
                continue
            if isinstance(st, AssignStmt) and id(st) not in self.stored and isinstance(st.rhs, CallExpr):
                st = CallStmt(st.rhs.name, st.rhs.args, st.line, st.col, st.filename)
            elif isinstance(st, ForStmt):
                st = replace(st, unset=self.unset[id(st)], needs_last=id(st) in self.stored)
            elif isinstance(st, (WhileStmt, RepeatUntilStmt)):
                st = replace(st, unset=self.unset[id(st)])
            new.append(map_bodies(st, self.result))
        return new


# True for a variable whose values can be left out.
def _is_plain(sym: Symbol) -> bool:
    """In ordinary memory, no array (ports and variables with a fixed address are volatile, VOL-6)."""
    return not (sym.is_const or sym.is_array or sym.is_volatile or sym.is_keep)


# Warning for local variables that get values which nobody uses (PROG-12).
def warn_unused_values(routines: list[AnalyzedRoutine]) -> None:
    """The program as it is written, before the branches with a constant condition are gone: every use counts, wherever it is, except
    in a value for the variable itself or for another one that nobody uses.  `x = STATUS` is the way to read a port without
    using its value: no warning for x."""
    asm = called_names([node for r in routines for node in nodes(r.ast.body, AsmBlock(r.ast.asm_body)) if isinstance(node, AsmBlock)])
    for r in routines:
        declared = [d for decl in r.ast.locals for d in decl.declarators]
        own = {d.name for d in declared if _is_plain(r.symtab.lookup(d.name)) and f"{r.ast.name}${d.name}" not in asm}
        stores = [st for st in nodes(r.ast.body) if isinstance(st, AssignStmt) and isinstance(st.lhs, Identifier)]
        inside = {id(node) for st in stores for node in nodes(st)}
        values = [(d.name, d.initializer) for d in declared if d.initializer is not None] + [(cast(Identifier, st.lhs).name, st.rhs) for st in stores]
        used = {node.name for node in nodes(r.ast.body) if isinstance(node, Identifier) and id(node) not in inside}
        used |= {name for name, value in values if name not in own or any(sym.is_volatile for sym in symbols_in(value, r.symtab))}
        # (what a call in a value gets is used)
        while more := {n for name, value in values if name in used or called_names(value) - PART_BUILTINS for n in variable_names(value)} - used:
            used |= more
        for d in declared:
            if d.name not in used and any(d.name == name for name, _ in values):
                warn_once(d, f"The value of '{d.name}' is never used (declare it with #KEEP when it has to be computed all the same)")


# Leave out the values that nobody reads.
def leave_out_unused_values(routines: list[AnalyzedRoutine], global_symtab: SymbolTable, writes: WriteAnalysis, exports: set[str],
                            wanted: set[str], cg: CodeGen) -> None:
    """exports: names that code outside of the program can use; wanted: global and static variables (NAME, ROUTINE$NAME) that somebody looks at
    behind the end of the program."""
    own: dict[str, _Names] = {}
    others: dict[str, dict[str, str]] = {}      # routine → global and static variables: name in the routine → name in `needed`
    values: dict[str, dict[str, AssignStmt]] = {}       # routine → initial values of its local variables
    # (the variables without a node are those of the compiler; `::NAME` is only in default values)
    behind_locals = {name.removeprefix(GLOBAL_SCOPE) for r in routines for name in variable_names(r.ast.body) if name.startswith(GLOBAL_SCOPE)}
    global_names = {sym.name for sym in global_symtab if _is_plain(sym) and sym.node} - writes.taken - writes.seen_by_handlers - exports - behind_locals
    for r in routines:
        name = r.ast.name
        taken = address_taken_names(r.ast.body, [sym.init for sym in r.locals])
        local = [sym for sym in r.symtab.local if _is_plain(sym) and sym.name not in taken and f"{name}${sym.name}" not in writes.taken]
        own[name] = frozenset(sym.name for sym in local if not sym.is_static)
        others[name] = {n: n for n in global_names - {sym.name for sym in r.symtab.local}} | {sym.name: f"{name}${sym.name}" for sym in local if sym.is_static}
        values[name] = {sym.name: AssignStmt(Identifier(sym.name), cast(Expr, sym.init)) for sym in r.locals if sym.init is not None and not sym.is_static}

    # Routine → routine that it calls → what that can change of its global and static variables: a static one only when it runs once more
    changed_by = {name: {callee: frozenset(n for n, key in names.items() if callee in writes.with_asm
                                           or (name in writes.recursive if "$" in key else key in writes.writes[callee]))
                         for callee in writes.direct_calls[name]} for name, names in others.items()}

    # Global and static variables: symbol; name in `needed` (None: always needed); has its initial value an effect; what this value reads
    at_start: list[tuple[Symbol, str | None, bool, set[str]]] = []
    scopes = [(r.symtab, [sym for sym in r.locals if sym.is_static], others[r.ast.name]) for r in routines]
    for scope, symbols, names in [(global_symtab, [*global_symtab], {n: n for n in global_names}), *scopes]:
        with cg.scope(scope):
            at_start += [(sym, names.get(sym.name), cg.has_effect(cast(Expr, sym.init)), {names[n] for n in variable_names(sym.init) & names.keys()})
                         for sym in symbols]

    walks: dict[str, _Walk] = {}
    needed: set[str] = set()
    more = set(wanted)
    while True:
        needed |= more
        for r in routines:
            name, names = r.ast.name, others[r.ast.name]
            shared = frozenset(n for n, key in names.items() if key in needed)
            if name not in walks or walks[name].shared != shared:
                walks[name] = _Walk(own[name], frozenset(names), shared, changed_by[name], cg.has_effect)
                with cg.scope(r.symtab):
                    walks[name].routine([*values[name].values(), *r.ast.body])
            more |= {names[n] for n in walks[name].outside}
        more = more.union(*(reads for _, key, effect, reads in at_start if key is None or key in needed or effect))
        if more <= needed:
            break

    for r in routines:
        walk = walks[r.ast.name]
        for variable, st in values[r.ast.name].items():
            if walk.left_out(st):
                r.symtab.local.lookup(variable).init = None
        r.ast = replace(r.ast, body=walk.result(r.ast.body))
    for sym, key, effect, _ in at_start:
        if key is not None and key not in needed:
            sym.is_transient = True
            sym.init = sym.init if effect else None
