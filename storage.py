# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

"""storage.py — where the variables of the program are.

A place is the memory of one variable, or of local variables that are never needed at the same time (Symbol.shared_slot,
see compiler_pipeline.share_locals_liveness).  Behind the temporaries of the compiler the zero page gets, in this order:

    0. the places that local scalars share, and 1. the variables with #ZP: an error when there is no room;
    2. pointers, 3. arrays of pointers, 4. the other scalars: while there is room, the most used ones first
       (Symbol.zp_priority);
    5. hidden pointers and offsets of loops, which only make the code faster (codegen_loops.py): a pointer without room
       is not used and needs no memory at all.

Everything else is in BSS: arrays, structs, variables with #BSS and what found no room."""

import re
from dataclasses import dataclass, field
from typing import Iterable

from errors import CompileError
from symbols import Symbol

_END = 256                                      # of the zero page
_SHARED, _FORCED, _POINTER, _POINTERS, _SCALAR, _LOOP, _BSS = range(7)
_EQUATE = re.compile(r"(\S+)\s*= (__LVSLOT_\d+)")          # a variable in a shared place, see CodeGen.emit_equate()
_TITLES = ("Shared places of local variables", "Byte variables", "Word variables", "Long variables", "Struct variables",
           "Pointers", "Arrays of pointers", "Arrays")


@dataclass
class Place:
    """The variables have the same size and the same kind."""
    label: str
    symbols: list[Symbol] = field(default_factory=list)

    # Bytes.
    @property
    def size(self) -> int:
        """Of every variable in it."""
        return self.symbols[0].size

    # When its turn for the zero page comes (see module docstring).
    @property
    def rank(self) -> int:
        """A hidden pointer that shares the place of a pointer of the program does not count."""
        sym = next((s for s in self.symbols if not s.is_loop_pointer), None)
        if sym is None:
            return _LOOP
        if sym.force_zp or sym.always_outside:
            return _FORCED if sym.force_zp else _BSS
        if sym.type.is_pointer:
            return _POINTERS if sym.is_array else _POINTER
        return _SHARED if sym.shared_slot else _SCALAR

    # Index of the group in the output.
    @property
    def group(self) -> int:
        """See _TITLES."""
        sym = self.symbols[0]
        if sym.shared_slot:
            return 0
        if sym.type.is_pointer:
            return 6 if sym.is_array else 5
        return 7 if sym.is_array else 4 if sym.type.is_struct else {1: 1, 2: 2, 4: 3}[self.size]


class Storage:
    """All places of the program."""

    def __init__(self, symbols: Iterable[Symbol], zp_start: int) -> None:
        """zp_start: the first address of the zero page that the program can use.  Constants and variables with a fixed address
        need no place."""
        self.zp_start = zp_start
        places: dict[str, Place] = {}
        for sym in symbols:
            if not sym.is_const and sym.address is None:
                places.setdefault(sym.place, Place(sym.place)).symbols.append(sym)
        self.places = list(places.values())

    # Choose the variables for the zero page (Symbol.in_zeropage); False when something had to stay outside.
    def assign(self, temporaries: int, certain: bool) -> bool:
        """temporaries: bytes that the compiler needs itself; certain: this is their exact number.  Otherwise it is too high, and
        a #ZP variable without room is no error yet."""
        used = self.zp_start + temporaries
        complete = used <= _END
        for place in sorted(self.places, key=lambda p: (p.rank, -sum(s.zp_priority for s in p.symbols))):
            rank = place.rank
            fits = used + place.size <= _END
            if rank == _FORCED and not fits and certain:
                raise CompileError(f"Zero page full: '#ZP' variable '{place.symbols[0].name}' ({place.size} bytes) cannot fit — "
                                   f"only {max(0, _END - used)} bytes free in ZP range ${self.zp_start:02X}-$FF")
            inside = rank == _SHARED or fits and rank != _BSS
            for sym in place.symbols:
                sym.in_zeropage = inside
            used += place.size * inside
            complete = complete and (fits or rank == _BSS)
        return complete

    # Leave out the local variables in shared places and the transient variables that the finished code does not use: their equates, and places
    # without a variable.
    def leave_out_unused(self, code: list[str]) -> None:
        """Such a variable is only in registers, or nobody needs its value.  A hidden pointer that found no room in zero page is not used."""
        used = set(re.findall(r"[\w$]+", "\n".join(line for line in code if not _EQUATE.fullmatch(line)).upper()))
        code[:] = [line for line in code if not (equate := _EQUATE.fullmatch(line)) or equate[1] in used]
        used |= {equate[2] for equate in map(_EQUATE.fullmatch, code) if equate}
        self.places = [p for p in self.places if p.label in used
                       or not (p.symbols[0].shared_slot or p.symbols[0].is_loop_pointer or p.symbols[0].is_transient)]

    # The variables in the zero page and those in BSS: (.res lines, .res lines).
    def lines(self, temporaries: int) -> tuple[list[str], list[str]]:
        """temporaries: the bytes that the finished code needs."""
        outside = [p for p in self.places if not p.symbols[0].in_zeropage]
        inside = [p for p in self.places if p.symbols[0].in_zeropage]
        used, room = temporaries + sum(p.size for p in inside), _END - self.zp_start
        if used > room:
            raise CompileError(f"Zero page overflow: {used} bytes needed but only {room} bytes available (ZP range ${self.zp_start:02X}-$FF)")
        usage = f"; ZP usage: {used} of {room} bytes (from ${self.zp_start:02X}), {room - used} free"
        return [*self._listed(inside), usage], self._listed(outside)

    # The lines of some places with titles.
    @staticmethod
    def _listed(places: list[Place]) -> list[str]:
        """Groups in the order of _TITLES."""
        result: list[str] = []
        for n, title in enumerate(_TITLES):
            group = [f"{p.label}:\t.res {p.size}" for p in places if p.group == n]
            result += [f"; {title}"] * bool(group) + group
        return result
