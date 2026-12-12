# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""regopt.py — register / flag / memory value tracking pass for ZAP compiler output (-O1).

One generic pass instead of many local peephole patterns.  The code is split into
segments: maximal runs of instructions between barriers (labels, ASM blocks,
directives).  Conditional branches do not end a segment — the fall-through path keeps
the state.  Inside a segment the pass computes

  * forward:  value numbers held by A/X/Y, memory cells, the stack, N/Z and C;
  * backward: liveness of A/X/Y/N/Z/C/V and of memory cells
              (everything is live at the segment end, at branches and at JSR);

and applies, one at a time and re-analysing after every change, until nothing changes:

  * redundant load (register already holds the value — numeric or symbolic immediate,
    memory cell, indirect read) → removed;
  * load of a value another register holds → transfer (TAX/TAY/TXA/TYA);
  * redundant transfer → removed;
  * dead register-only instruction (no live result, no side effect) → removed;
  * load that only re-creates N/Z already valid → removed;
  * CMP/CPX/CPY #0 whose N/Z already reflect the register → removed;
  * redundant CLC/SEC → removed;
  * store of the value the cell already holds, or store overwritten before any read
    → removed (any non-volatile variable; memory is live at JSR / RTS / indirect access);
  * STA of a known zero → STZ (65C02) or STX/STY of a register holding zero (6502).

Safety rules: nothing is carried across a label (no loop-carried assumptions); VOLATILE,
PORT and fixed-address memory is never tracked (`volatile_labels`) — variables shared with
an interrupt handler must be declared VOLATILE; ASM blocks are opaque.

Usage (compiler_pipeline.py, -O1 only):
    cg.code = optimize_registers(cg.code, is_65c02=cg.is_65c02,
                                 volatile_labels=cg.volatile_labels | cg.port_labels | cg.fixed_address_labels)
