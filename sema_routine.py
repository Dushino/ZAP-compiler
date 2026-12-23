# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

"""Semantic analysis of procedures and functions: signatures, parameters, local variables, bodies and calls.

One analyzer for both kinds: a procedure differs only in its RETURN (no value) and a function in the type of
its result and the RETURN that it needs at the top of its body."""

from dataclasses import dataclass, replace
from typing import cast
from ast_nodes import CallExpr, CallStmt, Declaration, FuncDecl, ProcDecl, ReturnStmt
from ast_walker import PURE_BUILTINS
from symbols import (StructRegistry, Symbol, SymbolTable, ProcTable, ProcSymbol, ScopedSymbolTable, SymbolLookup, SemType,
                     FuncTable, FuncSymbol)
from errors import SemanticError
from sema import DeclarationAnalyzer
from sema_expr import ExprTypeChecker
from sema_types import ExprType
from sema_shared import (
    array_field_addresses, raise_with_stmt_info, build_local_symtab, build_init_set, validate_body_exprs, check_stored_value,
    check_uninitialized, validate_poke_types, resolve_param_types, validate_call_arg_widths, check_default_values,
)


@dataclass
class AnalyzedProc:
    """Result of semantic analysis for a procedure."""
    ast: ProcDecl
    locals: list[Symbol]
    symtab: SymbolLookup


@dataclass
class AnalyzedFunc:
    """Result of semantic analysis for a function."""
    ast: FuncDecl
    locals: list[Symbol]
    symtab: SymbolLookup
    ret_type: SemType


