
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Constant folding and algebraic simplification.

Evaluates compile-time constant expressions (arithmetic, shifts, bitwise
ops) and applies algebraic identities (x+0=x, x*1=x, etc.)
to simplify the AST before code generation.
"""

from dataclasses import replace

from ast_nodes import (
    Expr,
    IntLiteral,
    UnaryExpr,
    BinaryExpr,
    UnOp,
    BinOp,
)
from errors import SemanticError


def fold_expr(expr: Expr, node: Expr | None = None) -> Expr:
    """Fold constant subexpressions and apply simple algebraic simplifications."""
    if isinstance(expr, IntLiteral):
        return expr

    if isinstance(expr, UnaryExpr):
        inner: Expr = fold_expr(expr.expr)
        if isinstance(inner, IntLiteral):
            return eval_unary(expr.op, inner, node=expr)
        return replace(expr, expr=inner)

    if isinstance(expr, BinaryExpr):
        l: Expr = fold_expr(expr.left)
        r: Expr = fold_expr(expr.right)
        
        # Constant folding: const op const
        if isinstance(l, IntLiteral) and isinstance(r, IntLiteral):
            folded = eval_binary(expr.op, l, r, node=expr)
            if folded is not None:
                return folded
        if isinstance(r, IntLiteral) and expr.op in (BinOp.LSHIFT, BinOp.RSHIFT) and r.value > 64:
            # (computed at run time: every count from the width of the expression on gives 0, EXPR-17); the type stays the same
            r = IntLiteral(64, width=const_width(r))
        if isinstance(l, IntLiteral) and isinstance(r, IntLiteral):
            return replace(expr, left=l, right=r)
        
        # Neutral element removal and algebraic simplifications
        op: BinOp = expr.op
        
        # Addition: x + 0 = x, 0 + x = x
        if op == BinOp.ADD:
            if isinstance(l, IntLiteral) and l.value == 0:
                return r
            if isinstance(r, IntLiteral) and r.value == 0:
                return l
        
        # Multiplication: x * 1 = x, 1 * x = x
        if op == BinOp.MUL:
            if isinstance(l, IntLiteral) and l.value == 1:
                return r
            if isinstance(r, IntLiteral) and r.value == 1:
                return l
            # (not x * 0 = 0: x may contain a call, and its type counts for the width of the expression)
        
        # Subtraction: x - 0 = x
        if op == BinOp.SUB:
            if isinstance(r, IntLiteral) and r.value == 0:
                return l
        
        # Division: x / 1 = x
        if op == BinOp.DIV:
            if isinstance(r, IntLiteral) and r.value == 1:
                return l
        
        return replace(expr, left=l, right=r)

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


# Constant unary operation.
def eval_unary(op: UnOp, operand: IntLiteral, node: Expr | None = None) -> IntLiteral:
    """Evaluate a unary operator on a constant."""
    if op == UnOp.NOT:
        return IntLiteral(0 if const_is_true(operand) else 1)
    if op not in (UnOp.BNOT, UnOp.NEG):
        raise SemanticError(f"Unsupported unary op in constant fold: {op}", node=node)
    value = ~operand.value if op == UnOp.BNOT else -operand.value
    return _result(value, op == UnOp.BNOT, operand)


# Result of constant folding with the width of its operands.
def _result(value: int, complement: bool, *operands: IntLiteral) -> IntLiteral:
    """Only a negative result of ~ needs it, every other value counts by its size."""
    if value >= 0 or not complement:
        return IntLiteral(value)
    return IntLiteral(value, width=max(const_width(x) for x in operands), complement=True)


# Operations whose low result bits depend on the high bits of the operands.
_WIDTH_DEPENDENT = {BinOp.DIV, BinOp.MOD, BinOp.RSHIFT}


# Constant binary operation; width = evaluation width when the place determines it.
def eval_binary(op: BinOp, left: IntLiteral, right: IntLiteral, node: Expr | None = None,
                width: int | None = None) -> IntLiteral | None:
    """Evaluate a binary operator on two constants.

    Results are exact (200 + 100 is 300), but all values are unsigned: a negative number and
    the result of ~ stand for their bit pattern in the width of the evaluation.  None is
    returned when the result depends on a width that is not known here (-100 / 3, ~5 >> 1)."""
    natural = max(const_width(left), const_width(right))
    if op in _LOW_BITS_EXACT:
        return _result(_exact_binary(op, left.value, right.value, node), left.complement or right.complement, left, right)
    if op in (BinOp.LAND, BinOp.LOR):
        return IntLiteral(_exact_binary(op, const_is_true(left), const_is_true(right), node))
    if op in _WIDTH_DEPENDENT and width is None and min(left.value, right.value) < 0:
        return None
    # relations compare in the width of the wider side
    mask = (1 << (8 * (max(natural, width or 1) if op in _WIDTH_DEPENDENT else natural))) - 1
    a, b = (x.value & mask if x.value < 0 else x.value for x in (left, right))
    if op in _WIDTH_DEPENDENT and min(left.value, right.value) < 0:
        # (it depends on the width: it counts by its widest operand, CONST-13; ~ of it has the ones of that width, too)
        return IntLiteral(_exact_binary(op, a, b, node), width=natural)
    return IntLiteral(_exact_binary(op, a, b, node))


# Operations whose low result bits depend only on the low bits of the operands.
_LOW_BITS_EXACT = {BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT}


# The operation on Python integers.
def _exact_binary(op: BinOp, a: int, b: int, node: Expr | None) -> int:
    """Evaluate a binary operator without any width."""
    if op == BinOp.ADD:
        return a + b
    if op == BinOp.SUB:
        return a - b
    if op == BinOp.MUL:
        return a * b
    if op == BinOp.DIV:
        if b == 0:
            raise SemanticError("Division by zero in constant expression", node=node)
        return a // b
    if op == BinOp.MOD:
        if b == 0:
            raise SemanticError("Modulo by zero in constant expression", node=node)
        return a % b

    # relational
    if op == BinOp.EQ:
        return 1 if a == b else 0
    if op == BinOp.NE:
        return 1 if a != b else 0
    if op == BinOp.LT:
        return 1 if a < b else 0
    if op == BinOp.LE:
        return 1 if a <= b else 0
    if op == BinOp.GT:
        return 1 if a > b else 0
    if op == BinOp.GE:
        return 1 if a >= b else 0

    # logical
    if op == BinOp.LAND:
        return 1 if (a and b) else 0
    if op == BinOp.LOR:
        return 1 if (a or b) else 0

    # bitwise
    if op == BinOp.BAND:
        return a & b
    if op == BinOp.BOR:
        return a | b
    if op == BinOp.BXOR:
        return a ^ b
    if op in (BinOp.LSHIFT, BinOp.RSHIFT):
        if b < 0:
            raise SemanticError("Negative shift count", node=node)
        if op == BinOp.RSHIFT:
            return a >> b
        return a << min(b, 1 << 16)         # (a huge count must not build a huge number; it fits nowhere in both cases)

    raise SemanticError(f"Unsupported binary op in constant fold: {op}", node=node)
