
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Dead code of a routine (PROG-1): branches with a constant condition, statements behind return, break and continue."""

from ast_nodes import BreakStmt, ContinueStmt, IfStmt, IntLiteral, ReturnStmt, WhileStmt
from ast_walker import map_bodies
from constants import subst_const
from constfold import const_is_true, fold_expr
from symbols import ScopedSymbolTable


# The statements of a block that can run.
def live_statements(stmts: list, symtab: ScopedSymbolTable) -> list:
    """An IF with a constant condition is replaced by the branch that runs, a WHILE with a false one is left out."""
    live: list = []
    for stmt in stmts:
        cond = fold_expr(subst_const(stmt.cond, symtab)) if isinstance(stmt, (IfStmt, WhileStmt)) else None
        if not isinstance(cond, IntLiteral) or isinstance(stmt, WhileStmt) and const_is_true(cond):
            live.append(map_bodies(stmt, lambda body: live_statements(body, symtab)))
        elif isinstance(stmt, IfStmt):
            live += live_statements(stmt.then_body if const_is_true(cond) else stmt.else_body, symtab)
        if live and isinstance(live[-1], (ReturnStmt, BreakStmt, ContinueStmt)):
            break
    return live
