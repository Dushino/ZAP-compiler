# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

"""asm_model.py — model of the generated 6502/65C02 instructions, shared by regopt.py
(values and liveness inside segments) and asm_flow.py (control flow, routines, loops)."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Collection, TypeGuard, cast

LABEL_RE = re.compile(r'^[A-Za-z_@.][\w$@.]*:')
EQU_RE = re.compile(r'^([A-Za-z_][\w$]*)\s*=\s*(.+)$')
SYMOFF_RE = re.compile(r'^([A-Za-z_][\w$]*)\s*(?:([+-])\s*(\$[0-9A-Fa-f]+|%[01]+|\d+))?$')

BRANCH_FLAG: dict[str, str] = {'BEQ': 'Z', 'BNE': 'Z', 'BCC': 'C', 'BCS': 'C',
                                'BMI': 'N', 'BPL': 'N', 'BVC': 'V', 'BVS': 'V'}
ALL: frozenset[str] = frozenset({'A', 'X', 'Y', 'N', 'Z', 'C', 'V'})
NZ: frozenset[str] = frozenset({'N', 'Z'})
# Comment that marks an instruction accessing volatile data through a pointer (PEEK / POKE,
# `volatile byte ^p`): the access is never removed, merged with another one or reused.
VOLATILE_MARK = '; volatile access'
FLAGS: frozenset[str] = frozenset({'N', 'Z', 'C', 'V'})
MEM_READ_OPS: frozenset[str] = frozenset({
    'LDA', 'LDX', 'LDY', 'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP', 'CPX', 'CPY', 'BIT',
    'ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC', 'TRB', 'TSB'})
MEM_WRITE_OPS: frozenset[str] = frozenset({
    'STA', 'STX', 'STY', 'STZ', 'ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC', 'TRB', 'TSB'})
STORE_OPS: frozenset[str] = frozenset({'STA', 'STX', 'STY', 'STZ'})
KNOWN_OPS: frozenset[str] = frozenset({
    'LDA', 'LDX', 'LDY', 'STA', 'STX', 'STY', 'STZ', 'TAX', 'TAY', 'TXA', 'TYA', 'TSX', 'TXS',
    'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP', 'CPX', 'CPY', 'BIT', 'ASL', 'LSR', 'ROL', 'ROR',
    'INC', 'DEC', 'INA', 'DEA', 'INX', 'DEX', 'INY', 'DEY', 'CLC', 'SEC', 'CLV', 'CLD', 'SED',
    'CLI', 'SEI', 'PHA', 'PHX', 'PHY', 'PHP', 'PLA', 'PLX', 'PLY', 'PLP', 'TRB', 'TSB', 'NOP',
    'JMP', 'JSR', 'RTS', 'RTI', 'BRK', 'BRA'} | set(BRANCH_FLAG))


# Parse a ca65 numeric literal ($hex, %bin, decimal), or None.
def parse_num(text: str) -> int | None:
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


class Ins:
    """One instruction line inside a segment."""
    __slots__ = ('idx', 'op', 'operand', 'mode', 'value', 'key', 'volatile', 'base', 'uid',
                 'live_out', 'mem_out', 'proc', 'proc_local', 'side_lo', 'side_mem', 'falls', 'routine',
                 'marked', 'in_asm', 'target')
    _next_uid = 0

    def __init__(self, idx: int, op: str, operand: str | None) -> None:
        self.idx = idx
        self.op = op
        self.operand = operand
        self.mode = _mode(operand)
        # value number of an immediate operand, None for every other mode
        self.value: tuple | None = imm_value(cast(str, operand)) if self.mode == 'imm' else None
        # canonical memory key of the operand: a variable, the beginning of an indexed one, or a pointer; a direct operand
        # has one exactly when it is not volatile
        self.key: tuple | None = None
        self.volatile = False      # VOLATILE / PORT / fixed address / unresolvable operand; also a pointer access with VOLATILE_MARK
        self.marked = False        # line carries VOLATILE_MARK
        self.base: str | None = None       # resolved base symbol
        self.proc: str = ''        # enclosing procedure label (last non-__ZAP_ label)
        self.proc_local = False    # operand is a slot-shared local of self.proc
        self.live_out: frozenset[str] = ALL                    # set by the global liveness pass
        self.mem_out: tuple[bool, frozenset] = (True, frozenset())
        # liveness coming from successors other than the next instruction (branch target, exit)
        self.side_lo: frozenset[str] = frozenset()
        self.side_mem: tuple[bool, frozenset] = (False, frozenset())
        self.falls = True                  # control may continue with the next instruction
        self.routine: Any = None           # JSR: asm_flow.Routine, None when unknown
        self.in_asm = False                # written by the user in an ASM block
        self.target = ''                   # label of a jump, branch or call
        Ins._next_uid += 1
        self.uid = Ins._next_uid


# Mnemonic (upper case) and operand of the code of an instruction line (without its comment).
def split_instruction(code: str) -> tuple[str, str | None]:
    """The operand keeps its spaces (`#<(label + 1)` of an asm block)."""
    parts = code.split(None, 1)
    return parts[0].upper(), parts[1].strip() if len(parts) > 1 else None


# Addressing mode from the operand text.
@lru_cache(maxsize=None)
def _mode(operand: str | None) -> str:
    """imp / acc / imm / abs / absx / absy / ind / indx / indy."""
    if operand is None:
        return 'imp'
    u = operand.upper().replace(' ', '')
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


# Value number of an immediate operand ('#$12', '#<LABEL', ...).
def imm_value(operand: str) -> tuple:
    """Numeric immediates compare by value, symbolic ones by normalised text."""
    text = operand.strip()[1:].replace(' ', '').upper()
    n = parse_num(text)
    if n is not None:
        return ('imm', n & 0xFF)
    return ('sym', text)


# True for a numeric immediate value number.
def is_imm(v: tuple | None) -> TypeGuard[tuple]:
    """('imm', n) values can be folded."""
    return v is not None and v[0] == 'imm'


class Resolver:
    """Resolves operand symbols through equates to canonical memory keys."""

    def __init__(self, lines: list[str], volatile_labels: Collection[str]) -> None:
        self.equ: dict[str, str] = {}
        self._known: dict[tuple, tuple] = {}        # (operand, procedure) → volatile, base, key, proc_local
        self.volatile_labels = {v.upper() for v in volatile_labels}
        for line in lines:
            code = line.split(';', 1)[0].strip()
            m = EQU_RE.match(code)
            if m and not code.endswith(':'):
                self.equ[m.group(1).upper()] = m.group(2).strip()

    # Follow equates: (base, offset, numeric?).
    def resolve(self, sym: str, off: int = 0, depth: int = 0) -> tuple[str | None, int, bool]:
        """Resolve sym+off to a base symbol (or a numeric address)."""
        if depth > 20 or sym not in self.equ:
            return sym, off, False
        expr = self.equ[sym].replace(' ', '')
        n = parse_num(expr)
        if n is not None:
            return None, n + off, True
        m = SYMOFF_RE.match(expr)
        if not m:
            return sym, off, False
        o2 = cast(int, parse_num(m.group(3))) if m.group(3) else 0       # (SYMOFF_RE takes only numbers)
        return self.resolve(m.group(1).upper(), off - o2 if m.group(2) == '-' else off + o2, depth + 1)

    # Fill key / volatile / local of an instruction from its operand and the mark of its line.
    def annotate(self, ins: Ins, line: str) -> None:
        """Memory operands only (immediates, implied and branch targets are skipped).  The optimiser reads
        the same lines again and again, so the result for an operand is kept.  VOLATILE_MARK makes the
        access volatile (the compiler writes it only behind accesses through a pointer)."""
        if ins.mode in ('imp', 'acc', 'imm') or ins.op in ('JMP', 'JSR', 'BRA') or ins.op in BRANCH_FLAG:
            return
        place = (ins.operand, ins.proc)
        known = self._known.get(place)
        if known is None:
            self._annotate_operand(ins)
            self._known[place] = ins.volatile, ins.base, ins.key, ins.proc_local
        else:
            ins.volatile, ins.base, ins.key, ins.proc_local = known
        if VOLATILE_MARK in line:
            ins.volatile = ins.marked = True

    # The same for an operand that is seen for the first time.
    def _annotate_operand(self, ins: Ins) -> None:
        """A new instruction: nothing is filled yet."""
        o = (ins.operand or '').upper().replace(' ', '')
        if ins.mode in ('absx', 'absy'):
            o = o[:-2]
        elif ins.mode in ('indy', 'indx'):
            o = o[1:-3]
        elif ins.mode == 'ind':
            o = o[1:-1]
        n = parse_num(o)
        if n is not None:
            ins.volatile = True
            return
        m = SYMOFF_RE.match(o)
        if not m:
            ins.volatile = True
            return
        name = m.group(1)
        off = parse_num(m.group(3)) if m.group(3) else 0
        if m.group(2) == '-':
            off = -(off or 0)
        if name in self.volatile_labels:
            ins.volatile = True
            return
        base, off, numeric = self.resolve(name, off or 0)
        if numeric or base is None or base in self.volatile_labels:
            ins.volatile = True
            return
        ins.base = base
        ins.key = (base, off)
        ins.proc_local = (bool(ins.proc) and name.startswith(ins.proc + '$')
                          and base.startswith('__LVSLOT'))


# Register / flag use and definition sets of an instruction.
def use_def(ins: Ins) -> tuple[frozenset[str], frozenset[str]]:
    """Conservative for anything unusual (use everything)."""
    return _use_def(ins.op, ins.mode)


# The same for a mnemonic and an addressing mode.
@lru_cache(maxsize=None)
def _use_def(op: str, mode: str) -> tuple[frozenset[str], frozenset[str]]:
    """There are only a few hundred of them."""
    use: set[str] = set()
    d: set[str] = set()
    if mode in ('absx', 'indx'):
        use.add('X')
    if mode in ('absy', 'indy'):
        use.add('Y')
    if op in ('LDA', 'LDX', 'LDY'):
        d |= {op[2]} | NZ
    elif op in ('STA', 'STX', 'STY'):
        use.add(op[2])
    elif op == 'STZ':
        pass
    elif op in ('TAX', 'TAY'):
        use.add('A'); d |= {op[2]} | NZ
    elif op in ('TXA', 'TYA'):
        use.add(op[1]); d |= {'A'} | NZ
    elif op == 'TSX':
        d |= {'X'} | NZ
    elif op == 'TXS':
        use.add('X')
    elif op in ('ADC', 'SBC'):
        use |= {'A', 'C'}; d |= {'A', 'C', 'V'} | NZ
    elif op in ('AND', 'ORA', 'EOR'):
        use.add('A'); d |= {'A'} | NZ
    elif op == 'CMP':
        use.add('A'); d |= {'C'} | NZ
    elif op == 'CPX':
        use.add('X'); d |= {'C'} | NZ
    elif op == 'CPY':
        use.add('Y'); d |= {'C'} | NZ
    elif op == 'BIT':
        use.add('A'); d |= {'Z'} if mode == 'imm' else {'Z', 'N', 'V'}
    elif op in ('ASL', 'LSR', 'ROL', 'ROR'):
        if mode in ('imp', 'acc'):
            use.add('A'); d.add('A')
        if op in ('ROL', 'ROR'):
            use.add('C')
        d |= {'C'} | NZ
    elif op in ('INC', 'DEC'):
        if mode in ('imp', 'acc'):
            use.add('A'); d.add('A')
        d |= NZ
    elif op in ('INA', 'DEA'):
        use.add('A'); d |= {'A'} | NZ
    elif op in ('INX', 'DEX'):
        use.add('X'); d |= {'X'} | NZ
    elif op in ('INY', 'DEY'):
        use.add('Y'); d |= {'Y'} | NZ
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
        d |= {'A'} | NZ
    elif op == 'PLX':
        d |= {'X'} | NZ
    elif op == 'PLY':
        d |= {'Y'} | NZ
    elif op == 'PLP':
        d |= {'N', 'Z', 'C', 'V'}
    elif op in BRANCH_FLAG:
        use.add(BRANCH_FLAG[op])
    elif op in ('TRB', 'TSB'):
        use.add('A'); d.add('Z')
    elif op in ('NOP', 'CLD', 'SED', 'CLI', 'SEI', 'JMP', 'BRA', 'RTS'):
        pass            # (what the target / caller needs is known from the successors)
    elif op == 'RTI':
        use |= {'A', 'X', 'Y'}; d |= FLAGS     # (the flags come back from the stack)
    else:
        use |= ALL     # JSR of an unknown routine, BRK, unknown: everything is used
    return frozenset(use), frozenset(d)


# (reads memory, writes memory) of an instruction with a memory operand.
def mem_rw(ins: Ins) -> tuple[bool, bool]:
    """Immediate / implied / control-flow instructions touch no data memory here."""
    return _mem_rw(ins.op, ins.mode)


# The same for a mnemonic and an addressing mode.
@lru_cache(maxsize=None)
def _mem_rw(op: str, mode: str) -> tuple[bool, bool]:
    """See mem_rw()."""
    if mode in ('imp', 'acc', 'imm') or op in ('JMP', 'JSR', 'BRA') or op in BRANCH_FLAG:
        return False, False
    return op in MEM_READ_OPS, op in MEM_WRITE_OPS
