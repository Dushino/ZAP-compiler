
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""codegen_loops.py — FOR / WHILE / REPEAT loops and the hidden pointers of arrays in them.

Hidden pointers ("loop pointers").  The address of big[i] with a WORD index (or LOWW() of a LONG
counter) needs a 16-bit addition.  In a loop it is enough to do it once and to keep the address in step with i:

    elements of 1 byte:  p = address of big[0] + (high byte of i) * 256.  The access is
                         LDY i / LDA (p),Y and p changes only together with the high byte of i.
    2, 4, 8 … bytes:     o = low byte of i * size, p = address of big[0] + (high byte of i * size)
                         * 256.  The access is LDY o / LDA (p),Y / INY / LDA (p),Y; i += k is
                         followed by o += k * size.  One o serves all arrays with this size.
    other elements:      p = address of big[i].  Every i += k is followed by p += k * size.
    small arrays:        (up to 256 bytes, BYTE index) o = i * size, without a pointer: LDY o / LDA arr,Y.

A FOR loop whose body does not need the variable counts down to zero in it.

plan() finds the accesses before the variables get their addresses (the pointers are local
variables of the routine); location() replaces the address computation; gen_index_assign() is
the only place that changes an index variable while a pointer follows it.

A pointer is used only when the loop cannot change the rest of the address and when every
write of the index variable in the loop is visible: a plain assignment, no call, store through a
pointer or ASM block that could reach it.
"""

import re
from dataclasses import dataclass, is_dataclass, replace
from typing import TYPE_CHECKING, Callable, Iterator, TypeGuard, cast

from ast_nodes import (
    AsmBlock, AssignStmt, BinaryExpr, BinOp, CallExpr, CallStmt, DerefExpr, Expr, FieldAccess,
    ForStmt, Identifier, IfStmt, IntLiteral, RepeatUntilStmt, ReturnStmt, SubscriptExpr,
    SwitchStmt, UnaryExpr, UnOp, WhileStmt,
)
from ast_walker import BUILTIN_CALLS, expr_key, stmt_bodies, walk_stmt
from constfold import const_is_true, const_value, fold_expr
from constsubst import subst_const
from errors import SemanticError
from sema import const_literal
from sema_types import ExprKind
from symbols import Symbol, SymbolTable

if TYPE_CHECKING:
    from codegen_expr import CodeGen

# (label, pointer, constant offset, [(index, scale)]): see CodeGen._analyse_location
Location = tuple[str | None, Expr | None, int, list[tuple[Expr, int]]]

# i = i + step: a constant, a BYTE variable, or None for any other assignment
Step = int | Identifier | None

LOOPS = (ForStmt, WhileStmt, RepeatUntilStmt)

# Cycles, only to decide whether a pointer pays off
_GAIN_BYTE = 14         # one access to a 1-byte element
_GAIN_WIDE = 28         # one access to a wider element
_COST_STEP = 13         # p += constant
_COST_HIGH = 8          # high byte of p computed again
_COST_INIT = 20
_COST_OFFSET = 10       # step of an offset in memory
_PASSES = 8             # of a loop with unknown bounds
_MAX_POINTERS = 4       # in one loop


# True for LOWW(x).
def _is_loww(e: Expr) -> TypeGuard[CallExpr]:
    """The way to use a LONG value as an index."""
    return isinstance(e, CallExpr) and e.name.upper() == 'LOWW'


@dataclass(eq=False)
class LoopOffset:
    """A hidden BYTE variable: the low byte of index * scale."""
    index: Identifier
    var: str                        # assembler name of the index variable
    scale: int
    name: str = ''
    _variable: Identifier | None = None

    # The variable as an expression, always the same object.
    @property
    def variable(self) -> Identifier:
        """Operands with the same index are recognised by its identity."""
        if self._variable is None:
            self._variable = Identifier(self.name)
        return self._variable


@dataclass(eq=False)
class LoopPointer:
    """A hidden pointer: the base (the address without the index variable) and the variable."""
    index: Identifier
    var: str                        # assembler name of the index variable
    base: Location                  # offset = the smallest one of the accesses
    scale: int                      # 1: see "elements of 1 byte" above
    key: tuple
    top: int = 0                    # the largest offset + width, relative to the base
    gain: float = 0.0
    name: str = ''                  # of the hidden variable
    offset: LoopOffset | None = None        # for "2, 4, 8 … bytes"
    page: int | None = None         # ... the high byte of index * scale when it is constant: no
    #                                 pointer is needed, label + page * 256,Y


@dataclass
class ForRange:
    """Values of the variable of a FOR loop."""
    untouched: bool                 # the body does not change it
    first: int | None = None        # constant start
    step: int | None = None         # constant step; the following ones only with constant bounds:
    end: int | None = None
    last: int | None = None         # in the last pass
    high: int | None = None         # byte 1 when the bytes above byte 0 are the same in all passes
    span: int = 4                   # how many low bytes can change, the step behind the last pass included
    low: int = 0                    # limits of the values in the body
    top: int = 0xFFFFFFFF


@dataclass
class _Access:
    """One access to memory in a loop."""
    loc: Location
    width: int                      # 0: the address itself is needed; -1: see small
    weight: float                   # how many times per pass
    statement: int = 0              # number of the statement in the loop
    small: tuple[Expr, int] | None = None   # (index, scale) of an element of a small array


class LoopCodegen:
    """Loops of one program; `cg` does everything that has nothing to do with loops."""

    def __init__(self, cg: 'CodeGen') -> None:
        self.cg = cg
        self.plans: dict[int, list[LoopPointer]] = {}       # id(loop statement) → pointers
        self._active: list[LoopPointer] = []                # of the loops around the current place
        self._high: dict[str, int] = {}                     # index variable → its constant high byte
        self._limits: dict[str, tuple[Identifier, ForRange]] = {}       # variables of the FOR loops around
        self._statement: int = 0                            # number of the current one for _Access

    # ---- Planning ----------------------------------------------------------------------

    # Find the pointers for all loops of a routine; yields (loop statement, hidden variable).
    def plan(self, routine) -> Iterator[tuple[object, LoopPointer | LoopOffset]]:
        """The caller gives every one its name and declares it."""
        cg = self.cg
        saved = cg.current_symtab, cg.tc.symtab
        cg.current_symtab = cg.tc.symtab = routine.symtab
        cg.writes.enter(routine)
        try:
            found: list[tuple[object, LoopPointer | LoopOffset]] = []
            self._plan_block(routine.ast.body, [], found)
        finally:
            cg.current_symtab, cg.tc.symtab = saved
        return iter(found)

    # Loops in a statement list, the outermost ones first.
    def _plan_block(self, stmts: list, outer: list[LoopPointer], found: list) -> None:
        """outer: pointers of the loops around."""
        for st in stmts:
            rng = self._for_range(st) if isinstance(st, ForStmt) else None
            saved = self._set_limits(st, rng)
            pointers = self._plan_loop(st, rng, outer) if isinstance(st, LOOPS) else []
            if pointers:
                self.plans[id(st)] = pointers
                found += [(st, lp) for lp in pointers if lp.page is None]
                known = self._offsets(outer)
                found += [(st, o) for o in self._offsets(pointers) if o not in known]
            for body in stmt_bodies(st):
                self._plan_block(body, outer + pointers, found)
            self._limits = saved

    # The limits of the variable of a FOR loop hold in its body; returns the state before.
    def _set_limits(self, st, rng: ForRange | None) -> dict[str, tuple[Identifier, ForRange]]:
        """rng: None for other statements."""
        saved = self._limits
        if rng is not None and rng.untouched and rng.step is not None:
            self._limits = {**saved, self.cg.current_symtab.lookup(st.var.name).asm_name(): (st.var, rng)}
        return saved

    # Pointers worth using in one loop.
    def _plan_loop(self, st, rng: ForRange | None, outer: list[LoopPointer]) -> list[LoopPointer]:
        """The accesses are grouped by the address without the index variable.  rng: of a FOR loop."""
        has_asm: list = []
        walk_stmt(st, on_asm=has_asm.append)
        if has_asm:
            return []
        passes: float = _PASSES
        if rng is not None and rng.first is not None and rng.last is not None and rng.step:
            passes = (rng.last - rng.first) // rng.step + 1
        groups: dict[tuple, LoopPointer] = {}
        uses: dict[tuple, dict[int, int]] = {}          # key → offset in the array → width
        writes: dict[str, list[tuple[float, Step]] | None] = {}
        accesses = list(self._accesses(st))
        for acc in accesses:
            if acc.small is not None:
                continue
            for index, sym in self._index_variables(acc.loc):
                var = sym.asm_name()
                parts = self._without_index(acc.loc, var)
                if parts is None or not self._stable_base(parts[0], st):
                    continue
                base, scale = parts
                if scale == 1 and (acc.width != 1 or self._known_location(acc.loc, 1, rng, st) is not None):
                    continue
                moves: list[tuple[float, Step]] | None = []     # (the high byte of a BYTE index is always 0)
                if scale > 1 or sym.type.width > 1:
                    if var not in writes:
                        writes[var] = self._writes(st, index, sym)
                    moves = writes[var]
                    if moves is None or moves and sym.type.width == 1 and not self._cannot_wrap(st, var, rng):
                        continue
                key = self._key(base, scale, var)
                lp = groups.get(key)
                if lp is None:
                    lp = groups[key] = LoopPointer(index, var, base, scale, key, acc.width)
                    lp.gain = -self._cost_of_moves(lp, moves)
                elif scale > 1:
                    low, high = min(lp.base[2], base[2]), max(lp.base[2] + lp.top, base[2] + acc.width)
                    if high - low > 256:
                        continue
                    lp.base, lp.top = (*lp.base[:2], low, lp.base[3]), high - low
                widths = uses.setdefault(key, {})
                widths[base[2]] = 0 if not acc.width or widths.get(base[2]) == 0 else max(acc.width, widths.get(base[2], 0))
                lp.gain += acc.weight * ((_GAIN_BYTE if scale == 1 else _GAIN_WIDE) + 10 * len(base[3]))
                break
        pointers: list[LoopPointer] = []
        for lp in groups.values():
            if all(any(self._serves(o, lp.key, off, width) for o in outer) for off, width in uses[lp.key].items()):
                continue
            lp.gain = lp.gain * passes - _COST_INIT
            if lp.gain > 0:
                pointers.append(lp)
        pointers.sort(key=lambda lp: -lp.gain)
        pointers = self._use_offsets(st, pointers[:_MAX_POINTERS], uses, writes, rng)
        return pointers + self._plan_small(st, accesses, outer + pointers, writes, passes)

    # Offsets for elements of small arrays.
    def _plan_small(self, st, accesses: list[_Access], known: list[LoopPointer],
                    writes: dict[str, list[tuple[float, Step]] | None], passes: float) -> list[LoopPointer]:
        """known: pointers of this loop and those around, whose offsets are used as well.  The result
        has no pointers, only offsets (page 0)."""
        found: dict[tuple[str, int], Identifier] = {}
        for acc in accesses:
            if acc.small is not None and isinstance(acc.small[0], Identifier) and 1 < acc.small[1] < 256:
                sym: Symbol = self.cg.current_symtab.lookup(acc.small[0].name)
                if self._is_counter(sym):
                    found.setdefault((sym.asm_name(), acc.small[1]), acc.small[0])
        result: list[LoopPointer] = []
        for (var, scale), index in found.items():
            if any(o.var == var and o.scale == scale for o in self._offsets(known)):
                continue
            if var not in writes:
                writes[var] = self._writes(st, index, self.cg.current_symtab.lookup(index.name))
            moves = writes[var]
            if moves is None:
                continue
            gain = self._gain_of_offset(st, accesses, (var, scale), moves)
            if gain * passes > _COST_OFFSET:
                result.append(LoopPointer(index, var, (None, None, 0, []), scale, ('small', var, scale), gain=gain,
                                          offset=LoopOffset(index, var, scale), page=0))
        return result

    # Cycles per pass saved by an offset for a small array.
    def _gain_of_offset(self, st, accesses: list[_Access], key: tuple[str, int], moves: list[tuple[float, Step]]) -> float:
        """The product is computed again whenever another index was in Y before.  With -O1 the offset
        stays in Y when nothing else needs the register; X is free for one more index."""
        scale = key[1]
        if scale & scale - 1:
            product = 12 + sum(7 if bit == '1' else 2 for bit in bin(scale)[3:])
        else:
            product = 5 + 2 * (scale.bit_length() - 1)
        statements: dict[int, tuple[float, set]] = {}
        for n, acc in enumerate(accesses):
            if acc.small is None:
                used: tuple = ('pointer', n)
            elif isinstance(acc.small[0], Identifier):
                used = (self.cg.current_symtab.lookup(acc.small[0].name).asm_name(), acc.small[1])
            else:
                used = ('expression', expr_key(acc.small[0]))
            statements.setdefault(acc.statement, (acc.weight, set()))[1].add(used)
        computed, last, others = 0.0, set(), set()
        for weight, keys in statements.values():
            if key in keys and last not in ({key}, keys):
                computed += weight
            elif key not in keys and any(k[1] != 1 for k in keys):      # it needs Y, see use_x()
                others |= {1, 2}
            others |= keys - {key}
            last = keys
        in_register = self.cg.optimize and len(others) < 2 and not self._uses_registers(st)
        cost = 0.0
        for weight, step in moves:
            if not isinstance(step, int):
                cost += weight * (product + 3)
            else:
                cost += weight * (min(2 * abs(step) * scale, 8) if in_register else _COST_OFFSET)
        return computed * (product - (0 if in_register else 3)) - cost

    # True when a loop calls something, a runtime routine for * / % included.
    def _uses_registers(self, st) -> bool:
        """The condition as well.  PEEK, LOW … are not calls."""
        found: list[bool] = []

        def visit(node) -> None:
            """Statements and expressions."""
            if isinstance(node, (CallStmt, CallExpr)):
                found.append(node.name.upper() not in BUILTIN_CALLS)
            elif isinstance(node, BinaryExpr) and node.op in (BinOp.MUL, BinOp.DIV, BinOp.MOD):
                n = self.cg._try_eval_const(self.cg.constant_factor_right(node).right)
                found.append(n is None or n & n - 1 != 0)
            for child in vars(node).values():
                for part in child if isinstance(child, (list, tuple)) else (child,):
                    if is_dataclass(part):
                        visit(part)

        for part in [*st.body, *([st.cond] if isinstance(st, (WhileStmt, RepeatUntilStmt)) else [])]:
            visit(part)
        return any(found)

    # True when a pointer of a loop around gives the address of an access.
    @staticmethod
    def _serves(lp: LoopPointer, key: tuple, off: int, width: int) -> bool:
        """off: offset in the array; width 0: the address itself."""
        if lp.key != key:
            return False
        if lp.offset is not None:
            return off == lp.base[2] and 0 < width <= lp.scale
        return lp.scale == 1 or lp.base[2] <= off and off + max(width, 1) <= lp.base[2] + 256

    # Replace pointers to elements of 2, 4, 8 … bytes by a common offset and pointers to pages.
    def _use_offsets(self, st, pointers: list[LoopPointer], uses: dict[tuple, dict[int, int]],
                     writes: dict[str, list[tuple[float, Step]] | None], rng: ForRange | None) -> list[LoopPointer]:
        """Only the offset has to be moved in every pass.  Every distance from the beginning of
        the element (a field, arr[i + 1]) needs a pointer of its own."""
        result: list[LoopPointer] = []
        groups: dict[tuple[str, int], list[LoopPointer]] = {}
        for lp in pointers:
            if 1 < lp.scale < 256 and not lp.scale & lp.scale - 1:
                groups.setdefault((lp.var, lp.scale), []).append(lp)
            else:
                result.append(lp)
        for (var, scale), group in groups.items():
            places = [(lp, off) for lp in group for off in sorted(uses[lp.key])]
            small_steps = all(isinstance(k, int) and abs(k) * scale < 256 for _, k in writes[var] or [])
            wrong = any(not 0 < uses[lp.key][off] <= scale for lp, off in places)
            page = self._constant_page(st, var, scale, rng)
            # (a sum that passes 2^16 with Y, i + c of EXPR-5, is no address: a pointer wraps with it)
            static = [page is not None and lp.base[0] is not None and not lp.base[3] and off + 256 * page <= 0xFF00
                      and lp.base[0] not in self.cg.port_labels for lp, off in places]
            if wrong or not small_steps or static.count(False) > min(len(group) + 1, _MAX_POINTERS - len(result)):
                result += group
                continue
            offset = LoopOffset(group[0].index, var, scale)
            for (lp, off), fixed in zip(places, static):
                base: Location = (*lp.base[:2], off, lp.base[3])
                result.append(LoopPointer(lp.index, var, base, scale, lp.key, uses[lp.key][off], lp.gain,
                                          offset=offset, page=page if fixed else None))
        return result

    # High byte of index * scale when it is the same in all passes of a FOR loop, or None.
    def _constant_page(self, st, var: str, scale: int, rng: ForRange | None) -> int | None:
        """The whole element must be in the page."""
        if rng is None or rng.first is None or rng.last is None or not self._is_same_name(st.var, var):
            return None
        low, high = sorted((rng.first, rng.last))
        return low * scale >> 8 & 0xFF if low * scale >> 8 == (high * scale + scale - 1) >> 8 else None

    # The offsets used by pointers, every one once.
    @staticmethod
    def _offsets(pointers: list[LoopPointer]) -> list[LoopOffset]:
        """In a stable order."""
        found: list[LoopOffset] = []
        for lp in pointers:
            if lp.offset is not None and lp.offset not in found:
                found.append(lp.offset)
        return found

    # Cycles per pass spent on moving a pointer.
    def _cost_of_moves(self, lp: LoopPointer, moves: list[tuple[float, Step]]) -> float:
        """The high byte of a page pointer changes once per 256 bytes; that is not counted."""
        cost = 0.0
        for weight, step in moves:
            if lp.scale > 1:
                cost += weight * (_COST_STEP if isinstance(step, int) else _COST_INIT + _GAIN_WIDE)
            elif step is None or isinstance(step, int) and abs(step) > 255:
                cost += weight * (_COST_HIGH if self._high_operand(lp) else _COST_INIT)
        return cost

    # Accesses to memory in a loop that compute an address.
    def _accesses(self, st) -> Iterator[_Access]:
        """Without the start, end and step of a FOR loop, which are evaluated in front of it."""
        if isinstance(st, (WhileStmt, RepeatUntilStmt)):
            yield from self._in_expr(self._folded(st.cond), 1.0)
        for s in st.body:
            yield from self._in_stmt(s, 1.0)

    # Accesses in a statement.
    def _in_stmt(self, st, weight: float) -> Iterator[_Access]:
        """weight: estimated number of executions per pass of the loop."""
        self._statement += 1
        if isinstance(st, AssignStmt):
            yield from self._in_expr(self._folded(st.lhs), weight)
            yield from self._in_expr(self._folded(st.rhs), weight)
        elif isinstance(st, CallStmt):
            yield from self._in_call(st.name, st.args, weight)
        elif isinstance(st, ReturnStmt):
            if st.expr is not None:
                yield from self._in_expr(self._folded(st.expr), weight / 8)
        elif isinstance(st, IfStmt):
            yield from self._in_expr(self._folded(st.cond), weight)
            for body in stmt_bodies(st):
                for s in body:
                    yield from self._in_stmt(s, weight / 2)
        elif isinstance(st, SwitchStmt):
            yield from self._in_expr(self._folded(st.expr), weight)
            for case in st.cases:
                for s in case.body:
                    yield from self._in_stmt(s, weight / len(st.cases))
        elif isinstance(st, LOOPS):
            if isinstance(st, ForStmt):
                for e in (st.start, st.end, st.step):
                    if e is not None:
                        yield from self._in_expr(self._folded(e), weight)
            for acc in self._accesses(st):
                yield replace(acc, weight=acc.weight * weight * 4)

    # Accesses in a call.
    def _in_call(self, name: str, args: list, weight: float) -> Iterator[_Access]:
        """PEEK and POKE have an address as the first argument.  No argument is missing (see _fill_default_args)."""
        for k, arg in enumerate(args):
            e = self._folded(arg)
            if k == 0 and name.upper() in ('PEEK', 'POKE'):
                yield _Access(self._raw(e), 1, weight, self._statement)
            yield from self._in_expr(e, weight)

    # Accesses in an expression.
    def _in_expr(self, e: Expr, weight: float, address: bool = False) -> Iterator[_Access]:
        """address: operand of @, only its address is computed."""
        cg = self.cg
        if isinstance(e, (SubscriptExpr, FieldAccess, DerefExpr)):
            try:
                loc: Location = cg._analyse_location(e)
                t = cg.tc_check(e, read_check_enabled=False)
                address = address or t.kind == ExprKind.ADDR or t.sem_type.is_struct and not t.sem_type.is_pointer
                width = 0 if address else t.sem_type.width
                small = cg._small_element_access(e)
                if small is not None:
                    width = -1
                    if not address and small[3] is not None:
                        yield _Access(loc, width, weight, self._statement, (small[3], small[4]))
                elif not address and (cg._is_volatile_data_access(e) or self._is_hardware(e)):
                    width = -1
            except (SemanticError, KeyError):
                return
            if width >= 0 and (loc[3] or loc[1] is not None):
                yield _Access(loc, width, weight, self._statement)
            for inner in [loc[1], *(index for index, _ in loc[3])]:
                if inner is not None:
                    yield from self._in_expr(inner, weight)
        elif isinstance(e, UnaryExpr):
            yield from self._in_expr(e.expr, weight, e.op == UnOp.ADDROF)
        elif isinstance(e, BinaryExpr):
            yield from self._in_expr(e.left, weight)
            yield from self._in_expr(e.right, weight)
        elif isinstance(e, CallExpr) and e.name.upper() != 'SIZEOF':
            yield from self._in_call(e.name, e.args, weight)

    # True for elements and fields of a volatile or port variable.
    def _is_hardware(self, e: Expr) -> bool:
        """Every access must happen exactly as it is written."""
        while isinstance(e, (SubscriptExpr, FieldAccess)):
            e = e.array if isinstance(e, SubscriptExpr) else e.object
        if not isinstance(e, Identifier):
            return False
        sym: Symbol = self.cg.current_symtab.lookup(e.name)
        return sym.is_volatile or sym.is_port

    # Candidates for the index variable of an access.
    def _index_variables(self, loc: Location) -> Iterator[tuple[Identifier, Symbol]]:
        """Plain variables added in the index."""
        for index, _scale in loc[3]:
            work = [index]
            while work:
                e = work.pop(0)
                if isinstance(e, BinaryExpr) and e.op in (BinOp.ADD, BinOp.SUB):
                    work += [e.left, e.right]
                elif _is_loww(e):
                    work.append(e.args[0])
                elif isinstance(e, Identifier):
                    sym: Symbol = self.cg.current_symtab.lookup(e.name)
                    if self._is_counter(sym):
                        yield e, sym

    # True for a variable that can be an index.
    @staticmethod
    def _is_counter(sym: Symbol) -> bool:
        """Changed only by the program."""
        return (sym.type.base in ('BYTE', 'WORD', 'LONG') and not sym.type.is_pointer and not sym.is_array
                and not sym.is_const and not sym.is_volatile and not sym.is_port and sym.address is None)

    # All writes of an index variable in a loop: [(weight, step)]; None = there may be others.
    def _writes(self, st, index: Identifier, sym: Symbol) -> list[tuple[float, Step]] | None:
        """Including the step of a FOR loop."""
        if self.cg.writes.may_write(index.name, sym, st.body, direct=False):
            return None
        found: list[tuple[float, Step]] = []

        def visit(stmts: list, weight: float) -> None:
            """Weights as in _in_stmt()."""
            for s in stmts:
                if isinstance(s, AssignStmt) and isinstance(s.lhs, Identifier) and self._is_same(s.lhs, sym):
                    found.append((weight, self._step_of(s.lhs, s.rhs)))
                for body in stmt_bodies(s):
                    visit(body, weight * (4 if isinstance(s, LOOPS) else 0.5))

        visit(st.body, 1.0)
        if isinstance(st, ForStmt) and self._is_same(st.var, sym):
            found.append((1.0, self._step_of(st.var, BinaryExpr(st.var, BinOp.ADD, st.step or IntLiteral(1)))))
        return found

    # True when an identifier means the given variable.
    def _is_same(self, e: Identifier, sym: Symbol) -> bool:
        """A local variable hides a global one of the same name."""
        return self.cg.current_symtab.lookup(e.name).asm_name() == sym.asm_name()

    # The same for an assembler name.
    def _is_same_name(self, e: Identifier, var: str) -> bool:
        """var comes from Symbol.asm_name()."""
        return self.cg.current_symtab.lookup(e.name).asm_name() == var

    # True when a loop does not change anything that the base of an address depends on.
    def _stable_base(self, base: Location, st) -> bool:
        """The address of a static object is constant."""
        _label, pointer, _off, terms = base
        return all(self._stable(e, st) for e in [pointer, *(index for index, _ in terms)] if e is not None)

    # True when an expression has the same value during the whole loop.
    def _stable(self, e: Expr, st) -> bool:
        """Only variables, fields and elements of static objects; no calls, no data behind pointers."""
        if isinstance(e, IntLiteral):
            return True
        if isinstance(e, UnaryExpr):
            return e.op != UnOp.ADDROF and self._stable(e.expr, st)
        if isinstance(e, BinaryExpr):
            return self._stable(e.left, st) and self._stable(e.right, st)
        if isinstance(e, SubscriptExpr) and not self._stable(e.index, st):
            return False
        root: Expr = e
        while isinstance(root, (SubscriptExpr, FieldAccess)):
            if isinstance(root, FieldAccess) and root.is_deref:
                return False
            root = root.array if isinstance(root, SubscriptExpr) else root.object
            if isinstance(root, SubscriptExpr) and not self._stable(root.index, st):
                return False
        if not isinstance(root, Identifier) or '::' in root.name:
            return False
        sym: Symbol = self.cg.current_symtab.lookup(root.name)
        if sym.is_const:
            return True
        if root is not e and not (sym.is_array or sym.type.is_struct and not sym.type.is_pointer):
            return False
        if sym.is_volatile or sym.is_port or sym.address is not None:
            return False
        if isinstance(st, ForStmt) and isinstance(st.var, Identifier) and self._is_same(st.var, sym):
            return False
        return not self.cg.writes.may_write(root.name, sym, st.body, parts=root is not e)

    # ---- Addresses ---------------------------------------------------------------------

    # Expression with the constants replaced and folded.
    def _folded(self, e: Expr) -> Expr:
        """The same form is used for planning and for the code."""
        return cast(Expr, fold_expr(subst_const(e, cast(SymbolTable, self.cg.current_symtab))))

    # Address of PEEK / POKE in the form of a location.
    def _raw(self, addr: Expr) -> Location:
        """No static object, one term."""
        return None, None, 0, [(addr, 1)]

    # Take an expression apart: count * variable + constant + sum of the rest.
    def _split(self, e: Expr, var: str, width: int = 2) -> tuple[int, int, list[Expr]]:
        """width: of the arithmetic; a sum with a pointer to something wider than a byte is not touched.
        In 16 bits LOWW(x) is the same as x."""
        cg = self.cg
        try:
            lit = const_literal(e, cg.current_symtab, cg.struct_registry)
            return 0, const_value(lit, width), []
        except Exception:
            pass
        if isinstance(e, Identifier) and cg.current_symtab.lookup(e.name).asm_name() == var:
            return 1, 0, []
        if width == 2 and _is_loww(e):
            return self._split(e.args[0], var, width)
        if isinstance(e, BinaryExpr) and e.op in (BinOp.ADD, BinOp.SUB):
            types = [cg.tc_check(x).sem_type for x in (e.left, e.right)]
            if all(not t.is_pointer or t.pointee_size == 1 for t in types):
                (n1, c1, r1), (n2, c2, r2) = self._split(e.left, var, width), self._split(e.right, var, width)
                if e.op == BinOp.ADD:
                    return n1 + n2, c1 + c2, r1 + r2
                if not n2 and not r2:
                    return n1, c1 - c2, r1
        return 0, 0, [e]

    # Bytes in which a sum, or a part of it, is computed.
    def _sum_width(self, e: Expr) -> int:
        """Parts of LOWW(sum) are in LONG context."""
        if _is_loww(e):
            return self._sum_width(e.args[0])
        t = self.cg.tc_check(e).sem_type
        parts = [e.left, e.right] if isinstance(e, BinaryExpr) and e.op in (BinOp.ADD, BinOp.SUB) else []
        return max(2, 0 if t.is_pointer else t.width, *map(self._sum_width, parts))

    # A location without the index variable: (base, scale of the variable), or None.
    def _without_index(self, loc: Location, var: str) -> tuple[Location, int] | None:
        """The variable must be there exactly once, and the rest must have the same value when it
        is computed alone (arithmetic of narrower values is wider inside of the whole index)."""
        label, pointer, off, terms = loc
        found = 0
        rest: list[tuple[Expr, int]] = []
        for index, scale in terms:
            index = self._folded(index)
            count, const, others = self._split(index, var)
            if not count:
                rest.append((index, scale))
                continue
            if count != 1 or found:
                return None
            found = scale
            off += const * scale
            width = self._sum_width(index) if others else 2
            for e in others:
                t = self.cg.tc_check(e).sem_type
                if not t.is_pointer and t.width < width and not isinstance(e, Identifier):
                    return None
                rest.append((e, scale))
        if not found:
            return None
        if label is None and pointer is None:       # PEEK / POKE
            if rest:
                pointer = rest[0][0]
                for e, _ in rest[1:]:
                    pointer = BinaryExpr(pointer, BinOp.ADD, e)
            else:
                label, off = f"${off & 0xFFFF:04X}", 0
            rest = []
        elif pointer is not None:
            pointer = self._folded(pointer)
        return (label, pointer, off, rest), found

    # Identity of a pointer: everything except the offset that (p),Y can add for wider elements.
    @staticmethod
    def _key(base: Location, scale: int, var: str) -> tuple:
        """Positions in the source do not matter."""
        label, pointer, off, terms = base
        return (var, scale, label, expr_key(pointer), off if scale == 1 else None,
                tuple((expr_key(e), s) for e, s in terms))

    # Where an access in a loop can be reached without computing its address, or None.
    def location(self, loc: Location, width: int, address: bool = False) -> tuple[str, str, int] | None:
        """Arguments and result: see CodeGen._gen_location.  Emits only the load of Y."""
        if not loc[3]:
            return None
        known = None if address else self._known_location(loc, width)
        if known is not None:
            index, mode, name, off = known
            self.cg._emit_index_to_reg(index, 1, "Y")
            return mode, name, off
        for lp in reversed(self._active):
            parts = self._without_index(loc, lp.var)
            if parts is None or self._key(*parts, lp.var) != lp.key:
                continue
            off = parts[0][2] - lp.base[2]
            if lp.offset is not None:
                if address or off or width > lp.scale:
                    continue
                self.cg._emit_index_to_reg(lp.offset.variable, 1, "Y")
                if lp.page is not None:
                    return "absy", cast(str, lp.base[0]), lp.base[2] + 256 * lp.page
                return "yind", self._symbol(lp).asm_name(), 0
            name = self._symbol(lp).asm_name()
            if lp.scale == 1 and width == 1 and not address:
                self.cg._emit_index_to_reg(lp.index, 1, "Y")
                return "yind", name, 0
            if lp.scale > 1 and 0 <= off <= 256 - max(width, 1):
                return "ptr", name, off
        return None

    # i + c as an index of a small array in a FOR loop: (i, c) when the sum needs no computation.
    def split_index(self, index: Expr, scale: int, array: Symbol, last: int | None = None) -> tuple[Expr, int]:
        """The address must be the same as that of the computed index for all elements of the array, but
        the index register holds only 8 bits of i * scale.  last: offset of the last element when the
        other indices are added to i * scale in 8 bits (several dimensions); with c < 0 the sum is greater
        by -c * scale than the offset of the element."""
        if not self._limits or not isinstance(index, BinaryExpr):
            return index, 0
        folded = self._folded(index)
        for var, (name, rng) in self._limits.items():
            count, const, rest = self._split(folded, var)
            if count == 1 and not rest:
                c = (const & 0xFFFF ^ 0x8000) - 0x8000      # with the sign
                if c >= 0 and rng.top + c < 256 or c < 0 and rng.low + c >= 0 and rng.top * scale < 256 and not (
                        array.in_zeropage or array.force_zp) and (last is None or last - c * scale < 256):
                    return name, c
        return index, 0

    # The hidden variable that holds index * scale, or None.
    def offset_of(self, index: Expr, scale: int) -> Identifier | None:
        """For elements of small arrays."""
        if scale == 1 or not self._active or not isinstance(index, Identifier):
            return None
        var = self.cg.current_symtab.lookup(index.name).asm_name()
        return next((lp.offset.variable for lp in self._active
                     if lp.offset is not None and lp.offset.var == var and lp.offset.scale == scale), None)

    # True when a plain index of 1-byte elements should go to X, because an offset stays in Y.
    def use_x(self, index: Expr | None, scale: int) -> bool:
        """Only with -O1 the offset stays in a register."""
        return (self.cg.optimize and scale == 1 and isinstance(index, Identifier)
                and any(lp.offset is not None for lp in self._active))

    # True inside of a loop with any hidden pointer.
    def has_pointers(self) -> bool:
        """location() may know an element without computing its address."""
        return bool(self._active)

    # True inside of a loop with an offset.
    def has_offsets(self) -> bool:
        """Saves the analysis of every operand elsewhere."""
        return any(lp.offset is not None for lp in self._active)

    # Operands for the bytes of an element that a pointer with an offset follows, or None.
    def byte_operands(self, loc: Location, size: int, width: int, walking: bool) -> tuple[list[str], tuple[Expr, int] | None] | None:
        """Result: see CodeGen._wide_operand_bytes; bytes behind the element (size) are 0."""
        for lp in reversed(self._active):
            if lp.offset is None or size > lp.scale or lp.page is None and not walking:
                continue
            parts = self._without_index(loc, lp.var)
            if parts is None or self._key(*parts, lp.var) != lp.key or parts[0][2] != lp.base[2]:
                continue
            off = lp.base[2]
            if lp.page is not None:
                ops = [f"{self.cg._label_plus(cast(str, lp.base[0]), off + 256 * lp.page + k)},{{R}}" for k in range(size)]
            else:
                ops = [f"({self._symbol(lp).asm_name()})@{lp.key}+{off + k}" for k in range(size)]
            return (ops + ["#$00"] * width)[:width], (lp.offset.variable, 1)
        return None

    # The same for the address of a PEEK / POKE.
    def raw_location(self, addr: Expr) -> tuple[str, str, int] | None:
        """addr is computed in 16 bits."""
        return self.location(self._raw(addr), 1)

    # A byte reached with an index register only: (index variable, mode, name, offset) or None.
    def _known_location(self, loc: Location, width: int, rng: ForRange | None = None, st=None) -> tuple[Identifier, str, str, int] | None:
        """The high byte of the index is a constant: a BYTE variable, or a wider variable of a loop
        with constant bounds.  Static objects: label,Y; otherwise a zero-page pointer: (p),Y."""
        if width != 1:
            return None
        for index, sym in self._index_variables(loc):
            var = sym.asm_name()
            if sym.type.width == 1:
                high: int | None = 0
            elif rng is not None and isinstance(st, ForStmt) and self._is_same(cast(Identifier, st.var), sym):
                high = rng.high
            else:
                high = self._high.get(var)
            if high is None:
                continue
            parts = self._without_index(loc, var)
            if parts is None or parts[1] != 1 or parts[0][3]:
                continue
            label, pointer, off, _ = parts[0]
            if label is not None and label not in self.cg.port_labels:
                off += 256 * high
                if label.startswith("$"):
                    label, off = f"${int(label[1:], 16) + off & 0xFFFF:04X}", 0
                elif off > 0xFF00:          # i + c passes 2^16 (EXPR-5): label+off is no address
                    continue
                return index, "absy", label, off
            if isinstance(pointer, Identifier) and not off and not high:
                psym: Symbol = self.cg.current_symtab.lookup(pointer.name)
                if psym.type.is_pointer and not psym.is_array and not psym.is_const and psym.address is None:
                    name = self.cg._zp_pointer(pointer)
                    if name is not None or st is not None:
                        return index, "yind", name or '', 0
        return None

    # ---- Pointers in the code ----------------------------------------------------------

    # Symbol of a hidden variable.
    def _symbol(self, lp: LoopPointer | LoopOffset) -> Symbol:
        """Declared by compiler_pipeline._predeclare_for_loop_temps."""
        return self.cg.current_symtab.lookup(lp.name)

    # Set the pointers of a loop in front of it; returns them for _leave().
    def _enter(self, st, rng: ForRange | None = None) -> list[LoopPointer]:
        """Only those that got a place in zero page."""
        pointers = [lp for lp in self.plans.get(id(st), []) if (lp.page is not None or self._symbol(lp).in_zeropage)
                    and (lp.offset is None or self._symbol(lp.offset).in_zeropage)]
        self._init_pointers(pointers, lambda lp: rng.first if rng is not None and self._is_same_name(st.var, lp.var) else None)
        self._active += pointers
        return pointers

    # The loop is finished.
    def _leave(self, pointers: list[LoopPointer]) -> None:
        """The pointers belong to the innermost loop."""
        if pointers:
            del self._active[-len(pointers):]

    # Compute pointers and offsets.
    def _init_pointers(self, pointers: list[LoopPointer], value: Callable[[LoopPointer], int | None]) -> None:
        """value(pointer): of the index variable when it is known."""
        for lp in pointers:
            if lp.offset is None:
                self._init_pointer(lp, value(lp))
        for offset in self._offsets(pointers):
            group = [lp for lp in pointers if lp.offset is offset]
            self._init_offset(offset, group, value(group[0]))

    # Compute an offset and the pointers to the pages.
    def _init_offset(self, offset: LoopOffset, pointers: list[LoopPointer], value: int | None) -> None:
        """First the addresses for the page 0, then the high byte of index * scale is added."""
        cg = self.cg
        name = self._symbol(offset).asm_name()
        pages = [lp for lp in pointers if lp.page is None]
        position = None if value is None else value * offset.scale & 0xFFFF
        for lp in pages:
            label, pointer, off, terms = lp.base
            self._store_address(self._symbol(lp).asm_name(), (label, pointer, off + ((position or 0) & 0xFF00), terms))
        if position is not None:
            cg.emit(f"\tLDA #${position & 0xFF:02X}")
            cg.emit(f"\tSTA {name}")
            return
        cg._gen_index_multiply(offset.scale, offset_fits_byte=not pages, word_index=cg._gen_index_value(offset.index))
        cg.emit(f"\tSTA {name}")
        for lp in pages:
            cg.emit("\tTXA")
            cg.emit("\tCLC")
            cg.emit(f"\tADC {self._symbol(lp).asm_name()}+1")
            cg.emit(f"\tSTA {self._symbol(lp).asm_name()}+1")

    # Address of a location → pointer.
    def _store_address(self, name: str, where: Location) -> None:
        """A computed address goes directly to the pointer instead of TMP0."""
        cg = self.cg
        start: int = len(cg.code)
        mode, place, off = cg._gen_location_at(where, 2, whole=True)
        tmp0: str = cg._rewrite_internal_names("TMP0")
        ends = [k for k in range(start, len(cg.code)) if re.match(rf"\tST[AX] {tmp0}(?:\+1)?$", cg.code[k])][-2:]
        if place == "TMP0" and not off and len(ends) == 2 and ends[1] == len(cg.code) - 1:
            for k in ends:
                cg.code[k] = cg.code[k].replace(tmp0, name)
            cg._idx_reg_cache.pop("TMP0", None)
            return
        if mode == "abs":
            address = cg._label_plus(place, off)
            for part, byte in (("<", name), (">", f"{name}+1")):
                cg.emit(f"\tLDA #{part}{address}")
                cg.emit(f"\tSTA {byte}")
            return
        cg._emit_address_ax(mode, place, off)
        cg.emit(f"\tSTA {name}")
        cg.emit(f"\tSTX {name}+1")

    # Compute a pointer without an offset from its base and the value of the index variable.
    def _init_pointer(self, lp: LoopPointer, value: int | None = None) -> None:
        """value: of the index variable when it is known."""
        cg = self.cg
        name = self._symbol(lp).asm_name()
        label, pointer, off, terms = lp.base
        add_high = False
        if lp.scale > 1:
            if value is not None:
                off += value * lp.scale & 0xFFFF
            else:
                terms = terms + [(lp.index, lp.scale)]
        elif cg.current_symtab.lookup(lp.index.name).type.width > 1:
            if value is not None:
                off += value & 0xFF00
            else:
                add_high = True
        if not add_high:
            self._store_address(name, (label, pointer, off, terms))
            return
        mode, place, rest = cg._gen_location_at((label, pointer, off, terms), 2, address=True)
        high = "X"
        if mode == "abs":
            address = cg._label_plus(place, rest)
            cg.emit(f"\tLDA #<{address}")
            high = f"#>{address}"
        else:
            cg._emit_address_ax(mode, place, rest)
        cg.emit(f"\tSTA {name}")
        cg.emit("\tTXA" if high == "X" else f"\tLDA {lp.var}+1")
        cg.emit("\tCLC")
        cg.emit(f"\tADC {lp.var + '+1' if high == 'X' else high}")
        cg.emit(f"\tSTA {name}+1")

    # Operand with the high byte of the base of a page pointer, when no carry can come from below.
    def _high_operand(self, lp: LoopPointer) -> str | None:
        """Then the high byte of the pointer is this + the high byte of the index."""
        label, pointer, off, terms = lp.base
        if terms or lp.scale != 1:
            return None
        if label is not None:
            return f"#>{self.cg._label_plus(label, off)}"
        if isinstance(pointer, Identifier) and not off:
            sym: Symbol = self.cg.current_symtab.lookup(pointer.name)
            if not sym.is_array and not sym.is_const and sym.type.width == 2:
                return f"{sym.asm_name()}+1"
        return None

    # Kind of an assignment to an index variable.
    def _step_of(self, lhs: Identifier, rhs: Expr) -> Step:
        """The constants are -32768..32767, for a LONG variable -2^31..2^31 - 1.  lhs is always a counter: the
        variable of a planned pointer or offset, or the counter of a FOR loop."""
        sym: Symbol = self.cg.current_symtab.lookup(lhs.name)
        width = max(2, sym.type.width)
        count, const, rest = self._split(self._folded(rhs), sym.asm_name(), width)
        if count != 1:
            return None
        if not rest:
            k = const & (1 << 8 * width) - 1
            return k - (1 << 8 * width) if k >> 8 * width - 1 else k
        if len(rest) == 1 and not const and isinstance(rest[0], Identifier):
            step: Symbol = self.cg.current_symtab.lookup(rest[0].name)
            if self._is_counter(step) and step.type.width == 1:
                return rest[0]
        return None

    # Assignment to a variable that a hidden pointer follows; False when there is none.
    def gen_index_assign(self, lhs: Identifier, rhs: Expr) -> bool:
        """Called for every assignment to a plain variable."""
        if not self._active:
            return False
        var = self.cg.current_symtab.lookup(lhs.name).asm_name()
        pointers = [lp for lp in self._active if lp.var == var]
        if not pointers:
            return False
        self._gen_step(lhs, rhs, pointers)
        return True

    # i = rhs together with the pointers that follow i.
    def _gen_step(self, lhs: Identifier, rhs: Expr, pointers: list[LoopPointer], span: int = 4) -> None:
        """span: how many low bytes of i the step can change."""
        cg = self.cg
        sym: Symbol = cg.current_symtab.lookup(lhs.name)
        wide = sym.type.width > 1
        step = self._step_of(lhs, rhs)
        pages = [self._symbol(lp).asm_name() for lp in pointers if lp.scale == 1 and wide]
        later = self._move_scaled(pointers, step)
        if not wide or step is None or isinstance(step, int) and abs(step) > 255:
            cg._gen_assign(lhs, rhs)
            for lp in pointers:
                if lp.scale == 1 and wide:
                    self._update_high(lp)
        elif step != 0:
            operand = f"#${abs(step):02X}" if isinstance(step, int) else cg.current_symtab.lookup(step.name).asm_name()
            cg._emit_step(sym.asm_name(), operand, min(span, sym.type.width), pages, down=isinstance(step, int) and step < 0)
        self._init_pointers(later, lambda lp: None)

    # Move the pointers and offsets of elements wider than a byte; returns those to be computed again.
    def _move_scaled(self, pointers: list[LoopPointer], step: Step) -> list[LoopPointer]:
        """step: of the index variable, which is not read."""
        later: list[LoopPointer] = []
        for lp in pointers:
            if lp.scale == 1 or lp.offset is not None:
                continue
            if isinstance(step, int):
                self.cg._emit_add_const(self._symbol(lp).asm_name(), step * lp.scale)
            else:
                later.append(lp)
        for offset in self._offsets(pointers):
            group = [lp for lp in pointers if lp.offset is offset]
            if isinstance(step, int) and abs(step) * offset.scale < 256:
                self._add_to_offset(offset, group, step)
            else:
                later += group
        return later

    # Offset += step * scale; the pointers to the pages follow with the carry.
    def _add_to_offset(self, offset: LoopOffset, pointers: list[LoopPointer], step: int) -> None:
        """The offset is a multiple of the scale: with the step 1 it is 0 after a carry, with the
        step -1 it is 0 before a borrow.  Then the carry is not needed, which lets the optimiser
        do the step in Y."""
        cg = self.cg
        if not step:
            return
        name = self._symbol(offset).asm_name()
        down = step < 0
        pages = [self._symbol(lp).asm_name() for lp in pointers if lp.page is None]

        def move_pages(branch: str) -> None:
            """The branch skips it when there is no carry."""
            if pages:
                done = cg.new_label("INC_WORD")
                cg.emit(f"\t{branch} {done}")
                for page in pages:
                    cg.emit(f"\t{'DEC' if down else 'INC'} {page}+1")
                cg.emit(f"{done}:")

        if not pages and abs(step) * offset.scale == 2 and not cg.optimize:    # (INY / INY comes from ADC)
            cg.emit(f"\t{'DEC' if down else 'INC'} {name}")
            cg.emit(f"\t{'DEC' if down else 'INC'} {name}")
            return
        if step == -1 and pages:
            cg.emit(f"\tLDA {name}")
            move_pages("BNE")
        cg.emit(f"\tLDA {name}")
        cg.emit("\tSEC" if down else "\tCLC")
        cg.emit(f"\t{'SBC' if down else 'ADC'} #${abs(step) * offset.scale:02X}")
        cg.emit(f"\tSTA {name}")
        if step != -1:
            move_pages("BCS" if down else "BNE" if step == 1 else "BCC")

    # High byte of a page pointer after the index variable got a new value.
    def _update_high(self, lp: LoopPointer) -> None:
        """Everything again when the low byte of the base is not simply that of the pointer."""
        cg = self.cg
        operand = self._high_operand(lp)
        if operand is None:
            self._init_pointer(lp)
            return
        cg.emit(f"\tLDA {lp.var}+1")
        cg.emit("\tCLC")
        cg.emit(f"\tADC {operand}")
        cg.emit(f"\tSTA {self._symbol(lp).asm_name()}+1")

    # ---- FOR ---------------------------------------------------------------------------

    # What is known about the variable of a FOR loop.
    def _for_range(self, st: ForStmt) -> ForRange:
        """Only the start is known when the body changes the variable."""
        cg = self.cg
        sym: Symbol = cg.current_symtab.lookup(st.var.name)
        if not self._is_counter(sym):
            return ForRange(False)
        limit = 1 << 8 * sym.type.width
        rng = ForRange(not cg.writes.may_write(st.var.name, sym, st.body), span=sym.type.width)
        symtab = cast(SymbolTable, cg.current_symtab)
        bounds = [cg.for_loop_operand(e, symtab, sym.type.width) if e is not None else IntLiteral(1)
                  for e in (st.start, st.end, st.step)]
        start, end, step = (e.value if isinstance(e, IntLiteral) else None for e in bounds)
        if start is not None and 0 <= start < limit:
            rng.first = start
        if not rng.untouched or not step or not -limit < step < limit:
            return rng
        rng.step = step
        # the body is executed only with i < end, or i > end
        start_value = st.start if rng.first is None else IntLiteral(rng.first)
        if step > 0:
            rng.low = rng.first or 0 if step == 1 else 0
            rng.top = min(limit, end if end is not None and end >= 0 else (1 << 8 * self._value_bytes(bounds[1])) - 1) - 1
        else:
            rng.low = (end if end is not None and end >= 0 else 0) + 1
            rng.top = limit - 1
            if step == -1:
                rng.top = rng.first if rng.first is not None else min(limit, 1 << 8 * self._value_bytes(start_value)) - 1
        if rng.first is None or end is None or not 0 <= end < limit:
            if step in (1, -1):         # always between the start and the end
                rng.span = min(rng.span, max(self._value_bytes(start_value), self._value_bytes(bounds[1])))
                rng.high = 0 if rng.span == 1 else None
            return rng
        if rng.first < end if step > 0 else rng.first > end:
            last = rng.first + (abs(end - rng.first) - 1) // abs(step) * step
            if 0 <= last + step < limit:
                rng.end, rng.last = end, last
                rng.low, rng.top = sorted((rng.first, last))
                rng.span = next(n for n in (1, 2, 3, 4) if rng.first >> 8 * n == last + step >> 8 * n)
                if rng.first >> 8 == last >> 8:
                    rng.high = last >> 8 & 0xFF
        return rng

    # How many low bytes of a value can be different from 0.
    def _value_bytes(self, e: Expr) -> int:
        """Constants and plain variables; 4 for everything else."""
        if isinstance(e, IntLiteral) and e.value >= 0:
            return max(1, (e.value.bit_length() + 7) // 8)
        if not isinstance(e, Identifier):
            return 4
        sym: Symbol = self.cg.current_symtab.lookup(e.name)
        if sym.is_array or sym.type.is_struct and not sym.type.is_pointer:
            return 4
        return 2 if sym.type.is_pointer else sym.type.width

    # True when a BYTE variable of a FOR loop never passes 0 / 255.
    def _cannot_wrap(self, st, var: str, rng: ForRange | None) -> bool:
        """Otherwise a pointer would go on behind the array."""
        cg = self.cg
        if (rng is None or not rng.untouched or not isinstance(st, ForStmt)
                or cg.current_symtab.lookup(st.var.name).asm_name() != var):
            return False
        if rng.last is not None:
            return True
        if rng.step not in (1, -1):
            return False
        end = cg.for_loop_operand(st.end, cast(SymbolTable, cg.current_symtab), 1)
        if isinstance(end, IntLiteral):
            return 0 <= end.value < 256
        t = cg.tc_check(end).sem_type
        return t.width == 1 and not t.is_pointer

    # Generate a FOR loop (any step) as a rotated loop with the test at the bottom.
    def gen_for(self, st: ForStmt) -> None:
        """start, end and step are evaluated once, in this order.  A constant step may be
        negative (counts down while i > end); a variable step is treated as positive.

                  i = start, hidden pointers
                  [entry: i < end, else → endfor]  (omitted when it surely holds; a WORD test is
                                                    not duplicated: JMP next)
        body:     ...
        cont:     i += step                        (continue lands here: step, then test)
        next:     i >= end → endfor, else → body   (one backward branch per iteration)
        endfor:

        With the step 1 or -1, or when all values are known, i == end is enough, and mostly the low
        byte decides.

        When the code of the body does not mention i, it counts the remaining passes instead, see
        _gen_countdown().
        """
        cg = self.cg
        before: int = len(cg.code)
        cg.gen_assign(st.var, st.start)
        assigned: int = len(cg.code)
        end_var: Expr = cg._for_end_operand(st)         # constant, plain variable, or a temp set once
        step_expr: Expr = cg._for_step_operand(st)
        step: int | None = step_expr.value if isinstance(step_expr, IntLiteral) else None
        up = step is None or step > 0
        rng = self._for_range(st)
        limits = self._set_limits(st, rng)
        sym: Symbol = cg.current_symtab.lookup(st.var.name)
        counter = self._is_counter(sym) and sym.type.width > 1
        pointers = self._enter(st, rng)

        cond = BinaryExpr(st.var, BinOp.LT if up else BinOp.GT, end_var)
        exit_cond = BinaryExpr(st.var, BinOp.GE if up else BinOp.LE, end_var)
        lbl_body: str = cg.new_label("for_body")
        lbl_cont: str = cg.new_label("for_cont")
        lbl_next: str = cg.new_label("for_next")
        lbl_end: str = cg.new_label("endfor")
        cg.loop_stack.append((lbl_cont, lbl_end))
        cg.break_stack.append(lbl_end)
        # i == end ends the loop when no value is left out and the loop was not entered behind it
        exact = counter and rng.untouched and step in (1, -1) and self._is_plain_end(end_var, sym.type.width)
        last_value: Expr = end_var
        passes: int | str | None = None         # how many times the body is executed
        if rng.last is not None and rng.first is not None and rng.step:
            passes = (rng.last - rng.first) // rng.step + 1
            exact, last_value = counter, IntLiteral(rng.last + rng.step)
        elif not cg._for_enters_once(st, end_var, up):
            entry = self._entry_test(st, end_var, up) if exact else None
            lbl_first: str = cg.new_label("for_first")      # (the setup of a countdown follows)
            if entry is not None:
                cg._emit_cond_branch(entry, lbl_true=lbl_first, lbl_false=lbl_end)
                cg.emit(f"{lbl_first}:")
                if self._value_bytes(end_var) <= sym.type.width:
                    passes = "end" if up else "i"
            elif exact and sym.type.width == 4:
                cg._emit_cond_branch(cond, lbl_true=lbl_first, lbl_false=lbl_end)
                cg.emit(f"{lbl_first}:")
            elif cg._for_test_is_8bit(st.var, end_var):
                cg._emit_cond_branch(cond, lbl_true=lbl_first, lbl_false=lbl_end)
                cg.emit(f"{lbl_first}:")
                if rng.untouched and (step == 1 and rng.first is not None or step == -1 and isinstance(end_var, IntLiteral)):
                    passes = "difference"
            else:
                cg.emit(f"\tJMP {lbl_next}")
                exact = False
        body: int = len(cg.code)
        cg.emit(f"{lbl_body}:")
        high = rng.high if counter else None
        if high is not None:
            self._high[sym.asm_name()] = high
        for s in st.body:
            cg.gen_stmt(s)
        cg.emit(f"{lbl_cont}:")
        self._limits = limits
        if high is not None:
            del self._high[sym.asm_name()]

        # i += step; a negative constant step as i -= |step|
        next_value = (BinaryExpr(st.var, BinOp.ADD, step_expr) if up
                      else BinaryExpr(st.var, BinOp.SUB, IntLiteral(-cast(int, step))))
        followers = [lp for lp in self._active if lp.var == sym.asm_name()]
        if passes is not None and self._is_free(st, sym, followers, rng, body, lbl_end):
            self._move_scaled(followers, rng.step)
            self._gen_countdown(st.var, passes, end_var, rng, (before, assigned, body), lbl_body)
        elif exact and step == 1 and rng.end is not None and not rng.end & 0xFF and rng.span < 3:
            self._gen_last_page(sym.asm_name(), followers, high is not None, rng.end, lbl_body)
        else:
            if counter or followers:
                self._gen_step(st.var, next_value, followers, rng.span)
            else:
                cg.gen_assign(st.var, next_value)
            cg.emit(f"{lbl_next}:")
            if exact:
                self._gen_exact_test(sym, last_value, rng.span, lbl_body)
            else:
                cg._emit_loop_test(exit_cond, lbl_true=lbl_end, lbl_false=lbl_body)
        cg.emit(f"{lbl_end}:")
        cg.break_stack.pop()
        cg.loop_stack.pop()
        self._leave(pointers)

    # True when the code of a body does not need the variable of its FOR loop.
    def _is_free(self, st: ForStmt, sym: Symbol, followers: list[LoopPointer], rng: ForRange, body: int,
                 lbl_end: str) -> bool:
        """Nobody else can read it either, see WriteAnalysis.is_private().  There is no BREAK, because the
        value would be needed behind the loop."""
        cg = self.cg
        if (not self._is_counter(sym) or not rng.untouched or rng.step is None
                or not cg.writes.is_private(st.var.name, sym, st.body)
                or any(lp.scale == 1 or lp.offset is not None and abs(rng.step) * lp.scale > 255 for lp in followers)):
            return False
        wanted = re.compile(rf"(?<![\w$])(?:{re.escape(sym.asm_name())}|{re.escape(lbl_end)})(?![\w$])")
        return not any(wanted.search(line.split(";", 1)[0]) for line in cg.code[body:])

    # Step and test of a FOR loop that counts the remaining passes in its variable.
    def _gen_countdown(self, var: Identifier, passes: int | str, end_var: Expr, rng: ForRange,
                       places: tuple[int, int, int], lbl_body: str) -> None:
        """DEC i / BNE body [/ DEC i+1 / BNE body …].  Every byte is the number of rounds of the one
        below, i.e. one more than that of the number of passes unless all bytes below are 0.  Behind
        the loop the variable gets the value that it would have.
        places: begin and end of `i = start` and the label of the body in the code."""
        cg = self.cg
        before, assigned, body = places
        sym: Symbol = cg.current_symtab.lookup(var.name)
        i = sym.asm_name()
        size = rng.span if not isinstance(passes, int) else next(n for n in (1, 2, 3, 4) if passes <= 1 << 8 * n)
        mark: int = len(cg.code)
        final: Expr = end_var
        if isinstance(passes, int):
            final = IntLiteral(cast(int, rng.last) + cast(int, rng.step))
            rounds = passes
            for byte in [i, *(f"{i}+{k}" for k in range(1, size))]:
                cg.emit(f"\tLDA #${rounds & 0xFF:02X}")
                cg.emit(f"\tSTA {byte}")
                rounds = rounds + 255 >> 8
        elif passes == "difference":
            end = cast(list, cg._direct_operand(end_var))[0]
            low, high = (f"#${rng.first:02X}", end) if cast(int, rng.step) > 0 else (end, i)
            if low != "#$00" or high != i:
                cg.emit(f"\tLDA {high}")
                if low != "#$00":
                    cg.emit("\tSEC")
                    cg.emit(f"\tSBC {low}")
                cg.emit(f"\tSTA {i}")
        else:
            source = i if passes == "i" else cg.current_symtab.lookup(cast(Identifier, end_var).name).asm_name()
            for k in range(size - 1, 1, -1):
                even = cg.new_label("for_even")
                cg.emit(f"\tLDX {source}+{k}")
                cg.emit(f"\tLDA {source}")
                for below in range(1, k):
                    cg.emit(f"\tORA {source}+{below}")
                cg.emit(f"\tBEQ {even}")
                cg.emit("\tINX")
                cg.emit(f"{even}:")
                cg.emit(f"\tSTX {i}+{k}")
            if size > 1:
                even = cg.new_label("for_even")
                cg.emit(f"\tLDX {source}+1")
                cg.emit(f"\tLDA {source}")
                cg.emit(f"\tBEQ {even}")
                cg.emit("\tINX")
                cg.emit(f"{even}:")
                cg.emit(f"\tSTA {i}")
                cg.emit(f"\tSTX {i}+1")
            elif source != i:
                cg.emit(f"\tLDA {source}")
                cg.emit(f"\tSTA {i}")
        setup = cg.code[mark:]
        for byte in [i, *(f"{i}+{k}" for k in range(1, size))]:
            done = cg.new_label("for_same")
            cg.emit(f"\tDEC {byte}")
            cg.emit(f"\tBEQ {done}")
            cg.emit(f"\tJMP {lbl_body}")
            cg.emit(f"{done}:")
        cg._gen_assign(var, final)
        # the setup belongs in front of the body; i = start is not needed when nothing reads it
        del cg.code[mark:mark + len(setup)]
        used = any(re.search(rf"(?<![\w$]){re.escape(i)}(?![\w$])", line.split(";", 1)[0]) for line in cg.code[assigned:body])
        cg.code[body:body] = setup
        # (with a test at the entry i = start is the value behind a loop that does not run)
        if isinstance(passes, int) and not used:
            del cg.code[before:assigned]
        cg._forget_cached_positions(before)

    # True for a constant that the variable can reach, or a plain variable.
    def _is_plain_end(self, e: Expr, width: int) -> bool:
        """The end of a FOR loop; width: of its variable.  A WORD variable never reaches a greater LONG
        end, the loop does not end in any case."""
        if isinstance(e, IntLiteral):
            return 0 <= e.value < 1 << 8 * width
        return isinstance(e, Identifier)

    # Short test whether a loop with the step 1 or -1 runs at all, or None.
    def _entry_test(self, st: ForStmt, end_var: Expr, up: bool) -> Expr | None:
        """From the constant 0 up to n, or from n down to the constant 0: n != 0."""
        if up:
            start = self.cg._try_eval_const(st.start)
            return BinaryExpr(end_var, BinOp.NE, IntLiteral(0)) if start == 0 and isinstance(end_var, Identifier) else None
        if isinstance(end_var, IntLiteral) and end_var.value == 0 and self.cg._try_eval_const(st.start) is None:
            return BinaryExpr(st.var, BinOp.NE, IntLiteral(0))
        return None

    # i != end → body, else continue; the low byte first, because it is mostly different.
    def _gen_exact_test(self, sym: Symbol, end: Expr, span: int, lbl_body: str) -> None:
        """span: the bytes above are the same.  When the end is wider than the variable, its other
        bytes have to be 0."""
        if isinstance(end, IntLiteral):
            ends = [f"#${end.value >> 8 * k & 0xFF:02X}" for k in range(span)]
        else:
            name = self.cg.current_symtab.lookup(cast(Identifier, end).name).asm_name()
            used = self._value_bytes(end)
            ends = [self.cg._label_plus(name, k) if k < used else "#$00" for k in range(max(span, used))]
        var = sym.asm_name()
        for k, operand in enumerate(ends):
            if k < sym.type.width:
                self._gen_byte_test(self.cg._label_plus(var, k), operand, lbl_body, "X" if k else "A")
            else:
                self._gen_byte_test(operand, "#$00", lbl_body, "X")

    # Byte != operand → target.
    def _gen_byte_test(self, byte: str, operand: str, target: str, reg: str = "A") -> None:
        """The target may be too far for a branch.  High bytes are compared in X: A may hold a
        constant and Y the low byte during the whole loop."""
        cg = self.cg
        same = cg.new_label("for_same")
        cg.emit(f"\tLD{reg} {byte}")
        if operand != "#$00":
            cg.emit(f"\t{'CMP' if reg == 'A' else 'CPX'} {operand}")
        cg.emit(f"\tBEQ {same}")
        cg.emit(f"\tJMP {target}")
        cg.emit(f"{same}:")

    # Step 1 and test of a loop whose end is a multiple of 256.
    def _gen_last_page(self, var: str, pointers: list[LoopPointer], one_page: bool, end: int, lbl_body: str) -> None:
        """The end can be reached only when the low byte of the variable becomes 0."""
        cg = self.cg
        self._move_scaled(pointers, 1)
        carry = cg.new_label("for_page")
        cg.emit(f"\tINC {var}")
        cg.emit(f"\tBEQ {carry}")
        cg.emit(f"\tJMP {lbl_body}")
        cg.emit(f"{carry}:")
        cg.emit(f"\tINC {var}+1")
        if not one_page:
            for lp in pointers:
                if lp.scale == 1:
                    cg.emit(f"\tINC {self._symbol(lp).asm_name()}+1")
            self._gen_byte_test(f"{var}+1", f"#${end >> 8 & 0xFF:02X}", lbl_body, "X")

    # ---- WHILE, REPEAT -----------------------------------------------------------------

    # Generate a WHILE loop.
    def gen_while(self, st: WhileStmt) -> None:
        """The condition is at the end and the loop is entered there (continue goes there, too):
        one backward branch per pass.

                  JMP while
        body:     ...
        while:    condition does not hold → endwhile, else → body
        endwhile:
        """
        cg = self.cg
        cond: Expr = self._folded(st.cond)
        if isinstance(cond, IntLiteral) and not const_is_true(cond):
            return
        pointers = self._enter(st)
        lbl_test: str = cg.new_label("while")
        lbl_end: str = cg.new_label("endwhile")
        lbl_body: str = cg.new_label("while_body")
        cg.loop_stack.append((lbl_test, lbl_end))
        cg.break_stack.append(lbl_end)
        if not isinstance(cond, IntLiteral):
            cg.emit(f"\tJMP {lbl_test}")
        cg.emit(f"{lbl_body}:")
        for s in st.body:
            cg.gen_stmt(s)
        cg.emit(f"{lbl_test}:")
        if isinstance(cond, IntLiteral):
            cg.emit(f"\tJMP {lbl_body}")
        else:
            cg._emit_loop_test(UnaryExpr(UnOp.NOT, cond), lbl_true=lbl_end, lbl_false=lbl_body)
        cg.emit(f"{lbl_end}:")
        cg.loop_stack.pop()
        cg.break_stack.pop()
        self._leave(pointers)

    # Generate a REPEAT … UNTIL loop.
    def gen_repeat(self, st: RepeatUntilStmt) -> None:
        """Ends when the condition holds; continue goes to the condition."""
        cg = self.cg
        pointers = self._enter(st)
        lbl_start: str = cg.new_label("repeat")
        lbl_cond: str = cg.new_label("repeat_cond")
        lbl_end: str = cg.new_label("endrepeat")
        cg.loop_stack.append((lbl_cond, lbl_end))
        cg.break_stack.append(lbl_end)
        cg.emit(f"{lbl_start}:")
        for s in st.body:
            cg.gen_stmt(s)
        cg.emit(f"{lbl_cond}:")
        cond: Expr = self._folded(st.cond)
        if not isinstance(cond, IntLiteral):
            cg._emit_loop_test(cond, lbl_true=lbl_end, lbl_false=lbl_start)
        elif not const_is_true(cond):
            cg.emit(f"\tJMP {lbl_start}")
        cg.emit(f"{lbl_end}:")
        cg.loop_stack.pop()
        cg.break_stack.pop()
        self._leave(pointers)
