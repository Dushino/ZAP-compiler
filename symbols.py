# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Types, symbols and the tables that know them.

SymbolTable is the table of a program (global names, structs, enums, routines) or of one routine (its parameters and local
variables); ScopedSymbolTable is what the body of a routine sees.  Both know the global table as `top` and the innermost one
as `local`, so everything that analyses the program needs only one of them."""

import os
from dataclasses import dataclass
from math import prod
from typing import Any, Callable, Iterator
from errors import SemanticError

# The types of numbers with their width in bytes.
SCALAR_WIDTHS: dict[str, int] = {"BYTE": 1, "WORD": 2, "LONG": 4}

# The size of the largest struct: the offset of a field is one byte (LDY #offset).
MAX_STRUCT_SIZE = 255


@dataclass(frozen=True)
class StructFieldInfo:
    """A field of a struct or union."""
    name: str
    base_type: str                  # BYTE, WORD, LONG or the name of a struct
    is_pointer: bool
    offset: int                     # in bytes from the beginning of the struct
    array_sizes: list[int]          # of an array, empty for other fields
    is_port: bool                   # a port, or a struct with one: every access is performed as it is written
    port_rd: bool                   # #RD, #WR
    port_wr: bool


@dataclass(frozen=True)
class StructInfo:
    """A struct or union."""
    name: str
    fields: list[StructFieldInfo]
    size: int                       # in bytes: the sum of the fields, of a union the largest one
    is_union: bool
    is_port: bool                   # port struct: its instances are ports
    port_rd: bool                   # #RD, #WR behind its name
    port_wr: bool

    # The field of a name.
    def get_field(self, name: str) -> StructFieldInfo | None:
        """None when there is none."""
        return next((f for f in self.fields if f.name == name), None)


@dataclass(frozen=True)
class SemType:
    """Type of a variable, an element or an expression."""
    base: str                               # BYTE, WORD, LONG or the name of a struct or union
    is_pointer: bool = False                # base ^
    struct_info: StructInfo | None = None   # of a struct or union, also behind a pointer
    to_pointer: bool = False                # base ^^: only the address of a pointer variable or the name of an array of pointers (PTR-12)

    # A struct, a union, the list of a struct literal, or a pointer to them.
    @property
    def is_struct(self) -> bool:
        """See is_struct_value for the value itself."""
        return self.base not in SCALAR_WIDTHS

    # A struct with a port in it?
    @property
    def has_port(self) -> bool:
        """Not a pointer to one."""
        return self.struct_info is not None and not self.is_pointer and any(f.is_port for f in self.struct_info.fields)

    # Size of a value in bytes.
    @property
    def width(self) -> int:
        """A pointer is an address."""
        if self.is_pointer:
            return 2
        return self.struct_info.size if self.struct_info is not None else SCALAR_WIDTHS[self.base]

    # 32-bit value?  A pointer to LONG is a 16-bit address, not a LONG.
    @property
    def is_long(self) -> bool:
        """True only for a LONG value (never for long ^ or a struct)."""
        return not self.is_pointer and self.base == "LONG"

    # 8-bit value?
    @property
    def is_byte(self) -> bool:
        """True only for a BYTE value (never for byte ^)."""
        return not self.is_pointer and self.base == "BYTE"

    # A struct or union itself, not a pointer to one.
    @property
    def is_struct_value(self) -> bool:
        """is_struct is true for both."""
        return self.is_struct and not self.is_pointer

    # Type of the data that a pointer points to.
    @property
    def pointee(self) -> "SemType":
        """byte ^ -> byte, byte ^^ -> byte ^."""
        return SemType(self.base, self.to_pointer, self.struct_info)

    # The type of an address of such a value.
    @property
    def pointer(self) -> "SemType":
        """byte -> byte ^, byte ^ -> byte ^^."""
        return SemType(self.base, True, self.struct_info, self.is_pointer)

    # Scale of pointer arithmetic: size of the element a pointer points to (1 for non-pointers).
    @property
    def pointee_size(self) -> int:
        """byte ^ -> 1, word ^ -> 2, long ^ -> 4, struct ^ -> struct size, byte ^^ -> 2; plain values are not scaled."""
        return self.pointee.width if self.is_pointer else 1


BYTE, WORD, LONG = SemType("BYTE"), SemType("WORD"), SemType("LONG")

# The type of a number with 1, 2 or 4 bytes.
NUMBERS: dict[int, SemType] = {1: BYTE, 2: WORD, 4: LONG}


class StructRegistry:
    """The structs and unions of a program."""
    def __init__(self) -> None:
        """Empty."""
        self._structs: dict[str, StructInfo] = {}

    def define(self, info: StructInfo) -> None:
        """module_names.py has reported a second definition of a name."""
        self._structs[info.name] = info

    # The struct or union of a name.
    def lookup(self, name: str) -> StructInfo | None:
        """None for any other name."""
        return self._structs.get(name)

    # The type that a declaration names.
    def type_of(self, base: str, is_pointer: bool) -> SemType:
        """With the description of a struct."""
        return SemType(base, is_pointer, self.lookup(base))

    # Type of a field, of one element for an array field.
    def element_type(self, f: StructFieldInfo) -> SemType:
        """Looked up at every use: a pointer can point to a struct that is defined later."""
        return self.type_of(f.base_type, f.is_pointer)


@dataclass
class EnumInfo:
    """An enum."""
    type: SemType                   # BYTE or WORD
    members: dict[str, int]         # those that have a value already
    names: set[str]                 # all of them


@dataclass
class Symbol:
    """A variable or a constant."""
    name: str
    type: SemType                           # of one element for an array
    is_const: bool = False
    const_value: int | None = None          # of a constant that is a number or a pointer
    init: object | None = None              # initializer in the syntax tree
    address: int | None = None              # fixed address
    is_volatile: bool = False               # every read and write is performed (also ports and fixed addresses)
    proc_name: str = ""                     # its routine, empty for a global one
    array_dims: list[int] | None = None     # of an array
    is_static: bool = False                 # local variable that keeps its value, initialized once at the start of the program
    is_port: bool = False
    port_rd: bool = False                   # #RD, #WR of a port, see sema_shared.port_directions()
    port_wr: bool = False
    is_keep: bool = False                   # #KEEP: stays without a use
    export: bool = False                    # #EXPORT
    force_zp: bool = False                  # #ZP: in zero page
    force_bss: bool = False                 # #BSS: never in zero page
    is_read_only: bool = False              # parameter declared with const: it has a place in memory, but the routine cannot change it
    shared_slot: str | None = None          # the place that it shares with other local variables
    zp_priority: int = 0                    # how often it is used, weighted by loops: the order in which zero page is given out
    in_zeropage: bool = False               # set when its place is known
    is_loop_pointer: bool = False           # hidden pointer or offset of an array in a loop (codegen_loops.py)
    node: Any = None                        # of its declaration, None for the variables that the compiler makes

    @property
    def is_array(self) -> bool:
        """With one or more dimensions."""
        return self.array_dims is not None

    # Name in the assembler text.
    def asm_name(self) -> str:
        """_NAME, _PROC$NAME for a local variable: with `$` it never meets a global name (needs .FEATURE dollar_in_identifiers)."""
        return f"_{self.proc_name}${self.name}" if self.proc_name else f"_{self.name}"

    # Label of its memory.
    @property
    def place(self) -> str:
        """Local variables can share it."""
        return self.shared_slot or self.asm_name()

    # False for a hidden pointer of a loop that found no room in zero page: it is not used.
    @property
    def has_place(self) -> bool:
        """Every other variable is in BSS then."""
        return self.in_zeropage or not (self.is_loop_pointer and self.type.is_pointer)

    # True when its place is outside of the zero page however much room is there.
    @property
    def always_outside(self) -> bool:
        """#BSS; an array or a struct without #ZP (an array of pointers can be inside)."""
        return not self.force_zp and (self.force_bss or self.is_array and not self.type.is_pointer or self.type.is_struct_value)

    # Bytes of its storage.
    @property
    def size(self) -> int:
        """An array: all its elements."""
        return self.type.width * prod(self.array_dims or [])


