# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

"""asm_model.py — model of the generated 6502/65C02 instructions, shared by regopt.py
(values and liveness inside segments) and asm_flow.py (control flow, routines, loops)."""

from __future__ import annotations

import re
from functools import lru_cache
from itertools import count
from typing import Any, Collection, TypeGuard, cast

LABEL_RE = re.compile(r'^[A-Za-z_@.][\w$@.]*:')
EQU_RE = re.compile(r'^([A-Za-z_][\w$]*)\s*=\s*(.+)$')
# Operands in upper case without spaces: the part without index and parentheses; a name and the numbers added to it; names
_OPERAND_RE = re.compile(r'^\(?([^(),]+)(?:,[XY]|\)|\),Y|,X\))?$')
_PLACE_RE = re.compile(r'^([A-Z_][\w$]*)((?:[+-](?:\$[0-9A-F]+|%[01]+|\d+))*)$')
_TERM_RE = re.compile(r'([+-])([^+-]+)')
_NAME_RE = re.compile(r'(?<![\w$])[A-Z_][\w$]*')

BRANCH_FLAG: dict[str, str] = {'BEQ': 'Z', 'BNE': 'Z', 'BCC': 'C', 'BCS': 'C',
                                'BMI': 'N', 'BPL': 'N', 'BVC': 'V', 'BVS': 'V'}
ALL: frozenset[str] = frozenset({'A', 'X', 'Y', 'N', 'Z', 'C', 'V'})
NZ: frozenset[str] = frozenset({'N', 'Z'})
# Comment that marks an instruction accessing volatile data through a pointer (PEEK / POKE,
# `volatile byte ^p`): the access is never removed, merged with another one or reused.
VOLATILE_MARK = '; volatile access'
FLAGS: frozenset[str] = frozenset({'N', 'Z', 'C', 'V'})
# Registers and flags that an instruction reads and those that it sets, apart from the index of its operand.  An instruction
# without an entry (BRK, JSR of an unknown routine) reads everything.  tests/check_model.py compares it with the simulator.
_USE_DEF: dict[str, tuple[str, str]] = {
    'LDA': ('', 'ANZ'), 'LDX': ('', 'XNZ'), 'LDY': ('', 'YNZ'),
    'STA': ('A', ''), 'STX': ('X', ''), 'STY': ('Y', ''), 'STZ': ('', ''),
    'TAX': ('A', 'XNZ'), 'TAY': ('A', 'YNZ'), 'TXA': ('X', 'ANZ'), 'TYA': ('Y', 'ANZ'), 'TSX': ('', 'XNZ'), 'TXS': ('X', ''),
    'ADC': ('AC', 'ACVNZ'), 'SBC': ('AC', 'ACVNZ'), 'AND': ('A', 'ANZ'), 'ORA': ('A', 'ANZ'), 'EOR': ('A', 'ANZ'),
    'CMP': ('A', 'CNZ'), 'CPX': ('X', 'CNZ'), 'CPY': ('Y', 'CNZ'), 'BIT': ('A', 'VNZ'), 'TRB': ('A', 'Z'), 'TSB': ('A', 'Z'),
    'ASL': ('', 'CNZ'), 'LSR': ('', 'CNZ'), 'ROL': ('C', 'CNZ'), 'ROR': ('C', 'CNZ'), 'INC': ('', 'NZ'), 'DEC': ('', 'NZ'),
    'INA': ('A', 'ANZ'), 'DEA': ('A', 'ANZ'), 'INX': ('X', 'XNZ'), 'DEX': ('X', 'XNZ'), 'INY': ('Y', 'YNZ'), 'DEY': ('Y', 'YNZ'),
    'CLC': ('', 'C'), 'SEC': ('', 'C'), 'CLV': ('', 'V'), 'CLD': ('', ''), 'SED': ('', ''), 'CLI': ('', ''), 'SEI': ('', ''),
    'PHA': ('A', ''), 'PHX': ('X', ''), 'PHY': ('Y', ''), 'PHP': ('NZCV', ''),
    'PLA': ('', 'ANZ'), 'PLX': ('', 'XNZ'), 'PLY': ('', 'YNZ'), 'PLP': ('', 'NZCV'),
    # (what the target or the caller needs is known from the successors; RTI takes the flags from the stack)
    'NOP': ('', ''), 'JMP': ('', ''), 'BRA': ('', ''), 'RTS': ('', ''), 'RTI': ('AXY', 'NZCV')}
