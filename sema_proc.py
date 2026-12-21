
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


from dataclasses import dataclass
from typing import Any, cast
from ast_nodes import CallStmt, Declaration, FuncDecl, Parameter, ProcDecl, ReturnStmt
from ast_walker import walk_stmt
from symbols import StructRegistry, StructFieldInfo, Symbol, SymbolTable, ProcTable, ProcSymbol, ScopedSymbolTable, SymbolLookup
from errors import SemanticError
from sema import DeclarationAnalyzer
from sema_shared import (
    map_debug_line, attach_source_text, map_stmt_info,
    build_local_symtab, build_init_set,
    check_uninitialized, validate_body_exprs, validate_poke_types,
    resolve_param_types, validate_call_arg_widths, check_default_values,
)


@dataclass
class AnalyzedProc:
    """Result of semantic analysis for a procedure."""
    ast: ProcDecl
    locals: list[Symbol]
    symtab: SymbolLookup


class ProcAnalyzer:
    """Performs semantic analysis for procedures and their bodies."""
    def __init__(self, procs: ProcTable, debug_info: dict | None = None, struct_registry=None, func_table=None) -> None:
        """Initialize with procedure table and optional debug/struct info."""
        self.procs: ProcTable = procs
        self.debug = debug_info or {}
        self.struct_registry = struct_registry
        self.func_table = func_table
        # Track the currently-analyzed ProcDecl. May be None when no proc is active.
        self.current_proc: ProcDecl | FuncDecl | None = None

    def _map_debug_line(self, fname: str | None, line: int | None) -> int | None:
        """Map cleaned-source line numbers back to original file lines."""
        return map_debug_line(self.debug, fname, line)

    def _attach_source_text(self, err: SemanticError, fname: str | None) -> None:
        """Attach original source text to an error when available."""
        attach_source_text(self.debug, err, fname)

    def analyze_decl(self, proc: ProcDecl) -> None:
        """Register a procedure signature and enforce declaration rules."""
        required_params: int = sum(1 for p in proc.params if p.default_value is None)
        proc_src_map = self.debug.get('proc_src') or {}
        owner = None
        owner_is_module = False
        info = proc_src_map.get(proc.name)
        if info:
            owner = info[0]
            file_is_module_map = self.debug.get('file_is_module') or {}
            owner_is_module = file_is_module_map.get(owner, False)
        exported = True
        if owner_is_module and getattr(proc, 'noexport', False):
            exported = False
        try:
            ptypes = resolve_param_types(proc.params, self.struct_registry)
            psym = ProcSymbol(proc.name, len(proc.params), required_params, param_types=ptypes, owner_file=owner, exported=exported,
                              interrupt=proc.interrupt)
            self.procs.define(psym, node=proc)
        except SemanticError as e:
            proc_src_map = self.debug.get("proc_src") or {}
            info = proc_src_map.get(proc.name)
            if info:
                if len(info) == 3:
                    fname, line, _text = info
                    col = 1
                else:
                    fname, line, col, _text = info
                mapped_line = self._map_debug_line(fname, line)
                err = SemanticError(e.message, line=mapped_line, col=col)
                err.filename = fname
                self._attach_source_text(err, fname)
                raise err
            raise

    # Error at a statement, with its position in the original source.
    def _stmt_error(self, stmt: CallStmt | ReturnStmt, message: str) -> SemanticError:
        """Without debug information the position of the node is used."""
        info = map_stmt_info(self.debug, stmt)
        if not info:
            return SemanticError(message, node=stmt)
        fname, line, col = info
        err = SemanticError(message, line=line, col=col)
        err.filename = fname
        setattr(err, "_line_mapped", True)
        self._attach_source_text(err, fname)
        return err

    # Check all calls in the body of a procedure or function (they must refer to defined routines).
    def check_calls(self, routine: ProcDecl | FuncDecl) -> None:
        """Calls that are statements; function calls in expressions are checked with the types."""
        self.current_proc = routine
        for st in routine.body:
            walk_stmt(st, on_call_stmt=self.analyze_call)
        self.current_proc = None

    def analyze_call(self, call: CallStmt) -> None:
        """Validate a procedure or function call against the procedure/function table."""
        # Built-in statement commands — skip proc/func table lookup
        if call.name.upper() == "POKE":
            if len(call.args) != 2 or call.args[0] is None or call.args[1] is None:
                raise SemanticError("POKE() expects exactly two arguments: POKE(address, value)", node=call)
            return
        caller_file = None
        if self.current_proc is not None:
            proc_src_map = self.debug.get('proc_src') or {}
            cur_info = proc_src_map.get(self.current_proc.name)
            if cur_info:
                caller_file = cur_info[0]
        try:
            proc_sym: ProcSymbol = self.procs.lookup(call.name, caller_file=caller_file)
        except SemanticError as proc_error:
            # If not a procedure, try to find it as a function (functions can be
            # called without using the return value).
            if self.func_table is not None and not self.procs.defines(call.name):
                try:
                    fs = self.func_table.lookup(call.name, node=call)
                    if len(call.args) > fs.param_count:
                        extra_arg = call.args[fs.param_count]
                        _n, _g = fs.param_count, len(call.args)
                        raise SemanticError(
                            f"Function '{call.name}' expects {_n} parameter{'s' if _n != 1 else ''}, but {_g} {'were' if _g != 1 else 'was'} provided",
                            node=extra_arg
                        )
                    if len(call.args) < fs.required_params:
                        _n, _g = fs.param_count, len(call.args)
                        raise SemanticError(
                            f"Function '{call.name}' expects {_n} parameter{'s' if _n != 1 else ''}, but {_g} {'were' if _g != 1 else 'was'} provided",
                            node=call
                        )
                    return
                except SemanticError:
                    raise
                except KeyError:
                    pass

            raise self._stmt_error(call, proc_error.message)

        if proc_sym.interrupt:
            raise self._stmt_error(call, f"'{call.name}' is an interrupt handler (#INTERRUPT) and cannot be called")
        if len(call.args) < proc_sym.required_params or len(call.args) > proc_sym.param_count:
            _n, _g = proc_sym.param_count, len(call.args)
            msg: str = (
                f"Procedure '{call.name}' expects {_n} parameter{'s' if _n != 1 else ''}, "
                f"but {_g} {'were' if _g != 1 else 'was'} provided"
            )
            raise self._stmt_error(call, msg)

    def analyze_proc(
        self,
        proc: ProcDecl,
        global_symtab: SymbolTable
        ) -> 'AnalyzedProc':
        """Analyze a procedure body and build a scoped symbol table."""

        # Build local symbol table and register all parameters.
        local_symtab = build_local_symtab(proc.params, proc.name, self.struct_registry, self.debug)

        if self.func_table is not None:
            from sema_expr import ExprTypeChecker
            check_default_values(ExprTypeChecker(global_symtab, self.func_table, self.struct_registry), proc.params,
                                 resolve_param_types(proc.params, self.struct_registry), f"procedure '{proc.name}'")

        # Analyze local variable declarations.
        decl_an = DeclarationAnalyzer(
            local_symtab,
            cast(StructRegistry, self.struct_registry),
            self.func_table,
            global_symtab=global_symtab,
        )
        for d in proc.locals:
            decl_an.analyze(d)

        # Scoped lookup: locals first, then globals.
        scoped = ScopedSymbolTable(global_symtab)
        scoped.local = local_symtab

        # Type-check expressions in the body.
        if self.func_table is not None:
            from sema_expr import ExprTypeChecker
            tc = ExprTypeChecker(scoped, self.func_table, self.struct_registry)

            def _validate_expr(expr, stmt=None, read_check_enabled=True):
                """Type-check expr, mapping any error to the enclosing statement's location."""
                try:
                    return tc.check(expr, read_check_enabled)
                except SemanticError as e:
                    if stmt is not None:
                        info = map_stmt_info(self.debug, stmt)
                        if info and getattr(e, "filename", None) is None:
                            fname, line, col = info
                            e_line = getattr(e, "line", None)
                            if e_line is not None:
                                orig_map = (self.debug.get("orig_line_map_per_file") or {}).get(fname)
                                if orig_map and isinstance(e_line, int) and 1 <= e_line <= len(orig_map):
                                    e_line = orig_map[e_line - 1]
                            else:
                                e_line = line
                            err_col = getattr(e, "col", None) or col
                            err = SemanticError(e.message, line=e_line, col=err_col)
                            err.filename = fname
                            setattr(err, "_line_mapped", True)
                            attach_source_text(self.debug, err, fname)
                            raise err
                    raise

            def _get_callee_param_types(name):
                """Look up param_types for a proc or func callee by name."""
                proc_src_map = self.debug.get('proc_src') or {}
                cur_info = proc_src_map.get(proc.name)
                _caller_file = cur_info[0] if cur_info else None
                try:
                    ps = self.procs.lookup(name, caller_file=_caller_file)
                    return ps.param_types, ps.name
                except (SemanticError, KeyError):
                    pass
                if self.func_table is not None:
                    try:
                        fs = self.func_table.lookup(name)
                        return fs.param_types, fs.name
                    except (SemanticError, KeyError):
                        pass
                return None, name

            def _on_call_stmt(st, cur_initialized):
                """Validate each proc call argument for uninitialized reads and width mismatches."""
                validate_poke_types(tc, st)
                # Validate argument widths against parameter types
                ptypes, cname = _get_callee_param_types(st.name)
                if ptypes:
                    validate_call_arg_widths(tc, st, ptypes, cname)
                from ast_nodes import StructLiteral
                for a in st.args:
                    if a is None:
                        continue
                    try:
                        if not isinstance(a, StructLiteral):
                            tc.check(a)
                        check_uninitialized(a, tc.symtab, proc.name, cur_initialized)
                    except SemanticError as e:
                        info = map_stmt_info(self.debug, st)
                        if info and getattr(e, "filename", None) is None:
                            fname, line, col = info
                            e_line = getattr(e, "line", None)
                            if e_line is not None:
                                orig_map = (self.debug.get("orig_line_map_per_file") or {}).get(fname)
                                if orig_map and isinstance(e_line, int) and 1 <= e_line <= len(orig_map):
                                    e_line = orig_map[e_line - 1]
                            else:
                                e_line = line
                            err_col = getattr(e, "col", None) or col
                            err = SemanticError(e.message, line=e_line, col=err_col)
                            err.filename = fname
                            setattr(err, "_line_mapped", True)
                            attach_source_text(self.debug, err, fname)
                            raise err
                        raise

            def _on_return_stmt(st, _cur_initialized):
                """A procedure has no result."""
                if st.expr is not None:
                    raise self._stmt_error(st, "RETURN in a procedure cannot have a value (only a function returns one)")

            init_set = build_init_set(proc.params, scoped.local, scoped, proc.name)
            validate_body_exprs(
                proc.body, init_set, _validate_expr, tc.symtab, self.debug, proc.name,
                on_call_stmt=_on_call_stmt,
                on_return_stmt=_on_return_stmt,
            )

        self.check_calls(proc)

        return AnalyzedProc(
            ast=proc,
            locals=list(local_symtab),
            symtab=scoped
        )
