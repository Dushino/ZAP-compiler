#!/usr/bin/env python3
"""Random expressions with many constants and their comparisons with a constant, before and after algebra.py.

Algebra.collected() and Algebra.compared() must not change a value, for no target that is wide enough and for no values of the variables.
The values are computed here, from the rules EXPR-1 ... EXPR-25 of tests/RULES.md: every operation in the width W, that of the target or of
the widest operand (~35000 expressions a second on 16 processors).

usage: algebrafuzz.py [first-seed] [count]          (count: thousands of expressions, default 1000)
       algebrafuzz.py --show SEED                   print the expressions of one seed that are changed
"""
import multiprocessing
import os
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from algebra import Algebra
from ast_nodes import BinaryExpr, BinOp, Expr, Identifier, IntLiteral, UnaryExpr, UnOp
from ast_walker import nodes
from constfold import const_value, const_width, fold_expr
from errors import SemanticError

BLOCK = 1000                                                            # expressions of one seed
VARIABLES = {"b": 1, "c": 1, "w": 2, "u": 2, "l": 4, "p": 2, "q": 2}
POINTERS = {"p": 6, "q": 1}                                             # size of an element
RELATIONS = (BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE)
OPERATIONS = [BinOp.ADD] * 4 + [BinOp.SUB] * 4 + [BinOp.MUL] * 2 + [BinOp.DIV] * 2 + [BinOp.BAND] * 2 + [BinOp.RSHIFT] * 2 + [
    BinOp.MOD, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT]
CONSTANTS = [0, 1, 2, 3, 4, 5, 7, 8, 10, 15, 16, 100, 127, 128, 200, 240, 254, 255, 256, 300, 1000, 32768, 65280, 65534, 65535, 65536,
             70000, -1, -3, -4, -128, -200, 1 << 31, (1 << 32) - 1, -1 << 31]
COUNTS = [0, 1, 2, 3, 4, 7, 8, 9, 16, 31, 32, 40]
DIVISORS = [1, 2, 3, 5, 7, 8, 10, 15, 16, 51, 100, 256, 300, -1, -2, -200]
VALUES = [0, 1, 2, 3, 5, 7, 9, 10, 29, 30, 47, 48, 63, 64, 127, 128, 200, 250, 254, 255, 256, 300, 65535, 65536, 1 << 31, (1 << 32) - 1]


# Bytes of the type of an expression.
def width(e: Expr) -> int:
    """A comparison and ! give a BYTE."""
    if isinstance(e, IntLiteral):
        return const_width(e)
    if isinstance(e, Identifier):
        return VARIABLES[e.name]
    if isinstance(e, UnaryExpr):
        return 1 if e.op == UnOp.NOT else width(e.expr)
    assert isinstance(e, BinaryExpr)
    return 2 if element_size(e) else 1 if e.op in RELATIONS else max(width(e.left), width(e.right))


# Size of the element that a pointer points to, 0 for a number.
def element_size(e: Expr) -> int:
    """A pointer plus or minus a number is a pointer, the distance of two pointers is a number."""
    if isinstance(e, Identifier):
        return POINTERS.get(e.name, 0)
    if isinstance(e, BinaryExpr) and e.op == BinOp.SUB and element_size(e.right):
        return 0
    return max(element_size(e.left), element_size(e.right)) if isinstance(e, BinaryExpr) and e.op in (BinOp.ADD, BinOp.SUB) else 0


# a relation b.
def compare(op: BinOp, a: int, b: int) -> bool:
    """Unsigned."""
    return {BinOp.EQ: a == b, BinOp.NE: a != b, BinOp.LT: a < b, BinOp.LE: a <= b, BinOp.GT: a > b, BinOp.GE: a >= b}[op]


