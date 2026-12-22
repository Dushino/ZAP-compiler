
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


import re
import sys
from itertools import groupby
from math import prod
from collections import Counter
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, Callable, Iterable, Iterator, Literal, NoReturn, Sequence, cast
from version import __version__
from constfold import const_is_true, const_value, const_width, fitting_value, fold_expr
from constsubst import subst_const
from symbols import StructInfo, StructFieldInfo, Symbol, SymbolTable, SemType, StructRegistry, find_enum
from sema_types import ExprKind, ExprType
from ast_nodes import (
    BinOp,
    BreakStmt,
    ContinueStmt,
    IntLiteral,
    Identifier,
    DerefExpr,
    SubscriptExpr,
    BinaryExpr,
    UnaryExpr,
    UnOp,
    Expr, ExprInit, ListInit, StringInit, CallExpr, StructLiteral, InitValue,
    CallStmt, AssignStmt,
    IfStmt, ReturnStmt, WhileStmt, RepeatUntilStmt, ForStmt, SwitchStmt,
    AsmBlock, FieldAccess, StringLiteral
)
from codegen_loops import Location, LoopCodegen
from dataclasses import dataclass
from interrupts import TEMPS, InterruptContexts, changed_registers, context_name, rename, rename_runtime, save_and_restore
from asm_model import KNOWN_OPS
from label_cleanup import label_references
from regopt import VOLATILE_MARK
from write_analysis import WriteAnalysis
from initializers import Slot, init_slots
from ast_walker import BUILTIN_CALLS, PART_BUILTINS, expr_key, walk_expr
from sema import const_literal
from sema_shared import case_label_value, routine_operand
from sema_expr import ExprTypeChecker, pointer_subscript
from sema_proc import AnalyzedProc
from sema_func import AnalyzedFunc

from errors import SemanticError



# Bytes in memory that no expression of the program can name: the destination of byte-wise code.
@dataclass(frozen=True)
class BytePlace(Expr):
    """MATH0 for a LONG return value, the parameter of the called routine for an argument (see _try_wide_assign)."""
    operands: tuple[str, ...] = ()
    line: int = 0
    col: int = 0
    filename: str = ""

class CodeGen:
    """Code generation engine for ZAP programs.
    Emits assembly for expressions, statements, and routines.
    """
    label_id = 0
    loop_stack = []
    internal_label_prefix = "__ZAP_"

    def __init__(self, symtab: SymbolTable, type_checker: ExprTypeChecker, *, is_65c02: bool = True, used_globals: set[str] | None = None, debug_info: dict | None = None, command_line: str | None = None, proc_param_specs: dict[str, list[tuple[str, int, object, SemType]]] | None = None, func_param_specs: dict[str, list[tuple[str, int, object, SemType]]] | None = None, pruned_procs: list[str] | None = None, struct_registry: StructRegistry | None = None, func_return_buffers: dict[str, tuple[str, StructInfo]] | None = None, system_temp_slots: dict[str, str] | None = None, seg_zp: str = "ZEROPAGE", seg_bss: str = "BSS", seg_code: str = "CODE", zp_start: int = 0) -> None:
        """Initialize code generation state.
        Stores symbol tables, options, and debug maps.
        """
        # global symbol table (globals)
        self.global_symtab: SymbolTable = symtab
        # currently active table (can be scoped for PROC/FUNC)
        self.current_symtab: SymbolTable = symtab
        self.tc: ExprTypeChecker = type_checker
        self.struct_registry: StructRegistry = struct_registry or StructRegistry()
        self.code: list[str] = []
        self.for_id = 0
        # Map id(ForStmt) -> set[str] of pre-declared temp names; set by compiler_pipeline
        self.for_temp_map: dict[int, set[str]] | None = None
        # What can change a variable; set by compiler_pipeline
        self.writes: WriteAnalysis = WriteAnalysis()
        self.continued_stmts: set[int] = set()      # id() of statements made from the one before (compound_assign.py)
        # Code that runs in interrupts (interrupts.py); set by compiler_pipeline
        self.contexts: InterruptContexts = InterruptContexts(self.writes, set())
        self._interrupt_exit: str | None = None     # end of the procedure with #INTERRUPT that is generated
        self._context: int = 0              # the one whose code is being generated
        self._context_state: dict[int, tuple] = {}      # used temporaries and runtime routines of the others
        self._context_temps: dict[int, dict[str, int]] = {}     # measured temporaries, see place_in_zeropage()
        self._on_trial: bool = False
        self.touches_memory: set[str] = set()           # routines that write their locals or temporaries
        # True while the lines of a user ASM block are emitted (no rewriting of operands)
        self._in_asm_block: bool = False
        # id(operand) -> promoted type of a comparison operand (see _promote_compare_operands)
        self._promoted_operands: dict[int, ExprType] = {}
        # True while code of an access to volatile data through a pointer is emitted
        self._volatile_access: bool = False
        self._constant_indices: dict[int, IntLiteral] = {}      # the same object for the same offset
        self.string_literals = {}  # Maps string content to label name
        self.string_id = 0
        self.array_literals = {}   # Maps array data tuple to label name
        self.jump_tables: list[tuple[str, list[str]]] = []      # SWITCH: label of the table, targets
        self._in_loop_test = False      # the condition of a loop: WORD variables are compared high bytes first
        self.array_id = 0
        self.copy_bytes16_needed = False
        self.memcmp_needed: bool = False
        self.math_routines_needed: set[str] = set()
        self.is_65c02: bool = is_65c02
        self.used_globals: set[str] = used_globals or set()
        self.used_temps: set[str] = set()
        self.command_line: str | None = command_line
        self.seg_zp: str = seg_zp
        self.seg_bss: str = seg_bss
        self.seg_code: str = seg_code
        self.zp_start: int = zp_start  # first usable ZP address (0 = use heuristic)
        self.optimize: bool = False     # -O1: variables can stay in registers; set by the pipeline
        # Bytes of MATH_STACK in use
        self._ms_top: int = 0
        self.system_temp_slots: dict[str, str] = system_temp_slots or {}  # Maps temp name to shared slot
        
        # Parameter specs: mapping name -> list of (param_name, width_bytes, default_value, sem_type)
        self.proc_param_specs: dict[str, list[tuple[str, int, object, SemType]]] = proc_param_specs or {}
        self.func_param_specs: dict[str, list[tuple[str, int, object, SemType]]] = func_param_specs or {}
        # Labels of functions written completely in assembler (#ASM), upper case; set by the pipeline
        self.pure_asm_funcs: set[str] = set()
        self.flag_functions: set[str] = set()       # functions whose BYTE result leaves the flags of A (see _set_flags_from_a)
        # Label of a function with a LONG result, upper case → its name; set by the pipeline
        self.long_functions: dict[str, str] = {}
        self.func_return_buffers: dict[str, tuple[str, StructInfo]] = func_return_buffers or {}
        self.pruned_procs: list[str] = pruned_procs or []
        # Exports set (populated by pipeline)
        self.exports: set[str] = set()
        # Debug/source maps
        self.debug = debug_info or {}
        self.stmt_src = self.debug.get("stmt_src", {})
        self.local_decl_src = self.debug.get("local_decl_src", {})
        self.global_decl_src = self.debug.get("global_decl_src", {})
        self.proc_src = self.debug.get("proc_src", {})
        self.source_lines = self.debug.get("source_lines", [])
        self.file_lines = self.debug.get("file_lines", {})
        self.orig_line_map_per_file = self.debug.get("orig_line_map_per_file", {})
        self.orig_source_lines_per_file = self.debug.get("orig_source_lines_per_file", {})
        # Track current statement source info for error reporting
        self.current_stmt_info: tuple[str, int, int, str] | None = None
        # Track fixed-address variables (hardware registers) - never optimize these
        self.fixed_address_labels: set[str] = set()
        # Track PORT variables (hardware port-mapped) - never optimize these
        self.port_labels: set[str] = set()
        # asm names of VOLATILE / PORT / fixed-address variables (filled by assign_zeropage)
        self.volatile_labels: set[str] = set()
        # Track current function return type for narrowing WORD to BYTE
        self.current_func_return_type: str | None = None
        self.current_func_return_is_pointer: bool = False
        self.current_func_return_buf: str | None = None
        self.current_func_return_struct: StructInfo | None = None
        # Caller-side widening: mark when a byte result must be treated as 16-bit
        self.force_word_result: bool = False
        # Suppress clearing X for byte-return functions (ABI change)
        self.suppress_byte_return_x: bool = False
        # Track assignment context for optimizations that need target type
        self.assign_target_type: SemType | None = None  # Current assignment LHS type
        # Track assignment target for safe temp reuse in expression codegen
        # FOR / WHILE / REPEAT and the hidden pointers of arrays in loops
        self.loops: LoopCodegen = LoopCodegen(self)
        # Index register cache for small-array accesses: reg → ((var_asm, scale), code_pos, last_line)
        self._idx_reg_cache: dict[str, tuple[tuple[str, int], int, str | None]] = {}
        # Control-flow stacks
        self.loop_stack: list[tuple[str, str]] = []
        self.break_stack: list[str] = []
        # Internal name mapping for compiler-generated symbols
        self._internal_name_map: dict[str, str] = self._build_internal_name_map()
        self._internal_name_re = self._build_internal_name_regex(self._internal_name_map)
        

    # Names in the block belong to this scope: the global one or that of a routine.
    @contextmanager
    def scope(self, symtab) -> Iterator[None]:
        """For symbols, types and constants; the old scope comes back at the end."""
        saved = self.current_symtab, self.tc.symtab
        self.current_symtab = self.tc.symtab = symtab
        try:
            yield
        finally:
            self.current_symtab, self.tc.symtab = saved

    def tc_check(self, expr, read_check_enabled: bool = False) -> ExprType:
        """Type-check an expression with codegen context.
        Attaches source info to semantic errors.  Port read/write permissions are not
        checked here (sema has validated every statement): codegen asks for types of
        write targets too, e.g. the object of a field store into a write-only port.
        """
        # A comparison operand evaluated in the comparison's wider width has that type
        if self._promoted_operands:
            _ov: ExprType | None = self._promoted_operands.get(id(expr))
            if _ov is not None:
                return _ov
        # Wrapper to attach source location to type-checker errors
        try:
            return self.tc.check(expr, read_check_enabled=read_check_enabled)
        except SemanticError as e:
            if self.current_stmt_info and getattr(e, "filename", None) is None:
                fname, _, _, _ = self.current_stmt_info
                if getattr(e, "line", None) is not None:
                    mapped_line = self._map_clean_line_to_orig(fname, e.line)
                    if mapped_line is not None:
                        e.line = mapped_line
                e.filename = fname
                e._line_mapped = True
                src_lines = self._get_source_lines_for_file(fname)
                if src_lines:
                    e.source_text = "\n".join(src_lines)
            # If error lacks position, attach current statement info
            if getattr(e, 'line', None) is None and self.current_stmt_info:
                self._raise_error(e.message)
            raise

    def new_label(self, prefix: str) -> str:
        """Helper for new label.
        Internal helper used during code generation.
        """
        self.label_id += 1
        return self._internal_label(f"{prefix}_{self.label_id}")

    def _internal_label(self, name: str) -> str:
        """Helper for internal label.
        Internal helper used during code generation.
        """
        return f"{self.internal_label_prefix}{name}"

    def new_for_var(self, base: str) -> str:
        """Helper for new for var.
        Internal helper used during code generation.
        """
        self.for_id += 1
        return f"FOR_{base}_{self.for_id}"

    # FOR-loop bound/step as used by codegen: the folded IntLiteral when constant, else expr.
    @staticmethod
    def for_loop_operand(expr: Expr, symtab: SymbolTable, width: int = 2) -> Expr:
        """Shared with compiler_pipeline._predeclare_for_loop_temps (temps must match).
        width: of the loop variable; the result of a constant ~ is taken unsigned in it."""
        try:
            folded: Expr = fold_expr(subst_const(expr, symtab))
        except Exception:
            return expr
        return IntLiteral(const_value(folded, width)) if isinstance(folded, IntLiteral) else expr

    # True when a FOR-loop bound/step can be used directly: a constant, or a variable the
    # loop cannot change (the documented semantics: bound and step are evaluated once).
    @staticmethod
    def _for_operand_direct(expr: Expr, symtab: SymbolTable, stmt=None,
                            writes: WriteAnalysis | None = None) -> bool:
        """A variable is read in every pass, so it must not change during the loop: not
        VOLATILE, not the loop variable, not written in the body (see write_analysis.py).
        Otherwise it is read once into a temp."""
        if isinstance(expr, IntLiteral):
            return True
        if not isinstance(expr, Identifier):
            return False
        try:
            sym: Symbol = symtab.lookup(expr.name)
        except Exception:
            return False
        if sym.is_volatile:
            return False
        if stmt is None or writes is None:
            return False
        if isinstance(stmt.var, Identifier) and stmt.var.name.upper() == expr.name.upper():
            return False
        return not writes.may_write(expr.name, sym, stmt.body)

    # True when a FOR-loop END/STEP value needs a hidden temp (neither constant nor stable variable).
    @staticmethod
    def for_operand_needs_temp(expr: Expr | None, symtab: SymbolTable, stmt=None,
                               writes: WriteAnalysis | None = None) -> bool:
        """Constants are compared/added as immediates, stable variables are used directly.
        Shared with compiler_pipeline._predeclare_for_loop_temps (same arguments)."""
        if expr is None:
            return False
        return not CodeGen._for_operand_direct(CodeGen.for_loop_operand(expr, symtab), symtab,
                                               stmt, writes)

    # FOR-loop end bound: the constant / variable itself, or a hidden temp holding the value.
    def _for_end_operand(self, stmt) -> Expr:
        """The temp (pre-declared by the pipeline) is assigned the end value once, before the loop."""
        end_expr: Expr = self.for_loop_operand(stmt.end, cast(SymbolTable, self.current_symtab), self.tc_check(stmt.var).sem_type.width)
        if self._for_operand_direct(end_expr, cast(SymbolTable, self.current_symtab), stmt,
                                    self.writes):
            return end_expr
        end_name: str = self._get_for_temp_name(stmt, "END")
        end_t: ExprType = self.tc_check(stmt.end)
        var_t: ExprType = self.tc_check(stmt.var)
        end_is_word: bool = (
            var_t.sem_type.base == "WORD" or var_t.sem_type.is_pointer or
            end_t.sem_type.base == "WORD" or end_t.sem_type.is_pointer
        )
        end_width: int = max(var_t.sem_type.width, end_t.sem_type.width)
        if end_width == 4:
            self._declare_temp(end_name, "LONG")
        else:
            self._declare_temp(end_name, "WORD" if end_is_word else "BYTE")
        end_var = Identifier(end_name)
        self.gen_assign(end_var, stmt.end)
        return end_var

    # FOR-loop step: the constant / variable itself, or a hidden temp holding the value.
    def _for_step_operand(self, stmt) -> Expr:
        """No step means 1.  The temp (pre-declared by the pipeline) is set once, before the loop."""
        if stmt.step is None:
            return IntLiteral(1)
        step_expr: Expr = self.for_loop_operand(stmt.step, cast(SymbolTable, self.current_symtab), self.tc_check(stmt.var).sem_type.width)
        if self._for_operand_direct(step_expr, cast(SymbolTable, self.current_symtab), stmt,
                                    self.writes):
            return step_expr
        step_name: str = self._get_for_temp_name(stmt, "STEP")
        var_t: ExprType = self.tc_check(stmt.var)
        step_t: ExprType = self.tc_check(stmt.step)
        step_is_word: bool = (
            var_t.sem_type.base == "WORD" or var_t.sem_type.is_pointer or
            step_t.sem_type.base == "WORD" or step_t.sem_type.is_pointer
        )
        step_width: int = max(var_t.sem_type.width, step_t.sem_type.width)
        if step_width == 4:
            self._declare_temp(step_name, "LONG")
        else:
            self._declare_temp(step_name, "WORD" if step_is_word else "BYTE")
        step_var = Identifier(step_name)
        self.gen_assign(step_var, stmt.step)
        return step_var

    # True when a constant-bound FOR loop certainly runs its body at least once.
    def _for_enters_once(self, stmt, end_var: Expr, up: bool) -> bool:
        """Both start and end are constants that fit the loop variable (no truncation)."""
        if not isinstance(end_var, IntLiteral):
            return False
        start_c: int | None = self._try_eval_const(stmt.start)
        if start_c is None:
            return False
        var_t: SemType = self.tc_check(stmt.var).sem_type
        limit: int = 1 << (8 * (2 if var_t.is_pointer else var_t.width))
        end_c: int = end_var.value
        if not (0 <= start_c < limit and 0 <= end_c < limit):
            return False
        return start_c < end_c if up else start_c > end_c

    # True when the FOR-loop test compares two BYTE values (cheap enough to duplicate at the entry).
    def _for_test_is_8bit(self, var: Expr, end_var: Expr) -> bool:
        """A constant end counts as BYTE when it fits in 0..255."""
        var_t: SemType = self.tc_check(var).sem_type
        if var_t.is_pointer or var_t.width != 1:
            return False
        if isinstance(end_var, IntLiteral):
            return 0 <= end_var.value <= 0xFF
        end_t: SemType = self.tc_check(end_var).sem_type
        return not end_t.is_pointer and end_t.width == 1

    def _get_for_temp_name(self, stmt, base: str) -> str:
        """Return the pre-declared FOR-loop temp name for this statement.

        Looks up the name from for_temp_map (pre-declared by compiler_pipeline
        in _predeclare_for_loop_temps) to ensure the name matches the one used
        for slot allocation.  Falls back to new_for_var() when the map is absent
        or has no entry for this statement (e.g. during isolated testing).
        """
        if self.for_temp_map is not None:
            temp_names = self.for_temp_map.get(id(stmt))
            if temp_names:
                prefix = f"FOR_{base}_"
                for n in temp_names:
                    if n.startswith(prefix):
                        return n
        return self.new_for_var(base)

    def asm_symbol_name(self, name: str) -> str:
        """Helper for asm symbol name.
        Internal helper used during code generation.
        """
        if name.startswith("__"):
            return name
        return f"_{name}"

    def _build_internal_name_map(self) -> dict[str, str]:
        """Build internal name map.
        Internal helper used during code generation.
        """
        sys_names = set(TEMPS)
        runtime_names = {
            "MEMCMP",
            "MUL8_A",
            "MUL8",
            "MUL16_8_A",
            "MUL16_8",
            "MUL16_AX",
            "MUL16",
            "DIV8_A",
            "DIV8",
            "DIV16_8_A",
            "DIV16_8",
            "DIV8_16_AX",
            "DIV8_16",
            "DIV16_AX",
            "DIV16",
            "MOD8_A",
            "MOD8",
            "MOD16_8_A",
            "MOD16_8",
            "MOD8_16_AX",
            "MOD8_16",
            "MOD16_AX",
            "MOD16",
        }
        internal_names = sys_names | runtime_names
        return {name: f"__{name}" for name in sorted(internal_names)}

    def _build_internal_name_regex(self, name_map: dict[str, str]):
        """Build internal name regex.
        Internal helper used during code generation.
        """
        if not name_map:
            return None
        import re
        pattern = "|".join(re.escape(name) for name in sorted(name_map.keys(), key=len, reverse=True))
        # '$' is included in the boundary set so that proc-local equate names like
        # _SET_2K_MEM$TMP1 are not rewritten to _SET_2K_MEM$__TMP1.
        return re.compile(rf"(?<![A-Za-z0-9_$])({pattern})(?![A-Za-z0-9_$])")

    _OFFSET_CHAIN_RE = re.compile(r"(?<![\w$])([A-Za-z_][\w$]*)((?:\+\d+){2,})(?![\w$])")

    _INDIRECT_RE = re.compile(r"\t[A-Z]{3} \([\w$+]+\)(?:,Y)?$|\t[A-Z]{3} \([\w$+]+,X\)$")

    # '<' and '>' bind tighter than '+' in ca65: #>LABEL+3 is (>LABEL)+3, not the page of LABEL+3.
    _ADDR_BYTE_RE = re.compile(r"#([<>])([A-Za-z_$][\w$]*[+-]\d+)(?![\w$+])")

    # One spelling per address: LABEL+3+1 → LABEL+4 (optimisers compare operands as text),
    # #<LABEL+3 → #<(LABEL+3).
    @classmethod
    def _canonical_offsets(cls, line: str) -> str:
        """Only chains of decimal offsets after a symbol are folded; user ASM is not passed here."""
        def _fold(m: re.Match) -> str:
            total: int = sum(int(x) for x in m.group(2).split("+")[1:])
            return m.group(1) if total == 0 else f"{m.group(1)}+{total}"
        return cls._ADDR_BYTE_RE.sub(r"#\1(\2)", cls._OFFSET_CHAIN_RE.sub(_fold, line))

    def _rewrite_internal_names(self, line: str) -> str:
        """Helper for rewrite internal names.
        Internal helper used during code generation.
        """
        if not self._internal_name_re:
            return line
        return self._internal_name_re.sub(lambda m: self._internal_name_map[m.group(1)], line)

    def _stz(self, operand: str) -> None:
        """Helper for stz.
        Internal helper used during code generation.
        """
        if self.is_65c02:
            self.emit(f"\tSTZ {operand}")
        else:
            self.emit("\tLDA #$00")
            self.emit(f"\tSTA {operand}")

    def _stz_multiple(self, operands: list[str]) -> None:
        """Clear multiple memory locations efficiently. Uses single LDA #$00 for 6502."""
        if not operands:
            return
        if self.is_65c02:
            for op in operands:
                self.emit(f"\tSTZ {op}")
        else:
            # Load zero once, then store to all locations
            self.emit("\tLDA #$00")
            for op in operands:
                self.emit(f"\tSTA {op}")

    # Load A from (ptr) without relying on the current value of Y.
    def _emit_indirect_load_zero(self, ptr: str) -> None:
        """Emit LDA (ptr) — 65C02 zero-page indirect, 6502 LDY #0 / LDA (ptr),Y."""
        if self.is_65c02:
            self.emit(f"\tLDA ({ptr})")
        else:
            self.emit("\tLDY #$00")
            self.emit(f"\tLDA ({ptr}),Y")

    def _emit_indirect_store_zero(self, ptr: str) -> None:
        """Emit indirect store zero.
        Internal helper used during code generation.
        """
        if self.is_65c02:
            self.emit(f"\tSTA ({ptr})")
        else:
            self.emit("\tLDY #$00")
            self.emit(f"\tSTA ({ptr}),Y")

    # Offset of free bytes in MATH_STACK; the caller gives them back with self._ms_top -= size.
    def _math_stack_reserve(self, size: int) -> int:
        """The program gets only as many bytes as its code uses (_math_stack_size)."""
        offset: int = self._ms_top
        if offset + size > TEMPS["MATH_STACK"]:
            self._raise_error(f"Math stack overflow: requires more than {TEMPS['MATH_STACK'] // 4} slots. Simplify the expression.")
        self._ms_top += size
        return offset

    # Save A, A/X or MATH0 on MATH_STACK, zero-extended to 4 bytes.
    def _math_stack_push(self, width: int) -> None:
        """Counterpart: _math_stack_pop_to_op0()."""
        offset: int = self._math_stack_reserve(4)
        
        if width > 2:
             # 32-bit: source in MATH0
             self.emit(f"\tLDA MATH0")
             self.emit(f"\tSTA MATH_STACK+{offset}")
             self.emit(f"\tLDA MATH0+1")
             self.emit(f"\tSTA MATH_STACK+{offset+1}")
             self.emit(f"\tLDA MATH0+2")
             self.emit(f"\tSTA MATH_STACK+{offset+2}")
             self.emit(f"\tLDA MATH0+3")
             self.emit(f"\tSTA MATH_STACK+{offset+3}")
        else:
             # 8/16-bit: source in A/X
             self.emit(f"\tSTA MATH_STACK+{offset}")
             if width == 2:
                 self.emit(f"\tSTX MATH_STACK+{offset+1}")
             else:
                 self.emit(f"\tLDX #$00")
                 self.emit(f"\tSTX MATH_STACK+{offset+1}")
             # Zero extend
             self.emit(f"\tLDX #$00") 
             self.emit(f"\tSTX MATH_STACK+{offset+2}")
             self.emit(f"\tSTX MATH_STACK+{offset+3}")

    def _math_stack_pop_to_op0(self) -> None:
        """Helper for math stack pop to op0.
        Internal helper used during code generation.
        """
        self._ms_top -= 4
        offset: int = self._ms_top
        
        self.emit(f"\tLDA MATH_STACK+{offset}")
        self.emit(f"\tSTA MATH0")
        self.emit(f"\tLDA MATH_STACK+{offset+1}")
        self.emit(f"\tSTA MATH0+1")
        self.emit(f"\tLDA MATH_STACK+{offset+2}")
        self.emit(f"\tSTA MATH0+2")
        self.emit(f"\tLDA MATH_STACK+{offset+3}")
        self.emit(f"\tSTA MATH0+3")


    def _emit_store_byte_const(self, sym: Symbol, value: int) -> None:
        """Emit store byte const.
        Internal helper used during code generation.
        """
        value &= 0xFF
        asm: str = sym.asm_name()
        if value == 0:
            self._stz(asm)
        else:
            self.emit(f"\tLDA #${value:02X}")
            self.emit(f"\tSTA {asm}")
    
    def _emit_const_bytes_to_addr(self, asm: str, value: int, n_bytes: int) -> None:
        """Emit grouped LDA #byte / STA addr+N stores for a multi-byte constant.

        Groups identical byte values (first-occurrence order) so that equal bytes
        share one LDA.  On 65C02 zero bytes use STZ (no LDA).  Handles 1, 2, or 4
        bytes.  The resulting code never uses LDX/STX so subsequent peephole passes
        (OPT-3 / OPT-5) can eliminate redundant LDA instructions across adjacent stores.
        """
        _grp: dict[int, list[int]] = {}
        for _bi in range(n_bytes):
            _bv = (value >> (_bi * 8)) & 0xFF
            _grp.setdefault(_bv, []).append(_bi)
        for _bv, _offsets in _grp.items():
            if _bv == 0 and self.is_65c02:
                for _bi in _offsets:
                    _d = asm if _bi == 0 else f"{asm}+{_bi}"
                    self.emit(f"\tSTZ {_d}")
            else:
                self.emit(f"\tLDA #${_bv:02X}")
                for _bi in _offsets:
                    _d = asm if _bi == 0 else f"{asm}+{_bi}"
                    self.emit(f"\tSTA {_d}")

    def _emit_store_word_const(self, sym: Symbol, value: int) -> None:
        """Emit store word const.
        Internal helper used during code generation.
        Group bytes by value (first-occurrence order) so lo==hi shares one LDA.
        On 65C02 zero bytes use STZ (no LDA).
        """
        self._emit_const_bytes_to_addr(sym.asm_name(), value & 0xFFFF, 2)

    # var += operand (-= with down); the operand is one byte: a constant or a label.
    def _emit_step(self, var: str, operand: str, size: int, pages: Iterable[str] = (), down: bool = False) -> None:
        """size: how many of the low bytes of var can change (2 for a WORD, up to 4 for a LONG).  The
        higher bytes are touched only after a carry.  pages: variables whose byte 1 changes together
        with byte 1 of var (hidden pointers of loops)."""
        op = "DEC" if down else "INC"
        done: str = self.new_label("INC_WORD")
        by_one: bool = operand == "#$01"
        if not by_one:
            self.emit(f"\tLDA {var}")
            self.emit("\tSEC" if down else "\tCLC")
            self.emit(f"\t{'SBC' if down else 'ADC'} {operand}")
            self.emit(f"\tSTA {var}")
        elif not down:
            self.emit(f"\tINC {var}")
        elif size > 1:
            self.emit(f"\tLDA {var}")
        if size > 1:
            self.emit(f"\t{'BNE' if by_one else 'BCS' if down else 'BCC'} {done}")
        if size == 2:
            for name in [var, *pages]:
                self.emit(f"\t{op} {name}+1")
        elif size > 2 and down:
            skip: list[str] = [self.new_label("INC_WORD") for _ in range(size - 2)]
            for k in range(1, size - 1):
                self.emit(f"\tLDA {var}+{k}")
                self.emit(f"\tBNE {skip[k - 1]}")
            self.emit(f"\tDEC {var}+{size - 1}")
            for k in range(size - 2, 0, -1):
                self.emit(f"{skip[k - 1]}:")
                self.emit(f"\tDEC {var}+{k}")
            for name in pages:
                self.emit(f"\tDEC {name}+1")
        elif size > 2:
            for name in pages:
                self.emit(f"\tINC {name}+1")
            for k in range(1, size):
                self.emit(f"\tINC {var}+{k}")
                if k < size - 1:
                    self.emit(f"\tBNE {done}")
        if size > 1:
            self.emit(f"{done}:")
        if by_one and down:
            self.emit(f"\tDEC {var}")


    # WORD or pointer in memory += constant.
    def _emit_add_const(self, name: str, n: int) -> None:
        """A negative number is subtracted."""
        low, high = abs(n) & 0xFF, abs(n) >> 8 & 0xFF
        if low and not high:
            self._emit_step(name, f"#${low:02X}", 2, down=n < 0)
            return
        op, flag = ("ADC", "CLC") if n >= 0 else ("SBC", "SEC")
        if low:
            self.emit(f"\tLDA {name}")
            self.emit(f"\t{flag}")
            self.emit(f"\t{op} #${low:02X}")
            self.emit(f"\tSTA {name}")
        if high:
            self.emit(f"\tLDA {name}+1")
            if not low:
                self.emit(f"\t{flag}")
            self.emit(f"\t{op} #${high:02X}")
            self.emit(f"\tSTA {name}+1")

    # var = var +- other in place; False when the general code is needed.
    def _gen_step_assign(self, sym: Symbol, t: SemType, other: Expr, down: bool) -> bool:
        """A pointer and a constant, or a value that has only one byte.  A port is read and written as a
        whole."""
        name: str = sym.asm_name()
        n: int | None = self._try_eval_const(other)
        if sym.is_port:
            return False
        if t.is_pointer:
            if n is None:
                return False
            self._emit_add_const(name, (-n if down else n) * t.pointee_size)
            return True
        if t.width == 1:
            if n is None or not 1 <= n <= 3:
                return False
            for _ in range(n):
                self.emit(f"\t{'DEC' if down else 'INC'} {name}")
            return True
        if t.width not in (2, 4) or t.is_struct:
            return False
        value = self._wide_operand_bytes(other, 4, allow_volatile=True)
        if value is None or value[1] is not None or value[0][1:] != ["#$00"] * 3:
            return False
        self._emit_step(name, value[0][0], t.width, down=down)
        return True

    # ---------------------------------------------------------------------------
    # Dead-store elimination (AST level)
    # ---------------------------------------------------------------------------

    def _expr_reads_var(self, expr, name: str) -> bool:
        """Return True if expr reads the variable `name` anywhere in its tree, also in the values of a struct literal."""
        return name.upper().lstrip(":") in self._names_in(expr)

    # True if evaluating expr may read variable `name` without mentioning it.
    def _expr_may_read_indirectly(self, expr, name: str) -> bool:
        """Through a call or a pointer; a local whose address is not taken is out of reach."""
        from ast_nodes import BinaryExpr, UnaryExpr, SubscriptExpr, DerefExpr, FieldAccess, CallExpr, Identifier
        try:
            sym: Symbol = self.current_symtab.lookup(name)
        except KeyError:
            return True
        if sym.proc_name and name not in self.writes.taken_locals:
            return False

        def walk(e) -> bool:
            """True for a call, ptr^, ptr^.field or ptr[i] anywhere in e."""
            if isinstance(e, (CallExpr, DerefExpr)):
                return True
            if isinstance(e, (StructLiteral, ListInit)):
                return any(map(walk, e.values))
            if isinstance(e, ExprInit):
                return walk(e.expr)
            if isinstance(e, BinaryExpr):
                return walk(e.left) or walk(e.right)
            if isinstance(e, UnaryExpr):
                return e.op != UnOp.ADDROF and walk(e.expr)
            if isinstance(e, FieldAccess):
                return e.is_deref or walk(e.object)
            if isinstance(e, SubscriptExpr):
                if not isinstance(e.array, Identifier):
                    return True
                return not self.current_symtab.lookup(e.array.name).is_array or walk(e.index)
            return False
        return walk(expr)

    # True when evaluating an expression has side effects or runs code that can use every temporary.
    def _expr_has_calls(self, expr) -> bool:
        """True when a routine is called, or for PEEK, which can read a hardware register.  LOW(x) …
        LOWW(x) are only a way to write a part of x."""
        from ast_nodes import CallExpr, BinaryExpr, UnaryExpr, SubscriptExpr, DerefExpr, FieldAccess
        if isinstance(expr, CallExpr):
            return expr.name.upper() not in PART_BUILTINS or any(self._expr_has_calls(a) for a in expr.args)
        if isinstance(expr, BinaryExpr):
            return self._expr_has_calls(expr.left) or self._expr_has_calls(expr.right)
        if isinstance(expr, UnaryExpr):
            return self._expr_has_calls(expr.expr)
        if isinstance(expr, SubscriptExpr):
            return self._expr_has_calls(expr.array) or self._expr_has_calls(expr.index)
        if isinstance(expr, DerefExpr):
            return self._expr_has_calls(expr.pointer)
        if isinstance(expr, FieldAccess):
            return self._expr_has_calls(expr.object)
        if isinstance(expr, (StructLiteral, ListInit)):
            return any(map(self._expr_has_calls, expr.values))
        return isinstance(expr, ExprInit) and self._expr_has_calls(expr.expr)

    # Names of the variables in an expression or struct literal.
    @staticmethod
    def _names_in(expr: Expr) -> set[str]:
        """Upper case, without the mark of a global name."""
        names: set[str] = set()
        walk_expr(expr, on_identifier=lambda node: names.add(node.name.upper().lstrip(":")))
        return names

    # True when evaluating an expression can run a routine, also inside of another one.
    def _may_run(self, expr: Expr, routine: str) -> bool:
        """The parameters, the result and the local variables of a routine have fixed addresses: such a call overwrites them."""
        called: set[str] = set()
        walk_expr(expr, on_call_expr=lambda node: called.add(node.name.upper()))
        called -= BUILTIN_CALLS
        reached = self.writes.calls
        return any(name == routine or name not in reached or routine in reached[name] for name in called) or (
            bool(called) and routine in self.writes.called_from_anywhere)

    # True if the LHS identifier is volatile memory (VOLATILE / PORT / fixed address).
    def _lhs_is_port(self, lhs) -> bool:
        """Every write to such a variable must happen (hardware registers, interrupt handlers)."""
        from ast_nodes import Identifier
        if not isinstance(lhs, Identifier):
            return False
        try:
            sym = self.current_symtab.lookup(lhs.name)
            return bool(sym.is_port or sym.is_volatile)
        except KeyError:
            return False

    # True if expr reads volatile memory (VOLATILE / PORT / fixed-address variable or field).
    def _expr_reads_port(self, expr) -> bool:
        """Reading a hardware port has observable side effects (e.g. reading a status
        register clears interrupt flags) and every read of a VOLATILE variable must happen,
        so an expression that touches such memory must not be suppressed by dead-store
        elimination even when the result is immediately overwritten."""
        from ast_nodes import Identifier, BinaryExpr, UnaryExpr, SubscriptExpr, DerefExpr, FieldAccess, CallExpr
        if isinstance(expr, Identifier):
            try:
                sym = self.current_symtab.lookup(expr.name)
                return bool(sym.is_port or sym.is_volatile)
            except KeyError:
                return False
        if isinstance(expr, FieldAccess):
            # The base object (e.g. ACIA in ACIA.STATUS) carries is_port when
            # the struct was declared #port — recurse to catch it via Identifier.
            if isinstance(expr.object, Identifier) and find_enum(self.current_symtab, expr.object.name):
                return False                                    # an enum member is a number
            return self._expr_reads_port(expr.object)
        if isinstance(expr, BinaryExpr):
            return self._expr_reads_port(expr.left) or self._expr_reads_port(expr.right)
        if isinstance(expr, UnaryExpr):
            return self._expr_reads_port(expr.expr)
        if isinstance(expr, SubscriptExpr):
            return self._expr_reads_port(expr.array) or self._expr_reads_port(expr.index)
        if isinstance(expr, DerefExpr):
            return self._expr_reads_port(expr.pointer)
        if isinstance(expr, CallExpr):
            return expr.name.upper() != "SIZEOF" and any(self._expr_reads_port(a) for a in expr.args if a is not None)   # (its argument is a type)
        return False

    def _elim_dead_stores(self, stmts: list) -> list:
        """Eliminate dead stores: if two consecutive AssignStmts target the
        same simple (non-volatile) scalar identifier, and the first is immediately
        followed by the second with no intervening statements, the first store
        is dead and can be removed.

        Rules:
        - LHS must be a bare Identifier (no arrays, struct fields, derefs).
        - The variable must not be volatile (VOLATILE / PORT / fixed address: hardware
          registers and interrupt-shared variables are always written).
        - The RHS must not read volatile memory (reading a port has side effects,
          every read of a VOLATILE variable must happen).
        - We only skip the earlier store when the very next statement is another
          AssignStmt to the same identifier.
        - The overwriting RHS must not read the variable: directly, in a called routine
          or through a pointer.
        """
        from ast_nodes import AssignStmt, Identifier
        if not stmts:
            return stmts
        result: list = []
        i: int = 0
        while i < len(stmts):
            stmt = stmts[i]
            # Check if this assignment is immediately overwritten by the next
            if (
                isinstance(stmt, AssignStmt)
                and isinstance(stmt.lhs, Identifier)
                and i + 1 < len(stmts)
                and isinstance(stmts[i + 1], AssignStmt)
                and isinstance(stmts[i + 1].lhs, Identifier)
                and stmts[i + 1].lhs.name == stmt.lhs.name
                and not self._lhs_is_port(stmt.lhs)                       # skip PORT vars on LHS
                and not self._expr_reads_port(stmt.rhs)                   # skip PORT reads on RHS (side effects)
                and not self._expr_has_calls(stmt.rhs)                    # RHS of skipped store is pure
                and not self._expr_reads_var(stmts[i + 1].rhs, stmt.lhs.name)  # next RHS doesn't read same var
                and not self._expr_may_read_indirectly(stmts[i + 1].rhs, stmt.lhs.name)  # (nor via call / pointer)
            ):
                # Dead store — skip it, emit only a source comment so the
                # debug output still shows what was eliminated.
                self.emit(f"; [dead store eliminated: {stmt.lhs.name} overwritten by next statement]")
                i += 1
                continue
            result.append(stmt)
            i += 1
        return result

    def peephole_optimize(self) -> None:
        """Control-flow optimizations on the text of the code (-O1).

        Tail calls, jumps to the next label, branch threading, code after JMP / RTS,
        unreferenced labels, branch inversion, (zp) addressing.  Everything that depends on
        the values or the liveness of registers, flags and memory belongs to regopt.py, which
        knows both exactly; ASM blocks are hidden by the caller (asm_blocks.py).
        """
        optimized: list[str] = []
        i = 0

        while i < len(self.code):
            line = self.code[i]
            line_stripped = line.strip()
            line_upper = line_stripped.upper()

            # Tail call optimization: JSR followed by RTS -> JMP
            if line_upper.startswith("JSR "):
                parts = line_stripped.split(maxsplit=1)
                if len(parts) == 2:
                    jsr_target = parts[1].strip()
                    
                    # Look ahead for RTS
                    j = i + 1
                    found_rts = False
                    rts_index = -1
                    
                    while j < len(self.code):
                        next_line = self.code[j].strip()
                        next_upper = next_line.upper()
                        
                        # Skip blank lines and comments
                        if not next_line or next_line.startswith(";"):
                            j += 1
                            continue
                        
                        # Stop at labels (potential jump targets)
                        if next_upper.endswith(":"):
                            break
                        
                        # Check if this is RTS
                        if next_upper == "RTS":
                            # Found tail call pattern - replace JSR with JMP
                            found_rts = True
                            rts_index = j
                            break
                        
                        # Stop at any other instruction
                        break
                    
                    if found_rts:
                        # Replace JSR with JMP
                        indent = line[:len(line) - len(line.lstrip())]
                        optimized.append(f"{indent}JMP {jsr_target}\n")
                        # Emit intermediate lines (comments/blanks) but skip the RTS
                        for k in range(i + 1, j + 1):
                            if k != rts_index:
                                optimized.append(self.code[k])
                        i = j + 1
                        continue
            
            # Remove jumps to labels that are reachable by falling through
            # Pattern: JMP target_label when target_label is reached by only labels in between
            if line_upper.startswith("JMP "):
                parts = line_stripped.split(maxsplit=1)
                if len(parts) == 2:
                    jmp_target = parts[1].strip()
                    
                    # Look ahead to find if the target label is reachable by falling through
                    j = i + 1
                    target_found = False
                    only_labels = True
                    jmp_target_upper = jmp_target.upper()
                    
                    while j < len(self.code):
                        next_line = self.code[j].strip()
                        next_upper = next_line.upper()
                        
                        # Skip blank lines and comments
                        if not next_line or next_line.startswith(";"):
                            j += 1
                            continue
                        
                        # Check if this is the target label
                        if next_upper.endswith(":"):
                            label_name = next_upper[:-1].strip()  # Remove the colon
                            if label_name == jmp_target_upper:
                                # Found the target label - safe to remove JMP
                                target_found = True
                                break
                            else:
                                # Different label, keep scanning
                                j += 1
                                continue
                        
                        # If we hit any actual instruction before finding the target, stop
                        if next_line:
                            only_labels = False
                            break
                        
                        j += 1
                    
                    # If we found the target with only labels in between, remove the JMP
                    if target_found and only_labels:
                        i += 1
                        continue
            
            
            # Remove duplicate consecutive comment lines
            if line_stripped.startswith(";"):
                # Check if this comment is identical to the last line added
                if optimized and optimized[-1].strip() == line_stripped:
                    # Skip this duplicate comment
                    i += 1
                    continue

            # Remove blank line right before RTS
            if not line_stripped:
                j = i + 1
                skip_blank = False
                while j < len(self.code):
                    next_line = self.code[j].strip()
                    next_upper = next_line.upper()
                    if not next_line or next_line.startswith(";"):
                        j += 1
                        continue
                    if next_upper == "RTS":
                        skip_blank = True
                    break
                if skip_blank:
                    i += 1
                    continue
            
            # Default: keep the line as-is
            optimized.append(self.code[i])
            i += 1

        # Branch-to-JMP threading — Bxx label where label: JMP target → Bxx target
        # Must run BEFORE branch_inversion so that threaded-away references allow
        # intermediate labels to become unreferenced (enabling inversion in next pass).
        optimized = self._branch_threading(optimized)

        # Labels left unreferenced by branch threading.
        optimized = self._remove_unreferenced_labels(optimized)

        # Dead code after unconditional JMP (re-run after label removal
        # may have exposed new JMP/JMP patterns, e.g. in switch statements).
        optimized = self._eliminate_dead_after_jump(optimized)

        # Branch inversion — Bxx skip; JMP target → B~xx target (when in range).
        optimized = self._branch_inversion(optimized)


        self.code = optimized


    @staticmethod
    def _instr_byte_size(line: str) -> int:
        """Conservative upper-bound byte size of a 6502/65C02 assembly line.
        Returns 0 for blank, comment, equate, and label-definition lines.
        Uses 3 bytes as upper bound for absolute-addressed instructions (safe for
        branch range computation — real size <= estimated size).
        """
        stripped = line.strip()
        if not stripped or stripped.startswith(";"):
            return 0
        code_part = stripped.split(";")[0].strip()
        if not code_part:
            return 0
        # Equate: symbol = value (not a label)
        if "=" in code_part and not code_part.endswith(":"):
            return 0
        # Label definition, possibly with an instruction behind it (ASM blocks)
        label = re.match(r"(?:[A-Za-z_@.][\w$@.]*)?:", code_part)
        if label:
            code_part = code_part[label.end():].strip()
            if not code_part:
                return 0
        parts = code_part.split(None, 1)
        mnemonic = parts[0].upper()
        operand = (parts[1].strip() if len(parts) > 1 else "").split(";")[0].strip()
        if mnemonic == ".ASMBLOCK":
            return int(operand.split(",")[1])       # see asm_blocks.py
        if mnemonic.startswith("."):
            # data directives (ASM blocks, tables): never underestimate
            if mnemonic in (".BYTE", ".BYT", ".WORD", ".ADDR", ".DWORD", ".ASCIIZ", ".DBYT", ".LITERAL"):
                return 4 * (operand.count(",") + 1) + len(operand)
            if mnemonic in (".RES", ".INCBIN", ".INCLUDE", ".ALIGN", ".REPEAT", ".REPT", ".MACRO"):
                return 256          # out of range of any branch
            return 0
        if mnemonic not in KNOWN_OPS and not re.fullmatch(r"(RMB|SMB|BBR|BBS)[0-7]|STP|WAI", mnemonic):
            return 256                  # a macro: out of range of any branch
        # Implied / accumulator: 1 byte
        IMPLIED = {
            "NOP", "TAX", "TAY", "TXA", "TYA", "TSX", "TXS",
            "PHA", "PLA", "PHP", "PLP", "PHX", "PHY", "PLX", "PLY",
            "RTS", "RTI", "BRK", "SEC", "CLC", "SEI", "CLI", "SED", "CLD", "CLV",
            "INX", "DEX", "INY", "DEY",
        }
        if mnemonic in IMPLIED:
            return 1
        if mnemonic in ("ASL", "LSR", "ROL", "ROR") and operand.upper() in ("", "A"):
            return 1
        # Relative branches: 2 bytes
        BRANCHES = {"BCC", "BCS", "BEQ", "BNE", "BMI", "BPL", "BVS", "BVC", "BRA"}
        if mnemonic in BRANCHES:
            return 2
        # Immediate: 2 bytes
        if operand.startswith("#"):
            return 2
        # ZP indirect (addr,X) or (addr),Y: 2 bytes
        if operand.startswith("(") and mnemonic not in ("JMP",):
            return 2
        # JMP absolute / JMP indirect / JSR: 3 bytes
        if mnemonic in ("JMP", "JSR"):
            return 3
        # Everything else: 3 bytes (conservative for absolute addressing)
        # Note: ZP instructions are 2 bytes but we use 3 as safe upper bound
        return 3

    def _remove_unreferenced_labels(self, code: list[str]) -> list[str]:
        """Remove unreferenced compiler-internal labels (__ZAP_* only).

        Only __ZAP_* labels are candidates for removal.  All other labels
        (user symbols, math routines, ASM block labels) are kept unconditionally.
        Labels inside ASM blocks are never touched.
        """
        refs: Counter[str] = label_references(code)

        # Remove only unreferenced __ZAP_* labels; skip ASM blocks entirely
        result: list[str] = []
        for ln in code:
            stripped = ln.split(";")[0].strip()
            if stripped.endswith(":") and " " not in stripped[:-1]:
                lbl = stripped[:-1]
                if lbl.startswith("__ZAP_") and refs.get(lbl, 0) == 0:
                    continue  # drop unreferenced internal label
            result.append(ln)
        return result

    def _branch_threading(self, code: list[str]) -> list[str]:
        """Thread branches that target a label immediately followed by JMP.

        Pattern:
          Bxx some_label       ; conditional branch to a trampoline
          ...
          some_label:
          JMP far_target       ; the trampoline just jumps elsewhere

        When far_target is within relative branch range (+-127 bytes),
        replace Bxx some_label with Bxx far_target, short-circuiting
        the trampoline.  The label may become unreferenced and will be
        cleaned up by the unreferenced-label pass.
        """
        BRANCH_OPS = {"BEQ", "BNE", "BCC", "BCS", "BMI", "BPL", "BVS", "BVC"}

        def _label_name(s: str) -> str | None:
            stripped = s.strip().split(";")[0].strip()
            if stripped.endswith(":") and " " not in stripped[:-1]:
                return stripped[:-1]
            return None

        def _is_transparent(s: str) -> bool:
            stripped = s.strip().split(";")[0].strip()
            if not stripped:
                return True
            if "=" in stripped and not stripped.endswith(":"):
                return True
            return False

        # Phase 1: Build map of label → JMP target for trampoline labels
        # A trampoline label is one immediately followed by JMP (skipping transparent lines)
        trampoline_map: dict[str, str] = {}
        for i, ln in enumerate(code):
            lbl = _label_name(ln)
            if lbl:
                # Find next non-transparent instruction after label
                j = i + 1
                while j < len(code) and _is_transparent(code[j]):
                    j += 1
                if j < len(code):
                    jstripped = code[j].strip().split(";")[0].strip()
                    jparts = jstripped.split(None, 1)
                    if (len(jparts) == 2 and jparts[0].upper() == "JMP"
                            and not jparts[1].strip().startswith("(")):
                        trampoline_map[lbl] = jparts[1].strip()

        if not trampoline_map:
            return code

        # Phase 2: Compute cumulative byte offsets for range checking
        cum: list[int] = []
        tot = 0
        for ln in code:
            cum.append(tot)
            tot += self._instr_byte_size(ln)

        # Build label → line index map
        label_pos: dict[str, int] = {}
        for i, ln in enumerate(code):
            lbl = _label_name(ln)
            if lbl:
                label_pos[lbl] = i

        # Phase 3: Replace Bxx trampoline_label with Bxx far_target when in range
        result: list[str] = []
        for i, ln in enumerate(code):
            stripped = ln.strip().split(";")[0].strip()
            parts = stripped.split(None, 1)
            if len(parts) == 2:
                mn = parts[0].upper()
                target = parts[1].strip()
                if mn in BRANCH_OPS and target in trampoline_map:
                    far_target = trampoline_map[target]
                    # Check if far_target is within branch range
                    if far_target in label_pos:
                        far_idx = label_pos[far_target]
                        branch_byte = cum[i] if i < len(cum) else 0
                        target_byte = cum[far_idx] if far_idx < len(cum) else 0
                        displacement = target_byte - (branch_byte + 2)
                        if -128 <= displacement <= 127:
                            indent = ln[:len(ln) - len(ln.lstrip())]
                            result.append(f"{indent}{mn} {far_target}")
                            continue
            result.append(ln)
        return result

    def _eliminate_dead_after_jump(self, code: list[str]) -> list[str]:
        """Remove unreachable instructions after unconditional JMP/RTS/RTI.

        Stops at labels (which may be branch targets) and ASM block markers.
        Preserves equate lines (symbol definitions used elsewhere).
        """
        result: list[str] = []
        i = 0
        while i < len(code):
            ln = code[i]
            s = ln.strip()
            result.append(ln)
            if s:
                su = s.split(";")[0].strip().upper()
                if (su == "RTS" or su == "RTI"
                        or (su.startswith("JMP ") and "(" not in su)):
                    # Skip dead code until next label or section boundary
                    i += 1
                    while i < len(code):
                        dl = code[i].strip()
                        dc = dl.split(";")[0].strip()
                        if dc.endswith(":") and " " not in dc.split(":")[0]:
                            break  # label — stop
                        if dl.startswith("; -- Procedure ") or dl.startswith("; -- Function "):
                            break
                        if dc.upper().startswith(".SEGMENT"):
                            break
                        if dl.startswith(".ASMBLOCK"):
                            break       # may contain labels
                        # Keep equate lines
                        if dc and "=" in dc and not dc.endswith(":"):
                            result.append(code[i])
                        i += 1
                    continue
            i += 1
        return result


    # JMP label → BRA label when the label is near (65C02): one byte less, equally fast.
    def short_jumps(self, code: list[str]) -> list[str]:
        """The last pass, the others know only JMP.  ASM blocks are hidden (asm_blocks.py).  The sizes are
        upper bounds, and every replacement makes the distances shorter."""
        if not self.is_65c02:
            return code
        position: dict[str, int] = {}
        starts: list[int] = []
        total = 0
        for line in code:
            starts.append(total)
            label = re.match(r"(\w+):", line)
            if label:
                position[label[1]] = total
            total += self._instr_byte_size(line)
        result: list[str] = []
        for line, start in zip(code, starts):
            jump = re.match(r"(\s*)JMP (\w+)", line)
            near = jump is not None and jump[2] in position and -128 <= position[jump[2]] - (start + 2) <= 127
            result.append(f"{jump[1]}BRA {jump[2]}{line[jump.end():]}" if jump is not None and near else line)
        return result

    def _branch_inversion(self, code: list[str]) -> list[str]:
        """Fifth-pass peephole: invert short-branch-over-JMP patterns.

        Pattern:  Bxx skip_label    (conditional branch)
                  JMP far_target    (unconditional jump)
        skip_label:
                  ...

        When far_target is within +-127 bytes of the branch instruction, replace with:
                  B~xx far_target   (negated conditional branch directly to target)
        skip_label:                 (kept unless it becomes unreferenced)
                  ...

        Also removes unreferenced labels, which enables OPT-8 to eliminate
        reload patterns in switch dispatch (OPT-12 emerges automatically).

        Byte distance is computed using _instr_byte_size() with conservative
        upper bounds — if estimated distance <= 127, actual distance is also <= 127.
        """
        BRANCH_NEGATE = self._BRANCH_NEGATED
        BRANCH_MNEMONICS = set(BRANCH_NEGATE.keys())

        def _label_name(s: str) -> str | None:
            """Extract label name from a label definition line, or None."""
            stripped = s.strip()
            code_p = stripped.split(";")[0].strip()
            if code_p.endswith(":") and " " not in code_p.split(":")[0]:
                return code_p[:-1]
            return None

        def _is_transparent(s: str) -> bool:
            stripped = s.strip()
            c = stripped.split(";")[0].strip()
            if not c:
                return True
            if "=" in c and not c.endswith(":"):
                return True  # equate
            return False

        result: list[str] = list(code)  # work on a copy

        changed = True
        while changed:
            changed = False
            new_result: list[str] = []
            # Recompute cumulative offsets for current result
            cum: list[int] = []
            tot = 0
            for ln in result:
                cum.append(tot)
                tot += self._instr_byte_size(ln)

            # Recount label refs in current result
            cur_refs: Counter[str] = label_references(result)

            i = 0
            while i < len(result):
                ln = result[i]

                # Check for Bxx pattern
                stripped = ln.strip().split(";")[0].strip()
                parts = stripped.split(None, 1)
                if len(parts) == 2:
                    mn = parts[0].upper()
                    skip_lbl = parts[1].strip()
                    if mn in BRANCH_MNEMONICS and not skip_lbl.startswith("("):
                        # Find next non-transparent line
                        j = i + 1
                        while j < len(result) and _is_transparent(result[j]):
                            j += 1
                        if j < len(result):
                            jstripped = result[j].strip().split(";")[0].strip()
                            jparts = jstripped.split(None, 1)
                            if (len(jparts) == 2 and jparts[0].upper() == "JMP"
                                    and not jparts[1].strip().startswith("(")):
                                far_target = jparts[1].strip()
                                # Find the label right after the JMP
                                k = j + 1
                                while k < len(result) and _is_transparent(result[k]):
                                    k += 1
                                if k < len(result) and _label_name(result[k]) == skip_lbl:
                                    # Compute byte distance: branch -> far_target
                                    far_pos = -1
                                    for fi, fln in enumerate(result):
                                        if _label_name(fln) == far_target:
                                            far_pos = fi
                                            break
                                    if far_pos >= 0:
                                        branch_byte_pos = cum[i] if i < len(cum) else 0
                                        target_byte_pos = cum[far_pos] if far_pos < len(cum) else 0
                                        # Displacement: target - (branch_instr + 2)
                                        # Branch is 2 bytes; displacement from end of branch instr
                                        displacement = target_byte_pos - (branch_byte_pos + 2)
                                        if -128 <= displacement <= 127:
                                            # Safe to invert!
                                            negated_branch = BRANCH_NEGATE[mn]
                                            indent = ln[:len(ln) - len(ln.lstrip())]
                                            new_result.append(f"{indent}{negated_branch} {far_target}\n")
                                            # Skip transparent lines between Bxx and JMP
                                            for ti in range(i + 1, j):
                                                if _is_transparent(result[ti]):
                                                    new_result.append(result[ti])
                                            # Skip the JMP line
                                            # Emit skip_label: only if still referenced by others
                                            # Decrement its ref count
                                            new_ref_count = cur_refs.get(skip_lbl, 0) - 1
                                            # Skip transparent lines between JMP and skip_label:
                                            for ti in range(j + 1, k):
                                                if _is_transparent(result[ti]):
                                                    new_result.append(result[ti])
                                            # Emit skip_label: if still referenced
                                            if new_ref_count > 0:
                                                new_result.append(result[k])
                                            # Skip it otherwise
                                            i = k + 1
                                            changed = True
                                            continue

                new_result.append(ln)
                i += 1

            result = new_result

        return result

    def legalize_illegal_ops(self) -> None:
        """Ensure emitted code is assemblable even without peephole optimizations.

        Currently replaces illegal 'OP X' sequences with a safe temp-based variant.
        """
        legalized: list[str] = []
        i = 0
        while i < len(self.code):
            line_upper: str = self.code[i].strip().upper()
            if line_upper.endswith(" X"):
                parts: list[str] = line_upper.split()
                if len(parts) == 2 and parts[1] == "X":
                    op: str = parts[0]
                    if op in {"ORA", "AND", "EOR", "ADC", "SBC", "CMP"}:
                        legalized.append(self._rewrite_internal_names("\tSTX TMP4"))
                        legalized.append(self._rewrite_internal_names(f"\t{op} TMP4"))
                        i += 1
                        continue
            legalized.append(self.code[i])
            i += 1
        self.code = legalized

    def _declare_temp(self, name: str, base: str = "WORD") -> Symbol:
        """Helper for declare temp.
        Internal helper used during code generation.
        """
        # insert into current symbol table (local if inside proc, else global)
        target: SymbolTable | None = getattr(self.current_symtab, "local", None)
        if target is None:
            target = self.current_symtab
        existing = target._symbols.get(target._key(name))
        if existing is not None:
            return existing
        sym = Symbol(
            name=name,
            type=SemType(base, False),
            is_const=False,
            const_value=None,
            is_array=False,
            init=None,
            address=None,
            is_volatile=False,
            proc_name="",
            is_generated=True
        )
        # attach procedure name if available for proper ASM naming
        proc_name: str = getattr(target, "_proc_name", "")
        if proc_name:
            sym.proc_name = proc_name
        target._symbols[target._key(sym.name)] = sym
        return sym


    def gen_file_header(self) -> None:
        """Generate file header.
        Internal helper used during code generation.
        """
        self.emit(f"; Generated by Zap Compiler {__version__}")
        cmd: str = self.command_line if self.command_line else "(command line not provided)"
        self.emit(f"; Command: {cmd}")
        if self.pruned_procs:
            removed: str = ", ".join(sorted(self.pruned_procs))
            self.emit(f"; Optimized out unused procedures (definitions and calls removed): {removed}")
        self.emit("; ==============================")
        self.emit("")
        # Names that code outside of this program can use: a comment for the optimizer (asm_flow.py), which
        # assumes nothing about their callers.  It is removed from the final output.
        exports: Any | None = getattr(self, 'exports', None)
        if exports:
            exports_list: str = ", ".join(sorted(self.asm_symbol_name(name) for name in exports))
            # Comment format: ; ZAP_EXPORTS name, name
            self.emit(f"; ZAP_EXPORTS {exports_list}")
            self.emit("")
        self.emit(".DEBUGINFO +  ; Enable debug information for symbol names")
        # Instruction set for ca65.  A CPU chosen on its command line that has more instructions
        # than the 65C02 (w65c02, 65816) is kept: user ASM blocks may need it.
        if self.is_65c02:
            self.emit('.IFP02')
            self.emit('.SETCPU "65C02"')
            self.emit('.ENDIF')
        else:
            self.emit('.SETCPU "6502"')
        self.emit("; ---------------------------------------------------------------------------")
        self.emit("; ---------------------------------------------------------------------------")
        self.emit(".FEATURE\tdollar_in_identifiers")
        self.emit("")
        #self.emit(".include \"macros.inc\"")
        #self.emit(".include \"variables.inc\"\n")

    def gen_file_footer(self) -> None:
        """Generate file footer.
        Internal helper used during code generation.
        """
        # Ensure runtime helpers and data live in CODE segment.
        # Math/copy routines are emitted BEFORE constant data so that
        # disassemblers don't try to decode .byte data as instructions.
        self.emit("")
        self.emit("")
        self.emit("; ---------------------------------------------------------------------------")
        self.emit(f".segment \"{self.seg_code}\"")
        for n in [0, *self.contexts.numbers()]:
            previous: int = self.use_context(n)
            start: int = len(self.code)
            self._gen_copy_bytes16_routine()
            self._gen_memcmp_routine()
            self._gen_math_routines()
            self.code[start:] = rename_runtime(self.code[start:], n)
            self.use_context(previous)
        self._gen_string_data()
        self.emit("\n; End of file")

    def _gen_copy_bytes16_routine(self) -> None:
        """16-bit length byte copy routine for arrays larger than 255 bytes."""
        if not self.copy_bytes16_needed:
            return

        self.used_temps.update({"TMP0", "TMP1", "TMP2", "TMP3", "TMP4"})

        self.emit("; __ZAPC_FOOTER_BLOCK__")
        self.emit("; ------------------------------")
        self.emit("; 16-bit byte copy routine")
        self.emit("; Inputs: TMP0/TMP0+1=src, TMP2/TMP2+1=dst, TMP4=count_lo, TMP4+1=count_hi")
        self.emit("; Clobbers: A, X, Y, TMP4+1")
        self.emit("COPY_BYTES16:")
        self.emit("\tLDY #$00")
        self.emit("CB16_OUTER:")
        self.emit("\tLDA TMP4+1")
        self.emit("\tBEQ CB16_PARTIAL")
        self.emit("; Copy one full 256-byte page")
        self.emit("CB16_PAGE:")
        self.emit("\tLDA (TMP0),Y")
        self.emit("\tSTA (TMP2),Y")
        self.emit("\tINY")
        self.emit("\tBNE CB16_PAGE")
        self.emit("\tINC TMP0+1")
        self.emit("\tINC TMP2+1")
        self.emit("\tDEC TMP4+1")
        self.emit("\tJMP CB16_OUTER")
        self.emit("CB16_PARTIAL:")
        self.emit("\tLDX TMP4")
        self.emit("\tBEQ CB16_DONE")
        self.emit("CB16_PARTIAL_LOOP:")          # the rest counted in X: 18 cycles per byte
        self.emit("\tLDA (TMP0),Y")
        self.emit("\tSTA (TMP2),Y")
        self.emit("\tINY")
        self.emit("\tDEX")
        self.emit("\tBNE CB16_PARTIAL_LOOP")
        self.emit("CB16_DONE:")
        self.emit("\tRTS\n")

    def _gen_memcmp_routine(self) -> None:
        """Memory compare routine for struct == / != comparisons (up to 255 bytes)."""
        if not self.memcmp_needed:
            return

        self.used_temps.update({"TMP0", "TMP1", "TMP2", "TMP3"})

        self.emit("; __ZAPC_FOOTER_BLOCK__")
        self.emit("; ------------------------------")
        self.emit("; MEMCMP: compare up to 255 bytes at two addresses")
        self.emit("; Inputs: TMP0/TMP0+1=addr1, TMP2/TMP2+1=addr2, X=len (1..255)")
        self.emit("; Output: Z=1 if equal, Z=0 if different")
        self.emit("; Clobbers: A, X, Y")
        self.emit("MEMCMP:")
        self.emit("\tLDY #$00")
        self.emit("MEMCMP_LOOP:")
        self.emit("\tLDA (TMP0),Y")
        self.emit("\tCMP (TMP2),Y")
        self.emit("\tBNE MEMCMP_DONE")
        self.emit("\tINY")
        self.emit("\tDEX")
        self.emit("\tBNE MEMCMP_LOOP")
        self.emit("; all bytes matched; DEX left Z=1")
        self.emit("MEMCMP_DONE:")
        self.emit("\tRTS\n")

    def _gen_string_data(self) -> None:
        """Generate string literal data in code segment"""
        if not self.string_literals and not self.array_literals and not self.jump_tables:
            return
        
        self.emit("")
        self.emit("")
        self.emit("; ---------------------------------------------------------------------------")                
        self.emit("; Constant Data")
        
        # Generate string data
        for content, label in self.string_literals.items():
            self.emit(f"{label}:")
            # Emit string as .byte with readable mixed ASCII-string/hex format
            self.emit(self._str_to_asm_directive(content))
        
        for label, targets in self.jump_tables:
            self.emit(f"{label}:")
            for k in range(0, len(targets), 8):
                self.emit("\t.word " + ", ".join(targets[k:k + 8]))

        # Generate array data
        for (data_tuple, data_type), label in self.array_literals.items():
            self.emit(f"{label}:")
            if data_type == "WORD":
                # WORD array - emit as .word directives
                self.emit("\t.word " + ", ".join(f"${v & 0xFFFF:04X}" if isinstance(v, int) else v for v in data_tuple))
            elif data_type == "LONG":
                # LONG array - emit each element as 4 bytes in little-endian order
                self._emit_data_bytes([b for v in data_tuple for b in self._data_bytes(v, 4)])
            else:
                self._emit_data_bytes([v & 0xFF if isinstance(v, int) else v for v in data_tuple])
        
        self.emit("")
    
    # .byte directive.
    def _emit_data_bytes(self, values: list[int | str]) -> None:
        """Numbers and assembler expressions."""
        self.emit("\t.byte " + ", ".join(f"${v:02X}" if isinstance(v, int) else v for v in values))

    def _gen_string_copy(self, dst_sym, src_sym) -> None:
        """Generate code to copy a source array into a destination array.

        Supports BYTE, WORD, and LONG arrays.
        """
        total_bytes: int = dst_sym.get_total_array_size()
        if total_bytes == 0:
            self._raise_error(f"Cannot copy array '{dst_sym.name}': size is unknown")

        self._emit_block_copy(self._get_label_for_symbol(src_sym), self._get_label_for_symbol(dst_sym), total_bytes)

    # Scalars of the initializer list of a variable or constant: (byte offset, type, expression) in memory order.
    def _init_slots(self, sym: Symbol) -> list[Slot]:
        """The semantic analysis has checked the initializer; every size is known."""
        return init_slots(sym.init, sym.type, sym.array_dims or [], self.struct_registry)

    # Values of a constant array or struct: numbers and addresses that are known before the program runs.
    def check_constant_data(self, sym: Symbol) -> None:
        """Also for constants that nothing uses; their data are never generated."""
        if sym.is_const and isinstance(sym.init, ListInit):
            for _offset, t, expr in self._init_slots(sym):
                self._init_scalar(expr, t)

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
            self.emit("\tTXA")
            self.emit("\tPHA")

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

    _MAX_STACKED_STRUCT = 64        # bytes; the stack has 256 for the whole program

    # Struct value → CPU stack.
    def _push_struct(self, src: Expr, size: int) -> None:
        """For an argument that waits until the other ones are evaluated."""
        if size > self._MAX_STACKED_STRUCT:
            self._raise_error(f"A struct argument with {size} bytes cannot wait on the stack while another argument calls the same routine: "
                              "store the result of that call in a variable first", src)
        prev: bool = self._volatile_access
        self._volatile_access = prev or self._is_volatile_data_access(src)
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
        self._volatile_access = prev

    # Values of a list that are known only when the program runs → CPU stack.
    def _push_slots(self, slots: list[Slot]) -> None:
        """Constants need not wait."""
        for _offset, t, expr in slots:
            self._gen_arg_value(expr, t)
            self._push_value(t.width)

    # Store the values of an initializer list at the label `dest`.
    def _emit_init_slots(self, dest: str, slots: list[Slot], in_use: Callable[[Expr], bool] = lambda value: False) -> None:
        """Every value is evaluated like the right side of an assignment to its element or field; more than
        8 constant bytes in a row are copied from ROM.  in_use(value): evaluating it reads or changes the destination.  Then all
        values are evaluated before the first one is stored; the same for a call that comes back to this routine."""
        values: list[Slot] = [slot for slot in slots if self._linker_constant(slot[2]) is None]
        routine: str = self.writes.routine            # empty for global variables
        waiting: bool = any(slot is not slots[0] and (in_use(slot[2]) or bool(routine) and self._may_run(slot[2], routine)) for slot in values)
        if waiting:
            self._push_slots(values[:-1])
            offset, t, expr = values[-1]
            self._emit_init_value(self._label_plus(dest, offset), t, expr)
            for offset, t, _expr in reversed(values[:-1]):
                self._pop_to_label(self._label_plus(dest, offset), t.width)
        self._store_slots(dest, slots, waiting)

    # The values of a list one after the other.
    def _store_slots(self, dest: str, slots: list[Slot], only_constants: bool) -> None:
        """only_constants: the other values are stored already."""
        for constant, group in groupby(slots, key=lambda slot: self._linker_constant(slot[2]) is not None):
            run: list[Slot] = list(group)
            start, size = run[0][0], run[-1][0] + run[-1][1].width - run[0][0]
            if constant and size > 8:
                image = self._slots_image([(offset - start, t, expr) for offset, t, expr in run], size)
                self._emit_block_copy(self._data_label(image, "BYTE"), self._label_plus(dest, start), size)
                continue
            for offset, t, expr in () if only_constants and not constant else run:
                self._emit_init_value(self._label_plus(dest, offset), t, expr)

    # Byte image of constant initializer values.
    def _slots_image(self, slots: list[tuple[int, SemType, Expr]], size: int) -> list[int | str]:
        """Bytes without an initializer are 0."""
        image: list[int | str] = [0] * size
        for offset, t, expr in slots:
            width: int = t.width
            image[offset:offset + width] = self._data_bytes(self._init_scalar(expr, t), width)
        return image

    # Bytes of one value of initialized data.
    @staticmethod
    def _data_bytes(value: int | str, width: int) -> list[int | str]:
        """A string is an address for the linker, or one byte of it (then width is 1)."""
        if isinstance(value, int):
            return [(value >> (8 * k)) & 0xFF for k in range(width)]
        return [value] if width == 1 else [f"<{value}", f">{value}", 0, 0][:width]

    # Label of initialized data in ROM (equal data are stored once).
    def _data_label(self, values: Sequence[int | str], dtype: str) -> str:
        """dtype: element size of the directive (BYTE / WORD / LONG)."""
        key: tuple[tuple[int | str, ...], str] = (tuple(values), dtype)
        if key not in self.array_literals:
            self.array_id += 1
            self.array_literals[key] = f"__ARRAY_DATA_{self.array_id}"
        return self.array_literals[key]

    # ROM data label of a const array or const struct.
    def _const_data_label(self, sym: Symbol) -> str:
        """The names in the initializer belong to the scope of the declaration: a constant or a variable
        of the routine that uses a global array must not hide them."""
        with self.scope(self.current_symtab if sym.proc_name else getattr(self.current_symtab, "parent", self.current_symtab)):
            return self._initialized_data(sym)

    # Data of a const array or const struct in the current scope.
    def _initialized_data(self, sym: Symbol) -> str:
        """Elements are laid out by their declared types; behind a string the array is filled with 0."""
        t: SemType = sym.type
        if isinstance(sym.init, StringInit):
            if t.base != "BYTE" or t.is_pointer:
                self._raise_error("String init only supported for byte arrays")
            text: list[int] = [ord(ch) for ch in sym.init.value] + [0]
            return self._data_label(text + [0] * (sym.get_total_array_size() - len(text)), "BYTE")
        if not isinstance(sym.init, ListInit):
            self._raise_error(f"Const {'array' if sym.is_array else 'struct'} '{sym.name}' has no initialization")
        slots = self._init_slots(sym)
        if t.is_struct and not t.is_pointer:
            return self._data_label(self._slots_image(slots, t.width * prod(sym.array_dims or [])), "BYTE")
        return self._data_label([self._init_scalar(expr, st) for _off, st, expr in slots], "WORD" if t.is_pointer else t.base.upper())

    # Value of one constant initializer.
    def _init_scalar(self, value: Expr, t: SemType) -> int | str:
        """Literals, constants, enum members and expressions of them; a string for the address of a variable
        or routine (or LOW() / HIGH() of it), which only the linker knows."""
        n: int | str | None = self._linker_constant(value)
        if n is None:
            self._raise_error("Initializer of constant data must be a constant expression", value)
        if isinstance(n, str) and t.width == 1 and n[0] not in "<>":
            self._raise_error("An address does not fit into a BYTE, use LOW() or HIGH()", value)
        return n if isinstance(n, str) else fitting_value(n, t.width, value)

    # Value that is known without running the program: a number or an assembler expression, else None.
    def _linker_constant(self, expr: Expr) -> int | str | None:
        """See _static_address()."""
        n: int | None = self._try_eval_const(expr)
        if n is not None:
            return n
        static: list[str] | None = self._static_operand(expr)
        if static is None:
            return None
        if static[0][1] == "$":
            return sum(int(o[2:], 16) << 8 * k for k, o in enumerate(static))
        return static[0][1:] if len(static) == 1 else static[0][2:]

    # Copy `size` bytes; src and dst are labels or "(pointer)" with a pointer in zero page.
    def _emit_block_copy(self, src: str, dst: str, size: int) -> None:
        """Up to 4 bytes are copied one by one, up to 256 in a loop, which is shorter than a call with
        its arguments: up to 128 bytes it counts down (without a comparison), except for volatile
        objects.  COPY_BYTES16 takes the length in TMP4/TMP4+1."""
        hardware = self.volatile_labels | self.port_labels | self.fixed_address_labels
        ordered: bool = self._volatile_access or any(
            place[0] == "$" or re.split(r"[+\-]", place)[0] in hardware for place in (src, dst))
        static: bool = "(" not in (src[0], dst[0])
        if static and size <= 4:
            for k in range(size):
                self.emit(f"\tLDA {self._label_plus(src, k)}")
                self.emit(f"\tSTA {self._label_plus(dst, k)}")
            return
        if size <= 256:
            r, down = "X" if static else "Y", size <= 128 and not ordered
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
        for place, tmp in ((dst, "TMP2"), (src, "TMP0")):       # (dst can be in TMP0)
            name: str = place.strip("()")
            if name != tmp:
                self.emit(f"\tLDA {name if place[0] == '(' else f'#<{name}'}")
                self.emit(f"\tSTA {tmp}")
                self.emit(f"\tLDA {f'{name}+1' if place[0] == '(' else f'#>{name}'}")
                self.emit(f"\tSTA {tmp}+1")
        self.copy_bytes16_needed = True
        self.emit(f"\tLDA #${size & 0xFF:02X}")
        self.emit("\tSTA TMP4")
        self.emit(f"\tLDA #${size >> 8:02X}")
        self.emit("\tSTA TMP4+1")
        self.emit("\tJSR COPY_BYTES16")

    # String as the initial value of a BYTE array; the rest of the array is 0.
    def _emit_string_init(self, sym: Symbol, content: str) -> None:
        """A short rest is a part of the copied data."""
        text: list[int] = self._str_to_bytes(content) + [0]
        dest, rest = sym.asm_name(), sym.get_total_array_size() - len(text)
        if len(text) + rest <= 4:
            for k, code in enumerate(text + [0] * rest):
                self.emit(f"\tLDA #${code:02X}")
                self.emit(f"\tSTA {self._label_plus(dest, k)}")
        elif 0 < rest <= 8:
            self._emit_block_copy(self._data_label(text + [0] * rest, "BYTE"), dest, len(text) + rest)
        else:
            self._emit_block_copy(self._string_label(content), dest, len(text))
            if rest:
                self._emit_clear(self._label_plus(dest, len(text)), rest)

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
        place: str | None = self._block_place(e)
        if place is not None:
            return place
        mode, name, off = self._gen_location(e, 2, address=True)
        if mode == "abs":
            return self._label_plus(name, off)
        if not off:
            return f"({name})"
        self._emit_address_ax(mode, name, off)
        self.emit("\tSTA TMP0")
        self.emit("\tSTX TMP0+1")
        return "(TMP0)"

    # Addresses of two objects → TMP0 (first) and TMP2 (second).
    def _gen_two_addresses(self, first: Expr, second: Expr | str) -> None:
        """second may be a label.  An address that has to be computed is computed before the
        constant ones are loaded, because index expressions may use both temporaries."""
        places = [self._block_place(first), self._block_place(second)]
        labels: list[str | None] = [None if place is None or place[0] == "(" else place for place in places]
        if labels[0] is None:
            self._gen_address_value(first)
            if labels[1] is None and self._gen_with_saved_left(True, lambda: self._gen_address_value(cast(Expr, second))):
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
    def _struct_bytes(self, e: Expr | str, size: int) -> tuple[list[str], tuple[Expr, int] | None] | None:
        """None when a pointer is needed."""
        place: str | None = self._block_place(e)
        if place is not None:
            return None if place[0] == "(" else ([self._label_plus(place, k) for k in range(size)], None)
        if not isinstance(e, SubscriptExpr) or not isinstance(e.array, Identifier) or not self._is_byte_index(e.index):
            return None
        sym: Symbol = self.current_symtab.lookup(e.array.name)
        if self._small_struct_size(sym) is None:
            return None
        index, c = self.loops.split_index(e.index, size, sym)
        return [f"{self._label_plus(sym.asm_name(), c * size + k)},{{R}}" for k in range(size)], (index, size)

    _MAX_UNROLLED_STRUCT = 6        # bytes; longer ones are copied by the loop of _emit_block_copy()

    # Copy a short struct byte by byte when an index register is enough; False when it is not.
    def _gen_short_struct_copy(self, dst: Expr | str, src: Expr | str, size: int) -> bool:
        """s = ps[i], ps[i] = s, ps[i] = ps[j] with a small array: no address in TMP0."""
        if size > self._MAX_UNROLLED_STRUCT:
            return False
        operands = [self._struct_bytes(e, size) for e in (src, dst)]
        if operands[0] is None or operands[1] is None or operands[0][1] is operands[1][1] is None:
            return False
        if any(index is not None and self._expr_has_calls(index[0]) for _, index in (operands[0], operands[1])):
            return False                    # (the order of evaluation)
        regs = self._setup_wide_indices([index for _, index in (operands[0], operands[1])])
        if regs is None:
            return False
        for a, b in zip(operands[0][0], operands[1][0]):
            self.emit(f"\tLDA {a.replace('{R}', regs[0])}")
            self.emit(f"\tSTA {b.replace('{R}', regs[1])}")
        return True

    # Copy a struct value (variable, element, field, p^, function result) to a destination.
    def _gen_struct_copy(self, dst: Expr | str, src: Expr | str, struct_info: StructInfo) -> None:
        """dst: an lvalue or the label of the destination; src: a struct value or a label."""
        if self._gen_short_struct_copy(dst, src, struct_info.size):
            return
        places: list[str | None] = [self._block_place(src), self._block_place(dst)]
        if places[1] is None and places[0] is not None and places[0][0] == "(" and self._expr_has_calls(dst):
            places[0] = None                # (the call can change the pointer)
        if places[0] is None and places[1] is None:
            self._gen_two_addresses(cast(Expr, src), dst)
            places = ["(TMP0)", "(TMP2)"]
        elif None in places:
            k: int = places.index(None)
            places[k] = self._gen_block_place(cast(Expr, (src, dst)[k]))
        prev: bool = self._volatile_access
        self._volatile_access = prev or not isinstance(src, str) and self._is_volatile_data_access(src)
        self._emit_block_copy(cast(str, places[0]), cast(str, places[1]), struct_info.size)
        self._volatile_access = prev

    def _gen_math_routines(self) -> None:
        """Generate runtime math routines for *, /, %"""
        if not self.math_routines_needed:
            return

        needed: set[str] = set(self.math_routines_needed)

        def emit_mul8() -> None:
            """Emit mul8.
            Internal helper used during code generation.
            """
            self.emit("; MUL8: 8x8=16 multiply")
            self.emit("; Input: MATH0 (multiplicand), MATH1 (multiplier)")
            self.emit("; Output: MATH0=product (low word), MATH0+2/+3 cleared")
            self.emit("MUL8:")
            self.emit("\tLDA MATH0")
            self.emit("\tSTA TMP0")
            self._stz("TMP0+1")
            self.emit("\tLDA MATH1")
            self.emit("\tSTA TMP1")
            self._stz_multiple(["MATH0", "MATH0+1", "MATH0+2", "MATH0+3"])
            self.emit("\tLDX #$08")
            self.emit("MUL8_LOOP:")
            self.emit("\tLSR TMP1")
            self.emit("\tBCC MUL8_SKIP")
            self.emit("\tLDA MATH0")
            self.emit("\tCLC")
            self.emit("\tADC TMP0")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tADC TMP0+1")
            self.emit("\tSTA MATH0+1")
            self.emit("MUL8_SKIP:")
            self.emit("\tASL TMP0")
            self.emit("\tROL TMP0+1")
            self.emit("\tDEX")
            self.emit("\tBNE MUL8_LOOP")
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
            self.emit("\tRTS")

        def emit_mul16_8() -> None:
            """Emit mul16 8.
            Internal helper used during code generation.
            """
            self.emit("; MUL16_8: 16x8 multiply, low 16 bits of the product")
            self.emit("; Input: MATH0 low word (multiplicand), MATH1 low byte (multiplier)")
            self.emit("; Output: MATH0=product (low word; the multiplicand is shifted in 16 bits)")
            self.emit("MUL16_8:")
            self.emit("\tLDA MATH0")
            self.emit("\tSTA TMP0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tSTA TMP0+1")
            self.emit("\tLDA MATH1")
            self.emit("\tSTA TMP1")
            self._stz_multiple(["MATH0", "MATH0+1", "MATH0+2", "MATH0+3"])
            self.emit("\tLDX #$08")
            self.emit("MUL16_8_LOOP:")
            self.emit("\tLSR TMP1")
            self.emit("\tBCC MUL16_8_SKIP")
            self.emit("\tLDA MATH0")
            self.emit("\tCLC")
            self.emit("\tADC TMP0")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tADC TMP0+1")
            self.emit("\tSTA MATH0+1")
            self.emit("\tLDA MATH0+2")
            self.emit("\tADC #$00")
            self.emit("\tSTA MATH0+2")
            self.emit("\tLDA MATH0+3")
            self.emit("\tADC #$00")
            self.emit("\tSTA MATH0+3")
            self.emit("MUL16_8_SKIP:")
            self.emit("\tASL TMP0")     # shift multiplicand left (low byte)
            self.emit("\tROL TMP0+1")   # shift multiplicand left (high byte with carry)
            self.emit("\tDEX")
            self.emit("\tBNE MUL16_8_LOOP")
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
            self.emit("\tRTS")

        def emit_mul16() -> None:
            """Emit mul16.
            Internal helper used during code generation.
            """
            self.emit("; MUL16: 16x16=32 multiply (shift-add implementation)")
            self.emit("; Input: MATH0 low word (multiplicand), MATH1 low word (multiplier)")
            self.emit("; Output: MATH0=product (32-bit)")
            self.emit("MUL16:")
            # Copy multiplicand into TMP0..TMP3 (32-bit)
            self.emit("\tLDA MATH0")
            self.emit("\tSTA TMP0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tSTA TMP1")
            self._stz("TMP2")
            self._stz("TMP3")
            # Copy multiplier into TMP4/TMP4+1
            self.emit("\tLDA MATH1")
            self.emit("\tSTA TMP4")
            self.emit("\tLDA MATH1+1")
            self.emit("\tSTA TMP4+1")
            # Clear accumulator (MATH0)
            self._stz_multiple(["MATH0", "MATH0+1", "MATH0+2", "MATH0+3"])
            self.emit("\tLDX #$10")
            self.emit("MUL16_LOOP:")
            # Shift multiplier right, test LSB in carry
            self.emit("\tLSR TMP4+1")
            self.emit("\tROR TMP4")
            self.emit("\tBCC MUL16_SKIP")
            # Add multiplicand (TMP0..TMP3) into accumulator (MATH0..MATH0+3)
            self.emit("\tLDA MATH0")
            self.emit("\tCLC")
            self.emit("\tADC TMP0")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tADC TMP1")
            self.emit("\tSTA MATH0+1")
            self.emit("\tLDA MATH0+2")
            self.emit("\tADC TMP2")
            self.emit("\tSTA MATH0+2")
            self.emit("\tLDA MATH0+3")
            self.emit("\tADC TMP3")
            self.emit("\tSTA MATH0+3")
            self.emit("MUL16_SKIP:")
            # Left-shift multiplicand (TMP0..TMP3)
            self.emit("\tASL TMP0")
            self.emit("\tROL TMP1")
            self.emit("\tROL TMP2")
            self.emit("\tROL TMP3")
            self.emit("\tDEX")
            self.emit("\tBNE MUL16_LOOP")
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
            self.emit("\tRTS")

        def emit_div8() -> None:
            """Emit div8.
            Internal helper used during code generation.
            """
            self.emit("; DIV8: 8/8=8 divide")
            self.emit("; Input: MATH0 (dividend), MATH1 (divisor)")
            self.emit("; Output: MATH0=quotient (low byte)")
            self.emit("DIV8:")
            self.emit("\tLDA #$00")
            self.emit("\tLDX #$08")
            self.emit("\tCLC")
            self.emit("DIV8_LOOP:")
            self.emit("\tROL MATH0")
            self.emit("\tROL")
            self.emit("\tCMP MATH1")
            self.emit("\tBCC DIV8_SKIP")
            self.emit("\tSBC MATH1")
            self.emit("DIV8_SKIP:")
            self.emit("\tDEX")
            self.emit("\tBNE DIV8_LOOP")
            self.emit("\tROL MATH0")
            self._stz_multiple(["MATH0+1", "MATH0+2", "MATH0+3"])
            self.emit("\tLDA MATH0")
            self.emit("\tRTS")

        def emit_divide_16_by_8(name: str) -> None:
            """Division loop shared by DIV16_8 and MOD16_8; the remainder stays in A.

            A remainder below a divisor > 128 needs 9 bits after the shift: the carry of
            ROL A means that it is certainly not smaller than the divisor."""
            self.emit("\tLDA #$00")
            self.emit("\tLDX #$10")
            self.emit("\tCLC")
            self.emit(f"{name}_LOOP:")
            self.emit("\tROL MATH0")
            self.emit("\tROL MATH0+1")
            self.emit("\tROL")
            self.emit(f"\tBCS {name}_SUB9")
            self.emit("\tCMP MATH1")
            self.emit(f"\tBCC {name}_SKIP")
            self.emit("\tSBC MATH1")
            self.emit(f"{name}_SKIP:")
            self.emit("\tDEX")
            self.emit(f"\tBNE {name}_LOOP")

        def emit_subtract_9th_bit(name: str) -> None:
            """Out-of-line part of emit_divide_16_by_8 (C = 1 on entry and in the quotient)."""
            self.emit(f"{name}_SUB9:")
            self.emit("\tSBC MATH1")
            self.emit("\tSEC")
            self.emit(f"\tBCS {name}_SKIP")

        def emit_div16_8() -> None:
            """Emit div16 8.
            Internal helper used during code generation.
            """
            self.emit("; DIV16_8: 16/8=16 divide")
            self.emit("; Input: MATH0 low word (dividend), MATH1 low byte (divisor)")
            self.emit("; Output: MATH0=quotient (low word)")
            self.emit("DIV16_8:")
            emit_divide_16_by_8("DIV16_8")
            self.emit("\tROL MATH0")
            self.emit("\tROL MATH0+1")
            self._stz_multiple(["MATH0+2", "MATH0+3"])
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
            self.emit("\tRTS")
            emit_subtract_9th_bit("DIV16_8")

        def emit_div8_16() -> None:
            """Emit div8 16.
            Internal helper used during code generation.
            """
            self.emit("; DIV8_16: 8/16 divide (promote and call DIV16)")
            self.emit("; Input: MATH0 (dividend), MATH1 low word (divisor)")
            self.emit("; Output: MATH0=quotient (low word)")
            self.emit("DIV8_16:")
            # Make dividend 16-bit (high byte = 0) and reuse DIV16 implementation
            self._stz("MATH0+1")
            self.emit("\tJSR DIV16")
            self.emit("\tRTS")

        def emit_div16() -> None:
            """Emit div16.
            Internal helper used during code generation.
            """
            self.emit("; DIV16: 16/16=16 divide")
            self.emit("; Input: MATH0 low word (dividend), MATH1 low word (divisor)")
            self.emit("; Output: MATH0=quotient (low word)")
            self.emit("DIV16:")
            self._stz("MATH0+2")
            self._stz("MATH0+3")
            self.emit("\tLDX #16")
            self.emit("\tCLC")
            self.emit("DIV16_LOOP:")
            self.emit("\tROL MATH0")
            self.emit("\tROL MATH0+1")
            self.emit("\tROL MATH0+2")
            self.emit("\tROL MATH0+3")
            self.emit("\tLDA MATH0+2")
            self.emit("\tCMP MATH1")
            self.emit("\tLDA MATH0+3")
            self.emit("\tSBC MATH1+1")
            self.emit("\tBCC DIV16_SKIP")
            self.emit("\tLDA MATH0+2")
            self.emit("\tSBC MATH1")
            self.emit("\tSTA MATH0+2")
            self.emit("\tLDA MATH0+3")
            self.emit("\tSBC MATH1+1")
            self.emit("\tSTA MATH0+3")
            self.emit("DIV16_SKIP:")
            self.emit("\tDEX")
            self.emit("\tBNE DIV16_LOOP")
            self.emit("\tROL MATH0")
            self.emit("\tROL MATH0+1")
            self._stz_multiple(["MATH0+2", "MATH0+3"])
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
            self.emit("\tRTS")

        def emit_mod8() -> None:
            """Emit mod8.
            Internal helper used during code generation.
            """
            self.emit("; MOD8: 8%8=8 modulo")
            self.emit("; Input: MATH0 (dividend), MATH1 (divisor)")
            self.emit("; Output: MATH0=remainder (low byte)")
            self.emit("MOD8:")
            self.emit("\tLDA #$00")
            self.emit("\tLDX #$08")
            self.emit("\tCLC")
            self.emit("MOD8_LOOP:")
            self.emit("\tROL MATH0")
            self.emit("\tROL")
            self.emit("\tCMP MATH1")
            self.emit("\tBCC MOD8_SKIP")
            self.emit("\tSBC MATH1")
            self.emit("MOD8_SKIP:")
            self.emit("\tDEX")
            self.emit("\tBNE MOD8_LOOP")
            self.emit("\tSTA MATH0")
            self._stz_multiple(["MATH0+1", "MATH0+2", "MATH0+3"])
            self.emit("\tLDA MATH0")
            self.emit("\tRTS")

        def emit_mod16_8() -> None:
            """Emit mod16 8.
            Internal helper used during code generation.
            """
            self.emit("; MOD16_8: 16%8=8 modulo")
            self.emit("; Input: MATH0 low word (dividend), MATH1 low byte (divisor)")
            self.emit("; Output: MATH0=remainder (low byte)")
            self.emit("MOD16_8:")
            emit_divide_16_by_8("MOD16_8")
            self.emit("\tSTA MATH0")
            self._stz_multiple(["MATH0+1", "MATH0+2", "MATH0+3"])
            self.emit("\tLDA MATH0")
            self.emit("\tRTS")
            emit_subtract_9th_bit("MOD16_8")

        def emit_mod8_16() -> None:
            """Emit mod8 16.
            Internal helper used during code generation.
            """
            self.emit("; MOD8_16: 8%16 modulo (promote and call MOD16)")
            self.emit("; Input: MATH0 (dividend), MATH1 low word (divisor)")
            self.emit("; Output: MATH0=remainder (low word)")
            self.emit("MOD8_16:")
            # Treat dividend as 16-bit (high byte = 0) and reuse MOD16
            self._stz("MATH0+1")
            self.emit("\tJSR MOD16")
            self.emit("\tRTS")

        def emit_mod16() -> None:
            """Emit mod16.
            Internal helper used during code generation.
            """
            self.emit("; MOD16: 16%16=16 modulo")
            self.emit("; Input: MATH0 low word (dividend), MATH1 low word (divisor)")
            self.emit("; Output: MATH0=remainder (low word)")
            self.emit("MOD16:")
            self._stz("MATH0+2")
            self._stz("MATH0+3")
            self.emit("\tLDX #16")
            self.emit("\tCLC")
            self.emit("MOD16_LOOP:")
            self.emit("\tROL MATH0")
            self.emit("\tROL MATH0+1")
            self.emit("\tROL MATH0+2")
            self.emit("\tROL MATH0+3")
            self.emit("\tLDA MATH0+2")
            self.emit("\tCMP MATH1")
            self.emit("\tLDA MATH0+3")
            self.emit("\tSBC MATH1+1")
            self.emit("\tBCC MOD16_SKIP")
            self.emit("\tLDA MATH0+2")
            self.emit("\tSBC MATH1")
            self.emit("\tSTA MATH0+2")
            self.emit("\tLDA MATH0+3")
            self.emit("\tSBC MATH1+1")
            self.emit("\tSTA MATH0+3")
            self.emit("MOD16_SKIP:")
            self.emit("\tDEX")
            self.emit("\tBNE MOD16_LOOP")
            self.emit("\tLDA MATH0+2")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+3")
            self.emit("\tSTA MATH0+1")
            self._stz_multiple(["MATH0+2", "MATH0+3"])
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
            self.emit("\tRTS")

        def emit_mul8_a() -> None:
            """Emit mul8 a.
            Internal helper used during code generation.
            """
            self.emit("; MUL8_A: right operand in A")
            self.emit("MUL8_A:")
            self.emit("\tSTA MATH1")

        def emit_mul16_8_a() -> None:
            """Emit mul16 8 a.
            Internal helper used during code generation.
            """
            self.emit("; MUL16_8_A: right operand (byte) in A")
            self.emit("MUL16_8_A:")
            self.emit("\tSTA MATH1")

        def emit_mul16_ax() -> None:
            """Emit mul16 ax.
            Internal helper used during code generation.
            """
            self.emit("; MUL16_AX: right operand (word) in A/X")
            self.emit("MUL16_AX:")
            self.emit("\tSTA MATH1")
            self.emit("\tSTX MATH1+1")

        def emit_div8_a() -> None:
            """Emit div8 a.
            Internal helper used during code generation.
            """
            self.emit("; DIV8_A: right operand in A")
            self.emit("DIV8_A:")
            self.emit("\tSTA MATH1")

        def emit_div16_8_a() -> None:
            """Emit div16 8 a.
            Internal helper used during code generation.
            """
            self.emit("; DIV16_8_A: right operand (byte) in A")
            self.emit("DIV16_8_A:")
            self.emit("\tSTA MATH1")

        def emit_div8_16_ax() -> None:
            """Emit div8 16 ax.
            Internal helper used during code generation.
            """
            self.emit("; DIV8_16_AX: right operand (word) in A/X")
            self.emit("DIV8_16_AX:")
            self.emit("\tSTA MATH1")
            self.emit("\tSTX MATH1+1")

        def emit_div16_ax() -> None:
            """Emit div16 ax.
            Internal helper used during code generation.
            """
            self.emit("; DIV16_AX: right operand (word) in A/X")
            self.emit("DIV16_AX:")
            self.emit("\tSTA MATH1")
            self.emit("\tSTX MATH1+1")

        def emit_mod8_a() -> None:
            """Emit mod8 a.
            Internal helper used during code generation.
            """
            self.emit("; MOD8_A: right operand in A")
            self.emit("MOD8_A:")
            self.emit("\tSTA MATH1")

        def emit_mod16_8_a() -> None:
            """Emit mod16 8 a.
            Internal helper used during code generation.
            """
            self.emit("; MOD16_8_A: right operand (byte) in A")
            self.emit("MOD16_8_A:")
            self.emit("\tSTA MATH1")

        def emit_mod8_16_ax() -> None:
            """Emit mod8 16 ax.
            Internal helper used during code generation.
            """
            self.emit("; MOD8_16_AX: right operand (word) in A/X")
            self.emit("MOD8_16_AX:")
            self.emit("\tSTA MATH1")
            self.emit("\tSTX MATH1+1")

        def emit_mod16_ax() -> None:
            """Emit mod16 ax.
            Internal helper used during code generation.
            """
            self.emit("; MOD16_AX: right operand (word) in A/X")
            self.emit("MOD16_AX:")
            self.emit("\tSTA MATH1")
            self.emit("\tSTX MATH1+1")

        def emit_add32() -> None:
            self.emit("; ADD32: MATH0 = MATH0 + MATH1")
            self.emit("ADD32:")
            self.emit("\tLDA MATH0")
            self.emit("\tCLC")
            self.emit("\tADC MATH1")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tADC MATH1+1")
            self.emit("\tSTA MATH0+1")
            self.emit("\tLDA MATH0+2")
            self.emit("\tADC MATH1+2")
            self.emit("\tSTA MATH0+2")
            self.emit("\tLDA MATH0+3")
            self.emit("\tADC MATH1+3")
            self.emit("\tSTA MATH0+3")
            self.emit("\tRTS")

        def emit_sub32() -> None:
            self.emit("; SUB32: MATH0 = MATH0 - MATH1")
            self.emit("SUB32:")
            self.emit("\tLDA MATH0")
            self.emit("\tSEC")
            self.emit("\tSBC MATH1")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tSBC MATH1+1")
            self.emit("\tSTA MATH0+1")
            self.emit("\tLDA MATH0+2")
            self.emit("\tSBC MATH1+2")
            self.emit("\tSTA MATH0+2")
            self.emit("\tLDA MATH0+3")
            self.emit("\tSBC MATH1+3")
            self.emit("\tSTA MATH0+3")
            self.emit("\tRTS")



        def emit_mul32() -> None:
            self.emit("; MUL32: MATH0 = MATH0 * MATH1")
            self.emit("MUL32:")
            self.emit("\tLDA MATH0")
            self.emit("\tSTA TMP0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tSTA TMP1")
            self.emit("\tLDA MATH0+2")
            self.emit("\tSTA TMP2")
            self.emit("\tLDA MATH0+3")
            self.emit("\tSTA TMP3")
            self._stz_multiple(["MATH0", "MATH0+1", "MATH0+2", "MATH0+3"])
            self.emit("\tLDX #32")
            self.emit("MUL32_LOOP:")
            self.emit("\tLSR MATH1+3")
            self.emit("\tROR MATH1+2")
            self.emit("\tROR MATH1+1")
            self.emit("\tROR MATH1")
            self.emit("\tBCC MUL32_SKIP")
            self.emit("\tLDA MATH0")
            self.emit("\tCLC")
            self.emit("\tADC TMP0")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tADC TMP1")
            self.emit("\tSTA MATH0+1")
            self.emit("\tLDA MATH0+2")
            self.emit("\tADC TMP2")
            self.emit("\tSTA MATH0+2")
            self.emit("\tLDA MATH0+3")
            self.emit("\tADC TMP3")
            self.emit("\tSTA MATH0+3")
            self.emit("MUL32_SKIP:")
            self.emit("\tASL TMP0")
            self.emit("\tROL TMP1")
            self.emit("\tROL TMP2")
            self.emit("\tROL TMP3")
            self.emit("\tDEX")
            self.emit("\tBNE MUL32_LOOP")
            self.emit("\tRTS")

        def emit_div32() -> None:
            self.emit("; DIV32: MATH0 = MATH0 / MATH1 (Unsigned)")
            self.emit("DIV32:")
            self._stz_multiple(["TMP0", "TMP1", "TMP2", "TMP3"])
            self.emit("\tLDX #32")
            self.emit("DIV32_LOOP:")
            self.emit("\tASL MATH0")
            self.emit("\tROL MATH0+1")
            self.emit("\tROL MATH0+2")
            self.emit("\tROL MATH0+3")
            self.emit("\tROL TMP0")
            self.emit("\tROL TMP1")
            self.emit("\tROL TMP2")
            self.emit("\tROL TMP3")
            self.emit("\tSEC")
            self.emit("\tLDA TMP0")
            self.emit("\tSBC MATH1")
            self.emit("\tTAY")
            self.emit("\tLDA TMP1")
            self.emit("\tSBC MATH1+1")
            self.emit("\tPHA")
            self.emit("\tLDA TMP2")
            self.emit("\tSBC MATH1+2")
            self.emit("\tPHA")
            self.emit("\tLDA TMP3")
            self.emit("\tSBC MATH1+3")
            self.emit("\tBCC DIV32_SKIP")
            self.emit("\tSTA TMP3")
            self.emit("\tPLA")
            self.emit("\tSTA TMP2")
            self.emit("\tPLA")
            self.emit("\tSTA TMP1")
            self.emit("\tSTY TMP0")
            self.emit("\tINC MATH0")
            self.emit("\tJMP DIV32_NEXT")
            self.emit("DIV32_SKIP:")
            self.emit("\tPLA")
            self.emit("\tPLA")
            self.emit("DIV32_NEXT:")
            self.emit("\tDEX")
            self.emit("\tBNE DIV32_LOOP")
            self.emit("\tRTS")

        def emit_mod32() -> None:
            self.emit("; MOD32: MATH0 = MATH0 % MATH1 (Unsigned)")
            self.emit("MOD32:")
            self._stz_multiple(["TMP0", "TMP1", "TMP2", "TMP3"])
            self.emit("\tLDX #32")
            self.emit("MOD32_LOOP:")
            self.emit("\tASL MATH0")
            self.emit("\tROL MATH0+1")
            self.emit("\tROL MATH0+2")
            self.emit("\tROL MATH0+3")
            self.emit("\tROL TMP0")
            self.emit("\tROL TMP1")
            self.emit("\tROL TMP2")
            self.emit("\tROL TMP3")
            self.emit("\tSEC")
            self.emit("\tLDA TMP0")
            self.emit("\tSBC MATH1")
            self.emit("\tTAY")
            self.emit("\tLDA TMP1")
            self.emit("\tSBC MATH1+1")
            self.emit("\tPHA")
            self.emit("\tLDA TMP2")
            self.emit("\tSBC MATH1+2")
            self.emit("\tPHA")
            self.emit("\tLDA TMP3")
            self.emit("\tSBC MATH1+3")
            self.emit("\tBCC MOD32_SKIP")
            self.emit("\tSTA TMP3")
            self.emit("\tPLA")
            self.emit("\tSTA TMP2")
            self.emit("\tPLA")
            self.emit("\tSTA TMP1")
            self.emit("\tSTY TMP0")
            self.emit("\tINC MATH0")
            self.emit("\tJMP MOD32_NEXT")
            self.emit("MOD32_SKIP:")
            self.emit("\tPLA")
            self.emit("\tPLA")
            self.emit("MOD32_NEXT:")
            self.emit("\tDEX")
            self.emit("\tBNE MOD32_LOOP")
            self.emit("\tLDA TMP0")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA TMP1")
            self.emit("\tSTA MATH0+1")
            self.emit("\tLDA TMP2")
            self.emit("\tSTA MATH0+2")
            self.emit("\tLDA TMP3")
            self.emit("\tSTA MATH0+3")
            self.emit("\tRTS")

        def emit_lshift32() -> None:
            self.emit("; LSHIFT32: MATH0 = MATH0 << A")
            self.emit("LSHIFT32:")
            self.emit("\tCMP #$00")
            self.emit("\tBEQ LSHIFT32_EXIT")
            self.emit("\tTAY")
            self.emit("LSHIFT32_LOOP:")
            self.emit("\tASL MATH0")
            self.emit("\tROL MATH0+1")
            self.emit("\tROL MATH0+2")
            self.emit("\tROL MATH0+3")
            self.emit("\tDEY")
            self.emit("\tBNE LSHIFT32_LOOP")
            self.emit("LSHIFT32_EXIT:")
            self.emit("\tRTS")

        def emit_rshift32() -> None:
            self.emit("; RSHIFT32: MATH0 = MATH0 >> A (Unsigned)")
            self.emit("RSHIFT32:")
            self.emit("\tCMP #$00")
            self.emit("\tBEQ RSHIFT32_EXIT")
            self.emit("\tTAY")
            self.emit("RSHIFT32_LOOP:")
            self.emit("\tLSR MATH0+3")
            self.emit("\tROR MATH0+2")
            self.emit("\tROR MATH0+1")
            self.emit("\tROR MATH0")
            self.emit("\tDEY")
            self.emit("\tBNE RSHIFT32_LOOP")
            self.emit("RSHIFT32_EXIT:")
            self.emit("\tRTS")

        def emit_neg32() -> None:
            self.emit("; NEG32: MATH0 = -MATH0 (32-bit 2's complement negation)")
            self.emit("; Uses EOR #$FF + SEC/ADC to flip bits and add 1 with carry propagation")
            self.emit("NEG32:")
            self.emit("\tSEC")
            self.emit("\tLDA MATH0")
            self.emit("\tEOR #$FF")
            self.emit("\tADC #$00")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tEOR #$FF")
            self.emit("\tADC #$00")
            self.emit("\tSTA MATH0+1")
            self.emit("\tLDA MATH0+2")
            self.emit("\tEOR #$FF")
            self.emit("\tADC #$00")
            self.emit("\tSTA MATH0+2")
            self.emit("\tLDA MATH0+3")
            self.emit("\tEOR #$FF")
            self.emit("\tADC #$00")
            self.emit("\tSTA MATH0+3")
            self.emit("\tRTS")

        def emit_neg16() -> None:
            self.emit("; NEG16: MATH0 = -MATH0 (16-bit 2's complement negation)")
            self.emit("NEG16:")
            self.emit("\tSEC")
            self.emit("\tLDA MATH0")
            self.emit("\tEOR #$FF")
            self.emit("\tADC #$00")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tEOR #$FF")
            self.emit("\tADC #$00")
            self.emit("\tSTA MATH0+1")
            self.emit("\tRTS")

        emitters: list[tuple[str, Any]] = [
            ("MUL8_A", emit_mul8_a),
            ("MUL8", emit_mul8),
            ("MUL16_8_A", emit_mul16_8_a),
            ("MUL16_8", emit_mul16_8),
            ("MUL16_AX", emit_mul16_ax),
            ("MUL16", emit_mul16),
            ("DIV8_A", emit_div8_a),
            ("DIV8", emit_div8),
            ("DIV16_8_A", emit_div16_8_a),
            ("DIV16_8", emit_div16_8),
            ("DIV8_16_AX", emit_div8_16_ax),
            ("DIV8_16", emit_div8_16),
            ("DIV16_AX", emit_div16_ax),
            ("DIV16", emit_div16),
            ("MOD8_A", emit_mod8_a),
            ("MOD8", emit_mod8),
            ("MOD16_8_A", emit_mod16_8_a),
            ("MOD16_8", emit_mod16_8),
            ("MOD8_16_AX", emit_mod8_16_ax),
            ("MOD8_16", emit_mod8_16),
            ("MOD16_AX", emit_mod16_ax),
            ("MOD16", emit_mod16),
            ("ADD32", emit_add32),
            ("SUB32", emit_sub32),

            ("MUL32", emit_mul32),
            ("DIV32", emit_div32),
            ("MOD32", emit_mod32),
            ("LSHIFT32", emit_lshift32),
            ("RSHIFT32", emit_rshift32),
            ("NEG32", emit_neg32),
            ("NEG16", emit_neg16),
        ]

        # Close `needed` over calls between routines (DIV8_16 → DIV16, MOD8_16 → MOD16 ...):
        # emit the needed routines on trial, collect their JSR/JMP targets, repeat.
        routine_names: set[str] = {n for n, _ in emitters}
        mark: int = len(self.code)
        while True:
            for name, emitter in emitters:
                if name in needed:
                    emitter()
            called: set[str] = set()
            for line in self.code[mark:]:
                m = re.match(r"\s*(?:JSR|JMP)\s+(?:__)?(\w+)", line)  # emit() adds the __ prefix
                if m:
                    called.add(m.group(1))
            del self.code[mark:]
            missing: set[str] = (called & routine_names) - needed
            if not missing:
                break
            needed |= missing

        # Only flag TMPs actually used by the specific math routines needed.
        # MUL8, MUL16_8 use TMP0, TMP1
        if needed & {"MUL8", "MUL16_8"}:
            self.used_temps.update({"TMP0", "TMP1"})
        # MUL16 uses TMP0-TMP4
        if "MUL16" in needed:
            self.used_temps.update({"TMP0", "TMP1", "TMP2", "TMP3", "TMP4"})
        # MUL32, DIV32, MOD32 use TMP0-TMP3
        if needed & {"MUL32", "DIV32", "MOD32"}:
            self.used_temps.update({"TMP0", "TMP1", "TMP2", "TMP3"})

        self.emit("")
        self.emit("")
        self.emit("; ---------------------------------------------------------------------------")
        self.emit("; Math Runtime Routines")
        self.emit("")

        for name, emitter in emitters:
            if name in needed:
                emitter()
                self.emit("")


    # Switch to the temporaries and runtime routines of a context; returns the previous one.
    def use_context(self, n: int) -> int:
        """0: main program, n: n-th interrupt handler (interrupts.py)."""
        previous: int = self._context
        if n != previous:
            self._context_state[previous] = (self.used_temps, self.math_routines_needed,
                                             self.copy_bytes16_needed, self.memcmp_needed)
            (self.used_temps, self.math_routines_needed, self.copy_bytes16_needed,
             self.memcmp_needed) = self._context_state.pop(n, (set(), set(), False, False))
            self._context = n
        return previous

    # Generate a procedure or a function in its context.
    def gen_routine(self, routine: AnalyzedProc | AnalyzedFunc) -> None:
        """The code of an interrupt handler gets its own temporaries and runtime routines."""
        name: str = routine.ast.name
        n: int = self.contexts.number(name)
        previous: int = self.use_context(n)
        start: int = len(self.code)
        if isinstance(routine, AnalyzedFunc):
            self.gen_func(routine)
        else:
            self.gen_proc(routine)
        lines: list[str] = self.code[start:]
        own: str = re.escape(self.asm_symbol_name(name)) + r"\$"
        if any(re.search(rf"\b(?:ST[AXYZ]|INC|DEC|ASL|LSR|ROL|ROR)\s+(?:{own}|__)|\bJSR\s+(?!_[A-Za-z])", line, re.IGNORECASE)
               for line in lines):
            self.touches_memory.add(name.upper())
        if self.contexts.handlers:
            self.code[start:] = self._long_results(rename(lines, n, self._routine_labels()), n)
        self.use_context(previous)

    # Labels of all routines of the program, in upper case.
    def _routine_labels(self) -> set[str]:
        """The runtime routines are not among them."""
        return {self.asm_symbol_name(name).upper() for name in self.writes.calls}

    # LONG results of functions from another context: __MATH0 of the function → __MATH0 here.
    def _long_results(self, lines: list[str], n: int) -> list[str]:
        """A function written in assembler uses the names of the main program."""
        result: list[str] = []
        in_asm = False
        for line in lines:
            result.append(line)
            stripped: str = line.strip()
            if stripped.startswith("; ASM_BLOCK_"):
                in_asm = stripped.endswith("BEGIN")
            if in_asm or not stripped.startswith("JSR _"):
                continue
            label: str = stripped.split()[1].upper()
            source: int = 0 if label in self.pure_asm_funcs else self.contexts.number(self.long_functions.get(label, ""))
            if label in self.long_functions and source != n:
                for k in range(4):
                    result.append(f"\tLDA {self._label_plus(context_name(source, '__MATH0'), k)}")
                    result.append(f"\tSTA {self._label_plus(context_name(n, '__MATH0'), k)}")
                self.used_temps.add("MATH0")
                if source != n and source in self._context_state:
                    self._context_state[source][0].add("MATH0")
                elif source != n:
                    self._context_state[source] = ({"MATH0"}, set(), False, False, False)
        return result

    # Place the variables in zero page.
    def place_in_zeropage(self, procs: list, funcs: list) -> None:
        """Room for all temporaries of the main program is kept unless something does not fit; then,
        and always for interrupt handlers, the code is generated on trial to find out which ones
        are needed.  Repeated until the placement does not need others."""
        contexts: set[int] = set(self.contexts.numbers())
        while True:
            if not self.assign_zeropage(procs, funcs):
                contexts.add(0)
            if not contexts:
                return
            changed: bool = not contexts <= self._context_temps.keys()     # (nothing needed is a result, too)
            for n, sizes in self._measure_temporaries([*procs, *funcs], contexts).items():
                known: dict[str, int] = self._context_temps.setdefault(n, {})
                for name, size in sizes.items():
                    if size > known.get(name, 0):
                        known[name] = size
                        changed = True
            if not changed:
                return

    # Temporaries needed by the code of some contexts: context → name → bytes.
    def _measure_temporaries(self, routines: list, contexts: set[int]) -> dict[int, dict[str, int]]:
        """The state of the generator is the same afterwards."""
        mark: int = len(self.code)
        label_id: int = self.label_id
        tables: int = len(self.jump_tables)
        main: tuple = (set(self.used_temps), set(self.math_routines_needed),
                       self.copy_bytes16_needed, self.memcmp_needed)
        self._on_trial = True
        for routine in routines:
            if self.contexts.number(routine.ast.name) in contexts:
                self.gen_routine(routine)
        self._on_trial = False
        found: dict[int, dict[str, int]] = {}
        for n in contexts:
            previous = self.use_context(n)
            found[n] = self._detect_temp_usage()
            self.use_context(previous)
        del self.code[mark:]
        del self.jump_tables[tables:]                   # (their labels are given out again)
        self.label_id = label_id
        self.used_temps, self.math_routines_needed, self.copy_bytes16_needed, self.memcmp_needed = main
        self._context_state.clear()
        self.touches_memory.clear()
        self._forget_cached_positions(0)
        return found

    # Temporaries of the context that is in use (use_context): name → bytes.
    def _detect_temp_usage(self, code: list[str] | None = None) -> dict[str, int]:
        """Scan generated code for temp usage and combine with flagged temps."""
        temps: set[str] = set(self.used_temps)
        code = self.code if code is None else code
        if self.copy_bytes16_needed:
            temps |= {"TMP0", "TMP1", "TMP2", "TMP3", "TMP4"}

        # Predict TMPs needed by math routines (emitted later in gen_file_footer)
        needed = set(self.math_routines_needed)
        if needed & {"MUL8", "MUL8_A", "MUL16_8"}:
            temps |= {"TMP0", "TMP1"}
        if "MUL16" in needed:
            temps |= {"TMP0", "TMP1", "TMP2", "TMP3", "TMP4"}
        if needed & {"MUL32", "DIV32", "MOD32"}:
            temps |= {"TMP0", "TMP1", "TMP2", "TMP3"}
        # All math routines use MATH0/MATH1 as operand registers; they're emitted in
        # gen_file_footer() after the scan, so predict them here from the flag
        if needed:
            temps |= {"MATH0", "MATH1"}

        names: dict[str, str] = {temp: self._temp_name(temp) for temp in TEMPS}
        for line in code:
            for temp, name in names.items():
                if name in line:
                    temps.add(temp)
        sizes: dict[str, int] = {names[temp]: size for temp, size in TEMPS.items() if temp in temps}
        if "MATH_STACK" in temps:
            sizes[names["MATH_STACK"]] = self._math_stack_size(names["MATH_STACK"], code)
        return sizes

    # Bytes of MATH_STACK that the code uses.
    @staticmethod
    def _math_stack_size(name: str, code: list[str]) -> int:
        """The offsets are fixed, so the highest one decides.  An ASM block of the user that mentions
        the stack in another way than as NAME+k (an index, an address) gets all of it."""
        access = re.compile(rf"\s*(?:\w+:)?\s*[A-Za-z]{{3}}\s+{name}(?:\+(\d+))?\s*(?:;.*)?")
        size: int = 1
        for line in (part for element in code if name in element for part in element.split("\n")):
            if name not in line or line.lstrip().startswith(";"):
                continue
            found = access.fullmatch(line)
            if found is None:
                return TEMPS["MATH_STACK"]
            size = max(size, int(found[1] or 0) + 1)
        return min(size, TEMPS["MATH_STACK"])

    # Name of a temporary in the context that is in use.
    def _temp_name(self, temp: str) -> str:
        """temp: without the underscores."""
        return context_name(self._context, f"__{temp}")

    def assign_zeropage(self, procs=None, funcs=None) -> bool:
        """Assign variables to the Zero Page segment before code generation starts.  False when
        something had to stay outside."""
        
        # Collect all variables (globals + locals from procs and funcs)
        all_vars: list[Symbol] = list(self.global_symtab)
        for routine in [*(procs or []), *(funcs or [])]:
            all_vars.extend(routine.locals)
            all_vars.extend(getattr(routine.symtab, "local", None) or [])   # with generated ones

        # Deduplicate
        uniq: dict[str, Symbol] = {}
        for s in all_vars:
            uniq[s.asm_name()] = s
        all_vars = list(uniq.values())
        
        # Reset per-symbol ZP placement hints; collect volatile memory for the optimisers
        for sym in all_vars:
            sym.in_zeropage = False
            if sym.is_volatile or sym.is_port or sym.address is not None:
                self.volatile_labels.add(sym.asm_name())

        # ZP budget: available bytes = 256 - zp_start.
        # zp_start is the first usable ZP address (from -cfg or -ZPSTART).
        # When zp_start=0 (default), all 256 bytes are available for ZAP use.
        ZEROPAGE_SIZE = 256
        zp_offset: int = self.zp_start

        # Account for shared ZP slots (system temps + local slots that go to ZP)
        shared_zp_sizes: dict[str, int] = {}
        # Hidden pointers and offsets of loops only speed the code up: they get what is left at the
        # end, except when they share a slot with another variable
        loop_pointers: list[Symbol] = [s for s in all_vars if s.is_loop_pointer]
        other_slots: set[str] = {s.shared_slot for s in all_vars if s.shared_slot and not s.is_loop_pointer}
        optional_slots: dict[str, list[Symbol]] = {}
        for sym in loop_pointers:
            if sym.shared_slot not in other_slots:
                optional_slots.setdefault(sym.shared_slot or sym.asm_name(), []).append(sym)
        all_vars = [s for s in all_vars if not s.is_loop_pointer or s.shared_slot in other_slots]
        # Temporaries of the main program: until they are measured, any of them may be needed
        measured: bool = 0 in self._context_temps
        temp_sizes: dict[str, int] = self._context_temps[0] if measured else {f"__{t}": size for t, size in TEMPS.items()}
        for temp_name, slot_label in self.system_temp_slots.items():
            if ts := temp_sizes.get(f"__{temp_name}"):
                shared_zp_sizes[slot_label] = max(shared_zp_sizes.get(slot_label, 0), ts)
        for sym in all_vars:
            sl = getattr(sym, 'shared_slot', None)
            if sl and not sym.is_array and not sym.type.is_struct and not sym.type.is_pointer:
                sz = 4 if sym.type.is_long else sym.type.width      # (pointers are placed below)
                if sl in shared_zp_sizes:
                    shared_zp_sizes[sl] = max(shared_zp_sizes[sl], sz)
                else:
                    shared_zp_sizes[sl] = sz
        zp_offset += sum(shared_zp_sizes.values())
        # System temps without a shared slot get dedicated ZP bytes (TMP1 never shares a
        # slot); which ones are used is known only after codegen, so reserve them here —
        # the final ZP check in gen_vars_block counts them as well.
        zp_offset += sum(size for name, size in temp_sizes.items() if name.lstrip("_") not in self.system_temp_slots)
        # ... and those of the interrupt handlers
        zp_offset += sum(sum(sizes.values()) for n, sizes in self._context_temps.items() if n)

        def _forced_sym_size(sym: Symbol) -> int:
            """Return allocation size of a variable for ZP budget purposes."""
            if sym.type.is_struct and sym.type.struct_info:
                base_size = sym.type.struct_info.size
            elif sym.type.is_pointer or sym.type.base == "WORD":
                base_size = 2
            elif sym.type.is_long:
                base_size = 4
            else:
                base_size = 1
            if sym.is_array:
                return sym.get_total_array_size()
            return base_size

        # Pre-pass 0: handle #ZP forced variables — highest priority, deducted before auto-allocation.
        # #BSS variables are simply never entered into any ZP allocation step.
        for sym in all_vars:
            if not getattr(sym, 'force_zp', False):
                continue
            if sym.is_const or sym.address is not None or getattr(sym, 'shared_slot', None):
                continue
            size = _forced_sym_size(sym)
            # Without room it is placed as well when the temporaries were not measured yet: they need less
            # than what is kept for them, and the second attempt decides
            if zp_offset + size <= ZEROPAGE_SIZE or not measured:
                sym.in_zeropage = True
                zp_offset += size
            else:
                from errors import CompileError
                raise CompileError(
                    f"Zero page full: '#ZP' variable '{sym.name}' ({size} bytes) "
                    f"cannot fit — only {max(0, ZEROPAGE_SIZE - zp_offset)} bytes free "
                    f"in ZP range ${self.zp_start:02X}-$FF"
                )

        # Pre-decide placement for pointer scalars/arrays (arrays go to ZP only if they fit)
        # Skip #ZP/#BSS vars — already locked in the pre-pass or explicitly excluded.
        pointer_scalars: list[Symbol] = [
            s for s in all_vars
            if not s.is_const and s.address is None and s.type.is_pointer and not s.is_array
            and not getattr(s, 'force_zp', False) and not getattr(s, 'force_bss', False)
        ]
        pointer_arrays: list[Symbol] = [
            s for s in all_vars
            if not s.is_const and s.address is None and s.type.is_pointer and s.is_array
            and not getattr(s, 'force_zp', False) and not getattr(s, 'force_bss', False)
        ]

        # Pointer scalars
        pointer_scalar_slots: dict[str, list[Symbol]] = {}
        pointer_scalar_slot_order: list[str] = []
        for sym in pointer_scalars:
            slot_label = sym.shared_slot or sym.asm_name()
            if slot_label not in pointer_scalar_slots:
                pointer_scalar_slots[slot_label] = []
                pointer_scalar_slot_order.append(slot_label)
            pointer_scalar_slots[slot_label].append(sym)

        pointer_scalar_slot_order.sort(key=lambda slot: -sum(s.zp_priority for s in pointer_scalar_slots[slot]))
        for slot_label in pointer_scalar_slot_order:
            if zp_offset + 2 <= ZEROPAGE_SIZE:
                zp_offset += 2
                for sym in pointer_scalar_slots[slot_label]:
                    sym.in_zeropage = True

        # Pointer arrays
        pointer_array_slots: dict[str, list[Symbol]] = {}
        pointer_array_slot_sizes: dict[str, int] = {}
        pointer_array_slot_order: list[str] = []
        for sym in pointer_arrays:
            slot_label = sym.shared_slot or sym.asm_name()
            if slot_label not in pointer_array_slots:
                pointer_array_slots[slot_label] = []
                pointer_array_slot_sizes[slot_label] = 0
                pointer_array_slot_order.append(slot_label)
            pointer_array_slots[slot_label].append(sym)
            total_size = sym.get_total_array_size()
            if total_size > pointer_array_slot_sizes[slot_label]:
                pointer_array_slot_sizes[slot_label] = total_size

        for slot_label in pointer_array_slot_order:
            total_size = pointer_array_slot_sizes[slot_label]
            if total_size == 0: continue
            if zp_offset + total_size <= ZEROPAGE_SIZE:
                zp_offset += total_size
                for sym in pointer_array_slots[slot_label]:
                    sym.in_zeropage = True

        # Scalar locals with a shared slot: the slot is always placed in zero page and its size
        # is already part of zp_offset (shared_zp_sizes)
        for sym in all_vars:
            if (sym.shared_slot and not sym.type.is_pointer and not sym.is_array and not sym.type.is_struct
                    and not sym.is_const and sym.address is None and not sym.force_zp and not sym.force_bss):
                sym.in_zeropage = True

        # Step 2: the other scalars without a shared slot, the most used ones first (prioritize_for_zeropage);
        # every byte of them is accessed equally often, so the size does not matter
        scalars: list[Symbol] = [s for s in all_vars
                                 if not s.is_const and s.address is None and not s.type.is_pointer and not s.is_array
                                 and not s.type.is_struct and not s.in_zeropage and not s.force_zp and not s.force_bss]
        for sym in sorted(scalars, key=lambda s: -s.zp_priority):
            size = 4 if sym.type.is_long else sym.type.width
            if zp_offset + size <= ZEROPAGE_SIZE:
                sym.in_zeropage = True
                zp_offset += size

        # Step 3: hidden pointers and offsets of loops
        for group in optional_slots.values():
            size = 2 if group[0].type.is_pointer else 1
            if zp_offset + size <= ZEROPAGE_SIZE:
                zp_offset += size
                for sym in group:
                    sym.in_zeropage = True
        return zp_offset <= ZEROPAGE_SIZE and all(
            s.in_zeropage for s in [*pointer_scalars, *pointer_arrays, *scalars, *loop_pointers])

    # True for a hidden pointer of a loop that got no place in zero page.
    @staticmethod
    def _is_unplaced_pointer(sym: Symbol) -> bool:
        """It is not used (codegen_loops.py), so it needs no memory at all."""
        return sym.is_loop_pointer and not sym.in_zeropage

    def gen_vars_block(self, procs=None, funcs=None, code: list[str] | None = None) -> list[str]:
        """Generate vars.
        Internal helper used during code generation.
        """
        if code is None:
            code = self.code

        temps_in_use: dict[str, int] = self._detect_temp_usage(code)

        # Capture output into a new list
        saved_code = self.code
        self.code = []
        
        self.emit("")
        self.emit("")
        self.emit("; ---------------------------------------------------------------------------")        
        self.emit(f"\n\n.segment \"{self.seg_zp}\"")
        self.emit("; System variables")

        # Temporaries that the code uses: an alias of a shared slot, or own memory
        for name, size in temps_in_use.items():
            slot: str | None = self.system_temp_slots.get(name.lstrip("_"))
            if slot:
                self.emit_equate(name, slot)
            else:
                self.emit(f"{name}:\t.res {size}")
        handler_temps: dict[str, int] = {}
        for n in self.contexts.numbers():
            previous = self.use_context(n)
            handler_temps |= dict(sorted(self._detect_temp_usage(code).items()))
            self.use_context(previous)
        if handler_temps:
            self.emit("; System variables of interrupt handlers")
            for name, size in handler_temps.items():
                self.emit(f"{name}:\t.res {size}")
        self.emit("")

        # Collect all variables (globals + locals from procs and funcs)
        all_vars: list[Symbol] = list(self.global_symtab)
        if procs:
            for proc in procs:
                # include analyzed locals
                all_vars.extend(proc.locals)
                # include any temps declared during codegen in the scoped local table
                local_tbl: Any | None = getattr(proc.symtab, "local", None)
                if local_tbl is not None:
                    all_vars.extend(list(local_tbl))
        if funcs:
            for func in funcs:
                all_vars.extend(func.locals)
                local_tbl = getattr(func.symtab, "local", None)
                if local_tbl is not None:
                    all_vars.extend(list(local_tbl))

        # Deduplicate by ASM name to avoid double emission
        uniq: dict[str, Symbol] = {}
        for s in all_vars:
            uniq[s.asm_name()] = s
        all_vars: list[Symbol] = [s for s in uniq.values() if not self._is_unplaced_pointer(s)]

        fixed: list[Symbol] = [s for s in all_vars if getattr(s, "address", None) is not None]
        if fixed:
            self.emit("\n; Fixed-address variables")
            for sym in fixed:
                self.emit_equate(sym.asm_name(), f"${sym.address:04X}")
                # Track fixed-address labels to prevent peephole optimization
                self.fixed_address_labels.add(sym.asm_name())
                # Also track PORT variables separately for future optimization strategy changes
                if getattr(sym, "is_port", False):
                    self.port_labels.add(sym.asm_name())
            self.emit("")

        # Constants (scalar consts)
        self._emit_const_equates(all_vars)

        # Shared slots for aliased locals (need to be emitted before individual locals)
        shared_slots_zp: dict[str, int] = {}   # slot_label -> size (in bytes)
        shared_slots_bss: dict[str, int] = {}  # slot_label -> size (in bytes)
        
        # First, collect slots from system temps (always ZP) — only if actually used
        for temp_name, slot_label in self.system_temp_slots.items():
            if size := temps_in_use.get(f"__{temp_name}"):
                shared_slots_zp[slot_label] = max(shared_slots_zp.get(slot_label, 0), size)

        # Then collect slots from procedure/function locals
        for sym in all_vars:
            slot_label = getattr(sym, 'shared_slot', None)
            if slot_label:
                # Determine size: WORD = 2, BYTE = 1, struct/array = struct_size or array total_size
                # Take MAXIMUM size across all variables sharing this slot
                sym_size = 0
                if sym.is_array:
                    sym_size = sym.get_total_array_size()
                elif sym.type.is_struct and sym.type.struct_info:
                    sym_size = sym.type.struct_info.size
                elif sym.type.is_pointer:
                    sym_size = 2
                elif sym.type.is_long:
                    sym_size = 4
                elif sym.type.base == "WORD":
                    sym_size = 2
                elif sym.type.base == "BYTE":
                    sym_size = 1
                else:
                    # Default to 2 bytes (word)
                    sym_size = 2
                
                # Decide segment: pointers -> ZP if they fit, non-pointer arrays/structs -> BSS
                # IMPORTANT: pointer check must come before struct check because a struct-pointer
                # (e.g. Point^) has both is_pointer=True and is_struct=True; it goes to ZP not BSS.
                use_bss = False
                if sym.type.is_pointer:
                    use_bss = not sym.in_zeropage
                elif sym.is_array:
                    use_bss = True
                elif sym.type.is_struct:
                    use_bss = True

                target = shared_slots_bss if use_bss else shared_slots_zp

                # Keep maximum size for this slot
                if slot_label in target:
                    target[slot_label] = max(target[slot_label], sym_size)
                else:
                    target[slot_label] = sym_size

        if shared_slots_zp:
            self.emit("\n; Shared slots (for aliased locals)")
            for slot_label, size in sorted(shared_slots_zp.items()):
                self.emit(f"{slot_label}:\t.res {size}")
            self.emit("")

        # Step 1: POINTER SCALARS/ARRAYS use ZP if they fit; otherwise they fall back to BSS
        pointer_scalars: list[Symbol] = [
            s for s in all_vars
            if not s.is_const and s.address is None and s.type.is_pointer and not s.is_array
        ]
        pointer_arrays: list[Symbol] = [
            s for s in all_vars
            if not s.is_const and s.address is None and s.type.is_pointer and s.is_array
        ]

        if pointer_scalars or pointer_arrays:
            self.emit("\n; Pointer variables")
            for sym in pointer_scalars:
                # Skip if already in shared slots
                if not getattr(sym, 'shared_slot', None) and sym.in_zeropage:
                    self.emit(f"{sym.asm_name()}:\t.res 2")

            for sym in pointer_arrays:
                # Skip if already in shared slots
                if not getattr(sym, 'shared_slot', None):
                    if sym.in_zeropage:
                        total_size = sym.get_total_array_size()
                        self.emit(f"{sym.asm_name()}:\t.res {total_size}")
        
        # Step 2: BYTE variables - try zero page first
        byte_vars: list[Symbol] = [s for s in all_vars 
                    if not s.is_const and s.address is None 
                    and not s.type.is_pointer and not s.is_array
                    and s.type.base == "BYTE"]
        
        zp_byte_vars = [s for s in byte_vars if s.in_zeropage]
        bss_byte_vars = [s for s in byte_vars if not s.in_zeropage]
        
        if zp_byte_vars:
            self.emit("\n; Byte variables")
            for sym in zp_byte_vars:
                # Skip if already in shared slots
                if not getattr(sym, 'shared_slot', None):
                    self.emit(f"{sym.asm_name()}:\t.res 1")
        
        # Step 3: WORD (non-pointer, non-array) variables - try zero page first
        word_vars: list[Symbol] = [s for s in all_vars 
                    if not s.is_const and s.address is None 
                    and not s.type.is_pointer and not s.is_array
                    and s.type.base == "WORD"]
        
        zp_word_vars = [s for s in word_vars if s.in_zeropage]
        bss_word_vars = [s for s in word_vars if not s.in_zeropage]
        
        if zp_word_vars:
            self.emit("\n; Word variables")
            for sym in zp_word_vars:
                # Skip if already in shared slots
                if not getattr(sym, 'shared_slot', None):
                    self.emit(f"{sym.asm_name()}:\t.res 2")
        
        # Step 3.2: LONG variables - try zero page first
        long_vars: list[Symbol] = [s for s in all_vars 
                    if not s.is_const and s.address is None 
                    and not s.type.is_pointer and not s.is_array
                    and s.type.is_long]
        
        zp_long_vars = [s for s in long_vars if s.in_zeropage]
        bss_long_vars = [s for s in long_vars if not s.in_zeropage]
        
        if zp_long_vars:
            self.emit("\n; Long variables")
            for sym in zp_long_vars:
                if not getattr(sym, 'shared_slot', None):
                    self.emit(f"{sym.asm_name()}:\t.res 4")

        # Step 3.5: STRUCT (non-pointer, non-array) variables.
        # Default: BSS. #ZP forces them to ZP (in_zeropage already set by assign_zeropage pre-pass).
        struct_vars: list[Symbol] = [s for s in all_vars
                    if not s.is_const and s.address is None
                    and not s.type.is_pointer and not s.is_array
                    and s.type.is_struct]

        zp_struct_vars  = [s for s in struct_vars if s.in_zeropage]
        bss_struct_vars = [s for s in struct_vars if not s.in_zeropage]

        if zp_struct_vars:
            self.emit("\n; Struct variables (#ZP forced)")
            for sym in zp_struct_vars:
                if not getattr(sym, 'shared_slot', None) and sym.type.struct_info:
                    self.emit(f"{sym.asm_name()}:\t.res {sym.type.struct_info.size}")

        # Step 4: ALL non-pointer ARRAYS.
        # Default: BSS. #ZP forces them to ZP (in_zeropage already set by assign_zeropage pre-pass).
        array_vars: list[Symbol] = [
            s for s in all_vars
            if not s.is_const and s.address is None and s.is_array and not s.type.is_pointer
        ]
        zp_array_vars  = [s for s in array_vars if s.in_zeropage]
        bss_array_vars = [s for s in array_vars if not s.in_zeropage]

        if zp_array_vars:
            self.emit("\n; Arrays (#ZP forced)")
            for sym in zp_array_vars:
                if not getattr(sym, 'shared_slot', None):
                    self.emit(f"{sym.asm_name()}:\t.res {sym.get_total_array_size()}")

        # ZP overflow check: compute actual total ZP usage and verify it fits
        # Count dedicated system temps (not aliases to shared slots)
        zp_total = sum(handler_temps.values())
        zp_total += sum(size for name, size in temps_in_use.items() if name.lstrip("_") not in self.system_temp_slots)
        zp_total += sum(shared_slots_zp.values())
        for sym in pointer_scalars:
            if sym.in_zeropage and not getattr(sym, 'shared_slot', None):
                zp_total += 2
        for sym in pointer_arrays:
            if sym.in_zeropage and not getattr(sym, 'shared_slot', None):
                zp_total += sym.get_total_array_size()
        for sym in zp_byte_vars:
            if not getattr(sym, 'shared_slot', None):
                zp_total += 1
        for sym in zp_word_vars:
            if not getattr(sym, 'shared_slot', None):
                zp_total += 2
        for sym in zp_long_vars:
            if not getattr(sym, 'shared_slot', None):
                zp_total += 4
        for sym in zp_struct_vars:
            if not getattr(sym, 'shared_slot', None) and sym.type.struct_info:
                zp_total += sym.type.struct_info.size
        for sym in zp_array_vars:
            if not getattr(sym, 'shared_slot', None):
                zp_total += sym.get_total_array_size()
        # Also count #ZP forced pointer scalars and pointer arrays (already in pointer_scalars/arrays lists)
        zp_budget = 256 - self.zp_start
        if zp_total > zp_budget:
            from errors import CompileError
            raise CompileError(
                f"Zero page overflow: {zp_total} bytes needed but only {zp_budget} bytes available "
                f"(ZP range ${self.zp_start:02X}-$FF)"
            )

        # Emit ZP usage summary
        zp_end = self.zp_start + zp_total - 1 if zp_total > 0 else self.zp_start
        self.emit(f"; ZP usage: {zp_total} of {zp_budget} bytes (${self.zp_start:02X}-${zp_end:02X}), {zp_budget - zp_total} free")

        pointer_array_bss: list[Symbol] = [
            s for s in all_vars
            if (not s.is_const and s.address is None and s.is_array and s.type.is_pointer and not s.in_zeropage)
        ]

        pointer_scalar_bss: list[Symbol] = [
            s for s in all_vars
            if (not s.is_const and s.address is None and not s.is_array and s.type.is_pointer and not s.in_zeropage)
        ]

        # Switch to BSS for overflow, struct vars, arrays, and BSS shared slots
        if bss_byte_vars or bss_word_vars or bss_long_vars or bss_struct_vars or bss_array_vars or pointer_array_bss or pointer_scalar_bss or shared_slots_bss:
            self.emit("")
            self.emit("")
            self.emit("; ---------------------------------------------------------------------------")
            self.emit(f".segment \"{self.seg_bss}\"")

            if shared_slots_bss:
                self.emit("; Shared slots (BSS)")
                for slot_label, size in sorted(shared_slots_bss.items()):
                    self.emit(f"{slot_label}:\t.res {size}")
            
            if bss_byte_vars:
                self.emit("; Byte variables (BSS)")
                for sym in bss_byte_vars:
                    # Skip if already in shared slots
                    if not getattr(sym, 'shared_slot', None):
                        self.emit(f"{sym.asm_name()}:\t.res 1")
            
            if bss_word_vars:
                self.emit("; Word variables (BSS)")
                for sym in bss_word_vars:
                    # Skip if already in shared slots
                    if not getattr(sym, 'shared_slot', None):
                        self.emit(f"{sym.asm_name()}:\t.res 2")

            if bss_long_vars:
                self.emit("; Long variables (BSS)")
                for sym in bss_long_vars:
                    # Skip if already in shared slots
                    if not getattr(sym, 'shared_slot', None):
                        self.emit(f"{sym.asm_name()}:\t.res 4")
            
            if bss_struct_vars:
                self.emit("; Struct variables (BSS)")
                for sym in bss_struct_vars:
                    # Skip if already in shared slots
                    if not getattr(sym, 'shared_slot', None):
                        if sym.type.is_struct and sym.type.struct_info:
                            struct_size: int = sym.type.struct_info.size
                            self.emit(f"{sym.asm_name()}:\t.res {struct_size}")
                        else:
                            # Fallback (shouldn't happen if is_struct is correct)
                            self.emit(f"{sym.asm_name()}:\t.res 1")

            if pointer_scalar_bss:
                self.emit("; Pointer variables (BSS)")
                for sym in pointer_scalar_bss:
                    # Skip if already in shared slots
                    if not getattr(sym, 'shared_slot', None):
                        self.emit(f"{sym.asm_name()}:\t.res 2")

            if pointer_array_bss:
                self.emit("; Pointer arrays (BSS)")
                for sym in pointer_array_bss:
                    # Skip if already in shared slots
                    if not getattr(sym, 'shared_slot', None):
                        total_size = sym.get_total_array_size()
                        self.emit(f"{sym.asm_name()}:\t.res {total_size}")

            if bss_array_vars:
                self.emit("; Arrays (BSS)")
                for sym in bss_array_vars:
                    # Skip if already in shared slots
                    if not getattr(sym, 'shared_slot', None):
                        total_size = sym.get_total_array_size()
                        self.emit(f"{sym.asm_name()}:\t.res {total_size}")
        self.emit("")

        # Restore original code and return generated block
        vars_block = self.code
        self.code = saved_code
        return vars_block

    def gen_globals_header(self) -> None:
        """Generate globals header.
        Internal helper used during code generation.
        """
        self.emit("")
        self.emit("")
        self.emit("; ---------------------------------------------------------------------------")        
        self.emit(f".segment \"{self.seg_code}\"")
        self.emit("GLOBAL_START:")
        self.emit("; Globals initialization")
               

    def gen_globals_footer(self) -> None:
        """Generate globals footer.
        Internal helper used during code generation.
        """
        self.emit("\n; Call MAIN")
        self.emit(f"\tJSR {self.asm_symbol_name('MAIN')}")       
        self.emit("\tJMP *\n")       

    # Store the value of an initializer expression into dest (a scalar or an element).
    def _emit_init_value(self, dest: str, t: SemType, expr: Expr) -> None:
        """Constants as bytes; anything else through _gen_store_value (A, A/X or MATH0)."""
        width: int = 2 if t.is_pointer else t.width
        folded: Expr = fold_expr(subst_const(expr, cast(SymbolTable, self.current_symtab)))
        if isinstance(folded, IntLiteral):
            self._emit_const_bytes_to_addr(dest, folded.value, width)
            return
        self._gen_store_value(ExprType(SemType(t.base, t.is_pointer), ExprKind.VALUE), folded, self.tc_check(folded))
        if width == 4:
            for k in range(4):
                self.emit(f"\tLDA MATH0{'' if k == 0 else f'+{k}'}")
                self.emit(f"\tSTA {self._label_plus(dest, k)}")
            return
        self.emit(f"\tSTA {dest}")
        if width == 2:
            self.emit(f"\tSTX {self._label_plus(dest, 1)}")

    def gen_init(self, sym: Symbol, is_global_init: bool = False) -> None:
        """Generate init.
        Internal helper used during code generation.
        """
        # Skip const values - they don't need runtime initialization
        # Const arrays are stored in ROM (ARRAY_DATA_*) and accessed directly
        # Const scalars are baked into code at usage points
        # Const structs would need initialization if they existed, but we handle them below if needed
        if sym.is_const:
            return
        
        if sym.init is None:
            return
        
        # If this is a static local variable being initialized during procedure entry, skip it
        # (static variables are initialized once at program start, not on each entry)
        # But if we're in global initialization (is_global_init=True), process it normally
        if sym.is_static and sym.proc_name != "" and not is_global_init:
            # This will be initialized in the global initialization section
            return
        
        # Skip unused globals (locals handled elsewhere)
        # Exception: always initialize fixed-address variables (hardware ports) and variables with initializers
        if sym.proc_name == "" and sym.name not in self.used_globals and sym.address is None and sym.init is None:
            return

        # Emit source comment for variable initializers
        if sym.proc_name:
            self.emit_src_comment_for_local(sym.proc_name, sym.name)
        else:
            self.emit_src_comment_for_global(sym.name)

        if isinstance(sym.init, ExprInit):
            # Immediate initializer (folded first: -1, constant names and expressions)
            _init_folded: Expr = fold_expr(subst_const(sym.init.expr, cast(SymbolTable, self.current_symtab)))
            if isinstance(_init_folded, IntLiteral):
                val: int = _init_folded.value
                if sym.type.base == "BYTE" and not sym.type.is_pointer:
                    self._emit_store_byte_const(sym, val)
                elif sym.type.is_long:
                    # Emit 4-byte initialization for LONG.
                    # Group bytes by value (first-occurrence order) so each unique byte value
                    # needs only one LDA, with all its STA destinations following it.
                    # On 65C02, zero bytes use STZ instead (no LDA, preserving that group).
                    asm = sym.asm_name()
                    _gi_grp: dict[int, list[int]] = {}
                    for _bi in range(4):
                        _bv: int = (val >> (_bi * 8)) & 0xFF
                        _gi_grp.setdefault(_bv, []).append(_bi)
                    for _bv, _offsets in _gi_grp.items():
                        if _bv == 0 and self.is_65c02:
                            for _bi in _offsets:
                                _d = asm if _bi == 0 else f"{asm}+{_bi}"
                                self.emit(f"\tSTZ {_d}")
                        else:
                            self.emit(f"\tLDA #${_bv:02X}")
                            for _bi in _offsets:
                                _d = asm if _bi == 0 else f"{asm}+{_bi}"
                                self.emit(f"\tSTA {_d}")
                else:  # WORD or pointer → store both bytes
                    self._emit_store_word_const(sym, val)
                return
            
            if sym.type.is_struct and not sym.type.is_pointer and sym.type.struct_info is not None:
                self._gen_struct_copy(sym.asm_name(), sym.init.expr, sym.type.struct_info)
                return

            # Fallback: general expression (non-const), shared RHS evaluation
            self._emit_init_value(sym.asm_name(), sym.type, sym.init.expr)
            return

        if isinstance(sym.init, StringInit):
            self._emit_string_init(sym, sym.init.value)
            return

        if isinstance(sym.init, ListInit):
            # Check if this is a struct (array or single)
            struct_info: StructInfo | None = sym.type.struct_info
            is_struct_type: bool = sym.type.is_struct and not sym.type.is_pointer
            
            if is_struct_type:
                self._emit_init_slots(sym.asm_name(), self._init_slots(sym))
                return

            # Regular (non-struct) array; values folded first (-1, constant names / expressions)
            _symtab_li = cast(SymbolTable, self.current_symtab)

            init_values: list[Expr] = [fold_expr(subst_const(ex, _symtab_li)) for _off, _t, ex in self._init_slots(sym)]
            # numbers and addresses; a few addresses are stored one by one
            values: list[int | str | None] = [self._linker_constant(ex) for ex in init_values]
            if None in values or len(values) <= 2 and not all(isinstance(v, int) for v in values):
                self._emit_init_slots(sym.asm_name(), self._init_slots(sym))
                return

            # Constant array - optimize with loop copy
            array_len: int = len(values)
            is_long: bool = sym.type.is_long
            is_word: bool = (sym.type.base == "WORD" or sym.type.is_pointer) and not is_long
            dest_var: str = sym.asm_name()
            elem_size: int = 4 if is_long else (2 if is_word else 1)
            total_bytes: int = array_len * elem_size

            # For very short arrays (1-2 elements, up to 4 bytes), inline is better
            if array_len <= 2 or total_bytes <= 4:
                for i, v in enumerate(values):
                    self._emit_const_bytes_to_addr(self._label_plus(dest_var, i * elem_size), cast(int, v), elem_size)
            else:
                # Use loop for longer arrays
                element = SemType(sym.type.base, sym.type.is_pointer)
                arr_label = self._data_label([self._init_scalar(ex, element) for ex in init_values],
                                             "LONG" if is_long else "WORD" if is_word else "BYTE")
                self.emit(f"\t; Copy array [{', '.join(str(v) for v in values[:5])}{'...' if len(values) > 5 else ''}] ({array_len} elements, {total_bytes} bytes)")
                self._emit_block_copy(arr_label, dest_var, total_bytes)
            return

        self._raise_error("Complex initializer pattern not supported")


    _EQUATE_ALIGN: int = 24  # column for '=' in equate lines

    def emit_equate(self, name: str, value: str) -> None:
        """Emit an aligned equate: NAME = VALUE with padding to align '='."""
        pad = max(1, self._EQUATE_ALIGN - len(name))
        self.emit(f"{name}{' ' * pad}= {value}")

    # NAME = $value for every scalar constant (ASM blocks and LOW()/HIGH() refer to them).
    def _emit_const_equates(self, all_vars: list[Symbol]) -> None:
        """The value is written in the full width of the constant."""
        consts: list[Symbol] = [s for s in all_vars if s.is_const and not s.is_array and not s.type.is_struct
                                and s.address is None and s.const_value is not None]
        if not consts:
            return
        self.emit("\n; Constants")
        for sym in consts:
            bits: int = 8 * sym.type.width
            self.emit_equate(sym.asm_name(), f"${cast(int, sym.const_value) & ((1 << bits) - 1):0{bits // 4}X}")
        self.emit("")

    # One line of the generated code.
    def emit(self, line: str) -> None:
        """Append an assembly line to the output buffer.
        Rewrites internal names and tracks usage.
        """
        line = self._rewrite_internal_names(line)
        if not self._in_asm_block and line.startswith("\t") and ("+" in line or "-" in line):
            line = self._canonical_offsets(line)
        if self._volatile_access and self._INDIRECT_RE.match(line):
            line = f"{line}\t{VOLATILE_MARK}"
        self.code.append(line)

    def emit_src_comment_for_stmt(self, stmt) -> None:
        """Emit src comment for stmt.
        Internal helper used during code generation.
        """
        info = self.stmt_src.get(id(stmt))
        if info:
            # Support both 3-tuple and 4-tuple forms
            if len(info) == 3:
                fname, line, text = info
                col = 1
                self.current_stmt_info = (fname, line, col, text)
            else:
                fname, line, col, text = info
                self.current_stmt_info = (fname, line, col, text)
            if id(stmt) in self.continued_stmts:
                return
            display_line = self._map_clean_line_to_orig(fname, line)
            self.emit(f"\n; {fname} {display_line if display_line is not None else line}: {text}")

    def emit_src_comment_for_local(self, proc_name: str, var_name: str) -> None:
        """Emit src comment for local.
        Internal helper used during code generation.
        """
        info = self.local_decl_src.get((proc_name, var_name))
        if info:
            fname, line, col, text = info
            # Also attach current_stmt_info so subsequent raises have context
            self.current_stmt_info = (fname, line, col, text)
            display_line = self._map_clean_line_to_orig(fname, line)
            self.emit(f"\n; {fname} {display_line if display_line is not None else line}: {text}")

    def emit_src_comment_for_global(self, var_name: str) -> None:
        """Emit src comment for global.
        Internal helper used during code generation.
        """
        info = self.global_decl_src.get(var_name)
        if info:
            fname, line, col, text = info
            # Also attach current_stmt_info so subsequent raises have context
            self.current_stmt_info = (fname, line, col, text)
            display_line = self._map_clean_line_to_orig(fname, line)
            self.emit(f"\n; {fname} {display_line if display_line is not None else line}: {text}")

    def _map_clean_line_to_orig(self, fname: str, line: int | None) -> int | None:
        """Map clean line to orig.
        Internal helper used during code generation.
        """
        if fname and isinstance(line, int):
            orig_map = self.orig_line_map_per_file.get(fname)
            if orig_map and 1 <= line <= len(orig_map):
                return orig_map[line - 1]
        return line

    def _get_source_lines_for_file(self, fname: str | None) -> list[str] | None:
        """Return source lines for file.
        Internal helper used during code generation.
        """
        if not fname:
            return self.source_lines if self.source_lines else None
        orig_src = self.orig_source_lines_per_file.get(fname)
        if orig_src:
            return orig_src
        cleaned_src = self.file_lines.get(fname)
        if cleaned_src:
            return cleaned_src
        return self.source_lines if self.source_lines else None

    def _raise_error(self, msg: str, node: Any = None) -> NoReturn:
        """The position is that of the node, or of the current statement."""
        # Attach line/col and source text for better error output
        from errors import SemanticError
        place = ((node.filename, node.line, node.col) if getattr(node, "line", 0) and getattr(node, "filename", "")
                 else self.current_stmt_info[:3] if self.current_stmt_info else None)
        if place:
            fname, line, col = place
            mapped_line = self._map_clean_line_to_orig(fname, line)
            e = SemanticError(msg, line=mapped_line if mapped_line is not None else line, col=col)
            e._line_mapped = True
            src_lines = self._get_source_lines_for_file(fname)
            if src_lines:
                e.source_text = "\n".join(src_lines)
            if fname:
                e.filename = fname
            raise e
        else:
            # No statement context available — error will lack location
            raise SemanticError(msg)

    def _load_sym_addr(self, sym_name: str) -> None:
        """Load the compile-time (static) address of a symbol into A/X.
        Use only for arrays and ROM labels whose address is a link-time constant.
        For pointer-typed variables use _load_sym_base_addr instead.
        """
        self.emit(f"\tLDA #<{sym_name}")
        self.emit(f"\tLDX #>{sym_name}")

    def _load_sym_base_addr(self, sym: 'Symbol') -> None:
        """Load the base address for a subscript operation into A/X.
        For pointer parameters (byte^, word^, long^, struct^) this loads the
        runtime VALUE stored in the pointer variable (indirect base address).
        For regular arrays this loads the compile-time static address of the array.
        """
        if sym.type.is_pointer and not sym.is_array:
            # Pointer variable: value stored in sym IS the address we need
            self.emit(f"\tLDA {sym.asm_name()}")
            self.emit(f"\tLDX {sym.asm_name()}+1")
        else:
            # Static array: address is a link-time constant
            self._load_sym_addr(sym.asm_name())

    def _sym_operand(self, sym: Symbol, low_byte: bool = True) -> str:
        """Return an operand string for symbol `sym`.
        For const scalars emits immediate operand using the assembler constant
        (e.g., '#_NAME' or '#<_NAME'/'#>_NAME' for word low/high).
        For variables emits memory operand ('_NAME' or '_NAME+1' for high byte).
        For BYTE non-pointer variables, the high byte is always '#$00'.
        """
        is_16bit = sym.type.base in ("WORD", "LONG") or sym.type.is_pointer
        if sym.is_const:
            # Const scalars/bytes
            if sym.type.base == "WORD" or sym.type.is_pointer:
                # For word/pointer consts: use low/high byte operators
                prefix = '<' if low_byte else '>'
                return f"#{prefix}{sym.asm_name()}"
            else:
                return f"#{sym.asm_name()}"
        else:
            # Non-const: memory operand
            if not low_byte and not is_16bit:
                # BYTE variable has no high byte — logical value is 0
                return "#$00"
            return f"{sym.asm_name()}" + ("" if low_byte else "+1")

    # Constant → A, A/X or MATH0.
    def _gen_literal(self, expr: IntLiteral) -> None:
        """The high byte of a BYTE constant in a 16-bit context comes from its value: it is
        $FF for a negative number and for the result of ~."""
        t: SemType = self.tc_check(expr).sem_type
        target: SemType | None = self.assign_target_type
        if t.is_long and not self.force_word_result:
            self._gen_const_value(expr.value, 4)
            return
        byte_target: bool = target is not None and target.base == "BYTE" and not target.is_pointer
        wide: bool = t.width == 2 or self.force_word_result or not (self.suppress_byte_return_x or byte_target)
        self._gen_const_value(expr.value, 2 if wide else 1)

    # Number → A (1 byte), A/X (2 bytes) or MATH0 (4 bytes).
    def _gen_const_value(self, value: int, width: int) -> None:
        """Two's complement bytes of the value."""
        if width == 4:
            self._emit_const_bytes_to_addr("MATH0", value, 4)
            return
        self.emit(f"\tLDA #${value & 0xFF:02X}")
        if width == 2:
            self.emit(f"\tLDX #${(value >> 8) & 0xFF:02X}")

    def _str_to_bytes(self, content: str) -> list[int]:
        """Convert a string literal value to a list of byte values (0–255).
        Used for inline per-character emission (LDA #$XX paths).
        Raises SemanticError for characters outside 0–255 range.
        """
        result: list[int] = []
        for i, ch in enumerate(content):
            v = ord(ch)
            if v > 255:
                self._raise_error(
                    f"String literal: character at position {i} exceeds byte range "
                    f"(U+{v:04X}). Use \\x{v:02X} escape for byte values 0-255.")
            result.append(v)
        return result

    def _str_to_asm_directive(self, content: str, null_terminate: bool = True) -> str:
        """Convert string literal to a ca65 .byte directive with readable mixed format.

        Printable ASCII characters (0x20–0x7E, excluding '"') are grouped into
        quoted string segments. All other bytes (control chars, 0x7F, 0x80–0xFF,
        and the double-quote character) are emitted as individual $XX hex literals.

        Examples:
          'H1:TEST.TXT\\x9b'  →  '\\t.byte "H1:TEST.TXT", $9B, $00'
          'AB\\x01CD'          →  '\\t.byte "AB", $01, "CD", $00'
          '\\x9b\\x9b'         →  '\\t.byte $9B, $9B, $00'
        """
        parts: list[str] = []
        ascii_buf: list[str] = []
        for ch in content:
            v = ord(ch)
            if v > 255:
                self._raise_error(
                    f"String literal character U+{v:04X} exceeds byte range (0-255).")
            if 0x20 <= v <= 0x7E and ch != '"':   # printable ASCII, not double-quote
                ascii_buf.append(ch)
            else:
                if ascii_buf:
                    parts.append('"' + "".join(ascii_buf) + '"')
                    ascii_buf = []
                parts.append(f"${v:02X}")
        if ascii_buf:
            parts.append('"' + "".join(ascii_buf) + '"')
        if null_terminate:
            parts.append("$00")
        return "\t.byte " + ", ".join(parts)

    def _gen_string_literal(self, expr: StringLiteral) -> None:
        """Generate string literal address in A/X.
        Internal helper used during code generation.
        """
        self._load_sym_addr(self._string_label(expr.value))

    # ROM data of a text with its terminating 0.
    def _string_label(self, content: str) -> str:
        """Equal texts are stored once."""
        if content not in self.string_literals:
            self.string_id += 1
            self.string_literals[content] = f"__STR_DATA_{self.string_id}"
        return self.string_literals[content]

    def _gen_identifier(self, expr: Identifier) -> None:
        """Generate identifier.
        Internal helper used during code generation.
        """
        t: ExprType = self.tc_check(expr)
        sym: Symbol = self.current_symtab.lookup(expr.name)

        if sym.is_const:
            # Const arrays and structs: address of the ROM data
            if sym.is_array or sym.type.is_struct and not sym.type.is_pointer:
                self._load_sym_addr(self._const_data_label(sym))
                return
            
            # Const scalars
            if sym.const_value is None:
                self._raise_error(f"Constant '{sym.name}' has no value")
            # Use assembler-level constant reference so generated assembly can reference it
            if sym.type.base == "WORD" or sym.type.is_pointer:
                # Word/pointer constants: load low/high bytes using < and > operators
                self.emit(f"\tLDA #<{sym.asm_name()}")
                self.emit(f"\tLDX #>{sym.asm_name()}")
            else:
                # Byte constants: immediate symbol
                self.emit(f"\tLDA #{sym.asm_name()}")
            return

        # ADDR (pointer nebo pole)
        if t.kind == ExprKind.ADDR:
            if sym.type.is_pointer and not sym.is_array:
                # Load pointer value stored in the variable (A=low, X=high)
                asm: str = sym.asm_name()
                self.emit(f"\tLDA {asm}")
                self.emit(f"\tLDX {asm}+1")
            else:
                # Arrays decay to their address
                self._load_sym_addr(sym.asm_name())
            return

        # VALUE
        asm: str = sym.asm_name()
        # VALUE
        asm: str = sym.asm_name()
        if t.sem_type.is_long:
            # Load 32-bit value into MATH0
            # We can't use A/X for 32-bit values
            self.emit(f"\tLDA {asm}")
            self.emit(f"\tSTA MATH0")
            self.emit(f"\tLDA {asm}+1")
            self.emit(f"\tSTA MATH0+1")
            self.emit(f"\tLDA {asm}+2")
            self.emit(f"\tSTA MATH0+2")
            self.emit(f"\tLDA {asm}+3")
            self.emit(f"\tSTA MATH0+3")
            return

        self.emit(f"\tLDA {asm}")
        if t.sem_type.base == "WORD" or t.sem_type.is_pointer:
            self.emit(f"\tLDX {asm}+1")
        else:
            # BYTE → X = 0
            # Optimization: skip LDX #$00 if assignment target is BYTE (no need to set high byte)
            target_is_byte: None | bool = (self.assign_target_type and
                            hasattr(self.assign_target_type, 'base') and
                            self.assign_target_type.base == "BYTE" and
                            not getattr(self.assign_target_type, 'is_pointer', False))
            if (not target_is_byte or self.force_word_result) and not self.suppress_byte_return_x:
                self.emit("\tLDX #$00")

    def _collect_subscript_indices(self, expr: SubscriptExpr) -> tuple:
        """Collect all indices and base identifier from nested subscripts.
        
        For arr[i][j][k], returns ([k, j, i], Identifier('arr'))
        For struct_var.array_field[i][j], returns ([j, i], FieldAccess(...))
        (indices are collected in reverse order as we traverse the nesting)
        """
        indices = [expr.index]
        current: Expr = expr.array
        
        # Traverse nested subscripts
        while isinstance(current, SubscriptExpr):
            indices.append(current.index)
            current: Expr = current.array
        
        # current should now be an Identifier or FieldAccess
        if not isinstance(current, (Identifier, FieldAccess)):
            self._raise_error("Subscript base must be array identifier or field access")
        
        # Reverse to get correct order: [i, j, k]
        indices.reverse()
        
        return indices, current

    def _get_array_dimensions_for_codegen(self, sym: Symbol) -> list:
        """Get array dimensions for code generation.
        
        For 1D: returns [size] if size is known, [] if inferred
        For ND: returns [d1, d2, d3, ...] or [] if any dimension is inferred
        """
        if not sym.is_array:
            return []
        
        if sym.array_dims:
            # Multi-dimensional array
            if all(d is not None for d in sym.array_dims):
                return sym.array_dims
            else:
                # Some dimensions were inferred - can't do stride calculation
                return []
        return []

    def _calculate_element_width(self, sym: Symbol) -> int:
        """Calculate the width of each element accessed via subscript, in bytes.

        Two distinct cases for pointer symbols:
        - Array of pointers (byte^ arr[N]): each stored element IS a pointer → 2 bytes.
        - Pointer variable (byte^ dst): subscript steps through pointed-to elements,
          so element width is the size of the pointed-to type (1 for byte^, 2 for word^,
          4 for long^, struct size for struct^).
        """
        if sym.type.is_pointer:
            if sym.is_array:
                # Array of pointers — each element occupies one pointer slot (2 bytes)
                return 2
            else:
                # Pointer variable — element size is the pointed-to base type
                return sym.type.pointee_size
        return sym.type.width

    # True when the low bytes of the result may depend on higher bytes of a sub-result
    # (/ % >> anywhere in the arithmetic tree, or the count of a <<) — such expressions cannot be narrowed.
    @staticmethod
    def _expr_has_high_to_low_op(expr: Expr) -> bool:
        """Only the arithmetic tree is inspected (not subscripts or call arguments)."""
        if isinstance(expr, BinaryExpr):
            if expr.op in (BinOp.DIV, BinOp.MOD, BinOp.RSHIFT):
                return True
            if expr.op == BinOp.LSHIFT:
                return CodeGen._expr_has_high_to_low_op(expr.left) or CodeGen._expr_may_overflow(expr.right)
            if expr.op in (BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR):
                return (CodeGen._expr_has_high_to_low_op(expr.left)
                        or CodeGen._expr_has_high_to_low_op(expr.right))
            return False
        if isinstance(expr, UnaryExpr) and expr.op in (UnOp.NEG, UnOp.BNOT):
            return CodeGen._expr_has_high_to_low_op(expr.expr)
        return False

    # True when an expression contains an operation whose result can exceed its operands'
    # width (+ - * << and unary - ~): computed in a wider context it differs from the narrow
    # result, so it must be evaluated in that wider width.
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

    _KEEP: Any = object()       # a context flag that _gen_in_context() leaves as it is

    # Evaluate an expression with the context flags set, and restore them afterwards.
    def _gen_in_context(self, expr: Expr, target: Any = _KEEP, suppress_x: Any = _KEEP, force_word: Any = _KEEP) -> None:
        """target: assign_target_type, suppress_x: suppress_byte_return_x, force_word: force_word_result.  The only
        call of gen_expr() outside of itself: every evaluation with a context of its own goes through here."""
        saved = (self.assign_target_type, self.suppress_byte_return_x, self.force_word_result)
        if target is not self._KEEP:
            self.assign_target_type = target
        if suppress_x is not self._KEEP:
            self.suppress_byte_return_x = suppress_x
        if force_word is not self._KEEP:
            self.force_word_result = force_word
        try:
            self.gen_expr(expr)
        finally:
            self.assign_target_type, self.suppress_byte_return_x, self.force_word_result = saved

    # Evaluate an array index for the pointer (TMP0) paths: A (BYTE) or A/X (WORD).
    def _gen_index_value(self, index: Expr) -> bool:
        """Returns True when A/X hold a 16-bit index.  A BYTE index containing + / - is
        computed in 16 bits (addition and subtraction are promoted symmetrically, like in
        WORD contexts); a plain BYTE index is zero-extended (X = 0)."""
        t: SemType = self.tc_check(index).sem_type
        if t.is_long:
            self._gen_operand(index, True)
            return True
        is_word: bool = t.base != "BYTE" or t.is_pointer
        promote: bool = not is_word and self._expr_may_overflow(index)
        self._gen_in_context(index, None, False, promote)
        return is_word or promote

    # Cheapest way to multiply by n: (cost, steps), '<' = * 2, '+' / '-' = add / subtract the operand.
    @staticmethod
    @lru_cache(maxsize=None)
    def _multiply_steps(n: int, shift: int, add: int) -> tuple[int, str]:
        """shift, add: cycles of the two steps.  15 = 16 - 1: "<<<<-"."""
        if n == 1:
            return 0, ""
        if n & 1 == 0:
            cost, steps = CodeGen._multiply_steps(n >> 1, shift, add)
            return cost + shift, steps + "<"
        found = [(*CodeGen._multiply_steps(m, shift, add), step) for m, step in ((n - 1, "+"), (n + 1, "-")) if m <= 0xFFFF]
        cost, steps, step = min(found, key=lambda f: f[0])
        return cost + add, steps + step

    # True when a product with the constant n needs no runtime routine.
    def _multiplies_inline(self, n: int, wide: bool, word_operand: bool) -> bool:
        """wide: 16-bit result.  8 bits are always faster than __MUL8_A (35 cycles at most, 200 there);
        with 16 bits the number of additions decides about the size.  x * 0: x is evaluated, then 0 loaded."""
        if n <= 0 or not wide:
            return n >= 0
        steps: str = self._multiply_steps(n, 7, 18 if word_operand else 8)[1]
        return len(steps.replace("<", "")) <= (1 if word_operand else 2)

    # (A or A/X) * constant n → A (low) / X (high).
    def _gen_index_multiply(self, n: int, offset_fits_byte: bool = False, word_index: bool = False) -> None:
        """word_index: the operand is 16-bit (A/X), otherwise only A is valid.
        offset_fits_byte: only 8 bits of the product matter (X = 0).

        The partial result is shifted left, the operand added or subtracted (_multiply_steps()).
        Multiples of 256 are byte moves.
        Uses TMP3 (operand) and TMP4 (high byte of the partial result); Y is preserved."""
        if offset_fits_byte and word_index:
            word_index = False
        if n == 1 or n <= 0:
            if n <= 0:
                self.emit("\tLDA #$00")
            if n <= 0 or not word_index:
                self.emit("\tLDX #$00")
            return
        if offset_fits_byte:
            if n & 0xFF == 0:
                self.emit("\tLDA #$00")
            else:
                steps: str = self._multiply_steps(n & 0xFF, 2, 5)[1]
                if steps.strip("<"):
                    self.emit("\tSTA TMP3")
                for step in steps:
                    if step == "<":
                        self.emit("\tASL A")
                    else:
                        self.emit("\tCLC" if step == "+" else "\tSEC")
                        self.emit(f"\t{'ADC' if step == '+' else 'SBC'} TMP3")
            self.emit("\tLDX #$00")
            return
        if n & 0xFF == 0:
            # x * (m * 256): the low byte of x * m becomes the high byte
            if (n >> 8) & 0xFF != 1:
                self._gen_index_multiply((n >> 8) & 0xFF, offset_fits_byte=True)
            self.emit("\tTAX")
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
        steps = self._multiply_steps(n, 7, 18 if word_index else 8)[1]
        may_wrap: bool = word_index or n * 255 > 0xFFFF     # then ROL may leave the carry set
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
        width: of the place in bytes, for / % >> of a negative number (an index has 2)."""
        try:
            return const_literal(expr, self.current_symtab, self.struct_registry, width).value
        except Exception:
            return None

    # Storage of a small static array: (base_label, element_width, dims) when it fits in 256 bytes.
    def _small_array_layout(self, sym: Symbol) -> tuple[str, int, list[int]] | None:
        """Indexed absolute addressing (LDA base+off,Y) is used for arrays whose whole
        storage fits in 256 bytes, so every in-bounds byte offset fits in an index
        register.  Elements must be BYTE, WORD, LONG or pointers (struct elements go
        through field access).  PORT arrays keep the generic pointer path.
        """
        if not sym.is_array or sym.is_port:
            return None
        dims: list = self._get_array_dimensions_for_codegen(sym)
        if not dims or any(d is None or d <= 0 for d in dims):
            return None
        if sym.type.is_struct and not sym.type.is_pointer:
            return None
        width: int = self._calculate_element_width(sym)
        total: int = width
        for d in dims:
            total *= d
        if width not in (1, 2, 4) or total > 256:
            return None
        if sym.is_const:
            if not sym.init:
                return None
            return self._const_data_label(sym), width, list(dims)
        return sym.asm_name(), width, list(dims)

    # Describe an element access of a small static array, or None.
    def _small_array_access(self, expr: SubscriptExpr) -> tuple[str, int, int, Expr | None, int, Symbol] | None:
        """Return (label, width, const_off, var_index, var_scale, sym):
        byte k of the element is at label+const_off+k, plus var_index*var_scale in an
        index register when var_index is not None.  Constant indices are folded into
        const_off; every non-constant index must be BYTE-typed.
        """
        indices: list[Expr] = []
        cur: Expr = expr
        while isinstance(cur, SubscriptExpr):
            if self._is_pointer_element(cur.array):
                return None
            indices.append(cur.index)
            cur = cur.array
        if not isinstance(cur, Identifier):
            return None
        indices.reverse()
        try:
            sym: Symbol = self.current_symtab.lookup(cur.name)
        except KeyError:
            return None
        lay = self._small_array_layout(sym)
        if lay is None:
            return None
        label, width, dims = lay
        if len(indices) != len(dims):
            return None  # partial subscript (row address) — not an element access
        strides: list[int] = []
        stride: int = width
        for d in reversed(dims):
            strides.insert(0, stride)
            stride *= d
        const_off: int = 0
        var_terms: list[tuple[Expr, int]] = []
        for idx, st in zip(indices, strides):
            c: int | None = self._try_eval_const(idx)
            if c is not None:
                const_off += c * st
            elif self._is_byte_index(idx):
                idx, c = self.loops.split_index(idx, st, sym, stride - width if len(dims) > 1 else None)
                const_off += c * st
                var_terms.append((idx, st))
            else:
                return None
        if not var_terms:
            return label, width, const_off, None, 1, sym
        if len(var_terms) == 1:
            return label, width, const_off, var_terms[0][0], var_terms[0][1], sym
        # Several variable indices (or an odd stride): byte offset as an 8-bit expression.
        off_expr: Expr | None = None
        for idx, st in var_terms:
            term: Expr = idx if st == 1 else BinaryExpr(idx, BinOp.MUL, IntLiteral(st))
            off_expr = term if off_expr is None else BinaryExpr(off_expr, BinOp.ADD, term)
        return label, width, const_off, off_expr, 1, sym

    # Size of the elements of a 1-D array of structs with at most 256 bytes, or None.
    def _small_struct_size(self, sym: Symbol) -> int | None:
        """PORT arrays keep the generic pointer path."""
        if (not sym.is_array or sym.is_const or sym.is_port or not sym.type.is_struct
                or sym.type.is_pointer or sym.type.struct_info is None):
            return None
        dims: list = self._get_array_dimensions_for_codegen(sym)
        size: int = sym.type.struct_info.size
        return size if len(dims) == 1 and dims[0] is not None and dims[0] * size <= 256 else None

    # Describe a scalar field of an element of a small 1-D struct array (arr[i].f, arr[i].a.b).
    def _small_struct_field_access(self, expr: FieldAccess) -> tuple[str, int, int, Expr | None, int, Symbol] | None:
        """Same tuple as _small_array_access; the element is the field itself and the
        variable index is scaled by the struct size.  Requires the whole struct array
        to fit in 256 bytes and a constant or BYTE index."""
        if expr.is_deref:
            return None
        try:
            field_off, base = self._calculate_nested_field_offset(expr)
            parent_t: SemType = self.tc_check(expr.object, read_check_enabled=False).sem_type
            field_t: SemType = self.tc_check(expr, read_check_enabled=False).sem_type
        except SemanticError:
            return None
        if not isinstance(base, SubscriptExpr) or not isinstance(base.array, Identifier):
            return None
        if parent_t.struct_info is not None:
            for f in parent_t.struct_info.fields:
                if f.name == expr.field.upper() and f.array_sizes:
                    return None  # array field: its address is the value
        if field_t.is_struct and not field_t.is_pointer:
            return None
        try:
            sym: Symbol = self.current_symtab.lookup(base.array.name)
        except KeyError:
            return None
        size: int | None = self._small_struct_size(sym)
        width: int = field_t.width
        if size is None or width not in (1, 2, 4):
            return None
        c: int | None = self._try_eval_const(base.index)
        if c is not None:
            return sym.asm_name(), width, c * size + field_off, None, 1, sym
        if not self._is_byte_index(base.index):
            return None
        index, c = self.loops.split_index(base.index, size, sym)
        return sym.asm_name(), width, field_off + c * size, index, size, sym

    # Element access descriptor for arr[...] or arr[i].field of a small static array, or None.
    def _small_element_access(self, expr: Expr) -> tuple[str, int, int, Expr | None, int, Symbol] | None:
        """Dispatch to the array / struct-field variant."""
        if isinstance(expr, SubscriptExpr):
            return self._small_array_access(expr)
        if isinstance(expr, FieldAccess):
            return self._small_struct_field_access(expr)
        return None

    # True when `expr` is a BYTE-typed (non-pointer) value usable directly as an 8-bit index.
    def _is_byte_index(self, expr: Expr) -> bool:
        """A BYTE index whose low byte does not depend on the bits above it: an index has 16 bits (EXPR-5)."""
        try:
            t: SemType = self.tc_check(expr).sem_type
        except SemanticError:
            return False
        return t.base == "BYTE" and not t.is_pointer and not t.is_struct and self._low_byte_exact(expr)

    # True when an expression computed in 8 bits gives the low byte of its value in 16 bits.
    @staticmethod
    def _low_byte_exact(expr: Expr) -> bool:
        """+ - * & | ^ << keep it; / % >> and comparisons only with operands that do not overflow: (b - 200) / 7."""
        if isinstance(expr, BinaryExpr):
            exact: bool = CodeGen._low_byte_exact(expr.left) and CodeGen._low_byte_exact(expr.right)
            if expr.op in (BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT, BinOp.LAND, BinOp.LOR):
                return exact
            return exact and not CodeGen._expr_may_overflow(expr.left) and not CodeGen._expr_may_overflow(expr.right)
        if isinstance(expr, UnaryExpr) and expr.op in (UnOp.NEG, UnOp.BNOT, UnOp.NOT):
            return CodeGen._low_byte_exact(expr.expr) and (expr.op != UnOp.NOT or not CodeGen._expr_may_overflow(expr.expr))
        return True

    # Memory operand of an index that a single LDX / LDY can load (A untouched), or None.
    def _index_operand(self, index: Expr | None, scale: int) -> str | None:
        """Scale 1 only.  A scalar variable (of a WORD the low byte), low(w), an element or a field at a
        constant place."""
        if index is None or scale != 1:
            return None
        if not isinstance(index, Identifier):
            mem = self._byte_mem_operand(index)
            return mem[0] if mem is not None and mem[1] is None and not mem[0].startswith("#") else None
        try:
            isym: Symbol = self.current_symtab.lookup(index.name)
        except KeyError:
            return None
        return None if isym.is_array or isym.type.is_struct else self._sym_operand(isym, low_byte=True)

    _MAX_INDEX_STEPS = 3        # 4 of them are longer and slower than CLC / ADC / TAY

    # i + 1, i - 2 … as an 8-bit offset: (i, steps), when INX / INY or DEX / DEY can do it; else None.
    def _stepped_index(self, index: Expr | None, scale: int) -> tuple[Expr, int] | None:
        """(i, 0) for an index that needs no step.  Not for pointers and large arrays: their offset
        has 16 bits."""
        steps, base = 0, index
        while isinstance(base, BinaryExpr) and base.op in (BinOp.ADD, BinOp.SUB):
            n, rest = self._try_eval_const(base.right), base.left
            if n is None and base.op == BinOp.ADD:
                n, rest = self._try_eval_const(base.left), base.right
            if n is None:
                return None
            steps += n if base.op == BinOp.ADD else -n
            base = rest
        steps = (steps + 128 & 0xFF) - 128
        if base is None or abs(steps) > self._MAX_INDEX_STEPS or self._index_operand(base, scale) is None:
            return None
        return base, steps

    # Evaluate a BYTE index expression into X or Y, multiplied by a constant scale (8-bit result).
    def _emit_index_to_reg(self, index: Expr, scale: int, reg: str = "Y") -> None:
        """Leaves reg = index * scale (8-bit).  Clobbers A (and for scales that are not
        powers of two also X, TMP3, TMP4) unless _stepped_index() knows the index."""
        cache_key = self._index_cache_key(index, scale)
        if cache_key is not None and self._index_reg_holds(reg, cache_key):
            return  # reg still holds index*scale from an earlier access
        self._emit_index_to_reg_uncached(index, scale, reg)
        if cache_key is not None:
            self._idx_reg_cache[reg] = (cache_key, len(self.code), self.code[-1] if self.code else None)

    # A BYTE value (an index, an operand, the low byte of an index) → A, X is not set.
    def _gen_byte_value(self, expr: Expr) -> None:
        """Without the width of the statement around it."""
        self._gen_in_context(expr, None, True, False)

    # Emit the index computation (no cache lookup).
    def _emit_index_to_reg_uncached(self, index: Expr, scale: int, reg: str) -> None:
        """See _emit_index_to_reg.  In a loop the product can wait in a hidden variable."""
        offset: Expr | None = self.loops.offset_of(index, scale)
        if offset is not None:
            index, scale = offset, 1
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
        number: int | None = self._try_eval_const(index)
        if number is not None:
            self.emit(f"\tLD{reg} #${number * scale & 0xFF:02X}")
            return
        self._gen_byte_value(index)
        if scale & (scale - 1) == 0:
            for _ in range(scale.bit_length() - 1):
                self.emit("\tASL A")
        else:
            self._gen_index_multiply(scale, offset_fits_byte=True)  # A = index*scale (8-bit)
        self.emit(f"\tTA{reg}")

    # Cache key (asm name, scale) for a plain-variable index whose value can be tracked, else None.
    def _index_cache_key(self, index: Expr | None, scale: int) -> tuple[str, int] | None:
        """Only ordinary (non-port, non-fixed-address) scalar variables are cached."""
        if not isinstance(index, Identifier):
            return None
        try:
            isym: Symbol = self.current_symtab.lookup(index.name)
        except KeyError:
            return None
        if (isym.is_array or isym.is_const or isym.is_port or isym.is_volatile
                or isym.address is not None or isym.type.is_struct):
            return None
        return isym.asm_name().upper(), scale

    _IDX_REG_WRITERS: dict[str, set[str]] = {
        "Y": {"LDY", "TAY", "INY", "DEY", "PLY"},
        "X": {"LDX", "TAX", "INX", "DEX", "PLX", "TSX"},
    }
    _MEM_WRITERS: set[str] = {"STA", "STX", "STY", "STZ", "INC", "DEC", "ASL", "LSR",
                              "ROL", "ROR", "TRB", "TSB"}

    # Labels that are only targets of forward jumps (never loop heads).
    _FWD_ONLY_LABEL_RE = re.compile(
        r"__ZAP_(then|else|endif|REL_ELSE_TMP|REL_TRUE|REL_END|endwhile|cond_next|cond_true|"
        r"CMP_TRUE|CMP_END|INC_WORD|NO_CARRY|FIELD_NO_CARRY)_\d+$")
    _BRANCH_OPS_ALL: set[str] = {"BEQ", "BNE", "BCC", "BCS", "BMI", "BPL", "BVC", "BVS", "BRA"}

    # True when the code emitted since the cached index computation provably left reg = key intact.
    def _index_reg_holds(self, reg: str, key: tuple[str, int]) -> bool:
        """Forward scan of self.code from the cache point with a tiny dataflow:
        state is valid / invalid / dead (after JMP/BRA/RTS).  Branches record the state
        for their target label; a forward-only label is valid only if the fall-through
        and every recorded branch into it are valid and no code before the cache point
        refers to it.  Writes to reg, JSR, writes to the index variable and indirect
        stores invalidate; other labels and ASM blocks end the scan (not valid)."""
        entry = self._idx_reg_cache.get(reg)
        if entry is None or entry[0] != key:
            return False
        _key, pos, last_line = entry
        if pos > len(self.code) or pos == 0 or self.code[pos - 1] is not last_line:
            return False
        # memory cells whose change invalidates the value: the index variable (both bytes of
        # a WORD index) and, for an address kept in TMP0, TMP0 itself
        cells: set[str] = {key[0], f"{key[0]}+1"}
        if reg == "TMP0":
            tmp0: str = self._rewrite_internal_names("TMP0")
            cells |= {tmp0, f"{tmp0}+1"}
        writers: set[str] = self._IDX_REG_WRITERS.get(reg, set())
        state: str = "valid"
        preds: dict[str, bool] = {}
        for line in self.code[pos:]:
            code: str = line.split(";", 1)[0].strip()
            if not code:
                if "ASM_BLOCK" in line:
                    return False
                continue
            first: str = code.split()[0]
            if code.endswith(":") or first.endswith(":"):
                lbl: str = code.split(":", 1)[0]
                if self._FWD_ONLY_LABEL_RE.match(lbl) is None:
                    return False
                # a branch from code before the cache point comes without the value
                earlier: bool = self._label_is_referenced(lbl, upto=pos)
                reached: bool = state != "dead" or lbl in preds or earlier
                ok: bool = state != "invalid" and preds.get(lbl, True) and not earlier
                state = ("valid" if ok else "invalid") if reached else "dead"
                continue
            parts = code.split(None, 1)
            op: str = parts[0].upper()
            if op.startswith(".") or "=" in code:
                continue  # directive / equate
            if op in self._BRANCH_OPS_ALL or op == "JMP":
                if len(parts) < 2 or parts[1].strip().startswith("("):
                    return False
                if state != "dead":
                    tgt: str = parts[1].strip()
                    preds[tgt] = preds.get(tgt, True) and state == "valid"
                if op in ("JMP", "BRA"):
                    state = "dead"
                continue
            if state == "dead":
                continue
            if op in ("RTS", "RTI"):
                state = "dead"
                continue
            if op in writers or op in ("JSR", "BRK"):
                state = "invalid"
                continue
            if op in self._MEM_WRITERS and len(parts) > 1:
                operand: str = parts[1].upper().replace(" ", "")
                if operand.startswith("(") or operand.split(",")[0] in cells:
                    state = "invalid"
        return state == "valid"

    # True when an instruction in self.code[:upto] refers to label `lbl`.
    def _label_is_referenced(self, lbl: str, upto: int | None = None) -> bool:
        """Word-boundary search over the emitted code (labels are unique)."""
        pat = re.compile(r"(?<![\w$])" + re.escape(lbl) + r"(?![\w$])")
        for line in (self.code if upto is None else self.code[:upto]):
            code: str = line.split(";", 1)[0]
            if pat.search(code) and not code.strip().startswith(lbl + ":"):
                return True
        return False

    # True when a BYTE value loaded into A must also clear X (16-bit consumer).
    def _byte_load_needs_x(self) -> bool:
        """X must be zeroed unless the consumer is known to use only A."""
        if self.suppress_byte_return_x:
            return False
        if self.assign_target_type and hasattr(self.assign_target_type, 'base'):
            if (self.assign_target_type.base == "BYTE"
                    and not getattr(self.assign_target_type, 'is_pointer', False)):
                return False
        return True

    # Load an element of a small array (indexed via Y, or absolute when all indices are constant).
    def _emit_small_array_load(self, acc: tuple[str, int, int, Expr | None, int, Symbol]) -> None:
        """Result: BYTE → A (X cleared if needed), WORD/pointer → A/X, LONG → MATH0.
        Flags after a WORD load reflect X (as for WORD variable loads)."""
        label, width, off, var, scale, _sym = acc
        suffix: str = ""
        if var is not None:
            reg: str = "X" if width == 1 and self.loops.use_x(var, scale) else "Y"
            self._emit_index_to_reg(var, scale, reg)
            suffix = f",{reg}"

        def addr(k: int) -> str:
            return self._label_plus(label, off + k) + suffix
        if width == 1:
            self.emit(f"\tLDA {addr(0)}")
            if self._byte_load_needs_x():
                self.emit("\tLDX #$00")
        elif width == 2:
            # Same order as WORD variable loads (LDA lo / LDX hi)
            self.emit(f"\tLDA {addr(0)}")
            self.emit(f"\tLDX {addr(1)}")
        else:
            for k in range(4):
                self.emit(f"\tLDA {addr(k)}")
                self.emit(f"\tSTA MATH0{'' if k == 0 else f'+{k}'}")

    # Byte operands (low → high) of an addressable value, zero-extended / truncated to `width`.
    def _wide_operand_bytes(self, expr: Expr, width: int, allow_volatile: bool = False,
                            walking: bool = False) -> tuple[list[str], tuple[Expr, int] | None] | None:
        """Returns (operands, index): operands are '#$xx' or 'label+k' strings; when index
        (var, scale) is not None they contain '{R}' to be replaced by the index register.
        Handles constants, scalar variables, fields of struct variables, elements / fields of
        small arrays and elements that a loop pointer follows.  None when the value needs
        evaluation.  walking: the caller uses _place_operands(), so '(pointer)@place' is
        possible, too: byte k at (pointer),Y with Y = index + k."""
        if isinstance(expr, BytePlace):
            return (list(expr.operands) + ["#$00"] * width)[:width], None
        c: int | None = self._try_eval_const(expr)
        if c is not None:
            return [f"#${(c >> (8 * k)) & 0xFF:02X}" for k in range(width)], None
        if isinstance(expr, (UnaryExpr, BinaryExpr, CallExpr, Identifier)):
            static = self._static_operand(expr)
            if static is not None:
                return (static + ["#$00"] * 4)[:width], None
        if isinstance(expr, Identifier):
            try:
                sym: Symbol = self.current_symtab.lookup(expr.name)
            except KeyError:
                return None
            if sym.is_array or sym.is_const or (sym.type.is_struct and not sym.type.is_pointer):
                return None
            if not allow_volatile and (sym.is_port or sym.is_volatile or sym.address is not None):
                return None
            w: int = 2 if sym.type.is_pointer else sym.type.width
            asm: str = sym.asm_name()
            return [self._label_plus(asm, k) if k < w else "#$00" for k in range(width)], None
        if isinstance(expr, FieldAccess) and not expr.is_deref:
            try:
                ft: SemType = self.tc_check(expr, read_check_enabled=False).sem_type
                off, base = self._calculate_nested_field_offset(expr)
            except SemanticError:
                return None
            if isinstance(base, Identifier) and not (ft.is_struct and not ft.is_pointer):
                try:
                    bsym: Symbol = self.current_symtab.lookup(base.name)
                except KeyError:
                    bsym = None  # type: ignore[assignment]
                if (bsym is not None and not bsym.is_array and bsym.type.is_struct
                        and not bsym.type.is_pointer and not bsym.is_const
                        and (allow_volatile or not (bsym.is_port or bsym.is_volatile or bsym.address is not None))):
                    fw: int = 2 if ft.is_pointer else ft.width
                    basm: str = bsym.asm_name()
                    return [self._label_plus(basm, off + k) if k < fw else "#$00" for k in range(width)], None
        if isinstance(expr, (SubscriptExpr, FieldAccess)):
            acc = self._small_element_access(expr)
            if acc is None:
                return self._loop_element_bytes(expr, width, walking) or self._pointed_bytes(expr, width, walking)
            label, ew, eoff, var, scale, asym = acc
            if not allow_volatile and (asym.is_volatile or asym.address is not None):
                return None
            sfx: str = "" if var is None else ",{R}"
            ops = [self._label_plus(label, eoff + k) + sfx if k < ew else "#$00" for k in range(width)]
            return ops, (None if var is None else (var, scale))
        if isinstance(expr, DerefExpr):
            return self._loop_element_bytes(expr, width, walking) or self._pointed_bytes(expr, width, walking)
        return None

    # The same for p^, p^.field and p[constant] with a pointer variable in zero page.
    def _pointed_bytes(self, expr: Expr, width: int, walking: bool) -> tuple[list[str], tuple[Expr, int] | None] | None:
        """The index is the constant offset of the value.  Volatile data is read and written elsewhere."""
        if not walking or self._is_volatile_data_access(expr):
            return None
        t: ExprType = self.tc_check(expr, read_check_enabled=False)
        if t.kind == ExprKind.ADDR or t.sem_type.is_struct and not t.sem_type.is_pointer:
            return None
        label, pointer, off, terms = self._analyse_location(expr)
        name: str | None = self._zp_pointer(pointer) if label is None and not terms else None
        size: int = 2 if t.sem_type.is_pointer else t.sem_type.width
        if name is None or not 0 <= off <= 256 - size:
            return None
        ops = [f"({name})@={name}+{off + k}" if k < size else "#$00" for k in range(width)]
        return ops, (self._constant_indices.setdefault(off, IntLiteral(off)), 1)

    # True when no byte of a source can be changed by the bytes of the destination stored before it is read.
    def _bytes_can_be_moved(self, dst: Expr, sources: list[Expr], operands: list[list[str]]) -> bool:
        """operands: of all of them; only those of _pointed_bytes() matter.  A pointer can point to a part of the destination, or the destination is the pointer itself
        (p = p^.next).  The same place on both sides is no problem: byte k is read before it is stored."""
        def place(e: Expr) -> tuple[Expr | None, int]:
            """The pointer and the offset for p^, p^.field, p[n]."""
            if not isinstance(e, (DerefExpr, SubscriptExpr, FieldAccess)):
                return None, 0
            label, pointer, off, _terms = self._analyse_location(e)
            return (pointer, off) if label is None else (None, 0)

        def is_private(e: Expr, pointer: Expr) -> bool:
            """A variable that no pointer can reach, and that is not the pointer or in its place (a
            local variable can share it when the pointer is not needed any more)."""
            if not self._is_out_of_reach(e, True):
                return False
            if not isinstance(e, Identifier) or not isinstance(pointer, Identifier):
                return isinstance(pointer, Identifier)      # a constant or a field
            sym: Symbol = self.current_symtab.lookup(e.name)
            through: Symbol = self.current_symtab.lookup(pointer.name)
            return sym is not through and (sym.shared_slot is None or sym.shared_slot != through.shared_slot)

        if not any("@=" in ops[0] for ops in operands):
            return True
        to, to_off = place(dst)
        for e in sources:
            source, off = place(e)
            if source is None and to is None:
                continue
            if source is not None and to is not None:
                if expr_key(source) != expr_key(to) or off != to_off:
                    return False
            elif not (is_private(dst, source) if source is not None else is_private(e, cast(Expr, to))):
                return False
        return True

    # The same for an element followed by a loop pointer with an offset (codegen_loops.py).
    def _loop_element_bytes(self, expr: Expr, width: int, walking: bool) -> tuple[list[str], tuple[Expr, int] | None] | None:
        """None for everything else."""
        if not self.loops.has_offsets() or self._is_volatile_data_access(expr):
            return None
        t: ExprType = self.tc_check(expr, read_check_enabled=False)
        if t.kind == ExprKind.ADDR or t.sem_type.is_struct and not t.sem_type.is_pointer:
            return None
        size: int = 2 if t.sem_type.is_pointer else t.sem_type.width
        return self.loops.byte_operands(self._analyse_location(expr), size, width, walking)

    # Load the index registers of several operands; returns their final texts (low byte first).
    def _place_operands(self, operands: list[tuple[list[str], tuple[Expr, int] | None]]) -> tuple[list[list[str]], bool] | None:
        """The second result: Y has to be moved between the bytes, see _walk().  Then Y is the
        offset of the loop elements and one other index can be in X.  None: not possible."""
        walker = next((index for ops, index in operands if index is not None and ops[0].startswith("(")), None)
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
        if others:
            self._emit_index_to_reg(others[0][0], others[0][1], "X")
        self._emit_index_to_reg(*walker, "Y")
        texts: list[list[str]] = []
        for ops, index in operands:
            if index is None or not self._same_index(index, walker):
                texts.append([o.replace("{R}", "X") for o in ops])
            else:                           # Y moves, so every byte has the operand of the first one
                first: str = ops[0].replace("{R}", "Y").split("@")[0]
                if first.startswith("("):
                    first += ",Y"
                texts.append([o if o.startswith("#") else first for o in ops])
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
        """Variables and constants combined with + - & | ^ and multiplication by a constant
        that needs no runtime routine."""
        if self._try_eval_const(index) is not None or self._stepped_index(index, 1) is not None:
            return True
        if not isinstance(index, BinaryExpr):
            return False
        index = self.constant_factor_right(index)
        n: int | None = self._try_eval_const(index.right)
        if index.op == BinOp.MUL:
            return n is not None and 0 < n < 256 and self._multiplies_inline(n, False, False) and self._is_plain_index_expr(index.left)
        return index.op in self._WIDE_ALU and self._direct_operand(index.right) is not None and self._is_plain_index_expr(index.left)

    # True when two (index, scale) of operands give the same register value: the same expression, or the same ordinary variable.
    def _same_index(self, a: tuple[Expr, int], b: tuple[Expr, int]) -> bool:
        """Two occurrences of `i` are different objects (a[i] = a[i] - b[i + d])."""
        key = self._index_cache_key(*a)
        return a[0] is b[0] and a[1] == b[1] or key is not None and key == self._index_cache_key(*b)

    # Assign index registers (Y first, then X) to up to two distinct index specs; emit their loads.
    def _setup_wide_indices(self, specs: list[tuple[Expr, int] | None], first: str = "Y") -> list[str] | None:
        """Returns the register name per spec ('' when not indexed) or None if > 2 distinct
        indices are needed or the second one would destroy the first.  The first register (Y, or X for a
        shift in memory: then only one index) is computed first."""
        distinct: list[tuple[Expr, int]] = []
        for sp in specs:
            if sp is not None and not any(self._same_index(sp, d) for d in distinct):
                distinct.append(sp)
            elif sp is not None and self._expr_has_calls(sp[0]):
                return None     # a[f()] op= e is a[f()] = a[f()] op e: two calls
        if len(distinct) == 2 and (not self._is_plain_index_expr(distinct[1][0])
                                   or self.loops.use_x(*distinct[0]) and self.loops.offset_of(*distinct[1]) is not None):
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
        t: SemType = lhs_t.sem_type
        if t.is_struct and not t.is_pointer:
            return False
        width: int = 2 if t.is_pointer else t.width
        if width != 1 and self._emit_wide_copy(lhs, rhs, width):
            return True
        if t.is_pointer or not isinstance(rhs, BinaryExpr) or rhs.op not in self._WIDE_OPS:
            return False
        try:
            types = [self.tc_check(x) for x in (rhs, rhs.left, rhs.right)]
        except SemanticError:
            return False
        if any(x.sem_type.is_pointer or x.sem_type.is_struct or x.kind == ExprKind.ADDR for x in types):
            return False
        if types[0].sem_type.width < 2 and width < 4:
            return False                    # (a LONG target: BYTE operands are computed in 32 bits)
        rhs = self._power_of_two_as_shift(rhs)
        if rhs.op in (BinOp.LSHIFT, BinOp.RSHIFT):
            return self._emit_wide_shift_assign(lhs, rhs, width)
        return width > 1 and self._emit_wide_alu(lhs, rhs, width)

    # 15 * x → x * 15: the rules for products look for a constant on the right side.
    def constant_factor_right(self, expr: BinaryExpr) -> BinaryExpr:
        """Other expressions are returned as they are."""
        if expr.op != BinOp.MUL or self._try_eval_const(expr.left) is None or self._try_eval_const(expr.right) is not None:
            return expr
        return BinaryExpr(expr.right, expr.op, expr.left, line=expr.line, col=expr.col, filename=expr.filename)

    # x * 8 → x << 3, x / 8 → x >> 3, x % 8 → x & 7.
    def _power_of_two_as_shift(self, expr: BinaryExpr) -> BinaryExpr:
        """Other expressions are returned as they are."""
        expr = self.constant_factor_right(expr)
        n: int | None = self._try_eval_const(expr.right) if expr.op in (BinOp.MUL, BinOp.DIV, BinOp.MOD) else None
        if n is None or n <= 0 or n & n - 1:
            return expr
        op, right = {BinOp.MUL: (BinOp.LSHIFT, n.bit_length() - 1), BinOp.DIV: (BinOp.RSHIFT, n.bit_length() - 1),
                     BinOp.MOD: (BinOp.BAND, n - 1)}[expr.op]
        return BinaryExpr(expr.left, op, IntLiteral(right), line=expr.line, col=expr.col, filename=expr.filename)

    # dst = x << n or x >> n with a constant n, when the routine is not better.
    def _emit_wide_shift_assign(self, dst_expr: Expr, rhs: BinaryExpr, width: int) -> bool:
        """WORD: only a variable shifted in its place, also a volatile one or one with a fixed address."""
        count: int | None = self._try_eval_const(rhs.right)
        source: int = max(width, self.tc_check(rhs.left).sem_type.width)
        if count is None or not 0 <= count < 8 * source:
            return False
        dst, src = (self._wide_operand_bytes(e, n, allow_volatile=True) for e, n in ((dst_expr, width), (rhs.left, source)))
        if src != dst or dst is not None and re.split(r"[+,]", dst[0][0])[0] in self.port_labels:
            dst, src = self._wide_operand_bytes(dst_expr, width), self._wide_operand_bytes(rhs.left, source)
        if dst is None or src is None or dst[0][0].startswith("#") or src[0][0].startswith("#"):
            return False
        left: bool = rhs.op == BinOp.LSHIFT
        same: bool = src[0] == dst[0] and (src[1] is None) == (dst[1] is None) and (
            src[1] is None or src[1][1] == cast(tuple, dst[1])[1] and expr_key(src[1][0]) == expr_key(cast(tuple, dst[1])[0]))
        in_x: bool = same and dst[1] is not None                # la[k] <<= 1: ASL la,X / ROL la+1,X …
        if (source == 2 and not same or width == 1 and source < 4
                or not self._can_shift_bytes(src[0], dst[0], count, left, 3 if width == 2 else 4, in_x)
                or not same and self._wide_overlap_conflict(dst[0] if not left else dst[0][::-1], [src[0] if not left else src[0][::-1]])):
            return False
        regs = self._setup_wide_indices([src[1], dst[1]], "X" if in_x else "Y")
        if regs is None:
            return False
        texts = [[o.replace("{R}", reg) for o in ops] for (ops, _), reg in zip((src, dst), regs)]
        self._emit_shifted_bytes(texts[0], texts[1], count, left)
        return True

    # True when _emit_shifted_bytes() can do it and is not much longer than a call.
    @staticmethod
    def _can_shift_bytes(src: list[str], dst: list[str], count: int, left: bool, limit: int, in_x: bool = False) -> bool:
        """Whole bytes are moved; every further bit (up to `limit`) needs a shift of all bytes in memory, the
        first one is done while they are copied.  in_x: the index of the destination will be in X (ASL abs,X)."""
        moved, bits = divmod(count, 8)
        if not left and bits and len(src) - moved > len(dst):
            return False                    # a bit comes from above
        in_place: int = bits if src == dst or moved else max(bits - 1, 0)
        return in_place <= limit and (not in_place or ("{R}" not in dst[0] or in_x) and not dst[0].endswith(",Y"))

    # dst = src << count or src >> count; the operands are bytes, low byte first.
    def _emit_shifted_bytes(self, src: list[str], dst: list[str], count: int, left: bool) -> None:
        """src == dst is possible.  Uses A."""
        width: int = len(dst)
        moved, bits = divmod(count, 8)
        shifted = ["#$00"] * moved + src if left else src[moved:] + ["#$00"] * moved
        first, others = ("ASL", "ROL") if left else ("LSR", "ROR")
        order = list(range(width)) if left else list(range(width - 1, -1, -1))     # of the carry
        if src != dst and bits and not moved:
            for n, k in enumerate(order):
                self.emit(f"\tLDA {shifted[k]}")
                self.emit(f"\t{others if n else first} A")
                self.emit(f"\tSTA {dst[k]}")
            bits -= 1
        elif moved or src != dst:
            for k in reversed(order):       # a byte is read before it is written
                if shifted[k] == "#$00" and self.is_65c02 and not dst[k].endswith(",Y"):
                    self.emit(f"\tSTZ {dst[k]}")
                    continue
                self.emit(f"\tLDA {shifted[k]}")
                self.emit(f"\tSTA {dst[k]}")
        order = [k for k in order if (k >= moved if left else k < len(src) - moved)]       # without the new zeros
        for _ in range(bits):
            for n, k in enumerate(order):
                self.emit(f"\t{others if n else first} {dst[k]}")

    # Byte operands of several values (the destination is the last one); emits the address of one of them.
    def _prepare_operands(self, exprs: list[Expr], width: int, allow_volatile: bool = False
                          ) -> list[tuple[list[str], tuple[Expr, int] | None]] | None:
        """None when it is not possible to store byte after byte.  The address of one element or field can
        be computed into TMP0 when all the others are plain variables, constants or fields, which neither
        need a register nor overlap with it, or the same element (a[i] = a[i] + 1)."""
        found = [self._wide_operand_bytes(e, width, allow_volatile=allow_volatile, walking=True) for e in exprs]
        operands = [o for o in found if o is not None]
        if not operands and len(exprs) == 2 or found[-1] is not None and found[-1][0][0][0] == "#":
            return None
        if len(operands) == len(exprs):
            texts = [ops for ops, _ in operands]
            fits = not self._wide_overlap_conflict(texts[-1], texts[:-1]) and self._bytes_can_be_moved(exprs[-1], exprs[:-1], texts)
            return operands if fits else None
        at: int = found.index(None)
        e: Expr = exprs[at]
        same: list[bool] = [o is None for o in found]
        if (not isinstance(e, (SubscriptExpr, FieldAccess, DerefExpr)) or self._expr_has_calls(e)
                or any(missing and expr_key(x) != expr_key(e) for x, missing in zip(exprs, same))
                or self._is_volatile_data_access(e) or self.loops.has_pointers()
                or any(index is not None for _, index in operands)):
            return None
        t: ExprType = self.tc_check(e, read_check_enabled=False)
        if t.kind == ExprKind.ADDR or t.sem_type.is_struct and not t.sem_type.is_pointer:
            return None
        label, _pointer, _off, terms = self._analyse_location(e)
        size: int = 2 if t.sem_type.is_pointer else t.sem_type.width
        others = [x for n, x in enumerate(exprs) if not same[n] and (n == len(exprs) - 1 or same[-1])]
        if (not terms or size < 2 or label is not None and label in self.port_labels | self.volatile_labels
                or not all(self._is_out_of_reach(x, label is None) for x in others)):
            return None
        # a large array with an index variable: Y keeps the low byte of index * size (_gen_split_index())
        split: bool = label is not None and len(terms) == 1 and self._index_cache_key(*terms[0]) is not None
        mode, name, off = self._gen_location(e, size, address=not split)
        if mode == "yind":
            ops = [f"({name})@={name}+{k}" if k < size else "#$00" for k in range(width)]
            return [o or (ops, terms[0]) for o in found]
        if mode != "ptr" or not 0 <= off <= 256 - size:
            self._raise_error("Unexpected address of an element")
        ops = [f"({name})@={name}+{off + k}" if k < size else "#$00" for k in range(width)]
        index = self._constant_indices.setdefault(off, IntLiteral(off))
        return [o or (ops, (index, 1)) for o in found]

    # True for a constant and for a variable that neither an element of an array nor (pointer) p^ can overlap with.
    def _is_out_of_reach(self, e: Expr, pointer: bool) -> bool:
        """Also for a field of a struct variable."""
        if isinstance(e, BytePlace) or self._try_eval_const(e) is not None:
            return True
        root: Expr = e
        while isinstance(root, FieldAccess) and not root.is_deref:
            root = root.object
        if not isinstance(root, Identifier) or ":" in root.name:
            return False
        sym: Symbol = self.current_symtab.lookup(root.name)
        taken = self.writes.taken_locals if sym.proc_name else self.writes.taken
        return sym.address is None and not sym.is_array and not (pointer and root.name.upper() in taken)

    # True when a source byte would be read after the same cell was written as an earlier
    # destination byte (partially overlapping union fields) — byte-wise code would be wrong.
    @staticmethod
    def _wide_overlap_conflict(d_ops: list[str], srcs: list[list[str]]) -> bool:
        """Exact-operand check; indexed operands with different registers never overlap
        partially (array elements are aligned).  '(pointer)@place': the places are compared."""
        for src in srcs:
            for k, o in enumerate(src):
                if not o.startswith("#") and o.split("@")[-1] in [d.split("@")[-1] for d in d_ops[:k]]:
                    return True
        return False

    # Copy an addressable value into an addressable destination byte by byte (no MATH0).
    def _emit_wide_copy(self, dst_expr: Expr, src_expr: Expr, width: int) -> bool:
        """dst = src for width 2 or 4 (zero-extension of narrower sources).  False when
        one side is not addressable."""
        operands = self._prepare_operands([src_expr, dst_expr], width, allow_volatile=True)
        return operands is not None and self._store_operand(*operands)

    # Store an addressable source into destination operands (see _wide_operand_bytes).
    def _emit_wide_store(self, dst: tuple[list[str], tuple[Expr, int] | None], src_expr: Expr, width: int) -> bool:
        """For memory parameters of calls."""
        src = self._wide_operand_bytes(src_expr, width, allow_volatile=True, walking=True)
        return src is not None and not self._wide_overlap_conflict(dst[0], [src[0]]) and self._store_operand(src, dst)

    # Copy bytes; False when both operands need the same register.
    def _store_operand(self, src: tuple[list[str], tuple[Expr, int] | None], dst: tuple[list[str], tuple[Expr, int] | None]) -> bool:
        """Shared by assignments and arguments."""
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

    # dst = a op b inline for width 2/4 when all three are addressable (no ADD32 / MATH0).
    def _emit_wide_alu(self, dst_expr: Expr, rhs: BinaryExpr, width: int) -> bool:
        """CLC / LDA a+k / ADC b+k / STA d+k for k = 0..width-1 (carry chains through)."""
        if rhs.op not in self._WIDE_ALU:
            return False
        operands = self._prepare_operands([rhs.left, rhs.right, dst_expr], width)
        placed = self._place_operands(operands) if operands is not None else None
        if placed is None:
            return False
        (a_ops, b_ops, d_ops), walking = placed
        carry_op, alu = self._WIDE_ALU[rhs.op]
        if carry_op:
            self.emit(f"\t{carry_op}")
        at: int = 0
        zero_in_a = False
        for k in range(width):
            at = self._walk(walking, at, k, a_ops[k], b_ops[k], d_ops[k])
            zeros: int = [a_ops[k], b_ops[k]].count("#$00")
            value: str | None = None                # when nothing has to be computed
            if carry_op and k and zeros == 2 and a_ops[k - 1] == b_ops[k - 1] == "#$00":
                value = "#$00" if rhs.op == BinOp.ADD else "A"      # the carry ended in the byte below, a borrow goes on
            elif not carry_op and zeros:
                value = "#$00" if rhs.op == BinOp.BAND else b_ops[k] if a_ops[k] == "#$00" else a_ops[k]
            if value == "#$00" and self.is_65c02 and not d_ops[k].endswith(",Y"):
                self.emit(f"\tSTZ {d_ops[k]}")
                continue
            if value is None:
                self.emit(f"\tLDA {a_ops[k]}")
                self.emit(f"\t{alu} {b_ops[k]}")
            elif value != "A" and not (value == "#$00" and zero_in_a):
                self.emit(f"\tLDA {value}")
            zero_in_a = value == "#$00"
            self.emit(f"\tSTA {d_ops[k]}")
        return True

    # Truth test of an addressable WORD/LONG value: LDA b0 / ORA b1 ... (Z set when zero).
    def _emit_wide_or_test(self, expr: Expr, width: int) -> bool:
        """False when the value is not addressable."""
        ops = self._wide_operand_bytes(expr, width, walking=True)
        placed = self._place_operands([ops]) if ops is not None else None
        if placed is None:
            return False
        (o,), walking = placed
        self.emit(f"\tLDA {o[0]}")
        at: int = 0
        for k in range(1, width):
            at = self._walk(walking, at, k, o[k])
            self.emit(f"\tORA {o[k]}")
        return True

    # Wide (WORD/LONG) relational branch with addressable operands, compared byte by byte.
    def _emit_wide_relational_branch(self, cond: BinaryExpr, width: int, *, lbl_true: str, lbl_false: str,
                                     indexed: bool = False) -> bool:
        """indexed: only when an operand needs an index; otherwise registers are better.  EQ/NE: byte compares (high → low).  <, >=, >, <=: compare from the most
        significant byte, decide on the first difference (CMP sets C/Z)."""
        left = self._wide_operand_bytes(cond.left, width, walking=True)
        right = self._wide_operand_bytes(cond.right, width, walking=True)
        if left is None or right is None or indexed and left[1] is None and right[1] is None:
            return False
        if left[0][0].startswith("#") and right[0][0].startswith("#"):
            return False  # both constant: let constant folding / generic code handle it
        placed = self._place_operands([left, right])
        if placed is None:
            return False
        (l_ops, r_ops), walking = placed
        self._emit_wide_compare_ops(cond.op, l_ops, r_ops, lbl_true=lbl_true, lbl_false=lbl_false, walking=walking)
        return True

    # Compare two multi-byte values given as byte operands (low → high) and branch.
    def _emit_wide_compare_ops(self, op: BinOp, l_ops: list[str], r_ops: list[str], *,
                               lbl_true: str, lbl_false: str, walking: bool = False) -> None:
        """EQ/NE: all bytes in any order.  <, >=, >, <=: compare from the most significant byte,
        decide on the first difference (CMP sets C/Z).  Unsigned.  walking: see _walk().
        High bytes that are 0 on one side (a small constant, a narrower variable) are tested together:
        when the other side is not 0 there, the result is known (lbl_known)."""
        if op in (BinOp.GT, BinOp.LE) and not r_ops[0].startswith("#"):
            op, l_ops, r_ops = self._REL_SWAPPED[op], r_ops, l_ops      # a > b ⇔ b < a: the carry alone decides
        elif op in (BinOp.GT, BinOp.LE) and all(o.startswith("#$") for o in r_ops) and any(o != "#$FF" for o in r_ops):
            # a > c ⇔ a >= c + 1
            c: int = sum(int(o[2:], 16) << 8 * k for k, o in enumerate(r_ops)) + 1
            op = BinOp.GE if op == BinOp.GT else BinOp.LT
            r_ops = [f"#${c >> 8 * k & 0xFF:02X}" for k in range(len(r_ops))]
        width: int = len(l_ops)
        order = list(range(width - 1, -1, -1))
        at: int = 0
        if op in (BinOp.EQ, BinOp.NE):
            lbl_ne: str = lbl_true if op == BinOp.NE else self.new_label("REL_ELSE_TMP")
            for k in reversed(order) if walking else order:
                at = self._walk(walking, at, k, l_ops[k], r_ops[k])
                self.emit(f"\tLDA {l_ops[k]}")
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
        lbl_known: str | None = None
        known_less: bool = False            # what is known then: left < right, or left > right
        if op in (BinOp.LT, BinOp.GE):
            while len(order) > 1 and l_ops[order[0]] == r_ops[order[0]] == "#$00":
                order.pop(0)
            for zero, value in ((r_ops, l_ops), (l_ops, r_ops)):
                group = order[:next(n for n in range(len(order)) if zero[order[n]] != "#$00" or n == len(order) - 1)]
                if group:
                    for n, k in enumerate(group):
                        at = self._walk(walking, at, k, value[k])
                        self.emit(f"\t{'ORA' if n else 'LDA'} {value[k]}")
                    lbl_known, known_less = self.new_label("REL_ELSE_TMP"), zero is l_ops
                    self.emit(f"\tBNE {lbl_known}")
                    order = order[len(group):]
                    break
        for k in order[:-1]:
            at = self._walk(walking, at, k, l_ops[k], r_ops[k])
            self.emit(f"\tLDA {l_ops[k]}")
            self.emit(f"\tCMP {r_ops[k]}")
            self.emit(f"\tBNE {lbl_decide}")
        self._walk(walking, at, 0, l_ops[0], r_ops[0])
        self.emit(f"\tLDA {l_ops[0]}")
        self.emit(f"\tCMP {r_ops[0]}")
        self.emit(f"{lbl_decide}:")
        if lbl_known is not None:
            # the branch for the result that is not known stands in front of the label
            known_true: bool = known_less == (op == BinOp.LT)
            lbl_other: str = self.new_label("REL_ELSE_TMP") if known_true else lbl_true
            self.emit(f"\t{'BCS' if known_less else 'BCC'} {lbl_other}")
            self.emit(f"{lbl_known}:")
            self.emit(f"\tJMP {lbl_true if known_true else lbl_false}")
            if known_true:
                self.emit(f"{lbl_other}:")
                self.emit(f"\tJMP {lbl_false}")
            return
        if op == BinOp.LT:
            self.emit(f"\tBCC {lbl_true}")
        elif op == BinOp.GE:
            self.emit(f"\tBCS {lbl_true}")
        elif op == BinOp.GT:
            lbl_le: str = self.new_label("REL_ELSE_TMP")
            self.emit(f"\tBEQ {lbl_le}")
            self.emit(f"\tBCS {lbl_true}")
            self.emit(f"{lbl_le}:")
        else:       # LE
            self.emit(f"\tBCC {lbl_true}")
            self.emit(f"\tBEQ {lbl_true}")
        self.emit(f"\tJMP {lbl_false}")

    # Per-byte source operands when rhs can be copied byte by byte (literal / scalar variable).
    def _byte_source_operands(self, rhs: Expr, width: int) -> list[str] | None:
        """Return width operands ('#$xx' or 'label+k'); None if rhs needs evaluation.
        Narrower sources are zero-extended, wider ones truncated (as assignments do)."""
        folded = fold_expr(subst_const(rhs, cast(SymbolTable, self.current_symtab)))
        if isinstance(folded, IntLiteral):
            v: int = folded.value & ((1 << (8 * width)) - 1)
            return [f"#${(v >> (8 * k)) & 0xFF:02X}" for k in range(width)]
        if isinstance(folded, Identifier):
            try:
                ssym: Symbol = self.current_symtab.lookup(folded.name)
            except KeyError:
                return None
            if ssym.is_array or ssym.is_const or (ssym.type.is_struct and not ssym.type.is_pointer):
                return None
            src_w: int = ssym.type.width
            base: str = ssym.asm_name()
            return [self._label_plus(base, k) if k < src_w else "#$00" for k in range(width)]
        return None

    # Store rhs into an element of a small array via base+off,X/Y; False if not applicable.
    def _gen_indexed_array_store(self, lhs: Expr, rhs: Expr, lhs_t: ExprType) -> bool:
        """Element stores without a TMP0 pointer:
             arr[i] = v      →  <v → A> / LDY i / STA arr,Y
             warr[i] = w     →  LDA i / ASL A / TAY / LDA w / STA warr,Y / LDA w+1 / STA warr+1,Y
             m[2][j] = v     →  <v → A> / LDY j / STA m+2*cols,Y
             arr[K] = v      →  <v> / STA arr+K*w
        Zero-page arrays use X as index when X is not needed for the value (STA zp,X).
        If the value is neither a literal nor a plain variable, it is evaluated first and
        kept on the hardware stack while the index is computed (order: value, index).
        """
        acc = self._small_element_access(lhs)
        if acc is None:
            return False
        label, width, off, var, scale, sym = acc
        if sym.is_const:
            return False
        rhs_t: ExprType = self.tc_check(rhs)
        if rhs_t.sem_type.is_struct and not rhs_t.sem_type.is_pointer:
            return False
        zp_reg: str = "X" if sym.in_zeropage or width == 1 and self.loops.use_x(var, scale) else "Y"

        def addr_for(reg: str | None) -> Callable[[int], str]:
            sfx: str = f",{reg}" if reg else ""
            return lambda k: self._label_plus(label, off + k) + sfx

        def emit_byte_copy(src: list[str], addr: Callable[[int], str], allow_stz: bool) -> None:
            last: str | None = None
            for k, op in enumerate(src):
                if op == "#$00" and allow_stz and self.is_65c02:
                    self.emit(f"\tSTZ {addr(k)}")
                    continue
                if op != last or not op.startswith("#"):
                    self.emit(f"\tLDA {op}")
                    last = op
                self.emit(f"\tSTA {addr(k)}")

        def store_math0(addr: Callable[[int], str]) -> None:
            for k in range(4):
                self.emit(f"\tLDA MATH0{'' if k == 0 else f'+{k}'}")
                self.emit(f"\tSTA {addr(k)}")

        src: list[str] | None = self._byte_source_operands(rhs, width)

        # --- all indices constant: absolute addressing ---
        if var is None:
            addr_abs = addr_for(None)
            if src is not None and src[0].startswith("#") and width == 2:
                # LDA lo / LDX hi / STA / STX keeps the value in A/X (like WORD variables)
                self.emit(f"\tLDA {src[0]}")
                self.emit(f"\tLDX {src[1]}")
                self.emit(f"\tSTA {addr_abs(0)}")
                self.emit(f"\tSTX {addr_abs(1)}")
                return True
            if src is not None and width != 2:
                emit_byte_copy(src, addr_abs, allow_stz=True)
                return True
            if width == 4 and self._try_wide_assign(lhs, lhs_t, rhs):
                return True
            self._gen_store_value(lhs_t, rhs, rhs_t)
            if width == 1:
                self.emit(f"\tSTA {addr_abs(0)}")
            elif width == 2:
                self.emit(f"\tSTA {addr_abs(0)}")
                self.emit(f"\tSTX {addr_abs(1)}")
            else:
                store_math0(addr_abs)
            return True

        # --- literal / plain variable value: index first, then copy byte by byte via A ---
        if src is not None and not self._expr_has_calls(var):
            self._emit_index_to_reg(var, scale, zp_reg)
            emit_byte_copy(src, addr_for(zp_reg), allow_stz=(zp_reg == "X"))      # (STZ abs,X exists)
            return True

        # --- computed value ---
        if width in (2, 4) and self._try_wide_assign(lhs, lhs_t, rhs):
            return True
        if width == 1:
            self._gen_store_value(lhs_t, rhs, rhs_t)
            _ck = self._index_cache_key(var, scale)
            if self._stepped_index(var, scale) is not None or (_ck is not None and self._index_reg_holds(zp_reg, _ck)):
                self._emit_index_to_reg(var, scale, zp_reg)
            else:
                self.emit("\tPHA")
                self._emit_index_to_reg(var, scale, zp_reg)
                self.emit("\tPLA")
            self.emit(f"\tSTA {addr_for(zp_reg)(0)}")
            return True

        if width == 4:
            if not self._is_plain_index_expr(var):
                return False  # the index expression could clobber MATH0: keep the generic path
            self._gen_store_value(lhs_t, rhs, rhs_t)     # value → MATH0
            self._emit_index_to_reg(var, scale, zp_reg)
            store_math0(addr_for(zp_reg))
            return True

        # width == 2: value in A/X → keep it on the stack while Y is computed
        self._gen_store_value(lhs_t, rhs, rhs_t)
        _ck2 = self._index_cache_key(var, scale)
        if _ck2 is not None and self._index_reg_holds("Y", _ck2):
            addr_y2 = addr_for("Y")
            self.emit(f"\tSTA {addr_y2(0)}")
            self.emit("\tTXA")
            self.emit(f"\tSTA {addr_y2(1)}")
            return True
        self.emit("\tPHA")
        self.emit("\tTXA")
        self.emit("\tPHA")
        self._emit_index_to_reg(var, scale, "Y")
        addr_y = addr_for("Y")
        self.emit("\tPLA")
        self.emit(f"\tSTA {addr_y(1)}")
        self.emit("\tPLA")
        self.emit(f"\tSTA {addr_y(0)}")
        return True

    # Format "label+off" (omits +0, uses label-n for negative offsets).
    @staticmethod
    def _label_plus(label: str, off: int) -> str:
        """Return an assembler address expression label+off; a number when the label is one."""
        if off == 0:
            return label
        if re.fullmatch(r"\$[0-9A-F]{4}", label):        # the value of a constant pointer
            return f"${int(label[1:], 16) + off & 0xFFFF:04X}"
        return f"{label}+{off}" if off > 0 else f"{label}-{-off}"

    # ---- Memory locations: elements, fields, pointed-to data -----------------------------
    #
    # _analyse_location splits an access into base + constant offset + index terms,
    # _gen_location emits the address computation and returns where the data can be reached,
    # _emit_location_load / _emit_location_store move the value.  Index expressions are always
    # evaluated before anything is kept in a temporary, so they may contain calls.

    # Type of a struct field (of one element for an array field).
    def _field_element_type(self, f: StructFieldInfo) -> SemType:
        """Type with the struct description for fields that are structs."""
        return self.struct_registry.element_type(f)

    # Declaration of the struct field a FieldAccess refers to.
    def _field_info(self, expr: FieldAccess) -> StructFieldInfo:
        """Raises a compile error for an unknown field."""
        obj_t: SemType = self.tc_check(expr.object).sem_type
        info: StructFieldInfo | None = obj_t.struct_info.get_field(expr.field) if obj_t.struct_info else None
        if info is None:
            self._raise_error(f"Field '{expr.field}' not found in struct '{obj_t.base}'")
        return info

    # Address of an object as (label, pointer, offset, terms).
    def _analyse_location(self, expr: Expr) -> Location:
        """The address is `label` (static storage) or the value of `pointer`, plus the constant
        offset, plus index * scale for every term.  Nothing is emitted."""
        if isinstance(expr, Identifier):
            sym: Symbol = self.current_symtab.lookup(expr.name)
            if sym.is_const and (sym.is_array or sym.type.is_struct and not sym.type.is_pointer):
                return self._const_data_label(sym), None, 0, []
            return sym.asm_name(), None, 0, []
        if isinstance(expr, FieldAccess):
            field_off, base = self._calculate_nested_field_offset(expr)
            label, pointer, off, terms = self._analyse_location(base)
            return label, pointer, off + field_off, terms
        if isinstance(expr, DerefExpr):
            return self._analyse_pointer(fold_expr(subst_const(expr.pointer, cast(SymbolTable, self.current_symtab))))
        if isinstance(expr, SubscriptExpr):
            if self._is_pointer_element(expr.array):
                return self._analyse_location(pointer_subscript(expr))
            indices, base = self._collect_subscript_indices(expr)
            dims: list
            if isinstance(base, FieldAccess):
                field: StructFieldInfo = self._field_info(base)
                dims, size = list(field.array_sizes or []), self._field_element_type(field).width
                label, pointer, off, terms = self._analyse_location(base)
            else:
                asym: Symbol = self.current_symtab.lookup(base.name)
                size = self._calculate_element_width(asym)
                if asym.is_array:
                    dims = list(cast(list[int], asym.array_dims))
                    label, pointer, off, terms = self._analyse_location(base)
                else:
                    dims = [None]
                    label, pointer, off, terms = self._analyse_pointer(base)
            terms = list(terms)
            for k, index in enumerate(indices):
                scale: int = size
                for d in dims[k + 1:]:
                    if d is None:
                        self._raise_error("Multi-dimensional array dimensions must be known")
                    scale *= d
                n: int | None = self._try_eval_const(index, 2)        # (EXPR-5: an index has 16 bits)
                if n is not None:
                    off += n * scale
                else:
                    terms.append((index, scale))
            return label, pointer, off, terms
        return None, expr, 0, []        # struct-returning call: its value is the address

    # A pointer stored in a struct field or in an array element (h.ptr, pa[i]).
    def _is_pointer_element(self, expr: Expr) -> bool:
        """Its subscript h.ptr[i] or f()[i] means (h.ptr + i)^."""
        if not isinstance(expr, (SubscriptExpr, FieldAccess, CallExpr)):
            return False
        t: ExprType = self.tc_check(expr, read_check_enabled=False)
        return t.sem_type.is_pointer and (t.kind == ExprKind.LVALUE or isinstance(expr, CallExpr))

    # Address given by a pointer-valued expression, in the form of _analyse_location.
    def _analyse_pointer(self, expr: Expr) -> Location:
        """@x, p + n, p - const and array names are taken apart, anything else is evaluated."""
        if isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF:
            return self._analyse_location(expr.expr)
        if isinstance(expr, Identifier) and self.current_symtab.lookup(expr.name).is_array:
            return self._analyse_location(expr)
        n: int | None = self._try_eval_const(expr)
        if n is not None:                       # a constant pointer: its data are at a known address
            return f"${n & 0xFFFF:04X}", None, 0, []
        if isinstance(expr, BinaryExpr) and expr.op in (BinOp.ADD, BinOp.SUB):
            ptr, index = expr.left, expr.right
            if expr.op == BinOp.ADD and not self.tc_check(ptr).sem_type.is_pointer:
                ptr, index = index, ptr
            ptr_t: SemType = self.tc_check(ptr).sem_type
            n: int | None = self._try_eval_const(index)
            if ptr_t.is_pointer and (n is not None or expr.op == BinOp.ADD):
                label, pointer, off, terms = self._analyse_pointer(ptr)
                if n is not None:
                    return label, pointer, off + (n if expr.op == BinOp.ADD else -n) * ptr_t.pointee_size, terms
                return label, pointer, off, terms + [(index, ptr_t.pointee_size)]
        return None, expr, 0, []

    # Address that the linker computes: (assembler expression, offset), or None when code is needed.
    def _static_address(self, expr: Expr) -> tuple[str, int] | None:
        """@variable, @arr[3], @routine and the name of an array, with constant offsets; the distance of two
        such addresses.  An empty expression: the offset is the value."""
        if isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF:
            routine: str | None = routine_operand(expr.expr, self.current_symtab)
            if routine is not None:
                return self.asm_symbol_name(routine), 0
        elif isinstance(expr, BinaryExpr) and expr.op in (BinOp.ADD, BinOp.SUB):
            if not self._contains_address(expr):
                return None                                 # (the types of long sums are expensive)
            left_t, right_t = self.tc_check(expr.left).sem_type, self.tc_check(expr.right).sem_type
            if left_t.is_pointer == right_t.is_pointer:     # words, or the distance of two pointers
                return None if left_t.is_long or right_t.is_long else self._static_sum(expr, left_t.pointee_size if left_t.is_pointer else 1)
        elif not isinstance(expr, Identifier) or not self.current_symtab.lookup(expr.name).is_array:
            return None
        label, _pointer, off, terms = self._analyse_pointer(expr)
        return (label, off) if label is not None and not terms else None

    # True when a sum contains @x or the name of an array.
    def _contains_address(self, expr: Expr) -> bool:
        """Without one its value is not known to the linker."""
        if isinstance(expr, BinaryExpr):
            return self._contains_address(expr.left) or self._contains_address(expr.right)
        return (isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF
                or isinstance(expr, Identifier) and self.current_symtab.lookup(expr.name).is_array)

    # Sum or difference of constants and addresses that are known to the linker.
    def _static_sum(self, expr: BinaryExpr, scale: int) -> tuple[str, int] | None:
        """scale: size of the elements when both sides are pointers; the distance is counted in elements."""
        left, right = expr.left, expr.right
        if expr.op == BinOp.ADD and self._try_eval_const(left) is not None:
            left, right = right, left
        n, base = self._try_eval_const(right), self._static_address(left)
        if base is None:
            return None
        if n is not None:
            return base[0], base[1] + (n if expr.op == BinOp.ADD else -n)
        other = self._static_address(right) if expr.op == BinOp.SUB else None
        if other is None or base[0] != other[0] and scale > 1:
            return None
        distance: int = base[1] - other[1]
        return ("", distance // scale) if base[0] == other[0] else (f"{base[0]}-{other[0]}", distance)

    # Byte operands (low, high) of such an address, or the only one of LOW() / HIGH() of it.
    def _static_operand(self, expr: Expr) -> list[str] | None:
        """Immediate operands: '#<(label+3)', or '#$xx' when the compiler knows the value."""
        part: int | None = None
        if isinstance(expr, CallExpr):
            part = {"LOW": 0, "HIGH": 1}.get(expr.name.upper())
            if part is None or len(expr.args) != 1 or expr.args[0] is None:
                return None
            expr = cast(Expr, expr.args[0])
        address = self._static_address(expr)
        if address is None:
            return None
        text: str = self._address_text(address)
        ops: list[str] = ([f"#${int(text[1:], 16) >> 8 * k & 0xFF:02X}" for k in range(2)] if re.fullmatch(r"\$[0-9A-F]{4}", text)
                          else [f"#<{text}", f"#>{text}"])
        return ops if part is None else [ops[part]]

    # Assembler expression of a static address.
    def _address_text(self, address: tuple[str, int]) -> str:
        """A number when the label is one (a variable at a fixed address)."""
        label, off = address
        if not label or label[0] == "$":
            return f"${(int(label[1:] or '0', 16) if label else 0) + off & 0xFFFF:04X}"
        text: str = self._label_plus(label, off)
        return f"({text})" if re.search(r"[+\-]", text) else text

    # Zero-page pointer variable usable in (p),Y without copying, or None.
    def _zp_pointer(self, pointer: Expr | None) -> str | None:
        """Scalar pointer variable placed in zero page."""
        if not isinstance(pointer, Identifier):
            return None
        sym: Symbol = self.current_symtab.lookup(pointer.name)
        ok: bool = sym.in_zeropage and sym.type.is_pointer and not sym.is_array and not sym.is_const and sym.address is None
        return sym.asm_name() if ok else None

    # Sum of index * scale over all terms → A/X.
    def _gen_index_terms(self, terms: list[tuple[Expr, int]]) -> None:
        """A partial sum waits in TMP1 or, when the next index needs it, on the stack."""
        def gen_term(index: Expr, scale: int) -> None:
            """index * scale → A/X."""
            self._gen_index_multiply(scale, word_index=self._gen_index_value(index))

        gen_term(*terms[0])
        for term in terms[1:]:
            in_tmp1: bool = self._gen_with_saved_left(True, lambda t=term: gen_term(*t))
            tmp: str = "TMP1" if in_tmp1 else "TMP0"
            self._emit_alu_ax(BinOp.ADD, [tmp, f"{tmp}+1"], True)

    # Emit the address computation; returns (mode, name, offset).
    def _gen_location(self, expr: Expr, width: int, address: bool = False) -> tuple[str, str, int]:
        """'abs': label name + offset; 'ptr': (name),Y with Y = offset .. offset + width - 1;
        'absy': label name + offset + k,Y and 'yind': (name),Y + k for byte k, Y is loaded;
        'xind': (name,X) for a single byte, X is loaded.  See _location_byte().
        address: only 'abs' and 'ptr' are wanted."""
        where: Location = self._analyse_location(expr)
        found = None if self._volatile_access else self.loops.location(where, width, address)
        return found if found is not None else self._gen_location_at(where, width, address=address)

    # The same for an address that is already taken apart.
    def _gen_location_at(self, where: Location, width: int, whole: bool = False, address: bool = False) -> tuple[str, str, int]:
        """Pointers that are not zero-page variables are copied to TMP0.  whole: a computed
        address includes the constant offset; address: only 'abs' and 'ptr' are wanted."""
        label, pointer, off, terms = where
        if isinstance(pointer, CallExpr) and not terms and pointer.name in self.func_return_buffers:
            specs = self.func_param_specs.get(pointer.name)
            if specs is not None:
                self._emit_call_args(pointer.name, pointer.args, specs)
            self.emit(f"\tJSR {self.asm_symbol_name(pointer.name)}")
            return "abs", self.func_return_buffers[pointer.name][0], off
        if label is not None and not terms:
            return "abs", label, off
        y_off: int = off if 0 <= off <= 256 - width and not whole else 0      # part of the offset left to Y
        zp: str | None = self._zp_pointer(pointer)
        if zp is not None and not terms and y_off == off:
            return "ptr", zp, off
        if width == 1 and off == 0:
            if zp is not None and len(terms) == 1 and self._index_operand(*terms[0]) is not None and self._is_byte_index(terms[0][0]):
                self._emit_index_to_reg(terms[0][0], 1, "Y")
                return "yind", zp, 0
            if isinstance(pointer, SubscriptExpr) and not terms:
                acc = self._small_array_access(pointer)
                if acc is not None and acc[5].in_zeropage and not acc[5].is_const:
                    # zero-page array of pointers: (pa,X)
                    if acc[3] is None:
                        self.emit(f"\tLDX #${acc[2]:02X}")
                        return "xind", acc[0], 0
                    self._emit_index_to_reg(acc[3], acc[4], "X")
                    return "xind", self._label_plus(acc[0], acc[2]), 0

        if not terms:
            self._gen_operand(cast(Expr, pointer), True)
            self._emit_add_const_ax((off - y_off) & 0xFFFF)
            self.emit("\tSTA TMP0")
            self.emit("\tSTX TMP0+1")
            return "ptr", "TMP0", y_off

        # label[i] with a plain index variable: TMP0 may still hold the address
        cache_key: tuple[str, int] | None = None
        if label is not None and len(terms) == 1:
            var_key = self._index_cache_key(*terms[0])
            if var_key is not None:
                cache_key = (var_key[0], f"{label}+{off - y_off}*{terms[0][1]}")    # type: ignore[assignment]
                if self._index_reg_holds("TMP0", cache_key):                        # type: ignore[arg-type]
                    return "ptr", "TMP0", y_off
        if label is not None and len(terms) == 1 and not whole and not address:
            found = self._gen_split_index(label, off, *terms[0], width)
            if found is not None:
                return found
        self._gen_index_terms(terms)
        if label is not None:
            base: list[str] = [f"#<{self._label_plus(label, off - y_off)}", f"#>{self._label_plus(label, off - y_off)}"]
        else:
            self._emit_add_const_ax((off - y_off) & 0xFFFF)
            direct: list[str] | None = self._direct_operand(cast(Expr, pointer))
            if direct is None:
                in_tmp1: bool = self._gen_with_saved_left(True, lambda: self._gen_operand(cast(Expr, pointer), True))
                direct = ["TMP1", "TMP1+1"] if in_tmp1 else ["TMP0", "TMP0+1"]
            base = direct
        self.emit("\tCLC")
        self.emit(f"\tADC {base[0]}")
        self.emit("\tSTA TMP0")
        self.emit("\tTXA")
        self.emit(f"\tADC {base[1]}")
        self.emit("\tSTA TMP0+1")
        if cache_key is not None:
            self._idx_reg_cache["TMP0"] = (cache_key, len(self.code), self.code[-1])     # type: ignore[assignment]
        return "ptr", "TMP0", y_off

    # label + off + index * scale with the low byte of index * scale in Y, or None.
    def _gen_split_index(self, label: str, off: int, index: Expr, scale: int, width: int) -> tuple[str, str, int] | None:
        """Large arrays outside of loops: the low byte is not added to the address, so TMP0 holds label + off plus
        only the high byte ('yind'), or Y is the whole offset ('absy': BYTE index, elements of one byte).
        Elements of 1, 2, 4 or 8 bytes: the low byte is a multiple of the size, so Y + k does not overflow.
        A WORD index only with elements of 2 bytes and an element of 4 or 8 bytes only with an index in memory,
        otherwise the sum is shorter."""
        if (scale not in (1, 2, 4, 8) or width > scale or self._volatile_access
                or label in self.port_labels | self.volatile_labels):
            return None
        shifts: int = scale.bit_length() - 1
        byte_index: bool = self._is_byte_index(index) and not self._expr_may_overflow(index)
        if byte_index and scale == 1:
            self._emit_index_to_reg(index, 1, "Y")
            return "absy", label, off
        low: str | None = self._index_operand(index, 1)
        high: str | None = None
        if not byte_index:
            direct: list[str] | None = self._direct_operand(index)
            if direct is None or self.tc_check(index).sem_type.width != 2 or scale != 2:
                return None
            low, high = direct
        elif scale > 2 and low is None:
            return None
        base: str = self._label_plus(label, off)
        if low is None:
            self._gen_byte_value(index)                     # BYTE * 2: the carry is the high byte
        elif scale > 1 or high is None:
            self.emit(f"\tLDA {low}")
        for _ in range(shifts):
            self.emit("\tASL A")
        self.emit("\tTAY" if scale > 1 or high is None else f"\tLDY {low}")
        y_at: int = len(self.code)
        if high is not None:                                # WORD index: its high byte (* 2)
            self.emit(f"\tLDA {high}")
            if scale == 2:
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
        self.emit(f"\tADC #>{base}")
        self.emit("\tSTA TMP0+1")
        self.emit(f"\tLDA #<{base}")
        self.emit("\tSTA TMP0")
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
        if mode == "absy":
            return f"{self._label_plus(name, off + k)},Y", None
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
            self._emit_indirect_load_zero(name)
        else:
            self.emit(f"\tLDA {self._location_byte(loc, 0)[0]}")
        if self._byte_load_needs_x() or self.force_word_result and not self.suppress_byte_return_x:
            self.emit("\tLDX #$00")

    # One byte (A) or two bytes (A/X) of an element, a field or data behind a pointer, from byte `first` on.
    def _gen_memory_part(self, expr: Expr, first: int, count: int) -> None:
        """For LOW, HIGH, LOWW, HIGHW and narrowing: the other bytes are not read."""
        prev: bool = self._volatile_access
        self._volatile_access = prev or self._is_volatile_data_access(expr)
        saved = (self.assign_target_type, self.force_word_result, self.suppress_byte_return_x)
        self.assign_target_type, self.force_word_result, self.suppress_byte_return_x = None, False, True
        try:
            small = self._small_element_access(expr)
            if small is not None:
                label, _width, at, var, scale, _sym = small
                if var is not None:
                    self._emit_index_to_reg(var, scale, "Y")
                for k in range(count):
                    self.emit(f"\tLD{'AX'[k]} {self._label_plus(label, at + first + k)}{'' if var is None else ',Y'}")
                return
            mode, name, off = self._gen_location(expr, first + count)
            if mode in ("yind", "xind"):
                for _ in range(first):                  # Y holds the position of byte 0
                    self.emit("\tINY")
            else:
                off += first
            self._emit_location_load((mode, name, off), count)
        finally:
            self._volatile_access = prev
            self.assign_target_type, self.force_word_result, self.suppress_byte_return_x = saved

    # Store a value into a location.
    def _emit_location_store(self, loc: tuple[str, str, int], width: int, src: list[str] | None) -> None:
        """src: byte operands of the value; None: it is in A (BYTE), A/X (WORD) or MATH0 (LONG)."""
        mode, name, off = loc
        if src is None and width == 4:
            src = [self._label_plus("MATH0", k) for k in range(4)]
        if width == 1 and mode == "ptr" and off == 0:
            if src is not None:
                self.emit(f"\tLDA {src[0]}")
            self._emit_indirect_store_zero(name)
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
            if op == "#$00" and mode == "abs" and self.is_65c02:
                self.emit(f"\tSTZ {self._label_plus(name, off + k)}")
                continue
            if op != last or not op.startswith("#"):
                self.emit(f"\tLDA {op}")
                last = op
            operand, at = self._location_byte(loc, k, at)
            self.emit(f"\tSTA {operand}")

    # Address of an object → A/X.
    def _gen_address_value(self, expr: Expr) -> None:
        """Value of an array field, a row of a multi-dimensional array or a struct."""
        self._emit_address_ax(*self._gen_location(expr, 2, address=True))

    # Address of a location ('abs' or 'ptr') → A/X.
    def _emit_address_ax(self, mode: str, name: str, off: int) -> None:
        """The arguments are the result of _gen_location."""
        if mode == "abs":
            self.emit(f"\tLDA #<{self._label_plus(name, off)}")
            self.emit(f"\tLDX #>{self._label_plus(name, off)}")
        else:
            self.emit(f"\tLDA {name}")
            self.emit(f"\tLDX {name}+1")
            self._emit_add_const_ax(off)

    # Value of an element, a field or pointed-to data.
    def _gen_memory_load(self, expr: Expr) -> None:
        """BYTE → A, WORD / pointer → A/X, LONG → MATH0; the address (A/X) for an array field,
        a partially indexed array and a struct."""
        t: ExprType = self.tc_check(expr, read_check_enabled=isinstance(expr, FieldAccess))
        if (t.sem_type.is_struct and not t.sem_type.is_pointer
                or isinstance(expr, SubscriptExpr) and t.kind == ExprKind.ADDR
                or isinstance(expr, FieldAccess) and self._field_info(expr).array_sizes):
            self._gen_address_value(expr)
            return
        acc = self._small_element_access(expr)
        if acc is not None:
            self._emit_small_array_load(acc)
            return
        width: int = t.sem_type.width
        self._emit_location_load(self._gen_location(expr, width), width)

    # Store rhs into an element, a field or pointed-to data.
    def _gen_memory_store(self, lhs: Expr, lhs_t: ExprType, rhs: Expr, rhs_t: ExprType) -> None:
        """The value is evaluated first unless it can be copied byte by byte."""
        width: int = lhs_t.sem_type.width
        src: list[str] | None = self._byte_source_operands(rhs, width)
        if src is not None and not (src[0].startswith("#") and src[-1].startswith("#")) and self._expr_has_calls(lhs):
            src = None
        if src is None:
            self._gen_store_value(lhs_t, rhs, rhs_t)
        self._store_at(lambda: self._gen_location(lhs, width), width, src)

    # Store a value at the location returned by gen_location().
    def _store_at(self, gen_location: Callable[[], tuple[str, str, int]], width: int, src: list[str] | None) -> None:
        """src: operands of the value; None: it is in A, A/X or MATH0.  While the address is
        computed, it waits in TMP2 (LONG: MATH0), or on the stack when the address code uses
        that place."""
        if src is not None:
            self._emit_location_store(gen_location(), width, src)
            return
        start: int = len(self.code)
        loc = gen_location()
        address_code: list[str] = self.code[start:]
        instructions: list[str] = [ln.split(";", 1)[0].strip() for ln in address_code]
        instructions = [ln for ln in instructions if ln]
        if all(ln.startswith("LDY ") for ln in instructions):
            self._emit_location_store(loc, width, None)
            return
        place: str = self._rewrite_internal_names("TMP2" if width <= 2 else "MATH0")
        on_stack: bool = any(ln.startswith("JSR") or place in ln for ln in instructions)
        del self.code[start:]
        if on_stack:
            for k in range(width):
                if width == 4:
                    self.emit(f"\tLDA {self._label_plus('MATH0', k)}")
                elif k:
                    self.emit("\tTXA")
                self.emit("\tPHA")
        elif width <= 2:
            self.emit("\tSTA TMP2")
            if width == 2:
                self.emit("\tSTX TMP2+1")
        self._insert_code(start, address_code)
        if not on_stack:
            self._emit_location_store(loc, width, ["TMP2", "TMP2+1"][:width] if width <= 2 else None)
            return
        at: int | None = None
        for k in reversed(range(width)):        # the highest byte is on top of the stack
            operand, at = self._location_byte(loc, k, at)
            self.emit("\tPLA")
            self.emit(f"\tSTA {operand}")

    # Append code that was generated before the instructions now in front of it.
    def _insert_code(self, generated_at: int, lines: list[str]) -> None:
        """Positions remembered by the index-register cache refer to the old places: values
        computed inside `lines` are forgotten."""
        self.code.extend(lines)
        self._forget_cached_positions(generated_at)

    # Drop register-cache entries recorded after position `pos` (the code was shifted there).
    def _forget_cached_positions(self, pos: int) -> None:
        """Entries up to pos stay valid."""
        for reg in [r for r, entry in self._idx_reg_cache.items() if entry[1] > pos]:
            del self._idx_reg_cache[reg]

    def _calculate_nested_field_offset(self, expr: FieldAccess) -> tuple:
        """Calculate total offset for potentially nested field access.
        
        Returns: (total_offset, base_expr)
        
        For example:
          - o1.md.in.a returns (offset_to_a_in_Outer, o1)
          - arr[i].md.in.a returns (offset_to_a_in_Outer, arr[i])
        """
        total_offset = 0
        
        # Walk down the chain of field accesses to calculate total offset
        current_expr: Expr = expr
        while isinstance(current_expr, FieldAccess):
            # Get the type of the struct we're accessing
            parent_type = self.tc_check(current_expr.object).sem_type
            
            from errors import SemanticError
            if not parent_type.is_struct or parent_type.struct_info is None:
                raise SemanticError(f"Field access on non-struct type: {parent_type.base}", node=current_expr)
            
            struct_info: StructInfo = parent_type.struct_info
            
            # Find this field's offset in the parent struct
            field_info: StructFieldInfo | None = None
            for f in struct_info.fields:
                if f.name == current_expr.field:
                    field_info = f
                    break
            
            if field_info is None:
                raise SemanticError(f"Field '{current_expr.field}' not found in struct '{struct_info.name}'", node=current_expr)
            
            total_offset += field_info.offset
            current_expr = current_expr.object
        
        # current_expr is now the base (Identifier, SubscriptExpr, or other)
        return (total_offset, current_expr)

    # A/X += constant (16-bit).
    def _emit_add_const_ax(self, offset: int) -> None:
        """Used for field offsets; an offset above 255 also adds its high byte."""
        if offset == 0:
            return
        self.emit("\tCLC")
        self.emit(f"\tADC #${offset & 0xFF:02X}")
        if offset < 256:
            no_carry: str = self.new_label("FIELD_NO_CARRY")
            self.emit(f"\tBCC {no_carry}")
            self.emit("\tINX")
            self.emit(f"{no_carry}:")
        else:
            self.emit("\tTAY")
            self.emit("\tTXA")
            self.emit(f"\tADC #${(offset >> 8) & 0xFF:02X}")
            self.emit("\tTAX")
            self.emit("\tTYA")

    # Width of a non-LONG binary expression: True = 16 bits (A/X), False = 8 bits (A).
    def _binary_is_wide(self, expr: BinaryExpr, t: ExprType, left_t: ExprType, right_t: ExprType) -> bool:
        """The expression's own width, widened by the context (WORD / pointer target, forced word
        result).  A BYTE target narrows + - & | ^ (their low byte depends on low bytes only)."""
        wide: bool = t.sem_type.base == "WORD" or t.sem_type.is_pointer or self.force_word_result
        target: SemType | None = self.assign_target_type
        if target is None or target.is_struct and not target.is_pointer:
            return wide
        if target.is_pointer or target.base == "WORD":
            return True
        if target.base == "BYTE":
            types = (t, left_t, right_t)
            if any(x.sem_type.is_pointer or x.kind == ExprKind.ADDR for x in types):
                return wide     # addresses are never narrowed
            if expr.op in self._WIDE_ALU or not any(x.sem_type.base == "WORD" for x in types):
                return False
        return wide

    # Evaluate one operand of a 16-bit (A/X) or 8-bit (A) operation.
    def _gen_operand(self, expr: Expr, wide: bool) -> None:
        """The assignment target only matters for the whole expression, not for its operands.
        A BYTE value that cannot exceed 8 bits is evaluated in 8 bits and zero-extended here;
        of a wider value only the low bytes are computed."""
        t: SemType = self.tc_check(expr).sem_type
        if self._is_wider(t, 2 if wide else 1):
            self._gen_low_bytes(expr, wide)
            return
        extend: bool = wide and t.base == "BYTE" and not t.is_pointer and not self._expr_may_overflow(expr)
        self._gen_in_context(expr, None, extend if wide else self._KEEP, wide and not extend)
        if extend:
            self.emit("\tLDX #$00")

    # True for a BYTE / WORD / LONG value with more than `width` bytes.
    @staticmethod
    def _is_wider(t: SemType, width: int) -> bool:
        """Pointers and structs are never narrowed."""
        return not t.is_pointer and not t.is_struct and t.width > width

    # Low byte (A) of a WORD / LONG expression or low WORD (A/X) of a LONG expression.
    def _gen_low_bytes(self, expr: Expr, wide: bool, part: bool = False) -> None:
        """The only place where a value is narrowed.  + - * & | ^ << and unary - ~ are computed in 8 / 16 bits,
        when nothing below depends on the high bytes.  part: for LOW() and LOWW(), which read only their
        part of a volatile value; otherwise it is read completely."""
        if isinstance(expr, BinaryExpr):
            expr = self.constant_factor_right(expr)
        memory = self._wide_operand_bytes(expr, 2, allow_volatile=part)
        if memory is not None and memory[1] is None:
            self.emit(f"\tLDA {memory[0][0]}")
            if wide:
                self.emit(f"\tLDX {memory[0][1]}")
            return
        if isinstance(expr, (SubscriptExpr, FieldAccess, DerefExpr)) and (part or not self._is_volatile_object(expr)):
            self._gen_memory_part(expr, 0, 2 if wide else 1)
            return
        if not self._expr_has_high_to_low_op(expr) and self._gen_low_arithmetic(expr, wide):
            return
        t: SemType = self.tc_check(expr).sem_type
        arithmetic: bool = isinstance(expr, (BinaryExpr, UnaryExpr))
        self._gen_in_context(expr, t if arithmetic or t.is_long else SemType("BYTE", False), not arithmetic, False)
        if t.is_long:
            self.emit("\tLDA MATH0")
            if wide:
                self.emit("\tLDX MATH0+1")

    # An operation whose low bytes depend only on the low bytes of its operands; False for others.
    def _gen_low_arithmetic(self, expr: Expr, wide: bool) -> bool:
        """The difference of two pointers is divided by the size of an element: not here."""
        if isinstance(expr, UnaryExpr) and expr.op in (UnOp.NEG, UnOp.BNOT):
            self._gen_negation(expr, wide)
            return True
        if not isinstance(expr, BinaryExpr):
            return False
        left_t, right_t = self.tc_check(expr.left), self.tc_check(expr.right)
        if left_t.sem_type.is_pointer or right_t.sem_type.is_pointer:
            return False
        if expr.op in self._WIDE_ALU:
            self._gen_inline_alu(expr, left_t, right_t, wide)
        elif expr.op == BinOp.LSHIFT:
            self._gen_shift(expr, wide)
        elif expr.op == BinOp.MUL:
            widths = [2 if wide and (t.sem_type.width > 1 or self._expr_may_overflow(e)) else 1
                      for e, t in ((expr.left, left_t), (expr.right, right_t))]
            operand = ExprType(SemType("WORD" if widths[0] == 2 else "BYTE", False), ExprKind.VALUE)
            if not self._gen_mul_div_const(expr, operand, wide):
                self._gen_mul_div_16(BinOp.MUL, expr.left, expr.right, widths[0], widths[1], 2 if wide else 1)
        else:
            return False
        return True

    # True for a volatile variable, a port, a variable at a fixed address and data behind a volatile pointer.
    def _is_volatile_object(self, expr: Expr) -> bool:
        """expr: a variable, an element, a field or data behind a pointer."""
        if self._is_volatile_data_access(expr):
            return True
        while isinstance(expr, SubscriptExpr) or isinstance(expr, FieldAccess) and not expr.is_deref:
            expr = expr.array if isinstance(expr, SubscriptExpr) else expr.object
        if not isinstance(expr, Identifier):
            return False
        sym: Symbol = self.current_symtab.lookup(expr.name)
        return sym.is_volatile or sym.is_port or sym.address is not None

    # Operand strings (low, high) of a value that can be used directly by ADC / SBC / AND ...
    def _direct_operand(self, expr: Expr) -> list[str] | None:
        """None when the value has to be computed or needs an index register."""
        acc = self._wide_operand_bytes(expr, 2, allow_volatile=True)
        return acc[0] if acc is not None and acc[1] is None else None

    # True when `expr` (a directly addressable left operand) may be read after `right` is evaluated.
    def _can_read_late(self, expr: Expr, right: Expr) -> bool:
        """Only a routine that `right` calls can change it: a constant and a static object that the
        routine does not write are out of its reach."""
        if not self._expr_has_calls(right) or self._try_eval_const(expr) is not None:
            return True
        root: Expr = expr
        while isinstance(root, (SubscriptExpr, FieldAccess)):
            root = root.array if isinstance(root, SubscriptExpr) else root.object
        if not isinstance(root, Identifier) or ":" in root.name:
            return False
        label, _pointer, _off, terms = self._analyse_location(expr)
        sym: Symbol = self.current_symtab.lookup(root.name)
        return (label is not None and not terms and not sym.is_volatile and not sym.is_port and sym.address is None
                and not self.writes.may_write(root.name, sym, [ReturnStmt(right)], parts=root is not expr))

    # A (/X) = A (/X) op operand, inline.
    def _emit_alu_ax(self, op: BinOp, ops: list[str], wide: bool) -> None:
        """ops = (low, high) operand strings.  Y is clobbered when the high byte is computed."""
        carry, alu = self._WIDE_ALU[op]
        if wide:
            hi: str = ops[1]
            if hi == "#$00" and op in (BinOp.ADD, BinOp.SUB):
                # BYTE operand: only the carry / borrow reaches the high byte
                skip: str = self.new_label("NO_CARRY")
                self.emit(f"\t{carry}")
                self.emit(f"\t{alu} {ops[0]}")
                self.emit(f"\t{'BCC' if op == BinOp.ADD else 'BCS'} {skip}")
                self.emit("\tINX" if op == BinOp.ADD else "\tDEX")
                self.emit(f"{skip}:")
                return
            if hi == "#$00" or (hi == "#$FF" and op == BinOp.BAND):
                self.emit(f"\t{alu} {ops[0]}")
                if hi == "#$00" and op == BinOp.BAND:
                    self.emit("\tLDX #$00")
                return
        if carry:
            self.emit(f"\t{carry}")
        self.emit(f"\t{alu} {ops[0]}")
        if wide:
            self.emit("\tTAY")
            self.emit("\tTXA")
            self.emit(f"\t{alu} {ops[1]}")
            self.emit("\tTAX")
            self.emit("\tTYA")

    # A (/X) = operand op A (/X), inline (the right operand has already been evaluated).
    def _emit_alu_ax_reversed(self, op: BinOp, ops: list[str], wide: bool) -> None:
        """Subtraction: operand - A/X = operand + ~A/X + 1 (no temporary needed)."""
        if op != BinOp.SUB:
            self._emit_alu_ax(op, ops, wide)
            return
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
    def _gen_with_saved_left(self, wide: bool, gen_right, right_wide: bool | None = None) -> bool:
        """TMP1 is used only if the code of the right operand neither mentions it nor calls
        anything.  After the stack variant the right value is in TMP0 and the left one is
        back in A/X; after the TMP1 variant the right value is in A/X.  `wide` is the width
        of the left value, `right_wide` of the right one (default: the same)."""
        mark: int = len(self.code)
        stack: list[str] = ["\tPHA"]
        if wide:
            stack += ["\tPHX"] if self.is_65c02 else ["\tTXA", "\tPHA"]
        for line in stack:
            self.emit(line)
        gen_right()
        tmp1: str = self._rewrite_internal_names("TMP1")
        if not any(tmp1 in line or line.lstrip().startswith("JSR") for line in self.code[mark:]):
            # replaced in place: positions remembered by the index-register cache stay valid
            self.code[mark] = f"\tSTA {tmp1}"
            if wide:
                self.code[mark + 1] = f"\tSTX {tmp1}+1"
                if not self.is_65c02:
                    del self.code[mark + 2]
                    self._forget_cached_positions(mark)
            return True
        self.emit("\tSTA TMP0")
        if wide if right_wide is None else right_wide:
            self.emit("\tSTX TMP0+1")
        if wide:
            if self.is_65c02:
                self.emit("\tPLX")
            else:
                self.emit("\tPLA")
                self.emit("\tTAX")
        self.emit("\tPLA")
        return False

    # 8/16-bit + - & | ^ (result in A, or A/X when wide).
    def _gen_inline_alu(self, expr: BinaryExpr, left_t: ExprType, right_t: ExprType, wide: bool) -> None:
        """The offset of pointer arithmetic is scaled by the element size; the difference of two
        pointers is divided by it."""
        op, left, right = expr.op, expr.left, expr.right
        left_scale = right_scale = 1
        if op in (BinOp.ADD, BinOp.SUB) and left_t.sem_type.is_pointer != right_t.sem_type.is_pointer:
            left_scale, right_scale = right_t.sem_type.pointee_size, left_t.sem_type.pointee_size
        if (op != BinOp.SUB and not (self._expr_has_calls(left) and self._expr_has_calls(right))
                and (left_scale > 1 or (self._direct_operand(left) and not self._direct_operand(right)
                                        and self._can_read_late(left, right)))):
            # commutative: the operand that needs work first, the direct one from memory
            left, right, left_scale, right_scale = right, left, right_scale, left_scale

        def gen_scaled(e: Expr, scale: int) -> None:
            """Operand value in A/X (A), multiplied by the element size."""
            if scale == 1:
                self._gen_operand(e, wide)
                return
            n: int | None = self._try_eval_const(e)
            if n is not None:
                self.emit(f"\tLDA #${(n * scale) & 0xFF:02X}")
                self.emit(f"\tLDX #${((n * scale) >> 8) & 0xFF:02X}")
            else:
                self._gen_index_multiply(scale, word_index=self._gen_index_value(e))

        n_right: int | None = self._try_eval_const(right)
        direct: list[str] | None = None
        if n_right is not None:
            n_right *= right_scale
            direct = [f"#${n_right & 0xFF:02X}", f"#${(n_right >> 8) & 0xFF:02X}"]
        elif right_scale == 1:
            direct = self._direct_operand(right)
        late: list[str] | None = self._direct_operand(left) if left_scale == 1 else None
        if direct is not None:
            gen_scaled(left, left_scale)
            self._emit_alu_ax(op, direct, wide)
        elif late is not None and self._can_read_late(left, right):
            gen_scaled(right, right_scale)
            self._emit_alu_ax_reversed(op, late, wide)
        else:
            gen_scaled(left, left_scale)
            if self._gen_with_saved_left(wide, lambda: gen_scaled(right, right_scale)):
                self._emit_alu_ax_reversed(op, ["TMP1", "TMP1+1"], wide)
            else:
                self._emit_alu_ax(op, ["TMP0", "TMP0+1"], wide)
        if op == BinOp.SUB and left_t.sem_type.is_pointer and right_t.sem_type.is_pointer:
            self._emit_word_div_const(left_t.sem_type.pointee_size)

    # Width (1, 2, 4) that the count of a shift needs; width: of the evaluation.
    def _shift_count_width(self, count: Expr, width: int) -> int:
        """A count of 256 must not become 0.  1 when no bit can be above the low byte."""
        t: SemType = self.tc_check(count).sem_type
        if self._expr_may_overflow(count):
            return max(t.width, width)
        if isinstance(count, BinaryExpr) and count.op in (BinOp.BAND, BinOp.MOD):
            limits = [self._try_eval_const(e) for e in ((count.left, count.right) if count.op == BinOp.BAND else (count.right,))]
            if any(n is not None and 0 <= n <= (255 if count.op == BinOp.BAND else 256) for n in limits):
                return 1
        return t.width

    # Count of a shift in A.
    def _gen_shift_count(self, count: Expr, width: int) -> None:
        """Every count above 255 becomes 32: nothing is left of any value.  width: of the evaluation."""
        size: int = self._shift_count_width(count, width)
        if size == 1:
            self._gen_operand(count, False)
            return
        done: str = self.new_label("shift_count")
        if size == 2:
            self._gen_operand(count, True)
            self.emit("\tCPX #$00")
            self.emit(f"\tBEQ {done}")
            self.emit("\tLDA #$20")
        else:
            self._gen_math_operand(count, self.tc_check(count), 4)
            self._emit_limited_count("MATH0", 4, done)
        self.emit(f"{done}:")

    # Count of a shift: the low byte in memory → A, 32 when a byte above it is not 0.
    def _emit_limited_count(self, value: str, size: int, done: str) -> None:
        """done: label behind this code, defined by the caller."""
        self.emit(f"\tLDA {value}+1")
        for k in range(2, size):
            self.emit(f"\tORA {value}+{k}")
        small: str = self.new_label("shift_count")
        self.emit(f"\tBEQ {small}")
        self.emit("\tLDA #$20")
        self.emit(f"\tBNE {done}")
        self.emit(f"{small}:")
        self.emit(f"\tLDA {value}")

    # 8/16-bit << and >>.
    def _gen_shift(self, expr: BinaryExpr, wide: bool) -> None:
        """Constant counts shift A/X; a variable count is taken from A, the value from TMP1."""
        shift = self._gen_lshift if expr.op == BinOp.LSHIFT else self._gen_rshift
        self._gen_operand(expr.left, wide)
        count: int | None = self._try_eval_const(expr.right)
        if count is not None:
            shift(wide, "A", count)
            return
        if not self._gen_with_saved_left(wide, lambda: self._gen_shift_count(expr.right, 2 if wide else 1), False):
            self.emit("\tSTA TMP1")
            if wide:
                self.emit("\tSTX TMP1+1")
            self.emit("\tLDA TMP0")
        shift(wide, "TMP1", None)

    # Arithmetic / bitwise / shift expression.
    def _gen_binary(self, expr: BinaryExpr) -> None:
        """LONG, * / % go through _gen_math_binop (MATH0/MATH1), the rest is inline code.
        Result: BYTE → A, WORD/pointer → A/X, LONG → MATH0 (and A/X)."""
        expr = self.constant_factor_right(expr)
        t: ExprType = self.tc_check(expr)
        left_t: ExprType = self.tc_check(expr.left)
        right_t: ExprType = self.tc_check(expr.right)
        pointers: bool = left_t.sem_type.is_pointer or right_t.sem_type.is_pointer
        long_target: bool = self.assign_target_type is not None and self.assign_target_type.is_long and not pointers
        wide: bool = self._binary_is_wide(expr, t, left_t, right_t)
        long_op: bool = long_target or t.sem_type.is_long
        if not pointers:
            # A negative constant has its sign bits in the whole evaluation width
            sides: list[Expr] = [self._unsigned_operand(e, 4 if long_op else 2 if wide else 1) for e in (expr.left, expr.right)]
            if sides != [expr.left, expr.right]:
                expr = BinaryExpr(sides[0], expr.op, sides[1], line=expr.line, col=expr.col, filename=expr.filename)
                left_t, right_t = self.tc_check(expr.left), self.tc_check(expr.right)
        if long_op:
            self._gen_math_binop(expr, left_t, right_t, 4)
        elif expr.op in (BinOp.MUL, BinOp.DIV, BinOp.MOD):
            if not self._gen_mul_div_const(expr, left_t, wide):
                self._gen_math_binop(expr, left_t, right_t, 2 if wide else 1)
        elif expr.op in (BinOp.LSHIFT, BinOp.RSHIFT):
            self._gen_shift(expr, wide)
        else:
            self._gen_inline_alu(expr, left_t, right_t, wide)

    # Operand of an operation computed in `width` bytes; a negative constant as unsigned number.
    def _unsigned_operand(self, expr: Expr, width: int) -> Expr:
        """Other operands are returned as they are."""
        folded: Expr = fold_expr(subst_const(expr, cast(SymbolTable, self.current_symtab)))
        if isinstance(folded, IntLiteral) and folded.value < 0:
            return IntLiteral(folded.value & ((1 << (8 * width)) - 1))
        return expr

    # BYTE/WORD * small constant, / and % by a power of two: shifts, additions and masks.
    def _gen_mul_div_const(self, expr: BinaryExpr, left_t: ExprType, wide: bool) -> bool:
        """False when the right operand is not a suitable constant."""
        n: int | None = self._try_eval_const(expr.right)
        if n is None or left_t.sem_type.is_pointer or left_t.sem_type.base not in ("BYTE", "WORD"):
            return False
        plain_byte: bool = left_t.sem_type.base == "BYTE" and not self._expr_may_overflow(expr.left)
        wide = wide or left_t.sem_type.base == "WORD"
        n &= 0xFFFF
        if expr.op == BinOp.MUL and self._multiplies_inline(n, wide, not plain_byte):
            self._gen_operand(expr.left, wide and not plain_byte)
            self._gen_index_multiply(n, offset_fits_byte=not wide, word_index=not plain_byte)
            return True
        if n <= 0 or n & (n - 1) or (n > 0xFF and not wide):
            return False
        self._gen_operand(expr.left, wide)
        if expr.op == BinOp.DIV:
            self._gen_rshift(wide, "A", n.bit_length() - 1)
        else:
            self._emit_alu_ax(BinOp.BAND, [f"#${(n - 1) & 0xFF:02X}", f"#${(n - 1) >> 8:02X}"], wide)
        return True

    # Divide the WORD in A/X by a constant with its sign (result in A/X): shifts for powers of two, else DIV16_8.
    def _emit_word_div_const(self, n: int) -> None:
        """Used for pointer differences (distance in elements): as in C, a negative distance stays negative, @wa[2] - @wa[5] is -3."""
        if n <= 1:
            return
        self.used_temps.add("TMP3")
        if n & (n - 1) == 0:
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
        self.math_routines_needed.add("DIV16_8")
        positive, done = self.new_label("positive"), self.new_label("divided")
        self.emit("\tSTA MATH0")
        self.emit("\tSTX MATH0+1")
        self.emit(f"\tLDA #${n & 0xFF:02X}")
        self.emit("\tSTA MATH1")
        self.emit("\tTXA")
        self.emit(f"\tBPL {positive}")
        for target in ("MATH0", "TMP3"):                # negative: -(-x / n)
            if target == "TMP3":
                self.emit("\tJSR DIV16_8")
                self.emit("\tSTA TMP3")
                self.emit("\tSTX TMP3+1")
            self.emit("\tSEC")
            self.emit("\tLDA #$00")
            self.emit(f"\tSBC {target}")
            self.emit(f"\tSTA {target}")
            self.emit("\tLDA #$00")
            self.emit(f"\tSBC {target}+1")
            self.emit(f"\tSTA {target}+1")
        self.emit("\tLDA TMP3")
        self.emit("\tLDX TMP3+1")
        self.emit(f"\tJMP {done}")
        self.emit(f"{positive}:")
        self.emit("\tJSR DIV16_8")
        self.emit(f"{done}:")

    # Evaluate an operand of a MATH0/MATH1 operation: width > 2 → MATH0, else A (/X).
    def _gen_math_operand(self, expr: Expr, t: ExprType, width: int) -> None:
        """LONG operands use the shared store path (zero-extension, LONG context for arithmetic)."""
        if width <= 2:
            self._gen_operand(expr, width == 2)
            return
        prev_force: bool = self.force_word_result
        self.force_word_result = False
        try:
            self._gen_store_value(ExprType(SemType("LONG", False), ExprKind.VALUE), expr, t)
        finally:
            self.force_word_result = prev_force

    # Save a value (A, A/X or MATH0) across the evaluation of the right operand.
    def _push_math_operand(self, width: int, on_cpu_stack: bool) -> None:
        """MATH_STACK has fixed offsets, so a called function would overwrite it: a right
        operand with a call needs the CPU stack."""
        if not on_cpu_stack:
            self._math_stack_push(width)
        elif width > 2:
            for k in range(4):
                self.emit(f"\tLDA {self._label_plus('MATH0', k)}")
                self.emit("\tPHA")
        else:
            self.emit("\tPHA")
            if width == 2:
                self.emit("\tTXA")
                self.emit("\tPHA")

    # Counterpart of _push_math_operand: the value → MATH0, zero-extended to 4 bytes.
    def _pop_math_operand(self, width: int, on_cpu_stack: bool) -> None:
        """MATH1 (the right operand) is not touched."""
        if not on_cpu_stack:
            self._math_stack_pop_to_op0()
            return
        for k in reversed(range(4)):
            if k < width:
                self.emit("\tPLA")
                self.emit(f"\tSTA {self._label_plus('MATH0', k)}")
            else:
                self._stz(f"MATH0+{k}")

    # * / % of operands up to 16 bits: left in MATH0, right in A (/X), JSR routine_A(X).
    def _gen_mul_div_16(self, op: BinOp, left: Expr, right: Expr, lw: int, rw: int, width: int) -> None:
        """Result in A/X and MATH0 (32 bits valid when width == 4).  The wider factor of a
        product goes to MATH0 (16 x 8 routine)."""
        direct: list[str] | None = self._direct_operand(right)
        late: list[str] | None = self._direct_operand(left)
        in_math0: str = "right" if op == BinOp.MUL and lw < rw else "left"

        def store_math0(w: int) -> None:
            """A (/X) → MATH0."""
            self.emit("\tSTA MATH0")
            if w == 2:
                self.emit("\tSTX MATH0+1")

        def load(ops: list[str], w: int) -> None:
            """Operand → A (/X)."""
            self.emit(f"\tLDA {ops[0]}")
            if w == 2:
                self.emit(f"\tLDX {ops[1]}")

        def combine(ax: str, ax_width: int, ops: list[str], ops_width: int) -> None:
            """One operand (`ax` = "left" / "right") is in A/X, the other one in memory."""
            if ax == in_math0 or (op == BinOp.MUL and ax_width == ops_width):
                store_math0(ax_width)
                load(ops, ops_width)
            elif ax_width == 1:
                for k in range(ops_width):
                    self.emit(f"\tLDX {ops[k]}")
                    self.emit(f"\tSTX {self._label_plus('MATH0', k)}")
            else:
                self.emit("\tTAY")
                for k in range(ops_width):
                    self.emit(f"\tLDA {ops[k]}")
                    self.emit(f"\tSTA {self._label_plus('MATH0', k)}")
                self.emit("\tTYA")

        if direct is not None:
            self._gen_operand(left, lw == 2)
            combine("left", lw, direct, rw)
        elif late is not None and self._can_read_late(left, right):
            self._gen_operand(right, rw == 2)
            combine("right", rw, late, lw)
        else:
            self._gen_operand(left, lw == 2)
            if self._gen_with_saved_left(lw == 2, lambda: self._gen_operand(right, rw == 2), rw == 2):
                combine("right", rw, ["TMP1", "TMP1+1"], lw)
            else:
                combine("left", lw, ["TMP0", "TMP0+1"], rw)

        if op == BinOp.MUL:
            routine: str = ("MUL8_A" if max(lw, rw) == 1 else
                            "MUL16_8_A" if min(lw, rw) == 1 and width <= 2 else "MUL16_AX")
            if routine == "MUL16_AX" and min(lw, rw) == 1:
                self.emit("\tLDX #$00")        # MUL16_8 has only 16 valid bits
        else:
            name: str = "DIV" if op == BinOp.DIV else "MOD"
            routine = f"{name}{8 * lw if lw == rw else f'{8 * lw}_{8 * rw}'}_{'A' if rw == 1 else 'AX'}"
        self.math_routines_needed.update({routine, routine.rsplit("_", 1)[0]})
        self.emit(f"\tJSR {routine}")
        if width == 4 and op != BinOp.MUL and max(lw, rw) == 2:
            self._stz("MATH0+2")
            self._stz("MATH0+3")

    # A (/X) → MATH0 in 32 bits; a LONG value is there already.
    def _extend_math0(self, width: int) -> None:
        """width: of the value."""
        if width <= 2:
            self.emit("\tSTA MATH0")
            if width == 2:
                self.emit("\tSTX MATH0+1")
            for k in range(width, 4):
                self._stz(f"MATH0+{k}")

    # Operation on MATH0 / MATH1 (32 bits; * / % of narrower operands: _gen_mul_div_16).
    def _gen_math_binop(self, expr: BinaryExpr, left_t: ExprType, right_t: ExprType, width: int) -> None:
        """`width` (1, 2, 4) is the width the expression is computed in.  A plain operand keeps its
        own width (cheaper routine, same result); an operand whose arithmetic may exceed its
        type is evaluated in `width`.  Result: MATH0 (zero-extended), low word also in A/X."""
        def operand_width(e: Expr, t: ExprType) -> int:
            """Width an operand is evaluated in."""
            return max(t.width, width) if self._expr_may_overflow(e) else t.width

        op: BinOp = expr.op
        left, right = expr.left, expr.right
        lw: int = operand_width(left, left_t)
        rw: int = operand_width(right, right_t)
        if op in (BinOp.MUL, BinOp.DIV, BinOp.MOD) and max(lw, rw) <= 2:
            self._gen_mul_div_16(op, left, right, lw, rw, width)
            return
        expr = self._power_of_two_as_shift(expr)
        if expr.op != op:
            op, right, right_t = expr.op, expr.right, self.tc_check(expr.right)
            rw = right_t.width
        count: int | None = self._try_eval_const(right) if op in (BinOp.LSHIFT, BinOp.RSHIFT) else None
        if count is not None and 0 <= count < 32:
            self._gen_math_operand(left, left_t, lw)
            self._extend_math0(lw)
            value = [self._label_plus("MATH0", k) for k in range(4)]
            if not self._can_shift_bytes(value, value, count, op == BinOp.LSHIFT, 2):
                self._emit_shifted_bytes(value, value, count & ~7, op == BinOp.LSHIFT)
                count &= 7
                routine = "LSHIFT32" if op == BinOp.LSHIFT else "RSHIFT32"
                self.math_routines_needed.add(routine)
                self.emit(f"\tLDA #${count:02X}")
                self.emit(f"\tJSR {routine}")
            else:
                self._emit_shifted_bytes(value, value, count, op == BinOp.LSHIFT)
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
            return
        if (op not in (BinOp.SUB, BinOp.DIV, BinOp.MOD, BinOp.LSHIFT, BinOp.RSHIFT)
                and self._direct_operand(left) and not self._direct_operand(right)
                and self._can_read_late(left, right)):
            left, right, left_t, right_t, lw, rw = right, left, right_t, left_t, rw, lw

        right_calls: bool = self._expr_has_calls(right)
        right_ops = self._wide_operand_bytes(right, 4, allow_volatile=True)
        self._gen_math_operand(left, left_t, lw)
        if right_ops is not None and right_ops[1] is None:
            # Addressable right operand: copied to MATH1 directly, nothing to save
            self._extend_math0(lw)
            last: str | None = None
            for k in range(4):
                o: str = right_ops[0][k]
                if o == "#$00":
                    self._stz(self._label_plus("MATH1", k))
                    last = None
                    continue
                if o != last:
                    self.emit(f"\tLDA {o}")
                self.emit(f"\tSTA {self._label_plus('MATH1', k)}")
                last = o if o.startswith("#") else None
        else:
            self._push_math_operand(lw, right_calls)
            self._gen_math_operand(right, right_t, rw)
            if rw > 2:
                for k in range(4):
                    self.emit(f"\tLDA {self._label_plus('MATH0', k)}")
                    self.emit(f"\tSTA {self._label_plus('MATH1', k)}")
            else:
                self.emit("\tSTA MATH1")
                if rw == 2:
                    self.emit("\tSTX MATH1+1")
                for k in range(rw, 4):
                    self._stz(f"MATH1+{k}")
            self._pop_math_operand(lw, right_calls)

        if op not in (BinOp.LSHIFT, BinOp.RSHIFT, BinOp.BAND, BinOp.BOR, BinOp.BXOR):
            routine: str = {BinOp.ADD: "ADD", BinOp.SUB: "SUB", BinOp.MUL: "MUL",
                            BinOp.DIV: "DIV", BinOp.MOD: "MOD"}[op] + "32"
            self.math_routines_needed.add(routine)
            self.emit(f"\tJSR {routine}")
        elif op in (BinOp.LSHIFT, BinOp.RSHIFT):
            self._gen_shift32(op, self._shift_count_width(right, 4))
        else:
            self._gen_bitwise32(op)
        self.emit("\tLDA MATH0")
        self.emit("\tLDX MATH0+1")

    # MATH0 = MATH0 << MATH1 or MATH0 >> MATH1.
    def _gen_shift32(self, op: BinOp, count_size: int) -> None:
        """count_size: bytes of the count that can be other than 0.  The routine takes the count from A."""
        routine: str = "LSHIFT32" if op == BinOp.LSHIFT else "RSHIFT32"
        self.math_routines_needed.add(routine)
        if count_size == 1:
            self.emit("\tLDA MATH1")
        else:
            done: str = self.new_label("shift_count")
            self._emit_limited_count("MATH1", count_size, done)
            self.emit(f"{done}:")
        self.emit(f"\tJSR {routine}")

    def _gen_bitwise32(self, op: BinOp) -> None:
        """Generate 32-bit bitwise op inline."""
        # MATH0 = MATH0 op MATH1
        for i in range(4):
            suffix = "" if i == 0 else f"+{i}"
            self.emit(f"\tLDA MATH0{suffix}")
            if op == BinOp.BAND:
                self.emit(f"\tAND MATH1{suffix}")
            elif op == BinOp.BOR:
                self.emit(f"\tORA MATH1{suffix}")
            elif op == BinOp.BXOR:
                self.emit(f"\tEOR MATH1{suffix}")
            self.emit(f"\tSTA MATH0{suffix}")

    def _gen_lshift(self, result_16: bool, left_tmp: str = "TMP0", shift_count: int | None = None) -> None:
        """Generate left shift: left_tmp << A (shift count in A)
        Special case: left_tmp="A" means value is already in accumulator (for constant-count shifts)
        For 16-bit shifts with left_tmp="A", both A and X contain the operand (low and high bytes)
        """
        self.used_temps.add("TMP2")
        self.used_temps.add("TMP3")
        # Shift count is in A
        if shift_count is not None:
            if shift_count <= 0:
                if left_tmp != "A":
                    self.emit(f"\tLDA {left_tmp}")
                if result_16:
                    if left_tmp != "A":
                        self.emit(f"\tLDX {left_tmp}+1")
                return
            if left_tmp != "A":
                self.emit(f"\tLDA {left_tmp}")
                if result_16:
                    self.emit(f"\tLDX {left_tmp}+1")
            if result_16:
                # x << n is x * 2^n (Horner without additions, byte move for n >= 8)
                self._gen_index_multiply(1 << shift_count if shift_count < 16 else 0, word_index=True)
                return
            # 8-bit constant shift
            if shift_count >= 8:
                self.emit("\tLDA #$00")
                return
            for _ in range(shift_count):
                self.emit("\tASL")   # accumulator mode (ca65 syntax: no 'A' suffix)
            return
        if result_16:
            # 16-bit shift left (left_tmp,left_tmp+1) << A → (A,X)
            self.emit("\tSTA TMP2")    # Store shift count
            self.emit(f"\tLDA {left_tmp}")    # Load low byte into A
            self.emit(f"\tLDX {left_tmp}+1")  # Load high byte into X
            
            # Copy to TMP0/TMP0+1 if not already there
            if left_tmp != "TMP0":
                self.emit("\tSTA TMP0")
                self.emit("\tSTX TMP0+1")
            
            lbl_loop: str = self.new_label("LSHIFT_LOOP")
            lbl_end: str = self.new_label("LSHIFT_END")
            self.emit(f"\tLDA TMP2")   # Load shift count
            self.emit(f"\tBEQ {lbl_end}")
            self.emit(f"{lbl_loop}:")
            self.emit("\tASL TMP0")    # Shift low byte left
            self.emit("\tROL TMP0+1")  # Rotate high byte left with carry
            self.emit("\tDEC TMP2")    # Decrement shift count
            self.emit(f"\tBNE {lbl_loop}")
            self.emit(f"{lbl_end}:")
            self.emit("\tLDA TMP0")    # Result low byte
            self.emit("\tLDX TMP0+1")  # Result high byte
        else:
            # 8-bit shift left: left_tmp << A → A
            self.emit("\tSTA TMP2")    # Store shift count
            self.emit(f"\tLDA {left_tmp}")    # Load value
            
            # Copy to TMP0 if not already there
            if left_tmp != "TMP0":
                self.emit("\tSTA TMP0")
            
            lbl_loop: str = self.new_label("LSHIFT8_LOOP")
            lbl_end: str = self.new_label("LSHIFT8_END")
            self.emit(f"\tLDA TMP2")   # Load shift count
            self.emit(f"\tBEQ {lbl_end}")
            self.emit(f"{lbl_loop}:")
            self.emit("\tASL TMP0")    # Shift left in place
            self.emit("\tDEC TMP2")    # Decrement counter
            self.emit(f"\tBNE {lbl_loop}")
            self.emit(f"{lbl_end}:")
            self.emit("\tLDA TMP0")    # Load result

    def _gen_rshift(self, result_16: bool, left_tmp: str = "TMP0", shift_count: int | None = None) -> None:
        """Generate right shift: left_tmp >> A (shift count in A)
        Special case: left_tmp="A" means value is already in accumulator (for constant-count shifts)
        For 16-bit shifts with left_tmp="A", both A and X contain the operand (low and high bytes)
        """
        self.used_temps.add("TMP2")
        self.used_temps.add("TMP3")
        # Shift count is in A
        if shift_count is not None:
            if shift_count <= 0:
                if left_tmp != "A":
                    self.emit(f"\tLDA {left_tmp}")
                if result_16:
                    if left_tmp != "A":
                        self.emit(f"\tLDX {left_tmp}+1")
                return
            if left_tmp != "A":
                self.emit(f"\tLDA {left_tmp}")
                if result_16:
                    self.emit(f"\tLDX {left_tmp}+1")
            if result_16 and shift_count < 8:
                # the high byte is shifted in TMP0, its bits enter A from the left
                self.emit("\tSTX TMP0")
                for _ in range(shift_count):
                    self.emit("\tLSR TMP0")
                    self.emit("\tROR A")
                self.emit("\tLDX TMP0")
                return
            if result_16:
                # 8 and more: the high byte moves to the low one
                self.emit("\tTXA")
                shift_count -= 8
            if shift_count >= 8:
                self.emit("\tLDA #$00")
                shift_count = 0
            if result_16:
                for _ in range(shift_count):
                    self.emit("\tLSR A")
                self.emit("\tLDX #$00")
                return
            # 8-bit constant shift
            for _ in range(shift_count):
                self.emit("\tLSR")   # accumulator mode (ca65 syntax: no 'A' suffix)
            return
        if result_16:
            # 16-bit shift right (left_tmp,left_tmp+1) >> A → (A,X)
            self.emit("\tSTA TMP2")    # Store shift count
            self.emit(f"\tLDA {left_tmp}")    # Load low byte into A
            self.emit(f"\tLDX {left_tmp}+1")  # Load high byte into X
            
            # Copy to TMP0/TMP0+1 if not already there
            if left_tmp != "TMP0":
                self.emit("\tSTA TMP0")
                self.emit("\tSTX TMP0+1")
            
            lbl_loop: str = self.new_label("RSHIFT_LOOP")
            lbl_end: str = self.new_label("RSHIFT_END")
            self.emit(f"\tLDA TMP2")   # Load shift count
            self.emit(f"\tBEQ {lbl_end}")
            self.emit(f"{lbl_loop}:")
            self.emit("\tLSR TMP0+1")  # Shift high byte right
            self.emit("\tROR TMP0")    # Rotate low byte right with carry
            self.emit("\tDEC TMP2")    # Decrement shift count
            self.emit(f"\tBNE {lbl_loop}")
            self.emit(f"{lbl_end}:")
            self.emit("\tLDA TMP0")    # Result low byte
            self.emit("\tLDX TMP0+1")  # Result high byte
        else:
            # 8-bit shift right: left_tmp >> A → A
            self.emit("\tSTA TMP2")    # Store shift count
            self.emit(f"\tLDA {left_tmp}")    # Load value
            
            # Copy to TMP0 if not already there
            if left_tmp != "TMP0":
                self.emit("\tSTA TMP0")
            
            lbl_loop: str = self.new_label("RSHIFT8_LOOP")
            lbl_end: str = self.new_label("RSHIFT8_END")
            self.emit(f"\tLDA TMP2")   # Load shift count
            self.emit(f"\tBEQ {lbl_end}")
            self.emit(f"{lbl_loop}:")
            self.emit("\tLSR TMP0")    # Shift right in place
            self.emit("\tDEC TMP2")    # Decrement counter
            self.emit(f"\tBNE {lbl_loop}")
            self.emit(f"{lbl_end}:")
            self.emit("\tLDA TMP0")    # Load result

    # @x, -x and ~x (! is a condition: _gen_bool_value).
    def _gen_unary(self, expr: UnaryExpr) -> None:
        """Like binary arithmetic, -x and ~x are computed in the wider of the operand and the
        context: BYTE → A, WORD → A/X, LONG → MATH0."""
        if expr.op == UnOp.ADDROF:
            self._gen_address_of(expr.expr)
            return
        t: ExprType = self.tc_check(expr.expr)
        target: SemType | None = self.assign_target_type
        if t.sem_type.is_long or self._long_target_ctx():
            self._gen_math_operand(expr.expr, t, 4)
            if expr.op == UnOp.NEG:
                self.math_routines_needed.add("NEG32")
                self.emit("\tJSR NEG32")
                return
            for k in range(4):
                byte: str = self._label_plus("MATH0", k)
                self.emit(f"\tLDA {byte}")
                self.emit("\tEOR #$FF")
                self.emit(f"\tSTA {byte}")
            return
        wide: bool = t.sem_type.width == 2 or self.force_word_result
        if target is not None and not target.is_struct:
            wide = target.width == 2     # BYTE target: the low byte depends on the low byte only
        self._gen_negation(expr, wide)

    # -x or ~x in 8 or 16 bits.
    def _gen_negation(self, expr: UnaryExpr, wide: bool) -> None:
        """Result in A, or A/X when wide."""
        self._gen_operand(expr.expr, wide)
        if expr.op == UnOp.NEG:
            self._emit_alu_ax_reversed(BinOp.SUB, ["#$00", "#$00"], wide)     # 0 - x
        else:
            self._emit_alu_ax(BinOp.BXOR, ["#$FF", "#$FF"], wide)

    _MAX_WAITING: int = 16      # up to 4 bytes each

    # Number of values that wait at the same time while an expression is computed.
    def _waiting_values(self, expr: Expr) -> int:
        """A left operand waits (in TMP1 or on the CPU stack) while the right one is computed: a + b + c needs
        none, a - (b - (c - d)) two."""
        if isinstance(expr, UnaryExpr):
            return self._waiting_values(expr.expr)
        if not isinstance(expr, BinaryExpr):
            return 0
        right: int = self._waiting_values(expr.right) + 1 if isinstance(expr.right, (BinaryExpr, UnaryExpr)) else 0
        return max(self._waiting_values(expr.left), right)

    def _gen_struct_comparison_to_z(self, left: Expr, right: Expr, struct_size: int) -> None:
        """Call MEMCMP to compare two struct expressions. Leaves Z=1 if equal, Z=0 if different."""
        self.memcmp_needed = True
        self.used_temps.update({"TMP0", "TMP1", "TMP2", "TMP3"})
        self._gen_two_addresses(left, right)
        self.emit(f"\tLDX #${struct_size:02X}")
        self.emit("\tJSR MEMCMP")

    # @operand → A/X.
    def _gen_address_of(self, operand: Expr) -> None:
        """Variables directly, every element and field through the common address computation."""
        if isinstance(operand, Identifier):
            label: str = self._get_label_for_symbol(self.current_symtab.lookup(operand.name))
            self.emit(f"\tLDA #<{label}")
            self.emit(f"\tLDX #>{label}")
        else:
            self._gen_address_value(operand)

    def _get_label_for_symbol(self, sym: Symbol) -> str:
        """Get the label name for a symbol"""
        if sym.address is not None:
            # Fixed address variable
            return f"${sym.address:04X}"
        # Const array: data lives in ROM under __ARRAY_DATA_N label
        if sym.is_const and sym.is_array:
            return self._const_data_label(sym)
        # Dynamic address - use symbol label (supports shared slots)
        return sym.asm_name()
    
    # Location addressed by a computed PEEK / POKE address (see _gen_location).
    def _gen_raw_location(self, addr: Expr) -> tuple[str, str, int]:
        """A WORD or pointer variable in zero page is used directly, also with a constant
        (0..255) or a BYTE variable added: (p),Y; a constant with a BYTE variable: $hhhh,Y; see
        also codegen_loops.  Anything else is computed into TMP0."""
        def zp_word(e: Expr) -> str | None:
            """Zero-page WORD or pointer variable."""
            if not isinstance(e, Identifier):
                return None
            sym: Symbol = self.current_symtab.lookup(e.name)
            ok: bool = (sym.in_zeropage and not sym.is_array and not sym.is_const and sym.address is None
                        and (sym.type.is_pointer or sym.type.base == "WORD"))
            return sym.asm_name() if ok else None

        base: str | None = zp_word(addr)
        if base is not None:
            return "ptr", base, 0
        if isinstance(addr, BinaryExpr) and addr.op == BinOp.ADD:
            for var, offset in ((addr.left, addr.right), (addr.right, addr.left)):
                base = zp_word(var)
                if base is None or self.tc_check(var).sem_type.pointee_size != 1:
                    continue
                n: int | None = self._try_eval_const(offset)
                if n is not None and 0 <= n <= 255:
                    return "ptr", base, n
                if n is None and self._index_operand(offset, 1) is not None and self._is_byte_index(offset):
                    self._emit_index_to_reg(offset, 1, "Y")
                    return "yind", base, 0
        found = self.loops.raw_location(addr)
        if found is not None:
            return found
        self._gen_operand(addr, True)
        self.emit("\tSTA TMP0")
        self.emit("\tSTX TMP0+1")
        return "ptr", "TMP0", 0

    # PEEK(addr) with a computed address → A.
    def _gen_peek(self, addr: Expr) -> None:
        """Always performed: the address may belong to a hardware register."""
        loc = self._gen_raw_location(addr)
        prev: bool = self._volatile_access
        self._volatile_access = True
        if loc[0] == "ptr" and loc[2] == 0:
            self._emit_indirect_load_zero(loc[1])
        else:
            self.emit(f"\tLDA {self._location_byte(loc, 0)[0]}")
        self._volatile_access = prev

    # POKE(addr, value) with a computed address.
    def _gen_poke(self, addr: Expr, value: Expr) -> None:
        """Always performed, like PEEK."""
        src: list[str] | None = self._byte_source_operands(value, 1)
        if src is not None and self._expr_has_calls(addr) and not src[0].startswith("#"):
            src = None
        if src is None:
            self._gen_operand(value, False)
        prev: bool = self._volatile_access
        self._volatile_access = True
        self._store_at(lambda: self._gen_raw_location(addr), 1, src)
        self._volatile_access = prev

    def _gen_builtin_call(self, expr: CallExpr) -> bool:
        """Generate builtin call.
        Internal helper used during code generation.
        """
        name_upper = expr.name.upper()
        if name_upper not in {"LOW", "HIGH", "SIZEOF", "LOWW", "HIGHW", "PEEK"}:
            return False

        if name_upper == "PEEK":
            if len(expr.args) != 1 or expr.args[0] is None:
                self._raise_error("PEEK() expects exactly one argument")
            arg = expr.args[0]
            addr: int | None = self._try_eval_const(arg)
            if addr is not None:
                self.emit(f"\tLDA ${addr & 0xFFFF:04X}")
            else:
                self._gen_peek(arg)
            if self._byte_load_needs_x() or self.force_word_result:
                self.emit("\tLDX #$00")
            return True

        if len(expr.args) != 1 or expr.args[0] is None:
            self._raise_error(f"{name_upper}() expects exactly one argument")

        arg = expr.args[0]
        constant: int | None = self._try_eval_const(expr)
        if constant is not None:
            byte_only: bool = name_upper in ("LOW", "HIGH") and not self.force_word_result
            self._gen_const_value(constant, 1 if byte_only else 2)
            return True
        if name_upper == "SIZEOF":
            const_literal(expr, self.current_symtab, self.struct_registry)      # raises the error
        static: list[str] | None = self._static_operand(expr)
        if static is not None:
            self.emit(f"\tLDA {static[0]}")
            if self.force_word_result:
                self.emit("\tLDX #$00")
            return True

        arg_t: ExprType = self.tc_check(arg)
        if arg_t.sem_type.is_struct and not arg_t.sem_type.is_pointer:
            self._raise_error("LOW/HIGH not supported for struct values")

        memory: bool = isinstance(arg, (SubscriptExpr, FieldAccess, DerefExpr))
        width: int = 2 if arg_t.sem_type.is_pointer else arg_t.sem_type.width
        first: int = {"LOW": 0, "HIGH": 1, "LOWW": 0, "HIGHW": 2}[name_upper]
        if name_upper in ("LOW", "HIGH"):
            if first >= width:
                if self._expr_has_calls(arg) or self._expr_reads_port(arg):
                    self._gen_own_width(arg, arg_t.sem_type)    # (its calls happen, its accesses to hardware, too)
                self.emit("\tLDA #$00")                 # HIGH() of a BYTE
            elif isinstance(arg, Identifier) and not self.current_symtab.lookup(arg.name).is_array:
                self.emit(f"\tLDA {self._label_plus(self.current_symtab.lookup(arg.name).asm_name(), first)}")
            elif memory and arg_t.kind != ExprKind.ADDR:
                self._gen_memory_part(arg, first, 1)
            elif first == 0 and self._is_wider(arg_t.sem_type, 1):
                self._gen_low_bytes(arg, False, part=True)
            elif first == 0:
                self._gen_operand(arg, False)
            else:
                # The argument is computed in its own width
                self._gen_own_width(arg, arg_t.sem_type)
                self.emit("\tLDA MATH0+1" if arg_t.sem_type.is_long else "\tTXA")
            # If result is used in 16-bit context, set high byte to 0
            if self.force_word_result:
                self.emit("\tLDX #$00     ; widen byte builtin")
        elif name_upper == "LOWW":                      # sema: the argument is LONG
            self._gen_low_bytes(arg, True, part=True)
        elif isinstance(arg, Identifier):
            asm: str = self.current_symtab.lookup(arg.name).asm_name()
            self.emit(f"\tLDA {asm}+2")
            self.emit(f"\tLDX {asm}+3")
        elif memory:
            self._gen_memory_part(arg, first, 2)
        else:
            self._gen_own_width(arg, arg_t.sem_type)
            self.emit("\tLDA MATH0+2")
            self.emit("\tLDX MATH0+3")

        return True

    # Evaluate an expression in its own width: WORD → A/X, LONG → MATH0.
    def _gen_own_width(self, expr: Expr, t: SemType) -> None:
        """The context must not narrow or widen it."""
        self._gen_in_context(expr, t, False, not t.is_long)

    # True when expr accesses data through a pointer declared volatile.
    def _is_volatile_data_access(self, expr: Expr) -> bool:
        """`volatile byte ^p`: p^, p^.f, p[i], (p + n)^ and, for an array of pointers, pa[i]^."""
        def has_volatile_pointer(e: Expr) -> bool:
            """A volatile pointer variable anywhere in the address expression."""
            if isinstance(e, Identifier):
                try:
                    sym: Symbol = self.current_symtab.lookup(e.name)
                except (KeyError, SemanticError):
                    return False
                return sym.is_volatile and sym.type.is_pointer
            if isinstance(e, BinaryExpr):
                return has_volatile_pointer(e.left) or has_volatile_pointer(e.right)
            if isinstance(e, UnaryExpr):
                return has_volatile_pointer(e.expr)
            if isinstance(e, SubscriptExpr):
                return has_volatile_pointer(e.array)
            if isinstance(e, DerefExpr):
                return has_volatile_pointer(e.pointer)
            if isinstance(e, FieldAccess):
                return has_volatile_pointer(e.object)
            return False
        return isinstance(expr, (DerefExpr, SubscriptExpr, FieldAccess)) and has_volatile_pointer(expr)

    # Generate code for an expression node.
    def gen_expr(self, expr) -> None:
        """Result: BYTE → A, WORD / pointer → A/X, LONG → MATH0.  Accesses through volatile
        pointers are marked for the optimizer."""
        if not self._volatile_access and self._is_volatile_data_access(expr):
            self._volatile_access = True
            try:
                self._gen_expr_node(expr)
            finally:
                self._volatile_access = False
            return
        self._gen_expr_node(expr)

    def _gen_expr_node(self, expr) -> None:
        """Applies constant substitution and folding and chooses the codegen path."""
        if self._promoted_operands and id(expr) in self._promoted_operands:
            self._gen_promoted_operand(expr)
            return
        # Apply constant substitution and folding
        from typing import cast
        expr = subst_const(cast(Expr, expr), cast(SymbolTable, self.current_symtab))
        expr = cast(Expr, fold_expr(expr))
        
        if isinstance(expr, IntLiteral):
            self._gen_literal(expr)
        elif isinstance(expr, StringLiteral):
            self._gen_string_literal(expr)
        elif isinstance(expr, Identifier):
            self._gen_identifier(expr)
        elif isinstance(expr, (UnaryExpr, BinaryExpr)) and (static := self._static_operand(expr)) is not None and (
                not self._long_target_ctx() or self.tc_check(expr).sem_type.is_pointer):
            self.emit(f"\tLDA {static[0]}")
            self.emit(f"\tLDX {static[1]}")
        elif isinstance(expr, (DerefExpr, SubscriptExpr, FieldAccess)):
            self._gen_memory_load(expr)
        elif isinstance(expr, CallExpr):
            if self._gen_builtin_call(expr):
                return
            # Emit source comment for function call if available
            info = self.stmt_src.get(id(expr))
            if info:
                fname, line, text = info
                self.emit(f"\n; {fname} {line}: {text}")
            # Evaluate and pass arguments to function parameters
            specs: list[tuple[str, int, object, SemType]] | None = self.func_param_specs.get(expr.name)
            if specs is not None:
                self._emit_call_args(expr.name, expr.args, specs)
            self.emit(f"\tJSR {self.asm_symbol_name(expr.name)}")
            ret_buf = self.func_return_buffers.get(expr.name)
            if ret_buf:
                asm_ret, _struct_info = ret_buf
                self.emit(f"\tLDA #<{asm_ret}")
                self.emit(f"\tLDX #>{asm_ret}")
                return
            # Caller-side widening: only clear X when a byte result is used in word context
            ret_t: ExprType = self.tc_check(expr)
            if ret_t.sem_type.base == "BYTE" and not ret_t.sem_type.is_pointer and self.force_word_result:
                self.emit("\tLDX #$00     ; widen byte call result")

        elif isinstance(expr, BinaryExpr):
            # Boolean-valued operators (&&, ||, relations): jump code, 0/1 materialised once
            if expr.op in (BinOp.LAND, BinOp.LOR) or expr.op in self._REL_OPS:
                self._gen_bool_value(expr)
                return
            # 8-bit + - & | ^ with a directly addressable operand: ADC/SBC/AND/ORA/EOR memory
            if expr.op in self._BYTE_MEM_OPS and self._gen_byte_op_with_mem_operand(expr):
                return
            # An expression in a neutral context (condition, index, operand, ...) is computed
            # in its own width: WORD / pointer → 16 bits (A/X), LONG → 32 bits (MATH0), so its
            # narrower sub-expressions keep carry and borrow (as they do for wider targets).
            if (self.assign_target_type is None and not self.force_word_result
                    and expr.op in (BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.DIV, BinOp.MOD,
                                    BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT, BinOp.RSHIFT)
                    and self._expr_may_overflow(expr)):
                _pt = self.tc_check(expr).sem_type
                if _pt.is_pointer or (_pt.base == "WORD" and not _pt.is_struct):
                    self._gen_in_context(expr, force_word=True)
                    return
                if _pt.is_long:
                    self._gen_in_context(expr, target=_pt)
                    return

            # The CPU stack has 256 bytes for everything
            waiting: int = self._waiting_values(expr)
            if waiting > self._MAX_WAITING:
                self._raise_error(f"Expression too complex: {waiting} values wait for the right operand at the same time, "
                                  f"the limit is {self._MAX_WAITING}. Store a part of it in a variable.")

            self._gen_binary(expr)

        elif isinstance(expr, UnaryExpr):
            if expr.op == UnOp.NOT:
                self._gen_bool_value(expr)
                return
            self._gen_unary(expr)

    # Evaluate rhs for a store into a location of type lhs_t: BYTE → A, WORD/pointer → A/X, LONG → MATH0.
    def _gen_store_value(self, lhs_t: ExprType, rhs: Expr, rhs_t: ExprType) -> None:
        """Shared RHS evaluation for assignments (scalar, array element, ...).

        A non-LONG BinaryExpr stored into a LONG target is evaluated in LONG context
        (32-bit promotion, result in MATH0).  Any other non-LONG RHS is evaluated in
        its own type (A/X) and zero-extended into MATH0.
        """
        if isinstance(rhs, IntLiteral):
            self._gen_const_value(rhs.value, lhs_t.sem_type.width)
            return
        lhs_is_long: bool = lhs_t.sem_type.is_long
        rhs_is_long: bool = rhs_t.sem_type.is_long
        target_width: int = 2 if lhs_t.sem_type.is_pointer else lhs_t.sem_type.width
        if self._is_wider(rhs_t.sem_type, target_width):
            self._gen_low_bytes(rhs, target_width == 2)
            return
        ptr_arith: bool = False
        if isinstance(rhs, BinaryExpr):
            try:
                ptr_arith = any(x.sem_type.is_pointer or x.kind == ExprKind.ADDR
                                for x in (self.tc_check(rhs.left), self.tc_check(rhs.right)))
            except SemanticError:
                ptr_arith = False
        # Pointer arithmetic is always 16-bit (A/X), even with a LONG target.
        # (-x and ~x are arithmetic like a BinaryExpr: computed in the target width)
        rhs_is_arith: bool = isinstance(rhs, BinaryExpr) or (isinstance(rhs, UnaryExpr) and rhs.op in (UnOp.NEG, UnOp.BNOT))
        widen_from_ax: bool = lhs_is_long and not rhs_is_long and (not rhs_is_arith or ptr_arith)
        ctx_type: SemType = cast(SemType, rhs_t.sem_type if widen_from_ax else lhs_t.sem_type)
        # an argument does not inherit the flag suppress_byte_return_x from the assignment around the call
        self._gen_in_context(rhs, ctx_type, ctx_type.base == "BYTE" and not ctx_type.is_pointer)

        # Widening: value in A (/X) zero-extended into MATH0
        if widen_from_ax:
            self.emit("\tSTA MATH0")
            if rhs_t.sem_type.base == "WORD" or rhs_t.sem_type.is_pointer:
                self.emit("\tSTX MATH0+1")
            else:
                self._stz("MATH0+1")
            self._stz("MATH0+2")
            self._stz("MATH0+3")

        # BYTE → WORD: clear X unless gen_expr already produced a 16-bit value
        # (arithmetic in a WORD context is computed in 16 bits; simple identifiers/literals
        # are widened by gen_expr).
        # (only operations that can exceed 8 bits are computed in 16 bits; BYTE & | ^ / %
        # keep the 8-bit path and need X cleared)
        is_arith: bool = rhs_is_arith and self._expr_may_overflow(rhs)
        is_simple_rhs: bool = isinstance(rhs, Identifier)
        if (rhs_t.sem_type.base == "BYTE" and not rhs_t.sem_type.is_pointer and
                lhs_t.sem_type.base == "WORD" and not is_arith and not is_simple_rhs):
            self.emit("\tLDX #$00")

    # Assignment statement (also used for compound assignments and initializers).
    def gen_assign(self, lhs: Expr, rhs: Expr) -> None:
        """A store through a volatile pointer marks all indirect accesses of the statement."""
        if isinstance(lhs, Identifier) and self.loops.gen_index_assign(lhs, rhs):
            return
        prev: bool = self._volatile_access
        self._volatile_access = prev or self._is_volatile_data_access(lhs)
        try:
            self._gen_assign(lhs, rhs)
        finally:
            self._volatile_access = prev

    def _gen_assign(self, lhs: Expr, rhs: Expr) -> None:
        """Generate assignment code for an lvalue and rhs.
        Handles arrays, structs, and scalar stores.
        """
        # Early exit: self-assignment (x = x) has no effect
        if isinstance(lhs, Identifier) and isinstance(rhs, Identifier) and lhs.name == rhs.name:
            return
        
        # Apply constant substitution and folding to RHS
        from constsubst import subst_const
        from typing import cast
        rhs = subst_const(rhs, cast(SymbolTable, self.current_symtab))
        rhs = fold_expr(rhs)

        lhs_t: ExprType = self.tc_check(lhs, read_check_enabled=False)

        # type compatibility check
        if not isinstance(lhs, (Identifier, DerefExpr, SubscriptExpr, FieldAccess)):
            self._raise_error("Left side of assignment is not assignable")
        
        if isinstance(rhs, StructLiteral):
            self._gen_literal_assign(lhs, rhs, cast(StructInfo, lhs_t.sem_type.struct_info))
            return

        # Writes to constants are rejected by sema_shared.check_const_write (every routine)
        if isinstance(lhs, SubscriptExpr):
            # Small arrays (whole storage <= 256 bytes, constant or BYTE indices, any number
            # of dimensions): direct base+offset,X/Y stores without a TMP0 pointer.
            if self._gen_indexed_array_store(lhs, rhs, lhs_t):
                return

        elif isinstance(lhs, FieldAccess):
            # Field of an element of a small struct array: arr[i].f = v → STA arr+off,X/Y
            if self._gen_indexed_array_store(lhs, rhs, lhs_t):
                return

        rhs_t: ExprType = self.tc_check(rhs)

        # Special case: array-to-array assignment and struct assignment
        if isinstance(lhs, Identifier) and isinstance(rhs, Identifier):
            lhs_sym: Symbol = self.current_symtab.lookup(lhs.name)
            rhs_sym: Symbol = self.current_symtab.lookup(rhs.name)

            # Array-to-array copy; the types and sizes are checked by sema_shared.check_array_assignment()
            if lhs_sym.is_array and rhs_sym.is_array:
                self._gen_string_copy(lhs_sym, rhs_sym)
                return

        # Struct value to struct
        if lhs_t.sem_type.is_struct and not lhs_t.sem_type.is_pointer:
            self._gen_struct_copy(lhs, rhs, cast(StructInfo, lhs_t.sem_type.struct_info))
            return

        # Peepholes: constant assign and small +/-
        if isinstance(lhs, Identifier):
            sym_lhs: Symbol = self.current_symtab.lookup(lhs.name)

            # Direct constant assignment
            if isinstance(rhs, IntLiteral) and (sym_lhs.address is None or lhs_t.sem_type.is_long):
                if lhs_t.sem_type.base == "BYTE" and not lhs_t.sem_type.is_pointer:
                    self._emit_store_byte_const(sym_lhs, rhs.value)
                elif lhs_t.sem_type.is_long:
                    self._emit_const_bytes_to_addr(sym_lhs.asm_name(), rhs.value, 4)
                else:
                    self._emit_store_word_const(sym_lhs, rhs.value)
                return

            # Optimization: Direct LONG variable copy
            if isinstance(rhs, Identifier) and lhs_t.sem_type.is_long:
                try:
                    rhs_sym = self.current_symtab.lookup(rhs.name)
                    if (not rhs_sym.is_array and rhs_sym.address is None and 
                        rhs_sym.type.is_long):
                        
                        lhs_asm = sym_lhs.asm_name()
                        rhs_asm = rhs_sym.asm_name()
                        
                        self.emit(f"\tLDA {rhs_asm}")
                        self.emit(f"\tSTA {lhs_asm}")
                        self.emit(f"\tLDA {rhs_asm}+1")
                        self.emit(f"\tSTA {lhs_asm}+1")
                        self.emit(f"\tLDA {rhs_asm}+2")
                        self.emit(f"\tSTA {lhs_asm}+2")
                        self.emit(f"\tLDA {rhs_asm}+3")
                        self.emit(f"\tSTA {lhs_asm}+3")
                        return
                except KeyError:
                    pass

            if isinstance(rhs, BinaryExpr):
                asm: str = sym_lhs.asm_name()
                # Pointers are always 16-bit even if base type is BYTE
                is_word: bool = lhs_t.sem_type.base == "WORD" or lhs_t.sem_type.is_pointer

                def is_self(opnd) -> bool:
                    """Return whether self.
                    Internal helper used during code generation.
                    """
                    return isinstance(opnd, Identifier) and opnd.name == lhs.name

                # var = var + e, var = e + var, var = var - e
                if rhs.op in (BinOp.ADD, BinOp.SUB):
                    other: Expr | None = (rhs.right if is_self(rhs.left) else
                                          rhs.left if rhs.op == BinOp.ADD and is_self(rhs.right) else None)
                    if other is not None and self._gen_step_assign(sym_lhs, cast(SemType, lhs_t.sem_type), other, rhs.op == BinOp.SUB):
                        return

                # BYTE var = var << 1, var * 2, var >> 1, var / 2: a single instruction
                shift: BinaryExpr = self._power_of_two_as_shift(rhs)
                if (shift.op in (BinOp.LSHIFT, BinOp.RSHIFT) and is_self(shift.left) and self._try_eval_const(shift.right) == 1
                        and lhs_t.sem_type.width == 1 and not is_word and not sym_lhs.is_port):
                    self.emit(f"\t{'ASL' if shift.op == BinOp.LSHIFT else 'LSR'} {asm}")
                    return

                # var = var & expr / var = var | expr / var = var ^ expr (bitwise in-place)
                if rhs.op in {BinOp.BAND, BinOp.BOR, BinOp.BXOR} and not sym_lhs.is_port:
                    # All three ops are commutative: normalise so lhs-side is `self`
                    if is_self(rhs.left):
                        bit_rhs: Expr = rhs.right
                    elif is_self(rhs.right):
                        bit_rhs = rhs.left
                    else:
                        bit_rhs = None  # type: ignore[assignment]

                    if bit_rhs is not None:
                        op_mnem: str = ("AND" if rhs.op == BinOp.BAND
                                        else ("ORA" if rhs.op == BinOp.BOR else "EOR"))
                        # Identity bytes: AND #$FF, OR #$00, EOR #$00 leave the byte unchanged
                        identity: int = (0xFF if rhs.op == BinOp.BAND else 0x00)
                        width = 4 if lhs_t.sem_type.is_long else (2 if is_word else 1)

                        if isinstance(bit_rhs, IntLiteral):
                            val: int = bit_rhs.value
                            for _bi in range(width):
                                _bv: int = (val >> (_bi * 8)) & 0xFF
                                _addr: str = asm if _bi == 0 else f"{asm}+{_bi}"
                                if _bv == identity:
                                    continue  # AND #$FF / OR #$00 / EOR #$00 → no-op
                                if rhs.op == BinOp.BAND and _bv == 0x00:
                                    self._stz(_addr)  # AND #$00 clears the byte
                                else:
                                    self.emit(f"\tLDA {_addr}")
                                    self.emit(f"\t{op_mnem} #${_bv:02X}")
                                    self.emit(f"\tSTA {_addr}")
                            return

                        _rhs_acc = self._wide_operand_bytes(bit_rhs, width, allow_volatile=True)
                        _rhs_ops = _rhs_acc[0] if _rhs_acc is not None and _rhs_acc[1] is None else None
                        if _rhs_ops is not None:
                            # bytes beyond the width of a narrower operand are 0
                            for _bi, _op in enumerate(_rhs_ops[:width]):
                                _la: str = self._label_plus(asm, _bi)
                                if _op == "#$00" and rhs.op != BinOp.BAND:
                                    continue
                                if _op == "#$00":
                                    self._stz(_la)
                                    continue
                                self.emit(f"\tLDA {_la}")
                                self.emit(f"\t{op_mnem} {_op}")
                                self.emit(f"\tSTA {_la}")
                            return

                def _self_const_fold(expr: Expr) -> tuple[int, int] | None:
                    """Helper for self const fold.
                    Internal helper used during code generation.
                    """
                    if isinstance(expr, IntLiteral):
                        return (0, expr.value)
                    if isinstance(expr, Identifier):
                        if expr.name == lhs.name:
                            return (1, 0)
                        return None
                    if isinstance(expr, BinaryExpr) and expr.op in {BinOp.ADD, BinOp.SUB}:
                        left = _self_const_fold(expr.left)
                        right = _self_const_fold(expr.right)
                        if left is None or right is None:
                            return None
                        left_self, left_const = left
                        right_self, right_const = right
                        if expr.op == BinOp.ADD:
                            return (left_self + right_self, left_const + right_const)
                        return (left_self - right_self, left_const - right_const)
                    return None

                # Fold chains like var = var + c1 + c2 into a single immediate add/sub
                folded = _self_const_fold(rhs)
                if folded is not None:
                    self_count, const_val = folded
                    if self_count == 1 and const_val != 0:
                        total: int = const_val * lhs_t.sem_type.pointee_size
                        is_add = total >= 0


                        if is_word:
                            abs_total: int = (total if is_add else -total) & 0xFFFF
                            lo: int = abs_total & 0xFF
                            hi: int = (abs_total >> 8) & 0xFF
                            self.emit(f"\tLDA {asm}")
                            if is_add:
                                self.emit("\tCLC")
                                self.emit(f"\tADC #${lo:02X}")
                            else:
                                self.emit("\tSEC")
                                self.emit(f"\tSBC #${lo:02X}")
                            self.emit(f"\tSTA {asm}")

                            self.emit(f"\tLDA {asm}+1")
                            if is_add:
                                self.emit(f"\tADC #${hi:02X}")
                            else:
                                self.emit(f"\tSBC #${hi:02X}")
                            self.emit(f"\tSTA {asm}+1")
                            return
                        elif lhs_t.sem_type.base == "BYTE":
                            abs_total = (total if is_add else -total) & 0xFF
                            self.emit(f"\tLDA {asm}")
                            if is_add:
                                self.emit("\tCLC")
                                self.emit(f"\tADC #${abs_total:02X}")
                            else:
                                self.emit("\tSEC")
                                self.emit(f"\tSBC #${abs_total:02X}")
                            self.emit(f"\tSTA {asm}")
                            return

                # var = var +/- imm (general immediate, WORD or pointer)
                if is_word and rhs.op in {BinOp.ADD, BinOp.SUB}:
                    imm_op: IntLiteral | None = None
                    is_add: bool = rhs.op == BinOp.ADD
                    if is_self(rhs.left) and isinstance(rhs.right, IntLiteral):
                        imm_op = rhs.right
                    elif is_add and is_self(rhs.right) and isinstance(rhs.left, IntLiteral):
                        imm_op = rhs.left

                    if imm_op is not None:
                        imm_val: int = imm_op.value & 0xFFFF
                        # For pointer arithmetic, scale by element size
                        total: int = (imm_val * lhs_t.sem_type.pointee_size) & 0xFFFF
                        lo: int = total & 0xFF
                        hi: int = (total >> 8) & 0xFF

                        self.emit(f"\tLDA {asm}")
                        if is_add:
                            self.emit("\tCLC")
                            self.emit(f"\tADC #${lo:02X}")
                        else:
                            self.emit("\tSEC")
                            self.emit(f"\tSBC #${lo:02X}")
                        self.emit(f"\tSTA {asm}")

                        self.emit(f"\tLDA {asm}+1")
                        if is_add:
                            self.emit(f"\tADC #${hi:02X}")
                        else:
                            self.emit(f"\tSBC #${hi:02X}")
                        self.emit(f"\tSTA {asm}+1")
                        return

        # WORD/LONG copies and + - & | ^ of addressable operands: byte-wise, no MATH0 / ADD32
        if self._try_wide_assign(lhs, lhs_t, rhs):
            return

        if not isinstance(lhs, Identifier):
            self._gen_memory_store(lhs, lhs_t, rhs, rhs_t)
            return

        # RHS → A (BYTE), A/X (WORD / pointer) or MATH0 (LONG)
        self._gen_store_value(lhs_t, rhs, rhs_t)

        if isinstance(lhs, Identifier):

            sym: Symbol = self.current_symtab.lookup(lhs.name)
            asm: str = sym.asm_name()
            if sym.type.base == "BYTE" and not sym.type.is_pointer:
                self.emit(f"\tSTA {asm}")
            elif sym.type.is_long:
                # Expect result in MATH0
                self.emit(f"\tLDA MATH0")
                self.emit(f"\tSTA {asm}")
                self.emit(f"\tLDA MATH0+1")
                self.emit(f"\tSTA {asm}+1")
                self.emit(f"\tLDA MATH0+2")
                self.emit(f"\tSTA {asm}+2")
                self.emit(f"\tLDA MATH0+3")
                self.emit(f"\tSTA {asm}+3")
            else:
                self.emit(f"\tSTA {asm}")
                self.emit(f"\tSTX {asm}+1")
            return

        self._raise_error(f"Assignment target type not supported: {type(lhs).__name__}")

    # Generate a SWITCH: selector evaluated once and kept in A (BYTE), A/X (WORD) or in
    # memory / MATH0 (LONG); case values compared as immediates, grouped by their high bytes.
    def _gen_switch(self, stmt) -> None:
        """Case values are distinct constants (checked by sema), so the order of the
        comparisons is free.  Each match is "CMP #v / BNE skip / JMP case / skip:" —
        branch inversion turns it into "CMP #v / BEQ case" when the case is in range."""
        symtab = cast(SymbolTable, self.current_symtab)
        expr: Expr = fold_expr(subst_const(stmt.expr, symtab))
        sel_t: SemType = self.tc_check(expr).sem_type
        width: int = 2 if sel_t.is_pointer else sel_t.width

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
            if self._gen_jump_table(items, cast(str, miss or after)):
                return None
            shift: int = 0                  # A = low byte - shift after the ranges
            carry: bool = False             # set: behind the test of a range (BCS)
            tests: list[tuple[int, int, str]] = self._case_ranges(items)
            for n, (lo, count, lbl) in enumerate(tests):
                if lbl in movable and n == len(tests) - 1:     # (only with a miss, see the BYTE selector)
                    # CMP / BEQ case / JMP miss / case: becomes CMP / BNE miss (branch inversion)
                    if count > 1 and lo != shift:
                        if not carry:
                            self.emit("\tSEC")
                        self.emit(f"\tSBC #${lo - shift & 0xFF:02X}")
                    self.emit(f"\tCMP #${(count if count > 1 else lo - shift) & 0xFF:02X}")
                    self.emit(f"\t{'BCC' if count > 1 else 'BEQ'} {lbl}")
                    self.emit(f"\tJMP {miss}")
                    return lbl
                skip: str = self.new_label("switch_skip")
                if count == 1:
                    self.emit(f"\tCMP #${lo - shift & 0xFF:02X}")
                    self.emit(f"\tBNE {skip}")
                    carry = False
                else:
                    if lo != shift:
                        if not carry:
                            self.emit("\tSEC")
                        self.emit(f"\tSBC #${lo - shift & 0xFF:02X}")
                    self.emit(f"\tCMP #${count:02X}")
                    self.emit(f"\tBCS {skip}")
                    shift, carry = lo, True
                self.emit(f"\tJMP {lbl}")
                self.emit(f"{skip}:")
            if miss is not None:
                self.emit(f"\tJMP {miss}")
            return None

        nomatch: str = default_label if default_label is not None else end_label
        sel_ctx = ExprType(SemType("LONG" if width == 4 else ("WORD" if width == 2 else "BYTE"), False),
                          ExprKind.VALUE)
        # groups of case values with the same upper bytes (value >> 8)
        groups: dict[int, list[tuple[int, str]]] = {}
        for v, lbl in values:
            groups.setdefault(v >> 8, []).append((v & 0xFF, lbl))

        moved: str | None = None            # the case behind the chain
        if width == 1:
            # BYTE: selector in A
            self._gen_store_value(sel_ctx, expr, self.tc_check(expr))
            moved = _match_chain(values, nomatch, movable=self._movable_cases(stmt, case_labels))
        else:
            # LONG always, WORD when there is one group (no X load needed): compared where it is
            mem_ops = self._selector_in_place(expr, width) if width == 4 or len(groups) == 1 else None
            if width == 2 and mem_ops is None:
                # WORD / pointer: selector in A (low) / X (high); one CPX per distinct high byte
                self._gen_store_value(sel_ctx, expr, self.tc_check(expr))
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
                    self._gen_store_value(sel_ctx, expr, self.tc_check(expr))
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

        self.break_stack.append(end_label)
        order = sorted(zip(stmt.cases, case_labels), key=lambda c: c[1] != moved)    # (a stable sort)
        for case, lbl in order:
            self.emit(f"{lbl}:")
            for st in case.body:
                self.gen_stmt(st)
        self.emit(f"{end_label}:")
        self.break_stack.pop()

    # Operands of the bytes of a WORD / LONG selector of a SWITCH where it is (variable, element, constant), or None.
    def _selector_in_place(self, expr: Expr, width: int) -> list[str] | None:
        """The index register of an element is loaded here."""
        ops_spec = self._wide_operand_bytes(expr, width)
        if ops_spec is None:
            return None
        regs = self._setup_wide_indices([ops_spec[1]])
        return None if regs is None else [o.replace("{R}", regs[0]) for o in ops_spec[0]]

    _BRANCH_NEGATED: dict[str, str] = {"BEQ": "BNE", "BNE": "BEQ", "BCC": "BCS", "BCS": "BCC",
                                       "BMI": "BPL", "BPL": "BMI", "BVS": "BVC", "BVC": "BVS"}

    # A conditional branch to a label whose distance is not known: Bxx → B~xx near / JMP label / near:.
    def _emit_far_branch(self, branch: str, label: str) -> None:
        """Branch inversion makes it one branch again when the label is near."""
        near: str = self.new_label("near")
        self.emit(f"\t{self._BRANCH_NEGATED[branch]} {near}")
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
        for lo, lbl in sorted(((lo & 0xFF, lbl) for lo, lbl in items)):
            if runs and runs[-1][2] == lbl and runs[-1][0] + runs[-1][1] == lo:
                runs[-1][1] += 1
            else:
                runs.append([lo, 1, lbl])
        ranges = [tuple(r) for r in runs if r[1] >= self._RANGE_MIN]
        covered = {lo + k for lo, n, _ in ranges for k in range(n)}
        return ranges + [(lo & 0xFF, 1, lbl) for lo, lbl in items if lo & 0xFF not in covered]   # type: ignore[return-value]

    # values of a SWITCH from which a jump table is faster on average (a chain: 2 cycles per value), bytes of its code
    _TABLE_MIN = {True: 8, False: 14}
    _TABLE_CODE = {True: 15, False: 25}

    # Jump to the case of the low byte in A through a table, when the values are close enough; else False.
    def _gen_jump_table(self, items: list[tuple[int, str]], miss: str) -> bool:
        """items: (low byte, label of the case).  The table (2 bytes per value from the lowest to the highest)
        and its code are not longer than the shortest chain (CMP / BEQ: 4 bytes per value); it takes about 18 cycles
        on the 65C02 (JMP (table,X)), 31 on the 6502 (through TMP0), a chain 4 per value tested before: 8 values
        on the 65C02, 14 on the 6502."""
        lows: list[int] = [lo & 0xFF for lo, _ in items]
        if len(lows) < self._TABLE_MIN[self.is_65c02]:
            return False
        first, span = min(lows), max(lows) - min(lows) + 1
        if span > 128 or 2 * span + self._TABLE_CODE[self.is_65c02] > 4 * len(lows) + 3:
            return False
        targets: dict[int, str] = {lo & 0xFF: lbl for lo, lbl in items}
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

    def gen_proc(self, proc: AnalyzedProc) -> None:
        """Generate assembly for a procedure body.
        Emits prologue, body, and epilogue code.
        """
        self.writes.enter(proc)
        # switch to local symbol table + typechecker
        prev_symtab: SymbolTable = self.current_symtab
        prev_tc_symtab: Any | None = getattr(self.tc, "symtab", None)
        self.current_symtab = cast(SymbolTable, proc.symtab)
        self.tc.symtab = proc.symtab

        # Emit procedure source comment
        pinfo = self.proc_src.get(proc.ast.name)
        if pinfo:
            if len(pinfo) == 3:
                fname, line, text = pinfo
            else:
                fname, line, _col, text = pinfo
            self.emit(f"\n; {fname} {line}: {text}")
        self.emit("; -- Procedure " + proc.ast.name + " --")
        self.emit(f"{self.asm_symbol_name(proc.ast.name)}:")

        # Emit parameter name equates for inline assembly references
        proc_specs: list[tuple[str, int, object, SemType]] | None = self.proc_param_specs.get(proc.ast.name)
        if proc_specs:
            self._emit_param_name_equates(proc.ast.name, proc_specs)

        # Store register-passed arguments into param globals (if any)
        if proc_specs:
            self._emit_param_reg_stores(proc.ast.name, proc_specs)

        # Embed local variable equates for inline assembly references (excluding parameters)
        param_names = {pname for pname, _, _, _ in proc_specs} if proc_specs else set()
        local_tbl = getattr(proc.symtab, "local", None)
        all_locals = list(local_tbl) if local_tbl else proc.locals
        for sym in all_locals:
            self._emit_local_name_equate(proc.ast.name, sym, param_names)

        start: int = len(self.code)
        body: list = proc.ast.body
        handler: bool = proc.ast.interrupt and not proc.ast.pure_asm
        if handler:
            self._interrupt_exit = self.new_label("IRQ_EXIT")
            if body and isinstance(body[-1], ReturnStmt) and body[-1].expr is None:
                body = body[:-1]

        # init locals
        for sym in proc.locals:
            self.gen_init(cast(Symbol, sym))

        # Pure-asm proc: emit body verbatim after equates, no RTS
        if getattr(proc.ast, 'pure_asm', False):
            self._emit_pure_asm_body(proc.ast.asm_body)
        else:
            # body (dead-store pre-pass removes consecutive overwrites of same scalar)
            for stmt in self._elim_dead_stores(body):
                self.gen_stmt(stmt)

            if handler:
                self._end_interrupt_handler(start)
            elif not (body and isinstance(body[-1], ReturnStmt)):
                self.emit("\tRTS")

        # restore
        self.current_symtab = prev_symtab
        if prev_tc_symtab is not None:
            self.tc.symtab = prev_tc_symtab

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

    # Arguments with the data of their parameters (default values are already filled in).
    def _resolve_call_args(self, args: list[Expr | None], specs: list[tuple[str, int, object, SemType]]) -> list[tuple[int, str, int, SemType, Expr]]:
        """Resolve call args.
        Internal helper used during code generation.
        """
        resolved: list[tuple[int, str, int, SemType, Expr]] = []
        for i, spec in enumerate(specs):
            pname, width, _default, sem_type = spec
            arg: Expr | None = args[i] if i < len(args) else None
            if arg is None:
                continue

            # Substitute consts and fold before codegen
            if isinstance(arg, StructLiteral) and sem_type.is_struct and not sem_type.is_pointer:
                resolved.append((i, pname, width, sem_type, cast(Expr, arg)))
                continue

            arg = subst_const(cast(Expr, arg), cast(SymbolTable, self.current_symtab))
            arg = fold_expr(arg)
            self.tc_check(arg)
            resolved.append((i, pname, width, sem_type, cast(Expr, arg)))
        return resolved

    def _emit_pure_asm_body(self, asm_body: str) -> None:
        """Emit a raw assembly body verbatim, indenting instructions and leaving labels flush."""
        self.emit("; ASM_BLOCK_BEGIN")
        for asm_line in asm_body.splitlines():
            sl = asm_line.strip()
            if not sl:
                self.emit("")
            elif sl.endswith(":") or (sl.split() and ":" in sl.split()[0]):
                self.emit(sl)
            else:
                self.emit(f"\t{sl}")
        self.emit("; ASM_BLOCK_END")
        self.emit(f'\t.segment "{self.seg_code}"')

    def _emit_param_name_equates(self, callee_name: str, specs: list[tuple[str, int, object, SemType]]) -> None:
        """Emit equate declarations for parameter names to their actual storage locations.
        This allows inline assembly blocks to reference parameters by name even when
        they are assigned to shared slots. Only emits when location differs from standard names."""
        for pname, width, _default, _sem_type in specs:
            sym = self.current_symtab.lookup(pname)
            if sym.shared_slot:
                param_label = sym.asm_name()
                self.emit_equate(param_label, sym.shared_slot)

    def _emit_local_name_equate(self, proc_name: str, sym: Symbol, param_names: set[str] | None = None) -> None:
        """Emit equate declaration for a local variable name to its actual storage location.
        This allows inline assembly blocks to reference locals by name even when
        they are assigned to shared slots. Only emits for locals with actual shared slots."""
        # Only emit for locals that have shared slots assigned (different from their normal name)
        if sym.proc_name and sym.name not in (param_names or set()) and sym.shared_slot and not self._is_unplaced_pointer(sym):
            local_label = sym.asm_name()
            self.emit_equate(local_label, sym.shared_slot)

    def _emit_param_reg_stores(self, callee_name: str, specs: list[tuple[str, int, object, SemType]]) -> None:
        """Emit param reg stores.
        Internal helper used during code generation.
        """
        if not specs:
            return
        pname0, width0, _default0, sem0 = specs[0]
        if sem0.is_struct and not sem0.is_pointer:
            return
        sym0 = self.current_symtab.lookup(pname0)
        asm0 = sym0.asm_name()
        if width0 == 2:
            self.emit(f"\tSTA {asm0}")
            self.emit(f"\tSTX {asm0}+1")
            if len(specs) > 1 and specs[1][1] == 1 and not specs[1][3].is_struct:
                pname1 = specs[1][0]
                sym1 = self.current_symtab.lookup(pname1)
                asm1 = sym1.asm_name()
                self.emit(f"\tSTY {asm1}")
            return
        if width0 == 1:
            self.emit(f"\tSTA {asm0}")
            if len(specs) > 1 and specs[1][1] == 1 and not specs[1][3].is_struct:
                pname1 = specs[1][0]
                sym1 = self.current_symtab.lookup(pname1)
                asm1 = sym1.asm_name()
                self.emit(f"\tSTX {asm1}")
                if len(specs) > 2 and specs[2][1] == 1 and not specs[2][3].is_struct:
                    pname2 = specs[2][0]
                    sym2 = self.current_symtab.lookup(pname2)
                    asm2 = sym2.asm_name()
                    self.emit(f"\tSTY {asm2}")

    # Code that loads a simple argument into its register(s) touching nothing else, or None.
    def _reg_arg_simple_load(self, arg: Expr, reg: str) -> list[str] | None:
        """reg is "A", "X", "Y" (BYTE parameter) or "AX" (WORD/pointer parameter).
        Simple = constant, non-volatile scalar variable, or @variable (AX only)."""
        c: int | None = self._try_eval_const(arg)
        if c is None:
            c = self._try_eval_const(arg)
        if c is not None:
            if reg == "AX":
                return [f"\tLDA #${c & 0xFF:02X}", f"\tLDX #${(c >> 8) & 0xFF:02X}"]
            return [f"\tLD{reg} #${c & 0xFF:02X}"]
        if isinstance(arg, Identifier):
            try:
                sym: Symbol = self.current_symtab.lookup(arg.name)
            except KeyError:
                return None
            if (sym.is_array or sym.is_const or sym.is_port or sym.is_volatile
                    or sym.type.is_struct or sym.address is not None):
                return None
            asm: str = sym.asm_name()
            width: int = 2 if sym.type.is_pointer else sym.type.width
            if reg == "AX":
                if width == 1:
                    return ["\tLDA " + asm, "\tLDX #$00"]
                if width == 2:
                    return ["\tLDA " + asm, f"\tLDX {asm}+1"]
                return None
            if width == 1:
                return [f"\tLD{reg} {asm}"]
            return None
        if (reg == "AX" and isinstance(arg, UnaryExpr) and arg.op == UnOp.ADDROF
                and isinstance(arg.expr, Identifier)):
            try:
                asym: Symbol = self.current_symtab.lookup(arg.expr.name)
            except KeyError:
                return None
            if asym.is_const or asym.is_port:
                return None
            asm2: str = asym.asm_name()
            return [f"\tLDA #<{asm2}", f"\tLDX #>{asm2}"]
        return None

    # Evaluate an argument for a parameter of type param: BYTE → A, WORD/pointer → A/X,
    # LONG → MATH0.  Same evaluation as the RHS of an assignment to such a variable.
    def _gen_arg_value(self, arg: Expr, param: SemType) -> None:
        """Promotion / narrowing rules are those of _gen_store_value (one code path)."""
        arg = fold_expr(subst_const(arg, cast(SymbolTable, self.current_symtab)))
        self._gen_store_value(ExprType(param, ExprKind.VALUE), arg, self.tc_check(arg))

    # Evaluate a register argument: BYTE → A, WORD/pointer → A/X.
    def _gen_reg_arg_value(self, arg: Expr, param: SemType) -> None:
        """Register parameters use the shared argument evaluation."""
        self._gen_arg_value(arg, param)

    def _emit_call_args(self, callee_name: str, args: list[Expr | None], specs: list[tuple[str, int, object, SemType]]) -> None:
        """Emit call args.
        Internal helper used during code generation.
        """
        resolved = self._resolve_call_args(args, specs)
        if not resolved:
            return

        indices = {i for i, _, _, _, _ in resolved}
        struct_indices = {i for i, _, _, sem, _ in resolved if sem.is_struct and not sem.is_pointer}
        reg_indices = indices - struct_indices
        last_index = max(indices) if indices else -1

        reg_case: str | None = None
        reg_a_index: int | None = None
        reg_x_index: int | None = None
        reg_y_index: int | None = None
        if specs:
            width0 = specs[0][1]
            sem0 = specs[0][3]
            if not (sem0.is_struct and not sem0.is_pointer) and width0 == 2 and 0 in reg_indices:
                reg_case = "word0"
                reg_a_index = 0
                reg_x_index = 0
                if len(specs) > 1 and specs[1][1] == 1 and 1 in reg_indices and not specs[1][3].is_struct:
                    reg_case = "word0_byte1"
                    reg_y_index = 1
            elif not (sem0.is_struct and not sem0.is_pointer) and width0 == 1 and 0 in reg_indices:
                reg_case = "byte0"
                reg_a_index = 0
                if len(specs) > 1 and specs[1][1] == 1 and 1 in reg_indices and not specs[1][3].is_struct:
                    reg_case = "two_bytes"
                    reg_x_index = 1
                    if len(specs) > 2 and specs[2][1] == 1 and 2 in reg_indices and not specs[2][3].is_struct:
                        reg_case = "three_bytes"
                        reg_y_index = 2

            # The only argument goes to a register
            if reg_case in ("word0", "byte0") and reg_indices == {0} and len(resolved) == 1:
                _, _, _, sem, arg = resolved[0]
                self._gen_reg_arg_value(arg, sem)
                return

        restore_ops: list[str] = []

        # -- Deferred-store detection --
        # When a later argument expression contains a function call, the callee's
        # parameter slots (shared via __LVSLOT) may collide with this callee's
        # parameter slots.  If memory param i (i < j) was already stored to its
        # slot, the nested call in arg j can clobber it.  Detect this and defer
        # the stores: evaluate arg, push result to 6502 hardware stack, then pop
        # and store to parameter slots after ALL arguments have been evaluated.
        needs_defer: set[int] = set()
        deferred_stores: list[tuple[str, int]] = []   # (asm_name, width) on 6502 stack
        late: list[Callable[[], None]] = []           # stores of values that nothing can change

        args_by_index: dict[int, Expr] = {i: a for i, _, _, _, a in resolved}
        has_call_at: set[int] = set()
        for idx, _, _, _, arg_expr in resolved:
            if self._expr_has_calls(arg_expr):
                has_call_at.add(idx)
        if has_call_at:
            for idx, _, _w, sem, _ in resolved:
                # Skip register-passed args (already use hardware stack)
                if idx == reg_a_index or idx == reg_x_index or idx == reg_y_index:
                    continue
                # Memory param needs deferral if any LATER arg contains a call; the place of a struct is not shared
                # with other routines, only a call of the same one overwrites it
                is_struct: bool = sem.is_struct and not sem.is_pointer
                if any(c > idx and (not is_struct or self._may_run(args_by_index[c], callee_name.upper())) for c in has_call_at):
                    needs_defer.add(idx)

        # A routine that calls itself writes its own parameters while other arguments can still read them.  Those that
        # are read later wait on the stack.
        own_call: bool = callee_name.upper() == self.writes.routine
        read_by: dict[int, set[int]] = {            # parameter that gets a new value → other arguments that read it
            i: {j for j, other in args_by_index.items() if j != i and pname.upper() in self._names_in(other)}
            for i, pname, _, _, arg in resolved if own_call and i not in (reg_a_index, reg_x_index, reg_y_index)
            and not (isinstance(arg, Identifier) and arg.name == pname)}
        needs_defer |= {i for i, readers in read_by.items() if any(j > i for j in readers)}

        # -- Register arguments (A, X, Y; a WORD first parameter uses A/X) --
        # A "simple" value (constant, scalar variable, @variable) is loaded straight into
        # its register at the very end — unless a later argument contains a call, which
        # in source order is evaluated after it (it could change the variable).
        # Other register values are evaluated in argument order; the last one stays in
        # its register when nothing else is emitted after it, the others are parked on
        # the hardware stack and pulled back (A last, so 6502 PLA/TAX cannot clobber it).
        reg_of: dict[int, str] = {}
        if reg_case in ("word0", "word0_byte1"):
            reg_of[0] = "AX"
        if reg_case == "word0_byte1":
            reg_of[1] = "Y"
        if reg_case in ("byte0", "two_bytes", "three_bytes"):
            reg_of[0] = "A"
        if reg_case in ("two_bytes", "three_bytes"):
            reg_of[1] = "X"
        if reg_case == "three_bytes":
            reg_of[2] = "Y"
        arg_at: dict[int, Expr] = args_by_index
        deferred_regs: set[int] = {
            i for i, reg in reg_of.items()
            if i in arg_at and self._reg_arg_simple_load(arg_at[i], reg) is not None
            and (self._try_eval_const(arg_at[i]) is not None or not any(c > i for c in has_call_at))
            and not any(i in readers for readers in read_by.values())
        }
        evaluated_regs: list[int] = [i for i in sorted(reg_of) if i in arg_at and i not in deferred_regs]
        mem_param_indices: set[int] = indices - set(reg_of)
        last_eval: int | None = evaluated_regs[-1] if evaluated_regs else None
        keep_last_in_reg: bool = (last_eval is not None and not needs_defer
                                  and not any(j > last_eval for j in mem_param_indices))

        # only register parameters, computed values without side effects: X / Y first, A last (no stack)
        if (not mem_param_indices and len(evaluated_regs) > 1 and reg_of[evaluated_regs[0]] == "A"
                and all(self._order_free(arg_at[i]) for i in evaluated_regs)
                and self._gen_reg_args_a_last(evaluated_regs, reg_of, arg_at, {i: s for i, _, _, s, _ in resolved})):
            for i in sorted(deferred_regs):
                for line in self._reg_arg_simple_load(arg_at[i], reg_of[i]) or []:
                    self.emit(line)
            return

        for index, pname, width, sem_type, arg in resolved:
            asm: str = f"_{callee_name}${pname}"

            if sem_type.is_struct and not sem_type.is_pointer:
                struct_info = sem_type.struct_info
                if struct_info is None:
                    self._raise_error(f"Cannot determine size of struct parameter '{pname}'")
                struct_size = struct_info.size
                if struct_size <= 0:
                    self._raise_error(f"Cannot determine size of struct parameter '{pname}'")
                if struct_size > 255:
                    self._raise_error(f"Struct parameter '{pname}' is too large ({struct_size} bytes)")

                if isinstance(arg, StructLiteral):
                    slots: list[Slot] = self._literal_slots(arg, struct_info)
                    if index not in needs_defer:
                        self._emit_init_slots(asm, slots, lambda value: self._may_run(value, callee_name.upper())
                                              or own_call and pname.upper() in self._names_in(value))
                        continue
                    values: list[Slot] = [slot for slot in slots if self._linker_constant(slot[2]) is None]
                    self._push_slots(values)
                    deferred_stores += [(self._label_plus(asm, offset), t.width) for offset, t, _expr in values]
                    late.append(lambda to=asm, all_slots=slots: self._store_slots(to, all_slots, True))
                elif index not in needs_defer:
                    self._gen_struct_copy(asm, arg, struct_info)
                elif not own_call and all(self._can_read_late(arg, args_by_index[c]) for c in has_call_at if c > index):
                    late.append(lambda to=asm, value=arg, info=struct_info: self._gen_struct_copy(to, value, info))
                else:
                    self._push_struct(arg, struct_size)
                    deferred_stores.append((asm, struct_size))
                continue

            if index in reg_of:
                reg: str = reg_of[index]
                if index in deferred_regs:
                    continue
                self._gen_reg_arg_value(arg, sem_type)
                if keep_last_in_reg and index == last_eval:
                    if reg in ("X", "Y"):
                        self.emit(f"\tTA{reg}")
                    continue  # A / A-X already hold the value
                self.emit("\tPHA")
                if reg == "AX":
                    if self.is_65c02:
                        self.emit("\tPHX")
                    else:
                        self.emit("\tTXA")
                        self.emit("\tPHA")
                restore_ops.append(reg)
                continue
            # -- Deferred store: a later arg has a call that may clobber this slot --
            if index in needs_defer:
                if self._linker_constant(arg) is not None:
                    late.append(lambda to=asm, t=sem_type, value=arg: self._emit_init_value(to, t, value))
                    continue
                self._gen_arg_value(arg, sem_type)
                self._push_value(width)
                deferred_stores.append((asm, width))
                continue

            if width == 1:
                if isinstance(arg, IntLiteral):
                    self.emit(f"\tLDA #${arg.value & 0xFF:02X}")
                    self.emit(f"\tSTA {asm}")
                    continue
                if isinstance(arg, Identifier):
                    arg_sym: Symbol = self.current_symtab.lookup(arg.name)
                    if arg_sym.type.base == "BYTE" and not arg_sym.type.is_pointer and not arg_sym.is_array:
                        self.emit(f"\tLDA {arg_sym.asm_name()}")
                        self.emit(f"\tSTA {asm}")
                        continue
                self._gen_arg_value(arg, sem_type)
                self.emit(f"\tSTA {asm}")
                continue

            # WORD/LONG parameter from an addressable value: copy the bytes directly
            if width in (2, 4) and self._emit_wide_store(
                    ([self._label_plus(asm, k) for k in range(width)], None), arg, width):
                continue

            if width == 4:
                # LONG parameter: IntLiteral fast path avoids MATH0 round-trip.
                if isinstance(arg, IntLiteral):
                    self._emit_const_bytes_to_addr(asm, arg.value, 4)
                    continue
                # + - & | ^ and shifts of addressable values: byte after byte into the parameter
                if self._try_wide_assign(BytePlace(tuple(self._label_plus(asm, k) for k in range(4))),
                                         ExprType(sem_type, ExprKind.VALUE), arg):
                    continue
                # Non-constant: LONG value in MATH0 (shared argument evaluation)
                self._gen_arg_value(arg, sem_type)
                for _k in range(4):
                    self.emit(f"\tLDA MATH0{'' if _k == 0 else f'+{_k}'}")
                    self.emit(f"\tSTA {self._label_plus(asm, _k)}")
                continue

            # WORD / pointer parameter (width == 2)
            # IntLiteral fast path: use grouped LDA/STA (no LDX/STX) for peephole
            # optimizability — OPT-3 can then eliminate redundant LDA across adjacent stores.
            if isinstance(arg, IntLiteral):
                self._emit_const_bytes_to_addr(asm, arg.value, 2)
                continue

            self._gen_arg_value(arg, sem_type)
            self.emit(f"\tSTA {asm}")
            self.emit(f"\tSTX {asm}+1")

        # -- Pop deferred stores from 6502 stack (reverse order) --
        # These were pushed during the main loop above to protect their values
        # from being clobbered by nested function calls in later arguments.
        while deferred_stores:
            self._pop_to_label(*deferred_stores.pop())
        for store in late:
            store()

        # Pull parked register values (reverse order; A-carrying entries come last).
        while restore_ops:
            reg_r: str = restore_ops.pop()
            if reg_r in ("X", "Y", "AX"):
                target: str = "X" if reg_r == "AX" else reg_r
                if self.is_65c02:
                    self.emit(f"\tPL{target}")
                else:
                    self.emit("\tPLA")
                    self.emit(f"\tTA{target}")
            if reg_r in ("A", "AX"):
                self.emit("\tPLA")
        # Load the simple register values directly (each touches only its own register).
        for i in sorted(deferred_regs):
            for line in self._reg_arg_simple_load(arg_at[i], reg_of[i]) or []:
                self.emit(line)

    # True when the value does not depend on the order of evaluation and has no side effects.
    def _order_free(self, expr: Expr) -> bool:
        """Constants and ordinary scalar variables (not volatile, no port, no fixed address) with operators."""
        if self._try_eval_const(expr) is not None:
            return True
        if isinstance(expr, Identifier):
            try:
                sym: Symbol = self.current_symtab.lookup(expr.name)
            except (KeyError, SemanticError):
                return False
            return not (sym.is_volatile or sym.is_port or sym.address is not None or sym.is_array or sym.type.is_struct)
        if isinstance(expr, BinaryExpr):
            return self._order_free(expr.left) and self._order_free(expr.right)
        if isinstance(expr, UnaryExpr) and expr.op != UnOp.ADDROF:
            return self._order_free(expr.expr)
        return False

    _WRITES_REG: dict[str, tuple[str, ...]] = {"X": ("LDX", "TAX", "INX", "DEX", "PLX", "TSX", "JSR"),
                                               "Y": ("LDY", "TAY", "INY", "DEY", "PLY", "JSR")}

    # Register arguments computed X / Y first and A last; False (nothing emitted) when a value needs a filled register.
    def _gen_reg_args_a_last(self, order: list[int], reg_of: dict[int, str], arg_at: dict[int, Expr],
                             sem_of: dict[int, SemType]) -> bool:
        """Instead of PHA / … / PLA around the later arguments.  The code of every value is checked for
        instructions that change a register filled before it."""
        mark, label_id = len(self.code), self.label_id
        filled: list[str] = []
        for i in order[1:] + order[:1]:
            start: int = len(self.code)
            self._gen_reg_arg_value(arg_at[i], sem_of[i])
            ops = {line.split()[0].upper() for line in self.code[start:] if line.strip() and not line.strip().startswith(';')
                   and not line.rstrip().endswith(':')}
            if any(op in self._WRITES_REG[r] for r in filled for op in ops):
                del self.code[mark:]
                self.label_id = label_id
                return False
            if reg_of[i] in ("X", "Y"):
                self.emit(f"\tTA{reg_of[i]}")
                filled.append(reg_of[i])
        return True

    # Values of a struct literal in memory order.
    def _literal_slots(self, literal: StructLiteral, struct_info: StructInfo) -> list[Slot]:
        """Like the initial values of a struct variable."""
        t = SemType(struct_info.name, False, is_struct=True, struct_info=struct_info)
        return init_slots(literal.initializer, t, [], self.struct_registry)

    # target = { … }
    def _gen_literal_assign(self, target: Expr, literal: StructLiteral, struct_info: StructInfo) -> None:
        """The values can be read from the target: p = {p.y, p.x}."""
        slots: list[Slot] = self._literal_slots(literal, struct_info)
        place: str | None = self._block_place(target)
        if place is not None and place[0] != "(":
            self._emit_init_slots(place, slots, lambda value: self._value_needs(value, target))
            return
        size: int = struct_info.size
        values: list[Slot] = [slot for slot in slots if self._linker_constant(slot[2]) is None]
        if not values and size > 4:
            self._gen_struct_copy(target, self._data_label(self._slots_image(slots, size), "BYTE"), struct_info)
            return
        self._push_slots(values)
        store: Callable[[int], None] = self._gen_struct_store(target, size)
        for offset, t, _expr in reversed(values):
            self._pop_bytes(t.width, lambda k, at=offset: store(at + k))
        for offset, t, expr in slots:
            if (offset, t, expr) not in values:
                for k, byte in enumerate(self._data_bytes(self._init_scalar(expr, t), t.width)):
                    self.emit(f"\tLDA #{byte if isinstance(byte, str) else f'${byte:02X}'}")
                    store(offset + k)

    # True when the value of a literal has to be evaluated before anything is stored in the target.
    def _value_needs(self, value: Expr, target: Expr) -> bool:
        """It reads the variable, directly or through a pointer, or calls a routine that uses it."""
        root: Expr = target
        while isinstance(root, (SubscriptExpr, FieldAccess)):
            root = root.array if isinstance(root, SubscriptExpr) else root.object
        if not isinstance(root, Identifier):
            return True
        name: str = root.name.upper().lstrip(":")
        if name in self._names_in(value):
            return True
        if self._order_free(value):
            return False
        sym: Symbol = self.current_symtab.lookup(root.name)
        # (a local variable that nobody has the address of is out of reach for calls and pointers)
        return (not sym.proc_name or sym.is_static or sym.is_array or sym.address is not None or name in self.writes.taken_locals
                or any(f.array_sizes for f in cast(StructInfo, sym.type.struct_info).fields))

    # Address of a struct → the function that stores A in byte k of it.
    def _gen_struct_store(self, target: Expr, size: int) -> Callable[[int], None]:
        """X or Y with the index of a small array, else a pointer."""
        small = self._struct_bytes(target, size)
        regs = self._setup_wide_indices([small[1]]) if small is not None and small[1] is not None else None
        if small is not None and regs is not None:
            return lambda k: self.emit(f"\tSTA {small[0][k].replace('{R}', regs[0])}")
        _mode, name, off = self._gen_location(target, size, address=True)

        def store(k: int) -> None:
            """A is kept."""
            self.emit(f"\tLDY #${off + k:02X}")
            self.emit(f"\tSTA ({name}),Y")

        return store

    def gen_stmt(self, stmt):
        """Generate assembly for a statement node.
        Dispatches to statement-specific emitters.
        """
        # Emit source comment for this statement
        self.emit_src_comment_for_stmt(stmt)

        if isinstance(stmt, AsmBlock):
            self.emit("; ASM_BLOCK_BEGIN")
            self._in_asm_block = True  # user code is emitted verbatim (no operand rewriting)
            for line in stmt.text.splitlines():
                stripped = line.strip()
                if not stripped:
                    self.emit("")
                elif stripped.endswith(":") or ":" in stripped.split()[0]:
                    # Label line (label: or label: instruction) — no leading tab
                    self.emit(stripped)
                else:
                    # Instruction — add tab indentation
                    self.emit(f"\t{stripped}")
            self._in_asm_block = False
            self.emit("; ASM_BLOCK_END")            
            self.emit(f'\t.segment "{self.seg_code}"')
            return

        # Compile-time diagnostic directives: .error/.warning/.info
        from ast_nodes import ErrorDirective, WarningDirective, InfoDirective
        if isinstance(stmt, ErrorDirective):
            # Raise an error at the statement location
            self._raise_error(stmt.message)
        if isinstance(stmt, (WarningDirective, InfoDirective)) and self._on_trial:
            return
        if isinstance(stmt, WarningDirective):
            from errors import print_error
            if self.current_stmt_info:
                fname, line, col, _ = self.current_stmt_info
                line = self._map_clean_line_to_orig(fname, line) or line
            else:
                fname, line, col = None, 1, 1
            orig_lines = self._get_source_lines_for_file(fname)
            src = "\n".join(orig_lines) if orig_lines else ("\n".join(self.source_lines) if self.source_lines else "")
            print_error(src, line, col, stmt.message, filename=fname, severity='warning')
            return
        if isinstance(stmt, InfoDirective):
            from errors import print_error
            if self.current_stmt_info:
                fname, line, col, _ = self.current_stmt_info
                line = self._map_clean_line_to_orig(fname, line) or line
            else:
                fname, line, col = None, 1, 1
            orig_lines = self._get_source_lines_for_file(fname)
            src = "\n".join(orig_lines) if orig_lines else ("\n".join(self.source_lines) if self.source_lines else "")
            print_error(src, line, col, stmt.message, filename=fname, severity='info')
            return

        if isinstance(stmt, CallStmt):
            # Built-in POKE(addr, value) — inline store to computed address
            if stmt.name.upper() == "POKE":
                if len(stmt.args) != 2 or stmt.args[0] is None or stmt.args[1] is None:
                    self._raise_error("POKE() expects exactly two arguments: POKE(address, value)")
                addr_expr = stmt.args[0]
                val_expr = stmt.args[1]
                # Apply const folding to both arguments
                addr_expr = fold_expr(subst_const(addr_expr, cast(SymbolTable, self.current_symtab)))
                val_expr = fold_expr(subst_const(val_expr, cast(SymbolTable, self.current_symtab)))
                _const_addr = self._try_eval_const(addr_expr)
                _const_val = self._try_eval_const(val_expr)

                if _const_addr is not None and _const_val is not None:
                    # Both constant: simple absolute store
                    addr = _const_addr & 0xFFFF
                    val = _const_val & 0xFF
                    self.emit(f"\tLDA #${val:02X}")
                    self.emit(f"\tSTA ${addr:04X}")
                elif _const_addr is not None:
                    # Constant address, variable value: evaluate value, store to abs addr
                    addr = _const_addr & 0xFFFF
                    self._gen_operand(val_expr, False)
                    self.emit(f"\tSTA ${addr:04X}")
                else:
                    self._gen_poke(addr_expr, val_expr)
                return

            # Pass arguments to callee parameters (simple ABI via memory)
            # Check both proc and func param specs — a func can be called as a statement
            specs: list[tuple[str, int, object, SemType]] | None = self.proc_param_specs.get(stmt.name) or self.func_param_specs.get(stmt.name)
            if specs is not None:
                self._emit_call_args(stmt.name, stmt.args, specs)
            self.emit(f"\tJSR {self.asm_symbol_name(stmt.name)}")
            return


        if isinstance(stmt, AssignStmt):
            self.gen_assign(stmt.lhs, stmt.rhs)
            return

        if isinstance(stmt, ReturnStmt):
            # Generate the return expression (if any - PROCs may have no return value)
            if stmt.expr is not None:
                if self.current_func_return_struct and self.current_func_return_buf:
                    struct_info = self.current_func_return_struct
                    if isinstance(stmt.expr, StructLiteral):
                        self._emit_init_slots(self.current_func_return_buf, self._literal_slots(stmt.expr, struct_info))
                    else:
                        self._gen_struct_copy(self.current_func_return_buf, stmt.expr, struct_info)
                    self.emit(f"\tLDA #<{self.current_func_return_buf}")
                    self.emit(f"\tLDX #>{self.current_func_return_buf}")
                else:
                    # Same evaluation as the RHS of an assignment to a variable of the return
                    # type: BYTE → A, WORD / pointer → A/X, LONG → MATH0 (promoted / narrowed).
                    _ret_t = ExprType(SemType(cast(str, self.current_func_return_type),
                                              self.current_func_return_is_pointer), ExprKind.VALUE)
                    _ret_expr: Expr = fold_expr(subst_const(stmt.expr, cast(SymbolTable, self.current_symtab)))
                    math0 = BytePlace(tuple(self._label_plus("MATH0", k) for k in range(4)))
                    if not (_ret_t.sem_type.is_long and self._try_wide_assign(math0, _ret_t, _ret_expr)):
                        self._gen_store_value(_ret_t, _ret_expr, self.tc_check(_ret_expr))
                    if _ret_t.sem_type.width == 1:
                        self._set_flags_from_a()

            self.emit(f"\tJMP {self._interrupt_exit}" if self._interrupt_exit else "\tRTS")
            return

        if isinstance(stmt, SwitchStmt):
            self._gen_switch(stmt)
            return
        
        if isinstance(stmt, IfStmt):
            cond: Expr = subst_const(stmt.cond, cast(SymbolTable, self.current_symtab))
            cond: Expr = fold_expr(cond)

            if isinstance(cond, IntLiteral):
                if const_is_true(cond):
                    for s in stmt.then_body:
                        self.gen_stmt(s)
                elif stmt.else_body:
                    for s in stmt.else_body:
                        self.gen_stmt(s)
                return

            lbl_else: str = self.new_label("else")
            lbl_end: str  = self.new_label("endif")
            lbl_then: str = self.new_label("then")

            # Jump code: relations, &&, || and ! branch directly (no 0/1 value)
            self._emit_cond_branch(cond, lbl_true=lbl_then, lbl_false=lbl_else)

            self.emit(f"{lbl_then}:")

            for s in stmt.then_body:
                self.gen_stmt(s)

            self.emit(f"\tJMP {lbl_end}")
            self.emit(f"{lbl_else}:")

            if stmt.else_body:
                for s in stmt.else_body:
                    self.gen_stmt(s)

            self.emit(f"{lbl_end}:")
            return

        if isinstance(stmt, WhileStmt):
            self.loops.gen_while(stmt)
            return

        if isinstance(stmt, RepeatUntilStmt):
            self.loops.gen_repeat(stmt)
            return

        if isinstance(stmt, BreakStmt):                 # (sema reports one outside of a loop or switch)
            end_label = self.break_stack[-1]
            self.emit(f"\tJMP {end_label}")
            return

        if isinstance(stmt, ContinueStmt):              # (sema reports one outside of a loop)
            start_label, _ = self.loop_stack[-1]
            self.emit(f"\tJMP {start_label}")
            return

        # (Duplicate IfStmt handler removed; handled earlier with const folding)
        
        if isinstance(stmt, ForStmt):
            self.loops.gen_for(stmt)
            return


        self._raise_error(f"Unhandled statement type: {type(stmt).__name__}")

    def gen_func(self, func: AnalyzedFunc) -> None:
        """Generate assembly for a function body.
        Emits prologue, body, and return handling.
        """
        self.writes.enter(func)
        prev_symtab: SymbolTable = self.current_symtab
        prev_tc_symtab: Any | None = getattr(self.tc, "symtab", None)
        prev_func_return_type: str | None = self.current_func_return_type
        prev_func_return_is_pointer: bool = self.current_func_return_is_pointer
        
        self.current_symtab = cast(SymbolTable, func.symtab)
        self.tc.symtab = func.symtab
        self.current_func_return_type = func.ret_type.base  # Set return type for this function
        self.current_func_return_is_pointer = func.ret_type.is_pointer
        ret_buf = self.func_return_buffers.get(func.ast.name)
        if ret_buf:
            self.current_func_return_buf, self.current_func_return_struct = ret_buf
        else:
            self.current_func_return_buf = None
            self.current_func_return_struct = None

        self.emit("; -- Function " + func.ast.name + " --")
        self.emit(f"{self.asm_symbol_name(func.ast.name)}:")

        # Emit parameter name equates for inline assembly references
        func_specs: list[tuple[str, int, object, SemType]] | None = self.func_param_specs.get(func.ast.name)
        if func_specs:
            self._emit_param_name_equates(func.ast.name, func_specs)

        # Store register-passed arguments into param globals (if any)
        if func_specs:
            self._emit_param_reg_stores(func.ast.name, func_specs)

        # Emit local variable equates for inline assembly references (excluding parameters)
        param_names = {pname for pname, _, _, _ in func_specs} if func_specs else set()
        local_tbl = getattr(func.symtab, "local", None)
        all_locals = list(local_tbl) if local_tbl else func.locals
        for sym in all_locals:
            self._emit_local_name_equate(func.ast.name, sym, param_names)

        # init locals
        for sym in func.locals:
            self.gen_init(cast(Symbol, sym))

        # Pure-asm func: emit body verbatim after equates, no return sequence
        if getattr(func.ast, 'pure_asm', False):
            self._emit_pure_asm_body(func.ast.asm_body)
        else:
            # body (dead-store pre-pass removes consecutive overwrites of same scalar)
            for stmt in self._elim_dead_stores(func.ast.body):
                self.gen_stmt(stmt)

            # fallback (if no RETURN was encountered — semantic error)
            if not (func.ast.body and isinstance(func.ast.body[-1], ReturnStmt)):
                self.emit("\tRTS")

        self.current_symtab = prev_symtab
        if prev_tc_symtab is not None:
            self.tc.symtab = prev_tc_symtab
        self.current_func_return_type = prev_func_return_type
        self.current_func_return_is_pointer = prev_func_return_is_pointer
        self.current_func_return_buf = None
        self.current_func_return_struct = None

    _REL_OPS: frozenset = frozenset({BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE})
    _REL_NEGATED: dict = {BinOp.EQ: BinOp.NE, BinOp.NE: BinOp.EQ, BinOp.LT: BinOp.GE,
                          BinOp.GE: BinOp.LT, BinOp.GT: BinOp.LE, BinOp.LE: BinOp.GT}
    # Relation with its operands swapped: a < b  ⇔  b > a
    _REL_SWAPPED: dict = {BinOp.EQ: BinOp.EQ, BinOp.NE: BinOp.NE, BinOp.LT: BinOp.GT,
                          BinOp.GT: BinOp.LT, BinOp.LE: BinOp.GE, BinOp.GE: BinOp.LE}

    # Branch on a condition as jump code (no 0/1 value for &&, ||, ! and relations).
    # The condition of a loop: two WORD variables are compared high bytes first (see _emit_direct_compare).
    def _emit_loop_test(self, cond: Expr, *, lbl_true: str, lbl_false: str) -> None:
        """A loop over WORD values mostly runs over more than one page: 9 cycles instead of 15 while the high
        bytes differ, 19 on the last page."""
        previous: bool = self._in_loop_test
        self._in_loop_test = True
        try:
            self._emit_cond_branch(cond, lbl_true=lbl_true, lbl_false=lbl_false)
        finally:
            self._in_loop_test = previous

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
                self._emit_truth_branch(cond.expr, lbl_true=lbl_true, lbl_false=lbl_false, when_zero=True)
            return
        if isinstance(cond, BinaryExpr) and cond.op in self._REL_OPS:
            self._emit_relational_branch(cond, lbl_true=lbl_true, lbl_false=lbl_false)
            return
        self._emit_truth_branch(cond, lbl_true=lbl_true, lbl_false=lbl_false)

    _BYTE_MEM_OPS: dict = {BinOp.ADD: ("CLC", "ADC"), BinOp.SUB: ("SEC", "SBC"),
                           BinOp.BAND: (None, "AND"), BinOp.BOR: (None, "ORA"),
                           BinOp.BXOR: (None, "EOR")}

    # True when expr is computed as an 8-bit value in the current context (BYTE type, no
    # WORD/LONG/pointer target, no forced 16-bit evaluation).
    def _byte_expr_ctx_8bit(self, expr: Expr) -> bool:
        """Mirrors the result-width decision of _gen_binary for BYTE expressions."""
        if self.force_word_result:
            return False
        att = self.assign_target_type
        if att is not None and (att.is_pointer or att.base != "BYTE"):
            return False
        try:
            t: SemType = self.tc_check(expr).sem_type
        except SemanticError:
            return False
        return t.base == "BYTE" and not t.is_pointer and not t.is_struct

    # Memory/immediate operand of a BYTE value that needs no code (index setup aside), or None.
    def _byte_mem_operand(self, e: Expr, allow_volatile: bool = True) -> tuple[str, Expr | None] | None:
        """(operand, index_var): index_var (see _stepped_index) must be loaded into Y
        with _emit_index_to_reg before the operand is used.  Covers constants, BYTE
        scalars, low()/high() of a variable and BYTE elements of small arrays."""
        c: int | None = self._try_eval_const(e)
        if c is not None:
            return f"#${c & 0xFF:02X}", None
        if isinstance(e, Identifier):
            try:
                sym: Symbol = self.current_symtab.lookup(e.name)
            except KeyError:
                return None
            if sym.is_array or sym.is_const or sym.type.is_struct:
                return None
            if not allow_volatile and (sym.is_port or sym.is_volatile or sym.address is not None):
                return None
            if sym.type.base != "BYTE" or sym.type.is_pointer:
                return None
            return sym.asm_name(), None
        if (isinstance(e, CallExpr) and e.name.upper() in ("LOW", "HIGH") and len(e.args) == 1
                and isinstance(e.args[0], Identifier)):
            try:
                vsym: Symbol = self.current_symtab.lookup(e.args[0].name)
            except KeyError:
                return None
            if vsym.is_array or vsym.is_const or vsym.type.is_struct:
                return None
            if not allow_volatile and (vsym.is_port or vsym.is_volatile or vsym.address is not None):
                return None
            vw: int = 2 if vsym.type.is_pointer else vsym.type.width
            if e.name.upper() == "LOW":
                return vsym.asm_name(), None
            return (f"{vsym.asm_name()}+1" if vw >= 2 else "#$00"), None
        if isinstance(e, (SubscriptExpr, FieldAccess)):
            acc = self._small_element_access(e)
            if acc is None or acc[1] != 1:
                return None
            label, _w, off, var, scale, asym = acc
            if not allow_volatile and (asym.is_volatile or asym.address is not None):
                return None
            if var is None:
                return self._label_plus(label, off), None
            if self._stepped_index(var, scale) is not None:
                return f"{self._label_plus(label, off)},Y", var
        return None

    # 8-bit ADD/SUB/AND/ORA/EOR: other operand into A, then the memory operand (no temps).
    def _gen_byte_op_with_mem_operand(self, expr: BinaryExpr) -> bool:
        """Right operand addressable: left → A, OP right.  Commutative op with an
        addressable left operand: right → A, OP left — only when this cannot change the
        observable order (left is constant, or right contains no call; no PORT left)."""
        if not self._byte_expr_ctx_8bit(expr):
            return False
        try:
            lt: SemType = self.tc_check(expr.left).sem_type
            rt: SemType = self.tc_check(expr.right).sem_type
        except SemanticError:
            return False
        if any(t.base != "BYTE" or t.is_pointer or t.is_struct for t in (lt, rt)):
            return False
        carry_op, alu_op = self._BYTE_MEM_OPS[expr.op]
        other: Expr | None = None
        mem = self._byte_mem_operand(expr.right)
        if mem is not None:
            other = expr.left
        elif expr.op != BinOp.SUB:
            lmem = self._byte_mem_operand(expr.left, allow_volatile=False)
            if lmem is not None and (lmem[0].startswith("#") or not self._expr_has_calls(expr.right)):
                other, mem = expr.right, lmem
        if other is None or mem is None:
            return False
        # Same as _gen_binary: the 8-bit decision is taken here, sub-expressions are
        # generated without the outer assignment context (keeps pointer math 16-bit).
        self._gen_byte_value(other)
        operand, index_var = mem
        if index_var is not None:
            self._emit_index_to_reg(index_var, 1, "Y")   # A untouched
        if carry_op:
            self.emit(f"\t{carry_op}")
        self.emit(f"\t{alu_op} {operand}")
        return True

    # True when the expression being generated must leave its result in MATH0 (LONG target).
    def _long_target_ctx(self) -> bool:
        """LONG assignment / argument context (see _gen_store_value)."""
        att = self.assign_target_type
        return att is not None and att.is_long

    # Boolean value (0/1 in A; X cleared for 16-bit consumers) of a condition via jump code.
    def _gen_bool_value(self, cond: Expr) -> None:
        """cond(T, F)  T: LDA #1 / JMP E  F: LDA #0  E:  — Z reflects the result unless
        X must be cleared for a 16-bit consumer.  LONG context: zero-extended into MATH0.
        When the carry alone decides, it is shifted into A: LDA #0 / ROL A [/ EOR #1]."""
        lbl_t: str = self.new_label("bool_true")
        lbl_f: str = self.new_label("bool_false")
        lbl_e: str = self.new_label("bool_end")
        need_x: bool = self._byte_load_needs_x() or self.force_word_result
        saved = (self.assign_target_type, self.suppress_byte_return_x, self.force_word_result)
        self.assign_target_type = None
        self.suppress_byte_return_x = False
        self.force_word_result = False
        mark: int = len(self.code)
        try:
            self._emit_cond_branch(cond, lbl_true=lbl_t, lbl_false=lbl_f)
        finally:
            self.assign_target_type, self.suppress_byte_return_x, self.force_word_result = saved
        last: list[str] = self.code[-2:]
        if (last in ([f"\t{branch} {lbl_t}", f"\tJMP {lbl_f}"] for branch in ("BCC", "BCS"))
                and not any(line.endswith((f" {lbl_t}", f" {lbl_f}")) for line in self.code[mark:-2])):
            del self.code[-2:]
            self.emit("\tLDA #$00")
            self.emit("\tROL A")
            if last[0].startswith("\tBCC"):
                self.emit("\tEOR #$01")
        else:
            self.emit(f"{lbl_t}:")
            self.emit("\tLDA #$01")
            self.emit(f"\tJMP {lbl_e}")
            self.emit(f"{lbl_f}:")
            self.emit("\tLDA #$00")
            self.emit(f"{lbl_e}:")
        if self._long_target_ctx():
            self.emit("\tSTA MATH0")
            for k in range(1, 4):
                self._stz(f"MATH0+{k}")
        if need_x:
            self.emit("\tLDX #$00")

    # Logical negation of a condition without materialising a value, or None (→ test for zero).
    def _negate_condition(self, cond: Expr) -> Expr | None:
        """!(a<b) → a>=b, !!x → x, De Morgan for && / ||, !K → literal."""
        if isinstance(cond, IntLiteral):
            return IntLiteral(0 if const_is_true(cond) else 1)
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

    # The bytes of a file between the routines (.incbin outside of routines, DIR-8).
    def emit_incbin(self, filename: str) -> None:
        """They stand behind the RTS of a routine, where nothing jumps to: the markers of a user block keep the optimiser away."""
        self.emit("; ASM_BLOCK_BEGIN")
        self.emit(f'.incbin "{filename}"')
        self.emit("; ASM_BLOCK_END")

    # Branch on the truth value (non-zero) of an expression of any width.
    # Make Z and N reflect A when the code emitted so far does not guarantee it.
    def _set_flags_from_a(self) -> None:
        """A BYTE value is followed by BEQ / BNE here or, for a function result, in the caller
        (`JSR _F / BEQ`, only for a function that returns a BYTE: low(f()) of a WORD function has the flags of its high
        byte; a function written in assembler by the user, #ASM, need not end with the flags of A).  With -O1 regopt
        removes the CMP when the flags are not used."""
        for line in reversed(self.code):
            code: str = line.split(";", 1)[0].strip()
            if not code or "=" in code and not code.endswith(":"):
                continue
            op, _, operand = code.upper().partition(" ")
            operand = operand.strip()
            from_a: bool = (op in {"LDA", "ADC", "SBC", "AND", "ORA", "EOR", "TXA", "TYA", "PLA"}
                            or op in {"ASL", "LSR", "ROL", "ROR", "INC", "DEC"} and operand in ("", "A")
                            or op == "JSR" and operand.upper() in self.flag_functions)
            if not from_a:
                self.emit("\tCMP #$00")
            return

    def _emit_truth_branch(self, cond: Expr, *, lbl_true: str, lbl_false: str, when_zero: bool = False) -> None:
        """Value test: BYTE → Z of A, WORD → lo|hi, LONG → OR of 4 bytes.  With
        when_zero the condition is true when the value is zero (logical NOT)."""
        cond_t: ExprType = self.tc_check(cond)
        is_word_cond: bool = cond_t.sem_type.base == "WORD" or cond_t.sem_type.is_pointer
        is_long_cond: bool = cond_t.sem_type.is_long
        if (is_long_cond or is_word_cond) and self._emit_wide_or_test(cond, 4 if is_long_cond else 2):
            pass  # addressable value: LDA b0 / ORA b1 ...
        elif isinstance(cond, Identifier) and (is_long_cond or is_word_cond):
            # Simple variable: OR its bytes directly
            asm: str = self.current_symtab.lookup(cond.name).asm_name()
            self.emit(f"\tLDA {asm}")
            for k in range(1, 4 if is_long_cond else 2):
                self.emit(f"\tORA {asm}+{k}")
        else:
            self._gen_in_context(cond, suppress_x=True if not is_word_cond and not is_long_cond else self._KEEP)
            if is_long_cond:
                self.emit("\tLDA MATH0")
                self.emit("\tORA MATH0+1")
                self.emit("\tORA MATH0+2")
                self.emit("\tORA MATH0+3")
            elif is_word_cond:
                # Merge A/X to test non-zero (WORD-safe)
                self.used_temps.add("TMP4")
                self.emit("\tSTA TMP4")
                self.emit("\tTXA")
                self.emit("\tORA TMP4")
            else:
                self._set_flags_from_a()
        self.emit(f"\t{'BEQ' if when_zero else 'BNE'} {lbl_true}")
        self.emit(f"\tJMP {lbl_false}")

    # Comparison operands that must be computed in the comparison's width: {id: promoted type}.
    def _promote_compare_operands(self, cond: BinaryExpr) -> dict[int, ExprType]:
        """C-like: a comparison is evaluated in the width of its wider operand.  A narrower
        operand with + / - (or unary minus) is computed in that width, so carry and borrow
        are kept ((a + b) == 300, (a - b) == $FF9C).  Operands of equal width are unchanged
        (BYTE == BYTE still wraps in 8 bits)."""
        try:
            lt: SemType = self.tc_check(cond.left).sem_type
            rt: SemType = self.tc_check(cond.right).sem_type
        except SemanticError:
            return {}
        if lt.is_struct and not lt.is_pointer or rt.is_struct and not rt.is_pointer:
            return {}

        def _w(t: SemType) -> int:
            """Value width of a scalar or pointer."""
            return 2 if t.is_pointer else t.width

        width: int = max(_w(lt), _w(rt))
        result: dict[int, ExprType] = {}
        for opnd, t in ((cond.left, lt), (cond.right, rt)):
            if t.is_pointer or _w(t) >= width:
                continue
            promotable: bool = isinstance(opnd, (BinaryExpr, UnaryExpr)) and self._expr_may_overflow(opnd)
            if promotable:
                result[id(opnd)] = ExprType(SemType("LONG" if width == 4 else "WORD", False), ExprKind.VALUE)
        return result

    # Evaluate a promoted comparison operand like the RHS of an assignment to its wider type.
    def _gen_promoted_operand(self, expr: Expr) -> None:
        """WORD: result in A/X; LONG: result in MATH0 (shared _gen_store_value path)."""
        promoted: ExprType = self._promoted_operands.pop(id(expr))
        try:
            self._gen_store_value(promoted, expr, self.tc_check(expr))
        finally:
            self._promoted_operands[id(expr)] = promoted

    def _emit_relational_branch(self, cond: BinaryExpr, *, lbl_true: str, lbl_false: str) -> None:
        """Emit relational test that jumps to lbl_true or lbl_false.
        lbl_true is always a nearby forward label (short branches reach it directly).
        lbl_false is always reached via JMP inside the impl (full 16-bit range).
        """
        promoted: dict[int, ExprType] = self._promote_compare_operands(cond)
        if promoted:
            self._promoted_operands.update(promoted)
            try:
                self._emit_relational_branch_body(cond, lbl_true=lbl_true, lbl_false=lbl_false)
            finally:
                for k in promoted:
                    self._promoted_operands.pop(k, None)
            return
        self._emit_relational_branch_body(cond, lbl_true=lbl_true, lbl_false=lbl_false)

    # x <= K → x < K + 1 and x > K → x >= K + 1: the carry alone decides.
    def _simpler_relation(self, cond: BinaryExpr) -> BinaryExpr:
        """Also x < 1 → x == 0.  Only when the new constant fits into the width of x."""
        if not isinstance(cond.right, IntLiteral) or cond.op not in (BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE):
            return cond
        left: SemType = self.tc_check(cond.left).sem_type
        width: int = 2 if left.is_pointer else left.width
        k: int = const_value(cond.right, width)
        if k < 0 or const_width(cond.right) > width:
            return cond
        less: bool = cond.op in (BinOp.LT, BinOp.LE)
        if cond.op in (BinOp.LE, BinOp.GT):
            if k + 1 >= 1 << 8 * width:
                return cond             # always the same result
            k += 1
        if k == 1:
            return BinaryExpr(cond.left, BinOp.EQ if less else BinOp.NE, IntLiteral(0))
        return BinaryExpr(cond.left, BinOp.LT if less else BinOp.GE, IntLiteral(k))

    # Relational branch with operand types as seen by tc_check (promotions already applied).
    def _emit_relational_branch_body(self, cond: BinaryExpr, *, lbl_true: str, lbl_false: str) -> None:
        """8-bit compares suppress the LDX #$00 of BYTE loads.  A constant on the left side is
        moved to the right one, where it is an immediate operand."""
        sides: list[Expr] = [cond.left, cond.right]
        for n, e in enumerate(sides):
            folded: Expr = fold_expr(subst_const(e, cast(SymbolTable, self.current_symtab)))
            if isinstance(folded, IntLiteral):
                sides[n] = folded
        op: BinOp = cond.op
        if isinstance(sides[0], IntLiteral) and not isinstance(sides[1], IntLiteral):
            op = self._REL_SWAPPED[op]
            sides.reverse()
        if [op, *sides] != [cond.op, cond.left, cond.right]:
            cond = BinaryExpr(sides[0], op, sides[1], line=cond.line, col=cond.col, filename=cond.filename)
        cond = self._simpler_relation(cond)
        # For 8-bit comparisons, suppress LDX #$00 — only A matters for CMP.
        left_t_br: ExprType = self.tc_check(cond.left)
        right_t_br: ExprType = self.tc_check(cond.right)
        _is_8bit_cmp: bool = (
            left_t_br.sem_type.width <= 1 and right_t_br.sem_type.width <= 1
            and not left_t_br.sem_type.is_pointer and not right_t_br.sem_type.is_pointer)
        _prev_suppress_br: bool = self.suppress_byte_return_x
        if _is_8bit_cmp:
            self.suppress_byte_return_x = True
        try:
            self._emit_relational_branch_impl(cond, lbl_true=lbl_true, lbl_false=lbl_false)
        finally:
            self.suppress_byte_return_x = _prev_suppress_br

    def _emit_relational_branch_impl(self, cond: BinaryExpr, *, lbl_true: str, lbl_false: str) -> None:
        """Internal implementation for _emit_relational_branch."""
        left_t: ExprType = self.tc_check(cond.left)
        right_t: ExprType = self.tc_check(cond.right)

        # Struct == / != : compare raw bytes with MEMCMP, then branch
        if (left_t.sem_type.is_struct and not left_t.sem_type.is_pointer and
                right_t.sem_type.is_struct and not right_t.sem_type.is_pointer):
            self._gen_struct_comparison_to_z(cond.left, cond.right, left_t.sem_type.width)
            if cond.op == BinOp.EQ:
                self.emit(f"\tBEQ {lbl_true}")
                self.emit(f"\tJMP {lbl_false}")
            else:
                self.emit(f"\tBNE {lbl_true}")
                self.emit(f"\tJMP {lbl_false}")
            return

        # Check widths to determine operation size
        left_width: int = left_t.sem_type.width
        right_width: int = right_t.sem_type.width

        is_32bit: bool = left_width > 2 or right_width > 2
        is_16bit: bool = not is_32bit and max(left_width, right_width) == 2

        if is_32bit:
            # --- Fast path: compare addressable operands byte by byte (no MATH0/MATH1) ---
            # Constants, scalar variables, struct-variable fields and small-array elements.
            if self._emit_wide_relational_branch(cond, 4, lbl_true=lbl_true, lbl_false=lbl_false):
                return
            # --- End fast path ---

            # 32-bit comparison: left operand evaluated into MATH0 (first: its routines may
            # use MATH0 and MATH1), compared byte by byte with an addressable right operand
            # (variable, constant, small-array element ...) or with the right operand
            # evaluated into MATH1 while the left one is parked on MATH_STACK.
            # An addressable left operand with a computed right one is swapped (a < b ⇔ b > a).
            if (self._wide_operand_bytes(cond.left, 4) is not None
                    and self._wide_operand_bytes(cond.right, 4) is None):
                cond = BinaryExpr(cond.right, self._REL_SWAPPED[cond.op], cond.left,
                                  line=cond.line, col=cond.col, filename=cond.filename)
                left_width, right_width = right_width, left_width

            l_ops: list[str] = ["MATH0", "MATH0+1", "MATH0+2", "MATH0+3"]
            self._gen_math_operand(cond.left, self.tc_check(cond.left), 4)
            right_b = self._wide_operand_bytes(cond.right, 4)
            if right_b is not None and right_b[1] is not None and not self._is_plain_index_expr(right_b[1][0]):
                right_b = None      # computing the index would destroy MATH0
            r_regs: list[str] | None = self._setup_wide_indices([right_b[1]]) if right_b is not None else None
            if right_b is not None and r_regs is not None:
                r_ops: list[str] = [o.replace("{R}", r_regs[0]) for o in right_b[0]]
            else:
                right_calls: bool = self._expr_has_calls(cond.right)
                self._push_math_operand(4, right_calls)
                self._gen_math_operand(cond.right, self.tc_check(cond.right), 4)
                for _k in range(4):
                    self.emit(f"\tLDA {self._label_plus('MATH0', _k)}")
                    self.emit(f"\tSTA {self._label_plus('MATH1', _k)}")
                self._pop_math_operand(4, right_calls)
                r_ops = ["MATH1", "MATH1+1", "MATH1+2", "MATH1+3"]
            self._emit_wide_compare_ops(cond.op, l_ops, r_ops, lbl_true=lbl_true, lbl_false=lbl_false)
            return

        self._emit_narrow_compare(cond, is_16bit, lbl_true=lbl_true, lbl_false=lbl_false)

    # 8/16-bit comparison and branch.
    def _emit_narrow_compare(self, cond: BinaryExpr, wide: bool, *, lbl_true: str, lbl_false: str) -> None:
        """Two operands that are directly addressable are compared in memory, else one is computed into
        A (/X) and the other one stays in memory or waits in a temporary.  A constant is on the right
        side (_emit_relational_branch_body) and x > y becomes y < x when possible: the carry decides."""
        op, left, right = cond.op, cond.left, cond.right
        lbl_else: str = self.new_label("REL_ELSE_TMP")
        mark: int = len(self.code)

        def finish(branch: str) -> None:
            """Last branch; lbl_false may be out of the range of one, lbl_else is in front of its JMP."""
            self.emit(f"\t{branch} {lbl_true}")
            if any(line.endswith(f" {lbl_else}") for line in self.code[mark:]):
                self.emit(f"{lbl_else}:")
            self.emit(f"\tJMP {lbl_false}")

        k: int | None = self._try_eval_const(right)
        if k is not None:
            k &= 0xFFFF if wide else 0xFF
            if k == 0 and op in (BinOp.EQ, BinOp.NE):
                if not wide:
                    self._gen_operand(left, False)
                    self._set_flags_from_a()
                elif not self._emit_wide_or_test(left, 2):
                    self._gen_operand(left, True)
                    self.emit("\tSTX TMP0")
                    self.emit("\tORA TMP0")
                finish("BEQ" if op == BinOp.EQ else "BNE")
                return
            if k == (0 if op in (BinOp.LT, BinOp.GE) else 0xFFFF if wide else 0xFF) and op not in (BinOp.EQ, BinOp.NE):
                if self._wide_operand_bytes(left, 2) is None:
                    self._gen_operand(left, wide)       # only what it calls matters
                self.emit(f"\tJMP {lbl_true if op in (BinOp.GE, BinOp.LE) else lbl_false}")
                return

        l_ops, r_ops = self._direct_operand(left), self._direct_operand(right)
        # elements with an index: byte by byte
        if ((wide or l_ops is r_ops is None) and any(isinstance(e, (SubscriptExpr, FieldAccess, DerefExpr)) for e in (left, right))
                and self._emit_wide_relational_branch(cond, 2 if wide else 1, lbl_true=lbl_true, lbl_false=lbl_false, indexed=True)):
            return
        if l_ops is not None and (op in (BinOp.GT, BinOp.LE) if r_ops is not None else self._can_read_late(left, right)):
            op, left, right, l_ops, r_ops = self._REL_SWAPPED[op], right, left, r_ops, l_ops
        if l_ops is not None and r_ops is not None:
            # pointers of a loop mostly stay in one page: then the subtraction is faster
            high_first: bool = self._in_loop_test and not any(self.tc_check(e).sem_type.is_pointer for e in (left, right))
            finish(self._emit_direct_compare(op, l_ops, r_ops, wide, lbl_true, lbl_else, high_first))
            return
        self._gen_operand(left, wide)
        if r_ops is None:
            if self._gen_with_saved_left(wide, lambda: self._gen_operand(right, wide)):
                op, r_ops = self._REL_SWAPPED[op], ["TMP1", "TMP1+1"]
            else:
                r_ops = ["TMP0", "TMP0+1"]
        low, high = r_ops
        if op in (BinOp.GT, BinOp.LE):          # x > y ⇔ x - y - 1 >= 0
            self.emit("\tCLC")
            self.emit(f"\tSBC {low}")
        elif not wide or low != "#$00" or op in (BinOp.EQ, BinOp.NE):
            self.emit(f"\tCMP {low}")
        if wide and op in (BinOp.EQ, BinOp.NE):
            self.emit(f"\tBNE {lbl_else if op == BinOp.EQ else lbl_true}")
            self.emit(f"\tCPX {high}")
        elif wide and low == "#$00" and op in (BinOp.LT, BinOp.GE):
            self.emit(f"\tCPX {high}")
        elif wide:
            self.emit("\tTXA")
            self.emit(f"\tSBC {high}")
        finish(self._REL_BRANCH[op])

    _REL_BRANCH: dict = {BinOp.EQ: "BEQ", BinOp.NE: "BNE", BinOp.LT: "BCC", BinOp.LE: "BCC", BinOp.GE: "BCS", BinOp.GT: "BCS"}

    # Compare operands in memory, also constants: == != < >=; returns the last branch (true).
    def _emit_direct_compare(self, op: BinOp, left: list[str], right: list[str], wide: bool, lbl_true: str, lbl_else: str,
                             high_first: bool = False) -> str:
        """lbl_else: for branches with the result false.  High bytes: in X, because A can hold a value
        that a loop needs.  high_first: two WORD variables in the condition of a loop."""
        (l0, l1), (r0, r1) = left, right
        less: bool = op == BinOp.LT
        if wide and op in (BinOp.EQ, BinOp.NE):
            self.emit(f"\tLDA {l0}")
            self.emit(f"\tCMP {r0}")
            if l1 != r1 or l1[0] != "#":
                self.emit(f"\tBNE {lbl_else if op == BinOp.EQ else lbl_true}")
                value, other = (l1, r1) if l1[0] != "#" else (r1, l1)
                self.emit(f"\tLDX {value}")
                if other != "#$00":
                    self.emit(f"\tCPX {other}")
        elif wide and r0 == "#$00":
            self.emit(f"\tLDX {l1}")
            self.emit(f"\tCPX {r1}")
        elif wide and (l1 != r1 or l1[0] != "#") and r1[0] != "#" != l1[0] and not high_first:
            # 15 cycles; in a loop the high bytes first: 9 while they differ, 19 on the last page
            self.emit(f"\tLDA {l0}")
            self.emit(f"\tCMP {r0}")
            self.emit(f"\tLDA {l1}")
            self.emit(f"\tSBC {r1}")
        else:
            if wide and (l1 != r1 or l1[0] != "#"):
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
