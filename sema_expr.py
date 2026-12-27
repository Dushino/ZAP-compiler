# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Type check of expressions: the type, the kind and the constant value of every expression, and its errors."""

from dataclasses import replace
from typing import Any
from ast_nodes import (
    BinaryExpr, BinOp, CallExpr, DerefExpr, Expr, FieldAccess, Identifier, IntLiteral, StringLiteral, StructLiteral, SubscriptExpr,
    UnaryExpr, UnOp,
)
from ast_walker import PURE_BUILTINS
from constants import const_literal, enum_member, subst_const
from constfold import Constant, constant_width, eval_binary, eval_unary, fitting_value, value_in
from errors import NotConstantError, SemanticError, warn_once
from sema_shared import check_address_argument, check_call, check_comparison, check_port, is_array_name, routine_operand
from sema_types import BYTE_VALUE, WORD_VALUE, ExprKind, ExprType
from symbols import BYTE, NUMBERS, Scope, SemType, Symbol

_COMPARISONS = frozenset({BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.GT, BinOp.LE, BinOp.GE})
_LOGICAL = frozenset({BinOp.LAND, BinOp.LOR})
_BITWISE = frozenset({BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT, BinOp.RSHIFT})


# h.ptr[i], pa[k][i]: subscript of a pointer stored in a field or an array element.
def pointer_subscript(expr: SubscriptExpr) -> Expr:
    """The same access written with a dereference: (h.ptr + i)^."""
    pos = {"line": expr.line, "col": expr.col, "filename": expr.filename}
    return DerefExpr(BinaryExpr(expr.array, BinOp.ADD, expr.index, **pos), **pos)


# Type of a constant: the smallest one that holds its value (-128..255 → BYTE).
def _constant_type(value: Constant) -> ExprType:
    """A constant part of an expression counts by its value, not by the types of its operands."""
    return ExprType(NUMBERS[constant_width(value)], ExprKind.VALUE, value)


