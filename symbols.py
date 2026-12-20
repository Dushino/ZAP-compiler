
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


import os
from dataclasses import dataclass, field
from typing import Iterator, Protocol
from errors import SemanticError


@dataclass(frozen=True)
class StructFieldInfo:
    """Information about a struct field"""
    name: str
    base_type: str        # "byte", "word", or struct name
    is_pointer: bool
    offset: int           # Byte offset from struct start
    array_sizes: list[int] | None = None  # For arrays: [size1, size2, ...]
    # Port modifiers on the field: None = unspecified, True/False explicit
    is_port: bool = False
    port_rd: bool | None = None
    port_wr: bool | None = None

    @property
    def width(self) -> int:
        """Width of this field in bytes"""
        # Normalise to uppercase — sema.py stores base_type in uppercase ("BYTE", "WORD", …)
        base = self.base_type.upper()
        # Calculate element width
        if self.is_pointer:
            elem_width = 2
        elif base == "BYTE":
            elem_width = 1
        elif base == "WORD":
            elem_width = 2
        elif base == "LONG":
            elem_width = 4
        else:
            # For struct types, will be calculated by StructRegistry
            elem_width = 0  # Will be looked up
        
        # If it's an array, multiply by total elements
        if self.array_sizes:
            total_elements = 1
            for size in self.array_sizes:
                total_elements *= size
            return elem_width * total_elements
        
        return elem_width


@dataclass(frozen=True)
class StructInfo:
    """Information about a defined struct or union. is_union=True for unions."""
    name: str
    fields: list[StructFieldInfo]
    size: int  # Total size in bytes (sum of fields for structs; max for unions)
    is_union: bool = False           # True when defined with 'union' keyword
    # Optional default port modifiers for this struct type
    is_port_default: bool = False
    port_rd_default: bool | None = None
    port_wr_default: bool | None = None

    def get_field(self, field_name: str) -> StructFieldInfo | None:
        """Get field by name"""
        for f in self.fields:
            if f.name.upper() == field_name.upper():
                return f
        return None


class StructRegistry:
    """Registry for struct and union definitions (both use StructInfo; unions have is_union=True)."""
    def __init__(self) -> None:
        """Initialize an empty struct/union registry."""
        self._structs: dict[str, StructInfo] = {}

    def define(self, struct_info: StructInfo, node=None) -> None:
        """Register a struct or union definition."""
        key = struct_info.name.upper()
        if key in self._structs:
            kind = "Union" if struct_info.is_union else "Struct"
            existing_kind = "union" if self._structs[key].is_union else "struct"
            raise SemanticError(
                f"{kind} '{struct_info.name}' already defined as a {existing_kind}", node=node
            )
        self._structs[key] = struct_info

    def lookup(self, name: str) -> StructInfo | None:
        """Look up a struct or union by name."""
        return self._structs.get(name.upper())

    def is_defined(self, name: str) -> bool:
        """Check if a struct or union with this name is defined."""
        return name.upper() in self._structs

    # Type of a field, of one element for an array field.
    def element_type(self, f: StructFieldInfo) -> "SemType":
        """With the struct description for fields that are structs."""
        base: str = f.base_type.upper()
        info: StructInfo | None = None if base in ("BYTE", "WORD", "LONG") else self.lookup(base)
        return SemType(base, f.is_pointer, is_struct=info is not None, struct_info=info)

    def is_union(self, name: str) -> bool:
        """Return True if the named type is a union (not a struct)."""
        info = self._structs.get(name.upper())
        return info is not None and info.is_union


