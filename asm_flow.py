# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

"""asm_flow.py — control flow of the generated assembly: what is known across labels, calls
and loops (-O1, used by regopt.py).

  * `Code`      the lines as nodes: ('ins', Ins) / ('label', name) / ('barrier', AsmBlock) for a block,
                data and directives.  `nodes` has one node per ASM block,
                `full` has the instructions of the blocks instead (used only for the summaries of routines).
  * `Flow`      successors and predecessors of nodes.
  * `Routines`  the call tree: which registers a routine keeps (also through PHA … PLA,
                TXA … TAX, PHX … PLX), which variables it writes, which registers it reads.
  * `Facts`     values that A/X/Y hold on every path to a node: a constant, or "the same as
                variable m"; variables with a known value.
  * `LoopPass`  with the facts: a load of a value that the register already holds is removed;
                a load repeated in a loop that does not change the register moves in front of
                it; a counter stays in X or Y from one pass of the loop to the next one.

A label whose address is used (ASM block, table, `#<label`, ZAP_EXPORTS) may be entered from
anywhere: nothing is known there.
"""

from __future__ import annotations

import re
from collections import Counter
from functools import cached_property, reduce
from itertools import count, takewhile
from operator import or_
from typing import Any, Iterable, Mapping, Sequence, cast

from asm_blocks import ASM_BEGIN, ASM_END
from asm_model import (ALL, BRANCH_FLAG, EQU_RE, FLAGS, KNOWN_OPS, LABEL_RE, NZ, STORE_OPS, Ins, Resolver,
                       is_imm, mem_rw, split_instruction, use_def)

AXY: frozenset[str] = frozenset({'A', 'X', 'Y'})
NONE: frozenset = frozenset()
Node = tuple[str, Any]
# Values held by A, X and Y: ('imm', n) / ('sym', text) / ('cell', memory key), and the
# variables with a known value: (memory key, n).  A register with the constant n always has
# the facts ('cell', key) of all variables with the value n, too.
KnownFacts = tuple[frozenset, frozenset, frozenset, frozenset]
_NO_FACTS: KnownFacts = (NONE, NONE, NONE, NONE)
_REG_INDEX: dict[str, int] = {'A': 0, 'X': 1, 'Y': 2}
_UNKNOWN: frozenset[str] = frozenset('?')
# Possible origins of A, X and Y, of the bytes on the stack (None: its depth is not known, e.g. behind a loop that pushes a
# struct), and of the value that N and Z were set from
State = tuple[tuple[frozenset[str], ...], tuple[frozenset[str], ...] | None, frozenset[str]]
# Instructions that only move a register (PHP / PLP do not touch any of A, X, Y)
_MOVES: frozenset[str] = frozenset({'TAX', 'TAY', 'TXA', 'TYA', 'PHA', 'PHX', 'PHY'})
_IDENT_RE = re.compile(r'[A-Za-z_][\w$]*')
_NAME_RE = re.compile(r'@?[A-Za-z_][\w$]*')
_PC_RE = re.compile(r'(^\.\w+|[#<>(,=+-])\s*\*')             # `*`: the address of the instruction, not a product
_PROC_RE = re.compile(r'^\.proc\s+(\w+)$', re.IGNORECASE)     # a label, too
# directives that use only the names behind them (a macro or `.include` can use every variable)
_BYTES_RE = re.compile(r'\.(byte?|word|addr|dbyt|dword|res|asciiz|align|segment|code|data|rodata|bss|zeropage|(end)?(proc|scope)|(im|ex)port(zp)?)\b', re.IGNORECASE)
_TABLE_RE = re.compile(r'__ZAP_JUMPTABLE_\d+')           # the table of a SWITCH, see CodeGen._gen_jump_table()
_JUMPS: frozenset[str] = frozenset({'JMP', 'BRA'})
_GOTO: frozenset[str] = _JUMPS.union(BRANCH_FLAG)
_ENDS: frozenset[str] = frozenset({'RTS', 'RTI', 'BRK'})


class AsmBlock:
    """An ASM block: never changed, but what it reads and changes is known.  A known block has only known
    instructions, labels of its own (@name), branches to them, and is left only at its end: then the analyses
    see the registers and flags it reads (before it sets them) and the variables it writes; the registers it
    does not change keep their values (decision of the user, 2026-12-15: what a block reads keeps the value
    that the generated code gives it, as without -O1)."""
    __slots__ = ('inside', 'labels', 'tail', 'falls', 'known', 'writes', 'reads', 'sets')

    def __init__(self, inside: list[Node]) -> None:
        """inside: its nodes."""
        self.inside = inside
        self.labels = {val for kind, val in inside if kind == 'label'}
        # its last instructions, behind the last label: always executed in front of the code that follows
        self.tail = inside[max((i + 1 for i, (kind, _) in enumerate(inside) if kind != 'ins'), default=0):]
        # the code behind the block can follow
        self.falls = not any(kind == 'ins' and (val.op in _ENDS or val.op in _JUMPS) for kind, val in inside[-1:])
        # (a label without @ is one that another block or the program can jump to; a macro is an unknown node in the block)
        self.known = all('@' in name for name in self.labels) and not self.ways_out() and not any(
            kind == 'ins' and val.op in _ENDS for kind, val in inside)
        # set by Routines.attach(), which knows the called routines
        self.writes: frozenset[str] = AXY
        self.reads: frozenset[str] = ALL    # registers and flags it can read before it sets them
        self.sets: frozenset[str] = NONE    # registers and flags it sets for sure (for liveness)

    # Targets of the jumps and branches that leave the block.
    def ways_out(self) -> set[str]:
        """Names of labels, `*` or an operand."""
        return {val.target for kind, val in self.inside if kind == 'ins' and val.op in _GOTO} - self.labels


# A line in an ASM block that is no instruction, e.g. a macro, one with data or a section, and data or a directive of the
# compiler (never executed): nothing is known about them
_MACRO, _BYTES, _DATA = AsmBlock([]), AsmBlock([]), AsmBlock([])
_MACRO.known = _BYTES.known = _DATA.known = _DATA.falls = False


class Code:
    """The assembly lines as a list of nodes."""

    def __init__(self, lines: list[str | None], resolver: Resolver) -> None:
        self.nodes: list[Node] = []         # (the last one is data, also in `full`: so nodes[-1], in front of the first one)
        self.line: list[int] = []           # line number of every node of `nodes`
        self.full: list[Node] = []
        self.blocks: list[AsmBlock] = []
        self.spelling: dict[str, str] = {}  # label → as it is written in the code
        self.opaque: set[str] = set()       # labels that can be entered from anywhere
        self._addresses: set[str] = set()   # names whose address is used
        self.asm_calls = False              # an ASM block calls a routine
        self.jumped: set[str] = set()       # labels outside of an ASM block that its jumps and branches go to
        self.tables: dict[str, set[str]] = {}       # label of a jump table → the labels in it
        self.resolver = resolver
        self._scope = ''                    # last label that is not a cheap local one (@name)
        self._proc = ''
        self._starts: list[int] = []        # nodes in `full` where a routine begins
        self._parse(lines)
        self.entries = self._find_entries()
        # variables that can be reached through a pointer
        self.taken: frozenset[str] = frozenset(place[0] for place in map(resolver.resolve, self._addresses) if place)

    # Places that code outside of the program can call: labels whose address is used.
    def _find_entries(self) -> list[int]:
        """Such an address can have an offset (`@jumps + 3`, `#<(*+9)`), so every place behind a jump of an ASM block up to the end of the routine is one,
        too."""
        found: set[int] = set()
        for i, (_, val) in enumerate(self.full):
            if val in self._addresses and self.is_code(i):          # (only a label is a name)
                end = next((start for start in self._starts if start > i), len(self.full))
                found |= {i, *(k + 1 for k in range(i, end - 1) if self._ends_asm(k) and self.is_code(k + 1))}
        return sorted(found)

    # True for an instruction of an ASM block that never continues with the next one.
    def _ends_asm(self, i: int) -> bool:
        """i: number in `full`."""
        kind, val = self.full[i]
        return kind == 'ins' and not val.proc and (val.op in _ENDS or val.op in _JUMPS)

    # True when the node, or the first one behind labels, is code.
    def is_code(self, i: int) -> bool:
        """An instruction or a macro, no data and no place of a variable; i: number in `full`."""
        return next(val for kind, val in self.full[i:] if kind != 'label') not in (_BYTES, _DATA)

    # Instruction, or None when the line is not a known 6502 / 65C02 instruction.
    def _instruction(self, idx: int, code: str, line: str, proc: str) -> Ins | None:
        """`line` is the whole line with its comment; proc: the procedure of code of the compiler."""
        op, operand = split_instruction(code)
        if op not in KNOWN_OPS:
            return None
        ins = Ins(idx, op, operand)
        ins.proc = proc
        if op in _GOTO or op == 'JSR':
            ins.target = self._label(ins.operand or '')
        self.resolver.annotate(ins, line)
        return ins

    # Full name of a label: cheap local labels belong to the label before them.
    def _label(self, name: str) -> str:
        """Upper case, like all names of the compiler."""
        return (self._scope + name if name.startswith('@') else name).upper()

    # Remember the names in a text: labels that can be entered from anywhere, and variables
    # that can be reached through a pointer.
    def _mention(self, text: str, address: bool = True) -> None:
        """Mnemonics and registers do no harm: the names of the compiler begin with `_`.  address: not only `LDA name` or `BNE name`."""
        names = [self._label(name) for name in _NAME_RE.findall(text) if address or name[0] != '@']
        self.opaque.update(names)
        if address:
            self._addresses.update(names)
            if _PC_RE.search(text):
                self._addresses.add(self._proc)

    # One line of an ASM block.
    def _asm_line(self, inside: list[Node], idx: int, code: str, line: str) -> None:
        """Anything else than labels, equates and known instructions is a barrier."""
        self._mention(code, False)
        code = _PROC_RE.sub(r'\1:', code)
        m = LABEL_RE.match(code)
        if m:
            name = m.group(0)[:-1]
            if not name.startswith('@'):
                self._scope = name
            inside.append(('label', self._label(name)))
            code = code[m.end():].strip()
        ins = self._instruction(idx, code, line, '') if code else None
        if ins is None or ins.mode == 'imm' or ins.target.startswith('('):      # (JMP (name) reads it, mem_rw() does not say so)
            self._mention(code)
        if ins is not None:
            self.asm_calls = self.asm_calls or ins.op in ('JSR', 'JMP')
            inside.append(('ins', ins))
        elif code and not EQU_RE.match(code):
            inside.append(('barrier', _BYTES if _BYTES_RE.match(code) else _MACRO))

    # Add a node that is not inside an ASM block.
    def _add(self, kind: str, val: Any, idx: int) -> None:
        """Such a node belongs to both lists."""
        self.nodes.append((kind, val))
        self.line.append(idx)
        self.full.append((kind, val))

    # Lines → nodes.
    def _parse(self, lines: list[str | None]) -> None:
        """Equates, comments and `.segment` are transparent; other directives and data are barriers."""
        block: list[Node] | None = None
        table = ''                          # the jump table that was read last, since the last label
        for idx, line in enumerate(lines):
            if line is None:
                continue
            stripped = line.strip()
            if stripped.startswith(';'):
                if stripped == ASM_BEGIN:
                    block = []
                elif stripped == ASM_END:
                    self.blocks.append(AsmBlock(cast(list, block)))
                    self.jumped |= self.blocks[-1].ways_out()
                    self.nodes.append(('barrier', self.blocks[-1]))
                    self.line.append(idx)
                    self.full += self.blocks[-1].inside
                    block = None
                elif stripped.startswith('; ZAP_EXPORTS'):
                    self._mention(stripped)
                continue
            code = stripped.partition(';')[0].strip()
            if not code or block is None and EQU_RE.match(code):
                continue
            if block is not None:
                self._asm_line(block, idx, code, line)
            elif LABEL_RE.match(code):
                name, _, place = code.partition(':')            # (behind it there is only the .res of a variable)
                self._scope = name
                if not name.startswith('__ZAP_'):
                    self._proc = name.upper()
                    self._starts.append(len(self.full))
                self._add('label', name.upper(), idx)
                if place:                                   # (what a program calls there is not known: machine code in an array)
                    self._add('barrier', _DATA, idx)
                self.spelling[name.upper()] = name
                table = ''
            elif code.startswith('.word') and _TABLE_RE.fullmatch(self._scope.upper()):
                self.tables.setdefault(self._scope.upper(), set()).update(_IDENT_RE.findall(code.removeprefix('.word').upper()))
                self._add('barrier', _DATA, idx)
            else:
                ins = self._instruction(idx, code, line, self._proc)
                if ins is None or ins.mode == 'imm':
                    self._mention(code)                         # data or the address of a variable
                if ins is not None:
                    self._add('ins', ins, idx)
                    known = _TABLE_RE.search(ins.operand.upper()) if ins.operand else None
                    table = known[0] if known else table
                    if ins.target.startswith('('):              # JMP (table,X), or JMP (TMP0) behind LDA table,X
                        ins.target = table
                elif not code.startswith('.segment'):
                    self._add('barrier', _DATA, idx)
        self._add('barrier', _DATA, len(lines))


