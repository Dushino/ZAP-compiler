# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

"""jumps.py — the jumps, branches and labels of the finished code, with and without -O1.

simplify_jumps():
  * a jump, a branch or an RTS in front of the place where it leads to is removed;
  * a branch to `JMP x` goes to x at once when x is in its reach;
  * `Bxx near / JMP far / near:` → `B~xx far` when far is in the reach of a branch;
  * code behind a jump or an RTS that has no label, and labels of the compiler that nothing uses, are removed.

finish_jumps(), the last pass, for the jumps that no branch in front of them can take over: a jump to `JMP x` goes to x at once,
a jump to an RTS becomes the RTS, `JMP near` → `BRA near` (65C02).

Only `__ZAP_…` labels belong to the compiler, all others are kept.  An asm block is one line for both (asm_blocks.py),
an equate or a comment is no code.  What depends on registers or on what a routine does belongs to regopt.py and
asm_flow.py."""

import re
from collections import Counter
from functools import lru_cache
from itertools import accumulate

from asm_blocks import hide_asm_blocks, restore_asm_blocks, size_of
from asm_model import EQU_RE, KNOWN_OPS, split_instruction

NEGATED: dict[str, str] = {'BEQ': 'BNE', 'BNE': 'BEQ', 'BCC': 'BCS', 'BCS': 'BCC', 'BMI': 'BPL', 'BPL': 'BMI', 'BVS': 'BVC', 'BVC': 'BVS'}
_NAME_RE = re.compile(r'[A-Za-z_]\w*')
_ENDS = ('RTS', 'RTI')
_GOTO = {'JMP', *NEGATED}


# Mnemonic and operand of a line; (':', name) for a label, ('', '') for a line without code.
@lru_cache(maxsize=1 << 16)
def _read(line: str) -> tuple[str, str]:
    """Anything else, as a directive or an asm block, has its first word as mnemonic."""
    code = line.partition(';')[0].strip()
    if not code or EQU_RE.match(code):
        return '', ''
    if code.endswith(':'):
        return ':', code[:-1]
    op, operand = split_instruction(code)
    return op, operand or ''


class _Places:
    """Where the lines are and where the jumps lead to."""

    def __init__(self, lines: list[str]) -> None:
        self.read = [*map(_read, lines), ('.END', '')]
        self.of = {name: i for i, (op, name) in enumerate(self.read) if op == ':'}
        self.address = [0, *accumulate(map(size_of, lines))]        # upper bounds; every change makes the distances shorter
        self.falls = [*range(len(self.read))]                       # the next instruction at a line or behind the labels there
        for i in reversed(range(len(lines))):
            if self.read[i][0] in ('', ':'):
                self.falls[i] = self.falls[i + 1]
        self.ways: dict[str, tuple[list[int], str]] = {}

    # The next line with code or a label.
    def next(self, i: int) -> int:
        """At line i or behind it."""
        return next(k for k in range(i, len(self.read)) if self.read[k][0])

    # The jumps that are executed from a label on and the instruction behind them, and the last label on this way.
    def way(self, label: str) -> tuple[list[int], str]:
        """Their lines.  A chain of jumps without an end stops where it begins again."""
        if label not in self.ways:
            lines: dict[int, None] = {}                            # (in their order)
            last = label
            while (line := self.falls[self.of[last]]) not in lines:
                lines[line] = None
                op, name = self.read[line]
                if op == 'JMP' and name in self.of:
                    last = name
            self.ways[label] = [*lines], last
        return self.ways[label]

    # True when the code at line k does the same as a jump to the label.
    def same(self, name: str, k: int) -> bool:
        """The jump comes to the instruction at line k, there is the same jump, or an RTS that the label leads to as well.  Not
        when only both ways meet somewhere: the one from line k can come back through the jump itself."""
        there, here = self.way(name)[0], self.falls[k]
        return here in there or self.read[here] in (('JMP', name), *[(end, '') for end in _ENDS if self.read[there[-1]][0] == end])

    # True when a branch in line i can reach the label.
    def near(self, i: int, label: str) -> bool:
        """From 128 bytes back to 127 forward, counted from the end of the branch."""
        return -128 <= self.address[self.of[label]] - self.address[i] - 2 <= 127


# Remove the jumps, branches, labels and the code that the program does not need.
def simplify_jumps(lines: list[str]) -> list[str]:
    """See module docstring."""
    code, blocks = hide_asm_blocks([part for line in lines for part in line.split('\n')])
    while (simpler := _simplify(code)) != code:
        code = simpler
    return restore_asm_blocks(code, blocks)


# One pass over all lines.
def _simplify(lines: list[str]) -> list[str]:
    """Every change keeps what is executed at each line, so they do not disturb each other: a jump is removed only when the
    code behind it does the same without coming back."""
    places = _Places(lines)
    used = Counter(name for op, text in places.read if op != ':' for name in _NAME_RE.findall(text))
    result: list[str] = []
    dead = False                    # behind a jump without a label
    done: int | None = None         # a jump that went into the branch in front of it
    for i, line in enumerate(lines):
        op, name = places.read[i]
        if op == ':':
            if name.startswith('__ZAP_') and not used[name]:
                continue
            dead = False
        elif op in KNOWN_OPS:
            if dead or i == done:
                continue
            if op in _ENDS and places.read[places.falls[i + 1]] == (op, name):
                continue
            if name in places.of and op in _GOTO:
                if places.same(name, i + 1):
                    continue
                label, behind = places.way(name)[1], places.next(i + 1)
                over, far = places.read[behind]
                direct = label != name and places.near(i, label)
                if (op != 'JMP' and over == 'JMP' and far in places.of and places.near(i, far)
                        and places.falls[behind + 1] == places.falls[places.of[name]] and (places.of[far] < i or not direct)):
                    line, done = f'\t{NEGATED[op]} {far}', behind      # (a branch back is one of a loop: mostly taken)
                elif direct:
                    line = f'\t{op} {label}'
            dead = op == 'JMP' or op in _ENDS
        elif op:
            dead = False
        result.append(line)
    return result


# The last pass: shorter instructions for the jumps that are left.
def finish_jumps(lines: list[str], is_65c02: bool) -> list[str]:
    """The others know only JMP.  BRA has one byte less and is equally fast."""
    code, blocks = hide_asm_blocks(simplify_jumps(lines))
    places = _Places(code)
    for i, (op, name) in enumerate(places.read):
        if op == 'JMP' and name in places.of:
            way, label = places.way(name)
            end = places.read[way[-1]][0]
            code[i] = f'\t{end}' if end in _ENDS else f'\tJMP {label}'
    code, blocks = hide_asm_blocks(simplify_jumps(restore_asm_blocks(code, blocks)))
    places = _Places(code)
    for i, (op, name) in enumerate(places.read):
        if is_65c02 and op == 'JMP' and name in places.of and places.near(i, name):
            code[i] = f'\tBRA {name}'
    return restore_asm_blocks(code, blocks)
