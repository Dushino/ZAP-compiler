
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Constant folding and algebraic simplification.

Evaluates compile-time constant expressions (arithmetic, shifts, bitwise
ops) and applies algebraic identities (x+0=x, x*1=x, etc.)
to simplify the AST before code generation.
"""

import operator
from dataclasses import replace
from typing import Callable, NamedTuple

from ast_nodes import BinaryExpr, BinOp, Expr, IntLiteral, UnaryExpr, UnOp
from errors import SemanticError

# x + 0, x - 0, x * 1 and x / 1 are x.  (Not x * 0 = 0: x may contain a call, and its type counts for the width of the expression.)
_NEUTRAL: dict[BinOp, int] = {BinOp.ADD: 0, BinOp.SUB: 0, BinOp.MUL: 1, BinOp.DIV: 1}


# A constant that depends on the width of the expression around it.
class Pending(NamedTuple):
    """/ % >> of a negative number work with its bits (CONST-13).  Everything that is computed with the result wraps as at run time, so
    it does not matter whether the compiler or the program computes it."""
    width: int                                      # bytes of its widest operand; the expression has as many or more
    compute: Callable[[int, bool], IntLiteral]      # its value in an expression with this many bytes, see value_in()


Constant = IntLiteral | Pending


# Value of a constant in an expression that is computed in `width` bytes.
def value_in(constant: Constant, width: int, whole: bool = False) -> IntLiteral:
    """Or in its own width when that is larger (EXPR-3).  whole: the constant is stored in a place or has to be constant; a Pending
    one must not overflow then."""
    return constant if isinstance(constant, IntLiteral) else constant.compute(max(width, constant.width), whole)


# An expression with its constant parts computed.
def fold_expr(expr: Expr) -> Expr:
    """Fold constant subexpressions and apply simple algebraic simplifications."""
    return _fold(expr)[0]


# The same, and the value when the expression is constant.
def _fold(expr: Expr) -> tuple[Expr, Constant | None]:
    """An expression with a Pending value stays, it is computed at run time."""
    if isinstance(expr, IntLiteral):
        return expr, expr

    if isinstance(expr, UnaryExpr):
        inner, value = _fold(expr.expr)
        if value is not None:
            value = eval_unary(expr.op, value, node=expr)
        return value if isinstance(value, IntLiteral) else replace(expr, expr=inner), value

    if isinstance(expr, BinaryExpr):
        (left, a), (right, b) = _fold(expr.left), _fold(expr.right)
        value = eval_binary(expr.op, a, b, node=expr) if a is not None and b is not None else None
        return value if isinstance(value, IntLiteral) else _simplified(replace(expr, left=left, right=right)), value

    return expr, None


# An operation that is computed at run time.
def _simplified(expr: BinaryExpr) -> Expr:
    """The type of the expression stays the same (the width of the constant): every count from 32 on gives 0 (EXPR-17), x / 8 is x >> 3
    and x % 8 is x & 7.  Not -5 / 1 and -5 % 8: they depend on the width (CONST-13), -5 and -5 & 7 do not."""
    left, right = expr.left, expr.right
    if isinstance(left, IntLiteral) and left.value == 0 and expr.op == BinOp.ADD:       # (1 * x: the code generator exchanges them)
        return right
    if not isinstance(right, IntLiteral):
        return expr
    n, width = right.value, const_width(right)
    power: bool = n > 0 and n.bit_count() == 1
    if expr.op in _SHIFTS:
        return replace(expr, right=replace(right, value=min(n, 32), width=width))
    if isinstance(left, IntLiteral):
        return expr
    if n == _NEUTRAL.get(expr.op):
        return left
    if power and expr.op == BinOp.DIV:
        return replace(expr, op=BinOp.RSHIFT, right=IntLiteral(n.bit_length() - 1, width=width))
    if power and expr.op == BinOp.MOD:
        return replace(expr, op=BinOp.BAND, right=IntLiteral(n - 1, width=width))
    return expr


# Width of a constant in bytes: by its value, for a negative result of ~ that of the operands.
def const_width(lit: IntLiteral) -> int:
    """Smallest of 1/2/4 bytes that holds the two's complement bit pattern: -128 has 8 bits, -200 has 16."""
    if lit.width is not None:
        return lit.width
    v = lit.value
    return 1 if -128 <= v <= 0xFF else 2 if -32768 <= v <= 0xFFFF else 4


