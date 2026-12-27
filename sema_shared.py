# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Checks that several parts of the semantic analysis share: values for their places, targets of assignments, arguments of calls,
labels of SWITCH and bounds of FOR.

tc is always the ExprTypeChecker of the scope.  An error without a place (node) gets that of its statement (sema_routine.py)."""

from ast_nodes import (
    AssignStmt, BinaryExpr, BinOp, BreakStmt, CallExpr, DerefExpr, FieldAccess, ForStmt, Identifier, IfStmt, IntLiteral, ListInit,
    ReturnStmt, StringLiteral, StructLiteral, SubscriptExpr, UnaryExpr, UnOp,
)
from ast_walker import stmt_bodies, transform_tree
from constants import const_literal, eval_const_expr
from constfold import const_value, fitting_value, stored_value
from dataclasses import fields, replace
from errors import NotConstantError, SemanticError, warn_once
from initializers import init_slots
from sema_types import ExprKind, ExprType
from symbols import BYTE, NUMBERS, RoutineSymbol, Scope, SemType, StructFieldInfo, StructInfo, Symbol
from typing import Any, Iterator, cast


# ---- Names -------------------------------------------------------------------------------------

# Name of the procedure or function in `@name`; None for anything else.
def routine_operand(operand, symtab: Scope) -> str | None:
    """A variable or constant of this name has priority (a local one can hide the routine)."""
    if not isinstance(operand, Identifier) or operand.name not in symtab.top.routines or operand.name in symtab.local:
        return None
    return operand.name


# The names whose values an expression reads.
def read_names(expr) -> Iterator[Identifier]:
    """Identifiers; not behind `@`, and not a name in front of a field: a struct variable (initialized, DECL-12) or an enum
    (E.MEMBER reads nothing).  The values of struct literals are read."""
    if isinstance(expr, Identifier):
        yield expr
    elif isinstance(expr, UnaryExpr):
        if expr.op != UnOp.ADDROF:                      # (@var does not read the value)
            yield from read_names(expr.expr)
    elif isinstance(expr, BinaryExpr):
        yield from read_names(expr.left)
        yield from read_names(expr.right)
    elif isinstance(expr, SubscriptExpr):               # (the base address of an array is always valid, a pointer variable is read)
        yield from read_names(expr.array)
        yield from read_names(expr.index)
    elif isinstance(expr, FieldAccess):                 # (p^.field has a DerefExpr there)
        if not isinstance(expr.object, Identifier):
            yield from read_names(expr.object)
    elif isinstance(expr, DerefExpr):
        yield from read_names(expr.pointer)
    elif isinstance(expr, CallExpr):
        if expr.name != "SIZEOF":
            for a in expr.args:
                yield from read_names(a)                # (None: a skipped argument)
    elif isinstance(expr, (StructLiteral, ListInit)):
        for v in expr.values:
            yield from read_names(v)


# The names of array fields used as values become their addresses: st.a → @st.a, as the name of an array (ARR-16).
def array_field_addresses(node, tc):
    """node: statements, a declaration or an expression; tc: type checker of its scope.  Not behind @, in front of an index,
    as the object of a field and as the target of an assignment.  Unchanged parts stay the same objects."""
    def address(e):
        """@e for an array field, else e."""
        return UnaryExpr(UnOp.ADDROF, e, line=e.line, col=e.col, filename=e.filename) if tc.is_array_field(e) else e

    def rewrite(n):
        """The node with its array fields in value places replaced, or None."""
        if isinstance(n, UnaryExpr) and n.op == UnOp.ADDROF:
            return None
        changes = {}
        for f in fields(n):
            if (isinstance(n, SubscriptExpr) and f.name == "array" or isinstance(n, FieldAccess) and f.name == "object"
                    or isinstance(n, AssignStmt) and f.name == "lhs"):
                continue
            value = getattr(n, f.name)
            if isinstance(value, list):
                items = [address(v) for v in value]
                if any(a is not b for a, b in zip(items, value)):
                    changes[f.name] = items
            elif (one := address(value)) is not value:
                changes[f.name] = one
        return replace(n, **changes) if changes else None

    return transform_tree(node, rewrite)


# ---- Kinds of values ---------------------------------------------------------------------------

# True for the name of an array (array variable, array field, row of a multidimensional array).
def is_array_name(expr, t: ExprType, symtab: Scope) -> bool:
    """t: its type.  Such an expression is an address, but not the value of a pointer variable."""
    if t.kind != ExprKind.ADDR:
        return False
    return symtab.lookup(expr.name).is_array if isinstance(expr, Identifier) else isinstance(expr, (SubscriptExpr, FieldAccess))


# Whether two values can be compared when one of them is an address (PTR-10).
def check_comparison(left: ExprType, left_node, right: ExprType, right_node, node) -> None:
    """An address (pointer, array, array field: kind ADDR) is compared with an address, a WORD or the number 0, a string with nothing;
    also the variable of a FOR loop with its bound.  left, right: of the values that are read.  node: place of the message."""
    if isinstance(left_node, StringLiteral) or isinstance(right_node, StringLiteral):
        raise SemanticError("A string cannot be compared, it is the address of its text (one character is 'A')", node=node)
    if ExprKind.ADDR in (left.kind, right.kind):
        other, other_node = (right, right_node) if left.kind == ExprKind.ADDR else (left, left_node)
        if other.kind != ExprKind.ADDR and other.sem_type.base != "WORD" and not (isinstance(other_node, IntLiteral) and other_node.value == 0):
            raise SemanticError("Invalid pointer comparison", node=node)


# Is the expression computed from the address of a routine?
def _is_routine_address(expr, symtab: Scope) -> bool:
    """Its type is WORD, not a pointer (ADDR-5), but it stays an address (TYPE-9), whatever is computed with it: as in C,
    a function address has no arithmetic but + and -.  Its bytes are taken with low() / high() / loww() / highw(); a comparison
    gives a truth value."""
    if isinstance(expr, BinaryExpr):
        return expr.op not in _TRUTH_OPERATORS and (_is_routine_address(expr.left, symtab) or _is_routine_address(expr.right, symtab))
    if isinstance(expr, UnaryExpr) and expr.op in (UnOp.NEG, UnOp.BNOT):
        return _is_routine_address(expr.expr, symtab)       # (!x is a truth value)
    return isinstance(expr, UnaryExpr) and routine_operand(expr.expr, symtab) is not None


_TRUTH_OPERATORS = frozenset({BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.GT, BinOp.LE, BinOp.GE, BinOp.LAND, BinOp.LOR})


# Name of a type in a message.
def _shown_type(t: SemType) -> str:
    """BYTE, BYTE ^, struct 'POINT', struct 'POINT' ^: the ^ of a pointer as in `byte ^p`"""
    if t.base == "STRUCT_LITERAL":
        return "a list { … }"
    name = f"struct '{t.base}'" if t.is_struct else t.base
    return name + " ^" if t.is_pointer else name


# ---- Values for their places -------------------------------------------------------------------

# A number or a pointer is needed, not a struct.
def check_is_value(t: SemType, expr, what: str) -> None:
    """t: type of the expression; what: beginning of the message."""
    if t.is_struct_value:
        raise SemanticError(f"{what} must be a value, not a struct", node=expr)


# Check of a value that is stored in a place of type t: assignment, argument, result, initializer.
def check_stored_value(value, t: SemType, tc, where: str = "") -> bool:
    """A struct is stored only in a struct of the same type, a constant has to fit into the place, an address does not fit
    into a BYTE, a struct literal { … } has the form of an initializer of its type.  Other numbers are cut to the width of the
    place; callers that do not allow it check that themselves.  Returns True for a constant.
    where: beginning of the messages ("Argument 1 of 'F': ")."""
    if t.is_struct_value and isinstance(value, StructLiteral):
        for _offset, slot_t, expr in init_slots(value.initializer, t, [], tc.symtab.top.structs):
            check_stored_value(expr, slot_t, tc)
        return False
    value_t: SemType = tc.check(value).sem_type             # (the rules of the operators hold for a constant, too: LOWW(7) is an error)
    if t.is_struct_value or value_t.is_struct_value:
        if (t.base, t.is_pointer) != (value_t.base, value_t.is_pointer):
            raise SemanticError(f"{where or 'Type mismatch: '}expected {_shown_type(t)}, got {_shown_type(value_t)}", node=value)
        return False
    try:
        # (in the width of the expression, as the code computes it: the wider of the place and the value, CONST-13)
        fitting_value(eval_const_expr(value, tc.symtab, max(t.width, value_t.width)), t.width, value, where)
        return True
    except NotConstantError:
        pass
    if t.width == 1:
        if isinstance(value, StringLiteral):
            raise SemanticError(f"{where}{'a' if where else 'A'} string is an address, it does not fit into a BYTE (one character is 'A')", node=value)
        if value_t.is_pointer or _is_routine_address(value, tc.symtab):
            raise SemanticError(f"{where}{'an' if where else 'An'} address does not fit into a BYTE, use LOW() or HIGH()", node=value)
    return False


# How a value is cut: (bytes of the place, bytes of the value) → hint in a message.
_PARTS_HINT: dict[tuple[int, int], str] = {
    (1, 2): "use LOW() or HIGH()", (1, 4): "use LOW()/HIGH()/LOWW()/HIGHW()", (2, 4): "use LOWW() or HIGHW()"}


# A value that is passed to a parameter (argument or default value).
def check_param_value(value, t: SemType, tc, what: str) -> None:
    """Other than in an assignment it must not be wider than the parameter (CALL-6), unless it is a constant that fits.  A pointer
    parameter has 16 bits like a WORD."""
    if check_stored_value(value, t, tc, f"{what}: ") or t.is_struct_value:
        return
    value_t: SemType = tc.check(value).sem_type
    if value_t.width > t.width:                 # (an address in a BYTE is rejected by check_stored_value())
        raise SemanticError(f"{what}: cannot pass {value_t.base} to {'pointer' if t.is_pointer else t.base} parameter, "
                            f"{_PARTS_HINT[t.width, value_t.width]}", node=value)


# ---- Calls -------------------------------------------------------------------------------------

# A call in an expression or as a statement: the routine, the number and the types of its arguments.
def check_call(call, tc) -> RoutineSymbol:
    """A function can be called as a statement, its result is not used; a procedure has none."""
    routine: RoutineSymbol = tc.symtab.top.routine(call.name, node=call)
    if routine.ret_type is None and isinstance(call, CallExpr):
        raise SemanticError(f"Undefined function '{call.name}'", node=call)
    if routine.interrupt:
        raise SemanticError(f"'{call.name}' is an interrupt handler (#INTERRUPT) and cannot be called", node=call)
    count, given = len(routine.param_types), len(call.args)
    if not routine.required_params <= given <= count:
        raise SemanticError(f"{'Procedure' if routine.ret_type is None else 'Function'} '{call.name}' expects {count} parameter{'s' * (count != 1)}, "
                            f"but {given} {'was' if given == 1 else 'were'} provided", node=call)
    for i, (value, t) in enumerate(zip(call.args, routine.param_types), 1):
        if value is not None:                   # (None: a skipped argument, it gets the default value)
            check_param_value(value, t, tc, f"Argument {i} of '{call.name}'")
    return routine


# The address of PEEK() and POKE().
def check_address_argument(call, tc) -> None:
    """A BYTE, a WORD or a pointer."""
    t: SemType = tc.check(call.args[0]).sem_type
    check_is_value(t, call.args[0], f"{call.name}() address")
    if t.is_long:
        raise SemanticError(f"{call.name}() address must be BYTE or WORD, use LOWW() or HIGHW() for LONG values", node=call)


# POKE(address, value)
def check_poke(call, tc) -> None:
    """The value is a BYTE."""
    if len(call.args) != 2 or None in call.args:
        raise SemanticError("POKE() expects exactly two arguments: POKE(address, value)", node=call)
    check_address_argument(call, tc)
    value = call.args[1]
    if not check_stored_value(value, BYTE, tc, "POKE() value: "):
        width: int = tc.check(value).sem_type.width
        if width > 1:
            raise SemanticError(f"POKE() value must be BYTE, {_PARTS_HINT[1, width]} for {NUMBERS[width].base} values", node=call)


# ---- Targets of assignments --------------------------------------------------------------------

# Where the data of a place are.
def _origin(place, tc) -> tuple[list[FieldAccess], Identifier | None, Any]:
    """(fields from the inside outwards, name of the variable, pointer): behind a pointer (p^, p[i] of a pointer) and in the result
    of a function there is no name; a pointer is only read."""
    accessed: list[FieldAccess] = []
    while True:
        if isinstance(place, FieldAccess):
            accessed.append(place)
            place = place.object
        elif isinstance(place, SubscriptExpr):
            t: ExprType = tc.check(place.array)
            if not is_array_name(place.array, t, tc.symtab):
                return accessed, None, place.array
            place = place.array
        elif isinstance(place, Identifier):
            return accessed, place, None
        else:
            return accessed, None, place.pointer if isinstance(place, DerefExpr) else None


# A read or a write of a place: a port can forbid it.
def check_port(place, tc, write: bool) -> None:
    """#RD / #WR of a field hold for every access to it (PSTRUCT-1, PSTRUCT-6), those of the variable for its elements and its fields
    without any (PORT-5, PSTRUCT-3), then those behind the name of the struct (PSTRUCT-2).  The message is at the field."""
    accessed, name, _pointer = _origin(place, tc)
    given: list[tuple[bool, bool]] = []
    defaults: list[tuple[bool, bool]] = []
    for access in accessed:
        info: StructInfo = tc.check(access.object, reading=False).sem_type.struct_info
        f = cast(StructFieldInfo, info.get_field(access.field))             # (the check of the field has found it)
        given.append((f.port_rd, f.port_wr))
        defaults.append((info.port_rd, info.port_wr))
    if name is not None:
        sym: Symbol = tc.symtab.lookup(name.name)
        given.append((sym.port_rd, sym.port_wr))
    readable, writable = next((directions for directions in given + defaults if any(directions)), (True, True))
    if not (writable if write else readable):
        raise SemanticError("Write to read-only port" if write else "Read from write-only port", node=accessed[0] if accessed else name)


# The constant that a write to a place would change: (constant, through a pointer), or None.
def _constant_at(place, tc) -> tuple[Symbol, bool] | None:
    """Behind a pointer only when it is made of the address of (a part of) a constant: @c, @c[i], also the name of a constant array
    (ARR-23), moved by a number."""
    _fields, name, pointer = _origin(place, tc)
    if name is not None:
        sym: Symbol = tc.symtab.lookup(name.name)
        return (sym, False) if sym.is_const or sym.is_read_only else None
    waiting: list = [pointer]
    while waiting:
        e = waiting.pop()
        if isinstance(e, BinaryExpr):
            waiting += [e.right, e.left]
            continue
        if isinstance(e, UnaryExpr) and e.op == UnOp.ADDROF:
            e = e.expr
        elif not isinstance(e, Identifier) or not tc.symtab.lookup(e.name).is_array:
            continue
        found = _constant_at(e, tc)
        if found:
            return found[0], True
    return None


# The target of an assignment, or the variable of a FOR loop: its type.
def check_target(place, tc) -> ExprType:
    """Neither a port that is only read nor a constant.  Every routine is checked here, also one that is never called."""
    t: ExprType = tc.check(place, reading=False)
    check_port(place, tc, write=True)
    found = _constant_at(place, tc)
    if found:
        sym, through_pointer = found
        if through_pointer:
            raise SemanticError(f"Cannot write through pointer to const '{sym.name}'")
        part: str = "" if isinstance(place, Identifier) else "element of " if sym.is_array else "field of "
        kind: str = "variable" if not part else "array" if sym.is_array else "struct"
        raise SemanticError(f"Cannot assign to {part}const {kind} '{sym.name}'")
    return t


# An assignment whose target is an array: only `a = b` copies one.
def check_array_assignment(lhs, rhs, lhs_t: ExprType, symtab: Scope) -> None:
    """A row of an array and an array field cannot be assigned at all."""
    if not is_array_name(lhs, lhs_t, symtab):
        return
    target, source = (symtab.lookup(e.name) if isinstance(e, Identifier) else None for e in (lhs, rhs))
    if target is None or source is None or not source.is_array:
        raise SemanticError("Cannot assign to an array, only another array can be copied into an array variable: a = b", node=lhs)
    if target.type.is_struct_value:
        raise SemanticError("Array-of-struct assignment is not supported; use a loop or pointer copy", node=lhs)
    if (target.type.base, target.type.is_pointer, target.size) != (source.type.base, source.type.is_pointer, source.size):
        raise SemanticError(f"Array '{source.name}' has another type or size than '{target.name}' and cannot be copied into it", node=lhs)


# ---- SWITCH and FOR ----------------------------------------------------------------------------

# Value of a CASE label; used by the check here and by the code generator.
def case_label_value(label, switch_t: SemType, symtab: Scope) -> int:
    """Any constant expression; it must fit into the type of the SWITCH expression."""
    width = switch_t.width
    try:
        stored = stored_value(eval_const_expr(label, symtab, width), width)
    except NotConstantError:
        raise SemanticError("CASE label must be constant", node=label)
    if stored is None:
        raise SemanticError(f"CASE label out of range for {'pointer' if switch_t.is_pointer else switch_t.base}", node=label)
    return stored


# FOR loop with constant values: the step is not 0, the variable can reach the end.
def check_for_bounds(st: ForStmt, var_t: SemType, symtab: Scope) -> None:
    """Warning for `for i = 0 to 256` with a BYTE: i < 256 always holds.  Not reported when the body can
    leave the loop by BREAK or RETURN."""
    def constant(expr) -> int | None:
        """Value of a bound, None when it is known only at run time.  The result of ~ is unsigned in the width of the variable (CONST-12)."""
        try:
            return const_value(const_literal(expr, symtab, var_t.width), var_t.width)
        except NotConstantError:
            return None

    step: int | None = constant(st.step) if st.step is not None else 1
    if step == 0:
        raise SemanticError("FOR step cannot be 0", node=st.step)
    start, end, limit = constant(st.start), constant(st.end), 1 << (8 * var_t.width)
    if step is None or end is None:
        return
    endless: bool = step > 0 and end >= limit
    if start is not None and not endless and end >= 0:
        # value with which the loop would stop
        passes: int = max(0, -((start - end) // step))     # ceil((end - start) / step), for both directions
        endless = not 0 <= start + passes * step < limit
    if endless and not _leaves_loop(st.body):
        kind: str = "pointer" if var_t.is_pointer else var_t.base
        warn_once(st, f"FOR loop never ends: {kind} variable '{st.var.name}' cannot reach the bound {end}"
                  + ("" if step == 1 else f" with step {step}"))


# Does a loop body contain a RETURN or a BREAK that belongs to the loop?
def _leaves_loop(body: list, own_break: bool = True) -> bool:
    """own_break is False inside of nested loops and switches."""
    return any(isinstance(st, ReturnStmt) or own_break and isinstance(st, BreakStmt)
               or any(_leaves_loop(inner, own_break and isinstance(st, IfStmt)) for inner in stmt_bodies(st)) for st in body)
