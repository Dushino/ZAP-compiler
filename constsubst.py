
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Constant substitution pass.

Replaces references to named constants (const identifiers, enum members)
with their literal values so that later constant folding can evaluate
the full expression at compile time.
"""

from ast_nodes import (
    Identifier,
    Expr,
    IntLiteral,
    UnaryExpr,
    BinaryExpr,
    BinOp,
    DerefExpr,
    UnOp,
)

from symbols import Symbol, SymbolTable
from errors import SemanticError

# In arithmetic an array name means the address of the array: arr + i → @arr + i.
def _array_name_to_address(expr: Expr, symtab: SymbolTable) -> Expr:
    """Code generation would otherwise load the first bytes of the array as a pointer."""
    if isinstance(expr, Identifier):
        try:
            if symtab.lookup(expr.name, node=expr).is_array:
                return UnaryExpr(UnOp.ADDROF, expr, line=expr.line, col=expr.col, filename=expr.filename)
        except SemanticError:
            pass
    return expr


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
        enum_name = expr.object.name.upper()
        # Lookup enum definitions starting from current scope
        enums = getattr(symtab, '_enums', None)
        if enums is None:
            parent = getattr(symtab, 'parent', None)
            if parent is not None:
                enums = getattr(parent, '_enums', None)
        if enums and enum_name in enums:
            members = enums[enum_name]['members']
            mname = expr.field.upper()
            if mname in members:
                return IntLiteral(members[mname])

    # UNARY
    if isinstance(expr, UnaryExpr):
        return UnaryExpr(
            expr.op,
            subst_const(expr.expr, symtab)
        )

    # BINARY
    if isinstance(expr, BinaryExpr):
        left, right = subst_const(expr.left, symtab), subst_const(expr.right, symtab)
        if expr.op in (BinOp.ADD, BinOp.SUB):
            left, right = _array_name_to_address(left, symtab), _array_name_to_address(right, symtab)
        return BinaryExpr(left, expr.op, right)

    # DEREF — the pointer stays as written: a constant pointer replaced by its number would
    # lose its type (a number cannot be dereferenced); the address code substitutes it itself
    if isinstance(expr, DerefExpr):
        return expr

    # literal or other node — return as-is
    return expr

