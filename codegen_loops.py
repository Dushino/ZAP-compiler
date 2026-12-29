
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
from ast_walker import BUILTIN_CALLS, expr_key, nodes, stmt_bodies, variables_in
from constfold import const_is_true, const_value, fold_expr
from constants import const_literal, subst_const
from errors import NotConstantError
from sema_types import ExprKind
from symbols import FOR_TEMP, SemType, Symbol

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


# index * scale in 16 bits: the distance of an element from the first one.
@dataclass(frozen=True)
class ScaledIndex(Expr):
    """Always computed without a call of a multiplication, see CodeGen._gen_value()."""
    index: Expr
    scale: int
    line: int = 0
    col: int = 0
    filename: str = ""


# True for LOWW(x).
def _is_loww(e: Expr) -> TypeGuard[CallExpr]:
    """The way to use a LONG value as an index."""
    return isinstance(e, CallExpr) and e.name == 'LOWW'


# The low bytes of a number with the highest bit as the sign.
def signed(value: int, width: int) -> int:
    """width: how many bytes."""
    half = 1 << 8 * width - 1
    return (value + half) % (2 * half) - half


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


@dataclass
class LoopPointer:
    """A hidden pointer: the base (the address without the index variable) and the variable."""
    index: Identifier
    var: str                        # assembler name of the index variable
    base: Location                  # offset = the smallest one of the accesses
    scale: int                      # 1: see "elements of 1 byte" above
    key: tuple
    gain: float                     # cycles saved
    uses: frozenset[tuple[int, int]]        # (offset in the array, width) of the accesses
    name: str = ''                  # of the hidden variable
    offset: LoopOffset | None = None        # for "2, 4, 8 … bytes"
    page: int | None = None         # ... the high byte of index * scale when it is constant: no
    #                                 pointer is needed, label + page * 256,Y


@dataclass
class ForRange:
    """Values of the variable of a FOR loop."""
    untouched: bool                 # the body does not change it, and nobody else does
    span: int                       # how many low bytes can change, the step behind the last pass included
    first: int | None = None        # constant start
    step: int | None = None         # constant step of an untouched variable
    low: int = 0                    # ... the least value in the body
    top: int | None = None          # ... the greatest one, if anything is known
    high: int | None = None         # ... byte 1 when the bytes above byte 0 are the same in all passes
    passes: int | None = None       # with constant bounds: how many times the body runs, at least once
    last: int | None = None         # ... in the last pass
    final: int | None = None        # ... behind the loop


# Bound or step of a FOR loop in its simplest form: a number when it is a constant, `n` for `n + 0`.
def loop_operand(expr: Expr, symtab, width: int) -> Expr:
    """width: of the loop variable; the result of a constant ~ is taken unsigned in it."""
    folded: Expr = fold_expr(subst_const(expr, symtab))
    return IntLiteral(const_value(folded, width)) if isinstance(folded, IntLiteral) else folded


# True when a bound or step is evaluated into a hidden variable in front of the loop.
def needs_variable(expr: Expr, st: ForStmt, symtab, writes) -> bool:
    """A constant or a variable that the loop cannot change (write_analysis.py) is read in every pass (FOR-6)."""
    operand: Expr = loop_operand(expr, symtab, 4)
    if not isinstance(operand, Identifier):
        return not isinstance(operand, IntLiteral)
    sym: Symbol = symtab.lookup(operand.name)
    return sym.is_volatile or operand.name == st.var.name or writes.may_write(operand.name, sym, st.body)


@dataclass
class _Access:
    """One access to memory in a loop."""
    loc: Location
    width: int                      # 0: the address itself is needed
    weight: float                   # how many times per pass
    statement: int                  # id() of the statement in the loop
    small: tuple[Expr, int] | None = None   # (index, scale) of an element of a small array
    waiting: int = 0                # cycles for a computed value that waits while its index is computed


