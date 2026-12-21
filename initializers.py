
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Shape of initializers: which value belongs to which element or field.

The semantic analysis checks every initializer and struct literal with init_slots(), the code generator takes
the places of the values from it."""

from math import prod
from typing import Any, Sequence, TypeGuard, cast

from ast_nodes import Expr, ExprInit, IntLiteral, ListInit, StringInit, StringLiteral
from errors import SemanticError
from symbols import SemType, StructInfo, StructRegistry

# One scalar: byte offset, type, expression.
Slot = tuple[int, SemType, Expr]


# A string in a list for BYTE elements: the characters of a row, not an address.
def _is_row(value: Any, t: SemType) -> TypeGuard[StringLiteral]:
    """For other types it is the address of the text."""
    return isinstance(value, StringLiteral) and t.base.upper() == "BYTE" and not t.is_pointer


# True for a list with one list per element of the first dimension, False for a list of all values.
def _is_nested(init: ListInit, dims: Sequence[int | None], t: SemType) -> bool:
    """Only with several dimensions; both kinds cannot be mixed.  A string is the list of its characters."""
    if len(dims) < 2:
        return False
    lists = [isinstance(v, ListInit) or _is_row(v, t) for v in init.values]
    if any(lists) and not all(lists):
        raise SemanticError("Array initializer mixes lists and values", node=init.values[lists.index(False)])
    return any(lists)


# Size of the first dimension of an array declared with [].
def first_dimension(init: ListInit | StringInit, dims: Sequence[int | None], t: SemType) -> int:
    """The other dimensions are known; a string gives only the size of an array with one dimension."""
    if isinstance(init, StringInit):
        return len(init.value) + 1                  # with its 0
    if _is_nested(init, dims, t):
        return len(init.values)
    return -(-len(init.values) // prod(cast(Sequence[int], dims[1:])))


# Characters of a string in an array of BYTE, the rest of it is 0.
def _string_slots(text: StringLiteral, t: SemType, dims: Sequence[int], offset: int) -> list[Slot]:
    """The terminating 0 needs its place, too."""
    size = prod(dims)
    if len(text.value) >= size:
        raise SemanticError(f"String length {len(text.value)} + 1 = {len(text.value) + 1} exceeds array size {size}", node=text)
    codes = [ord(ch) for ch in text.value] + [0] * (size - len(text.value))
    return [(offset + k, t, IntLiteral(code)) for k, code in enumerate(codes)]


# The scalars of an initializer in memory order.
def init_slots(init: Any, t: SemType, dims: Sequence[int] | None, registry: StructRegistry, offset: int = 0, node: Any = None) -> list[Slot]:
    """dims: those of an array, empty or None for others.  A list has exactly one value for every element or field.  The values of an array with several
    dimensions are written in nested lists or all in one list; a string fills a row of BYTE elements.
    node: place for a wrong number of values in this list, for example the size in the declaration;
    without it the list itself."""
    if isinstance(init, ListInit) and init.field and (dims or t.is_pointer or not (t.struct_info and t.struct_info.is_union)):
        raise SemanticError("Only a value for a union can name its field", node=init)
    if dims:
        if len(dims) == 1 and _is_row(init, t):
            return _string_slots(init, t, dims, offset)
        if not isinstance(init, ListInit):
            raise SemanticError("Initializer of an array must be a list", node=init)
        nested = _is_nested(init, dims, t)
        count = dims[0] if nested else prod(dims)
        for v in init.values:
            if _is_row(v, t) and not nested:
                raise SemanticError("A string cannot be one element of a BYTE array (one character is 'A')", node=v)
        if len(init.values) != count:
            raise SemanticError(f"Array initializer size mismatch: {len(init.values)} value(s) for {count} element(s)", node=node or init)
        rest = dims[1:] if nested else []
        step = t.width * prod(rest)
        return [slot for k, v in enumerate(init.values) for slot in init_slots(v, t, rest, registry, offset + k * step)]

    if t.is_struct and not t.is_pointer:
        info = t.struct_info
        assert info is not None
        if not isinstance(init, ListInit):
            raise SemanticError(f"Initializer of {'union' if info.is_union else 'struct'} '{info.name}' must be a list", node=init)
        if info.is_union:
            return _union_slots(init, info, registry, offset, node)
        if len(init.values) != len(info.fields):
            raise SemanticError(f"Struct '{info.name}' has {len(info.fields)} field(s) but {len(init.values)} value(s) provided", node=node or init)
        return [slot for f, v in zip(info.fields, init.values)
                for slot in init_slots(v, registry.element_type(f), f.array_sizes, registry, offset + f.offset)]

    if isinstance(init, ExprInit):
        init = init.expr
    if not isinstance(init, Expr):
        raise SemanticError("Initializer of a scalar must be an expression", node=init)
    return [(offset, t, init)]


# The value of one field of a union, the bytes behind a shorter field are 0.
def _union_slots(init: ListInit, info: StructInfo, registry: StructRegistry, offset: int, node: Any) -> list[Slot]:
    """The value belongs to the first field or to the one that the list names: { .FIELD = value }."""
    if len(init.values) != 1:
        raise SemanticError(f"Union '{info.name}' takes one value, for its first field or for a named one {{ .FIELD = value }}", node=node or init)
    f = info.get_field(init.field.upper()) if init.field else info.fields[0]
    if f is None:
        raise SemanticError(f"Union '{info.name}' has no field '{init.field}'", node=init)
    t, dims = registry.element_type(f), f.array_sizes
    slots = init_slots(init.values[0], t, dims, registry, offset)
    return slots + [(offset + k, SemType("BYTE", False), IntLiteral(0)) for k in range(t.width * prod(dims), info.size)]