# Value of an expression computed in w bytes.
def value(e: Expr, w: int, memory: dict[str, int]) -> int:
    """ZeroDivisionError when a divisor is 0."""
    mask = (1 << 8 * w) - 1
    if isinstance(e, IntLiteral):
        return const_value(e, w) & mask
    if isinstance(e, Identifier):
        return memory[e.name] & mask
    if isinstance(e, UnaryExpr):
        if e.op == UnOp.NOT:
            return int(value(e.expr, width(e.expr), memory) == 0)
        x = value(e.expr, w, memory)
        return (-x if e.op == UnOp.NEG else ~x) & mask
    assert isinstance(e, BinaryExpr)
    if e.op in RELATIONS:
        own = max(width(e.left), width(e.right))
        return int(compare(e.op, value(e.left, own, memory), value(e.right, own, memory)))
    a, b, n = value(e.left, w, memory), value(e.right, w, memory), e.op
    if n == BinOp.SUB and element_size(e.right):            # a distance
        return (a - b & 0xFFFF) // element_size(e.right) & mask
    if element_size(e):
        return (a * (element_size(e.right) or 1) + (b if n == BinOp.ADD else -b) * (element_size(e.left) or 1)) & mask
    if n in (BinOp.DIV, BinOp.MOD):
        return a // b if n == BinOp.DIV else a % b
    if n in (BinOp.LSHIFT, BinOp.RSHIFT):
        return 0 if b >= 32 else (a << b & mask if n == BinOp.LSHIFT else a >> b)
    return {BinOp.ADD: a + b, BinOp.SUB: a - b, BinOp.MUL: a * b, BinOp.BAND: a & b, BinOp.BOR: a | b, BinOp.BXOR: a ^ b}[n] & mask


# A constant.
def constant(r: random.Random, choices: list[int]) -> IntLiteral:
    """Mostly one of the special values, rarely ~x << n with ones in all higher bits."""
    if choices is CONSTANTS and r.random() < .01:
        return IntLiteral(~r.choice(choices) << r.choice(COUNTS), complement=True)
    return IntLiteral(r.choice(choices) if r.random() < .8 else r.randrange(1, 256))


# A random expression without pointers.
def expression(r: random.Random, depth: int) -> Expr:
    """More than half of the operations have a constant."""
    kind = r.random()
    if depth == 0 or kind < .12:
        return constant(r, CONSTANTS) if r.random() < .5 else Identifier(r.choice("bbcwul"))
    if kind < .22:
        return UnaryExpr(r.choice([UnOp.NEG, UnOp.BNOT, UnOp.NOT]), expression(r, depth - 1))
    if kind < .26:
        return BinaryExpr(expression(r, depth - 1), r.choice(RELATIONS), expression(r, depth - 1))
    if kind < .27:
        return distance(r)
    op, left = r.choice(OPERATIONS), expression(r, depth - 1)
    if op in (BinOp.LSHIFT, BinOp.RSHIFT, BinOp.DIV, BinOp.MOD):
        choices = COUNTS if op in (BinOp.LSHIFT, BinOp.RSHIFT) else DIVISORS
        if r.random() < .1:                                 # a variable on the right side
            return BinaryExpr(constant(r, CONSTANTS) if r.random() < .5 else left, op, Identifier(r.choice("bc")))
        return BinaryExpr(left, op, constant(r, choices))
    right = constant(r, CONSTANTS) if r.random() < .6 else expression(r, depth - 1)
    return BinaryExpr(right, op, left) if r.random() < .25 else BinaryExpr(left, op, right)


# A pointer with several distances.
def pointer(r: random.Random) -> Expr:
    """Distances of 16 bits."""
    e: Expr = Identifier(r.choice("pq"))
    for _ in range(r.randrange(1, 5)):
        n = constant(r, CONSTANTS) if r.random() < .6 else expression(r, r.randrange(3))
        if width(n) > 2:
            continue
        e = BinaryExpr(n, BinOp.ADD, e) if r.random() < .3 else BinaryExpr(e, r.choice([BinOp.ADD, BinOp.SUB]), n)
    return e


# The distance of two pointers.
def distance(r: random.Random) -> Expr:
    """Of pointers into the same array, so that nothing is left over."""
    p, k = Identifier(r.choice("pq")), IntLiteral(r.randrange(20))
    first, second = BinaryExpr(p, BinOp.ADD, k), BinaryExpr(p, BinOp.SUB, k) if r.random() < .5 else p
    return BinaryExpr(first, BinOp.SUB, second) if r.random() < .8 else BinaryExpr(second, BinOp.SUB, first)


# Number of operations and operands.
def size(e: Expr) -> int:
    """The changed expression must not have more of them; 0 - x takes the place of -x, and x * -3 has a negation of its own.  The low bytes
    of a value cost nothing."""
    if isinstance(e, UnaryExpr):
        return 1 + size(e.expr)
    if not isinstance(e, BinaryExpr):
        return 1
    if e.op == BinOp.SUB and isinstance(e.left, IntLiteral) and e.left.value == 0:
        return 1 + size(e.right)
    if e.op == BinOp.BAND and isinstance(e.right, IntLiteral) and e.right.value in (0xFF, 0xFFFF):
        return size(e.left)
    negative = e.op == BinOp.MUL and any(isinstance(x, IntLiteral) and x.value < 0 for x in (e.left, e.right))
    return 1 + negative + size(e.left) + size(e.right)


