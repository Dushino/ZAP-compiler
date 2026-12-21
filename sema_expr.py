
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


from dataclasses import replace
from typing import Any, Literal, cast
from symbols import FuncSymbol, SemType, Symbol, StructInfo, SymbolLookup, SymbolTable, FuncTable, find_enum, type_key
from constfold import const_width, eval_binary, eval_unary, fitting_value, fold_expr, stored_value
from constsubst import subst_const
from errors import NotConstantError, SemanticError, warn_once
from sema import const_literal
from sema_types import ExprKind, ExprType
from sema_shared import routine_operand
from ast_nodes import (
    Expr, IntLiteral, StringLiteral, Identifier, DerefExpr, CallExpr,
    BinaryExpr, UnaryExpr, BinOp, UnOp, SubscriptExpr, FieldAccess, StructLiteral
)


def promote(a: SemType, b: SemType) -> SemType:
    """Promote two scalar types to a common arithmetic type."""
    if a.is_pointer or b.is_pointer:
        return SemType("WORD", False)
    if a.base == "LONG" or b.base == "LONG":
        return SemType("LONG", False)
    if a.base == "WORD" or b.base == "WORD":
        return SemType("WORD", False)
    return SemType("BYTE", False)


# h.ptr[i], pa[k][i]: subscript of a pointer stored in a field or an array element.
def pointer_subscript(expr: SubscriptExpr) -> Expr:
    """The same access written with a dereference: (h.ptr + i)^."""
    pos = {"line": expr.line, "col": expr.col, "filename": expr.filename}
    return DerefExpr(BinaryExpr(expr.array, BinOp.ADD, expr.index, **pos), **pos)