# True when assembler text has a line whose effect is not known: a macro, `.include` …
def has_macro(text: str) -> bool:
    """It can use every variable and make the name of every routine (`.ident(.concat("_", name))`)."""
    lines = [ASM_BEGIN, *text.splitlines(), ASM_END]
    return ("barrier", _MACRO) in Code([*lines], Resolver(lines, set())).full


class Return:
    """Who gets the control from an RTS."""
    __slots__ = ('needed', 'calls', 'gives_long')

    def __init__(self) -> None:
        self.needed: frozenset[str] = NONE              # registers needed apart from those of the known calls
        self.calls: dict[int, frozenset[str]] = {}      # nodes that call its routine: the registers they can get from there
        self.gives_long = False                         # unknown code or an ASM block can want a LONG result in __MATH0


# Every RTS that a routine can reach, and node with a call → RTS nodes of its routines
Returns = tuple[dict[int, Return], dict[int, set[int]]]


class Flow:
    """Control flow graph of a node list (`nodes` or `full` of the code).  JSR continues with the next node."""

    def __init__(self, nodes: list[Node], code: Code) -> None:
        self.nodes = nodes
        self.opaque = code.opaque
        labels = [(val, i) for i, (kind, val) in enumerate(nodes) if kind == 'label']
        # (the node of a name that occurs twice, for example in two scopes of the user, or as `loop` and `LOOP`, is not known)
        times = Counter([name for name, _ in labels] + list(code.resolver.equ))
        self.label_at: dict[str, int] = {name: i for name, i in labels if times[name] == 1}
        self.succ: list[list[int]] = []
        self.target: list[int | None] = []           # known target of a jump or branch (not of one through a table)
        self.falls: list[bool] = []                  # the next node can follow
        # the node can leave the known code: a jump to an unknown place, RTI, an unknown ASM block, data; also JMP *,
        # the end of the program
        self.exit_all: list[bool] = []
        self.outside: list[frozenset[str]] = []      # registers and flags that are needed where it leaves the code
        for i, (kind, val) in enumerate(nodes):
            falls, leaves, t, cases = True, False, None, NONE
            if kind == 'barrier':
                falls, leaves = val.falls, not val.known
            elif kind == 'ins' and val.op in _GOTO:
                cases = code.tables.get(val.target, NONE)
                t = None if cases else self.label_at.get(val.target)
                leaves = t is None and not cases
                # SEC / BCS and CLC / BCC always jump
                falls = not (val.op in _JUMPS or _is_op(nodes[i - 1], {'BCS': 'SEC', 'BCC': 'CLC'}.get(val.op, '?')))
            elif kind == 'ins':
                falls, leaves = val.op not in _ENDS, val.op in ('RTI', 'BRK')
            self.succ.append([i + 1] * falls + ([] if t is None else [t]) + sorted(self.label_at[name] for name in cases))
            self.target.append(t)
            self.falls.append(falls)
            self.exit_all.append(leaves)
            self.outside.append(ALL if leaves and not (kind == 'ins' and val.target == '*') else NONE)
        self.preds: list[list[int]] = [[] for _ in nodes]
        for i, ss in enumerate(self.succ):
            for j in ss:
                self.preds[j].append(i)
        # label node of a routine → the nodes that call it: its JSR nodes, and ASM blocks with a JSR
        self.callers: dict[int, list[int]] = {}
        for i, (kind, val) in enumerate(nodes):
            for inner_kind, ins in val.inside if kind == 'barrier' else [(kind, val)]:
                if inner_kind == 'ins' and ins.op == 'JSR' and ins.target in self.label_at:
                    self.callers.setdefault(self.label_at[ins.target], []).append(i)

    # True when control can come to the node from a place that is not a predecessor.
    def entered_from_outside(self, i: int) -> bool:
        """Called routines and labels whose address is used."""
        return i in self.callers or self.nodes[i][1] in self.opaque

    # Nodes that can be reached from the given ones.
    def reach(self, start: Iterable[int], edges: list[list[int]] | None = None) -> set[int]:
        """Along `succ`, or along the given edges."""
        edges = self.succ if edges is None else edges
        seen = set(start)
        work = list(seen)
        while work:
            for j in edges[work.pop()]:
                if j not in seen:
                    seen.add(j)
                    work.append(j)
        return seen

    # The edges of `succ` and those from the calls to the routines.
    def edges_with_calls(self) -> list[list[int]]:
        """For reach(): also what the called routines do."""
        edges = [list(ss) for ss in self.succ]
        for entry, calls in self.callers.items():
            for i in calls:
                edges[i].append(entry)
        return edges

    # Where the routines return to.
    def returns(self, routines: 'Routines', results: Mapping[str, int], code: Code, contract: bool = True) -> Returns:
        """results: bytes of the result of the routines, 0 for a procedure.
        contract: a routine must keep the registers of its summary, because something may already rely on it.
        Unknown callers of a function need the registers, and the flags if an ASM block calls something; a
        procedure returns nothing, but the code behind an ASM block that calls it relies on what it keeps, and
        where a block jumps to it, the summary of that code does."""
        returns: dict[int, Return] = {}
        ends_of: dict[int, set[int]] = {}
        for i, (kind, val) in enumerate(self.nodes):
            calls = self.callers.get(i, [])
            # (also the main program, which nobody calls, and in the middle of a routine a label of an ASM block that others use)
            unknown = (val in self.opaque or kind == 'label' and not calls and not self.preds[i]
                       or kind == 'barrier' and not val.labels.isdisjoint(code.jumped | routines.by_name.keys()))
            if not calls and not unknown:
                continue
            size = 4 if val in code.jumped else results.get(val, 4) if unknown else 0
            needs = AXY | (FLAGS if code.asm_calls else NONE) if size else NONE
            routine = routines.by_name.get(val, _UNUSED)
            needs = needs | (ALL if routine.returns_elsewhere else routine.keeps if contract else NONE)
            ends = {j for j in self.reach([i]) if _is_op(self.nodes[j], 'RTS')}
            for j in ends:
                end = returns.setdefault(j, Return())
                end.needed |= needs
                end.gives_long |= size == 4
                for call in calls:
                    own = ALL if self.nodes[call][0] == 'ins' else routine.keeps
                    end.calls[call] = end.calls.get(call, NONE) | own
            for call in calls:
                ends_of.setdefault(call, set()).update(ends)
        return returns, ends_of


# True for an instruction node with the given mnemonic.
def _is_op(node: Node, op: str) -> bool:
    """Labels and barriers have no mnemonic."""
    return node[0] == 'ins' and node[1].op == op


class Routine:
    """What a call of a routine does."""
    __slots__ = ('keeps', 'passes', 'reads', 'looks_at', 'writes', 'wild', 'uses', 'through', 'odd', 'returns_elsewhere',
                 'needs_caller', 'nz_from', 'needs')

    def __init__(self) -> None:
        self.keeps: frozenset[str] = AXY        # registers with the same value after the call
        self.passes: frozenset[str] = NONE      # registers that have the same value on some path
        self.reads: frozenset[str] = NONE       # registers whose value it needs, not only saves
        self.nz_from: frozenset[str] = NONE     # registers whose value N and Z can show after the call
        self.writes: frozenset[str] = NONE      # base symbols of the variables it writes
        self.looks_at: frozenset[str] = NONE    # ... and of those it reads
        self.wild = False                       # it can read and write any variable
        self.odd = False                        # it does not return normally / works with S / runs unknown code
        self.returns_elsewhere = False          # it takes its return address: RTS can go to the caller of its caller
        self.needs_caller = False               # ... or it looks for something of its caller on the stack, or contains a macro
        self.needs: frozenset[tuple] = NONE     # memory keys that it reads before it writes them
        self.uses: frozenset[str] = ALL         # registers and flags it reads
        self.through: frozenset[str] = NONE     # ... that can pass through it untouched

    # All that is known, to see whether it has changed.
    def summary(self) -> list:
        """In the order of __slots__."""
        return [getattr(self, name) for name in self.__slots__]

    # Nothing is known about it.
    def give_up(self) -> None:
        """It can also read and write everything."""
        self.odd = self.wild = True
        self.keeps, self.reads = NONE, AXY


