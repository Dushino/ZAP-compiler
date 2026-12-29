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
    cg.code = optimize_registers(cg.code, is_65c02=cg.is_65c02, results={label of a routine: bytes of its result},
                                 volatile_labels=cg.volatile_labels)
"""

from __future__ import annotations

import bisect
import re
from typing import Any, Collection, Mapping, cast

from asm_flow import STORE_RUN, AsmBlock, Code, Facts, Flow, LoopPass, Routine, Routines, effects, needed_before, register_liveness, stores_only
from asm_model import (ALL, BRANCH_FLAG, NZ, ON_A_OPS, STORE_OPS, VOLATILE_MARK, Ins, Resolver, is_imm, mem_rw,
                       split_instruction, use_def)

# The only way into the decimal mode (an ASM block), for which ADC and SBC are not computed here
_SED_RE = re.compile(r'\s*(?:@?\w+:)?\s*SED\b', re.IGNORECASE)
# Instructions that compute a new value of A, X or Y from the old one
_CHANGES: frozenset[str] = frozenset({'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'INA', 'DEA', 'INX', 'DEX', 'INY', 'DEY'})
# Instructions that read a value, apart from the loads
_VALUE_OPS: frozenset[str] = frozenset({'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP', 'CPX', 'CPY'})
# Instructions whose only effects are register / flag results (removable when dead).
_PURE_REG_OPS: frozenset[str] = frozenset({
    'LDA', 'LDX', 'LDY', 'TAX', 'TAY', 'TXA', 'TYA', 'TSX', 'ADC', 'SBC', 'AND', 'ORA', 'EOR',
    'CMP', 'CPX', 'CPY', 'BIT', 'INX', 'DEX', 'INY', 'DEY', 'INA', 'DEA', 'CLC', 'SEC', 'CLV'})


class _State:
    """Forward abstract state: value numbers of registers, memory cells and stack."""
    __slots__ = ('reg', 'mem', 'stack', 'nz', 'c')

    def __init__(self) -> None:
        self.reg: dict[str, tuple] = {}
        self.mem: dict[Any, tuple] = {}          # by the key of the operand; asking for None (no address known) finds nothing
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
        # set by _Optimizer.run(): pos, where the search for a rewrite continues; tail_lo / tail_mem, the liveness at
        # the entry of the code that follows the segment
        self.pos: int
        self.tail_lo: frozenset[str]
        self.tail_mem: tuple[bool, frozenset]

    # Memory key of the operand whose value is tracked: a variable, or (pointer, Y value) of (zp) and (zp),Y.
    @staticmethod
    def _key(ins: Ins, st: _State) -> tuple | None:
        """None when it is volatile (a volatile variable has no key) or another mode.  A Y that is not known yet is
        the value it had at the beginning of the segment: Y changes only through instructions that give it a value
        of its own, and a call, which forgets it, forgets everything read through a pointer, too."""
        if ins.mode == 'abs':
            return ins.key
        if ins.mode not in ('ind', 'indy') or ins.volatile:
            return None
        return ('*ind', ins.key, ('imm', 0) if ins.mode == 'ind' else st.reg.get('Y'))

    # Value number an instruction reads from its operand (may record a fresh cell value).
    def _src_value(self, ins: Ins, st: _State, fresh) -> tuple:
        """Immediate, direct or indirect memory value; fresh value otherwise."""
        if ins.value is not None:
            return ins.value
        key = self._key(ins, st)
        if key is None:
            return fresh('m')
        v = st.mem.get(key)
        if v is None:
            v = st.mem[key] = fresh('m')
        return v

    # Known value of the operand without changing the state (None if unknown).
    def known_src_value(self, ins: Ins, st: _State) -> tuple | None:
        """Used by the rewrite rules."""
        return ins.value if ins.value is not None else st.mem.get(self._key(ins, st))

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
            if mode in ('ind', 'indx', 'indy'):
                # through a pointer (also a volatile access): every variable that a pointer can reach changes
                key = self._key(ins, st_in)
                st.mem = {k: x for k, x in st.mem.items() if k[0] != '*ind' and k[0] not in self.taken}
                if key is not None:
                    st.mem[key] = v
                return
            # values read through a pointer: not changed by a store into a variable that no
            # pointer can reach, unless it is the pointer itself
            kept = None if ins.base in self.taken else ins.base
            st.mem = {k: x for k, x in st.mem.items() if k[0] != '*ind' or kept is not None and k[1][0] != kept}
            if mode == 'abs' and ins.key is not None:
                st.mem[ins.key] = v
            elif ins.base is not None:          # an element: every element of the array (none for a volatile one)
                st.mem = {k: x for k, x in st.mem.items() if k[0] != ins.base}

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
            cur = st.mem.get(ins.key) if mode == 'abs' else None
            if op in ('ASL', 'LSR', 'ROL', 'ROR'):
                nv, st.c = self._shift(op, cur, st.c)
            elif op in ('INC', 'DEC'):
                nv = ('imm', (cur[1] + (1 if op == 'INC' else -1)) & 0xFF) if is_imm(cur) else None
            else:                                       # TRB / TSB
                nv = None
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
            st.reg['A'] = nv or fresh()
            st.nz = fresh('nz') if self.decimal else st.reg['A']        # (decimal mode of the NMOS 6502: not those of A)
        elif op in ('CMP', 'CPX', 'CPY'):
            r = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]
            a = st.reg.get(r)
            b = self._src_value(ins, st, fresh)
            if b == ('imm', 0):                       # (also a variable that holds 0)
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
        elif op == 'BNE' and st.nz is not None:
            # Z = 1: the value that N and Z come from is 0, wherever it is; a number that is not 0 leaves no way to here
            v, zero = st.nz, ('imm', 0)
            st.reg = {r: zero if x == v else x for r, x in st.reg.items()}
            st.mem = {k: zero if x == v else x for k, x in st.mem.items()}
            st.stack = tuple(zero if x == v else x for x in st.stack)
            st.nz = zero
        elif op in BRANCH_FLAG or op in ('NOP', 'CLD', 'SED', 'CLI', 'SEI', 'CLV'):
            pass
        elif op == 'JSR':
            routine: Routine = ins.routine
            st.nz, st.c = None, None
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
        if not is_imm(value):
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
        if is_imm(a) and is_imm(b):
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


_ALL_MEM: tuple[bool, frozenset] = (True, frozenset())       # every variable is live
_NO_MEM: tuple[bool, frozenset] = (False, frozenset())       # none is live


# True when memory key is live in a liveness tuple.
def _mem_live(mem: tuple[bool, frozenset], key: tuple) -> bool:
    """(all-live, exceptions) or (False, members)."""
    return (key not in mem[1]) if mem[0] else (key in mem[1])


class _Optimizer:
    """Owns the line list and rewrites one segment at a time."""

    def __init__(self, lines: list[str], is_65c02: bool, volatile_labels: Collection[str], results: Mapping[str, int],
                 private: Collection[str], scratch: Collection[str], transient: Collection[str]) -> None:
        self.lines: list[str | None] = list(lines)
        self.results = {label.upper(): n for label, n in results.items()}
        self.private, self.scratch, self.transient = ({label.upper() for label in labels} for labels in (private, scratch, transient))
        self.is_65c02 = is_65c02
        self.resolver = Resolver(lines, volatile_labels)
        self.decimal = any(_SED_RE.match(line) for line in lines)
        self.touched: list[int] = []        # line numbers changed by the last rewrite
        self.routines: Routines | None = None
        self.taken: frozenset[str] = frozenset()

    # Read the current lines: nodes, control flow, calls; return the segments.
    def segments(self) -> list[_Segment]:
        """Labels, ASM blocks, directives and data lines end a segment."""
        self.code = Code(self.lines, self.resolver)
        self.taken |= self.code.taken
        self.flow = Flow(self.code.nodes, self.code)
        if self.routines is None:
            self.routines = Routines(self.code)
            private, scratch = ({place[0] for place in map(self.resolver.resolve, labels) if place} for labels in (self.private, self.scratch))
            self.routines.interrupt_writes -= private
            self.routines.interrupt_uses -= scratch
        self.routines.attach(self.code)
        segs: list[_Segment] = []
        cur: list[Ins] = []
        for i, (kind, val) in enumerate(self.code.nodes):
            if kind == 'ins':
                cur.append(cast(Ins, val))
            elif cur:
                segs.append(_Segment(cur, i - len(cur), self.taken, self.decimal))
                cur = []
        return segs

    # Memory keys of the variables whose value a routine (or what it calls) needs from its caller.
    def _keys_read_by(self, routine: Routine) -> frozenset:
        """Cached for the current node list."""
        keys = self._read_keys.get(id(routine))
        if keys is None:
            keys = self._read_keys[id(routine)] = self.all_keys & routine.needs
        return keys

    # Variables live in front of an instruction from those live behind it.
    def _mem_before(self, ins: Ins, mo: tuple[bool, frozenset]) -> tuple[bool, frozenset]:
        """Shared by the global pass and the local update of a segment."""
        if ins.op == 'JSR':
            return _ALL_MEM if ins.routine.wild else _mem_union(mo, (False, self._keys_read_by(ins.routine)))
        mi = mo
        reads = mem_rw(ins)[0]
        k = ins.key if ins.mode == 'abs' else None
        if k is not None and reads:     # a variable: live in front of a read, dead in front of a store
            mi = (True, mi[1] - {k}) if mi[0] else (False, mi[1] | {k})
        elif k is not None:
            mi = (True, mi[1] | {k}) if mi[0] else (False, mi[1] - {k})
        elif ins.mode in ('ind', 'indx', 'indy'):
            if ins.key is None:
                return _ALL_MEM
            # the pointer (one of an array of pointers), and what it can point to
            pointer = (c for c in self.all_keys if c[0] == ins.base) if ins.mode == 'indx' else (ins.key, (ins.key[0], ins.key[1] + 1))
            mi = _mem_union(mi, (False, frozenset(pointer)))
            if reads:
                mi = _mem_union(mi, (False, self.taken_keys))
        elif reads:
            if ins.base is not None:        # an element: every element of the array
                mi = _mem_union(mi, (False, frozenset(c for c in self.all_keys if c[0] == ins.base)))
            else:
                mi = _mem_union(mi, (False, self.taken_keys))       # a volatile variable or an address without a name
        return mi

    # Variables live in front of an ASM block from those live behind it.
    def _mem_before_block(self, block: AsmBlock, mo: tuple[bool, frozenset]) -> tuple[bool, frozenset]:
        """What its instructions read, a macro reads all of them (behind an unknown block, which can go anywhere, all are live)."""
        for kind, val in block.inside:
            if kind != 'label':
                mo = _mem_union(mo, self._mem_before(val, _NO_MEM) if kind == 'ins' else _ALL_MEM)
        return mo

    # Registers, flags and variables live in front of an instruction whose liveness behind it is known.
    def _live_before(self, ins: Ins) -> tuple[frozenset[str], tuple[bool, frozenset]]:
        """For the local update of a segment."""
        return needed_before(('ins', ins), ins.live_out), self._mem_before(ins, ins.mem_out)

    # Backward liveness of registers/flags and memory over the whole code (all nodes).
    def global_liveness(self) -> None:
        """Registers and flags: see asm_flow.register_liveness().  Variables: unknown targets, barriers and the end:
        everything live.  JSR: what the routine reads, and what is live after the call."""
        nodes, flow = self.code.nodes, self.flow
        # instruction uid -> liveness at the entry of the node that follows it
        self.entry_live: dict[int, tuple[frozenset[str], tuple[bool, frozenset]]] = {}
        n = len(nodes)
        returns, ends_of = flow.returns(cast(Routines, self.routines), self.results, self.code)
        live_in, live_out = register_liveness(flow, (returns, ends_of))
        # Slot-shared locals of a procedure are dead at its RTS (their slots `__LVSLOT…` are no temporaries of the compiler), transient
        # variables at every one.
        # __TMPn never carries a value out of a routine, __MATHn can: what is live after its calls, and a LONG result for
        # unknown code and for ASM blocks.
        tmp_keys: set[tuple] = set()
        math_keys: set[tuple] = set()
        proc_keys: dict[str, set[tuple]] = {}
        for kind, val in nodes:
            if kind != 'ins' or val.key is None:
                continue
            opnd = cast(str, val.operand).upper().lstrip('(')
            if opnd.startswith(('__TMP', '__MATH')):
                (tmp_keys if opnd.startswith('__TMP') else math_keys).add(val.key)
            if val.key[0] in self.transient:
                tmp_keys.add(val.key)
            if val.key[0].startswith('__LVSLOT'):
                proc_keys.setdefault(val.proc, set()).add(val.key)
        self.temporaries: frozenset = frozenset(tmp_keys | math_keys)       # (no interrupt handler wants to have them)
        # variable → procedures that lose it at their RTS ('' = every routine)
        self.lost: dict[tuple, set[str]] = {k: {''} for k in tmp_keys}
        for p, keys in proc_keys.items():
            for k in keys:
                self.lost.setdefault(k, set()).add(p)
        mem_in: list[tuple[bool, frozenset]] = [_NO_MEM] * n
        mem_out: list[tuple[bool, frozenset]] = [_NO_MEM] * n
        self.all_keys: frozenset = frozenset(v.key for k, v in nodes
                                             if k == 'ins' and v.key is not None)
        self._read_keys: dict[int, frozenset] = {}
        self.taken_keys: frozenset = frozenset(k for k in self.all_keys if k[0] in self.taken)
        work = dict.fromkeys(range(n))          # (an ordered set: the last one first)
        while work:
            i = work.popitem()[0]
            kind, val = nodes[i]
            mo: tuple[bool, frozenset] = _ALL_MEM if flow.exit_all[i] else _NO_MEM
            if kind == 'ins' and val.op == 'RTS':
                end = returns.get(i)
                mo = (True, frozenset(tmp_keys | proc_keys.get(val.proc, set())))
                if end is not None and not end.gives_long:
                    mo = (True, mo[1] | {k for k in math_keys if not any(_mem_live(mem_out[call], k) for call in end.calls)})
            elif kind == 'ins' and val.op == 'RTI':         # (an interrupt handler, where the temporaries of others are in use)
                mo = (True, frozenset(proc_keys.get(val.proc, set())))
            elif flow.exit_all[i] and not flow.outside[i]:  # JMP *
                mo = (True, self.temporaries)
            for j in flow.succ[i]:
                mo = _mem_union(mo, mem_in[j])
            if mo != mem_out[i]:
                mem_out[i] = mo
                work.update(dict.fromkeys(ends_of.get(i, ())))
            mi = self._mem_before_block(val, mo) if kind == 'barrier' else self._mem_before(val, mo) if kind == 'ins' else mo
            if mi != mem_in[i]:
                mem_in[i] = mi
                work.update(dict.fromkeys(flow.preds[i]))
        self.live_in, self.mem_in = live_in, mem_in
        for i, (kind, val) in enumerate(nodes):
            if kind != 'ins':
                continue
            ins = val
            ins.live_out, ins.mem_out = live_out[i], mem_out[i]
            ins.falls = flow.falls[i]
            target = flow.target[i]         # may be the node behind it as well
            if not ins.falls:
                ins.side_lo, ins.side_mem = live_out[i], mem_out[i]
            elif flow.exit_all[i]:
                ins.side_lo, ins.side_mem = ALL, _ALL_MEM
            if target is not None:
                ins.side_lo = ins.side_lo | live_in[target]
                ins.side_mem = _mem_union(ins.side_mem, mem_in[target])
            self.entry_live[ins.uid] = (live_in[i + 1], mem_in[i + 1]) if ins.falls else (frozenset(), _NO_MEM)

    # Replace the instruction of a line.
    def _replace(self, ins: Ins, text: str) -> None:
        """text is 'OP operand'; every instruction of the compiler is indented by a tab."""
        self.lines[ins.idx] = '\t' + text + (f'\t{VOLATILE_MARK}' if ins.marked else '')
        self.touched.append(ins.idx)

    # Remove the instruction line.
    def _delete(self, ins: Ins) -> None:
        """The line disappears from the output."""
        self.lines[ins.idx] = None
        self.touched.append(ins.idx)

    # LDX src … TXA with no other use of X → … LDA src; the LDX is dead then, and the rule of dead loads removes it.
    def _sink_ldx(self, seg: _Segment, i: int) -> bool:
        """src (not volatile) must still hold the same value at the TXA; everything else only makes sure that the LDX
        becomes dead (nothing in between uses X, branches or jumps, X and the flags of the LDX are not needed)."""
        ldx = seg.ins[i]
        if NZ & ldx.live_out:           # (the LDX would stay, and the LDA become a TXA again)
            return False
        value, y_value = seg.state(i + 1).reg['X'], seg.state(i).reg.get('Y')
        for j in range(i + 1, len(seg.ins)):
            ins = seg.ins[j]
            if ins.op == 'TXA':
                st = seg.state(j)
                if ('X' in ins.live_out or ldx.mode == 'abs' and st.mem.get(ldx.key) != value
                        or ldx.mode == 'absy' and st.reg.get('Y') != y_value):
                    return False
                self._replace(ins, f'LDA {ldx.operand}')
                return True
            if 'X' in use_def(ins)[0] or ins.op in BRANCH_FLAG:       # (a call uses X)
                return False
            if ldx.mode == 'absy' and mem_rw(ins)[1] and (
                    ins.mode not in ('abs', 'absx', 'absy') or ins.base is None or ins.base == ldx.base):
                return False
        return False

    # OP lo / TAY / … / TAX / TYA / STA d / STX d+1 → OP lo / STA d / … / STA d+1.
    def _store_bytes_early(self, seg: _Segment, i: int) -> bool:
        """The low byte of a 16-bit result need not travel through Y when the result is only stored.  d is written
        earlier then: nothing in between may read or write it (also through a pointer or with an index), use or
        change Y, or leave the straight way.  A volatile d has no key, like the volatile variables in between: their order stays."""
        ins = seg.ins
        j = next((k for k in range(i + 1, len(ins)) if ins[k].op == 'TAX'), len(ins))
        tail = ins[j + 1:j + 4]
        if len(tail) < 3:
            return False
        tya, sta, stx = tail
        if (tya.op != 'TYA' or sta.op != 'STA' or stx.op != 'STX' or sta.mode != 'abs' or stx.mode != 'abs'
                or stx.live_out & {'A', 'X', 'Y', 'N', 'Z'}):
            return False
        if j + 4 < len(ins) and ins[j + 4].key in (sta.key, stx.key):
            return False        # the result is needed at once: it can stay in the registers
        for m in ins[i + 1:j]:
            if 'Y' in use_def(m)[0] | use_def(m)[1] or m.op in BRANCH_FLAG or not m.falls:
                return False
            if m.mode in ('ind', 'indx') or m.key == sta.key or m.mode != 'abs' and m.base == sta.base:
                return False            # (another variable at a fixed address is volatile and has no base)
        self._replace(ins[i], f'STA {sta.operand}')
        self._replace(stx, f'STA {stx.operand}')
        for m in (ins[j], tya, sta):
            self._delete(m)
        return True

    # LDA m / … / TAY → LDY m when A is only stored in between and not needed behind the TAY.
    def _load_where_needed(self, seg: _Segment, i: int) -> bool:
        """STA v in between → STY v.  The other instructions must not touch the register, and the flags of the
        LDA must still be there when the TAY is needed for them."""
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
            if 'A' in d or m.op in BRANCH_FLAG or not m.falls:      # (a call uses A)
                return False
            if 'A' in use:
                if m.op != 'STA' or m.mode != 'abs':
                    return False
                stores.append(m)
            flags_kept = flags_kept and not NZ & d
        return False

    # LDA #n / STA a … LDA #n / STA b → LDX #n / STX a … STX b when X (or Y) is free.
    def _constant_in_free_register(self, seg: _Segment, i: int) -> bool:
        """Other values go through A between the stores.  Saves every LDA #n but the first: they are dead then, and
        the rule of dead loads removes them."""
        ins = seg.ins
        value = ins[i].value
        if ins[i].op != 'LDA' or value is None:
            return False
        first = stores_only(ins[:i + STORE_RUN], i)
        if not first:
            return False
        for r in 'XY':
            if r in ins[i].live_out:        # (nothing up to the last store writes r: needed anywhere in between, it is live here)
                continue
            groups = [(i, i + first)]
            for k in range(i + first + 1, len(ins)):
                if r in effects(('ins', ins[k]))[1]:
                    break
                n = stores_only(ins[:k + STORE_RUN], k) if ins[k].op == 'LDA' and ins[k].value == value else 0
                if n:
                    groups.append((k, k + n))
            if len(groups) > 1:
                self._replace(ins[i], f'LD{r} {ins[i].operand}')
                for load, last in groups:
                    for m in ins[load + 1:last + 1]:
                        self._replace(m, f'ST{r} {m.operand}')
                return True
        return False

    # The operand of an immediate of the segment whose value is `value` (#<label as it is written).
    @staticmethod
    def _immediate_spelling(seg: _Segment, value: tuple) -> str | None:
        """The value numbers of symbols are normalised (upper case, no spaces): every immediate with this value
        is written in the same way."""
        return next((ins.operand for ins in seg.ins if ins.value == value), None)

    # The push that a pull at i takes back, in the same straight code; None when something else uses the stack.
    @staticmethod
    def _matching_push(seg: _Segment, i: int) -> int | None:
        """Pushes and pulls in between must balance; a call, a jump, a branch (the other path would find the
        byte on the stack) or TSX / TXS end the search."""
        depth = 0
        for k in reversed(range(i)):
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
        """An instruction without an operand is replaced only when the load or the transfer of the old value then
        disappears.  + 0, & $FF … that change nothing are removed."""
        ins = seg.ins[i]
        st, after, lo = seg.state(i), seg._transfer(ins, seg.state(i)), ins.live_out
        r = ins.op[2] if ins.op[2] in 'XY' else 'A'         # INX … DEY, else A (INC A: the C is no register)
        value = after.reg[r]                                # (the transfer always gives it a value)
        if 'V' in lo and 'V' in use_def(ins)[1] or 'C' in lo and after.c != st.c:
            return False            # (a result that is known has a known carry, or the instruction does not change it)
        if value == st.reg.get(r) and (not NZ & lo or st.nz == value):
            self._delete(ins)
            return True
        if not is_imm(value):
            # 0 + x with the carry clear, 0 | x …: the operand itself, as it is written
            if value not in (ins.value, after.mem.get(seg._key(ins, st)), ('v', ins.uid, 'm')):
                return False
            operand = cast(str, ins.operand)
        else:
            operand = f'#${value[1]:02X}'
        if ins.mode in ('imp', 'acc'):
            for k in reversed(range(i)):
                use, d = use_def(seg.ins[k])
                if r in d:
                    if seg.ins[k].op not in (f'LD{r}', f'TA{r}', f'TX{r}', f'TY{r}'):
                        return False
                    break
                if r in use or seg.ins[k].op in BRANCH_FLAG:        # (a call uses every register)
                    return False
            else:
                return False
        self._replace(ins, f'LD{r} {operand}')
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
            if mode == 'indy' and self.is_65c02 and st.reg.get('Y') == ('imm', 0):
                self._replace(ins, f"{op} {cast(str, ins.operand)[:-2].rstrip()}")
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
            if op in ('INC', 'DEC') and mode == 'abs' and ins.key is not None and i + 1 < len(seg.ins):
                nxt = seg.ins[i + 1]
                # INC m / LDY m with Y = m → INY / STY m
                if (nxt.op in ('LDX', 'LDY') and nxt.mode == 'abs' and nxt.key == ins.key
                        and st.reg.get(nxt.op[2]) is not None and st.reg.get(nxt.op[2]) == st.mem.get(ins.key)):
                    self._replace(ins, f'{op[:2]}{nxt.op[2]}')
                    self._replace(nxt, f'ST{nxt.op[2]} {nxt.operand}')
                    return True
                if {op, nxt.op} == {'INC', 'DEC'} and nxt.mode == 'abs' and nxt.key == ins.key and not (NZ & nxt.live_out):
                    self._delete(ins)
                    self._delete(nxt)
                    return True

            # --- result that is known → load of the result, or nothing ---
            if (op in _CHANGES or op in ON_A_OPS and mode in ('imp', 'acc')) and not ins.volatile and self._known_result(seg, i):
                return True
            # --- store into or change of a variable that nobody reads any more (or a read whose result nobody needs) ---
            if (mode == 'abs' and ins.key is not None and use_def(ins)[1] & lo <= {'C'}
                    and not _mem_live(ins.mem_out, ins.key) and ins.base not in cast(Routines, self.routines).interrupt_uses):
                carry = seg._transfer(ins, st).c
                if not use_def(ins)[1] & lo:
                    self._delete(ins)
                    return True
                if carry is not None:                   # (only the carry is needed, and it is known)
                    self._replace(ins, 'SEC' if carry else 'CLC')
                    return True
            # --- change of a variable to a known value that is already in a register, or 0 ---
            if all(mem_rw(ins)) and not use_def(ins)[1] & lo:
                # (None for an element, a volatile variable or a result that is not known)
                value = seg._transfer(ins, st).mem.get(ins.key)
                source = next((x for x in 'AXY' if value is not None and st.reg.get(x) == value),
                              'Z' if value == ('imm', 0) and self.is_65c02 else None)
                if source:
                    self._replace(ins, f'ST{source} {ins.operand}')
                    return True
            # --- shift in memory that changes nothing (0) ---
            if op in ('ASL', 'LSR', 'ROL', 'ROR') and st.mem.get(ins.key) is not None:
                after = seg._transfer(ins, st)      # (a value that stays is a number: the carry is known)
                if after.mem.get(ins.key) == st.mem[ins.key] and nz_ok(after.nz) and ('C' not in lo or st.c == after.c):
                    self._delete(ins)
                    return True

            # --- operand with a known value → immediate ---
            value = seg.known_src_value(ins, st) if op in _VALUE_OPS else None
            if ins.value is None and is_imm(value):
                self._replace(ins, f'{op} #${value[1]:02X}')
                return True

            # --- compare with zero whose flags are already set ---
            if op in ('CMP', 'CPX', 'CPY') and ins.value == ('imm', 0):
                r = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]
                rv = st.reg.get(r)
                if rv is not None and st.nz == rv and ('C' not in lo or st.c == 1):
                    self._delete(ins)
                    return True

            # --- CMP n → CPX n when X holds the same value: A may be free then ---
            if op == 'CMP' and mode in ('imm', 'abs'):
                other = next((x for x in 'XY' if x in st.reg and st.reg[x] == st.reg.get('A')), None)
                if other:
                    self._replace(ins, f'CP{other} {ins.operand}')
                    return True

            # --- PHr … PLr around a register that holds the same value again: both go; a number: LDr #n ---
            if op in ('PLA', 'PLX', 'PLY'):
                r = 'A' if op == 'PLA' else op[2]
                k = self._matching_push(seg, i)
                if k is not None:           # (PHA … PLX moves the value, too; what PHP pushed is never in a register)
                    if st.stack[-1] == st.reg.get(r) and nz_ok(st.reg.get(r)):
                        self._delete(seg.ins[k])
                        self._delete(ins)
                        return True
                    operand: str | None = (f'#${st.stack[-1][1]:02X}' if is_imm(st.stack[-1])
                                           else self._immediate_spelling(seg, st.stack[-1]))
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
            if op in STORE_OPS and mode == 'abs':
                v = ('imm', 0) if op == 'STZ' else st.reg.get(op[2])
                if v is not None and st.mem.get(ins.key) == v:
                    self._delete(ins)
                    return True
            # a zero, also into a volatile variable: one write as before (the code generator does the same)
            if op in STORE_OPS and st.reg.get(op[2]) == ('imm', 0):
                if self.is_65c02:
                    if mode in ('abs', 'absx'):
                        self._replace(ins, f'STZ {ins.operand}')
                        return True
                elif op == 'STA' and mode == 'abs':
                    for o in 'XY':
                        if st.reg.get(o) == ('imm', 0):
                            self._replace(ins, f'ST{o} {ins.operand}')
                            return True

            # --- other dead register-only instructions ---
            if (op in _PURE_REG_OPS or op in ON_A_OPS and mode in ('imp', 'acc')) and not ins.volatile:
                if not use_def(ins)[1] & lo:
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
            op, operand = split_instruction(line.partition(';')[0])
            if op != ins.op or operand != ins.operand:
                old = ins
                ins = Ins(old.idx, op, operand)
                ins.proc = proc
                self.resolver.annotate(ins, line)
                # a branch turned into JMP keeps its target, but does not fall through
                ins.target, ins.side_lo, ins.side_mem = old.target, old.side_lo, old.side_mem
                ins.falls = ins.op != 'JMP'     # (no rule changes a JMP, BRA or RTS)
            changed.append(ins)
        seg.ins[first:last + 1] = changed
        del seg.st_in[first + 1:]
        # liveness: from the last changed instruction up, until it does not differ any more
        k = first + len(changed)
        lo, mo = (seg.tail_lo, seg.tail_mem) if k >= len(seg.ins) else self._live_before(seg.ins[k])
        for k in range(k - 1, -1, -1):
            ins = seg.ins[k]
            if not ins.falls:
                lo, mo = frozenset(), _NO_MEM
            live_out, mem_out = lo | ins.side_lo, _mem_union(mo, ins.side_mem)
            if k < first and live_out == ins.live_out and mem_out == ins.mem_out:
                break
            ins.live_out, ins.mem_out = live_out, mem_out
            lo, mo = self._live_before(ins)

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
            # (two registers with the same fact ('off', key, n) hold the same value, too)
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
        todo = LoopPass(self.code, self.flow, facts, self.live_in, cast(Routines, self.routines), self.results, self.lost)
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
                while again:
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
def optimize_registers(code: list[str], *, is_65c02: bool, volatile_labels: Collection[str] = frozenset(),
                       results: Mapping[str, int] = {}, private: Collection[str] = frozenset(), scratch: Collection[str] = frozenset(),
                       transient: Collection[str] = frozenset()) -> list[str]:
    """See module docstring.  results: bytes of the result of the routines, 0 for a procedure; private: variables used only by the main program or only by
    one handler, so that no interrupt changes them; scratch: those of them that lose their value at
    the end of a routine (the others can be initialized by the main program); transient: global and static
    variables whose value nobody needs behind a routine."""
    lines: list[str] = []
    for element in code:
        lines.extend(element.split('\n'))
    return _Optimizer(lines, is_65c02, volatile_labels, results, private, scratch, transient).run()
