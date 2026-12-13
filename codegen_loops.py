
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""codegen_loops.py — FOR / WHILE / REPEAT loops and the hidden pointers of arrays in them.

Hidden pointers ("loop pointers").  The address of big[i] with a WORD index needs a 16-bit
addition.  In a loop it is enough to do it once and to keep the address in step with i:

    elements of 1 byte:  p = address of big[0] + (high byte of i) * 256.  The access is
                         LDY i / LDA (p),Y and p changes only together with the high byte of i.
    wider elements:      p = address of big[i].  Every i += k is followed by p += k * size.

plan() finds the accesses before the variables get their addresses (the pointers are local
variables of the routine); location() replaces the address computation; gen_index_assign() is
the only place that changes an index variable while a pointer follows it.

A pointer is used only when the loop cannot change the rest of the address and when every
write of the index variable in the loop is visible: a plain assignment, no call, store through a
pointer or ASM block that could reach it.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterator, cast

from ast_nodes import (
    AsmBlock, AssignStmt, BinaryExpr, BinOp, CallExpr, CallStmt, DerefExpr, Expr, FieldAccess,
    ForStmt, Identifier, IfStmt, IntLiteral, RepeatUntilStmt, ReturnStmt, SubscriptExpr,
    SwitchStmt, UnaryExpr, UnOp, WhileStmt,
)
from ast_walker import expr_key, stmt_bodies, walk_stmt
from constfold import const_is_true, const_value, fold_expr
from constsubst import subst_const
from errors import SemanticError
from sema import const_literal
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
_PASSES = 8             # of a loop with unknown bounds
_MAX_POINTERS = 4       # in one loop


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


@dataclass
class ForRange:
    """Values of the variable of a FOR loop."""
    untouched: bool                 # the body does not change it
    first: int | None = None        # constant start
    step: int | None = None         # constant step; the following ones only with constant bounds:
    end: int | None = None
    last: int | None = None         # in the last pass
    high: int | None = None         # the high byte when it is the same in all passes
    same_high: bool = False         # ... and behind the loop


@dataclass
class _Access:
    """One access to memory in a loop."""
    loc: Location
    width: int                      # 0: the address itself is needed
    weight: float                   # how many times per pass


