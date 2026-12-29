# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Constants of an expression that is computed at run time are computed by the compiler: i + 3 - 1 → i + 2, i / 3 / 5 → i / 15.

All operations of an expression have the same width W, that of its target or of its widest operand (EXPR-3, EXPR-5).  + - * <<, -x and ~x
are computed modulo 2^W, so the parts of a sum can be put into another order.  W must not change: a new constant has the width of the
widest one that it replaces, or of the widest operand when it needs that, and nothing is changed when it does not fit there (its bytes
above that width would be lost).
"""

from dataclasses import dataclass, field, replace
from typing import Callable, TypeGuard

from ast_nodes import BinaryExpr, BinOp, Expr, IntLiteral, UnaryExpr, UnOp
from constfold import const_width

_Operation = BinaryExpr | UnaryExpr

_COMMUTATIVE = {BinOp.ADD, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR}


# A sum taken apart.
@dataclass
class _Sum:
    """terms: (subtracted, expression)."""
    terms: list[tuple[bool, Expr]] = field(default_factory=list)
    constant: int = 0
    width: int = 0                  # of the widest constant; 0: there is none
    operations: int = 0             # that the program computes now

    # Add a constant.
    def add(self, value: int, width: int) -> None:
        """value: with its sign."""
        self.constant += value
        self.width = max(self.width, width)


class Algebra:
    """element_size: of what a pointer points to, 0 for a number; width: of the type of an expression."""

    def __init__(self, element_size: Callable[[Expr], int], width: Callable[[Expr], int]) -> None:
        self._pointee_size = element_size
        self._width = width

    # True for an expression with the type of a pointer.
    def _is_pointer(self, e: Expr) -> bool:
        """Its sums count elements."""
        return self._pointee_size(e) > 0

    # What 1 means in a sum with e.
    def _element_size(self, e: Expr) -> int:
        """1 for a number."""
        return max(self._pointee_size(e), 1)

    # An expression with as few constants as possible.
    def collected(self, e: Expr) -> Expr:
        """e: folded, see constfold.fold_expr().  An expression that stays as it is, is the same object.  Indices, arguments and pointers inside
        of it are expressions of their own."""
        if self._is_sum(e):
            found = _Sum()
            self._take_apart(e, False, found)
            return self._built(e, found) or self._with_parts(e)
        if isinstance(e, UnaryExpr):                            # !x, @x
            inner = self.collected(e.expr)
            return e if inner is e.expr else replace(e, expr=inner)
        if not isinstance(e, BinaryExpr):
            return e
        left, right = self.collected(e.left), self.collected(e.right)
        return self._chain(e if left is e.left and right is e.right else replace(e, left=left, right=right))

    # ---- Sums ------------------------------------------------------------------------------

    # True for a sum, a difference, -x and ~x.
    def _is_sum(self, e: Expr) -> TypeGuard[_Operation]:
        """The distance of two pointers is a number of its own: it is divided by the size of the elements."""
        if isinstance(e, UnaryExpr):
            return e.op in (UnOp.NEG, UnOp.BNOT)
        return isinstance(e, BinaryExpr) and (e.op == BinOp.ADD or e.op == BinOp.SUB and not self._is_pointer(e.right))

    # Collect the parts of e in found.
    def _take_apart(self, e: Expr, minus: bool, found: _Sum) -> None:
        """minus: e is subtracted.  ~x is -x - 1, (x + 3) * 10 is x * 10 + 30."""
        if isinstance(e, IntLiteral):
            found.add(-e.value if minus else e.value, const_width(e))
        elif self._is_sum(e):
            found.operations += 1
            if isinstance(e, BinaryExpr):
                self._take_apart(e.left, minus, found)
                self._take_apart(e.right, minus != (e.op == BinOp.SUB), found)
            else:
                if e.op == UnOp.BNOT:
                    found.add(1 if minus else -1, 1)
                self._take_apart(e.expr, not minus, found)
        else:
            operation = _with_constant(e)
            if operation is None or operation[0].op not in (BinOp.MUL, BinOp.LSHIFT):
                found.terms.append((minus, e))
                return
            e, x, n = operation
            if n.value < 0:                                 # a + x * -3: a - x * 3
                minus, n = not minus, _literal(-n.value, const_width(n))
                e = _binary(e, x, BinOp.MUL, n)
                found.operations += 1
            inner = _Sum()                                  # (it has a term: a sum of constants only is folded already)
            self._take_apart(x, False, inner)
            if inner.width:
                factor: int = n.value if e.op == BinOp.MUL else _power(n.value)
                found.add((-inner.constant if minus else inner.constant) * factor, max(inner.width, const_width(n)))
            negative: bool = all(subtracted for subtracted, _ in inner.terms)
            if negative:
                inner.terms = [(False, term) for _, term in inner.terms]
            found.operations += inner.operations - (len(inner.terms) - 1)               # (those between the terms stay)
            found.terms.append((minus != negative, self._chain(replace(e, left=self._added(e, inner.terms), right=n))))

    # The sum with one constant at its end, or None when that is not shorter.
    def _built(self, e: _Operation, found: _Sum) -> Expr | None:
        """5 - x when nothing is added."""
        negative: bool = all(minus for minus, _ in found.terms)
        value: int = found.constant
        operations: int = len(found.terms) - 1 + (value != 0 or negative)
        if operations >= found.operations:
            return None
        terms = [(minus, self.collected(term)) for minus, term in found.terms]
        width: int | None = self._constant_width(abs(value), found.width, *(term for _, term in terms))
        if width is None:
            return None
        if value == 0:
            return self._added(e, terms) if not negative else _negated(e, self._added(e, [(False, term) for _, term in terms]))
        if negative:
            return self._added(e, [(False, _literal(value, width)), *terms])
        return self._added(e, [*terms, (value < 0, _literal(abs(value), width))])

    # Width of a constant that replaces others, the widest of which has `width` bytes; None when it is not possible.
    def _constant_width(self, value: int, width: int, *others: Expr) -> int | None:
        """others: the operands beside it.  0 disappears."""
        if value and not value >> 8 * width:
            return width
        widest: int = max(map(self._width, others))
        return None if width > widest or value >> 8 * widest else const_width(IntLiteral(value))

    # Terms added up in their order, beginning with the first one that is not subtracted.
    @staticmethod
    def _added(e: _Operation, terms: list[tuple[bool, Expr]]) -> Expr:
        """e: for the place in the source."""
        first: int = next(n for n, (minus, _) in enumerate(terms) if not minus)
        result: Expr = terms[first][1]
        for minus, term in terms[:first] + terms[first + 1:]:
            result = _binary(e, result, BinOp.SUB if minus else BinOp.ADD, term)
        return result

    # A sum that stays as it is, its terms without needless constants.
    def _with_parts(self, e: Expr) -> Expr:
        """The parts of the sum were looked at already.  -x becomes 0 - x: one way to generate code for both."""
        if not self._is_sum(e):
            return self.collected(e)
        if isinstance(e, UnaryExpr):
            inner = self._with_parts(e.expr)
            return _negated(e, inner) if e.op == UnOp.NEG else e if inner is e.expr else replace(e, expr=inner)
        left, right = self._with_parts(e.left), self._with_parts(e.right)
        return e if left is e.left and right is e.right else replace(e, left=left, right=right)

    # ---- Comparisons -----------------------------------------------------------------------

    # x op k without the constants of x: i + 3 == 10 → i == 7, i / 10 < 3 → i < 30.
    def compared(self, op: BinOp, x: Expr, k: int, top: int) -> tuple[BinOp, Expr, int]:
        """top: the greatest value in the width of the comparison, which stays the same; k: 0 .. top, for < and >= any number.  They are changed only
        for quotients: a sum can pass 0.  <= and > only as the result, with top: they are always and never true (then only what x calls matters)."""
        equal: bool = op in (BinOp.EQ, BinOp.NE)
        if equal and isinstance(x, UnaryExpr) and x.op == UnOp.BNOT:
            return self.compared(op, x.expr, ~k & top, top)
        if equal and isinstance(x, BinaryExpr) and x.op == BinOp.SUB and isinstance(x.left, IntLiteral):
            return self.compared(op, x.right, x.left.value - k & top, top)
        operation = _with_constant(x)
        if operation is None:
            return op, x, k
        e, x, n = operation
        if e.op in (BinOp.DIV, BinOp.RSHIFT) and n.value > 0:   # (x / -3: the divisor depends on the width)
            return self._compared_quotient(op, e, x, n.value, k, top)
        if equal and e.op in (BinOp.ADD, BinOp.SUB):
            distance: int = n.value * self._element_size(x)
            return self.compared(op, x, (k - distance if e.op == BinOp.ADD else k + distance) & top, top)
        if equal and e.op == BinOp.BXOR:
            return self.compared(op, x, (k ^ n.value) & top, top)
        if equal and (e.op == BinOp.BAND and k & ~n.value & top or e.op == BinOp.BOR and n.value & ~k & top):
            return BinOp.GT if op == BinOp.EQ else BinOp.LE, x, top                     # (x & 4) == 1, (x | 1) == 2: never
        if equal and e.op == BinOp.MUL and n.value & 1:         # x * 3 == 9: x == 3, x * 3 == 1: x == 171
            return self.compared(op, x, k * pow(n.value, -1, top + 1) & top, top)
        return op, e, k

    # The same for e = x / n or x >> n.
    def _compared_quotient(self, op: BinOp, e: BinaryExpr, x: Expr, n: int, k: int, top: int) -> tuple[BinOp, Expr, int]:
        """No division is left."""
        size: int = n if e.op == BinOp.DIV else _power(n)
        first: int = k * size                                   # the least x with this quotient; can be above top: x / 10 == 26 for bytes
        if op in (BinOp.LT, BinOp.GE):
            return self.compared(op, x, first, top)
        below, above = (BinOp.LT, BinOp.GE) if op == BinOp.EQ else (BinOp.GE, BinOp.LT)
        if first + size > top:                                  # x / 10 == 25: x >= 250
            return self.compared(above, x, first, top)
        if e.op == BinOp.DIV or k == 0:                         # x / 10 == 3: x - 30 < 10, x / 10 == 0: x < 10
            return self.compared(below, self.collected(_binary(e, x, BinOp.SUB, IntLiteral(first))), size, top)
        if (n, top) != (1, 0xFF):                               # x >> 4 == 3: x & $F0 == $30 (LSR A is as short)
            return op, _binary(e, x, BinOp.BAND, IntLiteral(top & -size)), first
        return op, e, k

    # ---- Products, quotients, shifts and masks ---------------------------------------------

    # (x * 2) * 3 → x * 6, (x / 3) / 5 → x / 15, (x & 15) & 7 → x & 7 …
    def _chain(self, e: BinaryExpr) -> Expr:
        """The quotient of a quotient without a remainder is that of the product."""
        outer = _with_constant(e)
        if outer is None:
            return e
        _, x, n = outer
        if e.op == BinOp.BAND and self._keeps_all(x, 0, n) and const_width(n) <= self._width(x):
            return x                                            # b & 255
        inner = _with_constant(x)
        if inner is None:
            return e
        first, y, m = inner
        if (first.op, e.op) in ((BinOp.BAND, BinOp.RSHIFT), (BinOp.RSHIFT, BinOp.BAND)):
            mask, count = (m, n) if e.op == BinOp.RSHIFT else (n, m)
            shifted = IntLiteral(mask.value >> count.value) if e.op == BinOp.RSHIFT else mask
            if self._keeps_all(y, count.value, shifted) and const_width(mask) <= max(self._width(y), const_width(count)):
                return _binary(e, y, BinOp.RSHIFT, count)       # (b & $F0) >> 4, (b >> 4) & 15
            return e if e.op == BinOp.RSHIFT else self._low_bytes_shifted(e, y, count, mask)
        found = _combined(first.op, m.value, e.op, n.value)
        if found is None:
            return e
        op, value = found
        widest: int = max(const_width(m), const_width(n))
        width: int | None = self._constant_width(value, widest, y) if value > 0 else widest
        return e if width is None else _binary(e, y, op, _literal(value, width))

    # e = (x >> count) & mask with only those low bytes of x that matter: (l >> 9) & 7 → ((l & $FFFF) >> 9) & 7.
    def _low_bytes_shifted(self, e: BinaryExpr, x: Expr, count: IntLiteral, mask: IntLiteral) -> Expr:
        """The low bytes of a value cost nothing, and a sum is computed in them only: (w >> 4) & 15 → (w & $FF) >> 4, in 32 bits
        ((b + c) >> 1) & 127 → (b + c & $FF) >> 1.  The expression must not get wider."""
        needed: int = mask.value << count.value | _power(count.value) - 1
        size: int = const_width(IntLiteral(needed))
        low = IntLiteral((1 << 8 * size) - 1)
        inner = _with_constant(x)
        if (mask.value < 0 or size > min(max(self._width(x), const_width(mask)), 2)
                or inner is not None and inner[0].op == BinOp.BAND and not inner[2].value & ~low.value):        # (m & 7: the 7 stays a byte)
            return e
        shifted: BinaryExpr = _binary(e, self._chain(_binary(e, x, BinOp.BAND, low)), BinOp.RSHIFT, count)
        return shifted if needed == low.value else _binary(e, shifted, BinOp.BAND, mask)

    # True when no bit of x >> count gets lost with a mask.
    def _keeps_all(self, x: Expr, count: int, mask: IntLiteral) -> bool:
        """Only for a value that has no more bits than its type, not for a sum."""
        if isinstance(x, (BinaryExpr, UnaryExpr, IntLiteral)):
            return False
        return not (1 << 8 * self._width(x)) - 1 >> count & ~mask.value


# e as an operation with a constant on its right side: (e, x, constant), or None.
def _with_constant(e: Expr) -> tuple[BinaryExpr, Expr, IntLiteral] | None:
    """15 * x as x * 15.  Not -5 / 3, the value of which depends on the width (CONST-13)."""
    if isinstance(e, BinaryExpr):
        if isinstance(e.right, IntLiteral) and not isinstance(e.left, IntLiteral):
            return e, e.left, e.right
        if isinstance(e.left, IntLiteral) and e.op in _COMMUTATIVE:
            return e, e.right, e.left
    return None


# (x first a) second b as one operation with a constant, or None.
def _combined(first: BinOp, a: int, second: BinOp, b: int) -> tuple[BinOp, int] | None:
    """A count of 32 or more gives 0 (EXPR-17), the one of an expression is at most 32 (constfold.py)."""
    if first == second and first in (BinOp.BAND, BinOp.BOR, BinOp.BXOR):
        return first, a & b if first == BinOp.BAND else a | b if first == BinOp.BOR else a ^ b
    if min(a, b) < 0:
        return None
    if first == second and first in (BinOp.LSHIFT, BinOp.RSHIFT):
        return first, a + b
    if first == second == BinOp.MOD and a % b == 0:
        return first, b
    for whole, shift in ((BinOp.MUL, BinOp.LSHIFT), (BinOp.DIV, BinOp.RSHIFT)):
        if {first, second} <= {whole, shift}:
            return whole, (_power(a) if first == shift else a) * (_power(b) if second == shift else b)
    return None


# What a shift multiplies or divides with.
def _power(count: int) -> int:
    """The count is at most 64, see _combined()."""
    return 1 << count


# A constant with a width of its own only when its value is narrower.
def _literal(value: int, width: int) -> IntLiteral:
    """See IntLiteral.  255 - $FFFFFFFF is 256 in 32 bits, ~256 << 40 is 0."""
    if not -(1 << 31) <= value < 1 << 32:
        value %= 1 << 32
    plain = IntLiteral(value)
    return plain if const_width(plain) == width else IntLiteral(value, width=width)


# A new operation at the place of e in the source.
def _binary(e: _Operation, left: Expr, op: BinOp, right: Expr) -> BinaryExpr:
    """For the messages of the code generator."""
    return BinaryExpr(left, op, right, line=e.line, col=e.col, filename=e.filename)


# 0 - x.
def _negated(e: _Operation, x: Expr) -> BinaryExpr:
    """e: for the place in the source."""
    return _binary(e, IntLiteral(0), BinOp.SUB, x)
