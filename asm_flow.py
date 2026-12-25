# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

"""asm_flow.py — control flow of the generated assembly: what is known across labels, calls
and loops (-O1, used by regopt.py).

  * `Code`      the lines as nodes: ('ins', Ins) / ('label', name) / ('barrier', AsmBlock | None) /
                ('mark', None).  `nodes` has one opaque node per ASM block, `full` has the
                instructions of the blocks as well (used only for the summaries of routines).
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
from typing import Any, Iterable, Sequence, cast

from asm_model import (ALL, BRANCH_FLAG, EQU_RE, FLAGS, KNOWN_OPS, LABEL_RE, NZ, STORE_OPS, SYMOFF_RE, Ins, Resolver,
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
# Instructions that only move a register (PHP / PLP do not touch any of A, X, Y)
_MOVES: frozenset[str] = frozenset({'TAX', 'TAY', 'TXA', 'TYA', 'PHA', 'PHX', 'PHY'})
_IDENT_RE = re.compile(r'[A-Za-z_][\w$]*')
_JUMPS: frozenset[str] = frozenset({'JMP', 'BRA'})


class AsmBlock:
    """An ASM block: never changed, but what it reads and changes is known.  A known block has only known
    instructions, labels of its own (@name), branches to them, balanced pushes and pulls and goes on behind
    itself: then the analyses see the registers and flags it reads (before it sets them) and the variables
    it writes; the registers it does not change keep their values (decision of the user, 2026-12-15: what
    a block reads keeps the value that the generated code gives it, as without -O1)."""
    __slots__ = ('first', 'last', 'writes', 'falls', 'tail', 'known', 'labels', 'inside', 'reads', 'sets')

    def __init__(self, first: int) -> None:
        self.first = first                  # range of its nodes in Code.full
        self.last = first
        self.writes: frozenset[str] = AXY
        self.falls = True                   # the code behind the block can follow
        # its last instructions, behind the last label: always executed in front of the code that follows
        self.tail: list[Node] = []
        self.known = False                  # see the class
        self.labels = False                 # it has labels (a loop): its instructions are not one straight run
        self.inside: list[Node] = []        # its nodes
        self.reads: frozenset[str] = ALL    # registers and flags it can read before it sets them
        self.sets: frozenset[str] = NONE    # registers and flags it sets for sure (for liveness)


class Code:
    """The assembly lines as a list of nodes."""

    def __init__(self, lines: list[str | None], resolver: Resolver) -> None:
        self.nodes: list[Node] = []
        self.line: list[int] = []           # line number of every node of `nodes`
        self.full: list[Node] = []
        self.spelling: dict[str, str] = {}  # label → as it is written in the code
        self.opaque: set[str] = set()       # labels that can be entered from anywhere
        self._addresses: set[str] = set()   # names whose address is used
        self.asm_calls = False              # an ASM block calls a routine
        self.resolver = resolver
        self._scope = ''                    # last label that is not a cheap local one (@name)
        self._proc = ''
        self._parse(lines)
        # variables that can be reached through a pointer
        self.taken: frozenset[str] = frozenset(
            base for base, _, _ in (resolver.resolve(name) for name in self._addresses) if base)

    # Full name of a label: cheap local labels belong to the label before them.
    def _label(self, name: str) -> str:
        """Upper case, like all names of the compiler."""
        return (self._scope + name if name.startswith('@') else name).upper()

    # Instruction, or None when the line is not a known 6502 / 65C02 instruction.
    def _instruction(self, idx: int, code: str, line: str, in_asm: bool) -> Ins | None:
        """`line` is the whole line with its comment."""
        op, operand = split_instruction(code)
        if op not in KNOWN_OPS:
            return None
        ins = Ins(idx, op, operand)
        ins.proc = '' if in_asm else self._proc
        ins.in_asm = in_asm
        if op in _JUMPS or op == 'JSR' or op in BRANCH_FLAG:
            ins.target = self._label(ins.operand or '')
        self.resolver.annotate(ins, line)
        return ins

    # Remember the names in a text: labels that can be entered from anywhere, and variables
    # that can be reached through a pointer.
    def _mention(self, text: str, address: bool = True) -> None:
        """address=False: a plain equate, only another name of the same thing."""
        names = [name.upper() for name in _IDENT_RE.findall(text)]
        self.opaque.update(names)
        if address:
            self._addresses.update(names)

    # One line of an ASM block.
    def _asm_line(self, idx: int, code: str, line: str) -> None:
        """Anything else than labels, equates and known instructions is a barrier."""
        self._mention(code)
        if EQU_RE.match(code) and not code.endswith(':'):
            return
        m = LABEL_RE.match(code)
        if m:
            name = m.group(0)[:-1]
            if not name.startswith('@'):
                self._scope = name
            self.full.append(('label', self._label(name)))
            code = code[m.end():].strip()
            if not code:
                return
        ins = self._instruction(idx, code, line, True)
        if ins is None:
            self.full.append(('barrier', None))
            return
        self.asm_calls = self.asm_calls or ins.op in ('JSR', 'JMP')
        self.full.append(('ins', ins))

    # Add a node that is not inside an ASM block.
    def _add(self, node: Node, idx: int) -> None:
        """Such a node belongs to both lists."""
        self.nodes.append(node)
        self.line.append(idx)
        self.full.append(node)

    # Lines → nodes.
    def _parse(self, lines: list[str | None]) -> None:
        """Equates and comments are transparent; directives and data are barriers."""
        block: AsmBlock | None = None
        for idx, line in enumerate(lines):
            if line is None:
                continue
            stripped = line.strip()
            if stripped.startswith(';'):
                if stripped == '; ASM_BLOCK_BEGIN':
                    block = AsmBlock(len(self.full))
                    self.nodes.append(('barrier', block))
                    self.line.append(idx)
                elif stripped == '; ASM_BLOCK_END' and block is not None:
                    block.last = len(self.full)
                    block.falls = not (block.last > block.first and self.full[-1][0] == 'ins'
                                       and self.full[-1][1].op in ('RTS', 'RTI', 'JMP', 'BRA'))
                    inside = self.full[block.first:]
                    if all(kind != 'barrier' for kind, _ in inside):    # (a macro or .segment could do anything)
                        start = max((i + 1 for i, (kind, _) in enumerate(inside) if kind == 'label'), default=0)
                        block.tail = inside[start:]
                        block.inside = inside
                        block.labels = start > 0
                        block.known = block.falls and _plain_block(inside)
                    block = None
                elif stripped.startswith('; ZAP_EXPORTS'):
                    self._mention(stripped)
                continue
            code = stripped.split(';', 1)[0].strip()
            if not code:
                continue
            if block is not None:
                self._asm_line(idx, code, line)
                continue
            equate = EQU_RE.match(code)
            if equate and not code.endswith(':'):
                self._mention(equate.group(2), SYMOFF_RE.match(equate.group(2)) is None)
                continue
            if LABEL_RE.match(code):
                name, rest = (part.strip() for part in code.split(':', 1))
                if not name.startswith('@'):
                    self._scope = name
                self._add(('label', self._label(name)), idx)
                self.spelling[self._label(name)] = name
                if not name.startswith('__ZAP_'):
                    self._proc = name.upper()
                if rest:
                    self._mention(rest)
                    self._add(('barrier', None), idx)      # instruction or data on a label line
                continue
            if code.startswith('.'):
                self._mention(code)
                self._add(('mark' if code.lower().startswith('.segment') else 'barrier', None), idx)
                continue
            ins = self._instruction(idx, code, line, False)
            if ins is None:
                self._mention(code)
                self._add(('barrier', None), idx)
                continue
            if ins.operand and (ins.mode == 'imm' or ins.op == 'JMP' and ins.mode == 'ind'):
                self._mention(ins.operand)
            self._add(('ins', ins), idx)


class Flow:
    """Control flow graph of a node list.  JSR continues with the next node."""

    def __init__(self, nodes: list[Node], opaque: set[str]) -> None:
        self.nodes = nodes
        self.opaque = opaque
        self.label_at: dict[str, int] = {}
        twice: set[str] = set()
        for i, (kind, val) in enumerate(nodes):
            if kind == 'label':
                if str(val) in self.label_at:
                    twice.add(str(val))      # e.g. the same name in two .proc scopes
                self.label_at[str(val)] = i
        for name in twice:
            del self.label_at[name]
        self.twice = twice
        self.succ: list[list[int]] = []
        self.target: list[int | None] = []           # known target of a jump or branch
        self.falls: list[bool] = []                  # the next node can follow
        # the node can continue at an unknown place (RTS, unknown target, ASM block)
        self.exit_all: list[bool] = []
        n = len(nodes)
        for i, (kind, val) in enumerate(nodes):
            falls, t = i + 1 < n, None
            leaves = kind == 'barrier' and not (isinstance(val, AsmBlock) and val.known) or not falls
            if kind == 'ins':
                op = cast(Ins, val).op
                if op in BRANCH_FLAG or op in _JUMPS:
                    t = self.label_at.get(cast(Ins, val).target)
                    # SEC / BCS and CLC / BCC always jump
                    always = op in _JUMPS or i > 0 and _is_op(nodes[i - 1], {'BCS': 'SEC', 'BCC': 'CLC'}.get(op, '?'))
                    falls = falls and not always
                    leaves = leaves and not always or t is None
                elif op in ('RTS', 'RTI', 'BRK'):
                    falls, leaves = False, True
            elif isinstance(val, AsmBlock) and not val.falls:
                falls = False
            self.succ.append([i + 1] * falls + ([] if t is None else [t]))
            self.target.append(t)
            self.falls.append(falls)
            self.exit_all.append(leaves)
        self.preds: list[list[int]] = [[] for _ in range(n)]
        for i, ss in enumerate(self.succ):
            for j in ss:
                self.preds[j].append(i)
        self.callers: dict[int, list[int]] = {}      # label node of a routine → its JSR nodes
        for i, (kind, val) in enumerate(nodes):
            if kind == 'ins' and val.op == 'JSR':
                t = self.label_at.get(val.target)
                if t is not None:
                    self.callers.setdefault(t, []).append(i)

    # True when control can come to the label from a place that is not a predecessor.
    def entered_from_outside(self, i: int) -> bool:
        """Called routines and labels whose address is used."""
        kind, val = self.nodes[i]
        return kind == 'label' and (i in self.callers or val in self.opaque or val in self.twice)

    # Nodes that can be reached from the given ones.
    def reach(self, start: list[int], edges: list[list[int]] | None = None) -> set[int]:
        """Along `succ`, or along the given edges."""
        edges = self.succ if edges is None else edges
        seen = set(start)
        work = list(start)
        while work:
            for j in edges[work.pop()]:
                if j not in seen:
                    seen.add(j)
                    work.append(j)
        return seen

    # Where the routines return to.
    def returns(self, routines: 'Routines', procedures: set[str], asm_calls: bool, contract: bool = True
                ) -> tuple[dict[int, frozenset[str]], dict[int, set[int]], dict[int, set[int]]]:
        """(registers needed at each RTS apart from those of the known calls, RTS → its JSR nodes,
        JSR → RTS nodes of the routine).  contract: a routine must keep the registers of its
        summary, because something may already rely on it.
        Unknown callers of a function need the registers, and the flags if an ASM block calls
        something; a procedure returns nothing."""
        needed: dict[int, frozenset[str]] = {}
        back: dict[int, set[int]] = {}
        ends_of: dict[int, set[int]] = {}
        for i, (kind, val) in enumerate(self.nodes):
            calls = self.callers.get(i, [])
            # code behind RTS or JMP without a label is never executed
            unknown = kind == 'label' and (val in self.opaque or val in self.twice) or (
                not self.preds[i] and not calls and (i == 0 or kind == 'label' or isinstance(val, AsmBlock)))
            if not calls and not unknown:
                continue
            needs = NONE
            if unknown and not (kind == 'label' and val in procedures):
                needs = AXY | (FLAGS if asm_calls else NONE)
            if contract and kind == 'label' and val in routines.by_name:
                needs = needs | routines.by_name[str(val)].keeps
            ends = {j for j in self.reach([i]) if _is_op(self.nodes[j], 'RTS')}
            for j in ends:
                needed[j] = needed.get(j, NONE) | needs
                back.setdefault(j, set()).update(calls)
            for call in calls:
                ends_of[call] = ends
        return needed, back, ends_of


# True for an instruction node with the given mnemonic.
def _is_op(node: Node, op: str) -> bool:
    """Labels and barriers have no mnemonic."""
    return node[0] == 'ins' and node[1].op == op


class Routine:
    """What a call of a routine does."""
    __slots__ = ('keeps', 'passes', 'reads', 'looks_at', 'writes', 'wild', 'uses', 'through', 'odd', 'nz_from')

    def __init__(self) -> None:
        self.keeps: frozenset[str] = AXY        # registers with the same value after the call
        self.passes: frozenset[str] = NONE      # registers that have the same value on some path
        self.reads: frozenset[str] = NONE       # registers whose value it needs, not only saves
        self.nz_from: frozenset[str] = NONE     # registers whose value N and Z can show after the call
        self.writes: frozenset[str] = NONE      # base symbols of the variables it writes
        self.looks_at: frozenset[str] = NONE    # ... and of those it reads
        self.wild = False                       # it can read and write any variable (unknown code)
        self.odd = False                        # it does not return normally / works with S
        self.uses: frozenset[str] = NONE        # registers and flags it reads
        self.through: frozenset[str] = NONE     # ... that can pass through it untouched


# Bases of the variables an instruction reads and writes; None = it can be any variable.
def used_bases(ins: Ins, code: Code) -> tuple[frozenset[str] | None, frozenset[str] | None]:
    """Volatile and fixed-address variables are never tracked, so they do not count."""
    reads, writes = mem_rw(ins)
    if not reads and not writes:
        return NONE, NONE
    if ins.mode in ('ind', 'indx', 'indy'):
        if ins.base is None:
            return None, code.taken if writes else NONE
        return frozenset((ins.base,)) | (code.taken if reads else NONE), code.taken if writes else NONE
    if ins.base is not None:
        bases: frozenset[str] | None = frozenset((ins.base,))
    else:
        m = _IDENT_RE.match(ins.operand or '') if ins.in_asm else None
        bases = NONE if not ins.in_asm or m and m.group(0).upper() in code.resolver.volatile_labels else None
    return bases if reads else NONE, bases if writes else NONE


class Routines:
    """Summaries of all called routines, computed over the call tree."""

    def __init__(self, code: Code, handlers: set[str] = set()) -> None:
        """handlers: labels of declared interrupt handlers (others are recognised by their end)."""
        self.flow = Flow(code.full, code.opaque)
        self.code = code
        self.handlers = handlers
        self.by_name: dict[str, Routine] = {
            str(code.full[i][1]): Routine() for i in self.flow.callers}
        changed = True
        while changed:                  # recursion and calls of routines not yet seen
            changed = False
            for name, routine in self.by_name.items():
                changed |= self._summarise(self.flow.label_at[name], routine)
        self.interrupt_writes, self.interrupt_uses = self._interrupt_variables()

    # Walk through one routine with symbolic registers and stack; True if the summary changed.
    def _summarise(self, entry: int, routine: Routine) -> bool:
        """A value is the set of its possible origins: 'A', 'X', 'Y' (the registers at the entry)
        and '?'.  The summaries start as "keeps everything, reads and writes nothing" and only
        get worse."""
        if routine.odd:
            return False
        flow = self.flow
        keeps, writes, wild, odd = routine.keeps, set(routine.writes), routine.wild, False
        reads: set[str] = set(routine.reads)
        passes, nz_from, looks_at = routine.passes, routine.nz_from, set(routine.looks_at)
        # values of A, X, Y, the stack and the value that N and Z were set from
        states: dict[int, tuple] = {entry: (*(frozenset(r) for r in 'AXY'), (), _UNKNOWN)}
        work = [entry]

        def step(ins: Ins, state: tuple) -> tuple | None:
            """An instruction that goes on behind itself (also one of a known ASM block); None: odd."""
            nonlocal wild, writes, looks_at, odd, reads
            regs = dict(zip('AXY', state))
            if ins.op == 'JSR':
                callee = self.by_name.get(ins.target)
                if callee is None:
                    # e.g. the operating system: it knows only the addresses it was given
                    writes |= self.code.taken
                    looks_at |= self.code.taken
                    reads |= AXY
                    return (_UNKNOWN, _UNKNOWN, _UNKNOWN, state[3], _UNKNOWN)
                wild |= callee.wild
                writes |= callee.writes
                looks_at |= callee.looks_at
                odd = odd or callee.odd
                reads = reads.union(*(regs[r] for r in callee.reads))
                return (*(regs[r] if r in callee.keeps else regs[r] | _UNKNOWN for r in 'AXY'), state[3],
                        state[4].union(_UNKNOWN, *(regs[r] for r in callee.nz_from)))
            seen, changed = used_bases(ins, self.code)
            wild |= seen is None or changed is None
            looks_at |= seen or NONE
            writes |= changed or NONE
            if ins.op not in _MOVES:
                use = use_def(ins)[0]
                reads = reads.union(state[4] if NZ & use else NONE, *(regs[r] for r in use & AXY))
            return self._registers_after(ins, state)

        while work and not odd:
            i = work.pop()
            kind, val = flow.nodes[i]
            state: tuple | None = states[i]
            if isinstance(val, AsmBlock) and val.known and not val.labels:
                for kind_in, inner in val.inside:           # one straight run
                    state = step(cast(Ins, inner), state) if state is not None else None
                odd = odd or state is None
            elif kind == 'barrier':
                odd = True
            elif kind == 'ins':
                ins: Ins = cast(Ins, val)
                regs = dict(zip('AXY', state))
                if ins.op == 'RTS':
                    odd = state[3] != ()
                    keeps = keeps & frozenset(r for r in AXY if regs[r] == {r})
                    passes = passes | frozenset(r for r in AXY if r in regs[r])
                    for r in AXY:
                        reads |= regs[r] - {r}          # returned in another register
                    nz_from |= state[4] & AXY
                elif flow.exit_all[i] and ins.target != '*':
                    odd = True
                else:
                    state = step(ins, state)
                    odd = odd or state is None
            if state is None:
                break
            for j in flow.succ[i]:
                old = states.get(j)
                new = state if old is None else self._join(old, state)
                if new != old:
                    states[j] = new
                    work.append(j)
        if odd:
            keeps, wild, reads = NONE, True, set(AXY)
        after = (keeps, passes, frozenset(reads & AXY), frozenset(looks_at), frozenset(writes), nz_from, wild, odd)
        before = (routine.keeps, routine.passes, routine.reads, routine.looks_at, routine.writes, routine.nz_from,
                  routine.wild, routine.odd)
        (routine.keeps, routine.passes, routine.reads, routine.looks_at, routine.writes, routine.nz_from,
         routine.wild, routine.odd) = after
        return before != after

    # State where two paths meet.
    @staticmethod
    def _join(a: tuple, b: tuple) -> tuple:
        """All possible origins; a stack with a different depth is unknown (None)."""
        stack = None
        if a[3] is not None and b[3] is not None and len(a[3]) == len(b[3]):
            stack = tuple(x | y for x, y in zip(a[3], b[3]))
        return (*(x | y for x, y in zip(a[:3], b[:3])), stack, a[4] | b[4])

    # Symbolic registers and stack after an instruction that is not a jump, call or return.
    @staticmethod
    def _registers_after(ins: Ins, state: tuple) -> tuple | None:
        """None: the routine works with the stack pointer or takes its return address."""
        op = ins.op
        regs, stack, nz = list(state[:3]), state[3], state[4]
        if op in ('TSX', 'TXS'):
            return None
        if op in ('TAX', 'TAY', 'TXA', 'TYA'):
            regs[_REG_INDEX[op[2]]] = nz = regs[_REG_INDEX[op[1]]]
        elif op in ('PHA', 'PHX', 'PHY', 'PHP'):
            if stack is not None:
                stack = (*stack, _UNKNOWN if op == 'PHP' else regs[_REG_INDEX[op[2]]])
        elif op in ('PLA', 'PLX', 'PLY', 'PLP'):
            if not stack:
                return None
            nz = _UNKNOWN                   # PHP has read the flags
            if op != 'PLP':
                regs[_REG_INDEX[op[2]]] = nz = stack[-1]
            stack = stack[:-1]
        else:
            d = use_def(ins)[1]
            for r in d & AXY:
                regs[_REG_INDEX[r]] = _UNKNOWN
            if NZ & d:                      # BIT #n, TRB and TSB change only Z
                nz = _UNKNOWN if NZ <= d else nz | _UNKNOWN
        return (*regs, stack, nz)

    # Variables that interrupt handlers (and what they call) write, and all that they use.
    def _interrupt_variables(self) -> tuple[frozenset[str], frozenset[str]]:
        """Such variables should be VOLATILE; when they are not, at least nothing is assumed about
        the former and no store into the latter is removed.  A handler ends with RTI or jumps
        to the operating system."""
        flow = self.flow
        work = [i for i, (kind, val) in enumerate(flow.nodes)
                if kind == 'ins' and (val.op == 'RTI' or
                                      val.op == 'JMP' and flow.exit_all[i] and val.target != '*')]
        nodes = flow.reach(work, flow.preds) | flow.reach([flow.label_at[h] for h in self.handlers if h in flow.label_at])
        work = list(nodes)
        while work:
            called = {flow.label_at[val.target] for kind, val in (flow.nodes[i] for i in work)
                      if kind == 'ins' and val.op == 'JSR' and val.target in self.by_name}
            work = [i for i in flow.reach(list(called)) if i not in nodes] if called else []
            nodes.update(work)
        instructions = [flow.nodes[i][1] for i in nodes if flow.nodes[i][0] == 'ins']
        for i in nodes:                     # the instructions of ASM blocks, too
            block = flow.nodes[i][1]
            if isinstance(block, AsmBlock):
                instructions += [val for kind, val in self.code.full[block.first:block.last] if kind == 'ins']
        return (NONE.union(*(used_bases(ins, self.code)[1] or NONE for ins in instructions)),
                frozenset(ins.base for ins in instructions if ins.base is not None))

    # Registers and flags read by every routine, and those that can pass through it.
    def update_uses(self, code: Code) -> None:
        """Backward over the current code (the other facts stay valid while the code is
        being optimised: a register that a routine keeps counts as live at its RTS)."""
        flow = self.flow = Flow(code.full, code.opaque)
        n = len(flow.nodes)
        uses: list[frozenset[str]] = [NONE] * n
        through: list[frozenset[str]] = [NONE] * n
        work = list(range(n))
        waiting = [True] * n
        while work:
            i = work.pop()
            waiting[i] = False
            kind, val = flow.nodes[i]
            u: frozenset[str] = NONE
            t: frozenset[str] = NONE
            for j in flow.succ[i]:
                u, t = u | uses[j], t | through[j]
            if kind == 'ins':
                ins: Ins = val
                if ins.op == 'RTS':
                    t = ALL
                elif ins.op == 'JSR':
                    entry, callee = flow.label_at.get(ins.target), self.by_name.get(ins.target)
                    if entry is None or callee is None:
                        u = ALL
                    else:       # a register that is only saved and restored passes through
                        passes = through[entry] | callee.passes
                        shown = callee.nz_from if NZ & u else NONE
                        u, t = uses[entry] & (callee.reads | FLAGS) | u & passes | shown, t & passes
                elif flow.exit_all[i]:
                    if ins.target != '*':
                        u = t = ALL
                else:
                    use, d = use_def(ins)
                    u, t = (u - d) | use, t - d
            elif isinstance(val, AsmBlock) and val.known:
                u, t = (u - val.sets) | val.reads, t - val.writes - FLAGS
            elif flow.exit_all[i]:
                u = t = ALL
            if u != uses[i] or t != through[i]:
                uses[i], through[i] = u, t
                for p in flow.preds[i] + flow.callers.get(i, []):
                    if not waiting[p]:
                        waiting[p] = True
                        work.append(p)
        for name, routine in self.by_name.items():
            at = flow.label_at.get(name)
            if at is not None:
                routine.uses, routine.through = uses[at] & (routine.reads | FLAGS), through[at] | routine.passes

    # Connect the calls with the summaries and find the registers written by ASM blocks.
    def attach(self, code: Code) -> None:
        """Called for every new node list."""
        self.update_uses(code)
        for kind, val in code.full:
            if kind == 'ins' and val.op == 'JSR':
                val.routine = self.by_name.get(val.target)
        for kind, val in code.nodes:
            if isinstance(val, AsmBlock):
                val.writes = frozenset().union(*(
                    written_registers(node) for node in code.full[val.first:val.last]))
                if val.known:
                    val.reads, val.sets = _block_reads(val.inside), _block_sets(val)


# True for the instructions of a known ASM block (see AsmBlock); labels and other kinds were checked before.
def _plain_block(inside: list[Node]) -> bool:
    """Only labels of its own, branches to them, no exit, balanced pushes and pulls (without labels)."""
    labels = {val for kind, val in inside if kind == 'label'}
    if any('@' not in name for name in labels):
        return False                        # another block or the program could jump there
    depth = 0
    for kind, ins in inside:
        if kind != 'ins':
            continue
        op = ins.op
        if op in ('RTS', 'RTI', 'BRK', 'TSX', 'TXS') or (op in _JUMPS or op in BRANCH_FLAG) and ins.target not in labels:
            return False
        if op in ('PHA', 'PHX', 'PHY', 'PHP', 'PLA', 'PLX', 'PLY', 'PLP'):
            depth += 1 if op.startswith('PH') else -1
            if depth < 0 or labels:
                return False
    return depth == 0


# Registers and flags that a node sets for sure: an instruction its results, a call nothing.
def _sure_sets(node: Node) -> frozenset[str]:
    """What a called routine may change counts as changed elsewhere, but not as set here."""
    if node[0] != 'ins' or node[1].op == 'JSR':
        return NONE
    return frozenset(use_def(node[1])[1])


# Registers and flags that the nodes of a known block can read before they set them.
def _block_reads(inside: list[Node]) -> frozenset[str]:
    """Behind a label nothing counts as set (a branch can come from anywhere in the block)."""
    reads: set[str] = set()
    defined: set[str] = set()
    for node in inside:
        if node[0] == 'label':
            defined = set()
            continue
        use, d = effects(node)
        reads |= set(use) - defined
        defined |= _sure_sets(node)
    return frozenset(reads)


# Registers and flags that a known block sets for sure: its first and its last straight run are always executed.
def _block_sets(block: 'AsmBlock') -> frozenset[str]:
    """Without labels all of it."""
    labels = [i for i, (kind, _) in enumerate(block.inside) if kind == 'label']
    runs = block.inside if not labels else block.inside[:labels[0]] + block.inside[labels[-1] + 1:]
    return NONE.union(*(_sure_sets(node) for node in runs))


# Registers A/X/Y that a node can change.
def written_registers(node: Node) -> frozenset[str]:
    """Unknown code changes all of them."""
    kind, val = node
    if kind == 'ins':
        ins: Ins = val
        if ins.op == 'JSR':
            return AXY - ins.routine.keeps if ins.routine else AXY
        return AXY & use_def(ins)[1]
    if kind == 'barrier':
        return val.writes if isinstance(val, AsmBlock) else AXY
    return NONE


# Registers and flags that a node reads and those that it can change.
def effects(node: Node) -> tuple[frozenset[str] | set[str], frozenset[str] | set[str]]:
    """Like use_def, but it knows what a called routine does."""
    kind, val = node
    if kind == 'ins' and val.op != 'JSR':
        return use_def(val)
    if kind in ('label', 'mark'):
        return NONE, NONE
    if isinstance(val, AsmBlock):
        return (val.reads if val.known else ALL), written_registers(node) | FLAGS
    return (val.routine.uses if kind == 'ins' and val.routine else ALL), written_registers(node) | FLAGS


# The LDA #n and the stores behind it that are looked at for a constant in X or Y: a longer run stays in A (moving it costs
# more than it saves, e.g. twelve stores of a 0 that A already holds)
STORE_RUN = 12


# Number of stores behind LDA #n when the constant is needed only by them, else 0.
def stores_only(code: Sequence[Ins | None], start: int) -> int:
    """code[start] is the LDA; the stores must be possible with STX / STY as well."""
    for n in range(start + 1, len(code)):
        ins = code[n]
        if ins is None or ins.op != 'STA' or ins.mode != 'abs':
            return 0
        if 'A' not in ins.live_out:
            first = code[start]
            return 0 if first is None or NZ & first.live_out or NZ & ins.live_out else n - start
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
        known: dict[int, KnownFacts] = {}     # label node → meet of the paths seen so far
        work: list[int] = []
        for i, (kind, _) in enumerate(flow.nodes):
            if kind == 'label' and flow.entered_from_outside(i) or i == 0 or not flow.preds[i]:
                known[i] = _NO_FACTS
                work.append(i)
        while work:
            i = work.pop()
            state = known[i]
            while True:
                self.before[i] = state
                state = self.after[i] = self._step(flow.nodes[i], state)
                follow = -1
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
                if follow < 0:
                    break
                i = follow

    # The value an instruction loads: ('imm', n) / ('sym', text) / ('cell', key) or None.
    def loaded_value(self, ins: Ins) -> tuple | None:
        """Only LDA / LDX / LDY of a constant or of an ordinary variable."""
        if ins.op not in ('LDA', 'LDX', 'LDY') or ins.volatile:
            return None
        if ins.value is not None:
            return ins.value
        if ins.mode == 'abs' and ins.key is not None and ins.base not in self.hidden:
            return ('cell', ins.key)
        return None

    # True when a node can change the variable.
    def writes_cell(self, node: Node, key: tuple) -> bool:
        """key is the canonical memory key of one byte."""
        kind, val = node
        if isinstance(val, AsmBlock) and val.known:
            return any(self.writes_cell(inner, key) for inner in val.inside)
        if kind == 'barrier':
            return True
        if kind != 'ins':
            return False
        ins: Ins = cast(Ins, val)
        if ins.op == 'JSR':
            return ins.routine is None or ins.routine.wild or key[0] in ins.routine.writes
        if not mem_rw(ins)[1]:
            return False
        if ins.mode in ('ind', 'indx', 'indy'):
            return key[0] in self.taken
        return ins.key == key if ins.mode == 'abs' else ins.base == key[0]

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
        """Registers first, then the variables that no longer have the same value."""
        kind, val = node
        if kind in ('label', 'mark'):
            return state
        if isinstance(val, AsmBlock):
            if val.known and not val.labels:            # one straight run: step through it
                for inner in val.inside:
                    state = self._step(inner, state)
                return state
            # known: what it does not change keeps its value; else nothing; what it does at its end is known
            state = self._forget(node, state) if val.known else _NO_FACTS
            for inner in val.tail:
                state = self._step(inner, state)
            return state
        regs, known = list(state[:3]), state[3]
        if kind == 'ins':
            ins: Ins = val
            op = ins.op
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
            if state == _NO_FACTS and op not in STORE_OPS:
                return state
            if op in ('INX', 'DEX', 'INY', 'DEY'):
                r = _REG_INDEX[op[2]]
                n = self._number(regs[r])
                by = 1 if op[0] == 'I' else -1
                moved = self._moved(regs[r], None, by)
                regs[r] = moved if n is None else moved | self._constant(n + by & 0xFF, known)
                return (regs[0], regs[1], regs[2], known)
            if (op in ('INC', 'DEC') and ins.mode == 'abs' and ins.key is not None and not ins.volatile
                    and ins.base not in self.hidden):
                by = 1 if op == 'INC' else -1
                regs = [self._moved(facts, ins.key, -by) for facts in regs]
                known = frozenset((key, value + by & 0xFF if key == ins.key else value) for key, value in known)
                return (regs[0], regs[1], regs[2], known)
        after = self._forget(node, (regs[0], regs[1], regs[2], known))
        regs, known = list(after[:3]), after[3]
        if kind == 'ins':
            ins = val
            if (ins.op in STORE_OPS and ins.mode == 'abs' and ins.key is not None
                    and not ins.volatile and ins.base not in self.hidden):
                cell = ('cell', ins.key)
                n = 0 if ins.op == 'STZ' else self._number(regs[_REG_INDEX[ins.op[2]]])
                if n is not None:
                    known = known | {(ins.key, n)}
                    regs = [facts | {cell} if ('imm', n) in facts else facts for facts in regs]
                else:
                    regs[_REG_INDEX[ins.op[2]]] |= {cell}
        return (regs[0], regs[1], regs[2], known)

    # Facts without what a node can change: its registers and the variables it can write.
    def _forget(self, node: Node, state: KnownFacts) -> KnownFacts:
        """Shared by instructions, calls and known ASM blocks."""
        regs, known = list(state[:3]), state[3]
        for r in written_registers(node):
            regs[_REG_INDEX[r]] = NONE
        changed = {f[1] for facts in regs for f in facts if f[0] in ('cell', 'off')} | {key for key, _ in known}
        changed = {key for key in changed if self.writes_cell(node, key)}
        if changed:
            regs = [frozenset(f for f in facts if f[0] not in ('cell', 'off') or f[1] not in changed) for facts in regs]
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
    routine: Routine | None = node[1].routine if _is_op(node, 'JSR') else None
    if routine is not None:
        return routine.uses | out & routine.through | (routine.nz_from if NZ & out else NONE)
    if isinstance(node[1], AsmBlock):
        return (out - node[1].sets) | node[1].reads if node[1].known else ALL
    if node[0] == 'barrier':
        return ALL
    use, d = effects(node)
    return frozenset((out - d) | use)


# Registers and flags needed behind every node, computed without the contract of Flow.returns().
def register_liveness(flow: Flow, routines: Routines, procedures: set[str], asm_calls: bool) -> list[frozenset[str]]:
    """Value at the entry of the node.  The result is valid until a routine stops keeping a register."""
    needed, returns_to, ends_of = flow.returns(routines, procedures, asm_calls, contract=False)
    n = len(flow.nodes)
    live_in: list[frozenset[str]] = [NONE] * n
    live_out: list[frozenset[str]] = [NONE] * n
    work = list(range(n))
    waiting = [True] * n
    while work:
        i = work.pop()
        waiting[i] = False
        node = flow.nodes[i]
        out = ALL if flow.exit_all[i] else NONE
        if flow.exit_all[i] and node[0] == 'ins' and node[1].op in _JUMPS and node[1].target == '*':
            out = NONE                  # endless loop: end of the program
        if _is_op(node, 'RTS'):
            out = needed.get(i, ALL).union(*(live_out[c] for c in returns_to.get(i, ())))
        out = out.union(*(live_in[j] for j in flow.succ[i]))
        again = list(ends_of.get(i, ())) if out != live_out[i] else []
        live_out[i] = out
        before = needed_before(node, out)
        if before != live_in[i]:
            live_in[i] = before
            again += flow.preds[i]
        for j in again:
            if not waiting[j]:
                waiting[j] = True
                work.append(j)
    return live_in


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
      6. a jump to a test whose result is known (the entry of a loop) goes where the test goes."""

    def __init__(self, code: Code, flow: Flow, facts: Facts, live_in: list[frozenset[str]],
                 routines: Routines, procedures: set[str], lost: dict[tuple, set[str]]) -> None:
        self.code, self.flow, self.facts, self.live_in = code, flow, facts, live_in
        self.routines, self.procedures = routines, procedures
        self.lost = lost                            # variable → procedures whose RTS makes it dead
        self.breaks_contract = False
        self._calls: dict[int, set[int]] = {}       # part of the code → parts with the called routines
        self.nodes = flow.nodes
        self.delete: set[int] = set()               # lines to delete
        self.replace: dict[int, str] = {}           # line → new instruction
        self.insert: dict[int, list[str]] = {}      # line → instructions to put in front of it
        self.written = [written_registers(node) for node in flow.nodes]
        self.innermost: dict[int, Loop] = {}        # node → the innermost loop around it
        self._moved: set[str] = set()               # registers with a load moved in this pass
        self._closed: set[str] = set()              # ... that relied on facts
        self._taken: dict[str, set[int]] = {'A': set(), 'X': set(), 'Y': set()}     # nodes that use it newly
        self._webs: dict[str, list[int]] = {}       # register → web of its value in front of (2i) and behind (2i + 1) node i
        self._used: set[tuple[str, int]] = set()    # (register, web) changed by the steps 3 to 5

    # Find the rewrites; True if there are some.
    def run(self) -> bool:
        """The steps are described at the class."""
        self._redundant_loads()
        if not self._changed():
            loops = self._loops(set(range(len(self.nodes))))
            self._hoist(loops, AXY)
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
        return self._changed()

    # True when there is something to do.
    def _changed(self) -> bool:
        """Any of the three kinds of changes."""
        return bool(self.delete or self.replace or self.insert)

    # Step 6: JMP test … test: LDA i / CMP #n / BCC body → JMP body when i is known at the JMP.
    def _known_tests(self) -> None:
        """What the test leaves in the registers and flags must not be needed there.  It is the
        last step, because the others look for the test behind the label where a loop is entered."""
        for i, (kind, val) in enumerate(self.nodes):
            target = self.flow.target[i]
            if kind != 'ins' or val.op not in _JUMPS or target is None:
                continue
            state = self.facts.after[i]
            loop = self.innermost.get(target)
            for goal, loads in self._decided(target, state):
                if not (all(self.nodes[k][0] == 'label' for k in range(i + 1, goal + 1)) and goal > i
                        or loop is None or goal not in loop.nodes):
                    continue        # another way into the middle of the loop would do harm
                self.replace[val.idx] = f'JMP {self.code.spelling[str(self.nodes[goal][1])]}'
                if loads:
                    self.insert.setdefault(val.idx, []).extend(loads)
                    return
                if any(not facts <= now for facts, now in zip(self.facts.before[goal], state)):
                    return          # the new way to the label changes the facts
                break

    # Labels that control certainly reaches from node j by loads, compares and branches.
    def _decided(self, j: int, state: KnownFacts) -> list[tuple[int, list[str]]]:
        """(label, loads): the farthest one first; only those behind a decided branch where the flags of
        the loads and compares are not needed.  A register that is needed there must have its value
        already, or is loaded in front of the jump."""
        regs = {r: Facts._number(state[k]) for r, k in _REG_INDEX.items()}
        before = dict(regs)
        source: dict[str, str] = {}         # register → the instruction that loaded it
        known = dict(state[3])
        flags: dict[str, bool] = {}
        changed: set[str] = set()
        labels: list[tuple[int, list[str]]] = []
        decided = False

        def value_of(ins: Ins) -> int | None:
            """Constant operand."""
            if ins.value is not None:
                return ins.value[1] if is_imm(ins.value) else None
            return known.get(ins.key)

        for _ in range(40):
            kind, val = self.nodes[j]
            if kind == 'label':
                needed = {r for r in changed & self.live_in[j] if regs.get(r) is None or regs[r] != before[r]}
                if decided and needed <= source.keys() and '@' not in val and val not in self.flow.twice:
                    labels.insert(0, (j, [source[r] for r in sorted(needed)]))
            elif kind != 'ins':
                break
            elif val.op in BRANCH_FLAG or val.op in _JUMPS:
                flag = BRANCH_FLAG.get(val.op)
                target = self.flow.target[j]
                if target is None or flag is not None and flag not in flags:
                    break
                if flag is None or flags[flag] == (val.op in ('BCS', 'BEQ', 'BMI', 'BVS')):
                    decided = decided or flag is not None
                    j = target
                    continue
                decided = True
            elif (val.mode not in ('imm', 'abs') or val.volatile or val.mode == 'abs' and (val.key is None or val.base in self.facts.hidden)
                    or val.op not in ('LDA', 'LDX', 'LDY', 'CMP', 'CPX', 'CPY', 'ORA', 'AND', 'EOR')):
                break
            else:
                n = value_of(val)
                r = 'A' if val.op in ('CMP', 'ORA', 'AND', 'EOR') else val.op[2]
                a = regs[r]
                flags = {f: v for f, v in flags.items() if f == 'V' or f == 'C' and val.op[0] != 'C'}
                changed |= NZ
                if val.op[0] == 'C':
                    changed.add('C')
                    if a is not None and n is not None:
                        flags |= {'C': a >= n, 'Z': a == n, 'N': bool(a - n & 0x80)}
                else:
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
            if not self.flow.falls[j]:
                break
            j += 1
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
                if (ins.mode == 'abs' and ins.key is not None and not ins.volatile and ins.base not in self.facts.hidden
                        and self.lost.get(ins.key, set()) <= {ins.proc}):
                    held = frozenset([('imm', 0)]) if ins.op == 'STZ' else regs[_REG_INDEX[ins.op[2]]]
                    n = self.facts._number(held)
                    if ('cell', ins.key) in held or n is not None and (ins.key, n) in regs[3]:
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

    # Strongly connected components with a cycle (Tarjan, without recursion).
    def _components(self, nodes: set[int]) -> list[set[int]]:
        """Only edges between the given nodes count."""
        succ = self.flow.succ
        order: dict[int, int] = {}
        low: dict[int, int] = {}
        stack: list[int] = []
        on_stack: set[int] = set()
        result: list[set[int]] = []
        for root in sorted(nodes):
            if root in order:
                continue
            work = [(root, 0)]
            while work:
                i, k = work.pop()
                if k == 0:
                    order[i] = low[i] = len(order)
                    stack.append(i)
                    on_stack.add(i)
                for k in range(k, len(succ[i])):
                    j = succ[i][k]
                    if j not in nodes:
                        continue
                    if j not in order:
                        work += [(i, k + 1), (j, 0)]
                        break
                    if j in on_stack:
                        low[i] = min(low[i], order[j])
                else:
                    if low[i] == order[i]:
                        part: set[int] = set()
                        while i not in part:
                            part.add(stack.pop())
                        on_stack -= part
                        if len(part) > 1:
                            result.append(part)
                    if work:
                        parent = work[-1][0]
                        low[parent] = min(low[parent], low[i])
        return result

    # Number of the connected part of the code (usually one routine) for every node.
    def _connected_parts(self) -> list[int]:
        """Two parts have nothing in common but calls."""
        parts = [-1] * len(self.nodes)
        for start in range(len(self.nodes)):
            if parts[start] < 0:
                parts[start] = start
                work = [start]
                while work:
                    i = work.pop()
                    for j in self.flow.succ[i] + self.flow.preds[i]:
                        if parts[j] < 0:
                            parts[j] = start
                            work.append(j)
        return parts

    # Places between which a register keeps its value belong to one web.
    def _web_of(self, r: str) -> list[int]:
        """Web numbers of the places in front of node i (index 2i) and behind it (2i + 1)."""
        webs = self._webs.get(r)
        if webs is None:
            parent = list(range(2 * len(self.nodes)))

            def find(k: int) -> int:
                """Representative; the way to it gets shorter."""
                while parent[k] != k:
                    parent[k] = k = parent[parent[k]]
                return k

            for i, follow in enumerate(self.flow.succ):
                behind = find(2 * i + 1)
                if r not in self.written[i]:
                    parent[find(2 * i)] = behind
                for j in follow:
                    parent[find(2 * j)] = behind
            webs = self._webs[r] = [find(k) for k in range(len(parent))]
        return webs

    # True when no change of this pass concerns the registers at the nodes; then they are taken.
    def _take(self, nodes: Iterable[int], *registers: str) -> bool:
        """The steps make a register live, or change a dead one, in places that they do not check, but never
        outside of the webs at the nodes: one change per web is safe, and so is what it knows about the register."""
        wanted = {(r, self._web_of(r)[k]) for i in nodes for r in registers for k in (2 * i, 2 * i + 1)}
        if not wanted.isdisjoint(self._used):
            return False
        self._used |= wanted
        return True

    # Line in front of which code for the edge p → i can be put, or None.
    def _place(self, p: int, i: int) -> int | None:
        """In front of a jump to the label, or of the label itself; not for a branch."""
        if _is_op(self.nodes[p], 'JMP') or _is_op(self.nodes[p], 'BRA'):
            return self.code.line[p]
        if p == i - 1 and self.flow.falls[p] and self.flow.target[p] != i:
            return self.code.line[i]
        return None

    # Step 2 for the loops, the outermost ones first.
    def _hoist(self, loops: list[Loop], registers: frozenset[str]) -> None:
        """What cannot leave the outer loop is tried with the inner ones."""
        for loop in loops:
            rest = registers if not loop.closed else frozenset(
                r for r in sorted(registers) if not self._move_out(loop, r))
            if rest:
                self._hoist(loop.inner, rest)

    # Move the loads of a register in front of the loop; True if it was done.
    def _move_out(self, loop: Loop, r: str) -> bool:
        """All writes of the register in the loop must load the same value, which the loop
        does not change, and nothing in the loop may need the value from outside."""
        nodes = self.nodes
        loads = [i for i in sorted(loop.nodes) if r in self.written[i]]
        if r in self._closed or not self._taken[r].isdisjoint(loop.nodes):
            return False
        compares: dict[int, str] = {}
        if r == 'A':        # LDA i / CMP n can use another register
            for i in loads:
                free = self._register_for_test(i, loop)
                if free:
                    compares[i] = free
            loads = [i for i in loads if i not in compares]
        if not loads:
            return False
        values: set[tuple | None] = {
            self.facts.loaded_value(nodes[i][1]) if nodes[i][0] == 'ins' else None for i in loads}
        value = values.pop()
        if values or value is None:
            return False
        if value[0] == 'cell' and any(self.facts.writes_cell(nodes[i], value[1]) for i in loop.nodes):
            return False
        removed = [i for i in loads if not NZ & nodes[i][1].live_out]
        places: list[int] = []
        for p, i in loop.entries:
            if value in self.facts.after[p][_REG_INDEX[r]]:
                continue
            place = self._place(p, i)
            if place is None or r in self.live_in[i] or NZ & self.live_in[i]:
                return False
            places.append(place)
        if len(places) > len(removed) or not removed:
            return False
        if len(places) < len(loop.entries):
            if r in self._moved:
                return False        # the facts may not hold any more; the next pass will do it
            self._closed.add(r)
        self._moved.add(r)
        for i, free in compares.items():
            self._taken[free].add(i)
            self._compare_with(i, free)
        for line in places:
            self.insert.setdefault(line, []).append(f'LD{r} {nodes[loads[0]][1].operand}')
        self.delete.update(nodes[i][1].idx for i in removed)
        return True

    # X or Y when it can be used instead of A in LDA i / CMP n, else ''.
    def _register_for_test(self, i: int, loop: Loop) -> str:
        """Neither A nor the other register may be needed behind the test.  A register that
        could leave the loop itself is not taken.  The best one is loaded with the same variable
        in the loop anyway, then one that the loop does not use."""
        test = self._test(i)
        if test is None or 'A' in self.nodes[test][1].live_out:
            return ''
        live = self.nodes[test][1].live_out
        free = [r for r in 'YX' if r not in live and r not in self._moved and not self._one_value(loop, r)]
        value = self.facts.loaded_value(self.nodes[i][1])
        loads = {r: [self.nodes[k] for k in loop.nodes if r in self.written[k]] for r in free}
        free.sort(key=lambda r: (not any(_is_op(n, f'LD{r}') and self.facts.loaded_value(n[1]) == value for n in loads[r]),
                                 bool(loads[r])))
        return free[0] if free else ''

    # True when all writes of a register in the loop load the same value, which the loop keeps.
    def _one_value(self, loop: Loop, r: str) -> bool:
        """False when the register is not written at all."""
        loads = [self.nodes[i] for i in loop.nodes if r in self.written[i]]
        values = {self.facts.loaded_value(val) if kind == 'ins' else None for kind, val in loads}
        value = values.pop() if len(values) == 1 else None
        return value is not None and not (value[0] == 'cell' and any(
            self.facts.writes_cell(self.nodes[i], value[1]) for i in loop.nodes))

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
            if (r not in touched and len(places) <= len(loads) and not any(r in self.live_in[i] for i in loop.heads)
                    and self._take(loop.nodes | {p for p, _ in loop.entries}, r)):
                for line in places:
                    self.insert.setdefault(cast(int, line), []).append(f'LD{r} {self.nodes[loads[0][0]][1].operand}')
                for first, last in loads:
                    self.delete.add(self.nodes[first][1].idx)
                    for i in range(first + 1, last + 1):
                        self.replace[self.nodes[i][1].idx] = f'ST{r} {self.nodes[i][1].operand}'
                return True
        return False

    # Step 3: the value is loaded into A only to be compared, later it is needed in X or Y.
    def _compare_in_index(self) -> None:
        """LDA i / CMP n / BCS end / TAY → LDY i / CPY n / BCS end.  The TAY may be behind a label
        (the beginning of a loop); the other ways to the label then get a TAY of their own."""
        for i in range(len(self.nodes) - 1):
            test = self._test(i)
            if test is None or 'A' not in self.nodes[test][1].live_out:
                continue
            found = self._transfers_of_a(test)
            if found is None:
                continue
            r, transfers, others = found
            places = [self._place(p, j) for p, j in others]
            if (None in places or len(places) > len(transfers) or any(NZ & self.live_in[j] for _, j in others)
                    or any(c not in self.innermost or p in self.innermost[c].nodes for p, _ in others for c in transfers)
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
        if i + 1 < len(self.nodes) and _is_op(self.nodes[i + 1], 'CMP' if r == 'A' else f'CP{r}'):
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
            if len(region) > 60 or self.flow.exit_all[j] or self.flow.entered_from_outside(j):
                return None
            if kind == 'ins' and val.op in ('TAX', 'TAY'):
                if r and r != val.op[2] or 'A' in val.live_out or NZ & val.live_out:
                    return None
                r = val.op[2]
                transfers.append(j)
                continue
            if kind not in ('label', 'mark'):           # an instruction or a known ASM block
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
            if kind != 'ins' or not self.flow.falls[i] or self.flow.target[i] is not None:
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
        if found is None or r in self.live_in[head] or NZ & self.live_in[head]:
            return
        load, value = found
        changes: list[tuple[str, int]] = []         # two ways to the head can share one change
        places: list[int] = []
        for p in self.flow.preds[head]:
            if value in self.facts.after[p][_REG_INDEX[r]]:
                continue
            if p in loop.nodes:
                change = self._make_available(p, head, r, value)
                if change is None:
                    return
                if change not in changes:
                    changes.append(change)
            else:
                place = self._place(p, head)
                if place is None:
                    return
                places.append(place)
        if len(places) > 1 or not places and not changes:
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
            if kind != 'ins' or val.op not in ('INC', 'DEC') or val.mode != 'abs' or val.key is None or val.volatile:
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
        for k in range(len(self.nodes) - 3):
            if any(self.nodes[k + j][0] != 'ins' for j in range(4)) or self.nodes[k][1].op not in ('LDA', 'TXA', 'TYA'):
                continue
            load, flag, add, store = (cast(Ins, self.nodes[k + j][1]) for j in range(4))
            if ((flag.op, add.op) not in (('CLC', 'ADC'), ('SEC', 'SBC')) or store.op != 'STA' or add.mode != 'imm'
                    or store.mode != 'abs' or store.key is None or store.volatile or store.base in self.facts.hidden):
                continue
            if load.op == 'LDA':
                if load.mode != 'abs' or load.key != store.key or load.volatile:
                    continue
            elif ('cell', store.key) not in self.facts.before[k][_REG_INDEX[load.op[1]]]:
                continue
            value = cast(tuple, add.value)
            if not is_imm(value):
                continue
            up = add.op == 'ADC'
            again = next((r for r in 'YX' if r not in store.live_out and self._loaded_again(k + 3, r, ('cell', store.key))), None)
            if {'A', 'V'} & store.live_out or not any(
                    self._step_by_one(k, r, value[1], up, again == r) for r in 'YX'):
                if again and self._take(range(k, k + 4), again, 'A'):
                    self.insert.setdefault(store.idx, []).append(f'TA{again}')
                    self.replace[store.idx] = f'ST{again} {store.operand}'

    # One step of _add_in_register() with INX, INY, DEX or DEY; False when it is not possible.
    def _step_by_one(self, k: int, r: str, n: int, up: bool, again: bool) -> bool:
        """k: the first of the four instructions; again: the variable is loaded into r again."""
        load, flag, add, store = (cast(Ins, self.nodes[k + j][1]) for j in range(4))
        if r in store.live_out:
            return False
        facts = self.facts.before[k][_REG_INDEX[r]]
        d = next((f[2] if f[0] == 'off' else 0 for f in facts if f[0] in ('cell', 'off') and f[1] == store.key), None)
        if d is None:
            return False
        d = d - 256 if d > 128 else d
        count = n - d if up else n + d
        carry = 'C' in store.live_out
        limit = n if not up else 256 - n            # the carry is (i >= limit)
        if (count < (1 if NZ & store.live_out else 0) or count > (2 if carry else 4 if again else 3)
                or carry and (d or limit > 255) or not self._take(range(k, k + 4), r, 'A')):
            return False
        code = [f'CP{r} #${limit:02X}'] if carry else []
        code += [f'{"IN" if up else "DE"}{r}'] * count
        self.insert.setdefault(load.idx, []).extend(code)
        self.replace[load.idx] = f'ST{r} {store.operand}'
        self.delete |= {flag.idx, add.idx, store.idx}
        return True

    # LDA i / BNE n / DEC p / n: SEC / SBC #k / STA i → DEY / BNE n / DEC p / n: DEY … / STY i when
    # Y = i + 1: a step down that takes the borrow from the old value.
    def _borrow_in_register(self) -> None:
        """Between the branch and its label only INC and DEC."""
        for i in range(len(self.nodes) - 6):
            load = self.nodes[i][1]
            label = self.flow.target[i + 1]
            if not _is_op(self.nodes[i], 'LDA') or not _is_op(self.nodes[i + 1], 'BNE') or label is None or not i + 2 < label < i + 8:
                continue
            value = self.facts.loaded_value(load)
            rest = self.nodes[label + 1:label + 4]
            if (value is None or value[0] != 'cell' or sorted(self.flow.preds[label]) != [i + 1, label - 1]
                    or self.flow.entered_from_outside(label)
                    or not all(_is_op(n, 'DEC') or _is_op(n, 'INC') for n in self.nodes[i + 2:label])
                    or any(self.facts.writes_cell(n, value[1]) for n in self.nodes[i + 2:label])
                    or [n[1].op if n[0] == 'ins' else '' for n in rest] != ['SEC', 'SBC', 'STA']):
                continue
            sub, store = cast(Ins, rest[1][1]), cast(Ins, rest[2][1])
            number = sub.value or ('', 0)
            if (number[0] != 'imm' or not 1 <= number[1] <= 4 or store.mode != 'abs' or store.key != value[1] or store.volatile
                    or {'A', 'V', 'C'} & store.live_out):
                continue
            for r in 'YX':
                if (r not in store.live_out and ('off', value[1], 1) in self.facts.before[i][_REG_INDEX[r]]
                        and self._take(range(i, label + 4), r, 'A')):
                    self.replace[load.idx] = f'DE{r}'
                    self.delete |= {cast(Ins, rest[0][1]).idx, sub.idx}
                    self.insert.setdefault(store.idx, []).extend([f'DE{r}'] * number[1])
                    self.replace[store.idx] = f'ST{r} {store.operand}'
                    break

    # LDY i → INY or DEY when Y = i - 1 or i + 1.
    def _load_by_step(self) -> None:
        """One byte and one cycle less.  The values do not change, so all can go at once."""
        for i, (kind, val) in enumerate(self.nodes):
            if kind != 'ins' or val.op not in ('LDX', 'LDY'):
                continue
            value = self.facts.loaded_value(val)
            if value is None or value[0] != 'cell':
                continue
            facts = self.facts.before[i][_REG_INDEX[val.op[2]]]
            if ('off', value[1], 255) in facts or ('off', value[1], 1) in facts:
                self.replace[val.idx] = ('IN' if ('off', value[1], 255) in facts else 'DE') + val.op[2]

    # True when a variable is loaded into a register behind node k before either of them changes.
    def _loaded_again(self, k: int, r: str, value: tuple) -> bool:
        """Only a short way is searched."""
        seen: set[int] = set()
        work = list(self.flow.succ[k])
        while work and len(seen) < 30:
            j = work.pop(0)
            if j in seen:
                continue
            seen.add(j)
            if _is_op(self.nodes[j], f'LD{r}') and self.facts.loaded_value(self.nodes[j][1]) == value:
                return True
            use, d = effects(self.nodes[j])
            if r not in use and r not in d and not self.facts.writes_cell(self.nodes[j], value[1]):
                work += self.flow.succ[j]
        return False

    # INC i … LDA i / CMP n in a loop that does not use X or Y → LDX i in front of it and INX … CPX n.
    def _counter_in_free_register(self, loops: list[Loop], loads: bool = False) -> None:
        """loads: also when the loop loads i but does not compare it (LDA i → TXA, one cycle).
        The innermost loops first.  i stays up to date in memory (STX i behind INX).  Registers
        that the callers do not need are free, too: the routine then does not keep them any more
        (`breaks_contract`: the summaries of the routines have to be computed again), so a loop
        that calls a changed routine has to wait for the next analysis."""
        live: list[frozenset[str]] = []
        changed: set[tuple[int, str]] = set()       # (part of the code, register)
        relied: set[tuple[int, str]] = set()
        taken: dict[str, set[int]] = {'X': set(), 'Y': set()}       # nodes of the loops where it is a counter now

        def visit(loop: Loop) -> None:
            """One loop and those inside."""
            for inner in loop.inner:
                visit(inner)
            counters = self._counters(loop)
            if not counters:
                return
            if not live:
                live.extend(register_liveness(self.flow, self.routines, self.procedures, self.code.asm_calls))
            counter = self._find_counter(loop, counters, live, loads)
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

    # Variables that a loop changes only by INC / DEC: {key: steps}; those that it compares first.
    def _counters(self, loop: Loop) -> dict[tuple, list[int]]:
        """The steps are nodes."""
        steps: dict[tuple, list[int]] = {}
        tested: set[tuple] = set()
        for i in sorted(loop.nodes):
            kind, val = self.nodes[i]
            if (kind != 'ins' or val.mode != 'abs' or val.key is None or val.volatile
                    or val.base in self.facts.hidden):
                continue
            if val.op in ('INC', 'DEC'):
                steps.setdefault(val.key, []).append(i)
            if self._test(i) is not None or val.op == 'DEC' and NZ & val.live_out:
                tested.add(val.key)         # (DEC i / BNE: the step is the test)
        return {key: steps[key] for key in sorted(steps, key=lambda key: key not in tested)
                if key in tested and not any(self.facts.writes_cell(self.nodes[i], key)
                                             for i in loop.nodes if i not in steps[key])}

    # The counter to be kept in X or Y: (key, steps, tests LDA i / CMP n, heads where A = i is
    # needed, what is needed in front of every node when it is loaded again there), or None.
    def _find_counter(self, loop: Loop, counters: dict[tuple, list[int]], live: list[frozenset[str]], loads: bool
                      ) -> tuple[tuple, list[int], list[int], list[int], dict[int, frozenset[str]]] | None:
        """counters: see _counters(); loads: see _counter_in_free_register()."""
        for key, steps in counters.items():
            again = [i for i in loop.heads if 'A' in live[i] and ('cell', key) in self.facts.before[i][0]]
            needed = self._needed_in(loop, live, again)
            tests = [i for i in sorted(loop.nodes) if self.nodes[i][0] == 'ins' and self.nodes[i][1].key == key
                     and (last := self._test(i)) is not None and not any('A' in needed[j] for j in self.flow.succ[last])]
            uses = {self.nodes[i][1].op for i in loop.nodes if i not in steps
                    and self.nodes[i][0] == 'ins' and self.nodes[i][1].key == key}
            if tests or not uses or loads and 'LDA' in uses:
                return key, steps, tests, again if tests else [], needed if tests else self._needed_in(loop, live, [])
        return None

    # What is needed in front of the nodes of a loop, and of those where it ends, when A is loaded behind some labels.
    def _needed_in(self, loop: Loop, live: list[frozenset[str]], loaded: list[int]) -> dict[int, frozenset[str]]:
        """live: what is needed without these loads."""
        needed = {j: live[j] for i in loop.nodes for j in self.flow.succ[i]} | {i: live[i] for i in loop.nodes}
        if not loaded:
            return needed
        needed.update({i: NONE for i in loop.nodes})
        work = sorted(loop.nodes)
        while work:
            i = work.pop()
            out = ALL if self.flow.exit_all[i] else NONE
            before = needed_before(self.nodes[i], out.union(*(needed[j] for j in self.flow.succ[i])))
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
        if not self._calls:
            for i, (kind, val) in enumerate(self.nodes):
                entry = self.flow.label_at.get(val.target) if kind == 'ins' and val.op == 'JSR' else None
                if entry is not None:
                    self._calls.setdefault(self._parts[i], set()).add(self._parts[entry])
        work = [self._parts[self.flow.label_at[self.nodes[i][1].target]] for i in loop.nodes
                if _is_op(self.nodes[i], 'JSR') and self.nodes[i][1].target in self.flow.label_at]
        parts: set[int] = set()
        while work:
            part = work.pop()
            if part not in parts:
                parts.add(part)
                work += self._calls.get(part, ())
        return parts

    # How the code in front of the jump p → head can leave the variable in X or Y.
    def _make_available(self, p: int, head: int, r: str, value: tuple) -> tuple[str, int] | None:
        """('test', node): LDA i [/ CMP n] → LDY i [/ CPY n]; ('step', node): INC i → INY / STY i
        when Y = i before it."""
        if value[0] != 'cell' or r == 'A' or self._place(p, head) is None and self.nodes[p][0] != 'ins':
            return None
        k = p
        while self.nodes[k][0] == 'ins' and (
                self.nodes[k][1].op in BRANCH_FLAG or k == p and self.nodes[k][1].op in _JUMPS):
            k -= 1
        for i in (k - 1, k):
            if (i >= 0 and self._test(i) == k and self.facts.loaded_value(self.nodes[i][1]) == value
                    and not {'A', r} & self.nodes[k][1].live_out):
                return 'test', i
        while k > head or k >= 0 and self.nodes[k][0] == 'ins':
            kind, val = self.nodes[k]
            if kind != 'ins' or k < p and not self.flow.falls[k]:
                return None
            test = self._test(k)
            if (test is not None and self.facts.loaded_value(val) == value
                    and not {'A', r} & self.nodes[test][1].live_out):
                return 'test', k        # (an earlier way to the same label ends with this test)
            if val.op in ('INC', 'DEC') and val.mode == 'abs' and val.key == value[1]:
                if value in self.facts.before[k][_REG_INDEX[r]] and r not in val.live_out:
                    return 'step', k
                return None
            use, d = effects(self.nodes[k])
            if r in use or r in d or self.facts.writes_cell(self.nodes[k], value[1]):
                return None
            k -= 1
        return None
