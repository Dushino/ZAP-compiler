# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Values that are known before the program runs (reference, "Constant Expressions")."""
from typing import TYPE_CHECKING, Any

from . import tree as t
from .kinds import PointerKind, StructKind, size_of_value
from .report import Rejected

if TYPE_CHECKING:
    from .checker import Checker

MAX_BITS = 1024         # of a number in a constant expression (CONST-11)


# Operations whose result depends on the width when a number is negative.
BY_PATTERN = frozenset(("/", "%", ">>"))


# Width of the widest operand of a constant expression, in bytes.
def widest_operand(checker: "Checker", e: t.Expr) -> int:
    """Every constant part counts by its value (EXPR-6, EXPR-8): `-100 - 100` has an operand of 8 bits, but 16 bits itself."""
    match e:
        case t.Unary(op="!") | t.Binary(op="==" | "!=" | "<" | ">" | "<=" | ">=" | "&&" | "||"):
            return 1
        case t.Unary(op="~"):
            return natural_size(checker, e.operand)
        case t.Unary() if depends_on_width(checker, e.operand):
            return natural_size(checker, e.operand)
        case t.Unary():
            return max(natural_size(checker, e.operand), size_of_value(exact(checker, e, 1)))
        case t.Binary():
            return max(natural_size(checker, e.left), natural_size(checker, e.right))
    return size_of_value(exact(checker, e, 1))


# Results of the functions below for one checker: name, id of the expression, width → (expression, value).
def remembered(checker: "Checker", name: str, e: t.Expr, size: int, compute) -> Any:
    """A long chain a + b + c + … asks for every part at every level; the expression is kept with its value, so its id
    stays unique."""
    known: dict = checker.__dict__.setdefault("constant_values", {})
    key = (name, id(e), size)
    if key not in known:
        known[key] = (e, compute())
    return known[key][1]


# Value of a constant expression in a width of `size` bytes.
def exact(checker: "Checker", e: t.Expr, size: int) -> int:
    """See _exact() and _wrapped()."""
    return remembered(checker, "exact", e, size, lambda: (_wrapped if depends_on_width(checker, e) else _exact)(checker, e, size))


# The work of exact().
def _exact(checker: "Checker", e: t.Expr, size: int) -> int:
    """Without overflow: the caller checks whether it fits.  The width matters for ~ and for the bit pattern of a negative
    number in / % >> and comparisons.  checker.check(e) has accepted the expression."""
    def pattern(x: t.Expr, width: int) -> int:
        """The unsigned number with the bits of a negative one; an expression has at most 32 bits."""
        value = exact(checker, x, width)
        return value if value >= 0 else value % (1 << 8 * min(width, 4))

    def truth(x: t.Expr) -> bool:
        """EXPR-14: any number but 0, a negative result of ~ by its bits."""
        width = natural_size(checker, x)
        return (pattern(x, width) if is_complement(x, checker, width) else exact(checker, x, width)) != 0

    match e:
        case t.Number():
            return e.value
        case t.Name() | t.Field():
            return checker.named_value(e)
        case t.Unary(op="-"):
            return -exact(checker, e.operand, size)
        case t.Unary(op="~"):
            return ~exact(checker, e.operand, size)
        case t.Unary(op="!"):
            return int(not truth(e.operand))
        case t.Call(name="SIZEOF"):
            return checker.size_of_name(e)
        case t.Call():
            argument = e.args[0]
            assert argument is not None
            width = natural_size(checker, argument)
            value = exact(checker, argument, width) % (1 << 8 * min(width, 4))     # the bits of a negative number
            return {"LOW": value & 0xFF, "HIGH": value >> 8 & 0xFF, "LOWW": value & 0xFFFF, "HIGHW": value >> 16 & 0xFFFF}[e.name]
        case t.Binary(op="&&" | "||"):         # the truth of the bits of each operand in its own width: ~$FFFF is 0
            left = truth(e.left)
            return int(left if left == (e.op == "||") else truth(e.right))
        case t.Binary(op="==" | "!=" | "<" | ">" | "<=" | ">="):
            width = min(max(natural_size(checker, e.left), natural_size(checker, e.right)), 4)
            return compare(e.op, pattern(e.left, width), pattern(e.right, width))
        case t.Binary():
            kind = checker.kinds.get(e)
            if isinstance(kind, PointerKind):           # a constant pointer moves by elements
                pointer, offset = (e.left, e.right) if isinstance(checker.kinds[e.left], PointerKind) else (e.right, e.left)
                distance = exact(checker, offset, 2) * kind.target.size
                return exact(checker, pointer, 2) + (distance if e.op == "+" else -distance)
            pointers = checker.kinds.get(e.left)
            if isinstance(pointers, PointerKind) and isinstance(checker.kinds.get(e.right), PointerKind):       # PTR-4
                return (exact(checker, e.left, 2) - exact(checker, e.right, 2)) // pointers.target.size & 0xFFFF
            left, right = exact(checker, e.left, size), exact(checker, e.right, size)
            result = operation(e, left, right)
            if result.bit_length() > MAX_BITS:
                raise Rejected("CONST-11", e.place, f"more than {MAX_BITS} bits")
            return result
    raise AssertionError(f"not a constant: {e}")