# A routine that nobody calls: it need not keep anything.
_UNUSED = Routine()
_UNUSED.keeps = NONE


class _ReturnsElsewhere(Exception):
    """Routines._summarise(): the routine changes the stack pointer or takes its return address."""


# Bases of the variables an instruction reads and writes.
def used_bases(ins: Ins, code: Code) -> tuple[frozenset[str], frozenset[str]]:
    """Volatile and fixed-address variables are never tracked, so they do not count.  See also Ins.anywhere."""
    reads, writes = mem_rw(ins)
    named = NONE if ins.base is None else frozenset((ins.base,))
    pointer, touched = (named, code.taken) if ins.mode in ('ind', 'indx', 'indy') else (NONE, named)
    return pointer | (touched if reads else NONE), touched if writes else NONE


class Routines:
    """Summaries of all called routines, computed over the call tree."""

    def __init__(self, code: Code) -> None:
        self.flow = Flow(code.full, code)
        self.code = code
        self.by_name: dict[str, Routine] = {code.full[i][1]: Routine() for i in self.flow.callers}
        # an address outside of the program, e.g. of the operating system: that code knows only the addresses it was given,
        # of variables and of routines
        self.system = Routine()
        self.system.keeps, self.system.reads = NONE, AXY
        self.system.looks_at = self.system.writes = code.taken
        self.system.wild = ('barrier', _MACRO) in code.full     # (a macro or `.include` can give it every address)
        entries = {i: Routine() for i in code.entries}
        self.unclear = Routine()        # a label that occurs twice, `scope::name`, `.proc name` of the user …
        self.unclear.give_up()
        self.unclear.needs_caller = True
        changed = True
        while changed:                  # recursion and calls of routines not yet seen
            changed = False
            for name, routine in self.by_name.items():
                changed |= self._summarise(self.flow.label_at[name], routine)
            for i, routine in entries.items():
                changed |= self._summarise(i, routine)
                self.system.wild |= routine.wild
                self.system.looks_at |= routine.looks_at
                self.system.writes |= routine.writes
        self.interrupt_writes, self.interrupt_uses = self._interrupt_variables()

    # The routine that a JSR calls.
    def called(self, target: str) -> Routine:
        """Never None."""
        return self.by_name.get(target) or (self.system if self.code.resolver.is_number(target) else self.unclear)

    # Walk through one routine with symbolic registers and stack; True if the summary changed.
    def _summarise(self, entry: int, routine: Routine) -> bool:
        """A value is the set of its possible origins: 'A', 'X', 'Y' (the registers at the entry)
        and '?'.  The summaries start as "keeps everything, reads and writes nothing" and only
        get worse."""
        before = routine.summary()
        states: dict[int, State] = {entry: (tuple(frozenset(r) for r in 'AXY'), (), _UNKNOWN)}
        work = [entry]
        try:
            while work:
                i = work.pop()
                state = self._execute(i, states[i], routine)
                for j in self.flow.succ[i]:
                    new = self._join(states.get(j, state), state)
                    if new != states.get(j):
                        states[j] = new
                        work.append(j)
        except _ReturnsElsewhere:
            routine.returns_elsewhere = routine.needs_caller = True
            routine.give_up()
        if routine.odd:
            routine.keeps, routine.reads = NONE, AXY
        return routine.summary() != before

    # The routine continues with code that does not belong to it.
    def _leave(self, routine: Routine, known: bool, stack: tuple | None) -> None:
        """known: it goes to a place outside of the program, or to one whose address the program has taken."""
        routine.odd = True
        routine.wild |= not known or stack is None or self.system.wild
        routine.writes |= self.system.writes

    # State where two paths meet.
    @staticmethod
    def _join(a: State, b: State) -> State:
        """All possible origins."""
        (regs, stack, nz), (regs_b, stack_b, nz_b) = a, b
        if stack is None or stack_b is None or len(stack) != len(stack_b):
            stack = stack_b = None
        return tuple(map(frozenset.union, regs, regs_b)), stack and tuple(map(frozenset.union, stack, cast(tuple, stack_b))), nz | nz_b

    # State behind a node; what the routine does there becomes a part of its summary.
    def _execute(self, i: int, state: State, routine: Routine) -> State:
        """A register that is only moved is not read."""
        kind, val = self.flow.nodes[i]
        ins: Ins = val
        regs, stack, nz = state
        if self.flow.outside[i]:
            known = kind == 'ins' and (ins.op in _ENDS or ins.target.startswith('(') or self.code.resolver.is_number(ins.target))
            self._leave(routine, known, stack)
        if kind != 'ins':
            routine.needs_caller |= kind == 'barrier'
            return state
        origin = dict(zip('AXY', regs))
        if ins.op == 'JSR':
            callee = self.called(ins.target)
            if callee.returns_elsewhere:
                raise _ReturnsElsewhere
            routine.odd |= callee.odd
            routine.needs_caller |= callee.needs_caller
            routine.wild |= callee.wild
            routine.writes |= callee.writes
            routine.looks_at |= callee.looks_at
            routine.reads |= AXY & NONE.union(*(origin[r] for r in callee.reads))
            return (tuple(origin[r] if r in callee.keeps else origin[r] | _UNKNOWN for r in 'AXY'), stack,
                    nz.union(*(origin[r] for r in callee.nz_from)))
        if ins.op == 'RTS':
            if stack != ():                         # it can be a jump to an address that it has pushed
                self._leave(routine, True, stack)
            routine.keeps &= frozenset(r for r in AXY if origin[r] == {r})
            routine.passes |= frozenset(r for r in AXY if r in origin[r])
            routine.reads |= AXY & NONE.union(*(origin[r] - {r} for r in AXY))      # returned in another register
            routine.nz_from |= AXY & nz
            return state
        looks_at, writes = used_bases(ins, self.code)
        routine.looks_at |= looks_at
        routine.writes |= writes
        routine.wild |= ins.anywhere
        if ins.op not in _MOVES:
            use = use_def(ins)[0]
            routine.reads |= AXY & NONE.union(nz if NZ & use else NONE, *(origin[r] for r in use & AXY))
        # it can read what was pushed; it makes flags of a register
        routine.needs_caller |= ins.op == 'TSX'
        if ins.op == 'TSX' or ins.op == 'PLP' and (stack or ())[-1:] != (_UNKNOWN,):
            routine.odd = routine.wild = True
        return self._registers_after(ins, state)

    # Symbolic registers and stack after an instruction that is not a jump, call or return.
    @staticmethod
    def _registers_after(ins: Ins, state: State) -> State:
        """Only the instructions that pull something look at the stack."""
        op, (regs, stack, nz) = ins.op, state
        values = dict(zip('AXY', regs))
        if op == 'TXS' or stack == () and op in ('PLA', 'PLX', 'PLY', 'PLP'):
            raise _ReturnsElsewhere
        if op in ('TAX', 'TAY', 'TXA', 'TYA'):
            values[op[2]] = nz = values[op[1]]
        elif op in ('PHA', 'PHX', 'PHY', 'PHP'):
            stack = None if stack is None else (*stack, values.get(op[2], _UNKNOWN))
        elif op in ('PLA', 'PLX', 'PLY', 'PLP'):
            *rest, values[op[2]] = stack or (_UNKNOWN,)
            stack, nz = stack and tuple(rest), values[op[2]]
        else:
            d = use_def(ins)[1]
            values.update(dict.fromkeys(d & AXY, _UNKNOWN))
            if 'N' in d:                    # (BIT #n, TRB and TSB change only Z)
                nz = _UNKNOWN
        return tuple(values[r] for r in 'AXY'), stack, nz

    # Variables that interrupt handlers (and what they call) write, and all that they use.
    def _interrupt_variables(self) -> tuple[frozenset[str], frozenset[str]]:
        """Such variables should be VOLATILE; when they are not, at least nothing is assumed about
        the former and no store into the latter is removed.  A handler ends with RTI or jumps
        to the operating system."""
        flow = self.flow
        ends = [i for i, (kind, val) in enumerate(flow.nodes) if kind == 'ins' and val.op in ('RTI', 'JMP') and flow.outside[i]]
        nodes = flow.reach(flow.reach(ends, flow.preds), flow.edges_with_calls())
        instructions = [flow.nodes[i][1] for i in nodes if flow.nodes[i][0] == 'ins']
        return (NONE.union(*(used_bases(ins, self.code)[1] for ins in instructions)),
                frozenset(ins.base for ins in instructions if ins.base is not None))

    # Registers and flags read by every routine, and those that can pass through it.
    def update_uses(self, code: Code) -> None:
        """Backward over the current code (the other facts stay valid while the code is
        being optimised: a register that a routine keeps counts as live at its RTS)."""
        flow = self.flow = Flow(code.full, code)
        uses: list[frozenset[str]] = [NONE] * len(flow.nodes)
        through: list[frozenset[str]] = [NONE] * len(flow.nodes)
        work = dict.fromkeys(range(len(flow.nodes)))        # (an ordered set: the last one first)
        while work:
            i = work.popitem()[0]
            kind, val = flow.nodes[i]
            u = flow.outside[i].union(*(uses[j] for j in flow.succ[i]))
            t = NONE.union(*(through[j] for j in flow.succ[i]))
            if kind == 'ins' and val.op == 'JSR':
                callee = self.called(val.target)
                own_uses, own_through = callee.uses, callee.through
                if val.target in self.by_name:      # a register that is only saved and restored passes through
                    entry = flow.label_at[val.target]
                    own_uses, own_through = self._own_uses(callee, uses[entry]), through[entry] | callee.passes
                u, t = own_uses | u & own_through | (callee.nz_from if NZ & u else NONE), t & own_through
            elif kind == 'ins':
                use, d = use_def(val)
                u, t = (u - d) | use, (ALL if val.op == 'RTS' else t) - d
            if (u, t) != (uses[i], through[i]):
                uses[i], through[i] = u, t
                work.update(dict.fromkeys(flow.preds[i] + flow.callers.get(i, [])))
        for name, routine in self.by_name.items():
            entry = flow.label_at[name]
            routine.uses, routine.through = self._own_uses(routine, uses[entry]), through[entry] | routine.passes

    # Variables whose value every routine needs from its caller.
    def update_needs(self) -> None:
        """Backward over the current code, like update_uses().  A routine with a local variable that shares its place with one of the
        caller mostly writes it first.  A set of memory keys is a number with one bit for each of them."""
        flow = self.flow
        instructions = [val if kind == 'ins' else None for kind, val in flow.nodes]
        keys = list(dict.fromkeys(ins.key for ins in instructions if ins is not None and ins.key is not None))
        bit = {key: 1 << n for n, key in enumerate(keys)}
        whole: dict[str, int] = {}                  # every byte of a variable
        for base, offset in keys:
            whole[base] = whole.get(base, 0) | bit[base, offset]

        def all_of(bases: Iterable[str]) -> int:
            """The variables with these names."""
            return reduce(or_, (whole.get(base, 0) for base in bases), 0)

        outside = all_of(self.system.looks_at)
        reads, keeps = [0] * len(flow.nodes), [-1] * len(flow.nodes)
        for i, ins in enumerate(instructions):
            if flow.outside[i] or ins is not None and ins.op == 'RTS' and not ins.proc:        # (in an ASM block it can be a jump)
                reads[i] = outside
            if ins is None:
                continue
            if ins.mode == 'abs' and ins.key is not None:
                if mem_rw(ins)[0]:
                    reads[i] |= bit[ins.key]
                else:
                    keeps[i] = ~bit[ins.key]
            else:
                reads[i] |= all_of(used_bases(ins, self.code)[0])
        needs = [0] * len(flow.nodes)
        work = dict.fromkeys(range(len(flow.nodes)))
        while work:
            i = work.popitem()[0]
            n = reads[i]
            for j in flow.succ[i]:
                n |= needs[j] & keeps[i]
            ins = instructions[i]
            if ins is not None and ins.op == 'JSR':
                entry = flow.label_at.get(ins.target)
                n |= outside if entry is None else needs[entry]
            if n != needs[i]:
                needs[i] = n
                work.update(dict.fromkeys(flow.preds[i] + flow.callers.get(i, [])))
        self.system.needs = frozenset(key for key in keys if bit[key] & outside)
        for name, routine in self.by_name.items():
            routine.needs = frozenset(key for key in keys if bit[key] & needs[flow.label_at[name]])

    # What a routine reads, of the registers and flags needed at its beginning.
    @staticmethod
    def _own_uses(routine: Routine, needed: frozenset[str]) -> frozenset[str]:
        """Not what it only saves and restores.  Behind an RTS to the caller of its caller everything can be needed."""
        return ALL if routine.returns_elsewhere else needed & (routine.reads | FLAGS)

    # Connect the calls with the summaries and find what the ASM blocks read and change.
    def attach(self, code: Code) -> None:
        """Called for every new node list."""
        self.update_uses(code)
        self.update_needs()
        for kind, val in code.full:
            if kind == 'ins':
                val.routine = self.called(val.target)       # (only looked at when it is a call)
        for block in code.blocks:
            block.writes = NONE.union(*map(written_registers, block.inside))
            if block.known:
                block.reads, block.sets = _block_reads(block), _block_sets(block)


