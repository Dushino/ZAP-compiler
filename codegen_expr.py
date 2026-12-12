
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


import re
import sys
from typing import Any, Callable, Literal, NoReturn, Sequence, cast
from version import __version__
from constfold import fold_expr
from constsubst import subst_const
from ast_walker import address_taken_names, stmts_may_write
from symbols import StructInfo, StructFieldInfo, Symbol, SymbolTable, SemType, StructRegistry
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
from regopt import VOLATILE_MARK
from sema import eval_const_expr
from sema_expr import ExprTypeChecker
from sema_proc import AnalyzedProc
from sema_func import AnalyzedFunc

from errors import SemanticError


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
        # upper-case names whose address (@) is taken in the routine being generated
        self._routine_addr_taken: set[str] = set()
        # True while the lines of a user ASM block are emitted (no rewriting of operands)
        self._in_asm_block: bool = False
        # id(operand) -> promoted type of a comparison operand (see _promote_compare_operands)
        self._promoted_operands: dict[int, ExprType] = {}
        # True while code of an access to volatile data through a pointer is emitted
        self._volatile_access: bool = False
        self.string_literals = {}  # Maps string content to label name
        self.string_id = 0
        self.array_literals = {}   # Maps array data tuple to label name
        self.array_id = 0
        self.copy_bytes_needed = False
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
        # Bytes of MATH_STACK in use
        self._ms_top: int = 0
        self.system_temp_slots: dict[str, str] = system_temp_slots or {}  # Maps temp name to shared slot
        
        # Parameter specs: mapping name -> list of (param_name, width_bytes, default_value, sem_type)
        self.proc_param_specs: dict[str, list[tuple[str, int, object, SemType]]] = proc_param_specs or {}
        self.func_param_specs: dict[str, list[tuple[str, int, object, SemType]]] = func_param_specs or {}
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
        # Loop strength reduction: (array_asm, index_var_name) → ptr_asm for running pointers
        self._loop_strength_ptr: dict[tuple[str, str], str] = {}
        # Index register cache for small-array accesses: reg → ((var_asm, scale), code_pos, last_line)
        self._idx_reg_cache: dict[str, tuple[tuple[str, int], int, str | None]] = {}
        # Control-flow stacks
        self.loop_stack: list[tuple[str, str]] = []
        self.break_stack: list[str] = []
        # Internal name mapping for compiler-generated symbols
        self._internal_name_map: dict[str, str] = self._build_internal_name_map()
        self._internal_name_re = self._build_internal_name_regex(self._internal_name_map)
        
        # ZP Prioritization: Track load/store frequency for each local scalar
        # Format: {"ROUTINE::LOCAL_NAME": frequency_count, ...}
        self.local_access_frequency: dict[str, int] = {}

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
    def for_loop_operand(expr: Expr, symtab: SymbolTable) -> Expr:
        """Shared with compiler_pipeline._predeclare_for_loop_temps (temps must match)."""
        try:
            folded: Expr = fold_expr(subst_const(expr, symtab))
        except Exception:
            return expr
        return folded if isinstance(folded, IntLiteral) else expr

    # True when a FOR-loop bound/step can be used directly: a constant, or a variable the
    # loop cannot change (the documented semantics: bound and step are evaluated once).
    @staticmethod
    def _for_operand_direct(expr: Expr, symtab: SymbolTable, stmt=None,
                            addr_taken: set[str] | None = None) -> bool:
        """A variable is read in every pass, so it must not change during the loop: not
        VOLATILE, not the loop variable, not written in the body (see stmts_may_write; a
        global or address-taken local may also change through calls / pointers).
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
        if stmt is None:
            return False
        if isinstance(stmt.var, Identifier) and stmt.var.name.upper() == expr.name.upper():
            return False
        escapes: bool = not sym.proc_name or expr.name.upper() in (addr_taken or set())
        return not stmts_may_write(expr.name, stmt.body, escapes)

    # True when a FOR-loop END/STEP value needs a hidden temp (neither constant nor stable variable).
    @staticmethod
    def for_operand_needs_temp(expr: Expr | None, symtab: SymbolTable, stmt=None,
                               addr_taken: set[str] | None = None) -> bool:
        """Constants are compared/added as immediates, stable variables are used directly.
        Shared with compiler_pipeline._predeclare_for_loop_temps (same arguments)."""
        if expr is None:
            return False
        return not CodeGen._for_operand_direct(CodeGen.for_loop_operand(expr, symtab), symtab,
                                               stmt, addr_taken)

    # FOR-loop end bound: the constant / variable itself, or a hidden temp holding the value.
    def _for_end_operand(self, stmt) -> Expr:
        """The temp (pre-declared by the pipeline) is assigned the end value once, before the loop."""
        end_expr: Expr = self.for_loop_operand(stmt.end, cast(SymbolTable, self.current_symtab))
        if self._for_operand_direct(end_expr, cast(SymbolTable, self.current_symtab), stmt,
                                    self._routine_addr_taken):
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
        step_expr: Expr = self.for_loop_operand(stmt.step, cast(SymbolTable, self.current_symtab))
        if self._for_operand_direct(step_expr, cast(SymbolTable, self.current_symtab), stmt,
                                    self._routine_addr_taken):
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
        sys_names = {"MATH_STACK", "MATH0", "MATH1", "TMP0", "TMP1", "TMP2", "TMP3", "TMP4", "TMP5"}
        runtime_names = {
            "COPY_BYTES",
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
    _ADDR_BYTE_RE = re.compile(r"#([<>])([A-Za-z_$][\w$]*\+\d+)(?![\w$+])")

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

    def _math_stack_push(self, width: int) -> None:
        """Helper for math stack push.
        Internal helper used during code generation.
        """
        offset: int = self._ms_top
        if offset + 4 > 32:
            self._raise_error("Math stack overflow: requires more than 8 slots. Simplify the expression.")
        self._ms_top += 4
        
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
    
    def _check_constant_fits(self, value: int, target_type: SemType, context: str = "") -> bool:
        """Check if a constant value fits in the target type. Raise error if not.
        
        Returns True if the value fits, raises SemanticError if not.
        """
        # For BYTE types (not pointers)
        if target_type.base == "BYTE" and not target_type.is_pointer:
            return True
        
        # For WORD types and pointers
        if target_type.base == "WORD" or target_type.is_pointer:
            return True
        
        return True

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

    def _emit_inc_word(self, asm: str) -> None:
        """Emit inc word.
        Internal helper used during code generation.
        """
        lbl: str = self.new_label("INC_WORD")
        self.emit(f"\tINC {asm}")
        self.emit(f"\tBNE {lbl}")
        self.emit(f"\tINC {asm}+1")
        self.emit(f"{lbl}:")

    def _emit_dec_word(self, asm: str) -> None:
        """Emit dec word.
        Internal helper used during code generation.
        """
        lbl: str = self.new_label("DEC_WORD")
        self.emit(f"\tLDA {asm}")
        self.emit(f"\tBNE {lbl}")
        self.emit(f"\tDEC {asm}+1")
        self.emit(f"{lbl}:")
        self.emit(f"\tDEC {asm}")

    # ---------------------------------------------------------------------------
    # Dead-store elimination (AST level)
    # ---------------------------------------------------------------------------

    def _expr_reads_var(self, expr, name: str) -> bool:
        """Return True if expr reads the variable `name` anywhere in its tree."""
        from ast_nodes import Identifier, BinaryExpr, UnaryExpr, SubscriptExpr, DerefExpr, FieldAccess, CallExpr
        if isinstance(expr, Identifier):
            return expr.name == name
        if isinstance(expr, BinaryExpr):
            return self._expr_reads_var(expr.left, name) or self._expr_reads_var(expr.right, name)
        if isinstance(expr, UnaryExpr):
            return self._expr_reads_var(expr.expr, name)
        if isinstance(expr, SubscriptExpr):
            return self._expr_reads_var(expr.array, name) or self._expr_reads_var(expr.index, name)
        if isinstance(expr, DerefExpr):
            return self._expr_reads_var(expr.pointer, name)
        if isinstance(expr, FieldAccess):
            return self._expr_reads_var(expr.object, name)
        if isinstance(expr, CallExpr):
            return any(self._expr_reads_var(a, name) for a in expr.args if a is not None)
        return False

    # True if evaluating expr may read variable `name` without mentioning it.
    def _expr_may_read_indirectly(self, expr, name: str) -> bool:
        """Through a call or a pointer; a local whose address is not taken is out of reach."""
        from ast_nodes import BinaryExpr, UnaryExpr, SubscriptExpr, DerefExpr, FieldAccess, CallExpr, Identifier
        try:
            sym: Symbol = self.current_symtab.lookup(name)
        except KeyError:
            return True
        if sym.proc_name and name not in self._routine_addr_taken:
            return False

        def walk(e) -> bool:
            """True for a call, ptr^, ptr^.field or ptr[i] anywhere in e."""
            if isinstance(e, (CallExpr, DerefExpr)):
                return True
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

    def _expr_has_calls(self, expr) -> bool:
        """Return True if expr contains any CallExpr nodes (has side effects)."""
        from ast_nodes import CallExpr, BinaryExpr, UnaryExpr, SubscriptExpr, DerefExpr, FieldAccess
        if isinstance(expr, CallExpr):
            return True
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
        return False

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
            return any(self._expr_reads_port(a) for a in expr.args if a is not None)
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
        # Label definition
        if code_part.endswith(":") and " " not in code_part.split(":")[0]:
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
        JUMP_OPS = {"BCC", "BCS", "BEQ", "BNE", "BMI", "BPL", "BVS", "BVC", "BRA", "JMP", "JSR"}

        # Count references to each label from branches/jumps/equates
        refs: dict[str, int] = {}
        for ln in code:
            stripped = ln.strip().split(";")[0].strip()
            parts = stripped.split(None, 1)
            if len(parts) == 2:
                mn = parts[0].upper()
                if mn in JUMP_OPS:
                    tgt = parts[1].strip()
                    if not tgt.startswith("("):
                        refs[tgt] = refs.get(tgt, 0) + 1
            # Also count references in equates (e.g., _VAR = __LVSLOT_1)
            if "=" in stripped and not stripped.endswith(":"):
                rhs = stripped.split("=", 1)[1].strip()
                if rhs:
                    refs[rhs] = refs.get(rhs, 0) + 1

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
        BRANCH_NEGATE = {
            "BEQ": "BNE", "BNE": "BEQ",
            "BCC": "BCS", "BCS": "BCC",
            "BMI": "BPL", "BPL": "BMI",
            "BVS": "BVC", "BVC": "BVS",
        }
        BRANCH_MNEMONICS = set(BRANCH_NEGATE.keys())
        ALL_BRANCHES = BRANCH_MNEMONICS | {"BRA"}
        JUMP_OPS = ALL_BRANCHES | {"JMP", "JSR"}

        def _label_name(s: str) -> str | None:
            """Extract label name from a label definition line, or None."""
            stripped = s.strip()
            code_p = stripped.split(";")[0].strip()
            if code_p.endswith(":") and " " not in code_p.split(":")[0]:
                return code_p[:-1]
            return None

        def _branch_target(s: str) -> str | None:
            """Extract target label from a branch/jump line, or None."""
            stripped = s.strip().split(";")[0].strip()
            parts = stripped.split(None, 1)
            if len(parts) < 2:
                return None
            mn = parts[0].upper()
            if mn in JUMP_OPS:
                tgt = parts[1].strip()
                # Ignore indirect JMP like JMP (addr)
                if tgt.startswith("("):
                    return None
                return tgt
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
            cur_refs: dict[str, int] = {}
            for ln in result:
                tgt = _branch_target(ln)
                if tgt is not None:
                    cur_refs[tgt] = cur_refs.get(tgt, 0) + 1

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
            array_len=None,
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
        # Emit exports (if any) as an assembler comment so the compiler's
        # label-cleanup step can see them, but do NOT emit .export directives
        # into assembly (the compiler emits a single .s file and .export isn't
        # meaningful here). Downstream `label_cleanup` recognizes this comment.
        exports: Any | None = getattr(self, 'exports', None)
        if exports:
            exports_list: str = ", ".join(sorted(self.asm_symbol_name(name) for name in exports))
            # Comment format: ; ZAP_EXPORTS name, name
            self.emit(f"; ZAP_EXPORTS {exports_list}")
            self.emit("")
        self.emit(".DEBUGINFO +  ; Enable debug information for symbol names")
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
        self._gen_copy_bytes_routine()
        self._gen_copy_bytes16_routine()
        self._gen_memcmp_routine()
        self._gen_math_routines()
        self._gen_string_data()
        self.emit("\n; End of file")

    def _gen_copy_bytes_routine(self) -> None:
        """Shared byte copy routine to shrink init code for large const data"""
        if not self.copy_bytes_needed:
            return

        self.used_temps.update({"TMP0", "TMP1", "TMP2", "TMP3"})

        self.emit("; __ZAPC_FOOTER_BLOCK__")
        self.emit("; ------------------------------")
        self.emit("; Shared byte copy routine")
        self.emit("; Inputs: TMP0/TMP0+1=src, TMP2/TMP2+1=dst, X=len (1..255), Y=0")
        self.emit("; Clobbers: A, X, Y")
        self.emit("; Note: length must fit in one page; longer copies stay inline")
        self.emit("COPY_BYTES:")
        self.emit("\tLDY #$00")
        self.emit("\tCPX #$00")        
        self.emit("\tBEQ COPY_BYTES_DONE")
        self.emit("COPY_BYTES_LOOP:")
        self.emit("\tLDA (TMP0),Y")
        self.emit("\tSTA (TMP2),Y")
        self.emit("\tINY")
        self.emit("\tDEX")
        self.emit("\tBNE COPY_BYTES_LOOP")
        self.emit("COPY_BYTES_DONE:")
        self.emit("\tRTS\n")
    
    def _gen_copy_bytes16_routine(self) -> None:
        """16-bit length byte copy routine for arrays larger than 255 bytes."""
        if not self.copy_bytes16_needed:
            return

        self.used_temps.update({"TMP0", "TMP1", "TMP2", "TMP3", "TMP4"})

        self.emit("; __ZAPC_FOOTER_BLOCK__")
        self.emit("; ------------------------------")
        self.emit("; 16-bit byte copy routine")
        self.emit("; Inputs: TMP0/TMP0+1=src, TMP2/TMP2+1=dst, TMP4=count_lo, TMP4+1=count_hi")
        self.emit("; Clobbers: A, Y, TMP4, TMP4+1")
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
        self.emit("\tLDA TMP4")
        self.emit("\tBEQ CB16_DONE")
        self.emit("CB16_PARTIAL_LOOP:")
        self.emit("\tLDA (TMP0),Y")
        self.emit("\tSTA (TMP2),Y")
        self.emit("\tINY")
        self.emit("\tDEC TMP4")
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
        if not self.string_literals and not self.array_literals:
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
        
        # Generate array data
        for (data_tuple, data_type), label in self.array_literals.items():
            self.emit(f"{label}:")
            if data_type == "WORD":
                # WORD array - emit as .word directives
                self.emit(f"\t.word " + ", ".join(f"${val & 0xFFFF:04X}" for val in data_tuple))
            elif data_type == "LONG":
                # LONG array - emit each element as 4 bytes in little-endian order
                byte_values: list[int] = []
                for val in data_tuple:
                    for j in range(4):
                        byte_values.append((val >> (8 * j)) & 0xFF)
                self.emit(f"\t.byte " + ", ".join(f"${v:02X}" for v in byte_values))
            else:
                # BYTE array - emit as .byte directives
                byte_values = [val & 0xFF for val in data_tuple]
                self.emit(f"\t.byte " + ", ".join(f"${val:02X}" for val in byte_values))
        
        self.emit("")
    
    def _gen_string_copy(self, dst_sym, src_sym) -> None:
        """Generate code to copy a source array into a destination array.

        Uses COPY_BYTES (≤255 bytes) or COPY_BYTES16 (>255 bytes).
        Sets TMP0/TMP2 to src/dst addresses; count in X (8-bit) or TMP4/TMP4+1 (16-bit).
        Supports BYTE, WORD, and LONG arrays.
        """
        total_bytes: int = dst_sym.get_total_array_size()
        if total_bytes == 0:
            self._raise_error(f"Cannot copy array '{dst_sym.name}': size is unknown")

        self._emit_block_copy(self._get_label_for_symbol(src_sym), self._get_label_for_symbol(dst_sym), total_bytes)

    def _build_struct_init_layout(self, fields: list[StructFieldInfo]) -> list[tuple[int, int]]:
        """Build (byte_offset, elem_width) list matching _flatten_init order for one struct.

        One entry per init-value slot: scalar/pointer fields → one entry; array fields
        expand to N entries; nested struct fields are recursively expanded.
        Offsets are relative to the start of the struct.
        """
        layout: list[tuple[int, int]] = []
        for fi in fields:
            if fi.array_sizes:
                total = 1
                for s in fi.array_sizes:
                    total *= s
                ew: int = fi.width // total  # per-element width
                for k in range(total):
                    layout.append((fi.offset + k * ew, ew))
            elif fi.is_pointer or fi.base_type.upper() in ("BYTE", "WORD", "LONG"):
                layout.append((fi.offset, fi.width))
            else:
                # Nested struct field — recursively expand into constituent slots
                nested = self.struct_registry.lookup(fi.base_type)
                if nested:
                    sub = self._build_struct_init_layout(nested.fields)
                    layout.extend((fi.offset + off, w) for off, w in sub)
        return layout

    # Label of initialized data in ROM (equal data are stored once).
    def _data_label(self, values: list[int], dtype: str) -> str:
        """dtype: element size of the directive (BYTE / WORD / LONG)."""
        key: tuple[tuple[int, ...], str] = (tuple(values), dtype)
        if key not in self.array_literals:
            self.array_id += 1
            self.array_literals[key] = f"__ARRAY_DATA_{self.array_id}"
        return self.array_literals[key]

    # ROM data label of a const array or const struct.
    def _const_data_label(self, sym: Symbol) -> str:
        """Elements are laid out by their declared types; missing initializers are 0."""
        t: SemType = sym.type
        if isinstance(sym.init, StringInit):
            if t.base != "BYTE" or t.is_pointer:
                self._raise_error("String init only supported for byte arrays")
            text: list[int] = [ord(ch) for ch in sym.init.value] + [0]
            return self._data_label(text + [0] * ((sym.array_len or 0) - len(text)), "BYTE")
        if not isinstance(sym.init, ListInit):
            self._raise_error(f"Const {'array' if sym.is_array else 'struct'} '{sym.name}' has no initialization")
        dims: list[int | None] = list(sym.array_dims or [sym.array_len]) if sym.is_array else []
        if t.is_struct and not t.is_pointer:
            info: StructInfo = cast(StructInfo, t.struct_info)
            return self._data_label(self._init_image(sym.init, dims, lambda v: self._struct_image(v, info), info.size), "BYTE")
        values: list[int] = self._init_image(sym.init, dims, lambda v: [self._init_scalar(v)], 1)
        return self._data_label(values, "WORD" if t.is_pointer else t.base.upper())

    # Value of one constant initializer.
    def _init_scalar(self, value: Any) -> int:
        """Literals, constants, enum members and expressions of them."""
        n: int | None = None if isinstance(value, ListInit) else self._try_eval_const(value)
        if n is None:
            self._raise_error("Initializer of constant data must be a constant expression")
        return n

    # Flat image of a (nested) initializer list for an object with the given dimensions.
    def _init_image(self, init: Any, dims: list[int | None], element: Callable[[Any], list[int]], size: int) -> list[int]:
        """element(v) returns the image of one element (`size` numbers).  Lists may be nested by
        dimension or written flat."""
        if not dims:
            return element(init)
        items: list = init.values if isinstance(init, ListInit) else [init]
        rest: int = size
        for d in dims[1:]:
            rest *= d or 1
        out: list[int] = []
        if len(dims) > 1 and all(isinstance(v, ListInit) for v in items):
            for v in items:
                out += self._init_image(v, dims[1:], element, size)
        else:
            for v in items:
                out += element(v)
        return out + [0] * ((dims[0] or 0) * rest - len(out))

    # Byte image of a struct initializer.
    def _struct_image(self, init: Any, info: StructInfo) -> list[int]:
        """Fields in memory order; nested structs and array fields take nested lists."""
        if not isinstance(init, ListInit):
            self._raise_error(f"Initializer of struct '{info.name}' must be a list")
        if len(init.values) > len(info.fields):
            self._raise_error(f"Too many initializers for struct (has {len(info.fields)} fields)")
        image: list[int] = [0] * info.size
        for f, value in zip(info.fields, init.values):
            size: int = self._field_element_size(f)

            def element(v: Any, f=f, size=size) -> list[int]:
                """Bytes of one element of the field."""
                if not f.is_pointer and f.base_type.upper() not in ("BYTE", "WORD", "LONG"):
                    return self._struct_image(v, cast(StructInfo, self.struct_registry.lookup(f.base_type)))
                n: int = self._init_scalar(v)
                return [(n >> (8 * k)) & 0xFF for k in range(size)]

            data: list[int] = self._init_image(value, list(f.array_sizes or []), element, size)
            image[f.offset:f.offset + len(data)] = data
        return image

    # Copy `size` bytes; src / dst are labels, None: the address is already in TMP0 / TMP2.
    def _emit_block_copy(self, src: str | None, dst: str | None, size: int) -> None:
        """COPY_BYTES takes the length in X, COPY_BYTES16 in TMP4/TMP4+1."""
        for label, tmp in ((src, "TMP0"), (dst, "TMP2")):
            if label is not None:
                self.emit(f"\tLDA #<{label}")
                self.emit(f"\tSTA {tmp}")
                self.emit(f"\tLDA #>{label}")
                self.emit(f"\tSTA {tmp}+1")
        if size > 255:
            self.copy_bytes16_needed = True
            self.emit(f"\tLDA #${size & 0xFF:02X}")
            self.emit("\tSTA TMP4")
            self.emit(f"\tLDA #${(size >> 8) & 0xFF:02X}")
            self.emit("\tSTA TMP4+1")
            self.emit("\tJSR COPY_BYTES16")
        else:
            self.copy_bytes_needed = True
            self.emit(f"\tLDX #${size:02X}")
            self.emit("\tJSR COPY_BYTES")

    # Addresses of two objects → TMP0 (first) and TMP2 (second).
    def _gen_two_addresses(self, first: Expr, second: Expr | str) -> None:
        """second may be a label.  An address that has to be computed is computed before the
        constant ones are loaded, because index expressions may use both temporaries."""
        def static_label(e: Expr | str) -> str | None:
            """Label + offset of an object with a constant address."""
            if isinstance(e, str):
                return e
            label, _ptr, off, terms = self._analyse_location(e)
            return self._label_plus(label, off) if label is not None and not terms else None

        labels: list[str | None] = [static_label(first), static_label(second)]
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

    # Copy a struct value (variable, element, field, p^, function result) to a destination.
    def _gen_struct_copy(self, dst: Expr | str, src: Expr, struct_info: StructInfo) -> None:
        """dst: an lvalue or the label of the destination."""
        self._gen_two_addresses(src, dst)
        self._emit_block_copy(None, None, struct_info.size)

    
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

        def emit_div16_8() -> None:
            """Emit div16 8.
            Internal helper used during code generation.
            """
            self.emit("; DIV16_8: 16/8=16 divide")
            self.emit("; Input: MATH0 low word (dividend), MATH1 low byte (divisor)")
            self.emit("; Output: MATH0=quotient (low word)")
            self.emit("DIV16_8:")
            self._stz("MATH0+2")
            self.emit("\tLDX #$10")
            self.emit("\tCLC")
            self.emit("DIV16_8_LOOP:")
            self.emit("\tROL MATH0")
            self.emit("\tROL MATH0+1")
            self.emit("\tROL MATH0+2")
            self.emit("\tLDA MATH0+2")
            self.emit("\tCMP MATH1")
            self.emit("\tBCC DIV16_8_SKIP")
            self.emit("\tSBC MATH1")
            self.emit("\tSTA MATH0+2")
            self.emit("DIV16_8_SKIP:")
            self.emit("\tDEX")
            self.emit("\tBNE DIV16_8_LOOP")
            self.emit("\tROL MATH0")
            self.emit("\tROL MATH0+1")
            self._stz_multiple(["MATH0+2", "MATH0+3"])
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
            self.emit("\tRTS")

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
            self._stz("MATH0+2")
            self.emit("\tLDX #16")
            self.emit("\tCLC")
            self.emit("MOD16_8_LOOP:")
            self.emit("\tROL MATH0")
            self.emit("\tROL MATH0+1")
            self.emit("\tROL MATH0+2")
            self.emit("\tLDA MATH0+2")
            self.emit("\tCMP MATH1")
            self.emit("\tBCC MOD16_8_SKIP")
            self.emit("\tSBC MATH1")
            self.emit("\tSTA MATH0+2")
            self.emit("MOD16_8_SKIP:")
            self.emit("\tDEX")
            self.emit("\tBNE MOD16_8_LOOP")
            self.emit("\tLDA MATH0+2")
            self.emit("\tSTA MATH0")
            self._stz_multiple(["MATH0+1", "MATH0+2", "MATH0+3"])
            self.emit("\tLDA MATH0")
            self.emit("\tRTS")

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


    def _detect_temp_usage(self, code: list[str] | None = None) -> set[str]:
        """Scan generated code for temp usage and combine with flagged temps."""
        # Include MATH_STACK/MATH0/MATH1 alongside TMP slots so all are detected uniformly
        temp_names: set[str] = {self._internal_name_map.get(n, n) for n in
                                 ("TMP0", "TMP1", "TMP2", "TMP3", "TMP4", "TMP5",
                                  "MATH_STACK", "MATH0", "MATH1")}
        temps: set[str] = {self._internal_name_map.get(n, n) for n in self.used_temps}
        code = self.code if code is None else code

        if self.copy_bytes_needed:
            temps.update({self._internal_name_map.get(n, n) for n in ("TMP0", "TMP1", "TMP2", "TMP3")})

        if self.copy_bytes16_needed:
            temps.update({self._internal_name_map.get(n, n) for n in ("TMP0", "TMP1", "TMP2", "TMP3", "TMP4")})

        # Predict TMPs needed by math routines (emitted later in gen_file_footer)
        needed = set(self.math_routines_needed)
        if needed & {"MUL8", "MUL8_A", "MUL16_8"}:
            temps.update({self._internal_name_map.get(n, n) for n in ("TMP0", "TMP1")})
        if "MUL16" in needed:
            temps.update({self._internal_name_map.get(n, n) for n in ("TMP0", "TMP1", "TMP2", "TMP3", "TMP4")})
        if needed & {"MUL32", "DIV32", "MOD32"}:
            temps.update({self._internal_name_map.get(n, n) for n in ("TMP0", "TMP1", "TMP2", "TMP3")})
        # All math routines use MATH0/MATH1 as operand registers; they're emitted in
        # gen_file_footer() after the scan, so predict them here from the flag
        if needed:
            temps.update({self._internal_name_map.get(n, n) for n in ("MATH0", "MATH1")})

        for line in code:
            for name in temp_names:
                if name in line:
                    temps.add(name)
        return temps

    def assign_zeropage(self, procs=None, funcs=None) -> None:
        """Assign variables to the Zero Page segment before code generation starts."""
        
        # Collect all variables (globals + locals from procs and funcs)
        all_vars: list[Symbol] = list(self.global_symtab)
        if procs:
            for proc in procs:
                all_vars.extend(proc.locals)
                local_tbl = getattr(proc.symtab, "local", None)
                if local_tbl is not None:
                    all_vars.extend(list(local_tbl))
        if funcs:
            for func in funcs:
                all_vars.extend(func.locals)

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
        for temp_name, slot_label in self.system_temp_slots.items():
            temp_sizes_map = {"MATH_STACK": 32, "MATH0": 4, "MATH1": 4,
                              "TMP0": 2, "TMP1": 2, "TMP2": 2, "TMP3": 2, "TMP4": 2, "TMP5": 2}
            ts = temp_sizes_map.get(temp_name, 2)
            if slot_label in shared_zp_sizes:
                shared_zp_sizes[slot_label] = max(shared_zp_sizes[slot_label], ts)
            else:
                shared_zp_sizes[slot_label] = ts
        for sym in all_vars:
            sl = getattr(sym, 'shared_slot', None)
            if sl and not sym.is_array and not sym.type.is_struct:
                sz = 2 if (sym.type.is_pointer or sym.type.base == "WORD") else (4 if sym.type.is_long else 1)
                if sl in shared_zp_sizes:
                    shared_zp_sizes[sl] = max(shared_zp_sizes[sl], sz)
                else:
                    shared_zp_sizes[sl] = sz
        zp_offset += sum(shared_zp_sizes.values())
        # System temps without a shared slot get dedicated ZP bytes (TMP1 never shares a
        # slot); which ones are used is known only after codegen, so reserve them here —
        # the final ZP check in gen_vars_block counts them as well.
        for temp_name, ts in (("MATH_STACK", 32), ("MATH0", 4), ("MATH1", 4), ("TMP0", 2),
                              ("TMP1", 2), ("TMP2", 2), ("TMP3", 2), ("TMP4", 2)):
            if temp_name not in self.system_temp_slots:
                zp_offset += ts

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
            if zp_offset + size <= ZEROPAGE_SIZE:
                sym.in_zeropage = True
                zp_offset += size
            else:
                from errors import CompileError
                raise CompileError(
                    f"Zero page full: '#ZP' variable '{sym.name}' ({size} bytes) "
                    f"cannot fit — only {ZEROPAGE_SIZE - zp_offset} bytes free "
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

        # Step 2: Try to put BYTE variables in zero page (skip #ZP/#BSS — already decided)
        byte_vars: list[Symbol] = [s for s in all_vars
                    if not s.is_const and s.address is None
                    and not s.type.is_pointer and not s.is_array
                    and s.type.base == "BYTE"
                    and not s.in_zeropage
                    and not getattr(s, 'force_zp', False) and not getattr(s, 'force_bss', False)]

        zp_priority_bytes = sorted([s for s in byte_vars if s.zp_priority > 0], key=lambda s: -s.zp_priority)
        regular_bytes = [s for s in byte_vars if s.zp_priority <= 0]

        for sym in zp_priority_bytes:
            if zp_offset + 1 <= ZEROPAGE_SIZE:
                sym.in_zeropage = True
                zp_offset += 1
        for sym in regular_bytes:
            if zp_offset + 1 <= ZEROPAGE_SIZE:
                sym.in_zeropage = True
                zp_offset += 1

        # Step 3: Try to put WORD variables in zero page (skip #ZP/#BSS — already decided)
        word_vars: list[Symbol] = [s for s in all_vars
                    if not s.is_const and s.address is None
                    and not s.type.is_pointer and not s.is_array
                    and s.type.base == "WORD"
                    and not s.in_zeropage
                    and not getattr(s, 'force_zp', False) and not getattr(s, 'force_bss', False)]

        zp_priority_words = sorted([s for s in word_vars if s.zp_priority > 0], key=lambda s: -s.zp_priority)
        regular_words = [s for s in word_vars if s.zp_priority <= 0]

        for sym in zp_priority_words:
            if zp_offset + 2 <= ZEROPAGE_SIZE:
                sym.in_zeropage = True
                zp_offset += 2
        for sym in regular_words:
            if zp_offset + 2 <= ZEROPAGE_SIZE:
                sym.in_zeropage = True
                zp_offset += 2

        # Step 4: Try to put LONG variables in zero page (skip #ZP/#BSS — already decided)
        long_vars: list[Symbol] = [s for s in all_vars
                    if not s.is_const and s.address is None
                    and not s.type.is_pointer and not s.is_array
                    and s.type.is_long
                    and not s.in_zeropage
                    and not getattr(s, 'force_zp', False) and not getattr(s, 'force_bss', False)]

        zp_priority_longs = sorted([s for s in long_vars if s.zp_priority > 0], key=lambda s: -s.zp_priority)
        regular_longs = [s for s in long_vars if s.zp_priority <= 0]

        for sym in zp_priority_longs:
            if zp_offset + 4 <= ZEROPAGE_SIZE:
                sym.in_zeropage = True
                zp_offset += 4
        for sym in regular_longs:
            if zp_offset + 4 <= ZEROPAGE_SIZE:
                sym.in_zeropage = True
                zp_offset += 4

    def gen_vars_block(self, procs=None, funcs=None, code: list[str] | None = None) -> list[str]:
        """Generate vars.
        Internal helper used during code generation.
        """
        temp_sizes: dict[str, int] = {
            self._internal_name_map.get("TMP0", "TMP0"): 2,
            self._internal_name_map.get("TMP1", "TMP1"): 2,
            self._internal_name_map.get("TMP2", "TMP2"): 2,
            self._internal_name_map.get("TMP3", "TMP3"): 2,
            self._internal_name_map.get("TMP4", "TMP4"): 2,
            self._internal_name_map.get("TMP5", "TMP5"): 2,
            self._internal_name_map.get("TMP6", "TMP6"): 2,
            self._internal_name_map.get("TMP7", "TMP7"): 2,
            self._internal_name_map.get("TMP8", "TMP8"): 2,
            self._internal_name_map.get("TMP9", "TMP9"): 2,
            self._internal_name_map.get("TMP10", "TMP10"): 2,
            self._internal_name_map.get("TMP11", "TMP11"): 2,
            self._internal_name_map.get("TMP12", "TMP12"): 2,
            self._internal_name_map.get("TMP13", "TMP13"): 2,
            self._internal_name_map.get("TMP14", "TMP14"): 2,
            self._internal_name_map.get("TMP15", "TMP15"): 2,
        }

        if code is None:
            code = self.code

        temps_in_use: set[str] = self._detect_temp_usage(code)

        # Capture output into a new list
        saved_code = self.code
        self.code = []
        
        self.emit("")
        self.emit("")
        self.emit("; ---------------------------------------------------------------------------")        
        self.emit(f"\n\n.segment \"{self.seg_zp}\"")
        self.emit("; System variables")

        # Emit system temps: use shared slots if assigned, otherwise dedicated slots
        # Skip MATH slots that are not referenced in generated code
        sys_temp_names = [("MATH_STACK", 32), ("MATH0", 4), ("MATH1", 4)]
        for temp_name, temp_size in sys_temp_names:
            internal_name = self._internal_name_map.get(temp_name, temp_name)
            if internal_name not in temps_in_use:
                continue
            if temp_name in self.system_temp_slots:
                # This temp uses a shared slot - emit as alias
                slot_name = self.system_temp_slots[temp_name]
                self.emit_equate(internal_name, slot_name)
            else:
                # No shared slot - emit dedicated allocation
                self.emit(f"{internal_name}:\t.res {temp_size}")

        for raw_name in ["TMP0", "TMP1", "TMP2", "TMP3", "TMP4", "TMP5", "TMP6", "TMP7", "TMP8", "TMP9", "TMP10", "TMP11", "TMP12", "TMP13", "TMP14", "TMP15"]:
            name = self._internal_name_map.get(raw_name, raw_name)
            if name in temps_in_use:
                if raw_name in self.system_temp_slots:
                    # This temp uses a shared slot - emit as alias
                    slot_name = self.system_temp_slots[raw_name]
                    self.emit_equate(name, slot_name)
                else:
                    # No shared slot - emit dedicated allocation
                    size: int = temp_sizes[name]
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
        all_vars: list[Symbol] = list(uniq.values())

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
        const_scalars: list[Symbol] = [
            s for s in all_vars
            if s.is_const and not s.is_array and not s.type.is_struct and getattr(s, 'address', None) is None
        ]
        if const_scalars:
            self.emit("\n; Constants")
            for sym in const_scalars:
                if sym.const_value is None:
                    # should not happen for scalar const
                    continue
                if sym.type.base == "WORD" or sym.type.is_pointer:
                    self.emit_equate(sym.asm_name(), f"${sym.const_value & 0xFFFF:04X}")
                else:
                    self.emit_equate(sym.asm_name(), f"${sym.const_value & 0xFF:02X}")
            self.emit("")

        # Shared slots for aliased locals (need to be emitted before individual locals)
        shared_slots_zp: dict[str, int] = {}   # slot_label -> size (in bytes)
        shared_slots_bss: dict[str, int] = {}  # slot_label -> size (in bytes)
        
        # First, collect slots from system temps (always ZP) — only if actually used
        for temp_name, slot_label in self.system_temp_slots.items():
            # Skip any system temp (MATH or TMP) not referenced in generated code
            internal_name = self._internal_name_map.get(temp_name, temp_name)
            if internal_name not in temps_in_use:
                continue
            # Determine size based on temp name
            temp_sizes_map = {
                "MATH_STACK": 32,
                "MATH0": 4,
                "MATH1": 4,
                "TMP0": 2,
                "TMP1": 2,
                "TMP2": 2,
                "TMP3": 2,
                "TMP4": 2,
                "TMP5": 2,
            }
            temp_size = temp_sizes_map.get(temp_name, 2)
            if slot_label in shared_slots_zp:
                shared_slots_zp[slot_label] = max(shared_slots_zp[slot_label], temp_size)
            else:
                shared_slots_zp[slot_label] = temp_size
        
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
        zp_total = 0
        for temp_name, temp_size in sys_temp_names:
            internal_name = self._internal_name_map.get(temp_name, temp_name)
            if internal_name in temps_in_use and temp_name not in self.system_temp_slots:
                zp_total += temp_size
        for raw_name in ["TMP0", "TMP1", "TMP2", "TMP3", "TMP4", "TMP5", "TMP6", "TMP7", "TMP8", "TMP9", "TMP10", "TMP11", "TMP12", "TMP13", "TMP14", "TMP15"]:
            name = self._internal_name_map.get(raw_name, raw_name)
            if name in temps_in_use and raw_name not in self.system_temp_slots:
                zp_total += temp_sizes[name]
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

    def gen_vars(self, procs=None, funcs=None, code: list[str] | None = None) -> None:
        """Generate vars.
        Internal helper used during code generation.
        """
        ZEROPAGE_SIZE: int = 256
        temps_size: int = 0
        # Clear code and emit variables
        code = self.code
        self.code = []

        # Find which temps are used across the whole program
        temps_in_use: set[str] = self._detect_temp_usage(code)
        temp_sizes: dict[str, int] = {
            self._internal_name_map.get(n, n): 2
            for n in ["TMP0", "TMP1", "TMP2", "TMP3", "TMP4", "TMP5",
                      "TMP6", "TMP7", "TMP8", "TMP9", "TMP10", "TMP11",
                      "TMP12", "TMP13", "TMP14", "TMP15"]
        }
        self.emit("")
        self.emit("")
        self.emit("; ---------------------------------------------------------------------------")        
        self.emit(f"\n\n.segment \"{self.seg_zp}\"")
        self.emit("; System variables")
        
        # Emit system temps: use shared slots if assigned, otherwise dedicated slots
        # Skip MATH slots that are not referenced in generated code
        sys_temp_names = [("MATH_STACK", 32), ("MATH0", 4), ("MATH1", 4)]
        for temp_name, temp_size in sys_temp_names:
            internal_name = self._internal_name_map.get(temp_name, temp_name)
            if internal_name not in temps_in_use:
                continue
            if temp_name in self.system_temp_slots:
                # This temp uses a shared slot - emit as alias
                slot_name = self.system_temp_slots[temp_name]
                self.emit_equate(internal_name, slot_name)
            else:
                # No shared slot - emit dedicated allocation
                self.emit(f"{internal_name}:\t.res {temp_size}")

        for raw_name in ["TMP0", "TMP1", "TMP2", "TMP3", "TMP4", "TMP5", "TMP6", "TMP7", "TMP8", "TMP9", "TMP10", "TMP11", "TMP12", "TMP13", "TMP14", "TMP15"]:
            name = self._internal_name_map.get(raw_name, raw_name)
            if name in temps_in_use:
                if raw_name in self.system_temp_slots:
                    # This temp uses a shared slot - emit as alias
                    slot_name = self.system_temp_slots[raw_name]
                    self.emit_equate(name, slot_name)
                else:
                    # No shared slot - emit dedicated allocation
                    size: int = temp_sizes[name]
                    self.emit(f"{name}:\t.res {size}")
        self.emit("")

        # Collect all variables (globals + locals from procs and funcs)
        shared_slots_zp: dict[str, int] = {}
        shared_slots_bss: dict[str, int] = {}
        pointer_scalars: list[Symbol] = []
        pointer_arrays: list[Symbol] = []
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

            # Deduplicate by ASM name to avoid double emission
            uniq: dict[str, Symbol] = {}
            for s in all_vars:
                uniq[s.asm_name()] = s
            all_vars: list[Symbol] = list(uniq.values())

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
            const_scalars: list[Symbol] = [
                s for s in all_vars
                if s.is_const and not s.is_array and not s.type.is_struct and getattr(s, 'address', None) is None
            ]
            if const_scalars:
                self.emit("\n; Constants")
                for sym in const_scalars:
                    if sym.const_value is None:
                        # should not happen for scalar const
                        continue
                    if sym.type.base == "WORD" or sym.type.is_pointer:
                        self.emit_equate(sym.asm_name(), f"${sym.const_value & 0xFFFF:04X}")
                    else:
                        self.emit_equate(sym.asm_name(), f"${sym.const_value & 0xFF:02X}")
                self.emit("")

            # Zero page offset tracking (starts after platform-reserved area + system temps)
            # zp_start = first usable ZP address (from -cfg or -ZPSTART, default 0)
            # Compiler temps are placed starting at zp_start.
            temps_size = sum(temp_sizes[n] for n in temps_in_use)
            zp_offset: int = self.zp_start + temps_size

            # Reset per-symbol ZP placement hints
            for sym in all_vars:
                sym.in_zeropage = False

            # Pre-decide placement for pointer scalars/arrays (arrays go to ZP only if they fit)
            pointer_scalars: list[Symbol] = [
                s for s in all_vars
                if not s.is_const and s.address is None and s.type.is_pointer and not s.is_array
            ]
            pointer_arrays: list[Symbol] = [
                s for s in all_vars
                if not s.is_const and s.address is None and s.type.is_pointer and s.is_array
            ]

            # Pointer scalars: allocate to ZP only if they fit; otherwise place in BSS
            pointer_scalar_slots: dict[str, list[Symbol]] = {}
            pointer_scalar_slot_order: list[str] = []
            for sym in pointer_scalars:
                slot_label = sym.shared_slot or sym.asm_name()
                if slot_label not in pointer_scalar_slots:
                    pointer_scalar_slots[slot_label] = []
                    pointer_scalar_slot_order.append(slot_label)
                pointer_scalar_slots[slot_label].append(sym)

            for slot_label in pointer_scalar_slot_order:
                if zp_offset + 2 <= ZEROPAGE_SIZE:
                    zp_offset += 2
                    for sym in pointer_scalar_slots[slot_label]:
                        sym.in_zeropage = True
                else:
                    for sym in pointer_scalar_slots[slot_label]:
                        sym.in_zeropage = False

            # Pointer arrays: allocate to ZP only if they fit; otherwise place in BSS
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
                if total_size == 0:
                    self._raise_error(f"Array pointer '{sym.name}' has unknown size")
                if total_size > pointer_array_slot_sizes[slot_label]:
                    pointer_array_slot_sizes[slot_label] = total_size

            for slot_label in pointer_array_slot_order:
                total_size = pointer_array_slot_sizes[slot_label]
                if total_size == 0:
                    continue
        # First, collect slots from system temps (always ZP) — only if actually used
        for temp_name, slot_label in self.system_temp_slots.items():
            # Skip any system temp (MATH or TMP) not referenced in generated code
            internal_name = self._internal_name_map.get(temp_name, temp_name)
            if internal_name not in temps_in_use:
                continue
            # Determine size based on temp name
            temp_sizes_map = {
                "MATH_STACK": 32,
                "MATH0": 4,
                "MATH1": 4,
                "TMP0": 2,
                "TMP1": 2,
                "TMP2": 2,
                "TMP3": 2,
                "TMP4": 2,
                "TMP5": 2,
            }
            temp_size = temp_sizes_map.get(temp_name, 2)
            if slot_label in shared_slots_zp:
                shared_slots_zp[slot_label] = max(shared_slots_zp[slot_label], temp_size)
            else:
                shared_slots_zp[slot_label] = temp_size
        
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

        # ZP overflow check: compute actual total ZP usage and verify it fits
        zp_total = temps_size  # compiler system temps
        zp_total += sum(shared_slots_zp.values())  # shared slots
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
        zp_budget = ZEROPAGE_SIZE - self.zp_start
        if zp_total > zp_budget:
            from errors import CompileError
            raise CompileError(
                f"Zero page overflow: {zp_total} bytes needed but only {zp_budget} bytes available "
                f"(ZP range ${self.zp_start:02X}-$FF)"
            )

        # Emit ZP usage summary
        zp_end = self.zp_start + zp_total - 1 if zp_total > 0 else self.zp_start
        self.emit(f"; ZP usage: {zp_total} of {zp_budget} bytes (${self.zp_start:02X}-${zp_end:02X}), {zp_budget - zp_total} free")

        # Step 3.5: STRUCT (non-pointer, non-array) variables - always go to BSS
        struct_vars: list[Symbol] = [s for s in all_vars
                       if not s.is_const and s.address is None
                       and not s.type.is_pointer and not s.is_array
                       and s.type.is_struct]

        bss_struct_vars: list[Symbol] = struct_vars  # All struct vars go to BSS

        
        # Step 4: ALL non-pointer ARRAYS must go to BSS segment (pointer arrays were handled in Step 1)
        array_vars: list[Symbol] = [
            s for s in all_vars
            if not s.is_const and s.address is None and s.is_array and not s.type.is_pointer
        ]

        pointer_array_bss: list[Symbol] = [
            s for s in all_vars
            if (not s.is_const and s.address is None and s.is_array and s.type.is_pointer and not s.in_zeropage)
        ]

        pointer_scalar_bss: list[Symbol] = [
            s for s in all_vars
            if (not s.is_const and s.address is None and not s.is_array and s.type.is_pointer and not s.in_zeropage)
        ]
        
        # Switch to BSS for overflow, struct vars, arrays, and BSS shared slots
        if bss_byte_vars or bss_word_vars or bss_long_vars or bss_struct_vars or array_vars or pointer_array_bss or pointer_scalar_bss or shared_slots_bss:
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
                        total_size: int = sym.get_total_array_size()
                        if total_size == 0:
                            self._raise_error(f"Array pointer '{sym.name}' has unknown size")
                        self.emit(f"{sym.asm_name()}:\t.res {total_size}")
            
            if array_vars:
                self.emit("; Array variables (BSS)")
                for sym in array_vars:
                    # Skip if already in shared slots
                    if not getattr(sym, 'shared_slot', None):
                        # Use the new get_total_array_size() method for multi-dimensional support
                        total_size: int = sym.get_total_array_size()
                        if total_size == 0:
                            # Fallback for old-style arrays without array_dims
                            size: int = sym.array_len if sym.array_len else 1
                            # Calculate element size based on type
                            if sym.type.is_struct and sym.type.struct_info:
                                element_size: int = sym.type.struct_info.size
                            elif sym.type.base == "WORD":
                                element_size = 2
                            elif sym.type.is_long:
                                element_size = 4
                            else:
                                element_size = 1
                            total_size: int = size * element_size
                        self.emit(f"{sym.asm_name()}:\t.res {total_size}")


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
                # Check if constant fits in target type
                self._check_constant_fits(val, sym.type, f"initialization of {sym.name}")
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
                src_t: SemType = self.tc_check(sym.init.expr).sem_type
                if not src_t.is_struct or src_t.is_pointer or src_t.base.upper() != sym.type.base.upper():
                    self._raise_error(f"Initializer of '{sym.name}' must be a '{sym.type.base}' value")
                self._gen_struct_copy(sym.asm_name(), sym.init.expr, sym.type.struct_info)
                return

            # Fallback: general expression (non-const), shared RHS evaluation
            self._emit_init_value(sym.asm_name(), sym.type, sym.init.expr)
            return

        if isinstance(sym.init, StringInit):
            content: str = sym.init.value
            str_len: int = len(content) + 1  # Include null terminator
            dest_var: str = sym.asm_name()
            is_word: bool = sym.type.base == "WORD"
            COPY_THRESHOLD = 8  # bytes; above this, call shared copy to save space
            
            # Optimized string copy using loop
            # For very short strings (1-2 chars), inline is better
            if str_len <= 3:
                # Inline for very short strings (no string data needed)
                for i, ch in enumerate(self._str_to_bytes(content)):
                    elem_offset: int = i * 2 if is_word else i
                    self.emit(f"\tLDA #${ch:02X}")
                    self.emit(f"\tSTA {dest_var}+{elem_offset}")
                    if is_word:
                        self.emit(f"\tLDX #$00")
                        self.emit(f"\tSTX {dest_var}+{elem_offset}+1")
                # Add null terminator
                term_offset: int = len(content) * (2 if is_word else 1)
                self.emit(f"\tLDA #$00")
                self.emit(f"\tSTA {dest_var}+{term_offset}")
                if is_word:
                    self.emit(f"\tLDX #$00")
                    self.emit(f"\tSTX {dest_var}+{term_offset}+1")
            else:
                # Use shared copy routine for larger strings
                if content not in self.string_literals:
                    self.string_id += 1
                    self.string_literals[content] = f"__STR_DATA_{self.string_id}"
                str_label = self.string_literals[content]

                copy_len: int = str_len * (2 if is_word else 1)

                # Set source and destination pointers (common to all paths below)
                def _emit_str_ptrs() -> None:
                    self.emit(f"\tLDA #<{str_label}")
                    self.emit(f"\tLDX #>{str_label}")
                    self.emit("\tSTA TMP0")
                    self.emit("\tSTX TMP0+1")
                    self.emit(f"\tLDA #<{dest_var}")
                    self.emit(f"\tLDX #>{dest_var}")
                    self.emit("\tSTA TMP2")
                    self.emit("\tSTX TMP2+1")

                if copy_len <= 255:
                    # Fits in 8-bit count: use COPY_BYTES
                    self.copy_bytes_needed = True
                    _emit_str_ptrs()
                    self.emit(f"\tLDX #{copy_len}")
                    self.emit("\tJSR COPY_BYTES")
                else:
                    # Longer than 255 bytes: use 16-bit copy routine
                    self.copy_bytes16_needed = True
                    _emit_str_ptrs()
                    self.emit(f"\tLDA #${copy_len & 0xFF:02X}")
                    self.emit("\tSTA TMP4")
                    self.emit(f"\tLDA #${(copy_len >> 8) & 0xFF:02X}")
                    self.emit("\tSTA TMP4+1")
                    self.emit("\tJSR COPY_BYTES16")
            return

        if isinstance(sym.init, ListInit):
            # Check if this is a struct (array or single)
            struct_info: StructInfo | None = sym.type.struct_info
            is_struct_type: bool = sym.type.is_struct and struct_info is not None
            
            if is_struct_type and struct_info is not None:
                assert struct_info is not None  # Help Pylance understand struct_info is not None
                struct_size: int = struct_info.size
                flattened_values: list = []

                def _flatten_init(values: list, out: list) -> None:
                    """Recursively flatten nested ListInit into a flat list of expressions."""
                    for v in values:
                        if isinstance(v, ListInit):
                            _flatten_init(v.values, out)
                        else:
                            out.append(v)

                if sym.is_array:
                    # Struct array: each element should be a ListInit
                    # Recursively flatten nested lists into a single sequence of values
                    for struct_init in sym.init.values:
                        if isinstance(struct_init, ListInit):
                            _flatten_init(struct_init.values, flattened_values)
                        else:
                            # Include declaration source info if available
                            info = self.global_decl_src.get(sym.name) if not sym.proc_name else self.local_decl_src.get((sym.proc_name, sym.name))
                            if info:
                                fname, line, col, _ = info
                                err = SemanticError(f"Expected ListInit for struct element, got {type(struct_init)}", line=line, col=col)
                                err.filename = fname
                                if self.source_lines:
                                    err.source_text = "\n".join(self.source_lines)
                                raise err
                            # Fall back to generic error attached to current stmt if possible
                            self._raise_error(f"Expected ListInit for struct element, got {type(struct_init)}")
                else:
                    # Single struct: recursively flatten any nested ListInit values
                    _flatten_init(sym.init.values, flattened_values)
                
                # Use field layout to correctly handle mixed-width struct fields
                # (byte, word, pointer, long) and array/nested sub-fields.
                is_const: bool = all(isinstance(ex, IntLiteral) for ex in flattened_values)
                dest_var: str = sym.asm_name()
                COPY_THRESHOLD = 8
                one_struct_layout: list[tuple[int, int]] = self._build_struct_init_layout(struct_info.fields)
                num_elements: int = len(sym.init.values) if sym.is_array else 1

                if is_const:
                    # Build the exact byte image of the struct(s) in memory order, then
                    # emit it either inline (LDA #byte / STA dest+offset) or via COPY_BYTES.
                    total_bytes_s: int = struct_size * num_elements
                    byte_arr: list[int] = [0] * total_bytes_s
                    slots_per_elem: int = len(one_struct_layout)
                    for elem_idx in range(num_elements):
                        base_s: int = elem_idx * struct_size
                        for slot_idx, (off, width) in enumerate(one_struct_layout):
                            iv = flattened_values[elem_idx * slots_per_elem + slot_idx]
                            n: int = iv.value  # type: ignore[attr-defined]  # always IntLiteral
                            byte_arr[base_s + off] = n & 0xFF
                            if width >= 2:
                                byte_arr[base_s + off + 1] = (n >> 8) & 0xFF
                            if width >= 4:
                                byte_arr[base_s + off + 2] = (n >> 16) & 0xFF
                                byte_arr[base_s + off + 3] = (n >> 24) & 0xFF

                    if total_bytes_s <= COPY_THRESHOLD:
                        # Inline: LDA #byte / STA dest+offset for every byte
                        for byte_offset, byte_val in enumerate(byte_arr):
                            self.emit(f"\tLDA #${byte_val:02X}")
                            self.emit(f"\tSTA {dest_var}+{byte_offset}")
                    else:
                        data_key: tuple[tuple[int, ...], str] = (tuple(byte_arr), "BYTE")
                        if data_key not in self.array_literals:
                            self.array_id += 1
                            self.array_literals[data_key] = f"__ARRAY_DATA_{self.array_id}"
                        arr_label: str = self.array_literals[data_key]
                        if total_bytes_s <= 255:
                            self.copy_bytes_needed = True
                            self.emit(f"\tLDA #<{arr_label}")
                            self.emit(f"\tLDX #>{arr_label}")
                            self.emit("\tSTA TMP0")
                            self.emit("\tSTX TMP0+1")
                            self.emit(f"\tLDA #<{dest_var}")
                            self.emit(f"\tLDX #>{dest_var}")
                            self.emit("\tSTA TMP2")
                            self.emit("\tSTX TMP2+1")
                            self.emit(f"\tLDX #{total_bytes_s}")
                            self.emit("\tJSR COPY_BYTES")
                        else:
                            self.copy_bytes16_needed = True
                            self.emit(f"\tLDA #<{arr_label}")
                            self.emit(f"\tLDX #>{arr_label}")
                            self.emit("\tSTA TMP0")
                            self.emit("\tSTX TMP0+1")
                            self.emit(f"\tLDA #<{dest_var}")
                            self.emit(f"\tLDX #>{dest_var}")
                            self.emit("\tSTA TMP2")
                            self.emit("\tSTX TMP2+1")
                            self.emit(f"\tLDA #${total_bytes_s & 0xFF:02X}")
                            self.emit("\tSTA TMP4")
                            self.emit(f"\tLDA #${(total_bytes_s >> 8) & 0xFF:02X}")
                            self.emit("\tSTA TMP4+1")
                            self.emit("\tJSR COPY_BYTES16")
                else:
                    # Non-const: gen_expr per slot, store using actual field offsets/widths.
                    # gen_expr leaves low byte in A and (for WORD/pointer) high byte in X.
                    full_layout: list[tuple[int, int]] = []
                    for k in range(num_elements):
                        full_layout.extend((struct_size * k + off, w) for off, w in one_struct_layout)
                    for ex, (offset, width) in zip(flattened_values, full_layout):
                        self.gen_expr(ex)
                        self.emit(f"\tSTA {dest_var}+{offset}")
                        if width >= 2:
                            self.emit(f"\tSTX {dest_var}+{offset+1}")
                return
            
            # Regular (non-struct) array; values folded first (-1, constant names / expressions)
            _symtab_li = cast(SymbolTable, self.current_symtab)

            def _flatten_values(vals: list) -> list:
                """Nested lists of a multidimensional array, row-major."""
                out: list = []
                for v in vals:
                    if isinstance(v, ListInit):
                        out.extend(_flatten_values(v.values))
                    else:
                        out.append(v)
                return out

            init_values: list[Expr] = [fold_expr(subst_const(ex, _symtab_li))
                                       for ex in _flatten_values(sym.init.values)]
            is_const_array: bool = all(isinstance(ex, IntLiteral) for ex in init_values)
            
            if not is_const_array:
                # Non-constant values - evaluate each element (shared evaluation) and store
                elem_w: int = 4 if sym.type.is_long else (
                    2 if (sym.type.base == "WORD" or sym.type.is_pointer) else 1)
                elem_type = SemType(sym.type.base, sym.type.is_pointer)
                for i, ex in enumerate(init_values):
                    self._emit_init_value(self._label_plus(sym.asm_name(), i * elem_w), elem_type, ex)
                return

            # Constant array - optimize with loop copy
            # Type narrowing: we've verified all elements are IntLiteral above
            values: list[int] = [ex.value for ex in init_values if isinstance(ex, IntLiteral)]
            array_len: int = len(values)
            is_long: bool = sym.type.is_long
            is_word: bool = (sym.type.base == "WORD" or sym.type.is_pointer) and not is_long
            dest_var: str = sym.asm_name()
            COPY_THRESHOLD = 8  # bytes; above this, call shared copy to save space

            # For very short arrays (1-2 elements), inline is better
            if array_len <= 2:
                # Inline for very short arrays
                elem_w2: int = 4 if is_long else (2 if is_word else 1)
                for i, v in enumerate(values):
                    self._emit_const_bytes_to_addr(self._label_plus(dest_var, i * elem_w2), v, elem_w2)
            else:
                # Use loop for longer arrays
                # Create unique key for this array data
                data_type_key: str = "LONG" if is_long else ("WORD" if is_word else "BYTE")
                data_key: tuple[tuple[int, ...], str] = (tuple(values), data_type_key)
                if data_key not in self.array_literals:
                    self.array_id += 1
                    self.array_literals[data_key] = f"__ARRAY_DATA_{self.array_id}"

                arr_label = self.array_literals[data_key]
                elem_size: int = 4 if is_long else (2 if is_word else 1)
                total_bytes: int = array_len * elem_size

                if total_bytes > 255:
                    # Large array: use 16-bit copy routine
                    self.copy_bytes16_needed = True
                    self.emit(f"\t; Copy array [{', '.join(str(v) for v in values[:5])}{'...' if len(values) > 5 else ''}] ({array_len} elements, {total_bytes} bytes)")
                    self.emit(f"\tLDA #<{arr_label}")
                    self.emit(f"\tLDX #>{arr_label}")
                    self.emit("\tSTA TMP0")
                    self.emit("\tSTX TMP0+1")
                    self.emit(f"\tLDA #<{dest_var}")
                    self.emit(f"\tLDX #>{dest_var}")
                    self.emit("\tSTA TMP2")
                    self.emit("\tSTX TMP2+1")
                    self.emit(f"\tLDA #${total_bytes & 0xFF:02X}")
                    self.emit("\tSTA TMP4")
                    self.emit(f"\tLDA #${(total_bytes >> 8) & 0xFF:02X}")
                    self.emit("\tSTA TMP4+1")
                    self.emit("\tJSR COPY_BYTES16")
                elif total_bytes > COPY_THRESHOLD:
                    # Medium array (9-255 bytes): use shared 8-bit copy routine
                    self.copy_bytes_needed = True
                    self.emit(f"\t; Copy array [{', '.join(str(v) for v in values[:5])}{'...' if len(values) > 5 else ''}] ({array_len} elements, {total_bytes} bytes)")
                    self.emit(f"\tLDA #<{arr_label}")
                    self.emit(f"\tLDX #>{arr_label}")
                    self.emit("\tSTA TMP0")
                    self.emit("\tSTX TMP0+1")
                    self.emit(f"\tLDA #<{dest_var}")
                    self.emit(f"\tLDX #>{dest_var}")
                    self.emit("\tSTA TMP2")
                    self.emit("\tSTX TMP2+1")
                    self.emit(f"\tLDX #{total_bytes}")
                    self.emit("\tJSR COPY_BYTES")
                else:
                    # Small array (3-8 bytes, BYTE/WORD only — LONG arrays with 3+ elems always > 8 bytes)
                    self.emit(f"\t; Copy array [{', '.join(str(v) for v in values[:5])}{'...' if len(values) > 5 else ''}] ({array_len} elements)")
                    self.emit(f"\tLDX #$00")
                    copy_loop: str = self.new_label("ARR_COPY")
                    self.emit(f"{copy_loop}:")
                    self.emit(f"\tLDA {arr_label},X")
                    self.emit(f"\tSTA {dest_var},X")
                    if is_word:
                        self.emit(f"\tLDA {arr_label}+1,X")
                        self.emit(f"\tSTA {dest_var}+1,X")
                        self.emit(f"\tINX")
                    self.emit(f"\tINX")
                    self.emit(f"\tCPX #{total_bytes}")
                    self.emit(f"\tBNE {copy_loop}")
            return

        self._raise_error("Complex initializer pattern not supported")


    _EQUATE_ALIGN: int = 24  # column for '=' in equate lines

    def emit_equate(self, name: str, value: str) -> None:
        """Emit an aligned equate: NAME = VALUE with padding to align '='."""
        pad = max(1, self._EQUATE_ALIGN - len(name))
        self.emit(f"{name}{' ' * pad}= {value}")

    def emit(self, line: str) -> None:
        """Append an assembly line to the output buffer.
        Rewrites internal names and tracks usage.
        """
        line = self._rewrite_internal_names(line)
        if not self._in_asm_block and line.startswith("\t") and "+" in line:
            line = self._canonical_offsets(line)
        if self._volatile_access and self._INDIRECT_RE.match(line):
            line = f"{line}\t{VOLATILE_MARK}"
        self.code.append(line)
        # Track frequency for ZP prioritization
        self._track_local_access_frequency(line)

    def _track_local_access_frequency(self, line: str) -> None:
        """Track load/store frequency for ZP prioritization.
        Only tracks scalar locals (not arrays, fixed-address, or pointers)."""
        # Detect LDA/STA/LDX/STX/LDY/STY operations on local variable references
        # Pattern: instruction _PROCNAME_LOCALNAME[+offset] or instruction (_PROCNAME_LOCALNAME[,Y])
        import re
        
        # Match main instruction operand patterns
        # Format: STA _PROCNAME_LOCALNAME or STA _PROCNAME_LOCALNAME+1 or LDA (_ptr),Y
        pattern = r'\s+(LDA|STA|LDX|STX|LDY|STY)\s+([_A-Z0-9]+)'
        match = re.search(pattern, line)
        if not match:
            return
        
        operand = match.group(2)
        # Skip system temps and registers
        sys_names = ("MATH_STACK", "MATH0", "MATH1", "TMP0", "TMP1", "TMP2", "TMP3", "TMP4", "TMP5")
        sys_prefixed = {self._internal_name_map.get(name, name) for name in sys_names}
        if operand in (sys_prefixed | {"A", "X", "Y"}):
            return
        
        # Extract _PROCNAME_LOCALNAME from operand (strip +1, etc.)
        base_operand = operand.split('+')[0].split(',')[0]
        if not base_operand.startswith('_') or base_operand.count('_') < 2:
            return
        
        # Parse _PROCNAME_LOCALNAME or __PROCNAME_LOCALNAME → (PROCNAME, LOCALNAME)
        trimmed = base_operand.lstrip('_')
        parts = trimmed.split('_', 1)
        if len(parts) < 2:
            return
        
        proc_name, local_name = parts[0], parts[1]
        local_id = f"{proc_name}::{local_name}"
        
        # Verify this is a real local scalar (not array, not port, not fixed-address)
        try:
            sym = self.current_symtab.lookup(local_name)
            if sym and not sym.is_array and not sym.is_port and sym.address is None and sym.proc_name:
                # Track this access (combined load/store frequency)
                self.local_access_frequency[local_id] = self.local_access_frequency.get(local_id, 0) + 1
        except:
            pass  # Symbol not found or lookup failed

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

    def _raise_error(self, msg: str) -> NoReturn:
        """Helper for raise error.
        Internal helper used during code generation.
        """
        # Attach line/col and source text for better error output
        from errors import SemanticError
        if self.current_stmt_info:
            fname, line, col, _ = self.current_stmt_info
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

    # True when loading expr into A (/X) emits only loads (no TMP0, no math routine).
    def _is_plain_load(self, expr: Expr) -> bool:
        """Constants, scalar variables and addressable elements / fields (index in Y/X)."""
        if self._try_eval_const(expr) is not None:
            return True
        if isinstance(expr, Identifier):
            try:
                sym: Symbol = self.current_symtab.lookup(expr.name)
            except KeyError:
                return False
            return not sym.is_array and not (sym.type.is_struct and not sym.type.is_pointer)
        try:
            t: SemType = self.tc_check(expr).sem_type
        except SemanticError:
            return False
        if t.is_struct and not t.is_pointer:
            return False
        if t.width == 1 and not t.is_pointer:
            return self._byte_mem_operand(expr) is not None
        return self._wide_operand_bytes(expr, 2 if t.is_pointer else t.width) is not None

    def _simple_byte_operand(self, rhs: 'Expr', is_16bit: bool) -> 'str | None':
        """Return a CMP-ready operand string if rhs is a trivial 8-bit source.

        Returns an immediate string (``#value`` or ``#_SYMNAME``) or a memory
        address string (``_SYMNAME``) when rhs is:
          * an IntLiteral in 8-bit context, or
          * a non-array, non-pointer, non-volatile BYTE Identifier.

        Returns None when is_16bit is True or rhs is any other expression form.
        Used by _gen_relational and _emit_relational_branch_impl to avoid
        spilling the right operand to TMP0 for simple byte comparisons.
        """
        if is_16bit:
            return None
        if isinstance(rhs, IntLiteral):
            return f"#{rhs.value & 0xFF}"
        if isinstance(rhs, Identifier):
            sym: Symbol = self.current_symtab.lookup(rhs.name)
            if sym.is_array or sym.address is not None:
                return None
            if sym.type.is_pointer or sym.type.base != "BYTE":
                return None
            if sym.is_volatile:
                return None
            # Use immediate for const scalars, memory operand for variables.
            return self._sym_operand(sym, low_byte=True)
        return None

    def _gen_literal(self, expr: IntLiteral) -> None:
        """Generate literal.
        Internal helper used during code generation.
        """
        t: ExprType = self.tc_check(expr)
        val: int = expr.value
        self.emit(f"\tLDA #${val & 0xFF:02X}")
        # Set X = high byte when needed; skip for byte-return ABI in return context
        if t.sem_type.base == "WORD" or t.sem_type.is_pointer or self.force_word_result:
            self.emit(f"\tLDX #${(val >> 8) & 0xFF:02X}")
        elif t.sem_type.is_long:
            # LONG literal: load all 4 bytes into MATH0 (LONG convention)
            self.emit("\tSTA MATH0")
            self.emit(f"\tLDA #${(val >> 8) & 0xFF:02X}")
            self.emit("\tSTA MATH0+1")
            self.emit(f"\tLDA #${(val >> 16) & 0xFF:02X}")
            self.emit("\tSTA MATH0+2")
            self.emit(f"\tLDA #${(val >> 24) & 0xFF:02X}")
            self.emit("\tSTA MATH0+3")
        elif not self.suppress_byte_return_x:
            # Skip clearing X when assigning to a BYTE target
            target_is_byte: None | bool = (self.assign_target_type and
                            hasattr(self.assign_target_type, 'base') and
                            self.assign_target_type.base == "BYTE" and
                            not getattr(self.assign_target_type, 'is_pointer', False))
            if not target_is_byte:
                self.emit("\tLDX #$00")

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
        content: str = expr.value
        if content not in self.string_literals:
            self.string_id += 1
            self.string_literals[content] = f"__STR_DATA_{self.string_id}"
        label: str = self.string_literals[content]
        self._load_sym_addr(label)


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
        elif sym.array_len:
            # 1D array (backward compat)
            return [sym.array_len]
        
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
    # (/ % >> anywhere in the arithmetic tree) — such expressions cannot be narrowed.
    @staticmethod
    def _expr_has_high_to_low_op(expr: Expr) -> bool:
        """Only the arithmetic tree is inspected (not subscripts or call arguments)."""
        if isinstance(expr, BinaryExpr):
            if expr.op in (BinOp.DIV, BinOp.MOD, BinOp.RSHIFT):
                return True
            if expr.op in (BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR,
                           BinOp.LSHIFT):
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
        """Only the arithmetic tree is inspected (not subscripts or call arguments)."""
        if isinstance(expr, BinaryExpr):
            if expr.op in (BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.LSHIFT):
                return True
            if expr.op in (BinOp.DIV, BinOp.MOD, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.RSHIFT):
                return CodeGen._expr_may_overflow(expr.left) or CodeGen._expr_may_overflow(expr.right)
            return False
        if isinstance(expr, UnaryExpr) and expr.op in (UnOp.NEG, UnOp.BNOT):
            return True
        return False

    # Evaluate an array index for the pointer (TMP0) paths: A (BYTE) or A/X (WORD).
    def _gen_index_value(self, index: Expr) -> bool:
        """Returns True when A/X hold a 16-bit index.  A BYTE index containing + / - is
        computed in 16 bits (addition and subtraction are promoted symmetrically, like in
        WORD contexts); a plain BYTE index is zero-extended (X = 0)."""
        t: SemType = self.tc_check(index).sem_type
        is_word: bool = t.base != "BYTE" or t.is_pointer
        promote: bool = not is_word and self._expr_may_overflow(index)
        saved = (self.assign_target_type, self.suppress_byte_return_x, self.force_word_result)
        self.assign_target_type = None
        self.suppress_byte_return_x = False
        self.force_word_result = promote
        try:
            self.gen_expr(index)
        finally:
            self.assign_target_type, self.suppress_byte_return_x, self.force_word_result = saved
        return is_word or promote

    # (A or A/X) * constant n → A (low) / X (high).
    def _gen_index_multiply(self, n: int, offset_fits_byte: bool = False, word_index: bool = False) -> None:
        """word_index: the operand is 16-bit (A/X), otherwise only A is valid.
        offset_fits_byte: only 8 bits of the product matter (X = 0).

        Horner's scheme over the bits of n (from the highest one): shift the partial result
        left, add the operand for every set bit.  Multiples of 256 are byte moves.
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
                bits: str = bin(n & 0xFF)[3:]
                if "1" in bits:
                    self.emit("\tSTA TMP3")
                for b in bits:
                    self.emit("\tASL A")
                    if b == "1":
                        self.emit("\tCLC")
                        self.emit("\tADC TMP3")
            self.emit("\tLDX #$00")
            return
        if n & 0xFF == 0:
            # x * (m * 256): the low byte of x * m becomes the high byte
            if (n >> 8) & 0xFF != 1:
                self._gen_index_multiply((n >> 8) & 0xFF, offset_fits_byte=True)
            self.emit("\tTAX")
            self.emit("\tLDA #$00")
            return
        bits = bin(n)[3:]
        if bits == "0" and not word_index:
            # BYTE * 2
            skip: str = self.new_label("NO_CARRY")
            self.emit("\tLDX #$00")
            self.emit("\tASL A")
            self.emit(f"\tBCC {skip}")
            self.emit("\tINX")
            self.emit(f"{skip}:")
            return
        may_wrap: bool = word_index or n * 255 > 0xFFFF     # then ROL may leave the carry set
        if "1" in bits:
            self.emit("\tSTA TMP3")
            if word_index:
                self.emit("\tSTX TMP3+1")
        if word_index:
            self.emit("\tSTX TMP4")
        else:
            self._stz_keep_a("TMP4")
        for b in bits:
            self.emit("\tASL A")
            self.emit("\tROL TMP4")
            if b == "0":
                continue
            if may_wrap:
                self.emit("\tCLC")
            self.emit("\tADC TMP3")
            if word_index:
                self.emit("\tTAX")
                self.emit("\tLDA TMP4")
                self.emit("\tADC TMP3+1")
                self.emit("\tSTA TMP4")
                self.emit("\tTXA")
            else:
                skip = self.new_label("NO_CARRY")
                self.emit(f"\tBCC {skip}")
                self.emit("\tINC TMP4")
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

    def _try_eval_const(self, expr: Expr) -> "int | None":
        """Try to evaluate expr as a compile-time integer constant.
        Returns the integer value if successful, or None if expr is not a constant.
        Uses the semantic constant evaluator which resolves const identifiers, enum
        members, LOW/HIGH/SIZEOF calls, and arithmetic on any of the above.
        """
        try:
            return int(eval_const_expr(expr, self.current_symtab))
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

    # (base_label, element_width) for a small 1-D array (used by loop strength reduction checks).
    def _indexed_array_base(self, sym: Symbol) -> tuple[str, int] | None:
        """1-D view of _small_array_layout."""
        lay = self._small_array_layout(sym)
        if lay is None or len(lay[2]) != 1:
            return None
        return lay[0], lay[1]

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
        if (not sym.is_array or sym.is_const or sym.is_port or not sym.type.is_struct
                or sym.type.is_pointer or sym.type.struct_info is None):
            return None
        dims: list = self._get_array_dimensions_for_codegen(sym)
        if len(dims) != 1 or dims[0] is None:
            return None
        size: int = sym.type.struct_info.size
        if dims[0] * size > 256:
            return None
        width: int = field_t.width
        if width not in (1, 2, 4):
            return None
        c: int | None = self._try_eval_const(base.index)
        if c is not None:
            return sym.asm_name(), width, c * size + field_off, None, 1, sym
        if not self._is_byte_index(base.index):
            return None
        return sym.asm_name(), width, field_off, base.index, size, sym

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
        """Check the semantic type of an index expression."""
        try:
            t: SemType = self.tc_check(expr).sem_type
        except SemanticError:
            return False
        return t.base == "BYTE" and not t.is_pointer and not t.is_struct

    # True when the BYTE index is loaded with a single LDX/LDY (A untouched).
    def _index_is_plain_ldy(self, index: Expr | None, scale: int) -> bool:
        """Plain scalar BYTE variable used with scale 1."""
        if index is None or scale != 1 or not isinstance(index, Identifier):
            return False
        try:
            isym: Symbol = self.current_symtab.lookup(index.name)
        except KeyError:
            return False
        return not isym.is_array and not isym.type.is_struct

    # Evaluate a BYTE index expression into X or Y, multiplied by a constant scale (8-bit result).
    def _emit_index_to_reg(self, index: Expr, scale: int, reg: str = "Y") -> None:
        """Leaves reg = index * scale (8-bit).  Clobbers A (and for scales that are not
        powers of two also X, TMP3, TMP4) unless the index is a plain BYTE variable and
        scale is 1 (then only LDX/LDY is emitted)."""
        cache_key = self._index_cache_key(index, scale)
        if cache_key is not None and self._index_reg_holds(reg, cache_key):
            return  # reg still holds index*scale from an earlier access
        self._emit_index_to_reg_uncached(index, scale, reg)
        if cache_key is not None:
            self._idx_reg_cache[reg] = (cache_key, len(self.code), self.code[-1] if self.code else None)

    # Emit the index computation (no cache lookup).
    def _emit_index_to_reg_uncached(self, index: Expr, scale: int, reg: str) -> None:
        """See _emit_index_to_reg."""
        if self._index_is_plain_ldy(index, scale):
            isym: Symbol = self.current_symtab.lookup(cast(Identifier, index).name)
            self.emit(f"\tLD{reg} {self._sym_operand(isym, low_byte=True)}")
            return
        saved = (self.assign_target_type, self.suppress_byte_return_x, self.force_word_result)
        self.assign_target_type = None
        self.suppress_byte_return_x = True
        self.force_word_result = False
        try:
            self.gen_expr(index)
        finally:
            self.assign_target_type, self.suppress_byte_return_x, self.force_word_result = saved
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
        r"__ZAP_(then|else|endif|REL_ELSE_TMP|REL_TRUE|REL_END|while_body|endwhile|cond_next|cond_true|"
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
                reached: bool = state != "dead" or lbl in preds
                ok: bool = (state != "invalid" and preds.get(lbl, True)
                            and not self._label_is_referenced(lbl, upto=pos))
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
            self._emit_index_to_reg(var, scale, "Y")
            suffix = ",Y"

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
    def _wide_operand_bytes(self, expr: Expr, width: int,
                            allow_volatile: bool = False) -> tuple[list[str], tuple[Expr, int] | None] | None:
        """Returns (operands, index): operands are '#$xx' or 'label+k' strings; when index
        (var, scale) is not None they contain '{R}' to be replaced by the index register.
        Handles constants, scalar variables, fields of struct variables and elements /
        fields of small arrays.  None when the value needs evaluation."""
        c: int | None = self._try_eval_const(expr)
        if c is not None:
            return [f"#${(c >> (8 * k)) & 0xFF:02X}" for k in range(width)], None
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
                return None
            label, ew, eoff, var, scale, asym = acc
            if not allow_volatile and (asym.is_volatile or asym.address is not None):
                return None
            sfx: str = "" if var is None else ",{R}"
            ops = [self._label_plus(label, eoff + k) + sfx if k < ew else "#$00" for k in range(width)]
            return ops, (None if var is None else (var, scale))
        return None

    # True when evaluating a BYTE index changes only A, X, TMP3 and TMP4 (not Y, MATH0, TMP0-2).
    def _is_plain_index_expr(self, index: Expr) -> bool:
        """Variables and constants combined with + - & | ^ and multiplication by a constant
        that needs no runtime routine."""
        if self._try_eval_const(index) is not None or isinstance(index, Identifier):
            return True
        if not isinstance(index, BinaryExpr):
            return False
        n: int | None = self._try_eval_const(index.right)
        if index.op == BinOp.MUL:
            return n is not None and 0 < n < 256 and bin(n).count("1") <= 3 and self._is_plain_index_expr(index.left)
        return index.op in self._WIDE_ALU and self._direct_operand(index.right) is not None and self._is_plain_index_expr(index.left)

    # Assign index registers (Y first, then X) to up to two distinct index specs; emit their loads.
    def _setup_wide_indices(self, specs: list[tuple[Expr, int] | None]) -> list[str] | None:
        """Returns the register name per spec ('' when not indexed) or None if > 2 distinct
        indices are needed or the second one would destroy the first.  Y is computed first."""
        distinct: list[tuple[Expr, int]] = []
        for sp in specs:
            if sp is not None and not any(sp[0] is d[0] and sp[1] == d[1] for d in distinct):
                distinct.append(sp)
            elif sp is not None and self._expr_has_calls(sp[0]):
                return None     # a[f()] op= e is a[f()] = a[f()] op e: two calls
        if len(distinct) == 2 and not self._is_plain_index_expr(distinct[1][0]):
            distinct.reverse()
        if len(distinct) > 2 or len(distinct) == 2 and not self._is_plain_index_expr(distinct[1][0]):
            return None
        regs: dict[int, str] = {}
        for n, sp in enumerate(distinct):
            reg: str = "Y" if n == 0 else "X"
            self._emit_index_to_reg(sp[0], sp[1], reg)
            regs[id(sp)] = reg
        out: list[str] = []
        for sp in specs:
            if sp is None:
                out.append("")
            else:
                match = next(d for d in distinct if sp[0] is d[0] and sp[1] == d[1])
                out.append(regs[id(match)])
        return out

    # WORD/LONG assignment without MATH0: byte copy, or inline + - & | ^ of addressable operands.
    def _try_wide_assign(self, lhs: Expr, lhs_t: ExprType, rhs: Expr) -> bool:
        """Inline arithmetic only for WORD/LONG-typed results (BYTE-result expressions keep
        their existing width rules) and never for pointer arithmetic (element scaling)."""
        t: SemType = lhs_t.sem_type
        if t.is_struct and not t.is_pointer:
            return False
        width: int = 2 if t.is_pointer else t.width
        if width not in (2, 4):
            return False
        if self._emit_wide_copy(lhs, rhs, width):
            return True
        if t.is_pointer or not isinstance(rhs, BinaryExpr) or rhs.op not in self._WIDE_ALU:
            return False
        try:
            types = [self.tc_check(x) for x in (rhs, rhs.left, rhs.right)]
        except SemanticError:
            return False
        if any(x.sem_type.is_pointer or x.sem_type.is_struct or x.kind == ExprKind.ADDR for x in types):
            return False
        if types[0].sem_type.width < 2:
            return False
        return self._emit_wide_alu(lhs, rhs, width)

    # True when a source byte would be read after the same cell was written as an earlier
    # destination byte (partially overlapping union fields) — byte-wise code would be wrong.
    @staticmethod
    def _wide_overlap_conflict(d_ops: list[str], srcs: list[list[str]]) -> bool:
        """Exact-operand check; indexed operands with different registers never overlap
        partially (array elements are aligned)."""
        for src in srcs:
            for k, o in enumerate(src):
                if not o.startswith("#") and o in d_ops[:k]:
                    return True
        return False

    # Copy an addressable value into an addressable destination byte by byte (no MATH0).
    def _emit_wide_copy(self, dst_expr: Expr, src_expr: Expr, width: int) -> bool:
        """dst = src for width 2 or 4 (zero-extension of narrower sources).  False when
        one side is not addressable."""
        dst = self._wide_operand_bytes(dst_expr, width, allow_volatile=True)
        if dst is None or dst[0][0].startswith("#"):
            return False
        return self._emit_wide_store(dst, src_expr, width)

    # Store an addressable source into destination operands (see _wide_operand_bytes).
    def _emit_wide_store(self, dst: tuple[list[str], tuple[Expr, int] | None], src_expr: Expr, width: int) -> bool:
        """Shared by assignments and memory parameters of calls."""
        src = self._wide_operand_bytes(src_expr, width, allow_volatile=True)
        if src is None:
            return False
        if src[1] is not None and dst[1] is not None and not (src[1][0] is dst[1][0] and src[1][1] == dst[1][1]):
            pass  # two different index registers: elements are aligned, no partial overlap
        elif self._wide_overlap_conflict(dst[0], [src[0]]):
            return False
        regs = self._setup_wide_indices([src[1], dst[1]])
        if regs is None:
            return False
        s_ops = [o.replace("{R}", regs[0]) for o in src[0]]
        d_ops = [o.replace("{R}", regs[1]) for o in dst[0]]
        last: str | None = None
        for k in range(width):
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

    # dst = a op b inline for width 2/4 when all three are addressable (no ADD32 / MATH0).
    def _emit_wide_alu(self, dst_expr: Expr, rhs: BinaryExpr, width: int) -> bool:
        """CLC / LDA a+k / ADC b+k / STA d+k for k = 0..width-1 (carry chains through)."""
        if rhs.op not in self._WIDE_ALU:
            return False
        dst = self._wide_operand_bytes(dst_expr, width, allow_volatile=False)
        a = self._wide_operand_bytes(rhs.left, width)
        b = self._wide_operand_bytes(rhs.right, width)
        if dst is None or a is None or b is None or dst[0][0].startswith("#"):
            return False
        if self._wide_overlap_conflict(dst[0], [a[0], b[0]]):
            return False
        regs = self._setup_wide_indices([a[1], b[1], dst[1]])
        if regs is None:
            return False
        a_ops = [o.replace("{R}", regs[0]) for o in a[0]]
        b_ops = [o.replace("{R}", regs[1]) for o in b[0]]
        d_ops = [o.replace("{R}", regs[2]) for o in dst[0]]
        carry_op, alu = self._WIDE_ALU[rhs.op]
        if carry_op:
            self.emit(f"\t{carry_op}")
        for k in range(width):
            self.emit(f"\tLDA {a_ops[k]}")
            self.emit(f"\t{alu} {b_ops[k]}")
            self.emit(f"\tSTA {d_ops[k]}")
        return True

    # Truth test of an addressable WORD/LONG value: LDA b0 / ORA b1 ... (Z set when zero).
    def _emit_wide_or_test(self, expr: Expr, width: int) -> bool:
        """False when the value is not addressable."""
        ops = self._wide_operand_bytes(expr, width)
        if ops is None:
            return False
        regs = self._setup_wide_indices([ops[1]])
        if regs is None:
            return False
        o = [x.replace("{R}", regs[0]) for x in ops[0]]
        self.emit(f"\tLDA {o[0]}")
        for k in range(1, width):
            self.emit(f"\tORA {o[k]}")
        return True

    # Wide (WORD/LONG) relational branch with addressable operands, compared byte by byte.
    def _emit_wide_relational_branch(self, cond: BinaryExpr, width: int, *, lbl_true: str, lbl_false: str) -> bool:
        """EQ/NE: byte compares (high → low).  <, >=, >, <=: compare from the most
        significant byte, decide on the first difference (CMP sets C/Z)."""
        left = self._wide_operand_bytes(cond.left, width)
        right = self._wide_operand_bytes(cond.right, width)
        if left is None or right is None:
            return False
        if left[0][0].startswith("#") and right[0][0].startswith("#"):
            return False  # both constant: let constant folding / generic code handle it
        regs = self._setup_wide_indices([left[1], right[1]])
        if regs is None:
            return False
        l_ops = [o.replace("{R}", regs[0]) for o in left[0]]
        r_ops = [o.replace("{R}", regs[1]) for o in right[0]]
        self._emit_wide_compare_ops(cond.op, l_ops, r_ops, lbl_true=lbl_true, lbl_false=lbl_false)
        return True

    # Compare two multi-byte values given as byte operands (low → high) and branch.
    def _emit_wide_compare_ops(self, op: BinOp, l_ops: list[str], r_ops: list[str], *,
                               lbl_true: str, lbl_false: str) -> None:
        """EQ/NE: byte compares (high → low).  <, >=, >, <=: compare from the most
        significant byte, decide on the first difference (CMP sets C/Z).  Unsigned."""
        width: int = len(l_ops)
        order = list(range(width - 1, -1, -1))
        if op in (BinOp.EQ, BinOp.NE):
            lbl_ne: str = lbl_true if op == BinOp.NE else self.new_label("REL_ELSE_TMP")
            for k in order:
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
        for k in order[:-1]:
            self.emit(f"\tLDA {l_ops[k]}")
            self.emit(f"\tCMP {r_ops[k]}")
            self.emit(f"\tBNE {lbl_decide}")
        self.emit(f"\tLDA {l_ops[0]}")
        self.emit(f"\tCMP {r_ops[0]}")
        self.emit(f"{lbl_decide}:")
        if op == BinOp.LT:
            self.emit(f"\tBCC {lbl_true}")
            self.emit(f"\tJMP {lbl_false}")
        elif op == BinOp.GE:
            self.emit(f"\tBCS {lbl_true}")
            self.emit(f"\tJMP {lbl_false}")
        elif op == BinOp.GT:
            lbl_le: str = self.new_label("REL_ELSE_TMP")
            self.emit(f"\tBEQ {lbl_le}")
            self.emit(f"\tBCS {lbl_true}")
            self.emit(f"{lbl_le}:")
            self.emit(f"\tJMP {lbl_false}")
        else:  # LE
            self.emit(f"\tBCC {lbl_true}")
            self.emit(f"\tBEQ {lbl_true}")
            self.emit(f"\tJMP {lbl_false}")

    # Load byte k of a small-array element into A (used by low()/high()).
    def _emit_small_array_byte(self, acc: tuple[str, int, int, Expr | None, int, Symbol], k: int) -> None:
        """LDA label+off+k[,Y] — only the requested byte is read."""
        label, _width, off, var, scale, _sym = acc
        if var is None:
            self.emit(f"\tLDA {self._label_plus(label, off + k)}")
        else:
            self._emit_index_to_reg(var, scale, "Y")
            self.emit(f"\tLDA {self._label_plus(label, off + k)},Y")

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
        zp_reg: str = "X" if sym.in_zeropage else "Y"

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
            emit_byte_copy(src, addr_for(zp_reg), allow_stz=(zp_reg == "X"))
            return True

        # --- computed value ---
        if width in (2, 4) and self._try_wide_assign(lhs, lhs_t, rhs):
            return True
        if width == 1:
            self._gen_store_value(lhs_t, rhs, rhs_t)
            _ck = self._index_cache_key(var, scale)
            if self._index_is_plain_ldy(var, scale) or (_ck is not None and self._index_reg_holds(zp_reg, _ck)):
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
        """Return an assembler address expression label+off."""
        if off == 0:
            return label
        return f"{label}+{off}" if off > 0 else f"{label}-{-off}"

    # ---- Memory locations: elements, fields, pointed-to data -----------------------------
    #
    # _analyse_location splits an access into base + constant offset + index terms,
    # _gen_location emits the address computation and returns where the data can be reached,
    # _emit_location_load / _emit_location_store move the value.  Index expressions are always
    # evaluated before anything is kept in a temporary, so they may contain calls.

    # Size of one element of an array field.
    def _field_element_size(self, f: StructFieldInfo) -> int:
        """Pointers take 2 bytes, structs their size."""
        if not f.is_pointer and f.base_type.upper() not in ("BYTE", "WORD", "LONG"):
            info: StructInfo | None = self.struct_registry.lookup(f.base_type) if self.struct_registry else None
            if info is None:
                self._raise_error(f"Struct '{f.base_type}' not found")
            return info.size
        return 2 if f.is_pointer else SemType(f.base_type.upper(), False).width

    # Declaration of the struct field a FieldAccess refers to.
    def _field_info(self, expr: FieldAccess) -> StructFieldInfo:
        """Raises a compile error for an unknown field."""
        obj_t: SemType = self.tc_check(expr.object).sem_type
        info: StructFieldInfo | None = obj_t.struct_info.get_field(expr.field) if obj_t.struct_info else None
        if info is None:
            self._raise_error(f"Field '{expr.field}' not found in struct '{obj_t.base}'")
        return info

    # Address of an object as (label, pointer, offset, terms).
    def _analyse_location(self, expr: Expr) -> tuple[str | None, Expr | None, int, list[tuple[Expr, int]]]:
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
            indices, base = self._collect_subscript_indices(expr)
            dims: list
            if isinstance(base, FieldAccess):
                field: StructFieldInfo = self._field_info(base)
                dims, size = list(field.array_sizes or []), self._field_element_size(field)
                label, pointer, off, terms = self._analyse_location(base)
            else:
                asym: Symbol = self.current_symtab.lookup(base.name)
                size = self._calculate_element_width(asym)
                if asym.is_array:
                    dims = list(asym.array_dims or [asym.array_len])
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
                n: int | None = self._try_eval_const(index)
                if n is not None:
                    off += n * scale
                else:
                    terms.append((index, scale))
            return label, pointer, off, terms
        return None, expr, 0, []        # struct-returning call: its value is the address

    # Address given by a pointer-valued expression, in the form of _analyse_location.
    def _analyse_pointer(self, expr: Expr) -> tuple[str | None, Expr | None, int, list[tuple[Expr, int]]]:
        """@x, p + n, p - const and array names are taken apart, anything else is evaluated."""
        if isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF:
            return self._analyse_location(expr.expr)
        if isinstance(expr, Identifier) and self.current_symtab.lookup(expr.name).is_array:
            return self._analyse_location(expr)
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
    def _gen_location(self, expr: Expr, width: int) -> tuple[str, str, int]:
        """'abs': label name + offset; 'ptr': (name),Y with Y = offset .. offset + width - 1;
        'yind': (name),Y, Y is loaded; 'xind': (name,X), X is loaded.  The last two only for
        single bytes.  Pointers that are not zero-page variables are copied to TMP0."""
        label, pointer, off, terms = self._analyse_location(expr)
        if isinstance(pointer, CallExpr) and not terms and pointer.name in self.func_return_buffers:
            specs = self.func_param_specs.get(pointer.name)
            if specs is not None:
                self._emit_call_args(pointer.name, pointer.args, specs)
            self.emit(f"\tJSR {self.asm_symbol_name(pointer.name)}")
            return "abs", self.func_return_buffers[pointer.name][0], off
        if label is not None and not terms:
            return "abs", label, off
        y_off: int = off if 0 <= off <= 256 - width else 0      # part of the offset left to Y
        zp: str | None = self._zp_pointer(pointer)
        if zp is not None and not terms and y_off == off:
            return "ptr", zp, off
        if width == 1 and off == 0:
            if zp is not None and len(terms) == 1 and self._index_is_plain_ldy(terms[0][0], terms[0][1]) and self._is_byte_index(terms[0][0]):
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

    # Load a value: BYTE → A, WORD / pointer → A/X, LONG → MATH0.
    def _emit_location_load(self, loc: tuple[str, str, int], width: int) -> None:
        """`loc` comes from _gen_location."""
        mode, name, off = loc
        if width == 4:
            if mode == "ptr":
                self.emit(f"\tLDY #${off:02X}")
            for k in range(4):
                if mode == "ptr" and k:
                    self.emit("\tINY")
                self.emit(f"\tLDA ({name}),Y" if mode == "ptr" else f"\tLDA {self._label_plus(name, off + k)}")
                self.emit(f"\tSTA {self._label_plus('MATH0', k)}")
            return
        if width == 2:
            if mode == "abs":
                self.emit(f"\tLDA {self._label_plus(name, off)}")
                self.emit(f"\tLDX {self._label_plus(name, off + 1)}")
            else:
                self.emit(f"\tLDY #${off + 1:02X}")
                self.emit(f"\tLDA ({name}),Y")
                self.emit("\tTAX")
                self.emit("\tDEY")
                self.emit(f"\tLDA ({name}),Y")
            return
        if mode == "ptr" and off == 0:
            self._emit_indirect_load_zero(name)
        else:
            self.emit(f"\t{self._byte_access('LDA', loc)}")
        if self._byte_load_needs_x() or self.force_word_result and not self.suppress_byte_return_x:
            self.emit("\tLDX #$00")

    # LDA / STA instruction for a single byte at a location (LDY #offset is emitted for 'ptr').
    def _byte_access(self, op: str, loc: tuple[str, str, int]) -> str:
        """A is not changed by the emitted LDY."""
        mode, name, off = loc
        if mode == "abs":
            return f"{op} {self._label_plus(name, off)}"
        if mode == "xind":
            return f"{op} ({name},X)"
        if mode == "ptr":
            self.emit(f"\tLDY #${off:02X}")
        return f"{op} ({name}),Y"

    # Store a value into a location.
    def _emit_location_store(self, loc: tuple[str, str, int], width: int, src: list[str] | None) -> None:
        """src: byte operands of the value; None: it is in A (BYTE), A/X (WORD) or MATH0 (LONG)."""
        mode, name, off = loc
        if src is None and width == 4:
            src = [self._label_plus("MATH0", k) for k in range(4)]
        if src is None:
            if mode == "ptr" and off == 0 and width == 1:
                self._emit_indirect_store_zero(name)
                return
            self.emit(f"\t{self._byte_access('STA', loc)}")
            if width == 2 and mode == "abs":
                self.emit(f"\tSTX {self._label_plus(name, off + 1)}")
            elif width == 2:
                self.emit("\tINY")
                self.emit("\tTXA")
                self.emit(f"\tSTA ({name}),Y")
            return
        last: str | None = None
        for k, op in enumerate(src):
            if op == "#$00" and mode == "abs" and self.is_65c02:
                self.emit(f"\tSTZ {self._label_plus(name, off + k)}")
                continue
            if op != last or not op.startswith("#"):
                self.emit(f"\tLDA {op}")
                last = op
            if mode == "abs":
                self.emit(f"\tSTA {self._label_plus(name, off + k)}")
            elif mode == "ptr" and off == 0 and width == 1:
                self._emit_indirect_store_zero(name)
            elif mode == "ptr":
                self.emit("\tINY" if k else f"\tLDY #${off:02X}")
                self.emit(f"\tSTA ({name}),Y")
            else:
                self.emit(f"\t{self._byte_access('STA', loc)}")

    # Address of an object → A/X.
    def _gen_address_value(self, expr: Expr) -> None:
        """Value of an array field, a row of a multi-dimensional array or a struct."""
        mode, name, off = self._gen_location(expr, 2)      # (the one-byte modes have no address)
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
        # Loop strength reduction: running pointer to arr[index variable]
        if isinstance(expr, SubscriptExpr) and isinstance(expr.array, Identifier) and isinstance(expr.index, Identifier):
            key = (self.current_symtab.lookup(expr.array.name).asm_name(), expr.index.name.upper())
            if key in self._loop_strength_ptr:
                self._emit_location_load(("ptr", self._loop_strength_ptr[key], 0), 1)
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
        if not instructions or width == 1 and all(ln.startswith("LDY ") for ln in instructions):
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
        mode, name, off = loc
        for k in reversed(range(width)):        # the highest byte is on top of the stack
            if mode == "ptr":
                self.emit("\tDEY" if k < width - 1 else f"\tLDY #${off + k:02X}")
            self.emit("\tPLA")
            self.emit(f"\tSTA {self._label_plus(name, off + k)}" if mode == "abs" else
                      f"\tSTA ({name},X)" if mode == "xind" else f"\tSTA ({name}),Y")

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
        A BYTE value that cannot exceed 8 bits is evaluated in 8 bits and zero-extended here."""
        t: SemType = self.tc_check(expr).sem_type
        extend: bool = wide and t.base == "BYTE" and not t.is_pointer and not self._expr_may_overflow(expr)
        saved = (self.assign_target_type, self.force_word_result, self.suppress_byte_return_x)
        self.assign_target_type, self.force_word_result = None, wide and not extend
        if wide:
            self.suppress_byte_return_x = extend
        try:
            self.gen_expr(expr)
        finally:
            self.assign_target_type, self.force_word_result, self.suppress_byte_return_x = saved
        if extend:
            self.emit("\tLDX #$00")

    # Operand strings (low, high) of a value that can be used directly by ADC / SBC / AND ...
    def _direct_operand(self, expr: Expr) -> list[str] | None:
        """None when the value has to be computed or needs an index register."""
        acc = self._wide_operand_bytes(expr, 2, allow_volatile=True)
        return acc[0] if acc is not None and acc[1] is None else None

    # True when `expr` (a directly addressable left operand) may be read after `right` is evaluated.
    def _can_read_late(self, expr: Expr, right: Expr) -> bool:
        """Only a call in `right` can change it: constants and locals whose address is not
        taken are out of its reach."""
        if not self._expr_has_calls(right) or self._try_eval_const(expr) is not None:
            return True
        if not isinstance(expr, Identifier) or expr.name in self._routine_addr_taken:
            return False
        sym: Symbol = self.current_symtab.lookup(expr.name)
        return bool(sym.proc_name) and not sym.is_static and not sym.is_volatile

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

    # 8/16-bit << and >>.
    def _gen_shift(self, expr: BinaryExpr, wide: bool) -> None:
        """Constant counts shift A/X; a variable count is taken from A, the value from TMP1."""
        shift = self._gen_lshift if expr.op == BinOp.LSHIFT else self._gen_rshift
        self._gen_operand(expr.left, wide)
        count: int | None = self._try_eval_const(expr.right)
        if count is not None:
            shift(wide, "A", count)
            return
        if not self._gen_with_saved_left(wide, lambda: self._gen_operand(expr.right, False)):
            self.emit("\tSTA TMP1")
            if wide:
                self.emit("\tSTX TMP1+1")
            self.emit("\tLDA TMP0")
        shift(wide, "TMP1", None)

    # Arithmetic / bitwise / shift expression.
    def _gen_binary(self, expr: BinaryExpr) -> None:
        """LONG, * / % go through _gen_math_binop (MATH0/MATH1), the rest is inline code.
        Result: BYTE → A, WORD/pointer → A/X, LONG → MATH0 (and A/X)."""
        t: ExprType = self.tc_check(expr)
        left_t: ExprType = self.tc_check(expr.left)
        right_t: ExprType = self.tc_check(expr.right)
        pointers: bool = left_t.sem_type.is_pointer or right_t.sem_type.is_pointer
        long_target: bool = self.assign_target_type is not None and self.assign_target_type.is_long and not pointers
        wide: bool = self._binary_is_wide(expr, t, left_t, right_t)
        if long_target or t.sem_type.is_long:
            self._gen_math_binop(expr, left_t, right_t, 4)
        elif expr.op in (BinOp.MUL, BinOp.DIV, BinOp.MOD):
            if not self._gen_mul_div_const(expr, left_t, wide):
                self._gen_math_binop(expr, left_t, right_t, 2 if wide else 1)
        elif expr.op in (BinOp.LSHIFT, BinOp.RSHIFT):
            self._gen_shift(expr, wide)
        else:
            self._gen_inline_alu(expr, left_t, right_t, wide)

    # BYTE/WORD * small constant, / and % by a power of two: shifts, additions and masks.
    def _gen_mul_div_const(self, expr: BinaryExpr, left_t: ExprType, wide: bool) -> bool:
        """False when the right operand is not a suitable constant."""
        n: int | None = self._try_eval_const(expr.right)
        if n is None or left_t.sem_type.is_pointer or left_t.sem_type.base not in ("BYTE", "WORD"):
            return False
        plain_byte: bool = left_t.sem_type.base == "BYTE" and not self._expr_may_overflow(expr.left)
        wide = wide or left_t.sem_type.base == "WORD"
        n &= 0xFFFF
        if expr.op == BinOp.MUL and n > 0 and bin(n).count("1") <= (3 if plain_byte or not wide else 2):
            # shift-and-add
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

    # Divide the WORD in A/X by a constant (result in A/X): shifts for powers of two, else DIV16_8.
    def _emit_word_div_const(self, n: int) -> None:
        """Used for pointer differences (distance in elements)."""
        if n <= 1:
            return
        if n & (n - 1) == 0:
            self.emit("\tSTA TMP3")
            self.emit("\tSTX TMP3+1")
            for _ in range(n.bit_length() - 1):
                self.emit("\tLSR TMP3+1")
                self.emit("\tROR TMP3")
            self.emit("\tLDA TMP3")
            self.emit("\tLDX TMP3+1")
            self.used_temps.add("TMP3")
            return
        self.math_routines_needed.add("DIV16_8")
        self.emit("\tSTA MATH0")
        self.emit("\tSTX MATH0+1")
        self.emit(f"\tLDA #${n & 0xFF:02X}")
        self.emit("\tSTA MATH1")
        self.emit("\tJSR DIV16_8")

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
        if (op not in (BinOp.SUB, BinOp.DIV, BinOp.MOD, BinOp.LSHIFT, BinOp.RSHIFT)
                and self._direct_operand(left) and not self._direct_operand(right)
                and self._can_read_late(left, right)):
            left, right, left_t, right_t, lw, rw = right, left, right_t, left_t, rw, lw

        right_calls: bool = self._expr_has_calls(right)
        right_ops = self._wide_operand_bytes(right, 4, allow_volatile=True)
        self._gen_math_operand(left, left_t, lw)
        if right_ops is not None and right_ops[1] is None:
            # Addressable right operand: copied to MATH1 directly, nothing to save
            if lw <= 2:
                self.emit("\tSTA MATH0")
                if lw == 2:
                    self.emit("\tSTX MATH0+1")
                for k in range(lw, 4):
                    self._stz(f"MATH0+{k}")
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
        elif op == BinOp.LSHIFT:
            self._gen_lshift32()
        elif op == BinOp.RSHIFT:
            self._gen_rshift32()
        else:
            self._gen_bitwise32(op)
        self.emit("\tLDA MATH0")
        self.emit("\tLDX MATH0+1")

    def _gen_lshift32(self) -> None:
        """Generate 32-bit left shift via runtime routine."""
        self.math_routines_needed.add("LSHIFT32")
        # Runtime routine expects count in A. Count is in MATH1.
        self.emit("\tLDA MATH1")
        self.emit("\tJSR LSHIFT32")

    def _gen_rshift32(self) -> None:
        """Generate 32-bit right shift via runtime routine."""
        self.math_routines_needed.add("RSHIFT32")
        # Runtime routine expects count in A. Count is in MATH1.
        self.emit("\tLDA MATH1")
        self.emit("\tJSR RSHIFT32")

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
        self._gen_operand(expr.expr, wide)
        if expr.op == UnOp.NEG:
            self._emit_alu_ax_reversed(BinOp.SUB, ["#$00", "#$00"], wide)     # 0 - x
        else:
            self._emit_alu_ax(BinOp.BXOR, ["#$FF", "#$FF"], wide)

    def _estimate_temp_slots(self, expr) -> int:
        """Conservative estimator of required temporary *slots* for an expression.
        Each slot corresponds to a TMP (TMP0..TMP5) used to hold intermediate values.
        This estimator is conservative and intended to detect expressions that are
        too complex to lower given the limited number of temps. Rules:
          - IntLiteral, Identifier -> 0
          - Subscript/Field/Deref/Call -> 1
          - Unary -> same as child
          - Binary: max(left,right) + 1
          - MUL/DIV/MOD: max(left,right) + 1 (math stack handles extra storage)
        """
        from ast_nodes import BinaryExpr, UnaryExpr, CallExpr, SubscriptExpr, FieldAccess, DerefExpr, Identifier, IntLiteral
        if isinstance(expr, (IntLiteral, Identifier)):
            return 0
        if isinstance(expr, (SubscriptExpr, FieldAccess, DerefExpr, CallExpr)):
            return 1
        if isinstance(expr, UnaryExpr):
            return self._estimate_temp_slots(expr.expr)
        if isinstance(expr, BinaryExpr):
            left = self._estimate_temp_slots(expr.left)
            right = self._estimate_temp_slots(expr.right)
            if expr.op in {BinOp.MUL, BinOp.DIV, BinOp.MOD}:
                return max(left, right) + 1
            return max(left, right) + 1
        return 1

    def _gen_struct_comparison_to_z(self, left: Expr, right: Expr, struct_size: int) -> None:
        """Call MEMCMP to compare two struct expressions. Leaves Z=1 if equal, Z=0 if different."""
        self.memcmp_needed = True
        self.used_temps.update({"TMP0", "TMP1", "TMP2", "TMP3"})
        self._gen_two_addresses(left, right)
        self.emit(f"\tLDX #${struct_size:02X}")
        self.emit("\tJSR MEMCMP")

    def _gen_address_of(self, operand: Expr) -> None:
        """Generate code to load address of operand into A (low byte) and X (high byte)"""
        if isinstance(operand, Identifier):
            # Simple variable: load its address
            sym: Symbol = self.current_symtab.lookup(operand.name)
            label: str = self._get_label_for_symbol(sym)
            
            # Load address into A (low) and X (high)
            self.emit(f"\tLDA #<{label}")
            self.emit(f"\tLDX #>{label}")
        
        elif isinstance(operand, SubscriptExpr):
            # Array element: calculate base + index*element_size
            # Get array symbol
            if not isinstance(operand.array, Identifier):
                raise SemanticError("Complex array subscripts not supported with @", node=operand)
            array_sym: Symbol = self.current_symtab.lookup(operand.array.name)
            label: str = self._get_label_for_symbol(array_sym)
            
            # Get element size
            elem_size: int = array_sym.type.get_size()

            # OPTIMIZATION: try compile-time constant fold for index
            _addr_const_idx: int | None = self._try_eval_const(operand.index)
            if _addr_const_idx is not None:
                const_offset: int = _addr_const_idx * elem_size
                if const_offset == 0:
                    self.emit(f"\tLDA #<{label}")
                    self.emit(f"\tLDX #>{label}")
                else:
                    self.emit(f"\tLDA #<({label}+{const_offset})")
                    self.emit(f"\tLDX #>({label}+{const_offset})")
                return

            # Runtime: generate index value into A (or A/X for word index)
            self.gen_expr(operand.index)
            _addr_idx_type: ExprType = self.tc_check(operand.index)
            _addr_is_word_idx: bool = _addr_idx_type.sem_type.base != "BYTE" or _addr_idx_type.sem_type.is_pointer

            # Calculate address = base + index * elem_size
            if elem_size == 1 and _addr_is_word_idx:
                # 16-bit index, no scaling: A/X = index, add base address directly
                self.emit("\tCLC")
                self.emit(f"\tADC #<{label}")
                self.emit("\tSTA TMP0")
                self.emit("\tTXA")
                self.emit(f"\tADC #>{label}")
                self.emit("\tTAX")
                self.emit("\tLDA TMP0")
            elif elem_size == 1:
                # 8-bit index, no scaling
                self.emit("\tSTA TMP0")
                self.emit(f"\tLDA #<{label}")
                self.emit("\tCLC")
                self.emit("\tADC TMP0")
                self.emit("\tSTA TMP1")       # Save low byte of result
                self.emit(f"\tLDA #>{label}")
                self.emit("\tADC #$00")       # Add carry to high byte
                self.emit("\tTAX")            # High byte to X
                self.emit("\tLDA TMP1")       # Low byte to A
            else:
                # Multiply index by element size.
                # _gen_index_multiply for optimal code (shifts, shift-add, or fallback).
                # Result: A = offset low byte, X = offset high byte.
                self._gen_index_multiply(elem_size, word_index=_addr_is_word_idx)
                self.emit("\tSTA TMP0")             # TMP0 = offset low byte
                self.emit("\tSTX TMP1")             # TMP1 = offset high byte
                self.emit(f"\tLDA #<{label}")
                self.emit("\tCLC")
                self.emit("\tADC TMP0")             # A = base_lo + offset_lo
                self.emit("\tSTA TMP0")             # save low byte of result
                self.emit(f"\tLDA #>{label}")
                self.emit("\tADC TMP1")             # A = base_hi + offset_hi + carry
                self.emit("\tTAX")                  # X = high byte of address
                self.emit("\tLDA TMP0")             # A = low byte of address
        
        elif isinstance(operand, FieldAccess):
            # Struct field: base address + field offset
            if not isinstance(operand.object, Identifier):
                raise SemanticError("Complex field access not supported with @", node=operand)
            
            struct_sym: Symbol = self.current_symtab.lookup(operand.object.name)
            struct_label: str = self._get_label_for_symbol(struct_sym)
            
            # Get field offset
            field_offset: int = self._get_field_offset(operand.object, operand.field)
            
            addr: str = self._label_plus(struct_label, field_offset)
            self.emit(f"\tLDA #<{addr}")
            self.emit(f"\tLDX #>{addr}")
        
        else:
            raise SemanticError("Invalid operand for address-of operator", node=operand)
    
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
    
    def _get_field_offset(self, struct_expr: Expr, field_name: str) -> int:
        """Calculate byte offset of field within struct"""
        if not isinstance(struct_expr, Identifier):
            raise SemanticError("Complex struct access not supported", node=struct_expr)
        
        sym: Symbol = self.current_symtab.lookup(struct_expr.name)
        if not sym.type.is_struct or not sym.type.struct_info:
            raise SemanticError("Not a struct", node=struct_expr)
        
        offset = 0
        for field in sym.type.struct_info.fields:
            if field.name.upper() == field_name.upper():
                return offset
            offset += field.width
        
        raise SemanticError(f"Field '{field_name}' not found in struct", node=struct_expr)

    def _expr_mentions_identifier(self, expr: Expr, name: str) -> bool:
        """Helper for expr mentions identifier.
        Internal helper used during code generation.
        """
        if isinstance(expr, Identifier):
            return expr.name == name
        if isinstance(expr, IntLiteral):
            return False
        if isinstance(expr, UnaryExpr):
            return self._expr_mentions_identifier(expr.expr, name)
        if isinstance(expr, BinaryExpr):
            return (self._expr_mentions_identifier(expr.left, name) or
                    self._expr_mentions_identifier(expr.right, name))
        if isinstance(expr, SubscriptExpr):
            return (self._expr_mentions_identifier(expr.array, name) or
                    self._expr_mentions_identifier(expr.index, name))
        if isinstance(expr, FieldAccess):
            return self._expr_mentions_identifier(expr.object, name)
        if isinstance(expr, DerefExpr):
            return self._expr_mentions_identifier(expr.pointer, name)
        if isinstance(expr, CallExpr):
            return any(arg is not None and self._expr_mentions_identifier(arg, name) for arg in expr.args)
        return False

    def _try_eval_const_word(self, e: Expr) -> int | None:
        """Try to evaluate e to a compile-time integer constant without emitting any code.
        Returns the integer value, or None if e is not a compile-time constant.
        Handles: IntLiteral, sizeof(T), low(const), high(const).
        """
        if isinstance(e, IntLiteral):
            return e.value
        if isinstance(e, CallExpr) and len(e.args) == 1 and e.args[0] is not None:
            name = e.name.upper()
            if name == "SIZEOF":
                try:
                    return self._sizeof_struct_arg(e.args[0])
                except Exception:
                    return None
            if name in {"LOW", "HIGH"}:
                inner = self._try_eval_const_word(e.args[0])
                if inner is None:
                    return None
                return inner & 0xFF if name == "LOW" else (inner >> 8) & 0xFF
        return None

    def _sizeof_struct_arg(self, arg: Expr) -> int:
        """Helper for sizeof struct arg.
        Internal helper used during code generation.
        """
        if not isinstance(arg, Identifier):
            self._raise_error("SIZEOF expects a struct name")

        if self.struct_registry and self.struct_registry.is_defined(arg.name):
            info = self.struct_registry.lookup(arg.name)
            if info:
                return info.size

        try:
            sym: Symbol = self.current_symtab.lookup(arg.name)
        except KeyError:
            self._raise_error(f"'{arg.name}' is not a defined struct")
            return 0

        if sym.type.is_struct and sym.type.struct_info:
            return sym.type.struct_info.size

        self._raise_error("SIZEOF expects a struct type")
        return 0

    # Location addressed by a computed PEEK / POKE address (see _gen_location).
    def _gen_raw_location(self, addr: Expr) -> tuple[str, str, int]:
        """A WORD or pointer variable in zero page is used directly, also with a constant
        (0..255) or a BYTE variable added: (p),Y.  Anything else is computed into TMP0."""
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
                if n is None and self._index_is_plain_ldy(offset, 1) and self._is_byte_index(offset):
                    self._emit_index_to_reg(offset, 1, "Y")
                    return "yind", base, 0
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
            self.emit(f"\t{self._byte_access('LDA', loc)}")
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
        if name_upper == "SIZEOF":
            size = self._sizeof_struct_arg(arg)
            self.emit(f"\tLDA #${size & 0xFF:02X}")
            self.emit(f"\tLDX #${(size >> 8) & 0xFF:02X}")
            return True

        arg_t: ExprType = self.tc_check(arg)
        if arg_t.sem_type.is_struct and not arg_t.sem_type.is_pointer:
            self._raise_error("LOW/HIGH not supported for struct values")

        if name_upper == "LOW":
            # For LOW(), only load the low byte - directly load without X
            if isinstance(arg, Identifier):
                sym = self.current_symtab.lookup(arg.name)
                if sym.is_const:
                    self.emit(f"\tLDA #<{sym.asm_name()}")
                else:
                    self.emit(f"\tLDA {sym.asm_name()}")
            elif isinstance(arg, IntLiteral):
                self.emit(f"\tLDA #${arg.value & 0xFF:02X}")
            elif isinstance(arg, SubscriptExpr) and self._small_array_access(arg) is not None:
                # Element of a small array: load just byte 0 (LDA arr+off,Y)
                self._emit_small_array_byte(cast(tuple, self._small_array_access(arg)), 0)
            else:
                # For complex expressions, evaluate then take low byte
                self.gen_expr(arg)
                if arg_t.sem_type.is_long:
                    # LONG result is in MATH0, not A
                    self.emit("\tLDA MATH0")
            # If result is used in 16-bit context, set high byte to 0
            if self.force_word_result:
                self.emit("\tLDX #$00     ; widen byte builtin")
        elif name_upper == "HIGH":
            # For HIGH(), directly load the high byte
            if arg_t.sem_type.base == "BYTE" and not arg_t.sem_type.is_pointer:
                # Byte value has no high byte, return 0
                self.emit("\tLDA #$00")
            else:
                # Load the high byte directly without loading the low byte first
                # This requires special handling for different expression types
                if isinstance(arg, Identifier):
                    sym = self.current_symtab.lookup(arg.name)
                    if sym.is_const:
                        self.emit(f"\tLDA #>{sym.asm_name()}")
                    else:
                        self.emit(f"\tLDA {sym.asm_name()}+1")
                elif isinstance(arg, IntLiteral):
                    self.emit(f"\tLDA #${(arg.value >> 8) & 0xFF:02X}")
                elif isinstance(arg, SubscriptExpr) and self._small_array_access(arg) is not None:
                    # Element of a small array: load just byte 1 (LDA arr+off+1,Y)
                    self._emit_small_array_byte(cast(tuple, self._small_array_access(arg)), 1)
                elif isinstance(arg, (SubscriptExpr, FieldAccess, DerefExpr)):
                    mode, name, off = self._gen_location(arg, 2)
                    self.emit(f"\t{self._byte_access('LDA', (mode, name, off + 1))}")
                else:
                    # For other expressions, evaluate and use high byte.  The argument is
                    # computed in its own width (a BYTE assignment target must not narrow
                    # it to 8 bits — X would be undefined).
                    _hs = (self.assign_target_type, self.suppress_byte_return_x, self.force_word_result)
                    self.assign_target_type = cast(SemType, arg_t.sem_type)
                    self.suppress_byte_return_x = False
                    self.force_word_result = not arg_t.sem_type.is_long
                    try:
                        self.gen_expr(arg)
                    finally:
                        self.assign_target_type, self.suppress_byte_return_x, self.force_word_result = _hs
                    if arg_t.sem_type.is_long:
                        # LONG result is in MATH0, byte 1 is the high byte
                        self.emit("\tLDA MATH0+1")
                    else:
                        self.emit("\tTXA")
            # If result is used in 16-bit context, set high byte to 0
            if self.force_word_result:
                self.emit("\tLDX #$00     ; widen byte builtin")

        elif name_upper == "LOWW":
            # LOWW(longExpr) → low WORD (bytes 0-1) in A (low) / X (high)
            if isinstance(arg, Identifier):
                sym: Symbol = self.current_symtab.lookup(arg.name)
                self.emit(f"\tLDA {sym.asm_name()}")
                self.emit(f"\tLDX {sym.asm_name()}+1")
            elif isinstance(arg, IntLiteral):
                self.emit(f"\tLDA #${arg.value & 0xFF:02X}")
                self.emit(f"\tLDX #${(arg.value >> 8) & 0xFF:02X}")
            else:
                # Complex expression: evaluate into MATH0, then read bytes 0-1
                self.gen_expr(arg)
                self.emit("\tLDA MATH0")
                self.emit("\tLDX MATH0+1")

        elif name_upper == "HIGHW":
            # HIGHW(longExpr) → high WORD (bytes 2-3) in A (low) / X (high)
            if isinstance(arg, Identifier):
                sym = self.current_symtab.lookup(arg.name)
                self.emit(f"\tLDA {sym.asm_name()}+2")
                self.emit(f"\tLDX {sym.asm_name()}+3")
            elif isinstance(arg, IntLiteral):
                self.emit(f"\tLDA #${(arg.value >> 16) & 0xFF:02X}")
                self.emit(f"\tLDX #${(arg.value >> 24) & 0xFF:02X}")
            else:
                # Complex expression: evaluate into MATH0, then read bytes 2-3
                self.gen_expr(arg)
                self.emit("\tLDA MATH0+2")
                self.emit("\tLDX MATH0+3")

        return True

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
                    self.force_word_result = True
                    try:
                        self.gen_expr(expr)
                    finally:
                        self.force_word_result = False
                    return
                if _pt.is_long:
                    self.assign_target_type = _pt
                    try:
                        self.gen_expr(expr)
                    finally:
                        self.assign_target_type = None
                    return

            # Conservative TMP usage check before generating potentially large expressions
            needed: int = self._estimate_temp_slots(expr)
            max_temps: int = 16  # Hard limit: TMP0..TMP15 available (can dynamically allocate up to 16)
            if needed > max_temps:
                self._raise_error(f"Expression too complex: requires {needed} temporary slot(s) but hard limit is {max_temps}. Simplify the expression.")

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
        lhs_is_long: bool = lhs_t.sem_type.is_long
        rhs_is_long: bool = rhs_t.sem_type.is_long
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
        # An expression wider than the target is evaluated in its own width and truncated
        # when narrowing could change the low bytes: LONG operands (no narrowing exists for
        # them) or / % >> (their low bytes depend on the high ones).  BYTE / WORD targets
        # of + - * & | ^ << keep the cheaper narrowed evaluation (same low bytes).
        if (not ptr_arith and isinstance(rhs, (BinaryExpr, UnaryExpr))
                and not rhs_t.sem_type.is_pointer and not lhs_t.sem_type.is_pointer
                and rhs_t.sem_type.width > lhs_t.sem_type.width
                and (rhs_is_long or self._expr_has_high_to_low_op(rhs))):
            ctx_type = rhs_t.sem_type

        prev_assign_type: SemType | None = self.assign_target_type
        prev_suppress_return_x: bool = self.suppress_byte_return_x
        self.assign_target_type = ctx_type
        if ctx_type.base == "BYTE" and not ctx_type.is_pointer:
            self.suppress_byte_return_x = True
        try:
            self.gen_expr(rhs)
        finally:
            self.assign_target_type = prev_assign_type
            self.suppress_byte_return_x = prev_suppress_return_x

        # Narrowing: LONG RHS (in MATH0) into a smaller target
        if rhs_is_long and not lhs_is_long:
            self.emit("\tLDA MATH0")
            if lhs_t.sem_type.base == "WORD" or lhs_t.sem_type.is_pointer:
                self.emit("\tLDX MATH0+1")
        # Widening: value in A (/X) zero-extended into MATH0
        elif widen_from_ax:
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
        is_simple_rhs: bool = isinstance(rhs, (Identifier, IntLiteral))
        if (rhs_t.sem_type.base == "BYTE" and not rhs_t.sem_type.is_pointer and
                lhs_t.sem_type.base == "WORD" and not is_arith and not is_simple_rhs):
            self.emit("\tLDX #$00")

    # Assignment statement (also used for compound assignments and initializers).
    def gen_assign(self, lhs: Expr, rhs: Expr) -> None:
        """A store through a volatile pointer marks all indirect accesses of the statement."""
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
        
        # Check for const violation: can't assign to const variables, const array elements, or const struct fields
        if isinstance(lhs, Identifier):
            try:
                sym: Symbol = self.current_symtab.lookup(lhs.name)
            except KeyError:
                raise SemanticError(f"Variable '{lhs.name}' is not defined", node=lhs)
            if sym.is_const:
                self._raise_error(f"Cannot assign to const variable '{lhs.name}'")
        elif isinstance(lhs, DerefExpr):
            # Check if writing through a pointer to a const variable
            # Catches patterns like (@const_arr + 1)^ = val
            def _find_const_addr_target(expr) -> str | None:
                """Walk expression tree looking for @const_variable."""
                from ast_nodes import UnaryExpr, BinaryExpr, Identifier
                from ast_nodes import UnOp
                if isinstance(expr, UnaryExpr) and expr.op == UnOp.ADDROF:
                    if isinstance(expr.expr, Identifier):
                        try:
                            s = self.current_symtab.lookup(expr.expr.name)
                            if s.is_const:
                                return expr.expr.name
                        except KeyError:
                            pass
                    elif isinstance(expr.expr, SubscriptExpr):
                        if isinstance(expr.expr.array, Identifier):
                            try:
                                s = self.current_symtab.lookup(expr.expr.array.name)
                                if s.is_const:
                                    return expr.expr.array.name
                            except KeyError:
                                pass
                elif isinstance(expr, BinaryExpr):
                    return _find_const_addr_target(expr.left) or _find_const_addr_target(expr.right)
                return None

            const_name = _find_const_addr_target(lhs.pointer)
            if const_name:
                self._raise_error(f"Cannot write through pointer to const '{const_name}'")
        elif isinstance(lhs, SubscriptExpr):
            # Check if modifying an element of a const array
            if isinstance(lhs.array, Identifier):
                try:
                    sym: Symbol = self.current_symtab.lookup(lhs.array.name)
                except KeyError:
                    raise SemanticError(f"Variable '{lhs.array.name}' is not defined", node=lhs.array)
                if sym.is_const:
                    self._raise_error(f"Cannot assign to element of const array '{lhs.array.name}'")
                    
            # Small arrays (whole storage <= 256 bytes, constant or BYTE indices, any number
            # of dimensions): direct base+offset,X/Y stores without a TMP0 pointer.
            if self._gen_indexed_array_store(lhs, rhs, lhs_t):
                return

        elif isinstance(lhs, FieldAccess):
            # Check if accessing a field of a const struct
            if isinstance(lhs.object, Identifier):
                sym: Symbol = self.current_symtab.lookup(lhs.object.name)
                if sym.is_const:
                    self._raise_error(f"Cannot assign to field of const struct '{lhs.object.name}'")
            # Field of an element of a small struct array: arr[i].f = v → STA arr+off,X/Y
            if self._gen_indexed_array_store(lhs, rhs, lhs_t):
                return

        if isinstance(rhs, StructLiteral):
            if not lhs_t.sem_type.is_struct or lhs_t.sem_type.is_pointer:
                self._raise_error("Struct literal requires struct lvalue")
            if not isinstance(lhs, Identifier):
                self._raise_error("Struct literal assignment requires a struct variable")
            sym = self.current_symtab.lookup(lhs.name)
            struct_info = sym.type.struct_info or (
                self.struct_registry.lookup(sym.type.base.upper()) if self.struct_registry else None
            )
            if struct_info is None:
                self._raise_error(f"Cannot determine struct type for '{lhs.name}'")
            self._emit_struct_literal_store(sym.asm_name(), struct_info, rhs.values, ctx_name=sym.name)
            return

        rhs_t: ExprType = self.tc_check(rhs)

        # Special case: array-to-array assignment and struct assignment
        if isinstance(lhs, Identifier) and isinstance(rhs, Identifier):
            lhs_sym: Symbol = self.current_symtab.lookup(lhs.name)
            rhs_sym: Symbol = self.current_symtab.lookup(rhs.name)

            # Guard: array-of-struct assignment is not supported
            if lhs_sym.is_array and rhs_sym.is_array and lhs_sym.type.is_struct:
                self._raise_error(
                    "Array-of-struct assignment is not supported; use a loop or pointer copy"
                )

            # Array-to-array copy (BYTE, WORD, or LONG)
            # Note: bare array identifiers always have is_pointer=True in ExprType,
            # so check the symbol's own type instead.
            if lhs_sym.is_array and rhs_sym.is_array and not lhs_sym.type.is_struct:
                self._gen_string_copy(lhs_sym, rhs_sym)
                return

        # Struct value to struct
        if lhs_t.sem_type.is_struct and not lhs_t.sem_type.is_pointer:
            if not rhs_t.sem_type.is_struct or rhs_t.sem_type.is_pointer or lhs_t.sem_type.struct_info is None:
                self._raise_error("Struct assignment requires a struct value of the same type")
            if lhs_t.sem_type.base.upper() != rhs_t.sem_type.base.upper():
                self._raise_error(
                    f"Struct type mismatch: cannot assign '{rhs_t.sem_type.base}' to '{lhs_t.sem_type.base}'"
                )
            self._gen_struct_copy(lhs, rhs, lhs_t.sem_type.struct_info)
            return

        if lhs_t.kind == ExprKind.LVALUE:
            # RHS LVALUE means we're reading from that location (convert to VALUE semantically)
            if rhs_t.kind == ExprKind.LVALUE:
                # Both sides are lvalues, treat RHS as reading a value
                rhs_t = ExprType(rhs_t.sem_type, ExprKind.VALUE)

            # Allow assigning an address to an lvalue if the lvalue is a pointer
            if rhs_t.kind != ExprKind.VALUE:
                if lhs_t.sem_type.is_pointer and rhs_t.kind == ExprKind.ADDR:
                    # Allow assignment of an address literal (ADDR) into a pointer field
                    pass
                else:
                    self._raise_error("Cannot assign address to lvalue")

            # Allow implicit narrowing (WORD to BYTE) - just truncate low byte
            # This is common in low-level code (e.g., ptr^ = word_counter)
        
        # Allow ADDR = ADDR for pointer assignments
        if lhs_t.kind == ExprKind.ADDR and lhs_t.sem_type.is_pointer:
            # If RHS is an LVALUE (e.g., dereference expr), treat as VALUE (reading)
            if rhs_t.kind == ExprKind.LVALUE:
                rhs_t = ExprType(rhs_t.sem_type, ExprKind.VALUE)
            if rhs_t.kind != ExprKind.ADDR and rhs_t.kind != ExprKind.VALUE:
                self._raise_error("Cannot assign to pointer")
            # Type compatibility for pointers (WORD base for all pointers)
            # No further checks needed since pointers are always WORD-sized

        # Peepholes: constant assign and small +/-
        if isinstance(lhs, Identifier):
            sym_lhs: Symbol = self.current_symtab.lookup(lhs.name)

            # Direct constant assignment
            if isinstance(rhs, IntLiteral) and (sym_lhs.address is None or lhs_t.sem_type.is_long):
                # Check if constant fits in target type
                self._check_constant_fits(rhs.value, cast(SemType, lhs_t.sem_type), f"assignment to {lhs.name}")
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

                def small_const(opnd) -> int | None:
                    """Helper for small const.
                    Internal helper used during code generation.
                    """
                    if isinstance(opnd, IntLiteral) and opnd.value in {1, 2, 3}:
                        return opnd.value
                    return None

                # var = var + k (k=1..3)
                k_left: int | None = small_const(rhs.left)
                k_right: int | None = small_const(rhs.right)

                if rhs.op == BinOp.ADD:
                    k: int | None = None
                    if is_self(rhs.left) and k_right is not None:
                        k = k_right
                    elif is_self(rhs.right) and k_left is not None:
                        k = k_left

                    if k is not None:
                        # For pointer arithmetic, scale by element size
                        # LONG pointers move by 4, WORD by 2, BYTE by 1, struct by size
                        total_inc: int = k * lhs_t.sem_type.pointee_size
                        
                        if is_word:
                            # For 16-bit values, use proper ADD instead of looping INC
                            if lhs_t.sem_type.is_pointer and total_inc > 1:
                                # Use 16-bit addition for pointer arithmetic
                                self.emit(f"\tLDA {asm}")
                                self.emit(f"\tCLC")
                                self.emit(f"\tADC #${total_inc:02X}")
                                self.emit(f"\tSTA {asm}")
                                lbl: str = self.new_label("CARRY_ADD_PTR")
                                self.emit(f"\tBCC {lbl}")
                                self.emit(f"\tINC {asm}+1")
                                self.emit(f"{lbl}:")
                            else:
                                for _ in range(total_inc):
                                    self._emit_inc_word(asm)
                        elif lhs_t.sem_type.is_long:
                            for _ in range(total_inc):
                                lbl: str = self.new_label("SKIP_INC32")
                                self.emit(f"\tINC {asm}")
                                self.emit(f"\tBNE {lbl}")
                                self.emit(f"\tINC {asm}+1")
                                self.emit(f"\tBNE {lbl}")
                                self.emit(f"\tINC {asm}+2")
                                self.emit(f"\tBNE {lbl}")
                                self.emit(f"\tINC {asm}+3")
                                self.emit(f"{lbl}:")
                        else:
                            for _ in range(total_inc):
                                self.emit(f"\tINC {asm}")
                        return

                # var = var - k (k=1..3) ; only when self - const on rhs
                if rhs.op == BinOp.SUB and is_self(rhs.left) and k_right is not None:
                    k = k_right
                    # For pointer arithmetic, scale by element size
                    # LONG pointers move by 4, WORD by 2, BYTE by 1, struct by size
                    total_dec: int = k * lhs_t.sem_type.pointee_size
                    
                    if is_word:
                        # For 16-bit values, use proper SBC instead of looping DEC
                        if lhs_t.sem_type.is_pointer and total_dec > 1:
                            # Use 16-bit subtraction for pointer arithmetic
                            self.emit(f"\tLDA {asm}")
                            self.emit(f"\tSEC")
                            self.emit(f"\tSBC #${total_dec:02X}")
                            self.emit(f"\tSTA {asm}")
                            lbl: str = self.new_label("CARRY_SUB_PTR")
                            self.emit(f"\tBCS {lbl}")
                            self.emit(f"\tDEC {asm}+1")
                            self.emit(f"{lbl}:")
                        else:
                            for _ in range(total_dec):
                                self._emit_dec_word(asm)
                    elif lhs_t.sem_type.is_long:
                        for _ in range(total_dec):
                            lbl: str = self.new_label("SKIP_DEC32")
                            self.emit(f"\tLDA {asm}")
                            self.emit(f"\tBNE {lbl}")
                            self.emit(f"\tLDA {asm}+1")
                            self.emit(f"\tBNE {lbl}")
                            self.emit(f"\tLDA {asm}+2")
                            self.emit(f"\tBNE {lbl}")
                            self.emit(f"\tDEC {asm}+3")
                            self.emit(f"{lbl}:")
                            lbl2: str = self.new_label("SKIP_DEC32_2")
                            self.emit(f"\tLDA {asm}")
                            self.emit(f"\tBNE {lbl2}")
                            self.emit(f"\tLDA {asm}+1")
                            self.emit(f"\tBNE {lbl2}")
                            self.emit(f"\tDEC {asm}+2")
                            self.emit(f"{lbl2}:")
                            lbl3: str = self.new_label("SKIP_DEC32_3")
                            self.emit(f"\tLDA {asm}")
                            self.emit(f"\tBNE {lbl3}")
                            self.emit(f"\tDEC {asm}+1")
                            self.emit(f"{lbl3}:")
                            self.emit(f"\tDEC {asm}")
                    else:
                        for _ in range(total_dec):
                            self.emit(f"\tDEC {asm}")
                    return

                # var = var * (power of 2) or var = var / (power of 2)
                if rhs.op in {BinOp.MUL, BinOp.DIV} and is_self(rhs.left) and isinstance(rhs.right, IntLiteral):
                    const_val = rhs.right.value
                    if const_val > 0 and (const_val & (const_val - 1)) == 0:
                        shift_amount = const_val.bit_length() - 1
                        if shift_amount > 0:
                            width = 4 if lhs_t.sem_type.is_long else (2 if is_word else 1)
                            
                            # Load value into A/X/MATH0 depending on size
                            if width == 1:
                                self.emit(f"\tLDA {asm}")
                                if rhs.op == BinOp.MUL:
                                    self._gen_lshift(False, "A", shift_amount)
                                else:
                                    self._gen_rshift(False, "A", shift_amount)
                                self.emit(f"\tSTA {asm}")
                            elif width == 2:
                                # Direct in-place shift on memory (avoids TMP0 copy)
                                for _ in range(shift_amount):
                                    if rhs.op == BinOp.MUL:
                                        self.emit(f"\tASL {asm}")
                                        self.emit(f"\tROL {asm}+1")
                                    else:
                                        self.emit(f"\tLSR {asm}+1")
                                        self.emit(f"\tROR {asm}")
                            elif width == 4:
                                self.emit(f"\tLDA {asm}")
                                self.emit(f"\tSTA MATH0")
                                self.emit(f"\tLDA {asm}+1")
                                self.emit(f"\tSTA MATH0+1")
                                self.emit(f"\tLDA {asm}+2")
                                self.emit(f"\tSTA MATH0+2")
                                self.emit(f"\tLDA {asm}+3")
                                self.emit(f"\tSTA MATH0+3")
                                self.emit(f"\tLDA #{shift_amount}")
                                if rhs.op == BinOp.MUL:
                                    self.math_routines_needed.add("LSHIFT32")
                                    self.emit("\tJSR LSHIFT32")
                                else:
                                    self.math_routines_needed.add("RSHIFT32")
                                    self.emit("\tJSR RSHIFT32")
                                self.emit(f"\tLDA MATH0")
                                self.emit(f"\tSTA {asm}")
                                self.emit(f"\tLDA MATH0+1")
                                self.emit(f"\tSTA {asm}+1")
                                self.emit(f"\tLDA MATH0+2")
                                self.emit(f"\tSTA {asm}+2")
                                self.emit(f"\tLDA MATH0+3")
                                self.emit(f"\tSTA {asm}+3")
                            return

                # var = var << N / var = var >> N (constant-count in-place shift)
                if rhs.op in {BinOp.LSHIFT, BinOp.RSHIFT} and is_self(rhs.left) and isinstance(rhs.right, IntLiteral):
                    shift_n = rhs.right.value
                    if shift_n > 0 and not sym_lhs.is_port:
                        width = 4 if lhs_t.sem_type.is_long else (2 if is_word else 1)
                        is_left = rhs.op == BinOp.LSHIFT
                        if width == 1 and shift_n == 1:
                            # BYTE N=1: single read-modify-write instruction
                            self.emit(f"\t{'ASL' if is_left else 'LSR'} {asm}")
                            return
                        elif width == 2:
                            # WORD: N × (ASL lo; ROL hi) or N × (LSR hi; ROR lo)
                            for _ in range(shift_n):
                                if is_left:
                                    self.emit(f"\tASL {asm}")
                                    self.emit(f"\tROL {asm}+1")
                                else:
                                    self.emit(f"\tLSR {asm}+1")
                                    self.emit(f"\tROR {asm}")
                            return
                        elif width == 4 and shift_n <= 4:
                            # LONG small N: inline unroll directly on memory
                            for _ in range(shift_n):
                                if is_left:
                                    self.emit(f"\tASL {asm}")
                                    self.emit(f"\tROL {asm}+1")
                                    self.emit(f"\tROL {asm}+2")
                                    self.emit(f"\tROL {asm}+3")
                                else:
                                    self.emit(f"\tLSR {asm}+3")
                                    self.emit(f"\tROR {asm}+2")
                                    self.emit(f"\tROR {asm}+1")
                                    self.emit(f"\tROR {asm}")
                            return
                        elif width == 4:
                            # LONG large N: load MATH0, JSR, writeback (no MATH1 overhead)
                            self.emit(f"\tLDA {asm}")
                            self.emit(f"\tSTA MATH0")
                            self.emit(f"\tLDA {asm}+1")
                            self.emit(f"\tSTA MATH0+1")
                            self.emit(f"\tLDA {asm}+2")
                            self.emit(f"\tSTA MATH0+2")
                            self.emit(f"\tLDA {asm}+3")
                            self.emit(f"\tSTA MATH0+3")
                            self.emit(f"\tLDA #{shift_n}")
                            if is_left:
                                self.math_routines_needed.add("LSHIFT32")
                                self.emit("\tJSR LSHIFT32")
                            else:
                                self.math_routines_needed.add("RSHIFT32")
                                self.emit("\tJSR RSHIFT32")
                            self.emit(f"\tLDA MATH0")
                            self.emit(f"\tSTA {asm}")
                            self.emit(f"\tLDA MATH0+1")
                            self.emit(f"\tSTA {asm}+1")
                            self.emit(f"\tLDA MATH0+2")
                            self.emit(f"\tSTA {asm}+2")
                            self.emit(f"\tLDA MATH0+3")
                            self.emit(f"\tSTA {asm}+3")
                            return
                        # BYTE N>1: fall through to generic path (LDA; N×ASL/LSR; STA)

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
        if isinstance(lhs, (Identifier, FieldAccess, SubscriptExpr)) and self._try_wide_assign(lhs, lhs_t, rhs):
            return

        if not isinstance(lhs, Identifier):
            # Loop strength reduction: running pointer to arr[index variable]
            if isinstance(lhs, SubscriptExpr) and isinstance(lhs.array, Identifier) and isinstance(lhs.index, Identifier):
                lsr_ptr: str | None = self._loop_strength_ptr.get(
                    (self.current_symtab.lookup(lhs.array.name).asm_name(), lhs.index.name.upper()))
                if lsr_ptr is not None:
                    self._gen_store_value(lhs_t, rhs, rhs_t)
                    self._emit_indirect_store_zero(lsr_ptr)
                    return
            self._gen_memory_store(lhs, lhs_t, rhs, rhs_t)
            return

        # RHS → A (BYTE), A/X (WORD / pointer) or MATH0 (LONG)
        self._gen_store_value(lhs_t, rhs, rhs_t)

        if isinstance(lhs, Identifier):

            sym: Symbol = self.current_symtab.lookup(lhs.name)

            if sym.is_const:
                self._raise_error("Cannot assign to const")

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
                folded = fold_expr(subst_const(label_expr, symtab))
                if not isinstance(folded, IntLiteral):
                    self._raise_error("CASE label must be constant")
                values.append((folded.value & ((1 << (8 * width)) - 1), lbl))

        def _match_chain(items: list[tuple[int, str]], miss: str | None) -> None:
            """A holds the low byte: CMP #lo / BNE skip / JMP case / skip: … [/ JMP miss].
            Without miss the code falls into the next group (its first test fails)."""
            for lo, lbl in items:
                skip: str = self.new_label("switch_skip")
                self.emit(f"\tCMP #${lo & 0xFF:02X}")
                self.emit(f"\tBNE {skip}")
                self.emit(f"\tJMP {lbl}")
                self.emit(f"{skip}:")
            if miss is not None:
                self.emit(f"\tJMP {miss}")

        nomatch: str = default_label if default_label is not None else end_label
        sel_ctx = ExprType(SemType("LONG" if width == 4 else ("WORD" if width == 2 else "BYTE"), False),
                          ExprKind.VALUE)
        # groups of case values with the same upper bytes (value >> 8)
        groups: dict[int, list[tuple[int, str]]] = {}
        for v, lbl in values:
            groups.setdefault(v >> 8, []).append((v & 0xFF, lbl))

        # Addressable, non-volatile WORD / LONG selector: compare straight from memory
        # (LONG always; WORD when there is one group — no X load needed)
        mem_ops: list[str] | None = None
        if width == 4 or (width == 2 and len(groups) == 1):
            ops_spec = self._wide_operand_bytes(expr, width)
            if ops_spec is not None and not ops_spec[0][0].startswith("#"):
                regs = self._setup_wide_indices([ops_spec[1]])
                if regs is not None:
                    mem_ops = [o.replace("{R}", regs[0]) for o in ops_spec[0]]

        if width == 1:
            # BYTE: selector in A
            self._gen_store_value(sel_ctx, expr, self.tc_check(expr))
            _match_chain(values, nomatch)
        elif width == 2 and mem_ops is None:
            # WORD / pointer: selector in A (low) / X (high); one CPX per distinct high byte
            self._gen_store_value(sel_ctx, expr, self.tc_check(expr))
            for hi, items in groups.items():
                nxt: str = self.new_label("switch_next")
                self.emit(f"\tCPX #${hi:02X}")
                self.emit(f"\tBNE {nxt}")
                _match_chain(items, None)
                self.emit(f"{nxt}:")
            self.emit(f"\tJMP {nomatch}")
        else:
            # WORD / LONG from memory (variable, or MATH0 for a computed LONG evaluated
            # once): per group the upper bytes are tested, then the low byte is in A
            if mem_ops is None:
                self._gen_store_value(sel_ctx, expr, self.tc_check(expr))
                mem_ops = ["MATH0", "MATH0+1", "MATH0+2", "MATH0+3"]
            for upper, items in groups.items():
                nxt = self.new_label("switch_next")
                for k in range(width - 1, 0, -1):
                    self.emit(f"\tLDA {mem_ops[k]}")
                    self.emit(f"\tCMP #${(upper >> (8 * (k - 1))) & 0xFF:02X}")
                    self.emit(f"\tBNE {nxt}")
                self.emit(f"\tLDA {mem_ops[0]}")
                _match_chain(items, None)
                self.emit(f"{nxt}:")
            self.emit(f"\tJMP {nomatch}")

        self.break_stack.append(end_label)
        for case, lbl in zip(stmt.cases, case_labels):
            self.emit(f"{lbl}:")
            for st in case.body:
                self.gen_stmt(st)
        self.emit(f"{end_label}:")
        self.break_stack.pop()

    # Generate a FOR loop (any step) as a rotated loop with the test at the bottom.
    def _gen_for(self, stmt) -> None:
        """start, end and step are evaluated once, in this order.  A constant step may be
        negative (counts down while i > end); a variable step is treated as positive.
        Includes loop strength reduction: when the body contains a single
        arr[loop_var] access with element_width=1 and step=1, replaces the
        per-iteration address computation with a running pointer in TMP0.
        """
        # i = start
        self.gen_assign(stmt.var, stmt.start)

        # End bound: constant (immediate compare), plain variable, or a temp set once
        end_var: Expr = self._for_end_operand(stmt)

        # Step: constant, plain variable, or a temp set once
        step_expr: Expr = self._for_step_operand(stmt)
        step_c: int | None = step_expr.value if isinstance(step_expr, IntLiteral) else None

        # --- Loop strength reduction ---
        # Detect: for i = 0 to N with body containing arr[i] where arr is a
        # static byte array and step == 1.  Replace the per-iteration address
        # computation with a running pointer.
        # Step 1: Simple body → use TMP0 (no other TMP0 usage in body).
        # Step 2: Complex body (if/while) → use TMP2 as dedicated pointer.
        _lsr_key: tuple[str, str] | None = None
        _lsr_slot: str = "TMP0"
        if (step_c == 1
                and isinstance(stmt.var, Identifier)
                and not self.current_symtab.lookup(stmt.var.name).is_volatile
                and isinstance(stmt.start, IntLiteral) and stmt.start.value == 0):
            _lsr_key = self._detect_loop_strength_reduction(stmt.var.name, stmt.body)
            if _lsr_key is None:
                # Step 2: try with dedicated TMP2 slot for complex bodies
                _lsr_key = self._detect_lsr_complex(stmt.var.name, stmt.body)
                if _lsr_key is not None:
                    _lsr_slot = "TMP2"
                    self.used_temps.add("TMP2")

        if _lsr_key:
            arr_asm, _idx_name = _lsr_key
            # Initialize the running pointer before the loop.  Accesses through it
            # do not rely on Y or A being preserved across the loop body.
            self.emit(f"\tLDA #<{arr_asm}")
            self.emit(f"\tSTA {_lsr_slot}")
            self.emit(f"\tLDA #>{arr_asm}")
            self.emit(f"\tSTA {_lsr_slot}+1")
            # Register the running pointer mapping
            self._loop_strength_ptr[_lsr_key] = _lsr_slot

        # Rotated loop (test at the bottom, C-like exclusive end bound):
        #           [entry: i < end, else → endfor]  (omitted when it surely holds; a WORD/
        #                                             LONG test is not duplicated: JMP next)
        # body:     ...
        # cont:     [running pointer += 1]  i += step  (continue lands here: step, then test)
        # next:     i >= end → endfor, else → body     (one backward branch per iteration)
        # endfor:
        up: bool = step_c is None or step_c > 0
        cond = BinaryExpr(stmt.var, BinOp.LT if up else BinOp.GT, end_var)
        exit_cond = BinaryExpr(stmt.var, BinOp.GE if up else BinOp.LE, end_var)
        lbl_body: str = self.new_label("for_body")
        lbl_cont: str = self.new_label("for_cont")
        lbl_next: str = self.new_label("for_next")
        lbl_end: str = self.new_label("endfor")
        self.loop_stack.append((lbl_cont, lbl_end))
        self.break_stack.append(lbl_end)
        if not self._for_enters_once(stmt, end_var, up):
            if self._for_test_is_8bit(stmt.var, end_var):
                self._emit_cond_branch(cond, lbl_true=lbl_body, lbl_false=lbl_end)
            else:
                self.emit(f"\tJMP {lbl_next}")
        self.emit(f"{lbl_body}:")
        for s in stmt.body:
            self.gen_stmt(s)
        self.emit(f"{lbl_cont}:")
        if _lsr_key:
            # Running pointer increment (+= 1), in step with the loop variable
            self.emit(f"\tINC {_lsr_slot}")
            lbl_nc = self.new_label("LSR_NC")
            self.emit(f"\tBNE {lbl_nc}")
            self.emit(f"\tINC {_lsr_slot}+1")
            self.emit(f"{lbl_nc}:")
        # i += step; a negative constant step as i -= |step| (reaches the DEC / SBC #k paths)
        if up:
            self.gen_stmt(AssignStmt(stmt.var, BinaryExpr(stmt.var, BinOp.ADD, step_expr)))
        else:
            self.gen_stmt(AssignStmt(stmt.var, BinaryExpr(stmt.var, BinOp.SUB, IntLiteral(-cast(int, step_c)))))
        self.emit(f"{lbl_next}:")
        self._emit_cond_branch(exit_cond, lbl_true=lbl_end, lbl_false=lbl_body)
        self.emit(f"{lbl_end}:")
        self.break_stack.pop()
        self.loop_stack.pop()
        if _lsr_key:
            del self._loop_strength_ptr[_lsr_key]

    def _detect_lsr_complex(self, loop_var: str, body: list) -> tuple[str, str] | None:
        """Detect loop strength reduction for complex bodies (if/while inside).

        Unlike the simple version, this allows nested control flow by using a
        dedicated ZP slot (TMP2) instead of TMP0.  Returns (array_asm, loop_var_name)
        if the body contains arr[loop_var] reads with element_width=1 and a static
        byte array.  The array access may appear inside if/while bodies.
        Does NOT handle arr[loop_var] writes (stores use TMP0 path anyway).
        """
        from ast_nodes import AssignStmt, CallStmt, IfStmt, WhileStmt, SubscriptExpr, CallExpr

        found_arr: str | None = None
        loop_var_upper = loop_var.upper()

        def _find_arr_reads(stmts: list) -> bool:
            """Recursively search for arr[loop_var] reads. Return False if disqualified."""
            nonlocal found_arr
            for s in stmts:
                if isinstance(s, IfStmt):
                    # Check condition for arr[loop_var] read
                    if not _check_expr_for_arr_read(s.cond):
                        return False
                    if not _find_arr_reads(s.then_body):
                        return False
                    if s.else_body and not _find_arr_reads(s.else_body):
                        return False
                elif isinstance(s, WhileStmt):
                    if not _check_expr_for_arr_read(s.cond):
                        return False
                    if not _find_arr_reads(s.body):
                        return False
                elif isinstance(s, AssignStmt):
                    # LHS arr[loop_var] write: NOT handled by Step 2 (inner loop uses TMP0)
                    if isinstance(s.lhs, SubscriptExpr):
                        if (isinstance(s.lhs.index, Identifier)
                                and s.lhs.index.name.upper() == loop_var_upper
                                and isinstance(s.lhs.array, Identifier)):
                            return False  # write to arr[loop_var] — can't use dedicated ptr
                    if not _check_expr_for_arr_read(s.rhs):
                        return False
                elif isinstance(s, CallStmt):
                    pass  # calls don't affect TMP2 (it's not a standard scratch reg)
            return True

        def _check_expr_for_arr_read(expr) -> bool:
            """Check expression for arr[loop_var] subscript reads. Register if found."""
            nonlocal found_arr
            if isinstance(expr, SubscriptExpr):
                if (isinstance(expr.array, Identifier) and isinstance(expr.index, Identifier)
                        and expr.index.name.upper() == loop_var_upper):
                    try:
                        arr_sym: Symbol = self.current_symtab.lookup(expr.array.name)
                    except KeyError:
                        return False
                    if not arr_sym.is_array:
                        return False
                    # Small arrays read with a BYTE index use LDA arr,Y — cheaper than
                    # a running pointer, so they are not strength-reduced.
                    if self._indexed_array_base(arr_sym) is not None and self._is_byte_index(expr.index):
                        return True
                    elem_w = self._calculate_element_width(arr_sym)
                    if elem_w != 1:
                        return False
                    if arr_sym.type.is_pointer and not arr_sym.is_array:
                        return False
                    if arr_sym.address is not None:
                        return False
                    arr_asm = arr_sym.asm_name()
                    if found_arr is not None and found_arr != arr_asm:
                        return False  # multiple arrays
                    found_arr = arr_asm
                    return True
                # Subscript with different index — fine, uses TMP0 not TMP2
                return True
            if isinstance(expr, BinaryExpr):
                return _check_expr_for_arr_read(expr.left) and _check_expr_for_arr_read(expr.right)
            if isinstance(expr, UnaryExpr):
                return _check_expr_for_arr_read(expr.expr)
            return True  # literals, identifiers, etc.

        if not _find_arr_reads(body):
            return None
        if found_arr is None:
            return None
        return (found_arr, loop_var_upper)

    def _detect_loop_strength_reduction(self, loop_var: str, body: list) -> tuple[str, str] | None:
        """Check if for-loop body qualifies for strength reduction.

        Returns (array_asm_name, loop_var_name) if the body contains exactly
        one arr[loop_var] access with element_width=1, the array is a static
        identifier with a known const label, and no other statement in the body
        uses TMP0 (no other array subscripts, no pointer derefs, no function calls).
        """
        from ast_nodes import AssignStmt, CallStmt, IfStmt, WhileStmt, SubscriptExpr, CallExpr, DerefExpr, FieldAccess

        found_arr: str | None = None
        loop_var_upper = loop_var.upper()

        def _has_tmp0_usage(expr) -> bool:
            """Check if expression would use TMP0 (subscripts, derefs, calls)."""
            if isinstance(expr, SubscriptExpr):
                return True
            if isinstance(expr, (DerefExpr, CallExpr)):
                return True
            if isinstance(expr, FieldAccess):
                return True
            if isinstance(expr, BinaryExpr):
                return _has_tmp0_usage(expr.left) or _has_tmp0_usage(expr.right)
            if isinstance(expr, UnaryExpr):
                return _has_tmp0_usage(expr.expr)
            return False

        for s in body:
            if isinstance(s, AssignStmt):
                lhs = s.lhs
                rhs = s.rhs
                # Check if LHS is arr[loop_var]
                if isinstance(lhs, SubscriptExpr):
                    if (isinstance(lhs.array, Identifier) and isinstance(lhs.index, Identifier)
                            and lhs.index.name.upper() == loop_var_upper):
                        try:
                            arr_sym: Symbol = self.current_symtab.lookup(lhs.array.name)
                        except KeyError:
                            return None
                        if not arr_sym.is_array:
                            return None
                        # Small arrays with a BYTE index use STA arr,Y (cheaper than a running pointer)
                        if self._indexed_array_base(arr_sym) is not None and self._is_byte_index(lhs.index):
                            return None
                        elem_w = self._calculate_element_width(arr_sym)
                        if elem_w != 1:
                            return None
                        # Must have a const base label (not a pointer, not fixed-address)
                        if arr_sym.type.is_pointer and not arr_sym.is_array:
                            return None
                        if arr_sym.address is not None:
                            return None
                        arr_asm = arr_sym.asm_name()
                        if found_arr is not None and found_arr != arr_asm:
                            return None  # multiple different arrays
                        found_arr = arr_asm
                        # RHS must not use TMP0
                        if _has_tmp0_usage(rhs):
                            return None
                        continue
                    else:
                        return None  # LHS subscript but not arr[loop_var]
                # Non-subscript LHS: check neither side uses TMP0
                if _has_tmp0_usage(lhs) or _has_tmp0_usage(rhs):
                    return None
            elif isinstance(s, CallStmt):
                return None  # function calls may clobber TMP0
            elif isinstance(s, (IfStmt, WhileStmt)):
                return None  # nested control flow too complex
            else:
                # Other statement types — check conservatively
                if hasattr(s, 'expr') and _has_tmp0_usage(s.expr):
                    return None

        if found_arr is None:
            return None
        return (found_arr, loop_var_upper)

    def gen_proc(self, proc: AnalyzedProc) -> None:
        """Generate assembly for a procedure body.
        Emits prologue, body, and epilogue code.
        """
        self._routine_addr_taken = address_taken_names(proc.ast.body, proc.locals)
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

        # init locals
        for sym in proc.locals:
            self.gen_init(cast(Symbol, sym))

        # Pure-asm proc: emit body verbatim after equates, no RTS
        if getattr(proc.ast, 'pure_asm', False):
            self._emit_pure_asm_body(proc.ast.asm_body)
        else:
            # body (dead-store pre-pass removes consecutive overwrites of same scalar)
            for stmt in self._elim_dead_stores(proc.ast.body):
                self.gen_stmt(stmt)

            if not (proc.ast.body and isinstance(proc.ast.body[-1], ReturnStmt)):
                self.emit("\tRTS")

        # restore
        self.current_symtab = prev_symtab
        if prev_tc_symtab is not None:
            self.tc.symtab = prev_tc_symtab

    def _resolve_call_args(self, args: list[Expr | None], specs: list[tuple[str, int, object, SemType]]) -> list[tuple[int, str, int, SemType, Expr]]:
        """Resolve call args.
        Internal helper used during code generation.
        """
        resolved: list[tuple[int, str, int, SemType, Expr]] = []
        for i, spec in enumerate(specs):
            pname, width, default_value, sem_type = spec
            arg: object | None
            if i < len(args) and args[i] is not None:
                arg = args[i]
            elif default_value is not None:
                arg = default_value
            else:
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
        if sym.proc_name and sym.name not in (param_names or set()) and sym.shared_slot:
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
            c = self._try_eval_const_word(arg)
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

            # Fast path: only register args (no memory params to store)
            if reg_case == "word0" and reg_indices == {0}:
                arg = next(a for i, _, _, _, a in resolved if i == 0)
                prev_force: bool = self.force_word_result
                self.force_word_result = True
                try:
                    self.gen_expr(arg)
                finally:
                    self.force_word_result = prev_force
                return
            if reg_case == "byte0" and reg_indices == {0}:
                arg = next(a for i, _, _, _, a in resolved if i == 0)
                prev_suppress: bool = self.suppress_byte_return_x
                self.suppress_byte_return_x = True
                try:
                    self.gen_expr(arg)
                finally:
                    self.suppress_byte_return_x = prev_suppress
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
        deferred_literals: list[tuple[str, int, object]] = []  # (asm, width, IntLiteral) late-store

        has_call_at: set[int] = set()
        for idx, _, _, _, arg_expr in resolved:
            if self._expr_has_calls(arg_expr):
                has_call_at.add(idx)
        if has_call_at:
            for idx, _, _w, sem, _ in resolved:
                # Skip register-passed args (already use hardware stack)
                if idx == reg_a_index or idx == reg_x_index or idx == reg_y_index:
                    continue
                # Skip struct args (use COPY_BYTES into separate BSS storage)
                if sem.is_struct and not sem.is_pointer:
                    continue
                # Memory param needs deferral if any LATER arg contains a call
                if any(c > idx for c in has_call_at):
                    needs_defer.add(idx)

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
        arg_at: dict[int, Expr] = {i: a for i, _, _, _, a in resolved}
        deferred_regs: set[int] = {
            i for i, reg in reg_of.items()
            if i in arg_at and self._reg_arg_simple_load(arg_at[i], reg) is not None
            and (self._try_eval_const(arg_at[i]) is not None or not any(c > i for c in has_call_at))
        }
        evaluated_regs: list[int] = [i for i in sorted(reg_of) if i in arg_at and i not in deferred_regs]
        mem_param_indices: set[int] = indices - set(reg_of)
        last_eval: int | None = evaluated_regs[-1] if evaluated_regs else None
        keep_last_in_reg: bool = (last_eval is not None and not needs_defer
                                  and not any(j > last_eval for j in mem_param_indices))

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
                    self._emit_struct_literal_store(asm, struct_info, arg.values, ctx_name=pname)
                    continue

                src_t: SemType = self.tc_check(arg).sem_type
                if not src_t.is_struct or src_t.is_pointer:
                    self._raise_error(f"Struct parameter '{pname}' expects a struct value")
                if src_t.base.upper() != sem_type.base.upper():
                    self._raise_error(
                        f"Struct parameter '{pname}' expects '{sem_type.base}', got '{src_t.base}'"
                    )
                self._gen_struct_copy(asm, arg, struct_info)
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
                if isinstance(arg, IntLiteral):
                    # Compile-time constant: just re-emit the store later (no stack)
                    deferred_literals.append((asm, width, arg))
                    continue
                # Check if arg is a compile-time-constant address that can be
                # re-evaluated later without side effects or register pressure.
                # This avoids the PHA/TXA/PHA stack round-trip entirely.
                if isinstance(arg, Identifier):
                    try:
                        _ds_sym: Symbol = self.current_symtab.lookup(arg.name)
                        if _ds_sym.is_array or _ds_sym.is_const or _ds_sym.address is not None:
                            deferred_literals.append((asm, width, arg))
                            continue
                    except KeyError:
                        pass
                if isinstance(arg, UnaryExpr) and arg.op == UnOp.ADDROF:
                    deferred_literals.append((asm, width, arg))
                    continue
                # Evaluate the expression now, push result to 6502 hardware stack
                self._gen_arg_value(arg, sem_type)
                if width == 1:
                    self.emit("\tPHA")
                    deferred_stores.append((asm, 1))
                    continue
                if width == 4:
                    # Push MATH0 high-to-low so PLA pops low-first
                    for bi in range(3, -1, -1):
                        self.emit(f"\tLDA MATH0+{bi}" if bi else "\tLDA MATH0")
                        self.emit("\tPHA")
                    deferred_stores.append((asm, 4))
                    continue
                # width == 2: word / pointer
                self.emit("\tPHA")          # push A (low byte)
                self.emit("\tTXA")
                self.emit("\tPHA")          # push X (high byte)
                deferred_stores.append((asm, 2))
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
            d_asm, d_width = deferred_stores.pop()
            if d_width == 1:
                self.emit(f"\tPLA")
                self.emit(f"\tSTA {d_asm}")
            elif d_width == 2:
                self.emit(f"\tPLA")
                self.emit(f"\tSTA {d_asm}+1")    # high byte (pushed last = on top)
                self.emit(f"\tPLA")
                self.emit(f"\tSTA {d_asm}")       # low byte
            elif d_width == 4:
                for bi in range(4):
                    self.emit(f"\tPLA")
                    self.emit(f"\tSTA {d_asm}+{bi}" if bi else f"\tSTA {d_asm}")

        # -- Emit deferred literal/constant stores --
        # These are compile-time-constant expressions (IntLiteral, const/array
        # Identifier, address-of) that were NOT pushed to the 6502 stack.
        # We simply re-evaluate them now and store to the parameter slot.
        for d_asm, d_width, d_arg in deferred_literals:
            if isinstance(d_arg, IntLiteral):
                if d_width == 1:
                    self.emit(f"\tLDA #${d_arg.value & 0xFF:02X}")
                    self.emit(f"\tSTA {d_asm}")
                else:
                    self._emit_const_bytes_to_addr(d_asm, d_arg.value, d_width)
            else:
                # Identifier, ADDROF, etc. — re-evaluate via gen_expr
                if d_width == 1:
                    prev_suppress_dl: bool = self.suppress_byte_return_x
                    self.suppress_byte_return_x = True
                    try:
                        self.gen_expr(d_arg)
                    finally:
                        self.suppress_byte_return_x = prev_suppress_dl
                    self.emit(f"\tSTA {d_asm}")
                else:
                    prev_force_dl: bool = self.force_word_result
                    self.force_word_result = True
                    try:
                        self.gen_expr(d_arg)
                    finally:
                        self.force_word_result = prev_force_dl
                    self.emit(f"\tSTA {d_asm}")
                    self.emit(f"\tSTX {d_asm}+1")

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

    def _emit_struct_literal_store(
        self,
        base_asm: str,
        struct_info: StructInfo,
        values: Sequence[Expr | InitValue],
        *,
        base_offset: int = 0,
        ctx_name: str | None = None,
    ) -> None:
        """Store a struct literal into memory at base_asm + base_offset."""
        if len(values) != len(struct_info.fields):
            ctx = f"'{ctx_name}'" if ctx_name else "struct"
            self._raise_error(
                f"Struct literal for {ctx} has {len(values)} field(s), "
                f"expected {len(struct_info.fields)}"
            )

        def emit_scalar(field: StructFieldInfo, val: Expr | InitValue, offset: int) -> int:
            if isinstance(val, ExprInit):
                val = val.expr
            if not isinstance(val, Expr):
                self._raise_error("Struct literal field requires expression")
            if field.is_pointer or field.base_type == "WORD":
                prev_force = self.force_word_result
                prev_suppress = self.suppress_byte_return_x
                self.force_word_result = True
                self.suppress_byte_return_x = False
                try:
                    self.gen_expr(val)
                finally:
                    self.force_word_result = prev_force
                    self.suppress_byte_return_x = prev_suppress
                self.emit(f"\tSTA {base_asm}+{offset}")
                self.emit(f"\tSTX {base_asm}+{offset+1}")
                return 2

            prev_suppress = self.suppress_byte_return_x
            self.suppress_byte_return_x = True
            try:
                self.gen_expr(val)
            finally:
                self.suppress_byte_return_x = prev_suppress
            self.emit(f"\tSTA {base_asm}+{offset}")
            return 1

        def is_struct_type(field: StructFieldInfo) -> bool:
            if field.is_pointer:
                return False
            if not self.struct_registry:
                return False
            return self.struct_registry.is_defined(field.base_type)

        offset = base_offset
        for field, val in zip(struct_info.fields, values):
            if field.array_sizes:
                if not isinstance(val, ListInit):
                    self._raise_error("Struct literal array field requires list initializer")
                total = 1
                for dim in field.array_sizes:
                    if dim is None:
                        self._raise_error("Struct literal array field has unknown size")
                    total *= dim
                if len(val.values) != total:
                    self._raise_error(
                        f"Struct literal array field has {len(val.values)} value(s), expected {total}"
                    )
                for elem in val.values:
                    if is_struct_type(field):
                        if not isinstance(elem, ListInit):
                            self._raise_error("Struct array element requires list initializer")
                        nested = self.struct_registry.lookup(field.base_type) if self.struct_registry else None
                        if nested is None:
                            self._raise_error("Struct array element type is undefined")
                        self._emit_struct_literal_store(
                            base_asm,
                            nested,
                            elem.values,
                            base_offset=offset,
                            ctx_name=ctx_name,
                        )
                        offset += nested.size
                    else:
                        offset += emit_scalar(field, elem, offset)
                continue

            if is_struct_type(field):
                if not isinstance(val, ListInit):
                    self._raise_error("Nested struct field requires list initializer")
                nested = self.struct_registry.lookup(field.base_type) if self.struct_registry else None
                if nested is None:
                    self._raise_error("Nested struct type is undefined")
                self._emit_struct_literal_store(
                    base_asm,
                    nested,
                    val.values,
                    base_offset=offset,
                    ctx_name=ctx_name,
                )
                offset += nested.size
                continue

            offset += emit_scalar(field, val, offset)


    def gen_stmt(self, stmt):
        """Generate assembly for a statement node.
        Dispatches to statement-specific emitters.
        """
        from ast_nodes import IncbinDirective
        # Emit source comment for this statement
        self.emit_src_comment_for_stmt(stmt)

        if isinstance(stmt, IncbinDirective):
            self.emit(f'.incbin "{stmt.filename}"')
            return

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
                    self.gen_expr(val_expr)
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
                        self._emit_struct_literal_store(self.current_func_return_buf, struct_info, stmt.expr.values, ctx_name="return")
                    else:
                        _ret_st: SemType = self.tc_check(stmt.expr).sem_type
                        if not _ret_st.is_struct or _ret_st.is_pointer:
                            self._raise_error("RETURN expects a struct value")
                        if _ret_st.base.upper() != struct_info.name.upper():
                            self._raise_error("RETURN struct type mismatch")
                        self._gen_struct_copy(self.current_func_return_buf, stmt.expr, struct_info)
                    self.emit(f"\tLDA #<{self.current_func_return_buf}")
                    self.emit(f"\tLDX #>{self.current_func_return_buf}")
                else:
                    # Same evaluation as the RHS of an assignment to a variable of the return
                    # type: BYTE → A, WORD / pointer → A/X, LONG → MATH0 (promoted / narrowed).
                    _ret_t = ExprType(SemType(cast(str, self.current_func_return_type),
                                              self.current_func_return_is_pointer), ExprKind.VALUE)
                    _ret_expr: Expr = fold_expr(subst_const(stmt.expr, cast(SymbolTable, self.current_symtab)))
                    self._gen_store_value(_ret_t, _ret_expr, self.tc_check(_ret_expr))
                    if _ret_t.sem_type.width == 1:
                        self._set_flags_from_a()

            self.emit("\tRTS")
            return

        if isinstance(stmt, SwitchStmt):
            self._gen_switch(stmt)
            return
        
        if isinstance(stmt, IfStmt):
            cond: Expr = subst_const(stmt.cond, cast(SymbolTable, self.current_symtab))
            cond: Expr = fold_expr(cond)

            if isinstance(cond, IntLiteral):
                if (cond.value & 0xFFFF) != 0:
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
            lbl_start: str = self.new_label("while")
            lbl_end: str   = self.new_label("endwhile")
            lbl_body: str  = self.new_label("while_body")

            # PUSH
            self.loop_stack.append((lbl_start, lbl_end))
            self.break_stack.append(lbl_end)

            cond: Expr = subst_const(stmt.cond, cast(SymbolTable, self.current_symtab))
            cond: Expr = fold_expr(cond)

            self.emit(f"{lbl_start}:")

            if isinstance(cond, IntLiteral):
                if (cond.value & 0xFFFF) == 0:
                    self.emit(f"{lbl_end}:")
                    self.loop_stack.pop()
                    self.break_stack.pop()
                    return
                self.emit(f"{lbl_body}:")
                for s in stmt.body:
                    self.gen_stmt(s)
                self.emit(f"\tJMP {lbl_start}")
                self.emit(f"{lbl_end}:")
                self.loop_stack.pop()
                self.break_stack.pop()
                return

            # Jump code: relations, &&, || and ! branch directly (no 0/1 value)
            self._emit_cond_branch(cond, lbl_true=lbl_body, lbl_false=lbl_end)

            self.emit(f"{lbl_body}:")

            for s in stmt.body:
                self.gen_stmt(s)

            self.emit(f"\tJMP {lbl_start}")
            self.emit(f"{lbl_end}:")

            # POP
            self.loop_stack.pop()
            self.break_stack.pop()
            return

        if isinstance(stmt, RepeatUntilStmt):
            lbl_start: str = self.new_label("repeat")
            lbl_cond: str = self.new_label("repeat_cond")
            lbl_end: str = self.new_label("endrepeat")

            # PUSH: continue should jump to condition check
            self.loop_stack.append((lbl_cond, lbl_end))
            self.break_stack.append(lbl_end)

            self.emit(f"{lbl_start}:")
            for s in stmt.body:
                self.gen_stmt(s)

            self.emit(f"{lbl_cond}:")
            cond: Expr = subst_const(stmt.cond, cast(SymbolTable, self.current_symtab))
            cond: Expr = fold_expr(cond)

            if isinstance(cond, IntLiteral):
                if (cond.value & 0xFFFF) != 0:
                    self.emit(f"{lbl_end}:")
                    self.loop_stack.pop()
                    self.break_stack.pop()
                    return
                self.emit(f"\tJMP {lbl_start}")
                self.emit(f"{lbl_end}:")
                self.loop_stack.pop()
                self.break_stack.pop()
                return

            # Jump code: exit when the condition holds, otherwise loop again
            self._emit_cond_branch(cond, lbl_true=lbl_end, lbl_false=lbl_start)

            self.emit(f"{lbl_end}:")

            # POP
            self.loop_stack.pop()
            self.break_stack.pop()
            return
        
        if isinstance(stmt, BreakStmt):
            if not self.break_stack:
                self._raise_error("BREAK outside of loop or switch")
            end_label = self.break_stack[-1]
            self.emit(f"\tJMP {end_label}")
            return

        if isinstance(stmt, ContinueStmt):
            if not self.loop_stack:
                self._raise_error("CONTINUE outside of loop")
            start_label, _ = self.loop_stack[-1]
            self.emit(f"\tJMP {start_label}")
            return

        # (Duplicate IfStmt handler removed; handled earlier with const folding)
        
        if isinstance(stmt, ForStmt):
            self._gen_for(stmt)
            return


        self._raise_error(f"Unhandled statement type: {type(stmt).__name__}")

    def gen_func(self, func: AnalyzedFunc) -> None:
        """Generate assembly for a function body.
        Emits prologue, body, and return handling.
        """
        self._routine_addr_taken = address_taken_names(func.ast.body, func.locals)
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
    def _emit_cond_branch(self, cond: Expr, *, lbl_true: str, lbl_false: str) -> None:
        """Emit code that continues at lbl_true or lbl_false.

        Contract (same as _emit_relational_branch): the caller places lbl_true directly
        after the emitted code — it is reached by fall-through or short branches;
        lbl_false is reached by JMP.  && and || always short-circuit:
            a && b  →  cond(a, M, F)  M: cond(b, T, F)
            a || b  →  cond(a, T1, N) T1: JMP T  N: cond(b, T, F)
        """
        if isinstance(cond, IntLiteral):
            if cond.value == 0:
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
        """(operand, index_var): index_var (plain BYTE variable) must be loaded into Y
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
            if self._index_is_plain_ldy(var, scale):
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
        saved = (self.assign_target_type, self.suppress_byte_return_x, self.force_word_result)
        self.assign_target_type = None
        self.suppress_byte_return_x = True
        self.force_word_result = False
        try:
            self.gen_expr(other)
        finally:
            self.assign_target_type, self.suppress_byte_return_x, self.force_word_result = saved
        operand, index_var = mem
        if index_var is not None:
            self._emit_index_to_reg(index_var, 1, "Y")   # LDY var — A untouched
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
        X must be cleared for a 16-bit consumer.  LONG context: zero-extended into MATH0."""
        lbl_t: str = self.new_label("bool_true")
        lbl_f: str = self.new_label("bool_false")
        lbl_e: str = self.new_label("bool_end")
        need_x: bool = self._byte_load_needs_x() or self.force_word_result
        saved = (self.assign_target_type, self.suppress_byte_return_x, self.force_word_result)
        self.assign_target_type = None
        self.suppress_byte_return_x = False
        self.force_word_result = False
        try:
            self._emit_cond_branch(cond, lbl_true=lbl_t, lbl_false=lbl_f)
        finally:
            self.assign_target_type, self.suppress_byte_return_x, self.force_word_result = saved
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
            return IntLiteral(0 if cond.value else 1)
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

    # Branch on the truth value (non-zero) of an expression of any width.
    # Make Z and N reflect A when the code emitted so far does not guarantee it.
    def _set_flags_from_a(self) -> None:
        """A BYTE value is followed by BEQ / BNE here or, for a function result, in the caller
        (`JSR _F / BEQ`).  With -O1 regopt removes the CMP when the flags are not used."""
        for line in reversed(self.code):
            code: str = line.split(";", 1)[0].strip()
            if not code or "=" in code and not code.endswith(":"):
                continue
            op, _, operand = code.upper().partition(" ")
            operand = operand.strip()
            from_a: bool = (op in {"LDA", "ADC", "SBC", "AND", "ORA", "EOR", "TXA", "TYA", "PLA"}
                            or op in {"ASL", "LSR", "ROL", "ROR", "INC", "DEC"} and operand in ("", "A")
                            or op == "JSR" and operand.startswith("_") and not operand.startswith("__"))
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
            prev_suppress: bool = self.suppress_byte_return_x
            if not is_word_cond and not is_long_cond:
                self.suppress_byte_return_x = True
            try:
                self.gen_expr(cond)
            finally:
                self.suppress_byte_return_x = prev_suppress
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

    # Relational branch with operand types as seen by tc_check (promotions already applied).
    def _emit_relational_branch_body(self, cond: BinaryExpr, *, lbl_true: str, lbl_false: str) -> None:
        """8-bit compares suppress the LDX #$00 of BYTE loads."""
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
        is_16bit: bool = not is_32bit and (left_t.sem_type.base == "WORD" or right_t.sem_type.base == "WORD" or left_t.sem_type.is_pointer or right_t.sem_type.is_pointer)

        # Fast path: WORD == 0 / WORD != 0  →  LDA lo; ORA hi; BEQ/BNE
        if is_16bit and not is_32bit and cond.op in (BinOp.EQ, BinOp.NE):
            _zb_word_expr: Expr | None = None
            if isinstance(cond.right, IntLiteral) and cond.right.value == 0:
                _zb_word_expr = cond.left
            elif isinstance(cond.left, IntLiteral) and cond.left.value == 0:
                _zb_word_expr = cond.right
            if _zb_word_expr is not None:
                if isinstance(_zb_word_expr, Identifier):
                    _zb_sym: Symbol = self.current_symtab.lookup(_zb_word_expr.name)
                    _zb_asm: str = _zb_sym.asm_name()
                    self.emit(f"\tLDA {_zb_asm}")
                    self.emit(f"\tORA {_zb_asm}+1")
                else:
                    self.gen_expr(_zb_word_expr)
                    self.emit("\tSTX TMP0")
                    self.emit("\tORA TMP0")
                if cond.op == BinOp.NE:
                    self.emit(f"\tBNE {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                else:  # EQ
                    self.emit(f"\tBNE {lbl_false}")
                    # fall through to lbl_true handled by caller
                    self.emit(f"\tJMP {lbl_true}")
                return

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


        # Fast path: compare-to-zero simplification (unsigned)
        if isinstance(cond.right, IntLiteral) and (cond.right.value & 0xFFFF) == 0:
            if is_16bit and cond.op in {BinOp.EQ, BinOp.LE, BinOp.NE, BinOp.GT}:
                # OPT-13: Use ORA to test WORD == 0 / != 0 in 3 instructions.
                # For simple identifiers: LDA var; ORA var+1; BEQ/BNE
                # For complex: gen_expr -> A=lo, X=hi; STA TMP4; TXA; ORA TMP4; BEQ/BNE
                branch_if_zero = cond.op in {BinOp.EQ, BinOp.LE}
                if isinstance(cond.left, Identifier):
                    _sym13 = self.current_symtab.lookup(cond.left.name)
                    if (not _sym13.is_array and _sym13.address is None
                            and not _sym13.is_volatile and not _sym13.is_port):
                        _asm13 = _sym13.asm_name()
                        self.emit(f"\tLDA {_asm13}")
                        self.emit(f"\tORA {_asm13}+1")
                        if branch_if_zero:
                            self.emit(f"\tBEQ {lbl_true}")
                        else:
                            self.emit(f"\tBNE {lbl_true}")
                        self.emit(f"\tJMP {lbl_false}")
                        return
                # General case: evaluate expression, result in A (lo) / X (hi)
                prev_suppress: bool = self.suppress_byte_return_x
                try:
                    self.gen_expr(cond.left)
                finally:
                    self.suppress_byte_return_x = prev_suppress
                if left_t.sem_type.base != "WORD" and not left_t.sem_type.is_pointer:
                    self.emit("\tLDX #$00")
                self.used_temps.add("TMP4")
                self.emit("\tSTA TMP4")
                self.emit("\tTXA")
                self.emit("\tORA TMP4")
                if branch_if_zero:
                    self.emit(f"\tBEQ {lbl_true}")
                else:
                    self.emit(f"\tBNE {lbl_true}")
                self.emit(f"\tJMP {lbl_false}")
                return
            prev_suppress = self.suppress_byte_return_x
            if not is_16bit:
                self.suppress_byte_return_x = True
            try:
                self.gen_expr(cond.left)
            finally:
                self.suppress_byte_return_x = prev_suppress
            if is_16bit:
                if left_t.sem_type.base != "WORD" and not left_t.sem_type.is_pointer:
                    self.emit("\tLDX #$00")
                if cond.op == BinOp.GE:
                    self.emit(f"\tJMP {lbl_true}")
                    return
                if cond.op == BinOp.LT:
                    self.emit(f"\tJMP {lbl_false}")
                    return
            else:
                self._set_flags_from_a()
                if cond.op in {BinOp.EQ, BinOp.LE}:
                    self.emit(f"\tBEQ {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op in {BinOp.NE, BinOp.GT}:
                    self.emit(f"\tBNE {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.GE:
                    self.emit(f"\tJMP {lbl_true}")
                    return
                if cond.op == BinOp.LT:
                    self.emit(f"\tJMP {lbl_false}")
                    return

        cmp_lo = "TMP0"
        cmp_hi = "TMP0+1"

        # Fast path: 16-bit compare against a simple right identifier without TMP0
        if is_16bit and isinstance(cond.right, Identifier):
            right_sym: Symbol = self.current_symtab.lookup(cond.right.name)
            if (not right_sym.is_array and right_sym.address is None and
                not right_sym.is_volatile and not right_sym.is_port):
                cmp_lo = right_sym.asm_name()
                cmp_hi = f"{cmp_lo}+1"
                if right_sym.type.base != "WORD" and not right_sym.type.is_pointer:
                    cmp_hi = "#$00"

                # If left is a simple identifier, load high byte first and only load low on demand.
                if isinstance(cond.left, Identifier):
                    left_sym: Symbol = self.current_symtab.lookup(cond.left.name)
                    if (not left_sym.is_array and left_sym.address is None and
                        not left_sym.is_volatile and not left_sym.is_port):
                        left_lo = left_sym.asm_name()
                        left_hi = f"{left_lo}+1"
                        left_hi_immediate = False
                        if left_sym.type.base != "WORD" and not left_sym.type.is_pointer:
                            left_hi = "#$00"
                            left_hi_immediate = True

                        def load_left_high() -> None:
                            """Load left high.
                            Internal helper used during code generation.
                            """
                            if left_hi_immediate:
                                self.emit("\tLDX #$00")
                            else:
                                self.emit(f"\tLDX {left_hi}")

                        def load_left_low() -> None:
                            """Load left low.
                            Internal helper used during code generation.
                            """
                            self.emit(f"\tLDA {left_lo}")

                        # If right high byte is zero, we can simplify LT/LE/GT/GE.
                        if cmp_hi == "#$00" and cond.op in {BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE}:
                            load_left_high()
                            if cond.op == BinOp.LT:
                                lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                                self.emit("\tCPX #$00")
                                self.emit(f"\tBNE {lbl_else_tmp}")
                                load_left_low()
                                self.emit(f"\tCMP {cmp_lo}")
                                self.emit(f"\tBCC {lbl_true}")
                                self.emit(f"{lbl_else_tmp}:")
                                self.emit(f"\tJMP {lbl_false}")
                                return
                            if cond.op == BinOp.LE:
                                lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                                self.emit("\tCPX #$00")
                                self.emit(f"\tBNE {lbl_else_tmp}")
                                load_left_low()
                                self.emit(f"\tCMP {cmp_lo}")
                                self.emit(f"\tBCC {lbl_true}")
                                self.emit(f"\tBEQ {lbl_true}")
                                self.emit(f"{lbl_else_tmp}:")
                                self.emit(f"\tJMP {lbl_false}")
                                return
                            if cond.op == BinOp.GT:
                                self.emit("\tCPX #$00")
                                self.emit(f"\tBNE {lbl_true}")
                                load_left_low()
                                self.emit(f"\tCMP {cmp_lo}")
                                self.emit(f"\tBEQ {lbl_false}")
                                self.emit(f"\tBCS {lbl_true}")
                                self.emit(f"\tJMP {lbl_false}")
                                return
                            if cond.op == BinOp.GE:
                                self.emit("\tCPX #$00")
                                self.emit(f"\tBNE {lbl_true}")
                                load_left_low()
                                self.emit(f"\tCMP {cmp_lo}")
                                self.emit(f"\tBCS {lbl_true}")
                                self.emit(f"\tJMP {lbl_false}")
                                return

                        if cond.op == BinOp.EQ:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            load_left_high()
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBNE {lbl_else_tmp}")
                            load_left_low()
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBEQ {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.NE:
                            load_left_high()
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBNE {lbl_true}")
                            load_left_low()
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBNE {lbl_true}")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.LT:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            load_left_high()
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBCC {lbl_true}")
                            self.emit(f"\tBNE {lbl_else_tmp}")
                            load_left_low()
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBCC {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.LE:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            lbl_chk_hi: str = self.new_label("LE_CHK_HI")
                            load_left_high()
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBCC {lbl_true}")
                            self.emit(f"\tBEQ {lbl_chk_hi}")
                            self.emit(f"\tBNE {lbl_else_tmp}")
                            self.emit(f"{lbl_chk_hi}:")
                            load_left_low()
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBCC {lbl_true}")
                            self.emit(f"\tBEQ {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.GT:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            lbl_gt_check_low: str = self.new_label("GT_CHECK_LOW")
                            load_left_high()
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBCC {lbl_else_tmp}")
                            self.emit(f"\tBEQ {lbl_gt_check_low}")
                            self.emit(f"\tJMP {lbl_true}")
                            self.emit(f"{lbl_gt_check_low}:")
                            load_left_low()
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBEQ {lbl_else_tmp}")
                            self.emit(f"\tBCS {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.GE:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            lbl_ge_check_low: str = self.new_label("GE_CHECK_LOW")
                            load_left_high()
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBCC {lbl_else_tmp}")
                            self.emit(f"\tBEQ {lbl_ge_check_low}")
                            self.emit(f"\tJMP {lbl_true}")
                            self.emit(f"{lbl_ge_check_low}:")
                            load_left_low()
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBCS {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return

                # Load left side into A/X
                self.gen_expr(cond.left)
                if left_t.sem_type.base != "WORD" and not left_t.sem_type.is_pointer:
                    self.emit("\tLDX #$00")

                if cond.op == BinOp.EQ:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBNE {lbl_else_tmp}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBEQ {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.NE:
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBNE {lbl_true}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBNE {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.LT:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"\tBNE {lbl_else_tmp}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.LE:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    lbl_chk_hi: str = self.new_label("LE_CHK_HI")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"\tBEQ {lbl_chk_hi}")
                    self.emit(f"\tBNE {lbl_else_tmp}")
                    self.emit(f"{lbl_chk_hi}:")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"\tBEQ {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.GT:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    lbl_gt_check_low: str = self.new_label("GT_CHECK_LOW")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBCC {lbl_else_tmp}")
                    self.emit(f"\tBEQ {lbl_gt_check_low}")
                    self.emit(f"\tJMP {lbl_true}")
                    self.emit(f"{lbl_gt_check_low}:")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBEQ {lbl_else_tmp}")
                    self.emit(f"\tBCS {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.GE:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    lbl_ge_check_low: str = self.new_label("GE_CHECK_LOW")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBCC {lbl_else_tmp}")
                    self.emit(f"\tBEQ {lbl_ge_check_low}")
                    self.emit(f"\tJMP {lbl_true}")
                    self.emit(f"{lbl_ge_check_low}:")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBCS {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return

        # Fast path: both operands are simple WORD identifiers → evaluate right into TMP0 and compare
        if is_16bit and isinstance(cond.left, Identifier) and isinstance(cond.right, Identifier):
            left_sym: Symbol = self.current_symtab.lookup(cond.left.name)
            right_sym: Symbol = self.current_symtab.lookup(cond.right.name)
            # Only handle simple variables (not arrays, not fixed addresses, not volatile/ports)
            if (not left_sym.is_array and left_sym.address is None and not left_sym.is_volatile and
                not right_sym.is_array and right_sym.address is None and not right_sym.is_volatile):
                # Evaluate right into TMP0/TMP0+1
                self.gen_expr(cond.right)
                if right_sym.type.base != "WORD" and not right_sym.type.is_pointer:
                    # Ensure high byte defined
                    self.emit("\tLDX #$00     ; fast 16-bit compare setup")
                self.emit("\tSTA TMP0")
                self.emit("\tSTX TMP0+1")

                # Load left into A/X for comparison
                self.gen_expr(cond.left)
                if left_sym.type.base != "WORD" and not left_sym.type.is_pointer:
                    self.emit("\tLDX #$00     ; fast 16-bit compare setup")

                # Now do op-specific branching using TMP0 as right value
                if cond.op == BinOp.EQ:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    self.emit(f"\tCPX TMP0+1")
                    self.emit(f"\tBNE {lbl_else_tmp}")
                    self.emit(f"\tCMP TMP0")
                    self.emit(f"\tBEQ {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.NE:
                    self.emit(f"\tCPX TMP0+1")
                    self.emit(f"\tBNE {lbl_true}")
                    self.emit(f"\tCMP TMP0")
                    self.emit(f"\tBNE {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.LT:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    # Compare high byte first
                    self.emit(f"\tCPX TMP0+1")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"\tBNE {lbl_else_tmp}")
                    # High bytes equal, compare low byte
                    self.emit(f"\tCMP TMP0")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.LE:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    lbl_chk_hi: str = self.new_label("LE_CHK_HI")
                    # Compare high byte first
                    self.emit(f"\tCPX TMP0+1")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"\tBEQ {lbl_chk_hi}")
                    self.emit(f"\tBNE {lbl_else_tmp}")
                    # High bytes equal, compare low byte
                    self.emit(f"{lbl_chk_hi}:")
                    self.emit(f"\tCMP TMP0")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"\tBEQ {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.GT:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    lbl_gt_check_low: str = self.new_label("GT_CHECK_LOW")
                    # Compare high byte first
                    self.emit(f"\tCPX TMP0+1")
                    self.emit(f"\tBCC {lbl_else_tmp}")
                    self.emit(f"\tBEQ {lbl_gt_check_low}")
                    self.emit(f"\tJMP {lbl_true}")
                    self.emit(f"{lbl_gt_check_low}:")
                    # High bytes equal, compare low byte
                    self.emit(f"\tCMP TMP0")
                    self.emit(f"\tBEQ {lbl_else_tmp}")
                    self.emit(f"\tBCS {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.GE:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    lbl_ge_check_low: str = self.new_label("GE_CHECK_LOW")
                    # Compare high byte first
                    self.emit(f"\tCPX TMP0+1")
                    self.emit(f"\tBCC {lbl_else_tmp}")
                    self.emit(f"\tBEQ {lbl_ge_check_low}")
                    self.emit(f"\tJMP {lbl_true}")
                    self.emit(f"{lbl_ge_check_low}:")
                    # High bytes equal, compare low byte
                    self.emit(f"\tCMP TMP0")
                    self.emit(f"\tBCS {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return

        # Optimize: if right side is a constant, use immediate addressing
        use_immediate: bool = isinstance(cond.right, IntLiteral)
        
        if use_immediate:
            right_literal: IntLiteral = cast(IntLiteral, cond.right)
            const_val: int = right_literal.value & 0xFFFF
            const_lo: int = const_val & 0xFF
            const_hi: int = (const_val >> 8) & 0xFF
            cmp_lo: str = f"#${const_lo:02X}"
            cmp_hi: str = f"#${const_hi:02X}"

            # Fast path: word identifier vs constant → defer loading X until low byte matches
            if is_16bit and isinstance(cond.left, Identifier):
                sym: Symbol = self.current_symtab.lookup(cond.left.name)
                if cond.op == BinOp.EQ:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    self.emit(f"\tLDA {self._sym_operand(sym, low_byte=True)}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBNE {lbl_else_tmp}")
                    self.emit(f"\tLDX {self._sym_operand(sym, low_byte=False)}")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBEQ {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return

                # Optimize: 16-bit compare against a simple right identifier without TMP0
                if is_16bit and isinstance(cond.right, Identifier) and isinstance(cond.left, (Identifier, IntLiteral)):
                    right_sym: Symbol = self.current_symtab.lookup(cond.right.name)
                    if (not right_sym.is_array and right_sym.address is None and
                        not right_sym.is_volatile and not right_sym.is_port):
                        right_asm: str = right_sym.asm_name()
                        cmp_lo = right_asm
                        cmp_hi = f"{right_asm}+1"
                        if right_sym.type.base != "WORD" and not right_sym.type.is_pointer:
                            cmp_hi = "#$00"

                        # Load left side into A/X
                        self.gen_expr(cond.left)
                        if is_16bit and left_t.sem_type.base != "WORD" and not left_t.sem_type.is_pointer:
                            self.emit("\tLDX #$00")

                        if cond.op == BinOp.EQ:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBNE {lbl_else_tmp}")
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBEQ {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.NE:
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBNE {lbl_true}")
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBNE {lbl_true}")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.LT:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBCC {lbl_true}")
                            self.emit(f"\tBNE {lbl_else_tmp}")
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBCC {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.LE:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            lbl_chk_hi: str = self.new_label("LE_CHK_HI")
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBCC {lbl_true}")
                            self.emit(f"\tBEQ {lbl_chk_hi}")
                            self.emit(f"\tBNE {lbl_else_tmp}")
                            self.emit(f"{lbl_chk_hi}:")
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBCC {lbl_true}")
                            self.emit(f"\tBEQ {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.GT:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            lbl_gt_check_low: str = self.new_label("GT_CHECK_LOW")
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBCC {lbl_else_tmp}")
                            self.emit(f"\tBEQ {lbl_gt_check_low}")
                            self.emit(f"\tJMP {lbl_true}")
                            self.emit(f"{lbl_gt_check_low}:")
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBEQ {lbl_else_tmp}")
                            self.emit(f"\tBCS {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                        if cond.op == BinOp.GE:
                            lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                            lbl_ge_check_low: str = self.new_label("GE_CHECK_LOW")
                            self.emit(f"\tCPX {cmp_hi}")
                            self.emit(f"\tBCC {lbl_else_tmp}")
                            self.emit(f"\tBEQ {lbl_ge_check_low}")
                            self.emit(f"\tJMP {lbl_true}")
                            self.emit(f"{lbl_ge_check_low}:")
                            self.emit(f"\tCMP {cmp_lo}")
                            self.emit(f"\tBCS {lbl_true}")
                            self.emit(f"{lbl_else_tmp}:")
                            self.emit(f"\tJMP {lbl_false}")
                            return
                if cond.op == BinOp.NE:
                    self.emit(f"\tLDA {self._sym_operand(sym, low_byte=True)}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBNE {lbl_true}")
                    self.emit(f"\tLDX {self._sym_operand(sym, low_byte=False)}")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBNE {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.LT:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    self.emit(f"\tLDX {self._sym_operand(sym, low_byte=False)}")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBCC {lbl_true}")
                    if const_lo == 0:
                        # low < 0 is always false — high byte check is sufficient
                        pass
                    else:
                        self.emit(f"\tBNE {lbl_else_tmp}")
                        self.emit(f"\tLDA {self._sym_operand(sym, low_byte=True)}")
                        self.emit(f"\tCMP {cmp_lo}")
                        self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.LE:
                    self.emit(f"\tLDX {self._sym_operand(sym, low_byte=False)}")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBCC {lbl_true}")
                    if const_lo == 0:
                        # high == const_hi AND low <= 0 → always true; just BEQ true
                        self.emit(f"\tBEQ {lbl_true}")
                        self.emit(f"\tJMP {lbl_false}")
                    else:
                        lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                        self.emit(f"\tBNE {lbl_else_tmp}")
                        self.emit(f"\tLDA {self._sym_operand(sym, low_byte=True)}")
                        self.emit(f"\tCMP {cmp_lo}")
                        self.emit(f"\tBCC {lbl_true}")
                        self.emit(f"\tBEQ {lbl_true}")
                        self.emit(f"{lbl_else_tmp}:")
                        self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.GT:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    self.emit(f"\tLDX {self._sym_operand(sym, low_byte=False)}")
                    self.emit(f"\tCPX {cmp_hi}")
                    self.emit(f"\tBCC {lbl_else_tmp}")
                    if const_lo == 0:
                        # high > const_hi → true; high == const_hi → check low != 0
                        self.emit(f"\tBNE {lbl_true}")
                        self.emit(f"\tLDA {self._sym_operand(sym, low_byte=True)}")
                        self.emit(f"\tBNE {lbl_true}")
                    else:
                        lbl_gt_check_low: str = self.new_label("GT_CHECK_LOW")
                        self.emit(f"\tBEQ {lbl_gt_check_low}")
                        self.emit(f"\tJMP {lbl_true}")
                        self.emit(f"{lbl_gt_check_low}:")
                        self.emit(f"\tLDA {self._sym_operand(sym, low_byte=True)}")
                        self.emit(f"\tCMP {cmp_lo}")
                        self.emit(f"\tBEQ {lbl_else_tmp}")
                        self.emit(f"\tBCS {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.GE:
                    self.emit(f"\tLDX {self._sym_operand(sym, low_byte=False)}")
                    self.emit(f"\tCPX {cmp_hi}")
                    if const_lo == 0:
                        # high >= const_hi is sufficient (low >= 0 always true)
                        self.emit(f"\tBCS {lbl_true}")
                        self.emit(f"\tJMP {lbl_false}")
                    else:
                        lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                        lbl_ge_check_low: str = self.new_label("GE_CHECK_LOW")
                        self.emit(f"\tBCC {lbl_else_tmp}")
                        self.emit(f"\tBEQ {lbl_ge_check_low}")
                        self.emit(f"\tJMP {lbl_true}")
                        self.emit(f"{lbl_ge_check_low}:")
                        self.emit(f"\tLDA {self._sym_operand(sym, low_byte=True)}")
                        self.emit(f"\tCMP {cmp_lo}")
                        self.emit(f"\tBCS {lbl_true}")
                        self.emit(f"{lbl_else_tmp}:")
                        self.emit(f"\tJMP {lbl_false}")
                    return

            # Fast path: byte identifier vs constant → simple CMP without LDX
            if not is_16bit and isinstance(cond.left, Identifier) and left_t.sem_type.base == "BYTE":
                sym: Symbol = self.current_symtab.lookup(cond.left.name)
                asm: str = sym.asm_name()
                if cond.op == BinOp.EQ:
                    self.emit(f"\tLDA {asm}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBEQ {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.NE:
                    self.emit(f"\tLDA {asm}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBNE {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.LT:
                    self.emit(f"\tLDA {asm}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.LE:
                    self.emit(f"\tLDA {asm}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBCC {lbl_true}")
                    self.emit(f"\tBEQ {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.GT:
                    lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                    self.emit(f"\tLDA {asm}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBEQ {lbl_else_tmp}")
                    self.emit(f"\tBCS {lbl_true}")
                    self.emit(f"{lbl_else_tmp}:")
                    self.emit(f"\tJMP {lbl_false}")
                    return
                if cond.op == BinOp.GE:
                    self.emit(f"\tLDA {asm}")
                    self.emit(f"\tCMP {cmp_lo}")
                    self.emit(f"\tBCS {lbl_true}")
                    self.emit(f"\tJMP {lbl_false}")
                    return

            # Evaluate left into A/X
            self.gen_expr(cond.left)
            if is_16bit and left_t.sem_type.base != "WORD" and not left_t.sem_type.is_pointer:
                self.emit("\tLDX #$00")
        else:
            # Try simple byte operand optimization for 8-bit compares
            cmp_operand: str | None = self._simple_byte_operand(cond.right, is_16bit)

            if cmp_operand is not None:
                # Left operand only; right is accessed directly in CMP
                # Optimize: if left is also simple BYTE, load it directly without gen_expr to avoid unnecessary LDX #$00
                # This avoids the unneeded "LDX #$00" that would normally follow "LDA byte_var" (optimization at 6321)
                left_operand: str | None = self._simple_byte_operand(cond.left, is_16bit)
                if left_operand is not None:
                    self.emit(f"\tLDA {left_operand}")
                else:
                    self.gen_expr(cond.left)
                cmp_lo: str = cmp_operand
                # cmp_hi stays as "TMP0+1" but won't be used for 8-bit
            elif self._is_plain_load(cond.left):
                # Evaluate right into TMP0/(TMP0+1); loading a plain left keeps TMP0
                self.gen_expr(cond.right)
                if is_16bit and right_t.sem_type.base != "WORD" and not right_t.sem_type.is_pointer:
                    self.emit("\tLDX #$00")
                self.emit("\tSTA TMP0")
                if is_16bit:
                    self.emit("\tSTX TMP0+1")
                self.gen_expr(cond.left)
                if is_16bit and left_t.sem_type.base != "WORD" and not left_t.sem_type.is_pointer:
                    self.emit("\tLDX #$00")
                
                cmp_operand = "TMP0"
                cmp_lo = "TMP0"
                cmp_hi = "TMP0+1"
            else:
                # Both computed (the left one may use TMP0 / math routines): left first,
                # parked on MATH_STACK; right into TMP0; left reloaded (plain loads only)
                self.gen_expr(cond.left)
                if is_16bit and left_t.sem_type.base != "WORD" and not left_t.sem_type.is_pointer:
                    self.emit("\tLDX #$00")
                _park: int = self._ms_top
                if _park + 2 > 32:
                    self._raise_error("Expression is too complex (MATH_STACK overflow): Please simplify the expression.")
                self._ms_top += 2
                self.emit(f"\tSTA MATH_STACK+{_park}")
                if is_16bit:
                    self.emit(f"\tSTX MATH_STACK+{_park + 1}")
                self.gen_expr(cond.right)
                if is_16bit and right_t.sem_type.base != "WORD" and not right_t.sem_type.is_pointer:
                    self.emit("\tLDX #$00")
                self.emit("\tSTA TMP0")
                if is_16bit:
                    self.emit("\tSTX TMP0+1")
                self.emit(f"\tLDA MATH_STACK+{_park}")
                if is_16bit:
                    self.emit(f"\tLDX MATH_STACK+{_park + 1}")
                self._ms_top -= 2

                cmp_operand = "TMP0"
                cmp_lo = "TMP0"
                cmp_hi = "TMP0+1"

        if is_16bit:
            if cond.op == BinOp.EQ:
                lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                # Compare low byte first (faster for early mismatch)
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBNE {lbl_else_tmp}")
                self.emit(f"\tCPX {cmp_hi}")
                self.emit(f"\tBEQ {lbl_true}")
                self.emit(f"{lbl_else_tmp}:")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.NE:
                # Compare low byte first
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBNE {lbl_true}")
                self.emit(f"\tCPX {cmp_hi}")
                self.emit(f"\tBNE {lbl_true}")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.LT:
                lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                # Compare high byte first
                self.emit(f"\tCPX {cmp_hi}")
                self.emit(f"\tBCC {lbl_true}")
                self.emit(f"\tBNE {lbl_else_tmp}")
                # High bytes equal, check low byte
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBCC {lbl_true}")
                self.emit(f"{lbl_else_tmp}:")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.LE:
                lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                lbl_chk_hi: str = self.new_label("LE_CHK_HI")
                # Compare high byte first
                self.emit(f"\tCPX {cmp_hi}")
                self.emit(f"\tBCC {lbl_true}")
                self.emit(f"\tBEQ {lbl_chk_hi}")
                self.emit(f"\tBNE {lbl_else_tmp}")
                # High bytes equal, check low byte
                self.emit(f"{lbl_chk_hi}:")
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBCC {lbl_true}")
                self.emit(f"\tBEQ {lbl_true}")
                self.emit(f"{lbl_else_tmp}:")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.GT:
                lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                # Compare high byte first
                self.emit(f"\tCPX {cmp_hi}")
                self.emit(f"\tBCC {lbl_else_tmp}")
                self.emit(f"\tBNE {lbl_true}")
                # High bytes equal, check low byte
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBEQ {lbl_else_tmp}")
                self.emit(f"\tBCS {lbl_true}")
                self.emit(f"{lbl_else_tmp}:")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.GE:
                lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                # Compare high byte first
                self.emit(f"\tCPX {cmp_hi}")
                self.emit(f"\tBCC {lbl_else_tmp}")
                self.emit(f"\tBNE {lbl_true}")
                # High bytes equal, check low byte
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBCS {lbl_true}")
                self.emit(f"{lbl_else_tmp}:")
                self.emit(f"\tJMP {lbl_false}")
        else:
            # 8-bit patterns
            if cond.op == BinOp.EQ:
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBEQ {lbl_true}")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.NE:
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBNE {lbl_true}")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.LT:
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBCC {lbl_true}")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.LE:
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBCC {lbl_true}")
                self.emit(f"\tBEQ {lbl_true}")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.GT:
                lbl_else_tmp: str = self.new_label("REL_ELSE_TMP")
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBEQ {lbl_else_tmp}")
                self.emit(f"\tBCS {lbl_true}")
                self.emit(f"{lbl_else_tmp}:")
                self.emit(f"\tJMP {lbl_false}")
            elif cond.op == BinOp.GE:
                self.emit(f"\tCMP {cmp_lo}")
                self.emit(f"\tBCS {lbl_true}")
                self.emit(f"\tJMP {lbl_false}")