# An operator with two numbers.
def operation(e: t.Binary, left: int, right: int) -> int:
    """Without any width."""
    if e.op in ("<<", ">>") and right < 0:
        raise Rejected("EXPR-18", e.right.place, "a negative shift count")
    if e.op in ("/", "%") and not right:
        raise Rejected("CONST-14", e.right.place, "division by zero")
    return {"+": lambda: left + right, "-": lambda: left - right, "*": lambda: left * right, "/": lambda: left // right,
            "%": lambda: left % right, "&": lambda: left & right, "|": lambda: left | right, "^": lambda: left ^ right,
            "<<": lambda: left << min(right, MAX_BITS + 1), ">>": lambda: left >> right}[e.op]()


# Value of a constant that depends on the width of the expression, computed in `size` bytes.
def _wrapped(checker: "Checker", e: t.Expr, size: int, whole: bool = False) -> int:
    """CONST-13: every operation wraps as at run time.  whole: the constant is stored in a place or has to be constant, a result that
    does not fit into the width is an error then."""
    limit = 1 << 8 * size

    def part(x: t.Expr) -> int:
        """An operand; a negative result of ~ is an unsigned number."""
        if depends_on_width(checker, x):
            return _wrapped(checker, x, size, whole)
        value = exact(checker, x, size)
        return value % limit if value < 0 and is_complement(x, checker, size) else value

    if isinstance(e, t.Unary):
        if e.op == "~":
            return ~part(e.operand) % limit
        result = -part(e.operand)
    else:
        assert isinstance(e, t.Binary)
        left, right = part(e.left), part(e.right)
        if e.op in BY_PATTERN:
            left, right = left % limit, right % limit
        result = operation(e, left, right)
    if whole and not -limit // 2 <= result < limit:
        raise Rejected("TYPE-6", e.place, f"{result if result.bit_length() < 1000 else 'the value'} does not fit into {size} byte(s)")
    return result % limit


# Value of a constant that is stored in a place or has to be constant.
def whole_value(checker: "Checker", e: t.Expr, size: int, stored: bool = True) -> int:
    """size: of the place.  A negative result of ~ is the unsigned number with its bits (CONST-12), one that depends on the width does
    not overflow (CONST-13); not stored: it wraps, too (the bound and the step of a loop)."""
    width = min(max(size, widest_operand(checker, e)), 4)
    if depends_on_width(checker, e):
        return _wrapped(checker, e, width, stored)
    value = exact(checker, e, width)
    return value % (1 << 8 * width) if value < 0 and is_complement(e, checker, width) else value


# Result of a comparison of two unsigned numbers.
def compare(op: str, left: int, right: int) -> int:
    """0 or 1"""
    return int({"==": left == right, "!=": left != right, "<": left < right, ">": left > right, "<=": left <= right, ">=": left >= right}[op])


# Bytes that a constant part of an expression needs.
def natural_size(checker: "Checker", e: t.Expr) -> int:
    """See _natural_size()."""
    return remembered(checker, "natural", e, 0, lambda: _natural_size(checker, e))


# The work of natural_size().
def _natural_size(checker: "Checker", e: t.Expr) -> int:
    """EXPR-8: it counts by its value; the bits of a negative result of ~ have the width of the operands."""
    width = min(widest_operand(checker, e), 4)
    if depends_on_width(checker, e):
        return width                    # it counts like its widest operand (CONST-13)
    value = exact(checker, e, width)
    if value < 0 and is_complement(e, checker, width):
        return width                    # (so do its bits)
    return size_of_value(value)


# True when / % >> of a negative number is a part of a constant expression.
def depends_on_width(checker: "Checker", e: t.Expr) -> bool:
    """See _depends_on_width()."""
    return remembered(checker, "depends", e, 0, lambda: _depends_on_width(checker, e))


# The work of depends_on_width().
def _depends_on_width(checker: "Checker", e: t.Expr) -> bool:
    """CONST-13: such a value is computed in the width of the expression, at run time like any other part."""
    match e:
        case t.Binary(op="==" | "!=" | "<" | ">" | "<=" | ">=" | "&&" | "||") | t.Unary(op="!"):
            return False                # (computed in the width of its wider side, whatever the expression around it is)
        case t.Binary():
            if depends_on_width(checker, e.left) or depends_on_width(checker, e.right):
                return True
            return e.op in BY_PATTERN and min(exact(checker, e.left, 4), exact(checker, e.right, 4)) < 0
        case t.Unary():
            return depends_on_width(checker, e.operand)
    return False


# True for a negative result of ~ (CONST-12): it stands for the unsigned number with its bits.
def is_complement(e: t.Expr, checker: "Checker | None" = None, width: int = 4) -> bool:
    """Only negative values count; an operation keeps the mark when its operand had it and the result is negative.  Without
    a checker the sign is not looked at."""
    if checker is not None and exact(checker, e, width) >= 0:
        return False
    match e:
        case t.Unary(op="~"):
            return True
        case t.Binary(op="+" | "-" | "*" | "&" | "|" | "^" | "<<"):
            return is_complement(e.left, checker, width) or is_complement(e.right, checker, width)
    return False


# Value of a constant expression for a place with `size` bytes.
def fitting(checker: "Checker", e: t.Expr, size: int) -> int:
    """An error when it does not fit (TYPE-6); a negative one becomes its two's complement (TYPE-4)."""
    value = whole_value(checker, e, size)
    if size_of_value(value) > size:
        shown = str(value) if value.bit_length() < 1000 else f"with {value.bit_length()} bits"
        raise Rejected("TYPE-6", e.place, f"the value {shown} does not fit into {size} byte(s)")
    return value % (1 << 8 * size)


# True for a value of a struct.
def is_struct(kind: object) -> bool:
    """Also of a union."""
    return isinstance(kind, StructKind)
