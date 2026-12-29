
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

"""Code generation: expressions, assignments, calls, statements and routines (loops: codegen_loops.py)."""

import re
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import groupby, takewhile
from math import gcd
from typing import Any, Callable, Iterable, Iterator, NamedTuple, NoReturn, Sequence, cast

from algebra import Algebra
from asm_blocks import ASM_BEGIN, ASM_END, hide_asm_blocks, restore_asm_blocks
from asm_model import VOLATILE_MARK
from ast_nodes import (
    AsmBlock, AssignStmt, BinaryExpr, BinOp, BreakStmt, CallExpr, CallStmt, ContinueStmt, DerefExpr, ErrorDirective, Expr,
    FieldAccess, ForStmt, Identifier, IfStmt, InfoDirective, IntLiteral, ListInit, RepeatUntilStmt, ReturnStmt, StringLiteral,
    StructLiteral, SubscriptExpr, SwitchStmt, UnaryExpr, UnOp, WarningDirective, WhileStmt,
)
from ast_walker import BUILTIN_CALLS, PART_BUILTINS, PURE_BUILTINS, called_names, expr_key, nodes, root_name, symbols_in, variable_names
from codegen_loops import Location, LoopCodegen, ScaledIndex, signed
from constfold import const_is_true, const_value, const_width, fitting_value, fold_expr
from constants import const_literal, subst_const
from errors import NotConstantError, SemanticError, print_error
from initializers import Slot, init_slots
from interrupts import TEMPS, InterruptContexts, changed_registers, context_name, rename, rename_runtime, save_and_restore
from jumps import NEGATED
from runtime import RESULT_BYTES, ROUTINES, routine_lines, used_temporaries
from sema_expr import ExprTypeChecker
from sema_routine import AnalyzedRoutine
from sema_shared import case_label_value, routine_operand
from sema_types import ExprKind, ExprType
from storage import Storage
from symbols import Scope, StructFieldInfo, StructInfo, Symbol, SymbolTable, SemType
from version import __version__
from write_analysis import WriteAnalysis

# Names of the compiler in the emitted code, see CodeGen.emit()
_INTERNAL_RE = re.compile(rf"(?<![\w$])(?:{'|'.join([*TEMPS, *ROUTINES])})(?![\w$])")

# Markers of the layout (compiler_pipeline._format_assembly): two blank lines in their place, a divider, too, for a routine.
FOOTER_MARK = "; __ZAPC_FOOTER_BLOCK__"       # in front of a runtime routine at the end
ROUTINE_MARK = "; __ZAPC_ROUTINE__"           # in front of a procedure or function




class Element(NamedTuple):
    """An element or a field of a small static object: byte k is at label + offset + k, with index * scale in an index register."""
    label: str
    width: int
    offset: int
    var: Expr | None              # None: a fixed place
    scale: int
    in_zeropage: bool


# Operands of the bytes of a value, the low byte first: "#$xx" or "label+k"; with an index (variable, scale) they contain
# {R}, the place of the index register: "label+k,{R}", or "(pointer),{R}" with Y = index + k.
ByteOperands = tuple[list[str], tuple[Expr, int] | None]


# Bytes in memory that no expression of the program can name: the destination of byte-wise code.
@dataclass(frozen=True)
class BytePlace(Expr):
    """MATH0 for a LONG return value, the parameter of the called routine for an argument (see _try_wide_assign)."""
    operands: tuple[str, ...]


# LOW(x) … HIGHW(x): their first byte of x and how many they have.
_PARTS: dict[str, tuple[int, int]] = {"LOW": (0, 1), "HIGH": (1, 1), "LOWW": (0, 2), "HIGHW": (2, 2)}
# The same for an operation with a constant.
_PART_OPERATIONS: dict[tuple[BinOp, int], tuple[int, int]] = {(BinOp.RSHIFT, 8): (1, 3), (BinOp.RSHIFT, 16): (2, 2), (BinOp.RSHIFT, 24): (3, 1),
                                                              (BinOp.BAND, 0xFF): (0, 1), (BinOp.BAND, 0xFFFF): (0, 2)}


# a op b for two bytes that are operands in memory or known: one of them or a number; None: it has to be computed.
def _merged_byte(op: BinOp, a: str, b: str) -> str | None:
    """+ like |: only without a carry."""
    if a.startswith("#$") and b.startswith("#$") and op != BinOp.ADD:
        x, y = int(a[2:], 16), int(b[2:], 16)
        return f"#${x & y if op == BinOp.BAND else x | y if op == BinOp.BOR else x ^ y:02X}"
    if op == BinOp.BAND and "#$00" in (a, b):
        return "#$00"
    if op == BinOp.BOR and "#$FF" in (a, b):
        return "#$FF"
    neutral: str = "#$FF" if op == BinOp.BAND else "#$00"
    return b if a == neutral else a if b == neutral else None


