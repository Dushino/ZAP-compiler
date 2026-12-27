# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Semantic analysis of declarations: structs and unions, enums, variables and constants.

Every function checks one declaration and defines its name in the symbol table.  The global ones may refer to each other in any
order: compiler_pipeline._analyze_global_decls() tries a declaration again when one that it needs was missing."""

from math import prod
from typing import cast

from ast_nodes import Declaration, Declarator, EnumDecl, Expr, ListInit, StringLiteral, StructDef
from constants import eval_const_expr
from constfold import fitting_value, stored_value
from errors import SemanticError
from initializers import first_dimension, init_slots
from sema_expr import ExprTypeChecker
from sema_shared import check_stored_value, read_names
from symbols import MAX_STRUCT_SIZE, EnumInfo, Scope, SemType, StructFieldInfo, StructInfo, Symbol, SymbolTable


# Value of an expression that has to be constant.
def _constant(expr: Expr, symtab: Scope, width: int = 2) -> int:
    """For a place of `width` bytes.  The rules of the operators and of LOW() … hold for it like for any other expression."""
    value: int = eval_const_expr(expr, symtab, width)
    ExprTypeChecker(symtab).check(expr)
    return value


# Dimensions of an array: None for [], no dimensions for anything else.
def _dimensions(sizes: list | None, symtab: Scope) -> list[int | None]:
    """sizes: expressions."""
    dims: list[int | None] = []
    for size in sizes or []:
        value: int | None = None
        if size is not None:
            value = _constant(size, symtab)
            if value <= 0:
                raise SemanticError("Array dimension must be positive", node=size)
        dims.append(value)
    return dims


# Value behind @ in a declaration.
def _address(expr: Expr, symtab: Scope) -> int:
    """An address has 16 bits."""
    value = _constant(expr, symtab)
    if value < 0:
        raise SemanticError(f"Fixed variable address cannot be negative: {value}", node=expr)
    if value > 0xFFFF:
        raise SemanticError(f"Address ${value:X} does not fit in 16 bits", node=expr)
    return value


# A struct or union.
def analyze_struct(struct_def: StructDef, symtab: SymbolTable) -> None:
    """The fields of a struct follow each other, those of a union all begin at its offset 0.  A field of a struct that is not analysed
    yet fails; this error is never shown: the one of the other struct or a circle is the cause (the parser knows all names of types)."""
    kind: str = "union" if struct_def.is_union else "struct"
    fields: list[StructFieldInfo] = []
    size: int = 0
    for f in struct_def.fields:
        t: SemType = symtab.structs.type_of(f.type.base, f.type.is_pointer)
        if t.is_struct_value and t.struct_info is None:
            raise SemanticError(f"Unknown type '{t.base}'", node=f)
        dims = cast(list[int], _dimensions(f.array_sizes, symtab))
        offset: int = 0 if struct_def.is_union else size
        fields.append(StructFieldInfo(f.name, t.base, t.is_pointer, offset, dims, f.is_port or struct_def.is_port or t.has_port, f.port_rd, f.port_wr))
        size = max(size, offset + t.width * prod(dims))
    if size > MAX_STRUCT_SIZE:
        raise SemanticError(f"{kind.capitalize()} '{struct_def.name}' is {size} bytes - maximum {kind} size is {MAX_STRUCT_SIZE} bytes", node=struct_def)
    symtab.structs.define(StructInfo(struct_def.name, fields, size, struct_def.is_union, struct_def.is_port, struct_def.port_rd, struct_def.port_wr))


# An enum; its members are only known as NAME.MEMBER.
def analyze_enum(enum_decl: EnumDecl, symtab: SymbolTable) -> None:
    """The members are registered one by one, so a value can use the members above it.  After an error nothing stays: the enum is
    analysed again when the constants that it needs are known.  (A constant that used the members above the error would break a
    circle: enum -> constant -> enum.)"""
    if enum_decl.base not in ("BYTE", "WORD"):
        raise SemanticError(f"Enum base type '{enum_decl.base}' is not supported", node=enum_decl)
    t = SemType(enum_decl.base)
    members: dict[str, int] = {}
    symtab.enums[enum_decl.name] = EnumInfo(t, members, {item.name for item in enum_decl.items})
    value: int = 0
    try:
        for item in enum_decl.items:
            if item.value is not None:
                value = _constant(item.value, symtab, t.width)
            stored: int | None = stored_value(value, t.width)
            if stored is None:
                raise SemanticError(f"Enum value {value} out of range for {t.base.lower()}", node=item)
            if item.name in members:
                raise SemanticError(f"Enum member '{item.name}' duplicated in enum '{enum_decl.name}'", node=item)
            members[item.name] = stored
            value += 1                              # (0 behind -1)
    except SemanticError:
        del symtab.enums[enum_decl.name]
        raise


# Variables or constants of one declaration.
def analyze_declaration(decl: Declaration, symtab: Scope) -> None:
    """symtab: the global table, or the scope of a routine with the names that are declared above."""
    for d in decl.declarators:
        t: SemType = symtab.top.structs.type_of(decl.type.base, d.is_pointer)
        if t.is_struct and t.struct_info is None:
            raise SemanticError(f"Unknown type '{t.base}'", node=d)
        _analyze_declarator(decl, d, t, symtab)


# The values of the initializers of a declaration.
def check_initializers(decl: Declaration, symtab: Scope) -> None:
    """Of global variables and constants when all routines are known: an initializer may call them."""
    for d in decl.declarators:
        sym: Symbol = symtab.local.lookup(d.name)
        _check_initializer(d, sym.type, sym.array_dims, symtab)


# The same for one of them.
def _check_initializer(d: Declarator, t: SemType, dims: list[int] | None, symtab: Scope) -> None:
    """A value is stored like the right side of an assignment to its element or field."""
    init, tc = d.initializer, ExprTypeChecker(symtab)
    if isinstance(init, ListInit):
        for _offset, slot_t, value in init_slots(init, t, dims, symtab.top.structs):
            check_stored_value(value, slot_t, tc)
    elif init is not None and not dims:                 # (a string for an array of BYTE has been checked)
        check_stored_value(init, t, tc)


# The combinations of modifiers that make no sense.
def _check_modifiers(decl: Declaration, d: Declarator, t: SemType, symtab: Scope) -> None:
    """The first one that is found is reported."""
    local: bool = bool(symtab.local.routine_name)
    port_struct: bool = _is_port_struct(t)                              # an instance is a port, also without the prefix
    def error_if(wrong: bool, message: str) -> None:
        """At the declarator."""
        if wrong:
            raise SemanticError(message, node=d)

    error_if(decl.is_static and not local, "STATIC modifier can only be used on local variables")
    error_if(decl.is_static and decl.is_const, "STATIC and CONST modifiers cannot be combined")
    error_if(decl.is_static and d.initializer is None, "STATIC variable must have an initializer")
    # (a constant has no storage that could change)
    error_if(decl.is_volatile and decl.is_const, "VOLATILE and CONST modifiers cannot be combined")
    error_if(port_struct and local, f"'{d.name}' is a port struct and can only be a global variable")
    error_if(port_struct and d.address is None, f"'{d.name}' is a port struct and requires address specification with @")
    error_if(decl.is_port and local, "PORT modifier can only be used on global variables")
    error_if(decl.is_port and decl.is_const, "PORT and CONST modifiers cannot be combined")
    error_if(decl.is_port and d.address is None, "PORT modifier requires address specification with @")
    error_if(decl.is_port and d.array_sizes is not None, "PORT modifier cannot be used on arrays")
    error_if(decl.is_port and d.is_pointer, "PORT modifier cannot be used on pointers")
    error_if((decl.is_port or port_struct) and d.initializer is not None, "PORT variable cannot have initializer")
    error_if((decl.port_rd or decl.port_wr) and not decl.is_port, "#RD and #WR modifiers are only valid on PORT declarations")
    error_if(decl.force_zp and decl.force_bss, "#ZP and #BSS modifiers cannot be combined")
    error_if((decl.force_zp or decl.force_bss) and decl.is_const, "#ZP/#BSS modifiers cannot be used on const variables (consts have no storage)")
    error_if((decl.force_zp or decl.force_bss) and d.address is not None, "#ZP/#BSS modifiers cannot be used on fixed-address variables (@ address)")
    error_if(decl.force_bss and d.is_pointer and not d.array_sizes,
             "#BSS modifier cannot be used on pointer scalars (pointer dereference requires zero-page indirect addressing)")
    error_if(decl.is_const and d.address is not None, "CONST cannot have address")
    error_if(decl.is_const and d.initializer is None, "CONST must have initializer (expression, list, or string)")


# Is a variable of this type a port?
def _is_port_struct(t: SemType) -> bool:
    """An instance of a port struct, not a pointer to one."""
    return t.struct_info is not None and t.struct_info.is_port and not t.is_pointer


# One variable or constant.
def _analyze_declarator(decl: Declaration, d: Declarator, t: SemType, symtab: Scope) -> None:
    """Checks it and defines its symbol."""
    _check_modifiers(decl, d, t, symtab)
    dims = _dimensions(d.array_sizes, symtab)
    address: int | None = _address(d.address, symtab) if d.address is not None else None
    init = d.initializer
    constant: int | None = None                 # value of a scalar constant
    if dims:
        _check_array(d, t, dims, symtab)
    elif isinstance(init, ListInit):
        if not t.is_struct_value:
            raise SemanticError("List initializer for scalar", node=d)
        init_slots(init, t, [], symtab.top.structs, node=d)
    elif decl.is_const:                         # only a value, no storage
        constant = _scalar_constant(d, cast(Expr, init), t, symtab)
        init = None

    sym = Symbol(
        d.name, t, is_const=decl.is_const, const_value=constant, init=init, address=address,
        # Every read and write of a port and at a fixed address is performed as it is written (VOL-6); a port has an address, or it is a field
        is_volatile=decl.is_volatile or address is not None or t.has_port,
        proc_name=symtab.local.routine_name, array_dims=cast(list[int], dims) or None, is_static=decl.is_static,
        is_port=decl.is_port or _is_port_struct(t), port_rd=decl.port_rd, port_wr=decl.port_wr,
        is_keep=decl.keep, export=decl.export, force_zp=decl.force_zp, force_bss=decl.force_bss, node=d)
    _check_size(d, sym)
    symtab.local.define(sym, node=d)
    # Initializers of globals are checked when all functions are known (check_initializers()).  As in C a local is known in
    # its own initializer and hides a global of its name there (DECL-13)
    if symtab.local.routine_name:
        _check_not_itself(d, sym)
        _check_initializer(d, t, sym.array_dims, symtab)


# An array; the first dimension is taken from the initializer when it is [].
def _check_array(d: Declarator, t: SemType, dims: list[int | None], symtab: Scope) -> None:
    """The initializer has to fit the dimensions exactly, only a string may be shorter."""
    init = d.initializer
    if None in dims[1:]:
        raise SemanticError("Only the size of the first dimension can be left out", node=d)
    if isinstance(init, StringLiteral) and not t.is_byte:
        raise SemanticError("String only allowed for byte array", node=init)
    if init is not None and not isinstance(init, (ListInit, StringLiteral)):
        raise SemanticError("Invalid array initializer", node=d)
    if dims[0] is None:
        if init is None or isinstance(init, StringLiteral) and len(dims) > 1:     # (a string alone gives only one size, as in C)
            raise SemanticError("Array size required", node=d)
        if isinstance(init, ListInit) and not init.values:
            raise SemanticError("Array initializer must have at least one element", node=init)
        dims[0] = first_dimension(init, dims, t)
    known = cast(list[int], dims)
    if isinstance(init, ListInit):
        init_slots(init, t, known, symtab.top.structs, node=cast(list, d.array_sizes)[0] or d)
    elif isinstance(init, StringLiteral) and len(init.value) + 1 > prod(known):
        raise SemanticError(f"String length {len(init.value)} + 1 = {len(init.value) + 1} exceeds array size {prod(known)}", node=d)


# An object ends inside of the address space.
def _check_size(d: Declarator, sym: Symbol) -> None:
    """At its address, or anywhere."""
    if sym.address is not None and sym.address + sym.size > 0x10000:
        raise SemanticError(f"'{d.name}' has {sym.size} bytes at ${sym.address:04X} and ends behind $FFFF", node=d.address)
    if sym.address is None and sym.size > 0xFFFF:
        raise SemanticError(f"Array '{d.name}' has {sym.size} bytes, more than fit into memory", node=d)


# A local scalar or pointer that its own initializer reads.
def _check_not_itself(d: Declarator, sym: Symbol) -> None:
    """It has no value yet (DECL-13); an array or a struct counts as initialized (DECL-12)."""
    if sym.is_array or sym.address is not None or sym.type.is_struct_value:
        return
    for name in read_names(d.initializer):
        if name.name == sym.name:
            raise SemanticError(f"Undefined variable '{name.name}'", node=name)


# Value of a scalar constant as it is stored.
def _scalar_constant(d: Declarator, expr: Expr, t: SemType, symtab: Scope) -> int:
    """It must fit into its type."""
    return fitting_value(_constant(expr, symtab, t.width), t.width, expr)