"""

from __future__ import annotations

import bisect
import re
from typing import TypeGuard, cast

_LABEL_RE = re.compile(r'^[A-Za-z_@.][\w$@.]*:')
_EQU_RE = re.compile(r'^([A-Za-z_][\w$]*)\s*=\s*(.+)$')
_SYMOFF_RE = re.compile(r'^([A-Za-z_][\w$]*)\s*(?:([+-])\s*(\$[0-9A-Fa-f]+|%[01]+|\d+))?$')

_BRANCH_FLAG: dict[str, str] = {'BEQ': 'Z', 'BNE': 'Z', 'BCC': 'C', 'BCS': 'C',
                                'BMI': 'N', 'BPL': 'N', 'BVC': 'V', 'BVS': 'V'}
_ALL: frozenset[str] = frozenset({'A', 'X', 'Y', 'N', 'Z', 'C', 'V'})
_NZ: frozenset[str] = frozenset({'N', 'Z'})
# Comment that marks an instruction accessing volatile data through a pointer (PEEK / POKE,
# `volatile byte ^p`): the access is never removed, merged with another one or reused.
VOLATILE_MARK = '; volatile access'
# 65C02 instructions with the (zp) addressing mode
_IND_OPS: frozenset[str] = frozenset({'LDA', 'STA', 'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP'})
_FLAGS: frozenset[str] = frozenset({'N', 'Z', 'C', 'V'})
# Runtime math routines work only with __MATH0/1 and __TMPn; those up to 16 bits return in A/X.
_MATH_ROUTINE_RE = re.compile(r'^(?:__)?(?:(?:MUL|DIV|MOD)\d+(?:_\d+)?(?:_AX?)?|(?:ADD|SUB|LSHIFT|RSHIFT|NEG)32)$')
_MATH16_ROUTINE_RE = re.compile(r'^__(?:MUL|DIV|MOD)(?:8|16)(?:_\d+)?(?:_AX?)?$')
_MEM_READ_OPS: frozenset[str] = frozenset({
    'LDA', 'LDX', 'LDY', 'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP', 'CPX', 'CPY', 'BIT',
    'ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC', 'TRB', 'TSB'})
_MEM_WRITE_OPS: frozenset[str] = frozenset({
    'STA', 'STX', 'STY', 'STZ', 'ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC', 'TRB', 'TSB'})
_STORE_OPS: frozenset[str] = frozenset({'STA', 'STX', 'STY', 'STZ'})
_KNOWN_OPS: frozenset[str] = frozenset({
    'LDA', 'LDX', 'LDY', 'STA', 'STX', 'STY', 'STZ', 'TAX', 'TAY', 'TXA', 'TYA', 'TSX', 'TXS',
    'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP', 'CPX', 'CPY', 'BIT', 'ASL', 'LSR', 'ROL', 'ROR',
    'INC', 'DEC', 'INA', 'DEA', 'INX', 'DEX', 'INY', 'DEY', 'CLC', 'SEC', 'CLV', 'CLD', 'SED',
    'CLI', 'SEI', 'PHA', 'PHX', 'PHY', 'PHP', 'PLA', 'PLX', 'PLY', 'PLP', 'TRB', 'TSB', 'NOP',
    'JMP', 'JSR', 'RTS', 'RTI', 'BRK', 'BRA'} | set(_BRANCH_FLAG))
# Instructions whose only effects are register / flag results (removable when dead).
_PURE_REG_OPS: frozenset[str] = frozenset({
    'LDA', 'LDX', 'LDY', 'TAX', 'TAY', 'TXA', 'TYA', 'TSX', 'ADC', 'SBC', 'AND', 'ORA', 'EOR',
    'CMP', 'CPX', 'CPY', 'BIT', 'INX', 'DEX', 'INY', 'DEY', 'INA', 'DEA', 'CLC', 'SEC', 'CLV'})


# Parse a ca65 numeric literal ($hex, %bin, decimal), or None.
def _parse_num(text: str) -> int | None:
    """Return the integer value of a numeric literal."""
    t = text.strip()
    try:
        if t.startswith('$'):
            return int(t[1:], 16)
        if t.startswith('%'):
            return int(t[1:], 2)
        return int(t, 10)
    except ValueError:
        return None


class _Ins:
    """One instruction line inside a segment."""
    __slots__ = ('idx', 'op', 'operand', 'mode', 'key', 'volatile', 'base', 'uid',
                 'live_out', 'mem_out', 'proc', 'proc_local', 'side_lo', 'side_mem', 'falls', 'callee_lo',
                 'marked')
    _next_uid = 0

    def __init__(self, idx: int, op: str, operand: str | None) -> None:
        self.idx = idx
        self.op = op
        self.operand = operand
        self.mode = self._mode()
        self.key: tuple | None = None      # canonical memory key of the operand (direct or pointer)
        self.volatile = False      # VOLATILE / PORT / fixed address / unresolvable operand
        self.marked = False        # line carries VOLATILE_MARK
        self.base: str | None = None       # resolved base symbol
        self.proc: str = ''        # enclosing procedure label (last non-__ZAP_ label)
        self.proc_local = False    # operand is a slot-shared local of self.proc
        self.live_out: frozenset[str] = _ALL                    # set by the global liveness pass
        self.mem_out: tuple[bool, frozenset] = (True, frozenset())
        # liveness coming from successors other than the next instruction (branch target, exit)
        self.side_lo: frozenset[str] = frozenset()
        self.side_mem: tuple[bool, frozenset] = (False, frozenset())
        self.falls = True                  # control may continue with the next instruction
        self.callee_lo: frozenset[str] | None = None       # JSR: live at the entry of the routine
        _Ins._next_uid += 1
        self.uid = _Ins._next_uid

    # Addressing mode from the operand text.
    def _mode(self) -> str:
        """imp / acc / imm / abs / absx / absy / ind / indx / indy."""
        o = self.operand
        if o is None:
            return 'imp'
        u = o.upper().replace(' ', '')
        if u == 'A':
            return 'acc'
        if u.startswith('#'):
            return 'imm'
        if u.startswith('('):
            if u.endswith('),Y'):
                return 'indy'
            if u.endswith(',X)'):
                return 'indx'
            return 'ind'
        if u.endswith(',X'):
            return 'absx'
        if u.endswith(',Y'):
            return 'absy'
        return 'abs'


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


# Value number of an immediate operand ('#$12', '#<LABEL', ...).
def _imm_value(operand: str) -> tuple:
    """Numeric immediates compare by value, symbolic ones by normalised text."""
    text = operand.strip()[1:].replace(' ', '').upper()
    n = _parse_num(text)
    if n is not None:
        return ('imm', n & 0xFF)
    return ('sym', text)


# True for a numeric immediate value number.
def _is_imm(v: tuple | None) -> TypeGuard[tuple]:
    """('imm', n) values can be folded."""
    return v is not None and v[0] == 'imm'


class _Resolver:
    """Resolves operand symbols through equates to canonical memory keys."""

    def __init__(self, lines: list[str], volatile_labels: set[str]) -> None:
        self.equ: dict[str, str] = {}
        self.volatile_labels = {v.upper() for v in volatile_labels}
        for line in lines:
            code = line.split(';', 1)[0].strip()
            m = _EQU_RE.match(code)
            if m and not code.endswith(':'):
                self.equ[m.group(1).upper()] = m.group(2).strip()

    # Follow equates: (base, offset, numeric?).
    def _resolve(self, sym: str, off: int, depth: int = 0) -> tuple[str | None, int, bool]:
        """Resolve sym+off to a base symbol (or a numeric address)."""
        if depth > 20 or sym not in self.equ:
            return sym, off, False
        expr = self.equ[sym].replace(' ', '')
        n = _parse_num(expr)
        if n is not None:
            return None, n + off, True
        m = _SYMOFF_RE.match(expr)
        if not m:
            return sym, off, False
        o2 = _parse_num(m.group(3)) if m.group(3) else 0
        if m.group(2) == '-':
            o2 = -(o2 or 0)
        return self._resolve(m.group(1).upper(), off + (o2 or 0), depth + 1)

    # Fill key / volatile / local of an instruction from its operand.
    def annotate(self, ins: _Ins) -> None:
        """Memory operands only (immediates, implied and branch targets are skipped)."""
        if ins.mode in ('imp', 'acc', 'imm') or ins.op in ('JMP', 'JSR', 'BRA') or ins.op in _BRANCH_FLAG:
            return
        o = (ins.operand or '').upper().replace(' ', '')
        if ins.mode in ('absx', 'absy'):
            o = o[:-2]
        elif ins.mode in ('indy', 'indx'):
            o = o[1:-3]
        elif ins.mode == 'ind':
            o = o[1:-1]
        n = _parse_num(o)
        if n is not None:
            ins.volatile = True
            return
        m = _SYMOFF_RE.match(o)
        if not m:
            ins.volatile = True
            return
        name = m.group(1)
        off = _parse_num(m.group(3)) if m.group(3) else 0
        if m.group(2) == '-':
            off = -(off or 0)
        if name in self.volatile_labels:
            ins.volatile = True
            return
        base, off, numeric = self._resolve(name, off or 0)
        if numeric or base is None or base in self.volatile_labels:
            ins.volatile = True
            return
        ins.base = base
        ins.key = (base, off)
        ins.proc_local = (bool(ins.proc) and name.startswith(ins.proc + '$')
                          and base.startswith(('__LVSLOT', '__BSSSLOT')))


# Register / flag use and definition sets of an instruction.
def _use_def(ins: _Ins) -> tuple[set[str], set[str]]:
    """Conservative for anything unusual (use everything)."""
    op, mode = ins.op, ins.mode
    use: set[str] = set()
    d: set[str] = set()
    if mode in ('absx', 'indx'):
        use.add('X')
    if mode in ('absy', 'indy'):
        use.add('Y')
    if op in ('LDA', 'LDX', 'LDY'):
        d |= {op[2]} | _NZ
    elif op in ('STA', 'STX', 'STY'):
        use.add(op[2])
    elif op == 'STZ':
        pass
    elif op in ('TAX', 'TAY'):
        use.add('A'); d |= {op[2]} | _NZ
    elif op in ('TXA', 'TYA'):
        use.add(op[1]); d |= {'A'} | _NZ
    elif op == 'TSX':
        d |= {'X'} | _NZ
    elif op == 'TXS':
        use.add('X')
    elif op in ('ADC', 'SBC'):
        use |= {'A', 'C'}; d |= {'A', 'C', 'V'} | _NZ
    elif op in ('AND', 'ORA', 'EOR'):
        use.add('A'); d |= {'A'} | _NZ
    elif op == 'CMP':
        use.add('A'); d |= {'C'} | _NZ
    elif op == 'CPX':
        use.add('X'); d |= {'C'} | _NZ
    elif op == 'CPY':
        use.add('Y'); d |= {'C'} | _NZ
    elif op == 'BIT':
        use.add('A'); d |= {'Z'} if mode == 'imm' else {'Z', 'N', 'V'}
    elif op in ('ASL', 'LSR', 'ROL', 'ROR'):
        if mode in ('imp', 'acc'):
            use.add('A'); d.add('A')
        if op in ('ROL', 'ROR'):
            use.add('C')
        d |= {'C'} | _NZ
    elif op in ('INC', 'DEC'):
        if mode in ('imp', 'acc'):
            use.add('A'); d.add('A')
        d |= _NZ
    elif op in ('INA', 'DEA'):
        use.add('A'); d |= {'A'} | _NZ
    elif op in ('INX', 'DEX'):
        use.add('X'); d |= {'X'} | _NZ
    elif op in ('INY', 'DEY'):
        use.add('Y'); d |= {'Y'} | _NZ
    elif op in ('CLC', 'SEC'):
        d.add('C')
    elif op == 'CLV':
        d.add('V')
    elif op == 'PHA':
        use.add('A')
    elif op == 'PHX':
        use.add('X')
    elif op == 'PHY':
        use.add('Y')
    elif op == 'PHP':
        use |= {'N', 'Z', 'C', 'V'}
    elif op == 'PLA':
        d |= {'A'} | _NZ
    elif op == 'PLX':
        d |= {'X'} | _NZ
    elif op == 'PLY':
        d |= {'Y'} | _NZ
    elif op == 'PLP':
        d |= {'N', 'Z', 'C', 'V'}
    elif op in _BRANCH_FLAG:
        use.add(_BRANCH_FLAG[op])
    elif op in ('TRB', 'TSB'):
        use.add('A'); d.add('Z')
    elif op in ('NOP', 'CLD', 'SED', 'CLI', 'SEI', 'JMP', 'BRA', 'RTS'):
        pass            # (what the target / caller needs is known from the successors)
    else:
        use |= _ALL     # JSR of an unknown routine, RTI, BRK, unknown: everything is used
    return use, d


# (reads memory, writes memory) of an instruction with a memory operand.
def _mem_rw(ins: _Ins) -> tuple[bool, bool]:
    """Immediate / implied / control-flow instructions touch no data memory here."""
    if ins.mode in ('imp', 'acc', 'imm') or ins.op in ('JMP', 'JSR', 'BRA') or ins.op in _BRANCH_FLAG:
        return False, False
    return ins.op in _MEM_READ_OPS, ins.op in _MEM_WRITE_OPS


class _Segment:
    """Instructions of one segment plus forward/backward analysis results."""

    def __init__(self, ins: list[_Ins]) -> None:
        self.ins = ins
        self.st_in: list[_State] = []
        # liveness at the entry of the code that follows the segment
        self.pos = 0                       # where the search for a rewrite continues
        self.tail_lo: frozenset[str] = _ALL
        self.tail_mem: tuple[bool, frozenset] = (True, frozenset())

    # Pseudo memory key of an indirect access: (pointer, Y value).
    @staticmethod
    def _ind_key(ins: _Ins, st: _State) -> tuple | None:
        """Only (zp) and (zp),Y with a known Y."""
        if ins.mode not in ('ind', 'indy') or ins.key is None or ins.volatile:
            return None
        yv = ('imm', 0) if ins.mode == 'ind' else st.reg.get('Y')
        if yv is None:
            return None
        return ('*ind', ins.key, yv)

    # Value number an instruction reads from its operand (may record a fresh cell value).
    def _src_value(self, ins: _Ins, st: _State, fresh) -> tuple:
        """Immediate, direct or indirect memory value; fresh value otherwise."""
        if ins.mode == 'imm':
            return _imm_value(ins.operand or '#0')
        key = ins.key if (ins.mode == 'abs' and ins.key is not None and not ins.volatile) else self._ind_key(ins, st)
        if key is not None:
            v = st.mem.get(key)
            if v is None:
                v = fresh('m')
                st.mem[key] = v
            return v
        return fresh('m')

    # Known value of the operand without changing the state (None if unknown).
    def known_src_value(self, ins: _Ins, st: _State) -> tuple | None:
        """Used by the rewrite rules."""
        if ins.mode == 'imm':
            return _imm_value(ins.operand or '#0')
        if ins.volatile:
            return None
        if ins.mode == 'abs' and ins.key is not None:
            return st.mem.get(ins.key)
        key = self._ind_key(ins, st)
        return st.mem.get(key) if key is not None else None

    # Apply one instruction to a copy of the state.
    def _transfer(self, ins: _Ins, st_in: _State) -> _State:
        """Value numbering with simple constant folding (no ADC/SBC folding: D flag)."""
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
            st.mem = {k: x for k, x in st.mem.items() if k[0] != '*ind'}
            if ins.volatile:
                if mode in ('ind', 'indx', 'indy'):
                    st.mem = {}     # through a pointer: may hit any variable
                return
            if mode == 'abs' and ins.key is not None:
                st.mem[ins.key] = v
            elif mode in ('absx', 'absy') and ins.base is not None:
                st.mem = {k: x for k, x in st.mem.items() if k[0] != ins.base}
            else:
                ik = self._ind_key(ins, st_in)
                st.mem = {}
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
            v = ('imm', (cur[1] + delta) & 0xFF) if _is_imm(cur) else fresh()
            st.reg[r] = v
            st.nz = v
        elif op in ('INC', 'DEC', 'ASL', 'LSR', 'ROL', 'ROR', 'TRB', 'TSB') and mode not in ('imp', 'acc'):
            # memory read-modify-write
            cur = st.mem.get(ins.key) if (mode == 'abs' and ins.key is not None and not ins.volatile) else None
            nv = None
            if op in ('INC', 'DEC') and _is_imm(cur):
                nv = ('imm', (cur[1] + (1 if op == 'INC' else -1)) & 0xFF)
            nv = nv or fresh()
            store(nv)
            st.nz = nv if op not in ('TRB', 'TSB') else fresh('z')
            if op in ('ASL', 'LSR', 'ROL', 'ROR'):
                st.c = None
        elif op in ('ASL', 'LSR', 'ROL', 'ROR'):
            cur = st.reg.get('A')
            nv = nc = None
            if _is_imm(cur):
                x = cur[1]
                if op == 'ASL':
                    nv, nc = (x << 1) & 0xFF, x >> 7
                elif op == 'LSR':
                    nv, nc = x >> 1, x & 1
                elif op == 'ROL' and st.c is not None:
                    nv, nc = ((x << 1) | st.c) & 0xFF, x >> 7
                elif op == 'ROR' and st.c is not None:
                    nv, nc = (x >> 1) | (st.c << 7), x & 1
            v = ('imm', nv) if nv is not None else fresh()
            st.reg['A'] = v
            st.nz = v
            st.c = nc
        elif op in ('AND', 'ORA', 'EOR'):
            a = st.reg.get('A')
            b = self._src_value(ins, st, fresh)
            v = None
            if _is_imm(a) and _is_imm(b):
                x, y = a[1], b[1]
                v = ('imm', (x & y) if op == 'AND' else (x | y) if op == 'ORA' else (x ^ y))
            st.reg['A'] = v or fresh()
            st.nz = st.reg['A']
        elif op in ('ADC', 'SBC'):
            self._src_value(ins, st, fresh)
            st.reg['A'] = fresh()
            st.nz = st.reg['A']
            st.c = None
        elif op in ('CMP', 'CPX', 'CPY'):
            r = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]
            a = st.reg.get(r)
            b = self._src_value(ins, st, fresh)
            if mode == 'imm' and b == ('imm', 0):
                st.nz = a if a is not None else fresh('cmp')
                st.c = 1
            else:
                st.nz = fresh('cmp')
                st.c = int(a[1] >= b[1]) if (_is_imm(a) and _is_imm(b)) else None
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
        elif op in _BRANCH_FLAG or op in ('NOP', 'CLD', 'SED', 'CLI', 'SEI', 'CLV'):
            pass
        elif op == 'JSR':
            st.reg, st.mem, st.nz, st.c = {}, {}, None, None
        else:
            st = _State()   # JMP / BRA / RTS / RTI / BRK / unknown: nothing known afterwards
        return st

    # Forward value numbering (state is empty at the segment start), computed on demand.
    def state(self, i: int) -> _State:
        """State before instruction i."""
        while len(self.st_in) <= i:
            k = len(self.st_in)
            self.st_in.append(self._transfer(self.ins[k - 1], self.st_in[k - 1]) if k else _State())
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

    def __init__(self, lines: list[str], is_65c02: bool, volatile_labels: set[str]) -> None:
        self.lines: list[str | None] = list(lines)
        self.is_65c02 = is_65c02
        self.resolver = _Resolver(lines, volatile_labels)
        self.touched: list[int] = []        # line numbers changed by the last rewrite

    # Operand keys and volatility of an instruction.
    def _annotate(self, ins: _Ins, line: str) -> None:
        """The volatile mark of the line counts like a volatile operand."""
        self.resolver.annotate(ins)
        if VOLATILE_MARK in line:
            ins.volatile = ins.marked = True

    # Split the code into segments; also build the node list for the global liveness pass.
    def segments(self) -> list[_Segment]:
        """Labels, ASM blocks, directives and data lines are barriers.  Nodes:
        ('ins', _Ins) / ('label', name) / ('barrier', None)."""
        segs: list[_Segment] = []
        cur: list[_Ins] = []
        in_asm = False
        nodes: list[tuple[str, object]] = []
        self.nodes = nodes
        self.asm_calls: bool = False        # an ASM block calls a routine
        proc = ''
        for idx, line in enumerate(self.lines):
            if line is None:
                continue
            stripped = line.strip()
            if stripped == '; ASM_BLOCK_BEGIN':
                in_asm = True
            if in_asm:
                if re.match(r'(?:\w+:)?\s*(?:JSR|JMP)\b', stripped, re.IGNORECASE):
                    self.asm_calls = True
                if cur:
                    segs.append(_Segment(cur))
                    cur = []
                if not nodes or nodes[-1][0] != 'barrier':
                    nodes.append(('barrier', None))
                if stripped == '; ASM_BLOCK_END':
                    in_asm = False
                continue
            code = stripped.split(';', 1)[0].strip()
            if not code:
                continue
            m = _EQU_RE.match(code)
            if m and not code.endswith(':'):
                continue                   # equate: transparent
            if _LABEL_RE.match(code):
                if cur:
                    segs.append(_Segment(cur))
                    cur = []
                label, rest = code.split(':', 1)
                nodes.append(('label', label.strip()))
                if not label.strip().startswith('__ZAP_'):
                    proc = label.strip().upper()
                if rest.strip():
                    nodes.append(('barrier', None))   # instruction on a label line: opaque
                continue
            if code.startswith('.'):
                if cur:
                    segs.append(_Segment(cur))
                    cur = []
                if not code.lower().startswith('.segment'):
                    nodes.append(('barrier', None))   # data / other directive inside code
                continue
            parts = code.split(None, 1)
            op = parts[0].upper()
            if op not in _KNOWN_OPS:
                if cur:
                    segs.append(_Segment(cur))
                    cur = []
                nodes.append(('barrier', None))
                continue
            ins = _Ins(idx, op, parts[1].strip() if len(parts) > 1 else None)
            ins.proc = proc
            self._annotate(ins, line)
            cur.append(ins)
            nodes.append(('ins', ins))
        if cur:
            segs.append(_Segment(cur))
        return segs

    # Liveness before an instruction from the liveness after it.
    def _live_before(self, ins: _Ins, lo: frozenset[str], mo: tuple[bool, frozenset]
                     ) -> tuple[frozenset[str], tuple[bool, frozenset]]:
        """Transfer function shared by the global pass and the local update of a segment."""
        use, d = _use_def(ins)
        if ins.op == 'JSR':
            target: str = (ins.operand or '').strip().upper()
            if ins.callee_lo is None:
                return frozenset((lo - d) | use), _ALL_MEM
            out = lo - {'A', 'X'} - _FLAGS if _MATH16_ROUTINE_RE.match(target) else lo
            if not _MATH_ROUTINE_RE.match(target):
                return ins.callee_lo | out, _ALL_MEM
            # user variables are out of reach of the math routines
            return ins.callee_lo | out, (True, frozenset(
                k for k in self.all_keys if not _mem_live(mo, k)
                and (k in self.slot_only_keys or k not in self.scratch_keys and not k[0].startswith('__'))))
        mi = mo
        reads, writes = _mem_rw(ins)
        k = ins.key if ins.mode == 'abs' and not ins.volatile else None
        if writes and ins.op in _STORE_OPS and k is not None:
            mi = (True, mi[1] | {k}) if mi[0] else (False, mi[1] - {k})
        if ins.mode in ('ind', 'indx', 'indy'):
            mi = _ALL_MEM       # every indirect access reads its zero-page pointer
        elif reads:
            if k is None:
                mi = _ALL_MEM
            else:
                mi = (True, mi[1] - {k}) if mi[0] else (False, mi[1] | {k})
        return frozenset((lo - d) | use), mi

    # Backward liveness of registers/flags and memory over the whole code (all nodes).
    def global_liveness(self, flags_returned: frozenset[str] = frozenset()) -> None:
        """Successors: fall-through and branch/JMP targets that are known labels.
        Unknown targets, RTI/BRK, barriers and the end: everything live.  JSR: whatever is
        live at the entry of the called routine or after the call.  RTS: the registers;
        a flag only if some call in this code uses the flag it returns."""
        nodes = self.nodes
        # instruction uid -> liveness at the entry of the node that follows it
        self.entry_live: dict[int, tuple[frozenset[str], tuple[bool, frozenset]]] = {}
        if self.asm_calls:
            flags_returned = _FLAGS     # user assembler may test the flags after its JSR
        n = len(nodes)
        label_at: dict[str, int] = {}
        for i, (kind, val) in enumerate(nodes):
            if kind == 'label':
                label_at[str(val).upper()] = i
        succ: list[list[int]] = []
        exit_all: list[bool] = []
        for i, (kind, val) in enumerate(nodes):
            nxt = [i + 1] if i + 1 < n else []
            if kind != 'ins':
                succ.append(nxt)
                exit_all.append(kind == 'barrier' or not nxt)
                continue
            ins: _Ins = val  # type: ignore[assignment]
            op = ins.op
            if op in _BRANCH_FLAG or op in ('JMP', 'BRA'):
                tgt = (ins.operand or '').strip().upper()
                t = label_at.get(tgt)
                targets = [t] if t is not None and not tgt.startswith('(') else []
                if op in _BRANCH_FLAG:
                    succ.append(nxt + targets)
                else:
                    succ.append(targets)
                exit_all.append(not targets or (op in _BRANCH_FLAG and not nxt))
            elif op in ('RTS', 'RTI', 'BRK') or op not in _KNOWN_OPS:
                succ.append([])
                exit_all.append(True)
            else:
                succ.append(nxt)
                exit_all.append(not nxt)
        preds: list[list[int]] = [[] for _ in range(n)]
        for i, ss in enumerate(succ):
            for j in ss:
                preds[j].append(i)
        all_mem = _ALL_MEM
        # Slot-shared locals of a procedure are dead at its RTS, unless the slot is also
        # reached through a compiler temporary name (__TMP*/__MATH*, e.g. a LONG result).
        # __TMPn never carries a value out of a routine.
        scratch_keys: set[tuple] = set()
        tmp_keys: set[tuple] = set()
        math_keys: set[tuple] = set()
        proc_keys: dict[str, set[tuple]] = {}
        for kind, val in nodes:
            if kind != 'ins' or val.key is None:   # type: ignore[union-attr]
                continue
            opnd = (val.operand or '').upper().lstrip('(')   # type: ignore[union-attr]
            if opnd.startswith(('__TMP', '__MATH')):
                scratch_keys.add(val.key)          # type: ignore[union-attr]
                (tmp_keys if opnd.startswith('__TMP') else math_keys).add(val.key)   # type: ignore[union-attr]
            if val.proc_local:                     # type: ignore[union-attr]
                proc_keys.setdefault(val.proc, set()).add(val.key)   # type: ignore[union-attr]
        # slots used only by variables (never under a __TMP / __MATH name)
        self.slot_only_keys: set[tuple] = {k for ks in proc_keys.values() for k in ks} - scratch_keys
        rts_mem: dict[str, tuple[bool, frozenset]] = {
            p: (True, frozenset(k - scratch_keys | tmp_keys - math_keys)) for p, k in proc_keys.items()}
        rts_default: tuple[bool, frozenset] = (True, frozenset(tmp_keys - math_keys))
        live_in: list[frozenset[str]] = [frozenset()] * n
        mem_in: list[tuple[bool, frozenset]] = [(False, frozenset())] * n
        live_out: list[frozenset[str]] = [frozenset()] * n
        mem_out: list[tuple[bool, frozenset]] = [(False, frozenset())] * n
        callers: dict[int, list[int]] = {}      # entry label node -> JSR nodes
        callee: dict[int, int] = {}
        for i, (kind, val) in enumerate(nodes):
            if kind == 'ins' and val.op == 'JSR':          # type: ignore[union-attr]
                t = label_at.get((val.operand or '').strip().upper())   # type: ignore[union-attr]
                if t is not None:
                    callers.setdefault(t, []).append(i)
                    callee[i] = t
        rts_regs: frozenset[str] = (_ALL - _FLAGS) | flags_returned
        self.scratch_keys = scratch_keys
        self.all_keys: frozenset = frozenset(v.key for k, v in nodes            # type: ignore[union-attr]
                                             if k == 'ins' and v.key is not None)    # type: ignore[union-attr]
        work = list(range(n))
        in_work = [True] * n
        while work:
            i = work.pop()
            in_work[i] = False
            kind, val = nodes[i]
            lo: frozenset[str] = _ALL if exit_all[i] else frozenset()
            mo: tuple[bool, frozenset] = all_mem if exit_all[i] else (False, frozenset())
            if kind == 'ins' and val.op == 'RTS':                  # type: ignore[union-attr]
                lo = rts_regs
                mo = rts_mem.get(val.proc, rts_default)            # type: ignore[union-attr]
            elif kind == 'ins' and val.op in ('JMP', 'BRA') and (val.operand or '').strip() == '*':  # type: ignore[union-attr]
                lo = frozenset()                                   # endless loop: end of the program
            for j in succ[i]:
                lo = lo | live_in[j]
                mo = _mem_union(mo, mem_in[j])
            live_out[i] = lo
            mem_out[i] = mo
            if kind == 'barrier':
                li, mi = _ALL, all_mem
            elif kind == 'label':
                li, mi = lo, mo
            else:
                ins = val  # type: ignore[assignment]
                if i in callee:
                    ins.callee_lo = live_in[callee[i]]
                li, mi = self._live_before(ins, lo, mo)
            if li != live_in[i] or mi != mem_in[i]:
                live_in[i] = li
                mem_in[i] = mi
                for p in preds[i] + callers.get(i, []):
                    if not in_work[p]:
                        in_work[p] = True
                        work.append(p)
        used: frozenset[str] = flags_returned.union(*(
            live_out[i] & _FLAGS for i, (kind, val) in enumerate(nodes)
            if kind == 'ins' and val.op == 'JSR'                               # type: ignore[union-attr]
            and not _MATH16_ROUTINE_RE.match((val.operand or '').strip().upper())))  # type: ignore[union-attr]
        if used != flags_returned:
            self.global_liveness(used)
            return
        for i, (kind, val) in enumerate(nodes):
            if kind != 'ins':
                continue
            ins = val  # type: ignore[assignment]
            ins.live_out, ins.mem_out = live_out[i], mem_out[i]
            ins.falls = i + 1 in succ[i]
            side = [j for j in succ[i] if j != i + 1]
            if ins.op in ('RTS', 'JMP', 'BRA'):
                ins.side_lo, ins.side_mem = live_out[i], mem_out[i]
            elif exit_all[i]:
                ins.side_lo, ins.side_mem = _ALL, all_mem
            for j in side:
                ins.side_lo = ins.side_lo | live_in[j]
                ins.side_mem = _mem_union(ins.side_mem, mem_in[j])
            self.entry_live[ins.uid] = (live_in[i + 1], mem_in[i + 1]) if ins.falls else (frozenset(), (False, frozenset()))

    # Replace the instruction of a line, keeping its indentation.
    def _replace(self, ins: _Ins, text: str) -> None:
        """text is 'OP operand'."""
        line = self.lines[ins.idx] or ''
        indent = line[:len(line) - len(line.lstrip())] or '\t'
        self.lines[ins.idx] = indent + text + (f'\t{VOLATILE_MARK}' if ins.marked else '')
        self.touched.append(ins.idx)

    # Remove the instruction line.
    def _delete(self, ins: _Ins) -> None:
        """The line disappears from the output."""
        self.lines[ins.idx] = None
        self.touched.append(ins.idx)

    # LDX src … TXA with no other use of X → … LDA src.
    def _sink_ldx(self, seg: _Segment, i: int) -> bool:
        """X only carries a value to A.  src must still hold the same value at the TXA."""
        ldx = seg.ins[i]
        if _NZ & ldx.live_out or ldx.mode not in ('imm', 'abs', 'absy') or ldx.mode == 'abs' and ldx.key is None:
            return False
        value = seg.state(i + 1).reg.get('X') if i + 1 < len(seg.ins) else None
        y_value = seg.state(i).reg.get('Y')
        for j in range(i + 1, len(seg.ins)):
            ins = seg.ins[j]
            use, d = _use_def(ins)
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
            if 'X' in use or 'X' in d or ins.op in _BRANCH_FLAG or ins.op in ('JSR', 'JMP', 'BRA'):
                return False
            if ldx.mode == 'absy' and _mem_rw(ins)[1] and (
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
        for k in range(i + 1, j):
            m = ins[k]
            use, d = _use_def(m)
            if 'Y' in use or 'Y' in d or 'X' in d or m.op in _BRANCH_FLAG or m.op in ('JSR', 'JMP', 'BRA'):
                return False
            reads, writes = _mem_rw(m)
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
                return not (_NZ & lo) or (v is not None and st.nz == v)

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
                if r not in lo and (not (_NZ & lo) or (v is not None and st.nz == v)):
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
                if op == 'LDA' and i + 1 < len(seg.ins):
                    # LDA m / TAX → LDX m when A is not needed
                    nxt = seg.ins[i + 1]
                    if (nxt.op in ('TAX', 'TAY') and 'A' not in nxt.live_out
                            and mode in ('imm', 'abs', 'absy' if nxt.op == 'TAX' else 'absx')):
                        self._replace(nxt, f'LD{nxt.op[2]} {ins.operand}')
                        self._delete(ins)
                        return True
                continue

            # --- transfers ---
            if op in ('TAX', 'TAY', 'TXA', 'TYA'):
                src, dst = op[1], op[2]
                v = st.reg.get(src)
                if (v is not None and st.reg.get(dst) == v and nz_ok(v)) or (dst not in lo and not (_NZ & lo)):
                    self._delete(ins)
                    return True
                if op == 'TAY' and self._store_bytes_early(seg, i):
                    return True
                continue

            # --- INC m / DEC m ---
            if op in ('INC', 'DEC') and mode == 'abs' and ins.key is not None and not ins.volatile and i + 1 < len(seg.ins):
                nxt = seg.ins[i + 1]
                if {op, nxt.op} == {'INC', 'DEC'} and nxt.mode == 'abs' and nxt.key == ins.key and not (_NZ & nxt.live_out):
                    self._delete(ins)
                    self._delete(nxt)
                    return True

            # --- compare with zero whose flags are already set ---
            if op in ('CMP', 'CPX', 'CPY') and mode == 'imm' and _imm_value(ins.operand or '#1') == ('imm', 0):
                r = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]
                rv = st.reg.get(r)
                if rv is not None and st.nz == rv and ('C' not in lo or st.c == 1):
                    self._delete(ins)
                    return True

            # --- conditional branch with a known flag ---
            if op in _BRANCH_FLAG:
                flag = _BRANCH_FLAG[op]
                known: int | None = None
                if flag == 'C':
                    known = st.c
                elif flag in 'ZN':
                    nz = st.nz
                    if _is_imm(nz):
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
            if op in _STORE_OPS and mode == 'abs' and ins.key is not None and not ins.volatile:
                v = ('imm', 0) if op == 'STZ' else st.reg.get(op[2])
                if v is not None and st.mem.get(ins.key) == v:
                    self._delete(ins)
                    return True
                if not _mem_live(ins.mem_out, ins.key):
                    self._delete(ins)
                    return True
            if op in ('STX', 'STY') and st.reg.get(op[2]) == ('imm', 0) and self.is_65c02 and mode == 'abs' and not ins.volatile:
                self._replace(ins, f'STZ {ins.operand}')
                return True
            if op == 'STA' and st.reg.get('A') == ('imm', 0) and not ins.volatile:
                if self.is_65c02 and mode in ('abs', 'absx'):
                    self._replace(ins, f'STZ {ins.operand}')
                    return True
                if not self.is_65c02 and mode == 'abs':
                    for o in 'XY':
                        if st.reg.get(o) == ('imm', 0):
                            self._replace(ins, f'ST{o} {ins.operand}')
                            return True

            # --- other dead register-only instructions ---
            if op in _PURE_REG_OPS and not ins.volatile:
                use, d = _use_def(ins)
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
        changed: list[_Ins] = []
        proc = seg.ins[first].proc
        for ins in seg.ins[first:last + 1]:
            line = self.lines[ins.idx]
            if line is None:
                continue
            parts = line.split(';', 1)[0].split(None, 1)
            operand = parts[1].strip() if len(parts) > 1 else None
            if parts[0].upper() != ins.op or operand != ins.operand:
                old = ins
                ins = _Ins(old.idx, parts[0].upper(), operand)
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

    # Rounds: global liveness, then every segment is rewritten until nothing changes in it.
    def run(self) -> list[str]:
        """A rewrite never enlarges liveness at its segment entry (it relies only on values
        established inside the segment), so liveness facts of other segments computed in the
        same round stay conservative."""
        for _round in range(50):
            segs = self.segments()
            self.global_liveness()
            changed = False
            for seg in segs:
                seg.tail_lo, seg.tail_mem = self.entry_live[seg.ins[-1].uid]
                again = True
                while again and seg.ins:
                    again = False           # sweeps over the segment until one changes nothing
                    seg.pos = 0
                    while self.rewrite_once(seg):
                        again = changed = True
                        self._refresh(seg)
            if not changed:
                break
        return [ln for ln in self.lines if ln is not None]


# Entry point: optimise generated assembly lines.
def optimize_registers(code: list[str], *, is_65c02: bool, volatile_labels: set[str] | None = None) -> list[str]:
    """See module docstring."""
    lines: list[str] = []
    for element in code:
        lines.extend(element.split('\n'))
    return _Optimizer(lines, is_65c02, volatile_labels or set()).run()