_USE_DEF |= {op: (flag, '') for op, flag in BRANCH_FLAG.items()}
KNOWN_OPS: frozenset[str] = frozenset(_USE_DEF) | {'JSR', 'BRK'}
_INDEX: dict[str, str] = {'absx': 'X', 'indx': 'X', 'absy': 'Y', 'indy': 'Y'}          # the register that an addressing mode reads
STORE_OPS: frozenset[str] = frozenset({'STA', 'STX', 'STY', 'STZ'})
ON_A_OPS: frozenset[str] = frozenset({'ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC'})        # they change A when they have no operand
MEM_WRITE_OPS: frozenset[str] = STORE_OPS | ON_A_OPS | {'TRB', 'TSB'}
MEM_READ_OPS: frozenset[str] = ON_A_OPS | {
    'LDA', 'LDX', 'LDY', 'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP', 'CPX', 'CPY', 'BIT', 'TRB', 'TSB'}


# Parse a ca65 numeric literal ($hex, %bin, decimal), or None.
def parse_num(text: str) -> int | None:
    """Return the integer value of a numeric literal."""
    t = text.strip()
    try:
        if t.startswith('$'):
            return int(t[1:], 16)
        if t.startswith('%'):
            return int(t[1:], 2)
        return int(t)
    except ValueError:
        return None


class Ins:
    """One instruction line inside a segment."""
    __slots__ = ('idx', 'op', 'operand', 'mode', 'value', 'key', 'volatile', 'base', 'uid',
                 'live_out', 'mem_out', 'proc', 'side_lo', 'side_mem', 'falls', 'routine',
                 'marked', 'anywhere', 'target')
    _uids = count()

    def __init__(self, idx: int, op: str, operand: str | None) -> None:
        self.idx = idx
        self.op = op
        self.operand = operand
        self.mode = operand_mode(operand)
        # value number of an immediate operand, None for every other mode
        self.value: tuple | None = imm_value(cast(str, operand)) if self.mode == 'imm' else None
        # canonical memory key of the operand: a variable, the beginning of an indexed one, or a pointer; a direct operand
        # has one exactly when it is not volatile
        self.key: tuple | None = None
        self.volatile = False      # VOLATILE / PORT / fixed address / unresolvable operand; also a pointer access with VOLATILE_MARK
        self.marked = False        # line carries VOLATILE_MARK
        self.anywhere = False      # an expression with a variable (`table + INDEX * 2` in an asm block): it can be any variable
        self.base: str | None = None       # resolved base symbol
        self.proc: str = ''        # enclosing procedure label (last non-__ZAP_ label)
        # set by the global liveness pass; falls: control may continue with the next instruction
        self.live_out: frozenset[str] = ALL
        self.mem_out: tuple[bool, frozenset]
        self.falls: bool
        # liveness coming from successors other than the next instruction (branch target, exit)
        self.side_lo: frozenset[str] = frozenset()
        self.side_mem: tuple[bool, frozenset] = (False, frozenset())
        self.routine: Any = None           # JSR: asm_flow.Routine
        self.target = ''                   # label of a jump, branch or call
        self.uid = next(Ins._uids)


# Mnemonic (upper case) and operand of the code of an instruction line (without its comment).
def split_instruction(code: str) -> tuple[str, str | None]:
    """The operand keeps its spaces (`#<(label + 1)` of an asm block)."""
    op, *operand = code.split(None, 1)
    return op.upper(), operand[0].strip() if operand else None


