# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Values of the names in constant expressions: named constants, enum members, SIZEOF(), LOW() ….

const_literal() evaluates an expression that has to be constant (declarations, sizes of arrays, addresses, enum members, case
labels), subst_const() puts the values of the constants into any other one.  The operators are in constfold.py."""

from dataclasses import replace

from ast_nodes import BinaryExpr, BinOp, CallExpr, DerefExpr, Expr, FieldAccess, Identifier, IntLiteral, SubscriptExpr, UnaryExpr, UnOp
from ast_walker import PART_BUILTINS
from constfold import Constant, const_value, constant_width, eval_binary, eval_unary, value_in
from errors import NotConstantError, SemanticError
from symbols import EnumInfo, Scope, StructInfo, find_enum, type_key
from typing import Any, cast

# The parts of a place that are expressions.
_INSIDE: dict[type, tuple[str, ...]] = {DerefExpr: ("pointer",), SubscriptExpr: ("array", "index"), FieldAccess: ("object",)}

# LOW() …: position and mask of the bits that they take.
_PARTS: dict[str, tuple[int, int]] = {"LOW": (0, 0xFF), "HIGH": (8, 0xFF), "LOWW": (0, 0xFFFF), "HIGHW": (16, 0xFFFF)}


# Size of the struct type or struct variable that SIZEOF() names.
def _sizeof(arg, symtab: Scope, node) -> int:
    """node: place of the messages."""
    if not isinstance(arg, Identifier):
        raise SemanticError("SIZEOF expects a struct name", node=node)
    key: str | None = type_key(symtab, arg.name, arg)
    info: StructInfo | None = symtab.top.structs.lookup(key) if key else None
    if info is not None:
        return info.size
    try:
        sym = symtab.lookup(arg.name)
    except SemanticError:
        raise SemanticError(f"'{arg.name}' is not a defined struct", node=node)
    if sym.is_array or not sym.type.is_struct_value:
        raise SemanticError("SIZEOF expects a struct type", node=node)
    return sym.size


# EnumName.Member: the enum and the value.
def enum_member(expr, symtab: Scope) -> tuple[EnumInfo, int] | None:
    """None for the field of a variable and for anything else."""
    if not isinstance(expr, FieldAccess) or not isinstance(expr.object, Identifier):
        return None
    enum: EnumInfo | None = find_enum(symtab, expr.object.name, expr.object)
    if enum is None:
        return None
    if expr.field in enum.members:
        return enum, enum.members[expr.field]
    if expr.field in enum.names:
        raise SemanticError(f"Enum member '{expr.object.name}.{expr.field}' is used before it has a value", node=expr)
    raise SemanticError(f"Enum '{expr.object.name}' has no member '{expr.field}'", node=expr)


# Value of a constant expression as a literal (keeps the marks of ~ and of negative results).
def const_literal(expr, symtab: Scope, width: int | None = None, whole: bool = False) -> IntLiteral:
    """NotConstantError when it is not constant.  width: of its place in bytes; None for a part of a larger expression, which is not
    constant when it depends on the width of the expression (CONST-13).  whole: see constfold.value_in()."""
    value: Constant = _evaluate(expr, symtab)[0]
    if isinstance(value, IntLiteral):
        return value
    if width is None:
        raise NotConstantError("Constant expression required", node=expr)
    return value_in(value, width, whole)


# The same as a number.
def eval_const_expr(expr, symtab: Scope, width: int) -> int:
    """For a place of `width` bytes."""
    return const_value(const_literal(expr, symtab, width, whole=True), width)


# The work of const_literal().
def _evaluate(expr, symtab: Scope) -> tuple[Constant, int | None]:
    """The value, and of a constant pointer the size of its elements."""
    if isinstance(expr, IntLiteral):
        return expr, None

    if isinstance(expr, Identifier):
        sym = symtab.lookup(expr.name, node=expr)
        if sym.const_value is None:
            raise NotConstantError(f"'{expr.name}' const has no value" if sym.is_const else f"'{expr.name}' is not a const", node=expr)
        return IntLiteral(sym.const_value), sym.type.pointee_size if sym.type.is_pointer else None

    if member := enum_member(expr, symtab):
        return IntLiteral(member[1]), None

    if isinstance(expr, UnaryExpr) and expr.op != UnOp.ADDROF:
        return eval_unary(expr.op, _evaluate(expr.expr, symtab)[0], node=expr), None

    if isinstance(expr, BinaryExpr):
        (left, left_size), (right, right_size) = _evaluate(expr.left, symtab), _evaluate(expr.right, symtab)
        if expr.op in (BinOp.ADD, BinOp.SUB) and (left_size or right_size):         # (an offset has 16 bits, EXPR-5)
            return _pointer_arithmetic(expr, value_in(left, 2).value, value_in(right, 2).value, left_size, right_size)
        return eval_binary(expr.op, left, right, node=expr), None

    if isinstance(expr, CallExpr) and expr.name in PART_BUILTINS:
        if len(expr.args) != 1:
            raise SemanticError(f"{expr.name}() expects exactly one argument", node=expr)
        arg = expr.args[0]
        if expr.name == "SIZEOF":
            return IntLiteral(_sizeof(arg, symtab, expr)), None
        value: Constant = _evaluate(arg, symtab)[0]
        own: int = constant_width(value)                                        # no target: the width of its value (EXPR-8)
        bits = const_value(value_in(value, own), own) & (1 << 8 * own) - 1      # those of a negative number, too
        shift, mask = _PARTS[expr.name]
        return IntLiteral(bits >> shift & mask), None

    raise NotConstantError("Constant expression required", node=expr)


# p + n, n + p, p - n of a constant pointer (PTR-3: by elements) and p - q (PTR-4: the distance in elements, a word).
def _pointer_arithmetic(expr: BinaryExpr, left: int, right: int, left_size: int | None, right_size: int | None) -> tuple[IntLiteral, int | None]:
    """The sizes are those of the elements, None for a number; an address has 16 bits.  (The type check rejects p + q and n - p.)"""
    if left_size is None:
        assert right_size is not None
        return IntLiteral(left * right_size + right & 0xFFFF), right_size
    if right_size is None:
        distance = right * left_size
        return IntLiteral((left + distance if expr.op == BinOp.ADD else left - distance) & 0xFFFF), left_size
    if (left - right) % left_size:
        raise NotConstantError("The distance of the two pointers is no whole number of elements", node=expr)
    return IntLiteral((left - right) // left_size & 0xFFFF), None


# An expression with the values of its named constants.
def subst_const(expr: Expr, symtab: Scope) -> Expr:
    """Constant folding can compute them then."""
    return _subst(expr, symtab)[0]


# The same, and the pointer when the expression is a pointer that is a constant or could be one.
def _subst(expr: Expr, symtab: Scope) -> tuple[Expr, Expr | None]:
    """The number of a constant pointer has no type: it cannot be dereferenced and does not move by elements (PTR-3).  A larger
    expression gets the pointer, in which everything but its name is replaced.  Only the root matters: `(SCREEN + i) + 1` is a
    pointer although i is not constant.  The difference of two pointers is a number (PTR-4)."""
    if isinstance(expr, Identifier):
        try:
            sym = symtab.lookup(expr.name)
        except SemanticError:
            return expr, None                   # a routine behind @
        # (a constant array or struct stays an address)
        return expr if sym.const_value is None else IntLiteral(sym.const_value), expr if sym.type.is_pointer else None

    if member := enum_member(expr, symtab):
        return IntLiteral(member[1]), None

    # LOW(K), SIZEOF(): their values, so that a constant expression with them is folded like one with numbers (it was computed in
    # the width of its value: sizeof(p) / $80000001 was 3)
    if isinstance(expr, CallExpr):
        return _constant_or(expr, symtab, expr), None

    if isinstance(expr, UnaryExpr):
        return replace(expr, expr=_subst(expr.expr, symtab)[0]), None

    if isinstance(expr, BinaryExpr):
        (left, left_pointer), (right, right_pointer) = _subst(expr.left, symtab), _subst(expr.right, symtab)
        result: Expr = replace(expr, left=left_pointer or left, right=right_pointer or right)
        if left_pointer is right_pointer is None:
            return result, None
        is_pointer: bool = expr.op == BinOp.ADD or expr.op == BinOp.SUB and right_pointer is None
        return _constant_or(expr, symtab, result), result if is_pointer else None

    # p^, a[i], s.f: what is inside of the place
    parts: dict[str, Expr] = {}
    for name in _INSIDE.get(type(expr), ()):
        value, pointer = _subst(getattr(expr, name), symtab)
        parts[name] = pointer or value
    return replace(cast(Any, expr), **parts), None              # (a node, no class)


# The value of a constant expression, or `other`.
def _constant_or(expr: Expr, symtab: Scope, other: Expr) -> Expr:
    """The type check has reported its errors."""
    try:
        return const_literal(expr, symtab)
    except SemanticError:
        return other
