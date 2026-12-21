
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


from dataclasses import dataclass, field
from enum import Enum, auto

from ast_nodes import IntLiteral
from symbols import SemType


class ExprKind(Enum):
    """Classify expression result as value, address, or lvalue."""
    VALUE = auto()
    ADDR = auto()
    LVALUE = auto()


@dataclass(frozen=True)
class ExprType:
    """Typed expression result with semantic type and value category."""
    sem_type: SemType     # byte / word / pointer
    kind: ExprKind        # VALUE / ADDR / LVALUE
    constant: IntLiteral | None = field(default=None, compare=False)    # the value that is known at compile time

    @property
    def width(self) -> int:
        return self.sem_type.width

    def get_size(self) -> int:
        return self.sem_type.width