# Addressing mode from the operand text.
@lru_cache(maxsize=None)
def operand_mode(operand: str | None) -> str:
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
        self._known: dict[str, tuple] = {}        # operand → key, anywhere
        self.volatile_labels = {v.upper() for v in volatile_labels}
        for line in lines:
            m = EQU_RE.match(line.partition(';')[0].strip())
            if m:
                self.equ[m.group(1).upper()] = m.group(2).upper().replace(' ', '')

    # Follow the equates of `name` or `name + number - number …` (upper case, no spaces): (base symbol, offset).
    def resolve(self, text: str) -> tuple[str, int] | None:
        """None: a volatile variable, a fixed address or another expression, about which nothing is known."""
        equ, offsets = dict(self.equ), []
        while (m := _PLACE_RE.match(text)) and m.group(1) not in self.volatile_labels:
            offsets += [int(sign + str(parse_num(number))) for sign, number in _TERM_RE.findall(m.group(2))]
            if m.group(1) not in equ:
                return m.group(1), sum(offsets)
            text = equ.pop(m.group(1))              # (each one once: names that stand for each other are an error of ca65)
        return None

    # True when the text is a number, or a name that stands for one.
    def is_number(self, text: str) -> bool:
        """Upper case, no spaces."""
        equ = dict(self.equ)
        while text in equ:
            text = equ.pop(text)
        return parse_num(text) is not None

    # Fill key / volatile / local / anywhere of an instruction from its operand and the mark of its line.
    def annotate(self, ins: Ins, line: str) -> None:
        """Memory operands only (immediates, implied and branch targets are skipped).  The optimiser reads
        the same lines again and again, so the result for an operand is kept.  VOLATILE_MARK makes the
        access volatile (the compiler writes it only behind accesses through a pointer)."""
        if not any(mem_rw(ins)):
            return
        operand = cast(str, ins.operand)
        if operand not in self._known:
            self._known[operand] = self._find(operand)
        ins.key, ins.anywhere = self._known[operand]
        ins.base = ins.key[0] if ins.key else None
        ins.marked = VOLATILE_MARK in line
        ins.volatile = ins.key is None or ins.marked

    # (memory key, any variable) for the operand of an instruction.
    def _find(self, operand: str) -> tuple[tuple[str, int] | None, bool]:
        """The key is the one of the variable, of the beginning of an indexed one or of the pointer."""
        text = operand.upper().replace(' ', '')
        m = _OPERAND_RE.match(text)
        name = m.group(1) if m else text
        key = self.resolve(name)
        return key, key is None and any(map(self.resolve, _NAME_RE.findall(name)))


# Register / flag use and definition sets of an instruction.
def use_def(ins: Ins) -> tuple[frozenset[str], frozenset[str]]:
    """Conservative for anything unusual (use everything)."""
    return _use_def(ins.op, ins.mode)


# The same for a mnemonic and an addressing mode.
@lru_cache(maxsize=None)
def _use_def(op: str, mode: str) -> tuple[frozenset[str], frozenset[str]]:
    """There are only a few hundred of them."""
    use, d = _USE_DEF.get(op, (ALL, ''))
    if op == 'BIT' and mode == 'imm':
        d = 'Z'                             # (N and V are bits of an operand in memory)
    on_a = 'A' if op in ON_A_OPS and mode in ('imp', 'acc') else ''
    return frozenset(use).union(on_a, _INDEX.get(mode, '')), frozenset(d).union(on_a)


# (reads memory, writes memory) of an instruction with a memory operand.
def mem_rw(ins: Ins) -> tuple[bool, bool]:
    """Immediate / implied / control-flow instructions touch no data memory here."""
    return _mem_rw(ins.op, ins.mode)


# The same for a mnemonic and an addressing mode.
@lru_cache(maxsize=None)
def _mem_rw(op: str, mode: str) -> tuple[bool, bool]:
    """See mem_rw()."""
    in_memory = mode not in ('imp', 'acc', 'imm')
    return in_memory and op in MEM_READ_OPS, in_memory and op in MEM_WRITE_OPS