@dataclass(frozen=True)
class SemType:
    """Semantic type descriptor for variables and expressions."""
    base: str            # "byte", "word", or struct name
    is_pointer: bool     # ^ (pointer)
    is_struct: bool = False  # True if base is a struct name
    struct_info: StructInfo | None = None  # Struct metadata if is_struct=True

    @property
    def width(self) -> int:
        """Compute width in bytes for this semantic type."""
        if self.is_pointer:
            return 2
        if self.is_struct and self.struct_info:
            return self.struct_info.size
        base_lower: str = self.base.lower() if isinstance(self.base, str) else ""
        if base_lower == "byte":
            return 1
        if base_lower == "word":
            return 2
        if base_lower == "long":
            return 4
        # Unknown type encountered during width computation - report as semantic error
        raise SemanticError(f"Unknown type: {self.base}", node=None)
    
    def get_size(self) -> int:
        """Alias for width property"""
        return self.width

    # 32-bit value?  A pointer to LONG is a 16-bit address, not a LONG.
    @property
    def is_long(self) -> bool:
        """True only for a LONG value (never for long^ or a struct)."""
        return not self.is_pointer and not self.is_struct and self.base.upper() == "LONG"

    # Scale of pointer arithmetic: size of the element a pointer points to (1 for non-pointers).
    @property
    def pointee_size(self) -> int:
        """byte^ -> 1, word^ -> 2, long^ -> 4, struct^ -> struct size; plain values are not scaled."""
        if not self.is_pointer:
            return 1
        return SemType(self.base, False, self.is_struct, self.struct_info).width


@dataclass
class Symbol:
    """Symbol table entry describing a variable or constant."""
    name: str
    type: SemType
    is_const: bool
    const_value: int | None    
    is_array: bool
    array_len: int | None   # DEPRECATED: use array_dims for multi-dim support
    init: object | None     # InitValue from AST
    address: int | None = None   # fixed address for HW ports
    is_volatile: bool = False       # true → reads cannot be optimized away
    proc_name: str = ""             # procedure name (for locals)
    array_dims: list[int] | None = None  # [10, 20, 30] for 3D array
    is_static: bool = False         # true → static local variable (initialized once at program start)
    is_port: bool = False           # true → PORT modifier (hardware port-mapped variable)
    port_rd: bool = False           # #RD - port readable
    port_wr: bool = False           # #WR - port writable
    # Declaration modifiers
    is_keep: bool = False           # #KEEP - don't dead-strip this symbol
    noexport: bool = False          # #NOEXPORT - do not export this symbol from .module
    export: bool = False            # #EXPORT - force export even from non-module
    force_zp: bool = False          # #ZP - must be placed in zero-page segment
    force_bss: bool = False         # #BSS - must be placed in BSS segment (never auto-ZP)
    # A parameter declared with const: it has a place in memory, but the routine cannot change it
    is_read_only: bool = False
    # Optional shared storage slot for local sharing
    shared_slot: str | None = None
    # ZP prioritization: frequency score for allocation ordering (higher = more important for ZP)
    zp_priority: int = 0            # Loop-weighted frequency score for ZP allocation
    # Placement hint for zero page allocation (set during code generation)
    in_zeropage: bool = False
    # True for compiler-generated symbols (temps, shared slots, etc.)
    is_generated: bool = False
    # Hidden pointer or offset of an array in a loop (codegen_loops.py): useful only in zero page
    is_loop_pointer: bool = False

    def asm_name(self) -> str:
        """Return assembly name: _NAME for globals, _PROC$NAME for locals.
        Uses '$' separator for locals to avoid collisions with globals
        (e.g. global 'test_testa' and local 'testa' in proc 'test' would
        both produce '_TEST_TESTA' with underscore; '$' makes them distinct).
        Requires .FEATURE dollar_in_identifiers in ca65 output.
        """
        if self.proc_name:
            # Local variables always have a single underscore prefix, even if generated.
            return f"_{self.proc_name.upper()}${self.name.upper()}"
        prefix = "__" if self.is_generated else "_"
        return f"{prefix}{self.name.upper()}"
    
    def get_total_array_size(self) -> int:
        """Calculate total size in bytes for array (including element type width)"""
        if not self.is_array:
            return 0
        
        # Get element size based on type
        element_width: int = self.type.width
        
        # Multiply by all dimension sizes
        total: int = element_width
        if self.array_dims:
            # Check for any None values (should be resolved during semantic analysis)
            if any(d is None for d in self.array_dims):
                # Inferred dimension not resolved - can't calculate size
                return 0
            for dim in self.array_dims:
                total *= dim
        elif self.array_len:
            # Backward compatibility with 1D array_len
            total *= self.array_len
        
        return total


