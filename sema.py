
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.



from errors import SemanticError, NotConstantError
from math import prod
from typing import Any, NoReturn, cast
from constfold import const_value, const_width, eval_binary, eval_unary, fitting_value, stored_value
from initializers import first_dimension, init_slots
from symbols import SemType, Symbol, SymbolTable, StructRegistry, StructInfo, StructFieldInfo, ScopedSymbolTable, find_enum, type_key
from ast_nodes import (
    Expr, IntLiteral, Identifier, BinaryExpr, BinOp, FieldAccess, CallExpr,
    ListInit, StringInit, ExprInit, Declaration, Declarator, StructDef, EnumDecl, EnumItem,
    UnaryExpr, UnOp
)



# The struct registry, kept in the global symbol table.
def _from_global_symtab(symtab, attr: str):
    """Attribute attr of symtab or of its parent (None when symtab is None)."""
    value = getattr(symtab, attr, None)
    return value if value is not None else getattr(getattr(symtab, 'parent', None), attr, None)


# Size of the struct type or struct variable named by the argument of SIZEOF().
def const_sizeof(arg, symtab, struct_registry, node) -> int:
    """SIZEOF() in a constant expression and in the type check.  Every caller has a symbol table: the global one knows the structs."""
    if not isinstance(arg, Identifier):
        raise SemanticError("SIZEOF expects a struct name", node=node)
    registry: StructRegistry = cast(StructRegistry, struct_registry or _from_global_symtab(symtab, 'struct_registry'))
    key: str | None = type_key(symtab, arg.name, arg)
    info: StructInfo | None = registry.lookup(key) if key else None
    if info is not None:
        return info.size
    try:
        sym = symtab.lookup(arg.name)
    except SemanticError:
        raise SemanticError(f"'{arg.name}' is not a defined struct", node=node)
    if sym.type.struct_info is None or sym.type.is_pointer or sym.is_array:
        raise SemanticError("SIZEOF expects a struct type", node=node)
    return sym.type.struct_info.size


# Constant expression as a literal (keeps the marks of ~ and of negative results).
def const_literal(expr, symtab=None, struct_registry=None, width: int | None = None) -> IntLiteral:
    """Value of a constant expression as a literal; NotConstantError when it is not constant.

    width: evaluation width in bytes where the place determines it, see constfold.eval_binary."""
    def sub(e) -> IntLiteral:
        """Value of an operand."""
        return const_literal(e, symtab, struct_registry, width)

    if isinstance(expr, IntLiteral):
        return expr

    if isinstance(expr, Identifier) and symtab is not None:
        sym = symtab.lookup(expr.name, node=expr)
        if not sym.is_const:
            raise NotConstantError(f"'{expr.name}' is not a const", node=expr)
        if sym.const_value is None:
            raise NotConstantError(f"'{expr.name}' const has no value", node=expr)
        return IntLiteral(sym.const_value)

    # EnumName.Member
    if isinstance(expr, FieldAccess) and isinstance(expr.object, Identifier) and symtab is not None:
        enum_def = find_enum(symtab, expr.object.name, expr.object)
        if enum_def is not None:
            members = enum_def['members']
            if expr.field.upper() not in members:
                if expr.field.upper() in enum_def['pending']:
                    raise SemanticError(f"Enum member '{expr.object.name}.{expr.field}' is used before it has a value", node=expr)
                raise SemanticError(f"Enum '{expr.object.name}' has no member '{expr.field}'", node=expr)
            return IntLiteral(members[expr.field.upper()])

    if isinstance(expr, UnaryExpr) and expr.op in (UnOp.NEG, UnOp.NOT, UnOp.BNOT):
        return eval_unary(expr.op, sub(expr.expr), node=expr)

    if isinstance(expr, BinaryExpr):
        sizes = (pointee_of_constant(expr.left, symtab), pointee_of_constant(expr.right, symtab))
        if expr.op in (BinOp.ADD, BinOp.SUB) and sizes != (None, None):
            return _constant_pointer_arithmetic(expr, sub(expr.left).value, sub(expr.right).value, sizes)
        value = eval_binary(expr.op, sub(expr.left), sub(expr.right), node=expr, width=width)
        if value is not None:
            return value

    if isinstance(expr, CallExpr):
        name = expr.name.upper()
        if name in {"LOW", "HIGH", "SIZEOF", "LOWW", "HIGHW"}:
            if len(expr.args) != 1:
                raise SemanticError(f"{name}() expects exactly one argument", node=expr)
            arg = expr.args[0]
            if name == "SIZEOF":
                return IntLiteral(const_sizeof(arg, symtab, struct_registry, expr))
            width = const_width(const_literal(arg, symtab, struct_registry))      # no target: the width of its value (EXPR-8)
            value = eval_const_expr(arg, symtab, struct_registry, width) & (1 << 8 * width) - 1  # the bits of a negative number
            shift, mask = {"LOW": (0, 0xFF), "HIGH": (8, 0xFF), "LOWW": (0, 0xFFFF), "HIGHW": (16, 0xFFFF)}[name]
            return IntLiteral((value >> shift) & mask)

    raise NotConstantError("Constant expression required", node=expr)


