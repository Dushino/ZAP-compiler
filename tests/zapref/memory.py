# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Memory of the interpreted program.

Every object has a memory of its own, its address is (object, offset) and not a number: where the compiler puts a variable
is not defined, so a program whose result depends on it ends with `Undefined`.  Only places with a fixed address have numbers."""
from dataclasses import dataclass
from typing import Iterable

from .kinds import Kind
from .report import Undefined


class Block:
    """Memory of one object.  A cell is a number, a part of an address, or None: nothing was written there."""

    def __init__(self, name: str, size: int) -> None:
        """name: for messages"""
        self.name, self.size = name, size
        self.cells: dict[int, "Cell"] = {}
        self.exists = True                  # False for a local variable while its routine does not run
        self.fill: "Cell | None" = None     # what a byte has before it is written: nothing, or 0 in a memory that starts with zeros

    def __repr__(self) -> str:
        """For messages."""
        return self.name


@dataclass(frozen=True)
class Address:
    """Blocks are compared by their identity."""
    block: Block
    offset: int

    def __str__(self) -> str:
        """For messages."""
        return f"@{self.block.name}+{self.offset}"


@dataclass(frozen=True)
class AddressByte:
    """One byte of an address: low(@x) is the number 0."""
    address: Address
    part: int


Cell = int | AddressByte
Value = int | Address | AddressByte

# The memory with numbers as addresses.
FIXED = Block("the memory", 0x10000)


@dataclass(frozen=True)
class Spot:
    """A place in memory with the type of the object that is there."""
    block: Block
    offset: int
    kind: Kind
    root: "tuple[Block, int] | None" = None     # beginning of the object behind the pointer that leads there; None: the compiler knows the place

    # A part of this object.
    def part(self, offset: int, kind: Kind) -> "Spot":
        """Offset in bytes from its beginning."""
        return Spot(self.block, self.offset + offset, kind, self.root)

    # True when the objects share some bytes, but do not begin at the same one.
    def overlaps_partly(self, other: "Spot") -> bool:
        """Only a block at the fixed addresses can be reached with several names."""
        first, second = sorted((self, other), key=lambda spot: spot.offset)
        return self.block is other.block and first.offset < second.offset < first.offset + first.kind.size

    @property
    def address(self) -> Value:
        """A number for the memory with numbers."""
        return self.offset & 0xFFFF if self.block is FIXED else Address(self.block, self.offset)


class Memory:
    """Reads and writes with a record of both, to find out whether the order of evaluation matters."""

    def __init__(self) -> None:
        """Nothing is recorded at first."""
        self.recording = 0                                              # number of open records
        self.undo: list[tuple[Block, int, Cell | None]] = []            # what the writes have replaced
        self.reads: list[tuple[Block, int]] = []
        self.values: list[Spot] = []                                    # places of the values that the current assignment reads

    # Check that an access stays inside of its object.
    @staticmethod
    def check_bounds(block: Block, offset: int, size: int) -> None:
        """What is behind an object is not defined (ARR-10), nor a local variable when its routine has ended (DECL-10)."""
        if not block.exists:
            raise Undefined(f"{block.name} does not exist when its routine does not run")
        if not 0 <= offset <= block.size - size:
            raise Undefined(f"access outside of {block.name}: byte {offset} to {offset + size - 1} of {block.size}")

    # Cells of a place.
    def cells(self, spot: Spot) -> list[Cell | None]:
        """None for those without a value."""
        block, offset, size = spot.block, spot.offset, spot.kind.size
        if block is FIXED:
            offset &= 0xFFFF
        self.check_bounds(block, offset, size)
        self.values.append(spot)
        if self.recording:
            self.reads += [(block, k) for k in range(offset, offset + size)]
        return [block.cells.get(k, block.fill) for k in range(offset, offset + size)]

    # Write cells to a place.
    def put(self, block: Block, offset: int, cells: Iterable[Cell | None]) -> None:
        """Copies of structs keep the parts that have no value."""
        cells = list(cells)
        if block is FIXED:
            offset &= 0xFFFF
        self.check_bounds(block, offset, len(cells))
        for k, cell in enumerate(cells, offset):
            if self.recording:
                self.undo.append((block, k, block.cells.get(k)))
            if cell is None:
                block.cells.pop(k, None)
            else:
                block.cells[k] = cell

    # Number or address at a place.
    def load(self, spot: Spot) -> Value:
        """All bytes need a value; the bytes of an address have to belong together."""
        cells = self.cells(spot)
        if None in cells:
            raise Undefined(f"{spot.block.name} is read before it has a value (byte {spot.offset + cells.index(None)})")
        return join([cell for cell in cells if cell is not None])

    # Store a number or an address.
    def store(self, spot: Spot, value: Value) -> None:
        """It is cut or extended to the size of the place."""
        self.put(spot.block, spot.offset, split(value, spot.kind.size))


# Bytes of a value.
def split(value: Value, size: int) -> list[Cell]:
    """Low byte first."""
    if isinstance(value, int):
        return [value >> 8 * k & 0xFF for k in range(size)]
    if isinstance(value, AddressByte):
        return [value, *[0] * (size - 1)]
    return [AddressByte(value, k) if k < 2 else 0 for k in range(size)]


# Value made of bytes.
def join(cells: list[Cell]) -> Value:
    """The opposite of split()."""
    if all(isinstance(cell, int) for cell in cells):
        return sum(cell << 8 * k for k, cell in enumerate(cells) if isinstance(cell, int))
    first = cells[0]
    if len(cells) == 1:
        return first
    if isinstance(first, AddressByte) and first.part == 0 and cells == split(first.address, len(cells)):
        return first.address
    if isinstance(first, AddressByte) and not any(cells[1:]):
        return first
    raise Undefined("the result depends on an address")