class RoutineAnalyzer:
    """Signatures first (analyze_decl() for every routine), then the bodies (analyze())."""

    # The tables of the program; global_symtab: the global variables, constants and enums.
    def __init__(self, procs: ProcTable, funcs: FuncTable, global_symtab: SymbolTable,
                 struct_registry: StructRegistry) -> None:
        """Errors are reported at the nodes: the parser gives every routine and statement its place."""
        self.procs = procs
        self.funcs = funcs
        self.global_symtab = global_symtab
        self.struct_registry = struct_registry
        self.moved: list = []           # (old, new) statements rewritten by array_field_addresses(): for stmt_src

    # Type of the result of a function: a struct or a number / pointer.
    def return_type(self, func: FuncDecl) -> SemType:
        """func.ret_type as SemType; compiler_pipeline._enum_types() has replaced the name of an enum by its base type."""
        base, is_pointer = func.ret_type.base, func.ret_type.is_pointer
        struct_info = self.struct_registry.lookup(base.upper())
        return SemType(base=base, is_pointer=is_pointer, is_struct=struct_info is not None, struct_info=struct_info)

    # Register the signature of a procedure or function; a second routine of the same name is an error.
    def analyze_decl(self, routine: ProcDecl | FuncDecl) -> None:
        """Called for all routines before any body is analysed: a routine can be called in front of its declaration."""
        required: int = sum(1 for p in routine.params if p.default_value is None)
        ptypes = resolve_param_types(routine.params, self.struct_registry)
        try:
            if isinstance(routine, FuncDecl):
                self.funcs.define(FuncSymbol(routine.name, self.return_type(routine), len(routine.params), required, ptypes))
            else:
                self.procs.define(ProcSymbol(routine.name, len(routine.params), required, ptypes, routine.interrupt), node=routine)
        except SemanticError as e:
            raise SemanticError(e.message, node=routine)

    # The routine that a call statement names, with the checks of the number of its arguments.
    def _check_call(self, call: CallStmt) -> ProcSymbol | FuncSymbol | None:
        """A function can be called as a statement, its result is not used.  None for POKE, which is built in."""
        if call.name.upper() == "POKE":
            if len(call.args) != 2 or call.args[0] is None or call.args[1] is None:
                raise SemanticError("POKE() expects exactly two arguments: POKE(address, value)", node=call)
            return None
        if self.procs.defines(call.name):
            try:
                proc = self.procs.lookup(call.name, node=call)
            except SemanticError as e:
                raise SemanticError(e.message, node=call)
            if proc.interrupt:
                raise SemanticError(f"'{call.name}' is an interrupt handler (#INTERRUPT) and cannot be called", node=call)
            kind, routine = "Procedure", cast(ProcSymbol | FuncSymbol, proc)
        else:
            kind, routine = "Function", self.funcs.lookup(call.name, node=call)
        if len(call.args) < routine.required_params or len(call.args) > routine.param_count:
            n, given = routine.param_count, len(call.args)
            message = (f"{kind} '{call.name}' expects {n} parameter{'s' if n != 1 else ''}, "
                       f"but {given} {'were' if given != 1 else 'was'} provided")
            raise SemanticError(message, node=call.args[n] or call if given > n and kind == "Function" else call)
        return routine

    # Check the body of a procedure or function: parameters, default values, local variables, statements, calls.
    def analyze(self, routine: ProcDecl | FuncDecl) -> AnalyzedProc | AnalyzedFunc:
        """The analysis of the bodies starts when all signatures are known."""
        is_func: bool = isinstance(routine, FuncDecl)
        name: str = routine.name
        local_symtab = build_local_symtab(routine.params, name, self.struct_registry)
        check_default_values(ExprTypeChecker(self.global_symtab, self.funcs, self.struct_registry), routine.params,
                             resolve_param_types(routine.params, self.struct_registry),
                             f"{'function' if is_func else 'procedure'} '{name}'")
        decl_an = DeclarationAnalyzer(local_symtab, self.struct_registry, self.funcs,
                                      global_symtab=self.global_symtab)
        scoped = ScopedSymbolTable(self.global_symtab)              # locals first, then globals
        scoped.local = local_symtab
        locals_: list = []
        for d in routine.locals:                # (an initializer sees the locals above it)
            d = cast(Declaration, array_field_addresses(d, ExprTypeChecker(scoped, self.funcs, self.struct_registry), self.moved))
            decl_an.analyze(d)
            locals_.append(d)
        tc = ExprTypeChecker(scoped, self.funcs, self.struct_registry)
        body = array_field_addresses(routine.body, tc, self.moved)
        if body is not routine.body or any(a is not b for a, b in zip(locals_, routine.locals)):
            routine = replace(routine, body=body, locals=locals_)
        ret_type: SemType | None = self.return_type(routine) if isinstance(routine, FuncDecl) else None

        def validate_expr(expr, stmt, read_check_enabled: bool = True) -> ExprType:
            """Type check with the position of the statement for an error without one."""
            try:
                return tc.check(expr, read_check_enabled)
            except SemanticError as e:
                raise_with_stmt_info(e, stmt)

        def on_call_stmt(st: CallStmt, initialized: set[str]) -> None:
            """The routine and the number of the arguments, their widths, types and values (the checks of the widths and of
            POKE type every argument)."""
            if st.name.upper() in PURE_BUILTINS:          # CALL-3: as a statement the result of LOW(), PEEK() … is not used
                validate_expr(CallExpr(st.name, st.args, st.line, st.col, st.filename), st)
            else:
                callee = self._check_call(st)
                validate_poke_types(tc, st)
                if callee is not None:
                    validate_call_arg_widths(tc, st, callee.param_types, callee.name)
            for a in st.args:                   # (None: a skipped argument)
                try:
                    check_uninitialized(a, tc.symtab, name, initialized)
                except SemanticError as e:
                    raise_with_stmt_info(e, st)

        def on_return_stmt(st: ReturnStmt, _initialized: set[str]) -> None:
            """A procedure has no result; the value of a function has to fit its type."""
            if ret_type is None:
                if st.expr is not None:
                    raise SemanticError("RETURN in a procedure cannot have a value (only a function returns one)", node=st)
                return
            if st.expr is None:
                raise SemanticError("RETURN in function must have an expression", node=st)
            check_stored_value(st.expr, ret_type, tc.symtab, lambda e: validate_expr(e, st))     # (it type checks the value)

        validate_body_exprs(routine.body, build_init_set(routine.params, scoped.local, scoped, name), validate_expr,
                            tc.symtab, name, on_call_stmt=on_call_stmt, on_return_stmt=on_return_stmt)
        if isinstance(routine, FuncDecl):
            if not routine.pure_asm and not any(isinstance(st, ReturnStmt) for st in routine.body):
                raise SemanticError("FUNC must have RETURN", node=routine)
            return AnalyzedFunc(ast=routine, locals=list(local_symtab), symtab=scoped, ret_type=cast(SemType, ret_type))
        return AnalyzedProc(ast=routine, locals=list(local_symtab), symtab=scoped)