class CodeGen:
    """The assembler text of a program that sema has checked.

    A value is in A (1 byte), A/X (2 bytes) or MATH0 (4 bytes).  The lines go through emit(), except for the texts of the user."""

    def __init__(self, symtab: SymbolTable, routines: list[AnalyzedRoutine], *, is_65c02: bool, optimize: bool,
                 source_lines: dict[str, list[str]], seg_zp: str, seg_bss: str, seg_code: str, zp_start: int) -> None:
        """routines: those that are not left out.  compile_program() sets what has the comment "pipeline"."""
        self.is_65c02: bool = is_65c02
        self.optimize: bool = optimize              # -O1: variables can stay in registers
        self.seg_zp, self.seg_bss, self.seg_code = seg_zp, seg_bss, seg_code
        self.zp_start: int = zp_start               # first address in zero page for the program, 0: Storage decides
        self.source_lines: dict[str, list[str]] = source_lines      # file → its lines, for the comments
        self.code: list[str] = []
        # Names and types: the global scope, or that of the routine whose code is being generated, see scope()
        self.global_symtab: SymbolTable = symtab
        self.current_symtab: Scope = symtab
        self.tc: ExprTypeChecker = ExprTypeChecker(symtab, checked=True)
        self.routines: dict[str, AnalyzedRoutine] = {r.ast.name: r for r in routines}
        self.params: dict[str, list[Symbol]] = {r.ast.name: [r.symtab.local.lookup(p.name) for p in r.ast.params] for r in routines}
        self.exports: set[str] = set()              # names that code outside of the program can use (pipeline)
        # The place of the code that is being generated
        self.current_node: Any = None               # statement or declaration
        self.current_routine: AnalyzedRoutine | None = None
        self.exits: list[tuple[str | None, str]] = []               # loops and switches: targets of CONTINUE (None: a switch) and BREAK
        self._interrupt_exit: str | None = None     # end of the procedure with #INTERRUPT
        self._context: int = 0                      # of the interrupts, see use_context()
        self._in_loop_test: bool = False            # the condition of a loop: WORD variables are compared high bytes first
        self._volatile_access: bool = False         # volatile data are read through a pointer
        # Analyses (pipeline)
        self.writes: WriteAnalysis = WriteAnalysis()
        self.contexts: InterruptContexts = InterruptContexts(self.writes, set())
        self.variables: dict[str, Symbol] = {}      # label → variable, without the hidden ones of loops
        self.port_labels: set[str] = set()          # labels of ports, and of all volatile memory
        self.volatile_labels: set[str] = set()
        self.fixed_labels: dict[str, tuple[int, int]] = {}      # variables at fixed addresses: label → first address, the one behind it
        self.peeked_labels: set[str] = set()        # variables that PEEK / POKE reach directly: volatile for the optimiser (FN-9)
        self.for_temp_map: dict[int, set[str]] = {}                 # id(loop) → its hidden variables
        self.loops: LoopCodegen = LoopCodegen(self)
        # Memory: variables, temporaries (context → name → bytes, measured), data in the program
        self.symbols: list[Symbol] = []             # variables and constants of the program, also local ones
        self.storage: Storage
        self._context_temps: dict[int, dict[str, int]] = {}
        self._on_trial: bool = False                # the code is generated only to measure the temporaries
        self._ms_top: int = 0                       # bytes of MATH_STACK in use
        self.touches_memory: set[str] = set()       # routines that write their locals or temporaries
        self.runtime: dict[int, set[str]] = defaultdict(set)        # context → runtime routines that its code calls
        self.string_literals: dict[str, str] = {}   # text → label
        self.array_literals: dict[tuple[int | str, ...], tuple[str, bool]] = {}     # bytes → label, True: elements of 2 bytes
        self.jump_tables: list[tuple[str, list[str]]] = []          # label of the table of a switch, targets
        self.label_id: int = 0
        self._constant_indices: dict[int, IntLiteral] = {}          # the same object for the same offset
        self._algebra = Algebra(self._pointee_size, self._width)
        self._folded: dict[int, Expr] = {}          # expressions without constants to replace, by their id (see folded())
        self._split: dict[int, tuple[Expr, Expr, int]] = {}         # indices by their id, see split_index()
        # Index register cache for small-array accesses: reg → ((var_asm, scale), code_pos, last_line)
        self._idx_reg_cache: dict[str, tuple[tuple[str, int | str], int, str]] = {}

    # Names in the block belong to this scope: the global one or that of a routine.
    @contextmanager
    def scope(self, symtab: Scope) -> Iterator[None]:
        """For symbols, types and constants; the old scope comes back at the end."""
        saved = self.current_symtab, self.tc.symtab
        self.current_symtab = self.tc.symtab = symtab
        self._folded, self._split = {}, {}
        yield
        self.current_symtab, self.tc.symtab = saved
        self._folded, self._split = {}, {}

    # The code in the block accesses volatile data or not.
    @contextmanager
    def _marked(self, volatile: bool) -> Iterator[None]:
        """emit() marks its accesses through pointers for the optimiser, which never leaves out a store through a pointer."""
        previous: bool = self._volatile_access
        self._volatile_access = volatile
        yield
        self._volatile_access = previous

    # Type of an expression.
    def tc_check(self, expr: Expr) -> ExprType:
        """sema has checked every statement, an error here is one of the compiler; #RD / #WR of a port are not checked again,
        because the code generator asks for the types of targets, too."""
        try:
            return self.tc.check(expr, reading=False)
        except SemanticError as error:
            raise AssertionError(f"{error.filename}:{error.line}:{error.col}: not found by the semantic analysis: {error}") from error

    # Bytes of the value of an expression: 1, 2 or 4 (its own width: that of the widest operand).
    def _width(self, expr: Expr) -> int:
        """An address has 2, also the one that a struct stands for."""
        t: SemType = self.tc_check(expr).sem_type
        return 2 if t.is_struct_value else t.width

    # Size of what a pointer points to, 0 for a number.
    def _pointee_size(self, expr: Expr) -> int:
        """By the type of an expression."""
        t: SemType = self.tc_check(expr).sem_type
        return t.pointee_size if t.is_pointer else 0

    # An expression with the values of its constants.
    def folded(self, expr: Expr, width: int | None = None) -> Expr:
        """In the current scope.  The parts of a sum with the result are not folded again.  width: of the place in bytes; a constant that
        depends on it gets its value, else _constant_part() finds it (CONST-13)."""
        if id(expr) in self._folded:
            return expr
        result: Expr = self._algebra.collected(fold_expr(subst_const(expr, self.current_symtab)))
        n: int | None = self._try_eval_const(result, width) if width is not None else None
        if n is not None:
            result = IntLiteral(n)
        waiting: list[Expr] = [result]
        while waiting:
            part = waiting.pop()
            self._folded[id(part)] = part
            waiting += [part.left, part.right] if isinstance(part, BinaryExpr) else [part.expr] if isinstance(part, UnaryExpr) else []
        return result

    # A label of the compiler that nothing else has.
    def new_label(self, prefix: str) -> str:
        """prefix: what it is for."""
        self.label_id += 1
        return f"__ZAP_{prefix}_{self.label_id}"

    # Label of a routine or a global variable.
    def asm_symbol_name(self, name: str) -> str:
        """The name of a constructor (`__CONSTRUCTOR__FILE`) is one already."""
        return name if name.startswith("__") else f"_{name}"

    _MAX_STACKED_STRUCT = 64        # bytes; the stack has 256 for the whole program
    _MAX_UNROLLED_STRUCT = 6        # bytes; longer ones are copied by the loop of _emit_block_copy()

    # ---- Lines -----------------------------------------------------------------------------

    _OFFSET_CHAIN_RE = re.compile(r"(?<![\w$])([A-Za-z_][\w$]*)((?:\+\d+){2,})(?![\w$])")

    _INDIRECT_RE = re.compile(r"\t[A-Z]{3} \([\w$+]+\)(?:,Y)?$|\t[A-Z]{3} \([\w$+]+,X\)$")

    # '<' and '>' bind tighter than '+' in ca65: #>LABEL+3 is (>LABEL)+3, not the page of LABEL+3.
    _ADDR_BYTE_RE = re.compile(r"#([<>])([A-Za-z_$][\w$]*[+-]\d+)(?![\w$+])")

    _DISTANCE_RE = re.compile(r"(?<![\w$])([A-Za-z_][\w$]*)([+-]\d+)(?![\w$])")

    # Operand with an index register: instructions that also have a form for zero page
    _INDEXED_RE = re.compile(r"(\t(?:[A-Z]{3} (?=.*,X)|LDX (?=.*,Y)))(([\w$]+)([+-]\d+)?,[XY])$")

    # One line of the generated code.
    def emit(self, line: str) -> None:
        """TMP0, MATH0, MUL16_AX … get their underscores (another name is the parameter _P$TMP1); an address has one spelling.  A comment
        shows the source as it is."""
        if line.lstrip().startswith(";"):
            self.code.append(line)
            return
        line = self._inside_memory(self._canonical_offsets(_INTERNAL_RE.sub(r"__\g<0>", line)))
        if self._volatile_access and self._INDIRECT_RE.match(line):
            line = f"{line}\t{VOLATILE_MARK}"
        elif m := self._INDEXED_RE.match(line):                 # ca65 takes the short form, with which label + index stays in the zero page
            place: tuple[int, int] | None = self.fixed_labels.get(m[3])         # ("$00…": data behind a constant pointer)
            if m[3].startswith("$00") or place is not None and place[0] + int(m[4] or 0) < 256 < place[1]:
                line = f"{m[1]}a:{m[2]}"
        self.code.append(line)

    # One spelling per address: LABEL+3+1 → LABEL+4 (optimisers compare operands as text), #<LABEL+3 → #<(LABEL+3).
    @classmethod
    def _canonical_offsets(cls, line: str) -> str:
        """Only chains of decimal offsets behind a symbol."""
        def fold(m: re.Match) -> str:
            """The sum of the chain."""
            return f"{m[1]}+{sum(map(int, m[2].split('+')[1:]))}"
        return cls._ADDR_BYTE_RE.sub(r"#\1(\2)", cls._OFFSET_CHAIN_RE.sub(fold, line))

    # An address in front of the beginning or behind the end of the memory: it goes on at the other end.
    def _inside_memory(self, line: str) -> str:
        """Variables at fixed addresses: ca65 computes label+off with more than 16 bits and rejects it.  Others: see can_link()."""
        def address(m: re.Match) -> str:
            """The number, or the text as it is."""
            place = self.fixed_labels.get(m[1])
            if place is None or 0 <= place[0] + int(m[2]) <= 0xFFFF:
                return m[0]
            return f"${place[0] + int(m[2]) & 0xFFFF:04X}"
        return self._DISTANCE_RE.sub(address, line) if self.fixed_labels else line

    # The source line of a statement or of a declaration as a comment in front of its code.
    def _emit_source_line(self, node: Any) -> None:
        """Statements that are made of one of the source (compound_assign.py) have the same place: one comment.  It is also the
        place of errors, see _raise_error()."""
        if not getattr(node, "filename", ""):           # (an asm block has no place)
            return
        last, self.current_node = self.current_node, node
        if last is None or (last.filename, last.line, last.col) != (node.filename, node.line, node.col):
            self.emit(f"\n{self._source_comment(node)}")

    # `; FILE LINE: text`
    def _source_comment(self, node: Any) -> str:
        """The line where the node begins."""
        return f"; {node.filename} {node.line}: {self.source_lines[node.filename][node.line - 1]}"

    # A limit of the compiler that sema does not know: an error of the user at the node or at the current statement.
    def _raise_error(self, msg: str, node: Any = None) -> NoReturn:
        """Some nodes that the compiler makes have no place."""
        raise SemanticError(msg, node=node if getattr(node, "line", 0) else self.current_node)

    # NAME = VALUE, the `=` in one column.
    def emit_equate(self, name: str, value: str) -> None:
        """At least one space."""
        self.emit(f"{name:<23} = {value}")

    # ---- Values and memory -----------------------------------------------------------------

    # Constant bytes → memory: numbers and the immediate operands `<label`, `>label`.
    def _store_bytes(self, dest: str, data: Iterable[int | str]) -> None:
        """Equal bytes share one LDA, in the order of their first place; a 0 needs none on the 65C02.  data: see _immediate()."""
        places: dict[int | str, list[str]] = {}
        for k, byte in enumerate(data):
            places.setdefault(byte, []).append(self._label_plus(dest, k))
        for byte, operands in places.items():
            store: str = "STZ" if byte == 0 and self.is_65c02 else "STA"
            if store == "STA":
                self.emit(f"\tLDA {self._immediate(byte)}")
            for operand in operands:
                self.emit(f"\t{store} {operand}")

    # The two bytes of an address that the linker knows.
    @staticmethod
    def _address_bytes(place: str) -> list[int | str]:
        """Numbers when the compiler knows it, too."""
        if re.fullmatch(r"\$[0-9A-F]+", place):
            return [int(place[3:], 16), int(place[1:3], 16)]        # (four digits, see _label_plus())
        return [f"<{place}", f">{place}"]

    # A known byte as an operand.
    @staticmethod
    def _immediate(byte: int | str) -> str:
        """A number, or a text for the assembler."""
        return f"#{byte}" if isinstance(byte, str) else f"#${byte:02X}"

    # A number → `width` bytes of memory.
    def _store_const(self, dest: str, value: int, width: int) -> None:
        """Two's complement."""
        self._store_bytes(dest, [value >> 8 * k & 0xFF for k in range(width)])

    # A (1 byte), A/X (2 bytes) or MATH0 (4 bytes) → memory.
    def _store_result(self, dest: str, width: int) -> None:
        """A LONG that is wanted in MATH0 is there already."""
        if width <= 2:
            self.emit(f"\tSTA {dest}")
            if width == 2:
                self.emit(f"\tSTX {self._label_plus(dest, 1)}")
        elif dest != "MATH0":
            self._emit_block_copy("MATH0", dest, 4)

    # The same with 4 bytes at the destination.
    def _store_extended(self, dest: str, width: int) -> None:
        """The value is unsigned; A is lost when it is shorter."""
        self._store_result(dest, width)
        self._store_const(self._label_plus(dest, width), 0, 4 - width)

    # Address of a label → A/X.
    def _load_address(self, label: str) -> None:
        """The linker knows it."""
        for register, byte in zip("AX", self._address_bytes(label)):
            self.emit(f"\tLD{register} {self._immediate(byte)}")

    # Number → A (1 byte), A/X (2 bytes) or MATH0 (4 bytes).
    def _gen_const_value(self, value: int, width: int) -> None:
        """Two's complement."""
        if width == 4:
            self._store_const("MATH0", value, 4)
            return
        self.emit(f"\tLDA #${value & 0xFF:02X}")
        if width == 2:
            self.emit(f"\tLDX #${value >> 8 & 0xFF:02X}")

    # A ↔ (ptr) without an offset.
    def _emit_indirect_zero(self, op: str, ptr: str) -> None:
        """op: LDA or STA; the 6502 needs Y for it."""
        if self.is_65c02:
            self.emit(f"\t{op} ({ptr})")
        else:
            self.emit("\tLDY #$00")
            self.emit(f"\t{op} ({ptr}),Y")

    # Call of a runtime routine (runtime.py), which the program then contains.
    def _call_runtime(self, routine: str) -> None:
        """Every context of the interrupts has its own ones."""
        self.runtime[self._context].add(routine)
        self.emit(f"\tJSR {routine}")

    # The first `size` bytes of a variable.
    @staticmethod
    def bytes_of(name: str, size: int) -> list[str]:
        """Operands, the lowest byte first."""
        return [name, *(f"{name}+{k}" for k in range(1, size))]

    # value += operand (-= with down); the operand is one byte: a constant or a label.
    def _emit_step(self, value: list[str], operand: str, down: bool, pages: Iterable[str] = ()) -> None:
        """value: the low bytes of it that can change.  pages: variables whose byte 1 changes together with byte 1 of it (hidden pointers of
        loops)."""
        places: list[list[str]] = [[place] for place in value]
        if places[1:]:
            places[1][:0] = [f"{name}+1" for name in pages]
        if operand == "#$01":
            self._emit_count(places, down)
            return
        self.emit(f"\tLDA {value[0]}")
        self.emit("\tSEC" if down else "\tCLC")
        self.emit(f"\t{'SBC' if down else 'ADC'} {operand}")
        self.emit(f"\tSTA {value[0]}")
        if places[1:]:
            self._emit_carry(places[1:], down)

    # The number in places + 1 when the carry is set (- 1 when it is clear, with down).
    def _emit_carry(self, places: list[list[str]], down: bool) -> None:
        """places: see _emit_count()."""
        done: str = self.new_label("NO_CARRY")
        self.emit(f"\t{'BCS' if down else 'BCC'} {done}")
        self._emit_count(places, down)
        self.emit(f"{done}:")

    # The number in places + 1, or - 1 with down.
    def _emit_count(self, places: list[list[str]], down: bool) -> None:
        """places: for every byte, the lowest one first, the variables that hold it.  A higher byte is touched only after a carry."""
        skip: list[str] = [self.new_label("INC_WORD") for _ in places[1:]]
        if not down:
            for k, names in enumerate(places):
                for name in names:
                    self.emit(f"\tINC {name}")
                if skip[k:]:
                    self.emit(f"\tBNE {skip[0]}")
            if skip:
                self.emit(f"{skip[0]}:")
            return
        for names, label in zip(places, skip):
            self.emit(f"\tLDA {names[-1]}")
            self.emit(f"\tBNE {label}")
        for k in range(len(places) - 1, -1, -1):
            for name in places[k]:
                self.emit(f"\tDEC {name}")
            if k:
                self.emit(f"{skip[k - 1]}:")

    # WORD or pointer in memory += constant.
    def _emit_add_const(self, value: list[str], n: int) -> None:
        """value: its two bytes.  n is not 0; a negative number is subtracted."""
        low, high, down = abs(n) & 0xFF, abs(n) >> 8 & 0xFF, n < 0
        if not high:
            self._emit_step(value, f"#${low:02X}", down)
            return
        if not low and high <= 2:               # one or two pages
            for _ in range(high):
                self.emit(f"\t{'DEC' if down else 'INC'} {value[1]}")
            return
        op, flag = ("SBC", "SEC") if down else ("ADC", "CLC")
        if low:
            self.emit(f"\tLDA {value[0]}")
            self.emit(f"\t{flag}")
            self.emit(f"\t{op} #${low:02X}")
            self.emit(f"\tSTA {value[0]}")
        self.emit(f"\tLDA {value[1]}")
        if not low:
            self.emit(f"\t{flag}")
        self.emit(f"\t{op} #${high:02X}")
        self.emit(f"\tSTA {value[1]}")

    # place = place + n without a copy of it; False when the general code is needed.
    def _gen_step_assign(self, lhs: Expr, t: SemType, rhs: Expr) -> bool:
        """n: constants, or a value that has only one byte.  A port is read and written as a whole, data behind a pointer have no INC."""
        base, n = self._split_sum(rhs)
        value: Expr | None = None
        down: bool = isinstance(base, BinaryExpr) and base.op == BinOp.SUB         # … - value
        key = expr_key(lhs)
        if isinstance(base, BinaryExpr) and base.op in (BinOp.ADD, BinOp.SUB) and n == 0:
            base, value = base.left, base.right
            if not down and expr_key(value) == key:
                base, value = value, base
        if expr_key(base) != key or t.pointee_size > 1 and value is not None or self._analyse_location(lhs)[0] in self.port_labels:
            return False
        operand: str | None = None
        if value is not None:
            found = self._wide_operand_bytes(value, 4, allow_volatile=True)
            if found is None or found[1] is not None or found[0][1:] != ["#$00"] * 3:
                return False
            operand = found[0][0]
        n = signed(n * t.pointee_size, t.width)
        first: int = {0x100: 1, 0x10000: 2, 0x1000000: 3}.get(abs(n), 0)       # the byte that counts, of a LONG
        if operand is None and (n == 0 or t.width == 1 and abs(n) > 3 or t.width == 4 and abs(n) > 0xFF and not first):
            return False
        places = self._places_in_x(lhs, base, t.width, only_here=t.width == 1 and (operand is not None or abs(n) > 2))
        if places is None:
            return False
        down = down if operand is not None else n < 0
        if operand is not None:
            self._emit_step(places, operand, down)
        elif t.width == 1:
            for _ in range(abs(n)):
                self.emit(f"\t{'DEC' if down else 'INC'} {places[0]}")
        elif t.width == 2:
            self._emit_add_const(places, n)
        elif first:
            self._emit_count([[place] for place in places[first:]], down)
        else:
            self._emit_step(places, f"#${abs(n):02X}", down)
        return True

    # The bytes of a place for INC and DEC: of a variable or an element, whose index is in X; None: behind a pointer.
    def _places_in_x(self, lhs: Expr, same: Expr, width: int, only_here: bool) -> list[str] | None:
        """same: the same place on the right side.  A volatile index is read twice (VOL-2).  only_here: without an index, because LDA and STA
        can use Y as well, where the next statement looks for it."""
        both = [found for e in (lhs, same) if (found := self._wide_operand_bytes(e, width, allow_volatile=True))]
        if not both:
            return None
        (places, index), (_, again) = both
        if index is not None:
            if only_here or not self._same_index(index, cast(tuple[Expr, int], again)):
                return None
            self._emit_index_to_reg(*index, "X")
        return [o.replace("{R}", "X") for o in places]

    # True if evaluating expr may read a variable without mentioning it.
    def _expr_may_read_indirectly(self, expr: Expr, name: str) -> bool:
        """Through a call or a pointer; a local whose address is not taken is out of reach."""
        sym: Symbol = self.current_symtab.lookup(name)
        if sym.proc_name and name not in self.writes.taken_locals:
            return False
        return any(isinstance(node, (CallExpr, DerefExpr)) for node in nodes(expr))

    # True when evaluating an expression has side effects or runs code that can use every temporary.
    @staticmethod
    def _expr_has_calls(expr: Expr | str) -> bool:
        """A call of a routine, PEEK (it can read a hardware register).  LOW(x) … LOWW(x) only write a part of x."""
        return bool(called_names(expr) - PART_BUILTINS)

    # True when evaluating an expression can run a routine, also inside of another one.
    def _may_run(self, expr: Expr, routine: str) -> bool:
        """The parameters, the result and the local variables of a routine have fixed addresses: such a call overwrites them."""
        called: set[str] = called_names(expr) - BUILTIN_CALLS
        return any(name == routine or routine in self.writes.calls[name] for name in called) or (
            bool(called) and routine in self.writes.called_from_anywhere)

    # True if expr reads volatile memory (VOL-1; ports, also behind pointers, and variables at a fixed address are volatile, VOL-6).
    def _expr_reads_port(self, expr: Expr) -> bool:
        """Such a read must happen (it can clear the flags of an interrupt), also when its value is not used."""
        return (any(sym.is_volatile for sym in symbols_in(expr, self.current_symtab))
                or any(isinstance(node, DerefExpr) and self.tc_check(node).sem_type.has_port for node in nodes(expr)))

    # The statements without assignments whose value the next statement overwrites.
    def _elim_dead_stores(self, stmts: Sequence[Any]) -> list[Any]:
        """`x = 1 / x = 2`: a variable that is not volatile, a value whose evaluation does nothing else, and the next value must
        not read the variable, also not in a routine or through a pointer."""
        result: list[Any] = []
        for stmt, following in zip(stmts, [*stmts[1:], None]):
            if (isinstance(stmt, AssignStmt) and isinstance(stmt.lhs, Identifier) and isinstance(following, AssignStmt)
                    and isinstance(following.lhs, Identifier) and following.lhs.name == stmt.lhs.name
                    and not self._expr_reads_port(stmt.lhs) and not self._expr_reads_port(stmt.rhs) and not self._expr_has_calls(stmt.rhs)
                    and stmt.lhs.name not in variable_names(following.rhs)
                    and not self._expr_may_read_indirectly(following.rhs, stmt.lhs.name)):
                self.emit(f"; [dead store eliminated: {stmt.lhs.name} overwritten by next statement]")
            else:
                result.append(stmt)
        return result

    # ---- The file --------------------------------------------------------------------------

    # Comments about the compilation and what ca65 has to know.
    def gen_file_header(self, command_line: str, left_out: list[str]) -> None:
        """left_out: routines that nothing uses.  The exported names are a comment for the optimiser (asm_flow.py), which assumes
        nothing about their callers; the output does not have it."""
        self.emit(f"; Generated by Zap Compiler {__version__}")
        self.emit(f"; Command: {command_line}")
        if left_out:
            self.emit(f"; Unused routines that are left out: {', '.join(left_out)}")
        self.emit("; ==============================")
        if self.exports:
            self.emit(f"; ZAP_EXPORTS {', '.join(sorted(map(self.asm_symbol_name, self.exports)))}")
        self.emit(".DEBUGINFO +  ; Enable debug information for symbol names")
        # A CPU chosen on the command line of ca65 that has more instructions than the 65C02 (w65c02, 65816) is kept: asm blocks
        # may need it
        for line in (".IFP02", '.SETCPU "65C02"', ".ENDIF") if self.is_65c02 else ('.SETCPU "6502"',):
            self.emit(line)
        self.emit(".FEATURE\tdollar_in_identifiers")

    # The code that runs first: initial values, constructors, MAIN.
    def gen_start(self, constructors: list[str]) -> None:
        """constructors: in the order of the dependencies of their modules."""
        self.emit(f'.segment "{self.seg_code}"')
        self.emit("GLOBAL_START:")
        self.emit("; Globals initialization")
        for sym in self.global_symtab:
            self.gen_init(sym)
        for routine in self.routines.values():          # (static local variables get their values only once)
            with self.scope(routine.symtab):
                for sym in routine.locals:
                    if sym.is_static:
                        self.gen_init(sym)
        for constructor in constructors:
            self.emit(f"\tJSR {self.asm_symbol_name(constructor)}")
        self.emit("; Call MAIN")
        self.emit(f"\tJSR {self.asm_symbol_name('MAIN')}")
        self.emit("\tJMP *")

    # Runtime routines of all contexts and constant data, behind the routines of the program.
    def gen_file_footer(self) -> None:
        """The routines come first: a disassembler does not take the data for instructions."""
        self.emit(f'.segment "{self.seg_code}"')
        for n in [0, *self.contexts.numbers()]:
            start: int = len(self.code)
            for name in ROUTINES:
                if name in self.runtime[n]:
                    for line in [FOOTER_MARK, *routine_lines(name, self.is_65c02)]:
                        self.emit(line)
            self.code[start:] = rename_runtime(self.code[start:], n)
        self._gen_constant_data()
        self.emit("; End of file")

    # Texts, tables of switches, initialized data.
    def _gen_constant_data(self) -> None:
        """The texts of the user do not go through emit()."""
        self.emit("; Constant Data")
        for text, label in self.string_literals.items():
            self.code += [f"{label}:", self._text_directive(text)]
        for label, targets in self.jump_tables:
            self.emit(f"{label}:")
            for k in range(0, len(targets), 8):
                self.emit("\t.word " + ", ".join(targets[k:k + 8]))
        for data, (label, words) in self.array_literals.items():
            self.emit(f"{label}:")
            if words:
                pairs = [(low, high) for low, high in zip(data[::2], data[1::2])]       # numbers, or `<address`, `>address`
                texts = [low[1:] if isinstance(low, str) else f"${high:02X}{low:02X}" for low, high in pairs]
                self.emit("\t.word " + ", ".join(f"$FFFF&{text}" if text[0] == "(" else text for text in texts))    # (label-n and label+n can be outside of the memory)
            else:
                self.emit("\t.byte " + ", ".join(byte if isinstance(byte, str) else f"${byte:02X}" for byte in data))

    # .byte "AB", $01, "CD", $00
    @staticmethod
    def _text_directive(text: str) -> str:
        """Printable characters in quotes, the others and the quote itself as numbers, a 0 at the end."""
        parts: list[str] = []
        for printable, chars in groupby(text + "\0", key=lambda ch: " " <= ch <= "~" and ch != '"'):
            parts += ['"' + "".join(chars) + '"'] if printable else [f"${ord(ch):02X}" for ch in chars]
        return "\t.byte " + ", ".join(parts)

    # ---- Constant data ---------------------------------------------------------------------

    # Scalars of the initializer list of a variable or constant: (byte offset, type, expression) in memory order.
    def _init_slots(self, sym: Symbol) -> list[Slot]:
        """The semantic analysis has checked the initializer; every size is known."""
        return init_slots(sym.init, sym.type, sym.array_dims, self.global_symtab.structs)

    # Values of the constant arrays and structs of a scope: numbers and addresses that are known before the program runs.
    def check_constants(self, symtab, symbols: Iterable[Symbol]) -> None:
        """Before any code is generated, also for constants that nothing uses: what their initializers mention stays out of the program."""
        with self.scope(symtab):
            for sym in symbols:
                if sym.is_const and isinstance(sym.init, ListInit):
                    for _offset, t, expr in self._init_slots(sym):
                        self._check_constant(expr, t)
        self.string_literals.clear()
        self.array_literals.clear()

    # One value of constant data.
    def _check_constant(self, value: Expr, t: SemType) -> None:
        """It has to be known before the program runs and to fit into its place.  The distance of two variables, which only the linker
        knows, does not fit into a BYTE; in a list of a variable it is cut, as in an assignment."""
        known: int | list[str] | None = self._linker_constant(value, t.width)
        if known is None:
            self._raise_error("Initializer of constant data must be a constant expression", value)
        if isinstance(known, int):
            fitting_value(known, t.width, value)
        elif t.width < self.tc_check(value).sem_type.width:
            self._raise_error("An address does not fit into a BYTE, use LOW() or HIGH()", value)

    # Value that is known without running the program: a number or operands for the assembler, else None.
    def _linker_constant(self, expr: Expr, width: int) -> int | list[str] | None:
        """width: of its place in bytes; a constant is computed in this width or in its own when that is larger (CONST-13).  Operands: see
        _static_operand()."""
        computed: int = max(width, self.tc_check(expr).sem_type.width)
        n: int | None = self._try_eval_const(expr, computed)
        if n is not None:
            return n
        static: list[str] | None = self._static_operand(expr)
        if static is not None and static[0][1] == "$":
            return sum(int(operand[2:], 16) << 8 * k for k, operand in enumerate(static[:computed]))
        return static

    # Bytes of a constant value: numbers, `<address`, `>address`.
    def _constant_bytes(self, value: Expr, t: SemType) -> list[int | str]:
        """Literals, constants, enum members and expressions of them; the address of a variable or routine, or LOW() / HIGH() of it,
        which only the linker knows."""
        known: int | list[str] | None = self._linker_constant(value, t.width)
        assert known is not None
        if isinstance(known, int):
            return [known >> 8 * k & 0xFF for k in range(t.width)]
        return ([operand[1:] for operand in known] + [0, 0])[:t.width]

    # The values of a list that the program has to compute.
    def _computed_slots(self, slots: list[Slot]) -> list[Slot]:
        """The others are known before it runs."""
        return [slot for slot in slots if self._linker_constant(slot[2], slot[1].width) is None]

    # Bytes of constant values that follow each other in memory.
    def _image(self, slots: list[Slot]) -> list[int | str]:
        """The slots of an initializer leave nothing out."""
        return [byte for _offset, t, expr in slots for byte in self._constant_bytes(expr, t)]

    # Label of data in the program (equal data are stored once).
    def _data_label(self, data: list[int | str], words: bool = False) -> str:
        """words: numbers of 16 bits or addresses, which are written as such."""
        return self.array_literals.setdefault(tuple(data), (f"__ARRAY_DATA_{len(self.array_literals) + 1}", words))[0]

    # The same for the values of an initializer.
    def _slots_label(self, slots: list[Slot]) -> str:
        """In front of the program runs nothing that could change them."""
        return self._data_label(self._image(slots), all(t.width == 2 for _offset, t, _expr in slots))

    # Data of a const array or const struct.
    def _const_data_label(self, sym: Symbol) -> str:
        """The names in the initializer belong to the scope of the declaration: a constant or a variable of the routine that uses a
        global array must not hide them.  Behind a string the array is filled with 0."""
        with self.scope(self.current_symtab if sym.proc_name else self.global_symtab):
            if isinstance(sym.init, StringLiteral):
                return self._data_label(self._padded_text(sym.init.value, sym.size))
            return self._slots_label(self._init_slots(sym))

    # Codes of the characters of a string with zeros up to a size.
    @staticmethod
    def _padded_text(text: str, size: int) -> list[int | str]:
        """At least one 0 fits (ARR-18)."""
        return [*text.encode("latin-1").ljust(size, b"\0")]

    # A text with its 0 at the end.
    def _string_label(self, text: str) -> str:
        """Equal texts are stored once."""
        return self.string_literals.setdefault(text, f"__STR_DATA_{len(self.string_literals) + 1}")

    # ---- Initial values --------------------------------------------------------------------

    # The initial value of a variable.
    def gen_init(self, sym: Symbol) -> None:
        """Constants need no code: numbers are used as such, the data of arrays and structs are in the program."""
        if sym.init is None or sym.is_const:
            return
        self._emit_source_line(sym.node)
        if isinstance(sym.init, ListInit):
            self._emit_init_slots(sym.asm_name(), self._init_slots(sym))
        elif sym.is_array:
            self._emit_string_init(sym, cast(StringLiteral, sym.init).value)
        else:
            self.gen_assign(Identifier(sym.name), cast(Expr, sym.init))

    # String as the initial value of a BYTE array; the rest of the array is 0.
    def _emit_string_init(self, sym: Symbol, text: str) -> None:
        """A short rest is a part of the copied data."""
        dest, used = sym.asm_name(), len(text) + 1
        if sym.size <= 4:
            self._store_bytes(dest, self._padded_text(text, sym.size))
        elif used < sym.size <= used + 8:
            self._emit_block_copy(self._data_label(self._padded_text(text, sym.size)), dest, sym.size)
        else:
            self._emit_block_copy(self._string_label(text), dest, used)
            if used < sym.size:
                self._emit_clear(self._label_plus(dest, used), sym.size - used)

    # Fill `size` bytes at a label with 0.
    def _emit_clear(self, dest: str, size: int) -> None:
        """Whole pages in one loop with a store for each of them, then the rest."""
        store: str = "STZ" if self.is_65c02 else "STA"
        pages, rest = size >> 8, size & 0xFF
        if not self.is_65c02:
            self.emit("\tLDA #$00")
        if pages:
            loop: str = self.new_label("COPY")
            self.emit("\tLDX #$00")
            self.emit(f"{loop}:")
            for page in range(pages):
                self.emit(f"\t{store} {self._label_plus(dest, page << 8)},X")
            self.emit("\tINX")
            self.emit(f"\tBNE {loop}")
        if rest:
            loop = self.new_label("COPY")
            self.emit(f"\tLDX #${rest:02X}")
            self.emit(f"{loop}:")
            self.emit(f"\t{store} {self._label_plus(dest, (pages << 8) - 1)},X")
            self.emit("\tDEX")
            self.emit(f"\tBNE {loop}")

    # Store the values of an initializer list at the label `dest`.
    def _emit_init_slots(self, dest: str, slots: list[Slot], in_use: Callable[[Expr], bool] = lambda value: False) -> None:
        """Every value is evaluated like the right side of an assignment to its element or field.  in_use(value): evaluating it
        reads or changes the destination.  Then all values are evaluated before the first one is stored; the same for a call that
        comes back to this routine."""
        values: list[Slot] = self._computed_slots(slots)
        routine: str = self.writes.routine            # empty for global variables
        waiting: bool = any(slot is not slots[0] and (in_use(slot[2]) or bool(routine) and self._may_run(slot[2], routine)) for slot in values)
        if waiting:
            self._push_slots(values[:-1])
            self._gen_slot(dest, values[-1])
            for offset, t, _expr in reversed(values[:-1]):
                self._pop_to_label(self._label_plus(dest, offset), t.width)
        self._store_slots(dest, slots, waiting)

    # One value of a list → its place.
    def _gen_slot(self, dest: str, slot: Slot) -> None:
        """dest: label of the whole."""
        offset, t, expr = slot
        self.gen_value(expr, t.width)
        self._store_result(self._label_plus(dest, offset), t.width)

    # The values of a list one after the other.
    def _store_slots(self, dest: str, slots: list[Slot], only_constants: bool) -> None:
        """More than 8 constant bytes in a row are copied from the program, in front of it (once, there only the size counts) more
        than 4.  only_constants: the other values are stored already."""
        for constant, group in groupby(slots, key=lambda slot: self._linker_constant(slot[2], slot[1].width) is not None):
            run: list[Slot] = list(group)
            if not constant:
                for slot in [] if only_constants else run:
                    self._gen_slot(dest, slot)
                continue
            place: str = self._label_plus(dest, run[0][0])
            data: list[int | str] = self._image(run)
            if len(data) > (8 if self.current_routine else 4):
                self._emit_block_copy(self._slots_label(run), place, len(data))
            else:
                self._store_bytes(place, data)

    # ---- The CPU stack ---------------------------------------------------------------------

    # Value in A (1 byte), A/X (2) or MATH0 (4) → CPU stack.
    def _push_value(self, width: int) -> None:
        """It waits there while something else is evaluated, see _pop_bytes()."""
        if width == 4:
            for k in reversed(self._stack_order(4)):
                self.emit(f"\tLDA {self._label_plus('MATH0', k)}")
                self.emit("\tPHA")
            return
        self.emit("\tPHA")
        if width == 2:
            for op in ("PHX",) if self.is_65c02 else ("TXA", "PHA"):
                self.emit(f"\t{op}")

    # Order in which the bytes of a value come back from the CPU stack.
    @staticmethod
    def _stack_order(width: int) -> Sequence[int]:
        """A/X is stored with the low byte first."""
        return (1, 0) if width == 2 else range(width)

    # Bytes from the CPU stack; store(k) stores A in byte k of the destination.
    def _pop_bytes(self, width: int, store: Callable[[int], None]) -> None:
        """Values of _push_value() and _push_struct()."""
        for k in self._stack_order(width):
            self.emit("\tPLA")
            store(k)

    # The same for a label.
    def _pop_to_label(self, dest: str, width: int) -> None:
        """Long structs in a loop."""
        if width <= self._MAX_UNROLLED_STRUCT:
            self._pop_bytes(width, lambda k: self.emit(f"\tSTA {self._label_plus(dest, k)}"))
            return
        loop: str = self.new_label("COPY")
        self.emit("\tLDX #$00")
        self.emit(f"{loop}:")
        self.emit("\tPLA")
        self.emit(f"\tSTA {dest},X")
        self.emit("\tINX")
        self.emit(f"\tCPX #${width:02X}")
        self.emit(f"\tBNE {loop}")

    # Struct value → CPU stack.
    def _push_struct(self, src: Expr, size: int) -> None:
        """For an argument that waits until the other ones are evaluated."""
        if size > self._MAX_STACKED_STRUCT:
            self._raise_error(f"A struct argument with {size} bytes cannot wait on the stack while another argument calls the same routine: "
                              "store the result of that call in a variable first", src)
        with self._marked(self._is_volatile_object(src)):
            place: str = self._gen_block_place(src)
            if place[0] != "(" and size <= self._MAX_UNROLLED_STRUCT:
                for k in reversed(self._stack_order(size)):
                    self.emit(f"\tLDA {self._label_plus(place, k)}")
                    self.emit("\tPHA")
            elif size <= self._MAX_UNROLLED_STRUCT:
                for k in reversed(self._stack_order(size)):
                    self.emit(f"\tLDY #${k:02X}")
                    self.emit(f"\tLDA {place},Y")
                    self.emit("\tPHA")
            else:
                reg, loop = "Y" if place[0] == "(" else "X", self.new_label("COPY")
                self.emit(f"\tLD{reg} #${size - 1:02X}")
                self.emit(f"{loop}:")
                self.emit(f"\tLDA {place},{reg}")
                self.emit("\tPHA")
                self.emit(f"\tDE{reg}")
                self.emit(f"\tBPL {loop}")

    # Values of a list that are known only when the program runs → CPU stack.
    def _push_slots(self, slots: list[Slot]) -> None:
        """Constants need not wait."""
        for _offset, t, expr in slots:
            self.gen_value(expr, t.width)
            self._push_value(t.width)

    # Copy `size` bytes; src and dst are labels or "(pointer)" with a pointer in zero page.
    def _emit_block_copy(self, src: str, dst: str, size: int) -> None:
        """Up to 4 bytes are copied one by one, up to 256 in a loop, which is shorter than a call with
        its arguments: up to 129 bytes it counts down (without a comparison), except for volatile
        objects (VOL-4).  More bytes are only the initial value of an array: COPY_BYTES16 takes the addresses in TMP0 and TMP2 and the length in TMP4."""
        ordered: bool = self._volatile_access or any(re.split(r"[+\-]", place)[0] in self.volatile_labels for place in (src, dst))
        static: bool = "(" not in (src[0], dst[0])
        if static and size <= 4:
            for k in range(size):
                self.emit(f"\tLDA {self._label_plus(src, k)}")
                self.emit(f"\tSTA {self._label_plus(dst, k)}")
            return
        if size <= 256:
            r, down = "X" if static else "Y", size <= 129 and not ordered
            loop: str = self.new_label("COPY")
            self.emit(f"\tLD{r} #${size - 1 if down else 0:02X}")
            self.emit(f"{loop}:")
            self.emit(f"\tLDA {src},{r}")
            self.emit(f"\tSTA {dst},{r}")
            self.emit(f"\t{'DE' if down else 'IN'}{r}")
            if not down and size < 256:
                self.emit(f"\tCP{r} #${size:02X}")
            self.emit(f"\t{'BPL' if down else 'BNE'} {loop}")
            return
        assert static, "a struct has at most 255 bytes"
        for place, tmp in ((dst, "TMP2"), (src, "TMP0")):
            self._store_bytes(tmp, self._address_bytes(place))
        self._store_const("TMP4", size, 2)
        self._call_runtime("COPY_BYTES16")

    # Place of a struct for _emit_block_copy(), or None when its address has to be computed.
    def _block_place(self, e: Expr | str) -> str | None:
        """A string is a label already."""
        if isinstance(e, str):
            return e
        label, pointer, off, terms = self._analyse_location(e)
        if terms or label is None and off:
            return None
        name: str | None = self._zp_pointer(pointer) if label is None else None
        return self._label_plus(label, off) if label is not None else f"({name})" if name else None

    # The same for every struct value; the address is computed when it is necessary.
    def _gen_block_place(self, e: Expr) -> str:
        """A label, "(TMP0)" or a pointer in zero page."""
        mode, name, off = self._gen_location(e, 256, address=True)      # (Y counts the bytes of the block)
        return self._label_plus(name, off) if mode == "abs" else f"({name})"

    # Addresses of two objects → TMP0 (first) and TMP2 (second).
    def _gen_two_addresses(self, first: Expr, second: Expr | str) -> None:
        """second may be a label.  An address that has to be computed is computed before the
        constant ones are loaded, because index expressions may use both temporaries."""
        places = [self._block_place(first), self._block_place(second)]
        labels: list[str | None] = [None if place is None or place[0] == "(" else place for place in places]
        if labels[0] is None:
            self._gen_address_value(first)
            if labels[1] is None and self._gen_with_saved_left(2, lambda: self._gen_address_value(cast(Expr, second)), 2):
                self.emit("\tSTA TMP2")
                self.emit("\tSTX TMP2+1")
                self.emit("\tLDA TMP1")
                self.emit("\tLDX TMP1+1")
            elif labels[1] is None:
                for k in ("", "+1"):        # second address in TMP0, first one in A/X
                    self.emit(f"\tLDY TMP0{k}")
                    self.emit(f"\tSTY TMP2{k}")
            self.emit("\tSTA TMP0")
            self.emit("\tSTX TMP0+1")
        elif labels[1] is None:
            self._gen_address_value(cast(Expr, second))
            self.emit("\tSTA TMP2")
            self.emit("\tSTX TMP2+1")
        for label, tmp in zip(labels, ("TMP0", "TMP2")):
            if label is not None:
                self.emit(f"\tLDA #<{label}")
                self.emit(f"\tSTA {tmp}")
                self.emit(f"\tLDA #>{label}")
                self.emit(f"\tSTA {tmp}+1")

    # Byte operands of a struct at a fixed place or in a small array: (operands, index) as in _wide_operand_bytes().
    def _struct_bytes(self, e: Expr | str, size: int) -> ByteOperands | None:
        """None when a pointer is needed."""
        place: str | None = self._block_place(e)
        if place is not None:
            return None if place[0] == "(" else ([self._label_plus(place, k) for k in range(size)], None)
        found = self._small_element_access(cast(Expr, e), struct=True)
        if found is None:
            return None
        return [f"{self._label_plus(found.label, found.offset + k)},{{R}}" for k in range(size)], (cast(Expr, found.var), found.scale)

    # Copy a short struct byte by byte when an index register is enough; False when it is not.
    def _gen_short_struct_copy(self, dst: Expr | str, src: Expr | str, size: int) -> bool:
        """s = ps[i], ps[i] = s, ps[i] = ps[j] with a small array: no address in TMP0."""
        if size > self._MAX_UNROLLED_STRUCT:
            return False
        operands = [self._struct_bytes(e, size) for e in (src, dst)]
        if operands[0] is None or operands[1] is None or operands[0][1] is operands[1][1] is None:
            return False
        regs = self._setup_wide_indices([index for _, index in (operands[0], operands[1])])
        if regs is None:
            return False
        for a, b in zip(operands[0][0], operands[1][0]):
            self.emit(f"\tLDA {a.replace('{R}', regs[0])}")
            self.emit(f"\tSTA {b.replace('{R}', regs[1])}")
        return True

    # Copy a struct (variable, element, field, p^, function result) or an array to a destination.
    def _gen_struct_copy(self, dst: Expr | str, src: Expr | str, size: int) -> None:
        """dst: an lvalue or the label of the destination; src: a value or a label."""
        if self._gen_short_struct_copy(dst, src, size):
            return
        places: list[str | None] = [self._block_place(src), self._block_place(dst)]
        if places[0] is None and places[1] is None:
            self._gen_two_addresses(cast(Expr, src), dst)
            places = ["(TMP0)", "(TMP2)"]
        elif None in places:
            k: int = places.index(None)
            places[k] = self._gen_block_place(cast(Expr, (src, dst)[k]))
        with self._marked(self._is_volatile_object(src) or self._is_volatile_object(dst)):
            self._emit_block_copy(cast(str, places[0]), cast(str, places[1]), size)

    # ---- Routines --------------------------------------------------------------------------

    # Code for a context of the interrupts: 0 for the main program, n for the n-th handler (interrupts.py).
    @contextmanager
    def use_context(self, n: int) -> Iterator[None]:
        """Its temporaries and runtime routines."""
        previous, self._context = self._context, n
        yield
        self._context = previous

    # Registers in which the first arguments are passed: index of the parameter → "A", "X", "Y" or "AX".
    @staticmethod
    def register_params(params: list[Symbol]) -> dict[int, str]:
        """Up to three BYTEs, or a WORD (or pointer) and a BYTE.  The parameters behind them, and all structs and LONGs, are in memory."""
        widths: list[int] = [0 if p.type.is_struct_value else p.type.width for p in params]
        if widths[:1] == [2]:
            return {0: "AX", 1: "Y"} if widths[1:2] == [1] else {0: "AX"}
        count: int = next((k for k, width in enumerate(widths) if width != 1), len(widths))
        return dict(zip(range(count), "AXY"))

    # A procedure or function in its context.
    def gen_routine(self, routine: AnalyzedRoutine) -> None:
        """The code of an interrupt handler gets its own temporaries and runtime routines."""
        name: str = routine.ast.name
        n: int = self.contexts.number(name)
        start: int = len(self.code)
        self.writes.enter(routine)
        self.current_routine = routine
        with self.use_context(n), self.scope(routine.symtab):
            self._gen_routine_code(routine)
        self.current_routine = None
        lines: list[str] = self.code[start:]
        own: str = re.escape(self.asm_symbol_name(name)) + r"\$"
        if any(re.search(rf"\b(?:ST[AXYZ]|INC|DEC|ASL|LSR|ROL|ROR)\s+(?:{own}|__)|\bJSR\s+(?!_[A-Za-z])", line, re.IGNORECASE)
               for line in lines):
            self.touches_memory.add(name)
        if self.contexts.handlers:
            generated, blocks = hide_asm_blocks(lines)
            renamed: list[str] = rename(generated, n, {self.asm_symbol_name(name) for name in self.writes.calls})
            self.code[start:] = restore_asm_blocks(self._long_results(renamed, n), blocks)

    # Head, parameters, initial values, statements, end.
    def _gen_routine_code(self, routine: AnalyzedRoutine) -> None:
        """The body of an #ASM routine is the text of the user, also its end."""
        ast = routine.ast
        self.current_node = None                # (the code of a routine can be generated more than once: _measure_temporaries)
        self.emit(ROUTINE_MARK)
        self.emit(self._source_comment(ast))    # (a copy of a routine, #COPY, has the line of the original)
        self.emit(f"; -- {'Function' if routine.ret_type else 'Procedure'} {ast.name} --")
        self.emit(f"{self.asm_symbol_name(ast.name)}:")
        for sym in routine.symtab.local:        # (hidden pointers of loops have no place outside of zero page)
            if sym.shared_slot and sym.has_place:
                self.emit_equate(sym.asm_name(), sym.shared_slot)
        params: list[Symbol] = self.params[ast.name]
        for i, registers in self.register_params(params).items():
            for k, register in enumerate(registers):
                self.emit(f"\tST{register} {self._label_plus(params[i].asm_name(), k)}")
        start: int = len(self.code)
        for sym in routine.locals:
            if not sym.is_static:
                self.gen_init(sym)
        if ast.pure_asm:
            self._emit_user_asm(ast.asm_body)
            return
        body: list = ast.body
        returns: bool = bool(body) and isinstance(body[-1], ReturnStmt)
        if ast.interrupt:
            self._interrupt_exit = self.new_label("IRQ_EXIT")
            body = body[:-1] if returns else body
        self.gen_body(body)
        if ast.interrupt:
            self._end_interrupt_handler(start)
        elif not returns:
            self.emit("\tRTS")

    # End of a procedure with #INTERRUPT: save the registers in front of its code and restore them.
    def _end_interrupt_handler(self, start: int) -> None:
        """start: index of the code behind the label of the procedure."""
        label: str = cast(str, self._interrupt_exit)
        self._interrupt_exit = None
        save, restore = save_and_restore(changed_registers(self.code[start:]), self.is_65c02)
        self.emit(f"{label}:")
        for line in [*restore, "\tRTI"]:
            self.emit(line)
        self.code[start:start] = save

    # The text of a user: an asm block or the body of an #asm routine (ASM-1, BLOCK-1, BLOCK-2).
    def _emit_user_asm(self, text: str) -> None:
        """Labels flush, the rest behind a tab; behind it the code segment is selected again."""
        lines: list[str] = [line.strip() for line in text.splitlines()]
        self._emit_verbatim([line if not line or ":" in line.split()[0] else f"\t{line}" for line in lines])     # (label: flush)
        self.emit(f'\t.segment "{self.seg_code}"')

    # Lines that are written as the user wrote them, between the markers that keep the optimiser away.
    def _emit_verbatim(self, lines: list[str]) -> None:
        """Not through emit(): it renames TMP0, MUL16 … and folds offsets, which would change the text of the user."""
        self.emit(ASM_BEGIN)
        self.code.extend(lines)
        self.emit(ASM_END)

    # The bytes of a file between the routines (.incbin outside of routines, DIR-8).
    def emit_incbin(self, filename: str) -> None:
        """They stand behind the RTS of a routine, where nothing jumps to: the markers of a user block keep the optimiser away."""
        self._emit_verbatim([f'.incbin "{filename}"'])

    # LONG results of functions from another context: __MATH0 of the function → __MATH0 here.
    def _long_results(self, lines: list[str], n: int) -> list[str]:
        """A function written in assembler uses the names of the main program.  lines: without the ASM blocks."""
        result: list[str] = []
        for line in lines:
            result.append(line)
            stripped: str = line.strip()
            routine = self.routines.get(stripped.split()[1][1:]) if stripped.startswith("JSR _") else None
            if routine is None or routine.ret_type is None or not routine.ret_type.is_long:
                continue
            source: int = 0 if routine.ast.pure_asm else self.contexts.number(routine.ast.name)
            if source != n:
                for k in range(4):
                    result.append(f"\tLDA {self._label_plus(context_name(source, '__MATH0'), k)}")
                    result.append(f"\tSTA {self._label_plus(context_name(n, '__MATH0'), k)}")
        return result

    # ---- Arguments -------------------------------------------------------------------------

    # Call of a procedure or function of the program.
    def _gen_call(self, name: str, args: list) -> None:
        """Its result is in A, A/X or MATH0; that of a struct function is the address of the struct (A/X only for the user)."""
        self._emit_call_args(name, args)
        self.emit(f"\tJSR {self.asm_symbol_name(name)}")

    # Values that a call needs → registers and memory of its parameters.
    def _emit_call_args(self, callee: str, args: list) -> None:
        """compiler_pipeline._fill_default_args() has given every parameter its argument.

        The arguments are evaluated from the left to the right.  A plain value for a register (constant, variable, @variable) is loaded
        at the very end, unless a later argument contains a call that can change the variable.  The last one of the other values
        for registers stays where it is when nothing else follows, the others wait on the CPU stack.  So does a value for memory when a
        later argument can run the same routine (the variables of others are elsewhere, see the sharing of slots in compiler_pipeline.py).
        A routine that calls itself writes its own parameters: those that other arguments still read wait, too."""
        params: list[Symbol] = self.params[callee]
        registers: dict[int, str] = self.register_params(params)
        args = [arg if isinstance(arg, StructLiteral) else self.folded(arg, param.type.width) for arg, param in zip(args, params)]
        in_memory: list[int] = [i for i in range(len(params)) if i not in registers]
        own_call: bool = callee == self.writes.routine
        waiting: set[int] = {i for i in in_memory if any(
            self._may_run(arg, callee) or own_call and self._expr_has_calls(arg) for arg in args[i + 1:])}
        read: set[int] = set()              # arguments that read a parameter which gets a new value in memory
        for i in in_memory if own_call else []:
            if isinstance(args[i], Identifier) and args[i].name == params[i].name:
                continue
            readers: set[int] = {j for j, other in enumerate(args) if params[i].name in variable_names(other)}
            read |= readers
            if any(j > i for j in readers):
                waiting.add(i)
        plain: dict[int, list[str]] = {}
        for i, register in registers.items():
            load = None if i in read else self._plain_load(args[i], register)
            if load is not None and (self._linker_constant(args[i], len(register)) is not None
                                     or all(self._can_read_late(args[i], arg) for arg in args[i + 1:])):
                plain[i] = load
        computed: list[int] = [i for i in registers if i not in plain]
        last: int | None = computed[-1] if computed and not in_memory else None         # (the registers belong to the first parameters)
        parked: list[int] = []
        if (not in_memory and all(self._order_free(args[i]) for i in computed)
                and self._gen_a_last([(args[i], params[i].type, registers[i]) for i in computed])):
            computed = []
        stacked: list[tuple[str, int]] = []             # places in memory for values on the stack
        late: list[Callable[[], None]] = []             # stores of values that nothing can change
        for i, (param, arg) in enumerate(zip(params, args)):
            if i in in_memory:
                self._gen_memory_arg(callee, param, arg, i in waiting, own_call, args[i + 1:], stacked, late)
            elif i in computed:
                self.gen_value(arg, param.type.width)
                if i != last:
                    self._push_value(param.type.width)
                    parked.append(i)
                elif registers[i] in ("X", "Y"):
                    self.emit(f"\tTA{registers[i]}")
        for place, size in reversed(stacked):
            self._pop_to_label(place, size)
        for store in late:
            store()
        for i in reversed(parked):                      # (A comes last)
            if registers[i] != "A":
                register: str = registers[i][-1]
                for op in (f"PL{register}",) if self.is_65c02 else ("PLA", f"TA{register}"):
                    self.emit(f"\t{op}")
            if registers[i][0] == "A":
                self.emit("\tPLA")
        for load in plain.values():
            for line in load:
                self.emit(line)

    # One argument → the memory of its parameter, now or when the others are evaluated.
    def _gen_memory_arg(self, callee: str, param: Symbol, arg: Expr, waits: bool, own_call: bool, later: list[Expr],
                        stacked: list[tuple[str, int]], late: list[Callable[[], None]]) -> None:
        """later: the arguments behind it; stacked, late: see _emit_call_args()."""
        place, t = param.asm_name(), param.type
        if isinstance(arg, StructLiteral):
            slots: list[Slot] = init_slots(arg.initializer, t, None, self.global_symtab.structs)
            if not waits:
                self._emit_init_slots(place, slots, lambda value: self._may_run(value, callee) or own_call and param.name in variable_names(value))
                return
            values: list[Slot] = self._computed_slots(slots)
            self._push_slots(values)
            stacked += [(self._label_plus(place, offset), slot_t.width) for offset, slot_t, _expr in values]
            late.append(lambda: self._store_slots(place, slots, True))
        elif t.is_struct_value:
            if not waits:
                self._gen_struct_copy(place, arg, t.width)
            elif not own_call and all(self._can_read_late(arg, other) for other in later):
                late.append(lambda: self._gen_struct_copy(place, arg, t.width))
            else:
                self._push_struct(arg, t.width)
                stacked.append((place, t.width))
        elif self._linker_constant(arg, t.width) is not None:
            store = lambda: self._store_bytes(place, self._constant_bytes(arg, t))
            late.append(store) if waits else store()
        elif waits:
            self.gen_value(arg, t.width)
            self._push_value(t.width)
            stacked.append((place, t.width))
        elif t.width == 1 or not self._try_wide_assign(BytePlace(tuple(self._label_plus(place, k) for k in range(t.width))),
                                                       ExprType(t, ExprKind.VALUE), arg):
            self.gen_value(arg, t.width)
            self._store_result(place, t.width)

    # Code that loads a plain argument into its register(s) and changes nothing else, or None.
    def _plain_load(self, arg: Expr, register: str) -> list[str] | None:
        """register: A, X, Y (BYTE) or AX.  A constant, a variable or the address of one (only AX)."""
        known: int | list[str] | None = self._linker_constant(arg, len(register))
        if isinstance(known, int):
            return [f"\tLD{r} #${known >> 8 * k & 0xFF:02X}" for k, r in enumerate(register)]
        if known is not None:
            return [f"\tLD{r} {operand}" for r, operand in zip(register, known)]
        if not isinstance(arg, Identifier):
            return None
        sym: Symbol = self.current_symtab.lookup(arg.name)          # (not longer than the parameter, CALL-6)
        if register == "AX":
            return [f"\tLDA {sym.asm_name()}", f"\tLDX {sym.asm_name()}+1" if sym.type.width == 2 else "\tLDX #$00"]
        return [f"\tLD{register} {sym.asm_name()}"]

    # True when the value does not depend on the order of evaluation and has no side effects.
    def _order_free(self, expr: Expr) -> bool:
        """Constants and ordinary variables (not volatile, no port, no fixed address) with operators."""
        if self._try_eval_const(expr) is not None:
            return True
        if isinstance(expr, Identifier):
            return not self.current_symtab.lookup(expr.name).is_volatile
        if isinstance(expr, BinaryExpr):
            return self._order_free(expr.left) and self._order_free(expr.right)
        if isinstance(expr, UnaryExpr):
            return self._order_free(expr.expr)
        return False

    _WRITES_REG: dict[str, tuple[str, ...]] = {"X": ("LDX", "TAX", "INX", "DEX", "PLX", "TSX", "JSR"),
                                               "Y": ("LDY", "TAY", "INY", "DEY", "PLY", "JSR")}

    # Values for registers: Y and X first, A (/X) last; False (nothing emitted) when a value needs a register that is filled already.
    def _gen_a_last(self, values: list[tuple[Expr, SemType, str]]) -> bool:
        """Instead of PHA / … / PLA around the later arguments.  values: argument, type and register in the order A (/X), X, Y."""
        mark, label_id = len(self.code), self.label_id
        filled: list[str] = []
        for arg, t, register in values[1:] + values[:1]:
            start: int = len(self.code)
            self.gen_value(arg, t.width)
            ops: set[str] = {line.split()[0] for line in self.code[start:] if line.startswith("\t")}
            if any(op in self._WRITES_REG[r] for r in filled for op in ops):
                del self.code[mark:]
                self.label_id = label_id
                return False
            if register in ("X", "Y"):
                self.emit(f"\tTA{register}")
                filled.append(register)
        return True

    # RETURN: the value of a function in A, A/X or MATH0; a struct in its buffer, whose address is in A/X.
    def _gen_return(self, stmt: ReturnStmt) -> None:
        """Like an assignment to a variable of the type of the result."""
        routine = cast(AnalyzedRoutine, self.current_routine)
        if stmt.expr is not None:                       # (only in a function)
            t = cast(SemType, routine.ret_type)
            if routine.result is not None:
                place: str = routine.result.asm_name()
                if isinstance(stmt.expr, StructLiteral):
                    self._emit_init_slots(place, init_slots(stmt.expr.initializer, t, None, self.global_symtab.structs))
                else:
                    self._gen_struct_copy(place, stmt.expr, t.width)
                self._load_address(place)
            else:
                expr: Expr = self.folded(stmt.expr, t.width)
                if not (t.is_long and self._try_wide_assign(BytePlace(tuple(self._math_bytes("MATH0"))), ExprType(t, ExprKind.VALUE), expr)):
                    self.gen_value(expr, t.width)
                if t.width == 1:
                    self._set_flags_from_a()
        self.emit(f"\tJMP {self._interrupt_exit}" if self._interrupt_exit else "\tRTS")

    # ---- Memory of the program -------------------------------------------------------------

    # Place the variables in zero page.
    def place_in_zeropage(self) -> None:
        """Room for all temporaries of the main program is kept unless something does not fit; then,
        and always for interrupt handlers, the code is generated on trial to find out which ones
        are needed.  Repeated until the placement does not need others."""
        self.symbols = [*self.global_symtab, *(sym for r in self.routines.values() for sym in r.symtab.local)]
        self.storage = Storage(self.symbols, self.zp_start)
        contexts: set[int] = set(self.contexts.numbers())
        while True:
            handlers = sum(sum(sizes.values()) for n, sizes in self._context_temps.items() if n)
            if not self.storage.assign(sum(self._context_temps.get(0, TEMPS).values()) + handlers, 0 in self._context_temps):
                contexts.add(0)
            changed: bool = not contexts <= self._context_temps.keys()     # (nothing needed is a result, too)
            for n, sizes in self._measure_temporaries(contexts).items():
                known: dict[str, int] = self._context_temps.setdefault(n, {})
                for name, size in sizes.items():
                    if size > known.get(name, 0):
                        known[name] = size
                        changed = True
            if not changed:
                return

    # Temporaries needed by the code of some contexts: context → name → bytes.
    def _measure_temporaries(self, contexts: set[int]) -> dict[int, dict[str, int]]:
        """The state of the generator is the same afterwards."""
        mark, tables, label_id = len(self.code), len(self.jump_tables), self.label_id
        runtime = {n: set(names) for n, names in self.runtime.items()}
        self._on_trial = True
        for name, routine in self.routines.items():
            if self.contexts.number(name) in contexts:
                self.gen_routine(routine)
        self._on_trial = False
        found: dict[int, dict[str, int]] = {n: self._temporaries_of(n, self.code) for n in contexts}
        del self.code[mark:]
        del self.jump_tables[tables:]                   # (their labels are given out again)
        self.label_id = label_id
        self.runtime = defaultdict(set, runtime)
        self.touches_memory.clear()                     # (with another placement a pointer can need TMP0)
        return found

    # Temporaries of a context: name → bytes.
    def _temporaries_of(self, n: int, code: list[str]) -> dict[str, int]:
        """Those that the code mentions and those of the runtime routines, which come at the end."""
        code = [line for line in code if not line.lstrip().startswith(";")]
        temps: set[str] = used_temporaries(self.runtime[n], [*TEMPS])
        names: dict[str, str] = {temp: context_name(n, f"__{temp}") for temp in TEMPS}
        temps |= {temp for line in code for temp, name in names.items() if name in line}
        return {names[temp]: self._math_stack_size(names[temp], code) if temp == "MATH_STACK" else size
                for temp, size in TEMPS.items() if temp in temps}

    # Bytes of MATH_STACK that the code uses.
    @staticmethod
    def _math_stack_size(name: str, code: list[str]) -> int:
        """The offsets are fixed, so the highest one decides.  An ASM block of the user that mentions
        the stack in another way than as NAME+k (an index, an address) gets all of it."""
        access = re.compile(rf"\s*(?:\w+:)?\s*[A-Za-z]{{3}}\s+{name}(?:\+(\d+))?\s*(?:;.*)?")
        size: int = 1
        for line in (line for line in code if name in line):
            found = access.fullmatch(line)
            if found is None:
                return TEMPS["MATH_STACK"]
            size = max(size, int(found[1] or 0) + 1)
        return min(size, TEMPS["MATH_STACK"])

    # Fixed addresses, constants and all variables, in front of the code: so ca65 knows what is in zero page.
    def gen_vars_block(self) -> list[str]:
        """The temporaries are those that the finished code uses."""
        code, self.code = self.code, []
        temps: dict[str, int] = self._temporaries_of(0, code)
        handler_temps: dict[str, int] = {}
        for n in self.contexts.numbers():
            handler_temps |= dict(sorted(self._temporaries_of(n, code).items()))
        inside, outside = self.storage.lines(sum(temps.values()) + sum(handler_temps.values()))
        self.emit(f'.segment "{self.seg_zp}"')
        for title, sizes in (("; System variables", temps), ("; System variables of interrupt handlers", handler_temps)):
            self.code += [title] * bool(sizes) + [f"{name}:\t.res {size}" for name, size in sizes.items()]
        self.code += inside
        fixed: list[Symbol] = [s for s in self.symbols if s.address is not None]
        if fixed:
            self.emit("; Fixed-address variables")
        for sym in fixed:
            self.emit_equate(sym.asm_name(), f"${sym.address:04X}")
        consts: list[Symbol] = [s for s in self.symbols if s.const_value is not None]
        if consts:                              # (asm blocks use them)
            self.emit("; Constants")
        for sym in consts:
            self.emit_equate(sym.asm_name(), f"${sym.const_value:0{2 * sym.type.width}X}")
        if outside:
            self.code += [f'.segment "{self.seg_bss}"', *outside]
        block, self.code = self.code, code
        return block

    # ---- Values ----------------------------------------------------------------------------
    #
    # gen_value() computes every value.  Its place (a variable, a parameter, the other side of an operation …) wants 1, 2 or 4 bytes; the
    # expression has a width of its own.  An operation is computed in the wider one of both (EXPR-3), or narrower when nothing is lost.

    # The low `width` bytes of a value → A (1), A/X (2) or MATH0 (4).
    def gen_value(self, expr: Expr, width: int, part: bool = False) -> None:
        """part: of a volatile variable only these bytes are read (LOW, LOWW), otherwise all of them (VOL-1)."""
        have: int = self._gen_value(self.folded(expr), width, part)
        if have < width == 4:
            self._store_extended("MATH0", have)
        elif have < width:
            self.emit("\tLDX #$00")
        elif width < have == 4:
            self.emit("\tLDA MATH0")
            if width == 2:
                self.emit("\tLDX MATH0+1")

    # The same, but the value can have fewer or more bytes: their number is returned.
    def _gen_value(self, expr: Expr, width: int, part: bool) -> int:
        """1: in A, 2: in A/X, 4: in MATH0."""
        number: int | None = self._try_eval_const(expr)
        if number is not None:
            self._gen_const_value(number, width)
            return width
        in_memory: bool = isinstance(expr, BinaryExpr) or self._static_operand(expr) is not None
        moved = self._wide_operand_bytes(expr, width) if in_memory else None
        if moved is not None:                           # w >> 8, hi << 8 | lo, @x
            operands: list[str] = self._placed_operand(moved)
            if width == 4:
                self._move_bytes(operands, self._math_bytes("MATH0"))
            else:
                for register, operand in list(zip("AX", operands))[::-1]:       # (the high byte was often in A just before)
                    self.emit(f"\tLD{register} {operand}")
            return width
        if isinstance(expr, ScaledIndex):
            word: bool = self._width(expr.index) > 1 or self._expr_may_overflow(expr.index)
            self.gen_value(expr.index, 2 if word else 1)
            self._gen_word_multiply(expr.scale, word)
            return 2
        if isinstance(expr, CallExpr):
            if expr.name in PURE_BUILTINS:
                return self._gen_builtin(expr)
            self._gen_call(expr.name, expr.args)
            return self._width(expr)
        if isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF:
            self._gen_address_value(expr.expr)
            return 2
        if isinstance(expr, UnaryExpr) and expr.op == UnOp.NOT or isinstance(expr, BinaryExpr) and expr.op not in self._WIDE_OPS:
            self._gen_bool_value(expr)
            return 1
        if isinstance(expr, UnaryExpr):
            return self._gen_complement(expr, width)
        if isinstance(expr, BinaryExpr):
            return self._gen_binary(expr, width)
        t: ExprType = self.tc_check(expr)
        if t.kind == ExprKind.ADDR and not isinstance(expr, Identifier):
            self._gen_address_value(expr)               # an array in a struct, a row of an array
            return 2
        size: int = t.sem_type.width
        if part or not self._is_volatile_object(expr):
            size = min(size, width)
        self._gen_memory_part(expr, 0, size)
        return size

    # Bytes in which + - * … are computed when the low `width` bytes of the result are wanted.
    def _computed_width(self, expr: Expr, width: int) -> int:
        """/ % >> need all bytes of their operands, x >> 3 only those in which the wanted ones of the result begin; a value that cannot get
        longer than its operands needs no more than they have."""
        own: int = self._width(expr)
        if isinstance(expr, BinaryExpr):
            if expr.op == BinOp.RSHIFT and not self._expr_may_overflow(expr.right):
                n: int | None = self._try_eval_const(expr.right)
                needed: int = 4 if n is None or n + 8 * width > 16 else 2
                return min(needed, self._operand_width(expr.left, max(own, width)))
            if expr.op in (BinOp.DIV, BinOp.MOD) and not self._expr_may_overflow(expr):
                return own
        return width if own > width and not self._needs_carries(expr) else self._operand_width(expr, max(own, width))

    # Bytes in which an operand of an operation is computed, the higher ones are 0.
    def _operand_width(self, expr: Expr, width: int) -> int:
        """width: of the operation.  a & b has no more bytes than the shorter one of both."""
        grows: bool = self._expr_may_overflow(expr)
        if isinstance(expr, BinaryExpr) and expr.op == BinOp.BAND and not self._needs_carries(expr):
            return min(self._operand_width(expr.left, width), self._operand_width(expr.right, width))
        if grows:
            return width
        own: int = min(width, self._width(expr))
        n: int | None = self._try_eval_const(expr.right) if isinstance(expr, BinaryExpr) and expr.op in (BinOp.RSHIFT, BinOp.DIV, BinOp.MOD) else None
        if n is None or n <= 0:
            return own
        assert isinstance(expr, BinaryExpr)             # w >> 8, w / 1000 and w % 10 have one byte
        top: int = (1 << 8 * self._operand_width(expr.left, self._width(expr.left))) - 1
        top = min(top, n - 1) if expr.op == BinOp.MOD else top // n if expr.op == BinOp.DIV else top >> n
        return min(own, const_width(IntLiteral(top)))

    # True when / % >> in an expression can use bits that a sum in its operands has above its width.
    @staticmethod
    def _needs_carries(expr: Expr) -> bool:
        """Then it has to be computed in the whole width of the statement.  Only the arithmetic tree is inspected (not subscripts or call
        arguments)."""
        if isinstance(expr, UnaryExpr):
            return expr.op in (UnOp.NEG, UnOp.BNOT) and CodeGen._needs_carries(expr.expr)
        if not isinstance(expr, BinaryExpr) or expr.op not in CodeGen._WIDE_OPS:
            return False
        if expr.op in (BinOp.DIV, BinOp.MOD, BinOp.RSHIFT) and CodeGen._expr_may_overflow(expr) or (
                expr.op == BinOp.LSHIFT and CodeGen._expr_may_overflow(expr.right)):
            return True
        return CodeGen._needs_carries(expr.left) or CodeGen._needs_carries(expr.right)

    # True when an expression contains an operation whose result can exceed its operands'
    # width (+ - * << and unary - ~): in a wider place it has to be computed in that width.
    @staticmethod
    def _expr_may_overflow(expr: Expr) -> bool:
        """Only the arithmetic tree is inspected (not subscripts or call arguments).  A negative
        constant has ones in all higher bits."""
        if isinstance(expr, IntLiteral):
            return expr.value < 0
        if isinstance(expr, BinaryExpr):
            if expr.op in (BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.LSHIFT):
                return True
            if expr.op in (BinOp.DIV, BinOp.MOD, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.RSHIFT):
                return CodeGen._expr_may_overflow(expr.left) or CodeGen._expr_may_overflow(expr.right)
            return False
        if isinstance(expr, UnaryExpr) and expr.op in (UnOp.NEG, UnOp.BNOT):
            return True
        return False

    # Cheapest way to multiply by n: '<' = * 2, '+' / '-' = add / subtract the operand.
    @staticmethod
    @lru_cache(maxsize=None)
    def _multiply_steps(n: int) -> str:
        """As few additions as possible, then as few steps as possible.  15 = 16 - 1: "<<<<-"."""
        if n == 1:
            return ""
        if n & 1 == 0:
            return CodeGen._multiply_steps(n >> 1) + "<"
        found: list[str] = [CodeGen._multiply_steps(m) + step for m, step in ((n - 1, "+"), (n + 1, "-"))]
        return min(found, key=lambda steps: (len(steps) - steps.count("<"), len(steps)))

    # True when a product with the constant n needs no runtime routine.
    def _multiplies_inline(self, n: int, wide: bool, word_operand: bool) -> bool:
        """wide: 16-bit result.  8 bits are always faster than __MUL8_A (35 cycles at most, 200 there);
        with 16 bits the number of additions decides about the size.  x * 0: x is evaluated, then 0 loaded."""
        if n <= 0 or not wide:
            return n >= 0
        steps: str = self._multiply_steps(n)
        return len(steps.replace("<", "")) <= (1 if word_operand else 2)

    # A * constant n → A, the low byte of the product.
    def _gen_byte_multiply(self, n: int) -> None:
        """The partial result is shifted left, the operand (TMP3) added or subtracted; X and Y are preserved."""
        n &= 0xFF
        if n == 0:
            self.emit("\tLDA #$00")
            return
        steps: str = self._multiply_steps(n)
        if steps.strip("<"):
            self.emit("\tSTA TMP3")
        for step in steps:
            if step == "<":
                self.emit("\tASL A")
            else:
                self.emit("\tCLC" if step == "+" else "\tSEC")
                self.emit(f"\t{'ADC' if step == '+' else 'SBC'} TMP3")

    # A (A/X with word_index) * constant n → A/X.
    def _gen_word_multiply(self, n: int, word_index: bool) -> None:
        """Like _gen_byte_multiply(), with TMP4 for the high byte of the partial result; Y is preserved.  Multiples of 256
        are byte moves."""
        if n == 1:
            if not word_index:
                self.emit("\tLDX #$00")
            return
        if n & 0xFF == 0:                   # x * (m * 256): the low byte of x * m becomes the high byte
            self._gen_byte_multiply(n >> 8)
            self.emit("\tTAX")
            if n:
                self.emit("\tLDA #$00")
            return
        if n == 2 and not word_index:
            # BYTE * 2
            skip: str = self.new_label("NO_CARRY")
            self.emit("\tLDX #$00")
            self.emit("\tASL A")
            self.emit(f"\tBCC {skip}")
            self.emit("\tINX")
            self.emit(f"{skip}:")
            return
        steps = self._multiply_steps(n)
        may_wrap: bool = word_index or n > 258              # then ROL may leave the carry set (255 * 257 = $FFFF, 258 = 129 * 2)
        if steps.strip("<"):
            self.emit("\tSTA TMP3")
            if word_index:
                self.emit("\tSTX TMP3+1")
        if word_index:
            self.emit("\tSTX TMP4")
        else:
            self._stz_keep_a("TMP4")
        for step in steps:
            if step == "<":
                self.emit("\tASL A")
                self.emit("\tROL TMP4")
                continue
            op: str = "ADC" if step == "+" else "SBC"
            if op == "SBC":
                self.emit("\tSEC")
            elif may_wrap:
                self.emit("\tCLC")
            self.emit(f"\t{op} TMP3")
            if word_index:
                self.emit("\tTAX")
                self.emit("\tLDA TMP4")
                self.emit(f"\t{op} TMP3+1")
                self.emit("\tSTA TMP4")
                self.emit("\tTXA")
            else:
                skip = self.new_label("NO_CARRY")
                self.emit(f"\t{'BCC' if op == 'ADC' else 'BCS'} {skip}")
                self.emit(f"\t{'INC' if op == 'ADC' else 'DEC'} TMP4")
                self.emit(f"{skip}:")
        self.emit("\tLDX TMP4")

    # operand = 0, A is preserved (X may be used).
    def _stz_keep_a(self, operand: str) -> None:
        """STZ, or LDX #0 / STX on the 6502."""
        if self.is_65c02:
            self.emit(f"\tSTZ {operand}")
        else:
            self.emit("\tLDX #$00")
            self.emit(f"\tSTX {operand}")

    def _try_eval_const(self, expr: Expr, width: int | None = None) -> "int | None":
        """Try to evaluate expr as a compile-time integer constant.
        Returns the integer value if successful, or None if expr is not a constant.
        Uses the semantic constant evaluator which resolves const identifiers, enum
        members, LOW/HIGH/SIZEOF calls, and arithmetic on any of the above.
        width: of the place in bytes (an index has 2): the bits of a negative result of ~ and / % >> of a negative number depend on it."""
        try:
            literal: IntLiteral = const_literal(expr, self.current_symtab, width)
            return literal.value if width is None else const_value(literal, width)
        except NotConstantError:
            return None

    # Element or field of a static object that an index register can reach, or None.
    def _small_element_access(self, expr: Expr, struct: bool = False, address: bool = False) -> Element | None:
        """The object has at most 256 bytes, or the index is small enough (big[i & 15]): no pointer is needed.  Only with BYTE indices.
        struct: the element is a whole struct.  address: only @expr is wanted, of any kind of element."""
        t: ExprType = self.tc_check(expr)
        label, _pointer, offset, terms = self._analyse_location(expr, constants=False)
        if label is None or not address and (t.kind == ExprKind.ADDR or t.sem_type.is_struct_value != struct):
            return None
        name: str | None = root_name(expr)
        sym: Symbol | None = self.current_symtab.lookup(name) if name is not None else None         # None: (@a + i)^
        found = self.byte_indices(terms, label, offset, sym.size - t.sem_type.width - offset if sym is not None else None)
        if found is None:
            return None
        index, scale, distance = found
        return Element(label, t.sem_type.width, offset + distance, index, scale, sym is not None and sym.in_zeropage)

    # The sum of the indices when an index register can hold it: (what has to be computed, scale, the offset that the constants give), or None.
    def byte_indices(self, terms: list[tuple[Expr, int]], label: str, offset: int, last: int | None = None) -> tuple[Expr | None, int, int] | None:
        """The register holds only 8 bits: the sum has to stay between 0 and 255 without the constants, if possible, or with them.  label +
        offset: the address of the first element, last: offset of the last one if it is known: the program is right, no index and no sum of
        them with their constants is below 0 or behind it."""
        for split in ([(*self.split_index(index), size) for index, size in terms], [(index, 0, size) for index, size in terms]):
            distance: int = sum(n * size for _, n, size in split)
            ranges = [self._range(rest) if last is None else self._range_inside(rest, n, last // size) for rest, n, size in split]
            known = [r for r in ranges if r is not None]
            if len(known) < len(split):
                continue
            low: int = sum(low * size for (low, _), (_, _, size) in zip(known, split))
            top: int = sum(top * size for (_, top), (_, _, size) in zip(known, split))
            fits: bool = low >= 0 and (top < 256 or last is not None and last - distance < 256)
            if fits and self.can_link(label, offset + distance) and all(self._is_byte_index(rest) for rest, _, _ in split):
                return *self._sum_of([(rest, size) for rest, _, size in split]), distance
        return None

    # The least and the greatest value of an index of which e + n is in 0 .. last, None when the sum can pass 65536.
    def _range_inside(self, e: Expr, n: int, last: int) -> tuple[int, int] | None:
        """e has 16 bits, and so has the sum: b - 200 can be 65336 + b."""
        for low, top in (self._range(e), (0, 0xFFFF)):
            if last - 0x10000 < low + n and top + n < 0x10000:
                return max(low, -n), min(top, last - n)
        return None

    # The distance of an element from its pointer when an index register can hold it: (index, scale), or None.
    def _byte_distance(self, off: int, terms: list[tuple[Expr, int]], width: int) -> tuple[Expr, int] | None:
        """That of every one of its bytes."""
        if not terms and 0 <= off <= 256 - width:
            return self._constant_indices.setdefault(off, IntLiteral(off)), 1
        if off:
            terms = [*terms, (IntLiteral(off), 1)]
        ranges: list[tuple[int, int]] = [self._range(index) for index, _ in terms]
        if (sum(low * size for (low, _), (_, size) in zip(ranges, terms)) < 0
                or sum(top * size for (_, top), (_, size) in zip(ranges, terms)) > 256 - width
                or not all(self._is_byte_index(index) for index, _ in terms)):
            return None
        index, scale = self._sum_of(terms)
        return cast(Expr, index), scale

    # Indices added up: (sum, scale).
    @staticmethod
    def _sum_of(terms: list[tuple[Expr, int]]) -> tuple[Expr | None, int]:
        """None for an element at a constant place.  For one that is computed in 8 bits."""
        if len(terms) == 1:
            return terms[0]
        index: Expr | None = None
        for part, size in terms:
            part = part if size == 1 else BinaryExpr(part, BinOp.MUL, IntLiteral(size))
            index = part if index is None else BinaryExpr(index, BinOp.ADD, part)
        return index, 1

    # The least and the greatest value of an index.
    def _range(self, e: Expr) -> tuple[int, int]:
        """Only estimated: i + j is at most 510, i - j at least -255.  An index has 16 bits (EXPR-5), it is one of these numbers or differs
        from one by a multiple of 65536."""
        n: int | None = self._try_eval_const(e, 2)
        if n is not None:
            return n, n
        if isinstance(e, Identifier):
            return self.loops.range(self.current_symtab.lookup(e.name))
        if isinstance(e, UnaryExpr) and e.op in (UnOp.NEG, UnOp.BNOT):
            low, top = self._range(e.expr)
            return ~top, -low                                       # (~x is -x - 1)
        if not isinstance(e, BinaryExpr) or e.op not in self._WIDE_OPS:
            return 0, (1 << 8 * self.tc_check(e).sem_type.width) - 1
        (a, b), (c, d) = self._range(e.left), self._range(e.right)
        if e.op == BinOp.ADD:
            return a + c, b + d
        if e.op == BinOp.SUB:
            return a - d, b - c
        c, d = (c, d) if c >= 0 or e.op == BinOp.MUL else (0, 0xFFFF)               # these depend on all bits of a negative number
        if e.op in (BinOp.MUL, BinOp.LSHIFT):
            factors = (c, d) if e.op == BinOp.MUL else (1 << min(c, 16), 1 << min(d, 16))
            products: list[int] = [x * y for x in (a, b) for y in factors]
            return min(products), max(products)
        b = b if a >= 0 else 0xFFFF
        if e.op == BinOp.DIV:
            return 0, b // max(c, 1)
        if e.op == BinOp.RSHIFT:
            return 0, b >> c
        if e.op == BinOp.MOD:
            return 0, min(b, d - 1)
        return 0, min(b, d) if e.op == BinOp.BAND else (1 << max(b, d).bit_length()) - 1

    # True when an index is never above 255.
    def _fits_byte(self, e: Expr) -> bool:
        """Computed in 16 bits."""
        low, top = self._range(e)
        return low >= 0 and top < 256

    # Index → what has to be computed, and the constant that is added to it: (i + 1) * 10 + j → i * 10 + j, 10.
    def split_index(self, index: Expr) -> tuple[Expr, int]:
        """An index has 16 bits (EXPR-5), and so has an address: the constant can be a part of it.  The result is always the same object,
        _same_index() recognises it."""
        if id(index) not in self._split:
            rest, n = self._without_constant(self.folded(index))
            self._split[id(index)] = index, rest, signed(n, 2)
        return self._split[id(index)][1:]

    # The same for a part of an index.
    def _without_constant(self, e: Expr) -> tuple[Expr, int]:
        """(e, 0) when nothing is added.  The distance of two pointers stays as it is."""
        if not isinstance(e, BinaryExpr) or self.tc_check(e.left).sem_type.is_pointer:
            return e, 0
        e = self.constant_factor_right(e)
        left, n = self._without_constant(e.left)
        if e.op in (BinOp.ADD, BinOp.SUB):
            sign: int = 1 if e.op == BinOp.ADD else -1
            known, left_known = self._try_eval_const(e.right), self._try_eval_const(e.left)
            if known is not None:
                return left, n + sign * known
            right, m = self._without_constant(e.right)
            if left_known is not None and e.op == BinOp.ADD:
                return right, left_known + m
            return (BinaryExpr(left, e.op, right), n + sign * m) if n or m else (e, 0)
        if e.op in (BinOp.MUL, BinOp.LSHIFT):
            factor: int | None = self._try_eval_const(e.right)          # (a count is at most 32, see constfold.py)
            if factor is not None:
                return BinaryExpr(left, e.op, e.right), n * factor if e.op == BinOp.MUL else n << factor
        return e, 0

    # True when `expr` is a BYTE-typed (non-pointer) value usable directly as an 8-bit index.
    def _is_byte_index(self, expr: Expr) -> bool:
        """A BYTE index, or one that is never above 255 (w & 15), whose low byte does not depend on the bits above it: an index has 16 bits
        (EXPR-5)."""
        return self._low_byte_exact(expr) and (self.tc_check(expr).sem_type.is_byte or self._fits_byte(expr))

    # True when an expression of BYTE values computed in 8 bits gives the low byte of its value in 16 bits.
    @staticmethod
    def _low_byte_exact(expr: Expr) -> bool:
        """+ - * & | ^ - ~ keep it; / % >> and the count of << need operands that do not overflow: (b - 200) / 7.  The operands of comparisons,
        && || and ! have a width of their own (EXPR-5)."""
        if isinstance(expr, UnaryExpr) and expr.op in (UnOp.NEG, UnOp.BNOT):
            return CodeGen._low_byte_exact(expr.expr)
        if not isinstance(expr, BinaryExpr):
            return True
        if expr.op in (BinOp.DIV, BinOp.MOD, BinOp.RSHIFT):
            return not CodeGen._expr_may_overflow(expr.left) and not CodeGen._expr_may_overflow(expr.right)
        if expr.op == BinOp.LSHIFT:
            return CodeGen._low_byte_exact(expr.left) and not CodeGen._expr_may_overflow(expr.right)
        return expr.op not in CodeGen._WIDE_OPS or CodeGen._low_byte_exact(expr.left) and CodeGen._low_byte_exact(expr.right)

    # Memory operand of an index that a single LDX / LDY can load (A untouched), or None.
    def _index_operand(self, index: Expr, scale: int) -> str | None:
        """Scale 1 only.  A number, a scalar variable (of a WORD the low byte), low(w), an element or a field at a constant place."""
        operand: list[str] | None = self._direct_operand(index, 1) if scale == 1 else None
        return operand[0] if operand is not None else None

    _MAX_JOINS = 8              # ((a << 8 | b) << 8 | c) << 8 | d & $FF has 7
    _MAX_INDEX_STEPS = 3        # 4 of them are longer and slower than CLC / ADC / TAY

    # e + 1 - 3 → (e, -2): constants that are added at the end.
    def _split_sum(self, e: Expr) -> tuple[Expr, int]:
        """(e, 0) for everything else."""
        total: int = 0
        while isinstance(e, BinaryExpr) and e.op in (BinOp.ADD, BinOp.SUB):
            n, rest = self._try_eval_const(e.right), e.left
            if n is None and e.op == BinOp.ADD:
                n, rest = self._try_eval_const(e.left), e.right
            if n is None:
                break
            total += n if e.op == BinOp.ADD else -n
            e = rest
        return e, total

    # i + 1, i - 2 … as an 8-bit offset that INX / INY or DEX / DEY can give: (i, steps), else None.
    def _stepped_index(self, index: Expr, scale: int) -> tuple[Expr, int] | None:
        """(i, 0) for an index that needs no step.  Constants are here only when they cannot be a part of the address: behind a pointer, and
        below the zero page."""
        base, steps = self._split_sum(index)
        steps = (steps + 128 & 0xFF) - 128
        if abs(steps) > self._MAX_INDEX_STEPS or self._index_operand(base, scale) is None:
            return None
        return base, steps

    # index * scale as an index register gets it: in a loop the product can wait in a hidden variable.
    def _waiting_index(self, index: Expr, scale: int) -> tuple[Expr, int]:
        """That variable is the same for all elements of this size, also for those behind a hidden pointer."""
        offset: Expr | None = self.loops.offset_of(index, scale)
        return (index, scale) if offset is None else (offset, 1)

    # Evaluate a BYTE index expression into X or Y, multiplied by a constant scale (8-bit result).
    def _emit_index_to_reg(self, index: Expr, scale: int, reg: str = "Y") -> None:
        """Leaves reg = index * scale (8-bit).  Clobbers A (and for scales that are not
        powers of two also X, TMP3, TMP4) unless _stepped_index() knows the index."""
        index, scale = self._waiting_index(index, scale)
        cache_key = self._index_cache_key(index, scale)
        if self._index_reg_holds(reg, cache_key):
            return  # reg still holds index*scale from an earlier access
        self._emit_index_to_reg_uncached(index, scale, reg)
        if cache_key is not None:
            self._idx_reg_cache[reg] = (cache_key, len(self.code), self.code[-1])

    # Emit the index computation (no cache lookup).
    def _emit_index_to_reg_uncached(self, index: Expr, scale: int, reg: str) -> None:
        """See _emit_index_to_reg."""
        stepped = self._stepped_index(index, scale)
        if stepped is not None:
            index, steps = stepped
            if steps:
                self._emit_index_to_reg(index, 1, reg)      # it can be there already
                for _ in range(abs(steps)):
                    self.emit(f"\t{'IN' if steps > 0 else 'DE'}{reg}")
            else:
                self.emit(f"\tLD{reg} {self._index_operand(index, 1)}")
            return
        self._gen_byte_index(index, scale)
        self.emit(f"\tTA{reg}")

    # index * scale in 8 bits → A.
    def _gen_byte_index(self, index: Expr, scale: int) -> None:
        """Clobbers X, TMP3 and TMP4, see _emit_index_to_reg()."""
        self.gen_value(index, 1)
        self._gen_byte_multiply(scale)

    # Cache key (asm name, scale) for a plain-variable index whose value can be tracked, else None.
    def _index_cache_key(self, index: Expr | None, scale: int) -> tuple[str, int] | None:
        """A volatile one (also a port or a variable at a fixed address) is read again."""
        if not isinstance(index, Identifier):
            return None
        isym: Symbol = self.current_symtab.lookup(index.name)
        return None if isym.is_volatile else (isym.asm_name(), scale)

    _REG_WRITERS: dict[str, tuple[str, ...]] = {"Y": ("LDY", "TAY", "INY", "DEY", "PLY"), "X": ("LDX", "TAX", "INX", "DEX", "PLX", "TSX"), "TMP0": ()}
    _MEM_WRITERS: tuple[str, ...] = ("STA", "STX", "STY", "STZ", "INC", "DEC", "ASL", "LSR", "ROL", "ROR", "TRB", "TSB")

    # True when the code behind the cached computation leaves reg = key as it is.
    def _index_reg_holds(self, reg: str, key: tuple[str, int | str] | None) -> bool:
        """Up to the next label (except those behind a skipped carry), call, jump or asm block; the index variable (both bytes of a WORD) must not
        change, for an address kept in TMP0 also TMP0.  Code that was generated on trial is no longer there: its last line tells it."""
        if reg not in self._idx_reg_cache:
            return False
        found, at, last_line = self._idx_reg_cache[reg]
        if found != key or at > len(self.code) or self.code[at - 1] is not last_line:
            return False
        cells: tuple[str, ...] = (found[0], f"{found[0]}+1", *(("__TMP0", "__TMP0+1") if reg == "TMP0" else ()))
        for line in self.code[at:]:
            op, _, operand = line.partition(";")[0].strip().partition(" ")
            if op.startswith(("__ZAP_NO_CARRY_", "__ZAP_INC_WORD_")):
                continue
            if "ASM_BLOCK" in line or op.endswith(":") or op in ("JSR", "JMP", "BRA", "RTS", "RTI", "BRK") or op in self._REG_WRITERS[reg]:
                return False
            if op in self._MEM_WRITERS and (operand.startswith("(") or operand.split(",")[0] in cells):
                return False
        return True

    # A part of a value, also of a part, as (value, first byte, number of bytes): low(x), highw(x), x >> 8, x & $FF …
    @staticmethod
    def _part_of(expr: Expr) -> tuple[Expr, int, int]:
        """The bytes that are read; the others are 0."""
        if isinstance(expr, CallExpr) and expr.name in _PARTS:
            inner: Expr = expr.args[0]
            first, count = _PARTS[expr.name]
        elif isinstance(expr, BinaryExpr) and isinstance(expr.right, IntLiteral) and (expr.op, expr.right.value) in _PART_OPERATIONS:
            inner = expr.left
            first, count = _PART_OPERATIONS[expr.op, expr.right.value]
        else:
            return expr, 0, 4
        place, at, size = CodeGen._part_of(inner)
        return place, at + first, min(count, size - first)

    # The places that _wide_operand_bytes() makes a value of, as _part_of(): byte k is byte `first` + k of the place.
    def _parts(self, e: Expr, width: int, moved: int = 0) -> list[tuple[Expr, int, int]]:
        """x << 8: first is -1.  width: the bytes that are read.  moved: bytes by which the value around it is shifted to the left.  A computed
        value is one part, an address or a constant is none."""
        if self._static_operand(e) is not None:
            return []
        if isinstance(e, BinaryExpr) and self._wide_operand_bytes(e, width) is not None:
            e = self._power_of_two_as_shift(e)
            if e.op == BinOp.LSHIFT:
                return self._parts(e.left, width, moved + cast(int, self._try_eval_const(e.right)) // 8)
            if self._part_of(e)[0] is e:
                return [*self._parts(e.left, width, moved), *self._parts(e.right, width, moved)]
        place, first, count = self._part_of(e)
        return [(place, first - moved, count + moved)]

    # Byte operands of a value that is in memory or known, zero-extended or truncated to `width`.
    def _wide_operand_bytes(self, expr: Expr, width: int, allow_volatile: bool = False, walking: bool = False) -> ByteOperands | None:
        """None when it has to be evaluated, also a volatile value of which only some bytes are wanted: all of them are read (VOL-1).
        allow_volatile: the caller reads every byte once.  walking: the caller uses _place_operands(), so data behind a pointer in
        zero page (volatile data is read and written elsewhere) and elements that follow a loop pointer are possible, too."""
        if isinstance(expr, BytePlace):
            return (list(expr.operands) + ["#$00"] * width)[:width], None
        c: int | None = self._try_eval_const(expr)
        if c is not None:
            return [f"#${c >> 8 * k & 0xFF:02X}" for k in range(width)], None
        static = self._static_operand(expr)
        if static is not None:
            return (static + ["#$00"] * width)[:width], None
        value: Expr = expr
        expr, first, count = self._part_of(value)
        if expr is value and isinstance(value, BinaryExpr):
            return self._merged_bytes(value, width)
        if not isinstance(expr, (Identifier, SubscriptExpr, FieldAccess, DerefExpr)):
            return None
        if expr is not value and not (isinstance(value, CallExpr) and value.args[0] is expr) and self._is_volatile_object(expr):
            return None                                 # v >> 8, low(v >> 8), not low(v) (VOL-1)
        t: ExprType = self.tc_check(expr)
        if t.kind == ExprKind.ADDR and not isinstance(expr, Identifier):
            return None
        size: int = min(t.sem_type.width - first, count)
        label, pointer, off, terms = self._analyse_location(expr)
        if label in self.volatile_labels and (not allow_volatile or not 0 < size <= width):     # (0: high() of a byte)
            return None
        off += first
        index: tuple[Expr, int] | None = None
        small = self._small_element_access(expr) if terms else None
        if small is not None:
            label, off, index = small.label, small.offset + first, self._waiting_index(cast(Expr, small.var), small.scale)
        elif label is None or terms:
            if self._is_volatile_object(expr):          # (its accesses are marked, see _marked())
                return None
            name: str | None = self._zp_pointer(pointer) if walking else None
            found = self.loops.byte_operands((label, pointer, off, terms), size, width, walking)
            if found is not None or name is None:
                return self._with_index(*found) if found is not None else None
            distance = self._byte_distance(off, terms, size)
            return None if distance is None else self._with_index(self._pointed_bytes(name, size, width), distance)
        suffix: str = "" if index is None else ",{R}"
        return self._with_index([self._label_plus(label, off + k) + suffix if k < size else "#$00" for k in range(width)], index)

    # Byte operands with their index, without it when no byte needs it (x >> 8 of a BYTE).
    def _with_index(self, operands: list[str], index: tuple[Expr, int] | None) -> ByteOperands | None:
        """None: a call or a volatile value in this index has to be evaluated nevertheless."""
        if index is None or any("{R}" in operand for operand in operands):
            return operands, index
        return None if self._expr_has_calls(index[0]) or self._expr_reads_port(index[0]) else (operands, None)

    # True when an expression has more than `limit` operations behind each other.
    @staticmethod
    def _is_deeper(e: Expr, limit: int) -> bool:
        """It is not searched any deeper."""
        return isinstance(e, BinaryExpr) and (limit == 0 or CodeGen._is_deeper(e.left, limit - 1) or CodeGen._is_deeper(e.right, limit - 1))

    # The same for x << 8, x & $FF00, hi << 8 | lo …: every byte is one of an operand or known.
    def _merged_bytes(self, e: BinaryExpr, width: int) -> ByteOperands | None:
        """hi * 256 + lo: no byte has a carry.  Four bytes need no more operations behind each other than _MAX_JOINS; a longer expression is not
        searched, else a sum of 300 variables would be at every one of its additions."""
        if self._is_deeper(e, self._MAX_JOINS):
            return None
        e = self._power_of_two_as_shift(e)
        n: int | None = self._try_eval_const(e.right)
        if e.op not in (BinOp.LSHIFT, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.ADD) or e.op == BinOp.LSHIFT and (n is None or n % 8):
            return None
        if any(self.tc_check(x).sem_type.is_pointer for x in (e.left, e.right)):
            return None
        left = self._wide_operand_bytes(e.left, width)
        if left is None:
            return None
        if e.op == BinOp.LSHIFT:
            return (["#$00"] * (cast(int, n) // 8) + left[0])[:width], left[1]
        right = self._wide_operand_bytes(e.right, width)
        if right is None or left[1] and right[1] and not self._same_index(left[1], right[1]):
            return None
        merged = [_merged_byte(e.op, a, b) for a, b in zip(left[0], right[0])]
        return None if None in merged else self._with_index(cast(list[str], merged), left[1] or right[1])

    # Operands of the bytes behind a pointer.
    @staticmethod
    def _pointed_bytes(name: str, size: int, width: int) -> list[str]:
        """Y holds the place of the first one and is moved from byte to byte, see _walk()."""
        return ([f"({name}),{{R}}"] * size + ["#$00"] * width)[:width]

    # True when the values can be moved byte by byte, the low byte first: no byte of a source is changed before it is read.
    def _bytes_can_be_moved(self, dst: Expr, sources: list[Expr], width: int, down: bool = False) -> bool:
        """Also not the pointer to a source (p = p^.next), which can share its place with dst.  down: the highest byte first."""
        for e in sources:
            if self._may_overlap(dst, e, width, down):
                return False
            for place, _, _ in self._parts(e, width):
                pointer: Expr | None = self._analyse_location(place)[1]
                if isinstance(dst, Identifier) and isinstance(pointer, Identifier) and self._storage(dst) == self._storage(pointer):
                    return False
        return True

    # Start of the object that an expression names a part of: (label, offset).
    def _storage(self, e: Expr) -> tuple[str, int]:
        """Two variables can be at the same place: local ones, and those with a fixed address."""
        label: str = cast(str, self._analyse_location(e)[0])
        if label[0] == "$":                 # a constant pointer
            return "", int(label[1:], 16)
        if label in self.fixed_labels:
            return "", self.fixed_labels[label][0]
        name: str | None = root_name(e)     # (none: @x^)
        return label if name is None else self.current_symtab.lookup(name).place, 0

    # True when byte j of dst can be byte k > j of src (width bytes are stored).
    def _may_overlap(self, dst: Expr, src: Expr, width: int, down: bool = False) -> bool:
        """The fields of a union, or variables at fixed addresses.  The same place on both sides is no problem when nothing is shifted.  A pointer
        that points into the middle of a value which the same assignment reads is a mistake of the program, as in C (UNION-1).  A computed value
        counts as one behind a pointer that no other expression has."""
        return not isinstance(dst, BytePlace) and any(self._part_may_overlap(dst, part, width, down) for part in self._parts(src, width))

    # The same for one of its parts.
    def _part_may_overlap(self, dst: Expr, part: tuple[Expr, int, int], width: int, down: bool) -> bool:
        """part: see _parts()."""
        src, first, count = part
        label, pointer, to, terms = self._analyse_location(dst)
        src_label, src_pointer, at, src_terms = self._analyse_location(src)
        if label is None or src_label is None:
            if expr_key(cast(Expr, pointer)) != expr_key(cast(Expr, src_pointer)):
                to, at, terms, src_terms = 0, 0, [], []     # the pointer can point to the same value: p^ = w << 8
        else:                               # (in a loop, fields of one element can have hidden pointers with the same offset in Y)
            (name, start), (src_name, src_start) = self._storage(dst), self._storage(src)
            if name != src_name:
                return False
            to, at = to + start, at + src_start
        distance: int = to - at - first
        if down:
            distance = -distance
        if len(terms) != len(src_terms) or not all(self._same_index(a, b) for a, b in zip(terms, src_terms)):
            step: int = gcd(*(scale for _, scale in terms + src_terms))     # or a multiple of the smallest step more
            distance = distance % step or step
        return 0 < distance < (width if down else min(width, self.tc_check(src).sem_type.width - first, count))

    # Load the index registers of several operands; returns their final texts (low byte first).
    def _place_operands(self, operands: list[ByteOperands]) -> tuple[list[list[str]], bool] | None:
        """The second result: Y has to be moved between the bytes, see _walk().  Then Y is the
        offset of the loop elements and one other index can be in X.  None: not possible."""
        walker = next((index for ops, index in operands if ops[0].startswith("(")), None)
        if walker is None:
            regs = self._setup_wide_indices([index for _, index in operands])
            if regs is None:
                return None
            return [[o.replace("{R}", reg) for o in ops] for (ops, _), reg in zip(operands, regs)], False
        others: list[tuple[Expr, int]] = []
        for ops, index in operands:
            if index is None or self._same_index(index, walker):
                continue
            if ops[0].startswith("("):
                return None                 # elements of another size, both need Y
            if not any(self._same_index(index, o) for o in others):
                others.append(index)
        if len(others) > 1 or others and self._expr_has_calls(others[0][0]):
            return None
        x_first: bool = self._stepped_index(*self._waiting_index(*walker)) is not None      # loading Y keeps X
        if others and not x_first and not self._is_plain_index_expr(others[0][0]):
            return None
        for index, reg in [*((o, "X") for o in others), (walker, "Y")][::1 if x_first else -1]:
            self._emit_index_to_reg(*index, reg)
        texts: list[list[str]] = []
        for ops, index in operands:
            if index is None or not self._same_index(index, walker):
                texts.append([o.replace("{R}", "X") for o in ops])
            else:                           # Y moves, so every byte has the operand of the first one
                texts.append([o if o.startswith("#") else ops[0].replace("{R}", "Y") for o in ops])
        return texts, True

    # Move Y to byte k when an operand of _place_operands() needs it; returns the new position.
    def _walk(self, walking: bool, at: int, k: int, *operands: str) -> int:
        """at: the byte that Y points to (0 at the beginning).  The carry is not changed."""
        if not walking or not any(o.endswith(",Y") for o in operands):
            return at
        start = re.fullmatch(r"\tLDY #\$([0-9A-F]{2})", self.code[-1])
        if start:                           # a constant index whose first byte is not needed first
            self.code[-1] = f"\tLDY #${int(start[1], 16) + k - at & 0xFF:02X}"
            return k
        for _ in range(abs(k - at)):
            self.emit("\tINY" if k > at else "\tDEY")
        return k

    # True when evaluating a BYTE index changes only A, X, TMP3 and TMP4 (not Y, MATH0, TMP0-2).
    def _is_plain_index_expr(self, index: Expr) -> bool:
        """Variables and constants combined with + - & | ^ and multiplication by a constant."""
        if self._stepped_index(index, 1) is not None:
            return True
        if not isinstance(index, BinaryExpr):
            return False
        index = self.constant_factor_right(index)
        if index.op == BinOp.MUL:                       # (in 8 bits a constant factor needs no routine)
            return self._try_eval_const(index.right) is not None and self._is_plain_index_expr(index.left)
        return index.op in self._WIDE_ALU and self._direct_operand(index.right, 1) is not None and self._is_plain_index_expr(index.left)

    # True when two (index, scale) of operands give the same register value.
    def _same_index(self, a: tuple[Expr, int], b: tuple[Expr, int]) -> bool:
        """Two occurrences of `i + 1` are different objects (a[i + 1] = a[i + 1] - b[i])."""
        return a[1] == b[1] and (a[0] is b[0] or expr_key(a[0]) == expr_key(b[0]) and not self._expr_has_calls(a[0])
                                 and not any(self._is_volatile_object(e) for e in nodes(a[0])))

    # Assign index registers (Y first, then X) to up to two distinct index specs; emit their loads.
    def _setup_wide_indices(self, specs: list[tuple[Expr, int] | None], first: str = "Y") -> list[str] | None:
        """Returns the register name per spec ('' when not indexed) or None if > 2 distinct
        indices are needed or the second one would destroy the first.  The first register (Y, or X for a
        shift in memory: then only one index) is computed first."""
        distinct: list[tuple[Expr, int]] = []
        for sp in specs:
            if sp is not None and not any(self._same_index(sp, d) for d in distinct):
                distinct.append(sp)
        if len(distinct) == 2 and (not self._is_plain_index_expr(distinct[1][0]) or self.loops.use_x(*distinct[0])):
            distinct.reverse()
        if len(distinct) > 2 or len(distinct) == 2 and (first == "X" or not self._is_plain_index_expr(distinct[1][0])):
            return None
        regs: dict[int, str] = {}
        for n, sp in enumerate(distinct):
            reg: str = first if n == 0 else "X"
            self._emit_index_to_reg(sp[0], sp[1], reg)
            regs[id(sp)] = reg
        out: list[str] = []
        for sp in specs:
            if sp is None:
                out.append("")
            else:
                match = next(d for d in distinct if self._same_index(sp, d))
                out.append(regs[id(match)])
        return out

    # WORD/LONG assignment without MATH0: byte copy, or inline + - & | ^ of addressable operands.
    def _try_wide_assign(self, lhs: Expr, lhs_t: ExprType, rhs: Expr) -> bool:
        """Inline arithmetic only for WORD/LONG-typed results (BYTE-result expressions keep
        their existing width rules) and never for pointer arithmetic (element scaling).  A BYTE target:
        only a byte of a shifted LONG value."""
        width: int = lhs_t.sem_type.width
        if (width != 1 or isinstance(rhs, BinaryExpr)) and self._emit_wide_copy(lhs, rhs, width):
            return True
        if not isinstance(rhs, BinaryExpr):
            return False
        types: list[SemType] = [self.tc_check(x).sem_type for x in (rhs, rhs.left, rhs.right)]
        if any(t.is_pointer for t in types):
            return False
        rhs = self._power_of_two_as_shift(rhs)
        if rhs.op in (BinOp.LSHIFT, BinOp.RSHIFT):
            return self._emit_wide_shift_assign(lhs, rhs, width)
        # (a LONG target: BYTE operands are computed in 32 bits)
        return (width == 4 or max(self._operand_width(e, width) for e in (rhs.left, rhs.right)) > 1) and self._emit_wide_alu(lhs, rhs, width)

    # 15 * x → x * 15: the rules for products look for a constant on the right side.
    def constant_factor_right(self, expr: BinaryExpr) -> BinaryExpr:
        """Other expressions are returned as they are."""
        if expr.op != BinOp.MUL or self._try_eval_const(expr.left) is None:
            return expr
        return BinaryExpr(expr.right, expr.op, expr.left, line=expr.line, col=expr.col, filename=expr.filename)

    # x * 8 → x << 3 (/ and %: constfold.py).
    def _power_of_two_as_shift(self, expr: BinaryExpr) -> BinaryExpr:
        """Other expressions are returned as they are."""
        expr = self.constant_factor_right(expr)
        n: int | None = self._try_eval_const(expr.right) if expr.op == BinOp.MUL else None
        if n is None or n < 0 or n.bit_count() != 1:
            return expr
        return BinaryExpr(expr.left, BinOp.LSHIFT, IntLiteral(n.bit_length() - 1), line=expr.line, col=expr.col, filename=expr.filename)

    # dst = x << n or x >> n with a constant n, when the routine is not better.
    def _emit_wide_shift_assign(self, dst_expr: Expr, rhs: BinaryExpr, width: int) -> bool:
        """WORD: only a variable shifted in its place.  A volatile one only by one bit, which reads and writes every byte once (VOL-1), and a
        port never (PORT-9)."""
        count: int | None = self._try_eval_const(rhs.right)
        source: int = max(width, self.tc_check(rhs.left).sem_type.width)
        if count is None:
            return False
        left: bool = rhs.op == BinOp.LSHIFT
        same: bool = expr_key(dst_expr) == expr_key(rhs.left)
        once: bool = count == 1 and self._analyse_location(dst_expr)[0] not in self.port_labels
        dst, src = (self._wide_operand_bytes(e, n, allow_volatile=once) for e, n in ((dst_expr, width), (rhs.left, source)))
        first: str = "X" if same else "Y"                               # la[k] <<= 1: ASL la,X / ROL la+1,X …
        if (dst is None or src is None or source < 4 and (not same or width == 1 and count > 1)
                or not self._can_shift_bytes(*([o.replace("{R}", first) for o in ops] for ops in (src[0], dst[0])), count=count, left=left,
                                             limit=3 if width == 2 else 4)
                or self._may_overlap(dst_expr, rhs.left, source) or self._may_overlap(dst_expr, rhs.left, width, down=True)):
            return False
        regs = self._setup_wide_indices([src[1], dst[1]], first)
        if regs is None:
            return False
        texts = [[o.replace("{R}", reg) for o in ops] for (ops, _), reg in zip((src, dst), regs)]
        self._emit_shifted_bytes(texts[0], texts[1], count, left)
        return True

    # True when _emit_shifted_bytes() can do it and is not much longer than a call.
    @staticmethod
    def _can_shift_bytes(src: list[str], dst: list[str], count: int, left: bool, limit: int) -> bool:
        """Whole bytes are moved; every further bit (up to `limit`) needs a shift of all bytes in memory (ASL abs,X, but not
        abs,Y), the first one is done while they are copied."""
        moved, bits = divmod(count, 8)
        if not left and len(src) - moved > len(dst):
            return False                    # a bit comes from above
        in_place: int = bits if src == dst or moved else max(bits - 1, 0)
        return in_place <= limit and not (in_place and dst[0].endswith(",Y"))

    # dst = src << count or src >> count; the operands are bytes, low byte first.
    def _emit_shifted_bytes(self, src: list[str], dst: list[str], count: int, left: bool) -> None:
        """src == dst is possible.  Uses A."""
        width: int = len(dst)
        moved, bits = divmod(count, 8)
        shifted = ["#$00"] * moved + src if left else src[moved:] + ["#$00"] * moved
        first, others = ("ASL", "ROL") if left else ("LSR", "ROR")
        order = list(range(width)) if left else list(range(width - 1, -1, -1))     # of the carry
        zeros: int = next((n for n, k in enumerate(order) if shifted[k] != "#$00"), width)         # w >> 1 in 32 bits: the bytes above w
        if src != dst and not moved:
            if zeros:
                self._move_bytes(["#$00"] * zeros, [dst[k] for k in order[:zeros]])
            for n, k in enumerate(order[zeros:]):
                self.emit(f"\tLDA {shifted[k]}")
                self.emit(f"\t{others if n else first} A")
                self.emit(f"\tSTA {dst[k]}")
            bits -= 1
        elif moved:
            for k in reversed(order):       # a byte is read before it is written
                if shifted[k] == "#$00" and self.is_65c02 and not dst[k].endswith(",Y"):
                    self.emit(f"\tSTZ {dst[k]}")
                    continue
                self.emit(f"\tLDA {shifted[k]}")
                self.emit(f"\tSTA {dst[k]}")
        for _ in range(bits):
            for n, k in enumerate(order[zeros:]):
                self.emit(f"\t{others if n else first} {dst[k]}")

    # Byte operands of several values (the destination is the last one); emits the address of one of them.
    def _prepare_operands(self, exprs: list[Expr], width: int, allow_volatile: bool = False) -> list[ByteOperands] | None:
        """None when it is not possible to store byte after byte.  The address of one element or field can
        be computed into TMP0 when all the others are plain variables, constants or fields, which neither
        need a register nor overlap with it, or the same element (a[i] = a[i] + 1)."""
        found = [self._wide_operand_bytes(e, width, allow_volatile=allow_volatile, walking=True) for e in exprs]
        operands = [o for o in found if o is not None]
        if len(operands) == len(exprs):
            return operands if self._bytes_can_be_moved(exprs[-1], exprs[:-1], width) else None
        at: int = found.index(None)
        e: Expr = exprs[at]
        if (self._expr_has_calls(e)
                or any(o is None and expr_key(x) != expr_key(e) for x, o in zip(exprs, found))
                or self.loops.has_pointers()
                or any(index is not None for _, index in operands)):
            return None
        t: ExprType = self.tc_check(e)
        _label, _pointer, _off, terms = self._analyse_location(e)
        size: int = t.sem_type.width
        if (t.kind == ExprKind.ADDR or not terms or size < 2 or self._is_volatile_object(e)
                or any(self._may_overlap(exprs[-1], x, width) for x in exprs[:-1])):
            return None
        # a large array with an index variable: Y keeps the low byte of index * size (_gen_split_index())
        split: bool = self._index_cache_key(*terms[0]) is not None
        mode, name, off = self._gen_location(e, size, address=not split)
        if mode == "yind":
            return [o or (self._pointed_bytes(name, size, width), terms[0]) for o in found]
        assert mode == "ptr", "_gen_location(address=True) gives (pointer),Y"
        index = self._constant_indices.setdefault(off, IntLiteral(off))
        return [o or (self._pointed_bytes(name, size, width), (index, 1)) for o in found]

    # Copy an addressable value into an addressable destination byte by byte (no MATH0).
    def _emit_wide_copy(self, dst_expr: Expr, src_expr: Expr, width: int) -> bool:
        """dst = src for width 2 or 4 (zero-extension of narrower sources).  False when one side is not addressable, or when two bytes
        without an index overlap: they fit into A and X, where the next statement can find them."""
        operands = self._prepare_operands([src_expr, dst_expr], width, allow_volatile=True)
        if operands is None:                            # l = l << 8 | b: from the highest byte down
            src, dst = (self._wide_operand_bytes(e, width) for e in (src_expr, dst_expr))
            if (src is None or dst is None or width == 2 and src[1] is dst[1] is None
                    or not self._bytes_can_be_moved(dst_expr, [src_expr], width, down=True)):
                return False
            operands = [(ops[::-1], index) for ops, index in (src, dst)]
        return self._store_operand(*operands, every_byte=not isinstance(dst_expr, BytePlace) and self._is_volatile_object(dst_expr))

    # Copy bytes; False when both operands need the same register.
    def _store_operand(self, src: ByteOperands, dst: ByteOperands, every_byte: bool = False) -> bool:
        """Shared by assignments and arguments.  every_byte: also one that is copied to itself (p^ &= $FF)."""
        placed = self._place_operands([src, dst])
        if placed is None:
            return False
        (s_ops, d_ops), walking = placed
        if s_ops[0].startswith("#<") and len(s_ops) == 2 and not any("," in o for o in d_ops):
            # an address goes through A / X, where the next statement can find it (like a WORD constant)
            for op, operands in (("LD", s_ops), ("ST", d_ops)):
                self.emit(f"\t{op}A {operands[0]}")
                self.emit(f"\t{op}X {operands[1]}")
            return True
        last: str | None = None
        at: int = 0
        for k in range(len(s_ops)):
            if s_ops[k] == d_ops[k] and not every_byte:
                continue
            at = self._walk(walking, at, k, s_ops[k], d_ops[k])
            if (s_ops[k] == "#$00" and self.is_65c02
                    and not d_ops[k].endswith(",Y")):
                self.emit(f"\tSTZ {d_ops[k]}")
                continue
            if s_ops[k] != last or not s_ops[k].startswith("#"):
                self.emit(f"\tLDA {s_ops[k]}")
                last = s_ops[k]
            self.emit(f"\tSTA {d_ops[k]}")
        return True

    _WIDE_ALU: dict = {BinOp.ADD: ("CLC", "ADC"), BinOp.SUB: ("SEC", "SBC"),
                       BinOp.BAND: (None, "AND"), BinOp.BOR: (None, "ORA"), BinOp.BXOR: (None, "EOR")}

    _WIDE_OPS: frozenset = frozenset(_WIDE_ALU) | {BinOp.MUL, BinOp.DIV, BinOp.MOD, BinOp.LSHIFT, BinOp.RSHIFT}

    # dst = a op b inline for width 2/4 when all three are addressable (no MATH0).
    def _emit_wide_alu(self, dst_expr: Expr, rhs: BinaryExpr, width: int) -> bool:
        """CLC / LDA a+k / ADC b+k / STA d+k for k = 0..width-1 (carry chains through)."""
        if rhs.op not in self._WIDE_ALU:
            return False
        operands = self._prepare_operands([rhs.left, rhs.right, dst_expr], width)
        placed = self._place_operands(operands) if operands is not None else None
        if placed is None:
            return False
        (a_ops, b_ops, d_ops), walking = placed
        self._emit_alu_bytes(rhs.op, a_ops, b_ops, d_ops, walking)
        return True

    # d = a op b for operands of the same length.
    def _emit_alu_bytes(self, op: BinOp, a_ops: list[str], b_ops: list[str], d_ops: list[str], walking: bool = False) -> None:
        """Bytes that nothing changes are only copied, also those below the first one that is added.  walking: see _walk()."""
        carry_op, alu = self._WIDE_ALU[op]
        carries: bool = False
        at: int = 0
        zero_in_a = False
        for k in range(len(d_ops)):
            at = self._walk(walking, at, k, a_ops[k], b_ops[k], d_ops[k])
            changed, added = (b_ops, a_ops) if op == BinOp.ADD and b_ops[k:] == d_ops[k:] else (a_ops, b_ops)
            if carries and changed[k:] == d_ops[k:] and set(added[k:]) == {"#$00"} and not d_ops[k].endswith(",Y"):
                self._emit_carry([[place] for place in d_ops[k:]], op == BinOp.SUB)
                return
            zeros: int = [a_ops[k], b_ops[k]].count("#$00")
            value: str | None = None                # when nothing has to be computed
            if carry_op and not carries and (b_ops[k] == "#$00" or op == BinOp.ADD and zeros):
                value = a_ops[k] if b_ops[k] == "#$00" else b_ops[k]
            elif carries and zeros == 2 and a_ops[k - 1] == b_ops[k - 1] == "#$00":
                value = "#$00" if op == BinOp.ADD else "A"      # the carry ended in the byte below, a borrow goes on
            elif not carry_op and zeros:
                value = "#$00" if op == BinOp.BAND else b_ops[k] if a_ops[k] == "#$00" else a_ops[k]
            elif op in (BinOp.BAND, BinOp.BOR) and "#$FF" in (a_ops[k], b_ops[k]):
                value = "#$FF" if op == BinOp.BOR else b_ops[k] if a_ops[k] == "#$FF" else a_ops[k]
            if value == d_ops[k]:
                continue
            if value == "#$00" and self.is_65c02 and not d_ops[k].endswith(",Y"):
                self.emit(f"\tSTZ {d_ops[k]}")
                continue
            if value is None:
                if carry_op and not carries:
                    self.emit(f"\t{carry_op}")
                    carries = True
                self.emit(f"\tLDA {a_ops[k]}")
                self.emit(f"\t{alu} {b_ops[k]}")
            elif value != "A" and not (value == "#$00" and zero_in_a):
                self.emit(f"\tLDA {value}")
            zero_in_a = value == "#$00"
            self.emit(f"\tSTA {d_ops[k]}")

    # Truth test of an addressable WORD/LONG value: LDA b0 / ORA b1 ... (Z set when zero).
    def _emit_wide_or_test(self, expr: Expr, width: int) -> bool:
        """False when the value is not addressable."""
        ops = self._wide_operand_bytes(expr, width, walking=True)
        placed = self._place_operands([ops]) if ops is not None else None
        if placed is None:
            return False
        (o,), walking = placed
        at: int = 0
        for n, k in enumerate([k for k in range(width) if o[k] != "#$00"] or [0]):
            at = self._walk(walking, at, k, o[k])
            self.emit(f"\t{'ORA' if n else 'LDA'} {o[k]}")
        return True

    # Wide (WORD/LONG) relational branch with addressable operands, compared byte by byte.
    def _emit_wide_relational_branch(self, op: BinOp, left_side: Expr, right_side: Expr, width: int, *, lbl_true: str, lbl_false: str,
                                     indexed: bool = False) -> bool:
        """indexed: only when an operand needs an index; otherwise registers are better."""
        left = self._wide_operand_bytes(left_side, width, walking=True)
        right = self._wide_operand_bytes(right_side, width, walking=True)
        if left is None or right is None or indexed and left[1] is None and right[1] is None:
            return False
        placed = self._place_operands([left, right])
        if placed is None:
            return False
        (l_ops, r_ops), walking = placed
        self._emit_wide_compare_ops(op, l_ops, r_ops, lbl_true=lbl_true, lbl_false=lbl_false, walking=walking)
        return True

    # Compare two multi-byte values given as byte operands (low → high) and branch.
    def _emit_wide_compare_ops(self, op: BinOp, l_ops: list[str], r_ops: list[str], *,
                               lbl_true: str, lbl_false: str, walking: bool = False) -> None:
        """EQ/NE: all bytes in any order.  Otherwise from the most significant byte, the first difference decides (CMP sets
        C/Z).  Unsigned.  walking: see _walk().  High bytes that are 0 on one side (a small constant, a narrower variable)
        are tested together: when the other side is not 0 there, the result is known."""
        if op in (BinOp.GT, BinOp.LE):      # a > b ⇔ b < a: the carry alone decides about < and >= (constants: _emit_relational_branch())
            op, l_ops, r_ops = self._REL_SWAPPED[op], r_ops, l_ops
        width: int = len(l_ops)
        at: int = 0
        if op in (BinOp.EQ, BinOp.NE):
            lbl_ne: str = lbl_true if op == BinOp.NE else self.new_label("REL_ELSE_TMP")
            for k in range(width) if walking else reversed(range(width)):
                at = self._walk(walking, at, k, l_ops[k], r_ops[k])
                if l_ops[k] == r_ops[k] == "#$00":
                    continue
                self.emit(f"\tLDA {l_ops[k]}")
                if r_ops[k] != "#$00":
                    self.emit(f"\tCMP {r_ops[k]}")
                self.emit(f"\tBNE {lbl_ne}")
            if op == BinOp.NE:
                self.emit(f"\tJMP {lbl_false}")
            else:
                self.emit(f"\tJMP {lbl_true}")
                self.emit(f"{lbl_ne}:")
                self.emit(f"\tJMP {lbl_false}")
            return
        lbl_decide: str = self.new_label("CMP32_DECIDE")
        known: tuple[str, bool] | None = None       # the label, and what is known there: left < right (else left > right)
        high = [k for k in reversed(range(1, width)) if not l_ops[k] == r_ops[k] == "#$00"]
        for zero, value in ((r_ops, l_ops), (l_ops, r_ops)):
            group = list(takewhile(lambda k: zero[k] == "#$00", high))
            if group:
                for n, k in enumerate(group):
                    at = self._walk(walking, at, k, value[k])
                    self.emit(f"\t{'ORA' if n else 'LDA'} {value[k]}")
                known = self.new_label("REL_ELSE_TMP"), zero is l_ops
                self.emit(f"\tBNE {known[0]}")
                high = high[len(group):]
                break
        for k in high:
            at = self._walk(walking, at, k, l_ops[k], r_ops[k])
            self.emit(f"\tLDA {l_ops[k]}")
            self.emit(f"\tCMP {r_ops[k]}")
            self.emit(f"\tBNE {lbl_decide}")
        self._walk(walking, at, 0, l_ops[0], r_ops[0])
        self.emit(f"\tLDA {l_ops[0]}")
        self.emit(f"\tCMP {r_ops[0]}")
        self.emit(f"{lbl_decide}:")
        if known is not None:
            # the branch for the result that is not known stands in front of the label
            lbl_known, known_less = known
            known_true: bool = known_less == (op == BinOp.LT)
            lbl_other: str = self.new_label("REL_ELSE_TMP") if known_true else lbl_true
            self.emit(f"\t{'BCS' if known_less else 'BCC'} {lbl_other}")
            self.emit(f"{lbl_known}:")
            self.emit(f"\tJMP {lbl_true if known_true else lbl_false}")
            if known_true:
                self.emit(f"{lbl_other}:")
                self.emit(f"\tJMP {lbl_false}")
            return
        self.emit(f"\t{'BCC' if op == BinOp.LT else 'BCS'} {lbl_true}")
        self.emit(f"\tJMP {lbl_false}")

    # Operands of a value that can be read while it is stored (no register is needed), or None.
    def _byte_source_operands(self, value: Expr, width: int, target: Expr) -> list[str] | None:
        """More than one byte: the value must be out of the reach of the target; its address must not change it."""
        found: list[str] | None = self._direct_operand(value, width)
        if found is not None and not all(op.startswith("#") for op in found) and (
                self._expr_has_calls(target) or not self._bytes_can_be_moved(target, [value], width)):
            return None
        return found

    # Format "label+off" (omits +0, uses label-n for negative offsets).
    @staticmethod
    def _label_plus(label: str, off: int) -> str:
        """Return an assembler address expression label+off; a number when the label is one."""
        if off == 0:
            return label
        if re.fullmatch(r"\$[0-9A-F]{4}", label):        # the value of a constant pointer
            return f"${int(label[1:], 16) + off & 0xFFFF:04X}"
        return f"{label}+{off}" if off > 0 else f"{label}-{-off}"

    _ZP_DISTANCE = 16       # label - distance in zero page (small: the linker can place it below the start that -ZPSTART says)

    # False when label+off can be outside of the memory or behind the zero page: the linker rejects that, the program has to compute the address.
    def can_link(self, label: str, off: int) -> bool:
        """`a[i - 240]` is right for i = 250, also when a is in zero page.  Loops are planned before the variables have places: every one that can
        get one there counts as if it had it.  A number and a variable at a fixed address: see _inside_memory()."""
        sym: Symbol | None = self.variables.get(label)
        if label[0] == "$" or label in self.fixed_labels:
            return True
        before: int = 0x100 if sym is None or sym.always_outside else min(self.zp_start, self._ZP_DISTANCE)
        return -before <= off < (sym.size if sym is not None else 0x8000)

    # ---- Memory locations: elements, fields, pointed-to data -----------------------------
    #
    # _analyse_location splits an access into base + constant offset + index terms,
    # _gen_location emits the address computation and returns where the data can be reached,
    # _emit_location_load / _emit_location_store move the value.  Index expressions are always
    # evaluated before anything is kept in a temporary, so they may contain calls.

    # Declaration of the struct field a FieldAccess refers to.
    def _field_info(self, expr: FieldAccess) -> StructFieldInfo:
        """Raises a compile error for an unknown field."""
        obj_t: SemType = self.tc_check(expr.object).sem_type
        info: StructFieldInfo | None = obj_t.struct_info.get_field(expr.field) if obj_t.struct_info else None
        assert info is not None, "sema rejects an unknown field (STRUCT-8)"
        return info

    # Address of an object as (label, pointer, offset, terms).
    def _analyse_location(self, expr: Expr, constants: bool = True) -> Location:
        """The address is `label` (static storage) or the value of `pointer`, plus the constant
        offset, plus index * scale for every term.  Nothing is emitted.  constants: those that are added to an index are in the offset."""
        if isinstance(expr, Identifier):
            sym: Symbol = self.current_symtab.lookup(expr.name)
            if sym.is_const:                    # (an array or a struct: numbers are folded)
                return self._const_data_label(sym), None, 0, []
            return sym.asm_name(), None, 0, []
        if isinstance(expr, FieldAccess):
            label, pointer, off, terms = self._analyse_location(expr.object, constants)
            return label, pointer, off + self._field_info(expr).offset, terms
        if isinstance(expr, DerefExpr):
            return self._analyse_pointer(self.folded(expr.pointer))
        if isinstance(expr, SubscriptExpr):
            indices: list[Expr] = []
            base: Expr = expr
            while isinstance(base, SubscriptExpr):
                indices.insert(0, base.index)
                base = base.array
            dims: list
            if isinstance(base, FieldAccess):
                field: StructFieldInfo = self._field_info(base)
                dims, size = list(cast(list[int], field.array_sizes)), self.global_symtab.structs.element_type(field).width
                label, pointer, off, terms = self._analyse_location(base, constants)
            else:
                asym: Symbol = self.current_symtab.lookup(cast(Identifier, base).name)
                dims, size = list(cast(list[int], asym.array_dims)), asym.type.width
                label, pointer, off, terms = self._analyse_location(base)
            terms = list(terms)
            for k, index in enumerate(indices):
                scale: int = size
                for d in dims[k + 1:]:
                    scale *= d
                n: int | None = self._try_eval_const(index, 2)        # (EXPR-5: an index has 16 bits)
                if n is None:
                    rest, n = self.split_index(index) if constants else (index, 0)
                    terms.append((rest, scale))
                off += n * scale
            return label, pointer, off, terms
        return None, expr, 0, []        # struct-returning call: its value is the address

    # Address given by a pointer-valued expression, in the form of _analyse_location.
    def _analyse_pointer(self, expr: Expr) -> Location:
        """An address that the linker cannot compute counts as any other value."""
        where: Location = self._take_apart(expr)
        return (None, expr, 0, []) if where[0] is not None and not where[3] and not self.can_link(where[0], where[2]) else where

    # The same for every address.
    def _take_apart(self, expr: Expr) -> Location:
        """@x, p + n, p - const, texts and array names are taken apart, anything else is evaluated."""
        if isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF:
            routine: str | None = routine_operand(expr.expr, self.current_symtab)           # peek(@routine)
            return (self.asm_symbol_name(routine), None, 0, []) if routine is not None else self._analyse_location(expr.expr)
        if isinstance(expr, Identifier) and self.current_symtab.lookup(expr.name).is_array:
            return self._analyse_location(expr)
        if isinstance(expr, StringLiteral):
            return self._string_label(expr.value), None, 0, []
        n: int | None = self._try_eval_const(expr)
        if n is not None:                       # a constant pointer: its data are at a known address
            return f"${n & 0xFFFF:04X}", None, 0, []
        if isinstance(expr, BinaryExpr) and expr.op in (BinOp.ADD, BinOp.SUB):
            ptr, index = expr.left, expr.right
            if not self.tc_check(ptr).sem_type.is_pointer:          # n + p (n - p is an error, PTR-6)
                ptr, index = index, ptr
            ptr_t: SemType = self.tc_check(ptr).sem_type
            n: int | None = self._try_eval_const(index, 2)          # (as an index, EXPR-5)
            if ptr_t.is_pointer and (n is not None or expr.op == BinOp.ADD):
                label, pointer, off, terms = self._take_apart(ptr)
                if n is not None:
                    return label, pointer, signed(off + (n if expr.op == BinOp.ADD else -n) * ptr_t.pointee_size, 2), terms
                index, n = self.split_index(index)
                return label, pointer, signed(off + n * ptr_t.pointee_size, 2), terms + [(index, ptr_t.pointee_size)]
        return None, expr, 0, []

    # Address that the linker computes: (assembler expression, offset), or None when code is needed.
    def _static_address(self, expr: Expr) -> tuple[str, int] | None:
        """@variable, @arr[3], @routine, the name of an array and a text, with constant offsets; the distance of two such addresses and
        sums with it, right in 32 bits.  An empty expression: the offset is the value."""
        if not self._contains_address(expr):
            return None                                     # (the types of long sums are expensive)
        if isinstance(expr, BinaryExpr) and expr.op in (BinOp.ADD, BinOp.SUB):
            left_t, right_t = self.tc_check(expr.left).sem_type, self.tc_check(expr.right).sem_type
            if left_t.is_pointer == right_t.is_pointer:     # words, or the distance of two pointers
                return None if left_t.is_long or right_t.is_long else self._static_sum(expr, left_t.pointee_size if left_t.is_pointer else 0)
        label, _pointer, off, terms = self._take_apart(expr)
        return (label, off) if label is not None and not terms else None

    # True when a sum contains @x, a text or the name of an array.
    def _contains_address(self, expr: Expr) -> bool:
        """Without one its value is not known to the linker."""
        if isinstance(expr, BinaryExpr):
            return self._contains_address(expr.left) or self._contains_address(expr.right)
        return (isinstance(expr, StringLiteral) or isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF
                or isinstance(expr, Identifier) and self.current_symtab.lookup(expr.name).is_array)

    # Sum or difference of constants and addresses that are known to the linker.
    def _static_sum(self, expr: BinaryExpr, scale: int) -> tuple[str, int] | None:
        """scale: size of the elements when both sides are pointers: their distance is a word and counted in elements; 0: a sum of words.
        For ca65 & comes before + and -."""
        left, right = expr.left, expr.right
        if expr.op == BinOp.ADD and self._try_eval_const(left) is not None:
            left, right = right, left
        n, base = self._try_eval_const(right), self._static_address(left)
        other = ("", n) if n is not None else self._static_address(right)
        if base is None or other is None:
            return None
        if not other[0]:
            return base[0], base[1] + other[1] if expr.op == BinOp.ADD else base[1] - other[1]
        if expr.op == BinOp.ADD or not base[0] or base[0] != other[0] and scale > 1:
            return None
        distance: int = base[1] - other[1]
        if base[0] == other[0]:
            return "", distance // scale & 0xFFFF if scale else distance
        text: str = f"{base[0]}-{other[0]}"
        return (f"({self._label_plus(text, distance)})&$FFFF", 0) if scale else (f"({text})", distance)

    # Byte operands of such an address (2) or of a sum of words (4, EXPR-3), or the only one of LOW() / HIGH() of it.
    def _static_operand(self, expr: Expr) -> list[str] | None:
        """Immediate operands: '#<(label+3)', or '#$xx' when the compiler knows the value."""
        part: int | None = None
        if isinstance(expr, CallExpr):
            part = {"LOW": 0, "HIGH": 1}.get(expr.name)
            if part is None:
                return None
            expr = expr.args[0]
        address = self._static_address(expr)
        if address is None:
            return None
        text: str = self._address_text(address)
        if not address[0] or address[0][0] == "$":
            value: int = int(text[1:], 16) if address[0] else address[1]
            ops: list[str] = [f"#${value >> 8 * k & 0xFF:02X}" for k in range(4)]
        else:
            ops = [f"#<{text}", f"#>{text}"]
            if isinstance(expr, BinaryExpr) and not any(self.tc_check(side).sem_type.is_pointer for side in (expr.left, expr.right)):
                ops += [f"#^{text}", f"#>.hiword({text})"]
        return ops if part is None else [ops[part]]

    # Assembler expression of a static address.
    def _address_text(self, address: tuple[str, int]) -> str:
        """A number when the label is one (a variable at a fixed address)."""
        text: str = self._label_plus(*address)
        return f"({text})" if re.search(r"[+\-]", text) else text

    # Zero-page pointer variable usable in (p),Y without copying, or None.
    def _zp_pointer(self, pointer: Expr | None, planning: bool = False) -> str | None:
        """Scalar pointer or WORD variable (for PEEK / POKE) placed in zero page.  planning: before the variables have places, every
        one that can get one there."""
        if not isinstance(pointer, Identifier):
            return None
        sym: Symbol = self.current_symtab.lookup(pointer.name)
        ok: bool = (sym.in_zeropage or planning) and sym.type.width == 2
        return sym.asm_name() if ok else None

    # An address that is taken apart → A/X, or → the pointer dest.
    def _gen_address(self, where: Location, dest: str | None = None) -> None:
        """A single index of one byte is added to the rest of the address in A/X, otherwise the rest is added to the indices, whose sum is
        computed in 8 bits when it is never above 255."""
        label, pointer, off, terms = where
        distance = self._byte_distance(0, terms, 1) if terms else None
        place: str | None = self._label_plus(label, off) if label is not None else None
        if place is not None and not terms and dest is not None:
            self._store_bytes(dest, self._address_bytes(place))         # (X can hold a loop counter)
            return
        parts: list[Expr] = [self._scaled(*term) for term in terms]
        ops: list[str] | None = self._direct_operand(parts[0], 2) if len(parts) == 1 and dest is None else None
        if ops is not None and ops[1] == "#$00" or not parts:
            if place is not None:
                self._load_address(place)
            else:
                self.gen_value(cast(Expr, pointer), 2)
                self._emit_add_const_ax(off & 0xFFFF)
        elif distance is not None and place is not None and dest is None:
            self._gen_byte_index(*distance)
            low, high = map(self._immediate, self._address_bytes(place))
            self.emit("\tCLC")
            self.emit(f"\tADC {low}")
            self.emit(f"\tLDX {high}")
            skip: str = self.new_label("NO_CARRY")
            self.emit(f"\tBCC {skip}")
            self.emit("\tINX")
            self.emit(f"{skip}:")
        else:
            if distance is not None:
                self._gen_byte_index(*distance)
                self.emit("\tLDX #$00")
            else:
                self.gen_value(parts[0], 2)
                for part in parts[1:]:
                    self._emit_alu_ax(BinOp.ADD, self._gen_beside(part), True)
            if place is None:
                self._emit_add_const_ax(off & 0xFFFF)
            ops = [self._immediate(byte) for byte in self._address_bytes(place)] if place is not None else self._gen_beside(cast(Expr, pointer))
        if ops is not None:
            self._emit_alu_ax(BinOp.ADD, ops, True, dest)
        elif dest is not None:
            self.emit(f"\tSTA {dest}")
            self.emit(f"\tSTX {dest}+1")

    # Bytes of a 16-bit value that is added to A/X.
    def _gen_beside(self, expr: Expr) -> list[str]:
        """A/X waits in TMP1 or on the stack while it is computed; addition is commutative."""
        ops: list[str] | None = self._direct_operand(expr, 2)
        if ops is not None:
            return ops
        in_tmp1: bool = self._gen_with_saved_left(2, lambda: self.gen_value(expr, 2), 2)
        return ["TMP1", "TMP1+1"] if in_tmp1 else ["TMP0", "TMP0+1"]

    # index * scale as an expression.
    @staticmethod
    def _scaled(index: Expr, scale: int) -> Expr:
        """The distance of an element from the first one in bytes."""
        return index if scale == 1 else ScaledIndex(index, scale)

    # Emit the address computation; returns (mode, name, offset).
    def _gen_location(self, expr: Expr, width: int, address: bool = False, x_free: bool = False) -> tuple[str, str, int]:
        """'abs': label name + offset; 'ptr': (name),Y with Y = offset .. offset + width - 1;
        'absx' / 'absy': label name + offset + k,X / Y and 'yind': (name),Y + k for byte k, the register is loaded;
        'xind': (name,X) for a single byte, X is loaded.  See _location_byte().
        address: only 'abs' and 'ptr' are wanted; x_free: the value needs only A."""
        where: Location = self._analyse_location(expr)
        small = self._small_element_access(expr) if where[3] else None
        found = self.loops.location(where, 0 if address else width) if small is None or len(where[3]) > 1 else None
        if found is not None:
            return found
        if small is not None:
            in_x: bool = x_free and (small.in_zeropage or self.loops.use_x(small.var, small.scale))
            self._emit_index_to_reg(cast(Expr, small.var), small.scale, "X" if in_x else "Y")
            return "absx" if in_x else "absy", small.label, small.offset
        return self._gen_location_at(where, width, address=address, below=where[0] is None and not self._is_volatile_object(expr))

    # The same for an address that is already taken apart.
    def _gen_location_at(self, where: Location, width: int, address: bool = False, below: bool = False) -> tuple[str, str, int]:
        """Pointers that are not zero-page variables are copied to TMP0.  address: only 'abs' and 'ptr' are wanted.  below: p[i - 1] is
        reached from one page below with Y = 255 (a 6502 reads that page, too: not for a hardware register)."""
        label, pointer, off, terms = where
        called = self.routines.get(pointer.name) if isinstance(pointer, CallExpr) and not terms else None
        if called is not None and called.result is not None:
            self._gen_call(called.ast.name, cast(CallExpr, pointer).args)
            return "abs", called.result.asm_name(), off
        if label is not None and not terms:
            return "abs", label, off
        y_off: int = (off if below else max(off, 0)) & 0xFF         # part of the offset left to Y
        if y_off > 256 - width:
            y_off = 0
        zp: str | None = self._zp_pointer(pointer)
        if zp is not None and not terms and y_off == off:
            return "ptr", zp, off
        if zp is not None and not address:
            distance = self._byte_distance(off, terms, width)
            if distance is not None:
                self._emit_index_to_reg(*distance, "Y")
                return "yind", zp, 0
        if label is not None and not address:
            found = self.byte_indices(terms, label, off)
            if found is not None:
                self._emit_index_to_reg(cast(Expr, found[0]), found[1], "Y")
                return "absy", label, off                       # (the constants of the indices are in off already)
        if width == 1 and off == 0 and not terms:
            acc = self._small_element_access(cast(Expr, pointer))
            if acc is not None and acc.in_zeropage:          # an array of pointers there: (pa,X)
                if acc.var is None:
                    self.emit(f"\tLDX #${acc.offset:02X}")
                    return "xind", acc.label, 0
                self._emit_index_to_reg(acc.var, acc.scale, "X")
                return "xind", self._label_plus(acc.label, acc.offset), 0

        # label[i] with a plain index variable: TMP0 may still hold the address
        cache_key: tuple[str, str] | None = None
        if label is not None and len(terms) == 1:
            var_key = self._index_cache_key(*terms[0])
            if var_key is not None:
                cache_key = (var_key[0], f"{label}+{off - y_off}*{terms[0][1]}")
                if self._index_reg_holds("TMP0", cache_key):
                    return "ptr", "TMP0", y_off
            split = self._gen_split_index(label, off, *terms[0]) if not address else None
            if split is not None:
                return split
        self._gen_address((label, pointer, off - y_off, terms), "TMP0")
        if cache_key is not None:
            self._idx_reg_cache["TMP0"] = (cache_key, len(self.code), self.code[-1])
        return "ptr", "TMP0", y_off

    # label + off + index * scale with the low byte of index * scale in Y, or None.
    def _gen_split_index(self, label: str, off: int, index: Expr, scale: int) -> tuple[str, str, int] | None:
        """Large arrays outside of loops: the low byte is not added to the address, so TMP0 holds label + off plus
        only the high byte.
        Elements of 1, 2, 4 or 8 bytes: the low byte is a multiple of the size, so Y + k does not overflow.
        A WORD index only with elements of 2 bytes, otherwise the sum is shorter; an element of 4 or 8 bytes only with an index in memory,
        which is read twice."""
        if scale not in (2, 4, 8):
            return None
        shifts: int = scale.bit_length() - 1
        low: str | None = self._index_operand(index, 1)
        high: str | None = None
        if self._low_byte_exact(index) and self._fits_byte(index):
            if scale >= 4 and low is None:
                return None
        else:
            direct: list[str] | None = self._direct_operand(index, 2)
            if direct is None or scale != 2:
                return None
            low, high = direct
        base: list[int | str] = self._address_bytes(self._label_plus(label, off))
        if low is None:
            self.gen_value(index, 1)                        # BYTE * 2: the carry is the high byte
        else:
            self.emit(f"\tLDA {low}")
        for _ in range(shifts):
            self.emit("\tASL A")
        self.emit("\tTAY")
        y_at: int = len(self.code)
        if high is not None:                                # WORD index: its high byte (* 2)
            self.emit(f"\tLDA {high}")
            self.emit("\tROL A")
            self.emit("\tCLC")
        elif scale == 2:
            self.emit("\tLDA #$00")
        else:                                               # index >> (8 - shifts): rotated through the carry
            self.emit(f"\tLDA {low}")
            for _ in range(shifts + 1):
                self.emit("\tROL A")
            self.emit(f"\tAND #${scale - 1:02X}")
            self.emit("\tCLC")
        self.emit(f"\tADC {self._immediate(base[1])}")
        self.emit("\tSTA TMP0+1")
        self._store_bytes("TMP0", base[:1])
        key = self._index_cache_key(index, scale)
        if key is not None:
            self._idx_reg_cache["Y"] = (key, y_at, self.code[y_at - 1])
        return "yind", "TMP0", 0

    # Operand of byte k of a location; Y is set or moved when the access needs it.
    def _location_byte(self, loc: tuple[str, str, int], k: int, at: int | None = None) -> tuple[str, int | None]:
        """at: the byte that Y points to now, None at the beginning; the new one is returned.
        A, X and the carry are not changed."""
        mode, name, off = loc
        if mode == "abs":
            return self._label_plus(name, off + k), None
        if mode in ("absx", "absy"):
            return f"{self._label_plus(name, off + k)},{mode[-1].upper()}", None
        if mode == "xind":
            return f"({name},X)", None
        if at is None and mode == "ptr":
            self.emit(f"\tLDY #${off + k:02X}")
        else:
            at = at or 0                        # 'yind': Y holds the position of byte 0
            for _ in range(abs(k - at)):
                self.emit("\tINY" if k > at else "\tDEY")
        return f"({name}),Y", k

    # Load a value: BYTE → A, WORD / pointer → A/X, LONG → MATH0.
    def _emit_location_load(self, loc: tuple[str, str, int], width: int) -> None:
        """`loc` comes from _gen_location."""
        mode, name, off = loc
        at: int | None = None
        if width == 4:
            for k in range(4):
                operand, at = self._location_byte(loc, k, at)
                self.emit(f"\tLDA {operand}")
                self.emit(f"\tSTA {self._label_plus('MATH0', k)}")
            return
        if width == 2:
            if mode in ("abs", "absy"):
                self.emit(f"\tLDA {self._location_byte(loc, 0)[0]}")
                self.emit(f"\tLDX {self._location_byte(loc, 1)[0]}")
                return
            operand, at = self._location_byte(loc, 1)
            self.emit(f"\tLDA {operand}")
            self.emit("\tTAX")
            self.emit(f"\tLDA {self._location_byte(loc, 0, at)[0]}")
            return
        if mode == "ptr" and off == 0:
            self._emit_indirect_zero("LDA", name)
        else:
            self.emit(f"\tLDA {self._location_byte(loc, 0)[0]}")

    # Bytes first … first + count - 1 of a variable, an element, a field or data behind a pointer → A, A/X or MATH0.
    def _gen_memory_part(self, expr: Expr, first: int, count: int) -> None:
        """The others are not read.  Accesses through a volatile pointer are marked for the optimiser."""
        with self._marked(self._is_volatile_object(expr)):
            mode, name, off = self._gen_location(expr, first + count, x_free=count != 2)
            if mode in ("yind", "xind"):
                for _ in range(first):                  # Y holds the position of byte 0
                    self.emit("\tINY")
            else:
                off += first
            self._emit_location_load((mode, name, off), count)

    # Store a value into a location.
    def _emit_location_store(self, loc: tuple[str, str, int], width: int, src: list[str] | None) -> None:
        """src: byte operands of the value; None: it is in A (BYTE), A/X (WORD) or MATH0 (LONG)."""
        mode, name, off = loc
        if src is None and width == 4:
            src = [self._label_plus("MATH0", k) for k in range(4)]
        if width == 1 and mode == "ptr" and off == 0:
            if src is not None:
                self.emit(f"\tLDA {src[0]}")
            self._emit_indirect_zero("STA", name)
            return
        if src is None:
            operand, at = self._location_byte(loc, 0)
            self.emit(f"\tSTA {operand}")
            if width == 2 and mode == "abs":
                self.emit(f"\tSTX {self._location_byte(loc, 1)[0]}")
            elif width == 2:
                operand, _ = self._location_byte(loc, 1, at)
                self.emit("\tTXA")
                self.emit(f"\tSTA {operand}")
            return
        last: str | None = None
        at = None
        for k, op in enumerate(src):
            if op == "#$00" and mode in ("abs", "absx") and self.is_65c02:
                self.emit(f"\tSTZ {self._location_byte(loc, k)[0]}")
                continue
            if op != last:
                self.emit(f"\tLDA {op}")
                last = op
            operand, at = self._location_byte(loc, k, at)
            self.emit(f"\tSTA {operand}")

    # Address of an object → A/X.
    def _gen_address_value(self, expr: Expr) -> None:
        """@expr, and the value of an array field, a row of a multi-dimensional array or a struct."""
        self._gen_address_ax(self._analyse_location(expr))

    # An address that is taken apart → A/X.
    def _gen_address_ax(self, where: Location) -> None:
        """A pointer of a loop can hold it, or a part of it, already."""
        found = self.loops.location(where, 0)
        if found is None:
            self._gen_address(where)
            return
        _mode, name, off = found
        self.emit(f"\tLDA {name}")
        self.emit(f"\tLDX {name}+1")
        self._emit_add_const_ax(off)

    # Store a value of `width` bytes into a variable, an element, a field or pointed-to data.
    def _gen_memory_store(self, target: Expr, value: Expr, width: int) -> None:
        """It is evaluated first unless it can be copied byte by byte."""
        src: list[str] | None = self._byte_source_operands(value, width, target)
        if src is None:
            self.gen_value(value, width)
        self._store_at(lambda: self._gen_location(target, width, x_free=width != 2), width, src)

    # Store a value at the location returned by gen_location().
    def _store_at(self, gen_location: Callable[[], tuple[str, str, int]], width: int, src: list[str] | None) -> None:
        """src: operands of the value; None: it is in A, A/X or MATH0.  While the address is computed, a BYTE waits on
        the stack, a WORD in TMP2 and a LONG in MATH0, or also on the stack when the address code uses that place."""
        if src is not None:
            self._emit_location_store(gen_location(), width, src)
            return
        start: int = len(self.code)
        loc = gen_location()
        address_code: list[str] = self.code[start:]
        instructions: list[str] = [ln.partition(";")[0].strip() for ln in address_code]
        instructions = [ln for ln in instructions if ln]
        if all(ln.startswith(("LDY", "INY", "DEY", "LDX", "INX", "DEX")) for ln in instructions):     # (X only when the value needs A alone)
            self._emit_location_store(loc, width, None)
            return
        place: str = "__TMP2" if width == 2 else "__MATH0"
        on_stack: bool = width == 1 or any(ln.startswith("JSR") or place in ln for ln in instructions)
        del self.code[start:]
        if on_stack:
            for k in range(width):
                if width == 4:
                    self.emit(f"\tLDA {self._label_plus('MATH0', k)}")
                elif k:
                    self.emit("\tTXA")
                self.emit("\tPHA")
        elif width == 2:
            self.emit("\tSTA TMP2")
            self.emit("\tSTX TMP2+1")
        self._move_cached_positions(start, len(self.code) - start)
        self.code.extend(address_code)
        if not on_stack:
            self._emit_location_store(loc, width, ["TMP2", "TMP2+1"] if width == 2 else None)
            return
        if width == 1:
            self.emit("\tPLA")
            self._emit_location_store(loc, 1, None)
            return
        at: int | None = None
        for k in reversed(range(width)):        # the highest byte is on top of the stack
            operand, at = self._location_byte(loc, k, at)
            self.emit("\tPLA")
            self.emit(f"\tSTA {operand}")

    # Code behind position `pos` was moved: the places where values got into a register move with it.
    def _move_cached_positions(self, pos: int, by: int) -> None:
        """See _index_reg_holds()."""
        for reg, (key, at, line) in self._idx_reg_cache.items():
            if at > pos:
                self._idx_reg_cache[reg] = (key, at + by, line)

    # A/X += constant (16-bit).
    def _emit_add_const_ax(self, offset: int) -> None:
        """A small negative number is subtracted: its high byte is 0."""
        pages: int = signed(offset, 2) >> 8
        if not offset & 0xFF and abs(pages) <= 6:                   # (7: TAY / TXA / CLC / ADC / TAX / TYA is shorter)
            for _ in range(abs(pages)):
                self.emit("\tINX" if pages > 0 else "\tDEX")
        else:
            op, n = (BinOp.SUB, 0x10000 - offset) if offset > 0xFF00 else (BinOp.ADD, offset)
            self._emit_alu_ax(op, [f"#${n & 0xFF:02X}", f"#${n >> 8:02X}"], True)

    # ---- Arithmetic ------------------------------------------------------------------------

    # The two operands of an operation: one of them → A (/X), the other one stays in memory or waits in a temporary.
    def _gen_operands(self, left: Expr, right: Expr, left_width: int, right_width: int,
                      whole: bool = True) -> tuple[bool, list[str]]:
        """True and the bytes of the right value when the left one is in A (/X), else False and the bytes of the left one.
        whole: every byte of the one in memory is used."""
        stays = self._late_operand(right, right_width, whole)
        if stays is not None:
            self.gen_value(left, left_width)
            return True, self._placed_operand(stays)
        stays = self._late_operand(left, left_width, whole)
        if stays is not None and self._can_read_late(left, right):
            self.gen_value(right, right_width)
            return False, self._placed_operand(stays)
        self.gen_value(left, left_width)
        if self._gen_with_saved_left(left_width, lambda: self.gen_value(right, right_width), right_width):
            return False, ["TMP1", "TMP1+1"]
        return True, ["TMP0", "TMP0+1"]

    # True for a volatile variable, a port, a variable at a fixed address and data behind a volatile pointer.
    def _is_volatile_object(self, expr: Expr | str) -> bool:
        """`volatile byte ^p`: p^, p^.f, p[i], (p + n)^ and, for an array of pointers, pa[i]^.  Behind any pointer: a port.  False for a value
        that is computed and for the label of constant data."""
        if isinstance(expr, str):
            return False
        label, pointer, _off, _terms = self._analyse_location(expr)
        place: Expr = expr
        while isinstance(place, (FieldAccess, SubscriptExpr)):
            place = place.object if isinstance(place, FieldAccess) else place.array
        return (label in self.volatile_labels or self.tc_check(place).sem_type.has_port
                or isinstance(pointer, (Identifier, FieldAccess, SubscriptExpr, DerefExpr)) and self._is_volatile_object(pointer))

    # Operand strings (low byte first) of a value for ADC, SBC, AND, CMP …, or None.
    def _direct_operand(self, expr: Expr, width: int, whole: bool = True) -> list[str] | None:
        """None when the value has to be computed or needs an index register; also for a volatile value unless every byte is used (whole)."""
        found = self._wide_operand_bytes(expr, width, allow_volatile=whole)
        return found[0] if found is not None and found[1] is None else None

    # The same for a value that is used when A (/X) holds another one.
    def _late_operand(self, expr: Expr, width: int, whole: bool) -> ByteOperands | None:
        """Also a byte with an index that goes into Y without A; an operation with 16 bits needs Y."""
        found = self._wide_operand_bytes(expr, width, allow_volatile=whole)
        return found if found is None or found[1] is None or width == 1 and self._stepped_index(*found[1]) is not None else None

    # Its operands with the index register, which is loaded here.
    def _placed_operand(self, operand: ByteOperands) -> list[str]:
        """A is kept."""
        if operand[1] is not None:
            self._emit_index_to_reg(*operand[1], "Y")
        return [o.replace("{R}", "Y") for o in operand[0]]

    # True when `expr` (a directly addressable left operand) may be read after `right` is evaluated.
    def _can_read_late(self, expr: Expr, right: Expr) -> bool:
        """Only a routine that `right` calls can change it: a constant and a static object that the
        routine does not write are out of its reach."""
        if not self._expr_has_calls(right) or self._try_eval_const(expr) is not None:
            return True
        expr = self._part_of(expr)[0]
        name: str | None = root_name(expr)
        label, _pointer, _off, terms = self._analyse_location(expr)
        if name is None or terms or label in self.volatile_labels:
            return False
        return not self.writes.may_write(name, self.current_symtab.lookup(name), [ReturnStmt(right)])

    # A (/X) = A (/X) op operand, inline.
    def _emit_alu_ax(self, op: BinOp, ops: list[str], wide: bool, dest: str | None = None) -> None:
        """ops = (low, high) operand strings.  Y is clobbered when the high byte is computed.  dest: a WORD in memory
        that gets the result of a sum instead of A/X."""
        carry, alu = self._WIDE_ALU[op]
        hi: str = ops[1] if wide else ""
        if carry and dest is None and ops[0] == "#$00" and hi in ("", "#$00"):
            return
        if carry and ops[0] == "#$00":                  # whole pages
            self.emit(f"\tSTA {dest}" if dest is not None else "\tTAY")
            self.emit("\tTXA")
            self.emit(f"\t{carry}")
            self.emit(f"\t{alu} {hi}")
            self.emit(f"\tSTA {dest}+1" if dest is not None else "\tTAX")
            if dest is None:
                self.emit("\tTYA")
            return
        neutral, all_bits = ("#$FF", "#$00") if op == BinOp.BAND else ("#$00", "#$FF" if op == BinOp.BOR else None)
        if carry:
            self.emit(f"\t{carry}")
        if ops[0] != neutral:
            self.emit(f"\t{alu} {ops[0]}")
        if not wide:
            return
        if carry and hi == "#$00" and dest is None:     # only the carry / borrow reaches the high byte
            skip: str = self.new_label("NO_CARRY")
            self.emit(f"\t{'BCC' if op == BinOp.ADD else 'BCS'} {skip}")
            self.emit("\tINX" if op == BinOp.ADD else "\tDEX")
            self.emit(f"{skip}:")
        elif hi == all_bits:                            # w & $FF, w | $FF00
            self.emit(f"\tLDX {hi}")
        elif carry or hi != neutral:
            self.emit(f"\tSTA {dest}" if dest is not None else "\tTAY")
            self.emit("\tTXA")
            self.emit(f"\t{alu} {hi}")
            if dest is not None:
                self.emit(f"\tSTA {dest}+1")
                return
            self.emit("\tTAX")
            self.emit("\tTYA")

    # A (/X) = operand - A (/X), inline.
    def _emit_reversed_subtraction(self, ops: list[str], wide: bool) -> None:
        """operand + ~A/X + 1: no temporary is needed."""
        self.emit("\tEOR #$FF")
        self.emit("\tSEC")
        self.emit(f"\tADC {ops[0]}")
        if wide:
            self.emit("\tTAY")
            self.emit("\tTXA")
            self.emit("\tEOR #$FF")
            self.emit(f"\tADC {ops[1]}")
            self.emit("\tTAX")
            self.emit("\tTYA")

    # Keep A (/X) while gen_right() runs, in TMP1 or on the stack; returns True for TMP1.
    def _gen_with_saved_left(self, left_width: int, gen_right: Callable[[], None], right_width: int) -> bool:
        """TMP1 is used only if the code of the right operand neither mentions it nor calls
        anything.  After the stack variant the right value is in TMP0 and the left one is
        back in A/X; after the TMP1 variant the right value is in A/X."""
        wide: bool = left_width == 2
        mark: int = len(self.code)
        stack: list[str] = ["\tPHA"]
        if wide:
            stack += ["\tPHX"] if self.is_65c02 else ["\tTXA", "\tPHA"]
        for line in stack:
            self.emit(line)
        gen_right()
        tmp1: str = "__TMP1"
        if not any(tmp1 in line or line.lstrip().startswith("JSR") for line in self.code[mark:]):
            # replaced in place: positions remembered by the index-register cache stay valid
            self.code[mark] = f"\tSTA {tmp1}"
            if wide:
                self.code[mark + 1] = f"\tSTX {tmp1}+1"
                if not self.is_65c02:
                    del self.code[mark + 2]
                    self._move_cached_positions(mark, -1)
            return True
        self.emit("\tSTA TMP0")
        if right_width == 2:
            self.emit("\tSTX TMP0+1")
        if wide:
            if self.is_65c02:
                self.emit("\tPLX")
            else:
                self.emit("\tPLA")
                self.emit("\tTAX")
        self.emit("\tPLA")
        return False

    # left + right, -, &, | or ^ in 8 or 16 bits → A or A/X.
    def _gen_alu(self, op: BinOp, left: Expr, right: Expr, width: int) -> None:
        """The simpler operand is better on the right side: with one byte only the carry goes into the high byte."""
        if op != BinOp.SUB and width == 2:
            simple = [3 if ops is None else 1 if ops[1] == "#$00" else 2 if ops[1][0] == "#" else 3
                      for ops in (self._direct_operand(left, 2), self._direct_operand(right, 2))]
            if simple[0] < simple[1] and self._can_read_late(left, right):
                left, right = right, left
        left_in_a, ops = self._gen_operands(left, right, width, width)
        if left_in_a or op != BinOp.SUB:
            self._emit_alu_ax(op, ops, width == 2)
        else:
            self._emit_reversed_subtraction(ops, width == 2)

    # p + n, p - n (n counts elements) and p - q (the distance in elements) → A/X.
    def _gen_pointer_arithmetic(self, expr: BinaryExpr) -> None:
        """EXPR-25: always 16 bits."""
        left_t, right_t = self.tc_check(expr.left).sem_type, self.tc_check(expr.right).sem_type
        if left_t.is_pointer and right_t.is_pointer:
            self._gen_alu(BinOp.SUB, expr.left, expr.right, 2)
            self._emit_word_div_const(left_t.pointee_size)
            return
        where: Location = self._analyse_pointer(expr)
        if where[1] is expr:                            # p - i
            self._gen_alu(BinOp.SUB, expr.left, self._scaled(expr.right, left_t.pointee_size), 2)
        else:
            self._gen_address_ax(where)

    # Width (1, 2, 4) that the count of a shift needs; width: of the evaluation.
    def _shift_count_width(self, count: Expr, width: int) -> int:
        """A count of 256 must not become 0.  1 when no bit can be above the low byte.  The sum or the difference of two BYTE
        values has bits in the bytes 2 and 3 only when it has some in byte 1."""
        t: SemType = self.tc_check(count).sem_type
        if self._expr_may_overflow(count):
            wide = max(t.width, width)
            count = cast(BinaryExpr, count)                         # (or -x, ~x)
            bytes_only = count.op in (BinOp.ADD, BinOp.SUB) and self._operand_width(count.left, wide) == self._operand_width(count.right, wide) == 1
            return min(wide, 2) if bytes_only else wide
        if isinstance(count, BinaryExpr) and count.op in (BinOp.BAND, BinOp.MOD):
            limits = (self._try_eval_const(e) for e in (count.left, count.right))           # (not less than the result)
            if any(n is not None and not n & ~0xFF for n in limits):
                return 1
        return t.width

    # Count of a shift in A.
    def _gen_shift_count(self, count: Expr, width: int) -> None:
        """Every count above 255 becomes 32: nothing is left of any value.  width: of the evaluation."""
        size: int = self._shift_count_width(count, width)
        self.gen_value(count, size)
        if size == 1:
            return
        done: str = self.new_label("shift_count")
        if size == 2:
            self.emit("\tCPX #$00")
            self.emit(f"\tBEQ {done}")
            self.emit("\tLDA #$20")
        else:
            small: str = self.new_label("shift_count")
            self.emit("\tLDA MATH0+1")
            self.emit("\tORA MATH0+2")
            self.emit("\tORA MATH0+3")
            self.emit(f"\tBEQ {small}")
            self.emit("\tLDA #$20")
            self.emit(f"\tBNE {done}")
            self.emit(f"{small}:")
            self.emit("\tLDA MATH0")
        self.emit(f"{done}:")

    # value << count or value >> count in 8 or 16 bits → A or A/X.
    def _gen_shift(self, left: bool, value: Expr, count: Expr, width: int) -> int:
        """The number of its bytes.  A count that is not constant is taken from Y."""
        n: int | None = self._try_eval_const(count)
        if n is not None:
            self.gen_value(value, width)
            return self._emit_const_shift(left, n, width == 2)
        wide: bool = width == 2
        direct: list[str] | None = self._direct_operand(count, 1) if self._shift_count_width(count, width) == 1 else None
        self.gen_value(value, width)
        if direct is not None:
            self.emit(f"\tLDY {direct[0]}")
        elif self._gen_with_saved_left(width, lambda: self._gen_shift_count(count, width), 1):
            self.emit("\tTAY")
            self.emit("\tLDA TMP1")
            if wide:
                self.emit("\tLDX TMP1+1")
            self.emit("\tCPY #$00")
        else:
            self.emit("\tLDY TMP0")
        loop, done = self.new_label("SHIFT_LOOP"), self.new_label("SHIFT_END")
        self.emit(f"\tBEQ {done}")
        if wide:
            self.emit("\tSTX TMP0")
        self.emit(f"{loop}:")
        for line in ("ASL A", "ROL TMP0") if left and wide else ("LSR TMP0", "ROR A") if wide else ("ASL A" if left else "LSR A",):
            self.emit(f"\t{line}")
        self.emit("\tDEY")
        self.emit(f"\tBNE {loop}")
        if wide:
            self.emit("\tLDX TMP0")
        self.emit(f"{done}:")
        return width

    # A (/X) << count or >> count.
    def _emit_const_shift(self, left: bool, count: int, wide: bool) -> int:
        """The number of bytes of the result.  x << n is x * 2^n.  X >> n: the high byte is shifted in TMP0, its bits enter A from the left."""
        if left and wide:
            self._gen_word_multiply(1 << count & 0xFFFF, word_index=True)
        elif left:
            self._gen_byte_multiply(1 << count)
        elif wide and count < 8:
            self.emit("\tSTX TMP0")
            for _ in range(count):
                self.emit("\tLSR TMP0")
                self.emit("\tROR A")
            self.emit("\tLDX TMP0")
        else:
            if wide:                        # the high byte moves to the low one
                self.emit("\tTXA")
                count -= 8
            for _ in range(count if count < 8 else 0):
                self.emit("\tLSR A")
            if count >= 8:
                self.emit("\tLDA #$00")
            return 1
        return 2 if wide else 1

    # A part like 5 / -3 whose value depends on the width of the expression around it (CONST-13): the value when it is constant.
    def _constant_part(self, expr: Expr, width: int) -> Expr:
        """width: in which it would be computed at run time.  A division by 0 is no error in a part: it stays in the program."""
        if not isinstance(expr, (BinaryExpr, UnaryExpr)):
            return expr
        try:
            return const_literal(expr, self.current_symtab, width)
        except SemanticError:
            return expr

    # + - * / % & | ^ << >>; returns the number of bytes of the result, see _gen_value().
    def _gen_binary(self, expr: BinaryExpr, width: int, dest: list[str] | None = None) -> int:
        """The low `width` bytes of it are wanted.  dest: see _gen_long_in_place()."""
        waiting: int = self._waiting_values(expr)
        if waiting > self._MAX_WAITING:                     # (the CPU stack has 256 bytes for everything)
            self._raise_error(f"Expression too complex: {waiting} values wait for the right operand at the same time, "
                              f"the limit is {self._MAX_WAITING}. Store a part of it in a variable.")
        expr = self.constant_factor_right(expr)
        op, left, right = expr.op, expr.left, expr.right
        if any(self.tc_check(e).sem_type.is_pointer for e in (left, right)):
            self._gen_pointer_arithmetic(expr)
            return 2
        n: int | None = self._try_eval_const(right) if op == BinOp.RSHIFT else None
        if n is not None:                                       # l >> 20: (l >> 16) >> 4, when l >> 16 are bytes in memory
            moved = replace(expr, right=IntLiteral(n & ~7))
            if self._wide_operand_bytes(moved, 4) is not None:
                left, right = moved, IntLiteral(n & 7)
                expr = replace(expr, left=left, right=right)
        size: int = self._computed_width(expr, width)
        known: Expr = self._constant_part(expr, size)
        if isinstance(known, IntLiteral):
            self._gen_const_value(known.value, size)
            return size
        left = self._constant_part(left, size)
        if op not in (BinOp.LSHIFT, BinOp.RSHIFT):          # (a count has a width of its own)
            right = self._constant_part(right, size)
        if op in (BinOp.MUL, BinOp.DIV, BinOp.MOD):
            widths: list[int] = [self._operand_width(e, size) for e in (left, right)]
            if max(widths) == 1:
                size = min(size, 2)                         # 255 * 255 has 16 bits
            if op == BinOp.MUL and size < 4 and self._gen_mul_const(left, right, widths[0], size):
                return size
            if max(widths) < 4:
                return self._gen_mul_div_16(op, left, right, widths[0], widths[1], width)
        if size == 4:
            self._gen_long(replace(expr, left=left, right=right), dest)
        elif op in (BinOp.LSHIFT, BinOp.RSHIFT):
            return self._gen_shift(op == BinOp.LSHIFT, left, right, size)
        else:
            self._gen_alu(op, left, right, size)
        return size

    # BYTE/WORD * small constant: shifts and additions.
    def _gen_mul_const(self, left: Expr, right: Expr, left_width: int, width: int) -> bool:
        """Result in A (/X); False when the right operand is not a suitable constant."""
        n: int | None = self._try_eval_const(right)
        if n is None:
            return False
        n &= (1 << 8 * width) - 1
        negative: int = -n & (1 << 8 * width) - 1
        if (negative < n and len(self._multiply_steps(negative)) + 2 < len(self._multiply_steps(n))
                and self._multiplies_inline(negative, width == 2, left_width == 2)):                        # x * 253: 0 - x * 3
            product: Expr = left if negative == 1 else BinaryExpr(left, BinOp.MUL, IntLiteral(negative))
            self._gen_alu(BinOp.SUB, IntLiteral(0), product, width)
            return True
        if not self._multiplies_inline(n, width == 2, left_width == 2):
            return False
        self.gen_value(left, left_width)
        if width == 2:
            self._gen_word_multiply(n, word_index=left_width == 2)
        else:
            self._gen_byte_multiply(n)
        return True

    # Divide the WORD in A/X by a constant with its sign (result in A/X): shifts for powers of two, else DIV16_8.
    def _emit_word_div_const(self, n: int) -> None:
        """Used for pointer differences (distance in elements): as in C, a negative distance stays negative, @wa[2] - @wa[5] is -3."""
        if n <= 1:
            return
        if n.bit_count() == 1:
            self.emit("\tSTA TMP3")
            self.emit("\tSTX TMP3+1")
            for _ in range(n.bit_length() - 1):
                self.emit("\tLDA TMP3+1")
                self.emit("\tCMP #$80")                 # the sign into the carry
                self.emit("\tROR TMP3+1")
                self.emit("\tROR TMP3")
            self.emit("\tLDA TMP3")
            self.emit("\tLDX TMP3+1")
            return
        positive, done = self.new_label("positive"), self.new_label("divided")

        def negate(target: str) -> None:
            """The word in memory."""
            self.emit("\tSEC")
            for k in range(2):
                self.emit("\tLDA #$00")
                self.emit(f"\tSBC {self._label_plus(target, k)}")
                self.emit(f"\tSTA {self._label_plus(target, k)}")

        def divide() -> None:
            """MATH0 / n → A/X."""
            self.emit(f"\tLDA #${n:02X}")                  # (a struct has at most 255 bytes)
            self._call_runtime("DIV16_8_A")

        self.emit("\tSTA MATH0")
        self.emit("\tSTX MATH0+1")
        self.emit("\tTXA")
        self.emit(f"\tBPL {positive}")
        negate("MATH0")                                 # -(-x / n)
        divide()
        self.emit("\tSTA TMP3")
        self.emit("\tSTX TMP3+1")
        negate("TMP3")
        self.emit("\tLDA TMP3")
        self.emit("\tLDX TMP3+1")
        self.emit(f"\tJMP {done}")
        self.emit(f"{positive}:")
        divide()
        self.emit(f"{done}:")

    # Keeps a value (A, A/X or MATH0) while gen_other() runs, which puts its own one into memory or Y; returns the 4 bytes of the first one.
    def _gen_beside_long(self, width: int, calls: bool, gen_other: Callable[[], None], popped: str = "MATH0") -> list[str]:
        """It waits in MATH0 when the other code does not use it, else in MATH_STACK.  That has fixed offsets, so a called function would
        overwrite it: beside a call it waits on the CPU stack and comes back to `popped`."""
        if calls:
            self._push_value(width)
            gen_other()
            self._pop_to_label(popped, width)
            return self._math_bytes(popped, width)
        place: str = self._label_plus("MATH_STACK", self._ms_top)       # (the program gets as many bytes as its code uses: _math_stack_size())
        if self._ms_top + 4 > TEMPS["MATH_STACK"]:
            self._raise_error(f"Math stack overflow: requires more than {TEMPS['MATH_STACK'] // 4} slots. Simplify the expression.")
        self._ms_top += 4
        start: int = len(self.code)
        self._store_result(place, width)
        mark: int = len(self.code)
        gen_other()
        self._ms_top -= 4
        if any("__MATH0" in line for line in self.code[mark:]):          # (the routines that use it have an operand there)
            return self._math_bytes(place, width)
        end: int = len(self.code)
        self._store_result("MATH0", width)
        self.code[start:mark], self.code[end:] = self.code[end:], []
        self._move_cached_positions(mark, len(self.code) - end)
        return self._math_bytes("MATH0", width)

    # * / % of operands up to 16 bits with a routine: left in MATH0, right in A (/X).
    def _gen_mul_div_16(self, op: BinOp, left: Expr, right: Expr, lw: int, rw: int, width: int) -> int:
        """lw, rw: bytes of the operands, width: wanted ones of the result, which is in A/X, or in MATH0 when there are 4 (their number is
        returned).  The wider factor of a product goes to MATH0 (16 x 8 routine)."""
        if op != BinOp.MUL:
            lw = max(lw, rw)                            # (there is no routine for 8 / 16 bits)
        left_in_a, ops = self._gen_operands(left, right, lw, rw)
        in_a, in_memory = (lw, rw) if left_in_a else (rw, lw)
        if (in_a >= in_memory) if op == BinOp.MUL else left_in_a:
            self._store_result("MATH0", in_a)
            self.emit(f"\tLDA {ops[0]}")
            if in_memory == 2:
                self.emit(f"\tLDX {ops[1]}")
        elif in_a == 1:
            for k in range(in_memory):
                self.emit(f"\tLDX {ops[k]}")
                self.emit(f"\tSTX {self._label_plus('MATH0', k)}")
        else:
            self.emit("\tTAY")
            for k in range(in_memory):
                self.emit(f"\tLDA {ops[k]}")
                self.emit(f"\tSTA {self._label_plus('MATH0', k)}")
            self.emit("\tTYA")
        if op == BinOp.MUL:
            routine: str = ("MUL8_A" if max(lw, rw) == 1 else
                            "MUL16_8_A" if min(lw, rw) == 1 and width < 4 else "MUL16_AX")
            if routine == "MUL16_AX" and min(lw, rw) == 1:
                self.emit("\tLDX #$00")        # MUL16_8 has only 16 valid bits
        else:
            name: str = "DIV" if op == BinOp.DIV else "MOD"
            routine = f"{name}{8 * lw if lw == rw else f'{8 * lw}_{8 * rw}'}_{'A' if rw == 1 else 'AX'}"
        self._call_runtime(routine)
        if width < 4:
            return 2
        valid: int = RESULT_BYTES[routine]
        self._store_const(f"MATH0+{valid}", 0, 4 - valid)
        return width

    # An operation with 32 bits → MATH0.
    def _gen_long(self, expr: BinaryExpr, dest: list[str] | None) -> None:
        """The operands of + - & | ^ are used where they are, the routines have them in MATH0 and MATH1.  dest: of + - & | ^, else MATH0.
        A constant can decide a byte of & and | alone: then a volatile operand is read before (VOL-1)."""
        expr = self._power_of_two_as_shift(expr)
        op, left, right = expr.op, expr.left, expr.right
        if op in (BinOp.LSHIFT, BinOp.RSHIFT):
            self._gen_long_shift(op == BinOp.LSHIFT, left, right)
            return
        if (op not in (BinOp.SUB, BinOp.DIV, BinOp.MOD) and self._direct_operand(left, 4) and not self._direct_operand(right, 4)
                and self._can_read_late(left, right)):
            left, right = right, left
        in_order: bool = op in (BinOp.DIV, BinOp.MOD)
        l_ops, r_ops = self._gen_long_operands(left, right, op not in (BinOp.BAND, BinOp.BOR), right_to="MATH1" if in_order else "MATH0")
        math0: list[str] = self._math_bytes("MATH0")
        # (the value that was computed last comes first: it can still be in A; for the routine it is in its place)
        if r_ops == math0 and op == BinOp.MUL or r_ops[0] in ("MATH0", "MATH1") and op in self._WIDE_ALU and op != BinOp.SUB:
            l_ops, r_ops = r_ops, l_ops
        if op in self._WIDE_ALU:
            self._emit_alu_bytes(op, l_ops, r_ops, dest or math0)
            return
        for source, dest in ((r_ops, self._math_bytes("MATH1")), (l_ops, math0)):
            self._move_bytes(source, dest)
        self._call_runtime({BinOp.MUL: "MUL32", BinOp.DIV: "DIV32", BinOp.MOD: "MOD32"}[op])

    # LONG variable = a + b, also with - & | ^, when an operand has to be computed: the bytes of the result are stored where they belong.
    def _gen_long_in_place(self, lhs: Expr, rhs: Expr) -> bool:
        """False when nothing was emitted: another operator, a result with fewer bytes, a target that is volatile or needs an address, or
        a target that shares bytes with an operand (the fields of a union)."""
        if (not isinstance(rhs, BinaryExpr) or rhs.op not in self._WIDE_ALU or self._computed_width(rhs, 4) < 4
                or any(self.tc_check(e).sem_type.is_pointer for e in (rhs.left, rhs.right))):
            return False
        found = self._wide_operand_bytes(lhs, 4)
        if found is None or found[1] is not None or any(self._may_overlap(lhs, e, 4) for e in (rhs.left, rhs.right)):
            return False
        self._gen_binary(rhs, 4, found[0])
        return True

    # The bytes of MATH0, MATH1 or a place in MATH_STACK.
    def _math_bytes(self, name: str, width: int = 4) -> list[str]:
        """The low byte first; a value with fewer bytes is zero-extended."""
        return [self._label_plus(name, k) if k < width else "#$00" for k in range(4)]

    # Copies the bytes that are not in their place yet.
    def _move_bytes(self, source: list[str], dest: list[str]) -> None:
        """Uses A."""
        missing = [(s, d) for s, d in zip(source, dest) if s != d]
        if missing:
            self._store_operand(([s for s, _ in missing], None), ([d for _, d in missing], None))

    # Two operands with 32 bits → their bytes in memory.
    def _gen_long_operands(self, left: Expr, right: Expr, allow_volatile: bool, right_to: str = "MATH0") -> tuple[list[str], list[str]]:
        """An operand in memory stays there; the index of the right one is loaded into Y when the left value is ready.  right_to: where a
        right value with 4 bytes has to be that was computed; a shorter one is in MATH1."""
        lw, rw = self._operand_width(left, 4), self._operand_width(right, 4)
        found = self._wide_operand_bytes(left, 4, allow_volatile)
        stays: list[str] | None = found[0] if found is not None and found[1] is None and self._can_read_late(left, right) else None
        found = self._wide_operand_bytes(right, 4, allow_volatile)
        if found is not None and (found[1] is None or self._is_plain_index_expr(found[1][0])):
            if stays is None:
                self.gen_value(left, lw)
                self._store_result("MATH0", lw)
            return stays or self._math_bytes("MATH0", lw), self._placed_operand(found)
        place: str = right_to if rw == 4 else "MATH1"

        def gen_right() -> None:
            """The right value, in its place."""
            self.gen_value(right, rw)
            self._store_result(place, rw)

        if stays is not None:                           # l - x * 3, 5 - x * 3
            gen_right()
            return stays, self._math_bytes(place, rw)
        self.gen_value(left, lw)
        waiting = self._gen_beside_long(lw, self._expr_has_calls(right), gen_right, "MATH0" if place == "MATH1" else "MATH1")
        return waiting, self._math_bytes(place, rw)

    # value << count or value >> count in 32 bits → MATH0.
    def _gen_long_shift(self, left: bool, value: Expr, count: Expr) -> None:
        """A constant count: whole bytes are moved.  The routine takes the count from Y."""
        routine: str = "LSHIFT32" if left else "RSHIFT32"
        math0: list[str] = self._math_bytes("MATH0")
        n: int | None = self._try_eval_const(count)
        if n is not None:                               # (0 to 32)
            self.gen_value(value, 4)
            inline: bool = self._can_shift_bytes(math0, math0, n, left, 2)
            self._emit_shifted_bytes(math0, math0, n if inline else n & ~7, left)
            if not inline:
                self.emit(f"\tLDY #${n & 7:02X}")
                self._call_runtime(routine)
            return
        direct: list[str] | None = self._direct_operand(count, 1) if self._shift_count_width(count, 4) == 1 else None
        if direct is not None:
            self.gen_value(value, 4)
            self.emit(f"\tLDY {direct[0]}")
        else:
            def gen_count() -> None:
                """The count → Y."""
                self._gen_shift_count(count, 4)
                self.emit("\tTAY")

            width: int = self._operand_width(value, 4)
            self.gen_value(value, width)
            self._move_bytes(self._gen_beside_long(width, self._expr_has_calls(count), gen_count), math0)
        self._call_runtime(routine)

    # ~x; returns the number of bytes, see _gen_value().  (-x: algebra.py makes 0 - x of it.)
    def _gen_complement(self, expr: UnaryExpr, width: int) -> int:
        """The low `width` bytes are wanted."""
        size: int = self._computed_width(expr, width)
        self.gen_value(expr.expr, size)
        if size == 4:
            for byte in self._math_bytes("MATH0"):
                self.emit(f"\tLDA {byte}")
                self.emit("\tEOR #$FF")
                self.emit(f"\tSTA {byte}")
        else:
            self._emit_alu_ax(BinOp.BXOR, ["#$FF", "#$FF"], size == 2)
        return size

    _MAX_WAITING: int = 16      # up to 4 bytes each

    # Number of values that wait at the same time while an expression is computed.
    def _waiting_values(self, expr: Expr) -> int:
        """A left operand waits (in TMP1 or on the CPU stack) while the right one is computed: a + b + c needs
        none, a - (b - (c - d)) two.  A constant never waits."""
        if isinstance(expr, UnaryExpr):
            return self._waiting_values(expr.expr)
        if not isinstance(expr, BinaryExpr):
            return 0
        right: int = self._waiting_values(expr.right)
        if isinstance(expr.right, (BinaryExpr, UnaryExpr)) and not isinstance(expr.left, IntLiteral):
            right += 1
        return max(self._waiting_values(expr.left), right)

    # Address of a PEEK / POKE that is taken apart.
    def analyse_address(self, addr: Expr) -> Location:
        """As in p^ and (p + i)^; a sum of numbers: a constant that is no offset for (p),Y is the place, else a WORD variable the pointer,
        the rest is added.  Anything else is one term."""
        where: Location = self._analyse_pointer(addr)
        if where[1] is not addr:
            return where
        rest, n = self.split_index(addr)
        terms: list[tuple[Expr, int]] = []
        waiting: list[Expr] = [rest]
        while waiting:
            part = waiting.pop()
            if isinstance(part, BinaryExpr) and part.op == BinOp.ADD:
                waiting += [part.right, part.left]
            else:
                terms.append(self._as_multiple(part))
        if n & 0xFF00:
            return f"${n & 0xFFFF:04X}", None, 0, terms
        for term in terms:
            if term[1] == 1 and self._is_word_variable(term[0]):
                terms.remove(term)
                return None, term[0], n, terms
        return None, None, n, [(rest, 1)]

    # x * n → (x, n), else (e, 1).
    def _as_multiple(self, e: Expr) -> tuple[Expr, int]:
        """The distance of an element with n bytes from the first one, up to 255."""
        if isinstance(e, BinaryExpr) and e.op in (BinOp.MUL, BinOp.LSHIFT):
            n: int | None = self._try_eval_const(self.constant_factor_right(e).right)
            if n is not None and 0 < (n if e.op == BinOp.MUL else 1 << min(n, 8)) < 256:
                return self.constant_factor_right(e).left, n if e.op == BinOp.MUL else 1 << n
        return e, 1

    # True for the name of a scalar WORD variable.
    def _is_word_variable(self, expr: Expr) -> bool:
        """The names of scalar constants are numbers already, see folded()."""
        return isinstance(expr, Identifier) and self.current_symtab.lookup(expr.name).type.width == 2

    # Location addressed by PEEK / POKE (see _gen_location).
    def _gen_raw_location(self, addr: Expr) -> tuple[str, str, int]:
        """What is not taken apart is computed into TMP0."""
        where: Location = self.analyse_address(self.folded(addr))
        label, pointer, off, terms = where
        if label is not None:
            self.peeked_labels.add(label)
        found = self.loops.location(where, 1)
        if found is not None:
            return found
        return self._gen_location_at(where if label is not None or pointer is not None else (None, terms[0][0], off, []), 1)

    # PEEK(addr) with a computed address → A.
    def _gen_peek(self, addr: Expr) -> None:
        """Always performed: the address may belong to a hardware register."""
        loc = self._gen_raw_location(addr)
        with self._marked(True):
            self._emit_location_load(loc, 1)

    # POKE(addr, value) with a computed address.
    def _gen_poke(self, addr: Expr, value: Expr) -> None:
        """Always performed, like PEEK."""
        src: list[str] | None = self._byte_source_operands(value, 1, addr)
        if src is None:
            self.gen_value(value, 1)
        self._store_at(lambda: self._gen_raw_location(addr), 1, src)

    # LOW, HIGH, LOWW, HIGHW and PEEK (constants: _gen_value()); returns the number of bytes.
    def _gen_builtin(self, expr: CallExpr) -> int:
        """Only the bytes that are wanted are read (VOL-2)."""
        arg: Expr = expr.args[0]
        if expr.name == "PEEK":
            self._gen_peek(arg)
            return 1
        first, count = _PARTS[expr.name]
        own: int = self._width(arg)
        if first >= own:                                    # HIGH() of a BYTE
            if self._expr_has_calls(arg) or self._expr_reads_port(arg):
                self.gen_value(arg, own)
            self.emit("\tLDA #$00")
            return 1
        if first == 0:
            self.gen_value(arg, count, part=True)
        elif isinstance(arg, Identifier) or isinstance(arg, (SubscriptExpr, FieldAccess, DerefExpr)) and self.tc_check(arg).kind != ExprKind.ADDR:
            self._gen_memory_part(arg, first, count)
        else:
            self.gen_value(arg, own)
            if own == 2:
                self.emit("\tTXA")
            else:
                for register, byte in zip("AX"[:count], self._math_bytes("MATH0")[first:]):
                    self.emit(f"\tLD{register} {byte}")
        return count

    # Assignment statement (also used for compound assignments and initializers).
    def gen_assign(self, lhs: Expr, rhs: Expr) -> None:
        """The target can be the index variable of hidden pointers of a loop."""
        if isinstance(lhs, Identifier) and self.loops.gen_index_assign(lhs, rhs):
            return
        self._gen_assign(self.folded(lhs), rhs)

    # The assignment itself.
    def _gen_assign(self, lhs: Expr, rhs: Expr) -> None:
        """The forms that need no register for the value come first."""
        lhs_t: ExprType = self.tc_check(lhs)
        t: SemType = lhs_t.sem_type
        rhs = self.folded(rhs, t.width)
        if expr_key(lhs) == expr_key(rhs) and not self._expr_reads_port(lhs) and not self._expr_has_calls(lhs):
            return                          # l *= 1 (volatile: VOL-1, also ports and fixed addresses)
        if isinstance(rhs, StructLiteral):
            self._gen_literal_assign(lhs, rhs, t)
            return
        if isinstance(lhs, Identifier) and (sym := self.current_symtab.lookup(lhs.name)).is_array:
            self._gen_struct_copy(lhs, rhs, sym.size)       # (checked by sema_shared.check_array_assignment())
            return
        if t.is_struct_value:
            self._gen_struct_copy(lhs, rhs, t.width)
            return
        if isinstance(rhs, IntLiteral):
            label, _pointer, off, terms = self._analyse_location(lhs)
            if label is not None and not terms:
                self._store_const(self._label_plus(label, off), rhs.value, t.width)
                return
        if (self._gen_step_assign(lhs, t, rhs) or self._try_wide_assign(lhs, lhs_t, rhs)
                or t.is_long and self._gen_long_in_place(lhs, rhs)):
            return
        self._gen_memory_store(lhs, rhs, t.width)

    # Generate a SWITCH: selector evaluated once and kept in A (BYTE), A/X (WORD) or in
    # memory / MATH0 (LONG); case values compared as immediates, grouped by their high bytes.
    def _gen_switch(self, stmt) -> None:
        """Case values are distinct constants (checked by sema), so the order of the
        comparisons is free.  Each match is "CMP #v / BNE skip / JMP case / skip:" —
        branch inversion turns it into "CMP #v / BEQ case" when the case is in range."""
        symtab = self.current_symtab
        expr: Expr = self.folded(stmt.expr)
        sel_t: SemType = self.tc_check(stmt.expr).sem_type          # (of a named constant as declared, not by its value)
        width: int = sel_t.width

        end_label: str = self.new_label("endswitch")
        case_labels: list[str] = [self.new_label("case") for _ in stmt.cases]
        default_label: str | None = None
        values: list[tuple[int, str]] = []
        for case, lbl in zip(stmt.cases, case_labels):
            if case.is_default:
                default_label = lbl
            for label_expr in case.labels:
                values.append((case_label_value(label_expr, sel_t, symtab), lbl))

        def _match_chain(items: list[tuple[int, str]], miss: str | None, after: str | None = None,
                         movable: frozenset[str] = frozenset()) -> str | None:
            """A holds the low byte: CMP #lo / BNE skip / JMP case / skip: … [/ JMP miss].
            Without miss the code falls into the next group (its first test fails), which starts with the
            label `after`.  Many close values: a jump table.  movable: cases whose body can follow the chain;
            when the last test is one of them, its label is returned and the body must come next (no JMP)."""
            tests: list[tuple[int, int, str]] = self._case_ranges(items)
            if self._gen_jump_table(tests, cast(str, miss or after)):
                return None
            shift: int = 0                  # A = low byte - shift after the ranges
            carry: bool = False             # set: behind the test of a range (BCS)
            for n, (lo, count, lbl) in enumerate(tests):
                if count > 1 and lo != shift:
                    if not carry:
                        self.emit("\tSEC")
                    self.emit(f"\tSBC #${lo - shift & 0xFF:02X}")
                    shift = lo
                self.emit(f"\tCMP #${count if count > 1 else lo - shift & 0xFF:02X}")
                carry = count > 1
                if lbl in movable and n == len(tests) - 1:     # (only with a miss, see the BYTE selector)
                    # CMP / BEQ case / JMP miss / case: becomes CMP / BNE miss (branch inversion)
                    self.emit(f"\t{'BCC' if carry else 'BEQ'} {lbl}")
                    self.emit(f"\tJMP {miss}")
                    return lbl
                skip: str = self.new_label("switch_skip")
                self.emit(f"\t{'BCS' if carry else 'BNE'} {skip}")
                self.emit(f"\tJMP {lbl}")
                self.emit(f"{skip}:")
            if miss is not None:
                self.emit(f"\tJMP {miss}")
            return None

        nomatch: str = default_label if default_label is not None else end_label
        # groups of case values with the same upper bytes (value >> 8)
        groups: dict[int, list[tuple[int, str]]] = {}
        for v, lbl in values:
            groups.setdefault(v >> 8, []).append((v & 0xFF, lbl))

        moved: str | None = None            # the case behind the chain
        if width == 1:
            # BYTE: selector in A
            self.gen_value(expr, width)
            moved = _match_chain(values, nomatch, movable=self._movable_cases(stmt, case_labels))
        else:
            # LONG always, WORD when there is one group (no X load needed): compared where it is
            mem_ops = self._selector_in_place(expr, width) if width == 4 or len(groups) == 1 else None
            if width == 2 and mem_ops is None:
                # WORD / pointer: selector in A (low) / X (high); one CPX per distinct high byte
                self.gen_value(expr, width)
                for hi, items in groups.items():
                    nxt: str = self.new_label("switch_next")
                    self.emit(f"\tCPX #${hi:02X}")
                    self._emit_far_branch("BNE", nxt)
                    _match_chain(items, None, nxt)
                    self.emit(f"{nxt}:")
            else:
                # WORD / LONG in place (or MATH0 for a computed LONG evaluated once): per group the
                # upper bytes are tested, then the low byte is in A
                if mem_ops is None:
                    self.gen_value(expr, width)
                    mem_ops = ["MATH0", "MATH0+1", "MATH0+2", "MATH0+3"]
                for upper, items in groups.items():
                    nxt = self.new_label("switch_next")
                    for k in range(width - 1, 0, -1):
                        self.emit(f"\tLDA {mem_ops[k]}")
                        self.emit(f"\tCMP #${(upper >> (8 * (k - 1))) & 0xFF:02X}")
                        self._emit_far_branch("BNE", nxt)
                    self.emit(f"\tLDA {mem_ops[0]}")
                    _match_chain(items, None, nxt)
                    self.emit(f"{nxt}:")
            self.emit(f"\tJMP {nomatch}")

        self.exits.append((None, end_label))
        order = sorted(zip(stmt.cases, case_labels), key=lambda c: c[1] != moved)    # (a stable sort)
        for case, lbl in order:
            self.emit(f"{lbl}:")
            self.gen_body(case.body)
        self.emit(f"{end_label}:")
        self.exits.pop()

    # Operands of the bytes of a WORD / LONG selector of a SWITCH where it is (variable, element, constant), or None.
    def _selector_in_place(self, expr: Expr, width: int) -> list[str] | None:
        """The index register of an element is loaded here."""
        ops_spec = self._wide_operand_bytes(expr, width)
        if ops_spec is None:
            return None
        regs = self._setup_wide_indices([ops_spec[1]])
        return None if regs is None else [o.replace("{R}", regs[0]) for o in ops_spec[0]]

    # A conditional branch to a label whose distance is not known: Bxx → B~xx near / JMP label / near:.
    def _emit_far_branch(self, branch: str, label: str) -> None:
        """Branch inversion makes it one branch again when the label is near."""
        near: str = self.new_label("near")
        self.emit(f"\t{NEGATED[branch]} {near}")
        self.emit(f"\tJMP {label}")
        self.emit(f"{near}:")

    # Labels of the cases of a SWITCH whose body can be placed anywhere: nothing falls into it or out of it.
    @staticmethod
    def _movable_cases(stmt, labels: list[str]) -> frozenset[str]:
        """Its body and the one in front of it end with break, return or continue."""
        def leaves(k: int) -> bool:
            """The body of case k does not go on into the next one."""
            body = stmt.cases[k].body
            return bool(body) and isinstance(body[-1], (BreakStmt, ReturnStmt, ContinueStmt))
        return frozenset(lbl for k, lbl in enumerate(labels) if leaves(k) and (k == 0 or leaves(k - 1)))

    _RANGE_MIN = 3      # consecutive values of one case tested as a range: 7 bytes instead of 4 per value

    # Tests of a SWITCH chain: (lowest low byte, number of values, label); consecutive values of one case are a range.
    def _case_ranges(self, items: list[tuple[int, str]]) -> list[tuple[int, int, str]]:
        """The ranges come first, then the single values in their order."""
        runs: list[list] = []
        for lo, lbl in sorted(items):
            if runs and runs[-1][2] == lbl and runs[-1][0] + runs[-1][1] == lo:
                runs[-1][1] += 1
            else:
                runs.append([lo, 1, lbl])
        ranges = [tuple(r) for r in runs if r[1] >= self._RANGE_MIN]
        covered = {lo + k for lo, n, _ in ranges for k in range(n)}
        return ranges + [(lo, 1, lbl) for lo, lbl in items if lo not in covered]   # type: ignore[return-value]

    # tests of a SWITCH from which a jump table is faster on average (a chain: 2 cycles per test), bytes of its code
    _TABLE_MIN = {True: 8, False: 14}
    _TABLE_CODE = {True: 15, False: 25}

    # Jump to the case of the low byte in A through a table, when the values are close enough; else False.
    def _gen_jump_table(self, tests: list[tuple[int, int, str]], miss: str) -> bool:
        """tests: those of the chain (_case_ranges()).  The table (2 bytes per value from the lowest to the highest) and its code are not longer
        than the shortest chain (CMP / BEQ: 4 bytes for a value, 7 for a range); it takes about 18 cycles on the 65C02 (JMP (table,X)),
        31 on the 6502 (through TMP0), a chain 4 per value tested before and 8 per range: 8 values on the 65C02, 14 on the 6502."""
        if sum(1 + (count > 1) for _, count, _ in tests) < self._TABLE_MIN[self.is_65c02]:
            return False
        targets: dict[int, str] = {lo + k: lbl for lo, count, lbl in tests for k in range(count)}
        first, span = min(targets), max(targets) - min(targets) + 1
        if span > 128 or 2 * span + self._TABLE_CODE[self.is_65c02] > sum(7 if count > 1 else 4 for _, count, _ in tests) + 3:
            return False
        table: str = self.new_label("jumptable")
        self.jump_tables.append((table, [targets.get(first + k, miss) for k in range(span)]))
        inside: str = self.new_label("switch_table")
        if first:
            self.emit("\tSEC")
            self.emit(f"\tSBC #${first:02X}")
        self.emit(f"\tCMP #${span:02X}")
        self.emit(f"\tBCC {inside}")
        self.emit(f"\tJMP {miss}")
        self.emit(f"{inside}:")
        self.emit("\tASL A")
        self.emit("\tTAX")
        if self.is_65c02:
            self.emit(f"\tJMP ({table},X)")
            return True
        for k in range(2):
            self.emit(f"\tLDA {self._label_plus(table, k)},X")
            self.emit(f"\tSTA {self._label_plus('TMP0', k)}")
        self.emit("\tJMP (TMP0)")
        return True

    # target = { … }
    def _gen_literal_assign(self, target: Expr, literal: StructLiteral, t: SemType) -> None:
        """The values can be read from the target: p = {p.y, p.x}."""
        slots: list[Slot] = init_slots(literal.initializer, t, None, self.global_symtab.structs)
        place: str | None = self._block_place(target)
        if place is not None and place[0] != "(":
            self._emit_init_slots(place, slots, lambda value: self._value_needs(value, target))
            return
        values: list[Slot] = self._computed_slots(slots)
        if not values and t.width > 4:
            self._gen_struct_copy(target, self._slots_label(slots), t.width)
            return
        self._push_slots(values)
        store: Callable[[int], None] = self._gen_struct_store(target, t.width)
        for offset, value_t, _expr in reversed(values):
            self._pop_bytes(value_t.width, lambda k, at=offset: store(at + k))
        for offset, value_t, expr in slots:
            if (offset, value_t, expr) not in values:
                for k, byte in enumerate(self._constant_bytes(expr, value_t)):
                    self.emit(f"\tLDA #{byte if isinstance(byte, str) else f'${byte:02X}'}")
                    store(offset + k)

    # True when the value of a literal has to be evaluated before anything is stored in the target.
    def _value_needs(self, value: Expr, target: Expr) -> bool:
        """It reads the variable, directly or through a pointer, or calls a routine that uses it."""
        place: str | None = root_name(target)
        if place is None:
            return True
        name: str = place.lstrip(":")
        if name in variable_names(value):
            return True
        if self._order_free(value):
            return False
        sym: Symbol = self.current_symtab.lookup(place)
        # (a local variable that nobody has the address of is out of reach for calls and pointers)
        return not sym.proc_name or sym.is_array or sym.address is not None or name in self.writes.taken_locals

    # Address of a struct → the function that stores A in byte k of it.
    def _gen_struct_store(self, target: Expr, size: int) -> Callable[[int], None]:
        """X or Y with the index of a small array, else a pointer."""
        small = self._struct_bytes(target, size)
        if small is not None:                           # (a variable without an index does not come here)
            regs = cast(list[str], self._setup_wide_indices([small[1]]))
            return lambda k: self.emit(f"\tSTA {small[0][k].replace('{R}', regs[0])}")
        _mode, name, off = self._gen_location(target, size, address=True)

        def store(k: int) -> None:
            """A is kept."""
            self.emit(f"\tLDY #${off + k:02X}")
            self.emit(f"\tSTA ({name}),Y")

        return store

    # Code of a statement.
    def gen_stmt(self, stmt: Any) -> None:
        """Its line of the source comes first, as a comment."""
        self._emit_source_line(stmt)
        if isinstance(stmt, AssignStmt):
            self.gen_assign(stmt.lhs, stmt.rhs)
        elif isinstance(stmt, CallStmt):
            self._gen_call_stmt(stmt)
        elif isinstance(stmt, IfStmt):
            self._gen_if(stmt)
        elif isinstance(stmt, ForStmt):
            self.loops.gen_for(stmt)
        elif isinstance(stmt, WhileStmt):
            self.loops.gen_while(stmt)
        elif isinstance(stmt, RepeatUntilStmt):
            self.loops.gen_repeat(stmt)
        elif isinstance(stmt, SwitchStmt):
            self._gen_switch(stmt)
        elif isinstance(stmt, ReturnStmt):
            self._gen_return(stmt)
        elif isinstance(stmt, BreakStmt):               # (sema reports one outside of a loop or switch)
            self.emit(f"\tJMP {self.exits[-1][1]}")
        elif isinstance(stmt, ContinueStmt):            # (sema reports one outside of a loop)
            self.emit(f"\tJMP {next(target for target, _end in reversed(self.exits) if target)}")
        elif isinstance(stmt, AsmBlock):
            self._emit_user_asm(stmt.text)
        elif isinstance(stmt, ErrorDirective):
            self._raise_error(stmt.message)
        else:                                           # (.incbin only outside of routines)
            assert isinstance(stmt, (WarningDirective, InfoDirective)), f"the parser makes no statement {type(stmt).__name__}"
            if not self._on_trial:
                print_error(stmt.line, stmt.col, stmt.message, filename=stmt.filename,
                            severity='warning' if isinstance(stmt, WarningDirective) else 'info')

    # Several statements.
    def gen_body(self, body: Sequence[Any]) -> None:
        """One after the other."""
        for stmt in self._elim_dead_stores(body):
            self.gen_stmt(stmt)

    # A call whose result is not used.
    def _gen_call_stmt(self, stmt: CallStmt) -> None:
        """CALL-3: also of LOW(), PEEK() …"""
        if stmt.name == "POKE":                         # (sema_routine checks the arguments)
            self._gen_poke(self.folded(stmt.args[0]), self.folded(stmt.args[1]))
        elif stmt.name in PURE_BUILTINS:
            call = CallExpr(stmt.name, stmt.args, stmt.line, stmt.col, stmt.filename)
            self.gen_value(call, self._width(call))
        else:
            self._gen_call(stmt.name, stmt.args)

    # IF: relations, &&, || and ! branch directly, without a value 0 or 1.
    def _gen_if(self, stmt: IfStmt) -> None:
        """dce.py has replaced those with a constant condition."""
        lbl_else, lbl_end, lbl_then = (self.new_label(name) for name in ("else", "endif", "then"))
        self._emit_cond_branch(self.folded(stmt.cond), lbl_true=lbl_then, lbl_false=lbl_else)
        self.emit(f"{lbl_then}:")
        self.gen_body(stmt.then_body)
        self.emit(f"\tJMP {lbl_end}")
        self.emit(f"{lbl_else}:")
        self.gen_body(stmt.else_body)
        self.emit(f"{lbl_end}:")

    _REL_OPS: frozenset = frozenset({BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE})
    _REL_NEGATED: dict = {BinOp.EQ: BinOp.NE, BinOp.NE: BinOp.EQ, BinOp.LT: BinOp.GE,
                          BinOp.GE: BinOp.LT, BinOp.GT: BinOp.LE, BinOp.LE: BinOp.GT}
    # Relation with its operands swapped: a < b  ⇔  b > a
    _REL_SWAPPED: dict = {BinOp.EQ: BinOp.EQ, BinOp.NE: BinOp.NE, BinOp.LT: BinOp.GT,
                          BinOp.GT: BinOp.LT, BinOp.LE: BinOp.GE, BinOp.GE: BinOp.LE}

    # The condition of a loop: two WORD variables are compared high bytes first (see _emit_direct_compare).
    def _emit_loop_test(self, cond: Expr, *, lbl_true: str, lbl_false: str) -> None:
        """A loop over WORD values mostly runs over more than one page: 9 cycles instead of 15 while the high
        bytes differ, 19 on the last page."""
        self._in_loop_test = True                       # (no other loop is in a condition)
        self._emit_cond_branch(cond, lbl_true=lbl_true, lbl_false=lbl_false)
        self._in_loop_test = False

    # Branch on a condition as jump code (no 0/1 value for &&, ||, ! and relations).
    def _emit_cond_branch(self, cond: Expr, *, lbl_true: str, lbl_false: str) -> None:
        """Emit code that continues at lbl_true or lbl_false.

        Contract (same as _emit_relational_branch): the caller places lbl_true directly
        after the emitted code — it is reached by fall-through or short branches;
        lbl_false is reached by JMP.  && and || always short-circuit:
            a && b  →  cond(a, M, F)  M: cond(b, T, F)
            a || b  →  cond(a, T1, N) T1: JMP T  N: cond(b, T, F)
        """
        if isinstance(cond, IntLiteral):
            if not const_is_true(cond):         # (~$FFFF is 0 in the bits of its operands, CONST-12)
                self.emit(f"\tJMP {lbl_false}")
            return  # non-zero: fall through to lbl_true
        if isinstance(cond, BinaryExpr) and cond.op == BinOp.LAND:
            lbl_mid: str = self.new_label("cond_next")
            self._emit_cond_branch(cond.left, lbl_true=lbl_mid, lbl_false=lbl_false)
            self.emit(f"{lbl_mid}:")
            self._emit_cond_branch(cond.right, lbl_true=lbl_true, lbl_false=lbl_false)
            return
        if isinstance(cond, BinaryExpr) and cond.op == BinOp.LOR:
            lbl_left_true: str = self.new_label("cond_true")
            lbl_next: str = self.new_label("cond_next")
            self._emit_cond_branch(cond.left, lbl_true=lbl_left_true, lbl_false=lbl_next)
            self.emit(f"{lbl_left_true}:")
            self.emit(f"\tJMP {lbl_true}")
            self.emit(f"{lbl_next}:")
            self._emit_cond_branch(cond.right, lbl_true=lbl_true, lbl_false=lbl_false)
            return
        if isinstance(cond, UnaryExpr) and cond.op == UnOp.NOT:
            negated: Expr | None = self._negate_condition(cond.expr)
            if negated is not None:
                self._emit_cond_branch(negated, lbl_true=lbl_true, lbl_false=lbl_false)
            else:
                self._emit_truth_branch(cond.expr, self._width(cond.expr), lbl_true=lbl_true, lbl_false=lbl_false, when_zero=True)
            return
        if isinstance(cond, BinaryExpr) and cond.op in self._REL_OPS:
            self._emit_relational_branch(cond, lbl_true=lbl_true, lbl_false=lbl_false)
            return
        self._emit_truth_branch(cond, self._width(cond), lbl_true=lbl_true, lbl_false=lbl_false)

    # 0 or 1 in A: the value of a condition.
    def _gen_bool_value(self, cond: Expr) -> None:
        """cond(T, F)  T: LDA #1 / JMP E  F: LDA #0  E:  — Z reflects the result.  When the carry alone decides, it is shifted into
        A: LDA #0 / ROL A [/ EOR #1]."""
        lbl_t: str = self.new_label("bool_true")
        lbl_f: str = self.new_label("bool_false")
        lbl_e: str = self.new_label("bool_end")
        mark: int = len(self.code)
        self._emit_cond_branch(cond, lbl_true=lbl_t, lbl_false=lbl_f)
        last: list[str] = self.code[-2:]
        if (last in ([f"\t{branch} {lbl_t}", f"\tJMP {lbl_f}"] for branch in ("BCC", "BCS"))
                and sum(line.endswith((f" {lbl_t}", f" {lbl_f}")) for line in self.code[mark:]) == 2):
            del self.code[-2:]
            self.emit("\tLDA #$00")
            self.emit("\tROL A")
            if last[0].startswith("\tBCC"):
                self.emit("\tEOR #$01")
            return
        self.emit(f"{lbl_t}:")
        self.emit("\tLDA #$01")
        self.emit(f"\tJMP {lbl_e}")
        self.emit(f"{lbl_f}:")
        self.emit("\tLDA #$00")
        self.emit(f"{lbl_e}:")

    # Logical negation of a condition without materialising a value, or None (→ test for zero).
    def _negate_condition(self, cond: Expr) -> Expr | None:
        """!(a<b) → a>=b, !!x → x, De Morgan for && / ||, !K → literal."""
        if isinstance(cond, IntLiteral):
            return IntLiteral(int(not const_is_true(cond)))
        if isinstance(cond, UnaryExpr) and cond.op == UnOp.NOT:
            return cond.expr
        if isinstance(cond, BinaryExpr):
            if cond.op in self._REL_NEGATED:
                return BinaryExpr(cond.left, self._REL_NEGATED[cond.op], cond.right,
                                  line=cond.line, col=cond.col, filename=cond.filename)
            if cond.op in (BinOp.LAND, BinOp.LOR):
                new_op: BinOp = BinOp.LOR if cond.op == BinOp.LAND else BinOp.LAND
                return BinaryExpr(UnaryExpr(UnOp.NOT, cond.left), new_op, UnaryExpr(UnOp.NOT, cond.right),
                                  line=cond.line, col=cond.col, filename=cond.filename)
        return None

    # True for a function whose result leaves its flags.
    def _result_sets_flags(self, name: str) -> bool:
        """See _set_flags_from_a()."""
        routine = self.routines.get(name)
        return routine is not None and cast(SemType, routine.ret_type).is_byte and not routine.ast.pure_asm

    # Make Z and N reflect A when the code emitted so far does not guarantee it.
    def _set_flags_from_a(self) -> None:
        """A BYTE value is followed by BEQ / BNE here or, for a function result, in the caller
        (`JSR _F / BEQ`, only for a function that returns a BYTE: low(f()) of a WORD function has the flags of its high
        byte; a function written in assembler by the user, #ASM, need not end with the flags of A).  With -O1 regopt
        removes the CMP when the flags are not used."""
        op, _, operand = self.code[-1].partition(";")[0].strip().partition(" ")     # (the code of a value ends with an instruction or a label)
        if not (op in {"LDA", "ADC", "SBC", "AND", "ORA", "EOR", "TXA", "TYA", "PLA"} or f"{op} {operand}" in {"ASL A", "LSR A", "ROL A", "ROR A"}
                or op == "JSR" and self._result_sets_flags(operand[1:])):
            self.emit("\tCMP #$00")

    # Branch on a value that is not 0 (with when_zero: that is 0), computed in `width` bytes.
    def _emit_truth_branch(self, value: Expr, width: int, *, lbl_true: str, lbl_false: str, when_zero: bool = False) -> None:
        """1 byte: Z of A, more: all bytes together."""
        if self._emit_masked_compare(BinOp.EQ if when_zero else BinOp.NE, value, 0, width, lbl_true=lbl_true, lbl_false=lbl_false):
            return
        width = self._operand_width(value, width)
        if width == 1 or not self._emit_wide_or_test(value, width):
            self.gen_value(value, width)
            if width == 1:
                self._set_flags_from_a()
            elif width == 2:
                self.emit("\tSTX TMP0")
                self.emit("\tORA TMP0")
            else:
                for op, byte in zip(("LDA", "ORA", "ORA", "ORA"), self._math_bytes("MATH0")):
                    self.emit(f"\t{op} {byte}")
        self.emit(f"\t{'BEQ' if when_zero else 'BNE'} {lbl_true}")
        self.emit(f"\tJMP {lbl_false}")

    # x & mask == k or != k, both operands of & in memory or known: only the bytes that the mask leaves.
    def _emit_masked_compare(self, op: BinOp, value: Expr, k: int, width: int, *, lbl_true: str, lbl_false: str) -> bool:
        """False when nothing was emitted."""
        if not isinstance(value, BinaryExpr) or value.op != BinOp.BAND:
            return False
        found = [self._wide_operand_bytes(e, width) for e in (value.left, value.right)]
        placed = self._place_operands([o for o in found if o is not None]) if None not in found else None
        if placed is None:
            return False
        (left, right), _ = placed
        lbl_else: str = lbl_true if op == BinOp.NE else self.new_label("REL_ELSE_TMP")
        for n, (a, b) in enumerate(zip(left, right)):
            single, wanted = _merged_byte(BinOp.BAND, a, b), f"#${k >> 8 * n & 0xFF:02X}"
            if single == wanted:
                continue
            self.emit(f"\tLDA {single or a}")
            if single is None:
                self.emit(f"\tAND {b}")
            if wanted != "#$00":
                self.emit(f"\tCMP {wanted}")
            self.emit(f"\tBNE {lbl_else}")
        if op == BinOp.EQ:
            self.emit(f"\tJMP {lbl_true}")
            self.emit(f"{lbl_else}:")
        self.emit(f"\tJMP {lbl_false}")
        return True

    # Relation → a branch to lbl_true, which is near, and a JMP to lbl_false.
    def _emit_relational_branch(self, cond: BinaryExpr, *, lbl_true: str, lbl_false: str) -> None:
        """Both sides are computed in the width of the wider one (EXPR-9).  A constant comes to the right side, where it is an immediate operand;
        x <= K becomes x < K + 1 and x > K x >= K + 1: the carry alone decides."""
        op, left, right = cond.op, self.folded(cond.left), self.folded(cond.right)
        t: SemType = self.tc_check(left).sem_type
        if t.is_struct_value:
            self._gen_two_addresses(left, right)
            self.emit(f"\tLDX #${t.width:02X}")
            self._call_runtime("MEMCMP")                    # Z: equal
            self.emit(f"\t{'BEQ' if op == BinOp.EQ else 'BNE'} {lbl_true}")
            self.emit(f"\tJMP {lbl_false}")
            return
        width: int = max(self._width(left), self._width(right))
        if self._try_eval_const(left) is not None:
            op, left, right = self._REL_SWAPPED[op], right, left
        k: int | None = self._try_eval_const(right)
        if k is not None:
            top: int = (1 << 8 * width) - 1
            k &= top
            if op in (BinOp.LE, BinOp.GT):
                op, k = BinOp.LT if op == BinOp.LE else BinOp.GE, k + 1
            op, left, k = self._algebra.compared(op, left, k, top)
            if k >> 8 * self._operand_width(left, width):       # b == 300, b < 300
                op, k = BinOp.GT if op in (BinOp.EQ, BinOp.GE, BinOp.GT) else BinOp.LE, top
            while op in (BinOp.LT, BinOp.GE) and k and not k & 0xFF:                        # w < $300: w >> 8 < 3
                part = BinaryExpr(left, BinOp.RSHIFT, IntLiteral(8))
                if self._wide_operand_bytes(part, width) is None or self._in_loop_test and self._operand_width(left, width) == 2:
                    break                                       # (LDX / CPX in _emit_direct_compare(): X can keep the byte for the next pass)
                left, k = part, k >> 8
            if op in (BinOp.LT, BinOp.GE) and k == 1:
                op, k = BinOp.EQ if op == BinOp.LT else BinOp.NE, 0
            if op in (BinOp.EQ, BinOp.NE) and k == 0:
                self._emit_truth_branch(left, width, lbl_true=lbl_true, lbl_false=lbl_false, when_zero=op == BinOp.EQ)
                return
            if op in (BinOp.LE, BinOp.GT) or k == 0:
                # every value is <= top and >= 0: only what the left side calls and reads matters
                if self._expr_has_calls(left) or self._expr_reads_port(left):
                    self.gen_value(left, width)
                self.emit(f"\tJMP {lbl_true if op in (BinOp.LE, BinOp.GE) else lbl_false}")
                return
            if op in (BinOp.EQ, BinOp.NE) and self._emit_masked_compare(op, left, k, width, lbl_true=lbl_true, lbl_false=lbl_false):
                return
            right = IntLiteral(k)
        width = max(self._operand_width(left, width), self._operand_width(right, width))        # l & $FF has 8 bits
        if width < 4:
            self._emit_narrow_compare(op, left, right, width, lbl_true=lbl_true, lbl_false=lbl_false)
        elif not self._emit_wide_relational_branch(op, left, right, width, lbl_true=lbl_true, lbl_false=lbl_false):
            if self._wide_operand_bytes(left, width) is not None:       # (it stays in memory; both cannot, see above)
                op, left, right = self._REL_SWAPPED[op], right, left
            l_ops, r_ops = self._gen_long_operands(left, right, allow_volatile=False)       # (a byte that differs ends it)
            self._emit_wide_compare_ops(op, l_ops, r_ops, lbl_true=lbl_true, lbl_false=lbl_false)

    # 8/16-bit comparison and branch.
    def _emit_narrow_compare(self, op: BinOp, left: Expr, right: Expr, width: int, *, lbl_true: str, lbl_false: str) -> None:
        """Two operands that are directly addressable are compared in memory, else one is computed into A (/X) and the other one stays in
        memory or waits in a temporary.  x > y becomes y < x when possible: the carry decides.
        The first byte can decide alone, so a volatile value of two bytes is read before (VOL-1)."""
        wide: bool = width == 2
        lbl_else: str = self.new_label("REL_ELSE_TMP")
        mark: int = len(self.code)

        def finish(branch: str) -> None:
            """Last branch; lbl_false may be out of the range of one, lbl_else is in front of its JMP."""
            self.emit(f"\t{branch} {lbl_true}")
            if any(line.endswith(f" {lbl_else}") for line in self.code[mark:]):
                self.emit(f"{lbl_else}:")
            self.emit(f"\tJMP {lbl_false}")

        l_ops, r_ops = self._direct_operand(left, width, not wide), self._direct_operand(right, width, not wide)
        # elements with an index: byte by byte
        if ((wide or l_ops is r_ops is None)
                and self._emit_wide_relational_branch(op, left, right, width, lbl_true=lbl_true, lbl_false=lbl_false, indexed=True)):
            return
        if l_ops is not None and r_ops is not None:
            if op in (BinOp.GT, BinOp.LE):
                op, l_ops, r_ops = self._REL_SWAPPED[op], r_ops, l_ops
            # pointers of a loop mostly stay in one page: then the subtraction is faster
            high_first: bool = self._in_loop_test and not any(self.tc_check(e).sem_type.is_pointer for e in (left, right))
            finish(self._emit_direct_compare(op, l_ops, r_ops, wide, lbl_true, lbl_else, high_first))
            return
        left_in_a, ops = self._gen_operands(left, right, width, width, not wide)
        if not left_in_a:
            op = self._REL_SWAPPED[op]
        low: str = ops[0]
        high: str = ops[1] if wide else ""
        if wide and low == "#$00" and op in (BinOp.LT, BinOp.GE):
            self.emit(f"\tCPX {high}")
            finish(self._REL_BRANCH[op])
            return
        if op in (BinOp.GT, BinOp.LE):          # x > y ⇔ x - y - 1 >= 0
            self.emit("\tCLC")
            self.emit(f"\tSBC {low}")
        else:
            self.emit(f"\tCMP {low}")
        if wide and op in (BinOp.EQ, BinOp.NE):
            self.emit(f"\tBNE {lbl_else if op == BinOp.EQ else lbl_true}")
            self.emit(f"\tCPX {high}")
        elif wide:
            self.emit("\tTXA")
            self.emit(f"\tSBC {high}")
        finish(self._REL_BRANCH[op])

    _REL_BRANCH: dict = {BinOp.EQ: "BEQ", BinOp.NE: "BNE", BinOp.LT: "BCC", BinOp.LE: "BCC", BinOp.GE: "BCS", BinOp.GT: "BCS"}

    # Compare operands in memory, also constants: == != < >=; returns the last branch (true).
    def _emit_direct_compare(self, op: BinOp, left: list[str], right: list[str], wide: bool, lbl_true: str, lbl_else: str,
                             high_first: bool) -> str:
        """lbl_else: for branches with the result false.  High bytes: in X, because A can hold a value
        that a loop needs.  high_first: two WORD variables in the condition of a loop."""
        l0, r0 = left[0], right[0]
        l1, r1 = (left[1], right[1]) if wide else ("", "")
        less: bool = op == BinOp.LT
        wide = l1 != r1                         # equal high bytes (two BYTE values, two places near each other) decide nothing
        if wide and op in (BinOp.EQ, BinOp.NE):
            self.emit(f"\tLDA {l0}")
            self.emit(f"\tCMP {r0}")
            self.emit(f"\tBNE {lbl_else if op == BinOp.EQ else lbl_true}")
            value, other = (l1, r1) if l1[0] != "#" else (r1, l1)
            self.emit(f"\tLDX {value}")
            if other != "#$00":
                self.emit(f"\tCPX {other}")
        elif wide and r0 == "#$00":
            self.emit(f"\tLDX {l1}")
            if high_first and r1 == "#$01":     # below 1 is 0 (not for a value, which is made of the carry)
                return self._REL_BRANCH[BinOp.EQ if less else BinOp.NE]
            self.emit(f"\tCPX {r1}")
        elif wide and "#" not in (l1[0], r1[0]) and not high_first:
            # 15 cycles; in a loop the high bytes first: 9 while they differ, 19 on the last page
            self.emit(f"\tLDA {l0}")
            self.emit(f"\tCMP {r0}")
            self.emit(f"\tLDA {l1}")
            self.emit(f"\tSBC {r1}")
        else:
            if wide:
                # a constant high byte decides mostly alone (a loop up to a constant)
                if "#$00" in (l1, r1):
                    self.emit(f"\tLDX {l1 if r1 == '#$00' else r1}")
                    self.emit(f"\tBNE {lbl_true if less == (l1 == '#$00') else lbl_else}")
                else:
                    self.emit(f"\tLDX {l1}")
                    self.emit(f"\tCPX {r1}")
                    self.emit(f"\tBCC {lbl_true if less else lbl_else}")
                    self.emit(f"\tBNE {lbl_else if less else lbl_true}")
            self.emit(f"\tLDA {l0}")
            self.emit(f"\tCMP {r0}")
        return self._REL_BRANCH[op]
