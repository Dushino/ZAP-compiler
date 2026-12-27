# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Semantic analysis of procedures and functions: signatures, parameters, local variables, statements.

A procedure differs from a function only in its RETURN (no value) and in the missing type of its result."""

from dataclasses import dataclass, field, replace
from typing import cast

from ast_nodes import (
    AsmBlock, AssignStmt, BinaryExpr, BreakStmt, CallExpr, CallStmt, ContinueStmt, Declaration, ErrorDirective, ForStmt, Identifier, IfStmt,
    InfoDirective, RepeatUntilStmt, ReturnStmt, RoutineDecl, SwitchStmt, WarningDirective, WhileStmt,
)
from ast_walker import PURE_BUILTINS, asm_names
from constfold import const_value, fitting_value, value_in
from errors import SemanticError
from sema import analyze_declaration
from sema_expr import ExprTypeChecker
from sema_shared import (
    array_field_addresses, case_label_value, check_array_assignment, check_call, check_comparison, check_for_bounds, check_is_value,
    check_param_value, check_poke, check_stored_value, check_target, is_array_name, read_names,
)
from sema_types import ExprKind, ExprType
from symbols import RoutineSymbol, ScopedSymbolTable, SemType, Symbol, SymbolTable


@dataclass
class AnalyzedRoutine:
    """A procedure or function that sema has checked."""
    ast: RoutineDecl
    locals: list[Symbol]                    # parameters and local variables
    symtab: ScopedSymbolTable
    ret_type: SemType | None = None         # None for a procedure
    result: Symbol | None = None            # the buffer for the result of a struct function (compiler_pipeline.py)


# Signature of a procedure or function.
def declare_routine(routine: RoutineDecl, symtab: SymbolTable) -> None:
    """For all routines before any body is analysed: a routine can be called in front of its declaration."""
    types = [symtab.structs.type_of(p.type.base, p.type.is_pointer) for p in routine.params]
    result = symtab.structs.type_of(routine.ret_type.base, routine.ret_type.is_pointer) if routine.ret_type is not None else None
    required: int = sum(p.default_value is None for p in routine.params)
    symtab.routines[routine.name] = RoutineSymbol(routine.name, types, required, result, routine.interrupt)


# A procedure or function: parameters, default values, local variables, statements.
def analyze_routine(routine: RoutineDecl, symtab: SymbolTable) -> AnalyzedRoutine:
    """symtab: the global table, with the signatures of all routines."""
    signature: RoutineSymbol = symtab.routines[routine.name]
    _check_default_values(routine, signature.param_types, ExprTypeChecker(symtab))
    scope = ScopedSymbolTable(symtab, SymbolTable(routine.name))
    for param, t in zip(routine.params, signature.param_types):         # (the parser rejects a second one of the same name)
        scope.local.define(Symbol(param.name, t, proc_name=routine.name, is_read_only=param.is_const))
    declarations: list = []
    for d in routine.locals:                    # (an initializer sees the locals above it)
        declarations.append(array_field_addresses(d, ExprTypeChecker(scope)))
        analyze_declaration(cast(Declaration, declarations[-1]), scope)
    tc = ExprTypeChecker(scope)
    routine = replace(routine, body=array_field_addresses(routine.body, tc), locals=declarations)
    _BodyChecker(tc, routine.name, signature.ret_type).check_routine(routine)
    if signature.ret_type is not None and not routine.pure_asm and not any(isinstance(st, ReturnStmt) for st in routine.body):
        raise SemanticError("FUNC must have RETURN", node=routine)
    return AnalyzedRoutine(routine, list(scope.local), scope, signature.ret_type)


# Default values of parameters.
def _check_default_values(routine: RoutineDecl, types: list[SemType], tc: ExprTypeChecker) -> None:
    """Parameters with defaults come last; a default value is an expression in the global scope and follows the rules of an argument."""
    has_default: bool = False
    for param, t in zip(routine.params, types):
        if param.default_value is not None:
            has_default = True
            check_param_value(param.default_value, t, tc, f"Default value of parameter '{param.name}'")
        elif has_default:
            raise SemanticError(f"In {routine.kind} '{routine.name}': non-default parameter '{param.name}' "
                                f"cannot follow parameters with default values", node=param)


@dataclass
class _Exits:
    """Where BREAK and CONTINUE lead: a loop has both, a switch its own BREAK and the CONTINUE of the loop around it, the body of a
    routine none (WHILE-5).  The lists collect the variables that have a value there."""
    breaks: list[set[str]] | None = field(default_factory=list)
    continues: list[set[str]] | None = field(default_factory=list)


class _BodyChecker:
    """The statements of a routine: types, targets, calls and the local variables that have a value (DECL-11).

    The methods get the names of the variables that have a value in front of a statement and return those behind it.  Behind
    RETURN, BREAK and CONTINUE every one counts: no path leads there."""

    def __init__(self, tc: ExprTypeChecker, name: str, ret_type: SemType | None) -> None:
        """tc: type checker of the scope of the routine; ret_type: None for a procedure."""
        self.tc: ExprTypeChecker = tc
        self.symtab: ScopedSymbolTable = cast(ScopedSymbolTable, tc.symtab)
        self.name: str = name
        self.ret_type: SemType | None = ret_type
        self.all: set[str] = {sym.name for sym in self.symtab.local}

    # The whole routine.
    def check_routine(self, routine: RoutineDecl) -> None:
        """The parameters have a value; the initializers run first, in the order of the declarations: they may read the parameters
        and every variable that _needs_value() leaves out.  That of a static variable runs at the start of the program (STATIC-7)."""
        known: set[str] = {param.name for param in routine.params}
        for sym in self.symtab.local:
            self._read(sym.init, set() if sym.is_static else known, sym.is_static)
        self._check(routine.body, known, _Exits(None, None))

    # A list of statements.
    def _check(self, statements: list, known: set[str], exits: _Exits) -> set[str]:
        """An error without a place gets that of its statement."""
        for st in statements:
            try:
                known = self._CHECKS[type(st)](self, st, known, exits)
            except SemanticError as e:
                if not e.filename:
                    raise SemanticError(e.message, node=st)
                raise
        return known

    # An expression that is read.
    def _read(self, expr, known: set[str], at_start: bool = False) -> None:
        """The local variables in it have a value; at_start: at the start of the program."""
        for name in read_names(expr):
            sym: Symbol = self.symtab.lookup(name.name)
            if sym.proc_name and sym.name not in known and _needs_value(sym, at_start):
                raise SemanticError(f"Use of uninitialized variable '{sym.name}'", node=name)

    # A condition or a bound.
    def _check_number(self, expr, known: set[str], what: str, width: int = 1) -> ExprType:
        """It cannot be a struct, and a constant has at most 32 bits (EXPR-8).  width: in which it is computed at least."""
        t: ExprType = self.tc.check(expr)
        check_is_value(t.sem_type, expr, what)
        if t.value is not None:
            fitting_value(const_value(value_in(t.value, width), 4), 4, expr)
        self._read(expr, known)
        return t

    # a = b
    def _assign(self, st: AssignStmt, known: set[str], _exits: _Exits) -> set[str]:
        """A variable has a value then.  Arrays and structs count as initialized, for p^ and p[i] the pointer is read."""
        target: ExprType = check_target(st.lhs, self.tc)
        check_array_assignment(st.lhs, st.rhs, target, self.symtab)
        check_stored_value(st.rhs, target.sem_type, self.tc)
        if target.sem_type.is_pointer and isinstance(st.rhs, BinaryExpr) and st.rhs.left is st.lhs and self.tc.check(st.rhs).kind == ExprKind.VALUE:
            raise SemanticError("A pointer can only be moved by a number, not by a pointer", node=st.rhs.right)     # `p -= q` (as in C)
        self._read(st.rhs, known)
        place = st.lhs
        if not isinstance(place, Identifier):
            self._read(place, known)            # indices and pointers of the target are read
        return known | {place.name} if isinstance(place, Identifier) else known

    # A call as a statement.
    def _call(self, st: CallStmt, known: set[str], _exits: _Exits) -> set[str]:
        """As a statement the result of LOW(), PEEK() … is not used (CALL-3)."""
        call = CallExpr(st.name, st.args, st.line, st.col, st.filename)
        if st.name in PURE_BUILTINS:
            self.tc.check(call)
        elif st.name == "POKE":
            check_poke(st, self.tc)
        else:
            check_call(st, self.tc)
        self._read(call, known)
        return known

    # return, return e
    def _return(self, st: ReturnStmt, known: set[str], _exits: _Exits) -> set[str]:
        """A procedure has no result; the value of a function has to fit its type."""
        if self.ret_type is None and st.expr is not None:
            raise SemanticError("RETURN in a procedure cannot have a value (only a function returns one)", node=st)
        if self.ret_type is not None:
            if st.expr is None:
                raise SemanticError("RETURN in function must have an expression", node=st)
            check_stored_value(st.expr, self.ret_type, self.tc)
            self._read(st.expr, known)
        return self.all

    # asm … end asm
    def _asm(self, st: AsmBlock, known: set[str], _exits: _Exits) -> set[str]:
        """What the block does with a variable is not known: naming it counts as writing it."""
        own: str = f"{self.name}$"
        return known | {name.removeprefix(own) for name in asm_names(st.text) if name.startswith(own)}

    # break
    def _break(self, st: BreakStmt, known: set[str], exits: _Exits) -> set[str]:
        """Of the innermost loop or switch."""
        if exits.breaks is None:
            raise SemanticError("BREAK outside of loop or switch", node=st)
        exits.breaks.append(known)
        return self.all

    # continue
    def _continue(self, st: ContinueStmt, known: set[str], exits: _Exits) -> set[str]:
        """Of the innermost loop."""
        if exits.continues is None:
            raise SemanticError("CONTINUE outside of loop", node=st)
        exits.continues.append(known)
        return self.all

    # if … else … end
    def _if(self, st: IfStmt, known: set[str], exits: _Exits) -> set[str]:
        """What both branches know."""
        self._check_number(st.cond, known, "Condition")
        return self._check(st.then_body, known, exits) & self._check(st.else_body, known, exits)

    # while … end
    def _while(self, st: WhileStmt, known: set[str], _exits: _Exits) -> set[str]:
        """The body may not run at all."""
        self._check_number(st.cond, known, "Condition")
        self._check(st.body, known, _Exits())
        return known

    # repeat … until
    def _repeat(self, st: RepeatUntilStmt, known: set[str], _exits: _Exits) -> set[str]:
        """The body runs at least once: to its end, to a CONTINUE or to a BREAK."""
        breaks: list[set[str]] = []
        continues: list[set[str]] = []
        known = self._check(st.body, known, _Exits(breaks, continues)).intersection(*continues)
        self._check_number(st.cond, known, "Condition")
        return known.intersection(*breaks)

    # for v = a to b step c … end
    def _for(self, st: ForStmt, known: set[str], _exits: _Exits) -> set[str]:
        """The start is assigned first: the bound, the step and the body can read the variable (FOR-6)."""
        var: ExprType = check_target(st.var, self.tc)
        if is_array_name(st.var, var, self.symtab) or var.sem_type.is_struct_value:     # (FOR-8)
            raise SemanticError("FOR loop variable must be a number or a pointer", node=st.var)
        check_stored_value(st.start, var.sem_type, self.tc)
        self._read(st.start, known)
        known = known | {st.var.name}
        end: ExprType = self._check_number(st.end, known, "FOR bound", var.sem_type.width).read()
        check_comparison(var, st.var, end, st.end, st.end)          # (the loop compares them, PTR-10)
        if st.step is not None:
            step: ExprType = self._check_number(st.step, known, "FOR step", var.sem_type.width).read()
            if step.kind == ExprKind.ADDR:
                raise SemanticError("FOR step must be a number, not an address", node=st.step)
            if var.kind == ExprKind.ADDR:                           # (p = p + step)
                self.tc.check_not_long(st.step, step, "Offset of a pointer")
        self._check(st.body, known, _Exits())
        check_for_bounds(st, var.sem_type, self.symtab)
        return known

    # switch … case … default … end
    def _switch(self, st: SwitchStmt, known: set[str], exits: _Exits) -> set[str]:
        """A case is entered with the selector or from the case above it.  Without DEFAULT the switch may do nothing."""
        t: ExprType = self._check_number(st.expr, known, "SWITCH expression")
        if is_array_name(st.expr, t, self.symtab):
            raise SemanticError("SWITCH expression must be a value", node=st.expr)
        labels: set[int] = set()
        breaks: list[set[str]] = []
        behind: set[str] = known                # state at the end of the last case
        for case in st.cases:
            for label in case.labels:
                value: int = case_label_value(label, t.sem_type, self.symtab)
                self.tc.check(label)                    # (the rules of the operators and of LOW() …)
                if value in labels:
                    raise SemanticError("Duplicate CASE label", node=label)
                labels.add(value)
            behind = self._check(case.body, known, _Exits(breaks, exits.continues))
        defaults: int = sum(case.is_default for case in st.cases)
        if defaults > 1:
            raise SemanticError("Duplicate DEFAULT in SWITCH", node=st)
        return behind.intersection(*breaks) if defaults else known

    # .error and similar directives
    def _directive(self, _st, known: set[str], _exits: _Exits) -> set[str]:
        """Nothing to check."""
        return known

    _CHECKS = {AssignStmt: _assign, CallStmt: _call, ReturnStmt: _return, AsmBlock: _asm, BreakStmt: _break, ContinueStmt: _continue,
               IfStmt: _if, WhileStmt: _while, RepeatUntilStmt: _repeat, ForStmt: _for, SwitchStmt: _switch,
               ErrorDirective: _directive, WarningDirective: _directive, InfoDirective: _directive}


# A local variable that must be assigned before it is read.
def _needs_value(sym: Symbol, at_start: bool) -> bool:
    """Not one with an initializer, unless it has not run (at_start); no constant, nothing with a fixed address, no array and no struct
    (DECL-12; a pointer to a struct is a pointer like any other)."""
    if sym.is_const or sym.is_static or sym.address is not None or sym.is_array or sym.type.is_struct_value:
        return False
    return at_start or sym.init is None