# Value of a constant in an expression computed in `width` bytes.
def const_value(lit: IntLiteral, width: int) -> int:
    """The result of ~ has as many ones as the evaluation width; other constants are exact."""
    if not lit.complement:
        return lit.value
    return lit.value & ((1 << (8 * max(width, const_width(lit)))) - 1)


# A constant as it is stored in `width` bytes; None when it does not fit.
def stored_value(value: int, width: int) -> int | None:
    """Negative numbers are accepted down to the sign bit (-128 for a BYTE) and stored as
    two's complement."""
    bits = 8 * width
    return value & ((1 << bits) - 1) if -(1 << (bits - 1)) <= value < 1 << bits else None


# A constant as it is stored; an error when it does not fit.
def fitting_value(value: int, width: int, node: Expr | None = None, where: str = "") -> int:
    """The one message for declarations, assignments, arguments, results and lists.  where: beginning of
    the message ("Argument 1 of 'F': ")."""
    stored = stored_value(value, width)
    if stored is None:
        kind = {1: "BYTE", 2: "WORD"}.get(width, "LONG")
        top = (1 << 8 * width) - 1
        text = f"{value} does not fit in {kind} (-{top // 2 + 1} to {top})" if value < 0 else f"{value} (0x{value:X}) does not fit in {kind} (0-{top})"
        if abs(value).bit_length() > 64:                # (a long number is of no help)
            text = f"with {abs(value).bit_length()} bits does not fit in {kind}"
        raise SemanticError(f"{where}{'c' if where else 'C'}onstant value {text}", node=node)
    return stored


# Truth value of a constant.
def const_is_true(lit: IntLiteral) -> bool:
    """Any non-zero bit in its own width (as for a variable of that width)."""
    return const_value(lit, 1) != 0


# Bytes that a constant part of an expression counts with.
def constant_width(constant: Constant) -> int:
    """By its value (EXPR-8), or by its widest operand when the value depends on the width (CONST-13)."""
    return constant.width if isinstance(constant, Pending) else const_width(constant)


# Constant unary operation.
def eval_unary(op: UnOp, operand: Constant, node: Expr | None = None) -> Constant:
    """Evaluate a unary operator on a constant: !, ~ or - (the semantic analysis rejects @ of a constant)."""
    if op == UnOp.NOT:
        return IntLiteral(0 if const_is_true(value_in(operand, 1)) else 1)
    if isinstance(operand, Pending):
        def compute(width: int, whole: bool) -> IntLiteral:
            """The bits of ~x always fit."""
            value: int = operand.compute(width, whole).value
            return IntLiteral(_bits(~value, width)) if op == UnOp.BNOT else _wrapped(-value, width, whole, node)
        return Pending(operand.width, compute)
    return _result(~operand.value if op == UnOp.BNOT else -operand.value, op == UnOp.BNOT, operand)


# Result of constant folding with the width of its operands.
def _result(value: int, complement: bool, *operands: IntLiteral) -> IntLiteral:
    """Only a negative result of ~ needs it, every other value counts by its size."""
    if value >= 0 or not complement:
        return IntLiteral(value)
    return IntLiteral(value, width=max(const_width(x) for x in operands), complement=True)


_LOGICAL = {BinOp.LAND, BinOp.LOR}
_SHIFTS = {BinOp.LSHIFT, BinOp.RSHIFT}
# Operations whose low result bits depend only on the low bits of the operands, and those that need all of them.
_LOW_BITS_EXACT = {BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT}
_ALL_BITS = {BinOp.DIV, BinOp.MOD, BinOp.RSHIFT}


