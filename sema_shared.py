
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""sema_shared.py — Shared semantic-analysis helpers for the bodies of procedures and functions (sema_routine.py).

All functions are module-level (no class, no instance state).  debug_info is
passed explicitly to every function that needs source-location information, so
callers can use the same helpers regardless of which Analyzer class they live in.

Functions exported
------------------
  raise_with_stmt_info    -- re-raise an error at the place of its statement when it has none
  is_considered_initialized  -- True if a symbol needs no prior assignment
  get_base_ident          -- extract the root Identifier name from an LHS node
  check_uninitialized     -- raise if a local var is read before initialization
  mark_initialized_from_lhs  -- mark the base variable of an LHS as initialized
  check_stored_value      -- the only check of a value for the place where it is stored
  check_port_write        -- raise if an assignment targets a read-only port
  build_local_symtab      -- create a SymbolTable and register all parameters
  build_init_set          -- build the initial "known-initialized" name set
  case_label_value        -- value of a CASE label (any constant expression)
  validate_body_exprs     -- type-check an entire statement list with init tracking

Adding support for a new statement type
----------------------------------------
Add a branch in validate_body_exprs(); what procedures and functions do differently goes into
sema_routine.py (the on_call_stmt and on_return_stmt callbacks, or a new callback parameter).
"""

from dataclasses import dataclass, field
from typing import Callable, Iterator, NoReturn
from symbols import Symbol, SymbolTable, SemType, StructFieldInfo
from sema_types import ExprKind
from errors import SemanticError, NotConstantError
from constfold import fitting_value
from ast_walker import initializer_exprs


# Name of the procedure or function in `@name`; None for anything else.
def routine_operand(operand, symtab) -> str | None:
    """A variable or constant of this name has priority (a local one can hide the routine)."""
    from ast_nodes import Identifier
    tables = getattr(getattr(symtab, "parent", symtab), "routines", None)
    if not isinstance(operand, Identifier) or tables is None or not any(t.defines(operand.name) for t in tables):
        return None
    try:
        symtab.lookup(operand.name)
    except SemanticError:
        return operand.name
    return None


# ---------------------------------------------------------------------------
# Debug / source-location helpers
# ---------------------------------------------------------------------------

# The names of array fields used as values become their addresses: st.a → @st.a, as the name of an array (ARR-16).
def array_field_addresses(node, tc, moved: list):
    """node: statements, a declaration or an expression; tc: type checker of its scope.  Not behind @, in front of an index,
    as the object of a field, as the target of an assignment and in SIZEOF.  moved collects (old, new) of the changed nodes
    (stmt_src).  Unchanged parts stay the same objects."""
    from dataclasses import fields, replace
    from ast_nodes import AssignStmt, CallExpr, FieldAccess, SubscriptExpr, UnaryExpr, UnOp
    from ast_walker import transform_tree

    def address(e):
        """@e for an array field, else e."""
        return UnaryExpr(UnOp.ADDROF, e, line=e.line, col=e.col, filename=e.filename) if tc.is_array_field(e) else e

    def rewrite(n):
        """The node with its array fields in value places replaced, or None."""
        if isinstance(n, UnaryExpr) and n.op == UnOp.ADDROF or isinstance(n, CallExpr) and n.name.upper() == "SIZEOF":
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

    return transform_tree(node, rewrite, moved)


# Raise e at the place of the statement when it has none of its own.
def raise_with_stmt_info(e: SemanticError, stmt) -> NoReturn:
    """An error raised without a node has no file and no line.  (The parser gives every node its place.)"""
    if e.filename is None:
        raise SemanticError(e.message, node=stmt)
    raise e


# ---------------------------------------------------------------------------
# Symbol / type helpers
# ---------------------------------------------------------------------------

def is_considered_initialized(sym: Symbol) -> bool:
    """Return True if sym is always safe to read without prior assignment.

    Covers: compile-time constants, fixed-address variables (hardware ports,
    @-declarations), variables with an initializer, and struct variables (DECL-12; a pointer
    to a struct is a pointer like any other).
    """
    return (sym.is_const or sym.address is not None or sym.init is not None
            or sym.type.is_struct and not sym.type.is_pointer)


def get_base_ident(node) -> str | None:
    """Return the root identifier name of an LHS expression, or None.

    Recurses through SubscriptExpr.array and FieldAccess.object chains.
    Returns None for pointer dereferences and other non-identifier forms.
    """
    from ast_nodes import Identifier, SubscriptExpr, FieldAccess
    if isinstance(node, Identifier):
        return node.name
    if isinstance(node, SubscriptExpr):
        return get_base_ident(node.array)
    if isinstance(node, FieldAccess):
        return get_base_ident(node.object)
    return None


# ---------------------------------------------------------------------------
# Uninitialized-variable checking
# ---------------------------------------------------------------------------

def check_uninitialized(
    expr,
    symtab,
    routine_name: str,
    initialized: set[str],
) -> None:
    """Raise SemanticError if a local variable is read before initialization.

    Walks the expression tree and checks every Identifier that refers to a local
    variable of `routine_name` against the `initialized` set (upper-case names).
    Arrays, constants, addressed variables, struct instances, and globals are
    silently skipped.

    symtab must support .lookup(name) returning a Symbol with proc_name, is_array.
    """
    for node in read_names(expr):
        try:
            sym = symtab.lookup(node.name)
        except Exception:
            continue
        if sym.proc_name != routine_name or sym.is_array or is_considered_initialized(sym):
            continue
        if sym.name.upper() not in initialized:
            raise SemanticError(f"Use of uninitialized variable '{sym.name}'", node=node)


# The names whose values an expression reads.
def read_names(expr) -> Iterator:
    """Identifiers; not behind `@`, and not a name in front of a field: a struct variable (initialized, DECL-12) or an enum
    (E.MEMBER reads nothing).  The values of struct literals are read."""
    from ast_nodes import (
        Identifier, UnaryExpr, BinaryExpr, SubscriptExpr, FieldAccess,
        DerefExpr, CallExpr, StructLiteral, ListInit, UnOp,
    )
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
        for a in expr.args:
            if a is not None:
                yield from read_names(a)
    elif isinstance(expr, (StructLiteral, ListInit)):
        for v in expr.values:
            yield from read_names(v)


def mark_initialized_from_lhs(
    lhs,
    symtab,
    routine_name: str,
    initialized: set[str],
) -> None:
    """Mark the base variable of an LHS assignment expression as initialized.

    After `lhs = ...`, the root identifier (resolved through array subscripts
    and field accesses) is added to `initialized` if it belongs to routine_name.
    """
    name = get_base_ident(lhs)
    if name:
        try:
            sym = symtab.lookup(name)
        except Exception:
            return
        if sym.proc_name == routine_name:
            initialized.add(sym.name.upper())


# ---------------------------------------------------------------------------
# Port-write checking
# ---------------------------------------------------------------------------

# May a port be read or written there?  The modifier of a field wins over the direction of the instance (PSTRUCT-1 to 3),
# also for a port field of an ordinary struct (PSTRUCT-6).
def port_access_allowed(sym: Symbol | None, field_info, write: bool) -> bool:
    """sym: the variable that is named, or None; field_info: the field that is accessed, or None.  Anything that is no port is
    allowed."""
    if field_info is not None and (field_info.port_rd is not None or field_info.port_wr is not None):
        return bool(field_info.port_wr if write else field_info.port_rd)
    return sym is None or not sym.is_port or bool(sym.port_wr if write else sym.port_rd)


# May a port be read or written through this place?  The modifier of a field holds for every access to it (PSTRUCT-1, PSTRUCT-6);
# a field without one, an element and the variable itself have the direction of the variable that is named (PORT-5, PSTRUCT-3).
def port_place_allowed(place, write: bool, symtab, type_of: Callable[[object], SemType]) -> bool:
    """type_of: the type of an expression.  Behind a pointer and in the result of a function no variable is named."""
    from ast_nodes import FieldAccess, Identifier, SubscriptExpr
    if isinstance(place, Identifier):
        return port_access_allowed(symtab.lookup(place.name), None, write)
    if isinstance(place, SubscriptExpr):
        return port_place_allowed(place.array, write, symtab, type_of)
    if isinstance(place, FieldAccess):
        struct_info = type_of(place.object).struct_info
        assert struct_info is not None, "sema: a field belongs to a struct"
        field_info = struct_info.get_field(place.field.upper())
        if field_info is not None and (field_info.port_rd is not None or field_info.port_wr is not None):
            return port_access_allowed(None, field_info, write)
        return port_place_allowed(place.object, write, symtab, type_of)
    return True


# Error for a write to a port that is only read.
def check_port_write(lhs, symtab, type_of: Callable[[object], SemType]) -> None:
    """See port_place_allowed()."""
    if not port_place_allowed(lhs, True, symtab, type_of):
        raise SemanticError("Write to read-only port", node=lhs)


def _const_storage(node, symtab, type_of) -> tuple[Symbol, bool] | None:
    """(constant, through a pointer) when a write to the lvalue node changes a constant.

    Follows elements and fields to the variable.  A step through a pointer (p^, p^.f,
    p[i] of a pointer) leaves the variable: only a pointer made of the address of a
    constant (@c, @c[i], @c + n) still writes into it.
    """
    from ast_nodes import Identifier, SubscriptExpr, FieldAccess, DerefExpr, BinaryExpr
    from sema_types import ExprKind
    pointer = None
    while pointer is None:
        if isinstance(node, Identifier):
            try:
                sym = symtab.lookup(node.name)
            except KeyError:
                return None
            return (sym, False) if sym.is_const or sym.is_read_only else None
        if isinstance(node, FieldAccess):
            node = node.object                  # (p^.x has a DerefExpr there)
        elif isinstance(node, DerefExpr):
            pointer = node.pointer
        elif isinstance(node, SubscriptExpr):
            if isinstance(node.array, Identifier):
                try:
                    base_sym = symtab.lookup(node.array.name)
                except KeyError:
                    return None
                through = base_sym.type.is_pointer and not base_sym.is_array
            else:
                try:
                    base = type_of(node.array)
                except SemanticError:
                    base = None                 # a row of an array with several dimensions
                through = base is not None and base.sem_type.is_pointer and base.kind != ExprKind.ADDR
            if through:
                pointer = node.array            # the value of a pointer, not an array
            else:
                node = node.array
        else:
            return None
    while isinstance(pointer, BinaryExpr):      # @c + n, n + @c
        left = _const_storage_of_address(pointer.left, symtab, type_of)
        if left:
            return left
        pointer = pointer.right
    return _const_storage_of_address(pointer, symtab, type_of)


def _const_storage_of_address(expr, symtab, type_of) -> tuple[Symbol, bool] | None:
    """(constant, True) when expr is the address of (a part of) a constant: `@c`, also the name of a constant array (ARR-23)."""
    from ast_nodes import Identifier, UnaryExpr, UnOp
    if isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF:
        found = _const_storage(expr.expr, symtab, type_of)
        return (found[0], True) if found else None
    if isinstance(expr, Identifier):
        try:
            sym = symtab.lookup(expr.name)
        except KeyError:
            return None
        return (sym, True) if sym.is_array and (sym.is_const or sym.is_read_only) else None
    return None


def check_const_write(lhs, symtab, type_of) -> None:
    """Raise SemanticError if an assignment to lhs changes constant data.

    Every routine is checked here, also one that is never called.  type_of(expr) gives
    the ExprType of a part of lhs.  The error has no position: the caller attaches the
    position of the statement.
    """
    from ast_nodes import Identifier
    found = _const_storage(lhs, symtab, type_of)
    if not found:
        return
    sym, through_pointer = found
    if through_pointer:
        raise SemanticError(f"Cannot write through pointer to const '{sym.name}'")
    if isinstance(lhs, Identifier):
        raise SemanticError(f"Cannot assign to const variable '{sym.name}'")
    if sym.is_array:
        raise SemanticError(f"Cannot assign to element of const array '{sym.name}'")
    raise SemanticError(f"Cannot assign to field of const struct '{sym.name}'")


# An assignment whose target is an array: only `a = b` copies one.
def check_array_assignment(lhs, rhs, lhs_t, symtab) -> None:
    """A row of an array and an array field cannot be assigned at all."""
    from ast_nodes import Identifier
    if not is_array_name(lhs, lhs_t, symtab):
        return
    target, source = (symtab.lookup(e.name) if isinstance(e, Identifier) else None for e in (lhs, rhs))
    if target is None or source is None or not source.is_array:
        raise SemanticError("Cannot assign to an array, only another array can be copied into an array variable: a = b", node=lhs)
    if target.type.is_struct and not target.type.is_pointer:
        raise SemanticError("Array-of-struct assignment is not supported; use a loop or pointer copy", node=lhs)
    if ((target.type.base.upper(), target.type.is_pointer) != (source.type.base.upper(), source.type.is_pointer)
            or target.get_total_array_size() != source.get_total_array_size()):
        raise SemanticError(f"Array '{source.name}' has another type or size than '{target.name}' and cannot be copied into it", node=lhs)


# ---------------------------------------------------------------------------
# Local symbol table construction
# ---------------------------------------------------------------------------

# Local symbol table of a routine with its parameters.
def build_local_symtab(params, routine_name: str, struct_registry) -> SymbolTable:
    """The caller adds the local variables (DeclarationAnalyzer) and puts it into a ScopedSymbolTable.  Two
    parameters of one name are an error at the second one."""
    local_symtab = SymbolTable()
    local_symtab._proc_name = routine_name
    for param, sem_type in zip(params, resolve_param_types(params, struct_registry)):
        sym = Symbol(name=param.name, type=sem_type, is_const=False, const_value=None, is_array=False, init=None,
                     address=None, is_volatile=False, proc_name=routine_name, array_dims=None, is_read_only=param.is_const)
        local_symtab.define(sym, node=param)         # (the parser rejects a second parameter of one name)
    return local_symtab


# ---------------------------------------------------------------------------
# Init-set construction
# ---------------------------------------------------------------------------

# Names of a routine that have a value when its first statement runs.
def build_init_set(params, local_tbl, symtab, routine_name: str) -> set[str]:
    """The parameters; locals that the declaration initializes (const, @addr, initializer, struct) count as
    initialized wherever they are read (is_considered_initialized()).  Initializers run in the order of the
    declarations: they may read the parameters and such locals, a local is not known in its own initializer or in
    those above it (DeclarationAnalyzer).  local_tbl: the parameters and locals of the routine."""
    init_set: set[str] = {param.name.upper() for param in params}
    for sym in local_tbl:
        for expr in initializer_exprs(sym.init):
            check_uninitialized(expr, symtab, routine_name, init_set)
    return init_set


# ---------------------------------------------------------------------------
# POKE type validation
# ---------------------------------------------------------------------------

def validate_poke_types(tc, call_stmt) -> None:
    """Validate POKE(address, value) argument types.

    address must be BYTE or WORD (not LONG — use LOWW/HIGHW).
    value must be BYTE (not WORD or LONG — use LOW/HIGH/LOWW/HIGHW).
    """
    if call_stmt.name.upper() != "POKE":
        return                              # (sema_routine has checked the number of the arguments)

    addr_t = tc.check(call_stmt.args[0])
    check_is_value(addr_t.sem_type, call_stmt.args[0], "POKE() address")
    if addr_t.sem_type.base.upper() == "LONG" and not addr_t.sem_type.is_pointer:
        raise SemanticError(
            "POKE() address must be BYTE or WORD, use LOWW() or HIGHW() for LONG values",
            node=call_stmt)

    if check_stored_value(call_stmt.args[1], SemType("BYTE", False), tc.symtab, tc.check, "POKE() value: "):
        return
    val_base = tc.check(call_stmt.args[1]).sem_type.base.upper()
    if val_base == "WORD":
        raise SemanticError(
            "POKE() value must be BYTE, use LOW() or HIGH() for WORD values",
            node=call_stmt)
    if val_base == "LONG":
        raise SemanticError(
            "POKE() value must be BYTE, use LOW()/HIGH()/LOWW()/HIGHW() for LONG values",
            node=call_stmt)


# ---------------------------------------------------------------------------
# Parameter type resolution
# ---------------------------------------------------------------------------

def resolve_param_types(params, struct_registry) -> list:
    """Convert Parameter AST nodes to a list of SemType (the names of enums are replaced by their base types before)."""
    result: list[SemType] = []
    for param in params:
        struct_info = struct_registry.lookup(param.type.base.upper())
        result.append(SemType(base=param.type.base, is_pointer=param.type.is_pointer, is_struct=struct_info is not None,
                              struct_info=struct_info))
    return result


# ---------------------------------------------------------------------------
# Call argument width validation
# ---------------------------------------------------------------------------

# A number or a pointer is needed, not a struct.
def check_is_value(t: SemType, expr, what: str) -> None:
    """t: type of the expression; what: beginning of the message."""
    if t.is_struct and not t.is_pointer:
        raise SemanticError(f"{what} must be a value, not a struct", node=expr)


# Operators whose result is a truth value (0 or 1), not computed from the value of their operands.
def _truth_operators() -> frozenset:
    """Comparisons and && / ||."""
    from ast_nodes import BinOp
    return frozenset({BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.GT, BinOp.LE, BinOp.GE, BinOp.LAND, BinOp.LOR})


_TRUTH_OPERATORS = _truth_operators()


# Is the expression computed from the address of a routine?
def _is_routine_address(expr, symtab) -> bool:
    """Its type is WORD, not a pointer (ADDR-5), but it stays an address (TYPE-9), whatever is computed with it: as in C,
    a function address has no arithmetic but + and -.  Its bytes are taken with low() / high() / loww() / highw()."""
    from ast_nodes import BinaryExpr, UnaryExpr, UnOp
    if isinstance(expr, BinaryExpr) and expr.op not in _TRUTH_OPERATORS:
        return _is_routine_address(expr.left, symtab) or _is_routine_address(expr.right, symtab)
    if isinstance(expr, UnaryExpr) and expr.op in (UnOp.NEG, UnOp.BNOT):
        return _is_routine_address(expr.expr, symtab)       # (!x is a truth value)
    return isinstance(expr, UnaryExpr) and routine_operand(expr.expr, symtab) is not None


# Name of a type in a message.
def shown_type(t: SemType) -> str:
    """BYTE, BYTE ^, struct 'POINT', struct 'POINT' ^: the ^ of a pointer as in `byte ^p`"""
    if t.base == "STRUCT_LITERAL":
        return "a list { … }"
    name = f"struct '{t.base.upper()}'" if t.is_struct else t.base.upper()
    return name + " ^" if t.is_pointer else name


# Check of a value that is stored in a place of type t: assignment, argument, result, initializer.
def check_stored_value(value, t: SemType, symtab, check, where: str = "") -> bool:
    """A struct is stored only in a struct of the same type, a constant has to fit into the place, an address does not fit
    into a BYTE, a struct literal { … } has the form of an initializer of its type.  Other numbers are cut to the width of the place; callers that
    do not allow it check that themselves.  Returns True for a constant.
    check: type check of one expression, called for every value; where: beginning of the messages ("Argument 1 of 'F': ")."""
    from ast_nodes import StringLiteral, StructLiteral
    from initializers import init_slots
    from sema import eval_const_expr
    registry = getattr(getattr(symtab, "parent", symtab), "struct_registry", None)
    if t.is_struct and not t.is_pointer:
        if isinstance(value, StructLiteral) and registry is not None:
            try:
                for _offset, slot_t, expr in init_slots(value.initializer, t, [], registry):
                    check_stored_value(expr, slot_t, symtab, check)
            except SemanticError as e:
                e.filename = e.filename or value.filename or None       # (a nested list does not know its file)
                raise
            return False
        value_t: SemType = check(value).sem_type
        if value_t.is_pointer or value_t.base.upper() != t.base.upper():
            raise SemanticError(f"{where or 'Type mismatch: '}expected {shown_type(t)}, got {shown_type(value_t)}", node=value)
        return False
    value_t = check(value).sem_type             # the rules of the operators hold for a constant, too: LOWW(7) is an error
    if value_t.is_struct and not value_t.is_pointer:
        raise SemanticError(f"{where or 'Type mismatch: '}expected {shown_type(t)}, got {shown_type(value_t)}", node=value)
    try:
        # (in the width of the expression, as the code computes it: the wider of the place and the value, CONST-13)
        fitting_value(eval_const_expr(value, symtab, registry, width=max(t.width, value_t.width)), t.width, value, where)
        return True
    except NotConstantError:
        pass
    if t.width == 1:
        if isinstance(value, StringLiteral):
            raise SemanticError(f"{where}{'a' if where else 'A'} string is an address, it does not fit into a BYTE (one character is 'A')", node=value)
        if value_t.is_pointer or _is_routine_address(value, symtab):
            raise SemanticError(f"{where}{'an' if where else 'An'} address does not fit into a BYTE, use LOW() or HIGH()", node=value)
    return False


# Width check of one value passed to a parameter (argument or default value).
def check_param_value_width(tc, value, param_sem: SemType, what: str) -> None:
    """Raise SemanticError when the value is wider than the parameter (CALL-6), unless it is a constant
    expression that fits.  A pointer parameter has 16 bits like a WORD; structs have no width."""
    if check_stored_value(value, param_sem, tc.symtab, tc.check, f"{what}: ") or param_sem.is_struct and not param_sem.is_pointer:
        return
    value_sem: SemType = tc.check(value).sem_type
    if value_sem.width <= param_sem.width:     # (an address in a BYTE is rejected by check_stored_value())
        return
    place: str = "WORD" if param_sem.is_pointer else param_sem.base.upper()
    hint = {("BYTE", "WORD"): "use LOW() or HIGH()",
            ("BYTE", "LONG"): "use LOW()/HIGH()/LOWW()/HIGHW()",
            ("WORD", "LONG"): "use LOWW() or HIGHW()"}[place, value_sem.base.upper()]
    shown: str = "pointer" if param_sem.is_pointer else place
    raise SemanticError(f"{what}: cannot pass {value_sem.base.upper()} to {shown} parameter, {hint}", node=value)


# Argument widths of one call.
def validate_call_arg_widths(tc, call_node, param_types: list, callee_name: str) -> None:
    """Validate that call arguments do not silently truncate to narrower param types."""
    for i, (arg, param_sem) in enumerate(zip(call_node.args, param_types)):
        if arg is not None:
            check_param_value_width(tc, arg, param_sem, f"Argument {i + 1} of '{callee_name}'")


# Checks of default parameter values, the same for procedures and functions.
def check_default_values(tc, params, param_types: list, routine: str) -> None:
    """Parameters with defaults come last; a default value is an expression in the global scope
    and follows the rules of an argument.  tc: type checker with the global symbol table."""
    has_default = False
    for param, param_sem in zip(params, param_types):
        if param.default_value is None:
            if has_default:
                raise SemanticError(f"In {routine}: non-default parameter '{param.name}' "
                                    f"cannot follow parameters with default values", node=param)
            continue
        has_default = True
        # (the check of the width types the value, as for an argument)
        check_param_value_width(tc, param.default_value, param_sem, f"Default value of parameter '{param.name}'")


# ---------------------------------------------------------------------------
# Unified body expression validator
# ---------------------------------------------------------------------------

# True for the name of an array (array variable, array field, row of a multidimensional array).
# Whether two values can be compared when one of them is an address (PTR-10).
def address_comparable(left, left_node, right, right_node) -> bool:
    """An address (pointer, array, array field, string: kind ADDR) is compared with an address, a WORD or the number 0; also the
    variable of a FOR loop with its bound."""
    from ast_nodes import IntLiteral
    from sema_types import ExprKind
    if ExprKind.ADDR not in (left.kind, right.kind):
        return True
    other, node = (right, right_node) if left.kind == ExprKind.ADDR else (left, left_node)
    return other.kind == ExprKind.ADDR or other.sem_type.base == "WORD" or isinstance(node, IntLiteral) and node.value == 0


def is_array_name(expr, t, symtab) -> bool:
    """Such an expression is an address, but not the value of a pointer variable."""
    from ast_nodes import FieldAccess, Identifier, SubscriptExpr
    from sema_types import ExprKind
    if t.kind != ExprKind.ADDR:
        return False
    return symtab.lookup(expr.name).is_array if isinstance(expr, Identifier) else isinstance(expr, (SubscriptExpr, FieldAccess))


# Value of a CASE label; used by the check here and by the code generator.
def case_label_value(label, switch_t: SemType, symtab) -> int:
    """Any constant expression; it must fit into the type of the SWITCH expression."""
    from constfold import stored_value
    from sema import eval_const_expr
    width = switch_t.width
    try:
        val = eval_const_expr(label, symtab, width=width)
    except NotConstantError:
        raise SemanticError("CASE label must be constant", node=label)
    stored = stored_value(val, width)
    if stored is None:
        raise SemanticError(f"CASE label out of range for {'pointer' if switch_t.is_pointer else switch_t.base}", node=label)
    return stored


# FOR loop with constant values: the step is not 0, the variable can reach the end.
def check_for_bounds(st, var_t: SemType, symtab) -> None:
    """Warning for `for i = 0 to 256` with a BYTE: i < 256 always holds.  Not reported when the body can
    leave the loop by BREAK or RETURN."""
    from errors import warn_once
    from sema import eval_const_expr

    def constant(expr) -> int | None:
        """Value of a bound, None when it is known only at run time."""
        try:
            return eval_const_expr(expr, symtab, width=4)
        except SemanticError:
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
        kind: str = "pointer" if var_t.is_pointer else var_t.base.upper()
        warn_once(st, f"FOR loop never ends: {kind} variable '{st.var.name}' cannot reach the bound {end}"
                  + ("" if step == 1 else f" with step {step}"))


# Does a loop body contain a RETURN or a BREAK that belongs to the loop?
def _leaves_loop(body, own_break: bool = True) -> bool:
    """own_break is False inside of nested loops and switches."""
    from ast_nodes import BreakStmt, ForStmt, IfStmt, RepeatUntilStmt, ReturnStmt, SwitchStmt, WhileStmt
    for st in body or []:
        if isinstance(st, ReturnStmt) or own_break and isinstance(st, BreakStmt):
            return True
        if isinstance(st, IfStmt) and (_leaves_loop(st.then_body, own_break) or _leaves_loop(st.else_body, own_break)):
            return True
        if isinstance(st, (WhileStmt, RepeatUntilStmt, ForStmt)) and _leaves_loop(st.body, False):
            return True
        if isinstance(st, SwitchStmt) and any(_leaves_loop(c.body, False) for c in st.cases):
            return True
    return False


# Initialized locals at the places from where BREAK / CONTINUE leave a loop or switch.
@dataclass
class _Exits:
    """breaks: states at BREAK, continues: states at CONTINUE of the innermost statement; breakable / continuable: a loop or
    switch / a loop encloses it (WHILE-5)."""
    breaks: list[set[str]] = field(default_factory=list)
    continues: list[set[str]] = field(default_factory=list)
    breakable: bool = True
    continuable: bool = True


# Check of a statement list; used for procedures and functions.
def validate_body_exprs(
    statements: list,
    initialized: set[str],
    validate_expr_fn: Callable,
    symtab,
    routine_name: str,
    *,
    on_call_stmt: Callable,
    on_return_stmt: Callable,
    exits: _Exits | None = None,
) -> set[str]:
    """Type-check all expressions in a statement list and track initialization.

    Parameters
    ----------
    statements       : list of statement AST nodes
    initialized      : mutable set of upper-case local names known initialized
                       at entry; updated in-place and also returned
    validate_expr_fn : callable(expr, stmt=None, read_check_enabled=True) -> ExprType
                       Caller-supplied wrapper around ExprTypeChecker.check() that
                       maps any SemanticError to the enclosing statement's location.
    symtab           : SymbolLookup — used for uninit checks and mark_initialized
    routine_name     : name of the enclosing proc or func
    on_call_stmt     : callable(stmt, initialized) — called for CallStmt: the routine, the
                       number, widths and values of the arguments (sema_routine.py).
    on_return_stmt   : callable(stmt, initialized) — called for ReturnStmt:
                       a procedure rejects a value, a function checks its type.

    exits            : collects the states at BREAK / CONTINUE of the enclosing loop or
                       switch (None outside of them)

    Returns the updated initialized set after processing all statements.  Behind RETURN,
    BREAK and CONTINUE every local counts as initialized: no path leads there.

    Statement types handled
    -----------------------
    AssignStmt      LHS (write context) then RHS; port-write and const-write checks; init tracking
    CallStmt        delegated to on_call_stmt
    ReturnStmt      delegated to on_return_stmt; the value must be initialized
    AsmBlock        the local variables that it names count as initialized
    IfStmt          cond checked; then/else recursed; init set intersected
    WhileStmt       cond checked; body recursed
    RepeatUntilStmt body recursed; cond checked after; init propagated from body
    ForStmt         loop var not const; start/end/step checked; loop var marked initialized; body recursed
    SwitchStmt      expr checked; case labels validated (constant, in-range, unique);
                    case bodies recursed; init set intersected across all cases
    """
    from ast_walker import asm_names
    from ast_nodes import (
        AsmBlock, AssignStmt, ReturnStmt, IfStmt, WhileStmt, RepeatUntilStmt,
        ForStmt, SwitchStmt, CallStmt, BreakStmt, ContinueStmt, Identifier,
    )
    unreachable: set[str] = {sym.name.upper() for sym in getattr(symtab, "local", ())}
    if exits is None:
        exits = _Exits(breakable=False, continuable=False)          # the body of a routine

    def _check_body(body, start: set[str], body_exits: _Exits) -> set[str]:
        """State after a nested statement list."""
        return validate_body_exprs(
            body, set(start), validate_expr_fn, symtab, routine_name,
            on_call_stmt=on_call_stmt, on_return_stmt=on_return_stmt, exits=body_exits,
        )

    def _check_const_write(lhs, stmt) -> None:
        """check_const_write with the position of the statement."""
        try:
            check_const_write(lhs, symtab, lambda e: validate_expr_fn(e, stmt, read_check_enabled=False))
        except SemanticError as e:
            raise_with_stmt_info(e, stmt)

    def _check_stored(value, t: SemType, stmt) -> None:
        """check_stored_value with the position of the statement."""
        try:
            check_stored_value(value, t, symtab, lambda e: validate_expr_fn(e, stmt))
        except SemanticError as e:
            raise_with_stmt_info(e, stmt)

    def _check_value(expr, stmt, what: str):
        """Type check of a condition or bound: it cannot be a struct, and a constant has at most 32 bits (EXPR-8).  Its ExprType."""
        found = validate_expr_fn(expr, stmt)
        try:
            check_is_value(found.sem_type, expr, what)
            if found.constant is not None:          # (the value of ~k fits, k does)
                fitting_value(found.constant.value, 4, expr)
        except SemanticError as e:
            raise_with_stmt_info(e, stmt)
        return found

    def _check_uninit(expr, stmt) -> None:
        """check_uninitialized with stmt source-location attached on error."""
        try:
            check_uninitialized(expr, symtab, routine_name, initialized)
        except SemanticError as e:
            raise_with_stmt_info(e, stmt)

    for st in statements:
        if isinstance(st, AssignStmt):
            # Validate LHS first (write context) so a missing target is reported
            # before a missing source.
            lhs_t = validate_expr_fn(st.lhs, st, read_check_enabled=False)
            check_port_write(st.lhs, symtab, lambda e, st=st: validate_expr_fn(e, st, read_check_enabled=False).sem_type)
            _check_const_write(st.lhs, st)
            try:
                check_array_assignment(st.lhs, st.rhs, lhs_t, symtab)
            except SemanticError as e:
                raise_with_stmt_info(e, st)
            _check_stored(st.rhs, lhs_t.sem_type, st)
            _check_uninit(st.rhs, st)
            if not isinstance(st.lhs, Identifier):
                _check_uninit(st.lhs, st)       # indices and pointers of the target are read
            mark_initialized_from_lhs(st.lhs, symtab, routine_name, initialized)

        elif isinstance(st, CallStmt):
            on_call_stmt(st, initialized)

        elif isinstance(st, ReturnStmt):
            on_return_stmt(st, initialized)
            if st.expr is not None:
                _check_uninit(st.expr, st)
            initialized = initialized | unreachable

        elif isinstance(st, AsmBlock):
            # what the block does with a variable is not known: naming it counts as writing it
            own: str = f"{routine_name.upper()}$"
            initialized = initialized | {name[len(own):] for name in asm_names(st.text) if name.startswith(own)}

        elif isinstance(st, (BreakStmt, ContinueStmt)):
            if isinstance(st, BreakStmt) and not exits.breakable:
                raise SemanticError("BREAK outside of loop or switch", node=st)
            if isinstance(st, ContinueStmt) and not exits.continuable:
                raise SemanticError("CONTINUE outside of loop", node=st)
            (exits.breaks if isinstance(st, BreakStmt) else exits.continues).append(set(initialized))
            initialized = initialized | unreachable

        elif isinstance(st, IfStmt):
            _check_value(st.cond, st, "Condition")
            _check_uninit(st.cond, st)
            initialized = (_check_body(st.then_body, initialized, exits)
                           & _check_body(st.else_body or [], initialized, exits))

        elif isinstance(st, WhileStmt):
            _check_value(st.cond, st, "Condition")
            _check_uninit(st.cond, st)
            _check_body(st.body, initialized, _Exits())

        elif isinstance(st, RepeatUntilStmt):
            loop = _Exits()
            initialized = _check_body(st.body, initialized, loop).intersection(*loop.continues)
            _check_value(st.cond, st, "Condition")
            _check_uninit(st.cond, st)
            initialized = initialized.intersection(*loop.breaks)

        elif isinstance(st, ForStmt):
            _check_const_write(st.var, st)
            var_info = validate_expr_fn(st.var, st, read_check_enabled=False)
            loop_t: SemType = var_info.sem_type
            if is_array_name(st.var, var_info, symtab) or loop_t.is_struct and not loop_t.is_pointer:     # FOR-8
                raise SemanticError("FOR loop variable must be a number or a pointer", node=st.var)
            _check_stored(st.start, loop_t, st)          # (types the start)
            _check_uninit(st.start, st)
            # The start is assigned first: the bound, the step and the body can read the variable (FOR-6)
            try:
                loop_sym = symtab.lookup(st.var.name)
                if loop_sym.proc_name == routine_name:
                    initialized.add(loop_sym.name.upper())
            except Exception:
                pass
            end_info = _check_value(st.end, st, "FOR bound")
            if not address_comparable(var_info, st.var, end_info, st.end):        # (the loop compares them, PTR-10)
                raise_with_stmt_info(SemanticError("Invalid pointer comparison", node=st.end), st)
            _check_uninit(st.end, st)
            if st.step is not None:
                if _check_value(st.step, st, "FOR step").kind == ExprKind.ADDR:          # (sema_types)
                    raise_with_stmt_info(SemanticError("FOR step must be a number, not an address", node=st.step), st)
                _check_uninit(st.step, st)
            _check_body(st.body, initialized, _Exits())
            check_for_bounds(st, loop_t, symtab)

        elif isinstance(st, SwitchStmt):
            sw_type = validate_expr_fn(st.expr, st)
            _check_uninit(st.expr, st)
            # Validate the switch structure: kind, case uniqueness, label ranges.
            switch = _Exits(continues=exits.continues, continuable=exits.continuable)
            after: set[str] = set(initialized)      # state when the last case is left at its end
            try:
                # Any scalar value, also a pointer; not an array name and not a whole struct
                if (is_array_name(st.expr, sw_type, symtab)
                        or (sw_type.sem_type.is_struct and not sw_type.sem_type.is_pointer)):
                    raise SemanticError("SWITCH expression must be a value", node=st.expr)
                if sw_type.constant is not None:                # (EXPR-8)
                    fitting_value(sw_type.constant.value, 4, st.expr)

                seen_default = False
                seen_values: set[int] = set()

                for case in st.cases:
                    if case.is_default:
                        if seen_default:
                            raise SemanticError("Duplicate DEFAULT in SWITCH", node=st)
                        seen_default = True

                    for label in case.labels:               # (constants: case_label_value() checks them)
                        val = case_label_value(label, sw_type.sem_type, symtab)
                        if val in seen_values:
                            raise SemanticError("Duplicate CASE label", node=label)
                        seen_values.add(val)

                    after = _check_body(case.body, initialized, switch)

                # Without DEFAULT the switch may do nothing
                after = after.intersection(*switch.breaks) if seen_default else set(initialized)

            except SemanticError as e:
                raise_with_stmt_info(e, st)

            initialized = after

    return initialized