# True when every constant has at most 32 bits (EXPR-8).
def fits(e: Expr) -> bool:
    """The code generator takes no other ones."""
    return all(x.complement or -1 << 31 <= x.value < 1 << 32 for x in nodes(e) if isinstance(x, IntLiteral))


# Random values of the variables.
def random_memory(r: random.Random) -> dict[str, int]:
    """Half of them near the limits."""
    return {name: (r.choice(VALUES) if r.random() < .5 else r.randrange(1 << 32)) & (1 << 8 * n) - 1 for name, n in VARIABLES.items()}


# All expressions of one seed.
def run(seed: int, show: bool = False) -> tuple[int, list[str]]:
    """(changed expressions and comparisons, faults)."""
    r, algebra, changed = random.Random(seed), Algebra(element_size, width), 0
    faults: list[str] = []

    def check(what: str, before: Expr, after: str, w: int, old, new) -> None:
        """old, new: functions of the values of the variables."""
        for _ in range(8):
            memory = random_memory(r)
            try:
                a = old(memory)
            except ZeroDivisionError:
                continue
            b = new(memory)
            if a != b:
                faults.append(f"seed {seed}, {what} in {w} bytes: {before}  ->  {after}: {a}, {b} with {memory}")
                return

    for _ in range(BLOCK):
        e = pointer(r) if r.random() < .1 else expression(r, r.choice([2, 3, 4, 5]))
        try:
            e = fold_expr(e)
        except SemanticError:                               # (a constant divided by 0)
            continue
        found = algebra.collected(e)
        changed += found is not e
        if show and found is not e:
            print(f"{e}  ->  {found}")
        if width(found) != width(e) and not isinstance(e, IntLiteral) or size(found) > size(e) or re.search(r"\(-\D", str(found)) or (
                fits(e) and not fits(found)):
            faults.append(f"seed {seed}: {e} ({width(e)} bytes)  ->  {found} ({width(found)} bytes)")
        for w in (2,) if element_size(e) else (1, 2, 4):
            if w >= width(e):
                check("value", e, str(found), w, lambda memory, w=w: value(e, w, memory), lambda memory, w=w: value(found, w, memory))
        w = 2 if element_size(e) else max(width(found), r.choice([1, 2, 4]))
        top = (1 << 8 * w) - 1
        k, op = r.choice([*VALUES, top, r.randrange(top + 1)]) & top, r.choice(RELATIONS)
        if isinstance(found, BinaryExpr) and found.op == BinOp.DIV and isinstance(found.right, IntLiteral) and found.right.value > 0 and r.random() < .5:
            k = max(top // found.right.value + r.randrange(-1, 2), 0) & top         # the greatest quotient
        if op in (BinOp.LE, BinOp.GT):                      # x <= k is x < k + 1, also for the greatest number
            op, k = BinOp.LT if op == BinOp.LE else BinOp.GE, k + 1
        op2, x, k2 = algebra.compared(op, found, k, top)
        changed += x is not found
        if show and x is not found:
            print(f"{found} {op.value} {k}  ->  {x} {op2.value} {k2}   ({w} bytes)")
        if op2 in (BinOp.LE, BinOp.GT) and k2 != top or op2 in (BinOp.EQ, BinOp.NE) and not 0 <= k2 <= top:
            faults.append(f"seed {seed}: {found} {op.value} {k}  ->  {x} {op2.value} {k2}   ({w} bytes)")
        check(f"{op.value} {k}", found, f"{x} {op2.value} {k2}", w, lambda memory: compare(op, value(found, w, memory), k),
              lambda memory: compare(op2, value(x, w, memory), k2))
    return changed, faults


# Run the seeds.
def main() -> int:
    """1 when a value changes."""
    if len(sys.argv) > 2 and sys.argv[1] == "--show":
        _, faults = run(int(sys.argv[2]), show=True)
        print(*faults, sep="\n")
        return int(bool(faults))
    first, count = (int(a) for a in (sys.argv[1:] + ["1", "1000"][len(sys.argv) - 1:])[:2])
    changed = failed = 0
    with multiprocessing.Pool(int(os.environ.get("JOBS", 0)) or None) as pool:
        for part, faults in pool.imap_unordered(run, range(first, first + count), 4):
            changed, failed = changed + part, failed + len(faults)
            for text in faults[:3]:
                print(text, flush=True)
    print(f"{count * BLOCK} expressions and comparisons, {changed} changed, {failed} wrong")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