# Registers and flags that a known block can read before it sets them.
def _block_reads(block: AsmBlock) -> frozenset[str]:
    """Behind a label nothing counts as set (a branch can come from anywhere in the block)."""
    reads: frozenset[str] = NONE
    defined: frozenset[str] = NONE
    for node in block.inside:
        reads |= effects(node)[0] - defined
        defined = defined | use_def(node[1])[1] if node[0] == 'ins' else NONE
    return reads


# Registers and flags that a known block sets for sure.
def _block_sets(block: AsmBlock) -> frozenset[str]:
    """In front of its first branch or label and behind its last label; a call sets nothing for sure."""
    first = takewhile(lambda node: node[0] == 'ins' and node[1].op not in _GOTO, block.inside)
    return NONE.union(*(use_def(ins)[1] for _, ins in (*first, *block.tail)))


# Registers A/X/Y that a node can change.
def written_registers(node: Node) -> frozenset[str]:
    """Unknown code changes all of them."""
    kind, val = node
    if kind == 'ins':
        return AXY - val.routine.keeps if val.op == 'JSR' else AXY & use_def(val)[1]
    return val.writes if kind == 'barrier' else NONE


# Registers and flags that a node reads and those that it can change.
def effects(node: Node) -> tuple[frozenset[str], frozenset[str]]:
    """Like use_def, but it knows what a called routine does."""
    kind, val = node
    if kind == 'ins' and val.op != 'JSR':
        return use_def(val)
    if kind == 'label':
        return NONE, NONE
    return val.reads if kind == 'barrier' else val.routine.uses, written_registers(node) | FLAGS


# The LDA #n and the stores behind it that are looked at for a constant in X or Y: a longer run stays in A (moving it costs
# more than it saves, e.g. twelve stores of a 0 that A already holds)
STORE_RUN = 12


# Number of stores behind LDA #n when the constant is needed only by them, else 0.
def stores_only(code: Sequence[Ins | None], start: int) -> int:
    """code[start] is the LDA; the stores must be possible with STX / STY as well, and do not change its flags."""
    for n in range(start + 1, len(code)):
        ins = code[n]
        if ins is None or ins.op != 'STA' or ins.mode != 'abs':
            return 0
        if 'A' not in ins.live_out:
            return 0 if NZ & ins.live_out else n - start
    return 0


class Facts:
    """Forward analysis: values that A, X and Y hold before every node, on all paths:
    ('imm', number), ('sym', text), ('cell', key) = the variable, ('off', key, n) = the
    variable + n (1 … 255, modulo 256)."""

    def __init__(self, flow: Flow, hidden: frozenset[str], taken: frozenset[str]) -> None:
        self.flow = flow
        self.taken = taken                  # variables that can be reached through a pointer
        self.hidden = hidden                # variables about which nothing is assumed
        n = len(flow.nodes)
        self.before: list[KnownFacts] = [_NO_FACTS] * n
        self.after: list[KnownFacts] = [_NO_FACTS] * n
        # label node → meet of the paths seen so far
        known: dict[int, KnownFacts] = {i: _NO_FACTS for i in range(n) if flow.entered_from_outside(i) or not flow.preds[i]}
        work = list(known)
        while work:
            follow: int | None = work.pop()
            state = known[follow]
            while follow is not None:
                i, follow = follow, None
                self.before[i] = state
                state = self.after[i] = self._step(flow.nodes[i], state)
                for j in flow.succ[i]:
                    if flow.nodes[j][0] != 'label':
                        follow = j          # only a label can be entered from elsewhere
                        continue
                    old = known.get(j)
                    new: KnownFacts = state if old is None else (
                        old[0] & state[0], old[1] & state[1], old[2] & state[2], old[3] & state[3])
                    if new != old:
                        known[j] = new
                        work.append(j)

    # The variable of a direct operand about which something may be assumed, or None.
    def variable(self, ins: Ins) -> tuple | None:
        """Its memory key; not a volatile one (it has no key) or one that an interrupt handler writes."""
        return ins.key if ins.mode == 'abs' and ins.base not in self.hidden else None

    # The value an instruction loads: ('imm', n) / ('sym', text) / ('cell', key) or None.
    def loaded_value(self, ins: Ins) -> tuple | None:
        """Only LDA / LDX / LDY of a constant or of an ordinary variable."""
        if ins.op not in ('LDA', 'LDX', 'LDY'):
            return None
        key = self.variable(ins)
        return ins.value if key is None else ('cell', key)

    # True when a node can change the variable.
    def writes_cell(self, node: Node, key: tuple) -> bool:
        """key is the canonical memory key of one byte."""
        kind, val = node
        if kind == 'barrier':
            return not val.known or any(self.writes_cell(inner, key) for inner in val.inside)
        if kind != 'ins':
            return False
        ins: Ins = val
        if ins.op == 'JSR':
            return ins.routine.wild or key[0] in ins.routine.writes
        if not mem_rw(ins)[1]:
            return False
        if ins.mode in ('ind', 'indx', 'indy'):
            return key[0] in self.taken
        return ins.anywhere or (ins.key == key if ins.mode == 'abs' else ins.base == key[0])

    # Facts about a register that changed by n, or after its variable `key` changed by -n.
    @staticmethod
    def _moved(facts: frozenset, key: tuple | None, n: int) -> frozenset:
        """key None: the register itself was changed, so its constants are no longer valid."""
        result = []
        for f in facts:
            if f[0] not in ('cell', 'off'):
                if key is not None:
                    result.append(f)
            elif key is not None and f[1] != key:
                result.append(f)
            else:
                d = (f[2] if f[0] == 'off' else 0) + n & 0xFF
                result.append(('off', f[1], d) if d else ('cell', f[1]))
        return frozenset(result)

    # Facts about a register with a constant.
    @staticmethod
    def _constant(n: int, known: frozenset) -> frozenset:
        """known: the variables with a known value."""
        return frozenset([('imm', n), *(('cell', key) for key, value in known if value == n)])

    # Facts after one node.
    def _step(self, node: Node, state: KnownFacts) -> KnownFacts:
        """Labels change nothing."""
        kind, val = node
        if kind == 'ins':
            return self._execute(node, state)
        if kind == 'barrier':
            # known: what it does not change keeps its value, else nothing; what it does at its end is known
            if not val.known:
                state = _NO_FACTS
            elif val.tail != val.inside:            # (else it is one straight run)
                state = self._forget(node, state)
            for inner in val.tail:
                state = self._execute(inner, state)
        return state

    # Facts after one instruction.
    def _execute(self, node: Node, state: KnownFacts) -> KnownFacts:
        """Registers first, then the variables that no longer have the same value."""
        ins: Ins = node[1]
        op = ins.op
        *regs, known = state
        value = self.loaded_value(ins)
        if value is not None:
            r = _REG_INDEX[op[2]]
            constant = dict(known).get(value[1]) if value[0] == 'cell' else value[1] if value[0] == 'imm' else None
            if constant is not None:
                regs[r] = self._constant(constant, known)
            else:
                same = frozenset((value,))
                regs[r] = same.union(*(f for f in regs if value in f)) if value[0] == 'cell' else same
            return (regs[0], regs[1], regs[2], known)
        if op in ('TAX', 'TAY', 'TXA', 'TYA'):
            regs[_REG_INDEX[op[2]]] = regs[_REG_INDEX[op[1]]]
            return (regs[0], regs[1], regs[2], known)
        if op in ('INX', 'DEX', 'INY', 'DEY'):
            r = _REG_INDEX[op[2]]
            n = self._number(regs[r])
            by = 1 if op[0] == 'I' else -1
            moved = self._moved(regs[r], None, by)
            regs[r] = moved if n is None else moved | self._constant(n + by & 0xFF, known)
            return (regs[0], regs[1], regs[2], known)
        key = self.variable(ins)
        if key is not None and op in ('INC', 'DEC'):
            by = 1 if op == 'INC' else -1
            regs = [self._moved(facts, key, -by) for facts in regs]
            known = frozenset((k, n + by & 0xFF if k == key else n) for k, n in known)
            return (regs[0], regs[1], regs[2], known)
        *regs, known = self._forget(node, state)
        if key is not None and op in STORE_OPS:
            n = 0 if op == 'STZ' else self._number(regs[_REG_INDEX[op[2]]])
            if n is not None:
                known = known | {(key, n)}
                regs = [facts | {('cell', key)} if ('imm', n) in facts else facts for facts in regs]
            else:
                regs[_REG_INDEX[op[2]]] |= {('cell', key)}
        return (regs[0], regs[1], regs[2], known)

    # Facts without what a node can change: its registers and the variables it can write.
    def _forget(self, node: Node, state: KnownFacts) -> KnownFacts:
        """Shared by instructions, calls and known ASM blocks."""
        *regs, known = state
        for r in written_registers(node):
            regs[_REG_INDEX[r]] = NONE
        changed = {f[1] for facts in regs for f in facts if f[0] in ('cell', 'off')} | {key for key, _ in known}
        changed = {key for key in changed if self.writes_cell(node, key)}
        if changed:
            regs = [frozenset(f for f in facts if f[1] not in changed) for facts in regs]
            known = frozenset(c for c in known if c[0] not in changed)
        return (regs[0], regs[1], regs[2], known)

    # The constant in a register, or None.
    @staticmethod
    def _number(facts: frozenset) -> int | None:
        """A register has at most one."""
        return next((f[1] for f in facts if f[0] == 'imm'), None)


