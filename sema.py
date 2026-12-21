
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


from errors import SemanticError, NotConstantError
from math import prod
from typing import Any, cast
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
def _const_sizeof(arg, symtab, struct_registry, node) -> int:
    """SIZEOF() in a constant expression."""
    if not isinstance(arg, Identifier):
        raise SemanticError("SIZEOF expects a struct name", node=node)
    if struct_registry is None:
        struct_registry = _from_global_symtab(symtab, 'struct_registry')
    key: str | None = type_key(symtab, arg.name, arg)
    if key and struct_registry is not None and struct_registry.is_defined(key):
        return struct_registry.lookup(key).size
    sym = None
    if symtab is not None:
        try:
            sym = symtab.lookup(arg.name)
        except SemanticError:
            pass
    if sym is None:
        raise SemanticError(f"'{arg.name}' is not a defined struct", node=node)
    if not sym.type.is_struct or not sym.type.struct_info or sym.type.is_pointer or sym.is_array:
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
        value = eval_binary(expr.op, sub(expr.left), sub(expr.right), node=expr, width=width)
        if value is not None:
            return value

    if isinstance(expr, CallExpr):
        name = expr.name.upper()
        if name in {"LOW", "HIGH", "SIZEOF", "LOWW", "HIGHW"}:
            if len(expr.args) != 1 or expr.args[0] is None:
                raise SemanticError(f"{name}() expects exactly one argument", node=expr)
            arg = expr.args[0]
            if name == "SIZEOF":
                return IntLiteral(_const_sizeof(arg, symtab, struct_registry, expr))
            width = natural_width(arg, symtab, struct_registry)                     # (no target)
            value = eval_const_expr(arg, symtab, struct_registry, width) & (1 << 8 * width) - 1  # the bits of a negative number
            shift, mask = {"LOW": (0, 0xFF), "HIGH": (8, 0xFF), "LOWW": (0, 0xFFFF), "HIGHW": (16, 0xFFFF)}[name]
            return IntLiteral((value >> shift) & mask)

    raise NotConstantError("Constant expression required", node=expr)


# Width of an expression without a target, in bytes: that of its widest operand.
def natural_width(expr, symtab=None, struct_registry=None) -> int:
    """A constant part counts by its value (EXPR-8), the bits of a negative result of ~ by those of its operands."""
    try:
        return const_width(const_literal(expr, symtab, struct_registry))
    except (NotConstantError, SemanticError):
        pass
    if isinstance(expr, BinaryExpr):
        return max(natural_width(expr.left, symtab, struct_registry), natural_width(expr.right, symtab, struct_registry))
    if isinstance(expr, UnaryExpr):
        return natural_width(expr.expr, symtab, struct_registry)
    return 1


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


# Dimensions of an array field, None for other fields.
def _field_dimensions(field_ast, symtab, struct_registry) -> list[int] | None:
    """The same for structs and unions."""
    try:
        return cast(list[int], eval_array_dimensions(field_ast.array_sizes, symtab, field_ast, struct_registry)) or None
    except SemanticError as e:
        raise SemanticError(f"Invalid array size in struct field '{field_ast.name}': {e.message}", node=field_ast)


