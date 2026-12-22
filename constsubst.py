
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Constant substitution pass.

Replaces references to named constants (const identifiers, enum members)
with their literal values so that later constant folding can evaluate
the full expression at compile time.
"""

from dataclasses import replace

from ast_nodes import (
    CallExpr,
    Identifier,
    Expr,
    IntLiteral,
    UnaryExpr,
    BinaryExpr,
    BinOp,
    UnOp,
)

from symbols import Symbol, SymbolTable, find_enum
from errors import SemanticError

def subst_const(expr: Expr, symtab: SymbolTable) -> Expr:
    """Replace const identifiers in an expression with literal values."""
    # IDENTIFIER
    if isinstance(expr, Identifier):
        try:
            sym: Symbol = symtab.lookup(expr.name, node=expr)
        except SemanticError:
            return expr  # Unknown identifier — not a const; leave for codegen
        if sym.is_const:
            # Only substitute scalar consts; const arrays/structs keep their address semantics
            if sym.is_array or sym.type.is_struct:
                return expr
            assert sym.const_value is not None
            return IntLiteral(sym.const_value)
        return expr

    # ENUM MEMBER (FieldAccess with Identifier object)
    from ast_nodes import FieldAccess
    if isinstance(expr, FieldAccess) and isinstance(expr.object, Identifier):
        enum_def = find_enum(symtab, expr.object.name, expr.object)
        if enum_def is not None:        # (the semantic analysis has rejected an unknown member)
            return IntLiteral(enum_def['members'][expr.field.upper()])

    # SIZEOF(), and LOW() / HIGH() / LOWW() / HIGHW() of a constant: their values, so that a constant expression with
    # them is folded like one with numbers (it was computed in the width of its value: sizeof(p) / $80000001 was 3)
    if isinstance(expr, CallExpr) and expr.name.upper() in {"SIZEOF", "LOW", "HIGH", "LOWW", "HIGHW"}:
        from sema import const_literal
        try:
            return const_literal(expr, symtab)
        except SemanticError:
            return expr

    # UNARY
    if isinstance(expr, UnaryExpr):
        return replace(expr, expr=subst_const(expr.expr, symtab))

    # BINARY
    if isinstance(expr, BinaryExpr):
        from sema import const_literal, pointee_of_constant
        sizes = [pointee_of_constant(side, symtab) for side in (expr.left, expr.right)]
        if expr.op in (BinOp.ADD, BinOp.SUB) and sizes != [None, None]:
            # a constant pointer moves by elements (PTR-3): the value of the whole, or the pointer stays with its type
            try:
                return const_literal(expr, symtab)
            except SemanticError:
                left, right = (side if size is not None else subst_const(side, symtab) for side, size in zip((expr.left, expr.right), sizes))
                return replace(expr, left=left, right=right)
        return replace(expr, left=subst_const(expr.left, symtab), right=subst_const(expr.right, symtab))

    # literal or other node — return as-is; also p^: a constant pointer replaced by its number would lose its type (a number
    # cannot be dereferenced), the address code substitutes it itself
    return expr