# Registers and flags that are needed in front of a node when `out` are needed behind it.
def needed_before(node: Node, out: frozenset[str]) -> frozenset[str]:
    """A called routine can let the value of a register through."""
    kind, val = node
    if kind == 'barrier':
        return (out - val.sets) | val.reads
    if kind != 'ins':
        return out
    if val.op == 'JSR':
        routine: Routine = val.routine
        return routine.uses | out & routine.through | (routine.nz_from if NZ & out else NONE)
    use, d = use_def(val)
    return (out - d) | use


# Registers and flags needed in front of every node and behind it.
def register_liveness(flow: Flow, ends: Returns) -> tuple[list[frozenset[str]], list[frozenset[str]]]:
    """ends: of Flow.returns(); without its contract the result is valid until a routine stops keeping a register."""
    returns, ends_of = ends
    live_in: list[frozenset[str]] = [NONE] * len(flow.nodes)
    live_out: list[frozenset[str]] = [NONE] * len(flow.nodes)
    work = dict.fromkeys(range(len(flow.nodes)))            # (an ordered set: the last one first)
    while work:
        i = work.popitem()[0]
        out = flow.outside[i].union(*(live_in[j] for j in flow.succ[i]))
        if _is_op(flow.nodes[i], 'RTS'):
            end = returns.get(i)
            out = ALL if end is None else end.needed.union(*(live_out[call] & own for call, own in end.calls.items()))
        if out != live_out[i]:
            live_out[i] = out
            work.update(dict.fromkeys(ends_of.get(i, ())))
        before = needed_before(flow.nodes[i], out)
        if before != live_in[i]:
            live_in[i] = before
            work.update(dict.fromkeys(flow.preds[i]))
    return live_in, live_out


class Loop:
    """A strongly connected part of the control flow graph, so it may be entered anywhere."""
    __slots__ = ('nodes', 'heads', 'entries', 'closed', 'inner')

    def __init__(self, nodes: set[int]) -> None:
        self.nodes = nodes
        self.heads: list[int] = []                  # labels entered from outside
        self.entries: list[tuple[int, int]] = []    # edges from outside: (node, label)
        self.closed = True                          # there is no other way in (call, address)
        self.inner: list[Loop] = []


