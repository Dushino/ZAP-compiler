
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""sema_shared.py — Shared semantic-analysis helpers for proc and func bodies.

All functions are module-level (no class, no instance state).  debug_info is
passed explicitly to every function that needs source-location information, so
callers can use the same helpers regardless of which Analyzer class they live in.

Functions exported
------------------
  map_debug_line          -- map cleaned-source line → original-file line
  attach_source_text      -- attach source text to a SemanticError
  map_stmt_info           -- look up (fname, mapped_line, col) for a statement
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
Add a branch in validate_body_exprs() and update both sema_proc.py and
sema_func.py if the new statement requires unique proc-only or func-only
handling (supply it via the on_call_stmt or on_return_stmt callback slots, or
add a new callback parameter).
"""

from dataclasses import dataclass, field
from typing import Callable
from symbols import Symbol, SymbolTable, SemType, StructFieldInfo
from errors import SemanticError, NotConstantError
from constfold import fitting_value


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

def map_debug_line(debug: dict, fname: str | None, line: int | None) -> int | None:
    """Map a cleaned-source line number back to the original file line number.

    Uses orig_line_map_per_file from debug_info.  Returns line unchanged if
    no mapping is available.
    """
    if fname and isinstance(line, int):
        orig_map = (debug.get("orig_line_map_per_file") or {}).get(fname)
        if orig_map and 1 <= line <= len(orig_map):
            return orig_map[line - 1]
    return line


def attach_source_text(debug: dict, err: SemanticError, fname: str | None) -> None:
    """Attach the original source text to err.source_text when available."""
    if not fname:
        return
    orig_src = (debug.get("orig_source_lines_per_file") or {}).get(fname)
    if orig_src:
        err.source_text = "\n".join(orig_src)


def map_stmt_info(debug: dict, stmt) -> tuple | None:
    """Return (fname, mapped_line, col) for a statement, or None if not found.

    Looks up the statement by id() in the stmt_src debug map, then applies
    orig_line_map_per_file to translate cleaned-source lines to original lines.
    """
    stmt_src = debug.get("stmt_src") or {}
    info = stmt_src.get(id(stmt))
    if not info:
        return None
    if len(info) == 3:
        fname, line, _text = info
        col = 1
    else:
        fname, line, col, _text = info
    orig_map = (debug.get("orig_line_map_per_file") or {}).get(fname)
    if orig_map and isinstance(line, int) and 1 <= line <= len(orig_map):
        line = orig_map[line - 1]
    return fname, line, col


def _raise_with_stmt_info(e: SemanticError, debug: dict, stmt) -> None:
    """Re-raise e, attaching stmt source location if not already set."""
    info = map_stmt_info(debug, stmt)
    if info and getattr(e, "filename", None) is None:
        fname, line, col = info
        e_line = getattr(e, "line", None)
        if e_line is not None:
            orig_map = (debug.get("orig_line_map_per_file") or {}).get(fname)
            if orig_map and isinstance(e_line, int) and 1 <= e_line <= len(orig_map):
                e_line = orig_map[e_line - 1]
        else:
            e_line = line
        err_col = getattr(e, "col", None) or col
        err = SemanticError(e.message, line=e_line, col=err_col)
        err.filename = fname
        setattr(err, "_line_mapped", True)
        attach_source_text(debug, err, fname)
        raise err
    raise e


# ---------------------------------------------------------------------------
# Symbol / type helpers
# ---------------------------------------------------------------------------

def is_considered_initialized(sym: Symbol) -> bool:
    """Return True if sym is always safe to read without prior assignment.

    Covers: compile-time constants, fixed-address variables (hardware ports,
    @-declarations), variables with an initializer, and struct instances
    (whose fields are zero-initialised by convention).
    """
    if sym.is_const:
        return True
    if sym.address is not None:
        return True
    if sym.init is not None:
        return True
    if sym.type.is_struct:
        return True
    return False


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
    strict: bool = False,
) -> None:
    """Raise SemanticError if a local variable is read before initialization.

    Walks the expression tree and checks every Identifier that refers to a local
    variable of `routine_name` against the `initialized` set (upper-case names).
    Arrays, constants, addressed variables, struct instances, and globals are
    silently skipped.

    symtab must support .lookup(name) returning a Symbol with proc_name, is_array.
    strict: for initializers, which run in the order of the declarations: a local with an
    initializer counts only when it is in `initialized` already.
    """
    from ast_nodes import (
        Identifier, UnaryExpr, BinaryExpr, SubscriptExpr, FieldAccess,
        DerefExpr, CallExpr, StructLiteral, ListInit, UnOp,
    )

    def walk(node) -> None:
        if isinstance(node, Identifier):
            try:
                sym = symtab.lookup(node.name)
            except Exception:
                return
            if sym.proc_name != routine_name:
                return
            if sym.is_array:
                return
            if is_considered_initialized(sym) and not (strict and sym.init is not None and not sym.is_static):
                return
            if sym.name.upper() not in initialized:
                raise SemanticError(
                    f"Use of uninitialized variable '{sym.name}'", node=node
                )
            return
        if isinstance(node, UnaryExpr):
            # Address-of (&var) does not read the variable's value.
            if node.op == UnOp.ADDROF:
                return
            walk(node.expr)
            return
        if isinstance(node, BinaryExpr):
            walk(node.left)
            walk(node.right)
            return
        if isinstance(node, SubscriptExpr):
            # The base address of an array is always valid, a pointer variable is read.
            walk(node.array)
            walk(node.index)
            return
        if isinstance(node, FieldAccess):
            walk(node.object)
            return
        if isinstance(node, DerefExpr):
            walk(node.pointer)
            return
        if isinstance(node, CallExpr):
            for a in node.args:
                if a is not None:
                    walk(a)
            return
        if isinstance(node, StructLiteral):
            def walk_init(val) -> None:
                if isinstance(val, ListInit):
                    for item in val.values:
                        walk_init(item)
                    return
                walk(val)
            for v in node.values:
                walk_init(v)
            return

    walk(expr)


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

def check_port_write(lhs, symtab, debug: dict, stmt) -> None:
    """Raise SemanticError if lhs is a write to a read-only port variable.

    Resolves the base identifier of lhs in symtab.  If the symbol is a port
    variable with write disabled (#RD-only), raises with source location from
    debug attached.  Field-level port modifiers take precedence over the
    symbol-level modifier.
    """
    from typing import Any
    base_name = get_base_ident(lhs)
    if base_name is None:
        return
    try:
        sym = symtab.lookup(base_name)
    except Exception:
        return
    if sym is None or not getattr(sym, 'is_port', False):
        return

    # Field-level modifiers override the symbol-level direction.
    field_name: str | None = None
    from ast_nodes import FieldAccess
    if isinstance(lhs, FieldAccess):
        field_name = lhs.field

    allowed: bool = True
    if field_name and sym.type.is_struct and sym.type.struct_info:
        field_info: StructFieldInfo | None = sym.type.struct_info.get_field(field_name.upper())
        if field_info and (field_info.port_wr is not None or field_info.port_rd is not None):
            allowed = bool(field_info.port_wr)
        else:
            allowed = bool(getattr(sym, 'port_wr', False))
    else:
        allowed = bool(getattr(sym, 'port_wr', False))

    if not allowed:
        err = SemanticError("Write to read-only port", node=lhs)
        info = map_stmt_info(debug, stmt)
        if info:
            fname, _line, _col = info
            err.filename = fname
            attach_source_text(debug, err, fname)
        raise err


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
        if isinstance(node, FieldAccess) and not node.is_deref:
            node = node.object
        elif isinstance(node, FieldAccess):
            pointer = node.object.pointer if isinstance(node.object, DerefExpr) else node.object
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
    """(constant, True) when expr is the address of (a part of) a constant."""
    from ast_nodes import UnaryExpr, UnOp
    if isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF:
        found = _const_storage(expr.expr, symtab, type_of)
        return (found[0], True) if found else None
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

def build_local_symtab(
    params,
    routine_name: str,
    struct_registry,
    debug: dict,
) -> SymbolTable:
    """Build and populate a SymbolTable by registering all parameters as Symbols.

    Resolves struct types via struct_registry when applicable.  On a
    duplicate-name error, attaches the source filename from the proc_src debug
    map before re-raising.

    Callers are responsible for subsequently attaching local declarations via
    DeclarationAnalyzer and wrapping in ScopedSymbolTable.
    """
    local_symtab = SymbolTable()
    local_symtab._proc_name = routine_name or ""

    for param in params:
        base_name_up: str = param.type.base.upper()
        is_struct = False
        struct_info = None
        if struct_registry and struct_registry.is_defined(base_name_up):
            is_struct = True
            struct_info = struct_registry.lookup(base_name_up)

        sem_type = SemType(
            base=param.type.base,
            is_pointer=param.type.is_pointer,
            is_struct=is_struct,
            struct_info=struct_info,
        )
        sym = Symbol(
            name=param.name,
            type=sem_type,
            is_const=False,
            const_value=None,
            is_array=False,
            init=None,
            address=None,
            is_volatile=False,
            proc_name=routine_name,
            array_dims=None,
            is_read_only=param.is_const,
        )
        try:
            local_symtab.define(sym, node=param)
        except SemanticError as e:
            proc_src_map = debug.get("proc_src") or {}
            info = proc_src_map.get(routine_name)
            fname = info[0] if info else None
            err = SemanticError(
                f"Parameter '{param.name}': {e.message}",
                line=param.line,
                col=param.col,
            )
            if fname:
                err.filename = fname
                attach_source_text(debug, err, fname)
            raise err

    return local_symtab


# ---------------------------------------------------------------------------
# Init-set construction
# ---------------------------------------------------------------------------

# Names of a routine that have a value when its first statement runs.
def build_init_set(params, local_tbl, symtab, routine_name: str) -> set[str]:
    """Parameters and the locals that are initialized by their declaration (const, @addr,
    initializer, struct).  Initializers run in the order of the declarations: they may only
    read what has a value before them."""
    init_set: set[str] = {param.name.upper() for param in params}
    for sym in list(local_tbl or ()):
        if sym.proc_name != routine_name:
            continue
        for expr in _initializer_exprs(sym.init):
            check_uninitialized(expr, symtab, routine_name, init_set, strict=True)
        if is_considered_initialized(sym):
            init_set.add(sym.name.upper())
    return init_set


# Expressions of an initializer, nested lists included.
def _initializer_exprs(init) -> list:
    """Strings contain no expression."""
    from ast_nodes import ExprInit, ListInit, StringInit
    if isinstance(init, ListInit):
        return [e for v in init.values for e in _initializer_exprs(v)]
    return [] if init is None or isinstance(init, StringInit) else [init.expr if isinstance(init, ExprInit) else init]


# ---------------------------------------------------------------------------
# POKE type validation
# ---------------------------------------------------------------------------

def validate_poke_types(tc, call_stmt) -> None:
    """Validate POKE(address, value) argument types.

    address must be BYTE or WORD (not LONG — use LOWW/HIGHW).
    value must be BYTE (not WORD or LONG — use LOW/HIGH/LOWW/HIGHW).
    """
    if call_stmt.name.upper() != "POKE":
        return
    if len(call_stmt.args) != 2 or call_stmt.args[0] is None or call_stmt.args[1] is None:
        return  # arity error is caught elsewhere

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
    """Convert Parameter AST nodes to a list of SemType for width validation."""
    result: list[SemType] = []
    for param in params:
        base_up = param.type.base.upper()
        is_struct = False
        struct_info = None
        if struct_registry and struct_registry.is_defined(base_up):
            is_struct = True
            struct_info = struct_registry.lookup(base_up)
        result.append(SemType(
            base=param.type.base,
            is_pointer=param.type.is_pointer,
            is_struct=is_struct,
            struct_info=struct_info,
        ))
    return result


# ---------------------------------------------------------------------------
# Call argument width validation
# ---------------------------------------------------------------------------

# A number or a pointer is needed, not a struct.
def check_is_value(t: SemType, expr, what: str) -> None:
    """t: type of the expression; what: beginning of the message."""
    if t.is_struct and not t.is_pointer:
        raise SemanticError(f"{what} must be a value, not a struct", node=expr)


# Is the expression the address of a routine, also with an offset?
def _is_routine_address(expr, symtab) -> bool:
    """Its type is WORD, not a pointer.  The difference of two addresses is a number."""
    from ast_nodes import BinaryExpr, BinOp, UnaryExpr, UnOp
    if isinstance(expr, BinaryExpr) and expr.op in (BinOp.ADD, BinOp.SUB):
        return _is_routine_address(expr.left, symtab) != _is_routine_address(expr.right, symtab)
    return isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF and routine_operand(expr.expr, symtab) is not None


# Name of a type in a message.
def shown_type(t: SemType) -> str:
    """BYTE, BYTE^, struct 'POINT'"""
    if t.base == "STRUCT_LITERAL":
        return "a list { … }"
    name = f"struct '{t.base.upper()}'" if t.is_struct else t.base.upper()
    return name + "^" if t.is_pointer else name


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
    try:
        fitting_value(eval_const_expr(value, symtab, registry, width=t.width), t.width, value, where)
        return True
    except NotConstantError:
        pass
    if value_t.is_struct and not value_t.is_pointer:
        raise SemanticError(f"{where or 'Type mismatch: '}expected {shown_type(t)}, got {shown_type(value_t)}", node=value)
    if t.width == 1:
        if isinstance(value, StringLiteral):
            raise SemanticError(f"{where}{'a' if where else 'A'} string is an address, it does not fit into a BYTE (one character is 'A')", node=value)
        if value_t.is_pointer or _is_routine_address(value, symtab):
            raise SemanticError(f"{where}{'an' if where else 'An'} address does not fit into a BYTE, use LOW() or HIGH()", node=value)
    return False


# Width check of one value passed to a parameter (argument or default value).
def check_param_value_width(tc, value, param_sem: SemType, what: str) -> None:
    """Raise SemanticError when the value is wider than the parameter, unless it is a constant
    expression that fits.  Pointers and structs have no width mismatch."""
    if check_stored_value(value, param_sem, tc.symtab, tc.check, f"{what}: ") or param_sem.is_pointer or param_sem.is_struct:
        return
    value_sem: SemType = tc.check(value).sem_type
    if value_sem.is_pointer or value_sem.width <= param_sem.width:
        return
    hint = {("BYTE", "WORD"): "use LOW() or HIGH()",
            ("BYTE", "LONG"): "use LOW()/HIGH()/LOWW()/HIGHW()",
            ("WORD", "LONG"): "use LOWW() or HIGHW()"}[param_sem.base.upper(), value_sem.base.upper()]
    raise SemanticError(f"{what}: cannot pass {value_sem.base.upper()} to {param_sem.base.upper()} parameter, {hint}", node=value)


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
    from ast_nodes import StructLiteral
    has_default = False
    for param, param_sem in zip(params, param_types):
        if param.default_value is None:
            if has_default:
                err = SemanticError(f"In {routine}: non-default parameter '{param.name}' "
                                    f"cannot follow parameters with default values", line=param.line, col=param.col)
                err.filename = param.filename or None
                raise err
            continue
        has_default = True
        if not isinstance(param.default_value, StructLiteral):
            tc.check(param.default_value)
        check_param_value_width(tc, param.default_value, param_sem, f"Default value of parameter '{param.name}'")


# ---------------------------------------------------------------------------
# Unified body expression validator
# ---------------------------------------------------------------------------

# True for the name of an array (array variable, array field, row of a multidimensional array).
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
        passes: int = max(0, -((start - end) // step) if step > 0 else -((end - start) // -step))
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
    debug: dict,
    routine_name: str,
    *,
    on_call_stmt: Callable | None = None,
    on_return_stmt: Callable | None = None,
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
    debug            : debug_info dict for source-location attachment
    routine_name     : name of the enclosing proc or func
    on_call_stmt     : optional callable(stmt, initialized) — called for CallStmt.
                       Proc supplies a function that validates each argument for
                       uninitialized reads.  Func passes None.
    on_return_stmt   : optional callable(stmt, initialized) — called for ReturnStmt.
                       a procedure rejects a value, a function checks its type.

    exits            : collects the states at BREAK / CONTINUE of the enclosing loop or
                       switch (None outside of them)

    Returns the updated initialized set after processing all statements.  Behind RETURN,
    BREAK and CONTINUE every local counts as initialized: no path leads there.

    Statement types handled
    -----------------------
    AssignStmt      LHS (write context) then RHS; port-write and const-write checks; init tracking
    CallStmt        delegated to on_call_stmt if provided; skipped if None
    ReturnStmt      delegated to on_return_stmt if provided; the value must be initialized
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
            body, set(start), validate_expr_fn, symtab, debug, routine_name,
            on_call_stmt=on_call_stmt, on_return_stmt=on_return_stmt, exits=body_exits,
        )

    def _check_const_write(lhs, stmt) -> None:
        """check_const_write with the position of the statement."""
        try:
            check_const_write(lhs, symtab, lambda e: validate_expr_fn(e, stmt, read_check_enabled=False))
        except SemanticError as e:
            _raise_with_stmt_info(e, debug, stmt)

    def _check_stored(value, t: SemType, stmt) -> None:
        """check_stored_value with the position of the statement."""
        try:
            check_stored_value(value, t, symtab, lambda e: validate_expr_fn(e, stmt))
        except SemanticError as e:
            _raise_with_stmt_info(e, debug, stmt)

    def _check_value(expr, stmt, what: str) -> None:
        """Type check of a condition or bound: it cannot be a struct, and a constant has at most 32 bits (EXPR-8)."""
        found = validate_expr_fn(expr, stmt)
        try:
            check_is_value(found.sem_type, expr, what)
            if found.constant is not None and not found.constant.complement:
                fitting_value(found.constant.value, 4, expr)
        except SemanticError as e:
            _raise_with_stmt_info(e, debug, stmt)

    def _check_uninit(expr, stmt) -> None:
        """check_uninitialized with stmt source-location attached on error."""
        try:
            check_uninitialized(expr, symtab, routine_name, initialized)
        except SemanticError as e:
            _raise_with_stmt_info(e, debug, stmt)

    for st in statements:
        if isinstance(st, AssignStmt):
            # Validate LHS first (write context) so a missing target is reported
            # before a missing source.
            lhs_t = validate_expr_fn(st.lhs, st, read_check_enabled=False)
            validate_expr_fn(st.rhs, st)
            check_port_write(st.lhs, symtab, debug, st)
            _check_const_write(st.lhs, st)
            try:
                check_array_assignment(st.lhs, st.rhs, lhs_t, symtab)
            except SemanticError as e:
                _raise_with_stmt_info(e, debug, st)
            _check_stored(st.rhs, lhs_t.sem_type, st)
            _check_uninit(st.rhs, st)
            if not isinstance(st.lhs, Identifier):
                _check_uninit(st.lhs, st)       # indices and pointers of the target are read
            mark_initialized_from_lhs(st.lhs, symtab, routine_name, initialized)

        elif on_call_stmt is not None and isinstance(st, CallStmt):
            on_call_stmt(st, initialized)

        elif isinstance(st, ReturnStmt):
            if on_return_stmt is not None:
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
            loop_t: SemType = validate_expr_fn(st.var, st, read_check_enabled=False).sem_type
            validate_expr_fn(st.start, st)
            _check_stored(st.start, loop_t, st)
            _check_uninit(st.start, st)
            _check_value(st.end, st, "FOR bound")
            _check_uninit(st.end, st)
            if st.step is not None:
                _check_value(st.step, st, "FOR step")
                _check_uninit(st.step, st)
            # Mark the loop variable as initialized before entering the body.
            try:
                loop_sym = symtab.lookup(st.var.name)
                if loop_sym.proc_name == routine_name:
                    initialized.add(loop_sym.name.upper())
            except Exception:
                pass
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

                seen_default = False
                seen_values: set[int] = set()

                for case in st.cases:
                    if case.is_default:
                        if seen_default:
                            raise SemanticError("Duplicate DEFAULT in SWITCH", node=st)
                        seen_default = True

                    for label in case.labels:
                        validate_expr_fn(label, st)
                        _check_uninit(label, st)
                        val = case_label_value(label, sw_type.sem_type, symtab)
                        if val in seen_values:
                            raise SemanticError("Duplicate CASE label", node=label)
                        seen_values.add(val)

                    after = _check_body(case.body, initialized, switch)

                # Without DEFAULT the switch may do nothing
                after = after.intersection(*switch.breaks) if seen_default else set(initialized)

            except SemanticError as e:
                _raise_with_stmt_info(e, debug, st)

            initialized = after

    return initialized