class ExprTypeChecker:
    """check() for the expressions of one scope."""
    def __init__(self, symtab: Scope, checked: bool = False) -> None:
        """symtab: the global table or the scope of a routine (the code generator exchanges it).  checked: only the types are asked for, of
        expressions that the semantic analysis has accepted; named constants are numbers there, with the type of their value."""
        self.symtab: Scope = symtab
        self._checked: bool = checked
        # Results of check() by id of the expression and of the symbol table, with both objects (their ids stay unique while
        # they are kept here): a long chain a + b + c + … is asked for at every level, which made it quadratic
        self._known: dict[tuple[int, int, bool], tuple[Any, Any, ExprType]] = {}

    def check(self, expr, reading: bool = True) -> ExprType:
        """The type of an expression, with the value of a constant.  reading: False for the target of an assignment and where only
        the type is asked for; #RD / #WR of a port are not checked then."""
        key = (id(expr), id(self.symtab), reading)
        known = self._known.get(key)
        if known is not None:
            return known[2]
        result: ExprType = self._CHECKS[type(expr)](self, expr, reading)
        if result.value is None and result.kind == ExprKind.VALUE:           # named constants, enum members, LOW(K), SIZEOF()
            try:
                result = replace(result, value=const_literal(expr, self.symtab))
            except NotConstantError:
                pass
        self._known[key] = (expr, self.symtab, result)
        return result

    # True for an array field without an index (st.a, p^.a, arr[i].a): as a value it is its address, like the name of an array.
    def is_array_field(self, expr) -> bool:
        """The check of a field gives ADDR only for an array field.  An expression with an error is no array field here:
        the check of its statement reports the error."""
        try:
            return isinstance(expr, FieldAccess) and self.check(expr).kind == ExprKind.ADDR
        except SemanticError:
            return False

    # A number.
    def _number(self, expr: IntLiteral, _reading: bool) -> ExprType:
        """Of any size; where it is used it has to fit."""
        return _constant_type(expr)

    # "text"
    def _string(self, _expr: StringLiteral, _reading: bool) -> ExprType:
        """The address of its characters."""
        return ExprType(BYTE.pointer, ExprKind.ADDR)

    # { … }
    def _struct_literal(self, _expr: StructLiteral, _reading: bool) -> ExprType:
        """The place where it is stored knows its type, see sema_shared.check_stored_value()."""
        return ExprType(SemType("STRUCT_LITERAL"), ExprKind.VALUE)

    # A variable or a constant.
    def _name(self, expr: Identifier, reading: bool) -> ExprType:
        """An array is its address."""
        sym: Symbol = self.symtab.lookup(expr.name, node=expr)
        if sym.is_array or sym.type.is_pointer:
            return ExprType(sym.type.pointer if sym.is_array else sym.type, ExprKind.ADDR)
        if reading:
            check_port(expr, self, write=False)
        return ExprType(sym.type, ExprKind.VALUE)

    # p^
    def _deref(self, expr: DerefExpr, _reading: bool) -> ExprType:
        """The pointer is read, also for a write behind it: a pointer variable, field or element, an array, an address."""
        t: SemType = self.check(expr.pointer).sem_type
        if not t.is_pointer:
            raise SemanticError("Cannot dereference non-pointer", node=expr)
        return ExprType(t.pointee, ExprKind.LVALUE)

    # a[i]
    def _subscript(self, expr: SubscriptExpr, reading: bool) -> ExprType:
        """With dimensions left the result is the address of a row, else an element; indexing a pointer variable or field gives the data
        behind it."""
        array: ExprType = self.check(expr.array, reading)
        if array.sem_type.is_pointer and (array.kind == ExprKind.LVALUE or isinstance(expr.array, CallExpr)):
            self._check_index_type(expr.index)
            return self.check(pointer_subscript(expr), reading)
        if array.kind != ExprKind.ADDR:
            raise SemanticError("Subscript requires array address", node=expr)

        depth, dims, in_field = self._array_shape(expr)
        known: Constant | None = self.check(expr.index).value
        index: IntLiteral | None = value_in(known, 2) if known is not None else None        # (EXPR-5)
        if index is not None and depth < len(dims):         # (nothing is known about the data behind a pointer)
            if index.value < 0:
                raise SemanticError(f"Array index cannot be negative: {index.value}", node=expr.index)
            if index.value >= dims[depth]:
                where: str = "struct field dimension" if in_field else "array dimension"
                raise SemanticError(f"Array index {index.value} is out of bounds for {where} {depth} with size {dims[depth]}", node=expr.index)
        self._check_index_type(expr.index)
        row: bool = depth + 1 < len(dims)
        if reading and not row:
            check_port(expr, self, write=False)
        return array if row else ExprType(array.sem_type.pointee, ExprKind.LVALUE)

    # The array that a chain of indices begins with.
    def _array_shape(self, expr: SubscriptExpr) -> tuple[int, list[int], bool]:
        """(number of indices in front of that of expr, dimensions of the array, it is a field of a struct).
        The base is the name of an array or pointer, or an array field: the parser makes (e)[i] into (e + i)^, and
        f()[i] and the element of a pointer field are pointer elements (pointer_subscript())."""
        depth, base = 0, expr.array
        while isinstance(base, SubscriptExpr):
            depth, base = depth + 1, base.array
        if isinstance(base, Identifier):
            return depth, self.symtab.lookup(base.name).array_dims or [], False
        assert isinstance(base, FieldAccess)
        info = self.check(base.object, reading=False).sem_type.struct_info
        field = info.get_field(base.field) if info is not None else None
        assert field is not None, "the check of the field has found it"
        return depth, field.array_sizes, True

    # An index is a BYTE or a WORD.
    def _check_index_type(self, index: Expr) -> None:
        """A pointer or a struct would be used as its address.  An index is read, also in the target of an assignment."""
        t: ExprType = self.check(index)
        if t.sem_type.is_pointer or t.sem_type.is_struct:
            raise SemanticError(f"Array index must be BYTE or WORD, not a {'pointer' if t.sem_type.is_pointer else 'struct'}", node=index)
        self.check_not_long(index, t, "Array index")

    # An address has 16 bits: a distance in memory (index, offset of a pointer) is never LONG.
    def check_not_long(self, distance: Expr, t: ExprType, what: str) -> None:
        """t: its type.  The value of a constant decides, not the type it was declared with."""
        if (_constant_type(t.constant) if t.constant is not None else t).sem_type.is_long:
            hint: str = f"{t.constant.value} is too large" if t.constant is not None else "use LOWW() for a LONG value"
            raise SemanticError(f"{what} must be BYTE or WORD, {hint}", node=distance)

    # EnumName.Member, s.field, p^.field
    def _field(self, expr: FieldAccess, reading: bool) -> ExprType:
        """The object is not read: the direction of the field decides (PSTRUCT-3)."""
        if member := enum_member(expr, self.symtab):
            return ExprType(member[0].type, ExprKind.VALUE)
        t: ExprType = self.check(expr.object, reading=False)
        if t.sem_type.is_pointer and not is_array_name(expr.object, t, self.symtab):     # (STRUCT-8)
            raise SemanticError("A pointer has no fields: write '^' in front of '.'", node=expr)
        if t.kind == ExprKind.ADDR:
            raise SemanticError("Field access requires struct value or lvalue", node=expr)
        info = t.sem_type.struct_info
        if info is None:
            raise SemanticError(f"'{t.sem_type.base}' is not a defined struct", node=expr)
        field = info.get_field(expr.field)
        if field is None:
            raise SemanticError(f"Struct '{info.name}' has no field '{expr.field}'", node=expr)
        field_t: SemType = self.symtab.top.structs.element_type(field)
        if field.array_sizes:
            return ExprType(field_t.pointer, ExprKind.ADDR)
        if reading:
            check_port(expr, self, write=False)
        return ExprType(field_t, ExprKind.LVALUE)

    # An operator with two operands.
    def _binary(self, expr: BinaryExpr, _reading: bool) -> ExprType:
        """Both operands are read."""
        op: BinOp = expr.op
        left, right = self.check(expr.left).read(), self.check(expr.right).read()
        if left.sem_type.is_struct_value or right.sem_type.is_struct_value:
            return self._struct_comparison(expr, left.sem_type, right.sem_type)
        address: bool = ExprKind.ADDR in (left.kind, right.kind)
        if op in _COMPARISONS:
            if not self._checked:
                check_comparison(left, expr.left, right, expr.right, expr)
        elif op not in _LOGICAL and address:            # (p && q: a pointer is true when it is not 0, as in C)
            if op in _BITWISE:
                raise SemanticError("Bitwise operator requires values", node=expr)
            return self._pointer_arithmetic(expr, left, right)
        if right.constant is not None:
            if op in (BinOp.DIV, BinOp.MOD) and right.constant.value == 0:
                raise SemanticError("Division by zero", node=expr.right)
            if op in (BinOp.LSHIFT, BinOp.RSHIFT) and right.constant.value < 0:
                raise SemanticError("Negative shift count", node=expr)

        operands = ((expr.left, left), (expr.right, right))
        if left.value is not None and right.value is not None:
            return _constant_type(eval_binary(op, left.value, right.value, node=expr))
        for side, t in operands:                        # computed at run time: its operands have at most 32 bits (EXPR-8)
            if t.constant is not None and not t.constant.complement:
                fitting_value(t.constant.value, 4, side)
        if op in _COMPARISONS or op in _LOGICAL:
            return BYTE_VALUE                           # 0 or 1
        return ExprType(NUMBERS[max(constant_width(t.value) if t.value is not None else t.sem_type.width for _, t in operands)], ExprKind.VALUE)

    # s == t, s != t
    def _struct_comparison(self, expr: BinaryExpr, left: SemType, right: SemType) -> ExprType:
        """Two structs of one size; their types can be different."""
        if expr.op not in (BinOp.EQ, BinOp.NE):
            raise SemanticError("Struct values cannot be used in binary expressions", node=expr)
        if not left.is_struct_value or not right.is_struct_value:
            raise SemanticError("Struct comparison requires both operands to be struct values", node=expr)
        if left.width != right.width:
            raise SemanticError(f"Cannot compare structs of different sizes ({left.width} vs {right.width} bytes)", node=expr)
        return BYTE_VALUE

    # p + n, n + p, p - n, p - q
    def _pointer_arithmetic(self, expr: BinaryExpr, left: ExprType, right: ExprType) -> ExprType:
        """At least one operand is an address, the other one can be a number."""
        both: bool = left.kind == right.kind
        if expr.op in (BinOp.ADD, BinOp.SUB):
            for side, t in ((expr.left, left), (expr.right, right)):
                if t.kind == ExprKind.VALUE:
                    self.check_not_long(side, t, "Offset of a pointer")
                    if t.value is not None:
                        value_in(t.value, 2)        # (a division by 0 in it)
        if expr.op == BinOp.ADD:
            if both:
                raise SemanticError("Cannot add two pointers", node=expr)
            return left if left.kind == ExprKind.ADDR else right
        if expr.op != BinOp.SUB or left.kind != ExprKind.ADDR:
            raise SemanticError("Invalid pointer arithmetic", node=expr)
        if not both:
            return left
        if (left.sem_type.base, left.sem_type.to_pointer) != (right.sem_type.base, right.sem_type.to_pointer):      # (every struct has its name)
            raise SemanticError("Cannot subtract pointers of different types", node=expr)
        return WORD_VALUE

    # An operator with one operand.
    def _unary(self, expr: UnaryExpr, _reading: bool) -> ExprType:
        """! gives 0 or 1, ~ and - keep the type."""
        if expr.op == UnOp.ADDROF:
            return self._address(expr)
        t: ExprType = self.check(expr.expr)
        if t.sem_type.is_struct_value:
            raise SemanticError("Struct values cannot be used with an operator", node=expr)
        if expr.op != UnOp.NOT and t.sem_type.is_pointer:
            raise SemanticError(f"Operator '{expr.op.value}' cannot be used with a pointer", node=expr)
        if t.value is not None:
            return _constant_type(eval_unary(expr.op, t.value, node=expr))
        return BYTE_VALUE if expr.op == UnOp.NOT else ExprType(t.sem_type, ExprKind.VALUE)

    # @x
    def _address(self, expr: UnaryExpr) -> ExprType:
        """Of everything in memory: variables, constant arrays and structs, elements, fields, p^; nothing is read there (PORT-5)."""
        place = expr.expr
        routine: str | None = routine_operand(place, self.symtab)
        if routine is not None:
            self.symtab.top.routine(routine, node=expr)         # (the same rules as for a call)
            return WORD_VALUE                                   # code has no element type
        t: ExprType = self.check(place, reading=False)
        if not isinstance(place, (Identifier, SubscriptExpr, FieldAccess, DerefExpr)):
            raise SemanticError("Cannot take address of this expression", node=expr)
        constant: bool = t.constant is not None or isinstance(place, Identifier) and self.symtab.lookup(place.name).is_const
        if constant and not t.sem_type.is_struct_value and not is_array_name(place, t, self.symtab):
            raise SemanticError("A constant has no address (only constant arrays and structs are in memory)", node=expr)
        return ExprType(t.sem_type if is_array_name(place, t, self.symtab) else t.sem_type.pointer, ExprKind.ADDR)

    # f(…)
    def _call(self, expr: CallExpr, _reading: bool) -> ExprType:
        """A returned pointer is an address like a pointer variable: f()^, f() + 1, f()^.field"""
        if expr.name in PURE_BUILTINS:
            return self._builtin(expr)
        result: SemType | None = check_call(expr, self).ret_type
        if result is None:
            raise SemanticError(f"Undefined function '{expr.name}'", node=expr)
        return ExprType(result, ExprKind.ADDR if result.is_pointer else ExprKind.VALUE)

    # LOW(x), HIGH(x), LOWW(x), HIGHW(x), PEEK(address), SIZEOF(type)
    def _builtin(self, expr: CallExpr) -> ExprType:
        """A part of a value, the byte at an address or a size."""
        name: str = expr.name
        if len(expr.args) != 1:
            raise SemanticError(f"{name}() expects exactly one argument", node=expr)
        if name == "SIZEOF":                # (const_literal() checks the argument)
            return WORD_VALUE
        t: ExprType = self.check(expr.args[0])
        if name == "PEEK":
            check_address_argument(expr, self)
        elif name in ("LOWW", "HIGHW"):
            if not t.sem_type.is_long:
                raise SemanticError(f"{name}() requires a LONG argument", node=expr.args[0])
            return WORD_VALUE
        elif t.sem_type.is_struct_value:
            raise SemanticError(f"{name}() argument must be a value, not a struct", node=expr.args[0])
        elif name == "HIGH" and t.sem_type.is_byte and not isinstance(subst_const(expr.args[0], self.symtab), IntLiteral):
            # (the value of a named constant depends on the configuration of the program, not on its logic)
            warn_once(expr, "HIGH() of a BYTE expression is always 0")
        return BYTE_VALUE

    _CHECKS = {IntLiteral: _number, StringLiteral: _string, StructLiteral: _struct_literal, Identifier: _name, DerefExpr: _deref,
               SubscriptExpr: _subscript, FieldAccess: _field, BinaryExpr: _binary, UnaryExpr: _unary, CallExpr: _call}
