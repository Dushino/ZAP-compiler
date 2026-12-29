# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Values that nobody reads (PROG-11, the warning: PROG-12): an assignment to a variable whose value is not used behind it is left out, with
the computation of the value; when that does something else (a call, volatile data, PEEK), only the assignment goes.  A call of a routine
that does nothing goes, too, when nobody needs its result (PROG-14), and a parameter that its routine never reads (PROG-15).

One walk through every routine from its end to its beginning.  A variable is needed at a place when a statement that can run behind it
reads the variable before it gets another value.  A value counts as read only when the statement that reads it stays:
`x += 1` alone in a loop does not keep x.  Loops are walked until nothing changes, the set only grows.

  * local variables and parameters are not needed any more where their routine ends;
  * a global or static variable is needed there, and wherever a routine is called, when some routine reads the value of others: when it is
    needed at the beginning of a routine, behind a call of a routine that can change it or behind an asm block.  The walks find these
    variables (_Walk.outside) and are repeated with them until there is no new one;
  * arrays, volatile variables, those with a fixed address, with #KEEP or #EXPORT, those whose address is used, that an
    asm block names or that an interrupt handler reads always count as needed;
  * a routine does nothing (it is "quiet") when what is left of it only reads and computes: it has no loop (that can be a delay) and no asm
    block, does not call itself, stores only into its own variables or into those that nobody needs, and has no static variable whose initial
    value does something.  All routines begin as quiet ones.