# Variables, constants and functions marked #NOEXPORT in a .module file belong to that file.
def check_exported(private: dict[str, str], name: str, node) -> None:
    """private: name → file that owns it.  Nodes made by the compiler have no file name."""
    owner: str | None = private.get(name)
    used_in: str | None = getattr(node, "filename", None)
    if owner and used_in and used_in != owner:
        raise SemanticError(f"'{name}' is not exported by {os.path.basename(owner)} (#NOEXPORT)", node=node)


@dataclass
class RoutineSymbol:
    """Signature of a procedure or function."""
    name: str
    param_types: list[SemType]
    required_params: int                    # those in front of the first one with a default value
    ret_type: SemType | None                # None: a procedure
    interrupt: bool                         # interrupt handler (#INTERRUPT), cannot be called


class SymbolTable:
    """The names of a program or of one routine."""
    def __init__(self, routine_name: str = "") -> None:
        """routine_name: whose parameters and variables it has, empty for the global table."""
        self.routine_name: str = routine_name
        self._symbols: dict[str, Symbol] = {}
        # Names of all kinds hidden in their module (#NOEXPORT) → the file, see check_exported()
        self.private: dict[str, str] = {}
        # Only in the global table
        self.enums: dict[str, EnumInfo] = {}
        self.structs = StructRegistry()
        self.routines: dict[str, RoutineSymbol] = {}

    @property
    def top(self) -> "SymbolTable":
        """The global table (of a table that is asked alone)."""
        return self

    @property
    def local(self) -> "SymbolTable":
        """The table in which a declaration defines its name."""
        return self

    def define(self, sym: Symbol, node=None) -> None:
        """One symbol of a name."""
        if sym.name in self._symbols:
            raise SemanticError(f"Variable '{sym.name}' already defined", node=node)
        self._symbols[sym.name] = sym

    def lookup(self, name: str, node=None) -> Symbol:
        """An unknown name and one that is hidden in its module are errors (node: where it is used)."""
        if name not in self._symbols:
            raise SemanticError(f"Undefined variable '{name}'", node=node)
        check_exported(self.private, name, node)
        return self._symbols[name]

    # The procedure or function of a name.
    def routine(self, name: str, node=None) -> RoutineSymbol:
        """Only of the global table.  An unknown name and one that is hidden in its module are errors (node: where it is used)."""
        if name not in self.routines:
            raise SemanticError(f"Undefined function '{name}'", node=node)
        check_exported(self.private, name, node)
        return self.routines[name]

    # Keep only some of the variables.
    def keep(self, wanted: Callable[[Symbol], bool]) -> None:
        """compiler_pipeline.py leaves out what nothing uses."""
        self._symbols = {name: sym for name, sym in self._symbols.items() if wanted(sym)}

    def __contains__(self, name: str) -> bool:
        """Of this table alone."""
        return name in self._symbols

    def __iter__(self) -> Iterator[Symbol]:
        """In the order of their definition."""
        return iter(self._symbols.values())


