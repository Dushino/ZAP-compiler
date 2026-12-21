# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""The parts of a program, as the grammar (docs/grammar.ebnf) names them."""
from dataclasses import dataclass, field

from .report import Place


@dataclass(eq=False)
class Node:
    """Nodes are compared by their identity: the checker remembers what it found out about them."""
    place: Place


# ---------------------------------------------------------------------------------------------------- expressions

@dataclass(eq=False)
class Expr(Node):
    """Every expression."""


@dataclass(eq=False)
class Number(Expr):
    """Also a character."""
    value: int


@dataclass(eq=False)
class Text(Expr):
    """The characters without the 0 at the end."""
    codes: bytes


@dataclass(eq=False)
class Name(Expr):
    """Upper case."""
    name: str


@dataclass(eq=False)
class Unary(Expr):
    """- ! ~ @"""
    op: str
    operand: Expr


@dataclass(eq=False)
class Binary(Expr):
    """The place is that of the operator."""
    op: str
    left: Expr
    right: Expr


@dataclass(eq=False)
class Index(Expr):
    """base[index]"""
    base: Expr
    index: Expr


@dataclass(eq=False)
class Field(Expr):
    """base.name, also Enum.MEMBER"""
    base: Expr
    name: str


@dataclass(eq=False)
class Deref(Expr):
    """base^"""
    base: Expr


@dataclass(eq=False)
class Call(Expr):
    """An argument that is left out is None."""
    name: str
    args: list[Expr | None]


@dataclass(eq=False)
class List(Expr):
    """{ values } or { .FIELD = value }"""
    values: list[Expr]
    field: str = ""


# ---------------------------------------------------------------------------------------------------- statements

@dataclass(eq=False)
class Statement(Node):
    """Every statement."""


@dataclass(eq=False)
class Assign(Statement):
    """op: empty for `=`, `+` for `+=`"""
    target: Expr
    op: str
    value: Expr


@dataclass(eq=False)
class CallStatement(Statement):
    """The result of a function is not used."""
    call: Call


@dataclass(eq=False)
class Return(Statement):
    """Without a value in a procedure."""
    value: Expr | None


@dataclass(eq=False)
class If(Statement):
    """`elseif` is another pair; the condition of `else` is None."""
    parts: list[tuple[Expr | None, list[Statement]]]


@dataclass(eq=False)
class While(Statement):
    """while … end"""
    condition: Expr
    body: list[Statement]


@dataclass(eq=False)
class Repeat(Statement):
    """repeat … until"""
    body: list[Statement]
    condition: Expr


@dataclass(eq=False)
class For(Statement):
    """for variable = start to bound step step"""
    variable: Name
    start: Expr
    bound: Expr
    step: Expr | None
    body: list[Statement]


@dataclass(eq=False)
class Switch(Statement):
    """The label of `default` is None."""
    value: Expr
    clauses: list[tuple[Expr | None, list[Statement]]]


@dataclass(eq=False)
class Jump(Statement):
    """BREAK or CONTINUE"""
    kind: str


@dataclass(eq=False)
class Asm(Statement):
    """Assembler text."""
    text: str


@dataclass(eq=False)
class Message(Statement):
    """.error, .warning, .info"""
    kind: str
    text: str


# ---------------------------------------------------------------------------------------------------- declarations

@dataclass(eq=False)
class TypeName(Node):
    """BYTE, WORD, LONG or the name of a struct or union."""
    name: str
    pointer: bool = False


@dataclass(eq=False)
class Variable(Node):
    """A variable, constant, parameter or field.  sizes: None in `[]`, the whole list is empty without brackets."""
    name: str
    type: TypeName
    sizes: list[Expr | None] = field(default_factory=list)
    address: Expr | None = None
    initial: Expr | None = None
    prefixes: frozenset[str] = frozenset()              # CONST STATIC VOLATILE PORT
    modifiers: frozenset[str] = frozenset()


@dataclass(eq=False)
class Enum(Node):
    """base: BYTE, WORD, or what the user has written"""
    name: str
    base: str
    members: list[tuple[str, Expr | None, Place]]
    modifiers: frozenset[str] = frozenset()


@dataclass(eq=False)
class Struct(Node):
    """Also a union."""
    name: str
    union: bool
    port: bool
    fields: list[Variable]
    modifiers: frozenset[str] = frozenset()


@dataclass(eq=False)
class Routine(Node):
    """result: None for a procedure.  asm: the body of an #ASM routine."""
    name: str
    result: TypeName | None
    params: list[Variable]
    modifiers: frozenset[str]
    locals: list[Variable]
    body: list[Statement]
    asm: str | None = None


@dataclass(eq=False)
class Directive(Node):
    """Outside of routines: .include, .module, .incbin and the messages."""
    kind: str
    text: str


Declaration = Variable | Enum | Struct | Routine | Directive
