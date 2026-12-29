# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Values that nobody reads (PROG-11): an assignment to a variable whose value is not used behind it is left out, with the computation
of the value; when that does something else (a call, volatile data, PEEK), only the assignment goes.

One walk through every routine from its end to its beginning.  A variable is needed at a place when a statement that can run behind it
reads the variable before it gets another value.  A value counts as read only when the statement that reads it stays:
`x += 1` alone in a loop does not keep x.  Loops are walked until nothing changes, the set only grows.

  * local variables and parameters are not needed any more where their routine ends;
  * global and static variables are needed there, and wherever another routine is called;
  * arrays, volatile variables, those with a fixed address, with #KEEP or #EXPORT, those whose address is used, that an
    asm block names or that an interrupt handler reads always count as needed.
"""

from collections.abc import Callable
from dataclasses import replace
from typing import cast

from ast_nodes import AsmBlock, AssignStmt, BreakStmt, CallExpr, CallStmt, ContinueStmt, Expr, ForStmt, Identifier, IfStmt, RepeatUntilStmt, ReturnStmt, SwitchStmt, WhileStmt
from ast_walker import BUILTIN_CALLS, address_taken_names, called_names, map_bodies, variable_names
from codegen_expr import CodeGen
from sema_routine import AnalyzedRoutine
from symbols import Symbol, SymbolTable
from write_analysis import WriteAnalysis

_Names = frozenset[str]
_NOTHING: _Names = frozenset()


class _Walk:
    """One routine."""

    def __init__(self, own: _Names, shared: _Names, has_effect: Callable[[Expr], bool]) -> None:
        """own: variables that end with the routine; shared: those that others can read."""
        self.known, self.shared, self.has_effect = own | shared, shared, has_effect
        self.stored: set[int] = set()       # assignments whose value is read, FOR loops whose variable is read behind them
        self.runs: set[int] = set()         # assignments and IF statements that do something
        self.unset: dict[int, _Names] = {}  # loop → variables that are not needed where it begins

    # Variables that expressions read, also those that a called routine can read.
    def _uses(self, *exprs: Expr | None) -> _Names:
        """The names in expressions that are only an address or a type count, too."""
        return self.known & variable_names(*exprs) | (self.shared if called_names(*exprs) - BUILTIN_CALLS else _NOTHING)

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
            return live | self._uses(*st.args) | (self.shared if st.name not in BUILTIN_CALLS else _NOTHING)
        if isinstance(st, AsmBlock):
            return self.known                       # (it can also jump to another block)
        if isinstance(st, ReturnStmt):
            return self.shared | self._uses(st.expr)
        if isinstance(st, BreakStmt):
            return at_break
        if isinstance(st, ContinueStmt):
            return at_continue
        if isinstance(st, IfStmt):
            branches = self.block(st.then_body, live, at_break, at_continue) | self.block(st.else_body, live, at_break, at_continue)
            if not self.has_effect(st.cond) and all(map(self.left_out, [*st.then_body, *st.else_body])):
                return live
            self.runs.add(id(st))
            return branches | self._uses(st.cond)
        if isinstance(st, (WhileStmt, RepeatUntilStmt)):
            test = live | self._uses(st.cond)
            while not (first := self.block(st.body, test, live, test)) <= test:
                test |= first
            self.unset[id(st)] = self.known - (test | first)
            return test if isinstance(st, WhileStmt) else first
        if isinstance(st, ForStmt):
            # the bound and the step can be read in every pass
            test = live | self._uses(st.var, st.end, st.step)
            while not (first := self.block(st.body, test, live, test)) <= test:
                test |= first
            self.unset[id(st)] = self.known - test
            if st.var.name in live or st.var.name not in self.known:
                self.stored.add(id(st))
            return test - {st.var.name} | self._uses(st.start)
        if isinstance(st, SwitchStmt):
            # a branch without BREAK continues with the next one; without DEFAULT no branch needs to run
            first, needed = live, _NOTHING if any(case.is_default for case in st.cases) else live
            for case in reversed(st.cases):
                first = self.block(case.body, first, live, at_continue)
                needed |= first
            return needed | self._uses(st.expr)
        return live

    # Variables needed in front of an assignment.
    def _assignment(self, st: AssignStmt, live: _Names) -> _Names:
        """An element, a field or data behind a pointer is always needed."""
        if not isinstance(st.lhs, Identifier) or st.lhs.name not in self.known:
            self.stored.add(id(st))
            return live | self._uses(st.lhs, st.rhs)
        if st.lhs.name in live:
            self.stored.add(id(st))
            return live - {st.lhs.name} | self._uses(st.rhs)
        if self.has_effect(st.rhs):
            self.runs.add(id(st))
            return live | self._uses(st.rhs)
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


# Leave out the values that nobody reads.
def leave_out_unused_values(routines: list[AnalyzedRoutine], global_symtab: SymbolTable, writes: WriteAnalysis, exports: set[str],
                            cg: CodeGen) -> None:
    """exports: names that code outside of the program can use."""

    def is_plain(sym: Symbol) -> bool:
        """In ordinary memory, no array (ports and variables with a fixed address are volatile, VOL-6)."""
        return not (sym.is_const or sym.is_array or sym.is_volatile or sym.is_keep)

    global_names = {sym.name for sym in global_symtab if is_plain(sym)} - writes.taken - writes.seen_by_handlers - exports
    for r in routines:
        name = r.ast.name
        taken = address_taken_names(r.ast.body, [sym.init for sym in r.locals])
        local = {sym.name: sym for sym in r.symtab.local if is_plain(sym) and sym.name not in taken and f"{name}${sym.name}" not in writes.taken}
        own = frozenset(n for n, sym in local.items() if not sym.is_static)
        hidden = {sym.name for sym in r.symtab.local}
        walk = _Walk(own, frozenset(local.keys() - own | global_names - hidden), cg.has_effect)
        inits = {sym.name: AssignStmt(Identifier(sym.name), cast(Expr, sym.init)) for sym in r.locals
                 if sym.init is not None and not sym.is_static}
        with cg.scope(r.symtab):
            walk.block([*inits.values(), *r.ast.body], walk.shared, _NOTHING, _NOTHING)
        for variable, st in inits.items():
            if walk.left_out(st):
                r.symtab.local.lookup(variable).init = None
        r.ast = replace(r.ast, body=walk.result(r.ast.body))
