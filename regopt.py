# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""regopt.py — register / flag / memory value tracking pass for ZAP compiler output (-O1).

One generic pass instead of many local peephole patterns.  The code is split into
segments: maximal runs of instructions between barriers (labels, ASM blocks,
directives).  Conditional branches do not end a segment — the fall-through path keeps
the state.  What is known at the beginning of a segment, what a called routine does and
everything about loops comes from asm_flow.py.  Inside a segment the pass computes

  * forward:  value numbers held by A/X/Y, memory cells, the stack, N/Z and C;
  * backward: liveness of A/X/Y/N/Z/C/V and of memory cells (from a global analysis at
              the segment end and at branches);

and applies, one at a time and re-analysing after every change, until nothing changes:

  * redundant load (register already holds the value — numeric or symbolic immediate,
    memory cell, indirect read) → removed;
  * load of a value another register holds → transfer (TAX/TAY/TXA/TYA);
  * redundant transfer → removed;
  * LDA m / … / TAY → LDY m, when A is not needed otherwise (_load_where_needed);
  * operand with a known value (CMP m, ADC m, AND m …) → immediate; known result → load of it;
  * dead register-only instruction (no live result, no side effect) → removed;
  * load that only re-creates N/Z already valid → removed;
  * CMP/CPX/CPY #0 whose N/Z already reflect the register → removed;
  * CMP n → CPX n / CPY n when X or Y holds the same value and A is not needed behind it;
  * redundant CLC/SEC → removed;
  * store of the value the cell already holds, or store overwritten before any read
    → removed (any non-volatile variable; memory is live at JSR / RTS / indirect access);
  * STA of a known zero → STZ (65C02) or STX/STY of a register holding zero (6502);
  * INC m / LDY m when Y holds m → INY / STY m.

Safety rules: only values that are live at a label are used behind it; VOLATILE, PORT and
fixed-address memory is never tracked (`volatile_labels`) — variables shared with an
interrupt handler must be declared VOLATILE; ASM blocks are opaque.

Usage (compiler_pipeline.py, -O1 only):
    cg.code = optimize_registers(cg.code, is_65c02=cg.is_65c02, procedures=labels of procedures,
                                 volatile_labels=cg.volatile_labels | cg.port_labels | cg.fixed_address_labels)
