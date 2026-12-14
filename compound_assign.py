# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""compound_assign.py — the target of `target op= value` is evaluated once, like in C.

The parser turns `a[f()] += 1` into `a[f()] = a[f()] + 1` with the same object on both sides (that
is how it is recognised here; `a[f()] = a[f()] + 1` written by the user has two calls).  What must
not be evaluated twice is stored in a hidden local variable first:

    a[f()] += 1         T = f()         a[T] = a[T] + 1
    a[i] += g()         T = i           a[T] = a[T] + g()       when g() can change i

A hidden variable holds a single value (a call, a variable, an element), never a whole index: a sum
of BYTE values is computed in 16 bits inside of an index, but not in an assignment to a BYTE.
Nothing is stored when reading the target twice gives the same element, so ordinary targets cost nothing.
"""

from dataclasses import replace
from typing import Callable, cast

from ast_nodes import AssignStmt, BinaryExpr, BinOp, CallExpr, DerefExpr, Expr, FieldAccess, Identifier, SubscriptExpr, UnaryExpr, UnOp
from ast_walker import BUILTIN_CALLS, PART_BUILTINS, stmt_bodies, walk_expr
from sema_expr import ExprTypeChecker
from sema_types import ExprKind
from symbols import SemType, Symbol
from write_analysis import WriteAnalysis


# True when an expression calls a routine.
def _calls_routine(e: Expr) -> bool:
    """LOW(), PEEK() … are not calls."""
    found: list[str] = []
    walk_expr(e, on_call_expr=lambda node: found.append(node.name.upper()))
    return any(name not in BUILTIN_CALLS for name in found)


class _Target:
    """Rewrites the target of one compound assignment."""

    def __init__(self, tc: ExprTypeChecker, writes: WriteAnalysis, value: Expr, declare: Callable[[SemType], str]) -> None:
        """value: the right side; declare(type) adds a hidden local variable and returns its name."""
        self.tc, self.writes, self.value, self.declare = tc, writes, value, declare
        self.value_calls: bool = _calls_routine(value)
        self.stored: list[tuple[str, Expr]] = []        # hidden variables and their values, in the order of evaluation

    # Store a value in a hidden variable and use that instead.
    def _store(self, e: Expr) -> Expr:
        """Calls inside of e are evaluated with it."""
        name: str = self.declare(cast(SemType, self.tc.check(e, read_check_enabled=False).sem_type))
        self.stored.append((name, e))
        return Identifier(name, line=getattr(e, "line", 0), col=getattr(e, "col", 0), filename=getattr(e, "filename", ""))

    # The place that is changed: variable, element, field or data behind a pointer.
    def place(self, e: Expr) -> Expr:
        """Only the indices and pointers in it are values."""
        if isinstance(e, SubscriptExpr):
            array = self.value_of(e.array) if self._is_pointer_value(e.array) else self.place(e.array)
            return self._same(e, array=array, index=self.value_of(e.index))
        if isinstance(e, FieldAccess):
            through_pointer: bool = e.is_deref and not isinstance(e.object, DerefExpr)
            return self._same(e, object=self.value_of(e.object) if through_pointer else self.place(e.object))
        if isinstance(e, DerefExpr):
            return self._same(e, pointer=self.value_of(e.pointer))
        return e

    # A value that the place depends on.
    def value_of(self, e: Expr) -> Expr:
        """Parts that could have another value the second time are stored."""
        if isinstance(e, CallExpr):
            if e.name.upper() in PART_BUILTINS:
                return e if e.name.upper() == "SIZEOF" else self._same(e, args=[self.value_of(a) for a in e.args])
            return self._store(e)
        if isinstance(e, BinaryExpr):
            if e.op in (BinOp.LAND, BinOp.LOR) and _calls_routine(e):
                return self._store(e)                   # (the right side is not always evaluated)
            return self._same(e, left=self.value_of(e.left), right=self.value_of(e.right))
        if isinstance(e, UnaryExpr):
            return self._same(e, expr=self.place(e.expr) if e.op == UnOp.ADDROF else self.value_of(e.expr))
        if isinstance(e, Identifier):
            return self._store(e) if self._variable_changes(e) else e
        if isinstance(e, (SubscriptExpr, FieldAccess, DerefExpr)):
            t = self.tc.check(e, read_check_enabled=False)
            if t.sem_type.is_struct and not t.sem_type.is_pointer or t.kind == ExprKind.ADDR or self._is_constant(e):
                return self.place(e)                    # an address or an enum member
            volatile_pointer: bool = t.sem_type.is_pointer and self._root_is_volatile(e)
            if not volatile_pointer and (self.value_calls or self._root_is_volatile(e)):
                return self._store(e)
            return self.place(e)
        return e

    # The node with changed parts, or the node itself.
    @staticmethod
    def _same(e, **parts):
        """Keeps the identity of unchanged nodes."""
        return replace(e, **parts) if any(
            any(a is not b for a, b in zip(new, getattr(e, k))) if isinstance(new, list) else new is not getattr(e, k)
            for k, new in parts.items()) else e

    # Symbol of a variable or a constant.
    def _symbol(self, e: Identifier) -> Symbol:
        """Seen from the routine."""
        return self.tc.symtab.lookup(e.name, node=e)

    # True for EnumName.Member.
    def _is_constant(self, e: Expr) -> bool:
        """Looks like a field of a variable."""
        return self.tc._is_constant(e)

    # True for what is indexed in p[i], h.p[i], pa[k][i], f()[i].
    def _is_pointer_value(self, e: Expr) -> bool:
        """The name of an array, a row of it or an array field is an address, not a pointer in memory."""
        if isinstance(e, Identifier):
            return not self._symbol(e).is_array
        return not isinstance(e, (SubscriptExpr, FieldAccess)) or self.tc.check(e, read_check_enabled=False).kind == ExprKind.LVALUE

    # True when a value is read from volatile memory, from a port or through a volatile pointer.
    def _root_is_volatile(self, e: Expr) -> bool:
        """Elements and fields belong to the variable at the beginning."""
        while not isinstance(e, Identifier):
            if isinstance(e, SubscriptExpr):
                e = e.array
            elif isinstance(e, FieldAccess):
                e = e.object
            elif isinstance(e, DerefExpr):
                e = e.pointer
            elif isinstance(e, BinaryExpr):
                return self._root_is_volatile(e.left) or self._root_is_volatile(e.right)
            else:
                return False
        sym = self._symbol(e)
        return sym.is_volatile or sym.is_port or sym.address is not None

    # True when a variable can have another value when it is read for the second time.
    def _variable_changes(self, e: Identifier) -> bool:
        """The data behind a volatile pointer is volatile, too: such a pointer is never replaced by a hidden one."""
        sym = self._symbol(e)
        if sym.is_const or sym.is_array or sym.type.is_struct and not sym.type.is_pointer:
            return False
        if sym.is_volatile or sym.is_port or sym.address is not None:
            return not sym.type.is_pointer
        if sym.proc_name and not sym.is_static and e.name.upper() not in self.writes.taken_locals:
            return False            # only recursion can change it, and that would change the hidden variable, too
        return self.value_calls and self.writes.may_write(e.name.lstrip(":"), sym, [AssignStmt(Identifier("_"), self.value)])


# Split the compound assignments of all routines whose target must not be evaluated twice.
def evaluate_targets_once(routines: list, checker: Callable, writes: WriteAnalysis, stmt_src: dict[int, tuple]) -> set[int]:
    """checker(routine) is its ExprTypeChecker.  Returns id() of the statements that continue the one
    before (same position in the source)."""
    continued: set[int] = set()
    count = 0

    def split(stmts: list, tc: ExprTypeChecker, routine) -> None:
        """Nested statements first."""
        nonlocal count
        table = routine.symtab.local

        def declare(t: SemType) -> str:
            """Users cannot write names that begin with '_'."""
            nonlocal count
            count += 1
            name = f"_ONCE_{count}"
            table._symbols[table._key(name)] = Symbol(
                name=name, type=t, is_const=False, const_value=None, is_array=False, array_len=None, init=None,
                proc_name=routine.ast.name)
            return name

        n = 0
        while n < len(stmts):
            st = stmts[n]
            n += 1
            for body in stmt_bodies(st):
                split(body, tc, routine)
            if (not isinstance(st, AssignStmt) or isinstance(st.lhs, Identifier) or not isinstance(st.rhs, BinaryExpr)
                    or st.rhs.left is not st.lhs):
                continue
            target = _Target(tc, writes, st.rhs.right, declare)
            lhs = target.place(st.lhs)
            if not target.stored:
                continue
            new = [AssignStmt(Identifier(name, line=st.line, col=st.col, filename=st.filename), value, line=st.line, col=st.col,
                              filename=st.filename) for name, value in target.stored]
            new.append(replace(st, lhs=lhs, rhs=replace(st.rhs, left=lhs)))
            for part in new:
                if id(st) in stmt_src:
                    stmt_src[id(part)] = stmt_src[id(st)]
            continued.update(id(part) for part in new[1:])
            stmts[n - 1:n] = new
            n += len(new) - 1

    for routine in routines:
        if getattr(routine.symtab, "local", None) is not None:
            writes.enter(routine)
            split(routine.ast.body, checker(routine), routine)
    return continued
