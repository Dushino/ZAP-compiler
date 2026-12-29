# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Names, types and everything that the language forbids, apart from the syntax.

Every error names the rule of tests/RULES.md.  Written from the language reference only."""
import re
from dataclasses import dataclass, field
from math import prod
from typing import Callable, Iterator, TypeGuard

from . import tree as t
from .assigned import Assignments
from .constants import depends_on_width, exact, fitting, is_struct, natural_size, whole_value, widest_operand
from .kinds import BYTE, NUMBERS, WORD, ArrayKind, Kind, NumberKind, PointerKind, StructKind, size_of_value
from .report import Place, Rejected

BUILTIN = frozenset(("LOW", "HIGH", "LOWW", "HIGHW", "SIZEOF", "PEEK", "POKE"))
COMPARISONS = frozenset(("==", "!=", "<", ">", "<=", ">="))

# One scalar of a list: byte offset, its type, its value (a number: a character or a 0 behind a string).
Slot = tuple[int, Kind, t.Expr | int]


@dataclass(eq=False)
class VariableInfo:
    """A variable, constant or parameter.  routine: empty for a global one."""
    node: t.Variable
    routine: str = ""
    is_param: bool = False
    kind: Kind = BYTE
    address: int | None = None
    slots: list[Slot] | None = None             # of the list in the initializer
    value: int | None = None                    # of a constant scalar or pointer
    state: str = ""                             # "", busy, done
    label: str = ""                             # NAME__MODULE for a private name that another file has, too

    @property
    def is_const(self) -> bool:
        """Declared with const; a const parameter has a place in memory."""
        return "CONST" in self.node.prefixes

    @property
    def is_static(self) -> bool:
        """Global variables are not static."""
        return "STATIC" in self.node.prefixes

    @property
    def is_value(self) -> bool:
        """A constant without memory (CONST-4)."""
        return self.is_const and not self.is_param and isinstance(self.kind, (NumberKind, PointerKind))


@dataclass(eq=False)
class EnumInfo:
    """values: the members whose value is known already."""
    node: t.Enum
    values: dict[str, int] = field(default_factory=dict)
    state: str = ""


@dataclass(eq=False)
class StructInfo:
    """kind has its fields when state is `done`."""
    node: t.Struct
    kind: StructKind
    state: str = ""


# True for the constructor of a module.
def is_constructor(node: t.Declaration) -> TypeGuard[t.Routine]:
    """MOD-5: only a procedure, a function with this name is like any other."""
    return isinstance(node, t.Routine) and node.name == "CONSTRUCTOR" and node.result is None


@dataclass(eq=False)
class RoutineInfo:
    """names: parameters and local variables"""
    node: t.Routine
    result: Kind | None = None
    params: list[VariableInfo] = field(default_factory=list)
    names: dict[str, VariableInfo] = field(default_factory=dict)
    key: str = ""                               # in Checker.names


Info = VariableInfo | EnumInfo | StructInfo | RoutineInfo


class Checker:
    """A program of one file."""

    def __init__(self, declarations: list[t.Declaration], modules: dict[str, str] | None = None, order: list[str] | None = None,
                 types: dict[str, set[str]] | None = None, module: bool = False, symbols: set[str] | None = None) -> None:
        """check_program() does the work.  modules: file → name of its module; order: the files, those that are included first;
        types: file → the files whose structs, unions and enums it can use as types (MOD-11)."""
        self.declarations = declarations
        self.modules, self.order, self.types = modules or {}, order or [], types or {}
        self.module = module                                # --module: a module alone, without main()
        self.symbols = symbols or set()                     # of .define and -D, at the end of the preprocessor
        self.names: dict[str, Info] = {}                    # global names; a private one of a module is NAME\0file
        self.structs: dict[StructKind, StructInfo] = {}
        self.constructors: list[RoutineInfo] = []           # in the order in which they run (MOD-6)
        self.routine: RoutineInfo | None = None             # whose names are visible
        self.kinds: dict[t.Expr, Kind] = {}                 # of the expressions that were checked
        self.declared: dict[t.Expr, Kind] = {}              # the same, constants not by their value, see own_type()
        self.constant: set[t.Expr] = set()                  # those that the compiler has to compute
        self.infos: dict[t.Name | t.Call, Info] = {}        # what a name means
        self.lists: dict[tuple[t.List, Kind], list[Slot]] = {}
        self.addresses: set[t.Expr] = set()                 # words that are the address of a routine
        self.sizes: dict[t.Call, int] = {}                  # values of sizeof()
        self.defaults: list[RoutineInfo] = []               # routines whose default values are checked now
        self.leaving: list[str] = []                        # loop or switch around the statement: what break and continue leave
        self.labels: dict[t.Expr, int] = {}                 # values of the labels of switch statements
        self.calls_of: dict[str, set[str]] = {}             # routine → the routines that it calls ("": initial values)
        self.addresses_of: dict[str, set[str]] = {}         # the same for the routines whose address it uses
        self.problems: list[Rejected] = []
        self.unknown = ""                                   # a statement that is not checked yet

    # ------------------------------------------------------------------------------------------------ the whole program

    # Check everything.
    def check_program(self) -> list[Rejected]:
        """Goes on behind an error with the next declaration or statement."""
        for node in self.declarations:
            if not isinstance(node, t.Directive):
                self.attempt(lambda n=node: self.add_name(n))
        self.name_labels()
        self.constructors = [info for file in self.order if isinstance(info := self.names.get(f"CONSTRUCTOR\0{file}"), RoutineInfo) and is_constructor(info.node)]
        for info in list(self.names.values()):
            self.attempt(lambda i=info: self.complete(i))
        for info in list(self.names.values()):
            if isinstance(info, RoutineInfo):
                self.check_routine(info)
        self.attempt(self.check_interrupts)
        if not self.module and not isinstance(self.names.get("MAIN"), RoutineInfo):
            self.problems.append(Rejected("CALL-1", Place("", 0, 0), "there is no main()"))
        return self.problems

    # Call a function and remember its error.
    def attempt(self, function: Callable[[], object]) -> None:
        """The same error is kept once."""
        try:
            function()
        except Rejected as problem:
            if str(problem) not in map(str, self.problems):
                self.problems.append(problem)

    # Enter a global name.
    def add_name(self, node: t.Declaration) -> None:
        """LEX-3: a name belongs to one identifier; MODIF-4: a private name of a module belongs to its file."""
        assert not isinstance(node, t.Directive)
        file = node.place.file
        private = file in self.modules and ("NOEXPORT" in node.modifiers or is_constructor(node))
        key = f"{node.name}\0{file}" if private else node.name
        public, own = self.names.get(node.name), self.names.get(f"{node.name}\0{file}")
        other = own or (public if public is not None and (not private or public.node.place.file == file) else None)
        if other is not None:
            raise Rejected("CALL-23" if isinstance(node, t.Routine) and isinstance(other, RoutineInfo) else "LEX-3",
                           node.place, f"{node.name} is declared twice")
        if isinstance(node, (t.Variable, t.Routine)) and node.name in self.symbols:
            raise Rejected("LEX-3", node.place, f"{node.name} is a symbol of .define")
        if isinstance(node, t.Routine) and node.name in BUILTIN:
            raise Rejected("FN-11", node.place, f"{node.name} is a built-in function")
        if isinstance(node, t.Routine) and node.name == "MAIN" and file in self.modules:
            raise Rejected("MOD-2", node.place, "a module has no main()")
        if is_constructor(node):
            if file not in self.modules:
                raise Rejected("MOD-7", node.place, "a constructor is only possible in a module")
            if node.params:
                raise Rejected("MOD-7", node.params[0].place, "a constructor has no parameters")
        info: Info
        if isinstance(node, t.Variable):
            info = VariableInfo(node)
        elif isinstance(node, t.Enum):
            info = EnumInfo(node)
        elif isinstance(node, t.Struct):
            info = StructInfo(node, StructKind(node.name, node.union))
            self.structs[info.kind] = info
        else:
            info = RoutineInfo(node, key=key)
        self.names[key] = info

    # Labels of private variables whose names other files use, too.
    def name_labels(self) -> None:
        """NAME__MODULE (reference, "Names"): other characters than letters, digits and _ become _, a taken label gets a number."""
        taken = {key.partition("\0")[0] for key in self.names}
        for file in self.order:
            for key, info in self.names.items():
                name, _, owner = key.partition("\0")
                if owner == file and isinstance(info, VariableInfo) and sum(other.partition("\0")[0] == name for other in self.names) > 1:
                    label = f"{name}__{re.sub(r'[^A-Za-z0-9_]', '_', self.modules[file]).upper()}"
                    number = 1
                    while label + (str(number) if number > 1 else "") in taken:
                        number += 1
                    info.label = label + (str(number) if number > 1 else "")
                    taken.add(info.label)

    # What a global name means in the file of a place.
    def global_info(self, name: str, place: Place) -> Info | None:
        """The private name of the file, else the public one; the private name of another module is an error (MODIF-4)."""
        info = self.names.get(f"{name}\0{place.file}") or self.names.get(name)
        if info is None:
            owner = next((key.partition("\0")[2] for key in self.names if key.partition("\0")[0] == name), None)
            if owner:
                raise Rejected("MODIF-4", place, f"{name} is not exported by {owner}")
        return info

    # Find out the type and the value of a declaration.
    def complete(self, info: Info) -> None:
        """Also in the middle of another declaration: the order does not matter (CONST-9)."""
        if isinstance(info, RoutineInfo):
            self.complete_routine(info)
            return
        if info.state == "done":
            return
        if info.state == "busy":
            raise Rejected("ENUM-5" if isinstance(info, EnumInfo) else "CONST-10", info.node.place, f"{info.node.name} depends on itself")
        info.state = "busy"
        routine = self.routine
        if not isinstance(info, VariableInfo) or not info.routine:
            self.routine = None
        try:
            (self.complete_variable if isinstance(info, VariableInfo) else self.complete_enum if isinstance(info, EnumInfo) else self.complete_struct)(info)   # type: ignore[arg-type]
        finally:
            self.routine = routine
            info.state = "done"

    # ------------------------------------------------------------------------------------------------ declarations

    # Type of a declaration without its sizes.
    def base_kind(self, name: t.TypeName) -> Kind:
        """byte, word, long, a struct, or a pointer to one of them."""
        if name.name in NUMBERS:
            kind: Kind = NUMBERS[name.name]
        else:
            info = self.global_info(name.name, name.place)
            if isinstance(info, (EnumInfo, StructInfo)) and info.node.place.file not in self.types.get(name.place.file, {info.node.place.file}):
                raise Rejected("MOD-11", name.place, f"{name.name} is a type of a file that this file does not include")
            if isinstance(info, EnumInfo):
                if info.node.base not in NUMBERS:
                    raise Rejected("ENUM-2", info.node.place, f"an enum cannot have the type {info.node.base}")
                kind = NUMBERS[info.node.base]
            elif not isinstance(info, StructInfo):
                raise Rejected("STRUCT-3", name.place, f"unknown type {name.name}")
            else:
                if not name.pointer:
                    self.complete(info)
                kind = info.kind
        return PointerKind(kind) if name.pointer else kind

    # Type of a variable or field with its sizes.
    def declared_kind(self, node: t.Variable) -> Kind:
        """The first size can come from the initializer (ARR-3)."""
        kind = self.base_kind(node.type)
        if not node.sizes:
            return kind
        sizes: list[int] = []
        for k, size in enumerate(node.sizes):
            if size is not None:
                count = self.constant_value(size, "ARR-2", 2)
                if count < 1:
                    raise Rejected("ARR-2", size.place, "the size of an array is at least 1")
                sizes.append(count)
            elif k:
                raise Rejected("ARR-15", node.place, "only the first size can be left out")
            elif node.initial is None:
                raise Rejected("ARR-3", node.place, "[] needs an initializer")
            else:
                sizes.append(0)
        if not sizes[0]:
            assert node.initial is not None
            sizes[0] = self.count_rows(node.initial, kind, sizes[1:])
        if prod(sizes) * kind.size > 0xFFFF + (node.address is not None):
            raise Rejected("ARR-12", node.place, "an array has at most 65535 bytes")
        return ArrayKind(kind, tuple(sizes))

    # Size of the first dimension of an array that is declared with [].
    def count_rows(self, initial: t.Expr, element: Kind, rest: list[int]) -> int:
        """Every row is full, except in a string."""
        if isinstance(initial, t.Text):
            if rest:
                raise Rejected("ARR-3", initial.place, "a string alone gives only the size of an array with one dimension")
            return len(initial.codes) + 1
        if not isinstance(initial, t.List) or not initial.values:
            raise Rejected("ARR-6", initial.place, "an array needs a list of values")
        rows = not rest or self.is_row(initial.values[0], element)
        return len(initial.values) if rows else -(-len(initial.values) // prod(rest))

    # True for a value that fills a whole row of an array.
    @staticmethod
    def is_row(value: t.Expr, element: Kind) -> bool:
        """A list, and a string in an array of byte."""
        return isinstance(value, t.List) or isinstance(value, t.Text) and element == BYTE

    # Type, address and initial value of a variable.
    def complete_variable(self, info: VariableInfo) -> None:
        """Local variables are completed in their routine."""
        node = info.node
        prefixes = node.prefixes
        for rule, wrong, text in (
                ("STATIC-5", {"STATIC", "CONST"} <= prefixes, "static and const"), ("VOL-5", {"VOLATILE", "CONST"} <= prefixes, "volatile and const"),
                ("PORT-2", "PORT" in prefixes and bool(prefixes & {"CONST", "STATIC"}), "port with const or static")):
            if wrong:
                raise Rejected(rule, node.place, f"{text} cannot be combined")
        if "STATIC" in prefixes and not info.routine:
            raise Rejected("STATIC-3", node.place, "static is only for local variables")
        if "STATIC" in prefixes and node.initial is None:
            raise Rejected("STATIC-4", node.place, "static needs an initializer")
        if "CONST" in prefixes and node.initial is None and not info.is_param:
            raise Rejected("CONST-1", node.place, "a constant needs a value")
        info.kind = self.declared_kind(node)
        self.check_storage(info)
        if node.address is not None:
            if "CONST" in prefixes:
                raise Rejected("CONST-1", node.place, "a constant has no address")
            info.address = self.constant_value(node.address, "DECL-4", 2)
            if not 0 <= info.address <= 0x10000 - info.kind.size:
                raise Rejected("ARR-12" if isinstance(info.kind, ArrayKind) and info.address < 0x10000 else "DECL-5", node.address.place,
                               "the variable does not end inside of the memory")
        if node.initial is None or info.is_param:
            return
        if info.is_value:
            if not self.is_constant(node.initial):
                raise Rejected("CONST-8", node.initial.place, "the value of a constant is a constant expression")
            self.check_value(info.kind, node.initial)
            info.value = fitting(self, node.initial, info.kind.size)
        elif not isinstance(node.initial, t.List) and not isinstance(info.kind, ArrayKind):
            if info.is_const:
                raise Rejected("CONST-8", node.initial.place, "the value of a constant is a constant expression")
            self.check_value(info.kind, node.initial)
        else:
            info.slots = self.list_slots(info.kind, node.initial, 0)
            for _offset, kind, value in info.slots:
                if not isinstance(value, int):
                    self.check_value(kind, value)
                    if info.is_const and not self.is_constant(value):
                        if not self.is_static_address(value):
                            raise Rejected("CONST-8", value.place, "the values of a constant are constant expressions")
                        self.check_distance(kind, value)

    # Ports, #ZP, #BSS and the other modifiers.
    def check_storage(self, info: VariableInfo) -> None:
        """PORT, MODIF and DECL-19, DECL-20"""
        node, modifiers = info.node, info.node.modifiers
        is_port = "PORT" in node.prefixes or "PORT" in modifiers
        port_struct = isinstance(info.kind, StructKind) and self.is_port_struct(info.kind)
        if is_port:
            if info.routine or not isinstance(info.kind, (NumberKind, StructKind)):
                raise Rejected("PORT-3", node.place, "a port is a global scalar or struct")
            if node.initial is not None:
                raise Rejected("PORT-4", node.place, "a port has no initializer")
            if node.address is None:
                raise Rejected("PORT-1", node.place, "a port needs an address")
        elif modifiers & {"RD", "WR"}:
            raise Rejected("PORT-6", node.place, "#RD and #WR need port")
        if port_struct and (node.address is None or info.routine or node.initial is not None):
            raise Rejected("PSTRUCT-4", node.place, "an instance of a port struct is global and has an address")
        allowed = {"KEEP", "ZP", "BSS"} | (set() if info.routine else {"NOEXPORT", "EXPORT", "RD", "WR", "PORT"})
        if modifiers - allowed:
            raise Rejected("MODIF-7", node.place, f"#{min(modifiers - allowed)} is not for this declaration")
        if modifiers & {"ZP", "BSS"} and (modifiers >= {"ZP", "BSS"} or is_port or node.address is not None or info.is_const):
            raise Rejected("DECL-19", node.place, "#ZP or #BSS is not possible here")
        if "BSS" in modifiers and isinstance(info.kind, PointerKind):
            raise Rejected("DECL-20", node.place, "a pointer cannot be #BSS")

    # The declaration of a struct type.
    def struct_info(self, kind: StructKind) -> StructInfo:
        """Every struct has a name."""
        return self.structs[kind]

    # Is a struct a port struct?
    def is_port_struct(self, kind: StructKind) -> bool:
        """`port struct S`, or the older form `struct S #PORT` (PORT-8)."""
        node = self.struct_info(kind).node
        return node.port or "PORT" in node.modifiers

    # Fields of a struct or union.
    def complete_struct(self, info: StructInfo) -> None:
        """STRUCT-1: one after the other without gaps; UNION-1: all at the beginning."""
        node, kind = info.node, info.kind
        if node.modifiers - {"NOEXPORT", "EXPORT", "RD", "WR", "PORT"}:
            raise Rejected("MODIF-7", node.place, f"#{min(node.modifiers - {'NOEXPORT', 'EXPORT', 'RD', 'WR', 'PORT'})} is not for a struct")
        for part in node.fields:
            if part.modifiers - {"RD", "WR", "PORT"}:
                raise Rejected("MODIF-7", part.place, f"#{min(part.modifiers - {'RD', 'WR', 'PORT'})} is not for a field")
        if node.modifiers & {"RD", "WR"} and not self.is_port_struct(kind):
            raise Rejected("PORT-6", node.place, "#RD and #WR need port")
        offset = 0
        fields: dict[str, tuple[int, Kind]] = {}
        for part in node.fields:
            if part.name in fields:
                raise Rejected("UNION-6" if node.union else "STRUCT-4", part.place, f"{part.name} is there twice")
            part_kind = self.declared_kind(part)
            fields[part.name] = (0 if node.union else offset, part_kind)
            offset = max(offset, part_kind.size) if node.union else offset + part_kind.size
        if not 1 <= offset <= 255:
            raise Rejected("UNION-6" if node.union else "STRUCT-2", node.place, f"{node.name} has {offset} bytes")
        kind.fields.update(fields)
        kind.size = offset

    # Values of the members of an enum.
    def complete_enum(self, info: EnumInfo) -> None:
        """ENUM-3: one more than the member above."""
        node = info.node
        if node.modifiers - {"NOEXPORT", "EXPORT"}:
            raise Rejected("MODIF-7", node.place, f"#{min(node.modifiers - {'NOEXPORT', 'EXPORT'})} is not for an enum")
        if node.base not in ("BYTE", "WORD"):
            raise Rejected("ENUM-2", node.place, f"an enum cannot have the type {node.base}")
        size, value = NUMBERS[node.base].size, -1
        names = [name for name, _expr, _place in node.members]
        for k, (name, e, place) in enumerate(node.members):
            if name in names[:k]:
                raise Rejected("ENUM-7", place, f"{name} is there twice")
            value = value + 1 if e is None else self.constant_value(e, "ENUM-4", size)
            if size_of_value(value) > size:
                raise Rejected("ENUM-6", place, f"{value} does not fit into the type of the enum")
            info.values[name] = value % (1 << 8 * size)

    # Parameters and result of a routine.
    def complete_routine(self, info: RoutineInfo) -> None:
        """Its body is checked later."""
        if info.params or info.names:
            return
        node = info.node
        wrong = node.modifiers - {"KEEP", "NOEXPORT", "EXPORT", "ASM", "INTERRUPT", "COPY"}
        if wrong:
            raise Rejected("MODIF-7", node.place, f"#{min(wrong)} is not for a routine")
        if node.name == "MAIN" and node.params:
            raise Rejected("CALL-1", node.place, "main() has no parameters")
        info.result = self.base_kind(node.result) if node.result else None
        optional = False
        for param in node.params:
            entry = VariableInfo(param, node.name, True)
            if param.name in info.names:
                raise Rejected("CALL-5", param.place, f"{param.name} is there twice")
            info.names[param.name] = entry
            info.params.append(entry)
            entry.kind, entry.state = self.base_kind(param.type), "done"
            if param.initial is None and optional:
                raise Rejected("CALL-8", param.place, "every parameter behind one with a default value needs one, too")
            optional |= param.initial is not None
        for param in info.params:                           # CALL-10: the names of the global scope
            if param.node.initial is not None:
                self.defaults.append(info)
                try:
                    self.check_argument(param, param.node.initial)
                finally:
                    self.defaults.pop()

    # Local variables and statements of a routine.
    def check_routine(self, info: RoutineInfo) -> None:
        """Every routine is checked, also one that nobody calls (CONST-2)."""
        self.routine = info
        for node in info.node.locals:
            self.attempt(lambda n=node: self.add_local(info, n))
        self.check_statements(info.node.body)
        if info.result is not None and info.node.asm is None and not any(isinstance(s, t.Return) for s in info.node.body):
            self.problems.append(Rejected("CALL-21", info.node.place, "a function has a return outside of if, loops and switch"))
        for problem in Assignments(self, info).run():
            self.attempt(lambda p=problem: self.raise_it(p))
        self.routine = None

    # An error that was found elsewhere.
    @staticmethod
    def raise_it(problem: Rejected) -> None:
        """For attempt(), which keeps it once."""
        raise problem

    # ------------------------------------------------------------------------------------------------ interrupts

    # Interrupt handlers and the routines that they call.
    def check_interrupts(self) -> None:
        """IRQ-4 to IRQ-6, IRQ-8, IRQ-15, IRQ-16; the calls in ZAP are checked in check_call()."""
        routines = [info for info in self.names.values() if isinstance(info, RoutineInfo)]
        handlers = {info.key for info in routines if "INTERRUPT" in info.node.modifiers}
        handler_names = {key.partition("\0")[0] for key in handlers}
        for info in routines:
            node = info.node
            if info.key in handlers:
                if node.result is not None or node.name in ("MAIN", "CONSTRUCTOR"):
                    raise Rejected("IRQ-6", node.place, f"{node.name} cannot be an interrupt handler")
                if node.params:
                    raise Rejected("IRQ-4", node.params[0].place, "an interrupt handler has no parameters")
                if "COPY" in node.modifiers:
                    raise Rejected("IRQ-16", node.place, "#copy is not for an interrupt handler")
                for block in self.asm_blocks(node.body):
                    for line, code in self.asm_lines(block):
                        if re.search(r"(^|[\s:])rti\b", code, re.I):
                            raise Rejected("IRQ-8", Place(block.place.file, line, 1), "rti in an asm block of an interrupt handler")
            for text in [block.text for block in self.asm_blocks(node.body)] + ([node.asm] if node.asm is not None else []):
                for called in re.findall(r"\bjsr\s+_(\w+)", self.without_comments(text), re.I):
                    if called.upper() in handler_names:
                        raise Rejected("IRQ-5", node.place, f"{called.upper()} is an interrupt handler and cannot be called")
        for info in routines:
            if "COPY" in info.node.modifiers and len(self.users(info, handlers)) > 1:
                texts = [block.text for block in self.asm_blocks(info.node.body)] + ([info.node.asm] if info.node.asm is not None else [])
                if any(re.search(r"^\s*\w+\s*(:|=|\.set\b)", self.without_comments(text), re.I | re.M) for text in texts):
                    raise Rejected("IRQ-15", info.node.place, f"{info.node.name} cannot be copied: its asm block defines a label")

    # The parts of a program that run a routine: the main program and every handler.
    def users(self, routine: RoutineInfo, handlers: set[str]) -> set[str]:
        """IRQ-12, IRQ-13: a handler reaches the copy of a routine only through other copies; the main program reaches all."""
        found = set()
        for root in ["MAIN", *sorted(handlers)]:
            seen: set[str] = set()
            waiting = [root, "", *(info.key for info in self.constructors)] if root == "MAIN" else [root]
            while waiting:
                name = waiting.pop()
                if name == routine.key:
                    found.add(root)
                    break
                if name in seen:
                    continue
                seen.add(name)
                waiting += [called for called in self.calls_of.get(name, set())
                            if root == "MAIN" or called == routine.key or "COPY" in self.names[called].node.modifiers]
        return found


    # The asm blocks of statements, also nested ones.
    def asm_blocks(self, statements: list[t.Statement]) -> Iterator[t.Asm]:
        """In the order of the source."""
        for statement in statements:
            match statement:
                case t.Asm():
                    yield statement
                case t.If():
                    for _condition, body in statement.parts:
                        yield from self.asm_blocks(body)
                case t.While() | t.Repeat() | t.For():
                    yield from self.asm_blocks(statement.body)
                case t.Switch():
                    for _label, body in statement.clauses:
                        yield from self.asm_blocks(body)

    # Lines of an asm block with their numbers in the source, without comments.
    def asm_lines(self, block: t.Asm) -> Iterator[tuple[int, str]]:
        """The text begins behind the word asm."""
        for k, line in enumerate(self.without_comments(block.text).split("\n")):
            yield block.place.line + k, line

    # Assembler text without its comments.
    @staticmethod
    def without_comments(text: str) -> str:
        """`;` begins a comment of ca65."""
        return re.sub(r";[^\n]*", "", text)

    # One local variable.
    def add_local(self, info: RoutineInfo, node: t.Variable) -> None:
        """It is visible from its own initializer on."""
        if node.name in info.names:
            raise Rejected("CALL-5", node.place, f"{node.name} is declared twice")
        entry = info.names[node.name] = VariableInfo(node, info.node.name)
        self.complete(entry)

    # ------------------------------------------------------------------------------------------------ statements

    # Statements of a body.
    def check_statements(self, statements: list[t.Statement]) -> None:
        """Every one for itself."""
        for statement in statements:
            self.attempt(lambda s=statement: self.check_statement(s))

    # One statement.
    def check_statement(self, statement: t.Statement) -> None:
        """The statements for the control flow come with part 2."""
        match statement:
            case t.Assign():
                self.check_assignment(statement)
            case t.CallStatement(call=call) if call.name == "POKE":
                address, value = (call.args if len(call.args) == 2 else (None, None))
                if address is None or value is None:
                    raise Rejected("FN-8", call.place, "poke() has an address and a value")
                self.check_address(address, "FN-8")
                self.check_argument(None, value, BYTE, "FN-8")
            case t.CallStatement(call=call) if call.name in BUILTIN:          # CALL-3: LOW(), PEEK() … as a statement, an expression
                self.check(call)
            case t.CallStatement(call=call):
                self.check_call(call, as_statement=True)
            case t.Return():
                self.check_return(statement)
            case t.Message(kind="ERROR"):
                raise Rejected("DIR-9", statement.place, statement.text)
            case t.Message():
                pass
            case t.If():
                for condition, body in statement.parts:
                    if condition is not None:
                        self.attempt(lambda c=condition: self.check_condition(c))
                    self.check_statements(body)
            case t.While():
                self.attempt(lambda: self.check_condition(statement.condition))
                self.check_body(statement.body, "loop")
            case t.Repeat():
                self.check_body(statement.body, "loop")
                self.check_condition(statement.condition)
            case t.For():
                self.check_loop(statement)
            case t.Switch():
                self.check_switch(statement)
            case t.Jump():
                if statement.kind == "BREAK" and not self.leaving or statement.kind == "CONTINUE" and "loop" not in self.leaving:
                    raise Rejected("WHILE-5", statement.place, f"{statement.kind.lower()} outside of a loop")
            case t.Asm():
                self.unknown = self.unknown or "assembler"

    # Statements inside of a loop or switch.
    def check_body(self, statements: list[t.Statement], kind: str) -> None:
        """kind: loop or switch, what break and continue can leave (WHILE-3, WHILE-4, SWITCH-9)."""
        self.leaving.append(kind)
        try:
            self.check_statements(statements)
        finally:
            self.leaving.pop()

    # The condition of if, while, until.
    def check_condition(self, e: t.Expr) -> None:
        """IF-3, IF-4: a number or a pointer."""
        kind = self.decayed(e)
        if is_struct(kind):
            raise Rejected("IF-4", e.place, "a struct is no condition")
        self.check_whole(e)

    # A value without a target must not be a constant above 32 bits.
    def check_whole(self, e: t.Expr, size: int = 1) -> None:
        """EXPR-8.  size: in which it is computed at least; a division by 0 in it is found (CONST-14)."""
        if e in self.constant:
            if self.kinds[e].size == 8:
                raise Rejected("EXPR-8", e.place, "a constant part of an expression has at most 32 bits")
            exact(self, e, max(size, widest_operand(self, e)))

    # for variable = start to bound step step
    def check_loop(self, statement: t.For) -> None:
        """FOR-5, FOR-8, FOR-9"""
        variable, bound, step = statement.variable, statement.bound, statement.step
        kind = self.check(variable)
        if not isinstance(kind, (NumberKind, PointerKind)):
            raise Rejected("FOR-8", variable.place, "the variable of a loop is a number or a pointer")
        self.check_target(variable)
        self.check_value(kind, statement.start)
        given = self.decayed(bound)
        if is_struct(given):
            raise Rejected("STRUCT-9", bound.place, "a struct is not a number")
        self.check_whole(bound, kind.size)
        for one, other, its in ((variable, bound, kind), (bound, variable, given)):
            if isinstance(its, PointerKind) and not self.comparable(one, other):
                raise Rejected("PTR-10", bound.place, "a pointer is compared with pointers, words and 0")
        if step is not None:
            if isinstance(kind, PointerKind):
                self.check_offset(step)
            else:
                self.check_number(step)
            self.check_whole(step, kind.size)
            if self.is_constant(step) and whole_value(self, step, kind.size, stored=False) == 0:
                raise Rejected("FOR-5", step.place, "the step 0 does not end")
        self.check_body(statement.body, "loop")

    # True when a loop counts down.
    def is_descending(self, statement: t.For) -> bool:
        """FOR-3, FOR-4: only with a negative constant step."""
        step, variable = statement.step, self.check(statement.variable)
        return step is not None and self.is_constant(step) and whole_value(self, step, variable.size, stored=False) < 0

    # switch value … end
    def check_switch(self, statement: t.Switch) -> None:
        """SWITCH-1 to SWITCH-6"""
        value = statement.value
        kind = self.check(value)
        if isinstance(kind, ArrayKind) or is_struct(kind):
            raise Rejected("SWITCH-1", value.place, "switch needs a number or a pointer")
        kind = self.own_type(value)
        self.check_whole(value)
        found: dict[int, t.Expr] = {}
        default = False
        for label, body in statement.clauses:
            if label is None:
                if default:
                    self.problems.append(Rejected("SWITCH-6", body[0].place if body else value.place, "a second default"))
                default = True
            else:
                self.attempt(lambda l=label: self.check_label(l, kind, found))
            self.check_body(body, "switch")

    # A label of a switch.
    def check_label(self, label: t.Expr, kind: Kind, found: dict[int, t.Expr]) -> None:
        """SWITCH-2, SWITCH-3: a constant that fits into the type of the value, once."""
        if not self.is_constant(label):
            raise Rejected("SWITCH-2", label.place, "a label is a constant expression")
        try:
            value = fitting(self, label, kind.size)
        except Rejected as problem:
            raise Rejected("SWITCH-2", problem.place, problem.text) from None
        if value in found:
            raise Rejected("SWITCH-3", label.place, f"the label {value} is there twice")
        found[value] = label
        self.labels[label] = value

    # target = value, target op= value
    def check_assignment(self, statement: t.Assign) -> None:
        """Also whether the target can be written."""
        target, value = statement.target, statement.value
        kind = self.check(target)
        if statement.op:
            self.check_port(target, "WR", "RD")
        self.check_target(target)
        if isinstance(kind, ArrayKind):
            other = self.check(value) if not isinstance(value, t.List) else None
            whole = isinstance(target, t.Name) and isinstance(value, t.Name) and not statement.op
            if not whole or not isinstance(other, ArrayKind) or other.element != kind.element or prod(other.sizes) != prod(kind.sizes) or is_struct(kind.element):
                raise Rejected("STRUCT-13" if is_struct(kind.element) else "ARR-22", target.place, "an array can only be assigned from an equal array")
        elif not statement.op:
            self.check_value(kind, value)
        elif not isinstance(value, t.List) and self.check(value) and value in self.constant and self.kinds[value].size == 8:
            raise Rejected("EXPR-8", value.place, "a constant part of an expression has at most 32 bits")
        elif is_struct(kind):
            raise Rejected("STRUCT-9", statement.place, "a struct is not a number")
        elif isinstance(kind, PointerKind):
            if statement.op not in ("+", "-"):
                raise Rejected("ASSIGN-4", statement.place, "a pointer can only be moved")
            self.check_offset(value)
        elif statement.op == "+" and isinstance(self.decayed(value), PointerKind):     # ASSIGN-1: `w += p` is `w = w + p` (PTR-6)
            if kind.size == 1:
                raise Rejected("TYPE-9", value.place, "an address does not fit into a byte")
            self.check_offset(target)
        else:
            self.check_number(value)
            if kind.size == 1 and value in self.addresses:             # ASSIGN-1: `b += @main` is `b = b + @main`
                raise Rejected("TYPE-9", value.place, "an address does not fit into a byte")
            self.check_right(statement.op, value)

    # An expression in front of `=`.
    def check_target(self, e: t.Expr) -> None:
        """Constants, const parameters and read-only ports cannot be written."""
        if not isinstance(e, (t.Name, t.Index, t.Field, t.Deref)):
            raise Rejected("SYNTAX", e.place, "this is no place for a value")
        self.check_port(e, "RD", "WR")
        for step in self.steps(e):
            if isinstance(step, (t.Index, t.Deref)) and isinstance(self.kinds[step.base], PointerKind):
                if any(self.constant_objects(step.base)):
                    raise Rejected("CONST-5", e.place, "the address belongs to a constant")
                return                                      # CONST-3, CONST-6: the data behind a pointer
        root = self.root(e)
        info = self.infos.get(root) if isinstance(root, t.Name) else None
        if not isinstance(root, t.Name) or not isinstance(info, VariableInfo):
            raise Rejected("CONST-2" if isinstance(info, EnumInfo) else "SYNTAX", e.place, "this is no place for a value")
        if info.is_const:
            raise Rejected("CALL-25" if info.is_param else "CONST-2", e.place, f"{root.name} is constant")

    # The variable or pointer expression that an element, field or dereference begins with.
    def root(self, e: t.Expr) -> t.Expr:
        """`a[i].x` → a, `(p + 1)^.x` → p + 1, `f()^` → f()"""
        while isinstance(e, (t.Index, t.Field, t.Deref)):
            e = e.base
        return e

    # Constant arrays and structs whose address is taken in an expression.
    def constant_objects(self, e: t.Expr) -> Iterator[t.Expr]:
        """Not inside of indices and arguments: these are only numbers."""
        if isinstance(e, t.Binary):
            yield from self.constant_objects(e.left)
            yield from self.constant_objects(e.right)
        elif isinstance(e, t.Unary) and e.op == "@" or isinstance(self.kinds.get(e), ArrayKind):
            root = self.root(e.operand if isinstance(e, t.Unary) else e)
            info = self.infos.get(root) if isinstance(root, t.Name) else None
            if isinstance(info, VariableInfo) and info.is_const and not isinstance(info.kind, (NumberKind, PointerKind)):
                yield e

    # Access to a port in the wrong direction.
    def check_port(self, e: t.Expr, only: str, missing: str) -> None:
        """PORT-5, PSTRUCT-1 to 3, PSTRUCT-6: the modifier of a field holds for every access to it; a field without one has the
        direction of its object, up to the variable that is named, else the one behind the name of its struct.  An element has the
        direction of its array; behind a pointer and in the result of a function no variable is named.  The message is at the
        field that is accessed."""
        accessed: t.Expr | None = None
        levels: list[frozenset[str] | set[str]] = []
        defaults: list[frozenset[str] | set[str]] = []
        while True:
            while isinstance(e, t.Index) and not isinstance(self.kinds.get(e.base), PointerKind):
                e = e.base
            kind = self.kinds.get(e.base) if isinstance(e, t.Field) else None
            if not isinstance(e, t.Field) or not isinstance(kind, StructKind):
                break
            accessed = accessed or e
            struct = self.struct_info(kind).node
            levels.append(next(f for f in struct.fields if f.name == e.name).modifiers & {"RD", "WR"})
            defaults.append(struct.modifiers & {"RD", "WR"})
            e = e.base
        info = self.infos.get(e) if isinstance(e, t.Name) else None
        if isinstance(info, VariableInfo):
            levels.append(info.node.modifiers & {"RD", "WR"})
        levels += defaults
        active = next((level for level in levels if level), frozenset())
        if only in active and missing not in active:
            raise Rejected("PORT-5" if accessed is None else "PSTRUCT-1", (accessed or e).place, f"this port is only #{only}")

    # return, return value
    def check_return(self, statement: t.Return) -> None:
        """CALL-17 to CALL-20"""
        assert self.routine is not None
        result = self.routine.result
        if result is None:
            if statement.value is not None:
                raise Rejected("CALL-17", statement.place, "a procedure has no result")
        elif statement.value is None:
            raise Rejected("CALL-18", statement.place, "a function needs a result")
        else:
            self.check_value(result, statement.value)

    # ------------------------------------------------------------------------------------------------ values for a place

    # A value that is stored in a place of this type.
    def check_value(self, kind: Kind, value: t.Expr) -> None:
        """Assignments, initial values, results: numbers are cut or extended, constants have to fit."""
        if isinstance(value, t.List):
            if not isinstance(kind, StructKind):
                raise Rejected("ARR-6", value.place, "a list is only for arrays and structs")
            for _offset, part, inner in self.list_slots(kind, value, 0):
                if not isinstance(inner, int):
                    self.check_value(part, inner)
            return
        given = self.decayed(value)
        if isinstance(kind, StructKind) or isinstance(given, StructKind):
            if given is not kind:
                raise Rejected("STRUCT-14" if isinstance(kind, StructKind) else "STRUCT-9", value.place, f"{kind} expected, not {given}")
        elif (isinstance(given, PointerKind) and value not in self.constant or value in self.addresses) and kind.size == 1:
            raise Rejected("CHAR-3" if isinstance(value, t.Text) else "TYPE-9", value.place, "an address does not fit into a byte")
        elif value in self.constant:
            fitting(self, value, kind.size)

    # An argument of a call, a default value.
    def check_argument(self, param: VariableInfo | None, value: t.Expr, kind: Kind | None = None, rule: str = "CALL-6") -> None:
        """CALL-6: it is not wider than its parameter."""
        wanted = kind if kind is not None else param.kind if param is not None else BYTE
        self.check_value(wanted, value)
        if not isinstance(value, t.List) and value not in self.constant:
            given = self.decayed(value)
            if isinstance(given, NumberKind) and given.size > wanted.size:
                raise Rejected(rule, value.place, f"a {given} does not fit into {wanted}")

    # The scalars of a list, or of a string, for an object of this type.
    def list_slots(self, kind: Kind, value: t.Expr, offset: int) -> list[Slot]:
        """In the order of the memory.  INIT: the number of values has to be exact (ARR-4, ARR-14, STRUCT-6, UNION-3)."""
        if isinstance(value, t.List):
            key = (value, kind)
            if key not in self.lists:
                self.lists[key] = (self.array_slots(kind, value) if isinstance(kind, ArrayKind) else self.struct_slots(kind, value) if isinstance(kind, StructKind)
                                   else self.no_list(value))
            return [(offset + at, part, e) for at, part, e in self.lists[key]]
        if isinstance(kind, ArrayKind):
            if not isinstance(value, t.Text) or kind.element != BYTE:
                raise Rejected("ARR-21" if isinstance(value, t.Text) else "ARR-6", value.place, "an array needs a list of values")
            if len(value.codes) >= kind.size:
                raise Rejected("ARR-18", value.place, "the string with its 0 does not fit")
            codes = list(value.codes) + [0] * (kind.size - len(value.codes))
            return [(offset + k, BYTE, code) for k, code in enumerate(codes)]
        return [(offset, kind, value)]

    # A list for something that is neither an array nor a struct.
    def no_list(self, value: t.List) -> list[Slot]:
        """Always an error."""
        raise Rejected("ARR-6", value.place, "a list is only for arrays and structs")

    # Values of a list for an array.
    def array_slots(self, kind: ArrayKind, value: t.List) -> list[Slot]:
        """One list for every row, or all values in the order of the memory."""
        if value.field:
            raise Rejected("UNION-5", value.place, "only a union has names in its list")
        first = kind.sizes[0]
        if len(kind.sizes) == 1:
            for v in value.values:
                if isinstance(v, t.Text) and kind.element == BYTE:
                    raise Rejected("ARR-21", v.place, "a string is not one byte")
        rows = [self.is_row(v, kind.element) for v in value.values]
        nested = len(kind.sizes) > 1 and any(rows)
        if nested and not all(rows):
            odd = next(v for v, row in zip(value.values, rows) if not row)
            raise Rejected("ARR-14", odd.place, "lists and values are mixed")
        if nested and is_struct(kind.element) and len(value.values) != first:
            nested = False                                  # all structs in the order of the memory
        count, part = (first, kind.row) if nested else (prod(kind.sizes), kind.element)
        if nested and isinstance(part, ArrayKind) and len(part.sizes) > 1:
            for v in value.values:
                if isinstance(v, t.Text):
                    raise Rejected("ARR-19", v.place, "a string in a list is one row, not several")
        if len(value.values) != count:
            raise Rejected("ARR-14" if nested else "ARR-4", value.place, f"{len(value.values)} value(s) for {count}")
        return [slot for k, v in enumerate(value.values) for slot in self.list_slots(part, v, k * part.size)]

    # Values of a list for a struct or union.
    def struct_slots(self, kind: StructKind, value: t.List) -> list[Slot]:
        """Every field has one; a union has one value at all."""
        if not kind.union:
            if value.field:
                raise Rejected("UNION-5", value.place, "only a union has names in its list")
            if len(value.values) != len(kind.fields):
                raise Rejected("STRUCT-6", value.place, f"{len(value.values)} value(s) for {len(kind.fields)} field(s)")
            parts: list[tuple[int, Kind]] = list(kind.fields.values())
            return [slot for (at, part), v in zip(parts, value.values) for slot in self.list_slots(part, v, at)]
        if len(value.values) != 1:
            raise Rejected("UNION-3", value.place, "a union has one value")
        name = value.field or next(iter(kind.fields), "")      # (no field: the union itself was rejected already)
        if name not in kind.fields:
            raise Rejected("UNION-3", value.place, f"there is no field {name}")
        _at, part = kind.fields[name]
        return self.list_slots(part, value.values[0], 0) + [(k, BYTE, 0) for k in range(part.size, kind.size)]

    # ------------------------------------------------------------------------------------------------ expressions

    # Type of an expression.
    def check(self, e: t.Expr) -> Kind:
        """The type of a number is its natural width: what the expression has without a target (EXPR-5, EXPR-6)."""
        if e not in self.kinds:
            kind = self.find_kind(e)
            self.kinds[e] = self.declared[e] = kind
            if e in self.constant and isinstance(kind, NumberKind):
                self.kinds[e] = NumberKind(natural_size(self, e))
        return self.kinds[e]

    # Type of an expression that is not a part of another one.
    def own_type(self, e: t.Expr) -> Kind:
        """A named constant, a member of an enum, sizeof(), loww() … alone has its declared type (EXPR-8, ENUM-9, FN-6), any other
        constant counts by its value."""
        kind = self.decayed(e)
        return self.declared[e] if isinstance(e, (t.Name, t.Field, t.Call)) and e in self.constant else kind

    # The same for a value: the name of an array is its address.
    def decayed(self, e: t.Expr) -> Kind:
        """Also for a row (ARR-16)."""
        kind = self.check(e)
        if isinstance(kind, ArrayKind):
            return PointerKind(kind.element)            # (nothing is read there, PORT-5)
        self.check_port(e, "WR", "RD")
        return kind

    # True when the compiler has to compute the value.
    def is_constant(self, e: t.Expr) -> bool:
        """CONST-7"""
        if isinstance(e, t.List):
            return False
        self.check(e)
        return e in self.constant

    # Value of an expression that has to be constant.
    def constant_value(self, e: t.Expr, rule: str, size: int = 4) -> int:
        """For a place with `size` bytes."""
        if not self.is_constant(e):
            raise Rejected("CONST-8", e.place, f"a constant expression is necessary ({rule})")
        return whole_value(self, e, size)

    # True for the constant 0.
    def is_zero(self, e: t.Expr) -> bool:
        """Division by it is an error; not when the value depends on the width of the expression (-5 >> 8, CONST-13)."""
        return self.is_constant(e) and not depends_on_width(self, e) and exact(self, e, widest_operand(self, e)) == 0

    # Value of a constant or of a member of an enum.
    def named_value(self, e: t.Expr) -> int:
        """check(e) has found it."""
        if isinstance(e, t.Field):
            assert isinstance(e.base, t.Name)
            info = self.infos[e.base]
            assert isinstance(info, EnumInfo)
            return info.values[e.name]
        assert isinstance(e, t.Name)
        info = self.infos[e]
        assert isinstance(info, VariableInfo) and info.value is not None
        return info.value

    # What a name means here.
    def look_up(self, e: t.Name | t.Call) -> Info:
        """A local variable hides a global name (LEX-4)."""
        info = self.routine.names.get(e.name) if self.routine else None
        info = info or self.global_info(e.name, e.place)
        if info is None:
            raise Rejected("CALL-2" if isinstance(e, t.Call) else "DECL-3", e.place, f"unknown name {e.name}")
        if not isinstance(info, RoutineInfo) and info.state != "done" and not (isinstance(info, VariableInfo) and info.state == "busy" and not info.is_const):
            self.complete(info)
        self.infos[e] = info
        return info

    # Type of an expression that was not checked before.
    def find_kind(self, e: t.Expr) -> Kind:
        """Enters constants into self.constant."""
        match e:
            case t.Number():
                self.constant.add(e)
                return NumberKind(size_of_value(e.value))
            case t.Text():
                return PointerKind(BYTE)
            case t.Name():
                info = self.look_up(e)
                if not isinstance(info, VariableInfo):
                    raise Rejected("SYNTAX", e.place, f"{e.name} is no value")
                if info.is_value:
                    if info.value is None:
                        raise Rejected("CONST-10", e.place, f"{e.name} depends on itself or has no value")
                    self.constant.add(e)
                return info.kind
            case t.Field():
                return self.field_kind(e)
            case t.Index():
                return self.index_kind(e)
            case t.Deref():
                kind = self.decayed(e.base)
                if not isinstance(kind, PointerKind):
                    raise Rejected("PTR-2", e.place, "only a pointer can be dereferenced")
                return kind.target
            case t.Call():
                return self.check_call(e)
            case t.Unary():
                return self.unary_kind(e)
            case t.Binary():
                return self.binary_kind(e)
        raise Rejected("SYNTAX", e.place, "a list is no value of an expression")

    # base.name
    def field_kind(self, e: t.Field) -> Kind:
        """LEX-5: the enum is meant, unless a local struct variable has its name."""
        if isinstance(e.base, t.Name):
            local = self.routine.names.get(e.base.name) if self.routine else None
            info = self.global_info(e.base.name, e.base.place) if local is None or not isinstance(local.kind, StructKind) else None
            if isinstance(info, EnumInfo) and not (local is not None and isinstance(local.kind, StructKind)):
                if info.state != "busy":
                    self.complete(info)
                if e.name not in info.values:
                    raise Rejected("ENUM-5" if info.state == "busy" else "ENUM-8", e.place, f"{e.base.name} has no member {e.name} (here)")
                self.infos[e.base] = info
                self.constant.add(e)
                return NUMBERS[info.node.base]
        kind = self.check(e.base)
        if not isinstance(kind, StructKind):
            raise Rejected("STRUCT-8", e.place, f"{kind} has no fields")
        if e.name not in kind.fields:
            raise Rejected("STRUCT-8", e.place, f"{kind} has no field {e.name}")
        return kind.fields[e.name][1]

    # base[index]
    def index_kind(self, e: t.Index) -> Kind:
        """ARR-7 to ARR-10, PTR-15"""
        kind = self.check(e.base)
        if not isinstance(kind, (ArrayKind, PointerKind)):
            raise Rejected("PTR-2", e.place, f"{kind} has no elements")
        index = self.decayed(e.index)
        if not isinstance(index, NumberKind) or index.size > 2 and e.index not in self.constant:
            raise Rejected("ARR-9", e.index.place, "an index is a byte or a word")
        if e.index in self.constant:
            value = exact(self, e.index, max(2, widest_operand(self, e.index)))         # EXPR-5
            if isinstance(kind, ArrayKind) and not 0 <= value < kind.sizes[0]:
                raise Rejected("ARR-10", e.index.place, f"there is no element {value}")
            if index.size > 2:
                raise Rejected("ARR-9", e.index.place, "an index has at most 16 bits")
        return kind.row if isinstance(kind, ArrayKind) else kind.target

    # -x ~x !x @x
    def unary_kind(self, e: t.Unary) -> Kind:
        """PTR-6, STRUCT-9, ADDR-1, ADDR-2"""
        if e.op == "@":
            kind = self.address_kind(e.operand)
            if kind == WORD:
                self.addresses.add(e)
            return kind
        kind = self.decayed(e.operand)
        if is_struct(kind):
            raise Rejected("STRUCT-9", e.place, "a struct is not a number")
        if e.operand in self.constant:
            self.constant.add(e)
        if e.op == "!":
            return BYTE
        if e.operand in self.addresses:             # TYPE-9: computed from the address of a routine, still an address
            self.addresses.add(e)
        if isinstance(kind, PointerKind):
            raise Rejected("PTR-6", e.place, f"{e.op} needs a number, not a pointer")
        return kind

    # @x
    def address_kind(self, e: t.Expr) -> Kind:
        """ADDR-5: the address of data knows its elements, that of a routine is a word."""
        if isinstance(e, t.Name):
            info = self.look_up(e)
            if isinstance(info, RoutineInfo):
                self.addresses_of.setdefault(self.routine.key if self.routine else "", set()).add(info.key)
                return WORD
        if not isinstance(e, (t.Name, t.Index, t.Field, t.Deref)):
            raise Rejected("ADDR-2", e.place, "a computed value has no address")
        kind = self.check(e)
        if e in self.constant:
            raise Rejected("ADDR-2", e.place, "a constant has no address")
        root = self.root(e)
        if isinstance(root, t.Call) and not any(isinstance(x, t.Deref) or isinstance(x, t.Index) for x in self.steps(e)):
            raise Rejected("ADDR-2", e.place, "the result of a function has no address")
        return PointerKind(kind.element if isinstance(kind, ArrayKind) else kind)

    # The expression and all its bases.
    def steps(self, e: t.Expr) -> Iterator[t.Expr]:
        """a[i].x, a[i], a"""
        yield e
        while isinstance(e, (t.Index, t.Field, t.Deref)):
            e = e.base
            yield e

    # An expression that is a number.
    def check_number(self, e: t.Expr) -> NumberKind:
        """No pointer, no struct."""
        kind = self.decayed(e)
        if not isinstance(kind, NumberKind):
            raise Rejected("STRUCT-9" if is_struct(kind) else "PTR-6", e.place, f"a number is necessary, not {kind}")
        return kind

    # The distance by which a pointer is moved.
    def check_offset(self, e: t.Expr) -> None:
        """PTR-5: a byte or a word; a constant counts by its value."""
        if self.check_number(e).size > 2:
            raise Rejected("PTR-5", e.place, "the offset of a pointer has at most 16 bits")
        self.check_whole(e, 2)

    # An expression for a place in memory.
    def check_address(self, e: t.Expr, rule: str) -> None:
        """peek(), poke(): not a long"""
        kind = self.decayed(e)
        if is_struct(kind) or kind.size > 2:
            raise Rejected(rule, e.place, "an address is a byte, a word or a pointer")

    # The right side of / % << >>.
    def check_right(self, op: str, value: t.Expr, constant: bool = False) -> None:
        """The constant 0 (EXPR-2, CONST-14) and a negative count (EXPR-18) are errors.  One that depends on the width of the expression
        is a number without a sign (CONST-13)."""
        if op in ("/", "%") and self.is_zero(value):
            raise Rejected("CONST-14" if constant else "EXPR-2", value.place, "division by zero")
        if op in ("<<", ">>") and self.is_constant(value) and not depends_on_width(self, value) and exact(self, value, widest_operand(self, value)) < 0:
            raise Rejected("EXPR-18", value.place, "a negative shift count")

    # left op right
    def binary_kind(self, e: t.Binary) -> Kind:
        """Numbers, pointers and the comparison of structs."""
        left, right = self.decayed(e.left), self.decayed(e.right)
        both_constant = e.left in self.constant and e.right in self.constant
        depends = both_constant and depends_on_width(self, e)          # (computed at run time in the width of the expression)
        for side, kind in ((e.left, left), (e.right, right)):
            if kind.size == 8 and (not both_constant or depends) and side in self.constant:
                raise Rejected("EXPR-8", side.place, "a constant part of an expression has at most 32 bits")
        if is_struct(left) or is_struct(right):
            if e.op not in ("==", "!=") or not (is_struct(left) and is_struct(right)):
                raise Rejected("EXPR-13" if is_struct(left) and is_struct(right) else "STRUCT-9", e.place, "a struct is not a number")
            if left.size != right.size:
                raise Rejected("EXPR-12", e.place, "the structs have different sizes")
            return BYTE
        if e.op in COMPARISONS:
            for one, other, kind in ((e.left, e.right, left), (e.right, e.left, right)):
                if isinstance(kind, PointerKind) and not self.comparable(one, other):
                    raise Rejected("PTR-10", e.place, "a pointer is compared with pointers, words and 0")
        if e.op in COMPARISONS or e.op in ("&&", "||"):
            if both_constant:
                self.constant.add(e)
            return BYTE
        if e.left in self.addresses or e.right in self.addresses:
            self.addresses.add(e)
        if isinstance(left, PointerKind) or isinstance(right, PointerKind):
            return self.moved_pointer(e, left, right, both_constant)
        self.check_right(e.op, e.right, both_constant)
        if both_constant:
            self.constant.add(e)
        assert isinstance(left, NumberKind) and isinstance(right, NumberKind)
        return max(left, right, key=lambda kind: kind.size)

    # True when a pointer can be compared with this value.
    def comparable(self, pointer: t.Expr, other: t.Expr) -> bool:
        """PTR-9, PTR-10"""
        if isinstance(pointer, t.Text) or isinstance(other, t.Text):
            return False
        kind = self.decayed(other)
        if isinstance(kind, PointerKind):
            return True
        return self.own_type(other) == WORD or isinstance(other, t.Number) and other.value == 0

    # Arithmetic with pointers.
    def moved_pointer(self, e: t.Binary, left: Kind, right: Kind, constant: bool) -> Kind:
        """p + n, n + p, p - n, p - q"""
        if isinstance(left, PointerKind) and isinstance(right, PointerKind):
            if e.op != "-":
                raise Rejected("PTR-6", e.place, f"two pointers cannot be used with {e.op}")
            if left.target is not right.target and left.target != right.target:
                raise Rejected("PTR-4", e.place, "the pointers have different types")
            if constant and (exact(self, e.left, 2) - exact(self, e.right, 2)) % left.target.size == 0:
                self.constant.add(e)
            return WORD
        if e.op not in ("+", "-") or e.op == "-" and isinstance(right, PointerKind):
            raise Rejected("PTR-6", e.place, f"a pointer cannot be used with {e.op}")
        self.check_offset(e.right if isinstance(left, PointerKind) else e.left)
        if constant:
            self.constant.add(e)
        return left if isinstance(left, PointerKind) else right

    # ------------------------------------------------------------------------------------------------ calls

    # A call of a routine or of a built-in function.
    def check_call(self, e: t.Call, as_statement: bool = False) -> Kind:
        """The type of the result."""
        if e.name in BUILTIN:
            return self.builtin_kind(e)
        info = self.global_info(e.name, e.place)
        if not isinstance(info, RoutineInfo):
            raise Rejected("CALL-2", e.place, f"unknown routine {e.name}")
        self.infos[e] = info
        if "INTERRUPT" in info.node.modifiers:
            raise Rejected("IRQ-5", e.place, f"{e.name} is an interrupt handler and cannot be called")
        self.calls_of.setdefault(self.routine.key if self.routine else "", set()).add(info.key)
        routine, self.routine = self.routine, None
        try:
            self.complete_routine(info)
        finally:
            self.routine = routine
        args = e.args
        if len(args) > len(info.params):
            raise Rejected("CALL-12" if None in args else "CALL-4", e.place, "too many arguments")
        for k, param in enumerate(info.params):
            argument = args[k] if k < len(args) else None
            if argument is not None:
                self.check_argument(param, argument)
            elif info in self.defaults:
                raise Rejected("CALL-26", e.place, f"the default value of {param.node.name} depends on itself")
            elif param.node.initial is None:
                raise Rejected("CALL-11" if k < len(args) else "CALL-4", e.place, f"the argument {param.node.name} is missing")
        if info.result is None and not as_statement:
            raise Rejected("CALL-3", e.place, "a procedure has no result")
        return info.result or BYTE

    # low(), high(), loww(), highw(), sizeof(), peek()
    def builtin_kind(self, e: t.Call) -> Kind:
        """FN"""
        if e.name == "POKE":
            raise Rejected("FN-7", e.place, "poke() is a statement")
        argument = e.args[0] if len(e.args) == 1 else None
        if argument is None:
            raise Rejected("FN-10" if e.name == "PEEK" else "FN-3", e.place, "one argument is necessary")
        if e.name == "SIZEOF":
            self.size_of_name(e)
            self.constant.add(e)
            return WORD
        if e.name == "PEEK":
            self.check_address(argument, "FN-10")
            return BYTE
        kind = self.decayed(argument)
        if is_struct(kind):
            raise Rejected("FN-3", argument.place, "a struct is not a number")
        if e.name in ("LOWW", "HIGHW") and (not isinstance(kind, NumberKind) or kind.size < 4):
            raise Rejected("FN-4", argument.place, f"{e.name.lower()}() needs a long")
        if argument in self.constant:
            self.constant.add(e)
        return BYTE if e.name in ("LOW", "HIGH") else WORD

    # sizeof(S), sizeof(variable)
    def size_of_name(self, e: t.Call) -> int:
        """The name is looked up once, in its routine."""
        if e not in self.sizes:
            self.sizes[e] = self.find_size(e)
        return self.sizes[e]

    # The same for a name that was not looked up before.
    def find_size(self, e: t.Call) -> int:
        """LEX-5: the struct is meant, unless a local struct variable has its name."""
        name = e.args[0]
        if not isinstance(name, t.Name):
            raise Rejected("FN-6", e.place, "sizeof() needs a name")
        local = self.routine.names.get(name.name) if self.routine else None
        info = self.global_info(name.name, name.place) if local is None or not isinstance(local.kind, StructKind) else None
        if isinstance(info, StructInfo) and not (local is not None and isinstance(local.kind, StructKind)):
            if info.state != "busy":
                self.complete(info)
            return info.kind.size
        found = local or info
        if not isinstance(found, VariableInfo):
            raise Rejected("FN-6", name.place, f"{name.name} is neither a struct nor a variable")
        if found.state == "":
            self.complete(found)
        if not isinstance(found.kind, StructKind):
            raise Rejected("FN-6", name.place, f"{name.name} is no struct")
        return found.kind.size

    # An address that the linker knows.
    def is_static_address(self, e: t.Expr) -> bool:
        """ADDR-6: without a computed index, also with low(), high() and constants added, and the distance of two addresses."""
        match e:
            case t.Text():
                return True
            case t.Unary(op="@"):
                return all(self.is_static_step(x) for x in self.steps(e.operand))
            case t.Call(name="LOW" | "HIGH") if e.args[0] is not None:
                return self.is_static_address(e.args[0])
            case t.Binary(op="+" | "-"):
                left, right = self.is_static_address(e.left), self.is_static_address(e.right)
                return left and (self.is_constant(e.right) or right and e.op == "-") or e.op == "+" and self.is_constant(e.left) and right
        return isinstance(self.kinds.get(e), ArrayKind) and all(self.is_static_step(x) for x in self.steps(e))

    # A distance in a BYTE of constant data.
    def check_distance(self, kind: Kind, value: t.Expr) -> None:
        """ADDR-6: as every constant it has to fit; only the linker knows the distance of two variables."""
        if kind.size == 1 and self.decayed(value).size > 1:
            variable, distance = self.static_value(value)
            if variable or distance % 0x10000 > 0xFF:
                raise Rejected("ADDR-6", value.place, "the distance does not fit into a byte")

    # What is_static_address() accepts, without low() and high().
    def static_value(self, e: t.Expr) -> tuple[str, int]:
        """(variable, bytes from its beginning); a number has no variable, the distance of two variables is unknown: ?"""
        if self.is_constant(e):
            return "", self.constant_value(e, "ADDR-6", 2)
        kind = self.decayed(e)
        if isinstance(e, t.Binary):
            (left_name, left), (right_name, right) = self.static_value(e.left), self.static_value(e.right)
            if isinstance(kind, PointerKind):               # (the number counts elements)
                left, right = (left if left_name else left * kind.target.size), (right if right_name else right * kind.target.size)
            elif left_name and right_name:
                pointer = self.decayed(e.left)
                assert isinstance(pointer, PointerKind)
                return "" if left_name == right_name else "?", (left - right) // pointer.target.size
            return left_name or right_name, left + right if e.op == "+" else left - right
        name, offset = "", 0
        for step in self.steps(e.operand if isinstance(e, t.Unary) else e):
            if isinstance(step, t.Field):
                struct = self.kinds[step.base]
                assert isinstance(struct, StructKind)
                offset += struct.fields[step.name][0]
            elif isinstance(step, t.Index):
                offset += self.constant_value(step.index, "ADDR-6", 2) * self.kinds[step].size
            if isinstance(step, (t.Index, t.Deref)) and self.is_constant(step.base):       # (behind a constant pointer: a number)
                return "$", offset + self.constant_value(step.base, "ADDR-6", 2)
            if isinstance(step, t.Name):
                name = step.name
        return name, offset

    # One step on the way to an object whose address is known.
    def is_static_step(self, e: t.Expr) -> bool:
        """A name, a field, an element with a constant index; behind a pointer only when it is a constant (CONST-4)."""
        if isinstance(e, t.Deref):
            return self.is_constant(e.base)
        if isinstance(e, t.Index):
            return self.is_constant(e.index) and (isinstance(self.kinds[e.base], ArrayKind) or self.is_constant(e.base))
        return isinstance(e, (t.Name, t.Field))