# Variables, constants and functions marked #NOEXPORT in a .module file belong to that file.
def check_exported(private: dict[str, str], name: str, node) -> None:
    """private: name → file that owns it.  Nodes made by the compiler have no file name."""
    owner: str | None = private.get(name.upper())
    used_in: str = getattr(node, "filename", "") or ""
    if owner and used_in and used_in != owner:
        raise SemanticError(f"'{name}' is not exported by {os.path.basename(owner)} (#NOEXPORT)", node=node)


class SymbolTable:
    def __init__(self) -> None:
        """Create a new symbol table with no entries."""
        self._symbols: dict[str, Symbol] = {}
        # Variables, constants and types hidden in their module, see check_exported()
        self.private: dict[str, str] = {}
        # Registry for enum definitions: enum_name -> {'base': 'BYTE'|'WORD', 'members': {NAME: value}}
        self._enums: dict[str, dict] = {}
        # Struct definitions; set only in the global table (SIZEOF in constant expressions)
        self.struct_registry: StructRegistry | None = None
        # Procedures and functions, for @name; set only in the global table
        self.routines: tuple[ProcTable, FuncTable] | None = None
        # Name of the owning procedure for local symbol tables (empty for globals)
        self._proc_name: str = ""

    @staticmethod
    def _key(name: str) -> str:
        """Normalize symbol names for case-insensitive lookup."""
        return name.upper() if isinstance(name, str) else name

    def define(self, sym: Symbol, node=None) -> None:
        """Register a symbol and enforce definition constraints."""
        key = self._key(sym.name)
        if key in self._symbols:
            raise SemanticError(f"Variable '{sym.name}' already defined", node=node)
        
        self._symbols[key] = sym

    def lookup(self, name: str, node=None) -> Symbol:
        """Look up a symbol by name, raising SemanticError on missing entries."""
        key = self._key(name)
        if key not in self._symbols:
            raise SemanticError(f"Undefined variable '{name}'", node=node)
        check_exported(self.private, name, node)
        return self._symbols[key]

    def __iter__(self) -> Iterator[Symbol]:
        """Iterate over symbols stored in this table."""
        return iter(self._symbols.values())


# A name in an expression that may be a type: the enum of E.MEMBER, the struct of SIZEOF().
def type_key(symtab, name: str, node=None) -> str | None:
    """Key of the global name; None when a parameter or a local variable that is a struct hides it (nothing
    else has members or a size).  A name that another module marks #NOEXPORT is an error."""
    key: str = name.removeprefix(GLOBAL_SCOPE).upper()
    if isinstance(symtab, ScopedSymbolTable):
        local: Symbol | None = symtab.local._symbols.get(key) if key == name.upper() else None
        if local is not None and local.type.is_struct and not local.type.is_pointer:
            return None
        symtab = symtab.parent
    check_exported(getattr(symtab, 'private', {}), key, node)
    return key


# The enum that a name in an expression means.
def find_enum(symtab, name: str, node=None) -> dict | None:
    """{'base', 'members'} or None."""
    key: str | None = type_key(symtab, name, node)
    return getattr(getattr(symtab, 'parent', symtab), '_enums', {}).get(key)


class SymbolLookup(Protocol):
    """Protocol for symbol lookup providers used by the type checker."""
    def lookup(self, name: str, node=None) -> Symbol: ...


@dataclass
class ProcSymbol:
    """Procedure signature and visibility metadata."""
    name: str
    param_count: int = 0
    required_params: int = 0  # params without defaults
    param_types: list[SemType] = field(default_factory=list)  # per-parameter SemType for width validation
    owner_file: str | None = None    # file where this proc was defined
    exported: bool = True            # whether this proc is visible outside its owner file
    interrupt: bool = False          # interrupt handler (#INTERRUPT), cannot be called