# Constant binary operation.
def eval_binary(op: BinOp, left: Constant, right: Constant, node: BinaryExpr) -> Constant:
    """Results are exact (200 + 100 is 300), but all values are unsigned: a negative number and the result of ~ stand for their bit
    pattern in the width of the evaluation.  A comparison and the operands of && || have their own width (EXPR-9, EXPR-14)."""
    if op in _LOGICAL:                              # (the right one only counts when it is needed, EXPR-22)
        true: bool = const_is_true(value_in(left, 1))
        return IntLiteral(int(true if true == (op == BinOp.LOR) else const_is_true(value_in(right, 1))))
    width: int = max(constant_width(left), constant_width(right))
    if op not in _LOW_BITS_EXACT and op not in _ALL_BITS:
        a, b = value_in(left, width).value, value_in(right, width).value
        return IntLiteral(_operation(op, max(a, _bits(a, width)), max(b, _bits(b, width)), node))         # (a negative number by its bits)
    if op in _SHIFTS and isinstance(right, IntLiteral) and right.value < 0:
        raise SemanticError("Negative shift count", node=node)
    if isinstance(left, IntLiteral) and isinstance(right, IntLiteral) and (op in _LOW_BITS_EXACT or min(left.value, right.value) >= 0):
        result: int = _operation(op, left.value, right.value, node)
        if result.bit_length() > _MAX_BITS:
            raise SemanticError(f"A number in a constant expression has more than {_MAX_BITS} bits", node=node)
        return _result(result, left.complement or right.complement, left, right)
    for side, operand in ((left, node.left), (right, node.right)):          # (as for every part that is computed at run time, EXPR-8)
        if isinstance(side, IntLiteral) and not side.complement:
            fitting_value(side.value, 4, operand)
    return Pending(width, lambda width, whole: _wrapping_binary(op, value_in(left, width, whole), value_in(right, width, whole), width, whole, node))


# + - * / % & | ^ << >> as the program computes them in `width` bytes.
def _wrapping_binary(op: BinOp, left: IntLiteral, right: IntLiteral, width: int, whole: bool, node: BinaryExpr) -> IntLiteral:
    """whole: see value_in()."""
    a, b = const_value(left, width), const_value(right, width)
    if op in _ALL_BITS:
        a, b = _bits(a, width), _bits(b, width)
    return _wrapped(_operation(op, a, b, node), width, whole, node)


# A result in `width` bytes.
def _wrapped(value: int, width: int, whole: bool, node: Expr | None) -> IntLiteral:
    """whole: see value_in()."""
    return IntLiteral(fitting_value(value, width, node) if whole else _bits(value, width))


# The low bytes of a number.
def _bits(value: int, width: int) -> int:
    """Also of a negative one."""
    return value & (1 << 8 * width) - 1


_OPERATORS: dict[BinOp, Callable[[int, int], int]] = {
    BinOp.ADD: operator.add, BinOp.SUB: operator.sub, BinOp.MUL: operator.mul, BinOp.DIV: operator.floordiv, BinOp.MOD: operator.mod,
    BinOp.EQ: operator.eq, BinOp.NE: operator.ne, BinOp.LT: operator.lt, BinOp.LE: operator.le, BinOp.GT: operator.gt, BinOp.GE: operator.ge,
    BinOp.BAND: operator.and_, BinOp.BOR: operator.or_, BinOp.BXOR: operator.xor, BinOp.RSHIFT: operator.rshift,
    BinOp.LSHIFT: lambda a, b: a << min(b, _MAX_BITS),              # (a huge count must not build a huge number)
}


# Bits of a number in a constant expression (CONST-11)
_MAX_BITS: int = 1024


# The operation on Python integers.
def _operation(op: BinOp, a: int, b: int, node: Expr) -> int:
    """Without any width; a comparison gives 0 or 1."""
    if b == 0 and op in (BinOp.DIV, BinOp.MOD):
        raise SemanticError(f"{'Division' if op == BinOp.DIV else 'Modulo'} by zero in constant expression", node=node)
    return int(_OPERATORS[op](a, b))