# "::name" names a global even where a local of the same name exists (default parameter values).
GLOBAL_SCOPE: str = "::"


class ScopedSymbolTable:
    """The scope of a routine: its own names hide the global ones."""
    def __init__(self, top: SymbolTable, local: SymbolTable) -> None:
        """local: parameters and local variables."""
        self.top: SymbolTable = top
        self.local: SymbolTable = local

    def lookup(self, name: str, node=None) -> Symbol:
        """The local variable of a name, else the global one."""
        if name in self.local:
            return self.local.lookup(name)
        return self.top.lookup(name.removeprefix(GLOBAL_SCOPE), node=node)


# What an expression is analysed in.
Scope = SymbolTable | ScopedSymbolTable


# A name in an expression that may be a type: the enum of E.MEMBER, the struct of SIZEOF().
def type_key(symtab: Scope, name: str, node=None) -> str | None:
    """Key of the global name; None when a parameter or a local variable that is a struct hides it (nothing
    else has members or a size).  A name that another module marks #NOEXPORT is an error."""
    if name in symtab.local and symtab.lookup(name).type.is_struct_value:
        return None
    key: str = name.removeprefix(GLOBAL_SCOPE)
    check_exported(symtab.top.private, key, node)
    return key


# The enum that a name in an expression means.
def find_enum(symtab: Scope, name: str, node=None) -> EnumInfo | None:
    """None for any other name."""
    key: str | None = type_key(symtab, name, node)
    return symtab.top.enums.get(key) if key else None


# Hidden variables of a FOR loop start with it; a name of the user cannot start with `_`, so it never meets one of them.
FOR_TEMP = "_FOR_"


# Name of a hidden variable of a FOR loop.
def for_temp_name(kind: str, number: int) -> str:
    """kind: END, STEP (end and step evaluated once), PTR, OFS (pointers and offsets of codegen_loops.py)."""
    return f"{FOR_TEMP}{kind}_{number}"