"""

from __future__ import annotations

import bisect
import re
from typing import cast

from asm_flow import AsmBlock, Code, Facts, Flow, LoopPass, Routine, Routines, effects, needed_before, stores_only
from asm_model import (ALL, BRANCH_FLAG, FLAGS, NZ, STORE_OPS, VOLATILE_MARK, Ins, Resolver, imm_value, is_imm, mem_rw,
                       use_def)

# The only way into the decimal mode (an ASM block), for which ADC and SBC are not computed here
_SED_RE = re.compile(r'\s*(?:@?\w+:)?\s*SED\b', re.IGNORECASE)
# Instructions that compute a new value of A, X or Y from the old one
_CHANGES: frozenset[str] = frozenset({'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'INA', 'DEA', 'INX', 'DEX', 'INY', 'DEY'})
_ON_A: frozenset[str] = frozenset({'ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC'})      # ... when they have no operand
# Instructions that read a value, apart from the loads
_VALUE_OPS: frozenset[str] = frozenset({'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP', 'CPX', 'CPY'})
# 65C02 instructions with the (zp) addressing mode
_IND_OPS: frozenset[str] = frozenset({'LDA', 'STA', 'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP'})
# Instructions whose only effects are register / flag results (removable when dead).
_PURE_REG_OPS: frozenset[str] = frozenset({
    'LDA', 'LDX', 'LDY', 'TAX', 'TAY', 'TXA', 'TYA', 'TSX', 'ADC', 'SBC', 'AND', 'ORA', 'EOR',
    'CMP', 'CPX', 'CPY', 'BIT', 'INX', 'DEX', 'INY', 'DEY', 'INA', 'DEA', 'CLC', 'SEC', 'CLV'})


class _State:
    """Forward abstract state: value numbers of registers, memory cells and stack."""
    __slots__ = ('reg', 'mem', 'stack', 'nz', 'c')

    def __init__(self) -> None:
        self.reg: dict[str, tuple] = {}
        self.mem: dict[tuple, tuple] = {}
        self.stack: tuple = ()
        self.nz: tuple | None = None
        self.c: int | None = None

    # Shallow copy (values are immutable tuples).
    def copy(self) -> '_State':
        """Return an independent copy."""
        s = _State()
        s.reg, s.mem, s.stack, s.nz, s.c = dict(self.reg), dict(self.mem), self.stack, self.nz, self.c
        return s


class _Segment:
    """Instructions of one segment plus forward/backward analysis results."""

    def __init__(self, ins: list[Ins], first: int, taken: frozenset[str], decimal: bool) -> None:
        self.ins = ins
        self.decimal = decimal             # the program uses the decimal mode of ADC and SBC
        self.taken = taken                 # variables that can be reached through a pointer
        self.first = first                 # node index of the first instruction
        self.entry = _State()              # what is known at the beginning
        self.st_in: list[_State] = []
        # liveness at the entry of the code that follows the segment
        self.pos = 0                       # where the search for a rewrite continues
        self.tail_lo: frozenset[str] = ALL
        self.tail_mem: tuple[bool, frozenset] = (True, frozenset())

    # Pseudo memory key of an indirect access: (pointer, Y value).
    @staticmethod
    def _ind_key(ins: Ins, st: _State) -> tuple | None:
        """Only (zp) and (zp),Y with a known Y."""
        if ins.mode not in ('ind', 'indy') or ins.key is None or ins.volatile:
            return None
        yv = ('imm', 0) if ins.mode == 'ind' else st.reg.get('Y')
        if yv is None:
            return None
        return ('*ind', ins.key, yv)

    # Value number an instruction reads from its operand (may record a fresh cell value).
    def _src_value(self, ins: Ins, st: _State, fresh) -> tuple:
        """Immediate, direct or indirect memory value; fresh value otherwise."""
        if ins.mode == 'imm':
            return imm_value(ins.operand or '#0')
        key = ins.key if (ins.mode == 'abs' and ins.key is not None and not ins.volatile) else self._ind_key(ins, st)
        if key is not None:
            v = st.mem.get(key)
            if v is None:
                v = fresh('m')
                st.mem[key] = v
            return v
        return fresh('m')

    # Known value of the operand without changing the state (None if unknown).
    def known_src_value(self, ins: Ins, st: _State) -> tuple | None:
        """Used by the rewrite rules."""
        if ins.mode == 'imm':
            return imm_value(ins.operand or '#0')
        if ins.volatile:
            return None
        if ins.mode == 'abs' and ins.key is not None:
            return st.mem.get(ins.key)
        key = self._ind_key(ins, st)
        return st.mem.get(key) if key is not None else None

    # Apply one instruction to a copy of the state.
    def _transfer(self, ins: Ins, st_in: _State) -> _State:
        """Value numbering with simple constant folding."""
        st = st_in.copy()
        op, mode = ins.op, ins.mode

        def fresh(tag: str = 'v') -> tuple:
            return ('v', ins.uid, tag)

        def reg_val(r: str) -> tuple:
            v = st.reg.get(r)
            if v is None:
                v = fresh('r' + r)
                st.reg[r] = v
            return v

        def store(v: tuple) -> None:
            # values read through a pointer: not changed by a store into a variable that no
            # pointer can reach, unless it is the pointer itself
            kept = None if ins.base in self.taken else ins.base
            st.mem = {k: x for k, x in st.mem.items() if k[0] != '*ind' or kept is not None and k[1][0] != kept}
            if ins.volatile:
                if mode in ('ind', 'indx', 'indy'):
                    st.mem = {k: x for k, x in st.mem.items() if k[0] != '*ind' and k[0] not in self.taken}
                return
            if mode == 'abs' and ins.key is not None:
                st.mem[ins.key] = v
            elif mode in ('absx', 'absy') and ins.base is not None:
                st.mem = {k: x for k, x in st.mem.items() if k[0] != ins.base}
            else:
                ik = self._ind_key(ins, st_in)
                st.mem = {k: x for k, x in st.mem.items() if k[0] != '*ind' and k[0] not in self.taken}
                if ik is not None:
                    st.mem[ik] = v

        if op in ('LDA', 'LDX', 'LDY'):
            v = self._src_value(ins, st, fresh)
            st.reg[op[2]] = v
            st.nz = v
        elif op in ('STA', 'STX', 'STY'):
            store(reg_val(op[2]))
        elif op == 'STZ':
            store(('imm', 0))
        elif op in ('TAX', 'TAY', 'TXA', 'TYA'):
            v = reg_val(op[1])
            st.reg[op[2]] = v
            st.nz = v
        elif op == 'TSX':
            st.reg['X'] = fresh()
            st.nz = st.reg['X']
        elif op == 'TXS':
            st.stack = ()
        elif op in ('INX', 'DEX', 'INY', 'DEY', 'INA', 'DEA') or (op in ('INC', 'DEC') and mode in ('imp', 'acc')):
            r = 'A' if op in ('INC', 'DEC', 'INA', 'DEA') else op[2]
            cur = st.reg.get(r)
            delta = 1 if op.startswith('IN') else -1
            v = ('imm', (cur[1] + delta) & 0xFF) if is_imm(cur) else fresh()
            st.reg[r] = v
            st.nz = v
        elif op in ('INC', 'DEC', 'ASL', 'LSR', 'ROL', 'ROR', 'TRB', 'TSB') and mode not in ('imp', 'acc'):
            # memory read-modify-write
            cur = st.mem.get(ins.key) if (mode == 'abs' and ins.key is not None and not ins.volatile) else None
            nv = None
            if op in ('INC', 'DEC') and is_imm(cur):
                nv = ('imm', (cur[1] + (1 if op == 'INC' else -1)) & 0xFF)
            if op in ('ASL', 'LSR', 'ROL', 'ROR'):
                nv, st.c = self._shift(op, cur, st.c)
            nv = nv or fresh()
            store(nv)
            st.nz = nv if op not in ('TRB', 'TSB') else fresh('z')
        elif op in ('ASL', 'LSR', 'ROL', 'ROR'):
            nv, st.c = self._shift(op, st.reg.get('A'), st.c)
            st.reg['A'] = st.nz = nv or fresh()
        elif op in ('AND', 'ORA', 'EOR'):
            a = st.reg.get('A')
            b = self._src_value(ins, st, fresh)
            v = None
            zero = ('imm', 0)
            if is_imm(a) and is_imm(b):
                x, y = a[1], b[1]
                v = ('imm', (x & y) if op == 'AND' else (x | y) if op == 'ORA' else (x ^ y))
            elif op == 'AND' and zero in (a, b):
                v = zero
            elif b == (zero if op != 'AND' else ('imm', 0xFF)):
                v = a
            elif a == zero:
                v = b
            st.reg['A'] = v or fresh()
            st.nz = st.reg['A']
        elif op in ('ADC', 'SBC'):
            a = st.reg.get('A')
            b = self._src_value(ins, st, fresh)
            nv, st.c = (None, None) if self.decimal else self._sum(op, a, b, st.c)
            st.reg['A'] = st.nz = nv or fresh()
        elif op in ('CMP', 'CPX', 'CPY'):
            r = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]
            a = st.reg.get(r)
            b = self._src_value(ins, st, fresh)
            if mode == 'imm' and b == ('imm', 0):
                st.nz = a if a is not None else fresh('cmp')
                st.c = 1
            else:
                known = is_imm(a) and is_imm(b)         # the flags are those of the difference
                st.nz = ('imm', cast(tuple, a)[1] - cast(tuple, b)[1] & 0xFF) if known else fresh('cmp')
                st.c = int(cast(tuple, a)[1] >= cast(tuple, b)[1]) if known else None
        elif op == 'BIT':
            st.nz = fresh('bit')
        elif op == 'CLC':
            st.c = 0
        elif op == 'SEC':
            st.c = 1
        elif op in ('PHA', 'PHX', 'PHY'):
            st.stack = st.stack + (reg_val('A' if op == 'PHA' else op[2]),)
        elif op == 'PHP':
            st.stack = st.stack + (fresh('p'),)
        elif op in ('PLA', 'PLX', 'PLY'):
            r = 'A' if op == 'PLA' else op[2]
            if st.stack:
                v = st.stack[-1]
                st.stack = st.stack[:-1]
            else:
                v = fresh()
            st.reg[r] = v
            st.nz = v
        elif op == 'PLP':
            st.stack = st.stack[:-1] if st.stack else ()
            st.nz = None
            st.c = None
        elif op in ('BCC', 'BCS'):
            st.c = int(op == 'BCC')         # the next instruction of a segment: the branch was not taken
        elif op == 'BNE' and st.nz is not None and not is_imm(st.nz) and not self.decimal:
            # Z = 1: the value that N and Z come from is 0, wherever it is (NMOS decimal mode: Z is not valid)
            v, zero = st.nz, ('imm', 0)
            st.reg = {r: zero if x == v else x for r, x in st.reg.items()}
            st.mem = {k: zero if x == v else x for k, x in st.mem.items()}
            st.stack = tuple(zero if x == v else x for x in st.stack)
            st.nz = zero
        elif op in BRANCH_FLAG or op in ('NOP', 'CLD', 'SED', 'CLI', 'SEI', 'CLV'):
            pass
        elif op == 'JSR':
            routine: Routine | None = ins.routine
            st.nz, st.c = None, None
            if routine is None:
                st.reg, st.mem = {}, {}
            else:
                st.reg = {r: v for r, v in st.reg.items() if r in routine.keeps}
                st.mem = {} if routine.wild else {
                    k: v for k, v in st.mem.items() if k[0] != '*ind' and k[0] not in routine.writes}
        else:
            st = _State()   # JMP / BRA / RTS / RTI / BRK / unknown: nothing known afterwards
        return st

    # Result of a shift: (value or None, carry or None).
    @staticmethod
    def _shift(op: str, value: tuple | None, carry: int | None) -> tuple[tuple | None, int | None]:
        """carry: before the shift, None when it is not known."""
        if value is None or not is_imm(value):
            return None, None
        x, left = value[1], op in ('ASL', 'ROL')
        out = x >> 7 if left else x & 1
        if op in ('ASL', 'LSR'):
            carry = 0
        elif carry is None:
            return None, out
        return ('imm', (x << 1 | carry) & 0xFF if left else x >> 1 | carry << 7), out

    # Result of A + value or A - value with a known carry: (value or None, carry or None).
    @staticmethod
    def _sum(op: str, a: tuple | None, b: tuple, carry: int | None) -> tuple[tuple | None, int | None]:
        """+ 0 and - 0 keep every value, not only a number.  0 + 0 ends the carry, also an unknown one."""
        if a is not None and is_imm(a) and is_imm(b):
            total = a[1] + (b[1] if op == 'ADC' else b[1] ^ 0xFF) + (carry or 0)
            if carry is None:
                return None, total >> 8 if total != 0xFF else None
            return ('imm', total & 0xFF), total >> 8
        if carry == (op == 'SBC'):
            if b == ('imm', 0):
                return a, carry
            if a == ('imm', 0) and op == 'ADC':
                return b, 0
        return None, None

    # Forward value numbering from the state at the segment start, computed on demand.
    def state(self, i: int) -> _State:
        """State before instruction i."""
        while len(self.st_in) <= i:
            k = len(self.st_in)
            self.st_in.append(self._transfer(self.ins[k - 1], self.st_in[k - 1]) if k else self.entry)
        return self.st_in[i]


# Union of two memory-liveness tuples.
def _mem_union(a: tuple[bool, frozenset], b: tuple[bool, frozenset]) -> tuple[bool, frozenset]:
    """(True, dead-exceptions) means "all live except"; (False, keys) means "only keys"."""
    if a[0] and b[0]:
        return (True, a[1] & b[1])
    if a[0]:
        return (True, a[1] - b[1])
    if b[0]:
        return (True, b[1] - a[1])
    return (False, a[1] | b[1])


_ALL_MEM: tuple[bool, frozenset] = (True, frozenset())


# True when memory key is live in a liveness tuple.
def _mem_live(mem: tuple[bool, frozenset], key: tuple) -> bool:
    """(all-live, exceptions) or (False, members)."""
    return (key not in mem[1]) if mem[0] else (key in mem[1])


class _Optimizer:
    """Owns the line list and rewrites one segment at a time."""

    def __init__(self, lines: list[str], is_65c02: bool, volatile_labels: set[str], procedures: set[str],
                 handlers: set[str], private: set[str], scratch: set[str]) -> None:
        self.lines: list[str | None] = list(lines)
        self.procedures = {p.upper() for p in procedures}
        self.handlers = {h.upper() for h in handlers}
        self.private, self.scratch = ({label.upper() for label in labels} for labels in (private, scratch))
        self.is_65c02 = is_65c02
        self.resolver = Resolver(lines, volatile_labels)
        self.decimal = any(_SED_RE.match(line) for line in lines)
        self.touched: list[int] = []        # line numbers changed by the last rewrite
        self.routines: Routines | None = None
        self.taken: frozenset[str] = frozenset()

    # Operand keys and volatility of an instruction.
    def _annotate(self, ins: Ins, line: str) -> None:
        """The volatile mark of the line counts like a volatile operand."""
        self.resolver.annotate(ins)
        if VOLATILE_MARK in line:
            ins.volatile = ins.marked = True

    # Read the current lines: nodes, control flow, calls; return the segments.
    def segments(self) -> list[_Segment]:
        """Labels, ASM blocks, directives and data lines end a segment."""
        self.code = Code(self.lines, self.resolver)
        self.taken = self.taken or self.code.taken
        self.flow = Flow(self.code.nodes, self.code.opaque)
        if self.routines is None:
            self.routines = Routines(self.code, self.handlers)
            private, scratch = ({str(self.resolver.resolve(label, 0)[0]) for label in labels} for labels in (self.private, self.scratch))
            self.routines.interrupt_writes -= private
            self.routines.interrupt_uses -= scratch
        self.routines.attach(self.code)
        segs: list[_Segment] = []
        cur: list[Ins] = []
        first = 0
        for i, (kind, val) in enumerate([*self.code.nodes, ('mark', None)]):
            if kind == 'ins':
                if not cur:
                    first = i
                cur.append(cast(Ins, val))
            elif cur:
                segs.append(_Segment(cur, first, self.taken, self.decimal))
                cur = []
        return segs

    # Memory keys of the variables that a routine (or what it calls) reads.
    def _keys_read_by(self, routine: Routine) -> frozenset:
        """Cached for the current node list."""
        keys = self._read_keys.get(id(routine))
        if keys is None:
            keys = self._read_keys[id(routine)] = frozenset(k for k in self.all_keys if k[0] in routine.looks_at)
        return keys

    # Liveness before an instruction from the liveness after it.
    def _live_before(self, ins: Ins, lo: frozenset[str], mo: tuple[bool, frozenset]
                     ) -> tuple[frozenset[str], tuple[bool, frozenset]]:
        """Transfer function shared by the global pass and the local update of a segment."""
        use, d = use_def(ins)
        if ins.op == 'JSR':
            routine: Routine | None = ins.routine
            if routine is None:
                return frozenset((lo - d) | use), _ALL_MEM
            li = routine.uses | lo & routine.through | (routine.nz_from if NZ & lo else frozenset())
            return li, _ALL_MEM if routine.wild else _mem_union(mo, (False, self._keys_read_by(routine)))
        mi = mo
        reads, writes = mem_rw(ins)
        k = ins.key if ins.mode == 'abs' and not ins.volatile else None
        if writes and ins.op in STORE_OPS and k is not None:
            mi = (True, mi[1] | {k}) if mi[0] else (False, mi[1] - {k})
        if ins.mode in ('ind', 'indx', 'indy'):
            if ins.key is None or ins.mode == 'indx':
                return frozenset((lo - d) | use), _ALL_MEM
            # the pointer, and what it can point to
            mi = _mem_union(mi, (False, frozenset({ins.key, (ins.key[0], ins.key[1] + 1)})))
            if reads or ins.marked:
                mi = _mem_union(mi, (False, self.taken_keys))
        elif reads:
            if k is None and ins.mode in ('absx', 'absy') and ins.base is not None:
                mi = _mem_union(mi, (False, frozenset(c for c in self.all_keys if c[0] == ins.base)))
            elif k is None:
                mi = _ALL_MEM       # also a volatile variable: an interrupt may want the others
            else:
                mi = (True, mi[1] - {k}) if mi[0] else (False, mi[1] | {k})
        return frozenset((lo - d) | use), mi

    # Backward liveness of registers/flags and memory over the whole code (all nodes).
    def global_liveness(self) -> None:
        """Unknown targets, RTI/BRK, barriers and the end: everything live.  JSR: what the
        routine reads, and what is live after the call and can pass through the routine.
        RTS: what is live after the calls it returns to, and see Flow.returns."""
        nodes, flow = self.code.nodes, self.flow
        succ, exit_all, preds = flow.succ, flow.exit_all, flow.preds
        # instruction uid -> liveness at the entry of the node that follows it
        self.entry_live: dict[int, tuple[frozenset[str], tuple[bool, frozenset]]] = {}
        n = len(nodes)
        rts_regs, returns_to, returns = flow.returns(
            cast(Routines, self.routines), self.procedures, self.code.asm_calls)
        all_mem = _ALL_MEM
        # Slot-shared locals of a procedure are dead at its RTS, unless the slot is also
        # reached through a compiler temporary name (__TMP*/__MATH*, e.g. a LONG result).
        # __TMPn never carries a value out of a routine.
        scratch_keys: set[tuple] = set()
        tmp_keys: set[tuple] = set()
        math_keys: set[tuple] = set()
        proc_keys: dict[str, set[tuple]] = {}
        for kind, val in nodes:
            if kind != 'ins' or val.key is None:
                continue
            opnd = (val.operand or '').upper().lstrip('(')
            if opnd.startswith(('__TMP', '__MATH')):
                scratch_keys.add(val.key)
                (tmp_keys if opnd.startswith('__TMP') else math_keys).add(val.key)
            if val.proc_local:
                proc_keys.setdefault(val.proc, set()).add(val.key)
        rts_mem: dict[str, tuple[bool, frozenset]] = {
            p: (True, frozenset(k - scratch_keys | tmp_keys - math_keys)) for p, k in proc_keys.items()}
        # ... and those of an interrupt handler at its RTI, where the temporaries of others are in use
        rti_mem: dict[str, tuple[bool, frozenset]] = {p: (True, frozenset(k - scratch_keys)) for p, k in proc_keys.items()}
        rts_default: tuple[bool, frozenset] = (True, frozenset(tmp_keys - math_keys))
        # variable → procedures that lose it at their RTS ('' = every routine)
        self.lost: dict[tuple, set[str]] = {k: {''} for k in tmp_keys}
        for p, keys in proc_keys.items():
            for k in keys:
                self.lost.setdefault(k, set()).add(p)
        live_in: list[frozenset[str]] = [frozenset()] * n
        mem_in: list[tuple[bool, frozenset]] = [(False, frozenset())] * n
        live_out: list[frozenset[str]] = [frozenset()] * n
        mem_out: list[tuple[bool, frozenset]] = [(False, frozenset())] * n
        self.all_keys: frozenset = frozenset(v.key for k, v in nodes
                                             if k == 'ins' and v.key is not None)
        self._read_keys: dict[int, frozenset] = {}
        self.taken_keys: frozenset = frozenset(k for k in self.all_keys if k[0] in self.taken)
        work = list(range(n))
        in_work = [True] * n
        while work:
            i = work.pop()
            in_work[i] = False
            kind, val = nodes[i]
            lo: frozenset[str] = ALL if exit_all[i] else frozenset()
            mo: tuple[bool, frozenset] = all_mem if exit_all[i] else (False, frozenset())
            if kind == 'ins' and val.op == 'RTS':
                lo = rts_regs.get(i, ALL).union(*(live_out[c] for c in returns_to.get(i, ())))
                mo = rts_mem.get(val.proc, rts_default)
            elif kind == 'ins' and val.op == 'RTI':
                mo = rti_mem.get(val.proc, all_mem)
            elif kind == 'ins' and val.op in ('JMP', 'BRA') and (val.operand or '').strip() == '*':
                lo = frozenset()                                   # endless loop: end of the program
            for j in succ[i]:
                lo = lo | live_in[j]
                mo = _mem_union(mo, mem_in[j])
            if lo != live_out[i]:
                for r in returns.get(i, ()):
                    if not in_work[r]:
                        in_work[r] = True
                        work.append(r)
            live_out[i] = lo
            mem_out[i] = mo
            if kind == 'barrier':
                # a known ASM block reads only what it reads; it may read any variable
                li = needed_before(nodes[i], lo) if isinstance(val, AsmBlock) and val.known else ALL
                mi = all_mem
            elif kind != 'ins':
                li, mi = lo, mo
            else:
                ins = val
                li, mi = self._live_before(ins, lo, mo)
            if li != live_in[i] or mi != mem_in[i]:
                live_in[i] = li
                mem_in[i] = mi
                for p in preds[i]:
                    if not in_work[p]:
                        in_work[p] = True
                        work.append(p)
        self.live_in, self.mem_in = live_in, mem_in
        for i, (kind, val) in enumerate(nodes):
            if kind != 'ins':
                continue
            ins = val
            ins.live_out, ins.mem_out = live_out[i], mem_out[i]
            ins.falls = flow.falls[i]
            target = flow.target[i]         # may be the node behind it as well
            if ins.op in ('RTS', 'JMP', 'BRA'):
                ins.side_lo, ins.side_mem = live_out[i], mem_out[i]
            elif exit_all[i]:
                ins.side_lo, ins.side_mem = ALL, all_mem
            if target is not None:
                ins.side_lo = ins.side_lo | live_in[target]
                ins.side_mem = _mem_union(ins.side_mem, mem_in[target])
            self.entry_live[ins.uid] = (live_in[i + 1], mem_in[i + 1]) if ins.falls else (frozenset(), (False, frozenset()))

    # Replace the instruction of a line, keeping its indentation.
    def _replace(self, ins: Ins, text: str) -> None:
        """text is 'OP operand'."""
        line = self.lines[ins.idx] or ''
        indent = line[:len(line) - len(line.lstrip())] or '\t'
        self.lines[ins.idx] = indent + text + (f'\t{VOLATILE_MARK}' if ins.marked else '')
        self.touched.append(ins.idx)

    # Remove the instruction line.
    def _delete(self, ins: Ins) -> None:
        """The line disappears from the output."""
        self.lines[ins.idx] = None
        self.touched.append(ins.idx)

    # LDX src … TXA with no other use of X → … LDA src.
    def _sink_ldx(self, seg: _Segment, i: int) -> bool:
        """X only carries a value to A.  src must still hold the same value at the TXA."""
        ldx = seg.ins[i]
        if NZ & ldx.live_out or ldx.mode not in ('imm', 'abs', 'absy') or ldx.mode == 'abs' and ldx.key is None:
            return False
        value = seg.state(i + 1).reg.get('X') if i + 1 < len(seg.ins) else None
        y_value = seg.state(i).reg.get('Y')
        for j in range(i + 1, len(seg.ins)):
            ins = seg.ins[j]
            use, d = use_def(ins)
            if ins.op == 'TXA':
                if 'X' in ins.live_out:
                    return False
                st = seg.state(j)
                if ldx.mode == 'abs' and (value is None or st.mem.get(cast(tuple, ldx.key)) != value):
                    return False
                if ldx.mode == 'absy' and (y_value is None or st.reg.get('Y') != y_value):
                    return False
                self._replace(ins, f'LDA {ldx.operand}')
                self._delete(ldx)
                return True
            if 'X' in use or 'X' in d or ins.op in BRANCH_FLAG or ins.op in ('JSR', 'JMP', 'BRA'):
                return False
            if ldx.mode == 'absy' and mem_rw(ins)[1] and (
                    ins.mode not in ('abs', 'absx', 'absy') or ins.base is None or ins.base == ldx.base):
                return False
        return False

    # OP lo / TAY / … / TAX / TYA / STA d / STX d+1 → OP lo / STA d / … / STA d+1.
    def _store_bytes_early(self, seg: _Segment, i: int) -> bool:
        """The low byte of a 16-bit result need not travel through Y when the result is only
        stored.  Nothing in between may use Y or touch d."""
        ins = seg.ins
        j = next((k for k in range(i + 1, len(ins)) if ins[k].op == 'TAX'), -1)
        if j < 0 or j + 3 >= len(ins):
            return False
        tya, sta, stx = ins[j + 1:j + 4]
        if (tya.op != 'TYA' or sta.op != 'STA' or stx.op != 'STX' or sta.mode != 'abs' or stx.mode != 'abs'
                or sta.volatile or stx.volatile or sta.key is None or stx.key != (sta.key[0], sta.key[1] + 1)
                or stx.live_out & {'A', 'X', 'Y', 'N', 'Z'}):
            return False
        if j + 4 < len(ins) and ins[j + 4].op in ('LDA', 'LDX', 'LDY') and ins[j + 4].key in (sta.key, stx.key):
            return False        # the result is needed at once: it can stay in the registers
        for k in range(i + 1, j):
            m = ins[k]
            use, d = use_def(m)
            if 'Y' in use or 'Y' in d or 'X' in d or m.op in BRANCH_FLAG or m.op in ('JSR', 'JMP', 'BRA'):
                return False
            reads, writes = mem_rw(m)
            if (reads or writes) and m.mode != 'imm':
                if m.mode in ('ind', 'indx', 'indy') or (writes and m.mode != 'abs'):
                    return False
                if m.mode == 'abs' and (m.key == sta.key or (writes and m.key in (None, stx.key))):
                    return False
                if m.mode in ('absx', 'absy') and m.base in (None, sta.base):
                    return False
        self._replace(ins[i], f'STA {sta.operand}')
        self._replace(stx, f'STA {stx.operand}')
        for m in (ins[j], tya, sta):
            self._delete(m)
        return True

    # LDA m / … / TAY → LDY m when A is only stored in between and not needed behind the TAY.
    def _load_where_needed(self, seg: _Segment, i: int) -> bool:
        """STA v in between → STY v.  The other instructions must not touch the register."""
        ins = seg.ins
        stores: list[Ins] = []
        flags_kept = True
        for k in range(i + 1, len(ins)):
            m = ins[k]
            if m.op in ('TAX', 'TAY'):
                r = m.op[2]
                if ('A' in m.live_out or NZ & m.live_out and not flags_kept
                        or ins[i].mode not in ('imm', 'abs', 'absy' if r == 'X' else 'absx')
                        or any(r in part for n in ins[i + 1:k] for part in use_def(n))):
                    return False
                self._replace(ins[i], f'LD{r} {ins[i].operand}')
                for n in stores:
                    self._replace(n, f'ST{r} {n.operand}')
                self._delete(m)
                return True
            use, d = use_def(m)
            if 'A' in d or m.op in BRANCH_FLAG or m.op in ('JSR', 'JMP', 'BRA', 'RTS', 'RTI', 'BRK'):
                return False
            if 'A' in use:
                if m.op != 'STA' or m.mode != 'abs':
                    return False
                stores.append(m)
            flags_kept = flags_kept and not NZ & d
        return False

    # LDA #n / STA a … LDA #n / STA b → LDX #n / STX a … STX b when X (or Y) is free.
    def _constant_in_free_register(self, seg: _Segment, i: int) -> bool:
        """Other values go through A between the stores.  Saves every LDA #n but the first."""
        ins = seg.ins
        if ins[i].op != 'LDA' or ins[i].mode != 'imm':
            return False
        value = imm_value(ins[i].operand or '')
        first = stores_only(list(ins[i:i + 12]))
        if not first:
            return False
        for r in 'XY':
            groups = [(i, i + first)]
            k = i + first
            if r in ins[k].live_out:
                continue
            while k + 1 < len(ins):
                k += 1
                use, d = effects(('ins', ins[k]))
                if r in use or r in d or ins[k].op in ('JMP', 'BRA', 'RTS'):
                    break
                if ins[k].op == 'LDA' and ins[k].mode == 'imm' and imm_value(ins[k].operand or '') == value:
                    n = stores_only(list(ins[k:k + 12]))
                    if n:
                        groups.append((k, k + n))
                        k += n
            # the register must be free up to the last store, also on the way of the branches
            while len(groups) > 1 and any(r in m.live_out for m in ins[i:groups[-1][1] + 1]):
                groups.pop()
            if len(groups) > 1:
                for n, (load, last) in enumerate(groups):
                    if n:
                        self._delete(ins[load])
                    else:
                        self._replace(ins[load], f'LD{r} {ins[load].operand}')
                    for m in ins[load + 1:last + 1]:
                        self._replace(m, f'ST{r} {m.operand}')
                return True
        return False

    # The operand of an immediate in front of instruction i whose value is `value` (#<label as it is written).
    @staticmethod
    def _immediate_spelling(seg: _Segment, i: int, value: tuple) -> str | None:
        """The value numbers of symbols are normalised (upper case, no spaces)."""
        for k in range(i - 1, -1, -1):
            ins = seg.ins[k]
            if ins.mode == 'imm' and imm_value(ins.operand or '') == value:
                return ins.operand
        return None

    # The push that a pull at i takes back, in the same straight code; None when something else uses the stack.
    @staticmethod
    def _matching_push(seg: _Segment, i: int) -> int | None:
        """Pushes and pulls in between must balance; a call, a jump, a branch (the other path would find the
        byte on the stack) or TSX / TXS end the search."""
        depth = 0
        for k in range(i - 1, -1, -1):
            op = seg.ins[k].op
            if op in ('PLA', 'PLX', 'PLY', 'PLP'):
                depth += 1
            elif op in ('PHA', 'PHX', 'PHY', 'PHP'):
                if not depth:
                    return k
                depth -= 1
            elif op in ('JSR', 'JMP', 'BRA', 'RTS', 'RTI', 'BRK', 'TSX', 'TXS') or op in BRANCH_FLAG:
                return None
        return None

    # LDA #5 / … / CLC / ADC #3 → … / LDA #8 when the carry is not needed; LDA #0 / CLC / ADC #>label → LDA #>label.
    def _known_result(self, seg: _Segment, i: int) -> bool:
        """An instruction without an operand is replaced only when the load of the old value then
        disappears.  + 0, & $FF … that change nothing are removed."""
        ins = seg.ins[i]
        st, after, lo = seg.state(i), seg._transfer(ins, seg.state(i)), ins.live_out
        r = ins.op[2] if ins.op[2] in 'XY' and ins.op[:2] in ('IN', 'DE') else 'A'
        value = after.reg.get(r)
        if 'V' in lo and 'V' in use_def(ins)[1] or 'C' in lo and (after.c is None or after.c != st.c):
            return False
        if value is not None and value == st.reg.get(r) and (not NZ & lo or st.nz == value):
            self._delete(ins)
            return True
        if value is None:
            return False
        if not is_imm(value):
            # 0 + #>label with the carry clear, 0 | #<label …: the operand itself, as it is written
            if ins.mode != 'imm' or value != imm_value(ins.operand or ''):
                return False
            self._replace(ins, f'LD{r} {ins.operand}')
            return True
        if ins.mode in ('imp', 'acc'):
            for k in range(i - 1, -1, -1):
                use, d = use_def(seg.ins[k])
                if r in d:
                    if seg.ins[k].op != f'LD{r}':
                        return False
                    break
                if r in use or seg.ins[k].op in BRANCH_FLAG or seg.ins[k].op == 'JSR':
                    return False
            else:
                return False
        self._replace(ins, f'LD{r} #${value[1]:02X}')
        return True

    # Find and apply the first applicable rewrite in a segment; True if something changed.
    def rewrite_once(self, seg: _Segment) -> bool:
        """Every rule is justified by the current analysis of the segment.  The scan starts at
        seg.pos and leaves the position of the rewrite there."""
        for i in range(seg.pos, len(seg.ins)):
            seg.pos = i
            ins = seg.ins[i]
            st = seg.state(i)
            lo = ins.live_out
            op, mode = ins.op, ins.mode

            def nz_ok(v: tuple | None) -> bool:
                return not (NZ & lo) or (v is not None and st.nz == v)

            # --- (zp),Y with Y = 0 → (zp) ---
            if (mode == 'indy' and self.is_65c02 and op in _IND_OPS and st.reg.get('Y') == ('imm', 0)):
                self._replace(ins, f"{op} {(ins.operand or '')[:-2].rstrip()}")
                return True

            # --- loads ---
            if op in ('LDA', 'LDX', 'LDY') and not ins.volatile:
                r = op[2]
                v = seg.known_src_value(ins, st)
                if v is not None and st.reg.get(r) == v and nz_ok(v):
                    self._delete(ins)
                    return True
                if r not in lo and (not (NZ & lo) or (v is not None and st.nz == v)):
                    self._delete(ins)      # dead load / load only re-creating valid N/Z
                    return True
                if r == 'X' and self._sink_ldx(seg, i):
                    return True
                if v is not None:
                    if r in 'XY' and st.reg.get('A') == v:
                        self._replace(ins, f'TA{r}')
                        return True
                    if r == 'A':
                        for o in 'XY':
                            if st.reg.get(o) == v:
                                self._replace(ins, f'T{o}A')
                                return True
                    if mode == 'abs' and is_imm(v):
                        self._replace(ins, f'{op} #${v[1]:02X}')     # the variable has a known value
                        return True
                if op == 'LDA' and self._load_where_needed(seg, i):
                    return True
                continue

            # --- transfers ---
            if op in ('TAX', 'TAY', 'TXA', 'TYA'):
                src, dst = op[1], op[2]
                v = st.reg.get(src)
                if (dst not in lo or (v is not None and st.reg.get(dst) == v)) and nz_ok(v):
                    self._delete(ins)
                    return True
                if op == 'TAY' and self._store_bytes_early(seg, i):
                    return True
                continue

            # --- INC m / DEC m ---
            if op in ('INC', 'DEC') and mode == 'abs' and ins.key is not None and not ins.volatile and i + 1 < len(seg.ins):
                nxt = seg.ins[i + 1]
                # INC m / LDY m with Y = m → INY / STY m
                if (nxt.op in ('LDX', 'LDY') and nxt.mode == 'abs' and nxt.key == ins.key and not nxt.volatile
                        and st.reg.get(nxt.op[2]) is not None and st.reg.get(nxt.op[2]) == st.mem.get(ins.key)):
                    self._replace(ins, f'{op[:2]}{nxt.op[2]}')
                    self._replace(nxt, f'ST{nxt.op[2]} {nxt.operand}')
                    return True
                if {op, nxt.op} == {'INC', 'DEC'} and nxt.mode == 'abs' and nxt.key == ins.key and not (NZ & nxt.live_out):
                    self._delete(ins)
                    self._delete(nxt)
                    return True

            # --- result that is known → load of the result, or nothing ---
            if (op in _CHANGES or op in _ON_A and mode in ('imp', 'acc')) and not ins.volatile and self._known_result(seg, i):
                return True
            # --- change of a variable that nobody reads any more ---
            if (mode == 'abs' and all(mem_rw(ins)) and ins.key is not None and not ins.volatile and not use_def(ins)[1] & lo
                    and not _mem_live(ins.mem_out, ins.key) and ins.base not in cast(Routines, self.routines).interrupt_uses):
                self._delete(ins)
                return True
            # --- change of a variable to a known value that is already in a register, or 0 ---
            if mode == 'abs' and all(mem_rw(ins)) and ins.key is not None and not ins.volatile and not use_def(ins)[1] & lo:
                value = seg._transfer(ins, st).mem.get(ins.key)
                source = next((x for x in 'AXY' if is_imm(value) and st.reg.get(x) == value),
                              'Z' if value == ('imm', 0) and self.is_65c02 else None)
                if source:
                    self._replace(ins, f'ST{source} {ins.operand}')
                    return True
            # --- shift in memory that changes nothing (0) ---
            if op in ('ASL', 'LSR', 'ROL', 'ROR') and mode == 'abs' and ins.key is not None and not ins.volatile:
                after = seg._transfer(ins, st)
                if (st.mem.get(ins.key) is not None and after.mem.get(ins.key) == st.mem[ins.key]
                        and nz_ok(after.nz) and ('C' not in lo or after.c is not None and st.c == after.c)):
                    self._delete(ins)
                    return True

            # --- operand with a known value → immediate ---
            if op in _VALUE_OPS and mode == 'abs' and ins.key is not None and not ins.volatile and is_imm(st.mem.get(ins.key)):
                self._replace(ins, f'{op} #${cast(tuple, st.mem[ins.key])[1]:02X}')
                return True

            # --- compare with zero whose flags are already set ---
            if op in ('CMP', 'CPX', 'CPY') and mode == 'imm' and imm_value(ins.operand or '#1') == ('imm', 0):
                r = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]
                rv = st.reg.get(r)
                if rv is not None and st.nz == rv and ('C' not in lo or st.c == 1):
                    self._delete(ins)
                    return True

            # --- CMP n → CPX n when X holds the same value and A is not needed any more ---
            if op == 'CMP' and mode in ('imm', 'abs') and 'A' not in lo and st.reg.get('A') is not None:
                other = next((x for x in 'XY' if st.reg.get(x) == st.reg['A']), None)
                if other:
                    self._replace(ins, f'CP{other} {ins.operand}')
                    return True

            # --- PHr … PLr around a register that holds the same value again: both go; a number: LDr #n ---
            if op in ('PLA', 'PLX', 'PLY'):
                r = 'A' if op == 'PLA' else op[2]
                k = self._matching_push(seg, i)
                if k is not None and seg.ins[k].op == f'PH{r}' and st.stack:
                    if st.reg.get(r) is not None and st.stack[-1] == st.reg.get(r) and nz_ok(st.reg.get(r)):
                        self._delete(seg.ins[k])
                        self._delete(ins)
                        return True
                    operand: str | None = (f'#${st.stack[-1][1]:02X}' if is_imm(st.stack[-1])
                                           else self._immediate_spelling(seg, i, st.stack[-1]))
                    if operand is not None:
                        self._delete(seg.ins[k])
                        self._replace(ins, f'LD{r} {operand}')
                        return True

            # --- conditional branch with a known flag ---
            if op in BRANCH_FLAG:
                flag = BRANCH_FLAG[op]
                known: int | None = None
                if flag == 'C':
                    known = st.c
                elif flag in 'ZN':
                    nz = st.nz
                    if is_imm(nz):
                        known = int(nz[1] == 0) if flag == 'Z' else nz[1] >> 7
                if known is not None:
                    if known == int(op in ('BEQ', 'BCS', 'BMI', 'BVS')):
                        self._replace(ins, f'JMP {ins.operand}')
                    else:
                        self._delete(ins)
                    return True
                continue

            # --- carry flag ---
            if (op == 'CLC' and st.c == 0) or (op == 'SEC' and st.c == 1):
                self._delete(ins)
                return True

            # --- stores ---
            if op in STORE_OPS and mode == 'abs' and ins.key is not None and not ins.volatile:
                v = ('imm', 0) if op == 'STZ' else st.reg.get(op[2])
                if v is not None and st.mem.get(ins.key) == v:
                    self._delete(ins)
                    return True
                if not _mem_live(ins.mem_out, ins.key) and ins.base not in cast(Routines, self.routines).interrupt_uses:
                    self._delete(ins)
                    return True
            if op in ('STX', 'STY') and st.reg.get(op[2]) == ('imm', 0) and self.is_65c02 and mode == 'abs' and not ins.volatile:
                self._replace(ins, f'STZ {ins.operand}')
                return True
            if op == 'STA' and st.reg.get('A') == ('imm', 0) and not ins.volatile:
                if self.is_65c02:
                    if mode in ('abs', 'absx'):
                        self._replace(ins, f'STZ {ins.operand}')
                        return True
                elif mode == 'abs':
                    for o in 'XY':
                        if st.reg.get(o) == ('imm', 0):
                            self._replace(ins, f'ST{o} {ins.operand}')
                            return True

            # --- other dead register-only instructions ---
            if op in _PURE_REG_OPS and not ins.volatile:
                use, d = use_def(ins)
                if d and not (d & lo):
                    self._delete(ins)
                    return True
        return False

    # After a rewrite: drop deleted instructions, re-read replaced ones, update the liveness.
    def _refresh(self, seg: _Segment) -> None:
        """Only the inside of the segment can change: its exits keep their (conservative)
        liveness from the global pass, its entry never gets more live."""
        idxs = [ins.idx for ins in seg.ins]
        first = bisect.bisect_left(idxs, min(self.touched))
        last = bisect.bisect_left(idxs, max(self.touched))
        self.touched = []
        changed: list[Ins] = []
        proc = seg.ins[first].proc
        for ins in seg.ins[first:last + 1]:
            line = self.lines[ins.idx]
            if line is None:
                continue
            parts = line.split(';', 1)[0].split(None, 1)
            operand = parts[1].strip() if len(parts) > 1 else None
            if parts[0].upper() != ins.op or operand != ins.operand:
                old = ins
                ins = Ins(old.idx, parts[0].upper(), operand)
                ins.proc = proc
                self._annotate(ins, line)
                # a branch turned into JMP keeps its target, but does not fall through
                ins.side_lo, ins.side_mem = old.side_lo, old.side_mem
                ins.falls = old.falls and ins.op != 'JMP'
            changed.append(ins)
        seg.ins[first:last + 1] = changed
        del seg.st_in[first + 1:]
        # liveness: from the last changed instruction up, until it does not differ any more
        k = first + len(changed)
        lo, mo = ((seg.tail_lo, seg.tail_mem) if k >= len(seg.ins)
                  else self._live_before(seg.ins[k], seg.ins[k].live_out, seg.ins[k].mem_out))
        for k in range(k - 1, -1, -1):
            ins = seg.ins[k]
            if not ins.falls:
                lo, mo = frozenset(), (False, frozenset())
            live_out, mem_out = lo | ins.side_lo, _mem_union(mo, ins.side_mem)
            if k < first and live_out == ins.live_out and mem_out == ins.mem_out:
                break
            ins.live_out, ins.mem_out = live_out, mem_out
            lo, mo = self._live_before(ins, live_out, mem_out)

    # What is known at the beginning of a segment from the paths that lead to it.
    def _entry_state(self, seg: _Segment, facts: Facts) -> _State:
        """Only registers and variables that are live there: no rewrite in the segments before
        it removes their values."""
        st = _State()
        live, mem = self.live_in[seg.first], self.mem_in[seg.first]
        for key, n in facts.before[seg.first][3]:
            if _mem_live(mem, key):
                st.mem[key] = ('imm', n)
        for r, known in zip('AXY', facts.before[seg.first]):
            known = [f for f in known if f[0] != 'off']
            if r in live and known:
                value = min(known, key=lambda f: (f[0] == 'cell', f))
                st.reg[r] = value
                for f in known:
                    if f[0] == 'cell' and _mem_live(mem, f[1]):
                        st.mem[f[1]] = value
        return st

    # Rewrites that use the facts known across labels; True if something changed.
    def _loop_pass(self, facts: Facts) -> bool:
        """See asm_flow.LoopPass."""
        todo = LoopPass(self.code, self.flow, facts, self.live_in, cast(Routines, self.routines), self.procedures, self.lost)
        if not todo.run():
            return False
        if todo.breaks_contract:
            self.routines = None
        for ins in (val for _, val in self.code.nodes if isinstance(val, Ins)):
            if ins.idx in todo.replace:
                self._replace(ins, todo.replace[ins.idx])
            elif ins.idx in todo.delete:
                self._delete(ins)
        self.touched = []
        lines: list[str | None] = []
        for idx, line in enumerate(self.lines):
            lines += ['\t' + text for text in todo.insert.get(idx, ())]
            lines.append(line)
        self.lines = lines
        return True

    # Rounds: global analysis, then every segment is rewritten until nothing changes in it.
    def run(self) -> list[str]:
        """A rewrite never enlarges liveness at its segment entry (it relies only on values
        established inside the segment or live at its entry), so liveness facts of other
        segments computed in the same round stay conservative.  When the segments are done,
        the loops are handled with a fresh analysis."""
        for _round in range(500):
            segs = self.segments()
            self.global_liveness()
            facts = Facts(self.flow, cast(Routines, self.routines).interrupt_writes, self.taken)
            changed = False
            for seg in segs:
                seg.tail_lo, seg.tail_mem = self.entry_live[seg.ins[-1].uid]
                seg.entry = self._entry_state(seg, facts)
                again = True
                while again and seg.ins:
                    again = False           # sweeps over the segment until one changes nothing
                    seg.pos = 0
                    while self.rewrite_once(seg):
                        again = changed = True
                        self._refresh(seg)
                    if not again and any(self._constant_in_free_register(seg, i) for i in range(len(seg.ins))):
                        again = changed = True
                        self._refresh(seg)
            if not changed and not self._loop_pass(facts):
                break
        return [ln for ln in self.lines if ln is not None]


# Entry point: optimise generated assembly lines.
def optimize_registers(code: list[str], *, is_65c02: bool, volatile_labels: set[str] | None = None,
                       procedures: set[str] | None = None, handlers: set[str] | None = None,
                       private: set[str] | None = None, scratch: set[str] | None = None) -> list[str]:
    """See module docstring.  procedures: labels of the routines that return no value; handlers: of
    those declared as interrupt handlers; private: variables used only by the main program or only by
    one handler, so that no interrupt changes them; scratch: those of them that lose their value at
    the end of a routine (the others can be initialized by the main program)."""
    lines: list[str] = []
    for element in code:
        lines.extend(element.split('\n'))
    return _Optimizer(lines, is_65c02, volatile_labels or set(), procedures or set(), handlers or set(),
                      private or set(), scratch or set()).run()