"""

from collections.abc import Callable
from dataclasses import replace
from typing import cast

from ast_nodes import AsmBlock, AssignStmt, BreakStmt, CallExpr, CallStmt, ContinueStmt, Expr, ForStmt, Identifier, IfStmt, RepeatUntilStmt, ReturnStmt, SwitchStmt, WhileStmt
from ast_walker import (
    BUILTIN_CALLS, PART_BUILTINS, address_taken_names, called_names, map_bodies, nodes, root_name, stmt_bodies, symbols_in, variable_names,
)
from codegen_expr import CodeGen
from errors import warn_once
from sema_routine import AnalyzedRoutine
from symbols import GLOBAL_SCOPE, Symbol, SymbolTable
from write_analysis import WriteAnalysis

_Names = frozenset[str]
_NOTHING: _Names = frozenset()
_RESULT: _Names = frozenset({"asm"})        # among the variables that are needed: the registers with the result of a call statement (no name of a variable)


class _Walk:
    """One routine."""

    def __init__(self, own: _Names, others: _Names, shared: _Names, quiet: _Names, changed: dict[str, _Names],
                 has_effect: Callable[[Expr | None], bool]) -> None:
        """own: variables that end with the routine; others: global and static ones; shared: those of them that others can read; quiet: the
        routines called here that do nothing; changed: routine called here → those of the others that it can change."""
        self.own, self.others, self.shared, self.quiet, self.changed_by, self.has_effect = own, others, shared, quiet, changed, has_effect
        self.known = own | others
        self.first: _Names = _NOTHING       # needed at the beginning of the routine
        self.changed = False                # result() has left out something
        self.outside: _Names = _NOTHING     # global and static variables whose value comes from outside: from a caller or a called routine
        self.stored: set[int] = set()       # assignments whose value is read, FOR loops whose variable is read behind them
        self.runs: set[int] = set()         # assignments and IF statements that do something
        self.unset: dict[int, _Names] = {}  # loop → variables that are not needed where it begins

    # Walk through all statements.
    def routine(self, stmts: list) -> None:
        """What is needed at the beginning comes from the caller, or from the call before."""
        self.first = self.block(stmts, self.shared, _NOTHING, _NOTHING)
        self.outside |= self.first & self.others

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

    # Variables needed in front of something that goes.
    def _without(self, live: _Names, tree: Expr | CallStmt) -> _Names:
        """A called routine only does nothing as long as nobody needs what it changes: also not here behind the call."""
        for name in called_names(tree) - BUILTIN_CALLS:
            self.outside |= live & self.changed_by[name]
        return live

    # Variables needed in front of statements.
    def block(self, stmts: list, live: _Names, at_break: _Names, at_continue: _Names) -> _Names:
        """live: needed behind them; at_break, at_continue: where these statements go."""
        for st in reversed(stmts):
            live = self._statement(st, live, at_break, at_continue)
            if not isinstance(st, (AsmBlock, BreakStmt, ContinueStmt)):
                live -= _RESULT
        return live

    # Variables needed in front of a statement.
    def _statement(self, st, live: _Names, at_break: _Names, at_continue: _Names) -> _Names:
        """The other statements (messages) change nothing."""
        if isinstance(st, AssignStmt):
            return self._assignment(st, live)
        if isinstance(st, CallStmt):
            if st.name in self.quiet and not _RESULT & live and not any(map(self.has_effect, st.args)):
                return self._without(live, st)
            self.runs.add(id(st))
            live = self._before(live, *st.args)
            return live if st.name in BUILTIN_CALLS else self._before_call(live, self.changed_by[st.name])
        if isinstance(st, AsmBlock):
            return self.own | _RESULT | self._before_call(live & self.others, self.others)         # (it can also jump to another block)
        if isinstance(st, ReturnStmt):
            return self._before(self.shared, st.expr)
        if isinstance(st, BreakStmt):
            return at_break
        if isinstance(st, ContinueStmt):
            return at_continue
        if isinstance(st, IfStmt):
            branches = self.block(st.then_body, live, at_break, at_continue) | self.block(st.else_body, live, at_break, at_continue)
            if not self.has_effect(st.cond) and all(map(self.left_out, [*st.then_body, *st.else_body])):
                return self._without(live, st.cond)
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
        return self._without(live, st.rhs)

    # True for an assignment and a call that nothing needs, and an IF with only such ones.
    def left_out(self, st) -> bool:
        """Every other statement stays (an empty loop can be a delay)."""
        return isinstance(st, (AssignStmt, CallStmt, IfStmt)) and id(st) not in self.stored | self.runs

    # True when the statements that stay do something that can be seen outside of the routine.
    def does_something(self, stmts: list, private: _Names) -> bool:
        """private: its variables that nobody else sees (a store into a volatile one has an effect).  A loop, an asm block and a call that stays do."""
        for st in stmts:
            if self.left_out(st) or isinstance(st, BreakStmt):
                continue
            if isinstance(st, AssignStmt):
                if root_name(st.lhs) not in private or self.has_effect(st.lhs) or self.has_effect(st.rhs):
                    return True
            elif isinstance(st, (IfStmt, ReturnStmt, SwitchStmt)):
                if self.has_effect(st.cond if isinstance(st, IfStmt) else st.expr) or any(self.does_something(body, private) for body in stmt_bodies(st)):
                    return True
            else:
                return True
        return False

    # The statements that stay.
    def result(self, stmts: list) -> list:
        """A call whose result nobody reads is a statement of its own."""
        new: list = []
        for st in stmts:
            if self.left_out(st):
                self.changed = True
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


# Leave out the values that nobody reads, the calls that do nothing and the parameters that nobody reads.
def leave_out_unused_values(routines: list[AnalyzedRoutine], global_symtab: SymbolTable, writes: WriteAnalysis, exports: set[str],
                            wanted: set[str], cg: CodeGen) -> bool:
    """exports: names that code outside of the program can use; wanted: global and static variables (NAME, ROUTINE$NAME) that somebody looks at
    behind the end of the program.  Result: True when something went, so that even less can be needed now."""
    own: dict[str, _Names] = {}
    private: dict[str, _Names] = {}             # routine → its variables that nobody else sees, also arrays and structs
    others: dict[str, dict[str, str]] = {}      # routine → global and static variables: name in the routine → name in `needed`
    values: dict[str, dict[str, AssignStmt]] = {}       # routine → initial values of its local variables
    # (`::NAME` is only in default values)
    behind_locals = {name.removeprefix(GLOBAL_SCOPE) for r in routines for name in variable_names(r.ast.body) if name.startswith(GLOBAL_SCOPE)}
    global_names = {sym.name for sym in global_symtab if _is_plain(sym)} - writes.taken - writes.seen_by_handlers - exports - behind_locals
    for r in routines:
        name = r.ast.name
        taken = address_taken_names(r.ast.body, [sym.init for sym in r.locals])
        local = [sym for sym in r.symtab.local if _is_plain(sym) and sym.name not in taken and f"{name}${sym.name}" not in writes.taken]
        own[name] = frozenset(sym.name for sym in local if not sym.is_static)
        private[name] = frozenset(sym.name for sym in r.symtab.local if not (sym.is_static or sym.is_keep) and f"{name}${sym.name}" not in writes.taken)
        others[name] = {n: n for n in global_names - {sym.name for sym in r.symtab.local}} | {sym.name: f"{name}${sym.name}" for sym in local if sym.is_static}
        values[name] = {sym.name: AssignStmt(Identifier(sym.name), cast(Expr, sym.init)) for sym in r.locals if sym.init is not None and not sym.is_static}
    # (a routine has to be in the program when somebody looks at its static variables)
    quiet = {r.ast.name for r in routines if not r.ast.pure_asm} - exports - writes.recursive - {name.partition("$")[0] for name in wanted if "$" in name}
    has_effect = lambda expr: cg.has_effect(expr, quiet)

    # Routine → routine that it calls → what that can change of its global and static variables: a static one only when it runs once more
    changed_by = {name: {callee: frozenset(n for n, key in names.items() if callee in writes.with_asm
                                           or (name in writes.recursive if "$" in key else key in writes.writes[callee]))
                         for callee in writes.direct_calls[name]} for name, names in others.items()}

    # Global and static variables: symbol; its scope; name in `needed` (None: always needed)
    at_start = [(sym, global_symtab, sym.name if sym.name in global_names else None) for sym in global_symtab]
    at_start += [(sym, r.symtab, others[r.ast.name].get(sym.name)) for r in routines for sym in r.locals if sym.is_static]

    walks: dict[str, _Walk] = {}
    needed = set(wanted)
    while True:
        known = len(needed), len(quiet)
        for r in routines:
            name, names = r.ast.name, others[r.ast.name]
            shared = frozenset(n for n, key in names.items() if key in needed)
            called = frozenset(writes.direct_calls[name] & quiet)
            if name not in walks or (walks[name].shared, walks[name].quiet) != (shared, called):
                walk = walks[name] = _Walk(own[name], frozenset(names), shared, called, changed_by[name], has_effect)
                with cg.scope(r.symtab):
                    walk.routine([*values[name].values(), *r.ast.body])
                    if walk.does_something([*values[name].values(), *r.ast.body], private[name]):
                        quiet.discard(name)
                needed |= {names[n] for n in walk.outside}
        # What the initial values read that stay; one that does something is evaluated only when the routine of its variable is in the program
        for sym, scope, key in at_start:
            with cg.scope(scope):
                if effect := has_effect(sym.init):
                    quiet.discard(sym.proc_name)
                if effect or key is None or key in needed:
                    names = others[sym.proc_name] if sym.proc_name else {n: n for n in global_names}
                    needed |= {names[n] for n in variable_names(sym.init) & names.keys()}
        if known == (len(needed), len(quiet)):
            break

    changed = False
    for r in routines:
        walk = walks[r.ast.name]
        for variable, st in values[r.ast.name].items():
            if walk.left_out(st):
                r.symtab.local.lookup(variable).init = None
                changed = True
        r.ast = replace(r.ast, body=walk.result(r.ast.body))
        changed = changed or walk.changed
    for sym, scope, key in at_start:
        if key is not None and key not in needed:
            sym.is_transient = True
            with cg.scope(scope):
                if sym.init is not None and not has_effect(sym.init):
                    sym.init = None
                    changed = True

    unread: dict[str, set[int]] = {}            # routine → its parameters of which it needs no value at its beginning
    for r in routines:
        name = r.ast.name
        if name not in exports | writes.taken and not r.ast.pure_asm:
            read = walks[name].first | variable_names([sym.init for sym in r.locals], r.ast.body) - own[name]
            unread[name] = {k for k, p in enumerate(r.ast.params) if p.name not in read and f"{name}${p.name}" not in writes.taken}
    return _leave_out_parameters(routines, global_symtab, unread, has_effect, cg) or changed


# Leave out parameters with their arguments.
def _leave_out_parameters(routines: list[AnalyzedRoutine], global_symtab: SymbolTable, unread: dict[str, set[int]],
                          has_effect: Callable[[Expr | None], bool], cg: CodeGen) -> bool:
    """unread: those that their routines do not need.  A parameter stays when an argument for it has to be evaluated all the same; one that its
    routine uses as a variable becomes a local variable.  Result: True when one went."""
    arguments: dict[int, tuple[str, list]] = {}         # (a call can be in the program twice: in the target of a compound assignment)
    for scope, trees in [(global_symtab, [sym.init for sym in global_symtab]), *((r.symtab, [sym.init for sym in r.locals] + r.ast.body) for r in routines)]:
        with cg.scope(scope):
            for node in nodes(trees):
                if isinstance(node, (CallExpr, CallStmt)) and unread.get(node.name):
                    arguments[id(node.args)] = node.name, node.args
                    unread[node.name] -= {k for k in unread[node.name] if has_effect(node.args[k])}
    for name, args in arguments.values():
        args[:] = [arg for k, arg in enumerate(args) if k not in unread[name]]
    for r in routines:
        if gone := unread.get(r.ast.name):
            signature = global_symtab.routines[r.ast.name]
            types = [t for k, t in enumerate(signature.param_types) if k not in gone]
            global_symtab.routines[r.ast.name] = replace(signature, param_types=types, required_params=len(types))
            r.ast = replace(r.ast, params=[param for k, param in enumerate(r.ast.params) if k not in gone])
    return any(unread.values())
