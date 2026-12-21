# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Types of values and objects."""
from dataclasses import dataclass, field
from math import prod


@dataclass(frozen=True)
class NumberKind:
    """size: 1, 2 or 4 bytes; 8 for a constant that fits into no type."""
    size: int

    def __str__(self) -> str:
        """As in the source."""
        return {1: "byte", 2: "word", 4: "long"}.get(self.size, "number above 32 bits")


@dataclass(frozen=True)
class PointerKind:
    """The address of something; the distance counts in elements of this type."""
    target: "Kind"
    size: int = 2

    def __str__(self) -> str:
        """As in the source."""
        return f"{self.target} ^"


@dataclass(eq=False)
class StructKind:
    """Two structs are different types, also with the same fields.  fields: name → (offset, kind)"""
    name: str
    union: bool
    fields: dict[str, tuple[int, "Kind"]] = field(default_factory=dict)
    size: int = 0

    def __str__(self) -> str:
        """Its name."""
        return f"struct {self.name}"


@dataclass(frozen=True)
class ArrayKind:
    """sizes: one for every dimension"""
    element: "Kind"
    sizes: tuple[int, ...]

    @property
    def size(self) -> int:
        """All bytes."""
        return self.element.size * prod(self.sizes)

    @property
    def row(self) -> "Kind":
        """What one index gives."""
        return ArrayKind(self.element, self.sizes[1:]) if len(self.sizes) > 1 else self.element

    def __str__(self) -> str:
        """As in the source."""
        return f"{self.element}{''.join(f'[{n}]' for n in self.sizes)}"


Kind = NumberKind | PointerKind | StructKind | ArrayKind

BYTE, WORD, LONG = NumberKind(1), NumberKind(2), NumberKind(4)
NUMBERS = {"BYTE": BYTE, "WORD": WORD, "LONG": LONG}


# Bytes that a constant needs.
def size_of_value(value: int) -> int:
    """A negative number down to -128 has 8 bits, -32768 16 bits (TYPE-5)."""
    return next((size for size in (1, 2, 4) if -(1 << 8 * size - 1) <= value < 1 << 8 * size), 8)