# Size of the element when expr is a constant pointer, or a constant pointer moved by a number; None for anything else.
def pointee_of_constant(expr, symtab) -> int | None:
    """Only the root matters: `(SCREEN + i) + 1` is a pointer although i is not constant.  The difference of two
    pointers is a number (PTR-4).  A pointer variable or an array of pointers gives a size, too: such a sum is no
    constant, and subst_const() leaves it to the code generator."""
    if isinstance(expr, Identifier) and symtab is not None:
        try:
            sym = symtab.lookup(expr.name, node=expr)
        except SemanticError:
            return None
        return sym.type.pointee_size if sym.type.is_pointer else None
    if isinstance(expr, BinaryExpr) and expr.op in (BinOp.ADD, BinOp.SUB):
        left, right = pointee_of_constant(expr.left, symtab), pointee_of_constant(expr.right, symtab)
        if expr.op == BinOp.SUB:
            return left if right is None else None
        return left if right is None else right
    return None


# p + n, n + p, p - n of a constant pointer (PTR-3: by elements) and p - q (PTR-4: the distance in elements, a word).
def _constant_pointer_arithmetic(expr, left: int, right: int, sizes: tuple[int | None, int | None]) -> IntLiteral:
    """sizes: element sizes of the pointer operands (pointee_of_constant()); an address has 16 bits."""
    if sizes[0] is not None and sizes[1] is not None:       # (p + q is rejected by the type check)
        if (left - right) % sizes[0]:
            raise NotConstantError("The distance of the two pointers is no whole number of elements", node=expr)
        return IntLiteral((left - right) // sizes[0] & 0xFFFF)
    if sizes[0] is not None:
        return IntLiteral((left + right * sizes[0] if expr.op == BinOp.ADD else left - right * sizes[0]) & 0xFFFF)
    return IntLiteral(left * cast(int, sizes[1]) + right & 0xFFFF)


# Constant expression as a number.
def eval_const_expr(expr, symtab=None, struct_registry=None, width: int = 2) -> int:
    """Value of a constant expression for a place of `width` bytes (the default is WORD).

    The only evaluator of constant declarations, array sizes, addresses, enum values and
    case labels; it knows every operator, constants, enum members, LOW/HIGH/LOWW/HIGHW and
    SIZEOF."""
    return const_value(const_literal(expr, symtab, struct_registry, width), width)


# Dimensions of an array: None for [].
def eval_array_dimensions(array_sizes, symtab, node=None, struct_registry=None) -> list[int | None]:
    """node: place of the messages."""
    dims: list[int | None] = []
    for size_expr in array_sizes or []:
        if size_expr is None:
            dims.append(None)
            continue
        try:
            size = eval_const_expr(size_expr, symtab, struct_registry)
        except SemanticError as e:
            raise SemanticError(e.message, node=node)
        if size <= 0:
            raise SemanticError("Array dimension must be positive", node=node)
        dims.append(size)
    return dims


# Value behind @ in a declaration.
def eval_address(expr, symtab, struct_registry=None) -> int:
    """An address has 16 bits."""
    value = eval_const_expr(expr, symtab, struct_registry)
    if value < 0:
        raise SemanticError(f"Fixed variable address cannot be negative: {value}", node=expr)
    if value > 0xFFFF:
        raise SemanticError(f"Address ${value:X} does not fit in 16 bits", node=expr)
    return value


# Dimensions of an array field, empty for other fields.
def _field_dimensions(field_ast, symtab, struct_registry) -> list[int]:
    """Empty for a field that is no array."""
    try:
        return cast(list[int], eval_array_dimensions(field_ast.array_sizes, symtab, field_ast, struct_registry))
    except SemanticError as e:
        raise SemanticError(f"Invalid array size in struct field '{field_ast.name}': {e.message}", node=field_ast)


# Widths of the scalar types in bytes; a pointer has 2, also one to a struct that is defined later or to itself.
_SCALAR_WIDTHS: dict[str, int] = {"BYTE": 1, "WORD": 2, "LONG": 4}


class _TypeNotYet(SemanticError):
    """A field has the type of a struct that is analysed later: compiler_pipeline._analyze_global_decls tries again and reports the
    error of that struct or a circle of structs, never this one (the parser knows only the names of structs, unions and enums)."""


class StructAnalyzer:
    """Analyzes and registers struct and union definitions: the fields of a struct follow each other, those
    of a union all begin at its offset 0.  Enum names are replaced by their base types before
    (compiler_pipeline._enum_types)."""
    def __init__(self, struct_registry: StructRegistry, symtab: SymbolTable | None = None) -> None:
        """symtab: the constants of the array sizes of fields."""
        self.registry: StructRegistry = struct_registry
        self.symtab: SymbolTable | None = symtab

    def analyze(self, struct_def: StructDef) -> None:
        """A field of a struct that is not defined yet fails: _analyze_global_decls tries it again later."""
        kind: str = "union" if struct_def.is_union else "struct"
        fields: list[StructFieldInfo] = []
        size: int = 0
        for field_ast in struct_def.fields:
            base: str = field_ast.type.base.upper()
            nested: StructInfo | None = self.registry.lookup(base)
            if field_ast.type.is_pointer:
                elem_width = 2
            elif base in _SCALAR_WIDTHS:
                elem_width = _SCALAR_WIDTHS[base]
            elif nested is not None:
                elem_width = nested.size
            else:
                raise _TypeNotYet(f"struct '{base}' of a field of {kind} '{struct_def.name}' is not analysed yet", node=field_ast)
            array_sizes = _field_dimensions(field_ast, self.symtab, self.registry)
            offset: int = 0 if struct_def.is_union else size
            fields.append(StructFieldInfo(
                name=field_ast.name.upper(), base_type=base, is_pointer=field_ast.type.is_pointer, offset=offset,
                array_sizes=array_sizes, is_port=field_ast.is_port, port_rd=field_ast.port_rd, port_wr=field_ast.port_wr))
            size = max(size, offset + elem_width * prod(array_sizes))

        # Field offsets must fit in a single byte (LDY #offset)
        if size > 255:
            raise SemanticError(f"{kind.capitalize()} '{struct_def.name}' is {size} bytes - maximum {kind} size is 255 bytes", node=struct_def)
        info = StructInfo(name=struct_def.name.upper(), fields=fields, size=size, is_union=struct_def.is_union,
                          is_port_default=struct_def.is_port, port_rd_default=struct_def.port_rd, port_wr_default=struct_def.port_wr)
        try:
            self.registry.define(info, node=struct_def)
        except SemanticError as e:
            raise SemanticError(f"{kind.capitalize()} definition error: {e.message}", node=struct_def)


class DeclarationAnalyzer:
    """Analyzes variable declarations and populates symbol tables."""
    def __init__(self, symtab: SymbolTable, struct_registry: StructRegistry, func_table, global_symtab=None) -> None:
        """global_symtab: the global table when symtab is that of a routine."""
        self.symtab: SymbolTable = symtab
        self.struct_registry: StructRegistry = struct_registry
        self.func_table = func_table
        self.global_symtab = global_symtab

    def analyze(self, decl: Declaration) -> None:
        """Analyze a declaration and add its symbols to the table."""
        # Check if this is a struct type or a built-in type
        base_name: str = decl.type.base.upper()
        struct_info: StructInfo | None = self.struct_registry.lookup(base_name)
        is_struct: bool = struct_info is not None
        for d in decl.declarators:
            # Build sem_type per declarator: is_pointer lives on each Declarator (C-style).
            sem_type = SemType(
                base=decl.type.base,
                is_pointer=d.is_pointer,
                is_struct=is_struct,
                struct_info=struct_info
            )
            if not is_struct and base_name not in {"BYTE", "WORD", "LONG"}:
                raise SemanticError(f"Unknown type '{decl.type.base}'", node=d)
            self._analyze_declarator(decl, d, sem_type)

    # Check of the initializers of global variables and constants.
    def check_initializers(self, decl: Declaration) -> None:
        """Run after all procedures and functions are registered: an initializer may call them."""
        for d in decl.declarators:
            if d.initializer is not None:
                sym = self.symtab.lookup(d.name)
                self._check_initializer(d, sym.type, sym.array_dims)

    # Check of every value of one initializer (type, array bounds, undefined names, calls ...).
    def _check_initializer(self, d: Declarator, t: SemType, dims: list[int] | None) -> None:
        """A value is stored like the right side of an assignment to its element or field (check_stored_value)."""
        init = d.initializer
        if not isinstance(init, (ExprInit, ListInit)):
            return
        from sema_expr import ExprTypeChecker
        from sema_shared import check_stored_value
        symtab: Any = self.symtab
        if self.global_symtab is not None:
            symtab = ScopedSymbolTable(self.global_symtab)
            symtab.local = self.symtab
        tc = ExprTypeChecker(symtab, self.func_table, self.struct_registry)
        values = [(t, init.expr)] if isinstance(init, ExprInit) else [(st, v) for _, st, v in init_slots(init, t, dims, self.struct_registry)]
        for slot_t, value in values:
            check_stored_value(value, slot_t, symtab, tc.check)

    # Dimensions of an array; the first one is taken from the initializer when it is [].
    def _check_array(self, d: Declarator, t: SemType, dims: list[int | None]) -> list[int]:
        """The initializer has to fit the dimensions exactly, only a string may be shorter."""
        if None in dims[1:]:
            raise SemanticError("Only the size of the first dimension can be left out", node=d)
        init = d.initializer
        if isinstance(init, StringInit) and (t.base.upper() != "BYTE" or t.is_pointer):
            raise SemanticError("String only allowed for byte array", node=init)
        if init is not None and not isinstance(init, (ListInit, StringInit)):
            raise SemanticError("Invalid array initializer", node=d)
        if dims[0] is None:
            if init is None or isinstance(init, StringInit) and len(dims) > 1:     # (a string alone gives only one size, as in C)
                raise SemanticError("Array size required", node=d)
            if isinstance(init, ListInit) and not init.values:
                raise SemanticError("Array initializer must have at least one element", node=init)
            dims = [first_dimension(init, dims, t)] + dims[1:]
        known = cast(list[int], dims)
        if isinstance(init, ListInit):
            init_slots(init, t, known, self.struct_registry, node=cast(list, d.array_sizes)[0] or d)
        elif isinstance(init, StringInit) and len(init.value) + 1 > prod(known):
            raise SemanticError(f"String length {len(init.value)} + 1 = {len(init.value) + 1} exceeds array size {prod(known)}", node=d)
        return known

    # An object ends inside of the address space.
    @staticmethod
    def _check_size(d: Declarator, size: int, address: int | None) -> None:
        """size: in bytes; address: the fixed one or None."""
        if address is not None and address + size > 0x10000:
            raise SemanticError(f"'{d.name}' has {size} bytes at ${address:04X} and ends behind $FFFF", node=d.address)
        if address is None and size > 0xFFFF:
            raise SemanticError(f"Array '{d.name}' has {size} bytes, more than fit into memory", node=d)

    def _analyze_declarator(
        self,
        decl: Declaration,
        d: Declarator,
        sem_type: SemType
        ) -> None:
        """Validate a single declarator and define its symbol."""

        # Validate STATIC modifier
        if decl.is_static:
            # STATIC can only be used on local variables (proc_name must be set)
            if not self.symtab._proc_name:
                raise SemanticError("STATIC modifier can only be used on local variables", node=d)
            
            # STATIC cannot be used on const variables
            if decl.is_const:
                raise SemanticError("STATIC and CONST modifiers cannot be combined", node=d)
            
            # STATIC variables must have an initializer
            if d.initializer is None:
                raise SemanticError("STATIC variable must have an initializer", node=d)

        # Validate VOLATILE modifier: a constant has no storage that could change
        if decl.is_volatile and decl.is_const:
            raise SemanticError("VOLATILE and CONST modifiers cannot be combined", node=d)

        # An instance of a port struct is a port, also without the prefix
        is_port_instance = bool(sem_type.struct_info and sem_type.struct_info.is_port_default) and not d.is_pointer
        if is_port_instance and not decl.is_port:
            if d.address is None:
                raise SemanticError(f"'{d.name}' is a port struct and requires address specification with @", node=d)
            if d.initializer is not None:
                raise SemanticError("PORT variable cannot have initializer", node=d)

        # Validate PORT modifier
        if decl.is_port:
            # PORT is hardware: a global declaration
            if self.symtab._proc_name:
                raise SemanticError("PORT modifier can only be used on global variables", node=d)

            # PORT cannot be combined with CONST
            if decl.is_const:
                raise SemanticError("PORT and CONST modifiers cannot be combined", node=d)
            assert not decl.is_static, "STATIC is only for locals (checked above), PORT only for globals"
            
            # PORT requires an address specification (@)
            if d.address is None:
                raise SemanticError("PORT modifier requires address specification with @", node=d)
            
            # PORT cannot be used on arrays
            if d.array_sizes is not None:
                raise SemanticError("PORT modifier cannot be used on arrays", node=d)
            
            # PORT cannot be used on pointers
            if d.is_pointer:
                raise SemanticError("PORT modifier cannot be used on pointers", node=d)
            
            # PORT cannot have initializers (hardware ports can't be initialized)
            if d.initializer is not None:
                raise SemanticError("PORT variable cannot have initializer", node=d)
        # RD/WR modifiers must be used together with #PORT
        if (decl.port_rd or decl.port_wr) and not decl.is_port:
            raise SemanticError("#RD and #WR modifiers are only valid on PORT declarations", node=d)

        # Validate #ZP / #BSS storage modifiers
        force_zp, force_bss = decl.force_zp, decl.force_bss
        if force_zp and force_bss:
            raise SemanticError("#ZP and #BSS modifiers cannot be combined", node=d)
        if force_zp or force_bss:
            if decl.is_const:
                raise SemanticError("#ZP/#BSS modifiers cannot be used on const variables (consts have no storage)", node=d)
            if d.address is not None:
                raise SemanticError("#ZP/#BSS modifiers cannot be used on fixed-address variables (@ address)", node=d)
            assert not decl.is_port, "PORT has an address (checked above)"
        if force_bss and d.is_pointer and not d.array_sizes:
            raise SemanticError("#BSS modifier cannot be used on pointer scalars (pointer dereference requires zero-page indirect addressing)", node=d)

        # If a global symbol table was provided, create a scoped lookup that includes both
        # local (this.symtab) and global symbols so constants used in array sizes (e.g., NUM_POINTS)
        # can be resolved.
        if self.global_symtab is not None:
            lookup_symtab = ScopedSymbolTable(self.global_symtab)
            lookup_symtab.local = self.symtab
        else:
            lookup_symtab = self.symtab

        array_dims = eval_array_dimensions(d.array_sizes, lookup_symtab, d, self.struct_registry)
        is_array: bool = bool(array_dims)

        address_val = None if d.address is None else eval_address(d.address, lookup_symtab, self.struct_registry)

        # Compute effective port flags considering declaration and struct defaults
        struct_info_local = sem_type.struct_info
        # Effective: declaration-level #PORT or struct-level default (coerce to bool)
        effective_is_port: bool = decl.is_port or bool(struct_info_local and struct_info_local.is_port_default)
        # Declaration flags take precedence; if not specified, fall back to struct defaults
        rd, wr = decl.port_rd, decl.port_wr
        if not (rd or wr) and struct_info_local is not None:
            if struct_info_local.port_rd_default is not None:
                rd = struct_info_local.port_rd_default
            if struct_info_local.port_wr_default is not None:
                wr = struct_info_local.port_wr_default
        # If this is a PORT (by declaration or struct default) and neither RD/WR is true, allow both by default
        if effective_is_port and not (rd or wr):
            rd = wr = True

        init = d.initializer
        constant: int | None = None             # value of a scalar constant
        if decl.is_const:
            if d.address is not None:
                raise SemanticError("CONST cannot have address", node=d)
            if init is None:
                raise SemanticError("CONST must have initializer (expression, list, or string)", node=d)

        if is_array:
            array_dims = self._check_array(d, sem_type, array_dims)
            self._check_size(d, sem_type.width * prod(array_dims), address_val)
        else:
            self._check_size(d, sem_type.width, address_val)
            if isinstance(init, StringInit):
                raise SemanticError("String initializer for scalar", node=d)
            if isinstance(init, ListInit):
                if not sem_type.is_struct or sem_type.is_pointer:
                    raise SemanticError("List initializer for scalar", node=d)
                init_slots(init, sem_type, [], self.struct_registry, node=d)
            elif decl.is_const:                 # (a constant has an initializer, and a string was rejected)
                constant = self._scalar_constant(d, cast(ExprInit, init).expr, sem_type, lookup_symtab)
                init = None                     # only a value, no storage
        # Use effective rd/wr computed earlier
        sym = Symbol(
            name=d.name,
            type=sem_type,
            is_const=decl.is_const,
            const_value=constant,
            is_array=is_array,
            init=init,
            address=address_val,
            # VOLATILE, and every fixed-address / PORT variable: each read and write in the
            # source is performed exactly once (never cached in a register, never removed)
            is_volatile=address_val is not None or decl.is_volatile,
            proc_name=self.symtab._proc_name,
            array_dims=cast(list[int], array_dims) or None,
            is_static=decl.is_static,
            is_port=effective_is_port,
            port_rd=rd,
            port_wr=wr,
            is_keep=decl.keep,
            export=decl.export,
            force_zp=force_zp,
            force_bss=force_bss,
        )
        # Initializers of globals are checked when all functions are known (check_initializers).  As in C a local is known in
        # its own initializer and hides a global of its name there (DECL-13)
        self.symtab.define(sym, node=d)
        if self.global_symtab is not None:
            self._reads_itself(d, sym)
            self._check_initializer(d, sem_type, cast(list[int], array_dims))

    # A local scalar or pointer that its own initializer reads.
    @staticmethod
    def _reads_itself(d: Declarator, sym: Symbol) -> None:
        """It has no value yet (DECL-13); an array or a struct counts as initialized (DECL-12).  The message is the one that the older
        test fail/034 expects (`byte c = a + b + c`)."""
        from ast_walker import initializer_exprs
        from sema_shared import read_names
        if sym.is_array or sym.is_const or sym.address is not None or sym.type.is_struct and not sym.type.is_pointer:
            return
        for value in initializer_exprs(d.initializer):
            for node in read_names(value):
                if node.name.upper() == sym.name.upper():
                    raise SemanticError(f"Undefined variable '{node.name}'", node=node)

    # Value of a scalar constant as it is stored.
    def _scalar_constant(self, d: Declarator, expr: Expr, t: SemType, symtab) -> int:
        """It must fit into its type."""
        try:
            val = eval_const_expr(expr, symtab, self.struct_registry, width=t.width)
        except SemanticError as e:
            raise SemanticError(e.message, node=d)
        return fitting_value(val, t.width, expr)


class EnumAnalyzer:
    """Analyze enum declarations and expand members into const symbols"""
    def __init__(self, symtab: SymbolTable) -> None:
        """Initialize enum analyzer with a target symbol table."""
        self.symtab: SymbolTable = symtab
        # Registry symtab._enums: enum_name -> { 'base': 'BYTE'|'WORD', 'members': { member_name: value, ... }, 'pending': all names }

    def _raise_item_error(self, msg: str, item: EnumItem) -> NoReturn:
        """Raise a SemanticError for an enum item with correct file location."""
        raise SemanticError(msg, node=item)

    def analyze(self, enum_decl: EnumDecl) -> None:
        """Register an enum and its members for qualified access only (EnumName.Member).

        The members are registered one by one, so a value can use the members above it.  After an
        error nothing stays: the enum is analysed again when the constants that it needs are known.  (A
        constant that used the members above the error would break a circle: enum -> constant -> enum.)"""
        key: str = enum_decl.name.upper()
        try:
            self._analyze_members(enum_decl, key)
        except SemanticError:
            self.symtab._enums.pop(key, None)
            raise

    # Values of the members.
    def _analyze_members(self, enum_decl: EnumDecl, key: str) -> None:
        """key: name of the enum in the registry."""
        base: str = enum_decl.base.upper() if enum_decl.base else 'BYTE'
        if base not in ("BYTE", "WORD"):
            raise SemanticError(f"Enum base type '{enum_decl.base}' is not supported", node=enum_decl)
        width: int = 1 if base == "BYTE" else 2
        current = 0
        seen: set[str] = set()
        members: dict[str, int] = {}
        # Enum members are NOT added to the global symbol table — they are only
        # accessible via the qualified syntax EnumName.Member.
        pending: set[str] = {item.name.upper() for item in enum_decl.items}
        self.symtab._enums[key] = {'base': base, 'members': members, 'pending': pending}
        for item in enum_decl.items:
            # Evaluate explicit value if provided
            if item.value is not None:
                try:
                    val = eval_const_expr(item.value, self.symtab, width=width)
                except SemanticError as e:
                    self._raise_item_error(e.message, item)
            else:
                val = current

            # Range check
            stored = stored_value(val, width)
            if stored is None:
                self._raise_item_error(f"Enum value {val} out of range for {base.lower()}", item)
            val = cast(int, stored)

            name: str = item.name.upper()
            if name in seen:
                self._raise_item_error(f"Enum member '{item.name}' duplicated in enum '{enum_decl.name}'", item)

            seen.add(name)
            members[name] = val
            current = val + 1