class ProcTable:
    def __init__(self) -> None:
        """Initialize an empty procedure table."""
        # Map name -> list of ProcSymbol (allow same name in different modules if not exported)
        self._procs: dict[str, list[ProcSymbol]] = {}

    def define(self, p: ProcSymbol, node=None) -> None:
        """Register a procedure symbol with duplicate-definition checks."""
        # Ensure no duplicate definitions within same owner
        lst: list[ProcSymbol] = self._procs.setdefault(p.name, [])
        for existing in lst:
            if existing.owner_file == p.owner_file:
                raise SemanticError(f"Procedure '{p.name}' already defined", node=node)
            # If both are exported, that's a global conflict
            if existing.exported and p.exported:
                raise SemanticError(f"Procedure '{p.name}' already defined", node=node)
        lst.append(p)

    def lookup(self, name: str, caller_file: str | None = None, node=None) -> ProcSymbol:
        """Lookup a procedure symbol by name.
        If multiple candidates exist, prefer one defined in caller_file. Otherwise prefer an exported symbol.
        If the found symbol is not exported and caller_file is different, raises SemanticError.
        """
        if name not in self._procs:
            raise SemanticError(f"Undefined procedure '{name}'", node=node)
        candidates: list[ProcSymbol] = self._procs[name]
        # Prefer candidate defined in caller_file
        if caller_file is not None:
            for c in candidates:
                if c.owner_file == caller_file:
                    return c
        # Otherwise, look for exported candidates
        exported: list[ProcSymbol] = [c for c in candidates if c.exported]
        if len(exported) == 1:
            return exported[0]
        if len(exported) > 1:
            raise SemanticError(f"Procedure '{name}' already defined", node=node)
        # No exported candidate - procedure exists but is internal to some module(s)
        raise SemanticError(f"'{name}' is not exported by {os.path.basename(candidates[0].owner_file or '')} (#NOEXPORT)", node=node)

    def defines(self, name: str) -> bool:
        """True when a procedure of this name exists in any file."""
        return name in self._procs


# "::name" names a global even where a local of the same name exists (default parameter values).
GLOBAL_SCOPE = "::"


class ScopedSymbolTable:
    def __init__(self, parent: SymbolTable) -> None:
        """Create a scoped lookup that falls back to a parent table."""
        self.parent: SymbolTable = parent
        self.local = SymbolTable()

    def lookup(self, name: str, node=None) -> Symbol:
        """Lookup a symbol, preferring locals then globals; node is attached to any raised error."""
        if name.startswith(GLOBAL_SCOPE):
            return self.parent.lookup(name[len(GLOBAL_SCOPE):], node=node)
        try:
            return self.local.lookup(name, node=node)
        except SemanticError:
            return self.parent.lookup(name, node=node)

@dataclass
class FuncSymbol:
    """Function signature metadata used during semantic checks."""
    name: str
    ret_type: SemType
    param_count: int = 0
    required_params: int = 0  # params without defaults
    param_types: list[SemType] = field(default_factory=list)  # per-parameter SemType for width validation


class FuncTable:
    def __init__(self) -> None:
        """Initialize an empty function table."""
        self._funcs: dict[str, FuncSymbol] = {}
        self.private: dict[str, str] = {}       # functions hidden in their module

    def define(self, f: FuncSymbol, node=None) -> None:
        """Register a function symbol with duplicate-definition checks."""
        if f.name in self._funcs:
            raise SemanticError(f"Function '{f.name}' already defined", node=node)
        self._funcs[f.name] = f

    # Counterpart of ProcTable.defines().
    def defines(self, name: str) -> bool:
        """True when a function of this name exists."""
        return name in self._funcs

    def lookup(self, name: str, node=None) -> FuncSymbol:
        """Look up a function symbol by name."""
        if name not in self._funcs:
            raise SemanticError(f"Undefined function '{name}'", node=node)
        check_exported(self.private, name, node)
        return self._funcs[name]