class LoopPass:
    """Rewrites that need the facts.  Every step works with a fresh analysis; run() stops after
    the first one that changes something:
      1. loads, transfers and stores of a value that is already there are removed;
      2. a register with the same value in the whole loop is loaded in front of the loop;
      3. LDA i / CMP n … TAY → LDY i / CPY n: the index is compared where it is needed;
      4. a variable loaded at the beginning of a loop stays in the register until the next pass,
         and INC i is done in the register when i is needed in it again; a counter that is
         only compared is kept in a register that the loop does not use;
         LDA i / CLC / ADC #n / STA i → INY … / STY i when Y = i + a little, or … / TAY / STY i when i is
         needed in Y again;
      5. a constant stored in the loop waits in X or Y when the loop does not use it; LDY i →
         INY when Y = i - 1;
      6. a jump to a test whose result is known (the entry of a loop) goes where the test goes;
      7. JSR f in front of an RTS → JMP f."""

    def __init__(self, code: Code, flow: Flow, facts: Facts, live_in: list[frozenset[str]],
                 routines: Routines, results: Mapping[str, int], lost: dict[tuple, set[str]]) -> None:
        self.code, self.flow, self.facts, self.live_in = code, flow, facts, live_in
        self.routines, self.results = routines, results
        self.lost = lost                            # variable → procedures whose RTS makes it dead
        self.breaks_contract = False
        self.nodes = flow.nodes
        self.delete: set[int] = set()               # lines to delete
        self.replace: dict[int, str] = {}           # line → new instruction
        self.insert: dict[int, list[str]] = {}      # line → instructions to put in front of it
        self.written = [written_registers(node) for node in flow.nodes]
        self.innermost: dict[int, Loop] = {}        # node → the innermost loop around it
        self._closed: set[str] = set()              # registers with a load moved in this pass that relied on facts
        self._moved: dict[str, set[int]] = {'A': set(), 'X': set(), 'Y': set()}     # nodes of the loops in front of which it is loaded now
        self._taken: dict[str, set[int]] = {'A': set(), 'X': set(), 'Y': set()}     # nodes that use it newly
        self._webs: dict[str, list[int]] = {}       # register → web of its value in front of (2i) and behind (2i + 1) node i
        self._used: set[tuple[str, int]] = set()    # (register, web) changed by the steps 3 to 5

    # Find the rewrites; True if there are some.
    def run(self) -> bool:
        """The steps are described at the class."""
        self._redundant_loads()
        if not self._changed():
            loops = self._loops(set(range(len(self.nodes))))
            self._hoist(loops)
            if not self._changed():
                self._parts = self._connected_parts()
                self._compare_in_index()
                self._keep_in_register(loops)
                self._step_in_register()
                self._add_in_register()
                self._borrow_in_register()
                if not self._changed():
                    self._counter_in_free_register(loops)
                if not self._changed():
                    self._constant_in_free_register(loops)
                if not self._changed():
                    self._load_by_step()
                if not self._changed():
                    self._counter_in_free_register(loops, loads=True)
                if not self._changed():
                    self._known_tests()
                if not self._changed():
                    self._tail_calls()
        return self._changed()

    # True when there is something to do.
    def _changed(self) -> bool:
        """Nothing is only inserted."""
        return bool(self.delete or self.replace)

    # Step 6: JMP test … test: LDA i / CMP #n / BCC body → JMP body when i is known at the JMP.
    def _known_tests(self) -> None:
        """What the test leaves in the registers and flags must not be needed there.  It is the
        last step, because the others look for the test behind the label where a loop is entered."""
        for i, (kind, val) in enumerate(self.nodes):
            if kind != 'ins' or val.op not in _JUMPS:
                continue
            target, state = self.flow.target[i], self.facts.after[i]
            loop = self.innermost.get(cast(int, target))
            for goal, loads in self._decided(target, state):
                behind = takewhile(lambda k: self.nodes[k][0] == 'label', count(i + 1))
                if goal in behind or loop is None or goal not in loop.nodes:    # (another way into the middle of the loop would do harm)
                    self.replace[val.idx] = f'JMP {self.code.spelling[self.nodes[goal][1]]}'
                    self.insert.setdefault(val.idx, []).extend(loads)
                    return          # the new way to the label changes the facts

    # Step 7: the RTS of the called routine returns for this one, too.
    def _tail_calls(self) -> None:
        """Not when the called routine works with the stack of its caller: takes its return address (PLA / PLA / RTS), looks for
        something at a distance from S (TSX), or contains a macro."""
        for i, (kind, val) in enumerate(self.nodes):
            if kind == 'ins' and val.op == 'JSR' and not val.routine.needs_caller:
                behind, seen = i + 1, {i}
                while behind not in seen and (self.nodes[behind][0] == 'label' or _is_op(self.nodes[behind], 'JMP')):
                    seen.add(behind)
                    behind = self.flow.succ[behind][0] if len(self.flow.succ[behind]) == 1 else i
                if _is_op(self.nodes[behind], 'RTS'):
                    self.replace[val.idx] = f'JMP {val.operand}'

    # Labels that control certainly reaches from node j by loads, compares and branches.
    def _decided(self, start: int | None, state: KnownFacts) -> list[tuple[int, list[str]]]:
        """(label, loads): the farthest one first; only those behind a decided branch where the flags of
        the loads and compares are not needed.  A register that is needed there must have its value
        already, or is loaded in front of the jump."""
        before = {r: Facts._number(facts) for r, facts in zip('AXY', state)}
        regs = dict(before)
        source: dict[str, str] = {}         # register → the instruction that loaded it
        known = dict(state[-1])
        flags: dict[str, bool] = {}
        changed: set[str] = set()
        labels: list[tuple[int, list[str]]] = []
        decided = False
        seen: set[int] = set()
        j = start
        while j is not None and j not in seen:
            seen.add(j)
            kind, val = self.nodes[j]
            follow: int | None = j + 1
            if kind == 'label':
                needed = {r for r in changed & self.live_in[j] if regs.get(r) is None or regs[r] != before[r]}
                if decided and needed <= source.keys():
                    labels.insert(0, (j, [source[r] for r in sorted(needed)]))
            elif kind == 'ins' and val.op in _GOTO:
                if val.op in BRANCH_FLAG:
                    if BRANCH_FLAG[val.op] not in flags:
                        break
                    decided = True
                if val.op in _JUMPS or flags[BRANCH_FLAG[val.op]] == (val.op in ('BCS', 'BEQ', 'BMI')):
                    follow = self.flow.target[j]
            elif (kind == 'ins' and val.op in ('LDA', 'LDX', 'LDY', 'CMP', 'CPX', 'CPY', 'ORA', 'AND', 'EOR')
                  and (val.mode == 'imm' or self.facts.variable(val) is not None)):
                n = val.value[1] if is_imm(val.value) else known.get(val.key)
                r = 'A' if val.op in ('CMP', 'ORA', 'AND', 'EOR') else val.op[2]
                a = regs[r]
                changed |= NZ
                if val.op[0] == 'C':
                    flags = {}
                    changed.add('C')
                    if a is not None and n is not None:
                        flags = {'C': a >= n, 'Z': a == n, 'N': bool(a - n & 0x80)}
                else:
                    flags = {f: v for f, v in flags.items() if f == 'C'}
                    if val.op[0] != 'L':
                        both = a is not None and n is not None
                        n = {'ORA': cast(int, a) | cast(int, n), 'AND': cast(int, a) & cast(int, n),
                             'EOR': cast(int, a) ^ cast(int, n)}[val.op] if both else None
                    regs[r] = n
                    changed.add(r)
                    source.pop(r, None)
                    if val.op[0] == 'L':
                        source[r] = f'{val.op} {val.operand}'
                    if n is not None:
                        flags |= {'Z': n == 0, 'N': n >= 0x80}
            else:
                break
            j = follow
        return labels

    # Loads and transfers of a value that the register already has, or that another register has,
    # and stores of a value that the variable already has.
    def _redundant_loads(self) -> None:
        """They do not change any value, so all can go at once.  A variable in another register:
        LDA m → TXA (shorter and faster).  The store of an argument stays even if the parameter
        still has the value from the last call: the procedure may lose it, see `lost`."""
        for i, (kind, val) in enumerate(self.nodes):
            if kind != 'ins':
                continue
            ins: Ins = val
            regs = self.facts.before[i]
            if ins.op in STORE_OPS:
                key = self.facts.variable(ins)      # (None: no fact is about it)
                held = frozenset([('imm', 0)]) if ins.op == 'STZ' else regs[_REG_INDEX[ins.op[2]]]
                if (('cell', key) in held or (key, Facts._number(held)) in regs[-1]) and self.lost.get(cast(tuple, key), set()) <= {ins.proc}:
                    self.delete.add(ins.idx)
                continue
            if ins.op in ('TAX', 'TAY', 'TXA', 'TYA'):
                if regs[_REG_INDEX[ins.op[1]]] & regs[_REG_INDEX[ins.op[2]]] and not NZ & ins.live_out:
                    self.delete.add(ins.idx)
                continue
            value = self.facts.loaded_value(ins)
            if value is None:
                continue
            if value in regs[_REG_INDEX[ins.op[2]]]:
                if not NZ & ins.live_out:
                    self.delete.add(ins.idx)
            elif value[0] == 'cell':
                for r in 'XY' if ins.op == 'LDA' else 'A':
                    if value in regs[_REG_INDEX[r]]:
                        self.replace[ins.idx] = f'T{r}{ins.op[2]}'
                        break

    # Tree of the loops among the given nodes.
    def _loops(self, nodes: set[int]) -> list[Loop]:
        """Without its heads a loop falls apart into the loops inside."""
        loops: list[Loop] = []
        for part in self._components(nodes):
            loop = Loop(part)
            for i in sorted(part):
                self.innermost[i] = loop
                outside = [p for p in self.flow.preds[i] if p not in part]
                loop.entries += [(p, i) for p in outside]
                if self.flow.entered_from_outside(i):
                    loop.closed = False
                    loop.heads.append(i)
                elif outside:
                    loop.heads.append(i)
            if loop.heads:                  # otherwise it is never executed
                loop.inner = self._loops(part - set(loop.heads))
                loops.append(loop)
        return loops

    # Strongly connected components with a cycle.
    def _components(self, nodes: set[int]) -> list[set[int]]:
        """Only edges between the given nodes count.  The nodes in the order in which a walk against the edges leaves them,
        the last one first: what can be reached from one of them, apart from the parts already found, is its component."""
        order: list[int] = []
        seen: set[int] = set()
        work = [(i, False) for i in sorted(nodes)]
        while work:
            i, leave = work.pop()
            if leave:
                order.append(i)
            elif i in nodes and i not in seen:
                seen.add(i)
                work.append((i, True))
                work += [(p, False) for p in self.flow.preds[i]]
        result: list[set[int]] = []
        rest = set(nodes)
        for i in reversed(order):
            if i in rest:
                part = {i}
                work_in = [i]
                while work_in:
                    more = {j for j in self.flow.succ[work_in.pop()] if j in rest} - part
                    part |= more
                    work_in += more
                rest -= part
                if not part.isdisjoint(self.flow.succ[i]):
                    result.append(part)
        return result

    # Number of the connected part of the code (usually one routine) for every node.
    def _connected_parts(self) -> dict[int, int]:
        """Two parts have nothing in common but calls."""
        edges = [succ + preds for succ, preds in zip(self.flow.succ, self.flow.preds)]
        parts: dict[int, int] = {}
        for start in range(len(self.nodes)):
            if start not in parts:
                parts.update(dict.fromkeys(self.flow.reach([start], edges), start))
        return parts

    # Places between which a register keeps its value belong to one web.
    def _web_of(self, r: str) -> list[int]:
        """Web numbers of the places in front of the nodes; the place behind a node is the one in front of its successors."""
        webs = self._webs.get(r)
        if webs is None:
            parent = list(range(len(self.nodes)))

            def find(k: int) -> int:
                """Representative; the way to it gets shorter."""
                while parent[k] != k:
                    parent[k] = k = parent[parent[k]]
                return k

            for i, follow in enumerate(self.flow.succ):
                same = follow if r in self.written[i] else [i, *follow]
                for j in same:
                    parent[find(j)] = find(same[0])
            webs = self._webs[r] = [find(k) for k in range(len(parent))]
        return webs

    # True when no change of this pass concerns the registers at the nodes; then they are taken.
    def _take(self, nodes: Iterable[int], *registers: str) -> bool:
        """The steps make a register live, or change a dead one, in places that they do not check, but never
        outside of the webs at the nodes: one change per web is safe, and so is what it knows about the register."""
        wanted = {(r, self._web_of(r)[k]) for i in nodes for r in registers for k in (i, *self.flow.succ[i])}
        if not wanted.isdisjoint(self._used):
            return False
        self._used |= wanted
        return True

    # Line in front of which code for the edge p → i can be put, or None.
    def _place(self, p: int, i: int) -> int | None:
        """In front of a jump to the label, or of the label itself; not for a branch or a jump through a table."""
        if self.flow.target[p] != i:
            return self.code.line[i] if self.flow.falls[p] else None
        return self.code.line[p] if self.nodes[p][1].op in _JUMPS else None

    # Step 2 for the loops, the outermost ones first.
    def _hoist(self, loops: list[Loop]) -> None:
        """What cannot leave the outer loop is tried with the inner ones."""
        for loop in loops:
            if loop.closed:
                for r in 'AXY':
                    self._move_out(loop, r)
            self._hoist(loop.inner)

    # Move the loads of a register in front of the loop, if it is possible.
    def _move_out(self, loop: Loop, r: str) -> None:
        """All writes of the register in the loop must load the same value, which the loop
        does not change, and nothing in the loop may need the value from outside."""
        nodes = self.nodes
        if r in self._closed or not (self._taken[r] | self._moved[r]).isdisjoint(loop.nodes):
            return
        loads = [i for i in sorted(loop.nodes) if r in self.written[i]]
        compares: dict[int, str] = {}
        if r == 'A':        # LDA i / CMP n can use another register
            for i in loads:
                free = self._register_for_test(i, loop)
                if free:
                    compares[i] = free
            loads = [i for i in loads if i not in compares]
        value = self._one_value(loop, loads)
        if value is None:
            return
        removed = [i for i in loads if not NZ & nodes[i][1].live_out]
        there = [value in self.facts.after[p][_REG_INDEX[r]] for p, _ in loop.entries]
        places: list[int] = []
        for (p, i), known in zip(loop.entries, there):
            if known:
                continue
            place = self._place(p, i)
            if place is None or r in self.live_in[i] or NZ & self.live_in[i]:
                return
            places.append(place)
        if len(removed) < max(1, len(places)):
            return
        if any(there):              # it relies on the facts
            if self._moved[r] or self._taken[r]:
                return              # they may not hold any more; the next pass will do it
            self._closed.add(r)
        self._moved[r] |= loop.nodes
        for i, free in compares.items():
            self._taken[free].add(i)
            self._compare_with(i, free)
        for line in places:
            self.insert.setdefault(line, []).append(f'LD{r} {nodes[loads[0]][1].operand}')
        self.delete.update(nodes[i][1].idx for i in removed)

    # X or Y when it can be used instead of A in LDA i / CMP n, else ''.
    def _register_for_test(self, i: int, loop: Loop) -> str:
        """Neither A nor the other register may be needed behind the test.  A register that
        could leave the loop itself is not taken.  The best one is loaded with the same variable
        in the loop anyway, then one that the loop does not use."""
        test = self._test(i)
        if test is None or 'A' in self.nodes[test][1].live_out:
            return ''
        live = self.nodes[test][1].live_out
        loads = {r: [k for k in loop.nodes if r in self.written[k]] for r in 'YX'}
        free = [r for r in 'YX' if r not in live and not self._moved[r] and self._one_value(loop, loads[r]) is None]
        value = self.facts.loaded_value(self.nodes[i][1])
        free.sort(key=lambda r: (not any(_is_op(self.nodes[k], f'LD{r}') and self.facts.loaded_value(self.nodes[k][1]) == value
                                         for k in loads[r]), bool(loads[r])))
        return free[0] if free else ''

    # The value that all the given writes of a register load, when the loop does not change it, else None.
    def _one_value(self, loop: Loop, loads: list[int]) -> tuple | None:
        """None when the register is not written at all."""
        values = {self.facts.loaded_value(val) if kind == 'ins' else None for kind, val in (self.nodes[i] for i in loads)}
        value = values.pop() if len(values) == 1 else None
        if value is not None and value[0] == 'cell' and any(self.facts.writes_cell(self.nodes[i], value[1]) for i in loop.nodes):
            return None
        return value

    # Step 5 for the loops, the outermost ones first.
    def _constant_in_free_register(self, loops: list[Loop]) -> None:
        """LDA #n / STA v in the loop → LDY #n in front of it and STY v."""
        for loop in loops:
            if not self._store_from(loop):
                self._constant_in_free_register(loop.inner)

    # Find a constant and a register for one loop; True if it was done.
    def _store_from(self, loop: Loop) -> bool:
        """The constant that is loaded most often wins."""
        groups: dict[tuple, list[tuple[int, int]]] = {}
        code = [val if kind == 'ins' else None for kind, val in self.nodes]
        for i in sorted(loop.nodes):
            if _is_op(self.nodes[i], 'LDA') and self.nodes[i][1].mode == 'imm':
                last = stores_only(code[:i + STORE_RUN], i)
                if last:
                    groups.setdefault(self.nodes[i][1].value, []).append((i, i + last))
        places = [self._place(p, i) for p, i in loop.entries]
        if not groups or not loop.closed or None in places or any(NZ & self.live_in[i] for i in loop.heads):
            return False
        loads = max(groups.values(), key=len)
        touched = {r for i in loop.nodes for part in effects(self.nodes[i]) for r in part}
        for r in 'YX':
            if r not in touched and len(places) <= len(loads) and not any(r in self.live_in[i] for i in loop.heads):
                for line in places:
                    self.insert.setdefault(cast(int, line), []).append(f'LD{r} {self.nodes[loads[0][0]][1].operand}')
                for first, last in loads:           # (the LDA is dead then)
                    for i in range(first + 1, last + 1):
                        self.replace[self.nodes[i][1].idx] = f'ST{r} {self.nodes[i][1].operand}'
                return True
        return False

    # Step 3: the value is loaded into A only to be compared, later it is needed in X or Y.
    def _compare_in_index(self) -> None:
        """LDA i / CMP n / BCS end / TAY → LDY i / CPY n / BCS end.  The TAY may be behind a label
        (the beginning of a loop); the other ways to the label then get a TAY of their own."""
        for i in range(len(self.nodes)):
            test = self._test(i)
            if test is None:
                continue
            found = self._transfers_of_a(test)
            if found is None:
                continue
            r, transfers, others = found
            places = [self._place(p, j) for p, j in others]
            if (None in places or len(places) > len(transfers) or any(NZ & self.live_in[j] for _, j in others)
                    or not self._take({i, test, *transfers, *(k for edge in others for k in edge)}, r, 'A')):
                continue
            self._compare_with(i, r)
            self.delete.update(self.nodes[c][1].idx for c in transfers)
            for line in places:
                if line is not None:
                    self.insert.setdefault(line, []).append(f'TA{r}')

    # Last node of a test LDA variable [/ CMP number or variable] that begins at node i, or None.
    def _test(self, i: int, r: str = 'A') -> int | None:
        """Only the modes that LDX / LDY and CPX / CPY have as well.  r: the register used."""
        if not _is_op(self.nodes[i], f'LD{r}') or self.nodes[i][1].mode != 'abs':
            return None
        if _is_op(self.nodes[i + 1], 'CMP' if r == 'A' else f'CP{r}'):
            return i + 1 if self.nodes[i + 1][1].mode in ('imm', 'abs') else None
        return i

    # LDA i / CMP n → LDr i / CPr n, or back to A.
    def _compare_with(self, i: int, r: str) -> None:
        """i is the node of the load."""
        for k in range(i, cast(int, self._test(i, self.nodes[i][1].op[2])) + 1):
            ins: Ins = self.nodes[k][1]
            self.replace[ins.idx] = f'{"LD" if k == i else "CM" if r == "A" else "CP"}{r if k == i or r != "A" else "P"} {ins.operand}'

    # Where the value in A goes after node i, when it is only copied to X or only to Y.
    def _transfers_of_a(self, i: int) -> tuple[str, list[int], list[tuple[int, int]]] | None:
        """(register, transfers, edges that bring another value of A to the same transfers)."""
        r = ''
        transfers: list[int] = []
        touched: set[str] = set()
        region: set[int] = set()
        work = list(self.flow.succ[i])
        while work:
            j = work.pop()
            if j in region or 'A' not in self.live_in[j]:
                continue
            region.add(j)
            kind, val = self.nodes[j]
            if _is_op(self.nodes[j], 'RTS') or self.flow.entered_from_outside(j):
                return None                             # A goes to the caller, or comes from places that are not known
            if kind == 'ins' and val.op in ('TAX', 'TAY'):
                if r and r != val.op[2] or 'A' in val.live_out or NZ & val.live_out:
                    return None
                r = val.op[2]
                transfers.append(j)
                continue
            if kind != 'label':                         # an instruction or a known ASM block
                use, d = effects(self.nodes[j])
                if 'A' in use or 'A' in d:
                    return None
                touched |= use | d
            work += self.flow.succ[j]
        if not r or r in touched or r in self.nodes[i][1].live_out:
            return None
        others = [(p, j) for j in sorted(region) if self.nodes[j][0] == 'label'
                  for p in self.flow.preds[j] if p not in region and p != i]
        return r, transfers, others

    # Step 4 for the loops, the innermost ones first.
    def _keep_in_register(self, loops: list[Loop]) -> None:
        """The load at the beginning of the loop is needed only for the first pass."""
        for loop in loops:
            self._keep_in_register(loop.inner)
            for head in loop.heads:
                if not self.flow.entered_from_outside(head):
                    for r in 'YXA':
                        self._keep(loop, head, r)

    # The first load of a register behind a label: (node, value).
    def _first_load(self, head: int, r: str) -> tuple[int, tuple] | None:
        """Only straight code that neither uses the register nor changes the variable."""
        passed: list[int] = []
        for i in range(head + 1, len(self.nodes)):
            kind, val = self.nodes[i]
            if kind != 'ins' or self.flow.succ[i] != [i + 1]:
                return None
            use, d = effects(self.nodes[i])
            if r in use or r in d:
                value = self.facts.loaded_value(val) if val.op == f'LD{r}' else None
                if value is None or NZ & val.live_out or value[0] == 'cell' and any(
                        self.facts.writes_cell(self.nodes[k], value[1]) for k in passed):
                    return None
                return i, value
            passed.append(i)
        return None

    # Keep the value in the register from the end of the loop to its beginning.
    def _keep(self, loop: Loop, head: int, r: str) -> None:
        """Does nothing when it is not possible or not useful."""
        found = self._first_load(head, r)
        if found is None or NZ & self.live_in[head]:
            return
        load, value = found
        changes: list[tuple[str, int]] = []         # two ways to the head can share one change
        places: list[int] = []
        for p in self.flow.preds[head]:
            if value in self.facts.after[p][_REG_INDEX[r]]:
                continue
            if p in loop.nodes:
                change = self._make_available(p, r, value)
                if change is None:
                    return
                if change not in changes:
                    changes.append(change)
            else:
                place = self._place(p, head)
                if place is None:
                    return
                places.append(place)
        if len(places) > 1:
            return
        tests = [i for kind, i in changes if kind == 'test']
        used = {r, 'A'} if tests else {r}
        if not self._take({head, load, *self.flow.preds[head], *(i for _, i in changes), *(cast(int, self._test(i)) for i in tests)}, *used):
            return
        for kind, i in changes:
            ins: Ins = self.nodes[i][1]
            if kind == 'test':
                self._compare_with(i, r)
            else:                           # INC i → INY / STY i
                self.insert.setdefault(ins.idx, []).append(f'{ins.op[:2]}{r}')
                self.replace[ins.idx] = f'ST{r} {ins.operand}'
        for line in places:
            self.insert.setdefault(line, []).append(f'LD{r} {self.nodes[load][1].operand}')
        self.delete.add(self.nodes[load][1].idx)

    # INC i → INY / STY i when Y = i in front of it and i is loaded into Y again behind it.
    def _step_in_register(self) -> None:
        """The load, often behind the label of a carry, is then redundant."""
        for k, (kind, val) in enumerate(self.nodes):
            if kind != 'ins' or val.op not in ('INC', 'DEC') or self.facts.variable(val) is None:
                continue
            value = ('cell', val.key)
            for r in 'YX':
                if (value in self.facts.before[k][_REG_INDEX[r]] and r not in val.live_out
                        and val.idx not in self.replace and self._loaded_again(k, r, value) and self._take([k], r)):
                    self.insert.setdefault(val.idx, []).append(f'{val.op[:2]}{r}')
                    self.replace[val.idx] = f'ST{r} {val.operand}'
                    break

    # LDA i / CLC / ADC #n / STA i → INY … / STY i when Y = i + d with d near n (SEC / SBC: DEY).
    def _add_in_register(self) -> None:
        """When the carry is needed, CPY #(256 - n) sets it first (Y = i only).  Instead of LDA i it
        can be TYA with Y = i.  A longer step stays in A and goes to Y when i is loaded there again."""
        for k in range(len(self.nodes)):
            op, *rest = ops = self._ops(k, 4)
            if op not in ('LDA', 'TXA', 'TYA') or rest not in (['CLC', 'ADC', 'STA'], ['SEC', 'SBC', 'STA']):
                continue
            places = range(k, k + len(ops))
            load, _, add, store = (cast(Ins, self.nodes[i][1]) for i in places)
            key = self.facts.variable(store)
            if key is None or not is_imm(add.value):
                continue
            if self.facts.variable(load) != key if op == 'LDA' else ('cell', key) not in self.facts.before[k][_REG_INDEX[op[1]]]:
                continue
            again = next((r for r in 'YX' if r not in store.live_out and self._loaded_again(places[-1], r, ('cell', key))), None)
            if not {'A', 'V'} & store.live_out:
                for r in 'YX':
                    self._step_by_one(places, r, key, again == r)
            if again and self._take(places, again, 'A'):
                self.insert.setdefault(store.idx, []).append(f'TA{again}')
                self.replace[store.idx] = f'ST{again} {store.operand}'

    # Mnemonics of n nodes behind each other, '' for what is no instruction.
    def _ops(self, k: int, n: int) -> list[str]:
        """Fewer at the end of the code."""
        return [val.op if kind == 'ins' else '' for kind, val in self.nodes[k:k + n]]

    # One step of _add_in_register() with INX, INY, DEX or DEY, when it is possible.
    def _step_by_one(self, places: range, r: str, key: tuple, again: bool) -> None:
        """places: the four instructions; key: the variable; again: it is loaded into r again."""
        load, flag, add, store = (cast(Ins, self.nodes[i][1]) for i in places)
        d = next((f[2] if f[0] == 'off' else 0 for f in self.facts.before[places.start][_REG_INDEX[r]] if f[1] == key), None)
        if d is None or r in store.live_out:
            return
        up, n = add.op == 'ADC', cast(tuple, add.value)[1]
        count = (n - d if up else n + d) & 0xFF
        carry = 'C' in store.live_out
        if (count < (1 if NZ & store.live_out else 0) or count > (2 if carry else 4 if again else 3)
                or carry and d or not self._take(places, r, 'A')):
            return
        # the carry is (i >= 256 - n), or (i >= n) of a difference (regopt has removed CLC / ADC #0 before)
        code = [f'CP{r} #${256 - n if up else n:02X}'] if carry else []
        code += [f'{"IN" if up else "DE"}{r}'] * count
        self.insert.setdefault(load.idx, []).extend(code)
        self.replace[load.idx] = f'ST{r} {store.operand}'
        self.delete |= {flag.idx, add.idx, store.idx}

    # LDA i / BNE n / DEC p / n: SEC / SBC #k / STA v → DEY / BNE n / DEC p / n: DEY … / STY v when
    # Y = i + 1: mostly a step down of i (v = i) that takes the borrow from the old value.
    def _borrow_in_register(self) -> None:
        """Between the branch and its label only INC and DEC."""
        for i in range(len(self.nodes)):
            if self._ops(i, 2) != ['LDA', 'BNE']:
                continue
            label = i + 2
            while _is_op(self.nodes[label], 'DEC') or _is_op(self.nodes[label], 'INC'):
                label += 1
            if (self.flow.preds[label] != [i + 1, label - 1] or self.flow.entered_from_outside(label)
                    or self._ops(label + 1, 3) != ['SEC', 'SBC', 'STA']):
                continue
            places = range(i, label + 4)
            load, sub, store = (cast(Ins, self.nodes[k][1]) for k in (i, places[-2], places[-1]))
            key = self.facts.variable(load)
            if store.mode != 'abs' or not is_imm(sub.value) or not 1 <= sub.value[1] <= 4 or {'A', 'V', 'C'} & store.live_out:
                continue
            for r in 'YX':
                if (r not in store.live_out and ('off', key, 1) in self.facts.before[i][_REG_INDEX[r]]
                        and self._take(places, r, 'A')):
                    self.replace[load.idx] = f'DE{r}'
                    self.delete.add(sub.idx)                    # (the SEC is dead then)
                    self.insert.setdefault(store.idx, []).extend([f'DE{r}'] * sub.value[1])
                    self.replace[store.idx] = f'ST{r} {store.operand}'
                    break

    # LDY i → INY or DEY when Y = i - 1 or i + 1.
    def _load_by_step(self) -> None:
        """One byte and one cycle less.  The values do not change, so all can go at once."""
        for i, (kind, val) in enumerate(self.nodes):
            if kind != 'ins' or val.op not in ('LDX', 'LDY'):
                continue
            key = self.facts.variable(val)
            facts = self.facts.before[i][_REG_INDEX[val.op[2]]]
            if ('off', key, 255) in facts or ('off', key, 1) in facts:
                self.replace[val.idx] = ('IN' if ('off', key, 255) in facts else 'DE') + val.op[2]

    # True when a variable is loaded into a register behind node k before either of them changes.
    def _loaded_again(self, k: int, r: str, value: tuple) -> bool:
        """Only a short way is searched.  (Where the register is used first, it is live behind k: the callers ask for that.)"""
        seen: set[int] = set()
        work = list(self.flow.succ[k])
        while work and len(seen) < 30:
            j = work.pop(0)
            if j in seen:
                continue
            seen.add(j)
            if _is_op(self.nodes[j], f'LD{r}') and self.facts.loaded_value(self.nodes[j][1]) == value:
                return True
            if r not in self.written[j] and not self.facts.writes_cell(self.nodes[j], value[1]):
                work += self.flow.succ[j]
        return False

    # INC i … LDA i / CMP n in a loop that does not use X or Y → LDX i in front of it and INX … CPX n.
    def _counter_in_free_register(self, loops: list[Loop], loads: bool = False) -> None:
        """loads: also when the loop loads i but does not compare it (LDA i → TXA, one cycle).
        The innermost loops first.  i stays up to date in memory (STX i behind INX).  Registers
        that the callers do not need are free, too: the routine then does not keep them any more
        (`breaks_contract`: the summaries of the routines have to be computed again), so a loop
        that calls a changed routine has to wait for the next analysis."""
        live = self._live
        changed: set[tuple[int, str]] = set()       # (part of the code, register)
        relied: set[tuple[int, str]] = set()
        taken: dict[str, set[int]] = {'X': set(), 'Y': set()}       # nodes of the loops where it is a counter now

        def visit(loop: Loop) -> None:
            """One loop and those inside."""
            for inner in loop.inner:
                visit(inner)
            counter = self._find_counter(loop, loads)
            places = [self._place(p, i) for p, i in loop.entries]
            if (counter is None or not loop.closed or None in places or len(places) > 2
                    or any(NZ & live[i] for i in loop.heads)):
                return
            key, steps, tests, again, needed = counter
            part = self._parts[min(loop.nodes)]
            called = self._called_parts(loop)
            for r in 'XY':
                other = self._only_tests(loop, r, needed)
                # two loops without a common node do not disturb each other: r is dead in front of and behind them
                if (other is None or any(r in live[i] for i in loop.heads) or (part, r) in relied
                        or not taken[r].isdisjoint(loop.nodes) or any((c, r) in changed for c in called)):
                    continue
                self.breaks_contract = True
                changed.add((part, r))
                taken[r] |= loop.nodes
                relied.update((c, r) for c in called)
                operand = self.nodes[steps[0]][1].operand
                for line in places:
                    self.insert.setdefault(cast(int, line), []).append(f'LD{r} {operand}')
                # A = i behind a label: in front of a step that follows the label at once (INC i becomes INX there)
                for i in again:
                    self.insert.setdefault(self.code.line[i] + 1, []).append(f'T{r}A')
                for i in steps:
                    ins: Ins = self.nodes[i][1]
                    self.insert.setdefault(ins.idx, []).append(f'{ins.op[:2]}{r}')
                    self.replace[ins.idx] = f'ST{r} {ins.operand}'
                for i in tests:
                    self._compare_with(i, r)
                for i in other:
                    self._compare_with(i, 'A')
                return

        for loop in loops:
            visit(loop)

    # Registers and flags needed in front of every node when a routine need not keep what its callers do not need.
    @cached_property
    def _live(self) -> list[frozenset[str]]:
        """See register_liveness()."""
        return register_liveness(self.flow, self.flow.returns(self.routines, self.results, self.code, contract=False))[0]

    # Variables that a loop compares and changes only by INC / DEC: {key: steps}.
    def _counters(self, loop: Loop) -> dict[tuple, list[int]]:
        """The steps are nodes."""
        steps: dict[tuple, list[int]] = {}
        tested: set[tuple] = set()
        for i in sorted(loop.nodes):
            kind, val = self.nodes[i]
            key = self.facts.variable(val) if kind == 'ins' else None
            if key is None:
                continue
            if val.op in ('INC', 'DEC'):
                steps.setdefault(key, []).append(i)
            if self._test(i) is not None or val.op == 'DEC' and NZ & val.live_out:
                tested.add(key)             # (DEC i / BNE: the step is the test)
        return {key: steps[key] for key in steps
                if key in tested and not any(self.facts.writes_cell(self.nodes[i], key)
                                             for i in loop.nodes if i not in steps[key])}

    # The counter to be kept in X or Y: (key, steps, tests LDA i / CMP n, heads where A = i is
    # needed, what is needed in front of every node when it is loaded again there), or None.
    def _find_counter(self, loop: Loop, loads: bool) -> tuple[tuple, list[int], list[int], list[int], dict[int, frozenset[str]]] | None:
        """loads: see _counter_in_free_register()."""
        for key, steps in self._counters(loop).items():
            again = [i for i in loop.heads if ('cell', key) in self.facts.before[i][0]]
            needed = self._needed_in(loop, again)
            tests = [i for i in sorted(loop.nodes) if self.nodes[i][0] == 'ins' and self.nodes[i][1].key == key
                     and (last := self._test(i)) is not None and not any('A' in needed[j] for j in self.flow.succ[last])]
            uses = {self.nodes[i][1].op for i in loop.nodes if i not in steps
                    and self.nodes[i][0] == 'ins' and self.nodes[i][1].key == key}
            if tests or not uses or loads and 'LDA' in uses:
                return key, steps, tests, again if tests else [], needed if tests else self._needed_in(loop, [])
        return None

    # What is needed in front of the nodes of a loop, and of those where it ends, when A is loaded behind some labels.
    def _needed_in(self, loop: Loop, loaded: list[int]) -> dict[int, frozenset[str]]:
        """Less than without these loads: only what is in front of them can change."""
        needed = {j: self._live[j] for i in loop.nodes for j in (i, *self.flow.succ[i])}
        work = list(loaded)
        while work:
            i = work.pop()
            before = needed_before(self.nodes[i], self.flow.outside[i].union(*(needed[j] for j in self.flow.succ[i])))
            if i in loaded:
                before -= {'A'}
            if before != needed[i]:
                needed[i] = before
                work += [p for p in self.flow.preds[i] if p in loop.nodes]
        return needed

    # Tests LDX m / CPX n in a loop that uses X for nothing else and where A can do the same; else None.
    def _only_tests(self, loop: Loop, r: str, needed: dict[int, frozenset[str]]) -> list[int] | None:
        """An empty list: the loop does not use the register at all.  needed: see _needed_in()."""
        tests: list[int] = []
        covered: set[int] = set()
        for i in sorted(loop.nodes):
            if i in covered or not any(r in part for part in effects(self.nodes[i])):
                continue
            last = self._test(i, r)
            if last is None or any({'A', r} & needed[j] for j in self.flow.succ[last]):
                return None
            tests.append(i)
            covered.update(range(i, last + 1))
        return tests

    # Parts of the code with the routines that a loop can call.
    def _called_parts(self, loop: Loop) -> set[int]:
        """Also from the called routines."""
        entries = [entry for entry, calls in self.flow.callers.items() if not loop.nodes.isdisjoint(calls)]
        return {self._parts[i] for i in self.flow.reach(entries, self._edges_with_calls)}

    # See Flow.edges_with_calls().
    @cached_property
    def _edges_with_calls(self) -> list[list[int]]:
        """Computed only when a loop needs it."""
        return self.flow.edges_with_calls()

    # How the code in front of the jump p → head can leave the variable in X or Y.
    def _make_available(self, p: int, r: str, value: tuple) -> tuple[str, int] | None:
        """('test', node): LDA i [/ CMP n] → LDY i [/ CPY n]; ('step', node): INC i → INY / STY i
        when Y = i before it (_step_in_register() does that when i is loaded again nearby)."""
        if value[0] != 'cell' or r == 'A':
            return None
        k = p
        while self.nodes[k][0] == 'ins':
            val: Ins = self.nodes[k][1]
            test = self._test(k)
            if (test is not None and self.facts.loaded_value(val) == value
                    and not {'A', r} & self.nodes[test][1].live_out):
                return 'test', k        # (an earlier way to the same label ends with this test)
            if val.op in ('INC', 'DEC') and self.facts.variable(val) == value[1]:
                return ('step', k) if value in self.facts.before[k][_REG_INDEX[r]] and r not in val.live_out else None
            if r in self.written[k] or self.facts.writes_cell(self.nodes[k], value[1]):
                return None
            k -= 1
        return None