class ExprTypeChecker:
    """Type-checks expressions and computes value categories."""
    def __init__(self, symtab: SymbolLookup, func_table: FuncTable, struct_registry=None) -> None:
        """Initialize with symbol lookup, function table, and struct registry."""
        self.symtab: SymbolLookup = symtab
        self.func_table: FuncTable = func_table
        self.struct_registry = struct_registry
        # Results of check() by id of the expression and of the symbol table, with both objects (their ids stay unique while
        # they are kept here): a long chain a + b + c + … is asked for at every level, which made it quadratic
        self._known: dict[tuple[int, int, bool], tuple[Any, Any, "ExprType"]] = {}

    # Literal, named constant or enum member.
    def _is_constant(self, expr: Expr) -> bool:
        """Such values depend on the configuration of the program, not on its logic."""
        if isinstance(expr, IntLiteral):
            return True
        try:
            if isinstance(expr, Identifier):
                return self.symtab.lookup(expr.name).is_const
            if isinstance(expr, FieldAccess) and isinstance(expr.object, Identifier):
                self.symtab.lookup(expr.object.name)
                return False        # field of a struct variable
        except (KeyError, SemanticError):
            return isinstance(expr, FieldAccess)    # EnumName.Member
        return False

    # Error for a routine hidden in its module (#NOEXPORT).
    def _check_routine_visible(self, name: str, node: Expr) -> None:
        """The same rules as for a call."""
        procs, funcs = cast(tuple, getattr(getattr(self.symtab, "parent", self.symtab), "routines"))
        if procs.defines(name):
            procs.lookup(name, getattr(node, "filename", "") or None, node=node)
        else:
            funcs.lookup(name, node=node)

    # Value of a constant expression.
    def _constant(self, expr: Expr) -> int | None:
        """Numbers, named constants, enum members, SIZEOF() … and arithmetic with them; None for anything else."""
        try:
            return const_literal(expr, self.symtab, self.struct_registry).value
        except NotConstantError:
            return None

    # Type of a constant: the smallest one that holds its value (-128..255 → BYTE).
    @staticmethod
    def _constant_type(value: IntLiteral) -> ExprType:
        """A constant part of an expression counts by its value, not by the types of its operands."""
        return ExprType(SemType({1: "BYTE", 2: "WORD", 4: "LONG"}[const_width(value)], False), ExprKind.VALUE, value)

    def check(self, expr, read_check_enabled: bool = True) -> ExprType:
        """Type-check an expression and return its semantic type info, with the value of a constant."""
        key = (id(expr), id(self.symtab), read_check_enabled)
        known = self._known.get(key)
        if known is not None:
            return known[2]
        result: ExprType = self._check(expr, read_check_enabled)
        if result.constant is None and result.kind == ExprKind.VALUE and isinstance(expr, (Identifier, FieldAccess, CallExpr)):
            try:
                result = replace(result, constant=const_literal(expr, self.symtab, self.struct_registry))
            except NotConstantError:
                pass
        self._known[key] = (expr, self.symtab, result)
        return result

    # Types of two operands, constants by their value.
    def _operands(self, expr: BinaryExpr, lt: ExprType, rt: ExprType) -> tuple[SemType, SemType]:
        """A constant above 32 bits has no type; it is only possible inside of a constant expression."""
        types: list[SemType] = []
        for side, t, other in ((expr.left, lt, rt), (expr.right, rt, lt)):
            if t.constant is not None and other.constant is None and not t.constant.complement and stored_value(t.constant.value, 4) is None:
                fitting_value(t.constant.value, 4, side)
            types.append(self._constant_type(t.constant).sem_type if t.constant is not None else t.sem_type)
        return types[0], types[1]

    # Type of a comparison, && and ||.
    def _truth_type(self, expr: BinaryExpr, lt: ExprType, rt: ExprType) -> ExprType:
        """0 or 1"""
        self._operands(expr, lt, rt)
        return ExprType(SemType("BYTE", False), ExprKind.VALUE)

    # Type of an operation with numbers.
    def _arithmetic_type(self, expr: BinaryExpr, lt: ExprType, rt: ExprType) -> ExprType:
        """The operation itself is computed when both operands are constants."""
        left, right = self._operands(expr, lt, rt)
        if lt.constant is not None and rt.constant is not None:
            value = eval_binary(expr.op, lt.constant, rt.constant, node=expr)
            if value is not None:
                return self._constant_type(value)
            # None: / % >> of a negative number depend on the width of the expression, which is at least that of the operands.
            # The operation is computed at run time, so its operands have at most 32 bits (EXPR-8).
            for side, t in ((expr.left, lt), (expr.right, rt)):
                if t.constant is not None and not t.constant.complement and stored_value(t.constant.value, 4) is None:
                    fitting_value(t.constant.value, 4, side)
        return ExprType(promote(left, right), ExprKind.VALUE)

    # The work of check().
    def _check(self, expr, read_check_enabled: bool) -> ExprType:
        """One expression; its parts are checked with check()."""
        if isinstance(expr, IntLiteral):
            return self._constant_type(expr)

        if isinstance(expr, StringLiteral):
            # String literals evaluate to a pointer to constant byte data
            return ExprType(SemType("BYTE", True), ExprKind.ADDR)

        if isinstance(expr, Identifier):
            sym: Symbol = self.symtab.lookup(expr.name, node=expr)
            if sym.is_array:
                # Array addresses are 16-bit pointers even if they point to BYTE
                # But preserve struct information
                return ExprType(
                    SemType(
                        base=sym.type.base,
                        is_pointer=True,
                        is_struct=sym.type.is_struct,
                        struct_info=sym.type.struct_info
                    ),
                    ExprKind.ADDR
                )

            if sym.type.is_pointer:
                return ExprType(
                    sym.type,        # ← PONECHAT is_pointer = True
                    ExprKind.ADDR
                )

            # This is a read (value) use of the identifier - enforce read permission for ports
            if sym.is_port and not getattr(sym, 'port_rd', False) and read_check_enabled:
                raise SemanticError("Read from write-only port", node=expr)

            return ExprType(sym.type, ExprKind.VALUE)

        if isinstance(expr, DerefExpr):
            base: ExprType = self.check(expr.pointer, read_check_enabled=read_check_enabled)
            if base.kind == ExprKind.LVALUE and base.sem_type.is_pointer:
                base = ExprType(base.sem_type, ExprKind.ADDR)
            if base.kind != ExprKind.ADDR or not base.sem_type.is_pointer:
                raise SemanticError("Cannot dereference non-pointer", node=expr)
            
            # When dereferencing, preserve struct information if the pointed-to type is a struct
            result_type = SemType(
                base=base.sem_type.base,
                is_pointer=False,
                is_struct=base.sem_type.is_struct,
                struct_info=base.sem_type.struct_info
            )
            return ExprType(result_type, ExprKind.LVALUE)

        if isinstance(expr, SubscriptExpr):
            arr_t: ExprType = self.check(expr.array, read_check_enabled=read_check_enabled)
            if arr_t.sem_type.is_pointer and (arr_t.kind == ExprKind.LVALUE or isinstance(expr.array, CallExpr)):
                self._check_index_type(expr.index, read_check_enabled)
                return self.check(pointer_subscript(expr), read_check_enabled=read_check_enabled)
            if arr_t.kind != ExprKind.ADDR:
                raise SemanticError("Subscript requires array address", node=expr)
            
            index: int | None = self._constant(expr.index)
            if index is not None:
                self._check_array_bounds(expr, index)
            self._check_index_type(expr.index, read_check_enabled)
            
            # Check if this is a multi-dimensional array
            # For multi-dimensional arrays, partial subscripting returns ADDR (pointer to next dimension)
            # Only final subscript returns LVALUE (actual element)
            
            # Helper function to count subscript depth and find base array
            def get_subscript_info(sub_expr) -> tuple[str, int, Literal[False]] | tuple[FieldAccess, int, Literal[True]] | tuple[None, int, Literal[False]]:
                """Returns (base_identifier, subscript_depth, base_is_field_access)"""
                depth = 0
                current = sub_expr
                while isinstance(current, SubscriptExpr):
                    depth += 1
                    current: Expr = current.array
                if isinstance(current, Identifier):
                    return current.name, depth, False
                elif isinstance(current, FieldAccess):
                    return current, depth, True
                return None, depth, False
            
            base_info, current_depth, is_field_access = get_subscript_info(expr)
            
            if base_info and not is_field_access:
                # We found a base array identifier - check its dimensions
                if isinstance(base_info, str):
                    try:
                        arr_sym: Symbol = self.symtab.lookup(base_info)
                        if arr_sym.is_array and arr_sym.array_dims and len(arr_sym.array_dims) > current_depth:
                            # More dimensions remain after this subscript - return ADDR
                            elem_type = SemType(
                                base=arr_t.sem_type.base,
                                is_pointer=True,  # Returns a pointer to next dimension
                                is_struct=arr_t.sem_type.is_struct,
                                struct_info=arr_t.sem_type.struct_info
                            )
                            return ExprType(elem_type, ExprKind.ADDR)
                    except (KeyError, AttributeError):
                        pass
            elif base_info and is_field_access:
                # We have a field access as base - check if the field has multiple dimensions
                if isinstance(base_info, FieldAccess):
                    field_access_expr: FieldAccess = base_info
                    # Get the field info from the struct registry
                    if not self.struct_registry:
                        pass  # Will default to LVALUE below
                    else:
                        try:
                            # Check the object type
                            obj_type: ExprType = self.check(field_access_expr.object, read_check_enabled=read_check_enabled)
                            
                            # Get struct info
                            if field_access_expr.is_deref:
                                base_type_name: str = obj_type.sem_type.base
                            else:
                                base_type_name: str = obj_type.sem_type.base
                            
                            struct_info = self.struct_registry.lookup(base_type_name.upper())
                            if struct_info:
                                field_info = struct_info.get_field(field_access_expr.field.upper())
                                if field_info and field_info.array_sizes and len(field_info.array_sizes) > current_depth:
                                    # More dimensions remain after this subscript - return ADDR
                                    elem_type = SemType(
                                        base=arr_t.sem_type.base,
                                        is_pointer=True,  # Returns a pointer to next dimension
                                        is_struct=arr_t.sem_type.is_struct,
                                        struct_info=arr_t.sem_type.struct_info
                                    )
                                    return ExprType(elem_type, ExprKind.ADDR)
                        except (KeyError, AttributeError, SemanticError):
                            pass
            
            # Single-dimensional array or final subscript of multi-dimensional array
            # array element is LVALUE of base type
            # Preserve is_struct, struct_info and whether the element itself is a pointer
            # The element is a pointer only for an ARRAY OF POINTERS (byte ^pa[4]); indexing a
            # pointer variable or field (byte ^p; p[i]) gives the pointed-to value.
            is_ptr_elem = False
            # If we can find the base identifier, consult its symbol to determine element pointerness
            if base_info and not is_field_access and isinstance(base_info, str):
                try:
                    arr_sym: Symbol = self.symtab.lookup(base_info)
                    is_ptr_elem = bool(getattr(arr_sym.type, 'is_pointer', False)) and bool(arr_sym.is_array)
                except (KeyError, AttributeError):
                    is_ptr_elem = False
            elif base_info and is_field_access and isinstance(base_info, FieldAccess):
                # Field access base: consult struct field metadata if available
                if self.struct_registry:
                    try:
                        obj_type: ExprType = self.check(base_info.object, read_check_enabled=read_check_enabled)
                        base_type_name: str = obj_type.sem_type.base
                        struct_info = self.struct_registry.lookup(base_type_name.upper())
                        if struct_info:
                            field_info = struct_info.get_field(base_info.field.upper())
                            if field_info:
                                is_ptr_elem = bool(field_info.is_pointer) and bool(field_info.array_sizes)
                    except (KeyError, AttributeError, SemanticError):
                        is_ptr_elem = False

            elem_type = SemType(
                base=arr_t.sem_type.base,
                is_pointer=is_ptr_elem,
                is_struct=arr_t.sem_type.is_struct,
                struct_info=arr_t.sem_type.struct_info
            )
            return ExprType(elem_type, ExprKind.LVALUE)

        if isinstance(expr, StructLiteral):
            # Struct literals are only valid when the context expects a struct value.
            return ExprType(SemType("STRUCT_LITERAL", False, is_struct=True), ExprKind.VALUE)

        if isinstance(expr, BinaryExpr):
            lt: ExprType = self.check(expr.left)
            rt: ExprType = self.check(expr.right)
            op: BinOp = expr.op

            if (lt.sem_type.is_struct and not lt.sem_type.is_pointer) or (
                rt.sem_type.is_struct and not rt.sem_type.is_pointer
            ):
                # Allow == and != between two struct values of the same size (type need not match)
                if op in {BinOp.EQ, BinOp.NE}:
                    both = (lt.sem_type.is_struct and not lt.sem_type.is_pointer and
                            rt.sem_type.is_struct and not rt.sem_type.is_pointer)
                    if not both:
                        raise SemanticError(
                            "Struct comparison requires both operands to be struct values", node=expr)
                    lt_size = lt.sem_type.struct_info.size if lt.sem_type.struct_info else 0
                    rt_size = rt.sem_type.struct_info.size if rt.sem_type.struct_info else 0
                    if lt_size == 0 or rt_size == 0:
                        raise SemanticError("Cannot determine struct size for comparison", node=expr)
                    if lt_size != rt_size:
                        raise SemanticError(
                            f"Cannot compare structs of different sizes ({lt_size} vs {rt_size} bytes)",
                            node=expr)
                    return ExprType(SemType("BYTE", False), ExprKind.VALUE)
                raise SemanticError("Struct values cannot be used in binary expressions", node=expr)

            # Convert LVALUE to VALUE when used in expression context (reading)
            # LVALUE means "location that can be written to", but when used in
            # an expression, we're reading from it (e.g., ptr^ + 1 or arr[i] + 1).
            # A pointer read from a field or an element is an address like a pointer variable.
            if lt.kind == ExprKind.LVALUE:
                lt = ExprType(lt.sem_type, ExprKind.ADDR if lt.sem_type.is_pointer else ExprKind.VALUE)
            if rt.kind == ExprKind.LVALUE:
                rt = ExprType(rt.sem_type, ExprKind.ADDR if rt.sem_type.is_pointer else ExprKind.VALUE)

            # aritmetika
            if op in {
                BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.DIV, BinOp.MOD
            }:
                if op in {BinOp.DIV, BinOp.MOD} and rt.constant is not None and rt.constant.value == 0:
                    raise SemanticError("Division by zero", node=expr.right)
                
                if lt.kind == ExprKind.ADDR or rt.kind == ExprKind.ADDR:
                    for side, t in ((expr.left, lt), (expr.right, rt)):
                        if t.kind == ExprKind.VALUE and op in {BinOp.ADD, BinOp.SUB}:
                            self._check_not_long(side, t, "Offset of a pointer")
                    if op == BinOp.ADD:
                        if lt.kind == ExprKind.ADDR and rt.kind == ExprKind.VALUE:
                            return ExprType(lt.sem_type, ExprKind.ADDR)
                        if lt.kind == ExprKind.VALUE and rt.kind == ExprKind.ADDR:
                            return ExprType(rt.sem_type, ExprKind.ADDR)
                        raise SemanticError("Cannot add two pointers", node=expr)

                    if op == BinOp.SUB:
                        if lt.kind == ExprKind.ADDR and rt.kind == ExprKind.VALUE:
                            return ExprType(lt.sem_type, ExprKind.ADDR)
                        if lt.kind == ExprKind.ADDR and rt.kind == ExprKind.ADDR:
                            if lt.sem_type.base != rt.sem_type.base or lt.sem_type.is_struct != rt.sem_type.is_struct:
                                raise SemanticError("Cannot subtract pointers of different types", node=expr)
                            return ExprType(SemType("WORD", False), ExprKind.VALUE)
                        raise SemanticError("Invalid pointer arithmetic", node=expr)

                    raise SemanticError("Invalid pointer arithmetic", node=expr)

                return self._arithmetic_type(expr, lt, rt)

            # relational
            if op in {
                BinOp.EQ, BinOp.NE,
                BinOp.LT, BinOp.GT, BinOp.LE, BinOp.GE
            }:
                if isinstance(expr.left, StringLiteral) or isinstance(expr.right, StringLiteral):
                    raise SemanticError("A string cannot be compared, it is the address of its text (one character is 'A')", node=expr)

                is_lt_ptr = lt.sem_type.is_pointer or lt.kind == ExprKind.ADDR
                is_rt_ptr = rt.sem_type.is_pointer or rt.kind == ExprKind.ADDR

                if is_lt_ptr or is_rt_ptr:
                    if not (is_lt_ptr and is_rt_ptr):
                        # One side is pointer, other is not.
                        non_ptr_type = rt.sem_type if is_lt_ptr else lt.sem_type
                        non_ptr_node = expr.right if is_lt_ptr else expr.left
                        # Allow WORD values (pointer-sized, e.g. ptr == NULL where const word NULL = 0)
                        _is_word = (non_ptr_type.base == "WORD" and
                                    not non_ptr_type.is_pointer and not non_ptr_type.is_struct)
                        # Allow literal zero for null checks (e.g. ptr == 0)
                        _is_zero = isinstance(non_ptr_node, IntLiteral) and non_ptr_node.value == 0
                        if not (_is_word or _is_zero):
                            raise SemanticError("Invalid pointer comparison", node=expr)
                    return ExprType(SemType("BYTE", False), ExprKind.VALUE)

                return self._arithmetic_type(expr, lt, rt) if lt.constant and rt.constant else self._truth_type(expr, lt, rt)

            # logical
            if op in {BinOp.LAND, BinOp.LOR}:
                # a pointer is true when it is not 0, as in C
                return self._arithmetic_type(expr, lt, rt) if lt.constant and rt.constant else self._truth_type(expr, lt, rt)

            # bitwise
            if op in {BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT, BinOp.RSHIFT}:
                if lt.kind != ExprKind.VALUE or rt.kind != ExprKind.VALUE:
                    raise SemanticError("Bitwise operator requires values", node=expr)
                if op in {BinOp.LSHIFT, BinOp.RSHIFT} and rt.constant is not None and rt.constant.value < 0:
                    raise SemanticError("Negative shift count", node=expr)
                return self._arithmetic_type(expr, lt, rt)

        # unary operators
        if isinstance(expr, UnaryExpr):
            # Handle address-of operator (@)
            if expr.op == UnOp.ADDROF:
                routine: str | None = routine_operand(expr.expr, self.symtab)
                if routine is not None:
                    self._check_routine_visible(routine, expr)
                    return ExprType(SemType("WORD", False), ExprKind.VALUE)     # code has no element type
                # everything else that can be addressed is in memory: variables, elements, fields, p^
                operand_t: ExprType = self.check(expr.expr)
                in_memory = operand_t.sem_type.is_struct and not operand_t.sem_type.is_pointer     # a const struct
                if self._is_constant(expr.expr) and operand_t.kind == ExprKind.VALUE and not isinstance(expr.expr, IntLiteral) and not in_memory:
                    raise SemanticError("A constant has no address (only constant arrays and structs are in memory)", node=expr)
                if not isinstance(expr.expr, (Identifier, SubscriptExpr, FieldAccess, DerefExpr)):
                    raise SemanticError("Cannot take address of this expression", node=expr)
                
                # Address-of always returns WORD pointer to the operand's type
                base_type: str = operand_t.sem_type.base
                is_struct: bool = operand_t.sem_type.is_struct
                struct_info: StructInfo | None = operand_t.sem_type.struct_info
                
                return ExprType(
                    SemType(base=base_type, is_pointer=True, is_struct=is_struct, struct_info=struct_info),
                    ExprKind.ADDR
                )
            
            t: ExprType = self.check(expr.expr)
            if t.sem_type.is_struct and not t.sem_type.is_pointer:
                raise SemanticError("Struct values cannot be used with an operator", node=expr)
            # Convert LVALUE to VALUE when reading (e.g., !ptr^ or -ptr^ or ~ptr^)
            if t.kind == ExprKind.LVALUE:
                t = ExprType(t.sem_type, ExprKind.VALUE)
            if t.kind != ExprKind.VALUE and t.kind != ExprKind.ADDR:
                raise SemanticError("Unary operator requires value", node=expr)
            
            if expr.op in {UnOp.BNOT, UnOp.NEG} and t.sem_type.is_pointer:
                raise SemanticError(f"Operator '{expr.op.value}' cannot be used with a pointer", node=expr)
            if t.constant is not None:
                return self._constant_type(eval_unary(expr.op, t.constant, node=expr))
            # For bitwise NOT (~) and arithmetic negation (-), preserve the operand type
            if expr.op in {UnOp.BNOT, UnOp.NEG}:
                return ExprType(t.sem_type, ExprKind.VALUE)

            # For logical NOT (!), return BYTE
            return ExprType(SemType("BYTE", False), ExprKind.VALUE)

        # funkce
        if isinstance(expr, CallExpr):
            name_upper = expr.name.upper()
            if name_upper == "PEEK":
                if len(expr.args) != 1 or expr.args[0] is None:
                    raise SemanticError("PEEK() expects exactly one argument", node=expr)
                # Type-check the address argument (must be BYTE or WORD, not LONG)
                addr_t = self.check(expr.args[0], read_check_enabled=read_check_enabled)
                if addr_t.sem_type.is_struct and not addr_t.sem_type.is_pointer:
                    raise SemanticError("PEEK() address must be a value, not a struct", node=expr.args[0])
                if addr_t.sem_type.base.upper() == "LONG" and not addr_t.sem_type.is_pointer:
                    raise SemanticError(
                        "PEEK() address must be BYTE or WORD, use LOWW() or HIGHW() for LONG values",
                        node=expr)
                return ExprType(SemType("BYTE", False), ExprKind.VALUE)

            if name_upper in {"LOW", "HIGH", "SIZEOF", "LOWW", "HIGHW"}:
                if len(expr.args) != 1 or expr.args[0] is None:
                    raise SemanticError(f"{name_upper}() expects exactly one argument", node=expr)

                arg = expr.args[0]

                if name_upper == "SIZEOF":
                    if not isinstance(arg, Identifier):
                        raise SemanticError("SIZEOF expects a struct name", node=expr)
                    if not self.struct_registry:
                        raise SemanticError("Struct registry not available", node=expr)
                    key: str | None = type_key(self.symtab, arg.name, arg)
                    if key and self.struct_registry.is_defined(key):
                        return ExprType(SemType("WORD", False), ExprKind.VALUE)
                    # Allow sizeof on a struct-typed variable as a convenience
                    try:
                        sym = self.symtab.lookup(arg.name, node=arg)
                    except SemanticError:
                        raise SemanticError(f"'{arg.name}' is not a defined struct", node=arg)
                    if not sym.type.is_struct or not sym.type.struct_info or sym.type.is_pointer or sym.is_array:
                        raise SemanticError("SIZEOF expects a struct type", node=expr)
                    return ExprType(SemType("WORD", False), ExprKind.VALUE)

                # LOWW / HIGHW — return low/high WORD of a LONG
                if name_upper in {"LOWW", "HIGHW"}:
                    arg_t: ExprType = self.check(arg, read_check_enabled=read_check_enabled)
                    if arg_t.sem_type.base.upper() != "LONG" or arg_t.sem_type.is_pointer:
                        raise SemanticError(f"{name_upper}() requires a LONG argument", node=expr)
                    return ExprType(SemType("WORD", False), ExprKind.VALUE)

                # LOW/HIGH — return one byte of a scalar/pointer value
                arg_t = self.check(arg, read_check_enabled=read_check_enabled)
                if arg_t.sem_type.is_struct and not arg_t.sem_type.is_pointer:
                    raise SemanticError("LOW/HIGH not supported for struct values", node=expr)
                if name_upper == "HIGH" and arg_t.sem_type.width == 1 and not self._is_constant(arg):
                    warn_once(expr, "HIGH() of a BYTE expression is always 0")
                return ExprType(SemType("BYTE", False), ExprKind.VALUE)

            fs: FuncSymbol = self.func_table.lookup(expr.name, node=expr)
            # Allow arguments from required_params to param_count
            if len(expr.args) < fs.required_params or len(expr.args) > fs.param_count:
                _n, _g = fs.param_count, len(expr.args)
                raise SemanticError(f"Function '{expr.name}' expects {_n} parameter{'s' if _n != 1 else ''}, but {_g} {'were' if _g != 1 else 'was'} provided", node=expr)
            # Validate argument widths against parameter types
            if fs.param_types:
                from sema_shared import validate_call_arg_widths
                validate_call_arg_widths(self, expr, fs.param_types, fs.name)
            # A returned pointer is an address like a pointer variable: f()^, f() + 1, f()^.field
            return ExprType(fs.ret_type, ExprKind.ADDR if fs.ret_type.is_pointer else ExprKind.VALUE)

        # struct field access: obj.field or ptr^.field
        if isinstance(expr, FieldAccess):
            # First, check for qualified enum access: EnumName.Member
            if isinstance(expr.object, Identifier):
                enum_def = find_enum(self.symtab, expr.object.name, expr.object)
                if enum_def:
                    if expr.field.upper() not in enum_def['members']:
                        raise SemanticError(f"Enum '{expr.object.name}' has no member '{expr.field}'", node=expr)
                    # Return value with enum base type
                    return ExprType(SemType(enum_def['base'], False), ExprKind.VALUE)

            if not self.struct_registry:
                raise SemanticError("Struct registry not available", node=expr)
            
            # Check the object type
            obj_type: ExprType = self.check(expr.object, read_check_enabled=read_check_enabled)
            
            # For deref field access (ptr^.field), object is a DerefExpr which is LVALUE of struct type
            # For direct field access (obj.field), object can be LVALUE or VALUE of struct type
            if obj_type.kind not in (ExprKind.VALUE, ExprKind.LVALUE):
                raise SemanticError("Field access requires struct value or lvalue", node=expr)
            
            base_type_name: str = obj_type.sem_type.base
            
            # Look up struct definition
            struct_info = self.struct_registry.lookup(base_type_name.upper())
            if not struct_info:
                raise SemanticError(f"'{base_type_name}' is not a defined struct", node=expr)
            
            # Look up field
            field_info = struct_info.get_field(expr.field.upper())
            if not field_info:
                raise SemanticError(f"Struct '{base_type_name}' has no field '{expr.field}'", node=expr)
            
            # Create field type, preserving struct information if the field is a struct
            field_sem_type = SemType(field_info.base_type, field_info.is_pointer)
            
            # If field is a nested struct, look it up and create SemType with struct_info
            if field_info.base_type.upper() in self.struct_registry._structs:
                nested_struct = self.struct_registry.lookup(field_info.base_type.upper())
                field_sem_type = SemType(field_info.base_type, field_info.is_pointer, 
                                        is_struct=True, struct_info=nested_struct)
            
            # If field is an array, return ADDR (pointer to array), not LVALUE
            if field_info.array_sizes:
                # Address-of an array field - still treat as ADDR; no read permission check here
                return ExprType(field_sem_type, ExprKind.ADDR)

            # Enforce read permission for port-mapped struct variables' fields when possible
            base_sym = None
            try:
                # obj.field where obj is Identifier
                if isinstance(expr.object, Identifier):
                    base_sym = self.symtab.lookup(expr.object.name)
                # ptr^.field where ptr is Identifier pointing to struct variable
                elif expr.is_deref and isinstance(expr.object, DerefExpr) and isinstance(expr.object.pointer, Identifier):
                    base_sym = self.symtab.lookup(expr.object.pointer.name)
            except (AttributeError, KeyError):
                base_sym = None

            if base_sym is not None and getattr(base_sym, 'is_port', False) and read_check_enabled:
                # Field-level override: if any field-level modifier is present, treat unspecified as False
                if field_info.port_rd is not None or field_info.port_wr is not None:
                    allowed = bool(field_info.port_rd)
                else:
                    # Fall back to symbol-level flags (already resolved with declaration/struct defaults)
                    allowed = getattr(base_sym, 'port_rd', False)
                if not allowed:
                        raise SemanticError("Read from write-only port", node=expr)

            return ExprType(field_sem_type, ExprKind.LVALUE)

        # chyba
        raise SemanticError(f"Unsupported expression type: {type(expr).__name__}", node=expr)

    # An index is a BYTE or a WORD.
    def _check_index_type(self, index: Expr, read_check_enabled: bool) -> None:
        """A pointer or a struct would be used as its address."""
        t: ExprType = self.check(index, read_check_enabled=read_check_enabled)
        if t.sem_type.is_pointer or t.sem_type.is_struct:
            raise SemanticError(f"Array index must be BYTE or WORD, not a {'pointer' if t.sem_type.is_pointer else 'struct'}", node=index)
        self._check_not_long(index, t, "Array index")

    # An address has 16 bits: a distance in memory (index, offset of a pointer) is never LONG.
    def _check_not_long(self, distance: Expr, t: ExprType, what: str) -> None:
        """t: its type.  The value of a constant decides, not the type it was declared with."""
        if (self._constant_type(t.constant) if t.constant is not None else t).sem_type.base == "LONG":
            hint: str = f"{t.constant.value} is too large" if t.constant is not None else "use LOWW() for a LONG value"
            raise SemanticError(f"{what} must be BYTE or WORD, {hint}", node=distance)

    # Constant index within the dimension it belongs to.
    def _check_array_bounds(self, subscript_expr: SubscriptExpr, index_value: int) -> None:
        """Check if a constant array index is within bounds.
        
        For multi-dimensional arrays, finds the base array and checks the index
        against the appropriate dimension based on subscript depth.
        """
        # Helper to get base array info and subscript depth
        def get_subscript_info(sub_expr) -> tuple[str, int, Literal[False], None] | tuple[None, int, Literal[True], FieldAccess] | tuple[None, int, Literal[False], None]:
            """Returns (base_identifier, subscript_depth, is_field_access, base_field_access)"""
            depth = 0
            current = sub_expr
            while isinstance(current, SubscriptExpr):
                depth += 1
                current: Expr = current.array
            if isinstance(current, Identifier):
                return current.name, depth, False, None
            elif isinstance(current, FieldAccess):
                return None, depth, True, current
            return None, depth, False, None
        
        base_name, depth, is_field_access, field_access_expr = get_subscript_info(subscript_expr)
        
        # Check negative indices
        if index_value < 0:
            raise SemanticError(f"Array index cannot be negative: {index_value}", node=subscript_expr.index)
        
        # For regular array identifiers
        if base_name and not is_field_access:
            try:
                arr_sym: Symbol = self.symtab.lookup(base_name)
                if arr_sym.is_array:
                    # Get the dimension to check based on subscript depth
                    # depth=1 means first subscript, check first dimension
                    dim_index: int = depth - 1
                    
                    if arr_sym.array_dims and dim_index < len(arr_sym.array_dims):
                        max_size: int = arr_sym.array_dims[dim_index]
                        if max_size is not None and index_value >= max_size:
                            raise SemanticError(f"Array index {index_value} is out of bounds for array dimension {dim_index} with size {max_size}", node=subscript_expr.index)
            except (KeyError, AttributeError):
                # Symbol not found, skip bounds check (error will be caught elsewhere)
                pass
        
        # For field access (struct field arrays)
        elif is_field_access and field_access_expr:
            try:
                obj_type: ExprType = self.check(field_access_expr.object)
                
                # Get struct info
                if field_access_expr.is_deref:
                    base_type_name: str = obj_type.sem_type.base
                else:
                    base_type_name: str = obj_type.sem_type.base
                
                if self.struct_registry:
                    struct_info = self.struct_registry.lookup(base_type_name.upper())
                    if struct_info:
                        field_info = struct_info.get_field(field_access_expr.field.upper())
                        if field_info and field_info.array_sizes:
                            dim_index: int = depth - 1
                            if dim_index < len(field_info.array_sizes):
                                max_size = field_info.array_sizes[dim_index]
                                if max_size is not None and index_value >= max_size:
                                    raise SemanticError(f"Array index {index_value} is out of bounds for struct field dimension {dim_index} with size {max_size}", node=subscript_expr.index)
            except (KeyError, AttributeError, SemanticError) as e:
                # Re-raise SemanticError, skip others
                if isinstance(e, SemanticError):
                    raise
                pass