class LoopCodegen:
    """Loops of one program; `cg` does everything that has nothing to do with loops."""

    def __init__(self, cg: 'CodeGen') -> None:
        self.cg = cg
        self.plans: dict[int, list[LoopPointer]] = {}       # id(loop statement) → pointers
        self._active: list[LoopPointer] = []                # of the loops around the current place
        self._high: dict[str, int] = {}                     # index variable → its constant high byte

    # ---- Planning ----------------------------------------------------------------------

    # Find the pointers for all loops of a routine; yields (loop statement, pointer).
    def plan(self, routine) -> Iterator[tuple[object, LoopPointer]]:
        """The caller gives every pointer its variable."""
        cg = self.cg
        saved = cg.current_symtab, cg.tc.symtab
        cg.current_symtab = cg.tc.symtab = routine.symtab
        cg.writes.enter(routine)
        try:
            found: list[tuple[object, LoopPointer]] = []
            self._plan_block(routine.ast.body, [], found)
        finally:
            cg.current_symtab, cg.tc.symtab = saved
        return iter(found)

    # Loops in a statement list, the outermost ones first.
    def _plan_block(self, stmts: list, outer: list[LoopPointer], found: list) -> None:
        """outer: pointers of the loops around."""
        for st in stmts:
            pointers = self._plan_loop(st, outer) if isinstance(st, LOOPS) else []
            if pointers:
                self.plans[id(st)] = pointers
                found += [(st, lp) for lp in pointers]
            for body in stmt_bodies(st):
                self._plan_block(body, outer + pointers, found)

    # Pointers worth using in one loop.
    def _plan_loop(self, st, outer: list[LoopPointer]) -> list[LoopPointer]:
        """The accesses are grouped by the address without the index variable."""
        has_asm: list = []
        walk_stmt(st, on_asm=has_asm.append)
        if has_asm:
            return []
        rng = self._for_range(st) if isinstance(st, ForStmt) else None
        passes: float = _PASSES
        if rng is not None and rng.first is not None and rng.last is not None and rng.step:
            passes = (rng.last - rng.first) // rng.step + 1
        groups: dict[tuple, LoopPointer] = {}
        writes: dict[str, list[tuple[float, Step]] | None] = {}
        for acc in self._accesses(st):
            for index, sym in self._index_variables(acc.loc):
                var = sym.asm_name()
                parts = self._without_index(acc.loc, var)
                if parts is None or not self._stable_base(parts[0], st):
                    continue
                base, scale = parts
                if scale == 1 and (acc.width != 1 or self._known_location(acc.loc, 1, rng, st) is not None):
                    continue
                moves: list[tuple[float, Step]] | None = []     # (the high byte of a BYTE index is always 0)
                if scale > 1 or sym.type.width == 2:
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
                lp.gain += acc.weight * ((_GAIN_BYTE if scale == 1 else _GAIN_WIDE) + 10 * len(base[3]))
                break
        pointers: list[LoopPointer] = []
        for lp in groups.values():
            if any(lp.key == o.key and o.base[2] <= lp.base[2] and lp.base[2] + lp.top <= o.base[2] + 256 for o in outer):
                continue
            lp.gain = lp.gain * passes - _COST_INIT
            if lp.gain > 0:
                pointers.append(lp)
        pointers.sort(key=lambda lp: -lp.gain)
        return pointers[:_MAX_POINTERS]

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
                yield _Access(acc.loc, acc.width, acc.weight * weight * 4)

    # Accesses in a call.
    def _in_call(self, name: str, args: list, weight: float) -> Iterator[_Access]:
        """PEEK and POKE have an address as the first argument."""
        for k, arg in enumerate(args):
            if arg is None:
                continue
            e = self._folded(arg)
            if k == 0 and name.upper() in ('PEEK', 'POKE'):
                yield _Access(self._raw(e), 1, weight)
            yield from self._in_expr(e, weight)

    # Accesses in an expression.
    def _in_expr(self, e: Expr, weight: float, address: bool = False) -> Iterator[_Access]:
        """address: operand of @, only its address is computed."""
        cg = self.cg
        if isinstance(e, (SubscriptExpr, FieldAccess, DerefExpr)):
            try:
                loc: Location = cg._analyse_location(e)
                width = 0 if address else cg.tc_check(e, read_check_enabled=False).sem_type.width
                if not address and (cg._is_volatile_data_access(e) or self._is_hardware(e)):
                    width = -1
                elif cg._small_element_access(e) is not None:
                    width = -1
            except (SemanticError, KeyError):
                return
            if width >= 0 and (loc[3] or loc[1] is not None):
                yield _Access(loc, width, weight)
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
                elif isinstance(e, Identifier):
                    sym: Symbol = self.cg.current_symtab.lookup(e.name)
                    if self._is_counter(sym):
                        yield e, sym

    # True for a variable that can be an index.
    @staticmethod
    def _is_counter(sym: Symbol) -> bool:
        """BYTE or WORD, changed only by the program."""
        return (sym.type.base in ('BYTE', 'WORD') and not sym.type.is_pointer and not sym.is_array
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
    def _split(self, e: Expr, var: str) -> tuple[int, int, list[Expr]]:
        """16-bit arithmetic; a sum with a pointer to something wider than a byte is not touched."""
        cg = self.cg
        try:
            lit = const_literal(e, cg.current_symtab, cg.struct_registry)
            return 0, const_value(lit, 2), []
        except Exception:
            pass
        if isinstance(e, Identifier) and cg.current_symtab.lookup(e.name).asm_name() == var:
            return 1, 0, []
        if isinstance(e, BinaryExpr) and e.op in (BinOp.ADD, BinOp.SUB):
            types = [cg.tc_check(x).sem_type for x in (e.left, e.right)]
            if all(not t.is_pointer or t.pointee_size == 1 for t in types):
                (n1, c1, r1), (n2, c2, r2) = self._split(e.left, var), self._split(e.right, var)
                if e.op == BinOp.ADD:
                    return n1 + n2, c1 + c2, r1 + r2
                if not n2 and not r2:
                    return n1, c1 - c2, r1
        return 0, 0, [e]

    # A location without the index variable: (base, scale of the variable), or None.
    def _without_index(self, loc: Location, var: str) -> tuple[Location, int] | None:
        """The variable must be there exactly once, and the rest must have the same value when it
        is computed alone (BYTE arithmetic is wider inside of the whole index)."""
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
            for e in others:
                t = self.cg.tc_check(e).sem_type
                if not t.is_pointer and (t.width > 2 or t.width == 1 and not isinstance(e, Identifier)):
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
    def location(self, loc: Location, width: int) -> tuple[str, str, int] | None:
        """Result: see CodeGen._gen_location.  Emits only the load of Y."""
        if not loc[3]:
            return None
        known = self._known_location(loc, width)
        if known is not None:
            index, mode, name, off = known
            self.cg._emit_index_to_reg(index, 1, "Y")
            return mode, name, off
        for lp in reversed(self._active):
            parts = self._without_index(loc, lp.var)
            if parts is None or self._key(*parts, lp.var) != lp.key:
                continue
            name = self._symbol(lp).asm_name()
            if lp.scale == 1 and width == 1:
                self.cg._emit_index_to_reg(lp.index, 1, "Y")
                return "yind", name, 0
            off = parts[0][2] - lp.base[2]
            if lp.scale > 1 and 0 <= off <= 256 - max(width, 1):
                return "ptr", name, off
        return None

    # The same for the address of a PEEK / POKE.
    def raw_location(self, addr: Expr) -> tuple[str, str, int] | None:
        """addr is computed in 16 bits."""
        return self.location(self._raw(addr), 1)

    # A byte reached with an index register only: (index variable, mode, name, offset) or None.
    def _known_location(self, loc: Location, width: int, rng: ForRange | None = None, st=None) -> tuple[Identifier, str, str, int] | None:
        """The high byte of the index is a constant: a BYTE variable, or a WORD variable of a loop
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
    def _symbol(self, lp: LoopPointer) -> Symbol:
        """Declared by compiler_pipeline._predeclare_for_loop_temps."""
        return self.cg.current_symtab.lookup(lp.name)

    # Set the pointers of a loop in front of it; returns them for _leave().
    def _enter(self, st, rng: ForRange | None = None) -> list[LoopPointer]:
        """Only those that got a place in zero page."""
        pointers = [lp for lp in self.plans.get(id(st), []) if self._symbol(lp).in_zeropage]
        for lp in pointers:
            first = rng.first if rng is not None and self._is_same(lp.index, self.cg.current_symtab.lookup(st.var.name)) else None
            self._init_pointer(lp, first)
        self._active += pointers
        return pointers

    # The loop is finished.
    def _leave(self, pointers: list[LoopPointer]) -> None:
        """The pointers belong to the innermost loop."""
        if pointers:
            del self._active[-len(pointers):]

    # Compute a pointer from its base and the value of the index variable.
    def _init_pointer(self, lp: LoopPointer, value: int | None = None) -> None:
        """value: of the index variable when it is known."""
        cg = self.cg
        name = self._symbol(lp).asm_name()
        label, pointer, off, terms = lp.base
        add_high = False
        if lp.scale > 1:
            if value is not None:
                off += value * lp.scale
            else:
                terms = terms + [(lp.index, lp.scale)]
        elif cg.current_symtab.lookup(lp.index.name).type.width == 2:
            if value is not None:
                off += value & 0xFF00
            else:
                add_high = True
        mode, place, rest = cg._gen_location_at((label, pointer, off, terms), 2)
        if mode == "abs":
            address = cg._label_plus(place, rest)
            cg.emit(f"\tLDA #<{address}")
            cg.emit(f"\tSTA {name}")
            if add_high:
                cg.emit(f"\tLDA {lp.var}+1")
                cg.emit("\tCLC")
                cg.emit(f"\tADC #>{address}")
            else:
                cg.emit(f"\tLDA #>{address}")
            cg.emit(f"\tSTA {name}+1")
            return
        cg._emit_address_ax(mode, place, rest)
        cg.emit(f"\tSTA {name}")
        if add_high:
            cg.emit("\tTXA")
            cg.emit("\tCLC")
            cg.emit(f"\tADC {lp.var}+1")
            cg.emit(f"\tSTA {name}+1")
        else:
            cg.emit(f"\tSTX {name}+1")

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
        """The constants are -32768..32767."""
        sym: Symbol = self.cg.current_symtab.lookup(lhs.name)
        if not self._is_counter(sym):
            return None
        count, const, rest = self._split(self._folded(rhs), sym.asm_name())
        if count != 1:
            return None
        if not rest:
            k = const & 0xFFFF
            return k - 0x10000 if k & 0x8000 else k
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
    def _gen_step(self, lhs: Identifier, rhs: Expr, pointers: list[LoopPointer], carry: bool = True) -> None:
        """carry: False when the step certainly does not change the high byte of i."""
        cg = self.cg
        sym: Symbol = cg.current_symtab.lookup(lhs.name)
        wide = sym.type.width == 2
        step = self._step_of(lhs, rhs)
        pages = [self._symbol(lp).asm_name() for lp in pointers if lp.scale == 1 and wide]
        later: list[LoopPointer] = []
        for lp in pointers:
            if lp.scale > 1 and isinstance(step, int):
                self._add_to_pointer(self._symbol(lp).asm_name(), step * lp.scale)
            elif lp.scale > 1:
                later.append(lp)
        if not wide or step is None or isinstance(step, int) and abs(step) > 255:
            cg._gen_assign(lhs, rhs)
            for lp in pointers:
                if lp.scale == 1 and wide:
                    self._update_high(lp)
        elif step != 0:
            self._gen_word_step(sym.asm_name(), step, pages, carry)
        for lp in later:
            self._init_pointer(lp)

    # WORD variable += step; the high bytes of `pages` change together with that of the variable.
    def _gen_word_step(self, var: str, step: int | Identifier, pages: list[str], carry: bool) -> None:
        """A constant step is -255..255."""
        cg = self.cg
        down = isinstance(step, int) and step < 0
        op = "DEC" if down else "INC"
        done = cg.new_label("INC_WORD")
        if step == 1:
            cg.emit(f"\tINC {var}")
            branch = "BNE"
        elif step == -1:
            if carry:
                cg.emit(f"\tLDA {var}")
            branch = "BNE"
        else:
            operand = f"#${abs(step):02X}" if isinstance(step, int) else cg.current_symtab.lookup(step.name).asm_name()
            cg.emit(f"\tLDA {var}")
            cg.emit("\tSEC" if down else "\tCLC")
            cg.emit(f"\t{'SBC' if down else 'ADC'} {operand}")
            cg.emit(f"\tSTA {var}")
            branch = "BCS" if down else "BCC"
        if carry:
            cg.emit(f"\t{branch} {done}")
            for name in [var, *pages]:
                cg.emit(f"\t{op} {name}+1")
            cg.emit(f"{done}:")
        if step == -1:
            cg.emit(f"\tDEC {var}")

    # p += constant.
    def _add_to_pointer(self, name: str, n: int) -> None:
        """A negative number is subtracted."""
        cg = self.cg
        op, flag, skip, change = ("ADC", "CLC", "BCC", "INC") if n >= 0 else ("SBC", "SEC", "BCS", "DEC")
        low, high = abs(n) & 0xFF, abs(n) >> 8 & 0xFF
        if low:
            cg.emit(f"\tLDA {name}")
            cg.emit(f"\t{flag}")
            cg.emit(f"\t{op} #${low:02X}")
            cg.emit(f"\tSTA {name}")
        if low and not high:
            done = cg.new_label("INC_WORD")
            cg.emit(f"\t{skip} {done}")
            cg.emit(f"\t{change} {name}+1")
            cg.emit(f"{done}:")
        elif high:
            cg.emit(f"\tLDA {name}+1")
            if not low:
                cg.emit(f"\t{flag}")
            cg.emit(f"\t{op} #${high:02X}")
            cg.emit(f"\tSTA {name}+1")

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
        rng = ForRange(not cg.writes.may_write(st.var.name, sym, st.body))
        symtab = cast(SymbolTable, cg.current_symtab)
        bounds = [cg.for_loop_operand(e, symtab, sym.type.width) if e is not None else IntLiteral(1)
                  for e in (st.start, st.end, st.step)]
        start, end, step = (e.value if isinstance(e, IntLiteral) else None for e in bounds)
        if start is not None and 0 <= start < limit:
            rng.first = start
        if not rng.untouched or not step or not -limit < step < limit:
            return rng
        rng.step = step
        if rng.first is None or end is None or not 0 <= end < limit:
            # between 0 and a BYTE value
            values = (bounds[1], rng.first) if step == 1 else (st.start, end) if step == -1 else (None, None)
            if self._is_byte_variable(values[0]) and values[1] is not None and 0 <= values[1] < 256:
                rng.high, rng.same_high = 0, True
            return rng
        if rng.first < end if step > 0 else rng.first > end:
            last = rng.first + (abs(end - rng.first) - 1) // abs(step) * step
            if 0 <= last + step < limit:
                rng.end, rng.last = end, last
                if rng.first >> 8 == last >> 8:
                    rng.high, rng.same_high = last >> 8, last >> 8 == last + step >> 8
        return rng

    # True for a plain BYTE variable.
    def _is_byte_variable(self, e: Expr | None) -> bool:
        """Its value is less than 256 in every context."""
        if not isinstance(e, Identifier):
            return False
        t = self.cg.tc_check(e).sem_type
        return t.width == 1 and not t.is_pointer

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
                  [entry: i < end, else → endfor]  (omitted when it surely holds; a WORD /
                                                    LONG test is not duplicated: JMP next)
        body:     ...
        cont:     i += step                        (continue lands here: step, then test)
        next:     i >= end → endfor, else → body   (one backward branch per iteration)
        endfor:
        """
        cg = self.cg
        cg.gen_assign(st.var, st.start)
        end_var: Expr = cg._for_end_operand(st)         # constant, plain variable, or a temp set once
        step_expr: Expr = cg._for_step_operand(st)
        step: int | None = step_expr.value if isinstance(step_expr, IntLiteral) else None
        up = step is None or step > 0
        rng = self._for_range(st)
        sym: Symbol = cg.current_symtab.lookup(st.var.name)
        counter = self._is_counter(sym) and sym.type.width == 2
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
        exact = counter and rng.untouched and step in (1, -1) and self._is_word_operand(end_var)
        if not cg._for_enters_once(st, end_var, up):
            entry = self._entry_test(st, end_var, up) if exact else None
            if entry is not None:
                cg._emit_cond_branch(entry, lbl_true=lbl_body, lbl_false=lbl_end)
            elif cg._for_test_is_8bit(st.var, end_var):
                cg._emit_cond_branch(cond, lbl_true=lbl_body, lbl_false=lbl_end)
            else:
                cg.emit(f"\tJMP {lbl_next}")
                exact = False
        cg.emit(f"{lbl_body}:")
        high = rng.high if counter else None
        if high is not None:
            self._high[sym.asm_name()] = high
        for s in st.body:
            cg.gen_stmt(s)
        cg.emit(f"{lbl_cont}:")
        if high is not None:
            del self._high[sym.asm_name()]

        # i += step; a negative constant step as i -= |step|
        next_value = (BinaryExpr(st.var, BinOp.ADD, step_expr) if up
                      else BinaryExpr(st.var, BinOp.SUB, IntLiteral(-cast(int, step))))
        same_high = counter and rng.same_high
        followers = [lp for lp in self._active if lp.var == sym.asm_name()]
        if exact and step == 1 and rng.end is not None and not rng.end & 0xFF:
            self._gen_last_page(sym.asm_name(), followers, high is not None, rng.end, lbl_body)
        else:
            if counter or followers:
                self._gen_step(st.var, next_value, followers, carry=not same_high)
            else:
                cg.gen_assign(st.var, next_value)
            cg.emit(f"{lbl_next}:")
            if exact:
                self._gen_exact_test(sym.asm_name(), end_var, not same_high, lbl_body, lbl_end)
            else:
                cg._emit_cond_branch(exit_cond, lbl_true=lbl_end, lbl_false=lbl_body)
        cg.emit(f"{lbl_end}:")
        cg.break_stack.pop()
        cg.loop_stack.pop()
        self._leave(pointers)

    # True for a constant or a variable with at most 16 bits.
    def _is_word_operand(self, e: Expr) -> bool:
        """The end of a FOR loop."""
        if isinstance(e, IntLiteral):
            return 0 <= e.value <= 0xFFFF
        return isinstance(e, Identifier) and self.cg.tc_check(e).sem_type.width <= 2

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
    def _gen_exact_test(self, var: str, end_var: Expr, with_high: bool, lbl_body: str, lbl_end: str) -> None:
        """with_high: False when the high bytes are known to be the same."""
        cg = self.cg
        if isinstance(end_var, IntLiteral):
            ends = [f"#${end_var.value >> 8 * k & 0xFF:02X}" for k in (0, 1)]
        else:
            sym: Symbol = cg.current_symtab.lookup(cast(Identifier, end_var).name)
            ends = [sym.asm_name(), f"{sym.asm_name()}+1" if sym.type.width == 2 else "#$00"]
        self._gen_byte_test(var, ends[0], lbl_body)
        if with_high:
            self._gen_byte_test(f"{var}+1", ends[1], lbl_body, "X")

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
        for lp in pointers:
            if lp.scale > 1:
                self._add_to_pointer(self._symbol(lp).asm_name(), lp.scale)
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
            self._gen_byte_test(f"{var}+1", f"#${end >> 8:02X}", lbl_body, "X")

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
            cg._emit_cond_branch(UnaryExpr(UnOp.NOT, cond), lbl_true=lbl_end, lbl_false=lbl_body)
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
            cg._emit_cond_branch(cond, lbl_true=lbl_end, lbl_false=lbl_start)
        elif not const_is_true(cond):
            cg.emit(f"\tJMP {lbl_start}")
        cg.emit(f"{lbl_end}:")
        cg.loop_stack.pop()
        cg.break_stack.pop()
        self._leave(pointers)