class LoopCodegen:
    """Loops of one program; `cg` does everything that has nothing to do with loops."""

    def __init__(self, cg: 'CodeGen') -> None:
        self.cg = cg
        self.plans: dict[int, list[LoopPointer]] = {}       # id(loop statement) → pointers
        self._active: list[LoopPointer] = []                # of the loops around the current place
        self._limits: dict[str, ForRange] = {}              # variables of the FOR loops around, by assembler name
        self._statement: int                                # id() of the current one for _Access

    # ---- Planning ----------------------------------------------------------------------

    # Find the pointers for all loops of a routine; yields (loop statement, hidden variable).
    def plan(self, routine) -> Iterator[tuple[object, LoopPointer | LoopOffset]]:
        """The caller gives every one its name and declares it; it has selected the routine for cg.writes."""
        found: list[tuple[object, LoopPointer | LoopOffset]] = []
        with self.cg.scope(routine.symtab):
            self._plan_block(routine.ast.body, [], found)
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
    def _set_limits(self, st, rng: ForRange | None) -> dict[str, ForRange]:
        """rng: None for other statements."""
        saved = self._limits
        if rng is not None and rng.top is not None:
            self._limits = {**saved, self.cg.current_symtab.lookup(st.var.name).asm_name(): rng}
        return saved

    # Pointers worth using in one loop.
    def _plan_loop(self, st, rng: ForRange | None, outer: list[LoopPointer]) -> list[LoopPointer]:
        """The accesses are grouped by the address without the index variable.  rng: of a FOR loop."""
        if any(isinstance(node, AsmBlock) for node in nodes(st)):
            return []
        passes: float = _PASSES
        if rng is not None and rng.last is not None:
            passes = cast(int, rng.passes)
        groups: dict[tuple, tuple[LoopPointer, list[tuple[int, int, float]]]] = {}      # (offset in the array, width, gain)
        writes: dict[str, list[tuple[float, Step]] | None] = {}
        accesses = list(self._accesses(st))
        for acc in accesses:
            if acc.small is not None and len(acc.loc[3]) == 1:      # (only a sum of indices can be saved by a pointer)
                continue
            for index, sym in self._counters([index for index, _ in self._summands(acc.loc)]):
                var = sym.asm_name()
                parts = self._without_index(acc.loc, var)
                if parts is None or not self._stable_base(parts[0], st):
                    continue
                base, scale = parts
                if scale > 1 and acc.small is not None or scale == 1 and (acc.width != 1 or self._known_location(acc.loc, planning=True) is not None):
                    continue
                moves: list[tuple[float, Step]] | None = []     # (the high byte of a BYTE index is always 0)
                if scale > 1 or sym.type.width > 1:
                    if var not in writes:
                        writes[var] = self._writes(st, index, sym)
                    moves = writes[var]
                    if moves is None or moves and sym.type.width == 1 and not self._cannot_wrap(st, var, rng):
                        continue
                key = self._key(base, scale, var)
                if key not in groups:
                    lp = LoopPointer(index, var, base, scale, key, 0.0, frozenset())
                    lp.gain = -self._cost_of_moves(lp, moves)
                    groups[key] = lp, []
                groups[key][1].append((base[2], acc.width, acc.weight * (
                    (0 if acc.small is not None else _GAIN_BYTE if scale == 1 else _GAIN_WIDE) + 10 * len(base[3]))))
                break
        pointers: list[LoopPointer] = []
        for group, found in groups.values():
            windows: list[LoopPointer] = []         # one pointer reaches 256 bytes
            for off, width, gain in sorted(found):
                if not windows or not self._reaches(windows[-1], off, width):
                    windows.append(replace(group, base=(*group.base[:2], off, group.base[3])))
                lp = windows[-1]
                lp.uses |= {(off, width)}
                lp.gain += gain
            for lp in windows:
                lp.gain = lp.gain * passes - _COST_INIT
                if lp.gain > 0 and not all(any(o.key == lp.key and self._reaches(o, *use) for o in outer) for use in lp.uses):
                    pointers.append(lp)
        pointers.sort(key=lambda lp: -lp.gain)
        pointers = self._use_offsets(st, pointers[:_MAX_POINTERS], writes, rng)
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
            gain = self._gain_of_offset(st, accesses, known, (var, scale), moves)
            if gain * passes > _COST_OFFSET:
                result.append(LoopPointer(index, var, (None, None, 0, []), scale, ('small', var, scale), gain, frozenset(),
                                          offset=LoopOffset(index, var, scale), page=0))
        return result

    # Cycles per pass saved by an offset for a small array.
    def _gain_of_offset(self, st, accesses: list[_Access], known: list[LoopPointer], key: tuple[str, int],
                        moves: list[tuple[float, Step]]) -> float:
        """The product is computed again whenever another index was in Y before.  With -O1 the offset
        stays in Y when nothing else needs the register; X is free for one more index.  known: see _plan_small()."""
        scale = key[1]
        if scale.bit_count() != 1:
            product = 12 + sum(7 if bit == '1' else 2 for bit in bin(scale)[3:])
        else:
            product = 5 + 2 * (scale.bit_length() - 1)
        statements: dict[int, tuple[float, list]] = {}
        waiting = 0.0
        for n, acc in enumerate(accesses):
            if acc.small is None:
                if self.cg.is_65c02 and acc.width == 1 and not acc.loc[2] and not acc.loc[3]:
                    continue                    # LDA (p)
                found = self._follower(acc.loc, acc.width, known)
                offset = None if found is None else found[0].offset
                used: tuple = ('pointer', n) if offset is None else (offset.var, offset.scale)
            elif isinstance(acc.small[0], Identifier):
                used = (self.cg.current_symtab.lookup(acc.small[0].name).asm_name(), acc.small[1])
                waiting += acc.weight * acc.waiting * (used == key)
            else:
                used = ('expression', expr_key(acc.small[0]))
            statements.setdefault(acc.statement, (acc.weight, []))[1].append(used)
        in_y: set = set()                       # what is computed in front of it, so that it is in X
        for _, found in statements.values():
            in_y |= set(found[:found.index(key)]) if key in found else set()
        computed, last, others = 0.0, set(), set()
        for weight, found in statements.values():
            keys = set(found)
            if key in keys and last not in ({key}, keys):
                computed += weight
            elif key not in keys and any(k[1] != 1 and k not in in_y for k in keys):    # it needs Y, see use_x()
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
        return computed * (product - (0 if in_register else 3)) + waiting - cost

    # True when a loop calls something, a runtime routine for * / % included.
    def _uses_registers(self, st) -> bool:
        """The condition as well.  PEEK, LOW … are not calls."""
        found: list[bool] = []

        def visit(node) -> None:
            """Statements and expressions."""
            if isinstance(node, (CallStmt, CallExpr)):
                found.append(node.name not in BUILTIN_CALLS)
            elif isinstance(node, BinaryExpr) and node.op in (BinOp.MUL, BinOp.DIV, BinOp.MOD):
                n = self.cg._try_eval_const(self.cg.constant_factor_right(node).right)
                found.append(n is None or n.bit_count() != 1)
            for child in vars(node).values():
                for part in child if isinstance(child, (list, tuple)) else (child,):
                    if is_dataclass(part):
                        visit(part)

        for part in [*st.body, *([st.cond] if isinstance(st, (WhileStmt, RepeatUntilStmt)) else [])]:
            visit(part)
        return any(found)

    # True when a pointer gives the address of an access to the element that it follows.
    @staticmethod
    def _reaches(lp: LoopPointer, off: int, width: int) -> bool:
        """off: offset in the array; width 0: the address itself."""
        if lp.scale == 1 or lp.offset is not None:
            return off == lp.base[2] and width > 0
        return 0 <= off - lp.base[2] <= 256 - max(width, 1)

    # Replace pointers to elements of 2, 4, 8 … bytes by a common offset and pointers to pages.
    def _use_offsets(self, st, pointers: list[LoopPointer], writes: dict[str, list[tuple[float, Step]] | None],
                     rng: ForRange | None) -> list[LoopPointer]:
        """Only the offset has to be moved in every pass.  Every distance from the beginning of
        the element (a field, arr[i + 1]) needs a pointer of its own."""
        result: list[LoopPointer] = []
        groups: dict[tuple[str, int], list[LoopPointer]] = {}
        for lp in pointers:
            if 1 < lp.scale < 256 and lp.scale.bit_count() == 1:
                groups.setdefault((lp.var, lp.scale), []).append(lp)
            else:
                result.append(lp)
        for (var, scale), group in groups.items():
            places = [(lp, off) for lp in group for off in sorted({off for off, _ in lp.uses})]
            small_steps = all(isinstance(k, int) and abs(k) * scale < 256 for _, k in cast(list, writes[var]))
            addresses = any(width == 0 for lp in group for _, width in lp.uses)
            page = self._constant_page(st, var, scale, rng)
            # (a sum that passes 2^16 with Y, i + c of EXPR-5, is no address: a pointer wraps with it)
            static = [page is not None and lp.base[0] is not None and not lp.base[3] and self.cg.can_link(lp.base[0], off + 256 * page)
                      for lp, off in places]
            if addresses or not small_steps or static.count(False) > min(len(group) + 1, _MAX_POINTERS - len(result)):
                result += group
                continue
            offset = LoopOffset(group[0].index, var, scale)
            for (lp, off), fixed in zip(places, static):
                result.append(replace(lp, base=(*lp.base[:2], off, lp.base[3]), offset=offset, page=page if fixed else None))
        return result

    # High byte of index * scale when it is the same in all passes of a FOR loop, or None.
    def _constant_page(self, st, var: str, scale: int, rng: ForRange | None) -> int | None:
        """scale: a power of two, so that no element is in two pages."""
        if rng is None or rng.last is None or not self._is_same_name(st.var, var):
            return None
        first, last = (value * scale >> 8 for value in (cast(int, rng.first), rng.last))
        return first & 0xFF if first == last else None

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
        self._statement = id(st)
        if isinstance(st, (WhileStmt, RepeatUntilStmt)):
            yield from self._in_expr(self._folded(st.cond), 1.0)
        for s in st.body:
            yield from self._in_stmt(s, 1.0)

    # Accesses in a statement.
    def _in_stmt(self, st, weight: float) -> Iterator[_Access]:
        """weight: estimated number of executions per pass of the loop.  A RETURN runs at most once, a pointer cannot pay off."""
        self._statement = id(st)
        if isinstance(st, AssignStmt):
            target, value = self._folded(st.lhs), self._folded(st.rhs)
            width = self.cg.tc_check(target).sem_type.width
            waiting = 0 if self.cg._wide_operand_bytes(value, width) is not None else {1: 7, 2: 8 if self.cg.optimize else 12}.get(width, 0)
            yield from self._in_expr(value, weight)
            for n, acc in enumerate(self._in_expr(target, weight)):
                yield acc if n else replace(acc, waiting=waiting)       # (the first one is the target)
        elif isinstance(st, CallStmt):
            yield from self._in_call(st.name, st.args, weight)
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
            if k == 0 and name in ('PEEK', 'POKE'):
                loc = self.cg.analyse_address(e)
                if loc[3] or loc[1] is not None:
                    found = self.cg.byte_indices(loc[3], loc[0], loc[2]) if loc[0] is not None else None
                    yield _Access(loc, 1, weight, self._statement, (cast(Expr, found[0]), found[1]) if found is not None else None)
                yield from self._in_parts(loc, weight)
            else:
                yield from self._in_expr(e, weight)

    # Accesses in an expression.
    def _in_expr(self, e: Expr, weight: float, address: bool = False) -> Iterator[_Access]:
        """address: operand of @, only its address is computed."""
        cg = self.cg
        if isinstance(e, (SubscriptExpr, FieldAccess, DerefExpr)):
            loc: Location = cg._analyse_location(e)
            t = cg.tc_check(e)
            is_struct: bool = t.sem_type.is_struct_value
            # (a short struct is copied with an index register, see CodeGen._gen_short_struct_copy())
            address = address or t.kind == ExprKind.ADDR
            small = cg._small_element_access(e, struct=is_struct and t.sem_type.width <= cg._MAX_UNROLLED_STRUCT, address=address)
            address = address or is_struct and small is None
            width = 0 if address else t.sem_type.width
            if small is not None:
                if not address and small.var is not None:
                    yield _Access(loc, width, weight, self._statement, (small.var, small.scale))
                elif len(loc[3]) > 1 or small.scale.bit_count() > 1:        # (else it is found without a pointer as fast)
                    yield _Access(loc, width, weight, self._statement)
            else:                                                           # (a whole struct in a variable is copied with Y, too)
                yield _Access(loc, width, weight, self._statement)
            yield from self._in_parts(loc, weight)
        elif isinstance(e, UnaryExpr):
            yield from self._in_expr(e.expr, weight, e.op == UnOp.ADDROF)
        elif isinstance(e, BinaryExpr):
            yield from self._in_expr(e.left, weight)
            yield from self._in_expr(e.right, weight)
        elif isinstance(e, CallExpr):
            yield from self._in_call(e.name, e.args, weight)

    # Accesses in the pointer and in the indices of a location.
    def _in_parts(self, loc: Location, weight: float) -> Iterator[_Access]:
        """They are computed in front of it."""
        for inner in [loc[1], *(index for index, _ in loc[3])]:
            if inner is not None:
                yield from self._in_expr(inner, weight)

    # The plain variables in expressions.
    def _counters(self, exprs: list[Expr]) -> Iterator[tuple[Identifier, Symbol]]:
        """Candidates for the index variable of an access; _without_index() and _split() say whether it is one of the summands."""
        return ((e, sym) for e, sym in variables_in(exprs, self.cg.current_symtab) if self._is_counter(sym))

    # True for a variable that can be an index.
    @staticmethod
    def _is_counter(sym: Symbol) -> bool:
        """A number that only the program changes.  A constant does not come here, the expressions are folded, and an array is no number."""
        return not (sym.type.is_pointer or sym.is_volatile)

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
            return self._stable(e.expr, st)
        if isinstance(e, BinaryExpr):
            return self._stable(e.left, st) and self._stable(e.right, st)
        root: Expr = e
        while isinstance(root, (SubscriptExpr, FieldAccess)):
            if isinstance(root, SubscriptExpr) and not self._stable(root.index, st):
                return False
            root = root.array if isinstance(root, SubscriptExpr) else root.object
        if not isinstance(root, Identifier):
            return False
        sym: Symbol = self.cg.current_symtab.lookup(root.name)
        if sym.is_const:
            return True
        if sym.is_volatile:
            return False
        if isinstance(st, ForStmt) and self._is_same(st.var, sym):
            return False
        return not self.cg.writes.may_write(root.name, sym, st.body)

    # ---- Addresses ---------------------------------------------------------------------

    # Expression with the constants replaced and folded.
    def _folded(self, e: Expr) -> Expr:
        """The same form is used for planning and for the code."""
        return self.cg.folded(e)

    # Take an expression apart: count * variable + constant + sum of the rest.
    def _split(self, e: Expr, var: str, width: int = 2) -> tuple[int, int, list[Expr]]:
        """width: of the arithmetic; a sum with a pointer to something wider than a byte is not touched.
        In 16 bits LOWW(x) is the same as x."""
        cg = self.cg
        try:
            lit = const_literal(e, cg.current_symtab)
            return 0, const_value(lit, width), []
        except NotConstantError:
            pass
        if isinstance(e, Identifier) and cg.current_symtab.lookup(e.name).asm_name() == var:
            return 1, 0, []
        if width == 2 and _is_loww(e):
            return self._split(e.args[0], var, width)
        if isinstance(e, BinaryExpr) and e.op in (BinOp.ADD, BinOp.SUB):
            types = [cg.tc_check(x).sem_type for x in (e.left, e.right)]
            if all(t.pointee_size == 1 for t in types):
                (n1, c1, r1), (n2, c2, r2) = self._split(e.left, var, width), self._split(e.right, var, width)
                if e.op == BinOp.ADD:
                    return n1 + n2, c1 + c2, r1 + r2
                return n1 - n2, c1 - c2, r1 + [x.expr if isinstance(x, UnaryExpr) and x.op == UnOp.NEG else UnaryExpr(UnOp.NEG, x) for x in r2]
        return 0, 0, [e]

    # What is added to the beginning of a location: (expression, scale).
    def _summands(self, loc: Location) -> list[tuple[Expr, int]]:
        """PEEK / POKE: a WORD variable that counts as the pointer can be the counter of the loop, too."""
        _, pointer, _, terms = loc
        if terms and isinstance(pointer, Identifier) and self._is_counter(self.cg.current_symtab.lookup(pointer.name)):
            return [(pointer, 1), *terms]
        return terms

    # A location without the index variable: (base, scale of the variable), or None.
    def _without_index(self, loc: Location, var: str) -> tuple[Location, int] | None:
        """The variable must be there exactly once, and the rest must have the same value when it
        is computed alone (arithmetic of narrower values is wider inside of the whole index)."""
        label, pointer, off, _ = loc
        terms = self._summands(loc)
        if terms is not loc[3]:
            pointer = None                          # (one of the summands)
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
            width = 4 if any(map(_is_loww, nodes(index))) else 2        # (the argument of LOWW() is computed in 32 bits)
            for e in others:
                if self.cg.tc_check(e).sem_type.width < width and not isinstance(e, Identifier):
                    return None
                rest.append((e, scale))
        if not found:
            return None
        if label is None and pointer is None:       # PEEK / POKE
            if not rest:
                label, off = f"${off & 0xFFFF:04X}", 0
            for e, size in rest:
                e = e if size == 1 else BinaryExpr(e, BinOp.MUL, IntLiteral(size))
                pointer = e if pointer is None else BinaryExpr(pointer, BinOp.ADD, e)
            rest = []
        return (label, pointer, off, rest), found

    # Identity of a pointer: everything except the offset that (p),Y can add for wider elements.
    @staticmethod
    def _key(base: Location, scale: int, var: str) -> tuple:
        """Positions in the source do not matter."""
        label, pointer, off, terms = base
        return (var, scale, label, expr_key(pointer), off if scale == 1 else None,
                tuple((expr_key(e), s) for e, s in terms))

    # Where an access in a loop can be reached without computing its address, or None.
    def location(self, loc: Location, width: int) -> tuple[str, str, int] | None:
        """width 0: the address itself is needed.  Result: see CodeGen._gen_location.  Emits only the load of Y."""
        known = self._known_location(loc) if width else None
        if known is not None:
            index, mode, name, off = known
            self.cg._emit_index_to_reg(index, 1, "Y")
            return mode, name, off
        found = self._follower(loc, width, self._active)
        if found is None:
            return None
        lp, distance = found
        if lp.offset is not None:
            self.cg._emit_index_to_reg(lp.offset.variable, 1, "Y")
            if lp.page is not None:
                return "absy", cast(str, lp.base[0]), lp.base[2] + 256 * lp.page
            return "yind", self._symbol(lp).asm_name(), 0
        name = self._symbol(lp).asm_name()
        if lp.scale > 1:
            return "ptr", name, distance
        self.cg._emit_index_to_reg(lp.index, 1, "Y")
        return "yind", name, 0

    # The pointer that follows a location, and how far behind it the location is; or None.
    def _follower(self, loc: Location, width: int, pointers: list[LoopPointer]) -> tuple[LoopPointer, int] | None:
        """pointers: those of inner loops last."""
        for lp in reversed(pointers):
            parts = self._without_index(loc, lp.var)
            if parts is not None and self._key(*parts, lp.var) == lp.key and self._reaches(lp, parts[0][2], width):
                return lp, parts[0][2] - lp.base[2]
        return None

    # The least and the greatest value that a variable has here.
    def range(self, sym: Symbol) -> tuple[int, int]:
        """In the body of a FOR loop with constant bounds the first and the last one, else those of its type."""
        known: ForRange | None = self._limits.get(sym.asm_name())
        return (0, (1 << 8 * sym.type.width) - 1) if known is None else (known.low, cast(int, known.top))

    # The hidden variable that holds index * scale, or None.
    def offset_of(self, index: Expr, scale: int) -> Identifier | None:
        """For elements of small arrays."""
        if not isinstance(index, Identifier):
            return None
        var = self.cg.current_symtab.lookup(index.name).asm_name()
        return next((lp.offset.variable for lp in self._active if lp.offset is not None and (
            lp.offset.var == var and lp.offset.scale == scale or lp.offset.variable is index)), None)

    # True when a plain index of 1-byte elements should go to X, because an offset stays in Y.
    def use_x(self, index: Expr | None, scale: int) -> bool:
        """Only with -O1 the offset stays in a register."""
        return (self.cg.optimize and scale == 1 and isinstance(index, Identifier) and self.offset_of(index, scale) is None
                and any(lp.offset is not None for lp in self._active))

    # True inside of a loop with any hidden pointer.
    def has_pointers(self) -> bool:
        """location() may know an element without computing its address."""
        return bool(self._active)

    # Operands for the bytes of an element that a pointer with an offset follows, or None.
    def byte_operands(self, loc: Location, size: int, width: int, walking: bool) -> tuple[list[str], tuple[Expr, int] | None] | None:
        """Result: see CodeGen._wide_operand_bytes; bytes behind the element (size) are 0."""
        for lp in reversed(self._active):
            if lp.offset is None or lp.page is None and not walking:
                continue
            parts = self._without_index(loc, lp.var)
            if parts is None or self._key(*parts, lp.var) != lp.key or parts[0][2] != lp.base[2]:
                continue
            off = lp.base[2]
            if lp.page is not None:
                ops = [f"{self.cg._label_plus(cast(str, lp.base[0]), off + 256 * lp.page + k)},{{R}}" for k in range(size)]
            else:
                ops = [f"({self._symbol(lp).asm_name()}),{{R}}"] * size
            return (ops + ["#$00"] * width)[:width], (lp.offset.variable, 1)
        return None

    # A byte reached with an index register only: (index variable, mode, name, offset) or None.
    def _known_location(self, loc: Location, planning: bool = False) -> tuple[Identifier, str, str, int] | None:
        """The high byte of the index is a constant: a BYTE variable, or a wider variable of a loop
        with constant bounds.  Static objects: label,Y; otherwise a zero-page pointer: (p),Y.
        planning: the variables have no places yet, every pointer variable counts as one in zero page."""
        for index, sym in self._counters([index for index, _ in self._summands(loc)]):
            var = sym.asm_name()
            high: int | None = 0
            if sym.type.width > 1:
                high = self._limits[var].high if var in self._limits else None
            if high is None:
                continue
            parts = self._without_index(loc, var)
            if parts is None or parts[1] != 1 or parts[0][3]:
                continue
            label, pointer, off, _ = parts[0]
            if label is not None:
                off += 256 * high
                if label.startswith("$"):
                    label, off = f"${int(label[1:], 16) + off & 0xFFFF:04X}", 0
                elif not self.cg.can_link(label, off):          # (also when i + c passes 2^16, EXPR-5)
                    continue
                return index, "absy", label, off
            name = self.cg._zp_pointer(pointer, planning) if not off and not high else None
            if name is not None:
                return index, "yind", name, 0
        return None

    # ---- Pointers in the code ----------------------------------------------------------

    # Symbol of a hidden variable.
    def _symbol(self, lp: LoopPointer | LoopOffset) -> Symbol:
        """Declared by compiler_pipeline._predeclare_for_loop_temps."""
        return self.cg.current_symtab.lookup(lp.name)

    # Set the pointers of a loop in front of it; returns them for _leave().
    def _enter(self, st, rng: ForRange | None = None) -> list[LoopPointer]:
        """Only those that got a place in zero page; an offset can be anywhere."""
        pointers = [lp for lp in self.plans.get(id(st), []) if lp.page is not None or self._symbol(lp).in_zeropage]
        # an index variable that gets its value only in the loop: then everything is computed again, except the low byte of a pointer to pages
        self._init_pointers([lp for lp in pointers if lp.index.name not in st.unset or lp.scale == 1],
                            lambda lp: (0 if lp.index.name in st.unset else
                                        rng.first if rng is not None and self._is_same_name(st.var, lp.var) else None))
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
        page, position = divmod((value or 0) * offset.scale & 0xFFFF, 256)
        for lp in pages:
            label, pointer, off, terms = lp.base
            cg._gen_address((label, pointer, off + 256 * page, terms), self._symbol(lp).asm_name())
        if value is not None:
            cg.emit(f"\tLDA #${position:02X}")
            cg.emit(f"\tSTA {name}")
            return
        if pages:
            cg.gen_value(ScaledIndex(offset.index, offset.scale), 2)
        else:
            cg.gen_value(offset.index, 1)
            cg._gen_byte_multiply(offset.scale)
        cg.emit(f"\tSTA {name}")
        for lp in pages:
            cg.emit("\tTXA")
            cg.emit("\tCLC")
            cg.emit(f"\tADC {self._symbol(lp).asm_name()}+1")
            cg.emit(f"\tSTA {self._symbol(lp).asm_name()}+1")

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
        cg._gen_address((label, pointer, off, terms), None if add_high else name)
        if add_high:
            cg.emit(f"\tSTA {name}")
            cg.emit("\tTXA")
            cg.emit("\tCLC")
            cg.emit(f"\tADC {lp.var}+1")
            cg.emit(f"\tSTA {name}+1")

    # Operand with the high byte of the base of a page pointer, when no carry can come from below.
    def _high_operand(self, lp: LoopPointer) -> str | None:
        """Then the high byte of the pointer is this + the high byte of the index.  Only for elements of 1 byte."""
        label, pointer, off, terms = lp.base
        if terms:
            return None
        if label is not None:
            return f"#>{self.cg._label_plus(label, off)}"
        if isinstance(pointer, Identifier) and not off:
            sym: Symbol = self.cg.current_symtab.lookup(pointer.name)
            if sym.type.width == 2:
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
            return signed(const, width)
        if len(rest) == 1 and not const and isinstance(rest[0], Identifier):
            step: Symbol = self.cg.current_symtab.lookup(rest[0].name)
            if not step.is_array and step.type.width == 1:
                return rest[0]
        return None

    # Assignment to a variable that a hidden pointer follows; False when there is none.
    def gen_index_assign(self, lhs: Identifier, rhs: Expr) -> bool:
        """Called for every assignment to a plain variable."""
        sym: Symbol = self.cg.current_symtab.lookup(lhs.name)
        pointers = [lp for lp in self._active if lp.var == sym.asm_name()]
        if pointers:
            self._gen_step(lhs, rhs, pointers, sym.type.width)
        return bool(pointers)

    # i = rhs together with the pointers that follow i.
    def _gen_step(self, lhs: Identifier, rhs: Expr, pointers: list[LoopPointer], span: int) -> None:
        """span: how many low bytes of i the step can change."""
        cg = self.cg
        sym: Symbol = cg.current_symtab.lookup(lhs.name)
        wide = sym.type.width > 1
        step = self._step_of(lhs, rhs)
        pages = [lp for lp in pointers if lp.scale == 1]
        later = self._move_scaled(pointers, step)
        if not wide:
            cg._gen_assign(lhs, rhs)
        elif step is None or isinstance(step, int) and abs(step) > 255:
            cg._gen_assign(lhs, rhs)
            for lp in pages:
                self._update_high(lp)
        elif step != 0:
            operand = f"#${abs(step):02X}" if isinstance(step, int) else cg.current_symtab.lookup(step.name).asm_name()
            cg._emit_step(cg.bytes_of(sym.asm_name(), span), operand, isinstance(step, int) and step < 0, [self._symbol(lp).asm_name() for lp in pages])
        self._init_pointers(later, lambda lp: None)

    # Move the pointers and offsets of elements wider than a byte; returns those to be computed again.
    def _move_scaled(self, pointers: list[LoopPointer], step: Step) -> list[LoopPointer]:
        """step: of the index variable, which is not read."""
        later: list[LoopPointer] = []
        for lp in pointers:
            if lp.scale == 1 or lp.offset is not None:
                continue
            if isinstance(step, int):
                self.cg._emit_add_const(self.cg.bytes_of(self._symbol(lp).asm_name(), 2), step * lp.scale)
            else:
                later.append(lp)
        for offset in self._offsets(pointers):
            group = [lp for lp in pointers if lp.offset is offset]
            if isinstance(step, int):
                self._add_to_offset(offset, group, step)
            else:
                later += group
        return later

    # Offset += step * scale; the pointers to the pages follow with the carry.
    def _add_to_offset(self, offset: LoopOffset, pointers: list[LoopPointer], step: int) -> None:
        """The offset is a multiple of the scale: with the step 1 it is 0 after a carry, with the
        step -1 it is 0 before a borrow.  Then the carry is not needed, which lets the optimiser
        do the step in Y.  Beside pointers to pages the distance is less than 256, see _use_offsets()."""
        cg = self.cg
        distance = abs(step) * offset.scale & 0xFF
        if not distance:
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

        if not pages and distance == 2 and not cg.optimize:    # (INY / INY comes from ADC)
            cg.emit(f"\t{'DEC' if down else 'INC'} {name}")
            cg.emit(f"\t{'DEC' if down else 'INC'} {name}")
            return
        if step == -1 and pages:
            cg.emit(f"\tLDA {name}")
            move_pages("BNE")
        cg.emit(f"\tLDA {name}")
        cg.emit("\tSEC" if down else "\tCLC")
        cg.emit(f"\t{'SBC' if down else 'ADC'} #${distance:02X}")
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
        width = sym.type.width
        limit = 1 << 8 * width
        rng = ForRange(self._is_counter(sym) and not cg.writes.may_write(st.var.name, sym, st.body), span=width)
        bounds = [loop_operand(e, cg.current_symtab, width) if e is not None else IntLiteral(1) for e in (st.start, st.end, st.step)]
        start, end, step = (e.value if isinstance(e, IntLiteral) else None for e in bounds)
        if start is not None:
            rng.first = start & limit - 1
        if not rng.untouched or step is None:
            return rng
        rng.step = step
        above = limit               # the body is executed only with i < end, or i > end; a step like -2 can pass 0
        if step > 0 and end is not None:
            above = min(limit, end & 0xFFFFFFFF)
        elif step == -1 and rng.first is not None:
            above = rng.first + 1
        rng.top = above - 1
        if step == 1 and rng.first is not None:
            rng.low = rng.first
        elif step == -1 and end is not None:
            rng.low = end + 1       # (a negative end: the loop never runs)
        if rng.first is None or end is None:
            if step in (1, -1):         # always between the start and the end
                start_value = bounds[0] if rng.first is None else IntLiteral(rng.first)
                rng.span = min(width, max(self._value_bytes(e, width) for e in (start_value, bounds[1])))
                rng.high = 0 if rng.span == 1 else None
            return rng
        passes = -((rng.first - end) // step)       # (end - first) / step, rounded up
        final = rng.first + passes * step
        if passes > 0 and 0 <= final < limit:
            rng.passes, rng.last, rng.final = passes, final - step, final
            rng.low, rng.top = min(rng.first, rng.last), max(rng.first, rng.last)
            rng.span = self._value_bytes(IntLiteral(rng.first ^ final), width)
            if rng.first >> 8 == rng.last >> 8:
                rng.high = rng.last >> 8 & 0xFF
        return rng

    # How many low bytes of the start or end of a FOR loop can be different from 0.
    def _value_bytes(self, e: Expr, width: int) -> int:
        """width: of the loop variable; an expression is computed at least in this width.  A negative number has ones above it."""
        if isinstance(e, IntLiteral):
            return max(1, ((e.value & 0xFFFFFFFF).bit_length() + 7) // 8)
        if isinstance(e, Identifier):
            return self.cg.current_symtab.lookup(e.name).type.width
        return max(width, self.cg.tc_check(e).sem_type.width)

    # True when a BYTE variable of a FOR loop never passes 0 / 255.
    def _cannot_wrap(self, st, var: str, rng: ForRange | None) -> bool:
        """Otherwise a pointer would go on behind the array."""
        if rng is None or not self._is_same_name(st.var, var):
            return False
        return rng.last is not None or rng.step in (1, -1) and self._value_bytes(loop_operand(st.end, self.cg.current_symtab, 1), 1) == 1

    # Bound (END) or step (STEP) of a FOR loop: itself, or its hidden variable, which gets the value here.
    def _gen_operand(self, st: ForStmt, kind: str, expr: Expr, width: int) -> Expr:
        """width: of the loop variable.  compiler_pipeline._predeclare_for_loop_temps() has declared the variable."""
        cg = self.cg
        hidden = [name for name in cg.for_temp_map.get(id(st), ()) if name.startswith(f"{FOR_TEMP}{kind}_")]
        if not hidden:
            return loop_operand(expr, cg.current_symtab, width)
        variable = Identifier(hidden[0])
        cg.gen_assign(variable, expr)
        return variable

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
        sym: Symbol = cg.current_symtab.lookup(st.var.name)
        end_var: Expr = self._gen_operand(st, "END", st.end, sym.type.width)
        step_expr: Expr = self._gen_operand(st, "STEP", st.step, sym.type.width) if st.step is not None else IntLiteral(1)
        step: int | None = step_expr.value if isinstance(step_expr, IntLiteral) else None
        up = step is None or step > 0
        rng = self._for_range(st)
        limits = self._set_limits(st, rng)
        width = sym.type.width
        counter = self._is_counter(sym) and width > 1
        pointers = self._enter(st, rng)

        cond = BinaryExpr(st.var, BinOp.LT if up else BinOp.GT, end_var)
        exit_cond = BinaryExpr(st.var, BinOp.GE if up else BinOp.LE, end_var)
        lbl_body: str = cg.new_label("for_body")
        lbl_cont: str = cg.new_label("for_cont")
        lbl_next: str = cg.new_label("for_next")
        lbl_end: str = cg.new_label("endfor")
        cg.exits.append((lbl_cont, lbl_end))
        # i == end ends the loop when no value is left out and the loop was not entered behind it (a WORD never reaches 70000)
        number: int | None = end_var.value if isinstance(end_var, IntLiteral) else None
        exact = counter and rng.step in (1, -1) and (number is None or 0 <= number < 1 << 8 * width)
        last_value: Expr = end_var
        passes: int | str | None = rng.passes       # how many times the body is executed
        if rng.final is not None:
            exact, last_value = counter, IntLiteral(rng.final)
        elif rng.first is None or number is None or not (rng.first < number if up else rng.first > number >= 0):
            entry = self._entry_test(st.var, rng, end_var) if exact else None
            lbl_first: str = cg.new_label("for_first")      # (the setup of a countdown follows)
            if entry is not None:
                cg._emit_cond_branch(entry, lbl_true=lbl_first, lbl_false=lbl_end)
                cg.emit(f"{lbl_first}:")
                if self._value_bytes(end_var, width) <= width:
                    passes = "end" if up else "i"
            elif exact and width == 4:
                cg._emit_cond_branch(cond, lbl_true=lbl_first, lbl_false=lbl_end)
                cg.emit(f"{lbl_first}:")
            elif width == 1 and self._value_bytes(end_var, width) == 1:
                cg._emit_cond_branch(cond, lbl_true=lbl_first, lbl_false=lbl_end)
                cg.emit(f"{lbl_first}:")
                if rng.step == 1 and rng.first is not None or rng.step == -1 and number is not None:
                    passes = "difference"
            else:
                cg.emit(f"\tJMP {lbl_next}")
                exact = False
        body: int = len(cg.code)
        cg.emit(f"{lbl_body}:")
        cg.gen_body(st.body)
        cg.emit(f"{lbl_cont}:")
        self._limits = limits

        # i += step; a negative constant step as i -= |step|
        next_value = (BinaryExpr(st.var, BinOp.ADD, step_expr) if up
                      else BinaryExpr(st.var, BinOp.SUB, IntLiteral(-cast(int, step))))
        followers = [lp for lp in self._active if lp.var == sym.asm_name()]
        if passes is not None and self._is_free(st, sym, body, lbl_end):
            self._move_scaled(followers, rng.step)
            self._gen_countdown(st, passes, end_var, rng, (before, assigned, body), lbl_body)
        elif rng.step == 1 and rng.final is not None and not rng.final & 0xFF and rng.span < 3:
            self._gen_last_page(sym.asm_name(), followers, rng.high is not None, rng.final, lbl_body)
        else:
            if counter:
                self._gen_step(st.var, next_value, followers, rng.span)
            else:
                cg.gen_assign(st.var, next_value)
            cg.emit(f"{lbl_next}:")
            if exact:
                self._gen_exact_test(sym, last_value, rng.span, lbl_body)
            else:
                cg._emit_loop_test(exit_cond, lbl_true=lbl_end, lbl_false=lbl_body)
        cg.emit(f"{lbl_end}:")
        cg.exits.pop()
        self._leave(pointers)

    # True when the code of a body does not need the variable of its FOR loop.
    def _is_free(self, st: ForStmt, sym: Symbol, body: int, lbl_end: str) -> bool:
        """The variable is untouched.  Nobody else can read it either, see WriteAnalysis.is_private().  There is no BREAK when the value
        is needed behind the loop."""
        cg = self.cg
        if not cg.writes.is_private(st.var.name, sym, st.body):
            return False
        names = [sym.asm_name(), lbl_end] if st.needs_last else [sym.asm_name()]
        wanted = re.compile(rf"(?<![\w$])(?:{'|'.join(map(re.escape, names))})(?![\w$])")
        return not any(wanted.search(line.split(";")[0]) for line in cg.code[body:])

    # Step and test of a FOR loop that counts the remaining passes in its variable.
    def _gen_countdown(self, st: ForStmt, passes: int | str, end_var: Expr, rng: ForRange,
                       places: tuple[int, int, int], lbl_body: str) -> None:
        """DEC i / BNE body [/ DEC i+1 / BNE body …].  Every byte is the number of rounds of the one
        below, i.e. one more than that of the number of passes unless all bytes below are 0.  Behind
        the loop the variable gets the value that it would have, when somebody reads it.
        places: begin and end of `i = start` and the label of the body in the code."""
        cg = self.cg
        before, assigned, body = places
        sym: Symbol = cg.current_symtab.lookup(st.var.name)
        i = sym.asm_name()
        size = rng.span if not isinstance(passes, int) else self._value_bytes(IntLiteral(passes - 1), sym.type.width)
        mark: int = len(cg.code)
        final: Expr = end_var
        if isinstance(passes, int):
            final = IntLiteral(cast(int, rng.final))
            rounds = passes
            for byte in [i, *(f"{i}+{k}" for k in range(1, size))]:
                cg.emit(f"\tLDA #${rounds & 0xFF:02X}")
                cg.emit(f"\tSTA {byte}")
                rounds = rounds + 255 >> 8
        elif passes == "difference":
            end = cast(list, cg._direct_operand(end_var, sym.type.width))[0]
            low, high = (f"#${rng.first:02X}", end) if rng.step == 1 else (end, i)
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
        if st.needs_last:
            cg._gen_assign(st.var, final)
        # the setup belongs in front of the body; i = start is not needed when nothing reads it
        del cg.code[mark:mark + len(setup)]
        cg.code[body:body] = setup
        # (a test at the entry reads it, except `end != 0`, and it is the value behind a loop that does not run)
        if isinstance(passes, int) or passes == "end" and not st.needs_last:
            del cg.code[before:assigned]

    # Short test whether a loop with the step 1 or -1 runs at all, or None.
    def _entry_test(self, var: Identifier, rng: ForRange, end_var: Expr) -> Expr | None:
        """From the constant 0 up to n, or from n down to the constant 0: n != 0."""
        if rng.step == 1:
            return BinaryExpr(end_var, BinOp.NE, IntLiteral(0)) if rng.first == 0 and isinstance(end_var, Identifier) else None
        return BinaryExpr(var, BinOp.NE, IntLiteral(0)) if isinstance(end_var, IntLiteral) and end_var.value == 0 else None

    # i != end → body, else continue; the low byte first, because it is mostly different.
    def _gen_exact_test(self, sym: Symbol, end: Expr, span: int, lbl_body: str) -> None:
        """span: the bytes above are the same.  When the end is wider than the variable, its other
        bytes have to be 0."""
        if isinstance(end, IntLiteral):
            ends = [f"#${end.value >> 8 * k & 0xFF:02X}" for k in range(span)]
        else:
            name = self.cg.current_symtab.lookup(cast(Identifier, end).name).asm_name()
            used = self._value_bytes(end, sym.type.width)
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
        (dce.py has removed the loops with a condition that is always false)
        """
        cg = self.cg
        cond: Expr = self._folded(st.cond)
        pointers = self._enter(st)
        lbl_test: str = cg.new_label("while")
        lbl_end: str = cg.new_label("endwhile")
        lbl_body: str = cg.new_label("while_body")
        cg.exits.append((lbl_test, lbl_end))
        if not isinstance(cond, IntLiteral):
            cg.emit(f"\tJMP {lbl_test}")
        cg.emit(f"{lbl_body}:")
        cg.gen_body(st.body)
        cg.emit(f"{lbl_test}:")
        if isinstance(cond, IntLiteral):
            cg.emit(f"\tJMP {lbl_body}")
        else:
            cg._emit_loop_test(UnaryExpr(UnOp.NOT, cond), lbl_true=lbl_end, lbl_false=lbl_body)
        cg.emit(f"{lbl_end}:")
        cg.exits.pop()
        self._leave(pointers)

    # Generate a REPEAT … UNTIL loop.
    def gen_repeat(self, st: RepeatUntilStmt) -> None:
        """Ends when the condition holds; continue goes to the condition."""
        cg = self.cg
        pointers = self._enter(st)
        lbl_start: str = cg.new_label("repeat")
        lbl_cond: str = cg.new_label("repeat_cond")
        lbl_end: str = cg.new_label("endrepeat")
        cg.exits.append((lbl_cond, lbl_end))
        cg.emit(f"{lbl_start}:")
        cg.gen_body(st.body)
        cg.emit(f"{lbl_cond}:")
        cond: Expr = self._folded(st.cond)
        if not isinstance(cond, IntLiteral):
            cg._emit_loop_test(cond, lbl_true=lbl_end, lbl_false=lbl_start)
        elif not const_is_true(cond):
            cg.emit(f"\tJMP {lbl_start}")
        cg.emit(f"{lbl_end}:")
        cg.exits.pop()
        self._leave(pointers)