class StructAnalyzer:
    """Analyzes and registers struct definitions"""
    def __init__(self, struct_registry: StructRegistry, enum_symtab: SymbolTable | None = None) -> None:
        """Initialize with a struct registry to populate."""
        self.registry: StructRegistry = struct_registry
        self.enum_symtab: SymbolTable | None = enum_symtab

    def analyze(self, struct_def: StructDef) -> None:
        """Analyze a struct definition and register it"""
        # Calculate field offsets
        fields: list[StructFieldInfo] = []
        current_offset = 0

        for field_ast in struct_def.fields:
            # Get field type
            field_type: str = field_ast.type.base.upper()
            is_pointer: bool = field_ast.type.is_pointer
            field_base_type: str = field_type

            # Get element width (for a single element, not array)
            if field_type == "BYTE":
                elem_width = 1
            elif field_type == "WORD":
                elem_width = 2
            elif field_type == "LONG":
                elem_width = 4
            elif field_type in self.registry._structs:
                # Nested struct type
                nested_struct: StructInfo = self.registry._structs[field_type]
                elem_width: int = nested_struct.size
            elif self.enum_symtab is not None and field_type in getattr(self.enum_symtab, "_enums", {}):
                # Enum field: use enum base type width
                enum_def = self.enum_symtab._enums[field_type]
                enum_base = enum_def.get("base", "BYTE")
                field_base_type = enum_base
                if enum_base == "BYTE":
                    elem_width = 1
                else:
                    elem_width = 2
            elif is_pointer and field_type == struct_def.name.upper():
                # Self-referential struct pointer (or forward-referenced struct)
                # Pointers are always 16-bit (2 bytes)
                elem_width = 2
            elif is_pointer:
                # Forward reference to struct type (will be resolved later or error at use time)
                # For now, assume pointer size (2 bytes)
                elem_width = 2
            else:
                # Unknown non-pointer type
                raise SemanticError(f"Unsupported field type '{field_type}' in struct", node=field_ast)

            if is_pointer and elem_width != 2:
                # Pointers should be 2 bytes
                elem_width = 2

            array_sizes = _field_dimensions(field_ast, self.enum_symtab, self.registry)

            # Calculate total width
            width: int = elem_width
            if array_sizes:
                total_elements = 1
                for size in array_sizes:
                    total_elements *= size
                width = elem_width * total_elements

            # Create field info
            field_info = StructFieldInfo(
                name=field_ast.name.upper(),
                base_type=field_base_type,
                is_pointer=is_pointer,
                offset=current_offset,
                array_sizes=array_sizes,
                is_port=getattr(field_ast, 'is_port', False),
                port_rd=getattr(field_ast, 'port_rd', None),
                port_wr=getattr(field_ast, 'port_wr', None),
            )
            fields.append(field_info)
            current_offset += width

        # Enforce 255-byte limit: field offsets must fit in a single byte (LDY #offset)
        if current_offset > 255:
            raise SemanticError(
                f"Struct '{struct_def.name}' is {current_offset} bytes - maximum struct size is 255 bytes",
                node=struct_def,
            )

        # Create and register struct (with optional port defaults)
        struct_info = StructInfo(
            name=struct_def.name.upper(),
            fields=fields,
            size=current_offset,
            is_port_default=getattr(struct_def, 'is_port', False),
            port_rd_default=getattr(struct_def, 'port_rd', None),
            port_wr_default=getattr(struct_def, 'port_wr', None),
        )

        try:
            # Pass the AST node so the registry can attach accurate source context
            self.registry.define(struct_info, node=struct_def)
        except SemanticError as e:
            # Attach struct definition source location if available
            raise SemanticError(f"Struct definition error: {e.message}", node=struct_def)


class UnionAnalyzer:
    """Analyzes and registers union definitions.
    All fields share offset 0; size = max(field widths).
    """
    def __init__(self, struct_registry: StructRegistry, enum_symtab: SymbolTable | None = None) -> None:
        """Initialize with a shared struct/union registry to populate."""
        self.registry: StructRegistry = struct_registry
        self.enum_symtab: SymbolTable | None = enum_symtab

    def analyze(self, union_def: StructDef) -> None:
        """Analyze a union definition and register it. union_def.is_union must be True."""
        fields: list[StructFieldInfo] = []
        max_size: int = 0

        for field_ast in union_def.fields:
            field_type: str = field_ast.type.base.upper()
            is_pointer: bool = field_ast.type.is_pointer
            field_base_type: str = field_type

            if field_type == "BYTE":
                elem_width = 1
            elif field_type == "WORD":
                elem_width = 2
            elif field_type == "LONG":
                elem_width = 4
            elif field_type in self.registry._structs:
                nested: StructInfo = self.registry._structs[field_type]
                elem_width = nested.size
            elif self.enum_symtab is not None and field_type in getattr(self.enum_symtab, "_enums", {}):
                enum_def = self.enum_symtab._enums[field_type]
                enum_base = enum_def.get("base", "BYTE")
                field_base_type = enum_base
                elem_width = 1 if enum_base == "BYTE" else 2
            elif is_pointer:
                elem_width = 2
            else:
                raise SemanticError(f"Unsupported field type '{field_type}' in union", node=field_ast)

            if is_pointer:
                elem_width = 2

            array_sizes = _field_dimensions(field_ast, self.enum_symtab, self.registry)

            width: int = elem_width
            if array_sizes:
                total_elements = 1
                for s in array_sizes:
                    total_elements *= s
                width = elem_width * total_elements

            field_info = StructFieldInfo(
                name=field_ast.name.upper(),
                base_type=field_base_type,
                is_pointer=is_pointer,
                offset=0,           # all union fields share offset 0
                array_sizes=array_sizes,
                is_port=getattr(field_ast, 'is_port', False),
                port_rd=getattr(field_ast, 'port_rd', None),
                port_wr=getattr(field_ast, 'port_wr', None),
            )
            fields.append(field_info)
            max_size = max(max_size, width)

        if max_size > 255:
            raise SemanticError(
                f"Union '{union_def.name}' is {max_size} bytes - maximum union size is 255 bytes",
                node=union_def,
            )

        union_info = StructInfo(
            name=union_def.name.upper(),
            fields=fields,
            size=max_size,
            is_union=True,
            is_port_default=getattr(union_def, 'is_port', False),
            port_rd_default=getattr(union_def, 'port_rd', None),
            port_wr_default=getattr(union_def, 'port_wr', None),
        )

        try:
            self.registry.define(union_info, node=union_def)
        except SemanticError as e:
            raise SemanticError(f"Union definition error: {e.message}", node=union_def)


