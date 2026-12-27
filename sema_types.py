# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""What the type check knows about an expression."""

from dataclasses import dataclass
from enum import Enum, auto

from ast_nodes import IntLiteral
from constfold import Constant
from symbols import BYTE, WORD, SemType


class ExprKind(Enum):
    """What an expression is."""
    VALUE = auto()          # a number or a struct
    ADDR = auto()           # an address: a pointer variable, an array, a row, an array field, a string, @x
    LVALUE = auto()         # an element, a field or p^: a place in memory


@dataclass(frozen=True)
class ExprType:
    """Type and kind of an expression."""
    sem_type: SemType
    kind: ExprKind
    value: Constant | None = None           # of a constant

    # The value that is known at compile time.
    @property
    def constant(self) -> IntLiteral | None:
        """None also for a constant that depends on the width of the expression around it (CONST-13)."""
        return self.value if isinstance(self.value, IntLiteral) else None

    # What reading the expression gives.
    def read(self) -> "ExprType":
        """The value of a place; a pointer read from a field or an element is an address like a pointer variable."""
        if self.kind != ExprKind.LVALUE:
            return self
        return ExprType(self.sem_type, ExprKind.ADDR if self.sem_type.is_pointer else ExprKind.VALUE)


BYTE_VALUE, WORD_VALUE = ExprType(BYTE, ExprKind.VALUE), ExprType(WORD, ExprKind.VALUE)