class DeclarationAnalyzer:
    """Analyzes variable declarations and populates symbol tables."""
    def __init__(self, symtab: SymbolTable, struct_registry=None, func_table=None, global_symtab=None, debug_info: dict | None = None) -> None:
        """Initialize declaration analyzer with symbol context and debug info."""
        self.symtab: SymbolTable = symtab
        self.struct_registry = struct_registry
        self.func_table = func_table
        self.global_symtab = global_symtab
        self.debug = debug_info or {}

    def analyze(self, decl: Declaration) -> None:
        """Analyze a declaration and add its symbols to the table."""
        # Check if this is a struct type or a built-in type
        base_name: str = decl.type.base.upper()
        is_struct = False
        struct_info = None
        
        if self.struct_registry and self.struct_registry.is_defined(base_name):
            is_struct = True
            struct_info = self.struct_registry.lookup(base_name)
        
        for d in decl.declarators:
            # Build sem_type per declarator: is_pointer lives on each Declarator (C-style).
            sem_type = SemType(
                base=decl.type.base,
                is_pointer=d.is_pointer,
                is_struct=is_struct,
                struct_info=struct_info
            )
            try:
                if not is_struct and base_name not in {"BYTE", "WORD", "LONG"}:
                    raise SemanticError(f"Unknown type '{decl.type.base}'")
                self._analyze_declarator(decl, d, sem_type)
            except SemanticError as e:
                if getattr(e, "filename", None) is None:
                    self._attach_decl_error_context(e, d)
                raise

    # Check of the initializers of global variables and constants.
    def check_initializers(self, decl: Declaration) -> None:
        """Run after all procedures and functions are registered: an initializer may call them."""
        for d in decl.declarators:
            if d.initializer is not None:
                sym = self.symtab.lookup(d.name)
                try:
                    self._check_initializer(d, sym.type, cast(list[int], sym.array_dims or []))
                except SemanticError as e:
                    if getattr(e, "filename", None) is None:
                        self._attach_decl_error_context(e, d)
                    raise

    # Check of every value of one initializer (type, array bounds, undefined names, calls ...).
    def _check_initializer(self, d: Declarator, t: SemType, dims: list[int]) -> None:
        """A value is stored like the right side of an assignment to its element or field."""
        init = d.initializer
        if self.func_table is None or not isinstance(init, (ExprInit, ListInit)):
            return
        from sema_expr import ExprTypeChecker
        from sema_shared import check_stored_value
        symtab: Any = self.symtab
        if self.global_symtab is not None:
            symtab = ScopedSymbolTable(self.global_symtab)
            symtab.local = self.symtab
        tc = ExprTypeChecker(symtab, self.func_table, self.struct_registry)
        slots = [(0, t, init.expr)] if isinstance(init, ExprInit) else init_slots(init, t, dims, cast(StructRegistry, self.struct_registry))
        for _offset, slot_t, value in slots:
            tc.check(value)
            check_stored_value(value, slot_t, symtab, tc.check)

    def _attach_decl_error_context(self, err: SemanticError, d: Declarator) -> None:
        """Attach filename/line/col to errors based on debug maps."""
        debug = self.debug or {}
        proc_name: str = getattr(self.symtab, "_proc_name", "")
        info = None
        if proc_name:
            info = (debug.get("local_decl_src") or {}).get((proc_name, d.name))
        else:
            info = (debug.get("global_decl_src") or {}).get(d.name)
        if not info:
            return

        if len(info) == 3:
            fname, line, _text = info
            col = 1
        else:
            fname, line, col, _text = info

        orig_map = (debug.get("orig_line_map_per_file") or {}).get(fname)
        if orig_map and isinstance(line, int) and 1 <= line <= len(orig_map):
            line = orig_map[line - 1]

        err.filename = fname
        if getattr(err, "line", None) is None:
            err.line = line if isinstance(line, int) and line >= 1 else err.line
        if getattr(err, "col", None) is None:
            err.col = col if isinstance(col, int) and col >= 1 else err.col

        orig_src = (debug.get("orig_source_lines_per_file") or {}).get(fname)
        if orig_src:
            err.source_text = "\n".join(orig_src)

    # Dimensions of an array; the first one is taken from the initializer when it is [].
    def _check_array(self, d: Declarator, t: SemType, dims: list[int | None]) -> list[int]:
        """The initializer has to fit the dimensions exactly, only a string may be shorter."""
        if None in dims[1:]:
            raise SemanticError("Only the size of the first dimension can be left out", node=d)
        init = d.initializer
        if isinstance(init, ListInit):
            if dims[0] is None:
                if not init.values:
                    raise SemanticError("Array initializer must have at least one element", node=init)
                dims = [first_dimension(init, dims, t)] + dims[1:]
            known = cast(list[int], dims)
            init_slots(init, t, known, cast(StructRegistry, self.struct_registry), node=d.array_sizes[0] or d if d.array_sizes else d)
            return known
        if isinstance(init, StringInit):
            if t.base.upper() != "BYTE" or t.is_pointer:
                raise SemanticError("String only allowed for byte array", node=init)
            length = len(init.value) + 1        # the terminating 0
            if dims == [None]:
                return [length]
            if dims[0] is not None and length > prod(cast(list[int], dims)):
                raise SemanticError(f"String length {len(init.value)} + 1 = {length} exceeds array size {prod(cast(list[int], dims))}", node=d)
        elif init is not None:
            raise SemanticError("Invalid array initializer", node=d)
        if dims[0] is None:
            raise SemanticError("Array size required", node=d)
        return cast(list[int], dims)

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
        if decl.is_static or d.is_static:
            # STATIC can only be used on local variables (proc_name must be set)
            if not getattr(self.symtab, '_proc_name', ''):
                raise SemanticError("STATIC modifier can only be used on local variables", node=d)
            
            # STATIC cannot be used on const variables
            if decl.is_const:
                raise SemanticError("STATIC and CONST modifiers cannot be combined", node=d)
            
            # STATIC variables must have an initializer
            if d.initializer is None:
                raise SemanticError("STATIC variable must have an initializer", node=d)

        # Validate VOLATILE modifier: a constant has no storage that could change
        if getattr(decl, 'is_volatile', False) and decl.is_const:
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
            if getattr(self.symtab, '_proc_name', ''):
                raise SemanticError("PORT modifier can only be used on global variables", node=d)

            # PORT cannot be combined with CONST
            if decl.is_const:
                raise SemanticError("PORT and CONST modifiers cannot be combined", node=d)
            
            # PORT cannot be combined with STATIC
            if decl.is_static or d.is_static:
                raise SemanticError("PORT and STATIC modifiers cannot be combined", node=d)
            
            # PORT requires an address specification (@)
            if d.address is None:
                raise SemanticError("PORT modifier requires address specification with @", node=d)
            
            # PORT cannot be used on arrays
            if d.array_size is not None or d.array_sizes is not None:
                raise SemanticError("PORT modifier cannot be used on arrays", node=d)
            
            # PORT cannot be used on pointers
            if d.is_pointer:
                raise SemanticError("PORT modifier cannot be used on pointers", node=d)
            
            # PORT cannot have initializers (hardware ports can't be initialized)
            if d.initializer is not None:
                raise SemanticError("PORT variable cannot have initializer", node=d)
        # RD/WR modifiers must be used together with #PORT
        if (getattr(decl, 'port_rd', False) or getattr(decl, 'port_wr', False)) and not decl.is_port:
            raise SemanticError("#RD and #WR modifiers are only valid on PORT declarations", node=d)

        # Validate #ZP / #BSS storage modifiers
        force_zp: bool = getattr(decl, 'force_zp', False)
        force_bss: bool = getattr(decl, 'force_bss', False)
        if force_zp and force_bss:
            raise SemanticError("#ZP and #BSS modifiers cannot be combined", node=d)
        if force_zp or force_bss:
            if decl.is_const:
                raise SemanticError("#ZP/#BSS modifiers cannot be used on const variables (consts have no storage)", node=d)
            if d.address is not None:
                raise SemanticError("#ZP/#BSS modifiers cannot be used on fixed-address variables (@ address)", node=d)
            if decl.is_port:
                raise SemanticError("#ZP/#BSS modifiers cannot be combined with PORT", node=d)
        d_is_array = d.array_size is not None or bool(d.array_sizes)
        if force_bss and d.is_pointer and not d_is_array:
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
        effective_is_port: bool = bool(getattr(decl, 'is_port', False) or (struct_info_local and bool(getattr(struct_info_local, 'is_port_default', False))))
        # Declaration flags take precedence; if not specified, fall back to struct defaults
        decl_rd_raw = getattr(decl, 'port_rd', None)
        decl_wr_raw = getattr(decl, 'port_wr', None)
        rd: bool = bool(decl_rd_raw) if decl_rd_raw is not None else False
        wr: bool = bool(decl_wr_raw) if decl_wr_raw is not None else False
        if not (decl_rd_raw or decl_wr_raw) and struct_info_local is not None:
            if getattr(struct_info_local, 'port_rd_default', None) is not None:
                rd = bool(struct_info_local.port_rd_default)
            if getattr(struct_info_local, 'port_wr_default', None) is not None:
                wr = bool(struct_info_local.port_wr_default)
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
                init_slots(init, sem_type, [], cast(StructRegistry, self.struct_registry), node=d)
            elif isinstance(init, ExprInit) and decl.is_const:
                constant = self._scalar_constant(d, init.expr, sem_type, lookup_symtab)
                init = None                     # only a value, no storage
        # Initializers of globals are checked when all functions are known (check_initializers)
        if self.global_symtab is not None:
            self._check_initializer(d, sem_type, cast(list[int], array_dims))

        # Use effective rd/wr computed earlier
        sym = Symbol(
            name=d.name,
            type=sem_type,
            is_const=decl.is_const,
            const_value=constant,
            is_array=is_array,
            array_len=array_dims[0] if len(array_dims) == 1 else None,
            init=init,
            address=address_val,
            # VOLATILE, and every fixed-address / PORT variable: each read and write in the
            # source is performed exactly once (never cached in a register, never removed)
            is_volatile=address_val is not None or getattr(decl, 'is_volatile', False),
            proc_name=getattr(self.symtab, '_proc_name', ''),
            array_dims=cast(list[int], array_dims) or None,
            is_static=decl.is_static or d.is_static,
            is_port=effective_is_port,
            port_rd=rd,
            port_wr=wr,
            is_keep=getattr(decl, 'keep', False),
            noexport=getattr(decl, 'noexport', False),
            export=getattr(decl, 'export', False),
            force_zp=getattr(decl, 'force_zp', False),
            force_bss=getattr(decl, 'force_bss', False),
        )


        self.symtab.define(sym, node=d)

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
        # Registry: enum_name -> { 'base': 'BYTE'|'WORD', 'members': { member_name: value, ... }, 'pending': all names }
        if not hasattr(self.symtab, '_enums'):
            self.symtab._enums = {}

    def _raise_item_error(self, msg: str, item: EnumItem) -> None:
        """Raise a SemanticError for an enum item with correct file location."""
        err = SemanticError(msg, line=item.line, col=item.col)
        if item.filename:
            err.filename = item.filename
        raise err

    def analyze(self, enum_decl: EnumDecl) -> None:
        """Register an enum and its members for qualified access only (EnumName.Member).

        The members are registered one by one, so a value can use the members above it.  After an
        error nothing stays: the enum is analysed again when the constants that it needs are known."""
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
            err = SemanticError(f"Enum base type '{enum_decl.base}' is not supported", line=enum_decl.line, col=enum_decl.col)
            if enum_decl.filename:
                err.filename = enum_decl.filename
            raise err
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
                    val = eval_const_expr(item.value, self.symtab, width=1 if base == "BYTE" else 2)
                except SemanticError as e:
                    self._raise_item_error(e.message, item)
                    val = 0  # unreachable; satisfies type checker
            else:
                val = current

            # Range check
            stored = stored_value(val, 1 if base == "BYTE" else 2)
            if stored is None:
                self._raise_item_error(f"Enum value {val} out of range for {base.lower()}", item)
            val = cast(int, stored)

            name: str = item.name.upper()
            if name in seen:
                self._raise_item_error(f"Enum member '{item.name}' duplicated in enum '{enum_decl.name}'", item)

            seen.add(name)
            members[name] = val
            current = val + 1


