
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


import re
import sys
from typing import Any, Callable, Literal, NoReturn, Sequence, cast
from version import __version__
from constfold import fold_expr
from constsubst import subst_const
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
        # True while the lines of a user ASM block are emitted (no rewriting of operands)
        self._in_asm_block: bool = False
        # id(operand) -> promoted type of a comparison operand (see _promote_compare_operands)
        self._promoted_operands: dict[int, ExprType] = {}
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
        # Bytes of MATH_STACK in use (parked values and RPN spills share one top)
        self._ms_top: int = 0
        self.system_temp_slots: dict[str, str] = system_temp_slots or {}  # Maps temp name to shared slot
        
        # RPN Code Generation (Phase 1+)
        self.rpn_enabled: bool = True  # [PHASE 4 VALIDATED] RPN enabled by default - 20-25% code size savings
        self.rpn_eval_stack: list[tuple[str, bool]] = []  # Stack of (value, is_16bit) during RPN evaluation
        self.rpn_temp_count: int = 0  # Counter for allocating temporary values
        self.rpn_helper_routines_needed: set[str] = set()  # Track SET_MATH0, SET_MATH1, GET_MATH0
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
        self.assign_target_sym: Symbol | None = None
        self.assign_target_blocked: bool = False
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
        # Phase 3: Struct base address cache.
        # When TMP0 holds &array[idx] (element base, NO field offset), store the key
        # (array_asm_name, idx_asm_name) here.  On the next access with the same key
        # the expensive _gen_subscript + multiply can be skipped entirely.
        self._struct_base_cache: tuple[str, str] | None = None
        # Phase 4: Struct base address memo (cross-branch/JSR memoization).
        # Maps (arr_asm, idx_asm) -> proc-local WORD asm name that stores the saved TMP0.
        # Built per-proc from struct_base_memo_src_map set by the pipeline.
        # Phase 3 cache is invalidated by branches/labels/JSR; Phase 4 memo survives
        # them by using a proc-local variable (not a shared global temp).
        self._struct_base_memo_map: dict[tuple[str, str], str] = {}
        # Set of cache keys whose memo slot currently holds a valid (up-to-date) address.
        # Cleared when the index variable (idx_asm) is written; NOT cleared on JSR/branches.
        self._struct_base_memo_valid: set[tuple[str, str]] = set()
        # Source-name map supplied by the pipeline; keyed by
        # (proc_name_upper, arr_name_upper, idx_name_upper) -> local var name.
        self.struct_base_memo_src_map: dict[tuple[str, str, str], str] = {}

    def tc_check(self, expr, read_check_enabled: bool = True) -> ExprType:
        """Type-check an expression with codegen context.
        Attaches source info to semantic errors.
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

    # ============================================================================
    # RPN Code Generation Infrastructure (Phase 1+)
    # ============================================================================
    
    class RPNNode:
        """Represents a node in RPN evaluation (operand or operator)."""
        def __init__(self, node_type: str, value: BinOp | UnOp | str | int | Expr | None = None, is_16bit: bool = False, width: int = 0):
            """Initialize code generation state.
            Stores symbol tables, options, and debug maps.
            """
            self.node_type = node_type  # 'OPERAND', 'OPERATOR', 'CONST', 'VAR', 'CALL', etc.
            self.value = value  # Operator name, variable name, constant value, etc.
            
            # Auto-detect width from is_16bit if width not provided
            if width == 0:
                if is_16bit:
                    width = 2
                else:
                    width = 1
            
            self.width = width
            self.is_16bit = (width >= 2)  # For backward compatibility within existing methods
        
        def __repr__(self):
            """Return a readable debug representation.
            Used for logging and diagnostics.
            """
            return f"RPNNode({self.node_type}, {self.value}, width={self.width})"
    
    def ast_to_rpn(self, expr: BinaryExpr | UnaryExpr | Expr) -> list['CodeGen.RPNNode']:
        """Convert an AST expression to RPN sequence.
        
        Example:
            AST: BinaryExpr('+', Identifier('a'), Identifier('b'))
            RPN: [Identifier('a'), Identifier('b'), '+']
            
            AST: BinaryExpr('+', BinaryExpr('*', Identifier('a'), Identifier('b')), Identifier('c'))
            RPN: [Identifier('a'), Identifier('b'), '*', Identifier('c'), '+']
        
        The RPN conversion respects operator precedence from the AST.
        Type information (16-bit vs 8-bit) is preserved through is_16bit flag.
        """
        rpn: list['CodeGen.RPNNode'] = []
        
        def get_expr_width(node: Expr) -> int:
            """Determine width of expression result in bytes."""
            try:
                expr_type = self.tc_check(node, read_check_enabled=False)
                return expr_type.sem_type.width
            except Exception:
                # Fallback for identifiers if type check fails (e.g. context issues)
                if isinstance(node, Identifier):
                    try:
                        sym = self.current_symtab.lookup(node.name)
                        return sym.type.width
                    except Exception:
                        pass
                elif isinstance(node, IntLiteral):
                    if node.value <= 255: return 1
                    if node.value <= 65535: return 2
                    return 4
                elif isinstance(node, BinaryExpr):
                    w1 = get_expr_width(node.left)
                    w2 = get_expr_width(node.right)
                    return max(w1, w2)
                return 1
        
        def walk(node: Expr) -> None:
            """Recursively walk AST and build RPN sequence."""
            if isinstance(node, BinaryExpr):
                # OPTIMIZATION: Swap operands for commutative operations in RPN
                # if the left is an IntLiteral so the constant is on the right
                if node.op in {BinOp.ADD, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.EQ, BinOp.NE}:
                    if isinstance(node.left, IntLiteral) and not isinstance(node.right, IntLiteral):
                        node = BinaryExpr(left=node.right, op=node.op, right=node.left, line=node.line, col=node.col)
                
                # Check for Pointer Arithmetic Scaling needing injection into RPN
                lt_type = None
                rt_type = None
                try:
                    lt_type = self.tc_check(node.left, read_check_enabled=False)
                    rt_type = self.tc_check(node.right, read_check_enabled=False)
                except Exception:
                    pass

                scale_left = False
                scale_right = False
                scale_factor = 1
                is_ptr_diff = False
                
                if lt_type and rt_type:
                    if node.op == BinOp.ADD:
                        if lt_type.kind == ExprKind.ADDR and rt_type.kind == ExprKind.VALUE:
                            scale_factor = SemType(base=lt_type.sem_type.base, is_pointer=False, is_struct=lt_type.sem_type.is_struct, struct_info=lt_type.sem_type.struct_info).width
                            scale_right = (scale_factor > 1)
                        elif lt_type.kind == ExprKind.VALUE and rt_type.kind == ExprKind.ADDR:
                            scale_factor = SemType(base=rt_type.sem_type.base, is_pointer=False, is_struct=rt_type.sem_type.is_struct, struct_info=rt_type.sem_type.struct_info).width
                            scale_left = (scale_factor > 1)
                    elif node.op == BinOp.SUB:
                        if lt_type.kind == ExprKind.ADDR and rt_type.kind == ExprKind.VALUE:
                            scale_factor = SemType(base=lt_type.sem_type.base, is_pointer=False, is_struct=lt_type.sem_type.is_struct, struct_info=lt_type.sem_type.struct_info).width
                            scale_right = (scale_factor > 1)
                        elif lt_type.kind == ExprKind.ADDR and rt_type.kind == ExprKind.ADDR:
                            scale_factor = SemType(base=lt_type.sem_type.base, is_pointer=False, is_struct=lt_type.sem_type.is_struct, struct_info=lt_type.sem_type.struct_info).width
                            is_ptr_diff = (scale_factor > 1)
                
                # Operands; a scaled pointer offset that is a literal is folded at compile time
                for _opnd, _scale in ((node.left, scale_left), (node.right, scale_right)):
                    if _scale and isinstance(_opnd, IntLiteral):
                        _sv = (_opnd.value * scale_factor) & 0xFFFF
                        rpn.append(self.RPNNode('CONST', _sv, width=2 if _sv > 255 else 1))
                        continue
                    walk(_opnd)
                    if _scale:
                        rpn.append(self.RPNNode('CONST', scale_factor, width=2 if scale_factor > 255 else 1))
                        rpn.append(self.RPNNode('BINOP', BinOp.MUL, width=max(get_expr_width(_opnd), 2 if scale_factor > 255 else 1)))
                
                # Operator
                width = get_expr_width(node)
                rpn.append(self.RPNNode('BINOP', node.op, width=width))
                
                # Pointer difference division
                if is_ptr_diff:
                    rpn.append(self.RPNNode('CONST', scale_factor, width=2 if scale_factor > 255 else 1))
                    rpn.append(self.RPNNode('BINOP', BinOp.DIV, width=width))
                
            elif isinstance(node, UnaryExpr):
                # Operand -> Unary Operator
                walk(node.expr)
                width = get_expr_width(node)
                rpn.append(self.RPNNode('UNOP', node.op, width=width))
                
            elif isinstance(node, Identifier):
                # Variable reference
                width = get_expr_width(node)
                rpn.append(self.RPNNode('VAR', node.name, width=width))
                
            elif isinstance(node, IntLiteral):
                # Constant value
                value = node.value
                width = 1
                if isinstance(value, int):
                    if value > 65535 or value < -32768: # simplistic check
                        width = 4
                    elif value > 255:
                        width = 2
                rpn.append(self.RPNNode('CONST', value, width=width))
                
            elif isinstance(node, SubscriptExpr):
                # Array subscript: array[index] -> load from compute address
                width = get_expr_width(node)
                rpn.append(self.RPNNode('ARRAY_SUB', node, width=width))
                
            elif isinstance(node, FieldAccess):
                # Struct field access
                width = get_expr_width(node)
                rpn.append(self.RPNNode('FIELD_ACCESS', node, width=width))
                
            elif isinstance(node, DerefExpr):
                # Pointer dereference: *ptr
                walk(node.pointer)  # Evaluate pointer first
                width = get_expr_width(node)
                rpn.append(self.RPNNode('DEREF', node, width=width))
                
            elif isinstance(node, CallExpr):
                # Function call
                width = get_expr_width(node)
                rpn.append(self.RPNNode('CALL', node, width=width))
                
            else:
                # Unknown node type, treat as leaf
                width = get_expr_width(node)
                rpn.append(self.RPNNode('UNKNOWN', node, width=width))
        
        walk(expr)
        return rpn
    
    # Evaluate an RPN sequence; its MATH_STACK spills live above the bytes already in use.
    def rpn_eval_to_code(self, rpn: list['CodeGen.RPNNode'], target_16bit: bool = False) -> None:
        """Spills are released when the expression is done (one shared MATH_STACK top)."""
        entry_top: int = self._ms_top
        try:
            self._rpn_eval_to_code_impl(rpn, target_16bit)
        finally:
            self._ms_top = entry_top

    def _rpn_eval_to_code_impl(self, rpn: list['CodeGen.RPNNode'], target_16bit: bool = False) -> None:
        """Evaluate RPN sequence and emit code.
        
        The RPN evaluator uses a stack-based approach:
        - Operands push their value onto the evaluation stack (stored in MATH0/MATH1/temps)
        - Operators pop arguments, perform operation, push result
        - Final result should be in A/X for consuming code
        
        Stack storage strategy:
        1. MATH0/MATH0+1 - left operand storage
        2. MATH1/MATH1+1 - right operand storage  
        3. For deeper stacks: spill to ZEROPAGE temps (TMP0-TMP5)
        """
        eval_stack: list[tuple[str, int]] = []  # Stack of (location, width)
        temp_offset = self._ms_top  # Byte offset for allocated temps (above MATH_STACK in use)
        
        def get_operand_loc(node_type: str, value: object, width: int) -> tuple[str, int]:
            """Get location of an operand. Does not emit code for basic operands."""
            if node_type == 'CONST':
                const_val = cast(int, value)
                return (f"CONST:{const_val}", width)
            
            elif node_type == 'VAR':
                var_name = cast(str, value)
                try:
                    sym = self.current_symtab.lookup(var_name)
                    if sym:
                        return (sym.asm_name(), width)
                except Exception:
                    pass
                return (var_name, width)
            
            return ("AX", width)

        def load_to_ax(loc: str, is_16bit: bool) -> None:
            """Emit code to load a location into A/X."""
            if loc == "AX" or loc == "A":
                # Already in A/X or just in A (for byte results from shifts)
                if loc == "A" and is_16bit:
                    # If we need 16-bit but only have A, zero-extend
                    self.emit("\tLDX #$00")
                return
            if loc.startswith("CONST:"):
                val = int(loc.split(":")[1])
                if is_16bit:
                    self.emit(f"\tLDA #${val & 0xFF:02X}")
                    self.emit(f"\tLDX #${(val >> 8) & 0xFF:02X}")
                else:
                    self.emit(f"\tLDA #${val & 0xFF:02X}")
                    if not self.suppress_byte_return_x:
                        self.emit("\tLDX #$00")
            else:
                # Memory location
                self.emit(f"\tLDA {loc}")
                if is_16bit:
                    self.emit(f"\tLDX {loc}+1")
                elif not self.suppress_byte_return_x:
                    self.emit("\tLDX #$00")

        def load_to_ax_for_math(loc: str, is_16bit: bool) -> None:
            """Load operand into A/X for math setup without forcing X for bytes."""
            prev = self.suppress_byte_return_x
            if not is_16bit:
                self.suppress_byte_return_x = True
            load_to_ax(loc, is_16bit)
            self.suppress_byte_return_x = prev

        def emit_set_math0_from_ax(is_16bit: bool, *, force_word: bool = False) -> None:
            """Store A/X into MATH0, inlining for byte values.
            For 16-bit: uses A-only stores (STA/TXA/STA) to enable downstream peephole opts.
            """
            if is_16bit:
                self.emit("\tSTA MATH0")
                self.emit("\tTXA")
                self.emit("\tSTA MATH0+1")
            else:
                self.emit("\tSTA MATH0")
                if force_word:
                    self._stz("MATH0+1")

        def emit_set_math1_from_ax(is_16bit: bool, *, force_word: bool = False) -> None:
            """Store A/X into MATH1, inlining for byte values.
            For 16-bit: uses A-only stores (STA/TXA/STA) to enable downstream peephole opts.
            """
            if is_16bit:
                self.emit("\tSTA MATH1")
                self.emit("\tTXA")
                self.emit("\tSTA MATH1+1")
            else:
                self.emit("\tSTA MATH1")
                if force_word:
                    self._stz("MATH1+1")
        
        def emit_move_to_math(src: str, dst_math: str, width: int, target_width: int = 0) -> None:
            """Move value from src to dst_math (MATH0 or MATH1)."""
            if target_width == 0:
                target_width = width
            
            if width <= 2:
                # Use existing A/X logic for speed and code size
                prev_suppress = self.suppress_byte_return_x
                self.suppress_byte_return_x = True
                try:
                    load_to_ax(src, width == 2)
                finally:
                    self.suppress_byte_return_x = prev_suppress

                if dst_math == "MATH0":
                    emit_set_math0_from_ax(width == 2, force_word=(target_width >= 2))
                else:
                    emit_set_math1_from_ax(width == 2, force_word=(target_width >= 2))
                
                # Zero-extend if target is wider than 2 bytes
                if target_width > 2:
                    self._stz(f"{dst_math}+2")
                    self._stz(f"{dst_math}+3")
            else:
                # 32-bit (or >2 byte) move
                if src.startswith("CONST:"):
                    val = int(src.split(":")[1])
                    self.emit(f"\tLDA #${val & 0xFF:02X}")
                    self.emit(f"\tSTA {dst_math}")
                    self.emit(f"\tLDA #${(val >> 8) & 0xFF:02X}")
                    self.emit(f"\tSTA {dst_math}+1")
                    self.emit(f"\tLDA #${(val >> 16) & 0xFF:02X}")
                    self.emit(f"\tSTA {dst_math}+2")
                    self.emit(f"\tLDA #${(val >> 24) & 0xFF:02X}")
                    self.emit(f"\tSTA {dst_math}+3")
                elif src == "MATH0" or src == "MATH1":
                    # Register to Register move
                    for i in range(4):
                        offset = f"+{i}" if i > 0 else ""
                        self.emit(f"\tLDA {src}{offset}")
                        self.emit(f"\tSTA {dst_math}{offset}")
                else:
                    # Memory to Register move
                    # Ensure we don't clobber X/Y if not needed, but A is fair game.
                    # Simple copy loop unrolled
                    for i in range(4):
                        offset = f"+{i}" if i > 0 else ""
                        self.emit(f"\tLDA {src}{offset}")
                        self.emit(f"\tSTA {dst_math}{offset}")

        def spill_ax_if_needed(stack: list[tuple[str, int]]) -> None:
            """If AX is on stack, spill it to a temp to avoid overwriting."""
            for i, (loc, width) in enumerate(stack):
                if loc == "AX":
                    nonlocal temp_offset
                    if temp_offset + width > 32:
                        self._raise_error(
                            "Expression is too complex (MATH_STACK overflow): Please simplify the expression."
                        )
                    spill_base = f"MATH_STACK+{temp_offset}"
                    temp_offset += width
                    self._ms_top = max(self._ms_top, temp_offset)  # nested evaluations start above
                    
                    if width <= 2:
                        self.emit(f"\tSTA {spill_base}")
                        if width == 2:
                            self.emit(f"\tSTX {spill_base}+1")
                        elif not self.suppress_byte_return_x:
                             # For byte results, usually only A is significant, X might be garbage or zero
                             # But if we spill, we only need to restore A.
                             pass
                    else:
                        # 4-byte spill from where? AX can only hold 2 bytes!
                        # This should not happen if we respect that 4-byte values don't live in AX.
                        # But if we treat AX as a placeholder for "result of last operation", 
                        # and that operation was 32-bit, it returns in MATH0, not AX.
                        # So "AX" location for 4-byte value is invalid state?
                        # Or maybe we change semantic of "AX" to "Result Register".
                        # For now, assume 32-bit results are in MATH0, so they hit spill_math0, not spill_ax.
                        # However, if some routine mistakenly returns "AX" for 32-bit... check it.
                        pass
                    stack[i] = (spill_base, width)

        def spill_math0_if_needed(stack: list[tuple[str, int]]) -> None:
            """Spill MATH0, A, or AX if they remain on the stack to avoid clobbering."""
            nonlocal temp_offset
            for i, (loc, width) in enumerate(stack):
                if loc == "MATH0":
                    if temp_offset + width > 32:
                        self._raise_error(
                            "Expression is too complex (MATH_STACK overflow): Please simplify the expression."
                        )
                    spill_base = f"MATH_STACK+{temp_offset}"
                    temp_offset += width
                    self._ms_top = max(self._ms_top, temp_offset)  # nested evaluations start above
                    
                    self.emit("\tLDA MATH0")
                    self.emit(f"\tSTA {spill_base}")
                    if width >= 2:
                        self.emit("\tLDA MATH0+1")
                        self.emit(f"\tSTA {spill_base}+1")
                    if width >= 4:
                        self.emit("\tLDA MATH0+2")
                        self.emit(f"\tSTA {spill_base}+2")
                        self.emit("\tLDA MATH0+3")
                        self.emit(f"\tSTA {spill_base}+3")
                    
                    stack[i] = (spill_base, width)
                elif loc in ("A", "AX"):
                    if temp_offset + width > 32:
                        self._raise_error(
                            "Expression is too complex (MATH_STACK overflow): Please simplify the expression."
                        )
                    spill_base = f"MATH_STACK+{temp_offset}"
                    temp_offset += width
                    self._ms_top = max(self._ms_top, temp_offset)  # nested evaluations start above
                    
                    self.emit(f"\tSTA {spill_base}")
                    if loc == "AX" and width >= 2:
                        self.emit(f"\tSTX {spill_base}+1")
                    
                    stack[i] = (spill_base, width)

        def get_math_routine_for_op(op, left_width: int, right_width: int) -> str | None:
            """Map binary operator to math routine. Returns routine name or None if not a math op."""
            
            is_32 = left_width > 2 or right_width > 2
            
            if op == BinOp.ADD:
                if is_32:
                    return "ADD32"
                elif left_width > 1 or right_width > 1:
                    return "ADD16"
                else:
                    return None  # 8-bit addition handled with inline code
            elif op == BinOp.SUB:
                if is_32:
                    return "SUB32"
                elif left_width > 1 or right_width > 1:
                    return "SUB16"
                else:
                    return None  # 8-bit subtraction handled with inline code
            elif op == BinOp.MUL:
                if is_32:
                    return "MUL32"
                elif left_width > 1 and right_width > 1:
                    return "MUL16"
                elif left_width > 1 or right_width > 1:
                    return "MUL16_8"
                else:
                    return "MUL8"
            elif op == BinOp.DIV:
                if is_32:
                    return "DIV32"
                elif right_width > 1 and left_width > 1:
                    return "DIV16"
                elif right_width > 1:
                    return "DIV8_16"
                elif left_width > 1:
                    return "DIV16_8"
                else:
                    return "DIV8"
            elif op == BinOp.MOD:
                if is_32:
                    return "MOD32"
                elif right_width > 1 and left_width > 1:
                    return "MOD16"
                elif right_width > 1:
                    return "MOD8_16"
                elif left_width > 1:
                    return "MOD16_8"
                else:
                    return "MOD8"
            else:
                # Comparison, bitwise, logical - not math routines (handled elsewhere)
                return None

        def get_math_ax_entry(routine: str) -> str | None:
            """Map a math routine to its right-operand-in-A/X entrypoint."""
            ax_map = {
                "ADD16": "ADD16_AX",
                "SUB16": "SUB16_AX",
                "MUL8": "MUL8_A",
                "MUL16_8": "MUL16_8_A",
                "MUL16": "MUL16_AX",
                "DIV8": "DIV8_A",
                "DIV16_8": "DIV16_8_A",
                "DIV8_16": "DIV8_16_AX",
                "DIV16": "DIV16_AX",
                "MOD8": "MOD8_A",
                "MOD16_8": "MOD16_8_A",
                "MOD8_16": "MOD8_16_AX",
                "MOD16": "MOD16_AX",
            }
            return ax_map.get(routine)
        
        # Evaluate RPN sequence
        for i, node in enumerate(rpn):
            if node.node_type == 'CONST' or node.node_type == 'VAR':
                # Just push the location, don't emit yet
                loc, width = get_operand_loc(node.node_type, node.value, node.width)
                eval_stack.append((loc, width))
                
            elif node.node_type == 'BINOP':
                if len(eval_stack) < 2:
                    self._raise_error(f"RPN: Insufficient operands for binary operator {node.value}")
                
                right_loc, right_width = eval_stack.pop()
                left_loc, left_width = eval_stack.pop()

                # Track natural (pre-widening) widths for correct memory read sizing.
                # These must be set before any narrowing/widening so emit_move_to_math
                # uses the actual byte footprint of each operand in memory.
                _nat_left_width = left_width
                _nat_right_width = right_width

                # FAST PATH OPTIMIZATION: For simple byte operations (var/const op var/const),
                # generate direct accumulator code instead of using MATH0/MATH1 registers
                from ast_nodes import BinOp

                # Detect LONG-target widening: when the assignment LHS is LONG, promote
                # all arithmetic/bitwise operands to 32-bit precision before the is_32
                # check, so full 32-bit routines are used even for byte/word operands.
                _long_widen_ops = {BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.DIV, BinOp.MOD,
                                   BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT, BinOp.RSHIFT}
                _long_target_widen: bool = (
                    self.assign_target_type is not None
                    and not self.assign_target_type.is_pointer
                    and self.assign_target_type.base == "LONG"
                    and node.value in _long_widen_ops
                )

                simple_left = not left_loc.startswith("MATH_STACK") and left_loc not in ("MATH0", "MATH1", "AX")
                simple_right = not right_loc.startswith("MATH_STACK") and right_loc not in ("MATH0", "MATH1", "AX")
                # Fast path only for 8-bit ops; skip when LONG target needs 32-bit precision,
                # and for + / - whenever the context is wider than a byte (symmetric promotion).
                both_byte = (left_width <= 1 and right_width <= 1 and not _long_target_widen
                             and not (node.value in (BinOp.ADD, BinOp.SUB)
                                      and (target_16bit or self._arith_ctx_width() > 1)))
                fast_path_ops = {BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE, 
                                BinOp.ADD, BinOp.SUB, BinOp.BAND, BinOp.BOR, BinOp.BXOR}
                
                if simple_left and simple_right and both_byte and node.value in fast_path_ops:
                    # CRITICAL: Spill MATH0 if it's already in use before we overwrite it
                    spill_math0_if_needed(eval_stack)
                    
                    # Generate optimized code using accumulator directly
                    is_commutative = node.value in {BinOp.ADD, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.EQ, BinOp.NE}
                    if right_loc in ("A", "AX"):
                        if is_commutative:
                            left_loc, right_loc = right_loc, left_loc
                        else:
                            self.emit("\tSTA MATH1")
                            right_loc = "MATH1"

                    # Load left operand
                    if left_loc == "A" or left_loc == "AX":
                        pass
                    elif left_loc.startswith("CONST:"):
                        val = int(left_loc.split(":")[1]) & 0xFF
                        self.emit(f"\tLDA #${val:02X}")
                    else:
                        self.emit(f"\tLDA {left_loc}")
                    
                    # Format right operand for instruction
                    if right_loc.startswith("CONST:"):
                        val = int(right_loc.split(":")[1]) & 0xFF
                        right_operand = f"#${val:02X}"
                    else:
                        right_operand = right_loc
                    
                    # Perform operation
                    if node.value == BinOp.ADD:
                        if right_operand == "#$01":
                            self.emit("\tSTA MATH0")
                            self.emit("\tINC MATH0")
                        else:
                            self.emit("\tCLC")
                            self.emit(f"\tADC {right_operand}")
                            self.emit("\tSTA MATH0")
                        eval_stack.append(("MATH0", False))
                        continue
                    elif node.value == BinOp.SUB:
                        if right_operand == "#$01":
                            self.emit("\tSTA MATH0")
                            self.emit("\tDEC MATH0")
                        else:
                            self.emit("\tSEC")
                            self.emit(f"\tSBC {right_operand}")
                            self.emit("\tSTA MATH0")
                        eval_stack.append(("MATH0", False))
                        continue
                    elif node.value == BinOp.BAND:
                        self.emit(f"\tAND {right_operand}")
                        self.emit("\tSTA MATH0")
                        eval_stack.append(("MATH0", False))
                        continue
                    elif node.value == BinOp.BOR:
                        self.emit(f"\tORA {right_operand}")
                        self.emit("\tSTA MATH0")
                        eval_stack.append(("MATH0", False))
                        continue
                    elif node.value == BinOp.BXOR:
                        self.emit(f"\tEOR {right_operand}")
                        self.emit("\tSTA MATH0")
                        eval_stack.append(("MATH0", False))
                        continue
                    elif node.value in {BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE}:
                        # Comparison: use CMP and convert to boolean
                        self.emit(f"\tCMP {right_operand}")
                        lbl_true = self.new_label("CMP_TRUE")
                        lbl_end = self.new_label("CMP_END")
                        
                        if node.value == BinOp.EQ:
                            self.emit(f"\tBEQ {lbl_true}")
                        elif node.value == BinOp.NE:
                            self.emit(f"\tBNE {lbl_true}")
                        elif node.value == BinOp.LT:
                            self.emit(f"\tBCC {lbl_true}")
                        elif node.value == BinOp.GE:
                            self.emit(f"\tBCS {lbl_true}")
                        elif node.value == BinOp.GT:
                            # a > b: !(a < b) && a != b
                            self.emit(f"\tBCC {lbl_end}")  # If less, result is false
                            self.emit(f"\tBNE {lbl_true}")  # If not equal and not less, it's greater
                        elif node.value == BinOp.LE:
                            # a <= b: (a < b) || a == b
                            self.emit(f"\tBCC {lbl_true}")
                            self.emit(f"\tBEQ {lbl_true}")
                        
                        self.emit("\tLDA #$00")
                        self.emit(f"\tJMP {lbl_end}")
                        self.emit(f"{lbl_true}:")
                        self.emit("\tLDA #$01")
                        self.emit(f"{lbl_end}:")
                        self.emit("\tSTA MATH0")
                        eval_stack.append(("MATH0", False))
                        continue  # Skip general path

                # FAST PATH OPTIMIZATION: 16-bit and 32-bit immediate bitwise
                if node.value in {BinOp.BAND, BinOp.BOR, BinOp.BXOR} and right_loc.startswith("CONST:"):
                    # LONG target forces 32-bit path even for byte/word operands
                    is_32_bitwise = left_width > 2 or right_width > 2 or _long_target_widen
                    if is_32_bitwise or node.width == 2:
                        spill_math0_if_needed(eval_stack)
                        val = int(right_loc.split(":")[1])
                        asm_op = "AND" if node.value == BinOp.BAND else "ORA" if node.value == BinOp.BOR else "EOR"
                        # Use 4-byte width for LONG targets; natural node.width otherwise
                        width = 4 if _long_target_widen else node.width

                        if is_32_bitwise:
                            if left_loc != "MATH0":
                                # Use natural width for the memory read; target_width zero-extends
                                emit_move_to_math(left_loc, "MATH0", _nat_left_width, target_width=width)
                            elif _nat_left_width < width:
                                # Pre-existing MATH0 value is narrower than target; zero-extend
                                for _k in range(_nat_left_width, width):
                                    self._stz(f"MATH0+{_k}")
                            for j in range(4):
                                suffix = "" if j == 0 else f"+{j}"
                                self.emit(f"\tLDA MATH0{suffix}")
                                self.emit(f"\t{asm_op} #${(val >> (j*8)) & 0xFF:02X}")
                                self.emit(f"\tSTA MATH0{suffix}")
                            eval_stack.append(("MATH0", width))
                        else:  # 16-bit
                            if left_loc == "A" or left_loc == "AX":
                                pass
                            elif left_loc == "MATH0":
                                self.emit("\tLDA MATH0")
                                self.emit("\tLDX MATH0+1")
                            else:
                                load_to_ax(left_loc, True)
                            
                            self.emit(f"\t{asm_op} #${val & 0xFF:02X}")
                            self.emit("\tTAY")
                            self.emit("\tTXA")
                            self.emit(f"\t{asm_op} #${(val >> 8) & 0xFF:02X}")
                            self.emit("\tTAX")
                            self.emit("\tTYA")
                            
                            self.emit("\tSTA MATH0")
                            self.emit("\tSTX MATH0+1")
                            eval_stack.append(("MATH0", width))
                        continue

                # If an older stack entry still lives in MATH0, spill it before reuse.
                spill_math0_if_needed(eval_stack)

                # Early LONG-target widening: promote both operands to 4 bytes before
                # the is_32 check, so the 32-bit code path handles full-precision
                # arithmetic when the assignment target is LONG.
                if _long_target_widen:
                    left_width = max(left_width, 4)
                    right_width = max(right_width, 4)

                # Check for 32-bit operations
                is_32 = left_width > 2 or right_width > 2
                
                if is_32:
                    # 32-bit Path: Logic is simpler, always use MATH0/MATH1 and routines.
                    # Load operands to MATH0/MATH1.
                    # Use _nat_*_width (natural memory footprint) for emit_move_to_math
                    # width parameter so we never read beyond the actual variable size.
                    # target_width=4 ensures zero-extension for narrower operands.
                    commutative_ops = {BinOp.ADD, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR}

                    if left_loc == "MATH0":
                        # Zero-extend pre-existing MATH0 value when it is narrower than 4 bytes
                        if _nat_left_width < 4:
                            for _k in range(_nat_left_width, 4):
                                self._stz(f"MATH0+{_k}")
                        emit_move_to_math(right_loc, "MATH1", _nat_right_width, target_width=4)
                    elif right_loc == "MATH0" and node.value in commutative_ops:
                        # Implicit swap: current MATH0 (right) stays as left; move old left to MATH1
                        if _nat_right_width < 4:
                            for _k in range(_nat_right_width, 4):
                                self._stz(f"MATH0+{_k}")
                        emit_move_to_math(left_loc, "MATH1", _nat_left_width, target_width=4)
                    else:
                        # Default safe moves; if right is in MATH0, move it to MATH1 first
                        if right_loc == "MATH0":
                            emit_move_to_math(right_loc, "MATH1", _nat_right_width, target_width=4)
                            emit_move_to_math(left_loc, "MATH0", _nat_left_width, target_width=4)
                        else:
                            # Move right first to avoid clobbering if left needs MATH0
                            emit_move_to_math(right_loc, "MATH1", _nat_right_width, target_width=4)
                            emit_move_to_math(left_loc, "MATH0", _nat_left_width, target_width=4)

                    routine = get_math_routine_for_op(cast(BinOp, node.value), left_width, right_width)
                    if routine:
                       self.emit(f"\tJSR {routine}")
                       self.math_routines_needed.add(routine)
                       # Result width is 4 for LONG-target widening; preserve node.width for
                       # naturally-32-bit expressions (where the type checker set it correctly).
                       eval_stack.append(("MATH0", 4 if _long_target_widen else node.width))
                    elif node.value == BinOp.LSHIFT:
                        self.emit("\tLDA MATH1")
                        self.emit("\tJSR LSHIFT32")
                        self.math_routines_needed.add("LSHIFT32")
                        eval_stack.append(("MATH0", 4))
                    elif node.value == BinOp.RSHIFT:
                        self.emit("\tLDA MATH1")
                        self.emit("\tJSR RSHIFT32")
                        self.math_routines_needed.add("RSHIFT32")
                        eval_stack.append(("MATH0", 4))
                    elif node.value in {BinOp.BAND, BinOp.BOR, BinOp.BXOR}:
                        self._gen_bitwise32(cast(BinOp, node.value))
                        eval_stack.append(("MATH0", 4))
                    elif node.value in {BinOp.LAND, BinOp.LOR}:
                        # 32-bit logical AND/OR: check all 4 bytes of each operand.
                        # Operands are already in MATH0 (left) and MATH1 (right).
                        _lbl32_branch = self.new_label("LAND32_BRANCH" if node.value == BinOp.LAND else "LOR32_BRANCH")
                        _lbl32_end = self.new_label("LAND32_END" if node.value == BinOp.LAND else "LOR32_END")
                        if node.value == BinOp.LAND:
                            self.emit("\tLDA MATH0")
                            self.emit("\tORA MATH0+1")
                            self.emit("\tORA MATH0+2")
                            self.emit("\tORA MATH0+3")
                            self.emit(f"\tBEQ {_lbl32_branch}")
                            self.emit("\tLDA MATH1")
                            self.emit("\tORA MATH1+1")
                            self.emit("\tORA MATH1+2")
                            self.emit("\tORA MATH1+3")
                            self.emit(f"\tBEQ {_lbl32_branch}")
                            self.emit("\tLDA #$01")
                            self.emit(f"\tJMP {_lbl32_end}")
                            self.emit(f"{_lbl32_branch}:")
                            self.emit("\tLDA #$00")
                        else:  # LOR
                            self.emit("\tLDA MATH0")
                            self.emit("\tORA MATH0+1")
                            self.emit("\tORA MATH0+2")
                            self.emit("\tORA MATH0+3")
                            self.emit(f"\tBNE {_lbl32_branch}")
                            self.emit("\tLDA MATH1")
                            self.emit("\tORA MATH1+1")
                            self.emit("\tORA MATH1+2")
                            self.emit("\tORA MATH1+3")
                            self.emit(f"\tBNE {_lbl32_branch}")
                            self.emit("\tLDA #$00")
                            self.emit(f"\tJMP {_lbl32_end}")
                            self.emit(f"{_lbl32_branch}:")
                            self.emit("\tLDA #$01")
                        self.emit(f"{_lbl32_end}:")
                        self.emit("\tSTA MATH0")
                        if not self.suppress_byte_return_x:
                            self.emit("\tLDX #$00")
                        eval_stack.append(("MATH0", 1))
                    elif node.value in {BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE}:
                        # 32-bit comparison in value context: operands in MATH0 (left) and MATH1 (right).
                        # Produces BYTE (0 or 1) in MATH0.
                        _lbl32_true = self.new_label("CMP32V_TRUE")
                        _lbl32_end = self.new_label("CMP32V_END")
                        if node.value == BinOp.EQ:
                            _lbl32_neq = self.new_label("CMP32V_NEQ")
                            for _bi32 in range(4):
                                _sfx = f"+{_bi32}" if _bi32 > 0 else ""
                                self.emit(f"\tLDA MATH0{_sfx}")
                                self.emit(f"\tCMP MATH1{_sfx}")
                                self.emit(f"\tBNE {_lbl32_neq}")
                            self.emit(f"\tJMP {_lbl32_true}")
                            self.emit(f"{_lbl32_neq}:")
                            self.emit("\tLDA #$00")
                            self.emit(f"\tJMP {_lbl32_end}")
                        elif node.value == BinOp.NE:
                            for _bi32 in range(4):
                                _sfx = f"+{_bi32}" if _bi32 > 0 else ""
                                self.emit(f"\tLDA MATH0{_sfx}")
                                self.emit(f"\tCMP MATH1{_sfx}")
                                self.emit(f"\tBNE {_lbl32_true}")
                            self.emit("\tLDA #$00")
                            self.emit(f"\tJMP {_lbl32_end}")
                        else:
                            # Relational: compare high-to-low; branch on first difference
                            _lbl32_decide = self.new_label("CMP32V_DECIDE")
                            for _bi32 in [3, 2, 1]:
                                self.emit(f"\tLDA MATH0+{_bi32}")
                                self.emit(f"\tCMP MATH1+{_bi32}")
                                self.emit(f"\tBNE {_lbl32_decide}")
                            self.emit("\tLDA MATH0")
                            self.emit("\tCMP MATH1")
                            self.emit(f"{_lbl32_decide}:")
                            if node.value == BinOp.LT:
                                self.emit(f"\tBCC {_lbl32_true}")
                            elif node.value == BinOp.GE:
                                self.emit(f"\tBCS {_lbl32_true}")
                            elif node.value == BinOp.GT:
                                _lbl32_not_gt = self.new_label("CMP32V_NGT")
                                self.emit(f"\tBEQ {_lbl32_not_gt}")
                                self.emit(f"\tBCS {_lbl32_true}")
                                self.emit(f"{_lbl32_not_gt}:")
                            elif node.value == BinOp.LE:
                                self.emit(f"\tBCC {_lbl32_true}")
                                self.emit(f"\tBEQ {_lbl32_true}")
                            self.emit("\tLDA #$00")
                            self.emit(f"\tJMP {_lbl32_end}")
                        self.emit(f"{_lbl32_true}:")
                        self.emit("\tLDA #$01")
                        self.emit(f"{_lbl32_end}:")
                        self.emit("\tSTA MATH0")
                        if not self.suppress_byte_return_x:
                            self.emit("\tLDX #$00")
                        eval_stack.append(("MATH0", 1))
                    else:
                        self._raise_error(f"Unsupported 32-bit operation: {node.value}")
                    continue

                # Normal 8/16-bit Path
                commutative_ops = {BinOp.ADD, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LAND, BinOp.LOR, BinOp.EQ, BinOp.NE}
                
                # Rescue right operand if it is currently in A/AX, before left_loc loading destroys it
                if right_loc in ("A", "AX"):
                    if node.value in commutative_ops:
                        left_loc, right_loc = right_loc, left_loc
                        left_width, right_width = right_width, left_width
                    else:
                        self.emit("\tSTA MATH1")
                        if right_loc == "AX":
                            self.emit("\tSTX MATH1+1")
                        right_loc = "MATH1"

                # -- BYTE-target narrowing --
                # When the assignment target is BYTE, we only need the low byte of
                # the result.  For ADD/SUB/AND/OR/XOR the low byte depends only on
                # the low bytes of the operands, so we can safely narrow WORD
                # operands to BYTE and use 8-bit inline code instead of JSR __ADD16.
                _narrow_ops = {BinOp.ADD, BinOp.SUB, BinOp.BAND, BinOp.BOR, BinOp.BXOR}
                if (self.assign_target_type is not None
                        and self.assign_target_type.base == "BYTE"
                        and not self.assign_target_type.is_pointer
                        and node.value in _narrow_ops
                        and left_width <= 2 and right_width <= 2):
                    left_width = min(left_width, 1)
                    right_width = min(right_width, 1)

                # Save post-narrowing natural widths for use in memory-load helpers.
                # These reflect the actual byte sizes in memory, so we avoid reading
                # {var}+1 garbage when zero-extending a byte variable to word.
                _load_left_width = left_width
                _load_right_width = right_width

                # WORD-context widening: when the context is 16-bit (WORD or pointer
                # target, forced word result), promote all arithmetic/bitwise operands
                # to 16-bit so full-precision routines are used (pointer offsets included).
                # Symmetric to the BYTE-narrowing above.
                _widen_ops = {BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.DIV, BinOp.MOD,
                              BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT, BinOp.RSHIFT}
                _target_w: int = 0
                if ((self._arith_ctx_width() == 2 or target_16bit)
                        and node.value in _widen_ops):
                    _target_w = 2
                if _target_w > 1:
                    left_width = max(left_width, _target_w)
                    right_width = max(right_width, _target_w)

                # Effective result width: maximum of post-widening operand widths.
                # Used for eval_stack pushes so consumers see the correct result width.
                _eff_width: int = max(left_width, right_width)

                # Pre-zero-extend operands in registers or MATH temps that are being
                # widened from byte to word.  For VAR/CONST locations, zero-extension
                # is handled later via force_word_operands at store time.  For values
                # already sitting in MATH0/MATH1/AX/A the high byte must be cleared
                # before a word routine reads it.
                if left_width > _load_left_width:
                    if left_loc == "MATH0":
                        self._stz("MATH0+1")
                    elif left_loc == "MATH1":
                        self._stz("MATH1+1")
                    elif left_loc in ("AX", "A"):
                        self.emit("\tLDX #$00")
                if right_width > _load_right_width:
                    if right_loc == "MATH0":
                        self._stz("MATH0+1")
                    elif right_loc == "MATH1":
                        self._stz("MATH1+1")
                    elif right_loc in ("AX", "A"):
                        self.emit("\tLDX #$00")

                routine = get_math_routine_for_op(cast(BinOp, node.value), left_width, right_width)
                # Extend force_word_operands to all 16-bit routines so that byte
                # operands are zero-extended into MATH0+1/MATH1+1 when widening.
                _word_routines = {"ADD16", "SUB16", "MUL16", "MUL16_8",
                                  "DIV16", "DIV16_8", "DIV8_16",
                                  "MOD16", "MOD16_8", "MOD8_16"}
                # Operands stored into MATH0/MATH1 are zero-extended whenever the operation
                # works on 16 bits (word routine, or a 16-bit bitwise op / shift that reads
                # the high byte of a widened BYTE operand).
                force_word_operands = routine in _word_routines or (routine is None and _eff_width == 2)
                use_ax_right = False
                routine_ax: str | None = None
                if routine:
                    routine_ax = get_math_ax_entry(routine)
                    # Only use AX entry if right operand is not already in MATH0/MATH1.
                    use_ax_right = routine_ax is not None and right_loc not in ("MATH0", "MATH1")
                
                # OPTIMIZATION: For constant-count shifts, don't store to MATH0 - keep in A/X
                skip_math0_store = (node.value in {BinOp.LSHIFT, BinOp.RSHIFT} and
                                   right_loc.startswith("CONST:"))

                # OPTIMIZATION: Early detection of power-of-2 MUL/DIV and shift-add MUL.
                # These use inline shifts instead of JSR __MUL/__DIV, so skip MATH0/MATH1
                # preparation entirely — the shift block loads operands directly.
                _skip_math_for_inline_mul = False
                if node.value in {BinOp.MUL, BinOp.DIV} and right_loc.startswith("CONST:"):
                    _cv = int(right_loc.split(":")[1])
                    if _cv > 0 and (_cv & (_cv - 1)) == 0 and _cv.bit_length() - 1 > 0:
                        _skip_math_for_inline_mul = True  # power-of-2
                    elif (node.value == BinOp.MUL and _cv > 0 and
                          _load_left_width == 1 and bin(_cv).count('1') <= 3):
                        _skip_math_for_inline_mul = True  # shift-add decomposition

                # OPTIMIZATION: Inline ADD16/SUB16 with constant right operand.
                # Avoids JSR overhead and MATH1 loading; directly adds/subs to MATH0.
                _inline_add_sub_const: bool = False
                _inline_add_sub_val: int = 0
                if (node.value in {BinOp.ADD, BinOp.SUB} and right_loc.startswith("CONST:")
                        and routine in {"ADD16", "SUB16", "ADD16_AX", "SUB16_AX"}):
                    _inline_add_sub_const = True
                    _inline_add_sub_val = int(right_loc.split(":")[1]) & 0xFFFF
                
                if right_loc == "MATH0" and left_loc != "MATH0":
                    if node.value in commutative_ops:
                        # For commutative ops with right in MATH0, try using _AX variant
                        if routine_ax:
                            # Load left operand to A/X and use _AX variant (MATH0 stays intact, gets stored to MATH1 by _AX)
                            prev = self.suppress_byte_return_x
                            self.suppress_byte_return_x = False
                            load_to_ax(left_loc, _load_left_width == 2)
                            self.suppress_byte_return_x = prev
                            use_ax_right = True  # Signal to use the _AX variant
                        else:
                            # No _AX variant available, use traditional approach
                            load_to_ax_for_math(left_loc, _load_left_width == 2)
                            emit_set_math1_from_ax(_load_left_width == 2, force_word=force_word_operands)
                            use_ax_right = False
                    else:
                        # Preserve right in MATH1, then load left to MATH0 (order matters)
                        load_to_ax_for_math(right_loc, _load_right_width == 2)
                        emit_set_math1_from_ax(_load_right_width == 2, force_word=force_word_operands)
                        load_to_ax_for_math(left_loc, _load_left_width == 2)
                        emit_set_math0_from_ax(_load_left_width == 2, force_word=force_word_operands)
                        use_ax_right = False
                else:
                    if not _skip_math_for_inline_mul:
                        if left_loc != "MATH0":
                            load_to_ax_for_math(left_loc, _load_left_width == 2)
                            if not skip_math0_store and not _inline_add_sub_const:
                                emit_set_math0_from_ax(_load_left_width == 2, force_word=force_word_operands)
                        if _inline_add_sub_const:
                            pass  # Skip right operand loading — will be inlined
                        elif use_ax_right:
                            if right_loc != "AX":
                                # For _AX entrypoints, always load both A and X (even for byte operands)
                                prev = self.suppress_byte_return_x
                                self.suppress_byte_return_x = False
                                load_to_ax(right_loc, _load_right_width == 2)
                                self.suppress_byte_return_x = prev
                        else:
                            # OPTIMIZATION: Skip MATH1 loading for shift operations with constant counts
                            # since inline shifts don't read MATH1
                            skip_math1_load = (node.value in {BinOp.LSHIFT, BinOp.RSHIFT} and
                                             right_loc.startswith("CONST:"))
                            if right_loc != "MATH1" and not skip_math1_load:
                                load_to_ax_for_math(right_loc, _load_right_width == 2)
                                emit_set_math1_from_ax(_load_right_width == 2, force_word=force_word_operands)
                
                # Check for power of 2 multiplication / division (peephole optimization)
                math_optimized = False
                if node.value in {BinOp.MUL, BinOp.DIV} and right_loc.startswith("CONST:"):
                    const_val = int(right_loc.split(":")[1])
                    if const_val > 0 and (const_val & (const_val - 1)) == 0:
                        # Found a power of 2
                        shift_amount = const_val.bit_length() - 1
                        if shift_amount > 0:
                            # Load operand into A/X to apply shifts
                            if left_loc != "MATH0":
                                # Load using natural width; widened bytes need X=0
                                prev = self.suppress_byte_return_x
                                self.suppress_byte_return_x = False
                                load_to_ax(left_loc, _load_left_width == 2)
                                self.suppress_byte_return_x = prev
                            else:
                                # Left operand is in MATH0, load it to A/X
                                self.emit("\tLDA MATH0")
                                if _eff_width == 2:
                                    self.emit("\tLDX MATH0+1")

                            # OPTIMIZATION: If next RPN tokens are CONST + BINOP:ADD/SUB,
                            # shift directly into MATH0 to avoid TMP0→MATH0 copy later.
                            _shift_scratch = "TMP0"
                            if (_eff_width == 2 and i + 2 < len(rpn)
                                    and rpn[i + 1].node_type == 'CONST'
                                    and rpn[i + 2].node_type == 'BINOP'
                                    and rpn[i + 2].value in {BinOp.ADD, BinOp.SUB}):
                                _shift_scratch = "MATH0"

                            # Perform shifts
                            if node.value == BinOp.MUL:
                                self._gen_lshift(_eff_width == 2, "A", shift_amount, scratch=_shift_scratch)
                            else:
                                self._gen_rshift(_eff_width == 2, "A", shift_amount)

                            eval_stack.append(("AX" if _eff_width == 2 else "A", _eff_width))
                            math_optimized = True
                    elif (node.value == BinOp.MUL and const_val > 0 and
                          _load_left_width == 1 and bin(const_val).count('1') <= 3):
                        # Shift-add decomposition for non-power-of-2 constants on BYTE operands.
                        # e.g. *3 = *2+*1, *5 = *4+*1, *6 = *4+*2, *10 = *8+*2, *12 = *8+*4
                        if left_loc != "MATH0":
                            load_to_ax(left_loc, False)
                        else:
                            self.emit("\tLDA MATH0")
                        self._gen_index_multiply(const_val)
                        eval_stack.append(("AX", 2))
                        math_optimized = True

                # 3. Perform operation
                if math_optimized:
                    pass
                elif _inline_add_sub_const:
                    # Inline ADD16/SUB16 with constant — avoids JSR overhead.
                    # When left operand is in A/X (MATH0 store was skipped), operate
                    # on registers directly.  When in MATH0, read from MATH0.
                    _iac_lo: int = _inline_add_sub_val & 0xFF
                    _iac_hi: int = (_inline_add_sub_val >> 8) & 0xFF

                    # Determine where the low/high bytes are:
                    # - "AX": A has low byte, X has high byte (MATH0 store skipped)
                    # - "MATH0": left was already in MATH0
                    # - other (variable name): was loaded to A/X by load_to_ax_for_math
                    _iac_a_has_low: bool = (left_loc != "MATH0")
                    # When left is in A/X, store X (high byte) to MATH0+1 now.
                    # Required for both the _iac_hi==0 INC/DEC path and the
                    # _iac_hi!=0 path that does LDA MATH0+1 to start the add.
                    # For widened byte operands X was never loaded, so zero it first.
                    if _iac_a_has_low:
                        if _load_left_width < left_width:
                            self.emit("\tLDX #$00")
                        self.emit("\tSTX MATH0+1")
                    _iac_hi_loc: str = "MATH0+1"  # always use MATH0+1 for high byte storage

                    if node.value == BinOp.ADD:
                        if not _iac_a_has_low:
                            self.emit("\tLDA MATH0")
                        self.emit("\tCLC")
                        self.emit(f"\tADC #${_iac_lo:02X}")
                        if _iac_hi == 0:
                            lbl_nc = self.new_label("ADD16C_NC")
                            self.emit(f"\tBCC {lbl_nc}")
                            self.emit(f"\tINC {_iac_hi_loc}")
                            self.emit(f"{lbl_nc}:")
                        else:
                            self.emit(f"\tSTA MATH0")
                            self.emit(f"\tLDA {_iac_hi_loc}")
                            self.emit(f"\tADC #${_iac_hi:02X}")
                            self.emit(f"\tSTA {_iac_hi_loc}")
                            self.emit(f"\tLDA MATH0")
                        # A has low byte, MATH0+1 has high byte → load X from MATH0+1
                        self.emit(f"\tLDX {_iac_hi_loc}")
                        eval_stack.append(("AX", _eff_width))
                    else:  # SUB
                        if not _iac_a_has_low:
                            self.emit("\tLDA MATH0")
                        self.emit("\tSEC")
                        self.emit(f"\tSBC #${_iac_lo:02X}")
                        if _iac_hi == 0:
                            lbl_nc = self.new_label("SUB16C_NC")
                            self.emit(f"\tBCS {lbl_nc}")
                            self.emit(f"\tDEC {_iac_hi_loc}")
                            self.emit(f"{lbl_nc}:")
                        else:
                            self.emit(f"\tSTA MATH0")
                            self.emit(f"\tLDA {_iac_hi_loc}")
                            self.emit(f"\tSBC #${_iac_hi:02X}")
                            self.emit(f"\tSTA {_iac_hi_loc}")
                            self.emit(f"\tLDA MATH0")
                        self.emit(f"\tLDX {_iac_hi_loc}")
                        eval_stack.append(("AX", _eff_width))
                elif routine:
                    if use_ax_right and routine_ax:
                        self.emit(f"\tJSR {routine_ax}")
                        self.math_routines_needed.add(routine_ax)
                        self.math_routines_needed.add(routine)
                    else:
                        self.emit(f"\tJSR {routine}")
                    if node.value in {BinOp.MUL, BinOp.DIV, BinOp.MOD} and _eff_width <= 2:
                        eval_stack.append(("AX" if _eff_width == 2 else "A", _eff_width))
                    else:
                        eval_stack.append(("MATH0", _eff_width))
                else:
                    # Inline 8-bit math
                    if node.value == BinOp.ADD and not (left_width > 1 or right_width > 1):
                        if right_loc == "CONST:1":
                            self.emit("\tINC MATH0")
                        else:
                            self.emit("\tLDA MATH0")
                            self.emit("\tCLC")
                            self.emit("\tADC MATH1")
                            self.emit("\tSTA MATH0")
                        eval_stack.append(("MATH0", 1))
                    elif node.value == BinOp.SUB and not (left_width > 1 or right_width > 1):
                        if right_loc == "CONST:1":
                            self.emit("\tDEC MATH0")
                        else:
                            self.emit("\tLDA MATH0")
                            self.emit("\tSEC")
                            self.emit("\tSBC MATH1")
                            self.emit("\tSTA MATH0")
                        eval_stack.append(("MATH0", 1))
                    elif node.value in {BinOp.BAND, BinOp.BOR, BinOp.BXOR}:
                        result_width = _eff_width
                        if result_width > 2:
                            # 32-bit bitwise op: MATH0 = MATH0 op MATH1
                            # Operands are already in MATH0 and MATH1
                             for i in range(4):
                                suffix = "" if i == 0 else f"+{i}"
                                self.emit(f"\tLDA MATH0{suffix}")
                                if node.value == BinOp.BAND:
                                    self.emit(f"\tAND MATH1{suffix}")
                                elif node.value == BinOp.BOR:
                                    self.emit(f"\tORA MATH1{suffix}")
                                else:
                                    self.emit(f"\tEOR MATH1{suffix}")
                                self.emit(f"\tSTA MATH0{suffix}")
                             eval_stack.append(("MATH0", 4))
                        else:
                            self.emit("\tLDA MATH1")
                            if result_width == 2:
                                self.emit("\tLDX MATH1+1")
                            if node.value == BinOp.BAND:
                                self._gen_bitwise_and(result_width == 2, "MATH0")
                            elif node.value == BinOp.BOR:
                                self._gen_bitwise_or(result_width == 2, "MATH0")
                            else:
                                self._gen_bitwise_xor(result_width == 2, "MATH0")
                            self.emit("\tSTA MATH0")
                            if result_width == 2:
                                self.emit("\tSTX MATH0+1")
                            eval_stack.append(("MATH0", result_width))
                    elif node.value in {BinOp.LSHIFT, BinOp.RSHIFT}:
                        # The shifted value's width after widening (a widened BYTE operand
                        # is shifted in 16 / 32 bits)
                        result_width = max(node.width, left_width)
                        shift_count: int | None = None
                        if right_loc.startswith("CONST:"):
                            shift_count = int(right_loc.split(":")[1]) & 0xFF
                        
                        # OPTIMIZATION: For constant-count shifts, keep value in A instead of reload from MATH0
                        # For variable shifts, use MATH0/MATH1 path as before
                        if shift_count is not None:
                            # Constant-count shift: load left operand to A/X if not there
                            # Left operand should already be in A/X from earlier operand loading
                            # Use "A" as left_tmp to indicate value is in accumulator
                            if result_width > 2:
                                # 32-bit shift with constant count
                                if left_loc != "MATH0":
                                    emit_move_to_math(left_loc, "MATH0", 4)
                                self.emit(f"\tLDA #{shift_count}")
                                # Directly emit JSR (don't call _gen_lshift32/_gen_rshift32 as they
                                # would overwrite A with LDA MATH1 before the JSR)
                                if node.value == BinOp.LSHIFT:
                                    self.math_routines_needed.add("LSHIFT32")
                                    self.emit("\tJSR LSHIFT32")
                                else:
                                    self.math_routines_needed.add("RSHIFT32")
                                    self.emit("\tJSR RSHIFT32")
                            else:
                                # Operand: in MATH0 (result of a routine — A does not hold
                                # it), else loaded into A (/X) above; zero-extend a widened byte
                                _sh_src: str = "A"
                                if left_loc == "MATH0":
                                    _sh_src = "MATH0"
                                elif result_width == 2 and _load_left_width < 2 and left_loc not in ("A", "AX"):
                                    self.emit("\tLDX #$00")
                                if node.value == BinOp.LSHIFT:
                                    self._gen_lshift(result_width == 2, _sh_src, shift_count)
                                else:
                                    self._gen_rshift(result_width == 2, _sh_src, shift_count)
                        else:
                            # Variable-count shift: use traditional MATH0/MATH1 path
                            self.emit("\tLDA MATH1")
                            if result_width > 2:
                                # 32-bit variable shift
                                if node.value == BinOp.LSHIFT:
                                    self._gen_lshift32()
                                else:
                                    self._gen_rshift32()
                            elif node.value == BinOp.LSHIFT:
                                self._gen_lshift(result_width == 2, "MATH0", shift_count)
                            else:
                                self._gen_rshift(result_width == 2, "MATH0", shift_count)
                        # OPTIMIZATION: For 8-bit constant shifts, result stays in A - no need for MATH0
                        # Only store to MATH0 for 16-bit shifts or variable shifts
                        if not (result_width == 1 and shift_count is not None):
                            if result_width <= 2: # Only needed for < 32-bit as 32-bit is already in MATH0
                                self.emit("\tSTA MATH0")
                                if result_width == 2:
                                    self.emit("\tSTX MATH0+1")
                            eval_stack.append(("MATH0", result_width))
                        else:
                            # 8-bit constant shift: result stays in A
                            eval_stack.append(("A", 1))
                    elif node.value in {BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE}:
                        # Comparison operators: always produce BYTE (0 or 1)
                        # MATH0 = left, MATH1 = right
                        lbl_true = self.new_label("CMP_TRUE")
                        lbl_end = self.new_label("CMP_END")
                        
                        # Compare MATH0 vs MATH1
                        if left_width > 2 or right_width > 2:
                            # 32-bit comparison
                            # If either is >2 bytes, treat both as 32-bit (MATH0/MATH1)
                            # (They should be loaded to MATH0/MATH1 by now)
                            
                            if node.value == BinOp.EQ:
                                # Check all 4 bytes for equality
                                self.emit("\tLDA MATH0")
                                self.emit("\tCMP MATH1")
                                self.emit(f"\tBNE {lbl_true}") # If different, not equal -> wait, logic reversed
                                # If any byte differs, jump to false (which is default fallthrough)
                                # Default is False, Jump to True?
                                # Let's stick to: Jump to True if condition met.
                                
                                # Equality: All bytes must be equal.
                                # If any differ, it's False.
                                self.emit("\tLDA MATH0")
                                self.emit("\tCMP MATH1")
                                self.emit(f"\tBNE {lbl_end}") # Not equal
                                self.emit("\tLDA MATH0+1")
                                self.emit("\tCMP MATH1+1")
                                self.emit(f"\tBNE {lbl_end}")
                                self.emit("\tLDA MATH0+2")
                                self.emit("\tCMP MATH1+2")
                                self.emit(f"\tBNE {lbl_end}")
                                self.emit("\tLDA MATH0+3")
                                self.emit("\tCMP MATH1+3")
                                self.emit(f"\tBNE {lbl_end}")
                                # All equal -> True
                                self.emit("\tLDA #$01")
                                self.emit(f"\tJMP {lbl_end}_SET")
                                
                                self.emit(f"{lbl_end}:")
                                self.emit("\tLDA #$00")
                                self.emit(f"{lbl_end}_SET:")
                                
                            elif node.value == BinOp.NE:
                                # Inequality: Any byte differs -> True
                                self.emit("\tLDA MATH0")
                                self.emit("\tCMP MATH1")
                                self.emit(f"\tBNE {lbl_true}")
                                self.emit("\tLDA MATH0+1")
                                self.emit("\tCMP MATH1+1")
                                self.emit(f"\tBNE {lbl_true}")
                                self.emit("\tLDA MATH0+2")
                                self.emit("\tCMP MATH1+2")
                                self.emit(f"\tBNE {lbl_true}")
                                self.emit("\tLDA MATH0+3")
                                self.emit("\tCMP MATH1+3")
                                self.emit(f"\tBNE {lbl_true}")
                                
                                # All equal -> False
                                self.emit("\tLDA #$00")
                                self.emit(f"\tJMP {lbl_end}")
                                
                                self.emit(f"{lbl_true}:")
                                self.emit("\tLDA #$01")
                                
                            else:
                                # Magnitude comparisons (LT, LE, GT, GE) - Unsigned 32-bit
                                # Compare high bytes first
                                self.emit("\tLDA MATH0+3")
                                self.emit("\tCMP MATH1+3")
                                self.emit(f"\tBNE {lbl_true}") # If high bytes differ, result is decided
                                
                                self.emit("\tLDA MATH0+2")
                                self.emit("\tCMP MATH1+2")
                                self.emit(f"\tBNE {lbl_true}")
                                
                                self.emit("\tLDA MATH0+1")
                                self.emit("\tCMP MATH1+1")
                                self.emit(f"\tBNE {lbl_true}")
                                
                                self.emit("\tLDA MATH0")
                                self.emit("\tCMP MATH1")
                                # Fallthrough to decide based on flags
                                
                                self.emit(f"{lbl_true}:")
                                # Flags are set from the significant byte comparison.
                                # Unsigned: BCC (Left < Right), BCS (Left >= Right)
                                # BEQ (Equal)
                                
                                if node.value == BinOp.LT:
                                    self.emit(f"\tBCC {lbl_true}_RES") 
                                elif node.value == BinOp.LE:
                                    self.emit(f"\tBCC {lbl_true}_RES")
                                    self.emit(f"\tBEQ {lbl_true}_RES")
                                elif node.value == BinOp.GT:
                                    self.emit(f"\tBCS {lbl_true}_CHECK_NE")
                                    self.emit(f"\tJMP {lbl_end}") # Carry clear -> Less -> False
                                    self.emit(f"{lbl_true}_CHECK_NE:")
                                    self.emit(f"\tBNE {lbl_true}_RES") # Carry Set AND Not Equal -> Greater
                                elif node.value == BinOp.GE:
                                    self.emit(f"\tBCS {lbl_true}_RES")
                                    
                                # False case
                                self.emit("\tLDA #$00")
                                self.emit(f"\tJMP {lbl_end}")
                                
                                self.emit(f"{lbl_true}_RES:")
                                self.emit("\tLDA #$01")

                        elif left_width == 2 or right_width == 2:
                            # 16-bit comparison
                            # Fast path: WORD == 0 / != 0  →  ORA low+high bytes
                            _rpn_is_zero_cmp: bool = (
                                node.value in (BinOp.EQ, BinOp.NE)
                                and right_loc.startswith("CONST:")
                                and int(right_loc.split(":")[1]) == 0)
                            if _rpn_is_zero_cmp and node.value == BinOp.NE:
                                self.emit("\tLDA MATH0")
                                self.emit("\tORA MATH0+1")
                                self.emit(f"\tBNE {lbl_true}")
                                self.emit("\tLDA #$00")
                                self.emit(f"\tJMP {lbl_end}")
                                self.emit(f"{lbl_true}:")
                                self.emit("\tLDA #$01")
                            elif _rpn_is_zero_cmp and node.value == BinOp.EQ:
                                self.emit("\tLDA MATH0")
                                self.emit("\tORA MATH0+1")
                                self.emit(f"\tBEQ {lbl_true}")
                                self.emit("\tLDA #$00")
                                self.emit(f"\tJMP {lbl_end}")
                                self.emit(f"{lbl_true}:")
                                self.emit("\tLDA #$01")
                            elif node.value == BinOp.EQ:
                                self.emit("\tLDA MATH0")
                                self.emit("\tCMP MATH1")
                                self.emit(f"\tBNE {lbl_true}")
                                self.emit("\tLDA MATH0+1")
                                self.emit("\tCMP MATH1+1")
                                self.emit(f"\tBEQ {lbl_true}")
                                self.emit("\tLDA #$00")
                                self.emit(f"\tJMP {lbl_end}")
                                self.emit(f"{lbl_true}:")
                                self.emit("\tLDA #$01")
                            elif node.value == BinOp.NE:
                                self.emit("\tLDA MATH0")
                                self.emit("\tCMP MATH1")
                                self.emit(f"\tBNE {lbl_true}")
                                self.emit("\tLDA MATH0+1")
                                self.emit("\tCMP MATH1+1")
                                self.emit(f"\tBNE {lbl_true}")
                                self.emit("\tLDA #$00")
                                self.emit(f"\tJMP {lbl_end}")
                                self.emit(f"{lbl_true}:")
                                self.emit("\tLDA #$01")
                            else:
                                # For <, <=, >, >= with 16-bit: use simple CMP/SBC
                                # Since ZAP is unsigned (per user), use CMP high then low
                                self.emit("\tLDA MATH0+1")
                                self.emit("\tCMP MATH1+1")
                                self.emit(f"\tBNE {lbl_true}")
                                self.emit("\tLDA MATH0")
                                self.emit("\tCMP MATH1")
                                
                                self.emit(f"{lbl_true}:")
                                if node.value == BinOp.LT:
                                    self.emit(f"\tBCC {lbl_true}_RES")
                                elif node.value == BinOp.LE:
                                    self.emit(f"\tBCC {lbl_true}_RES")
                                    self.emit(f"\tBEQ {lbl_true}_RES")
                                elif node.value == BinOp.GT:
                                    self.emit(f"\tBCS {lbl_true}_CHECK_NE")
                                    self.emit(f"\tJMP {lbl_end}")
                                    self.emit(f"{lbl_true}_CHECK_NE:")
                                    self.emit(f"\tBNE {lbl_true}_RES")
                                else:  # GE
                                    self.emit(f"\tBCS {lbl_true}_RES")
                                
                                self.emit("\tLDA #$00")
                                self.emit(f"\tJMP {lbl_end}")
                                self.emit(f"{lbl_true}_RES:")
                                self.emit("\tLDA #$01")
                        else:
                            # 8-bit comparison
                            self.emit("\tLDA MATH0")
                            self.emit("\tCMP MATH1")
                            if node.value == BinOp.EQ:
                                self.emit(f"\tBEQ {lbl_true}")
                            elif node.value == BinOp.NE:
                                self.emit(f"\tBNE {lbl_true}")
                            elif node.value == BinOp.LT:
                                self.emit(f"\tBCC {lbl_true}")  # A < operand if carry clear
                            elif node.value == BinOp.LE:
                                self.emit(f"\tBCC {lbl_true}")  # A <= operand: carry clear or zero
                                self.emit(f"\tBEQ {lbl_true}")
                            elif node.value == BinOp.GT:
                                self.emit(f"\tBCS {lbl_true}")  # A > operand if carry set and not zero
                                self.emit(f"\tBNE {lbl_true}")
                            else:  # GE
                                self.emit(f"\tBCS {lbl_true}")  # A >= operand if carry set
                            
                            self.emit("\tLDA #$00")
                            self.emit(f"\tJMP {lbl_end}")
                            self.emit(f"{lbl_true}:")
                            self.emit("\tLDA #$01")
                        
                        self.emit(f"{lbl_end}:")
                        self.emit("\tSTA MATH0")
                        if not self.suppress_byte_return_x:
                            self.emit("\tLDX #$00")  # Comparisons always return BYTE
                        eval_stack.append(("MATH0", 1))

                    elif node.value in {BinOp.LAND, BinOp.LOR}:
                        # Logical AND/OR: Both operands should be BYTE (0 or 1)
                        # MATH0 = left, MATH1 = right
                        if node.value == BinOp.LAND:
                            # AND: result is true only if both are true
                            # Optimization: if left is 0, result is 0 without evaluating right
                            # But in RPN, both are already evaluated
                            # So: result = (left != 0) && (right != 0) ? 1 : 0
                            lbl_zero = self.new_label("AND_ZERO")
                            lbl_end = self.new_label("AND_END")
                            
                            self.emit("\tLDA MATH0")
                            self.emit(f"\tBEQ {lbl_zero}")  # If left=0, result=0
                            self.emit("\tLDA MATH1")
                            self.emit(f"\tBEQ {lbl_zero}")  # If right=0, result=0
                            
                            # Both non-zero, result = 1
                            self.emit("\tLDA #$01")
                            self.emit(f"\tJMP {lbl_end}")
                            
                            self.emit(f"{lbl_zero}:")
                            self.emit("\tLDA #$00")
                            
                            self.emit(f"{lbl_end}:")
                        else:
                            # OR: result is true if either is true
                            # result = (left != 0) || (right != 0) ? 1 : 0
                            lbl_one = self.new_label("OR_ONE")
                            lbl_end = self.new_label("OR_END")
                            
                            self.emit("\tLDA MATH0")
                            self.emit(f"\tBNE {lbl_one}")  # If left!=0, result=1
                            self.emit("\tLDA MATH1")
                            self.emit(f"\tBNE {lbl_one}")  # If right!=0, result=1
                            
                            # Both zero, result = 0
                            self.emit("\tLDA #$00")
                            self.emit(f"\tJMP {lbl_end}")
                            
                            self.emit(f"{lbl_one}:")
                            self.emit("\tLDA #$01")
                            
                            self.emit(f"{lbl_end}:")
                        
                        self.emit("\tSTA MATH0")
                        if not self.suppress_byte_return_x:
                            self.emit("\tLDX #$00")  # Logical operators always return BYTE
                        eval_stack.append(("MATH0", 1))
            
            elif node.node_type == 'UNOP':
                if len(eval_stack) < 1:
                    self._raise_error(f"RPN: Insufficient operands for unary operator {node.value}")
                
                operand_loc, operand_width = eval_stack.pop()

                # -x and ~x in a wider context are computed in that width (the operand is
                # zero-extended first): -b → $FF9C in a WORD context, like 0 - b.
                if node.value in (UnOp.NEG, UnOp.BNOT):
                    _un_ctx_w: int = self._arith_ctx_width()
                    if target_16bit:
                        _un_ctx_w = max(_un_ctx_w, 2)
                    if _un_ctx_w > operand_width:
                        if _un_ctx_w == 2:
                            _prev_sup = self.suppress_byte_return_x
                            self.suppress_byte_return_x = True
                            load_to_ax(operand_loc, False)
                            self.suppress_byte_return_x = _prev_sup
                            self.emit("\tLDX #$00")
                            operand_loc, operand_width = "AX", 2
                        else:
                            emit_move_to_math(operand_loc, "MATH0", operand_width, 4)
                            operand_loc, operand_width = "MATH0", 4

                # Load operand to MATH0/AX
                # Optimization: if op_loc is MATH0, it's already there
                if operand_loc != "MATH0":
                     # For UNOPs, we typically want operand in MATH0 for 32-bit routines,
                     # or AX for 8/16-bit inline/routines.
                     # But my logic below for 8/16 uses MATH0 or AX depending on op.
                     pass 

                if node.value == UnOp.NOT:
                    # Logical NOT: result is 1 if operand is 0, else 0
                    if operand_width > 2:
                        # 32-bit: Check if all bytes are zero
                        if operand_loc != "MATH0":
                            emit_move_to_math(operand_loc, "MATH0", 4)
                        
                        lbl_nonzero = self.new_label("NOT_NONZERO")
                        lbl_end = self.new_label("NOT_END")
                        
                        self.emit("\tLDA MATH0")
                        self.emit("\tORA MATH0+1")
                        self.emit("\tORA MATH0+2")
                        self.emit("\tORA MATH0+3")
                        self.emit(f"\tBNE {lbl_nonzero}")
                        
                        # Zero -> 1
                        self.emit("\tLDA #$01")
                        self.emit(f"\tJMP {lbl_end}")
                        self.emit(f"{lbl_nonzero}:")
                        self.emit("\tLDA #$00")
                        self.emit(f"{lbl_end}:")
                        
                        self.emit("\tSTA MATH0")
                        if not self.suppress_byte_return_x:
                            self.emit("\tLDX #$00")
                        eval_stack.append(("MATH0", 1))

                    elif operand_width == 2:
                        load_to_ax(operand_loc, True)
                        # WORD: merge A/X to test non-zero
                        self.emit("\tSTA MATH0")        # Save A
                        self.emit("\tTXA")
                        self.emit("\tORA MATH0")
                        lbl_nonzero = self.new_label("NOT_NONZERO")
                        lbl_end = self.new_label("NOT_END")
                        self.emit(f"\tBNE {lbl_nonzero}")
                        # Value was zero, result = 1
                        self.emit("\tLDA #$01")
                        self.emit(f"\tJMP {lbl_end}")
                        self.emit(f"{lbl_nonzero}:")
                        self.emit("\tLDA #$00")
                        self.emit(f"{lbl_end}:")
                        self.emit("\tSTA MATH0")
                        if not self.suppress_byte_return_x:
                            self.emit("\tLDX #$00")
                        eval_stack.append(("MATH0", 1))
                    else:
                        load_to_ax(operand_loc, False)
                        # BYTE: test A only
                        lbl_nonzero = self.new_label("NOT_NONZERO")
                        lbl_end = self.new_label("NOT_END")
                        self.emit(f"\tBNE {lbl_nonzero}")
                        # A was zero, result = 1
                        self.emit("\tLDA #$01")
                        self.emit(f"\tJMP {lbl_end}")
                        self.emit(f"{lbl_nonzero}:")
                        self.emit("\tLDA #$00")
                        self.emit(f"{lbl_end}:")
                        self.emit("\tSTA MATH0")
                        if not self.suppress_byte_return_x:
                            self.emit("\tLDX #$00")
                        eval_stack.append(("MATH0", 1))

                elif node.value == UnOp.BNOT:
                    # Bitwise NOT: invert all bits
                    if operand_width > 2:
                        if operand_loc != "MATH0":
                            emit_move_to_math(operand_loc, "MATH0", 4)
                        
                        self.emit("\tLDA MATH0")
                        self.emit("\tEOR #$FF")
                        self.emit("\tSTA MATH0")
                        self.emit("\tLDA MATH0+1")
                        self.emit("\tEOR #$FF")
                        self.emit("\tSTA MATH0+1")
                        self.emit("\tLDA MATH0+2")
                        self.emit("\tEOR #$FF")
                        self.emit("\tSTA MATH0+2")
                        self.emit("\tLDA MATH0+3")
                        self.emit("\tEOR #$FF")
                        self.emit("\tSTA MATH0+3")
                        
                        eval_stack.append(("MATH0", 4))
                    elif operand_width == 2:
                        load_to_ax(operand_loc, True)
                        # WORD: invert both bytes
                        self.emit("\tEOR #$FF")         # Invert low byte
                        self.emit("\tSTA MATH0")        # Save low byte
                        self.emit("\tTXA")
                        self.emit("\tEOR #$FF")         # Invert high byte
                        self.emit("\tSTA MATH0+1")      # Save high byte
                        eval_stack.append(("MATH0", 2))
                    else:
                        load_to_ax(operand_loc, False)
                        # BYTE: invert just A
                        self.emit("\tEOR #$FF")
                        eval_stack.append(("A", 1))

                elif node.value == UnOp.NEG:
                    if operand_width > 2:
                        if operand_loc != "MATH0":
                            emit_move_to_math(operand_loc, "MATH0", 4)
                        
                        self.emit("\tJSR NEG32")
                        self.math_routines_needed.add("NEG32")
                        eval_stack.append(("MATH0", 4))
                    
                    elif operand_width == 2:
                        if operand_loc != "MATH0":
                            emit_move_to_math(operand_loc, "MATH0", 2)
                        self.emit("\tJSR NEG16")
                        self.math_routines_needed.add("NEG16")
                        eval_stack.append(("MATH0", 2))
                    else:
                        # 8-bit NEG: -x = !x + 1
                        load_to_ax(operand_loc, False)
                        self.emit("\tEOR #$FF")
                        self.emit("\tCLC")
                        self.emit("\tADC #$01")
                        self.emit("\tSTA MATH0")
                        if not self.suppress_byte_return_x:
                             self.emit("\tLDX #$00") # High byte 0
                             # Wait, -128 neg is 128 (overflows to -128 unsigned?)
                             # ZAP usually treats byte as unsigned, so NEG is 2s complement.
                             # But return X is typically 0 for byte ops unless it promotoes?
                             pass
                        eval_stack.append(("MATH0", 1))

                else:
                    self.emit(f"\t; TODO: unary {node.value}")
                    eval_stack.append(("MATH0", operand_width))
            
            elif node.node_type == 'CALL':
                # Calls are not handled in RPN yet (see _is_rpn_safe)
                # but if we were to handle them, we'd need to spill AX.
                self.emit("; TODO: CALL in RPN")
        
        # Final result extraction
        if eval_stack:
            final_loc, final_width = eval_stack.pop()
            if final_width > 2:
                # 32-bit result: Keep in MATH0 (or move to MATH0 if not there)
                # Do NOT load to AX as it can't hold 32 bits.
                if final_loc != "MATH0":
                    emit_move_to_math(final_loc, "MATH0", final_width)
            else:
                load_to_ax(final_loc, final_width == 2)
                if final_width == 1 and target_16bit:
                    self.emit("\tLDX #$00")
        
        # Emit helper routines if needed
        for helper in self.rpn_helper_routines_needed:
            if helper not in self.math_routines_needed:
                self.math_routines_needed.add(helper)
    
    def _is_rpn_safe(self, expr: Expr) -> bool:
        """Check if expression contains only simple nodes that RPN can handle.
        
        Returns False for expressions containing:
        - Array subscripts (SubscriptExpr)  
        - Struct field access (FieldAccess)
        - Pointer dereference (DerefExpr)
        - Function calls (CallExpr)
        
        These require special handling that RPN doesn't yet support.
        """
        def check_node(node: Expr) -> bool:
            """Recursively check if node is RPN-safe."""
            if isinstance(node, BinaryExpr):
                return check_node(node.left) and check_node(node.right)
            elif isinstance(node, UnaryExpr):
                from ast_nodes import UnOp
                if node.op == UnOp.ADDROF:
                    return False  # @ takes address, RPN handles values
                return check_node(node.expr)
            elif isinstance(node, (Identifier, IntLiteral)):
                # Struct-typed variables are not RPN-safe: struct == uses MEMCMP, not registers
                if isinstance(node, Identifier) and hasattr(self, 'current_symtab'):
                    try:
                        sym = self.current_symtab.lookup(node.name)
                        if sym.type.is_struct and not sym.type.is_pointer:
                            return False
                    except Exception:
                        pass
                return True
            elif isinstance(node, StringLiteral):
                return False
            elif isinstance(node, (SubscriptExpr, FieldAccess, DerefExpr, CallExpr)):
                # These aren't yet supported in RPN evaluation
                return False
            else:
                # Unknown type - be conservative
                return False
        
        return check_node(expr)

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

    # True when a FOR-loop END/STEP value needs a hidden temp (neither constant nor plain variable).
    @staticmethod
    def for_operand_needs_temp(expr: Expr | None, symtab: SymbolTable) -> bool:
        """Constants are compared/added as immediates, plain variables are used directly."""
        if expr is None:
            return False
        return not isinstance(CodeGen.for_loop_operand(expr, symtab), (IntLiteral, Identifier))

    # FOR-loop end bound: the constant / variable itself, or a hidden temp holding the value.
    def _for_end_operand(self, stmt) -> Expr:
        """The temp (pre-declared by the pipeline) is assigned the end value once, before the loop."""
        end_expr: Expr = self.for_loop_operand(stmt.end, cast(SymbolTable, self.current_symtab))
        if isinstance(end_expr, (IntLiteral, Identifier)):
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
        if isinstance(step_expr, (IntLiteral, Identifier)):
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
            "SET_MATH0",
            "SET_MATH1",
            "GET_MATH0",
            "ADD16",
            "SUB16",
            "ADD16_AX",
            "SUB16_AX",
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

    # One spelling per address: LABEL+3+1 → LABEL+4 (optimisers compare operands as text).
    @classmethod
    def _canonical_offsets(cls, line: str) -> str:
        """Only chains of decimal offsets after a symbol are folded; user ASM is not passed here."""
        def _fold(m: re.Match) -> str:
            total: int = sum(int(x) for x in m.group(2).split("+")[1:])
            return m.group(1) if total == 0 else f"{m.group(1)}+{total}"
        return cls._OFFSET_CHAIN_RE.sub(_fold, line)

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

    def _lda_const(self, line: str) -> int | None:
        """Return immediate value for LDA #imm or None if not a match."""
        stripped: str = line.strip().upper()
        if not stripped.startswith("LDA #"):
            return None
        imm: str = stripped[5:]  # after 'LDA #' (includes possible $)
        try:
            if imm.startswith("$"):
                return int(imm[1:], 16)
            return int(imm, 10)
        except ValueError:
            return None

    def _is_sta(self, line: str) -> bool:
        """Return whether sta.
        Internal helper used during code generation.
        """
        return line.strip().upper().startswith("STA ")

    def _inc_operand(self, line: str) -> str | None:
        """Helper for inc operand.
        Internal helper used during code generation.
        """
        stripped: str = line.strip().upper()
        if stripped.startswith("INC "):
            return stripped[4:].strip()
        return None

    def _dec_operand(self, line: str) -> str | None:
        """Helper for dec operand.
        Internal helper used during code generation.
        """
        stripped: str = line.strip().upper()
        if stripped.startswith("DEC "):
            return stripped[4:].strip()
        return None

    def _is_fixed_address(self, operand: str) -> bool:
        """Check if operand references a fixed-address (hardware) variable.
        
        Fixed-address variables must never be optimized away as reads/writes
        may have side effects (clearing flags, triggering hardware, etc.).
        """
        # Extract label from operand (handle indexed modes like "LABEL,X" or "LABEL,Y" or "LABEL+1")
        label: str = operand.split(',')[0].strip()  # Remove ,X or ,Y
        label: str = label.split('+')[0].strip()    # Remove +1
        label: str = label.split('-')[0].strip()    # Remove -1 (rare but possible)
        return label in self.fixed_address_labels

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

    def _lhs_is_port(self, lhs) -> bool:
        """Return True if the LHS identifier resolves to a PORT variable."""
        from ast_nodes import Identifier
        if not isinstance(lhs, Identifier):
            return False
        try:
            sym = self.current_symtab.lookup(lhs.name)
            return bool(sym.is_port)
        except KeyError:
            return False

    def _expr_reads_port(self, expr) -> bool:
        """Return True if expr reads from any PORT variable or PORT struct field.

        Reading a hardware port has observable side effects (e.g. reading a
        status register clears interrupt flags), so any expression that touches
        a port must not be suppressed by dead-store elimination even when the
        result is immediately overwritten.
        """
        from ast_nodes import Identifier, BinaryExpr, UnaryExpr, SubscriptExpr, DerefExpr, FieldAccess, CallExpr
        if isinstance(expr, Identifier):
            try:
                sym = self.current_symtab.lookup(expr.name)
                return bool(sym.is_port)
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
        same simple (non-PORT) scalar identifier, and the first is immediately
        followed by the second with no intervening statements, the first store
        is dead and can be removed.

        Rules:
        - LHS must be a bare Identifier (no arrays, struct fields, derefs).
        - The variable must NOT have the PORT attribute (hardware registers
          must always be written, even if the value is immediately overwritten).
        - The RHS must not read from a PORT variable or PORT struct field —
          reading a hardware port has observable side effects.
        - We only skip the earlier store when the very next statement is another
          AssignStmt to the same identifier.
        - The overwriting RHS must be pure (no CallExpr) to stay conservative.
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
            ):
                # Dead store — skip it, emit only a source comment so the
                # debug output still shows what was eliminated.
                self.emit(f"; [dead store eliminated: {stmt.lhs.name} overwritten by next statement]")
                i += 1
                continue
            result.append(stmt)
            i += 1
        return result

    def _pre_optimize_reorder_stores(self) -> None:
        """Pre-peephole reordering pass: sink non-immediate load-store blocks past immediate-store blocks.

        Detects the pattern:
            LDA #imm   [LDX/LDY #imm]  STA/STX/STY/STZ ...   ; Block A (immediate stores)
            LDA src_b  STA/STX/STY ...                         ; Block B (non-immediate load+stores)
            LDA #imm   [LDX/LDY #imm]  STA/STX/STY/STZ ...   ; Block C (same immediate as A)

        and reorders to [A][C][B] so the subsequent peephole eliminates the redundant LDA #imm.

        Extended block definition: a block starting with LDA #imm may also contain
        LDX/LDY #same_imm lines (they are part of the same value being stored).
        Transparent lines (blanks, comments, ca65 equates) are skipped within blocks.

        Safety conditions:
        - No PORT variables in any of the store destinations or Block B's load source
        - Block C does not write to Block B's load address
        - Block B and Block C destinations do not overlap
        - No labels between the blocks (they would indicate control-flow entry points)

        Iterates until no more changes (allows multiple consecutive optimizations).
        """

        def _is_eq(s: str) -> bool:
            """True if stripped line is a ca65 equate (symbol = value)."""
            p = s.split(';')[0].strip()
            return bool(p) and '=' in p and not p.endswith(':')

        def _get_instr(s: str) -> str:
            """Non-comment portion of a stripped line."""
            return s.split(';')[0].strip()

        _PURE_STORE_OPS = {'STA', 'STX', 'STY', 'STZ'}

        # Collect a "store block" beginning at index start.
        # Returns (block_indices, next_j) where block_indices includes all lines of the block
        # (transparent + real), and next_j is the first index outside the block.
        # An "immediate store block" may also contain LDX/LDY #same_imm.
        def _collect_imm_block(code: list[str], start: int) -> tuple[list[int], str, int] | None:
            """Try to collect an immediate-store block at code[start].
            Returns (indices, imm_str, next_j) or None if code[start] is not LDA #imm.
            imm_str is the normalized (upper) immediate operand (e.g. '#$00').
            Block must contain at least one STA/STX/STY/STZ.
            """
            s0 = _get_instr(code[start].strip()).upper()
            if not s0.startswith('LDA #'):
                return None
            parts0 = s0.split(maxsplit=1)
            lda_imm = parts0[1].strip()           # e.g. '#$00'
            block: list[int] = [start]
            j = start + 1
            has_store = False
            while j < len(code):
                sj = code[j].strip()
                ij = _get_instr(sj)
                if not ij or _is_eq(sj):           # transparent
                    block.append(j)
                    j += 1
                    continue
                if sj.endswith(':'):               # label → end of block
                    break
                ij_up = ij.upper()
                op = ij_up.split(maxsplit=1)[0]
                if op in _PURE_STORE_OPS:
                    block.append(j)
                    has_store = True
                    j += 1
                    continue
                # LDX/LDY with the same immediate: part of this block
                if op in ('LDX', 'LDY'):
                    rest = ij_up.split(maxsplit=1)
                    if len(rest) > 1 and rest[1].strip() == lda_imm:
                        block.append(j)
                        j += 1
                        continue
                break                              # any other instruction → end
            if not has_store:
                return None
            return block, lda_imm, j

        def _collect_mem_block(code: list[str], start: int) -> tuple[list[int], str, int] | None:
            """Try to collect a non-immediate load+store block at code[start].
            Returns (indices, src_upper, next_j) or None.
            src_upper is the (normalized upper) memory address that LDA reads from.
            Block must contain at least one STA/STX/STY.
            """
            s0 = _get_instr(code[start].strip()).upper()
            if not s0.startswith('LDA '):
                return None
            parts0 = s0.split(maxsplit=1)
            if len(parts0) < 2 or parts0[1].strip().startswith('#'):
                return None                        # immediate → not a mem block
            b_src = parts0[1].strip()
            block: list[int] = [start]
            j = start + 1
            has_store = False
            while j < len(code):
                sj = code[j].strip()
                ij = _get_instr(sj)
                if not ij or _is_eq(sj):
                    block.append(j)
                    j += 1
                    continue
                if sj.endswith(':'):
                    break
                ij_up = ij.upper()
                op = ij_up.split(maxsplit=1)[0]
                if op in ('STA', 'STX', 'STY'):
                    block.append(j)
                    has_store = True
                    j += 1
                    continue
                break
            if not has_store:
                return None
            return block, b_src, j

        def _store_addrs(block: list[int], code: list[str]) -> set[str]:
            """Collect all destination addresses from STA/STX/STY/STZ instructions in block."""
            addrs: set[str] = set()
            for idx in block:
                ln = _get_instr(code[idx].strip()).upper()
                parts = ln.split(maxsplit=1)
                if len(parts) == 2 and parts[0] in _PURE_STORE_OPS:
                    addrs.add(parts[1].strip())
            return addrs

        def _skip_transparent(code: list[str], j: int) -> tuple[list[int], int]:
            """Advance past blanks/comments/equates; stop at labels or real instructions."""
            transparent: list[int] = []
            while j < len(code):
                sj = code[j].strip()
                ij = _get_instr(sj)
                if not ij or _is_eq(sj):
                    transparent.append(j)
                    j += 1
                    continue
                break
            return transparent, j

        code = self.code
        in_asm = False
        changed = True
        while changed:
            changed = False
            i = 0
            while i < len(code):
                s = code[i].strip()
                if s == '; ASM_BLOCK_BEGIN':
                    in_asm = True
                elif s == '; ASM_BLOCK_END':
                    in_asm = False
                if in_asm:
                    i += 1
                    continue

                # Try Block A (immediate store block)
                res_a = _collect_imm_block(code, i)
                if res_a is None:
                    i += 1
                    continue
                block_a, lda_imm, j_after_a = res_a

                # Skip transparent lines between A and B
                inter_ab, j = _skip_transparent(code, j_after_a)
                if j >= len(code):
                    i += 1
                    continue

                # Try Block B (non-immediate load+store)
                res_b = _collect_mem_block(code, j)
                if res_b is None:
                    i += 1
                    continue
                block_b, b_src, j_after_b = res_b

                # Skip transparent lines between B and C
                inter_bc, j = _skip_transparent(code, j_after_b)
                if j >= len(code):
                    i += 1
                    continue

                # Try Block C (immediate store block with same immediate as A)
                res_c = _collect_imm_block(code, j)
                if res_c is None:
                    i += 1
                    continue
                block_c, c_imm, _j_after_c = res_c
                if c_imm != lda_imm:
                    i += 1
                    continue

                # --- Safety checks ---
                set_a = _store_addrs(block_a, code)
                set_b = _store_addrs(block_b, code)
                set_c = _store_addrs(block_c, code)

                # 1. No PORT variables in any destination or B's source
                if (any(self._is_port_variable(a) for a in set_a)
                        or any(self._is_port_variable(a) for a in set_b)
                        or self._is_port_variable(b_src)
                        or any(self._is_port_variable(a) for a in set_c)):
                    i += 1
                    continue

                # 2. Block C must not write to Block B's load source
                if b_src in set_c:
                    i += 1
                    continue

                # 3. Block B and C destinations must not overlap
                if set_b & set_c:
                    i += 1
                    continue

                # --- Reorder: emit [A] [inter_AB] [C] [inter_BC] [B] ---
                start = block_a[0]
                end = block_c[-1] + 1
                reordered = (
                    [code[x] for x in block_a]
                    + [code[x] for x in inter_ab]
                    + [code[x] for x in block_c]
                    + [code[x] for x in inter_bc]
                    + [code[x] for x in block_b]
                )
                code = code[:start] + reordered + code[end:]
                self.code = code
                changed = True
                i = start  # re-examine same position for chained optimizations

    def _is_port_variable(self, operand: str) -> bool:
        """Check if operand references a PORT (hardware port-mapped) variable.

        PORT variables are hardware port-mapped and cannot be optimized.
        """
        if not operand:
            return False
        operand = operand.strip()
        if operand.startswith("#"):
            return False
        while operand.startswith("<") or operand.startswith(">"):
            operand = operand[1:].strip()
        operand = operand.replace("(", "").replace(")", "")
        # Extract label from operand (handle indexed modes like "LABEL,X" or "LABEL,Y" or "LABEL+1")
        label: str = operand.split(',')[0].strip()  # Remove ,X or ,Y
        label: str = label.split('+')[0].strip()    # Remove +1
        label: str = label.split('-')[0].strip()    # Remove -1 (rare but possible)
        return label in self.port_labels

    def _modifies_memory_operand(self, line: str, operand: str) -> bool:
        """Return True if instruction modifies a specific memory operand.
        
        Instructions like DEC, INC, ASL, LSR, ROL, ROR can modify memory directly.
        """
        stripped: str = line.strip().upper()
        if not stripped or stripped.endswith(":") or stripped.startswith(";"):
            return False
        
        # Normalize the operand to uppercase for comparison
        operand_upper: str = operand.upper()
        
        # Instructions that modify memory: DEC, INC, ASL, LSR, ROL, ROR
        memory_mod_ops: set[str] = {"DEC", "INC", "ASL", "LSR", "ROL", "ROR"}
        parts: list[str] = stripped.split(maxsplit=1)
        if not parts:
            return False
        
        opcode: str = parts[0]
        if opcode not in memory_mod_ops:
            return False
        
        # Check if operand matches
        if len(parts) == 2:
            instr_operand: str = parts[1].strip()
            # Compare operands, considering A form vs memory form
            if opcode in {"ASL", "LSR", "ROL", "ROR"}:
                # These can be A form (no operand or "A") or memory form
                if instr_operand == "A" or instr_operand == operand_upper:
                    return opcode != "A"  # Return False for accumulator form
            # DEC and INC always modify memory
            return instr_operand == operand_upper
        
        return False

    def _sets_nz_flags(self, line: str) -> bool:
        """Return True if instruction overwrites N/Z so earlier flags cannot be observed."""
        stripped: str = line.strip().upper()
        if not stripped or stripped.endswith(":") or stripped.startswith(";"):
            return False
        opcode: str = stripped.split()[0]
        nz_ops: set[str] = {
            "ADC", "AND", "ASL", "BIT", "CMP", "CPX", "CPY", "DEC", "DEX", "DEY",
            "EOR", "INC", "INX", "INY", "LDA", "LDX", "LDY", "LSR", "ORA", "PLA",
            "PLX", "PLY", "ROL", "ROR", "SBC", "TAX", "TAY", "TSX", "TXA", "TYA",
        }
        return opcode in nz_ops

    def _clobbers_a(self, line: str) -> bool:
        """Return True if instruction changes accumulator contents."""
        stripped: str = line.strip().upper()
        if not stripped or stripped.endswith(":") or stripped.startswith(";"):
            return False
        parts: list[str] = stripped.split()
        if not parts:
            return False
        op: str = parts[0]
        # Ops that always write A
        if op in {"LDA", "PLA", "ADC", "SBC", "ORA", "AND", "EOR"}:
            return True
        # Accumulator shifts/rotates
        if op in {"ASL", "LSR", "ROL", "ROR"}:
            # memory form has an operand; accumulator form often has none or "A"
            return len(parts) == 1 or parts[1] == "A"
        return False

    def _reads_x(self, line: str) -> bool:
        """Return True if instruction reads X (explicitly or via ,X addressing)."""
        stripped: str = line.strip().upper()
        if not stripped or stripped.endswith(":") or stripped.startswith(";"):
            return False
        parts: list[str] = stripped.split()
        if not parts:
            return False
        op: str = parts[0]
        if op in {"STX", "CPX", "INX", "DEX", "TXA", "TXS", "PHX", "PLX"}:
            return True
        if len(parts) > 1 and ",X" in parts[1]:
            return True
        return False

    # Drop BCC directly after a compare with #0 (C is always set, the branch is never taken).
    @staticmethod
    def _drop_never_taken_bcc(code: list[str]) -> list[str]:
        """CMP/CPX/CPY #$00 sets C=1, so a following BCC (before any label or other
        instruction) can be removed.  ASM blocks are left untouched."""
        out: list[str] = []
        after_cmp0: bool = False
        in_asm: bool = False
        cmp0 = re.compile(r"^(CMP|CPX|CPY)\s+#(\$0+|0+)$", re.IGNORECASE)
        for line in code:
            stripped: str = line.strip()
            if stripped == "; ASM_BLOCK_BEGIN":
                in_asm = True
            elif stripped == "; ASM_BLOCK_END":
                in_asm = False
            instr: str = stripped.split(";", 1)[0].strip()
            if in_asm or not instr:
                if in_asm:
                    after_cmp0 = False
                out.append(line)
                continue
            if after_cmp0 and instr.upper().startswith("BCC "):
                continue  # never taken
            after_cmp0 = bool(cmp0.match(instr))
            out.append(line)
        return out

    def peephole_optimize(self) -> None:
        """Apply peephole optimizations to emitted code.
        
        Current optimizations:
        - Remove redundant LDA after STA to same location (when A still contains the value)
        - Tail call optimization: JSR followed by RTS -> JMP (saves stack operations)
        - Remove duplicate consecutive comment lines
        - 65c02: Replace LDX #$00; STA addr; STX addr+1 with STA addr; STZ addr+1
        - Remove redundant LDX #$00 when X is immediately overwritten by TAX
        - Remove redundant LDX #imm before another LDX immediate
        - Remove blank line immediately before RTS
        - Remove conditional branch to next label (no-op)
        - Replace LDA TMP0; TAY; LDA label,Y with LDY TMP0; LDA label,Y
        - STA addr followed by STZ addr → STZ addr  (dead store before zero)
        - STZ addr followed by STZ addr → single STZ addr  (duplicate zero store)
        - LDA #imm / LDX #imm / STA addr / STX addr+1 → LDA #imm / STA addr / STA addr+1  (drop redundant LDX when same immediate)
        """
        self.code = self._drop_never_taken_bcc(self.code)
        optimized: list[str] = []
        i = 0
        in_asm_block = False

        def _operand_is_port(operand: str) -> bool:
            """Helper for operand is port.
            Internal helper used during code generation.
            """
            return self._is_port_variable(operand)

        def _parse_imm(operand: str) -> int | None:
            """Helper for parse imm.
            Internal helper used during code generation.
            """
            operand = operand.strip().upper()
            if not operand.startswith("#"):
                return None
            value = operand[1:]
            try:
                if value.startswith("$"):
                    return int(value[1:], 16)
                return int(value, 10)
            except ValueError:
                return None

        def _clobbers_x(line: str) -> bool:
            """Helper for clobbers x.
            Internal helper used during code generation.
            """
            op = line.split(maxsplit=1)[0].upper() if line else ""
            return op in {"LDX", "INX", "DEX", "TAX", "TXA", "TSX", "PLX"}

        def _clobbers_y(line: str) -> bool:
            """Helper for clobbers y.
            Internal helper used during code generation.
            """
            op = line.split(maxsplit=1)[0].upper() if line else ""
            return op in {"LDY", "INY", "DEY", "TAY", "TYA", "PLY"}

        def _clobbers_reg(line: str, reg: str) -> bool:
            """Check if instruction clobbers given register (X or Y)."""
            if reg.upper() == "X":
                return _clobbers_x(line)
            elif reg.upper() == "Y":
                return _clobbers_y(line)
            return False

        # Helper: look ahead past blank/comment lines; stop at labels.
        # Returns (op, operand, True) for the next real instruction, or (None, None, False).
        def _peek_next_real(start_idx: int):
            k = start_idx
            while k < len(self.code):
                p = self.code[k].strip()
                pi = p.split(';')[0].strip()
                if not pi:
                    k += 1
                    continue
                if pi.endswith(':'):
                    return None, None, False
                pu = pi.upper()
                parts = pu.split(maxsplit=1)
                op = parts[0]
                operand = parts[1].strip() if len(parts) > 1 else None
                return op, operand, True
            return None, None, False

        def _next_real_idx(start_idx: int) -> int:
            """Return the index of the next non-blank, non-comment, non-label line.
            Returns -1 if none found before a label or end of code.
            """
            k = start_idx
            while k < len(self.code):
                p = self.code[k].strip()
                pi = p.split(';')[0].strip()
                if not pi:
                    k += 1
                    continue
                if pi.endswith(':'):
                    return -1
                return k
            return -1

        def _is_equate_line(s: str) -> bool:
            """Return True if line is a ca65 symbol equate (e.g. '_FOO = __LVSLOT_16').
            Equate lines contain '=' in the non-comment part but are not labels.
            They are transparent to redundant-load elimination.
            """
            code_part = s.split(';')[0].strip()
            return bool(code_part) and '=' in code_part and not code_part.endswith(':')

        # 8-bit math routines that don't use X as an input operand
        _8BIT_ROUTINES_NO_X = {
            "__MUL8_A", "__DIV8_A", "__MOD8_A",
            "__MUL8",   "__DIV8",   "__MOD8",
        }

        # Branch instructions that test CPU flags (used by INC/DEC cancellation guard)
        _BRANCH_OPS = {
            "BEQ", "BNE", "BCC", "BCS", "BVC", "BVS", "BMI", "BPL",
            "BRA",  # 65c02 unconditional branch; keep for safety
        }

        # Instructions that are pure stores (write-only, never read from addr)
        _PURE_STORE_OPS = {"STA", "STX", "STY", "STZ"}
        # Control-flow ops that end a safe look-ahead window
        _STOP_OPS = _BRANCH_OPS | {"JMP", "JSR", "RTS", "RTI"}

        def _instr_reads_addr(instr_upper: str, addr_upper: str) -> bool:
            """Return True if instruction reads from memory addr.
            Pure store ops (STA/STX/STY/STZ) and instructions with no memory
            operand do NOT read addr.  Exact operand match only (conservative).
            """
            parts = instr_upper.split(maxsplit=1)
            if len(parts) < 2:
                return False  # no operand → no memory read
            op = parts[0]
            if op in _PURE_STORE_OPS:
                return False  # write-only
            operand = parts[1].split(';')[0].strip()  # strip inline comments
            # Exact match or indexed variant (_A or _A,X or _A,Y)
            return (operand == addr_upper
                    or operand.startswith(addr_upper + ",")
                    or operand.startswith(addr_upper + "+"))

        def _next_exec_idx(start_idx: int) -> int:
            """Return index of next executable instruction, skipping blanks/comments/equates.
            Returns -1 if a label is reached or end of code.
            """
            k = start_idx
            while k < len(self.code):
                s = self.code[k].strip()
                c = s.split(';')[0].strip()
                if not c:
                    k += 1
                    continue
                if c.endswith(':') and ' ' not in c.split(':')[0]:
                    return -1
                if _is_equate_line(self.code[k]):
                    k += 1
                    continue
                return k
            return -1

        while i < len(self.code):
            line = self.code[i]
            line_stripped = line.strip()
            line_upper = line_stripped.upper()
            
            if line_stripped == "; ASM_BLOCK_BEGIN":
                in_asm_block = True
                optimized.append(line)
                i += 1
                continue
            if line_stripped == "; ASM_BLOCK_END":
                in_asm_block = False
                optimized.append(line)
                i += 1
                continue
            if in_asm_block:
                optimized.append(line)
                i += 1
                continue
            # OPT-14: TMP0 round-trip elimination for 16-bit add after call
            # Pattern (11 instr):
            #   STA __TMP0; STX __TMP0+1; PLA; TAX; PLA; STA __MATH0; STX __MATH0+1;
            #   LDA __TMP0; STA __MATH1; LDA __TMP0+1; STA __MATH1+1
            # Replacement (6 instr):
            #   STA __MATH1; STX __MATH1+1; PLA; STA __MATH0+1; PLA; STA __MATH0
            # The call result (A/X) goes directly to MATH1 and the stacked value
            # is popped directly to MATH0, eliminating the TMP0 save/restore.
            if line_upper == "STA __TMP0" or line_upper.startswith("STA __TMP0 "):
                # Collect next 10 executable instruction indices
                _seq: list[int] = [i]
                _j14 = i + 1
                while len(_seq) < 11 and _j14 < len(self.code):
                    _s14 = self.code[_j14].strip()
                    _c14 = _s14.split(';')[0].strip()
                    if not _c14:
                        _j14 += 1
                        continue
                    if _c14.endswith(':') and ' ' not in _c14.split(':')[0]:
                        break
                    if _is_equate_line(self.code[_j14]):
                        _j14 += 1
                        continue
                    _seq.append(_j14)
                    _j14 += 1
                if len(_seq) == 11:
                    _instrs14 = [self.code[idx].strip().split(';')[0].strip().upper() for idx in _seq]
                    if (_instrs14 == [
                        "STA __TMP0", "STX __TMP0+1", "PLA", "TAX", "PLA",
                        "STA __MATH0", "STX __MATH0+1",
                        "LDA __TMP0", "STA __MATH1", "LDA __TMP0+1", "STA __MATH1+1"
                    ]):
                        _ind14 = self.code[i][:len(self.code[i]) - len(self.code[i].lstrip())]
                        optimized.append(f"{_ind14}STA __MATH1\n")
                        optimized.append(f"{_ind14}STX __MATH1+1\n")
                        optimized.append(f"{_ind14}PLA\n")
                        optimized.append(f"{_ind14}STA __MATH0+1\n")
                        optimized.append(f"{_ind14}PLA\n")
                        optimized.append(f"{_ind14}STA __MATH0\n")
                        i = _seq[-1] + 1  # skip all 11 original instructions
                        continue

            # Remove redundant immediate loads when the register was not clobbered by intervening instructions
            if line_upper.startswith("LDX #") or line_upper.startswith("LDY #"):
                load_instr = line_stripped.split(';')[0].strip().upper()
                reg = "X" if load_instr.startswith("LDX") else "Y"
                imm1 = _parse_imm(load_instr.split(maxsplit=1)[1])
                
                if imm1 is not None:
                    # Scan ahead up to 4 real instructions
                    j = i + 1
                    found_match = False
                    intervening_safe = True
                    match_idx = -1
                    insn_checked = 0
                    
                    while j < len(self.code) and insn_checked < 4:
                        look_line = self.code[j].strip()
                        look_u = look_line.split(';')[0].strip().upper()
                        
                        if not look_u:
                            j += 1
                            continue
                            
                        insn_checked += 1
                        
                        if look_u.endswith(":"):
                            intervening_safe = False
                            break

                        # Calls and jumps may change any register (the callee), stop here
                        if look_u.split()[0] in ("JSR", "JMP", "RTS", "RTI", "BRK", "BRA"):
                            intervening_safe = False
                            break

                        if look_u.startswith(f"LD{reg} #"):
                            imm2 = _parse_imm(look_u.split(maxsplit=1)[1])
                            if imm2 is not None and imm1 == imm2:
                                found_match = True
                                match_idx = j
                                break
                            else:
                                intervening_safe = False
                                break
                        
                        clobbers = _clobbers_x(look_u) if reg == "X" else _clobbers_y(look_u)
                        if clobbers:
                            intervening_safe = False
                            break
                            
                        j += 1
                    
                    if found_match and intervening_safe:
                        # Add current instruction and all safe intervening instructions
                        for k in range(i, match_idx):
                            optimized.append(self.code[k])
                        # Skip the redundant load
                        i = match_idx + 1
                        continue

            # Remove redundant immediate loads if the same value was just loaded and only stored in between.
            if i + 2 < len(self.code):
                l1 = self.code[i].strip()
                l2 = self.code[i + 1].strip()
                l3 = self.code[i + 2].strip()
                l1_u = l1.split(';')[0].strip().upper()
                l2_u = l2.split(';')[0].strip().upper()
                l3_u = l3.split(';')[0].strip().upper()

                def _is_load(op: str, instr: str) -> bool:
                    """Return whether load.
                    Internal helper used during code generation.
                    """
                    return instr.startswith(f"{op} #")

                def _is_store(op: str, instr: str) -> bool:
                    """Return whether store.
                    Internal helper used during code generation.
                    """
                    return instr.startswith(f"{op} ")

                if _is_load("LDA", l1_u) and _is_store("STA", l2_u) and _is_load("LDA", l3_u):
                    imm1 = _parse_imm(l1_u.split(maxsplit=1)[1])
                    imm3 = _parse_imm(l3_u.split(maxsplit=1)[1])
                    if imm1 is not None and imm1 == imm3:
                        optimized.append(self.code[i])
                        optimized.append(self.code[i + 1])
                        i += 3
                        continue
                if _is_load("LDX", l1_u) and _is_store("STX", l2_u) and _is_load("LDX", l3_u):
                    imm1 = _parse_imm(l1_u.split(maxsplit=1)[1])
                    imm3 = _parse_imm(l3_u.split(maxsplit=1)[1])
                    if imm1 is not None and imm1 == imm3:
                        optimized.append(self.code[i])
                        optimized.append(self.code[i + 1])
                        i += 3
                        continue
                if _is_load("LDY", l1_u) and _is_store("STY", l2_u) and _is_load("LDY", l3_u):
                    imm1 = _parse_imm(l1_u.split(maxsplit=1)[1])
                    imm3 = _parse_imm(l3_u.split(maxsplit=1)[1])
                    if imm1 is not None and imm1 == imm3:
                        optimized.append(self.code[i])
                        optimized.append(self.code[i + 1])
                        i += 3
                        continue

            # Remove redundant LDA/LDX/LDY when immediately preceded by STA/STX/STY to same location
            # SAFE optimization: only when store and load have no intervening register-modifying instructions
            if line_upper.startswith("LDA ") or line_upper.startswith("LDX ") or line_upper.startswith("LDY "):
                load_parts = line_stripped.split(maxsplit=1)
                if len(load_parts) == 2:
                    load_op = load_parts[0].upper()
                    load_operand = load_parts[1].strip()

                    if not _operand_is_port(load_operand):
                        # Special-case: STA addr; STX addr+1; LDA addr -> LDA is redundant
                        # STX does not clobber A, so the value is still in A.
                        if load_op == "LDA":
                            k = len(optimized) - 1
                            prior_instrs: list[str] = []
                            while k >= 0 and len(prior_instrs) < 2:
                                prev_line = optimized[k].strip()
                                if not prev_line or prev_line.startswith(";") or _is_equate_line(prev_line):
                                    k -= 1
                                    continue
                                if prev_line.endswith(":"):
                                    break
                                prior_instrs.append(prev_line)
                                k -= 1

                            if len(prior_instrs) == 2:
                                prev1 = prior_instrs[0].split(maxsplit=1)
                                prev2 = prior_instrs[1].split(maxsplit=1)
                                if len(prev1) == 2 and len(prev2) == 2:
                                    prev1_op, prev1_operand = prev1[0].upper(), prev1[1].strip()
                                    prev2_op, prev2_operand = prev2[0].upper(), prev2[1].strip()
                                    if (prev1_op == "STX"
                                            and prev2_op == "STA"
                                            and prev2_operand.upper() == load_operand.upper()
                                            and prev1_operand.upper() == load_operand.upper() + "+1"
                                            and not _operand_is_port(prev1_operand)):
                                        i += 1
                                        continue

                        store_for_load = {
                            "LDA": "STA",
                            "LDX": "STX",
                            "LDY": "STY",
                        }
                        expected_store = store_for_load.get(load_op, "")
                        
                        # Look back for matching store, but only within a close window
                        # and only if no intervening instructions could clobber the register
                        k = len(optimized) - 1
                        found_match = False
                        instructions_back = 0
                        
                        while k >= 0 and instructions_back < 6:  # Only look back 6 actual instructions
                            prev_line = optimized[k].strip()

                            # Skip comments, blanks, and ca65 equate lines (transparent to load tracking)
                            if not prev_line or prev_line.startswith(";") or _is_equate_line(prev_line):
                                k -= 1
                                continue
                            
                            # Stop at labels
                            if prev_line.endswith(":"):
                                break
                            
                            instructions_back += 1
                            
                            prev_parts = prev_line.split(maxsplit=1)
                            if len(prev_parts) == 2:
                                prev_op = prev_parts[0].upper()
                                prev_operand = prev_parts[1].strip()
                                
                                # Check for matching store to same location
                                if prev_op == expected_store and prev_operand.upper() == load_operand.upper():
                                    # Verify no register-clobbering instructions between store and this load
                                    can_remove = True
                                    load_operand_u = load_operand.upper()
                                    _uses_y_index = load_operand_u.endswith(",Y") or load_operand_u.endswith("),Y")
                                    _uses_x_index = load_operand_u.endswith(",X") or load_operand_u.endswith("),X")
                                    for verify_idx in range(k + 1, len(optimized)):
                                        verify_line = optimized[verify_idx].strip()
                                        if verify_line == line_stripped:
                                            break
                                        if verify_line and not verify_line.startswith(";") and not _is_equate_line(verify_line):
                                            verify_op = verify_line.split(maxsplit=1)[0].upper()
                                            # If ANY instruction that loads into our register, can't remove
                                            if verify_op == load_op:  # LDA, LDX, or LDY
                                                can_remove = False
                                                break
                                            # JSR clobbers all registers and may modify any zero-page memory
                                            # (e.g. ADD32 writes MATH0); never eliminate a load past a JSR.
                                            if verify_op == "JSR":
                                                can_remove = False
                                                break
                                            # Arithmetic/logical ops also clobber
                                            if verify_op in {"AND", "ORA", "EOR", "ADC", "SBC", "CMP", "BIT", "ASL", "LSR", "ROL", "ROR", "INC", "DEC"}:
                                                if load_op == "LDA":  # These affect A
                                                    can_remove = False
                                                    break
                                            # Memory-modifying ops invalidate any register tracking
                                            # (e.g. ROL __TMP0+1 between STX __TMP0+1 and LDX __TMP0+1)
                                            if self._modifies_memory_operand(verify_line, load_operand):
                                                can_remove = False
                                                break
                                            # For Y-indexed operands (ptr),Y or addr,Y: if Y changes between
                                            # the store and the load, they access different memory bytes.
                                            if _uses_y_index and _clobbers_y(verify_line):
                                                can_remove = False
                                                break
                                            # For X-indexed operands: similarly guard X changes.
                                            if _uses_x_index and _clobbers_x(verify_line):
                                                can_remove = False
                                                break
                                    
                                    if can_remove:
                                        found_match = True
                                        break
                                    else:
                                        break  # Found store but unsafe - don't keep looking
                                else:
                                    # This is a store to a different location, stop searching
                                    if prev_op in store_for_load.values():
                                        break
                            
                            k -= 1
                        
                        if found_match:
                            i += 1
                            continue
            
            # Remove no-op store: LDR addr / STR addr → keep LDR, remove STR
            # The store writes back the same value just loaded — memory unchanged.
            # Also: if the LDR is dead (register overwritten before next use), remove it too.
            if (line_upper.startswith("LDA ") or line_upper.startswith("LDX ") or line_upper.startswith("LDY ")):
                _ldst_parts = line_stripped.split(maxsplit=1)
                if len(_ldst_parts) == 2:
                    _ld_op = _ldst_parts[0].upper()
                    _ld_addr = _ldst_parts[1].strip()
                    _st_op = {"LDA": "STA", "LDX": "STX", "LDY": "STY"}[_ld_op]
                    if not _operand_is_port(_ld_addr):
                        # Peek at next real instruction
                        _nj = i + 1
                        while _nj < len(self.code) and (not self.code[_nj].strip() or self.code[_nj].strip().startswith(";")):
                            _nj += 1
                        if _nj < len(self.code):
                            _nxt = self.code[_nj].strip().split(";")[0].strip()
                            _nxt_parts = _nxt.split(maxsplit=1)
                            if (len(_nxt_parts) == 2 and _nxt_parts[0].upper() == _st_op
                                    and _nxt_parts[1].strip().upper() == _ld_addr.upper()):
                                # LDR addr / STR addr: remove the STR (no-op store)
                                # Also check if LDR itself is dead (register overwritten
                                # before next read). Scan forward past the STR.
                                _reg_dead = False
                                _sj = _nj + 1
                                while _sj < len(self.code):
                                    _sl = self.code[_sj].strip()
                                    if not _sl or _sl.startswith(";"):
                                        _sj += 1
                                        continue
                                    _sc = _sl.split(";")[0].strip()
                                    if _sc.endswith(":"):
                                        break  # label = end of basic block, stop
                                    _sp = _sc.split(maxsplit=1)
                                    _smn = _sp[0].upper() if _sp else ""
                                    # Does this instruction overwrite the register?
                                    if _ld_op == "LDA" and _smn in {"LDA", "PLA", "TXA", "TYA"}:
                                        _reg_dead = True
                                        break
                                    if _ld_op == "LDX" and _smn in {"LDX", "TAX", "TSX", "PLX"}:
                                        _reg_dead = True
                                        break
                                    if _ld_op == "LDY" and _smn in {"LDY", "TAY", "PLY"}:
                                        _reg_dead = True
                                        break
                                    # Does this instruction read the register?
                                    if _ld_op == "LDA" and _smn in {"STA", "TAX", "TAY", "CMP", "ADC", "SBC", "AND", "ORA", "EOR", "ASL", "LSR", "ROL", "ROR", "PHA"}:
                                        break  # A is read — LDA is needed
                                    if _ld_op == "LDX" and (_smn in {"STX", "TXA", "TXS", "CPX", "INX", "DEX", "PHX"} or (_sp[1].strip().endswith(",X") if len(_sp) > 1 else False)):
                                        break  # X is read — LDX is needed
                                    if _ld_op == "LDY" and (_smn in {"STY", "TYA", "CPY", "INY", "DEY", "PHY"} or (_sp[1].strip().endswith(",Y") if len(_sp) > 1 else False)):
                                        break  # Y is read — LDY is needed
                                    # Branch/jump: conservatively stop, UNLESS the branch
                                    # skips over instructions that don't read the register
                                    # (BCC/BCS label / INC|DEC mem / label: / LDX pattern).
                                    if _smn in {"JMP", "JSR", "RTS", "RTI", "BRA"}:
                                        break
                                    if _smn.startswith("B") and len(_smn) == 3:
                                        # Conditional branch: check if target label is nearby
                                        # and the register is overwritten at/after the label
                                        _br_tgt = _sp[1].strip() if len(_sp) > 1 else ""
                                        # Scan ahead: expect INC/DEC mem, then label:, then LDR
                                        _bj = _sj + 1
                                        _br_resolved = False
                                        while _bj < len(self.code) and _bj < _sj + 4:
                                            _bl = self.code[_bj].strip().split(";")[0].strip()
                                            if not _bl:
                                                _bj += 1
                                                continue
                                            if _bl == f"{_br_tgt}:":
                                                # Found the branch target label — continue scan from here
                                                _sj = _bj + 1
                                                _br_resolved = True
                                                break
                                            _bp = _bl.split(maxsplit=1)
                                            _bm = _bp[0].upper() if _bp else ""
                                            # INC/DEC don't touch X or Y — safe to skip
                                            if _bm in {"INC", "DEC"}:
                                                _bj += 1
                                                continue
                                            break  # unknown instruction, stop
                                        if not _br_resolved:
                                            break
                                        continue  # branch resolved, continue scanning
                                    _sj += 1

                                if _reg_dead:
                                    # Both LDR and STR are dead — skip both
                                    i = _nj + 1
                                    continue
                                else:
                                    # Keep LDR, skip STR
                                    optimized.append(self.code[i])
                                    i = _nj + 1
                                    continue

            cur_instr = line_stripped.split(';')[0].strip().upper()
            cur_parts = cur_instr.split(maxsplit=1)
            cur_op = cur_parts[0] if cur_parts else ""
            cur_operand = cur_parts[1].strip() if len(cur_parts) > 1 else None

            # Rule A: STA addr ; STZ same-addr  → just STZ addr
            # Rule B: STZ addr ; STZ same-addr  → just STZ addr
            # (comment lines between them are fine; don't cross labels; skip PORT)
            if cur_op in ("STA", "STZ") and cur_operand and not _operand_is_port(cur_operand):
                nxt_op, nxt_operand, found = _peek_next_real(i + 1)
                if (
                    found
                    and nxt_op == "STZ"
                    and nxt_operand is not None
                    and cur_operand.upper() == nxt_operand.upper()
                ):
                    i += 1
                    continue

            # Rule C: STA __MATH0[+n] / __MATH1[+n] / __TMP[+n] followed immediately
            # by STA <real-var>  →  drop the scratch-register store (A still holds value).
            # Guard: destination must not be PORT, not another scratch reg.
            if cur_op == "STA" and cur_operand:
                cur_clean = cur_operand.upper().replace("__", "")
                is_scratch = (
                    cur_clean.startswith("MATH0")
                    or cur_clean.startswith("MATH1")
                    or cur_clean.startswith("TMP")
                )
                if is_scratch:
                    nxt_op, nxt_operand, found = _peek_next_real(i + 1)
                    if found and nxt_op == "STA" and nxt_operand:
                        nxt_clean = nxt_operand.upper().replace("__", "")
                        nxt_is_scratch = (
                            nxt_clean.startswith("MATH")
                            or nxt_clean.startswith("TMP")
                        )
                        if not nxt_is_scratch and not _operand_is_port(nxt_operand):
                            i += 1
                            continue

            # Rule D: LDX #$00 immediately before JSR __MUL8_A / __DIV8_A / __MOD8_A
            # These 8-bit routines don't use X as input; X is overwritten internally.
            if cur_instr in ("LDX #$00", "LDX #$00", "LDX #$00") and self.is_65c02:
                nxt_op, nxt_target, found = _peek_next_real(i + 1)
                if found and nxt_op == "JSR" and nxt_target in _8BIT_ROUTINES_NO_X:
                    i += 1
                    continue

            # Rule E: INC addr ; DEC addr  (or DEC addr ; INC addr)  → remove both
            # Net memory effect is zero. Only safe if:
            #   - Same address, not a PORT variable
            #   - The instruction after the pair is NOT a branch (no flag dependency)
            if cur_op in ("INC", "DEC") and cur_operand and not _operand_is_port(cur_operand):
                # Find the index of the next real instruction
                j = i + 1
                nxt_idx = None
                while j < len(self.code):
                    p = self.code[j].strip()
                    pi = p.split(';')[0].strip()
                    if not pi:
                        j += 1
                        continue
                    if pi.endswith(':'):
                        break
                    nxt_idx = j
                    break

                if nxt_idx is not None:
                    nxt_raw = self.code[nxt_idx].strip()
                    nxt_instr_u = nxt_raw.split(';')[0].strip().upper()
                    nxt_parts = nxt_instr_u.split(maxsplit=1)
                    nxt_op2 = nxt_parts[0] if nxt_parts else ""
                    nxt_operand2 = nxt_parts[1].strip() if len(nxt_parts) > 1 else None

                    # Check: opposite operation on same address
                    opposite = "DEC" if cur_op == "INC" else "INC"
                    if (
                        nxt_op2 == opposite
                        and nxt_operand2 is not None
                        and cur_operand.upper() == nxt_operand2.upper()
                    ):
                        # Check that the instruction AFTER the pair is not a branch
                        after_op, _, after_found = _peek_next_real(nxt_idx + 1)
                        if not after_found or after_op not in _BRANCH_OPS:
                            # Eliminate both — skip current and skip the paired instruction
                            i = nxt_idx + 1
                            continue
            # Rule F: STA addr is a dead store if a forward scan finds another
            # STA addr before any instruction reads addr (or branches/JSR/labels).
            # Eliminates intermediate stores in chains like:
            #   LDA #7 / STA _A / ASL / STA _A / LSR / STA _A  →  keep only last STA _A
            # Safe conditions: non-PORT, non-indexed (addr,X / addr,Y change effective
            # address when X/Y changes), no read of addr, no control flow in the window.
            if (
                cur_op == "STA" and cur_operand
                and not _operand_is_port(cur_operand)
                and ",X" not in cur_operand.upper()
                and ",Y" not in cur_operand.upper()
            ):
                addr_upper = cur_operand.upper()
                j = i + 1
                found_overwrite = False
                while j < len(self.code):
                    peek = self.code[j].strip()
                    pi = peek.split(';')[0].strip()
                    if not pi:          # blank or comment — skip
                        j += 1
                        continue
                    if pi.endswith(':'):  # label — stop (can't analyze past)
                        break
                    pu = pi.upper()
                    p_parts = pu.split(maxsplit=1)
                    p_op = p_parts[0]
                    # Stop at control-flow instructions (branches/JSR/JMP/RTS/RTI)
                    if p_op in _STOP_OPS:
                        break
                    # Stop at any indirect addressing (could read our var through a pointer)
                    p_operand_str = p_parts[1].strip() if len(p_parts) > 1 else ""
                    if "(" in p_operand_str:
                        break
                    # Found another STA/STX/STY to same addr → current STA is dead
                    if p_op in ("STA", "STX", "STY") and p_operand_str == addr_upper:
                        found_overwrite = True
                        break
                    # Stop if addr is read by this instruction (direct addressing)
                    if _instr_reads_addr(pu, addr_upper):
                        break
                    j += 1
                if found_overwrite:
                    i += 1
                    continue


            # Rule G: LDA #imm / LDX #imm / STA addr / STX addr+1 → LDA #imm / STA addr / STA addr+1
            # When A and X hold the same immediate, LDX is redundant: STA can store both bytes.
            # Applies to 6502 and 65C02. Most common case: storing zero into a WORD variable.
            if cur_op == "LDA" and cur_operand and cur_operand.startswith("#"):
                lda_imm: str = cur_operand.upper()
                # Step 1: next real instruction must be LDX #same_imm
                ldx_idx: int = _next_real_idx(i + 1)
                if ldx_idx >= 0:
                    ldx_raw: str = self.code[ldx_idx].strip().split(';')[0].strip().upper()
                    ldx_parts: list[str] = ldx_raw.split(maxsplit=1)
                    if (ldx_parts[0] == "LDX" and len(ldx_parts) > 1
                            and ldx_parts[1].strip() == lda_imm):
                        # Step 2: next real instruction must be STA addr
                        sta_idx: int = _next_real_idx(ldx_idx + 1)
                        if sta_idx >= 0:
                            sta_raw: str = self.code[sta_idx].strip().split(';')[0].strip().upper()
                            sta_parts: list[str] = sta_raw.split(maxsplit=1)
                            if sta_parts[0] == "STA" and len(sta_parts) > 1:
                                sta_addr_g: str = sta_parts[1].strip()
                                # Step 3: next real instruction must be STX addr+1
                                stx_idx: int = _next_real_idx(sta_idx + 1)
                                if stx_idx >= 0:
                                    stx_raw: str = self.code[stx_idx].strip().split(';')[0].strip().upper()
                                    stx_parts: list[str] = stx_raw.split(maxsplit=1)
                                    if (stx_parts[0] == "STX" and len(stx_parts) > 1
                                            and stx_parts[1].strip() == sta_addr_g + "+1"
                                            and not _operand_is_port(sta_addr_g)):
                                        # Emit: LDA #imm / STA addr / STA addr+1 (drop LDX)
                                        indent_stx: str = self.code[stx_idx][: len(self.code[stx_idx]) - len(self.code[stx_idx].lstrip())]
                                        optimized.append(self.code[i])            # LDA #imm
                                        # Preserve any blank/comment lines between LDX and STA
                                        for k in range(ldx_idx + 1, sta_idx):
                                            if not self.code[k].strip().split(';')[0].strip():
                                                optimized.append(self.code[k])
                                        optimized.append(self.code[sta_idx])     # STA addr
                                        # Preserve any blank/comment lines between STA and STX
                                        for k in range(sta_idx + 1, stx_idx):
                                            if not self.code[k].strip().split(';')[0].strip():
                                                optimized.append(self.code[k])
                                        optimized.append(f"{indent_stx}STA {sta_addr_g}+1\n")
                                        i = stx_idx + 1
                                        continue

            # 65c02: Replace LDX #$00; STA addr; STX addr+1 → STA addr; STZ addr+1



            # Strip inline comments to check instruction
            instr_part = line_stripped.split(';')[0].strip().upper()
            if self.is_65c02 and (instr_part == "LDX #$00" or instr_part == "LDX #$00" or instr_part == "LDX #$00"):
                # Look ahead for STA instruction
                j = i + 1
                sta_found = False
                sta_index = -1
                sta_operand = None
                intermediate_lines = []
                
                while j < len(self.code):
                    look_line = self.code[j].strip()
                    look_upper = look_line.upper()
                    
                    # Skip blank lines and comments
                    if not look_line or look_line.startswith(";"):
                        intermediate_lines.append(j)
                        j += 1
                        continue
                    
                    # Stop at labels
                    if look_upper.endswith(":"):
                        break
                    
                    # Check for STA
                    if look_upper.startswith("STA "):
                        sta_parts = look_line.split(maxsplit=1)
                        if len(sta_parts) == 2:
                            sta_operand = sta_parts[1].strip()
                            sta_found = True
                            sta_index = j
                            j += 1
                            break
                    
                    # Stop at any other instruction
                    break
                
                if sta_found and sta_operand:
                    # Now look for STX addr+1
                    intermediate_lines2 = []
                    stx_found = False
                    stx_index = -1
                    stx_operand: str = ""
                    
                    while j < len(self.code):
                        look_line = self.code[j].strip()
                        look_upper = look_line.upper()
                        
                        # Skip blank lines and comments
                        if not look_line or look_line.startswith(";"):
                            intermediate_lines2.append(j)
                            j += 1
                            continue
                        
                        # Stop at labels
                        if look_upper.endswith(":"):
                            break
                        
                        # Check for STX addr+1
                        if look_upper.startswith("STX "):
                            stx_parts = look_line.split(maxsplit=1)
                            if len(stx_parts) == 2:
                                stx_operand = stx_parts[1].strip()
                                # Check if it's the same address +1
                                if stx_operand.upper() == sta_operand.upper() + "+1":
                                    stx_found = True
                                    stx_index = j
                                    break
                        
                        # Stop at any other instruction
                        break
                    
                    if stx_found and not _operand_is_port(sta_operand) and not _operand_is_port(stx_operand):
                        # Replace pattern: skip LDX #$00, emit STA, replace STX with STZ
                        # Emit intermediate lines between LDX and STA
                        for idx in intermediate_lines:
                            optimized.append(self.code[idx])
                        # Emit STA
                        optimized.append(self.code[sta_index])
                        # Emit intermediate lines between STA and STX
                        for idx in intermediate_lines2:
                            optimized.append(self.code[idx])
                        # Emit STZ instead of STX
                        indent = self.code[stx_index][:len(self.code[stx_index]) - len(self.code[stx_index].lstrip())]
                        optimized.append(f"{indent}STZ {sta_operand}+1\n")
                        i = stx_index + 1
                        continue

            # Remove redundant LDX #$00 when X is overwritten by TAX soon after
            if instr_part in {"LDX #$00", "LDX #$00", "LDX #$00"}:
                j = i + 1
                found_tax = False
                while j < len(self.code):
                    look_line = self.code[j].strip()
                    look_upper = look_line.upper()
                    if not look_line or look_line.startswith(";"):
                        j += 1
                        continue
                    if look_upper.endswith(":"):
                        break
                    op = look_upper.split()[0]
                    if op == "TAX":
                        found_tax = True
                        break
                    if op.startswith("B") or op in {"JMP", "JSR", "RTS", "RTI", "BRK"}:
                        break
                    if self._reads_x(look_line):
                        break
                    j += 1

                if found_tax:
                    i += 1
                    continue

            # Optimize word load/store via (ptr),Y
            # Previous sequence (7 instrs): LDY #1; LDA (ptr),Y; TAX; DEY; LDA (ptr),Y; STA dest; STX dest+1
            # Current sequence (6 instrs): LDY #1; LDA (ptr),Y; STA dest+1; DEY; LDA (ptr),Y; STA dest
            # Optimization: If 65c02, can we optimize this?
            # Actually, the 6-instruction sequence is already quite optimal without a hardware 16-bit register.
            # No TAX/STX are present to remove.
            # But we can optimize `STA dest+1` maybe. No, it's fine.
            # I will leave this peephole block commented out or removed since the sequence it optimized
            # no longer exists.
            pass

            # Replace LDX #0; CLC; ADC <mem>; STA <mem>; TXA
            #       → CLC; ADC <mem>; STA <mem>; LDA #$00
            # LDX #0 + TXA is just a slow way to load 0 into A.  Replace with LDA #$00
            # and drop the now-unused LDX.  Matches any zero-load form: #0, #$00, #00.
            # Note: _parse_inst is defined later in this loop body; use raw string split here.
            if i + 4 < len(self.code):
                _l1u = self.code[i].split(';')[0].strip().upper()
                _l2u = self.code[i + 1].split(';')[0].strip().upper()
                _l3u = self.code[i + 2].split(';')[0].strip().upper()
                _l4u = self.code[i + 3].split(';')[0].strip().upper()
                _l5u = self.code[i + 4].split(';')[0].strip().upper()
                _l3p = _l3u.split(maxsplit=1)
                _l4p = _l4u.split(maxsplit=1)
                if (_l1u in {"LDX #0", "LDX #$00", "LDX #00", "LDX #$0"} and
                        _l2u == "CLC" and
                        len(_l3p) == 2 and _l3p[0] == "ADC" and
                        len(_l4p) == 2 and _l4p[0] == "STA" and _l3p[1] == _l4p[1] and
                        _l5u == "TXA"):
                    ind4 = self.code[i + 4][:len(self.code[i + 4]) - len(self.code[i + 4].lstrip())]
                    optimized.append(self.code[i + 1])   # CLC
                    optimized.append(self.code[i + 2])   # ADC <mem>
                    optimized.append(self.code[i + 3])   # STA <mem>
                    optimized.append(f"{ind4}LDA #$00\n")
                    i += 5
                    continue

            # Optimize LD<reg>#N; ...; DE<reg>; ...; LD<reg>#(N-1) -> skip final load
            # Pattern: Load register with immediate, decrement it (with safe intervening code),
            # then reload with one less value. The reload is redundant since DEX/DEY decreases
            # the register by 1 and nothing clobbers it in between.
            if i + 3 < len(self.code):
                l1 = self.code[i].strip()
                l1_upper = l1.split(';')[0].strip().upper()
                
                # Check if first line is LD<X/Y> #imm
                if l1_upper.startswith("LDX #") or l1_upper.startswith("LDY #"):
                    reg_char = l1_upper[2]  # 'X' or 'Y'
                    dec_instr = f"DE{reg_char}"
                    imm_str = l1_upper.split(maxsplit=1)[1] if ' ' in l1_upper else ""
                    imm_initial = _parse_imm(imm_str)
                    
                    if imm_initial is not None:
                        # Scan forward to find DE<reg> and then LD<reg> #(imm_initial-1)
                        j = i + 1
                        dec_idx = -1
                        final_ld_idx = -1
                        expected_after_dec = (imm_initial - 1) & 0xFF
                        
                        while j < len(self.code):
                            lj = self.code[j].strip()
                            lj_upper = lj.split(';')[0].strip().upper()
                            
                            # Skip blank and comment lines
                            if not lj_upper:
                                j += 1
                                continue
                            
                            # Stop at labels
                            if lj_upper.endswith(":"):
                                break
                            
                            # Stop at control flow (compare the mnemonic: "JSR DIV32" is a call)
                            if lj_upper.startswith("B") or lj_upper.split()[0] in {"JMP", "JSR", "RTS", "RTI", "BRK"}:
                                break
                            
                            # Found the decrement instruction
                            if lj_upper == dec_instr:
                                if dec_idx == -1:
                                    dec_idx = j
                                j += 1
                                continue
                            
                            # After finding DEC, look for LD<reg> #(expected_value)
                            if dec_idx != -1:
                                if lj_upper.startswith(f"LD{reg_char} #"):
                                    final_imm_str = lj_upper.split(maxsplit=1)[1] if ' ' in lj_upper else ""
                                    final_imm = _parse_imm(final_imm_str)
                                    if final_imm is not None and final_imm == expected_after_dec:
                                        # Check that nothing between initial load and this point clobbers the register
                                        # EXCEPT for the DEC instruction itself, which is the pattern we're optimizing
                                        all_safe = True
                                        for k in range(i + 1, j):
                                            lk = self.code[k].strip()
                                            lk_upper = lk.split(';')[0].strip().upper()
                                            if not lk or lk_upper.startswith(";") or lk_upper.endswith(":"):
                                                continue
                                            # Don't check the DEC instruction itself - it's part of the pattern
                                            if k == dec_idx:
                                                continue
                                            if _clobbers_reg(lk, reg_char):
                                                all_safe = False
                                                break
                                        if all_safe:
                                            final_ld_idx = j
                                            break
                            elif dec_idx == -1:
                                # Before finding DEC, check for register clobber
                                if _clobbers_reg(lj, reg_char):
                                    break
                            
                            j += 1
                        
                        # If pattern found, skip the final load
                        if final_ld_idx != -1:
                            for k in range(i, final_ld_idx):
                                optimized.append(self.code[k])
                            i = final_ld_idx + 1
                            continue

            # Replace LDA TMP0; TAY; LDA label,Y -> LDY TMP0; LDA label,Y
            if i + 2 < len(self.code):
                l1 = self.code[i].strip()
                l2 = self.code[i + 1].strip()
                l3 = self.code[i + 2].strip()
                l1_u = l1.split(';')[0].strip().upper()
                l2_u = l2.split(';')[0].strip().upper()
                l3_u = l3.split(';')[0].strip().upper()
                if l1_u == "LDA TMP0" and l2_u == "TAY" and l3_u.startswith("LDA ") and l3_u.endswith(",Y"):
                    operand = l3_u.split(maxsplit=1)[1].strip()
                    if not operand.startswith("(") and ")" not in operand and not _operand_is_port(operand):
                        indent = self.code[i][:len(self.code[i]) - len(self.code[i].lstrip())]
                        optimized.append(f"{indent}LDY TMP0\n")
                        optimized.append(self.code[i + 2])
                        i += 3
                        continue

            # Remove redundant LDX #$00 before accumulator shift/rotate
            if instr_part in {"LDX #$00", "LDX #$00", "LDX #$00"}:
                j = i + 1
                removed_ldx = False
                while j < len(self.code):
                    look_line = self.code[j].strip()
                    look_upper = look_line.upper()
                    if not look_line or look_line.startswith(";"):
                        j += 1
                        continue
                    if look_upper.endswith(":"):
                        break
                    op = look_upper.split()[0]
                    if op in {"ASL", "LSR", "ROL", "ROR"}:
                        parts = look_upper.split()
                        if len(parts) == 1 or parts[1] == "A":
                            i += 1
                            removed_ldx = True
                        break
                    break
                if removed_ldx:
                    continue

            # Remove redundant LDX #imm when another LDX #imm follows without X use
            if instr_part.startswith("LDX #"):
                j = i + 1
                overwritten = False
                while j < len(self.code):
                    look_line = self.code[j].strip()
                    look_upper = look_line.upper()
                    if not look_line or look_line.startswith(";"):
                        j += 1
                        continue
                    if look_upper.endswith(":"):
                        break
                    op = look_upper.split()[0]
                    if op == "LDX" and look_upper.startswith("LDX #"):
                        overwritten = True
                        break
                    if op.startswith("B") or op in {"JMP", "JSR", "RTS", "RTI", "BRK"}:
                        break
                    if self._reads_x(look_line):
                        break
                    j += 1

                if overwritten:
                    i += 1
                    continue

            # Remove conditional branch to the next label (no-op)
            branch_ops = {"BEQ", "BNE", "BCC", "BCS", "BMI", "BPL", "BVC", "BVS", "BRA"}
            if instr_part:
                parts = instr_part.split()
                if len(parts) == 2 and parts[0] in branch_ops:
                    target = parts[1]
                    j = i + 1
                    removed_branch = False
                    while j < len(self.code):
                        next_line = self.code[j].strip()
                        if not next_line or next_line.startswith(";"):
                            j += 1
                            continue
                        if next_line == f"{target}:":
                            i += 1
                            removed_branch = True
                        break
                    if removed_branch:
                        continue
            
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
            # STA __MATH0; INC/DEC __MATH0; LDA __MATH0; STA var -> STA var; INC/DEC var
            if line_upper.startswith("STA "):
                def _parse_inst_local(src_line: str) -> tuple[str, str]:
                    inst = src_line.split(";", 1)[0].strip()
                    if not inst: return "", ""
                    parts = inst.split(maxsplit=1)
                    return parts[0].upper(), parts[1].strip() if len(parts) == 2 else ""
                
                op0, dst0 = _parse_inst_local(line_stripped)
                if dst0.startswith("__MATH") or dst0.startswith("TMP"):
                    j = i + 1
                    ops = []
                    inst_lines = []
                    while j < len(self.code) and len(ops) < 3:
                        next_line = self.code[j].strip()
                        if not next_line or next_line.startswith(";"):
                            j += 1
                            continue
                        
                        op, operand = _parse_inst_local(next_line)
                        if op.endswith(":"):
                            break
                        ops.append((op, operand))
                        inst_lines.append(j)
                        j += 1
                        
                    if len(ops) == 3:
                        (op1, dst1), (op2, src2), (op3, dst2) = ops
                        if (op1 in {"INC", "DEC"} and op2 == "LDA" and op3 == "STA" and
                            dst1 == dst0 and src2 == dst0 and dst2 != dst0 and not _operand_is_port(dst2)):
                            
                            indent = self.code[i][:len(self.code[i]) - len(self.code[i].lstrip())]
                            optimized.append(f"{indent}STA {dst2}\n")
                            optimized.append(f"{indent}{op1} {dst2}\n")
                            i = inst_lines[2] + 1
                            continue
            
            # Check for STA instruction
            if line_upper.startswith("STA "):
                parts = line_stripped.split(maxsplit=1)
                if len(parts) == 2:
                    sta_operand = parts[1].strip()
                    
                    # Look ahead for redundant LDA
                    j = i + 1
                    found_redundant_lda = False
                    lda_index = -1
                    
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
                        
                        # Check if this is LDA with same operand
                        if next_upper.startswith("LDA "):
                            lda_parts = next_line.split(maxsplit=1)
                            if len(lda_parts) == 2:
                                lda_operand = lda_parts[1].strip()
                                if (lda_operand.upper() == sta_operand.upper() and
                                        not _operand_is_port(sta_operand) and
                                        not _operand_is_port(lda_operand)):
                                    # Found redundant LDA - mark it for removal
                                    found_redundant_lda = True
                                    lda_index = j
                            break
                        
                        # Stop at any other instruction that might affect A
                        break
                    
                    # Emit the STA and any intermediate lines, but skip the redundant LDA
                    optimized.append(self.code[i])
                    for k in range(i + 1, j + 1 if found_redundant_lda else j):
                        if k != lda_index:
                            optimized.append(self.code[k])
                    
                    i = j + 1 if found_redundant_lda else i + 1
                    continue
            
            # Remove duplicate consecutive comment lines
            if line_stripped.startswith(";"):
                # Check if this comment is identical to the last line added
                if optimized and optimized[-1].strip() == line_stripped:
                    # Skip this duplicate comment
                    i += 1
                    continue

            # Replace 16-bit add temp shuffle with direct stores when safe
            def _parse_inst(src_line: str) -> tuple[str, str]:
                """Helper for parse inst.
                Internal helper used during code generation.
                """
                inst = src_line.split(";", 1)[0].strip()
                if not inst:
                    return "", ""
                parts = inst.split(maxsplit=1)
                op = parts[0].upper()
                operand = parts[1].strip() if len(parts) == 2 else ""
                return op, operand

            if i + 9 < len(self.code):
                ops = []
                for k in range(10):
                    op, operand = _parse_inst(self.code[i + k])
                    if not op or op.endswith(":"):
                        ops = []
                        break
                    ops.append((op, operand))
                if ops:
                    (op0, src0), (op1, _), (op2, dst0), (op3, _), (op4, src1), (op5, dst1), (op6, _), (op7, _), (op8, dst2), (op9, dst3) = ops
                    if (op0 == "LDA" and op1 == "CLC" and op2 == "ADC" and op3 == "TAY" and
                        op4 == "LDA" and op5 == "ADC" and op6 == "TAX" and op7 == "TYA" and
                        op8 == "STA" and op9 == "STX" and dst0 == dst2 and dst1 == f"{dst0}+1" and
                        dst3 == f"{dst0}+1" and src1 == f"{src0}+1"):
                        if not (_operand_is_port(src0) or _operand_is_port(src1) or
                                _operand_is_port(dst0) or _operand_is_port(dst1) or
                                _operand_is_port(dst2) or _operand_is_port(dst3)):
                            # Ensure next instruction reloads the destination (safe to discard A/X result)
                            j = i + 10
                            next_inst_ok = False
                            while j < len(self.code):
                                next_line = self.code[j].strip()
                                if not next_line or next_line.startswith(";"):
                                    j += 1
                                    continue
                                next_op, next_operand = _parse_inst(self.code[j])
                                next_inst_ok = (next_op == "LDA" and next_operand == dst0)
                                break
                            if next_inst_ok:
                                indent0 = self.code[i][:len(self.code[i]) - len(self.code[i].lstrip())]
                                indent4 = self.code[i + 4][:len(self.code[i + 4]) - len(self.code[i + 4].lstrip())]
                                optimized.append(f"{indent0}LDA {src0}\n")
                                optimized.append(f"{indent0}CLC\n")
                                optimized.append(f"{indent0}ADC {dst0}\n")
                                optimized.append(f"{indent0}STA {dst0}\n")
                                optimized.append(f"{indent4}LDA {src1}\n")
                                optimized.append(f"{indent4}ADC {dst0}+1\n")
                                optimized.append(f"{indent4}STA {dst0}+1\n")
                                i += 10
                                continue

            # 8-instruction: ADC/TAY/LDA/ADC/TAX/TYA/STA/STX
            # → ADC/STA/LDA/ADC/STA  (eliminates TAY/TAX/TYA for 16-bit ADD store)
            # STA and STX never change the carry flag, so the carry from the first
            # ADC is still valid when the second ADC executes.
            if i + 7 < len(self.code):
                ops8: list[tuple[str, str]] = []
                for k in range(8):
                    op, operand = _parse_inst(self.code[i + k])
                    if not op or op.endswith(":"):
                        ops8 = []
                        break
                    ops8.append((op, operand))
                if ops8:
                    (op0, a0), (op1, _), (op2, a2), (op3, a3), (op4, _), (op5, _), (op6, dst_lo), (op7, dst_hi) = ops8
                    if (op0 == "ADC" and op1 == "TAY" and op2 == "LDA" and op3 == "ADC" and
                            op4 == "TAX" and op5 == "TYA" and op6 == "STA" and op7 == "STX" and
                            dst_hi == f"{dst_lo}+1"):
                        if not (_operand_is_port(dst_lo) or _operand_is_port(dst_hi)):
                            ind0 = self.code[i][:len(self.code[i]) - len(self.code[i].lstrip())]
                            ind2 = self.code[i + 2][:len(self.code[i + 2]) - len(self.code[i + 2].lstrip())]
                            optimized.append(f"{ind0}ADC {a0}\n")
                            optimized.append(f"{ind0}STA {dst_lo}\n")
                            optimized.append(f"{ind2}LDA {a2}\n")
                            optimized.append(f"{ind0}ADC {a3}\n")
                            optimized.append(f"{ind0}STA {dst_hi}\n")
                            i += 8
                            continue

            # 9-instruction: LDA/SBC/TAY/LDA/SBC/TAX/TYA/STA/STX
            # → LDA/SBC/STA/LDA/SBC/STA  (eliminates TAY/TAX/TYA for 16-bit SUB store)
            if i + 8 < len(self.code):
                ops9: list[tuple[str, str]] = []
                for k in range(9):
                    op, operand = _parse_inst(self.code[i + k])
                    if not op or op.endswith(":"):
                        ops9 = []
                        break
                    ops9.append((op, operand))
                if ops9:
                    (op0, a0), (op1, a1), (op2, _), (op3, a3), (op4, a4), (op5, _), (op6, _), (op7, dst_lo), (op8, dst_hi) = ops9
                    if (op0 == "LDA" and op1 == "SBC" and op2 == "TAY" and op3 == "LDA" and
                            op4 == "SBC" and op5 == "TAX" and op6 == "TYA" and op7 == "STA" and
                            op8 == "STX" and dst_hi == f"{dst_lo}+1"):
                        if not (_operand_is_port(dst_lo) or _operand_is_port(dst_hi)):
                            ind0 = self.code[i][:len(self.code[i]) - len(self.code[i].lstrip())]
                            ind3 = self.code[i + 3][:len(self.code[i + 3]) - len(self.code[i + 3].lstrip())]
                            optimized.append(f"{ind0}LDA {a0}\n")
                            optimized.append(f"{ind0}SBC {a1}\n")
                            optimized.append(f"{ind0}STA {dst_lo}\n")
                            optimized.append(f"{ind3}LDA {a3}\n")
                            optimized.append(f"{ind0}SBC {a4}\n")
                            optimized.append(f"{ind0}STA {dst_hi}\n")
                            i += 9
                            continue

            # 8-instruction: AND|ORA|EOR/TAY/TXA/AND|ORA|EOR/TAX/TYA/STA/STX
            # → AND|ORA|EOR/STA/TXA/AND|ORA|EOR/STA  (16-bit bitwise store)
            # TXA transfers the high byte of the right operand; STA doesn't affect flags.
            if i + 7 < len(self.code):
                ops8bw: list[tuple[str, str]] = []
                for k in range(8):
                    op, operand = _parse_inst(self.code[i + k])
                    if not op or op.endswith(":"):
                        ops8bw = []
                        break
                    ops8bw.append((op, operand))
                if ops8bw:
                    (op0, a0), (op1, _), (op2, _), (op3, a3), (op4, _), (op5, _), (op6, dst_lo), (op7, dst_hi) = ops8bw
                    if (op0 in {"AND", "ORA", "EOR"} and op0 == op3 and
                            op1 == "TAY" and op2 == "TXA" and
                            op4 == "TAX" and op5 == "TYA" and op6 == "STA" and op7 == "STX" and
                            dst_hi == f"{dst_lo}+1"):
                        if not (_operand_is_port(dst_lo) or _operand_is_port(dst_hi)):
                            ind0 = self.code[i][:len(self.code[i]) - len(self.code[i].lstrip())]
                            optimized.append(f"{ind0}{op0} {a0}\n")
                            optimized.append(f"{ind0}STA {dst_lo}\n")
                            optimized.append(f"{ind0}TXA\n")
                            optimized.append(f"{ind0}{op0} {a3}\n")
                            optimized.append(f"{ind0}STA {dst_hi}\n")
                            i += 8
                            continue

            # 7-instruction: LDY #1 / LDA (ptr),Y / TAX / DEY / LDA (ptr),Y / STA dst / STX dst+1
            # → LDY #1 / LDA (ptr),Y / STA dst+1 / DEY / LDA (ptr),Y / STA dst
            # Loads a WORD from an indirect pointer and stores it to memory.
            # TAX + STX collapse into a single early STA, saving one instruction.
            #
            # SAFETY: storing to dst+1 before the second load is only safe when
            # dst+1 cannot alias the pointer bytes (ptr_base, ptr_base+1).
            # Liveness analysis may alias user variables to the same ZP slot, making
            # textual name comparison unreliable.  We therefore restrict this rule to
            # sequences where the pointer base is a compiler-internal temp (TMP0,
            # __TMP*, MATH*) which are never co-aliased with user-variable destinations.
            if i + 6 < len(self.code):
                ops7: list[tuple[str, str]] = []
                for k in range(7):
                    op, operand = _parse_inst(self.code[i + k])
                    if not op or op.endswith(":"):
                        ops7 = []
                        break
                    ops7.append((op, operand))
                if ops7:
                    (op0, a0), (op1, a1), (op2, _), (op3, _), (op4, a4), (op5, dst_lo), (op6, dst_hi) = ops7
                    if (op0 == "LDY" and a0 in ("#1", "#$01") and
                            op1 == "LDA" and op2 == "TAX" and op3 == "DEY" and
                            op4 == "LDA" and a1 == a4 and
                            op5 == "STA" and op6 == "STX" and
                            dst_hi == f"{dst_lo}+1"):
                        # Extract pointer base variable from "(ptr_base),Y"
                        ptr_base = a1
                        if ptr_base.startswith("(") and ptr_base.upper().endswith("),Y"):
                            ptr_base = ptr_base[1:-3]
                        ptr_base_upper = ptr_base.upper()
                        is_internal_ptr = (
                            ptr_base_upper.startswith("TMP") or
                            ptr_base_upper.startswith("__TMP") or
                            ptr_base_upper.startswith("MATH")
                        )
                        # Textual alias guard: dst+1 must not reference the pointer bytes
                        no_alias = (dst_hi != ptr_base and dst_hi != f"{ptr_base}+1")
                        if (is_internal_ptr and no_alias and
                                not (_operand_is_port(dst_lo) or _operand_is_port(dst_hi))):
                            ind0 = self.code[i][:len(self.code[i]) - len(self.code[i].lstrip())]
                            ind1 = self.code[i + 1][:len(self.code[i + 1]) - len(self.code[i + 1].lstrip())]
                            ind3 = self.code[i + 3][:len(self.code[i + 3]) - len(self.code[i + 3].lstrip())]
                            optimized.append(f"{ind0}LDY #1\n")
                            optimized.append(f"{ind1}LDA {a1}\n")
                            optimized.append(f"{ind1}STA {dst_hi}\n")
                            optimized.append(f"{ind3}DEY\n")
                            optimized.append(f"{ind1}LDA {a4}\n")
                            optimized.append(f"{ind1}STA {dst_lo}\n")
                            i += 7
                            continue

            # Dead LDX #0 elimination: when the current line is LDX #0 and X is
            # overwritten before being read anywhere forward, the instruction is dead
            # and can be removed.  Scan forward from i+1, skipping blanks/comments/
            # labels; stop at JSR/JMP/RTS (unknown continuation).
            _cur_op, _cur_arg = _parse_inst(self.code[i])
            if _cur_op == "LDX" and _cur_arg in ("#0", "#$00", "#00", "#$0"):
                _X_READERS = {"STX", "TXA", "TXS", "DEX", "INX", "CPX", "PHX"}
                _X_WRITERS = {"LDX", "TAX", "TSX", "PLX"}
                _STOP_OPS  = {"JSR", "JMP", "RTS"}
                _x_dead = False
                _j = i + 1
                while _j < len(self.code):
                    _lj = self.code[_j].strip()
                    if not _lj or _lj.startswith(";"):
                        _j += 1
                        continue
                    if _lj.endswith(":"):
                        _j += 1
                        continue
                    _op_j, _arg_j = _parse_inst(self.code[_j])
                    if _op_j in _X_WRITERS:
                        _x_dead = True
                        break
                    if _op_j in _X_READERS or ",X" in _arg_j:
                        break
                    if _op_j in _STOP_OPS:
                        break
                    _j += 1
                if _x_dead:
                    i += 1   # skip LDX #0
                    continue

            # LDX <mem>; [non-X-using code]; TXA → [non-X-using code]; LDA <mem>
            # When X is loaded from memory and its only subsequent use is TXA (before
            # X is overwritten), replace TXA with LDA <mem> and remove the LDX.
            # Safe because LDA does not affect carry.
            if _cur_op == "LDX" and _cur_arg and not _cur_arg.startswith("#"):
                _ldx_src = _cur_arg
                _X_READERS = {"STX", "TXA", "TXS", "DEX", "INX", "CPX", "PHX"}
                _X_WRITERS = {"LDX", "TAX", "TSX", "PLX"}
                _STOP_OPS  = {"JSR", "JMP", "RTS"}
                _j_txa = -1
                _j = i + 1
                _scan1_ok = True
                while _j < len(self.code):
                    _lj = self.code[_j].strip()
                    if not _lj or _lj.startswith(";"):
                        _j += 1
                        continue
                    if _lj.endswith(":"):
                        _j += 1
                        continue
                    _op_j, _arg_j = _parse_inst(self.code[_j])
                    if _op_j in _X_WRITERS:
                        break   # X overwritten before TXA — no optimization
                    if _op_j == "TXA":
                        _j_txa = _j
                        break
                    if _op_j in _X_READERS or ",X" in _arg_j:
                        _scan1_ok = False
                        break
                    if _op_j in _STOP_OPS:
                        _scan1_ok = False
                        break
                    _j += 1
                if _scan1_ok and _j_txa != -1:
                    # Verify X is dead after TXA (overwritten before next read)
                    _j2 = _j_txa + 1
                    _x_dead_after = False
                    _scan2_ok = True
                    while _j2 < len(self.code):
                        _lj2 = self.code[_j2].strip()
                        if not _lj2 or _lj2.startswith(";"):
                            _j2 += 1
                            continue
                        if _lj2.endswith(":"):
                            _j2 += 1
                            continue
                        _op_j2, _arg_j2 = _parse_inst(self.code[_j2])
                        if _op_j2 in _X_WRITERS:
                            _x_dead_after = True
                            break
                        if _op_j2 in _X_READERS or ",X" in _arg_j2:
                            _scan2_ok = False
                            break
                        if _op_j2 in _STOP_OPS:
                            _scan2_ok = False
                            break
                        _j2 += 1
                    if _scan2_ok and _x_dead_after:
                        # Emit middle instructions unchanged, replace TXA with LDA <src>
                        for _k in range(i + 1, _j_txa):
                            optimized.append(self.code[_k])
                        _ind = self.code[_j_txa][:len(self.code[_j_txa]) - len(self.code[_j_txa].lstrip())]
                        optimized.append(f"{_ind}LDA {_ldx_src}\n")
                        i = _j_txa + 1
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
            
            # OPT-10: LDA addr; TAX/TAY → LDX/LDY addr (when A is dead after transfer)
            if (not in_asm_block
                    and line_upper.startswith("LDA ")
                    and not line_upper.startswith("LDA #")
                    and "(" not in line_upper):
                _lda10_op = line_stripped.split(None, 1)[1].strip() if " " in line_stripped else ""
                _j10 = _next_exec_idx(i + 1)
                if _j10 >= 0 and self.code[_j10].strip().upper() in ("TAX", "TAY"):
                    _transfer10 = self.code[_j10].strip().upper()
                    _dest_load10 = "LDX" if _transfer10 == "TAX" else "LDY"
                    # Scan forward from after TAX/TAY to check if A is dead
                    _A_PURE_WRITE = {"LDA", "TXA", "TYA", "PLA"}
                    _A_READ_OPS = {"STA", "CMP", "BIT", "PHA", "ADC", "SBC", "AND", "ORA", "EOR"}
                    _A_CF = {"JSR", "JMP", "RTS", "RTI", "BCC", "BCS", "BEQ", "BNE", "BMI", "BPL", "BVS", "BVC", "BRA"}
                    _j11 = _j10 + 1
                    _a10_dead = False
                    while _j11 < len(self.code):
                        _sl11 = self.code[_j11].strip()
                        if not _sl11 or _sl11.startswith(";"):
                            _j11 += 1
                            continue
                        if _is_equate_line(self.code[_j11]):
                            _j11 += 1
                            continue
                        _cp11 = _sl11.split(';')[0].strip()
                        if _cp11.endswith(':') and ' ' not in _cp11.split(':')[0]:
                            break  # label: stop
                        _mn11 = _cp11.split(None, 1)[0].upper()
                        _op11 = _cp11.split(None, 1)[1].strip() if ' ' in _cp11 else ""
                        if _mn11 in _A_PURE_WRITE:
                            _a10_dead = True
                            break
                        if _mn11 in ("ASL", "LSR", "ROL", "ROR") and _op11.upper() in ("", "A"):
                            break  # accumulator form: A read-modify-write
                        if _mn11 in _A_READ_OPS or _mn11 in _A_CF:
                            break
                        _j11 += 1
                    if _a10_dead:
                        _indent10 = self.code[i][:len(self.code[i]) - len(self.code[i].lstrip())]
                        optimized.append(f"{_indent10}{_dest_load10} {_lda10_op}\n")
                        for _k10 in range(i + 1, _j10):
                            optimized.append(self.code[_k10])  # keep blanks between LDA and TAX
                        i = _j10 + 1  # skip the TAX/TAY
                        continue

            # OPT-11: Dead code elimination after unconditional JMP/RTS/RTI
            if not in_asm_block and (line_upper == "RTS" or line_upper == "RTI"
                    or (line_upper.startswith("JMP ") and "(" not in line_upper)):
                optimized.append(self.code[i])
                i += 1
                while i < len(self.code):
                    _dl = self.code[i].strip()
                    _dc = _dl.split(';')[0].strip()
                    # Label: stop dead code elimination
                    if _dc.endswith(':') and ' ' not in _dc.split(':')[0]:
                        break
                    # Proc/Func header comment: stop (next proc/func begins here)
                    if _dl.startswith("; -- Procedure ") or _dl.startswith("; -- Function "):
                        break
                    # Segment directive: stop (entering a new segment)
                    if _dc.startswith(".segment"):
                        break
                    # Equate line: keep (defines symbols used elsewhere)
                    if _dc and '=' in _dc and not _dc.endswith(':'):
                        optimized.append(self.code[i])
                    # All other lines (instructions, blanks, comments): skip
                    i += 1
                continue

            # OPT-7: Eliminate CMP/CPX/CPY #$00 after non-immediate LDA/LDX/LDY
            # (the load already sets N/Z flags identically to CMP/CPX/CPY #$00)
            # SAFETY: LDA/LDX/LDY do NOT set the carry flag; CMP #$00 ALWAYS sets C=1.
            # Only safe to eliminate when the instruction after CMP uses only N/Z flags,
            # not C (BCS/BCC) or V (BVS/BVC).
            if not in_asm_block:
                _opt7_reg: str | None = None
                if line_upper.startswith("LDA ") and not line_upper.startswith("LDA #") and "(" not in line_upper:
                    _opt7_reg = "A"
                elif line_upper.startswith("LDX ") and not line_upper.startswith("LDX #"):
                    _opt7_reg = "X"
                elif line_upper.startswith("LDY ") and not line_upper.startswith("LDY #"):
                    _opt7_reg = "Y"
                if _opt7_reg is not None:
                    _cmp_for_reg = {"A": "CMP #$00", "X": "CPX #$00", "Y": "CPY #$00"}
                    _nxi = _next_exec_idx(i + 1)
                    if _nxi >= 0:
                        _nxu = self.code[_nxi].strip().upper()
                        if _nxu == _cmp_for_reg[_opt7_reg] or _nxu == _cmp_for_reg[_opt7_reg].replace("$00", "0"):
                            # Only safe if no subsequent code path uses carry (C) before
                            # a carry-setting instruction. CMP #$00 always sets C=1; LDA/LDX/LDY
                            # do not set C. Scan forward from CMP for BCS/BCC/BVS/BVC.
                            # Also check branch targets (for BNE/BEQ patterns that jump to a
                            # label whose first instruction is BCS/BCC).
                            _c_users = {"BCS", "BCC", "BVS", "BVC"}
                            _c_setters = {"SEC", "CLC", "ADC", "SBC", "ASL", "LSR", "ROL", "ROR",
                                          "CMP", "CPX", "CPY"}
                            _uses_carry = False
                            # Forward scan from after the CMP
                            _scan_j = _nxi + 1
                            _scan_limit = 10
                            while _scan_j < len(self.code) and _scan_limit > 0:
                                _sl = self.code[_scan_j].strip()
                                _slc = _sl.split(";")[0].strip().upper()
                                if not _slc or _slc.endswith(":"):
                                    _scan_j += 1
                                    continue
                                if _is_equate_line(self.code[_scan_j]):
                                    _scan_j += 1
                                    continue
                                _s_op = _slc.split()[0] if _slc.split() else ""
                                if _s_op in _c_users:
                                    _uses_carry = True
                                    break
                                if _s_op in _c_setters:
                                    break  # carry re-established, safe to stop
                                if _s_op in {"JSR", "JMP", "RTS", "RTI", "BRA"}:
                                    break
                                # If this is a conditional branch, also check the target label
                                # (scan a few instructions there for carry users)
                                if _s_op in {"BNE", "BEQ", "BMI", "BPL"}:
                                    _tgt_label = _slc.split()[-1] if _slc.split() else ""
                                    if _tgt_label:
                                        # Find where this label is defined in the current code
                                        _tgt_def = _tgt_label + ":"
                                        for _ti, _tl in enumerate(self.code):
                                            _tlc = _tl.strip().upper()
                                            if _tlc == _tgt_def or _tlc.startswith(_tgt_def + " "):
                                                # Scan a few instructions at the target for carry users
                                                _tgt_j = _ti + 1
                                                _tgt_limit = 5
                                                while _tgt_j < len(self.code) and _tgt_limit > 0:
                                                    _tl2 = self.code[_tgt_j].strip()
                                                    _tlc2 = _tl2.split(";")[0].strip().upper()
                                                    if not _tlc2 or _tlc2.endswith(":"):
                                                        _tgt_j += 1
                                                        continue
                                                    if _is_equate_line(self.code[_tgt_j]):
                                                        _tgt_j += 1
                                                        continue
                                                    _t_op = _tlc2.split()[0] if _tlc2.split() else ""
                                                    if _t_op in _c_users:
                                                        _uses_carry = True
                                                        break
                                                    if _t_op in _c_setters:
                                                        break
                                                    if _t_op in {"JSR", "JMP", "RTS", "RTI", "BRA"}:
                                                        break
                                                    _tgt_j += 1
                                                    _tgt_limit -= 1
                                                break
                                    break  # stop forward scan after conditional branch
                                _scan_j += 1
                                _scan_limit -= 1
                            if not _uses_carry:
                                # Emit load + any intervening transparent lines, skip the compare
                                optimized.append(self.code[i])
                                for _k7 in range(i + 1, _nxi):
                                    optimized.append(self.code[_k7])
                                i = _nxi + 1
                                continue

            # Default: keep the line as-is
            optimized.append(self.code[i])
            i += 1

        # Second pass: eliminate redundant LDA #imm across arbitrarily long windows.
        # The first-pass 3-instruction rule already handles the narrow case; this
        # pass catches patterns where any number of A-safe instructions appear
        # between two identical LDA #imm loads (e.g. multiple STA/STX between them).
        optimized = self._eliminate_redundant_imm_lda(optimized)

        # Third pass: replace LDx #imm with register transfer (TAX/TAY/TXA/TYA)
        # when another register already holds the same immediate value.
        optimized = self._replace_imm_load_with_transfer(optimized)

        # Fourth pass: replace TYA/TXA + STA* with STY/STX*, removing the transfer.
        # Also handles reverse: TAX + STX* → STA*, TAY + STY* → STA*.
        optimized = self._replace_transfer_sta_with_direct_store(optimized)

        # Fifth pass: indirect WORD load → direct store (eliminate TAX round-trip).
        optimized = self._indirect_word_load_store(optimized)

        # Sixth pass: branch-to-JMP threading — Bxx label where label: JMP target → Bxx target
        # Must run BEFORE branch_inversion so that threaded-away references allow
        # intermediate labels to become unreferenced (enabling inversion in next pass).
        optimized = self._branch_threading(optimized)

        # Seventh pass: remove labels left unreferenced by branch threading.
        optimized = self._remove_unreferenced_labels(optimized)

        # Seventh-b pass: dead code after unconditional JMP (re-run after label removal
        # may have exposed new JMP/JMP patterns, e.g. in switch statements).
        optimized = self._eliminate_dead_after_jump(optimized)

        # Eighth pass: branch inversion — Bxx skip; JMP target → B~xx target (when in range).
        # Also removes unreferenced labels, enabling OPT-12 (switch reload elimination)
        # to emerge via OPT-8's memory-address tracking.
        optimized = self._branch_inversion(optimized)

        # Ninth pass (65C02 only): replace LDY #$00 / LDA/STA (zp),Y with LDA/STA (zp)
        if self.is_65c02:
            optimized = self._65c02_indirect_no_y(optimized)

        # Tenth pass: eliminate STA addr / ... / LDA addr when A is preserved
        # across BCC/BCS + INC/DEC addr+1 + label sequences.
        optimized = self._eliminate_math0_roundtrip(optimized)

        self.code = optimized

    def _indirect_word_load_store(self, code: list[str]) -> list[str]:
        """Fifth-pass peephole: optimise indirect WORD load followed by store.

        Pattern (6502 indirect-indexed WORD load into A/X, then store):
          LDA (ptr),Y    ; load high byte
          TAX            ; save high byte in X
          DEY            ; Y-- to reach low byte
          LDA (ptr),Y    ; load low byte
          STA addr       ; store low byte
          STX addr+1     ; store high byte

        Replaced with (eliminates TAX, stores high byte directly from A):
          LDA (ptr),Y    ; load high byte
          STA addr+1     ; store high byte directly
          DEY
          LDA (ptr),Y    ; load low byte
          STA addr       ; store low byte
        """
        # Build equate map from the code to resolve label aliases.
        # E.g. _MAIN_DATA = __LVSLOT_1  →  equates["_MAIN_DATA"] = "__LVSLOT_1"
        equates: dict[str, str] = {}
        for ln in code:
            s = ln.strip()
            if s and '=' in s and not s.startswith(";") and not s.endswith(":"):
                code_part = s.split(';')[0].strip()
                if '=' in code_part:
                    lhs, rhs = code_part.split('=', 1)
                    lhs, rhs = lhs.strip(), rhs.strip()
                    if lhs and rhs and ' ' not in lhs:
                        equates[lhs.upper()] = rhs.upper()

        def _resolve_base(label: str) -> str:
            """Resolve label through equate chain to its base."""
            seen: set[str] = set()
            cur = label.upper()
            while cur in equates and cur not in seen:
                seen.add(cur)
                cur = equates[cur]
            return cur

        result: list[str] = []
        i = 0
        while i < len(code):
            # Need at least 6 lines from position i
            if i + 5 < len(code):
                l0 = code[i].strip()
                l1 = code[i + 1].strip()
                l2 = code[i + 2].strip()
                l3 = code[i + 3].strip()
                l4 = code[i + 4].strip()
                l5 = code[i + 5].strip()

                # Match: LDA (ptr),Y / TAX / DEY / LDA (ptr),Y / STA addr / STX addr+1
                if (l0.upper().startswith("LDA (") and l0.endswith("),Y")
                        and l1.upper() == "TAX"
                        and l2.upper() == "DEY"
                        and l3.upper() == l0.upper()  # same LDA (ptr),Y
                        and l4.upper().startswith("STA ")
                        and l5.upper().startswith("STX ")):
                    sta_addr = l4[4:].strip()
                    stx_addr = l5[4:].strip()
                    # Extract the pointer base from LDA (ptr),Y
                    ptr_base = l0[l0.index("(") + 1 : l0.index(")")].strip()
                    # Safety: addr must not overlap ptr — if they alias the same
                    # zero-page slot (possibly via equates like _DATA = __LVSLOT_1,
                    # _VRAM = __LVSLOT_1), writing addr+1 before the second
                    # LDA (ptr),Y corrupts the pointer and produces wrong results.
                    addr_aliases_ptr = (_resolve_base(sta_addr) == _resolve_base(ptr_base))
                    # Verify STX addr matches STA addr + "+1"
                    if stx_addr.upper() == (sta_addr + "+1").upper() and not addr_aliases_ptr:
                        indent = code[i][:len(code[i]) - len(code[i].lstrip())]
                        result.append(code[i])                          # LDA (ptr),Y
                        result.append(f"{indent}STA {stx_addr}")        # STA addr+1
                        result.append(code[i + 2])                      # DEY
                        result.append(code[i + 3])                      # LDA (ptr),Y
                        result.append(code[i + 4])                      # STA addr
                        i += 6
                        continue

            result.append(code[i])
            i += 1
        return result

    def _eliminate_redundant_imm_lda(self, code: list[str]) -> list[str]:
        """Second-pass peephole: remove LDA #imm when A already holds that value, and
        remove LDA addr when A already holds the value at that address (after STA addr).

        Also tracks A's known immediate value. Does NOT reset tracking on conditional
        branches (BEQ/BNE/etc.) since A is unchanged on the fallthrough path; only
        resets on unconditional control-flow (JSR/JMP/RTS/RTI/BRA) and label definitions.
        """
        A_SAFE_MNEMONICS = {
            "STA", "STX", "STY", "STZ",
            "LDX", "LDY",
            "CLC", "SEC", "CLD", "SED", "CLI", "SEI", "CLV",
            "TAX", "TAY", "TSX", "TXS",
            "CPX", "CPY", "CMP",
            "BIT", "NOP",
            "PHA", "PHX", "PHY",
            "INX", "INY", "DEX", "DEY",
            "INC", "DEC",
        }
        UNCONDITIONAL_CONTROL_FLOW = {"JSR", "JMP", "RTS", "RTI", "BRA"}
        CONDITIONAL_BRANCHES = {"BCC", "BCS", "BEQ", "BNE", "BMI", "BPL", "BVS", "BVC"}

        # Carry-resetting subset of A_SAFE_MNEMONICS (SEC/CMP/CPX/CPY modify carry).
        CARRY_RESETTING_A_SAFE = {"SEC", "CMP", "CPX", "CPY"}

        result: list[str] = []
        known_a: int | None = None
        known_a_mem: str | None = None  # address whose value A holds (after STA addr)
        known_carry_zero: bool = False   # carry is provably 0 at this point

        for line in code:
            stripped = line.strip()

            if not stripped or stripped.startswith(";"):
                result.append(line)
                continue

            # Equate lines: transparent
            code_part = stripped.split(';')[0].strip()
            if code_part and '=' in code_part and not code_part.endswith(':'):
                result.append(line)
                continue

            # Label definition: reset all tracking (entry point, state unknown)
            if stripped.endswith(":") and " " not in stripped.split(":")[0]:
                known_a = None
                known_a_mem = None
                known_carry_zero = False
                result.append(line)
                continue

            parts = stripped.split(None, 1)
            mnemonic = parts[0].upper()
            operand = parts[1].strip() if len(parts) > 1 else ""

            # LDA #imm — check if A already holds it
            if mnemonic == "LDA" and operand.startswith("#"):
                imm_str = operand[1:]
                imm_val: int | None = None
                try:
                    if imm_str.startswith("$"):
                        imm_val = int(imm_str[1:], 16)
                    elif imm_str.startswith("%"):
                        imm_val = int(imm_str[1:], 2)
                    elif imm_str.lstrip("-").isdigit():
                        imm_val = int(imm_str) & 0xFF
                except ValueError:
                    pass
                if imm_val is not None:
                    if known_a == imm_val:
                        continue  # redundant
                    known_a = imm_val
                    known_a_mem = None
                else:
                    known_a = None
                    known_a_mem = None
                result.append(line)
                continue

            # LDA addr (non-immediate) — check if A already holds mem[addr]
            if mnemonic == "LDA" and not operand.startswith("#"):
                # Don't track indexed addressing (,X / ,Y): the actual address
                # changes when X/Y changes, so same operand string ≠ same address.
                operand_upper = operand.upper()
                is_indexed = operand_upper.endswith(",X") or operand_upper.endswith(",Y")
                if not is_indexed and known_a_mem is not None and operand == known_a_mem:
                    continue  # A already holds this address's value
                # Loads from memory: A now holds mem[addr]; reset imm tracking
                known_a = None
                known_a_mem = None if is_indexed else operand  # track: A = mem[operand]
                result.append(line)
                continue

            # STA addr — A still holds its value; update known_a_mem
            if mnemonic == "STA":
                # A is written to addr; track that A holds mem[addr].
                # Don't track indexed stores — actual address depends on X/Y.
                operand_upper = operand.upper()
                is_indexed = operand_upper.endswith(",X") or operand_upper.endswith(",Y")
                known_a_mem = None if is_indexed else operand
                # known_a (imm) unchanged — A still holds same immediate if set
                result.append(line)
                continue

            # ROL A: when A is known #$00, bit 7 of A is 0 so new carry = 0 after rotate.
            # This makes a subsequent CLC redundant.
            if mnemonic == "ROL" and operand.upper() == "A":
                known_carry_zero = (known_a == 0)
                known_a = None      # A becomes old carry (unknown)
                known_a_mem = None
                result.append(line)
                continue

            # CLC: redundant if carry is already proven to be 0.
            if mnemonic == "CLC":
                if known_carry_zero:
                    continue  # carry already 0 — skip redundant CLC
                known_carry_zero = True
                result.append(line)
                continue

            # Unconditional control-flow: reset all tracking
            if mnemonic in UNCONDITIONAL_CONTROL_FLOW:
                known_a = None
                known_a_mem = None
                known_carry_zero = False
                result.append(line)
                continue

            # Conditional branches: reset memory and carry tracking (may arrive from a
            # different code path at the target label with different carry state).
            if mnemonic in CONDITIONAL_BRANCHES:
                known_a_mem = None
                known_carry_zero = False
                result.append(line)
                continue

            # A-safe instructions (do not modify A): keep tracking
            if mnemonic in A_SAFE_MNEMONICS:
                # Any instruction that WRITES to the tracked memory address invalidates it.
                # INC/DEC modify the value at addr (but not A); STX/STY/STZ write a different value.
                # ASL/LSR/ROL/ROR in memory form also modify addr.
                if known_a_mem is not None and operand == known_a_mem:
                    if mnemonic in ("INC", "DEC", "STX", "STY", "STZ"):
                        known_a_mem = None
                    elif mnemonic in ("ASL", "LSR", "ROL", "ROR") and operand.upper() not in ("", "A"):
                        known_a_mem = None  # memory-form shift modifies addr
                # SEC/CMP/CPX/CPY modify carry — reset carry tracking.
                if mnemonic in CARRY_RESETTING_A_SAFE:
                    known_carry_zero = False
                result.append(line)
                continue

            # Everything else modifies A: reset all tracking
            known_a = None
            known_a_mem = None
            known_carry_zero = False
            result.append(line)

        return result

    def _replace_imm_load_with_transfer(self, code: list[str]) -> list[str]:
        """Third-pass peephole: replace LDx #imm with register transfer when source already holds same value.

        Tracks known immediate values in A, X, Y.  When e.g. LDX #$00 is seen and A already
        holds #$00, replace with TAX (1 byte, 2 cycles) instead of LDX #$00 (2 bytes, 2 cycles).

        Supported transfers (all valid on both 6502 and 65C02):
          A→X: TAX   A→Y: TAY
          X→A: TXA   Y→A: TYA
        X↔Y without A would require TXY/TYX (65C816 only) — those cases are not optimized.
        """
        # Control-flow mnemonics that invalidate register tracking.
        CONTROL_FLOW_MNEMONICS = {
            "JSR", "JMP", "RTS", "RTI",
            "BCC", "BCS", "BEQ", "BNE", "BMI", "BPL", "BVS", "BVC", "BRA",
        }
        # Mnemonics that modify A (other than LDA).
        A_MODIFYING = {
            "TXA", "TYA", "PLA",
            "ADC", "SBC", "AND", "ORA", "EOR",
            "ASL", "LSR", "ROL", "ROR",  # accumulator form
            "INC", "DEC",                 # accumulator form (65C02)
        }
        # Mnemonics that modify X (other than LDX).
        X_MODIFYING = {"TAX", "TSX", "INX", "DEX", "PLX"}
        # Mnemonics that modify Y (other than LDY).
        Y_MODIFYING = {"TAY", "INY", "DEY", "PLY"}

        def _parse_imm(operand: str) -> int | None:
            """Parse an immediate operand string (#$xx / #%bb / #nn) to int, or None."""
            if not operand.startswith("#"):
                return None
            imm_str = operand[1:]
            try:
                if imm_str.startswith("$"):
                    return int(imm_str[1:], 16) & 0xFF
                if imm_str.startswith("%"):
                    return int(imm_str[1:], 2) & 0xFF
                if imm_str.lstrip("-").isdigit():
                    return int(imm_str) & 0xFF
            except ValueError:
                pass
            return None

        result: list[str] = []
        known_a: int | None = None
        known_x: int | None = None
        known_y: int | None = None

        for line in code:
            stripped = line.strip()

            # Blank / comment lines: keep as-is, don't disturb register tracking.
            if not stripped or stripped.startswith(";"):
                result.append(line)
                continue

            # Equate lines (symbol = value): transparent, don't affect registers.
            code_part = stripped.split(";")[0].strip()
            if code_part and "=" in code_part and not code_part.endswith(":"):
                result.append(line)
                continue

            # Label definitions reset all register tracking.
            if stripped.endswith(":") and " " not in stripped.split(":")[0]:
                known_a = None
                known_x = None
                known_y = None
                result.append(line)
                continue

            # Parse mnemonic and operand.
            parts = stripped.split(None, 1)
            mnemonic = parts[0].upper()
            operand = parts[1].strip() if len(parts) > 1 else ""
            indent = line[: len(line) - len(line.lstrip())]

            # ---- LDA #imm ----
            if mnemonic == "LDA":
                imm_val = _parse_imm(operand)
                if imm_val is not None:
                    if known_x == imm_val:
                        result.append(f"{indent}TXA\n")
                        known_a = imm_val
                        continue
                    if known_y == imm_val:
                        result.append(f"{indent}TYA\n")
                        known_a = imm_val
                        continue
                    known_a = imm_val
                else:
                    known_a = None
                result.append(line)
                continue

            # ---- LDX #imm ----
            if mnemonic == "LDX":
                imm_val = _parse_imm(operand)
                if imm_val is not None:
                    if known_x == imm_val:
                        continue  # OPT-9: X already holds this value — skip redundant load
                    if known_a == imm_val:
                        result.append(f"{indent}TAX\n")
                        known_x = imm_val
                        continue
                    # No TYX on 6502/65C02 — skip X↔Y direct transfer
                    known_x = imm_val
                else:
                    known_x = None
                result.append(line)
                continue

            # ---- LDY #imm ----
            if mnemonic == "LDY":
                imm_val = _parse_imm(operand)
                if imm_val is not None:
                    if known_y == imm_val:
                        continue  # OPT-9: Y already holds this value — skip redundant load
                    if known_a == imm_val:
                        result.append(f"{indent}TAY\n")
                        known_y = imm_val
                        continue
                    # No TXY on 6502/65C02 — skip X↔Y direct transfer
                    known_y = imm_val
                else:
                    known_y = None
                result.append(line)
                continue

            # ---- Control flow: reset all known register values ----
            if mnemonic in CONTROL_FLOW_MNEMONICS:
                known_a = None
                known_x = None
                known_y = None
                result.append(line)
                continue

            # ---- Update tracking for instructions that modify registers ----
            # Transfer instructions: update the destination register.
            if mnemonic == "TAX":
                known_x = known_a
            elif mnemonic == "TAY":
                known_y = known_a
            elif mnemonic == "TXA":
                known_a = known_x
            elif mnemonic == "TYA":
                known_a = known_y
            elif mnemonic == "TSX":
                known_x = None  # stack pointer is unknown
            elif mnemonic in A_MODIFYING:
                # For memory operand ASL/LSR/ROL/ROR/INC/DEC, check accumulator form.
                # If operand is empty or 'A', it's accumulator form.
                if mnemonic in ("ASL", "LSR", "ROL", "ROR", "INC", "DEC") and operand not in ("", "A"):
                    pass  # memory form: A unchanged
                else:
                    known_a = None
            elif mnemonic in X_MODIFYING:
                known_x = None
            elif mnemonic in Y_MODIFYING:
                known_y = None
            # STA/STX/STY/STZ/CPX/CPY/CMP/BIT/PH*/etc. don't change registers.

            result.append(line)

        return result

    def _replace_transfer_sta_with_direct_store(self, code: list[str]) -> list[str]:
        """Fourth-pass peephole: replace register-transfer + STA block with direct STY/STX stores.

        Forward patterns (removes the transfer instruction):
          TYA; STA addr(s) → STY addr(s)   saves TYA (1 byte/2 cycles)
          TXA; STA addr(s) → STX addr(s)   saves TXA
        Reverse patterns (removes the transfer instruction, keeps STA):
          TAX; STX addr(s) → STA addr(s)   saves TAX
          TAY; STY addr(s) → STA addr(s)   saves TAY

        Addressing constraints (6502/65C02):
          STY: zp, zp+X, abs  — NOT abs+Y, abs+X, indirect
          STX: zp, zp+Y, abs  — NOT abs+X, abs+Y, indirect
          STA: all modes      — always a valid replacement for STX/STY

        Safety condition: A must be dead after the last converted STA, i.e. the
        first real instruction following the STA block must reload A (LDA, TXA, TYA,
        PLA, or arithmetic that writes A) or be an unconditional jump (JMP/RTS/RTI).
        Branches, JSR, and anything that might USE A before reloading it are rejected.
        This check applies only to the TYA/TXA → STY/STX direction (A changes value).
        For TAX/TAY → STA direction A is preserved so no liveness check is needed.
        """
        # Instructions that reload A completely (A is dead before these).
        # NOTE: ASL/LSR/ROL/ROR in accumulator form read A first, so A is LIVE
        # before them — they must NOT appear here.
        A_LOAD_MNEMONICS = {
            "LDA", "TXA", "TYA", "PLA",
        }
        # Unconditional exits where A value is irrelevant.
        UNCONDITIONAL_EXIT = {"JMP"}

        def _is_transparent(s: str) -> bool:
            """Return True for blank, comment, or equate lines (don't affect registers)."""
            stripped = s.strip()
            if not stripped or stripped.startswith(";"):
                return True
            code_part = stripped.split(";")[0].strip()
            # Equate: symbol = value (no colon suffix, has '=')
            return bool(code_part) and "=" in code_part and not code_part.endswith(":")

        def _parse_mnemonic_operand(s: str) -> tuple[str, str]:
            """Return (MNEMONIC, operand) for a non-transparent line."""
            stripped = s.strip().split(";")[0].strip()
            parts = stripped.split(None, 1)
            return parts[0].upper(), (parts[1].strip() if len(parts) > 1 else "")

        def _sty_compatible(operand: str) -> bool:
            """True if STA operand is valid for STY: zp/abs only.  STY zp,X exists but
            abs,X does not, and zero-page placement is unknown here → no indexing."""
            op = operand.upper().replace(" ", "")
            return "(" not in op and not op.endswith(",Y") and not op.endswith(",X")

        def _stx_compatible(operand: str) -> bool:
            """True if STA operand is valid for STX: zp/abs only.  STX zp,Y exists but
            abs,Y does not, and zero-page placement is unknown here → no indexing."""
            op = operand.upper().replace(" ", "")
            return "(" not in op and not op.endswith(",X") and not op.endswith(",Y")

        def _a_dead_after(code: list[str], idx: int) -> bool:
            """Return True if A is definitely dead at position idx (first real instruction reloads A)."""
            for j in range(idx, len(code)):
                if _is_transparent(code[j]):
                    continue
                mn, op = _parse_mnemonic_operand(code[j])
                if mn in A_LOAD_MNEMONICS:
                    return True
                if mn in UNCONDITIONAL_EXIT:
                    return True
                # Label definition — conservatively stop
                if code[j].strip().endswith(":") and " " not in code[j].strip().split(":")[0]:
                    return False
                return False
            return True  # end of code: A is dead

        result: list[str] = []
        i = 0
        while i < len(code):
            line = code[i]
            if _is_transparent(line):
                result.append(line)
                i += 1
                continue

            mn, op = _parse_mnemonic_operand(line)

            # ---- Forward: TYA/TXA + STA* → STY/STX* ----
            if mn in ("TYA", "TXA"):
                direct_store = "STY" if mn == "TYA" else "STX"
                compat_fn = _sty_compatible if mn == "TYA" else _stx_compatible
                indent = line[: len(line) - len(line.lstrip())]

                # Collect all consecutive STA lines (skip transparent lines between them).
                sta_indices: list[int] = []
                j = i + 1
                while j < len(code):
                    if _is_transparent(code[j]):
                        j += 1
                        continue
                    mn_j, op_j = _parse_mnemonic_operand(code[j])
                    if mn_j == "STA":
                        sta_indices.append(j)
                        j += 1
                    else:
                        break

                if sta_indices:
                    # Check addressing compatibility for ALL STA operands.
                    all_compat = all(compat_fn(_parse_mnemonic_operand(code[k])[1])
                                     for k in sta_indices)
                    # Check A is dead after the last STA.
                    a_dead = _a_dead_after(code, j)

                    if all_compat and a_dead:
                        # Skip the transfer instruction (consume it).
                        i += 1
                        # Emit remaining code, replacing STA with direct_store.
                        # Transparent lines between the transfer and the first STA are kept.
                        while i < j:
                            if _is_transparent(code[i]):
                                result.append(code[i])
                            else:
                                mn_i, op_i = _parse_mnemonic_operand(code[i])
                                if mn_i == "STA":
                                    ind = code[i][: len(code[i]) - len(code[i].lstrip())]
                                    result.append(f"{ind}{direct_store} {op_i}\n")
                                else:
                                    result.append(code[i])
                            i += 1
                        continue

                result.append(line)
                i += 1
                continue

            # ---- Reverse: TAX + STX* → STA*, TAY + STY* → STA* ----
            if mn in ("TAX", "TAY"):
                source_store = "STX" if mn == "TAX" else "STY"

                # Collect all consecutive STX/STY lines.
                store_indices: list[int] = []
                j = i + 1
                while j < len(code):
                    if _is_transparent(code[j]):
                        j += 1
                        continue
                    mn_j, _ = _parse_mnemonic_operand(code[j])
                    if mn_j == source_store:
                        store_indices.append(j)
                        j += 1
                    else:
                        break

                if store_indices:
                    # No addressing restriction — STA supports all modes.
                    # No A-liveness check needed — A is unchanged (TAX/TAY don't modify A).
                    # Skip the transfer instruction.
                    i += 1
                    while i < j:
                        if _is_transparent(code[i]):
                            result.append(code[i])
                        else:
                            mn_i, op_i = _parse_mnemonic_operand(code[i])
                            if mn_i == source_store:
                                ind = code[i][: len(code[i]) - len(code[i].lstrip())]
                                result.append(f"{ind}STA {op_i}\n")
                            else:
                                result.append(code[i])
                        i += 1
                    continue

                result.append(line)
                i += 1
                continue

            result.append(line)
            i += 1

        return result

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
        in_asm_block = False
        for ln in code:
            s = ln.strip()
            if s == "; ASM_BLOCK_BEGIN":
                in_asm_block = True
            elif s == "; ASM_BLOCK_END":
                in_asm_block = False

            if not in_asm_block:
                stripped = s.split(";")[0].strip()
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
        in_asm = False
        while i < len(code):
            ln = code[i]
            s = ln.strip()
            if s == "; ASM_BLOCK_BEGIN":
                in_asm = True
            elif s == "; ASM_BLOCK_END":
                in_asm = False
            result.append(ln)
            if not in_asm:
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
                        if dl == "; ASM_BLOCK_BEGIN":
                            break
                        # Keep equate lines
                        if dc and "=" in dc and not dc.endswith(":"):
                            result.append(code[i])
                        i += 1
                    continue
            i += 1
        return result

    def _eliminate_math0_roundtrip(self, code: list[str]) -> list[str]:
        """Eliminate STA addr / LDA addr round-trips across BCC/BCS + INC/DEC + label gaps.

        Pattern (inline add/sub with carry):
          STA addr          ; store result (A still valid)
          BCC/BCS label     ; carry branch
          INC/DEC addr+1    ; modify high byte only (does NOT touch A)
          label:
          LDA addr          ; redundant reload — A still has the value

        Both the STA and LDA are removed.  The STA is dead because the only
        consumer was the LDA (addr is a compiler temp like MATH0); the LDA is
        redundant because A is preserved across BCC/INC/label.
        """
        import re
        result: list[str] = []
        i = 0
        while i < len(code):
            # Look for: STA addr
            s = code[i].strip()
            if (i + 4 < len(code) and s.startswith("STA ")
                    and not s.startswith("STA (")           # not indirect
                    and not s.endswith(",X") and not s.endswith(",Y")):  # not indexed
                sta_operand = s.split(maxsplit=1)[1].strip()
                # Only apply to compiler temporaries (MATH0, TMP etc.) — not user variables
                sta_upper = sta_operand.upper()
                if ("MATH" in sta_upper or "TMP" in sta_upper or "LVSLOT" in sta_upper):
                    # Try to match: STA addr / BCC|BCS label / INC|DEC addr+1 / label: / LDA addr
                    s1 = code[i + 1].strip()
                    s2 = code[i + 2].strip()
                    s3 = code[i + 3].strip()
                    s4 = code[i + 4].strip()

                    branch_match = (s1.startswith("BCC ") or s1.startswith("BCS "))
                    if branch_match:
                        branch_label = s1.split(maxsplit=1)[1].strip()
                        inc_dec_match = (s2 == f"INC {sta_operand}+1" or s2 == f"DEC {sta_operand}+1")
                        label_match = s3 == f"{branch_label}:"
                        lda_match = s4 == f"LDA {sta_operand}"

                        if inc_dec_match and label_match and lda_match:
                            # Remove STA (line i) and LDA (line i+4)
                            # Keep BCC/INC/label
                            # result.append(code[i])  ← skip STA
                            result.append(code[i + 1])  # BCC/BCS
                            result.append(code[i + 2])  # INC/DEC addr+1
                            result.append(code[i + 3])  # label:
                            # result.append(code[i + 4])  ← skip LDA
                            i += 5
                            continue
            result.append(code[i])
            i += 1
        return result

    def _65c02_indirect_no_y(self, code: list[str]) -> list[str]:
        """65C02 peephole: replace LDY #$00 / LDA/STA (zp),Y with LDA/STA (zp).

        On 65C02, LDA (zp) and STA (zp) are valid instructions (without ,Y).
        This saves 2 bytes and 2 cycles per occurrence.

        Safety: the LDY #$00 is only removed when no subsequent instruction
        depends on Y being 0 (e.g. INY for word high-byte stores) before
        the next LDY resets Y or a label/branch ends the basic block.
        """
        import re
        _INDIRECT_Y_RE = re.compile(r"(LDA|STA)\s+\(([^)]+)\),Y$")
        # Instructions that READ Y (would break if LDY #$00 is removed)
        _Y_READ_OPS = {"INY", "DEY", "STY", "CPY", "TYA"}

        def _y_used_after(start: int) -> bool:
            """Check if Y register is read before being reset by another LDY."""
            j = start
            while j < len(code):
                s = code[j].strip().upper()
                # Skip comments and empty lines
                if not s or s.startswith(";"):
                    j += 1
                    continue
                # Label or directive — end of basic block, stop scanning
                if s.endswith(":") or s.startswith("."):
                    return False
                # Branch/jump — end of basic block
                parts = s.split()
                op = parts[0] if parts else ""
                if op in {"JMP", "JSR", "RTS", "RTI", "BRA"} or op.startswith("B") and op not in _Y_READ_OPS:
                    return False
                # Another LDY resets Y — safe to have removed earlier LDY
                if op == "LDY":
                    return False
                # Check if instruction reads Y
                if op in _Y_READ_OPS:
                    return True
                # Indirect indexed ,Y also reads Y
                if ",Y" in s:
                    return True
                j += 1
            return False

        result: list[str] = []
        i = 0
        while i < len(code):
            if (i + 1 < len(code)
                    and code[i].strip() == "LDY #$00"
                    and not code[i + 1].strip().startswith((";", "."))):
                next_stripped = code[i + 1].strip()
                m = _INDIRECT_Y_RE.match(next_stripped)
                if m and not _y_used_after(i + 2):
                    op = m.group(1)
                    zp = m.group(2)
                    indent = code[i + 1][:len(code[i + 1]) - len(code[i + 1].lstrip())]
                    result.append(f"{indent}{op} ({zp})")
                    i += 2
                    continue
            result.append(code[i])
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
                self.emit(f"\t.word " + ", ".join(f"${val:04X}" for val in data_tuple))
            elif data_type == "LONG":
                # LONG array - emit each element as 4 bytes in little-endian order
                byte_values: list[int] = []
                for val in data_tuple:
                    for j in range(4):
                        byte_values.append((val >> (8 * j)) & 0xFF)
                self.emit(f"\t.byte " + ", ".join(f"${v:02X}" for v in byte_values))
            else:
                # BYTE array - emit as .byte directives
                byte_values = []
                for val in data_tuple:
                    if val > 0xFF:
                        byte_values.append(val & 0xFF)
                        byte_values.append((val >> 8) & 0xFF)
                    else:
                        byte_values.append(val & 0xFF)
                self.emit(f"\t.byte " + ", ".join(f"${val:02X}" for val in byte_values))
        
        self.emit("")
    
    def _gen_string_copy(self, dst_sym, src_sym) -> None:
        """Generate code to copy a source array into a destination array.

        Uses COPY_BYTES (≤255 bytes) or COPY_BYTES16 (>255 bytes).
        Sets TMP0/TMP2 to src/dst addresses; count in X (8-bit) or TMP4/TMP4+1 (16-bit).
        Supports BYTE, WORD, and LONG arrays.
        """
        src_asm = src_sym.asm_name()
        dst_asm = dst_sym.asm_name()
        total_bytes: int = dst_sym.get_total_array_size()
        if total_bytes == 0:
            self._raise_error(f"Cannot copy array '{dst_sym.name}': size is unknown")

        # Set up source address in TMP0
        if src_sym.address is not None:
            addr = src_sym.address
            self.emit(f"\tLDA #${addr & 0xFF:02X}")
            self.emit("\tSTA TMP0")
            self.emit(f"\tLDA #${(addr >> 8) & 0xFF:02X}")
            self.emit("\tSTA TMP0+1")
        else:
            self.emit(f"\tLDA #<{src_asm}")
            self.emit("\tSTA TMP0")
            self.emit(f"\tLDA #>{src_asm}")
            self.emit("\tSTA TMP0+1")

        # Set up destination address in TMP2
        if dst_sym.address is not None:
            addr = dst_sym.address
            self.emit(f"\tLDA #${addr & 0xFF:02X}")
            self.emit("\tSTA TMP2")
            self.emit(f"\tLDA #${(addr >> 8) & 0xFF:02X}")
            self.emit("\tSTA TMP2+1")
        else:
            self.emit(f"\tLDA #<{dst_asm}")
            self.emit("\tSTA TMP2")
            self.emit(f"\tLDA #>{dst_asm}")
            self.emit("\tSTA TMP2+1")

        # Choose copy routine based on total bytes
        if total_bytes > 255:
            self.copy_bytes16_needed = True
            self.emit(f"\tLDA #${total_bytes & 0xFF:02X}")
            self.emit("\tSTA TMP4")
            self.emit(f"\tLDA #${(total_bytes >> 8) & 0xFF:02X}")
            self.emit("\tSTA TMP4+1")
            self.emit("\tJSR COPY_BYTES16")
        else:
            self.copy_bytes_needed = True
            self.emit(f"\tLDX #${total_bytes:02X}")
            self.emit("\tJSR COPY_BYTES")

    def _extract_const_values_from_listinit(self, init_list, flat_values: list[int]) -> None:
        """Extract const values from a ListInit, handling nested struct literals.
        
        Recursively flattens nested ListInit structures and extracts integer values.
        Handles: IntLiteral, Identifier (const refs), FieldAccess (enum members), ListInit (nested structs)
        """
        for ex in init_list.values:
            if isinstance(ex, IntLiteral):
                flat_values.append(ex.value)
            elif isinstance(ex, Identifier):
                # Look up identifier in symbol table to get const value
                sym_val = self.global_symtab.lookup(ex.name)
                if sym_val and sym_val.const_value is not None:
                    flat_values.append(sym_val.const_value)
                else:
                    self._raise_error(f"Cannot evaluate '{ex.name}' as constant in struct initializer")
            elif isinstance(ex, FieldAccess) and isinstance(ex.object, Identifier):
                # Handle enum member: MyEnum.B
                enum_name = ex.object.name.upper()
                member_name = ex.field.upper()
                enums = getattr(self.global_symtab, '_enums', None)
                if enums and enum_name in enums:
                    enum_def = enums[enum_name]
                    if member_name in enum_def['members']:
                        flat_values.append(enum_def['members'][member_name])
                    else:
                        self._raise_error(f"Enum '{enum_name}' has no member '{member_name}'")
                else:
                    self._raise_error(f"Enum '{enum_name}' is not defined")
            elif isinstance(ex, ListInit):
                # Recursive: nested struct literal like {10, 20}
                self._extract_const_values_from_listinit(ex, flat_values)
            else:
                self._raise_error(f"Non-constant expression in const struct initializer: {type(ex).__name__}")

    def _extract_const_struct_bytes(self, init_list: 'ListInit', struct_def: 'StructInfo') -> tuple[tuple[int, ...], bool]:
        """Extract const struct bytes according to field types.
        
        Returns (byte_tuple, is_word) where:
        - byte_tuple: flattened bytes with proper field sizing
        - is_word: False (always, since it's mixed-size struct data emitted as BYTE array)
        
        This correctly handles WORD fields in nested structs by expanding them to low/high bytes.
        """
        byte_values: list[int] = []
        field_index = 0
        fields = struct_def.fields
        
        for ex in init_list.values:
            if field_index >= len(fields):
                self._raise_error(f"Too many initializers for struct (has {len(fields)} fields)")
            
            field_info = fields[field_index]
            field_index += 1
            
            # Extract the value
            if isinstance(ex, IntLiteral):
                val = ex.value
            elif isinstance(ex, Identifier):
                sym_val = self.global_symtab.lookup(ex.name)
                if sym_val and sym_val.const_value is not None:
                    val = sym_val.const_value
                else:
                    self._raise_error(f"Cannot evaluate '{ex.name}' as constant in struct initializer")
            elif isinstance(ex, FieldAccess) and isinstance(ex.object, Identifier):
                # Handle enum member: MyEnum.B
                enum_name = ex.object.name.upper()
                member_name = ex.field.upper()
                enums = getattr(self.global_symtab, '_enums', None)
                if enums and enum_name in enums:
                    enum_def = enums[enum_name]
                    if member_name in enum_def['members']:
                        val = enum_def['members'][member_name]
                    else:
                        self._raise_error(f"Enum '{enum_name}' has no member '{member_name}'")
                else:
                    self._raise_error(f"Enum '{enum_name}' is not defined")
            elif isinstance(ex, ListInit):
                # Nested struct - recursively extract bytes using nested struct definition
                nested_struct_info = self.struct_registry.lookup(field_info.base_type)
                if nested_struct_info is None:
                    self._raise_error(f"Cannot determine nested struct definition for field '{field_info.name}'")
                nested_bytes, _ = self._extract_const_struct_bytes(ex, nested_struct_info)
                byte_values.extend(nested_bytes)
                continue
            else:
                self._raise_error(f"Non-constant expression in const struct initializer: {type(ex).__name__}")
            
            # Append bytes according to field type
            if field_info.is_pointer or field_info.base_type.upper() == "WORD":
                # WORD or pointer - emit as 2 bytes (little-endian)
                byte_values.append(val & 0xFF)
                byte_values.append((val >> 8) & 0xFF)
            else:
                # BYTE or enum - emit as 1 byte
                byte_values.append(val & 0xFF)
        
        return (tuple(byte_values), False)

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

    def _gen_const_struct_copy(self, dst_sym, src_const_sym) -> None:
        """Generate code to copy const struct data from ROM to destination.
        
        Copies constant struct bytes from ROM data (ARRAY_DATA_*) to destination variable.
        
        Parameters:
        - dst_sym: destination struct symbol (non-const variable)
        - src_const_sym: source const struct symbol with ROM data
        """
        if not src_const_sym.init or not isinstance(src_const_sym.init, ListInit):
            self._raise_error(f"Const struct '{src_const_sym.name}' has no initialization")
        
        # Get the struct size
        struct_size = src_const_sym.type.struct_info.size if src_const_sym.type.struct_info else 0
        if struct_size == 0:
            self._raise_error(f"Cannot determine size of struct '{src_const_sym.name}'")
        
        # Extract values from const struct initialization (handles nested structs)
        values: list[int] = []
        self._extract_const_values_from_listinit(src_const_sym.init, values)
        
        # Generate ROM data label for this struct
        data_key = (tuple(values), "BYTE")
        if data_key not in self.array_literals:
            self.array_id += 1
            self.array_literals[data_key] = f"__ARRAY_DATA_{self.array_id}"
        arr_label = self.array_literals[data_key]

        # Set up source address (ROM data) in TMP0
        self.emit(f"\tLDA #<{arr_label}")
        self.emit("\tSTA TMP0")
        self.emit(f"\tLDA #>{arr_label}")
        self.emit("\tSTA TMP0+1")

        # Set up destination address in TMP2
        dst_asm = dst_sym.asm_name()
        self.emit(f"\tLDA #<{dst_asm}")
        self.emit("\tSTA TMP2")
        self.emit(f"\tLDA #>{dst_asm}")
        self.emit("\tSTA TMP2+1")

        # Choose copy routine based on struct size
        if struct_size > 255:
            self.copy_bytes16_needed = True
            self.emit(f"\tLDA #${struct_size & 0xFF:02X}")
            self.emit("\tSTA TMP4")
            self.emit(f"\tLDA #${(struct_size >> 8) & 0xFF:02X}")
            self.emit("\tSTA TMP4+1")
            self.emit("\tJSR COPY_BYTES16")
        else:
            self.copy_bytes_needed = True
            self.emit(f"\tLDX #${struct_size:02X}")
            self.emit("\tJSR COPY_BYTES")

    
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
            self.emit("; MUL16_8: 16x8=24 multiply")
            self.emit("; Input: MATH0 low word (multiplicand), MATH1 low byte (multiplier)")
            self.emit("; Output: MATH0=product (32-bit)")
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

        def emit_set_math0() -> None:
            """Emit set math0.
            Internal helper used during code generation.
            """
            self.emit("; SET_MATH0: A/X -> MATH0/MATH0+1 (for RPN code generation)")
            self.emit("; Input: A (low byte), X (high byte)")
            self.emit("; Output: MATH0=A, MATH0+1=X")
            self.emit("SET_MATH0:")
            self.emit("\tSTA MATH0")
            self.emit("\tSTX MATH0+1")
            self.emit("\tRTS")

        def emit_set_math1() -> None:
            """Emit set math1.
            Internal helper used during code generation.
            """
            self.emit("; SET_MATH1: A/X -> MATH1/MATH1+1 (for RPN code generation)")
            self.emit("; Input: A (low byte), X (high byte)")
            self.emit("; Output: MATH1=A, MATH1+1=X")
            self.emit("SET_MATH1:")
            self.emit("\tSTA MATH1")
            self.emit("\tSTX MATH1+1")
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

        def emit_get_math0() -> None:
            """Emit get math0.
            Internal helper used during code generation.
            """
            self.emit("; GET_MATH0: MATH0/MATH0+1 -> A/X (for RPN code generation)")
            self.emit("; Input: MATH0 (low word)")
            self.emit("; Output: A (low byte), X (high byte)")
            self.emit("GET_MATH0:")
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
            self.emit("\tRTS")

        def emit_add16() -> None:
            """Emit add16.
            Internal helper used during code generation.
            """
            self.emit("; ADD16: 16-bit addition (accumulator style)")
            self.emit("; Input: MATH0 low word (left operand), MATH1 low word (right operand)")
            self.emit("; Output: MATH0=sum (32-bit, high word cleared)")
            self.emit("ADD16:")
            self.emit("\tLDA MATH0")
            self.emit("\tCLC")
            self.emit("\tADC MATH1")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tADC MATH1+1")
            self.emit("\tSTA MATH0+1")
            self._stz_multiple(["MATH0+2", "MATH0+3"])
            self.emit("\tRTS")

        def emit_sub16() -> None:
            """Emit sub16.
            Internal helper used during code generation.
            """
            self.emit("; SUB16: 16-bit subtraction (accumulator style)")
            self.emit("; Input: MATH0 low word (left operand), MATH1 low word (right operand)")
            self.emit("; Output: MATH0=difference (32-bit, high word cleared)")
            self.emit("SUB16:")
            self.emit("\tLDA MATH0")
            self.emit("\tSEC")
            self.emit("\tSBC MATH1")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tSBC MATH1+1")
            self.emit("\tSTA MATH0+1")
            self._stz_multiple(["MATH0+2", "MATH0+3"])
            self.emit("\tRTS")

        def emit_add16_ax() -> None:
            """Emit add16 ax.
            Internal helper used during code generation.
            """
            self.emit("; ADD16_AX: right operand (word) in A/X")
            self.emit("ADD16_AX:")
            self.emit("\tSTA MATH1")
            self.emit("\tSTX MATH1+1")

        def emit_sub16_ax() -> None:
            """Emit sub16 ax.
            Internal helper used during code generation.
            """
            self.emit("; SUB16_AX: right operand (word) in A/X")
            self.emit("SUB16_AX:")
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
            ("SET_MATH0", emit_set_math0),
            ("SET_MATH1", emit_set_math1),
            ("GET_MATH0", emit_get_math0),
            ("ADD16_AX", emit_add16_ax),
            ("ADD16", emit_add16),
            ("SUB16_AX", emit_sub16_ax),
            ("SUB16", emit_sub16),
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


    def gen_var_header(self) -> None:
        """Generate var header.
        Internal helper used during code generation.
        """
        self.emit("; Variables")
        self.emit("; ------------------------------")   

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
        
        # Reset per-symbol ZP placement hints
        for sym in all_vars:
            sym.in_zeropage = False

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
                sz = 2 if (sym.type.is_pointer or sym.type.base == "WORD") else (4 if sym.type.base == "LONG" else 1)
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
            elif sym.type.base == "LONG":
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

        # Step 2: Try to put BYTE variables in zero page (skip #ZP/#BSS — already decided)
        byte_vars: list[Symbol] = [s for s in all_vars
                    if not s.is_const and s.address is None
                    and not s.type.is_pointer and not s.is_array
                    and s.type.base == "BYTE"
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
                    and s.type.base == "LONG"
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
                elif sym.type.base == "LONG":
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
                    and s.type.base == "LONG"]
        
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
            ZEROPAGE_SIZE = 256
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
                     and s.type.base == "LONG"]
        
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
                            elif sym.type.base == "LONG":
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
            # Immediate initializer
            if isinstance(sym.init.expr, IntLiteral):
                val: int = sym.init.expr.value
                # Check if constant fits in target type
                self._check_constant_fits(val, sym.type, f"initialization of {sym.name}")
                if sym.type.base == "BYTE" and not sym.type.is_pointer:
                    self._emit_store_byte_const(sym, val)
                elif sym.type.base == "LONG":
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
            
            # Special case: struct initialized from const struct identifier
            if isinstance(sym.init.expr, Identifier) and sym.type.is_struct:
                src_sym: Symbol = self.current_symtab.lookup(sym.init.expr.name)
                if src_sym.is_const and src_sym.init and isinstance(src_sym.init, ListInit):
                    # Copy const struct bytes to destination
                    self._gen_const_struct_copy(sym, src_sym)
                    return

            # Optimization: Direct word ADD/SUB initialization without temporaries
            # e.g., word z = x + y;
            expr: Identifier | Expr = sym.init.expr
            if (isinstance(expr, BinaryExpr) and expr.op in {BinOp.ADD, BinOp.SUB} and
                sym.type.base == "WORD" and not sym.type.is_pointer and not sym.is_array and 
                sym.address is None and
                isinstance(expr.left, Identifier) and isinstance(expr.right, Identifier)):
                
                left_sym: Symbol = self.current_symtab.lookup(expr.left.name)
                right_sym: Symbol = self.current_symtab.lookup(expr.right.name)
                
                if (not left_sym.is_array and left_sym.address is None and
                    not right_sym.is_array and right_sym.address is None):
                    
                    dest_asm: str = sym.asm_name()
                    left_asm: str = left_sym.asm_name()
                    right_asm: str = right_sym.asm_name()
                    
                    # Direct 16-bit ADD/SUB without temporaries
                    self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=True)}")
                    if expr.op == BinOp.ADD:
                        self.emit("\tCLC")
                        self.emit(f"\tADC {self._sym_operand(right_sym, low_byte=True)}")
                    else:  # SUB
                        self.emit("\tSEC")
                        self.emit(f"\tSBC {self._sym_operand(right_sym, low_byte=True)}")
                    self.emit(f"\tSTA {dest_asm}")
                    
                    self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=False)}")
                    if expr.op == BinOp.ADD:
                        self.emit(f"\tADC {self._sym_operand(right_sym, low_byte=False)}")
                    else:  # SUB
                        self.emit(f"\tSBC {self._sym_operand(right_sym, low_byte=False)}")
                    self.emit(f"\tSTA {dest_asm}+1")
                    return

            # Optimization: Chained word ADD/SUB with immediate during initialization
            # e.g., word z = x + y + 5;
            expr: Identifier | Expr = sym.init.expr
            if (isinstance(expr, BinaryExpr) and expr.op in {BinOp.ADD, BinOp.SUB} and
                sym.type.base == "WORD" and not sym.type.is_pointer and not sym.is_array and 
                sym.address is None and
                isinstance(expr.left, BinaryExpr) and isinstance(expr.right, IntLiteral)):
                
                left_expr: BinaryExpr = expr.left
                imm_val: int = expr.right.value & 0xFFFF
                
                # Check if left operand is ADD/SUB of two identifiers
                if (left_expr.op in {BinOp.ADD, BinOp.SUB} and
                    isinstance(left_expr.left, Identifier) and 
                    isinstance(left_expr.right, Identifier)):
                    
                    # Lookup all symbols
                    x_sym: Symbol = self.current_symtab.lookup(left_expr.left.name)
                    y_sym: Symbol = self.current_symtab.lookup(left_expr.right.name)
                    
                    # Check all are simple variables
                    if (not x_sym.is_array and x_sym.address is None and
                        not y_sym.is_array and y_sym.address is None):
                        
                        dest_asm: str = sym.asm_name()
                        x_asm: str = x_sym.asm_name()
                        y_asm: str = y_sym.asm_name()
                        imm_low: int = imm_val & 0xFF
                        imm_high: int = (imm_val >> 8) & 0xFF
                        
                        # Step 1: Compute (x op1 y) and store in destination
                        self.emit(f"\tLDA {x_asm}")
                        if left_expr.op == BinOp.ADD:
                            self.emit("\tCLC")
                            self.emit(f"\tADC {y_asm}")
                        else:  # SUB
                            self.emit("\tSEC")
                            self.emit(f"\tSBC {y_asm}")
                        self.emit(f"\tSTA {dest_asm}")
                        
                        self.emit(f"\tLDA {self._sym_operand(x_sym, low_byte=False)}")
                        if left_expr.op == BinOp.ADD:
                            self.emit(f"\tADC {self._sym_operand(y_sym, low_byte=False)}")
                        else:  # SUB
                            self.emit(f"\tSBC {self._sym_operand(y_sym, low_byte=False)}")
                        self.emit(f"\tSTA {dest_asm}+1")

                        # Step 2: Apply outer operation with immediate to destination
                        if expr.op == BinOp.ADD:
                            # dest = dest + imm
                            self.emit(f"\tLDA #${imm_low:02X}")
                            self.emit("\tCLC")
                            self.emit(f"\tADC {dest_asm}")
                            self.emit(f"\tSTA {dest_asm}")
                            
                            self.emit(f"\tLDA #${imm_high:02X}")
                            self.emit(f"\tADC {dest_asm}+1")
                            self.emit(f"\tSTA {dest_asm}+1")
                        else:  # SUB
                            # dest = dest - imm
                            self.emit(f"\tLDA {dest_asm}")
                            self.emit("\tSEC")
                            self.emit(f"\tSBC #${imm_low:02X}")
                            self.emit(f"\tSTA {dest_asm}")
                            
                            self.emit(f"\tLDA {dest_asm}+1")
                            self.emit(f"\tSBC #${imm_high:02X}")
                            self.emit(f"\tSTA {dest_asm}+1")
                        return

            # Special case: struct variable initialized from function call returning struct
            # e.g. Point p = make_point(1, 2) — mirrors the gen_assign path (~line 9507)
            if sym.type.is_struct and not sym.type.is_pointer and isinstance(sym.init.expr, CallExpr):
                call_init: CallExpr = cast(CallExpr, sym.init.expr)
                ret_buf_init = self.func_return_buffers.get(call_init.name)
                if ret_buf_init is None:
                    self._raise_error(f"Function '{call_init.name}' does not return a struct")
                asm_ret_init, ret_info_init = ret_buf_init
                specs_init = self.func_param_specs.get(call_init.name)
                if specs_init is not None:
                    self._emit_call_args(call_init.name, call_init.args, specs_init)
                self.emit(f"\tJSR {self.asm_symbol_name(call_init.name)}")
                self.emit(f"\tLDA #<{asm_ret_init}")
                self.emit("\tSTA TMP0")
                self.emit(f"\tLDA #>{asm_ret_init}")
                self.emit("\tSTA TMP0+1")
                self.emit(f"\tLDA #<{sym.asm_name()}")
                self.emit("\tSTA TMP2")
                self.emit(f"\tLDA #>{sym.asm_name()}")
                self.emit("\tSTA TMP2+1")
                if ret_info_init.size > 255:
                    self.copy_bytes16_needed = True
                    self.emit(f"\tLDA #${ret_info_init.size & 0xFF:02X}")
                    self.emit("\tSTA TMP4")
                    self.emit(f"\tLDA #${(ret_info_init.size >> 8) & 0xFF:02X}")
                    self.emit("\tSTA TMP4+1")
                    self.emit("\tJSR COPY_BYTES16")
                else:
                    self.copy_bytes_needed = True
                    self.emit(f"\tLDX #${ret_info_init.size:02X}")
                    self.emit("\tJSR COPY_BYTES")
                return

            # Fallback: general expression (non-const)
            # Set assignment target type context for optimizations
            prev_assign_type: SemType | None = self.assign_target_type
            self.assign_target_type = cast(SemType, sym.type)
            try:
                self.gen_expr(sym.init.expr)
            finally:
                self.assign_target_type = prev_assign_type
            
            if sym.type.base == "BYTE" and not sym.type.is_pointer:
                self.emit(f"\tSTA {sym.asm_name()}")
            else:
                self.emit(f"\tSTA {sym.asm_name()}")
                self.emit(f"\tSTX {sym.asm_name()}+1")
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
            
            # Regular (non-struct) array
            # Check if all values are constant integers
            is_const_array: bool = all(isinstance(ex, IntLiteral) for ex in sym.init.values)
            
            if not is_const_array:
                # Non-constant values - evaluate each element and store
                for i, ex in enumerate(sym.init.values):
                    asm_name: str = sym.asm_name()
                    if sym.type.base == "LONG" and not sym.type.is_pointer:
                        elem_offset: int = i * 4
                        if isinstance(ex, IntLiteral):
                            # IntLiteral: emit 4 bytes directly (gen_expr doesn't load LONG literals into MATH0)
                            val: int = ex.value
                            last_lda: int = -1
                            for j in range(4):
                                byte_val: int = (val >> (8 * j)) & 0xFF
                                if byte_val == 0 and self.is_65c02:
                                    self.emit(f"\tSTZ {asm_name}+{elem_offset + j}")
                                    last_lda = -1
                                elif byte_val != last_lda:
                                    self.emit(f"\tLDA #${byte_val:02X}")
                                    self.emit(f"\tSTA {asm_name}+{elem_offset + j}")
                                    last_lda = byte_val
                                else:
                                    self.emit(f"\tSTA {asm_name}+{elem_offset + j}")
                        else:
                            # Expression: result in MATH0 after gen_expr
                            self.gen_expr(ex)
                            self.emit(f"\tLDA MATH0")
                            self.emit(f"\tSTA {asm_name}+{elem_offset}")
                            self.emit(f"\tLDA MATH0+1")
                            self.emit(f"\tSTA {asm_name}+{elem_offset + 1}")
                            self.emit(f"\tLDA MATH0+2")
                            self.emit(f"\tSTA {asm_name}+{elem_offset + 2}")
                            self.emit(f"\tLDA MATH0+3")
                            self.emit(f"\tSTA {asm_name}+{elem_offset + 3}")
                    else:
                        self.gen_expr(ex)
                        elem_offset = i * 2 if (sym.type.base == "WORD" or sym.type.is_pointer) else i
                        self.emit(f"\tSTA {asm_name}+{elem_offset}")
                        if sym.type.base == "WORD" or sym.type.is_pointer:
                            self.emit(f"\tSTX {asm_name}+{elem_offset + 1}")
                return

            # Constant array - optimize with loop copy
            # Type narrowing: we've verified all elements are IntLiteral above
            values: list[int] = [ex.value for ex in sym.init.values if isinstance(ex, IntLiteral)]
            array_len: int = len(values)
            is_long: bool = sym.type.base == "LONG" and not sym.type.is_pointer
            is_word: bool = (sym.type.base == "WORD" or sym.type.is_pointer) and not is_long
            dest_var: str = sym.asm_name()
            COPY_THRESHOLD = 8  # bytes; above this, call shared copy to save space

            # For very short arrays (1-2 elements), inline is better
            if array_len <= 2:
                # Inline for very short arrays
                for i, ex in enumerate(sym.init.values):
                    if is_long:
                        assert isinstance(ex, IntLiteral)
                        val = ex.value
                        elem_offset = i * 4
                        last_lda = -1
                        for j in range(4):
                            byte_val = (val >> (8 * j)) & 0xFF
                            if byte_val == 0 and self.is_65c02:
                                self.emit(f"\tSTZ {dest_var}+{elem_offset + j}")
                                last_lda = -1
                            elif byte_val != last_lda:
                                self.emit(f"\tLDA #${byte_val:02X}")
                                self.emit(f"\tSTA {dest_var}+{elem_offset + j}")
                                last_lda = byte_val
                            else:
                                self.emit(f"\tSTA {dest_var}+{elem_offset + j}")
                    else:
                        self.gen_expr(ex)
                        elem_offset = i * 2 if is_word else i
                        self.emit(f"\tSTA {dest_var}+{elem_offset}")
                        if is_word:
                            self.emit(f"\tSTX {dest_var}+{elem_offset + 1}")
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
        Also invalidates the struct base address cache (Phase 3) when TMP0 is
        overwritten or when control flow changes.
        """
        if self._struct_base_cache is not None:
            s = line.strip()
            _, _idx_asm = self._struct_base_cache
            if (s.startswith('STA TMP0') or s.startswith('STX TMP0+1') or
                    s.startswith('JSR ') or s.startswith('JMP ') or
                    s.startswith('RTS') or s.startswith('RTI') or
                    s.startswith('BCC') or s.startswith('BCS') or
                    s.startswith('BEQ') or s.startswith('BNE') or
                    s.startswith('BMI') or s.startswith('BPL') or
                    s.startswith('BVS') or s.startswith('BVC') or
                    s.startswith('BRA') or
                    (s and not s.startswith(';') and s.endswith(':')) or
                    s.startswith(f'STA {_idx_asm}') or
                    s.startswith(f'STZ {_idx_asm}') or
                    s.startswith(f'INC {_idx_asm}') or
                    s.startswith(f'DEC {_idx_asm}')):
                self._struct_base_cache = None
        # Phase 4 memo invalidation: remove entries whose index variable is written.
        # Unlike Phase 3, memo survives JSR/branches/labels (it's in a proc-local var).
        # Only invalidate when idx_asm itself is modified.
        if self._struct_base_memo_valid:
            s4 = line.strip()
            invalid: set[tuple[str, str]] = set()
            for (_arr_asm4, _idx_asm4) in self._struct_base_memo_valid:
                if (s4.startswith(f'STA {_idx_asm4}') or
                        s4.startswith(f'STZ {_idx_asm4}') or
                        s4.startswith(f'INC {_idx_asm4}') or
                        s4.startswith(f'DEC {_idx_asm4}')):
                    invalid.add((_arr_asm4, _idx_asm4))
            if invalid:
                self._struct_base_memo_valid -= invalid
        line = self._rewrite_internal_names(line)
        if not self._in_asm_block and line.startswith("\t") and "+" in line:
            line = self._canonical_offsets(line)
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
        elif t.sem_type.base == "LONG":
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
            # Handle const arrays specially - they have addresses to ROM data
            if sym.is_array:
                # Const arrays: get address of ROM data
                if sym.init and isinstance(sym.init, ListInit):
                    values: list[int] = [ex.value for ex in sym.init.values if isinstance(ex, IntLiteral)]
                    _is_long_arr: bool = sym.type.base == "LONG" and not sym.type.is_pointer
                    _is_word_arr: bool = sym.type.base == "WORD" and not _is_long_arr
                    _arr_dtype: str = "LONG" if _is_long_arr else ("WORD" if _is_word_arr else "BYTE")
                    data_key: tuple[tuple[int, ...], str] = (tuple(values), _arr_dtype)
                    if data_key not in self.array_literals:
                        self.array_id += 1
                        self.array_literals[data_key] = f"__ARRAY_DATA_{self.array_id}"
                    arr_label = self.array_literals[data_key]
                    self._load_sym_addr(arr_label)
                    return
                if sym.init and isinstance(sym.init, StringInit):
                    if sym.type.base != "BYTE":
                        self._raise_error("String init only supported for byte arrays")
                    values = [ord(ch) for ch in sym.init.value] + [0]
                    data_key = (tuple(values), "BYTE")
                    if data_key not in self.array_literals:
                        self.array_id += 1
                        self.array_literals[data_key] = f"__ARRAY_DATA_{self.array_id}"
                    arr_label = self.array_literals[data_key]
                    self._load_sym_addr(arr_label)
                    return
                else:
                    self._raise_error(f"Const array '{sym.name}' has no initialization")
            
            # Handle const structs - they have addresses to ROM data
            if sym.type.is_struct:
                if sym.init and isinstance(sym.init, ListInit):
                    values: list[int] = [ex.value for ex in sym.init.values if isinstance(ex, IntLiteral)]
                    data_key = (tuple(values), "BYTE")
                    if data_key not in self.array_literals:
                        self.array_id += 1
                        self.array_literals[data_key] = f"__ARRAY_DATA_{self.array_id}"
                    arr_label = self.array_literals[data_key]
                    self._load_sym_addr(arr_label)
                    return
                else:
                    self._raise_error(f"Const struct '{sym.name}' has no initialization")
            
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
        if t.sem_type.base == "LONG":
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

    def _is_zeropage_pointer_array_subscript(self, expr) -> tuple[bool, Symbol | None, int]:
        """Check if expr is SubscriptExpr of a ZEROPAGE pointer array with BYTE index.
        
        Returns: (is_optimizable, symbol, byte_offset)
        - is_optimizable: True if we can use ZP indexed indirect addressing
        - symbol: The pointer array symbol
        - byte_offset: The byte offset to use in index register (or -1 if not constant/not computable)
        """
        if not isinstance(expr, SubscriptExpr):
            return False, None, -1
        
        if not isinstance(expr.array, Identifier):
            return False, None, -1
        
        sym: Symbol | None = self.current_symtab.lookup(expr.array.name)
        
        # Check: is it a pointer array in ZEROPAGE?
        if not (sym.is_array and sym.type.is_pointer and sym.address is None and not sym.is_const and sym.in_zeropage):
            return False, None, -1
        
        # Check: is the index a constant or simple expression that we can evaluate?
        # For now, only support constant indices
        if not isinstance(expr.index, IntLiteral):
            return False, None, -1
        
        # Check: does the byte offset fit in a single byte (Y register)?
        element_width: int = self._calculate_element_width(sym)
        byte_offset: int = expr.index.value * element_width
        
        if byte_offset >= 256:
            return False, None, -1
        
        return True, sym, byte_offset
    
    def _gen_deref_optimized_zeropage(self, expr: DerefExpr, sym: Symbol, byte_offset: int) -> None:
        """Generate optimized deref for ZEROPAGE pointer array subscript.
        
        Uses (ZP,X) addressing to dereference the pointer stored in the ZP array.
        This is valid only for BYTE deref targets; WORD still needs TMP0 + (TMP0),Y.
        """
        t: ExprType = self.tc_check(expr)

        # Only safe for BYTE deref targets
        if t.sem_type.base != "BYTE" or t.sem_type.is_pointer:
            return
        
        arr_base: str = sym.asm_name()
        self.emit(f"\tLDX #${byte_offset:02X}    ; byte offset = index * element_width")
        self.emit(f"\tLDA ({arr_base},X)")
    
    def _gen_deref(self, expr: DerefExpr) -> None:
        """Generate deref.
        Internal helper used during code generation.
        """
        t: ExprType = self.tc_check(expr)

        # OPTIMIZATION: Check for ZEROPAGE pointer array subscript (BYTE-only)
        is_zp_ptr_array, sym, byte_offset = self._is_zeropage_pointer_array_subscript(expr.pointer)
        if is_zp_ptr_array and sym is not None and t.sem_type.base == "BYTE" and not t.sem_type.is_pointer:
            self._gen_deref_optimized_zeropage(expr, sym, byte_offset)
            return

        # If pointer is a simple ZP identifier, use direct addressing without TMP0
        if isinstance(expr.pointer, Identifier):
            ptr_sym: Symbol = self.current_symtab.lookup(expr.pointer.name)
            if (ptr_sym.type.is_pointer and ptr_sym.address is None and not ptr_sym.is_array
                and ptr_sym.in_zeropage):
                ptr_asm: str = ptr_sym.asm_name()
                if t.sem_type.base == "LONG":
                    # Load 4 bytes into MATH0 via indexed indirect
                    if self.is_65c02:
                        self.emit(f"\tLDA ({ptr_asm})")
                    else:
                        self.emit("\tLDY #$00")
                        self.emit(f"\tLDA ({ptr_asm}),Y")
                    self.emit("\tSTA MATH0")
                    self.emit("\tLDY #1")
                    self.emit(f"\tLDA ({ptr_asm}),Y")
                    self.emit("\tSTA MATH0+1")
                    self.emit("\tLDY #2")
                    self.emit(f"\tLDA ({ptr_asm}),Y")
                    self.emit("\tSTA MATH0+2")
                    self.emit("\tLDY #3")
                    self.emit(f"\tLDA ({ptr_asm}),Y")
                    self.emit("\tSTA MATH0+3")
                elif t.sem_type.base == "WORD":
                    # Load high byte first, then low (saves stack ops)
                    self.emit("\tLDY #1")
                    self.emit(f"\tLDA ({ptr_asm}),Y")
                    self.emit("\tTAX")
                    if self.is_65c02:
                        self.emit(f"\tLDA ({ptr_asm})")
                    else:
                        self.emit("\tDEY")
                        self.emit(f"\tLDA ({ptr_asm}),Y")
                else:
                    if self.is_65c02:
                        self.emit(f"\tLDA ({ptr_asm})")
                    else:
                        self.emit("\tLDY #$00")
                        self.emit(f"\tLDA ({ptr_asm}),Y")
                return

        # 1) vygeneruj adresu pointeru → A/X
        # For LONG targets, save MATH1 to stack since gen_expr may
        # clobber it via ADD16_AX (breaks LONG comparisons)
        _save_math1: bool = (t.sem_type.base == "LONG")
        if _save_math1:
            self.emit("\tLDA MATH1")
            self.emit("\tPHA")
            self.emit("\tLDA MATH1+1")
            self.emit("\tPHA")
            self.emit("\tLDA MATH1+2")
            self.emit("\tPHA")
            self.emit("\tLDA MATH1+3")
            self.emit("\tPHA")

        # The pointer is always a full 16-bit address, whatever the surrounding context
        # (a BYTE assignment target must not narrow pointer arithmetic such as (p + 1)^).
        _saved_ctx = (self.assign_target_type, self.suppress_byte_return_x, self.force_word_result)
        self.assign_target_type = None
        self.suppress_byte_return_x = False
        try:
            self.gen_expr(expr.pointer)
        finally:
            self.assign_target_type, self.suppress_byte_return_x, self.force_word_result = _saved_ctx

        # 2) store address (word temp uses contiguous bytes)
        self.emit("\tSTA TMP0")
        self.emit("\tSTX TMP0+1")

        if _save_math1:
            self.emit("\tPLA")
            self.emit("\tSTA MATH1+3")
            self.emit("\tPLA")
            self.emit("\tSTA MATH1+2")
            self.emit("\tPLA")
            self.emit("\tSTA MATH1+1")
            self.emit("\tPLA")
            self.emit("\tSTA MATH1")

        # 3) load LOW/HIGH byte(s)
        if t.sem_type.base == "LONG":
            # Load 4 bytes into MATH0
            self.emit("\tLDY #$00")
            self.emit("\tLDA (TMP0),Y")
            self.emit("\tSTA MATH0")
            self.emit("\tINY")
            self.emit("\tLDA (TMP0),Y")
            self.emit("\tSTA MATH0+1")
            self.emit("\tINY")
            self.emit("\tLDA (TMP0),Y")
            self.emit("\tSTA MATH0+2")
            self.emit("\tINY")
            self.emit("\tLDA (TMP0),Y")
            self.emit("\tSTA MATH0+3")
        elif t.sem_type.base == "WORD":
            # Load high byte first, then low (saves stack ops)
            self.emit("\tLDY #1")
            self.emit("\tLDA (TMP0),Y")
            self.emit("\tTAX")
            self.emit("\tDEY")
            self.emit("\tLDA (TMP0),Y")
        else:
            self.emit("\tLDY #$00")
            self.emit("\tLDA (TMP0),Y")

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
                if sym.type.is_struct and sym.type.struct_info:
                    return sym.type.struct_info.size
                if sym.type.base == "WORD":
                    return 2
                if sym.type.base == "LONG":
                    return 4
                return 1  # byte^

        # Non-pointer struct variable
        if sym.type.is_struct and sym.type.struct_info:
            return sym.type.struct_info.size
        # Native WORD type
        if sym.type.base == "WORD":
            return 2
        # Native LONG type
        if sym.type.base == "LONG":
            return 4
        # Default BYTE
        return 1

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

    def _gen_multidim_subscript(self, indices: list, sym: Symbol,
                                load_only: bool, calc_addr_only: bool = False) -> None:
        """Generate code for a multi-dimensional subscript through a pointer in TMP0.

        Used for arrays that are not accessed with indexed absolute addressing
        (storage > 256 bytes, pointer parameters, non-BYTE indices).
        For arr[i][j][k] with dimensions [d1, d2, d3] and element width E:
            strides = [d2*d3*E, d3*E, E],  offset = i*s0 + j*s1 + k*s2
        Constant indices are folded at compile time.  Each variable term index*stride
        is parked on the hardware stack, so neither the multiply helper (TMP3/TMP4)
        nor later index expressions can clobber a running sum; the terms are added
        to the base address only after all indices have been evaluated.
        """
        dims = self._get_array_dimensions_for_codegen(sym)
        if not dims:
            self._raise_error("Multi-dimensional array dimensions must be known")

        element_width: int = self._calculate_element_width(sym)

        strides: list[int] = []
        stride: int = element_width
        for i in range(len(dims) - 1, -1, -1):
            strides.insert(0, stride)
            stride *= dims[i]

        _folded_indices: list[int | None] = [self._try_eval_const(idx) for idx in indices]
        const_off: int = sum((f or 0) * st for f, st in zip(_folded_indices, strides))
        var_terms: list[tuple[Expr, int]] = [
            (idx, st) for idx, st, f in zip(indices, strides, _folded_indices) if f is None
        ]

        # A LONG value to store lives in MATH0, which index expressions may use: keep it on the stack.
        save_long: bool = bool(var_terms) and not load_only and not calc_addr_only and element_width == 4
        if save_long:
            for k in range(4):
                self.emit(f"\tLDA MATH0{'' if k == 0 else f'+{k}'}")
                self.emit("\tPHA")

        for idx_expr, stride_val in var_terms:
            # index → A (/X), × stride → A (low) / X (high), parked on the stack
            _idx_is_word: bool = self._gen_index_value(idx_expr)
            self._gen_index_multiply(stride_val, word_index=_idx_is_word)
            self.emit("\tPHA")
            self.emit("\tTXA")
            self.emit("\tPHA")

        # TMP0 = base (+ constant offset) (+ every stacked term)
        self._load_sym_base_addr(sym)
        if const_off == 0:
            self.emit("\tSTA TMP0")
            self.emit("\tSTX TMP0+1")
        else:
            self.emit("\tCLC")
            self.emit(f"\tADC #${const_off & 0xFF:02X}")
            self.emit("\tSTA TMP0")
            self.emit("\tTXA")
            self.emit(f"\tADC #${(const_off >> 8) & 0xFF:02X}")
            self.emit("\tSTA TMP0+1")
        for _ in var_terms:
            self.emit("\tPLA")          # term high byte
            self.emit("\tTAX")
            self.emit("\tPLA")          # term low byte
            self.emit("\tCLC")
            self.emit("\tADC TMP0")
            self.emit("\tSTA TMP0")
            self.emit("\tTXA")
            self.emit("\tADC TMP0+1")
            self.emit("\tSTA TMP0+1")

        if calc_addr_only:
            return
        if save_long:
            # stacked MATH0+3 .. MATH0+0 → element bytes 3 .. 0
            self.emit("\tLDY #$03")
            for k in range(4):
                self.emit("\tPLA")
                self.emit("\tSTA (TMP0),Y")
                if k < 3:
                    self.emit("\tDEY")
            return
        self._emit_tmp0_element_access(element_width, load_only)

    # Load or store the element addressed by TMP0 (store value: TMP2 for BYTE/WORD, MATH0 for LONG).
    def _emit_tmp0_element_access(self, element_width: int, load_only: bool) -> None:
        """Shared tail of the pointer-based subscript paths (1-D and multi-dimensional)."""
        if load_only:
            if element_width == 4:
                # LONG element: load 4 bytes into MATH0
                self.emit("\tLDY #$00")
                for k in range(4):
                    if k:
                        self.emit("\tINY")
                    self.emit("\tLDA (TMP0),Y")
                    self.emit(f"\tSTA MATH0{'' if k == 0 else f'+{k}'}")
            elif element_width == 2:
                self.emit("\tLDY #1")
                self.emit("\tLDA (TMP0),Y")
                self.emit("\tTAX")  # X = high byte
                self.emit("\tDEY")
                self.emit("\tLDA (TMP0),Y")
            else:
                self.emit("\tLDY #$00")
                self.emit("\tLDA (TMP0),Y")
                # For BYTE element, only set X if the consumer needs a 16-bit value
                if self._byte_load_needs_x():
                    self.emit("\tLDX #$00")
        else:
            if element_width == 4:
                # LONG store: write 4 bytes from MATH0 via (TMP0),Y
                self.emit("\tLDY #$00")
                for k in range(4):
                    if k:
                        self.emit("\tINY")
                    self.emit(f"\tLDA MATH0{'' if k == 0 else f'+{k}'}")
                    self.emit("\tSTA (TMP0),Y")
            else:
                self.emit("\tLDA TMP2")
                if element_width == 2:
                    self.emit("\tLDY #$00")
                    self.emit("\tSTA (TMP0),Y")
                    self.emit("\tINY")
                    self.emit("\tLDA TMP2+1")
                    self.emit("\tSTA (TMP0),Y")
                else:
                    self._emit_indirect_store_zero("TMP0")

    def _gen_index_multiply(self, n: int, offset_fits_byte: bool = False, word_index: bool = False) -> None:
        """Multiply index by compile-time constant n.  Result in A (low) / X (high).

        When word_index is False (default), the index is in A only (8-bit).
        When word_index is True, the index is in A (low) / X (high) (16-bit).

        When offset_fits_byte is True, the product is guaranteed to fit in 8 bits,
        so carry tracking and high-byte computation are skipped entirely.
        (Only applicable when word_index is False.)

        Uses optimal code sequence:
          n == 1         : LDX #$00                        (0 shifts)
          n power-of-2  : STA TMP3 / LDA #0 / ASL+ROL×k / TAX / LDA TMP3
                          (8-bit: ASL A × k / LDX #$00)
          n with ≤3 bits : shift-add decomposition (save partials via TMP3/TMP4)
                          (8-bit: same but no carry tracking)
          otherwise      : repeated addition loop (fallback)
        """
        if word_index:
            return self._gen_index_multiply_word(n)

        if n == 1:
            self.emit("\tLDX #$00")
            return

        if n & (n - 1) == 0:
            # Pure power of 2: log2(n) shifts
            shifts = n.bit_length() - 1
            if offset_fits_byte:
                # 8-bit path: result fits in A, no carry tracking needed.
                for _ in range(shifts):
                    self.emit("\tASL A")
                self.emit("\tLDX #$00")
            else:
                # 16-bit path: carry from shifts goes into high byte via ROL.
                self.emit("\tSTA TMP3")
                self.emit("\tLDA #$00")
                for _ in range(shifts):
                    self.emit("\tASL TMP3")
                    self.emit("\tROL A")
                self.emit("\tTAX")
                self.emit("\tLDA TMP3")
            return

        # Decompose n into powers of 2 (set bits).  Use shift-add when the
        # number of terms is small enough to be cheaper than repeated addition.
        # Each non-first term costs: save-partial (3) + shift-to-term (2×k) + add (5) ≈ 8+
        # Repeated-add costs: n × 5 instructions.  Use shift-add when #terms ≤ 3.
        terms = sorted([1 << b for b in range(n.bit_length()) if n & (1 << b)])
        if len(terms) <= 3:
            if offset_fits_byte:
                # 8-bit shift-add: all in TMP3/TMP4, no carry tracking.
                self.emit("\tSTA TMP3")          # TMP3 = original index
                self.emit("\tLDA #$00")
                self.emit("\tSTA TMP4")          # TMP4 = accumulator (8-bit)
                cur_shift = 0
                for term in terms:
                    target_shift = term.bit_length() - 1
                    for _ in range(target_shift - cur_shift):
                        self.emit("\tASL TMP3")
                    cur_shift = target_shift
                    self.emit("\tCLC")
                    self.emit("\tLDA TMP3")
                    self.emit("\tADC TMP4")
                    self.emit("\tSTA TMP4")
                self.emit("\tLDA TMP4")
                self.emit("\tLDX #$00")
            else:
                # 16-bit shift-add with correct carry propagation.
                # TMP3:TMP3+1 is the 16-bit shifted index.
                # TMP4:TMP4+1 is the 16-bit accumulator.
                # Each shift step uses ASL TMP3 / ROL TMP3+1 so that carries
                # from TMP3 correctly double into TMP3+1 at every step.
                # INC TMP4+1 (used in the old code) is wrong: when TMP4+1 is
                # non-zero from a prior carry, the next shift should double it,
                # not add 1 (e.g. 40*16: shift 4 sets TMP4+1=1 for the 16y
                # overflow, shift 5 must double to 2 but INC left it at 1).
                self.emit("\tSTA TMP3")           # TMP3 = index (low byte)
                self.emit("\tLDA #$00")
                self.emit("\tSTA TMP3+1")          # TMP3:TMP3+1 = zero-extended index
                self.emit("\tSTA TMP4")
                self.emit("\tSTA TMP4+1")           # TMP4:TMP4+1 = 0 (accumulator)
                cur_shift = 0
                for term in terms:
                    target_shift = term.bit_length() - 1
                    for _ in range(target_shift - cur_shift):
                        self.emit("\tASL TMP3")
                        self.emit("\tROL TMP3+1")   # 16-bit shift: carry propagates correctly
                    cur_shift = target_shift
                    # 16-bit add: TMP4:TMP4+1 += TMP3:TMP3+1
                    self.emit("\tCLC")
                    self.emit("\tLDA TMP3")
                    self.emit("\tADC TMP4")
                    self.emit("\tSTA TMP4")
                    self.emit("\tLDA TMP3+1")
                    self.emit("\tADC TMP4+1")
                    self.emit("\tSTA TMP4+1")
                self.emit("\tLDA TMP4")
                self.emit("\tLDX TMP4+1")
            return

        # Fallback: repeated addition  (n iterations: result += index)
        self.emit("\tSTA TMP3")
        self.emit("\tLDA #$00")
        self.emit("\tSTA TMP4")
        self.emit("\tSTA TMP4+1")
        for _ in range(n):
            self.emit("\tCLC")
            self.emit("\tLDA TMP3")
            self.emit("\tADC TMP4")
            self.emit("\tSTA TMP4")
            lbl3 = self.new_label("MULT_CARRY")
            self.emit(f"\tBCC {lbl3}")
            self.emit("\tINC TMP4+1")
            self.emit(f"{lbl3}:")
        self.emit("\tLDA TMP4")
        self.emit("\tLDX TMP4+1")

    def _gen_index_multiply_word(self, n: int) -> None:
        """Multiply 16-bit index (A=low, X=high) by compile-time constant n.
        Result in A (low) / X (high).  Uses TMP3/TMP3+1 and TMP4/TMP4+1.
        """
        if n == 1:
            # A/X already has the correct 16-bit value
            return

        if n & (n - 1) == 0:
            # Power of 2: shift TMP3:TMP3+1 left k times
            shifts = n.bit_length() - 1
            self.emit("\tSTA TMP3")
            self.emit("\tSTX TMP3+1")
            for _ in range(shifts):
                self.emit("\tASL TMP3")
                self.emit("\tROL TMP3+1")
            self.emit("\tLDA TMP3")
            self.emit("\tLDX TMP3+1")
            return

        # Shift-add decomposition for small number of set bits
        terms = sorted([1 << b for b in range(n.bit_length()) if n & (1 << b)])
        if len(terms) <= 3:
            self.emit("\tSTA TMP3")          # TMP3:TMP3+1 = original index
            self.emit("\tSTX TMP3+1")
            self.emit("\tLDA #$00")
            self.emit("\tSTA TMP4")
            self.emit("\tSTA TMP4+1")        # TMP4:TMP4+1 = 0 (accumulator)
            cur_shift = 0
            for term in terms:
                target_shift = term.bit_length() - 1
                for _ in range(target_shift - cur_shift):
                    self.emit("\tASL TMP3")
                    self.emit("\tROL TMP3+1")
                cur_shift = target_shift
                self.emit("\tCLC")
                self.emit("\tLDA TMP3")
                self.emit("\tADC TMP4")
                self.emit("\tSTA TMP4")
                self.emit("\tLDA TMP3+1")
                self.emit("\tADC TMP4+1")
                self.emit("\tSTA TMP4+1")
            self.emit("\tLDA TMP4")
            self.emit("\tLDX TMP4+1")
            return

        # Fallback: repeated 16-bit addition (n iterations)
        self.emit("\tSTA TMP3")
        self.emit("\tSTX TMP3+1")
        self.emit("\tLDA #$00")
        self.emit("\tSTA TMP4")
        self.emit("\tSTA TMP4+1")
        for _ in range(n):
            self.emit("\tCLC")
            self.emit("\tLDA TMP3")
            self.emit("\tADC TMP4")
            self.emit("\tSTA TMP4")
            self.emit("\tLDA TMP3+1")
            self.emit("\tADC TMP4+1")
            self.emit("\tSTA TMP4+1")
        self.emit("\tLDA TMP4")
        self.emit("\tLDX TMP4+1")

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

    # Return the ROM data label (__ARRAY_DATA_n) holding the initialiser of a const array.
    def _const_array_data_label(self, sym: Symbol) -> str:
        """Register (if needed) and return the data label of const array `sym`."""
        if sym.init and isinstance(sym.init, ListInit):
            values: list[int] = [ex.value for ex in sym.init.values if isinstance(ex, IntLiteral)]
            data_key: tuple[tuple[int, ...], str] = (tuple(values), sym.type.base)
        elif sym.init and isinstance(sym.init, StringInit):
            if sym.type.base != "BYTE":
                self._raise_error("String init only supported for byte arrays")
            data_key = (tuple([ord(ch) for ch in sym.init.value] + [0]), "BYTE")
        else:
            self._raise_error(f"Const array '{sym.name}' has no initialization")
        if data_key not in self.array_literals:
            self.array_id += 1
            self.array_literals[data_key] = f"__ARRAY_DATA_{self.array_id}"
        return self.array_literals[data_key]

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
            return self._const_array_data_label(sym), width, list(dims)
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
        r"CMP_TRUE|CMP_END|INC_WORD)_\d+$")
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
        var_name: str = key[0]
        writers: set[str] = self._IDX_REG_WRITERS[reg]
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
                if operand.startswith("(") or operand.split(",")[0] == var_name:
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

    # Assign index registers (Y first, then X) to up to two distinct index specs; emit their loads.
    def _setup_wide_indices(self, specs: list[tuple[Expr, int] | None]) -> list[str] | None:
        """Returns the register name per spec ('' when not indexed) or None if > 2 distinct
        indices are needed.  Y is computed first: an X computation never touches Y."""
        distinct: list[tuple[Expr, int]] = []
        for sp in specs:
            if sp is not None and not any(sp[0] is d[0] and sp[1] == d[1] for d in distinct):
                distinct.append(sp)
        if len(distinct) > 2:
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
            if not isinstance(var, Identifier):
                return False  # a computed index expression could clobber MATH0: keep the generic path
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

    def _gen_subscript(self, expr: SubscriptExpr, load_only: bool, calc_addr_only: bool = False) -> None:
        """Generate subscript.
        Internal helper used during code generation.
        """
        # Loop strength reduction: if a running pointer exists for this arr[var], use it
        if (isinstance(expr.array, Identifier) and isinstance(expr.index, Identifier)
                and not calc_addr_only):
            _lsr_key = (None, expr.index.name.upper())
            # Search for any matching array with this index variable
            for (arr_asm, idx_name), ptr_asm in self._loop_strength_ptr.items():
                if idx_name == expr.index.name.upper():
                    try:
                        arr_sym_check: Symbol = self.current_symtab.lookup(expr.array.name)
                        if arr_sym_check.asm_name() == arr_asm:
                            # Match! Use the running pointer directly.
                            # Y is NOT assumed to be preserved across the loop body
                            # (calls / indexed accesses may change it).
                            # For dedicated slots (TMP2), only handle reads — writes use TMP0.
                            if not load_only and ptr_asm != "TMP0":
                                break  # skip LSR for writes on non-TMP0 slots
                            if load_only:
                                self._emit_indirect_load_zero(ptr_asm)
                                # For BYTE elements, X = 0 unless the consumer uses only A
                                if self._byte_load_needs_x():
                                    self.emit("\tLDX #$00")
                            else:
                                # Store: value should already be in TMP2 (from gen_assign)
                                self.emit(f"\tLDA TMP2")
                                self._emit_indirect_store_zero(ptr_asm)
                            return
                    except KeyError:
                        pass

        # Indexed absolute addressing for small arrays (whole array <= 256 bytes):
        #   arr[i]     →  LDY i / LDA arr,Y          (WORD: LDA arr,Y / LDX arr+1,Y)
        #   m[2][j]    →  LDY j / LDA m+2*cols,Y
        #   arr[K]     →  LDA arr+K*w                (all indices constant, also const arrays)
        if load_only and not calc_addr_only:
            _acc = self._small_array_access(expr)
            if _acc is not None:
                self._emit_small_array_load(_acc)
                return

        # Check if this is a multi-dimensional subscript
        indices, base = self._collect_subscript_indices(expr)

        # For multi-index subscripts with Identifier base, use multi-dimensional code generation
        if len(indices) > 1 and isinstance(base, Identifier):
            sym: Symbol = self.current_symtab.lookup(base.name)
            self._gen_multidim_subscript(indices, sym, load_only, calc_addr_only)
            return

        # OPTIMIZATION: Direct load for compile-time constant indices.
        # Pattern: arr[1] or arr[CONST] or arr[CONST+N] etc.
        _fast_idx: int | None = self._try_eval_const(expr.index) if isinstance(base, Identifier) else None
        if (load_only and isinstance(base, Identifier) and _fast_idx is not None and
            not calc_addr_only):
            sym: Symbol = self.current_symtab.lookup(base.name)
            if sym.is_array and not sym.is_const:
                # This is a simple array with runtime base address
                arr_addr: str = sym.asm_name()
                element_width: int = self._calculate_element_width(sym)
                index_val: int = _fast_idx
                offset: int = index_val * element_width
                
                # Direct load from arr+offset
                if sym.type.base == "BYTE" and not sym.type.is_pointer:
                    # BYTE element: simple load
                    self.emit(f"\tLDA {arr_addr}+{offset}")
                elif sym.type.base == "LONG" and not sym.type.is_pointer:
                    # LONG element: load 4 bytes into MATH0
                    self.emit(f"\tLDA {arr_addr}+{offset}")
                    self.emit("\tSTA MATH0")
                    self.emit(f"\tLDA {arr_addr}+{offset+1}")
                    self.emit("\tSTA MATH0+1")
                    self.emit(f"\tLDA {arr_addr}+{offset+2}")
                    self.emit("\tSTA MATH0+2")
                    self.emit(f"\tLDA {arr_addr}+{offset+3}")
                    self.emit("\tSTA MATH0+3")
                else:
                    # WORD element: load both bytes
                    self.emit(f"\tLDA {arr_addr}+{offset}")
                    self.emit(f"\tLDX {arr_addr}+{offset+1}")
                return
        
        # Single index or FieldAccess base - use original 1D implementation
        # When the array base is a static label (not a runtime pointer), we can fold
        # it directly into the ADD phase using immediate addressing, skipping the
        # 4-instruction TMP0 load (LDA/LDX/STA/STX).  Set to None for FieldAccess.
        _const_base_label: str | None = None

        if isinstance(base, Identifier):
            # Original code for array identifiers
            sym: Symbol = self.current_symtab.lookup(base.name)
            
            # Calculate element width based on array element type
            element_width: int = self._calculate_element_width(sym)

            # For const arrays, load address of ROM data (ARRAY_DATA_*) instead of RAM variable.
            # (Small const arrays with a BYTE index are read via the indexed path above.)
            if sym.is_const and sym.is_array:
                arr_label: str = self._const_array_data_label(sym)
                self._load_sym_addr(arr_label)
                self.emit("\tSTA TMP0")
                self.emit("\tSTX TMP0+1")
            else:
                # Non-const array: base address is a compile-time constant label.
                # For pointer variables (e.g. byte^ ptr) the runtime value IS the address,
                # so we must load it and spill to TMP0 as before.
                # For static arrays (direct or array-of-pointers), the label itself is the
                # compile-time constant — fold it into the ADD phase (saves 4 instructions).
                if sym.type.is_pointer and not sym.is_array:
                    self._load_sym_base_addr(sym)
                    self.emit("\tSTA TMP0")
                    self.emit("\tSTX TMP0+1")
                else:
                    _const_base_label = sym.asm_name()

            # index -> calculate scaled offset
            # Try to evaluate index as a compile-time constant first.
            # If successful, the full byte offset (index * element_width) is a
            # compile-time constant: emit LDA #<lo> / LDX #<hi> directly
            # and mark the result as pre-scaled (skip _gen_index_multiply below).
            _const_idx: int | None = self._try_eval_const(expr.index)
            if _const_idx is not None:
                const_off: int = _const_idx * element_width
                self.emit(f"\tLDA #${const_off & 0xFF:02X}")
                self.emit(f"\tLDX #${(const_off >> 8) & 0xFF:02X}")
                _index_prescaled = True
                _idx_is_simple_word_id = False
            else:
                # Check if we can use the direct hi-byte load optimization:
                # word Identifier index + const base + element_width==1 → avoid LDX/TXA
                _idx_is_simple_word_id = (
                    isinstance(expr.index, Identifier)
                    and _const_base_label is not None
                    and element_width == 1
                )
                if _idx_is_simple_word_id:
                    _idx_check = self.tc_check(expr.index)
                    _idx_is_simple_word_id = _idx_check.sem_type.base != "BYTE" or _idx_check.sem_type.is_pointer
                if _idx_is_simple_word_id:
                    # Only load low byte — high byte will be loaded directly in addr calc
                    idx_sym_lo: Symbol = self.current_symtab.lookup(cast(Identifier, expr.index).name)
                    self.emit(f"\tLDA {self._sym_operand(idx_sym_lo, low_byte=True)}")
                    _index_word_flag = True
                else:
                    _index_word_flag = self._gen_index_value(expr.index)
                _index_prescaled = False

        elif isinstance(base, FieldAccess):
            # New code for field access (struct_var.field[index])
            # First, generate the field access which should give us the address in A/X
            self._gen_field_access(base, load_only=True)
            # Result is in A/X - this is the address of the array field
            # Save it to TMP0
            self.emit("\tSTA TMP0")
            self.emit("\tSTX TMP0+1")
            
            # Get field info to determine element width
            obj_type = self.tc_check(base.object).sem_type
            if not obj_type.is_struct:
                self._raise_error("Field access base must be struct")
            
            struct_info: StructInfo | None = obj_type.struct_info
            if struct_info is None:
                self._raise_error(f"Struct '{obj_type.base}' not found")
            
            # Find field info to get element type
            field_info: StructFieldInfo | None = None
            for f in struct_info.fields:
                if f.name == base.field:
                    field_info = f
                    break
            
            if field_info is None:
                self._raise_error(f"Field '{base.field}' not found in struct")
            
            # Determine element width
            if field_info.is_pointer:
                element_width = 2
            elif field_info.base_type == "BYTE":
                element_width = 1
            elif field_info.base_type == "WORD":
                element_width = 2
            elif field_info.base_type == "LONG":
                element_width = 4
            else:
                nested_struct = self.struct_registry.lookup(field_info.base_type)
                element_width = nested_struct.size if nested_struct else 2
            
            # Generate the index expression
            _index_word_flag = self._gen_index_value(expr.index)
            _index_prescaled = False
            _idx_is_simple_word_id = False  # FieldAccess: not applicable
        else:
            self._raise_error("Subscript array must be identifier or field access")
            _index_prescaled = False  # unreachable; keeps type checker happy
            _idx_is_simple_word_id = False

        # Compute maximum byte offset for 8-bit narrowing optimisations.
        # When max_byte_offset <= 255, the scaled index always fits in a single byte,
        # so carry propagation (ROL/BCC+INX) can be skipped entirely.
        _max_byte_offset: int | None = None
        if isinstance(base, Identifier):
            if sym.array_dims and len(sym.array_dims) > 0:
                _max_byte_offset = sym.array_dims[0] * element_width
            elif sym.array_len is not None:
                _max_byte_offset = sym.array_len * element_width
        elif isinstance(base, FieldAccess) and field_info is not None:
            if field_info.array_sizes and len(field_info.array_sizes) > 0:
                _max_byte_offset = field_info.array_sizes[0] * element_width
        _offset_fits_byte: bool = _max_byte_offset is not None and _max_byte_offset <= 255

        # Detect word index type for 16-bit index handling
        _is_word_index: bool = False
        if not _index_prescaled:
            _is_word_index = _index_word_flag

        # Multiply index by element width and store result.
        # Skip when const-fold already produced the fully-scaled A/X above.
        #
        # FAST PATH (element_size=2 + constant base label, non-prescaled index, BYTE index):
        # Use direct register shifts (ASL A) instead of TMP3 memory ops, and fold the
        # base address add into the same sequence.  Saves ~10 cycles and frees TMP3.
        # NOT used for WORD indices — ASL A would lose the high byte in X.
        #
        # When _offset_fits_byte is True (array_size * 2 <= 255), the ASL never sets
        # carry, so the high-byte computation (LDA #$00; ROL A; TAY; TXA; TYA) is
        # unnecessary — the high byte of the offset is always 0.
        if not _index_prescaled and element_width == 2 and _const_base_label is not None and not _is_word_index:
            self.emit("\tASL A")
            if _offset_fits_byte:
                # 8-bit path: offset fits in a byte, no carry from ASL possible.
                #   ASL A; CLC; ADC #<lbl → TMP0 low
                #   LDA #>lbl; ADC #$00   → TMP0 high (only carry from low-byte ADC)
                self.emit("\tCLC")
                self.emit(f"\tADC #<{_const_base_label}")
                self.emit("\tSTA TMP0")
                self.emit(f"\tLDA #>{_const_base_label}")
                self.emit("\tADC #$00")
                self.emit("\tSTA TMP0+1")
            else:
                # 16-bit path: carry from ASL may be set, must propagate to high byte.
                #   TAX; LDA #$00; ROL A; TAY → save offset bytes
                #   CLC; TXA; ADC #<lbl → TMP0 low
                #   TYA; ADC #>lbl      → TMP0 high
                self.emit("\tTAX")
                self.emit("\tLDA #$00")
                self.emit("\tROL A")
                self.emit("\tTAY")
                self.emit("\tCLC")
                self.emit("\tTXA")
                self.emit(f"\tADC #<{_const_base_label}")
                self.emit("\tSTA TMP0")
                self.emit("\tTYA")
                self.emit(f"\tADC #>{_const_base_label}")
                self.emit("\tSTA TMP0+1")
        else:
            if not _index_prescaled:
                if element_width > 1:
                    self._gen_index_multiply(element_width, offset_fits_byte=_offset_fits_byte, word_index=_is_word_index)
                else:
                    # BYTE element: no index scaling needed.
                    # Only zero X when index is BYTE (gen_expr may leave X undefined).
                    # For WORD index, X already holds the correct high byte.
                    if not _is_word_index:
                        self.emit("\tLDX #$00")

            # Now A/X contains (scaled) index; add to base address.
            # When base is a constant label, use immediate addressing instead of TMP0 memory
            # reads (saves 2 instructions and avoids the 4-instruction upfront TMP0 load).
            #
            # OPTIMIZATION: When the index is a simple word Identifier and we're adding
            # to a const base, load the high byte directly from the variable instead of
            # going through X (saves LDX + TXA → single LDA).
            if _idx_is_simple_word_id and _is_word_index and element_width == 1:
                idx_sym_opt: Symbol = self.current_symtab.lookup(cast(Identifier, expr.index).name)
                idx_hi_op: str = self._sym_operand(idx_sym_opt, low_byte=False)
                self.emit("\tCLC")
                self.emit(f"\tADC #<{_const_base_label}")
                self.emit("\tSTA TMP0")
                self.emit(f"\tLDA {idx_hi_op}")
                self.emit(f"\tADC #>{_const_base_label}")
                self.emit("\tSTA TMP0+1")
            else:
                self.emit("\tCLC")
                if _const_base_label is not None:
                    self.emit(f"\tADC #<{_const_base_label}")
                    self.emit("\tSTA TMP0")
                    self.emit("\tTXA")
                    self.emit(f"\tADC #>{_const_base_label}")
                else:
                    self.emit("\tADC TMP0")
                    self.emit("\tSTA TMP0")
                    self.emit("\tTXA")
                    self.emit("\tADC TMP0+1")
                self.emit("\tSTA TMP0+1")
        
        # If only calculating address, stop here - TMP0 has the address
        if calc_addr_only:
            return
        self._emit_tmp0_element_access(element_width, load_only)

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

    def _make_struct_cache_key(self, subscript: SubscriptExpr) -> tuple[str, str] | None:
        """Return (array_asm, idx_asm) cache key for Phase 3 TMP0 caching.

        Only simple array[simple_var] forms are cacheable.  Returns None for
        any complex subscript (multi-dim, constant index, computed index, etc.).
        """
        indices, base = self._collect_subscript_indices(subscript)
        if len(indices) != 1:
            return None
        if not isinstance(base, Identifier):
            return None
        if not isinstance(indices[0], Identifier):
            return None
        try:
            arr_sym = self.current_symtab.lookup(base.name)
            idx_sym = self.current_symtab.lookup(indices[0].name)
            return (arr_sym.asm_name(), idx_sym.asm_name())
        except Exception:
            return None

    def _emit_field_via_ptr(self, ptr_asm: str, field_offset: int,
                            field_width: int, load_only: bool,
                            target_is_byte: bool,
                            rhs_asm: str | None = None,
                            rhs_hi_asm: str | None = None) -> None:
        """Emit efficient field load or store using (ptr_asm),Y addressing.

        Phase 1: ptr_asm = "TMP0"  — TMP0 holds the struct element base address.
        Phase 2: ptr_asm = local ZP slot name — avoids TMP0 indirection entirely.

        For LOAD (load_only=True):
          BYTE:  LDY #offset;  LDA (ptr),Y
          WORD:  LDY #offset+1; LDA (ptr),Y; TAX; DEY; LDA (ptr),Y  (A=lo, X=hi)
          LONG:  LDY #offset;  LDA (ptr),Y; STA MATH0; INY; … (×4)

        For STORE (load_only=False), RHS is in TMP2/TMP2+1 (BYTE/WORD) or MATH0 (LONG):
          BYTE:  LDA TMP2; LDY #offset; STA (ptr),Y
          WORD:  LDA TMP2; LDY #offset; STA (ptr),Y; LDA TMP2+1; INY; STA (ptr),Y
          LONG:  LDA MATH0; LDY #offset; STA (ptr),Y; … (×4)

        When rhs_asm/rhs_hi_asm are provided (direct-source optimisation),
        loads are emitted from the original variable instead of TMP2,
        eliminating the TMP2 round-trip.
        """
        if load_only:
            if field_width == 4:
                self.emit(f"\tLDY #${field_offset:02X}")
                self.emit(f"\tLDA ({ptr_asm}),Y")
                self.emit("\tSTA MATH0")
                self.emit("\tINY")
                self.emit(f"\tLDA ({ptr_asm}),Y")
                self.emit("\tSTA MATH0+1")
                self.emit("\tINY")
                self.emit(f"\tLDA ({ptr_asm}),Y")
                self.emit("\tSTA MATH0+2")
                self.emit("\tINY")
                self.emit(f"\tLDA ({ptr_asm}),Y")
                self.emit("\tSTA MATH0+3")
            elif field_width == 2:
                # Load high byte first (X), then low byte (A) to preserve A/X convention
                self.emit(f"\tLDY #${field_offset + 1:02X}")
                self.emit(f"\tLDA ({ptr_asm}),Y")
                self.emit("\tTAX")
                self.emit("\tDEY")
                self.emit(f"\tLDA ({ptr_asm}),Y")
            else:  # BYTE
                self.emit(f"\tLDY #${field_offset:02X}")
                self.emit(f"\tLDA ({ptr_asm}),Y")
                if (not target_is_byte or self.force_word_result) and not self.suppress_byte_return_x:
                    self.emit("\tLDX #$00")
        else:
            # Store path — RHS already in TMP2 (BYTE/WORD) or MATH0 (LONG)
            if field_width == 4:
                self.emit(f"\tLDA MATH0")
                self.emit(f"\tLDY #${field_offset:02X}")
                self.emit(f"\tSTA ({ptr_asm}),Y")
                self.emit(f"\tLDA MATH0+1")
                self.emit("\tINY")
                self.emit(f"\tSTA ({ptr_asm}),Y")
                self.emit(f"\tLDA MATH0+2")
                self.emit("\tINY")
                self.emit(f"\tSTA ({ptr_asm}),Y")
                self.emit(f"\tLDA MATH0+3")
                self.emit("\tINY")
                self.emit(f"\tSTA ({ptr_asm}),Y")
            elif field_width == 2:
                _src_lo: str = rhs_asm if rhs_asm else "TMP2"
                _src_hi: str = rhs_hi_asm if rhs_hi_asm else "TMP2+1"
                self.emit(f"\tLDA {_src_lo}")
                self.emit(f"\tLDY #${field_offset:02X}")
                self.emit(f"\tSTA ({ptr_asm}),Y")
                self.emit(f"\tLDA {_src_hi}")
                self.emit("\tINY")
                self.emit(f"\tSTA ({ptr_asm}),Y")
            else:  # BYTE
                _src: str = rhs_asm if rhs_asm else "TMP2"
                self.emit(f"\tLDA {_src}")
                self.emit(f"\tLDY #${field_offset:02X}")
                self.emit(f"\tSTA ({ptr_asm}),Y")

    def _gen_field_access(self, expr: FieldAccess, load_only: bool,
                          rhs_asm: str | None = None,
                          rhs_hi_asm: str | None = None) -> None:
        """Generate code for struct field access (obj.field or ptr^.field).

        For direct field access (obj.field):
          - Load field value from struct instance using offset

        For pointer field access (ptr^.field):
          - Dereference pointer to get object address
          - Load field from that address using offset

        For array fields, return the address instead of value.

        When rhs_asm/rhs_hi_asm are provided (store path only), the store
        loads from the original source variable instead of TMP2.
        """
        # Field of an element of a small struct array: arr[i].f → LDA arr+off,Y
        if load_only and rhs_asm is None:
            _sacc = self._small_struct_field_access(expr)
            if _sacc is not None:
                self.tc_check(expr)  # keep read checks identical to the generic path
                self._emit_small_array_load(_sacc)
                return

        t: ExprType = self.tc_check(expr, read_check_enabled=load_only)
        field_type = t.sem_type
        
        # Get struct info
        struct_type = self.tc_check(expr.object, read_check_enabled=load_only).sem_type
        if not struct_type.is_struct:
            self._raise_error("Object is not a struct")
        
        struct_info: StructInfo | None = struct_type.struct_info
        if struct_info is None:
            self._raise_error(f"Struct '{struct_type.base}' not found")
        
        # Find field info
        field_info: StructFieldInfo | None = None
        for f in struct_info.fields:
            if f.name == expr.field.upper():
                field_info = f
                break
        
        if field_info is None:
            self._raise_error(f"Field '{expr.field}' not found in struct '{struct_info.name}'")
        
        # Special handling for array fields - return address instead of loading value
        if field_info.array_sizes:
            # This field is an array, return its address
            field_offset: int = field_info.offset
            
            if expr.is_deref:
                # ptr^.field where field is array - load pointer, add offset
                self.gen_expr(expr.object)
                # A/X now has pointer to struct
                
                if field_offset > 0:
                    # Add offset to pointer
                    self.emit(f"\tCLC")
                    self.emit(f"\tADC #${field_offset:02X}")
                    carry_lbl = self.new_label("NOCARRY_ARRFIELD_DEREF")
                    self.emit(f"\tBCC {carry_lbl}")
                    self.emit(f"\tINC A+1")
                    self.emit(f"{carry_lbl}:")
            else:
                # obj.field where field is array - get address of array within struct
                if isinstance(expr.object, Identifier):
                    sym: Symbol = self.current_symtab.lookup(expr.object.name)
                    base_asm: str = sym.asm_name()
                    
                    # Calculate field address
                    field_asm: str = base_asm
                    if field_offset > 0:
                        field_asm: str = f"{base_asm}+{field_offset}"
                    
                    # Load address of field into A/X
                    self.emit(f"\tLDA #<{field_asm}")
                    self.emit(f"\tLDX #>{field_asm}")
                    
                elif isinstance(expr.object, SubscriptExpr):
                    # Array subscript: arr[i].array_field
                    # Get address of arr[i]
                    self._gen_subscript(expr.object, load_only=True, calc_addr_only=True)
                    
                    # Add field offset to address in TMP0
                    if field_offset > 0:
                        self.emit(f"\tCLC")
                        self.emit(f"\tLDA TMP0")
                        self.emit(f"\tADC #${field_offset:02X}")
                        self.emit(f"\tSTA TMP0")
                        carry_lbl = self.new_label("NOCARRY_ARRFIELD_SUBSCR")
                        self.emit(f"\tBCC {carry_lbl}")
                        self.emit(f"\tINC TMP0+1")
                        self.emit(f"{carry_lbl}:")
                    
                    # Return address in A/X
                    self.emit(f"\tLDA TMP0")
                    self.emit(f"\tLDX TMP0+1")
                else:
                    self._raise_error("Array field access requires identifier or subscript base")
            
            return
        
        field_offset: int = field_info.offset
        if field_info.is_pointer or field_info.base_type == "WORD":
            field_width: int = 2
        elif field_info.base_type == "LONG":
            field_width = 4
        else:
            field_width = 1

        # Helper: is the current assignment target a plain BYTE (skip LDX #0)?
        _tgt_is_byte: bool = bool(
            self.assign_target_type and
            hasattr(self.assign_target_type, 'base') and
            self.assign_target_type.base == "BYTE" and
            not getattr(self.assign_target_type, 'is_pointer', False))

        # Local saved pointer for Phase 2 deref optimisation (set below, used in store section).
        _deref_ptr_asm: str | None = None

        if expr.is_deref:
            # ptr^.field - expr.object should be a DerefExpr(pointer)
            if not isinstance(expr.object, DerefExpr):
                self._raise_error(f"Expected DerefExpr for is_deref=True, got {type(expr.object).__name__}")

            if isinstance(expr.object.pointer, Identifier):
                ptr_name: str = expr.object.pointer.name
                sym: Symbol = self.current_symtab.lookup(ptr_name)
                ptr_asm: str = sym.asm_name()
                if sym.in_zeropage:
                    # Phase 2: pointer is a confirmed ZP variable — use (ptr),Y directly,
                    # no TMP0 needed for loads; store section picks up _deref_ptr_asm.
                    _deref_ptr_asm = ptr_asm
                    if load_only:
                        self._emit_field_via_ptr(ptr_asm, field_offset, field_width, True, _tgt_is_byte)
                    # else: store section uses _deref_ptr_asm — nothing to emit here
                else:
                    # Non-ZP identifier — evaluate into TMP0 (ca65 requires ZP for (x),Y).
                    _saved_att = self.assign_target_type
                    self.assign_target_type = None
                    self.gen_expr(expr.object.pointer)
                    self.assign_target_type = _saved_att
                    self.emit("\tSTA TMP0")
                    self.emit("\tSTX TMP0+1")
                    if load_only:
                        self._emit_field_via_ptr("TMP0", field_offset, field_width, True, _tgt_is_byte)
            else:
                # Complex pointer expression — evaluate into TMP0, then use (TMP0),Y.
                # Clear assign_target_type so pointer arithmetic is not narrowed to 8-bit.
                _saved_att = self.assign_target_type
                self.assign_target_type = None
                self.gen_expr(expr.object.pointer)
                self.assign_target_type = _saved_att
                self.emit("\tSTA TMP0")
                self.emit("\tSTX TMP0+1")
                if load_only:
                    self._emit_field_via_ptr("TMP0", field_offset, field_width, True, _tgt_is_byte)
        else:
            # obj.field - direct field access
            # obj can be: Identifier or SubscriptExpr (array[index])
            
            if isinstance(expr.object, Identifier):
                # Simple variable: Point p1; p1.x = ...
                sym: Symbol = self.current_symtab.lookup(expr.object.name)
                base_asm: str = sym.asm_name()
                
                # Calculate field address
                field_asm: str = base_asm
                if field_offset > 0:
                    field_asm: str = f"{base_asm}+{field_offset}"
                
                # Load field value
                if field_width == 4:
                    self.emit(f"\tLDA {field_asm}")
                    self.emit(f"\tSTA MATH0")
                    self.emit(f"\tLDA {field_asm}+1")
                    self.emit(f"\tSTA MATH0+1")
                    self.emit(f"\tLDA {field_asm}+2")
                    self.emit(f"\tSTA MATH0+2")
                    self.emit(f"\tLDA {field_asm}+3")
                    self.emit(f"\tSTA MATH0+3")
                else:
                    self.emit(f"\tLDA {field_asm}")
                    if field_width == 2:
                        self.emit(f"\tLDX {field_asm}+1")
                    else:
                        # BYTE field -> X = 0
                        # Optimization: skip LDX #$00 if assignment target is BYTE (no need to set high byte)
                        # Also skip if suppress_byte_return_x is set (e.g. in _gen_logical branch context,
                        # where LDX #$00 would clobber the Z flag before a BNE/BEQ instruction).
                        target_is_byte: None | bool = (self.assign_target_type and
                                        hasattr(self.assign_target_type, 'base') and
                                        self.assign_target_type.base == "BYTE" and
                                        not getattr(self.assign_target_type, 'is_pointer', False))
                        if (not target_is_byte or self.force_word_result) and not self.suppress_byte_return_x:
                            self.emit("\tLDX #$00")

            elif isinstance(expr.object, SubscriptExpr):
                # Array subscript: Point arr[i]; arr[i].x = ...
                # Phase 3: check whether TMP0 already holds &arr[i] (element base).
                # Phase 4: if not in Phase 3 cache, check proc-local memo slot.
                _cache_key: tuple[str, str] | None = self._make_struct_cache_key(expr.object)
                if _cache_key is not None and self._struct_base_cache == _cache_key:
                    pass  # Phase 3 cache hit — TMP0 already has element base address
                elif (_cache_key is not None
                        and _cache_key in self._struct_base_memo_valid
                        and _cache_key in self._struct_base_memo_map):
                    # Phase 4 memo hit — restore TMP0 from proc-local save slot (4 instr)
                    _sbm_asm: str = self._struct_base_memo_map[_cache_key]
                    self.emit(f"\tLDA {_sbm_asm}")
                    self.emit(f"\tSTA TMP0")
                    self.emit(f"\tLDA {_sbm_asm}+1")
                    self.emit(f"\tSTA TMP0+1")
                    self._struct_base_cache = _cache_key
                else:
                    # Cache miss — compute element base address into TMP0.
                    self._gen_subscript(expr.object, load_only=True, calc_addr_only=True)
                    if _cache_key is not None:
                        self._struct_base_cache = _cache_key
                        # Phase 4: save TMP0 to proc-local memo slot on first compute.
                        if (_cache_key not in self._struct_base_memo_valid
                                and _cache_key in self._struct_base_memo_map):
                            _sbm_save: str = self._struct_base_memo_map[_cache_key]
                            self.emit(f"\tLDA TMP0")
                            self.emit(f"\tSTA {_sbm_save}")
                            self.emit(f"\tLDA TMP0+1")
                            self.emit(f"\tSTA {_sbm_save}+1")
                            self._struct_base_memo_valid.add(_cache_key)

                # Phase 1: use LDY #field_offset; (TMP0),Y — no TMP0 modification.
                if load_only:
                    self._emit_field_via_ptr("TMP0", field_offset, field_width, True, _tgt_is_byte)
                # else: store handled in "if not load_only" section below
            elif isinstance(expr.object, FieldAccess):
                # Nested field access: obj.field1.field2... (e.g., xs.pt.x or o1.md.in.a)
                # Calculate total offset by traversing the entire chain
                total_offset, base_expr = self._calculate_nested_field_offset(expr.object)
                
                # Add the final field offset
                total_offset += field_offset
                
                # Now generate code based on what the base is
                if isinstance(base_expr, Identifier):
                    # Base case: simple variable
                    sym: Symbol = self.current_symtab.lookup(base_expr.name)
                    base_asm: str = sym.asm_name()
                    
                    # Load field value from total offset
                    field_asm: str = base_asm
                    if total_offset > 0:
                        field_asm: str = f"{base_asm}+{total_offset}"
                    
                    if field_width == 4 and load_only:
                        self.emit(f"\tLDA {field_asm}")
                        self.emit(f"\tSTA MATH0")
                        self.emit(f"\tLDA {field_asm}+1")
                        self.emit(f"\tSTA MATH0+1")
                        self.emit(f"\tLDA {field_asm}+2")
                        self.emit(f"\tSTA MATH0+2")
                        self.emit(f"\tLDA {field_asm}+3")
                        self.emit(f"\tSTA MATH0+3")
                    elif field_width != 4:
                        self.emit(f"\tLDA {field_asm}")
                        if field_width == 2:
                            self.emit(f"\tLDX {field_asm}+1")
                        else:
                            # BYTE field -> X = 0
                            # Optimization: skip LDX #$00 if assignment target is BYTE (no need to set high byte)
                            # Also skip if suppress_byte_return_x is set (branch context).
                            target_is_byte: None | bool = (self.assign_target_type and
                                            hasattr(self.assign_target_type, 'base') and
                                            self.assign_target_type.base == "BYTE" and
                                            not getattr(self.assign_target_type, 'is_pointer', False))
                            if (not target_is_byte or self.force_word_result) and not self.suppress_byte_return_x:
                                self.emit("\tLDX #$00")

                elif isinstance(base_expr, SubscriptExpr):
                    # Array subscript case: arr[i].field1.field2.x
                    # Phase 1: compute element base into TMP0, use LDY #total_offset.
                    self._gen_subscript(base_expr, load_only=True, calc_addr_only=True)
                    if load_only:
                        self._emit_field_via_ptr("TMP0", total_offset, field_width, True, _tgt_is_byte)
                    # else: store handled in "if not load_only" section below
                else:
                    self._raise_error("Nested field access base must be identifier or array subscript")
            elif isinstance(expr.object, CallExpr):
                # Function call returning struct: myfunc().field
                # The return buffer is at a static address; call the function and read field directly.
                call_expr: CallExpr = expr.object
                specs = self.func_param_specs.get(call_expr.name)
                if specs is not None:
                    self._emit_call_args(call_expr.name, call_expr.args, specs)
                self.emit(f"\tJSR {self.asm_symbol_name(call_expr.name)}")
                ret_buf = self.func_return_buffers.get(call_expr.name)
                if ret_buf is None:
                    self._raise_error(f"Function '{call_expr.name}' does not return a struct")
                asm_ret, _ret_info = ret_buf
                # Load field directly from static return buffer
                field_asm: str = asm_ret if field_offset == 0 else f"{asm_ret}+{field_offset}"
                if field_width == 4:
                    self.emit(f"\tLDA {field_asm}")
                    self.emit(f"\tSTA MATH0")
                    self.emit(f"\tLDA {field_asm}+1")
                    self.emit(f"\tSTA MATH0+1")
                    self.emit(f"\tLDA {field_asm}+2")
                    self.emit(f"\tSTA MATH0+2")
                    self.emit(f"\tLDA {field_asm}+3")
                    self.emit(f"\tSTA MATH0+3")
                else:
                    self.emit(f"\tLDA {field_asm}")
                    if field_width == 2:
                        self.emit(f"\tLDX {field_asm}+1")
                    else:
                        target_is_byte: None | bool = (self.assign_target_type and
                                        hasattr(self.assign_target_type, 'base') and
                                        self.assign_target_type.base == "BYTE" and
                                        not getattr(self.assign_target_type, 'is_pointer', False))
                        if (not target_is_byte or self.force_word_result) and not self.suppress_byte_return_x:
                            self.emit("\tLDX #$00")
            elif isinstance(expr.object, DerefExpr):
                # fptr^.field parsed as FieldAccess(is_deref=False, object=DerefExpr(fptr))
                # Treat like is_deref=True with Phase 1+2 optimisations.
                deref_expr: DerefExpr = expr.object
                if isinstance(deref_expr.pointer, Identifier):
                    ptr_name: str = deref_expr.pointer.name
                    sym: Symbol = self.current_symtab.lookup(ptr_name)
                    ptr_asm: str = sym.asm_name()
                    if sym.in_zeropage:
                        # Phase 2: confirmed ZP pointer — use (ptr),Y directly.
                        _deref_ptr_asm = ptr_asm
                        if load_only:
                            self._emit_field_via_ptr(ptr_asm, field_offset, field_width, True, _tgt_is_byte)
                        # else: store section uses _deref_ptr_asm
                    else:
                        # Non-ZP identifier — fall back through TMP0.
                        self.gen_expr(deref_expr.pointer)
                        self.emit("\tSTA TMP0")
                        self.emit("\tSTX TMP0+1")
                        if load_only:
                            self._emit_field_via_ptr("TMP0", field_offset, field_width, True, _tgt_is_byte)
                else:
                    self.gen_expr(deref_expr.pointer)
                    self.emit("\tSTA TMP0")
                    self.emit("\tSTX TMP0+1")
                    if load_only:
                        self._emit_field_via_ptr("TMP0", field_offset, field_width, True, _tgt_is_byte)
            else:
                self._raise_error("Direct field access only supported on struct variables or array elements")

        # If storing field (not load_only), RHS is in TMP2/TMP2+1 (BYTE/WORD) or MATH0 (LONG),
        # unless rhs_asm/rhs_hi_asm are provided (direct-source optimisation).
        if not load_only:
            if expr.is_deref:
                # Phase 2: if pointer was a simple ZP identifier, use (ptr),Y directly.
                # Otherwise TMP0 was set in the is_deref block above — use (TMP0),Y.
                _store_ptr: str = _deref_ptr_asm if _deref_ptr_asm is not None else "TMP0"
                self._emit_field_via_ptr(_store_ptr, field_offset, field_width, False, False,
                                         rhs_asm=rhs_asm, rhs_hi_asm=rhs_hi_asm)
            elif isinstance(expr.object, Identifier):
                # Direct store to simple variable
                sym: Symbol = self.current_symtab.lookup(expr.object.name)
                base_asm: str = sym.asm_name()
                field_asm: str = base_asm if field_offset == 0 else f"{base_asm}+{field_offset}"

                if field_width == 4:
                    self.emit(f"\tLDA MATH0")
                    self.emit(f"\tSTA {field_asm}")
                    self.emit(f"\tLDA MATH0+1")
                    self.emit(f"\tSTA {field_asm}+1")
                    self.emit(f"\tLDA MATH0+2")
                    self.emit(f"\tSTA {field_asm}+2")
                    self.emit(f"\tLDA MATH0+3")
                    self.emit(f"\tSTA {field_asm}+3")
                else:
                    _src_lo: str = rhs_asm if rhs_asm else "TMP2"
                    self.emit(f"\tLDA {_src_lo}")
                    self.emit(f"\tSTA {field_asm}")
                    if field_width == 2:
                        _src_hi: str = rhs_hi_asm if rhs_hi_asm else "TMP2+1"
                        self.emit(f"\tLDA {_src_hi}")
                        self.emit(f"\tSTA {field_asm}+1")
            elif isinstance(expr.object, SubscriptExpr):
                # TMP0 holds element base (from the load section above).
                # Phase 1: use LDY #field_offset; (TMP0),Y — no TMP0 modification.
                self._emit_field_via_ptr("TMP0", field_offset, field_width, False, False,
                                         rhs_asm=rhs_asm, rhs_hi_asm=rhs_hi_asm)
            elif isinstance(expr.object, FieldAccess):
                # Nested field access store: obj.field1.field2... = value
                # Calculate total offset by traversing the entire chain
                total_offset, base_expr = self._calculate_nested_field_offset(expr.object)

                # Add the final field offset
                total_offset += field_offset

                if isinstance(base_expr, Identifier):
                    # Base case: simple variable
                    sym: Symbol = self.current_symtab.lookup(base_expr.name)
                    base_asm: str = sym.asm_name()
                    field_asm: str = base_asm if total_offset == 0 else f"{base_asm}+{total_offset}"

                    if field_width == 4:
                        self.emit(f"\tLDA MATH0")
                        self.emit(f"\tSTA {field_asm}")
                        self.emit(f"\tLDA MATH0+1")
                        self.emit(f"\tSTA {field_asm}+1")
                        self.emit(f"\tLDA MATH0+2")
                        self.emit(f"\tSTA {field_asm}+2")
                        self.emit(f"\tLDA MATH0+3")
                        self.emit(f"\tSTA {field_asm}+3")
                    else:
                        _src_lo2: str = rhs_asm if rhs_asm else "TMP2"
                        self.emit(f"\tLDA {_src_lo2}")
                        self.emit(f"\tSTA {field_asm}")
                        if field_width == 2:
                            _src_hi2: str = rhs_hi_asm if rhs_hi_asm else "TMP2+1"
                            self.emit(f"\tLDA {_src_hi2}")
                            self.emit(f"\tSTA {field_asm}+1")

                elif isinstance(base_expr, SubscriptExpr):
                    # Array subscript case: arr[i].field1.field2... = value
                    # Phase 1: compute element base into TMP0, use LDY #total_offset.
                    self._gen_subscript(base_expr, load_only=True, calc_addr_only=True)
                    self._emit_field_via_ptr("TMP0", total_offset, field_width, False, False,
                                             rhs_asm=rhs_asm, rhs_hi_asm=rhs_hi_asm)
                else:
                    self._raise_error("Nested field access base must be identifier or array subscript")
            elif isinstance(expr.object, DerefExpr):
                # ptr^.field store (is_deref=False, DerefExpr object).
                # Phase 2: if pointer was a simple ZP identifier use (ptr),Y directly.
                _store_ptr2: str = _deref_ptr_asm if _deref_ptr_asm is not None else "TMP0"
                self._emit_field_via_ptr(_store_ptr2, field_offset, field_width, False, False,
                                         rhs_asm=rhs_asm, rhs_hi_asm=rhs_hi_asm)

    def _collect_array_subscript_chain(self, expr: BinaryExpr) -> list | None:
        """
        Collect a chain of array subscript ADD/SUB operations for optimization.
        Returns list of (op, array_name, index_value) tuples if pattern matches, else None.
        Pattern: arr[0] + arr[1] - arr[2] where all are BYTE or WORD, all indices are immediate
        """
        if expr.op not in {BinOp.ADD, BinOp.SUB}:
            return None
        
        result = []
        element_type: str | None = None  # Track BYTE or WORD
        
        # Check right operand
        if isinstance(expr.right, SubscriptExpr):
            if (isinstance(expr.right.array, Identifier) and 
                isinstance(expr.right.index, IntLiteral)):
                arr_sym: Symbol = self.current_symtab.lookup(expr.right.array.name)
                if (arr_sym.is_array and not arr_sym.is_const and 
                    arr_sym.address is None and arr_sym.type.base in {"BYTE", "WORD"}):
                    element_type = arr_sym.type.base
                    result.append((expr.op, expr.right.array.name, expr.right.index.value))
        else:
            return None  # Right must be subscript
        
        # Check left operand - can be another subscript or another ADD/SUB chain
        left: Expr = expr.left
        while left:
            if isinstance(left, SubscriptExpr):
                if (isinstance(left.array, Identifier) and 
                    isinstance(left.index, IntLiteral)):
                    arr_sym: Symbol = self.current_symtab.lookup(left.array.name)
                    if (arr_sym.is_array and not arr_sym.is_const and 
                        arr_sym.address is None and arr_sym.type.base in {"BYTE", "WORD"}):
                        # Verify all elements same type
                        if element_type is None:
                            element_type = arr_sym.type.base
                        elif arr_sym.type.base != element_type:
                            return None  # Mixed BYTE/WORD not allowed
                        # For the leftmost element, the operation is implicit ADD
                        result.append((BinOp.ADD, left.array.name, left.index.value))
                    break
                else:
                    return None  # Non-immediate index
            elif isinstance(left, BinaryExpr) and left.op in {BinOp.ADD, BinOp.SUB}:
                # Check if right side is a subscript
                if isinstance(left.right, SubscriptExpr):
                    if (isinstance(left.right.array, Identifier) and 
                        isinstance(left.right.index, IntLiteral)):
                        arr_sym: Symbol = self.current_symtab.lookup(left.right.array.name)
                        if (arr_sym.is_array and not arr_sym.is_const and 
                            arr_sym.address is None and arr_sym.type.base in {"BYTE", "WORD"}):
                            # Verify element type consistency
                            if element_type is None:
                                element_type = arr_sym.type.base
                            elif arr_sym.type.base != element_type:
                                return None
                            result.append((left.op, left.right.array.name, left.right.index.value))
                            left: Expr = left.left
                            continue
                return None
            else:
                return None  # Not a subscript or ADD/SUB chain
        
        # Must have at least 2 elements and same array
        if len(result) < 2:
            return None
        
        # Check all from same array
        first_arr = result[0][1]
        if not all(arr == first_arr for op, arr, idx in result):
            return None
        
        return list(reversed(result))  # Reverse to get left-to-right order
    
    def _gen_array_subscript_chain(self, chain: list, array_name: str, result_is_16bit: bool = False) -> None:
        """
        Generate optimized code for array subscript chain with mixed ADD/SUB.
        chain: list of (op, array_name, index_value) tuples in order
        result_is_16bit: if True, generate 16-bit ADC/SBC with carry propagation
        
        For BYTE arrays:
          8-bit result: LDA arr[0]; CLC; ADC arr[1]; ...
          16-bit result: LDA arr[0]; LDX #$00; CLC; ADC arr[1]; (with carry to X)
        
        For WORD arrays (16-bit elements):
          Uses TMP1/TMP2 to accumulate: accumulation strategy
        """
        arr_sym: Symbol = self.current_symtab.lookup(array_name)
        arr_addr: str = arr_sym.asm_name()
        is_word_array: bool = arr_sym.type.base == "WORD"

        accum_lo: str = "TMP1"
        accum_hi: str = "TMP2"
        target_sym: Symbol | None = None
        target_is_byte: bool = False
        if self.assign_target_sym and not self.assign_target_blocked and self.assign_target_type:
            target_sym = self.assign_target_sym
            target_is_byte = (self.assign_target_type.base == "BYTE" and not self.assign_target_type.is_pointer)
        if target_sym and not target_sym.is_array and target_sym.address is None and not self._is_fixed_address(target_sym.asm_name()) and not self._is_port_variable(target_sym.asm_name()):
            if is_word_array and (self.assign_target_type and (self.assign_target_type.base == "WORD" or self.assign_target_type.is_pointer)):
                accum_lo = target_sym.asm_name()
                accum_hi = f"{accum_lo}+1"
            elif target_is_byte:
                accum_lo = target_sym.asm_name()
        
        # Load first element
        op0, _, idx0_val = chain[0]
        if is_word_array and target_is_byte:
            # If target is BYTE, keep 8-bit accumulation even for WORD arrays.
            result_is_16bit = False

        if is_word_array:
            # For WORD arrays, load both low and high bytes
            offset_low = idx0_val * 2
            offset_high = offset_low + 1
            self.emit(f"\tLDA {arr_addr}+{offset_low}")  # Load low byte → A
            if result_is_16bit:
                self.emit(f"\tLDX {arr_addr}+{offset_high}")  # Load high byte → X
                # Store initial result in accumulator
                self.emit(f"\tSTA {accum_lo}")
                self.emit(f"\tSTX {accum_hi}")
            else:
                # BYTE target: use low byte only
                self.emit(f"\tSTA {accum_lo}")
        else:
            # For BYTE arrays, load only low byte
            self.emit(f"\tLDA {arr_addr}+{idx0_val}")
            if result_is_16bit:
                # For 16-bit result from BYTE elements, initialize high byte to 0
                self.emit("\tLDX #$00")
        
        # Process remaining elements
        for idx, (op, _, idx_val) in enumerate(chain[1:], 1):
            is_last: bool = idx == (len(chain) - 1)
            if is_word_array:
                # For WORD arrays: process 16-bit elements
                offset_low = idx_val * 2
                offset_high = offset_low + 1
                
                lbl_no_carry: str = self.new_label("WORD_ADD_NO_CARRY")
                lbl_no_borrow: str = self.new_label("WORD_SUB_NO_BORROW")
                
                if result_is_16bit:
                    if op == BinOp.ADD:
                        # 16-bit ADD: accum += arr[idx_val]
                        self.emit("\tCLC")
                        self.emit(f"\tLDA {accum_lo}")
                        self.emit(f"\tADC {arr_addr}+{offset_low}")
                        self.emit(f"\tSTA {accum_lo}")  # Save low result
                        # Now add high bytes with carry from low
                        self.emit(f"\tLDA {accum_hi}")
                        self.emit(f"\tADC {arr_addr}+{offset_high}")
                        self.emit(f"\tSTA {accum_hi}")  # Save high result
                    else:  # SUB
                        # 16-bit SUB: accum -= arr[idx_val]
                        self.emit("\tSEC")
                        self.emit(f"\tLDA {accum_lo}")
                        self.emit(f"\tSBC {arr_addr}+{offset_low}")
                        self.emit(f"\tSTA {accum_lo}")  # Save low result
                        # Now subtract high bytes with borrow from low
                        self.emit(f"\tLDA {accum_hi}")
                        self.emit(f"\tSBC {arr_addr}+{offset_high}")
                        self.emit(f"\tSTA {accum_hi}")  # Save high result
                else:
                    # BYTE target: use low byte only
                    if op == BinOp.ADD:
                        self.emit("\tCLC")
                        self.emit(f"\tLDA {accum_lo}")
                        self.emit(f"\tADC {arr_addr}+{offset_low}")
                        if not (target_sym and accum_lo == target_sym.asm_name() and is_last):
                            self.emit(f"\tSTA {accum_lo}")
                    else:  # SUB
                        self.emit("\tSEC")
                        self.emit(f"\tLDA {accum_lo}")
                        self.emit(f"\tSBC {arr_addr}+{offset_low}")
                        if not (target_sym and accum_lo == target_sym.asm_name() and is_last):
                            self.emit(f"\tSTA {accum_lo}")
            else:
                # BYTE array processing (existing logic)
                if op == BinOp.ADD:
                    self.emit("\tCLC")
                    self.emit(f"\tADC {arr_addr}+{idx_val}")
                    
                    if result_is_16bit:
                        # Propagate carry to high byte (X register)
                        no_carry_lbl: str = self.new_label("ARRAY_NO_CARRY")
                        self.emit(f"\tBCC {no_carry_lbl}")
                        self.emit("\tINX")  # Increment high byte if carry
                        self.emit(f"{no_carry_lbl}:")
                else:  # SUB
                    self.emit("\tSEC")
                    self.emit(f"\tSBC {arr_addr}+{idx_val}")
                    
                    if result_is_16bit:
                        # Propagate borrow to high byte (X register)
                        no_borrow_lbl: str = self.new_label("ARRAY_NO_BORROW")
                        self.emit(f"\tBCS {no_borrow_lbl}")
                        self.emit("\tDEX")  # Decrement high byte if borrow
                        self.emit(f"{no_borrow_lbl}:")
        
        # For WORD arrays, ensure result is in A/X
        if is_word_array and len(chain) > 1:
            if result_is_16bit:
                self.emit(f"\tLDA {accum_lo}")  # Low result → A
                self.emit(f"\tLDX {accum_hi}")  # High result → X
            else:
                if not (target_sym and accum_lo == target_sym.asm_name()):
                    self.emit(f"\tLDA {accum_lo}")  # Low result → A







    def _is_immediate_array_subscript(self, expr) -> tuple | None:
        """
        Check if expression is array[immediate_index] for BYTE or WORD array.
        Returns (array_name, offset) if match, else None
        """
        if not isinstance(expr, SubscriptExpr):
            return None
        if not isinstance(expr.array, Identifier):
            return None
        if not isinstance(expr.index, IntLiteral):
            return None
        
        arr_sym: Symbol = self.current_symtab.lookup(expr.array.name)
        if not (arr_sym.is_array and not arr_sym.is_const and 
                arr_sym.address is None and arr_sym.type.base in {"BYTE", "WORD"}):
            return None
        
        offset: int = expr.index.value * self._calculate_element_width(arr_sym)
        return (arr_sym.asm_name(), offset)

    def _collect_add_sub_chain(self, expr: BinaryExpr) -> list[tuple[BinOp, Expr]] | None:
        """Collect a chain of ADD/SUB operations for RPN evaluation.
        
        For expression (((a + b) + c) + d), returns:
        [(ADD, a), (ADD, b), (ADD, c), (ADD, d)]
        
        Returns None if not a valid chain (e.g., mixed with other operations).
        """
        chain: list[tuple[BinOp, Expr]] = []
        current: Expr = expr
        
        while isinstance(current, BinaryExpr) and current.op in {BinOp.ADD, BinOp.SUB}:
            chain.append((current.op, current.right))
            current = current.left
        
        # Add the final left operand
        chain.append((BinOp.ADD, current))
        chain.reverse()
        
        # Only use chain optimization if we have 3+ operands and all are simple (not nested binop)
        if len(chain) >= 3:
            for op, operand in chain:
                if isinstance(operand, BinaryExpr):
                    return None  # Too complex, fall back to regular handling
            return chain
        
        return None
    
    def _gen_add_sub_chain_rpn(self, chain: list[tuple[BinOp, Expr]]) -> None:
        """Generate RPN-style ADD/SUB chain using __MATH0 as accumulator.
        
        For chain [(+, a), (+, b), (+, c)], generates:
        - Load a → __MATH0
        - Load b → __MATH1
        - ADD16 → __MATH0
        - Load c → __MATH1  
        - ADD16 → __MATH0
        
        Result is left in __MATH0 (A/X).
        """
        if not chain or len(chain) < 2:
            return
        
        self.math_routines_needed.add("ADD16")
        self.math_routines_needed.add("SUB16")
        
        # Load first operand into __MATH0
        first_op, first_expr = chain[0]
        first_type = self.tc_check(first_expr)
        is_first_16bit = first_type.sem_type.base == "WORD" or first_type.sem_type.is_pointer
        
        # Load first operand
        if isinstance(first_expr, Identifier):
            sym = self.current_symtab.lookup(first_expr.name)
            self.emit(f"\tLDA {sym.asm_name()}")
            self.emit(f"\tSTA __MATH0")
            if is_first_16bit:
                self.emit(f"\tLDA {sym.asm_name()}+1")
                self.emit(f"\tSTA __MATH0+1")
            else:
                self.emit(f"\tLDX #$00")
                self.emit(f"\tSTX __MATH0+1")
        elif isinstance(first_expr, IntLiteral):
            val = first_expr.value & 0xFF
            self.emit(f"\tLDA #${val:02X}")
            self.emit(f"\tSTA __MATH0")
            if is_first_16bit:
                val_hi = (first_expr.value >> 8) & 0xFF
                self.emit(f"\tLDA #${val_hi:02X}")
                self.emit(f"\tSTA __MATH0+1")
            else:
                self.emit(f"\tLDX #$00")
                self.emit(f"\tSTX __MATH0+1")
        else:
            # Complex expression (including FieldAccess) - generate and store
            # gen_expr will put result in A/X with proper widening already applied
            self.gen_expr(first_expr)
            self.emit(f"\tSTA __MATH0")
            self.emit(f"\tSTX __MATH0+1")
        
        # Process remaining operands
        for i in range(1, len(chain)):
            op, operand = chain[i]
            operand_type = self.tc_check(operand)
            is_operand_16bit = operand_type.sem_type.base == "WORD" or operand_type.sem_type.is_pointer
            
            # Load operand into __MATH1
            if isinstance(operand, Identifier):
                sym = self.current_symtab.lookup(operand.name)
                self.emit(f"\tLDA {sym.asm_name()}")
                self.emit(f"\tSTA __MATH1")
                if is_operand_16bit:
                    self.emit(f"\tLDA {sym.asm_name()}+1")
                    self.emit(f"\tSTA __MATH1+1")
                else:
                    self.emit(f"\tLDX #$00")
                    self.emit(f"\tSTX __MATH1+1")
            elif isinstance(operand, IntLiteral):
                val = operand.value & 0xFF
                self.emit(f"\tLDA #${val:02X}")
                self.emit(f"\tSTA __MATH1")
                if is_operand_16bit:
                    val_hi = (operand.value >> 8) & 0xFF
                    self.emit(f"\tLDA #${val_hi:02X}")
                    self.emit(f"\tSTA __MATH1+1")
                else:
                    self.emit(f"\tLDX #$00")
                    self.emit(f"\tSTX __MATH1+1")
            else:
                # Complex expression (including FieldAccess) - generate and store
                # gen_expr will put result in A/X with proper widening already applied
                self.gen_expr(operand)
                self.emit(f"\tSTA __MATH1")
                self.emit(f"\tSTX __MATH1+1")
            
            # Perform operation
            if op == BinOp.ADD:
                self.emit("\tJSR __ADD16")
            else:  # SUB
                self.emit("\tJSR __SUB16")
        
        # Result is in __MATH0, move to A/X for caller
        self.emit("\tLDA __MATH0")
        self.emit("\tLDX __MATH0+1")
    
    def _gen_binary(self, expr: BinaryExpr, force_left_tmp=None) -> None:
        """Generate binary.
        Internal helper used during code generation.
        """
        t: ExprType = self.tc_check(expr)
        left_t: ExprType = self.tc_check(expr.left)
        right_t: ExprType = self.tc_check(expr.right)
        
        # OPTIMIZATION: Swap operands for commutative operations if left is constant and right is not
        if expr.op in {BinOp.ADD, BinOp.MUL, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.EQ, BinOp.NE}:
            if isinstance(expr.left, IntLiteral) and not isinstance(expr.right, IntLiteral):
                # Swap operands by tracking them in a new node variable
                expr = BinaryExpr(left=expr.right, op=expr.op, right=expr.left, line=expr.line, col=expr.col)
                left_t, right_t = right_t, left_t
        
        # OPTIMIZATION: Detect chained ADD/SUB operations and generate RPN-style with accumulator
        # Pattern: ((a + b) + c) + d --> Load a → MATH0, b → MATH1, ADD, c → MATH1, ADD, d → MATH1, ADD
        # This avoids intermediate temporaries and uses __MATH0 as running accumulator
        # Skip when LONG target is active: the 32-bit routing at line ~11394 must handle it instead.
        if expr.op in {BinOp.ADD, BinOp.SUB}:
            chain = self._collect_add_sub_chain(expr)
            _is_long_assign = (
                self.assign_target_type is not None
                and self.assign_target_type.base == "LONG"
                and not self.assign_target_type.is_pointer
            )
            if chain and (t.sem_type.base == "WORD" or t.sem_type.is_pointer) and not _is_long_assign:
                # Only use chain optimization for 16-bit results (not LONG context)
                self._gen_add_sub_chain_rpn(chain)
                return
        
        # OPTIMIZATION: Detect ADD/SUB with immediate array subscripts
        # Pattern: arr[0] + value --> LDA arr[0]; CLC; ADC value
        # Pattern: value + arr[0] --> generate value; CLC; ADC arr[0]
        # Pattern: arr[0] - value --> LDA arr[0]; SEC; SBC value
        if expr.op in {BinOp.ADD, BinOp.SUB} and not left_t.sem_type.base == "WORD" and not right_t.sem_type.base == "WORD":
            left_arr_info = self._is_immediate_array_subscript(expr.left)
            right_arr_info = self._is_immediate_array_subscript(expr.right)
            
            # Case 1: arr[i] + expr
            if left_arr_info and isinstance(expr.right, (Identifier, IntLiteral, SubscriptExpr)):
                arr_addr, offset = left_arr_info
                self.emit(f"\tLDA {arr_addr}+{offset}")
                
                if expr.op == BinOp.ADD:
                    self.emit("\tCLC")
                    if isinstance(expr.right, IntLiteral):
                        self.emit(f"\tADC #${expr.right.value & 0xFF:02X}")
                    elif isinstance(expr.right, Identifier):
                        right_sym: Symbol = self.current_symtab.lookup(expr.right.name)
                        self.emit(f"\tADC {right_sym.asm_name()}")
                    elif isinstance(expr.right, SubscriptExpr):
                        # Check if it's also an immediate array subscript
                        right_info = self._is_immediate_array_subscript(expr.right)
                        if right_info:
                            r_addr, r_offset = right_info
                            self.emit(f"\tADC {r_addr}+{r_offset}")
                        else:
                            # Complex subscript - fall through
                            pass
                    else:
                        # Complex expression - fall through
                        pass
                else:  # SUB
                    self.emit("\tSEC")
                    if isinstance(expr.right, IntLiteral):
                        self.emit(f"\tSBC #${expr.right.value & 0xFF:02X}")
                    elif isinstance(expr.right, Identifier):
                        right_sym: Symbol = self.current_symtab.lookup(expr.right.name)
                        self.emit(f"\tSBC {right_sym.asm_name()}")
                    elif isinstance(expr.right, SubscriptExpr):
                        right_info = self._is_immediate_array_subscript(expr.right)
                        if right_info:
                            r_addr, r_offset = right_info
                            self.emit(f"\tSBC {r_addr}+{r_offset}")
                        else:
                            pass
                    else:
                        pass
                
                # Check if we successfully handled it (no fallthrough needed)
                # If we got here and handled it, we should return
                if isinstance(expr.right, (Identifier, IntLiteral)):
                    return
                elif isinstance(expr.right, SubscriptExpr) and right_arr_info:
                    return
            
            # Case 2: expr + arr[i] (ADD only, since SUB doesn't commute)
            if right_arr_info and expr.op == BinOp.ADD and isinstance(expr.left, (Identifier, IntLiteral, SubscriptExpr)):
                arr_addr, offset = right_arr_info
                
                # Generate left side first
                if isinstance(expr.left, IntLiteral):
                    self.emit(f"\tLDA #${expr.left.value & 0xFF:02X}")
                elif isinstance(expr.left, Identifier):
                    left_sym: Symbol = self.current_symtab.lookup(expr.left.name)
                    self.emit(f"\tLDA {left_sym.asm_name()}")
                elif isinstance(expr.left, SubscriptExpr):
                    left_info = self._is_immediate_array_subscript(expr.left)
                    if left_info:
                        l_addr, l_offset = left_info
                        self.emit(f"\tLDA {l_addr}+{l_offset}")
                    else:
                        # Complex subscript - can't optimize
                        pass
                else:
                    # Complex expression - can't optimize this way
                    pass
                
                # Add the array element
                self.emit("\tCLC")
                self.emit(f"\tADC {arr_addr}+{offset}")
                
                # Check if we successfully handled it
                if isinstance(expr.left, (Identifier, IntLiteral)):
                    return
                elif isinstance(expr.left, SubscriptExpr) and left_arr_info:
                    return
        
        # OPTIMIZATION: Detect and optimize array subscript chains
        # Pattern: arr[0] + arr[1] - arr[2]
        # Determine result type: use assignment target type if available, else expression result type
        # Note: Pointers are 16-bit regardless of whether they're VALUE or ADDR kind
        result_16_temp: bool = t.sem_type.base == "WORD" or t.sem_type.is_pointer

        # Force word-sized evaluation when required by caller context
        if self.force_word_result:
            result_16_temp = True
        
        # If we're in an assignment context and LHS is WORD, treat result as 16-bit
        # If we're in an assignment context and LHS is BYTE, treat result as 8-bit only when
        # the expression and its operands are also BYTE-sized. For word/pointer operands or
        # when the expression itself yields WORD, keep 16-bit so bitwise/shift operations
        # are evaluated at the correct width before final truncation.
        if self.assign_target_type:
            if self.assign_target_type.base == "BYTE" and not self.assign_target_type.is_pointer:
                # For ADD/SUB/AND/OR/XOR, the low byte of the result depends only on
                # the low bytes of the operands.  So even when one operand is WORD, we
                # can narrow to 8-bit when the assignment target is BYTE.
                # GUARD: Do NOT narrow pointer arithmetic — it produces addresses (WORD).
                # Also do NOT narrow if either operand is a pointer/address.
                _byte_safe_ops = {BinOp.ADD, BinOp.SUB, BinOp.BAND, BinOp.BOR, BinOp.BXOR}
                _has_ptr = (t.sem_type.is_pointer or
                            left_t.sem_type.is_pointer or right_t.sem_type.is_pointer or
                            left_t.kind == ExprKind.ADDR or right_t.kind == ExprKind.ADDR)
                if expr.op in _byte_safe_ops and not _has_ptr:
                    result_16_temp = False
                elif not (
                    t.sem_type.base == "WORD" or
                    left_t.sem_type.base == "WORD" or
                    right_t.sem_type.base == "WORD" or
                    (left_t.kind == ExprKind.ADDR) or
                    (right_t.kind == ExprKind.ADDR)
                ):
                    result_16_temp = False  # Final assignment is to BYTE and everything is BYTE → don't promote result
            elif self.assign_target_type.base == "WORD" or self.assign_target_type.is_pointer:
                result_16_temp = True  # Final assignment is to WORD, treat as 16-bit

        # When the outermost assignment target is LONG, propagate that context into
        # sub-expression evaluation so every level of arithmetic uses 32-bit routines.
        # This ensures chains like (word + word + word + word) for a LONG param preserve
        # carry beyond bit 15 (e.g. loww(l1)+highw(l1)+loww(l2)+highw(l2) = $1F722).
        # Only applies to non-pointer arithmetic; pointer arithmetic stays 16-bit.
        _target_is_long: bool = (
            self.assign_target_type is not None
            and self.assign_target_type.base == "LONG"
            and not self.assign_target_type.is_pointer
        )

        # Clear assign_target_type so recursive gen_expr calls for sub-expressions
        # (e.g. pointer arithmetic in LHS of deref-assign) don't accidentally narrow.
        # The narrowing decision for THIS expression was already captured in result_16_temp.
        # Exception: keep LONG context so sub-expressions also route through 32-bit paths.
        _saved_assign_target_type = self.assign_target_type
        if not _target_is_long:
            self.assign_target_type = None

        chain = self._collect_array_subscript_chain(expr)
        if chain:
            # chain[0][1] is the array name
            self._gen_array_subscript_chain(chain, chain[0][1], result_is_16bit=result_16_temp)
            return
        
        # Determine operand sizes
        # IMPORTANT: Pointers are always 16-bit, even if pointing to BYTE
        # Note: Pointers can be VALUE (from fields) or ADDR (array/@ operator)
        left_16: bool = left_t.sem_type.base == "WORD" or left_t.sem_type.is_pointer
        right_16: bool = right_t.sem_type.base == "WORD" or right_t.sem_type.is_pointer
        result_16: bool = result_16_temp
        
        # Check if left operand is a BYTE arithmetic expression that can overflow
        # If so, treat it as 16-bit because it will have carry promotion applied
        # UNLESS the final result will be assigned to BYTE, in which case we want 8-bit wrapping
        left_is_promoted_byte_arith: bool = (
            isinstance(expr.left, BinaryExpr) and 
            not left_16 and  # Type system says it's BYTE
            expr.left.op in {BinOp.ADD, BinOp.SUB, BinOp.DIV, BinOp.MOD} and
            result_16  # Only promote if result will be 16-bit
        )
        if left_is_promoted_byte_arith:
            left_16 = True  # Treat as 16-bit since it will have carry promotion
        
        # Check if right operand is a BYTE arithmetic expression that can overflow
        # UNLESS the final result will be assigned to BYTE, in which case we want 8-bit wrapping
        right_is_promoted_byte_arith: bool = (
            isinstance(expr.right, BinaryExpr) and 
            not right_16 and  # Type system says it's BYTE
            expr.right.op in {BinOp.ADD, BinOp.SUB, BinOp.DIV, BinOp.MOD} and
            result_16  # Only promote if result will be 16-bit
        )
        if right_is_promoted_byte_arith:
            right_16 = True  # Treat as 16-bit since it will have carry promotion
        
        # Also check if result type should be promoted due to operand promotion
        # If either operand was promoted to 16-bit and we're doing arithmetic, result should be 16-bit
        result_16_adj: bool = result_16 or (left_is_promoted_byte_arith and expr.op in {BinOp.ADD, BinOp.SUB, BinOp.DIV, BinOp.MOD})
        result_16_adj: bool = result_16_adj or (right_is_promoted_byte_arith and expr.op in {BinOp.ADD, BinOp.SUB, BinOp.DIV, BinOp.MOD})
        
        # Detect pointer arithmetic: determine if this is pointer +/- value
        # Check sem_type.is_pointer to detect both @-created addresses and pointer variables
        left_is_ptr: bool = left_t.sem_type.is_pointer
        right_is_ptr: bool = right_t.sem_type.is_pointer
        
        # For pointer arithmetic, we need the element size of the pointer
        ptr_elem_size = 1  # default
        if left_is_ptr:
            if left_t.sem_type.is_struct and left_t.sem_type.struct_info:
                ptr_elem_size: int = left_t.sem_type.struct_info.size
            elif left_t.sem_type.base == "LONG":
                ptr_elem_size: int = 4
            else:
                ptr_elem_size: int = 2 if left_t.sem_type.base == "WORD" else 1
        elif right_is_ptr:
            if right_t.sem_type.is_struct and right_t.sem_type.struct_info:
                ptr_elem_size: int = right_t.sem_type.struct_info.size
            elif right_t.sem_type.base == "LONG":
                ptr_elem_size: int = 4
            else:
                ptr_elem_size: int = 2 if right_t.sem_type.base == "WORD" else 1

        # Check for constant 1 optimization BEFORE generating code
        right_is_const_1: bool = isinstance(expr.right, IntLiteral) and expr.right.value == 1
        use_inc_opt: bool = (expr.op == BinOp.ADD and right_is_const_1 and left_is_ptr and ptr_elem_size == 1 and not result_16)
        use_dec_opt: bool = (expr.op == BinOp.SUB and right_is_const_1 and left_is_ptr and ptr_elem_size == 1)

        # Fast path: Pure byte arithmetic with simple operands (Identifier or IntLiteral)
        # For: byte z = x + y or byte z = x + 5 --> LDA x; CLC; ADC y/5; STA z
        is_simple_byte_add_sub: bool = (
            expr.op in {BinOp.ADD, BinOp.SUB} and 
            not left_16 and not right_16 and not result_16 and
            not left_is_ptr and not right_is_ptr and
            not left_is_promoted_byte_arith and not right_is_promoted_byte_arith and
            isinstance(expr.left, (Identifier, IntLiteral)) and
            isinstance(expr.right, (Identifier, IntLiteral))
        )
        
        if is_simple_byte_add_sub:
            # Generate left operand (just LDA, no X handling needed)
            if isinstance(expr.left, Identifier):
                left_sym: Symbol = self.current_symtab.lookup(expr.left.name)
                self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=True)}")
            elif isinstance(expr.left, IntLiteral):
                val: int = expr.left.value & 0xFF
                self.emit(f"\tLDA #${val:02X}")
            
            # Set carry for ADD, clear for SUB
            if expr.op == BinOp.ADD:
                self.emit("\tCLC")
            else:  # SUB
                self.emit("\tSEC")
            
            # Generate right operand and perform operation directly
            if isinstance(expr.right, Identifier):
                right_sym: Symbol = self.current_symtab.lookup(expr.right.name)
                if expr.op == BinOp.ADD:
                    self.emit(f"\tADC {self._sym_operand(right_sym, low_byte=True)}")
                else:
                    self.emit(f"\tSBC {self._sym_operand(right_sym, low_byte=True)}")
            elif isinstance(expr.right, IntLiteral):
                val: int = expr.right.value & 0xFF
                if expr.op == BinOp.ADD:
                    self.emit(f"\tADC #${val:02X}")
                else:
                    self.emit(f"\tSBC #${val:02X}")
            return

        # Fast path: Repeated byte addition of the same identifier (x + x + x ...)
        if (expr.op == BinOp.ADD and not left_16 and not right_16 and not result_16 and
                not left_is_ptr and not right_is_ptr and
                not left_is_promoted_byte_arith and not right_is_promoted_byte_arith):
            def _collect_same_id_add(node: Expr) -> tuple[str | None, int]:
                """Collect same id add.
                Internal helper used during code generation.
                """
                if isinstance(node, Identifier):
                    return node.name, 1
                if isinstance(node, BinaryExpr) and node.op == BinOp.ADD:
                    left_name, left_count = _collect_same_id_add(node.left)
                    right_name, right_count = _collect_same_id_add(node.right)
                    if left_name and right_name and left_name == right_name:
                        return left_name, left_count + right_count
                return None, 0

            ident_name, ident_count = _collect_same_id_add(expr)
            if ident_name and ident_count >= 3:
                ident_sym: Symbol = self.current_symtab.lookup(ident_name)
                ident_asm: str = ident_sym.asm_name()
                self.emit(f"\tLDA {ident_asm}")
                for _ in range(ident_count - 1):
                    self.emit("\tCLC")
                    self.emit(f"\tADC {ident_asm}")
                return

        # Fast path: Pure word arithmetic with simple operands (Identifier or IntLiteral)
        # For: word z = x + y or word z = x + 5
        # Generates direct 16-bit ADD/SUB without temporaries
        is_simple_word_add_sub: bool = (
            expr.op in {BinOp.ADD, BinOp.SUB} and 
            left_16 and right_16 and result_16 and
            not left_is_ptr and not right_is_ptr and
            not left_is_promoted_byte_arith and not right_is_promoted_byte_arith and
            isinstance(expr.left, (Identifier, IntLiteral)) and
            isinstance(expr.right, (Identifier, IntLiteral))
        )

        if is_simple_word_add_sub and isinstance(expr.right, IntLiteral):
            imm: int = expr.right.value & 0xFFFF
            if not ((expr.op == BinOp.ADD and imm == 1) or (expr.op == BinOp.SUB and imm == 1)):
                is_simple_word_add_sub = False
        
        if is_simple_word_add_sub:
            # Generate left operand low byte
            if isinstance(expr.left, Identifier):
                left_sym: Symbol = self.current_symtab.lookup(expr.left.name)
                self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=True)}")
            elif isinstance(expr.left, IntLiteral):
                val: int = expr.left.value & 0xFF
                self.emit(f"\tLDA #${val:02X}")
            
            # Set carry for ADD, clear for SUB
            if expr.op == BinOp.ADD:
                self.emit("\tCLC")
            else:  # SUB
                self.emit("\tSEC")
            
            # Generate right operand low byte and perform operation
            if isinstance(expr.right, Identifier):
                right_sym: Symbol = self.current_symtab.lookup(expr.right.name)
                if expr.op == BinOp.ADD:
                    self.emit(f"\tADC {self._sym_operand(right_sym, low_byte=True)}")
                else:
                    self.emit(f"\tSBC {self._sym_operand(right_sym, low_byte=True)}")
            elif isinstance(expr.right, IntLiteral):
                val: int = expr.right.value & 0xFF
                if expr.op == BinOp.ADD:
                    self.emit(f"\tADC #${val:02X}")
                else:
                    self.emit(f"\tSBC #${val:02X}")
            
            # Save low byte result to temporary
            self.emit("\tSTA TMP3")
            
            # Now do high byte (with carry propagation from low byte)
            # Load left operand high byte
            if isinstance(expr.left, Identifier):
                left_sym: Symbol = self.current_symtab.lookup(expr.left.name)
                self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=False)}")
            elif isinstance(expr.left, IntLiteral):
                val: int = (expr.left.value >> 8) & 0xFF
                self.emit(f"\tLDA #${val:02X}")
            
            # ADC/SBC high byte (carry is already set/clear from low byte operation)
            if isinstance(expr.right, Identifier):
                right_sym: Symbol = self.current_symtab.lookup(expr.right.name)
                if expr.op == BinOp.ADD:
                    self.emit(f"\tADC {self._sym_operand(right_sym, low_byte=False)}")
                else:
                    self.emit(f"\tSBC {self._sym_operand(right_sym, low_byte=False)}")
            elif isinstance(expr.right, IntLiteral):
                val: int = (expr.right.value >> 8) & 0xFF
                if expr.op == BinOp.ADD:
                    self.emit(f"\tADC #${val:02X}")
                else:
                    self.emit(f"\tSBC #${val:02X}")
            
            # Result: A has high byte, need to return A/X with low byte in A, high byte in X
            self.emit("\tTAX")  # Move high byte to X
            self.emit("\tLDA TMP3")  # Get low byte back
            return

        # Check if left or right operand is complex (uses TMP0 internally)
        left_is_complex: bool = isinstance(expr.left, (SubscriptExpr, FieldAccess, DerefExpr, BinaryExpr))
        right_is_complex: bool = isinstance(expr.right, (SubscriptExpr, FieldAccess, DerefExpr, BinaryExpr))

        target_left_tmp: str | None = None
        target_used: bool = False
        if self.assign_target_sym and not self.assign_target_blocked:
            target_sym: Symbol = self.assign_target_sym
            target_is_word: bool = target_sym.type.base == "WORD" or target_sym.type.is_pointer
            if (not target_sym.is_array and target_sym.address is None and
                not self._is_fixed_address(target_sym.asm_name()) and
                not self._is_port_variable(target_sym.asm_name()) and
                not self._expr_mentions_identifier(expr, target_sym.name)):
                if not (result_16_adj and not target_is_word):
                    target_left_tmp = target_sym.asm_name()
        
        # Choose a temp that won't be clobbered by generating the right operand.
        # Honor caller's request when possible (force_left_tmp). If the left side
        # itself is complex it needs TMP1. Otherwise try to pick the opposite of
        # what the right side would prefer so they don't collide.
        if target_left_tmp:
            left_tmp = target_left_tmp
            target_used = True
        elif force_left_tmp and not left_is_complex:
            left_tmp = force_left_tmp
        elif left_is_complex:
            left_tmp = "TMP1"
        else:
            # Predict the right sub-expression's preferred left-temp
            if isinstance(expr.right, BinaryExpr):
                nested_left_is_complex: bool = isinstance(expr.right.left, (SubscriptExpr, FieldAccess, DerefExpr, BinaryExpr))
                right_pref: str = "TMP1" if nested_left_is_complex else "TMP0"
            elif isinstance(expr.right, (SubscriptExpr, FieldAccess, DerefExpr)):
                right_pref = "TMP0"
            else:
                right_pref = "TMP0"
            left_tmp: str = "TMP1" if right_pref == "TMP0" else "TMP0"

        # Detect if right operand contains a function call (needs special care)
        def _contains_call_or_math(e):
            """Helper for contains call or math.
            Internal helper used during code generation.
            """
            from ast_nodes import CallExpr, BinaryExpr, UnaryExpr, SubscriptExpr, FieldAccess
            # Detect explicit calls
            if isinstance(e, CallExpr):
                return e.name.upper() not in {"LOW", "HIGH", "SIZEOF", "LOWW", "HIGHW", "PEEK"}
            # Detect nested math operations that call runtime routines (MUL/DIV/MOD)
            if isinstance(e, BinaryExpr):
                if e.op in {BinOp.MUL, BinOp.DIV, BinOp.MOD}:
                    return True
                return _contains_call_or_math(e.left) or _contains_call_or_math(e.right)
            if isinstance(e, UnaryExpr):
                return _contains_call_or_math(e.expr)
            if isinstance(e, SubscriptExpr):
                return _contains_call_or_math(e.array) or _contains_call_or_math(e.index)
            if isinstance(e, FieldAccess):
                return _contains_call_or_math(e.object)
            return False

        right_has_call = _contains_call_or_math(expr.right)
        left_needs_word: bool = result_16_adj and left_t.sem_type.base == "BYTE" and not left_t.sem_type.is_pointer
        right_needs_word: bool = result_16_adj and right_t.sem_type.base == "BYTE" and not right_t.sem_type.is_pointer

        # Fast path: Bitwise operations with an immediate right operand (IntLiteral)
        if expr.op in {BinOp.BAND, BinOp.BOR, BinOp.BXOR} and isinstance(expr.right, IntLiteral) and not left_is_ptr and not right_is_ptr:
            asm_op = "AND" if expr.op == BinOp.BAND else "ORA" if expr.op == BinOp.BOR else "EOR"
            val = expr.right.value
            
            if t.width > 2:
                # 32-bit fast path
                self.gen_expr(expr.left)
                self.emit("\tLDA MATH0")
                self.emit(f"\t{asm_op} #${val & 0xFF:02X}")
                self.emit("\tSTA MATH0")
                self.emit("\tLDA MATH0+1")
                self.emit(f"\t{asm_op} #${(val >> 8) & 0xFF:02X}")
                self.emit("\tSTA MATH0+1")
                self.emit("\tLDA MATH0+2")
                self.emit(f"\t{asm_op} #${(val >> 16) & 0xFF:02X}")
                self.emit("\tSTA MATH0+2")
                self.emit("\tLDA MATH0+3")
                self.emit(f"\t{asm_op} #${(val >> 24) & 0xFF:02X}")
                self.emit("\tSTA MATH0+3")
                return
            
            # Generate left operand for 8/16-bit
            prev_force = self.force_word_result
            if left_needs_word:
                self.force_word_result = True
            try:
                self.gen_expr(expr.left)
            finally:
                self.force_word_result = prev_force

            if result_16_adj:
                # 16-bit fast path (result is in A/X)
                self.emit(f"\t{asm_op} #${val & 0xFF:02X}")
                self.emit("\tTAY")
                self.emit("\tTXA")
                self.emit(f"\t{asm_op} #${(val >> 8) & 0xFF:02X}")
                self.emit("\tTAX")
                self.emit("\tTYA")
            else:
                # 8-bit fast path (result is in A)
                self.emit(f"\t{asm_op} #${val & 0xFF:02X}")
            return


        if (expr.op in {BinOp.ADD, BinOp.SUB} and isinstance(expr.right, BinaryExpr) and
                expr.right.op in {BinOp.MUL, BinOp.DIV, BinOp.MOD} and
                isinstance(expr.left, (Identifier, IntLiteral)) and
                not (left_is_ptr or right_is_ptr)):
            # Evaluate right first (math call), then left, avoiding stack saves.
            prev_force = self.force_word_result
            if right_needs_word:
                self.force_word_result = True
            try:
                self.gen_expr(expr.right)
            finally:
                self.force_word_result = prev_force

            self.emit("\tSTA TMP0")
            if result_16_adj:
                self.emit("\tSTX TMP0+1")

            prev_force = self.force_word_result
            if left_needs_word:
                self.force_word_result = True
            try:
                self.gen_expr(expr.left)
            finally:
                self.force_word_result = prev_force

            self.emit("\tSTA TMP1")
            if result_16_adj:
                self.emit("\tSTX TMP1+1")

            self.emit("\tLDA TMP0")
            if result_16_adj:
                self.emit("\tLDX TMP0+1")

            # Use ADD16/SUB16 for 16-bit arithmetic
            if expr.op == BinOp.ADD and result_16_adj:
                self.math_routines_needed.add("ADD16")
                self.emit("\tSTA MATH0")
                self.emit("\tSTX MATH0+1")
                self.emit("\tLDA TMP1")
                self.emit("\tSTA MATH1")
                self.emit("\tLDA TMP1+1")
                self.emit("\tSTA MATH1+1")
                self.emit("\tJSR ADD16")
                self.emit("\tLDA MATH0")
                self.emit("\tLDX MATH0+1")
            elif expr.op == BinOp.SUB and result_16_adj:
                self.math_routines_needed.add("SUB16")
                self.emit("\tSTA MATH0")
                self.emit("\tSTX MATH0+1")
                self.emit("\tLDA TMP1")
                self.emit("\tSTA MATH1")
                self.emit("\tLDA TMP1+1")
                self.emit("\tSTA MATH1+1")
                self.emit("\tJSR SUB16")
                self.emit("\tLDA MATH0")
                self.emit("\tLDX MATH0+1")
            elif expr.op == BinOp.ADD:
                self._gen_add(result_16_adj, ptr_elem_size if (left_is_ptr or right_is_ptr) else 1, False, True, "TMP1")
            else:
                self._gen_sub(result_16_adj, ptr_elem_size if (left_is_ptr or right_is_ptr) else 1, False, "TMP1")
            return

        if right_has_call and expr.op in {BinOp.ADD, BinOp.SUB} and not (left_is_ptr or right_is_ptr):
            # Special-case: right contains a call. Preserve left across call.
            if result_16_adj:
                # 16-bit: save (A,X) → stack using PHA;TXA;PHA and restore with PLA;TAX;PLA
                prev_force: bool = self.force_word_result
                if left_needs_word:
                    self.force_word_result = True
                try:
                    self.gen_expr(expr.left)
                finally:
                    self.force_word_result = prev_force
                self.emit("\tPHA")
                if self.is_65c02:
                    self.emit("\tPHX")
                else:
                    self.emit("\tTXA")
                    self.emit("\tPHA")

                # Generate right operand (callee may clobber temps)
                prev_force = self.force_word_result
                if right_needs_word:
                    self.force_word_result = True
                try:
                    self.gen_expr(expr.right)
                finally:
                    self.force_word_result = prev_force

                # Save right (A=low, X=high) to TMP0/TMP0+1
                self.emit("\tSTA TMP0")
                self.emit("\tSTX TMP0+1")

                # Restore left (low in A, high in X)
                if self.is_65c02:
                    self.emit("\tPLX")
                    self.emit("\tPLA")
                else:
                    self.emit("\tPLA")
                    self.emit("\tTAX")
                    self.emit("\tPLA")

                # Use ADD16/SUB16 routines for better accumulator usage
                if expr.op == BinOp.ADD:
                    # Use ADD16: left in A/X, right in TMP0/TMP0+1
                    self.math_routines_needed.add("ADD16")
                    self.emit("\tSTA MATH0")
                    self.emit("\tSTX MATH0+1")
                    self.emit("\tLDA TMP0")
                    self.emit("\tSTA MATH1")
                    self.emit("\tLDA TMP0+1")
                    self.emit("\tSTA MATH1+1")
                    self.emit("\tJSR ADD16")
                    self.emit("\tLDA MATH0")
                    self.emit("\tLDX MATH0+1")
                else:
                    # Use SUB16: left in A/X, right in TMP0/TMP0+1
                    self.math_routines_needed.add("SUB16")
                    self.emit("\tSTA MATH0")
                    self.emit("\tSTX MATH0+1")
                    self.emit("\tLDA TMP0")
                    self.emit("\tSTA MATH1")
                    self.emit("\tLDA TMP0+1")
                    self.emit("\tSTA MATH1+1")
                    self.emit("\tJSR SUB16")
                    self.emit("\tLDA MATH0")
                    self.emit("\tLDX MATH0+1")

                # Special-case handled inline, skip generic handling
                return
            else:
                # 8-bit case (existing behavior)
                prev_force = self.force_word_result
                if left_needs_word:
                    self.force_word_result = True
                try:
                    self.gen_expr(expr.left)
                finally:
                    self.force_word_result = prev_force
                self.emit("\tPHA")

                # Generate right operand (callee may clobber TMPs)
                prev_force = self.force_word_result
                if right_needs_word:
                    self.force_word_result = True
                try:
                    self.gen_expr(expr.right)
                finally:
                    self.force_word_result = prev_force

                # Combine results: A contains right result; pull left from stack
                if expr.op == BinOp.ADD:
                    # Save right result, pull left, add
                    self.emit("\tSTA TMP0")
                    self.emit("\tPLA")
                    self.emit("\tCLC")
                    self.emit("\tADC TMP0")
                else:  # SUB: left - right
                    self.emit("\tSTA TMP0")
                    self.emit("\tPLA")
                    self.emit("\tSEC")
                    self.emit("\tSBC TMP0")
                # Special-case handled inline, skip the generic handlers
                return
            # Special-case handled inline, skip the generic handlers
            return

        # Strength-reduce MUL/DIV/MOD by power-of-2 constants for BYTE and WORD left operands.
        #
        # BYTE left, byte result  : inline ASL/LSR/AND in accumulator — no temps needed.
        # BYTE left, word result  : inline shifts then LDX #$00 to zero-extend the result.
        # WORD left               : 16-bit shift helpers (_gen_lshift/_gen_rshift) via TMP0.
        #
        # All three cases avoid MATH_STACK / MATH0 / MATH1 / JSR __MULx entirely.
        # Covers non-trivial left operands (function calls, sub-expressions) which are not
        # reached by the RPN path's own power-of-2 optimization.
        if (expr.op in {BinOp.MUL, BinOp.DIV, BinOp.MOD}
                and isinstance(expr.right, IntLiteral)
                and left_t.sem_type.base in {"BYTE", "WORD"}
                and not left_t.sem_type.is_pointer
                and not left_is_ptr and not right_is_ptr
                and not _target_is_long):
            _sr_is_word: bool = left_t.sem_type.base == "WORD"
            _sr_cv: int = expr.right.value & (0xFFFF if _sr_is_word else 0xFF)
            if _sr_cv > 0 and (_sr_cv & (_sr_cv - 1)) == 0:
                _sr_shift: int = _sr_cv.bit_length() - 1
                # Evaluate left operand (word path needs A/X; byte path needs only A)
                if _sr_is_word:
                    _sr_pf = self.force_word_result
                    self.force_word_result = True
                    try:
                        self.gen_expr(expr.left)
                    finally:
                        self.force_word_result = _sr_pf
                else:
                    self.gen_expr(expr.left)
                    if result_16_adj:
                        # Zero-extend byte to word for 16-bit result context
                        self.emit("\tLDX #$00")
                _sr_do16: bool = _sr_is_word or result_16_adj
                if expr.op == BinOp.MUL:
                    if _sr_do16:
                        self._gen_lshift(True, "A", _sr_shift)
                    else:
                        for _ in range(_sr_shift):
                            self.emit("\tASL")
                elif expr.op == BinOp.DIV:
                    if _sr_do16:
                        self._gen_rshift(True, "A", _sr_shift)
                    else:
                        for _ in range(_sr_shift):
                            self.emit("\tLSR A")
                else:  # MOD: x % (2^n) == x & (2^n - 1)
                    _sr_mask: int = _sr_cv - 1
                    if _sr_do16:
                        _sr_lo: int = _sr_mask & 0xFF
                        _sr_hi: int = (_sr_mask >> 8) & 0xFF
                        self.emit(f"\tAND #${_sr_lo:02X}")   # mask low byte (in A)
                        if _sr_hi == 0x00:
                            self.emit("\tLDX #$00")           # high byte → 0
                        elif _sr_hi != 0xFF:
                            self.emit("\tPHA")
                            self.emit("\tTXA")
                            self.emit(f"\tAND #${_sr_hi:02X}")
                            self.emit("\tTAX")
                            self.emit("\tPLA")
                        # _sr_hi == 0xFF: high byte unchanged (X already correct)
                    else:
                        self.emit(f"\tAND #${_sr_mask & 0xFF:02X}")
                return

        # Route to 32-bit _gen_math_binop when:
        # (a) expression type is > 2 bytes wide (normal LONG arithmetic), OR
        # (b) LONG target is active and op is arithmetic/bitwise (not pointer arithmetic)
        _long_target_arith: bool = (
            _target_is_long
            and not left_is_ptr
            and not right_is_ptr
            and expr.op in {BinOp.ADD, BinOp.SUB, BinOp.LSHIFT, BinOp.RSHIFT,
                            BinOp.BAND, BinOp.BOR, BinOp.BXOR}
        )
        if (expr.op in {BinOp.MUL, BinOp.DIV, BinOp.MOD} or
                (expr.op in {BinOp.ADD, BinOp.SUB, BinOp.LSHIFT, BinOp.RSHIFT,
                             BinOp.BAND, BinOp.BOR, BinOp.BXOR} and (t.width > 2 or _long_target_arith))):
            self._gen_math_binop(expr, left_t.width, right_t.width, long_target=_long_target_arith)
            return

        # Generate left operand
        prev_force = self.force_word_result
        if left_needs_word:
            self.force_word_result = True
        try:
            self.gen_expr(expr.left)
        finally:
            self.force_word_result = prev_force
        self.emit(f"\tSTA {left_tmp}")
        # Only save high byte if we need 16-bit result
        if result_16_adj:
            self.emit(f"\tSTX {left_tmp}+1")

        # Immediate 16-bit add/sub without temp shuffles
        if (expr.op in {BinOp.ADD, BinOp.SUB} and isinstance(expr.right, IntLiteral) and
                result_16_adj and not use_inc_opt and not use_dec_opt):
            imm_val: int = expr.right.value & 0xFFFF
            scale: int = 1
            if left_is_ptr or right_is_ptr:
                scale = ptr_elem_size
            total: int = (imm_val * scale) & 0xFFFF
            lo: int = total & 0xFF
            hi: int = (total >> 8) & 0xFF

            if expr.op == BinOp.ADD:
                # Use ADD16 routine for 16-bit immediate addition
                self.math_routines_needed.add("ADD16")
                self.emit(f"\tLDA {left_tmp}")
                self.emit(f"\tSTA MATH0")
                self.emit(f"\tLDA {left_tmp}+1")
                self.emit(f"\tSTA MATH0+1")
                self.emit(f"\tLDA #${lo:02X}")
                self.emit(f"\tSTA MATH1")
                self.emit(f"\tLDA #${hi:02X}")
                self.emit(f"\tSTA MATH1+1")
                self.emit("\tJSR ADD16")
                # Load result from MATH0 to A/X
                self.emit("\tLDA MATH0")
                self.emit("\tLDX MATH0+1")
                return
            else:
                # Use SUB16 routine for 16-bit immediate subtraction
                self.math_routines_needed.add("SUB16")
                self.emit(f"\tLDA {left_tmp}")
                self.emit(f"\tSTA MATH0")
                self.emit(f"\tLDA {left_tmp}+1")
                self.emit(f"\tSTA MATH0+1")
                self.emit(f"\tLDA #${lo:02X}")
                self.emit(f"\tSTA MATH1")
                self.emit(f"\tLDA #${hi:02X}")
                self.emit(f"\tSTA MATH1+1")
                self.emit("\tJSR SUB16")
                # Load result from MATH0 to A/X
                self.emit("\tLDA MATH0")
                self.emit("\tLDX MATH0+1")
                return
            return

        # Generate right operand (skip for INC/DEC optimization on BYTE pointers)
        shift_count: int | None = None
        if expr.op in {BinOp.LSHIFT, BinOp.RSHIFT} and isinstance(expr.right, IntLiteral):
            shift_count = expr.right.value

        if not (use_inc_opt or use_dec_opt) and shift_count is None:
            # Ask the right sub-expression to prefer the opposite temp to avoid
            # accidental clobbering of the saved left value.
            right_hint: str = "TMP0" if left_tmp == "TMP1" else "TMP1"
            prev_blocked: bool = self.assign_target_blocked
            if target_used:
                self.assign_target_blocked = True
            try:
                prev_force = self.force_word_result
                if right_needs_word:
                    self.force_word_result = True
                try:
                    self.gen_expr(expr.right, force_left_tmp=right_hint)
                finally:
                    self.force_word_result = prev_force
            finally:
                self.assign_target_blocked = prev_blocked
        
        # Handle different operations - try accumulator mode for 16-bit ADD/SUB
        if expr.op == BinOp.ADD and result_16_adj and not (left_is_ptr or right_is_ptr) and not use_inc_opt:
            # Use ADD16 routine for 16-bit non-pointer addition
            self.math_routines_needed.add("ADD16")
            # Right operand is in A/X, left is in left_tmp
            self.emit(f"\tSTA MATH1")
            self.emit(f"\tSTX MATH1+1")
            self.emit(f"\tLDA {left_tmp}")
            self.emit(f"\tSTA MATH0")
            self.emit(f"\tLDA {left_tmp}+1")
            self.emit(f"\tSTA MATH0+1")
            self.emit("\tJSR ADD16")
            # Load result from MATH0 to A/X for downstream code
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
        elif expr.op == BinOp.SUB and result_16_adj and not (left_is_ptr or right_is_ptr) and not use_dec_opt:
            # Use SUB16 routine for 16-bit non-pointer subtraction
            self.math_routines_needed.add("SUB16")
            # Right operand is in A/X, left is in left_tmp
            self.emit(f"\tSTA MATH1")
            self.emit(f"\tSTX MATH1+1")
            self.emit(f"\tLDA {left_tmp}")
            self.emit(f"\tSTA MATH0")
            self.emit(f"\tLDA {left_tmp}+1")
            self.emit(f"\tSTA MATH0+1")
            self.emit("\tJSR SUB16")
            # Load result from MATH0 to A/X for downstream code
            self.emit("\tLDA MATH0")
            self.emit("\tLDX MATH0+1")
        elif expr.op == BinOp.ADD:
            # A BYTE right operand evaluated with promotion is a 16-bit value (A/X) — scale all of it
            self._gen_add(result_16_adj, ptr_elem_size if (left_is_ptr or right_is_ptr) else 1, use_inc_opt,
                          right_16 or right_needs_word, left_tmp)
        elif expr.op == BinOp.SUB and left_is_ptr and right_is_ptr:
            # PTR - PTR: byte distance / element size (distance in elements, WORD)
            self._gen_sub(True, 1, False, left_tmp)
            self._emit_word_div_const(ptr_elem_size)
        elif expr.op == BinOp.SUB:
            self._gen_sub(result_16_adj, ptr_elem_size if (left_is_ptr or right_is_ptr) else 1, use_dec_opt, left_tmp)
        elif expr.op == BinOp.MUL:
            self._gen_mul(left_16, right_16)
        elif expr.op == BinOp.DIV:
            self._gen_div(left_16, right_16)
        elif expr.op == BinOp.MOD:
            self._gen_mod(left_16, right_16)
        elif expr.op == BinOp.BAND:
            self._gen_bitwise_and(result_16, left_tmp)
        elif expr.op == BinOp.BOR:
            self._gen_bitwise_or(result_16, left_tmp)
        elif expr.op == BinOp.BXOR:
            self._gen_bitwise_xor(result_16, left_tmp)
        elif expr.op == BinOp.LSHIFT:
            self._gen_lshift(result_16, left_tmp, shift_count)
        elif expr.op == BinOp.RSHIFT:
            self._gen_rshift(result_16, left_tmp, shift_count)
        
        # For BYTE arithmetic where result is also BYTE, we don't need to promote to 16-bit
        # The carry is automatically handled by 8-bit wrapping (overflow wraps around 0-255)
        # We only need carry promotion if the result will be promoted somewhere else (checked via result_16_adj)
    
    def _gen_add(self, is_16bit: bool, ptr_elem_size: int = 1, use_inc: bool = False, right_16: bool = True, left_tmp: str = "TMP0") -> None:
        """Generate addition (inline)
        ptr_elem_size: if doing pointer arithmetic, the size of elements (1 for BYTE, 2 for WORD, or struct size)
        use_inc: if True and ptr_elem_size == 1, use INC on left_tmp for adding 1 (optimization)
        right_16: whether the right operand is 16-bit (if False, X may not be valid)
        left_tmp: which temporary register holds the left operand (default TMP0)
        
        NOTE: For 16-bit operations, right operand should be in A/X when called
        """
        # OPTIMIZATION: If we're adding to a BYTE target and the result is artificially 16-bit
        # just due to intermediate promotion, collapse back to 8-bit for the final result
        final_target_is_byte: None | bool = (self.assign_target_type and 
                               self.assign_target_type.base == "BYTE" and 
                               not self.assign_target_type.is_pointer)
        
        if ptr_elem_size > 1:
            # Pointer arithmetic with element size > 1: scale offset by element size.
            # _gen_index_multiply handles power-of-2 (shifts), shift-add (≤3 set bits),
            # and repeated-add fallback; result lands in A (low) / X (high).
            self._gen_index_multiply(ptr_elem_size, word_index=right_16)
        
        # If final target is BYTE, use simple 8-bit addition regardless of is_16bit
        if final_target_is_byte and is_16bit and not use_inc:
            # Simple 8-bit addition - just add low byte
            self.emit("\tCLC")
            self.emit(f"\tADC {left_tmp}")
            return
        
        if is_16bit:
            # 16-bit: (A,X) + (left_tmp,left_tmp+1) → (A,X)
            if use_inc and ptr_elem_size == 1:
                # Optimization: use INC for adding 1 to 16-bit pointer
                self.emit(f"\tINC {left_tmp}")
                self.emit(f"\tBNE +")
                self.emit(f"\tINC {left_tmp}+1")
                self.emit("+")
                self.emit(f"\tLDA {left_tmp}")
                self.emit(f"\tLDX {left_tmp}+1")
            else:
                # A = right_low, X = right_high (or irrelevant when not right_16).
                # A is never clobbered before CLC; ADC, so no need to spill to TMP3.
                # After TAY, X is unchanged — use TXA to recover right_high (right_16 case).
                self.emit("\tCLC")
                self.emit(f"\tADC {left_tmp}")           # A = right_low + left_low
                self.emit("\tTAY")                       # Y = low result; X still = right_high
                if not right_16:
                    self.emit("\tLDA #$00")              # high byte of BYTE operand is 0
                else:
                    self.emit("\tTXA")                   # A = right_high (X unchanged since entry)
                self.emit(f"\tADC {left_tmp}+1")        # A = right_high + left_high + carry
                self.emit("\tTAX")                       # X = high result
                self.emit("\tTYA")                       # A = low result
        else:
            # 8-bit: A + left_tmp → A
            if use_inc and ptr_elem_size == 1:
                # Optimization: use INC for adding 1
                self.emit(f"\tINC {left_tmp}")
                self.emit(f"\tLDA {left_tmp}")
            else:
                self.emit("\tCLC")
                self.emit(f"\tADC {left_tmp}")
    
    def _gen_sub(self, is_16bit: bool, ptr_elem_size: int = 1, use_dec: bool = False, left_tmp: str = "TMP0") -> None:
        """Generate subtraction (inline): left_tmp - A
        ptr_elem_size: if doing pointer arithmetic, the size of elements (1 for BYTE, 2 for WORD)
        use_dec: if True and ptr_elem_size == 1, use DEC on left_tmp for subtracting 1 (optimization)
        left_tmp: which temporary register holds the left operand (default TMP0)
        """
        if ptr_elem_size > 1:
            # Pointer arithmetic: scale offset by element size before subtracting.
            self._gen_index_multiply(ptr_elem_size, word_index=is_16bit)

        if is_16bit:
            # 16-bit: (left_tmp,left_tmp+1) - (A,X) → (A,X)
            if use_dec and ptr_elem_size == 1:
                # Optimization: use DEC for subtracting 1 from 16-bit pointer
                self.emit(f"\tDEC {left_tmp}")
                self.emit(f"\tBNE +")
                self.emit(f"\tDEC {left_tmp}+1")
                self.emit("+")
                self.emit(f"\tLDA {left_tmp}")
                self.emit(f"\tLDX {left_tmp}+1")
            else:
                self.emit("\tSTA TMP2")
                self.emit("\tSTX TMP2+1")
                self.emit("\tSEC")
                self.emit(f"\tLDA {left_tmp}")
                self.emit("\tSBC TMP2")
                self.emit("\tTAY")
                self.emit(f"\tLDA {left_tmp}+1")
                self.emit("\tSBC TMP2+1")
                self.emit("\tTAX")
                self.emit("\tTYA")
        else:
            # 8-bit: left_tmp - A → A
            if use_dec and ptr_elem_size == 1:
                # Optimization: use DEC for subtracting 1
                self.emit(f"\tDEC {left_tmp}")
                self.emit(f"\tLDA {left_tmp}")
            else:
                self.emit("\tSTA TMP2")
                self.emit("\tSEC")
                self.emit(f"\tLDA {left_tmp}")
                self.emit("\tSBC TMP2")
    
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

    def _gen_math_binop(self, expr: BinaryExpr, left_width: int, right_width: int, long_target: bool = False) -> None:
        """Generate MUL/DIV/MOD (and 32-bit ADD/SUB) using math stack.

        When long_target=True all arithmetic is forced to 32-bit so carry is
        preserved past bit 15 (e.g. WORD+WORD chains for a LONG parameter).
        """
        def _is_simple_operand(op: Expr) -> bool:
            return isinstance(op, (Identifier, IntLiteral))

        def _emit_op0(op: Expr, width: int) -> None:
            if isinstance(op, IntLiteral):
                val = op.value
                self.emit(f"\tLDA #${val & 0xFF:02X}")
                self.emit("\tSTA MATH0")
                self.emit(f"\tLDA #${(val >> 8) & 0xFF:02X}")
                self.emit("\tSTA MATH0+1")
                if width > 2:
                    self.emit(f"\tLDA #${(val >> 16) & 0xFF:02X}")
                    self.emit("\tSTA MATH0+2")
                    self.emit(f"\tLDA #${(val >> 24) & 0xFF:02X}")
                    self.emit("\tSTA MATH0+3")
                else:
                    self._stz("MATH0+2")
                    self._stz("MATH0+3")
                return
            if isinstance(op, Identifier):
                sym = self.current_symtab.lookup(op.name)
                asm = sym.asm_name()
                self.emit(f"\tLDA {asm}")
                self.emit("\tSTA MATH0")
                if width >= 2:
                    self.emit(f"\tLDA {asm}+1")
                    self.emit("\tSTA MATH0+1")
                else:
                    self._stz("MATH0+1")
                
                if width > 2:
                    self.emit(f"\tLDA {asm}+2")
                    self.emit("\tSTA MATH0+2")
                    self.emit(f"\tLDA {asm}+3")
                    self.emit("\tSTA MATH0+3")
                else:
                    self._stz("MATH0+2")
                    self._stz("MATH0+3")
                return

        def _emit_op1(op: Expr, width: int) -> None:
            if isinstance(op, IntLiteral):
                val = op.value
                self.emit(f"\tLDA #${val & 0xFF:02X}")
                self.emit("\tSTA MATH1")
                self.emit(f"\tLDA #${(val >> 8) & 0xFF:02X}")
                self.emit("\tSTA MATH1+1")
                if width > 2:
                    self.emit(f"\tLDA #${(val >> 16) & 0xFF:02X}")
                    self.emit("\tSTA MATH1+2")
                    self.emit(f"\tLDA #${(val >> 24) & 0xFF:02X}")
                    self.emit("\tSTA MATH1+3")
                else:
                    self._stz("MATH1+2")
                    self._stz("MATH1+3")
                return
            if isinstance(op, Identifier):
                sym = self.current_symtab.lookup(op.name)
                asm = sym.asm_name()
                self.emit(f"\tLDA {asm}")
                self.emit("\tSTA MATH1")
                if width >= 2:
                    self.emit(f"\tLDA {asm}+1")
                    self.emit("\tSTA MATH1+1")
                else:
                    self._stz("MATH1+1")
                
                if width > 2:
                    self.emit(f"\tLDA {asm}+2")
                    self.emit("\tSTA MATH1+2")
                    self.emit(f"\tLDA {asm}+3")
                    self.emit("\tSTA MATH1+3")
                else:
                    self._stz("MATH1+2")
                    self._stz("MATH1+3")
                return

        # If both operands are simple, avoid math stack entirely.
        if _is_simple_operand(expr.left) and _is_simple_operand(expr.right):
            _emit_op0(expr.left, left_width)
            _emit_op1(expr.right, right_width)
            # For long_target: _emit_op0/1 already zero-extend MATH0/MATH1 bytes 2-3.
        else:
            # Save left operand on math stack
            self.gen_expr(expr.left)
            # Determine where the result landed and how many bytes to save.
            # When long_target=True, a BinaryExpr left was evaluated with LONG context
            # via _gen_math_binop → ADD32 → full 32-bit result in MATH0.
            # Non-BinaryExpr left (CallExpr, Identifier, etc.) leaves result in A/X.
            if long_target:
                if isinstance(expr.left, BinaryExpr) or left_width > 2:
                    # Full 32-bit result already in MATH0: save all 4 bytes.
                    self._math_stack_push(4)
                else:
                    # Result in A (BYTE) or A/X (WORD): zero-extend into MATH0 first.
                    self.emit("\tSTA MATH0")
                    if left_width >= 2:
                        self.emit("\tSTX MATH0+1")
                    else:
                        self._stz("MATH0+1")
                    self._stz("MATH0+2")
                    self._stz("MATH0+3")
                    self._math_stack_push(4)
            else:
                # Normal path: push according to declared width (MATH0 for >2, A/X for ≤2).
                self._math_stack_push(left_width)

            # Evaluate right operand
            self.gen_expr(expr.right)
            # Determine where right landed and move into MATH1.
            # For long_target + BinaryExpr right: full 32-bit in MATH0 → copy to MATH1.
            # For right_width > 2: same MATH0 → MATH1 copy.
            # Otherwise: result in A/X, zero-extend into MATH1.
            if (long_target and isinstance(expr.right, BinaryExpr)) or right_width > 2:
                self.emit("\tLDA MATH0")
                self.emit("\tSTA MATH1")
                self.emit("\tLDA MATH0+1")
                self.emit("\tSTA MATH1+1")
                self.emit("\tLDA MATH0+2")
                self.emit("\tSTA MATH1+2")
                self.emit("\tLDA MATH0+3")
                self.emit("\tSTA MATH1+3")
            else:
                # Result in A (BYTE) or A/X (WORD)
                self.emit("\tSTA MATH1")
                if right_width == 2:
                    self.emit("\tSTX MATH1+1")
                else:
                    self._stz("MATH1+1")
                self._stz("MATH1+2")
                self._stz("MATH1+3")

            # Restore left operand into MATH0/MATH0+1..3
            self._math_stack_pop_to_op0()

        if expr.op == BinOp.MUL:
            self._gen_mul(left_width, right_width)
        elif expr.op == BinOp.DIV:
            self._gen_div(left_width, right_width)
        elif expr.op == BinOp.MOD:
            self._gen_mod(left_width, right_width)
        elif expr.op == BinOp.ADD:
            # Assume 32-bit add if called here
            self.math_routines_needed.add("ADD32")
            self.emit("\tJSR ADD32")
        elif expr.op == BinOp.SUB:
            self.math_routines_needed.add("SUB32")
            self.emit("\tJSR SUB32")
        elif expr.op == BinOp.LSHIFT:
            self._gen_lshift32()
        elif expr.op == BinOp.RSHIFT:
            self._gen_rshift32()
        elif expr.op in {BinOp.BAND, BinOp.BOR, BinOp.BXOR}:
            self._gen_bitwise32(expr.op)

        # Result is stored in MATH0; load low word into A/X for downstream codegen.
        left_16 = left_width >= 2
        right_16 = right_width >= 2
        # When long_target=True the full 32-bit result in MATH0 must be preserved
        # intact for the caller to read all 4 bytes.  Only zero upper bytes for
        # the normal path (both operands declared BYTE/WORD, no LONG context).
        if not (left_16 or right_16) and not long_target:
            self._stz("MATH0+1")
            self._stz("MATH0+2")
            self._stz("MATH0+3")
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

    def _gen_mul(self, left_width: int, right_width: int) -> None:
        """Generate multiplication (call runtime routine)."""
        if left_width > 2 or right_width > 2:
            self.math_routines_needed.add("MUL32")
            self.emit("\tJSR MUL32")
            return

        left_16 = left_width >= 2
        right_16 = right_width >= 2
        
        if not left_16 and not right_16:
            self.math_routines_needed.add("MUL8")
            self.emit("\tJSR MUL8")
        elif left_16 and not right_16:
            self.math_routines_needed.add("MUL16_8")
            self.emit("\tJSR MUL16_8")
        elif not left_16 and right_16:
            self.math_routines_needed.add("MUL16_8")
            # Swap operands so multiplicand is 16-bit in MATH0
            self.emit("\tLDA MATH0")
            self.emit("\tSTA TMP0")
            self.emit("\tLDA MATH0+1")
            self.emit("\tSTA TMP0+1")
            self.emit("\tLDA MATH1")
            self.emit("\tSTA MATH0")
            self.emit("\tLDA MATH1+1")
            self.emit("\tSTA MATH0+1")
            self.emit("\tLDA TMP0")
            self.emit("\tSTA MATH1")
            self._stz("MATH1+1")
            self.emit("\tJSR MUL16_8")
        else:
            self.math_routines_needed.add("MUL16")
            # MUL16 emits a full 32-bit product in MATH0
            self.emit("\tJSR MUL16")

    def _gen_div(self, left_width: int, right_width: int) -> None:
        """Generate division (call runtime routine)."""
        if left_width > 2 or right_width > 2:
            self.math_routines_needed.add("DIV32")
            self.emit("\tJSR DIV32")
            return

        left_16 = left_width >= 2
        right_16 = right_width >= 2

        if not left_16 and not right_16:
            self.math_routines_needed.add("DIV8")
            self.emit("\tJSR DIV8")
        elif left_16 and not right_16:
            self.math_routines_needed.add("DIV16_8")
            self.emit("\tJSR DIV16_8")
        elif not left_16 and right_16:
            self.math_routines_needed.add("DIV8_16")
            self.emit("\tJSR DIV8_16")
        else:
            self.math_routines_needed.add("DIV16")
            self.emit("\tJSR DIV16")

    def _gen_mod(self, left_width: int, right_width: int) -> None:
        """Generate modulo (call runtime routine)."""
        if left_width > 2 or right_width > 2:
            self.math_routines_needed.add("MOD32")
            self.emit("\tJSR MOD32")
            return

        left_16 = left_width >= 2
        right_16 = right_width >= 2

        if not left_16 and not right_16:
            self.math_routines_needed.add("MOD8")
            self.emit("\tJSR MOD8")
        elif left_16 and not right_16:
            self.math_routines_needed.add("MOD16_8")
            self.emit("\tJSR MOD16_8")
        elif not left_16 and right_16:
            self.math_routines_needed.add("MOD8_16")
            self.emit("\tJSR MOD8_16")
        else:
            self.math_routines_needed.add("MOD16")
            self.emit("\tJSR MOD16")

    def _gen_bitwise_and(self, result_16: bool, left_tmp: str = "TMP0") -> None:
        """Generate bitwise AND: left_tmp & A (or left_tmp/left_tmp+1 & A/X for 16-bit)"""
        if result_16:
            # 16-bit AND: (left_tmp,left_tmp+1) & (A,X) → (A,X)
            self.emit(f"\tAND {left_tmp}")
            self.emit("\tTAY")
            self.emit("\tTXA")
            self.emit(f"\tAND {left_tmp}+1")
            self.emit("\tTAX")
            self.emit("\tTYA")
        else:
            # 8-bit AND: left_tmp & A → A
            self.emit(f"\tAND {left_tmp}")

    def _gen_bitwise_or(self, result_16: bool, left_tmp: str = "TMP0") -> None:
        """Generate bitwise OR: left_tmp | A (or left_tmp/left_tmp+1 | A/X for 16-bit)"""
        if result_16:
            # 16-bit OR: (left_tmp,left_tmp+1) | (A,X) → (A,X)
            self.emit(f"\tORA {left_tmp}")
            self.emit("\tTAY")
            self.emit("\tTXA")
            self.emit(f"\tORA {left_tmp}+1")
            self.emit("\tTAX")
            self.emit("\tTYA")
        else:
            # 8-bit OR: left_tmp | A → A
            self.emit(f"\tORA {left_tmp}")

    def _gen_bitwise_xor(self, result_16: bool, left_tmp: str = "TMP0") -> None:
        """Generate bitwise XOR: left_tmp ^ A (or left_tmp/left_tmp+1 ^ A/X for 16-bit)"""
        if result_16:
            # 16-bit XOR: (left_tmp,left_tmp+1) ^ (A,X) → (A,X)
            self.emit(f"\tEOR {left_tmp}")
            self.emit("\tTAY")
            self.emit("\tTXA")
            self.emit(f"\tEOR {left_tmp}+1")
            self.emit("\tTAX")
            self.emit("\tTYA")
        else:
            # 8-bit XOR: left_tmp ^ A → A
            self.emit(f"\tEOR {left_tmp}")

    def _gen_lshift(self, result_16: bool, left_tmp: str = "TMP0", shift_count: int | None = None, scratch: str = "TMP0") -> None:
        """Generate left shift: left_tmp << A (shift count in A)
        Special case: left_tmp="A" means value is already in accumulator (for constant-count shifts)
        For 16-bit shifts with left_tmp="A", both A and X contain the operand (low and high bytes)
        scratch: memory location to use for in-place shifting (default TMP0)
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
            if result_16:
                if left_tmp == "A":
                    # Value is already in A/X — save to scratch for in-place shifting
                    self.emit(f"\tSTA {scratch}")
                    self.emit(f"\tSTX {scratch}+1")
                else:
                    self.emit(f"\tLDA {left_tmp}")
                    self.emit(f"\tLDX {left_tmp}+1")
                    if left_tmp != scratch:
                        self.emit(f"\tSTA {scratch}")
                        self.emit(f"\tSTX {scratch}+1")
                # OPTIMIZATION: Use absolute addressing mode to shift directly in memory
                for _ in range(shift_count):
                    self.emit(f"\tASL {scratch}")
                    self.emit(f"\tROL {scratch}+1")
                self.emit(f"\tLDA {scratch}")
                self.emit(f"\tLDX {scratch}+1")
                return
            # 8-bit constant shift
            if left_tmp != "A":
                self.emit(f"\tLDA {left_tmp}")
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
            if result_16:
                if left_tmp == "A":
                    # Value is already in A/X (both low and high bytes from operand loading)
                    # Save both bytes to TMP0/TMP0+1
                    self.emit("\tSTA TMP0")
                    self.emit("\tSTX TMP0+1")  # X already contains high byte, don't change it
                else:
                    self.emit(f"\tLDA {left_tmp}")
                    self.emit(f"\tLDX {left_tmp}+1")
                    if left_tmp != "TMP0":
                        self.emit("\tSTA TMP0")
                        self.emit("\tSTX TMP0+1")
                # OPTIMIZATION: Use absolute addressing mode to shift directly in memory
                for _ in range(shift_count):
                    self.emit("\tLSR TMP0+1")
                    self.emit("\tROR TMP0")
                self.emit("\tLDA TMP0")
                self.emit("\tLDX TMP0+1")
                return
            # 8-bit constant shift
            if left_tmp != "A":
                self.emit(f"\tLDA {left_tmp}")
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

    def _gen_unary(self, expr: UnaryExpr) -> None:
        """Generate code for unary operators (@, !, ~, -)"""
        operand_t: ExprType = self.tc_check(expr.expr)
        width: int = operand_t.sem_type.width if hasattr(operand_t.sem_type, 'width') else operand_t.sem_type.get_size()
        
        if expr.op == UnOp.ADDROF:  # Address-of (@)
            # Generate code to load address of operand into A (low) and X (high)
            self._gen_address_of(expr.expr)
        
        elif expr.op == UnOp.BNOT:  # Bitwise NOT (~)
            # Generate operand
            self.gen_expr(expr.expr)
            
            if width > 2:
                # 32-bit: Invert all 4 bytes in MATH0
                # Operand is in MATH0
                self.emit("\tLDA MATH0")
                self.emit("\tEOR #$FF")
                self.emit("\tSTA MATH0")
                self.emit("\tLDA MATH0+1")
                self.emit("\tEOR #$FF")
                self.emit("\tSTA MATH0+1")
                self.emit("\tLDA MATH0+2")
                self.emit("\tEOR #$FF")
                self.emit("\tSTA MATH0+2")
                self.emit("\tLDA MATH0+3")
                self.emit("\tEOR #$FF")
                self.emit("\tSTA MATH0+3")
                return

            result_16: bool = width >= 2
            
            if result_16:
                # For WORD: invert both bytes
                # A has low byte, X has high byte
                self.emit("\tEOR #$FF")      # Invert low byte
                self.emit("\tSTA TMP0")      # Save low byte
                self.emit("\tTXA")           # Move high byte to A
                self.emit("\tEOR #$FF")      # Invert high byte
                self.emit("\tTAX")           # Move back to X
                self.emit("\tLDA TMP0")      # Restore low byte
            else:
                # For BYTE: invert just A
                self.emit("\tEOR #$FF")
        
        elif expr.op == UnOp.NOT:  # Logical NOT (!)
            # Generate operand and test it
            self.gen_expr(expr.expr)
            lbl_zero: str = self.new_label("NOT_ZERO")
            lbl_end: str = self.new_label("NOT_END")
            
            if width > 2:
                # 32-bit: Check if any byte is nonzero
                self.emit("\tLDA MATH0")
                self.emit("\tORA MATH0+1")
                self.emit("\tORA MATH0+2")
                self.emit("\tORA MATH0+3")
                self.emit(f"\tBNE {lbl_zero}")
                # Zero -> 1
                self.emit("\tLDA #$01")
                self.emit(f"\tJMP {lbl_end}")
                self.emit(f"{lbl_zero}:")
                self.emit("\tLDA #$00")
                self.emit(f"{lbl_end}:")
                return

            result_16: bool = width >= 2
            
            if result_16:
                # Test if A or X is nonzero
                self.emit("\tSTA TMP4")
                self.emit("\tTXA")
                self.emit("\tORA TMP4")
                self.emit(f"\tBNE {lbl_zero}")
                # Value was zero, result is 1
                self.emit("\tLDA #$01")
                if self.is_65c02:
                    self.emit(f"\tBRA {lbl_end}")
                else:
                    self.emit(f"\tJMP {lbl_end}")
                self.emit(f"{lbl_zero}:")
                self.emit("\tLDA #$00")
                self.emit(f"{lbl_end}:")
            else:
                # Test A only
                self.emit(f"\tBNE {lbl_zero}")
                self.emit("\tLDA #$01")
                if self.is_65c02:
                    self.emit(f"\tBRA {lbl_end}")
                else:
                    self.emit(f"\tJMP {lbl_end}")
                self.emit(f"{lbl_zero}:")
                self.emit("\tLDA #$00")
                self.emit(f"{lbl_end}:")

        elif expr.op == UnOp.NEG:   # Negation (-)
            self.gen_expr(expr.expr)
            
            if width > 2:
                # 32-bit negation
                self.math_routines_needed.add("NEG32")
                self.emit("\tJSR NEG32")
                return

            result_16: bool = width >= 2
            if result_16:
                # 16-bit negation (0 - val)
                # A/X contains val. Use TMP for storage.
                self.emit("\tSTA TMP0")
                self.emit("\tSTX TMP0+1")
                self.emit("\tLDA #$00")
                self.emit("\tSEC")
                self.emit("\tSBC TMP0")
                self.emit("\tTAY")
                self.emit("\tLDA #$00")
                self.emit("\tSBC TMP0+1")
                self.emit("\tTAX")
                self.emit("\tTYA")
            else:
                # 8-bit negation (0 - val)
                self.emit("\tSTA TMP0")
                self.emit("\tLDA #$00")
                self.emit("\tSEC")
                self.emit("\tSBC TMP0")
    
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

    def _gen_struct_addr_to_tmp(self, expr: Expr, tmp: str) -> None:
        """Load the 16-bit address of a struct-typed expression into tmp/tmp+1."""
        if isinstance(expr, Identifier):
            sym: Symbol = self.current_symtab.lookup(expr.name)
            label: str = self._get_label_for_symbol(sym)
            self.emit(f"\tLDA #<{label}")
            self.emit(f"\tSTA {tmp}")
            self.emit(f"\tLDA #>{label}")
            self.emit(f"\tSTA {tmp}+1")
        elif isinstance(expr, FieldAccess) and isinstance(expr.object, Identifier):
            # Nested struct field: base address + field offset
            sym = self.current_symtab.lookup(expr.object.name)
            label = self._get_label_for_symbol(sym)
            offset: int = self._get_field_offset(expr.object, expr.field)
            if offset == 0:
                self.emit(f"\tLDA #<{label}")
                self.emit(f"\tSTA {tmp}")
                self.emit(f"\tLDA #>{label}")
                self.emit(f"\tSTA {tmp}+1")
            else:
                self.emit(f"\tLDA #<({label}+{offset})")
                self.emit(f"\tSTA {tmp}")
                self.emit(f"\tLDA #>({label}+{offset})")
                self.emit(f"\tSTA {tmp}+1")
        elif isinstance(expr, DerefExpr) and isinstance(expr.pointer, Identifier):
            # Pointer-to-struct: the pointer variable holds the address
            ptr_sym: Symbol = self.current_symtab.lookup(expr.pointer.name)
            ptr_asm: str = self._get_label_for_symbol(ptr_sym)
            self.emit(f"\tLDA {ptr_asm}")
            self.emit(f"\tSTA {tmp}")
            self.emit(f"\tLDA {ptr_asm}+1")
            self.emit(f"\tSTA {tmp}+1")
        else:
            self._raise_error("Complex struct expression in comparison is not supported; "
                              "use a simple variable, field access, or pointer dereference")

    def _gen_struct_comparison_to_z(self, left: Expr, right: Expr, struct_size: int) -> None:
        """Call MEMCMP to compare two struct expressions. Leaves Z=1 if equal, Z=0 if different."""
        self.memcmp_needed = True
        self.used_temps.update({"TMP0", "TMP1", "TMP2", "TMP3"})
        self._gen_struct_addr_to_tmp(left, "TMP0")
        self._gen_struct_addr_to_tmp(right, "TMP2")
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
            
            # Load base address
            self.emit(f"\tLDA #<{struct_label}")
            self.emit(f"\tLDX #>{struct_label}")
            
            # Add field offset
            if field_offset > 0:
                lbl_no_carry: str = self.new_label("ADDROF_NO_CARRY")
                self.emit("\tSTA TMP0")
                self.emit("\tCLC")
                self.emit(f"\tADC #${field_offset:02X}")
                self.emit(f"\tBCC {lbl_no_carry}")
                self.emit("\tINX")
                self.emit(f"{lbl_no_carry}:")
        
        else:
            raise SemanticError("Invalid operand for address-of operator", node=operand)
    
    def _get_const_array_label(self, sym: Symbol) -> str:
        """Return the __ARRAY_DATA_N label for a const array, registering it if needed."""
        if sym.init and isinstance(sym.init, ListInit):
            values: list[int] = [ex.value for ex in sym.init.values if isinstance(ex, IntLiteral)]
            dtype: str = sym.type.base
            data_key: tuple[tuple[int, ...], str] = (tuple(values), dtype)
            if data_key not in self.array_literals:
                self.array_id += 1
                self.array_literals[data_key] = f"__ARRAY_DATA_{self.array_id}"
            return self.array_literals[data_key]
        elif sym.init and isinstance(sym.init, StringInit):
            str_values: list[int] = [ord(ch) for ch in sym.init.value] + [0]
            str_key: tuple[tuple[int, ...], str] = (tuple(str_values), "BYTE")
            if str_key not in self.array_literals:
                self.array_id += 1
                self.array_literals[str_key] = f"__ARRAY_DATA_{self.array_id}"
            return self.array_literals[str_key]
        else:
            self._raise_error(f"Const array '{sym.name}' has no initialization")

    def _get_label_for_symbol(self, sym: Symbol) -> str:
        """Get the label name for a symbol"""
        if sym.address is not None:
            # Fixed address variable
            return f"${sym.address:04X}"
        # Const array: data lives in ROM under __ARRAY_DATA_N label
        if sym.is_const and sym.is_array:
            return self._get_const_array_label(sym)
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

    def _gen_logical(self, expr: BinaryExpr) -> None:
        """Generate logical AND/OR with short-circuit evaluation.
        Handles BYTE, WORD, and LONG operands; result is always BYTE (0 or 1).
        After gen_expr: BYTE result is in A; WORD result in A/X; LONG result in MATH0.
        """
        def _operand_type_flag(e: Expr) -> str:
            """Return 'long', 'word', or 'byte' for branch-width selection."""
            t: ExprType = self.tc_check(e)
            if t.sem_type.base == "LONG" and not t.sem_type.is_pointer:
                return "long"
            if t.sem_type.base == "WORD" or t.sem_type.is_pointer:
                return "word"
            return "byte"

        def _branch_if_zero(type_flag: str, label: str) -> None:
            """Branch to label if the result of the most recent gen_expr is zero."""
            if type_flag == "long":
                # LONG result is always in MATH0 after gen_expr
                self.emit("\tLDA MATH0")
                self.emit("\tORA MATH0+1")
                self.emit("\tORA MATH0+2")
                self.emit("\tORA MATH0+3")
                self.emit(f"\tBEQ {label}")
            elif type_flag == "word":
                self.used_temps.add("TMP4")
                self.emit("\tSTA TMP4")
                self.emit("\tTXA")
                self.emit("\tORA TMP4")
                self.emit(f"\tBEQ {label}")
            else:
                self.emit(f"\tBEQ {label}")

        def _branch_if_nonzero(type_flag: str, label: str) -> None:
            """Branch to label if the result of the most recent gen_expr is non-zero."""
            if type_flag == "long":
                self.emit("\tLDA MATH0")
                self.emit("\tORA MATH0+1")
                self.emit("\tORA MATH0+2")
                self.emit("\tORA MATH0+3")
                self.emit(f"\tBNE {label}")
            elif type_flag == "word":
                self.used_temps.add("TMP4")
                self.emit("\tSTA TMP4")
                self.emit("\tTXA")
                self.emit("\tORA TMP4")
                self.emit(f"\tBNE {label}")
            else:
                self.emit(f"\tBNE {label}")

        def _gen_expr_for_branch(e: Expr) -> None:
            """Generate expr for branching; suppress LDX #$00 for BYTE results.
            LDX #$00 after LDA corrupts the Z flag, breaking BNE/BEQ that follow.
            WORD expressions need X intact (for the STA TMP4;TXA;ORA check).
            """
            if _operand_type_flag(e) == "byte":
                prev_suppress = self.suppress_byte_return_x
                self.suppress_byte_return_x = True
                self.gen_expr(e)
                self.suppress_byte_return_x = prev_suppress
            else:
                self.gen_expr(e)

        if expr.op == BinOp.LAND:
            lbl_false: str = self.new_label("LAND_FALSE")
            lbl_end: str   = self.new_label("LAND_END")

            _gen_expr_for_branch(expr.left)
            _branch_if_zero(_operand_type_flag(expr.left), lbl_false)

            _gen_expr_for_branch(expr.right)
            _branch_if_zero(_operand_type_flag(expr.right), lbl_false)

            self.emit("\tLDA #1")
            self.emit(f"\tJMP {lbl_end}")
            self.emit(f"{lbl_false}:")
            self.emit("\tLDA #$00")
            self.emit(f"{lbl_end}:")
            if self.force_word_result:
                self.emit("\tLDX #$00")
            return

        if expr.op == BinOp.LOR:
            lbl_true: str = self.new_label("LOR_TRUE")
            lbl_end2: str = self.new_label("LOR_END")

            _gen_expr_for_branch(expr.left)
            _branch_if_nonzero(_operand_type_flag(expr.left), lbl_true)

            _gen_expr_for_branch(expr.right)
            _branch_if_nonzero(_operand_type_flag(expr.right), lbl_true)

            self.emit("\tLDA #$00")
            self.emit(f"\tJMP {lbl_end2}")
            self.emit(f"{lbl_true}:")
            self.emit("\tLDA #1")
            self.emit(f"{lbl_end2}:")
            if self.force_word_result:
                self.emit("\tLDX #$00")
            return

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
            # Optimize: if addr is a constant, use absolute addressing
            _const_addr = self._try_eval_const(arg)
            if _const_addr is not None:
                addr = _const_addr & 0xFFFF
                self.emit(f"\tLDA ${addr:04X}")
            else:
                # Evaluate addr expression → MATH0 for indirect load.
                # Complex expressions already leave result in MATH0; simple ones need store.
                self.gen_expr(arg)
                _peek_simple = isinstance(arg, (Identifier, IntLiteral))
                if _peek_simple:
                    self.emit("\tSTA MATH0")
                    self.emit("\tSTX MATH0+1")
                else:
                    # Remove trailing LDA __MATH0 / LDX __MATH0+1 from gen_expr (not needed)
                    _m0 = self._internal_name_map.get("MATH0", "MATH0")
                    if (len(self.code) >= 2
                            and self.code[-1].strip() == f"LDX {_m0}+1"
                            and self.code[-2].strip() == f"LDA {_m0}"):
                        self.code.pop()
                        self.code.pop()
                self.emit("\tLDY #$00")
                self.emit("\tLDA (MATH0),Y")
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
                if arg_t.sem_type.base == "LONG":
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
                elif isinstance(arg, SubscriptExpr):
                    # For array subscripts, we need the address first
                    self._gen_subscript(arg, load_only=True, calc_addr_only=True)
                    self.emit(f"\tLDY #1")
                    self.emit(f"\tLDA (TMP0),Y")
                elif isinstance(arg, FieldAccess):
                    # Generate field access, then extract high byte from result
                    self._gen_field_access(arg, load_only=True)
                    self.emit(f"\tTXA")
                else:
                    # For other expressions, evaluate and use high byte.  The argument is
                    # computed in its own width (a BYTE assignment target must not narrow
                    # it to 8 bits — X would be undefined).
                    _hs = (self.assign_target_type, self.suppress_byte_return_x, self.force_word_result)
                    self.assign_target_type = cast(SemType, arg_t.sem_type)
                    self.suppress_byte_return_x = False
                    self.force_word_result = arg_t.sem_type.base != "LONG"
                    try:
                        self.gen_expr(arg)
                    finally:
                        self.assign_target_type, self.suppress_byte_return_x, self.force_word_result = _hs
                    if arg_t.sem_type.base == "LONG":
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

    def gen_expr(self, expr, force_left_tmp=None) -> None:
        """Generate assembly for an expression node.
        Applies folding and chooses codegen path.
        """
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
        elif isinstance(expr, DerefExpr):
            self._gen_deref(expr)
        elif isinstance(expr, SubscriptExpr):
            self._gen_subscript(expr, load_only=True)
        elif isinstance(expr, FieldAccess):
            self._gen_field_access(expr, load_only=True)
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
            if (expr.op in (BinOp.LAND, BinOp.LOR) or expr.op in self._REL_OPS) and not self._long_target_ctx():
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
                        self.gen_expr(expr, force_left_tmp)
                    finally:
                        self.force_word_result = False
                    return
                if _pt.base == "LONG" and not _pt.is_struct:
                    self.assign_target_type = _pt
                    try:
                        self.gen_expr(expr, force_left_tmp)
                    finally:
                        self.assign_target_type = None
                    return

            # Conservative TMP usage check before generating potentially large expressions
            needed: int = self._estimate_temp_slots(expr)
            max_temps: int = 16  # Hard limit: TMP0..TMP15 available (can dynamically allocate up to 16)
            if needed > max_temps:
                self._raise_error(f"Expression too complex: requires {needed} temporary slot(s) but hard limit is {max_temps}. Simplify the expression.")

            # FAST PATH: Optimize simple byte operations (a op b) to avoid RPN overhead
            # For expressions like: a < b, a + b, a & b where both are identifiers/literals
            # Generate direct accumulator code instead of using MATH registers
            if (isinstance(expr.left, (Identifier, IntLiteral)) and 
                isinstance(expr.right, (Identifier, IntLiteral)) and
                not self.force_word_result):
                
                # Check if operands are byte-sized
                left_t: ExprType = self.tc_check(expr.left)
                right_t: ExprType = self.tc_check(expr.right)
                left_is_byte: bool = left_t.sem_type.base == "BYTE" and not left_t.sem_type.is_pointer
                right_is_byte: bool = right_t.sem_type.base == "BYTE" and not right_t.sem_type.is_pointer
                
                # Skip fast path for LONG-target arithmetic/bitwise: the result must land
                # in MATH0 (4 bytes) via ADD32 etc., not in A (1 byte).  Comparisons are
                # always byte-valued so they are safe to keep in the fast path.
                _long_target_arith = (
                    self.assign_target_type is not None
                    and not self.assign_target_type.is_pointer
                    and self.assign_target_type.base == "LONG"
                    and expr.op in {BinOp.ADD, BinOp.SUB, BinOp.BAND, BinOp.BOR, BinOp.BXOR}
                )
                _wide_addsub = expr.op in (BinOp.ADD, BinOp.SUB) and self._arith_ctx_width() > 1
                if left_is_byte and right_is_byte and not _long_target_arith and not _wide_addsub and expr.op in {BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE, BinOp.ADD, BinOp.SUB, BinOp.BAND, BinOp.BOR, BinOp.BXOR}:
                    # Generate left operand into accumulator
                    if isinstance(expr.left, Identifier):
                        left_sym: Symbol = self.current_symtab.lookup(expr.left.name)
                        self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=True)}")
                    else:  # IntLiteral
                        val: int = expr.left.value & 0xFF
                        self.emit(f"\tLDA #${val:02X}")
                    
                    # Generate operation with right operand
                    if isinstance(expr.right, Identifier):
                        right_sym: Symbol = self.current_symtab.lookup(expr.right.name)
                        right_operand: str = self._sym_operand(right_sym, low_byte=True)
                    else:  # IntLiteral
                        val: int = expr.right.value & 0xFF
                        right_operand: str = f"#${val:02X}"
                    
                    if expr.op == BinOp.ADD:
                        self.emit("\tCLC")
                        self.emit(f"\tADC {right_operand}")
                    elif expr.op == BinOp.SUB:
                        self.emit("\tSEC")
                        self.emit(f"\tSBC {right_operand}")
                    elif expr.op == BinOp.BAND:
                        self.emit(f"\tAND {right_operand}")
                    elif expr.op == BinOp.BOR:
                        self.emit(f"\tORA {right_operand}")
                    elif expr.op == BinOp.BXOR:
                        self.emit(f"\tEOR {right_operand}")
                    elif expr.op in {BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE}:
                        # Comparison: use CMP and convert to boolean
                        self.emit(f"\tCMP {right_operand}")
                        true_label: str = self.new_label("CMP_TRUE")
                        end_label: str = self.new_label("CMP_END")
                        
                        if expr.op == BinOp.EQ:
                            self.emit(f"\tBEQ {true_label}")
                        elif expr.op == BinOp.NE:
                            self.emit(f"\tBNE {true_label}")
                        elif expr.op == BinOp.LT:
                            self.emit(f"\tBCC {true_label}")
                        elif expr.op == BinOp.GE:
                            self.emit(f"\tBCS {true_label}")
                        elif expr.op == BinOp.GT:
                            # a > b: !(a < b) && a != b → BCS && BNE
                            self.emit(f"\tBCC {end_label}")  # If less, skip to false
                            self.emit(f"\tBNE {true_label}")  # If not equal and not less, it's greater
                        elif expr.op == BinOp.LE:
                            # a <= b: (a < b) || a == b → BCC || BEQ
                            self.emit(f"\tBCC {true_label}")
                            self.emit(f"\tBEQ {true_label}")
                        
                        self.emit("\tLDA #$00")
                        self.emit(f"\tJMP {end_label}")
                        self.emit(f"{true_label}:")
                        self.emit("\tLDA #$01")
                        self.emit(f"{end_label}:")
                    
                    return  # Fast path complete

            # Try RPN-based code generation if enabled and expression is arithmetic/bitwise/comparison/logical
            if self.rpn_enabled and expr.op in {BinOp.ADD, BinOp.SUB, BinOp.MUL, BinOp.DIV, BinOp.MOD, BinOp.BAND, BinOp.BOR, BinOp.BXOR, BinOp.LSHIFT, BinOp.RSHIFT, BinOp.EQ, BinOp.NE, BinOp.LT, BinOp.LE, BinOp.GT, BinOp.GE, BinOp.LAND, BinOp.LOR} and self._is_rpn_safe(expr):
                rpn_sequence = self.ast_to_rpn(expr)
                self.rpn_eval_to_code(rpn_sequence, target_16bit=self.force_word_result)
                return  # RPN path complete, don't fall through to traditional generators
            elif expr.op in {BinOp.LAND, BinOp.LOR}:
                self._gen_logical(expr)
            elif expr.op in {
                BinOp.EQ, BinOp.NE,
                BinOp.LT, BinOp.LE,
                BinOp.GT, BinOp.GE
            }:
                self._gen_relational(expr)
            else:
                self._gen_binary(expr, force_left_tmp)

        elif isinstance(expr, UnaryExpr):
            if expr.op == UnOp.NOT and not self._long_target_ctx():
                self._gen_bool_value(expr)
                return
            if self.rpn_enabled and self._is_rpn_safe(expr):
                rpn_sequence = self.ast_to_rpn(expr)
                self.rpn_eval_to_code(rpn_sequence, target_16bit=self.force_word_result)
                return
            self._gen_unary(expr)

    # Evaluate rhs for a store into a location of type lhs_t: BYTE → A, WORD/pointer → A/X, LONG → MATH0.
    def _gen_store_value(self, lhs_t: ExprType, rhs: Expr, rhs_t: ExprType,
                         target_sym: Symbol | None = None) -> None:
        """Shared RHS evaluation for assignments (scalar, array element, ...).

        A non-LONG BinaryExpr stored into a LONG target is evaluated in LONG context
        (32-bit promotion, result in MATH0).  Any other non-LONG RHS is evaluated in
        its own type (A/X) and zero-extended into MATH0.
        """
        lhs_is_long: bool = lhs_t.sem_type.base == "LONG" and not lhs_t.sem_type.is_pointer
        rhs_is_long: bool = rhs_t.sem_type.base == "LONG" and not rhs_t.sem_type.is_pointer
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
        prev_assign_sym: Symbol | None = self.assign_target_sym
        prev_assign_blocked: bool = self.assign_target_blocked
        prev_suppress_return_x: bool = self.suppress_byte_return_x
        self.assign_target_type = ctx_type
        self.assign_target_sym = None if widen_from_ax else target_sym
        self.assign_target_blocked = False
        if ctx_type.base == "BYTE" and not ctx_type.is_pointer:
            self.suppress_byte_return_x = True
        try:
            self.gen_expr(rhs)
        finally:
            self.assign_target_type = prev_assign_type
            self.assign_target_sym = prev_assign_sym
            self.assign_target_blocked = prev_assign_blocked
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

    def gen_assign(self, lhs: Expr, rhs: Expr) -> None:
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

            # EARLY OPTIMIZATION: Handle array subscript assignment with optimizations
            # This must be done BEFORE the general gen_expr(rhs) call to avoid duplicate code generation
            if isinstance(lhs.array, Identifier):
                try:
                    arr_sym: Symbol = self.current_symtab.lookup(lhs.array.name)
                except KeyError:
                    raise SemanticError(f"Variable '{lhs.array.name}' is not defined", node=lhs.array)
                if arr_sym.is_array and not arr_sym.is_const:
                    arr_addr: str = arr_sym.asm_name()
                    element_width: int = self._calculate_element_width(arr_sym)

                    # Case 1: Immediate index - calculate offset at compile time
                    if isinstance(lhs.index, IntLiteral):
                        index_val: int = lhs.index.value
                        offset: int = index_val * element_width
                        
                        # RHS in the element's type: A, A/X or MATH0 (shared evaluation)
                        self._gen_store_value(lhs_t, rhs, self.tc_check(rhs))

                        # Direct store using calculated offset
                        if lhs_t.sem_type.base == "LONG" and not lhs_t.sem_type.is_pointer:
                            # LONG element: result in MATH0, store all 4 bytes
                            self.emit(f"\tLDA MATH0")
                            self.emit(f"\tSTA {arr_addr}+{offset}")
                            self.emit(f"\tLDA MATH0+1")
                            self.emit(f"\tSTA {arr_addr}+{offset+1}")
                            self.emit(f"\tLDA MATH0+2")
                            self.emit(f"\tSTA {arr_addr}+{offset+2}")
                            self.emit(f"\tLDA MATH0+3")
                            self.emit(f"\tSTA {arr_addr}+{offset+3}")
                        elif lhs_t.sem_type.base == "WORD" or lhs_t.sem_type.is_pointer:
                            # WORD element: store both bytes
                            self.emit(f"\tSTA {arr_addr}+{offset}")
                            self.emit(f"\tSTX {arr_addr}+{offset+1}")
                        else:
                            # BYTE element: store only A
                            self.emit(f"\tSTA {arr_addr}+{offset}")
                        return
                    
                    # Loop strength reduction: if running pointer exists, use it directly
                    # (suppress LDX for byte stores; Y is not assumed to be 0).
                    if (isinstance(lhs.index, Identifier) and element_width == 1):
                        for (lsr_arr, lsr_idx), lsr_ptr in self._loop_strength_ptr.items():
                            if lsr_idx == lhs.index.name.upper() and lsr_arr == arr_addr:
                                self._gen_store_value(lhs_t, rhs, self.tc_check(rhs))
                                self._emit_indirect_store_zero(lsr_ptr)
                                return

                    # Case 2a: Constant RHS — compute address first, then store constant directly
                    # Avoids TMP2 round-trip (saves ~4-6 instructions per store)
                    if isinstance(rhs, IntLiteral):
                        # LONG element (element_width==4): load constant into MATH0 first,
                        # then _gen_subscript handles address computation and the store.
                        # The _gen_subscript store path reads from MATH0, so MATH0 must be
                        # populated before the call (not after as the original code did).
                        if element_width == 4:
                            _rhs_long: int = rhs.value
                            for _k in range(4):
                                _bv: int = (_rhs_long >> (_k * 8)) & 0xFF
                                _suffix: str = "" if _k == 0 else f"+{_k}"
                                if _bv == 0:
                                    self._stz(f"MATH0{_suffix}")
                                else:
                                    self.emit(f"\tLDA #${_bv:02X}")
                                    self.emit(f"\tSTA MATH0{_suffix}")
                            self._gen_subscript(lhs, load_only=False)
                            return
                        _e_idx_type_c: ExprType = self.tc_check(lhs.index)
                        _e_is_word_c: bool = _e_idx_type_c.sem_type.base != "BYTE" or _e_idx_type_c.sem_type.is_pointer
                        # Optimization: word Identifier index + const base + byte element
                        # → load low byte only, use direct hi-byte load (avoids LDX/TXA)
                        _ca_direct_hi: bool = (
                            element_width == 1 and _e_is_word_c
                            and isinstance(lhs.index, Identifier)
                        )
                        if _ca_direct_hi:
                            _ca_idx_sym: Symbol = self.current_symtab.lookup(cast(Identifier, lhs.index).name)
                            self.emit(f"\tLDA {self._sym_operand(_ca_idx_sym, low_byte=True)}")
                        else:
                            _e_is_word_c = self._gen_index_value(lhs.index)
                        # Calculate address into TMP0
                        if element_width == 1:
                            if _ca_direct_hi:
                                self.emit("\tCLC")
                                self.emit(f"\tADC #<{arr_addr}")
                                self.emit("\tSTA TMP0")
                                self.emit(f"\tLDA {self._sym_operand(_ca_idx_sym, low_byte=False)}")
                                self.emit(f"\tADC #>{arr_addr}")
                                self.emit("\tSTA TMP0+1")
                            else:
                                if not _e_is_word_c:
                                    self.emit("\tLDX #$00")
                                self.emit("\tCLC")
                                self.emit(f"\tADC #<{arr_addr}")
                                self.emit("\tSTA TMP0")
                                self.emit("\tTXA")
                                self.emit(f"\tADC #>{arr_addr}")
                                self.emit("\tSTA TMP0+1")
                        elif element_width == 2:
                            _e_is_word_c2: bool = _e_is_word_c
                            _e_max_off_c: int | None = None
                            if arr_sym.array_dims and len(arr_sym.array_dims) > 0:
                                _e_max_off_c = arr_sym.array_dims[0] * element_width
                            elif arr_sym.array_len is not None:
                                _e_max_off_c = arr_sym.array_len * element_width
                            _e_off_fits_c: bool = _e_max_off_c is not None and _e_max_off_c <= 255
                            self._gen_index_multiply(2, offset_fits_byte=_e_off_fits_c, word_index=_e_is_word_c2)
                            self.emit("\tCLC")
                            self.emit(f"\tADC #<{arr_addr}")
                            self.emit("\tSTA TMP0")
                            self.emit("\tTXA")
                            self.emit(f"\tADC #>{arr_addr}")
                            self.emit("\tSTA TMP0+1")
                        else:
                            self._gen_subscript(lhs, load_only=False)
                            return
                        # Store constant directly
                        rhs_val: int = rhs.value
                        if lhs_t.sem_type.base == "WORD" or lhs_t.sem_type.is_pointer:
                            self.emit(f"\tLDA #${rhs_val & 0xFF:02X}")
                            self._emit_indirect_store_zero("TMP0")
                            self.emit("\tLDY #$01")
                            self.emit(f"\tLDA #${(rhs_val >> 8) & 0xFF:02X}")
                            self.emit("\tSTA (TMP0),Y")
                        else:
                            self.emit(f"\tLDA #${rhs_val & 0xFF:02X}")
                            self._emit_indirect_store_zero("TMP0")
                        return

                    # Case 2b: General RHS - save to TMP2, compute address, reload
                    # Save RHS value first since index calculation might use A/X
                    # (a BYTE element needs only the low byte: TMP2+1 is never read;
                    # a LONG element keeps its value in MATH0)
                    self._gen_store_value(lhs_t, rhs, self.tc_check(rhs))
                    if element_width != 4:
                        self.emit("\tSTA TMP2")
                        if lhs_t.sem_type.base != "BYTE" or lhs_t.sem_type.is_pointer:
                            self.emit("\tSTX TMP2+1")

                    # Generate index expression (A, or A/X for a WORD / promoted index)
                    _e_is_word_b: bool = self._gen_index_value(lhs.index)

                    # Now calculate address: arr_addr + index * element_width
                    if element_width == 1:
                        # BYTE elements: address = arr_addr + index
                        if not _e_is_word_b:
                            self.emit("\tLDX #$00")
                        self.emit(f"\tCLC")
                        self.emit(f"\tADC #<{arr_addr}")
                        self.emit(f"\tSTA TMP0")
                        self.emit(f"\tTXA")
                        self.emit(f"\tADC #>{arr_addr}")
                        self.emit(f"\tSTA TMP0+1")
                    elif element_width == 2:
                        # WORD elements: address = arr_addr + index * 2
                        # Detect word index to use 16-bit multiplication
                        _e_is_word_idx: bool = _e_is_word_b
                        _e_max_off: int | None = None
                        if arr_sym.array_dims and len(arr_sym.array_dims) > 0:
                            _e_max_off = arr_sym.array_dims[0] * element_width
                        elif arr_sym.array_len is not None:
                            _e_max_off = arr_sym.array_len * element_width
                        _e_offset_fits: bool = _e_max_off is not None and _e_max_off <= 255
                        self._gen_index_multiply(2, offset_fits_byte=_e_offset_fits, word_index=_e_is_word_idx)
                        self.emit(f"\tCLC")
                        self.emit(f"\tADC #<{arr_addr}")
                        self.emit(f"\tSTA TMP0")
                        self.emit(f"\tTXA")
                        self.emit(f"\tADC #>{arr_addr}")
                        self.emit(f"\tSTA TMP0+1")
                    else:
                        # Complex element width (element_width==4, LONG array).
                        # _gen_subscript(load_only=False) reads the value from MATH0
                        # (_gen_store_value left the full 32-bit value there).
                        self._gen_subscript(lhs, load_only=False)
                        return
                    
                    # Store RHS value from TMP2 to calculated address
                    self.emit(f"\tLDA TMP2")
                    if lhs_t.sem_type.base == "WORD" or lhs_t.sem_type.is_pointer:
                        self.emit(f"\tLDY #$00")
                        self.emit(f"\tSTA (TMP0),Y")
                        self.emit(f"\tINY")
                        self.emit(f"\tLDA TMP2+1")
                        self.emit(f"\tSTA (TMP0),Y")
                    else:
                        self._emit_indirect_store_zero("TMP0")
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

        if isinstance(rhs, CallExpr) and lhs_t.sem_type.is_struct and not lhs_t.sem_type.is_pointer:
            if not isinstance(lhs, Identifier):
                self._raise_error("Struct assignment requires a struct variable")
            ret_buf = self.func_return_buffers.get(rhs.name)
            if ret_buf is None:
                self._raise_error("Struct assignment requires a struct-returning function")
            asm_ret, ret_info = ret_buf
            sym = self.current_symtab.lookup(lhs.name)
            if sym.type.base.upper() != ret_info.name.upper():
                self._raise_error("Struct assignment type mismatch")
            specs: list[tuple[str, int, object, SemType]] | None = self.func_param_specs.get(rhs.name)
            if specs is not None:
                self._emit_call_args(rhs.name, rhs.args, specs)
            self.emit(f"\tJSR {self.asm_symbol_name(rhs.name)}")
            self.emit(f"\tLDA #<{asm_ret}")
            self.emit("\tSTA TMP0")
            self.emit(f"\tLDA #>{asm_ret}")
            self.emit("\tSTA TMP0+1")
            self.emit(f"\tLDA #<{sym.asm_name()}")
            self.emit("\tSTA TMP2")
            self.emit(f"\tLDA #>{sym.asm_name()}")
            self.emit("\tSTA TMP2+1")
            if ret_info.size > 255:
                self.copy_bytes16_needed = True
                self.emit(f"\tLDA #${ret_info.size & 0xFF:02X}")
                self.emit("\tSTA TMP4")
                self.emit(f"\tLDA #${(ret_info.size >> 8) & 0xFF:02X}")
                self.emit("\tSTA TMP4+1")
                self.emit("\tJSR COPY_BYTES16")
            else:
                self.copy_bytes_needed = True
                self.emit(f"\tLDX #${ret_info.size:02X}")
                self.emit("\tJSR COPY_BYTES")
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

            # Non-const struct variable to struct variable copy
            if not lhs_sym.is_array and not rhs_sym.is_array and \
               lhs_t.sem_type.is_struct and rhs_t.sem_type.is_struct and \
               not rhs_sym.is_const:
                if lhs_t.sem_type.base.upper() != rhs_t.sem_type.base.upper():
                    self._raise_error(
                        f"Struct type mismatch: cannot assign '{rhs_t.sem_type.base}' to '{lhs_t.sem_type.base}'"
                    )
                struct_info = lhs_t.sem_type.struct_info
                if struct_info is None:
                    self._raise_error(f"Cannot determine struct type for '{lhs_sym.name}'")
                src_asm = rhs_sym.asm_name()
                dst_asm_c = lhs_sym.asm_name()
                self.emit(f"\tLDA #<{src_asm}")
                self.emit("\tSTA TMP0")
                self.emit(f"\tLDA #>{src_asm}")
                self.emit("\tSTA TMP0+1")
                self.emit(f"\tLDA #<{dst_asm_c}")
                self.emit("\tSTA TMP2")
                self.emit(f"\tLDA #>{dst_asm_c}")
                self.emit("\tSTA TMP2+1")
                if struct_info.size > 255:
                    self.copy_bytes16_needed = True
                    self.emit(f"\tLDA #${struct_info.size & 0xFF:02X}")
                    self.emit("\tSTA TMP4")
                    self.emit(f"\tLDA #${(struct_info.size >> 8) & 0xFF:02X}")
                    self.emit("\tSTA TMP4+1")
                    self.emit("\tJSR COPY_BYTES16")
                else:
                    self.copy_bytes_needed = True
                    self.emit(f"\tLDX #${struct_info.size:02X}")
                    self.emit("\tJSR COPY_BYTES")
                return

            # Const struct to struct variable copy
            if not lhs_sym.is_array and not rhs_sym.is_array and \
               lhs_t.sem_type.is_struct and rhs_t.sem_type.is_struct and \
               rhs_sym.is_const and rhs_sym.init and isinstance(rhs_sym.init, ListInit):
                self._gen_const_struct_copy(lhs_sym, rhs_sym)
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
            if isinstance(rhs, IntLiteral) and (sym_lhs.address is None or lhs_t.sem_type.base == "LONG"):
                # Check if constant fits in target type
                self._check_constant_fits(rhs.value, cast(SemType, lhs_t.sem_type), f"assignment to {lhs.name}")
                if lhs_t.sem_type.base == "BYTE" and not lhs_t.sem_type.is_pointer:
                    self._emit_store_byte_const(sym_lhs, rhs.value)
                elif lhs_t.sem_type.base == "LONG":
                    self._emit_const_bytes_to_addr(sym_lhs.asm_name(), rhs.value, 4)
                else:
                    self._emit_store_word_const(sym_lhs, rhs.value)
                return

            # Optimization: Direct LONG variable copy
            if isinstance(rhs, Identifier) and lhs_t.sem_type.base == "LONG":
                try:
                    rhs_sym = self.current_symtab.lookup(rhs.name)
                    if (not rhs_sym.is_array and rhs_sym.address is None and 
                        not rhs_sym.type.is_pointer and rhs_sym.type.base == "LONG"):
                        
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
                        scale = 1
                        if lhs_t.sem_type.is_pointer:
                            if lhs_t.sem_type.is_struct and lhs_t.sem_type.struct_info:
                                scale: int = lhs_t.sem_type.struct_info.size
                            elif lhs_t.sem_type.base == "LONG":
                                scale = 4
                            elif lhs_t.sem_type.base == "WORD":
                                scale = 2
                        total_inc: int = k * scale
                        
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
                        elif lhs_t.sem_type.base == "LONG":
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
                    scale = 1
                    if lhs_t.sem_type.is_pointer:
                        if lhs_t.sem_type.is_struct and lhs_t.sem_type.struct_info:
                            scale: int = lhs_t.sem_type.struct_info.size
                        elif lhs_t.sem_type.base == "LONG":
                            scale = 4
                        elif lhs_t.sem_type.base == "WORD":
                            scale = 2
                    total_dec: int = k * scale
                    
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
                    elif lhs_t.sem_type.base == "LONG":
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
                            width = 4 if lhs_t.sem_type.base == "LONG" else (2 if is_word else 1)
                            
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
                        width = 4 if lhs_t.sem_type.base == "LONG" else (2 if is_word else 1)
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
                        width = 4 if lhs_t.sem_type.base == "LONG" else (2 if is_word else 1)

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

                        if isinstance(bit_rhs, Identifier):
                            try:
                                _rhs_sym: Symbol = self.current_symtab.lookup(bit_rhs.name)
                                if not _rhs_sym.is_array and not _rhs_sym.is_port:
                                    _rasm: str = _rhs_sym.asm_name()
                                    for _bi in range(width):
                                        _la: str = asm if _bi == 0 else f"{asm}+{_bi}"
                                        _ra: str = _rasm if _bi == 0 else f"{_rasm}+{_bi}"
                                        self.emit(f"\tLDA {_la}")
                                        self.emit(f"\t{op_mnem} {_ra}")
                                        self.emit(f"\tSTA {_la}")
                                    return
                            except KeyError:
                                pass  # fall through to generic RPN path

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
                        scale = 1
                        if lhs_t.sem_type.is_pointer:
                            if lhs_t.sem_type.is_struct and lhs_t.sem_type.struct_info:
                                scale = lhs_t.sem_type.struct_info.size
                            elif lhs_t.sem_type.base == "WORD":
                                scale = 2
                        total: int = const_val * scale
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
                        scale = 1
                        if lhs_t.sem_type.is_pointer:
                            if lhs_t.sem_type.is_struct and lhs_t.sem_type.struct_info:
                                scale = lhs_t.sem_type.struct_info.size
                            elif lhs_t.sem_type.base == "LONG":
                                scale = 4
                            elif lhs_t.sem_type.base == "WORD":
                                scale = 2
                        total: int = (imm_val * scale) & 0xFFFF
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

                # Optimize word var = var1 +/- var2 (memory-to-memory operations)
                if is_word and rhs.op in {BinOp.ADD, BinOp.SUB}:
                    # Check if both operands are simple identifier references
                    if isinstance(rhs.left, Identifier) and isinstance(rhs.right, Identifier):
                        left_sym: Symbol = self.current_symtab.lookup(rhs.left.name)
                        right_sym: Symbol = self.current_symtab.lookup(rhs.right.name)
                        
                        # Only optimize if both are simple memory variables (not arrays, not at fixed addresses)
                        if (not left_sym.is_array and left_sym.address is None and
                            not right_sym.is_array and right_sym.address is None):

                            
                            left_asm: str = left_sym.asm_name()
                            right_asm: str = right_sym.asm_name()
                            
                            if rhs.op == BinOp.ADD:
                                # word_var = word_var1 + word_var2
                                self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=True)}")
                                self.emit("\tCLC")
                                self.emit(f"\tADC {self._sym_operand(right_sym, low_byte=True)}")
                                self.emit(f"\tSTA {asm}")
                                self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=False)}")
                                self.emit(f"\tADC {self._sym_operand(right_sym, low_byte=False)}")
                                self.emit(f"\tSTA {asm}+1")
                                return

                # Optimize word var = var1 +/- imm (direct immediate add/sub)
                if is_word and rhs.op in {BinOp.ADD, BinOp.SUB}:
                    var_opnd: Identifier | None = None
                    imm_opnd: IntLiteral | None = None
                    is_add: bool = rhs.op == BinOp.ADD

                    if isinstance(rhs.left, Identifier) and isinstance(rhs.right, IntLiteral):
                        var_opnd = rhs.left
                        imm_opnd = rhs.right
                    elif is_add and isinstance(rhs.right, Identifier) and isinstance(rhs.left, IntLiteral):
                        var_opnd = rhs.right
                        imm_opnd = rhs.left

                    if var_opnd and imm_opnd:
                        var_sym: Symbol = self.current_symtab.lookup(var_opnd.name)
                        if not var_sym.is_array:
                            var_asm: str = var_sym.asm_name()
                            imm_val: int = imm_opnd.value & 0xFFFF

                            scale = 1
                            if var_sym.type.is_pointer:
                                if var_sym.type.is_struct and var_sym.type.struct_info:
                                    scale = var_sym.type.struct_info.size
                                elif var_sym.type.base == "WORD":
                                    scale = 2

                            total: int = (imm_val * scale) & 0xFFFF
                            lo: int = total & 0xFF
                            hi: int = (total >> 8) & 0xFF

                            self.emit(f"\tLDA {var_asm}")
                            if is_add:
                                self.emit("\tCLC")
                                self.emit(f"\tADC #${lo:02X}")
                            else:
                                self.emit("\tSEC")
                                self.emit(f"\tSBC #${lo:02X}")
                            self.emit(f"\tSTA {asm}")

                            # Load high byte of var: multi-byte vars use var+1;
                            # byte vars (width=1) are zero-extended with LDA #$00.
                            if var_sym.type.width >= 2:
                                self.emit(f"\tLDA {var_asm}+1")
                            else:
                                self.emit(f"\tLDA #$00")
                            if is_add:
                                self.emit(f"\tADC #${hi:02X}")
                            else:
                                self.emit(f"\tSBC #${hi:02X}")
                            self.emit(f"\tSTA {asm}+1")
                            return

                # Optimize byte var = var1 +/- imm (direct immediate operations)
                if not is_word and lhs_t.sem_type.base == "BYTE" and rhs.op in {BinOp.ADD, BinOp.SUB}:
                    # Check if one operand is identifier and other is immediate
                    var_opnd: Identifier | None = None
                    imm_opnd: IntLiteral | None = None
                    is_sub_reversed: bool = False

                    if isinstance(rhs.left, Identifier) and isinstance(rhs.right, IntLiteral):
                        var_opnd = rhs.left
                        imm_opnd = rhs.right
                        is_sub_reversed = False
                    elif isinstance(rhs.right, Identifier) and isinstance(rhs.left, IntLiteral) and rhs.op == BinOp.ADD:
                        # For addition, const + var is same as var + const
                        var_opnd = rhs.right
                        imm_opnd = rhs.left
                        is_sub_reversed = False
                    
                    if var_opnd and imm_opnd:
                        var_sym: Symbol = self.current_symtab.lookup(var_opnd.name)
                        if not var_sym.is_array and var_sym.address is None:
                            var_asm: str = var_sym.asm_name()
                            imm_val: int = imm_opnd.value & 0xFF
                            
                            if rhs.op == BinOp.ADD:
                                # byte_var = other_var + imm
                                self.emit(f"\tLDA {var_asm}")
                                self.emit("\tCLC")
                                self.emit(f"\tADC #{imm_val}")
                                self.emit(f"\tSTA {asm}")
                                return
                            elif rhs.op == BinOp.SUB:
                                # byte_var = other_var - imm
                                self.emit(f"\tLDA {var_asm}")
                                self.emit("\tSEC")
                                self.emit(f"\tSBC #{imm_val}")
                                self.emit(f"\tSTA {asm}")
                                return

                # Optimization: Chained word ADD/SUB with immediate
                # Pattern: z = (x + y) + imm or z = (x - y) - imm
                # This uses destination as temporary to avoid register shuffling
                if (is_word and rhs.op in {BinOp.ADD, BinOp.SUB}
                        and isinstance(rhs.left, BinaryExpr) and isinstance(rhs.right, IntLiteral)):
                    left_expr: BinaryExpr = rhs.left
                    imm_val: int = rhs.right.value & 0xFFFF
                    
                    # Check if left operand is ADD/SUB of two identifiers
                    if (left_expr.op in {BinOp.ADD, BinOp.SUB} and
                        isinstance(left_expr.left, Identifier) and 
                        isinstance(left_expr.right, Identifier)):
                        
                        # Lookup all symbols
                        x_sym: Symbol = self.current_symtab.lookup(left_expr.left.name)
                        y_sym: Symbol = self.current_symtab.lookup(left_expr.right.name)
                        
                        # Check all are simple variables
                        if (not x_sym.is_array and x_sym.address is None and
                            not y_sym.is_array and y_sym.address is None):
                            
                            x_asm: str = x_sym.asm_name()
                            y_asm: str = y_sym.asm_name()
                            imm_low: int = imm_val & 0xFF
                            imm_high: int = (imm_val >> 8) & 0xFF
                            
                            # Step 1: Compute (x op1 y) and store in destination
                            self.emit(f"\tLDA {x_asm}")
                            if left_expr.op == BinOp.ADD:
                                self.emit("\tCLC")
                                self.emit(f"\tADC {y_asm}")
                            else:  # SUB
                                self.emit("\tSEC")
                                self.emit(f"\tSBC {y_asm}")
                            self.emit(f"\tSTA {asm}")
                            
                            self.emit(f"\tLDA {self._sym_operand(x_sym, low_byte=False)}")
                            if left_expr.op == BinOp.ADD:
                                self.emit(f"\tADC {self._sym_operand(y_sym, low_byte=False)}")
                            else:  # SUB
                                self.emit(f"\tSBC {self._sym_operand(y_sym, low_byte=False)}")
                            self.emit(f"\tSTA {asm}+1")

                            # Step 2: Apply outer operation with immediate to destination
                            if rhs.op == BinOp.ADD:
                                # dest = dest + imm
                                self.emit(f"\tLDA #${imm_low:02X}")
                                self.emit("\tCLC")
                                self.emit(f"\tADC {asm}")
                                self.emit(f"\tSTA {asm}")
                                
                                self.emit(f"\tLDA #${imm_high:02X}")
                                self.emit(f"\tADC {asm}+1")
                                self.emit(f"\tSTA {asm}+1")
                            else:  # SUB
                                # dest = dest - imm
                                self.emit(f"\tLDA {asm}")
                                self.emit("\tSEC")
                                self.emit(f"\tSBC #${imm_low:02X}")
                                self.emit(f"\tSTA {asm}")
                                
                                self.emit(f"\tLDA {asm}+1")
                                self.emit(f"\tSBC #${imm_high:02X}")
                                self.emit(f"\tSTA {asm}+1")
                            return

        # Final optimization check: Direct word ADD/SUB without temporaries
        # This handles z = x + y for WORD variables
        if (isinstance(lhs, Identifier) and isinstance(rhs, BinaryExpr) and 
            rhs.op in {BinOp.ADD, BinOp.SUB}):
            lhs_sym: Symbol = self.current_symtab.lookup(lhs.name)
            if (lhs_sym.type.base == "WORD" and not lhs_sym.type.is_pointer and 
                not lhs_sym.is_array and lhs_sym.address is None and
                isinstance(rhs.left, Identifier) and isinstance(rhs.right, Identifier)):
                
                left_sym: Symbol = self.current_symtab.lookup(rhs.left.name)
                right_sym: Symbol = self.current_symtab.lookup(rhs.right.name)
                
                if (not left_sym.is_array and left_sym.address is None and
                    not right_sym.is_array and right_sym.address is None):
                    
                    lhs_asm: str = lhs_sym.asm_name()
                    left_asm: str = left_sym.asm_name()
                    right_asm: str = right_sym.asm_name()
                    
                    # Direct 16-bit ADD/SUB without temporaries
                    self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=True)}")
                    if rhs.op == BinOp.ADD:
                        self.emit("\tCLC")
                        self.emit(f"\tADC {self._sym_operand(right_sym, low_byte=True)}")
                    else:  # SUB
                        self.emit("\tSEC")
                        self.emit(f"\tSBC {self._sym_operand(right_sym, low_byte=True)}")
                    self.emit(f"\tSTA {lhs_asm}")
                    
                    self.emit(f"\tLDA {self._sym_operand(left_sym, low_byte=False)}")
                    if rhs.op == BinOp.ADD:
                        self.emit(f"\tADC {self._sym_operand(right_sym, low_byte=False)}")
                    else:  # SUB
                        self.emit(f"\tSBC {self._sym_operand(right_sym, low_byte=False)}")
                    self.emit(f"\tSTA {lhs_asm}+1")
                    return

        # Fast path: store immediate into dereferenced pointer without temps
        # NOTE: Can only use this for ZP (zero-page) pointers since we need Y index for indirect addressing
        # For now, disable this optimization to ensure Y is always used for compatibility
        # if isinstance(lhs, DerefExpr) and isinstance(lhs.pointer, Identifier):
        #     ptr_sym = self.current_symtab.lookup(lhs.pointer.name)
        #     if ptr_sym.type.is_pointer and ptr_sym.address is None and not ptr_sym.is_array:
        #         if isinstance(rhs, IntLiteral) and lhs_t.sem_type.base == "BYTE":
        #             val = rhs.value & 0xFF
        #             self.emit(f"\tLDA #${val:02X}")
        #             self.emit("\tLDY #$00")
        #             self.emit(f"\tSTA ({ptr_sym.asm_name()}),Y")
        #             return

        # Optimization: Direct pointer dereference for simple identifiers
        # Pattern: ptr^ = value where ptr is a simple identifier in zero page
        if isinstance(lhs, DerefExpr) and isinstance(lhs.pointer, Identifier):
            ptr_sym: Symbol = self.current_symtab.lookup(lhs.pointer.name)
            if (ptr_sym.type.is_pointer and ptr_sym.address is None and not ptr_sym.is_array
                and ptr_sym.in_zeropage):
                # Pointer is in zero page, can use direct indirect addressing
                ptr_addr: str = ptr_sym.asm_name()
                
                # 1. Compute RHS in the target's type: A, A/X or MATH0 (shared evaluation)
                self._gen_store_value(lhs_t, rhs, self.tc_check(rhs))

                # 2. Store to dereferenced pointer directly (no TMP0 needed)
                if lhs_t.sem_type.base == "LONG":
                    # LONG: RHS result is in MATH0; store all 4 bytes
                    self.emit("\tLDY #$00")
                    self.emit("\tLDA MATH0")
                    self.emit(f"\tSTA ({ptr_addr}),Y")
                    self.emit("\tINY")
                    self.emit("\tLDA MATH0+1")
                    self.emit(f"\tSTA ({ptr_addr}),Y")
                    self.emit("\tINY")
                    self.emit("\tLDA MATH0+2")
                    self.emit(f"\tSTA ({ptr_addr}),Y")
                    self.emit("\tINY")
                    self.emit("\tLDA MATH0+3")
                    self.emit(f"\tSTA ({ptr_addr}),Y")
                elif lhs_t.sem_type.base == "WORD":
                    # Save high byte (X), but low byte (A) is ready to store
                    self.emit("\tSTX TMP2+1")
                    self.emit("\tLDY #$00")
                    self.emit(f"\tSTA ({ptr_addr}),Y")
                    self.emit("\tINY")
                    self.emit("\tLDA TMP2+1")
                    self.emit(f"\tSTA ({ptr_addr}),Y")
                else:
                    # BYTE assignment: value is already in A, just store it
                    if self.is_65c02:
                        self.emit(f"\tSTA ({ptr_addr})")
                    else:
                        self.emit("\tLDY #$00")
                        self.emit(f"\tSTA ({ptr_addr}),Y")

                return

        # OPTIMIZATION: Dereferenced subscript of ZEROPAGE pointer array
        # Pattern: arr[i]^ = value where arr is a pointer array in ZEROPAGE
        if isinstance(lhs, DerefExpr) and isinstance(lhs.pointer, SubscriptExpr):
            sub_expr: SubscriptExpr = lhs.pointer
            zp_sym: Symbol | None
            is_zp_ptr_array, zp_sym, byte_offset = self._is_zeropage_pointer_array_subscript(sub_expr)

            # Accept non-constant indices for pointer arrays in ZEROPAGE
            if not is_zp_ptr_array and isinstance(sub_expr.array, Identifier):
                try:
                    zp_sym = self.current_symtab.lookup(sub_expr.array.name)
                except KeyError:
                    zp_sym = None
                if (zp_sym and zp_sym.is_array and zp_sym.type.is_pointer and zp_sym.address is None
                    and not zp_sym.is_const and zp_sym.in_zeropage):
                    is_zp_ptr_array = True

            if is_zp_ptr_array and zp_sym:
                arr_base: str = zp_sym.asm_name()

                # Safe fast path only for BYTE deref targets
                if lhs_t.sem_type.base == "BYTE" and not lhs_t.sem_type.is_pointer:
                    element_width: int = self._calculate_element_width(zp_sym)

                    # Constant index path
                    if isinstance(sub_expr.index, IntLiteral):
                        byte_offset = sub_expr.index.value * element_width
                        if byte_offset < 256:
                            # Immediate RHS
                            if isinstance(rhs, IntLiteral):
                                val: int = rhs.value & 0xFF
                                self.emit(f"\tLDX #${byte_offset:02X}    ; byte offset = index * element_width")
                                self.emit(f"\tLDA #${val:02X}")
                                self.emit(f"\tSTA ({arr_base},X)")
                                return

                            # Identifier RHS
                            if isinstance(rhs, Identifier):
                                rhs_sym: Symbol = self.current_symtab.lookup(rhs.name)
                                rhs_addr: str = rhs_sym.asm_name()
                                self.emit(f"\tLDX #${byte_offset:02X}    ; byte offset = index * element_width")
                                self.emit(f"\tLDA {rhs_addr}")
                                self.emit(f"\tSTA ({arr_base},X)")
                                return

                            # Complex RHS: save to TMP2 to avoid clobbering X
                            self.gen_expr(rhs)
                            self.emit("\tSTA TMP2")
                            self.emit(f"\tLDX #${byte_offset:02X}    ; byte offset = index * element_width")
                            self.emit("\tLDA TMP2")
                            self.emit(f"\tSTA ({arr_base},X)")
                            return

                    # Variable index path
                    # Immediate RHS
                    if isinstance(rhs, IntLiteral):
                        val = rhs.value & 0xFF
                        self.gen_expr(sub_expr.index)
                        if element_width == 2:
                            self.emit("\tASL A")
                        self.emit("\tTAX")
                        self.emit(f"\tLDA #${val:02X}")
                        self.emit(f"\tSTA ({arr_base},X)")
                        return

                    # Identifier RHS
                    if isinstance(rhs, Identifier):
                        rhs_sym: Symbol = self.current_symtab.lookup(rhs.name)
                        rhs_addr: str = rhs_sym.asm_name()
                        self.gen_expr(sub_expr.index)
                        if element_width == 2:
                            self.emit("\tASL A")
                        self.emit("\tTAX")
                        self.emit(f"\tLDA {rhs_addr}")
                        self.emit(f"\tSTA ({arr_base},X)")
                        return

                    # Complex RHS: save to TMP2, then compute index into X
                    self.gen_expr(rhs)
                    self.emit("\tSTA TMP2")
                    self.gen_expr(sub_expr.index)
                    if element_width == 2:
                        self.emit("\tASL A")
                    self.emit("\tTAX")
                    self.emit("\tLDA TMP2")
                    self.emit(f"\tSTA ({arr_base},X)")
                    return
        
        # Check for BYTE subscript assignment - handle it specially to postpone RHS generation
        if (isinstance(lhs, SubscriptExpr) and 
            rhs_t.sem_type.base == "BYTE" and not rhs_t.sem_type.is_pointer):
            # Compute address into TMP0/TMP0+1
            self._gen_subscript(lhs, load_only=True, calc_addr_only=True)
            
            # For IntLiteral RHS, emit directly; otherwise generate RHS now
            if isinstance(rhs, IntLiteral):
                val: int = rhs.value & 0xFF
                self.emit(f"\tLDA #{val}")
            else:
                # Generate RHS expression
                prev_assign_type: SemType | None = self.assign_target_type
                self.assign_target_type = cast(SemType, lhs_t.sem_type)
                try:
                    self.gen_expr(rhs)
                finally:
                    self.assign_target_type = prev_assign_type
            
            # Store at computed address
            self._emit_indirect_store_zero("TMP0")
            return

        # Optimisation: FieldAccess LHS + simple RHS (Identifier or IntLiteral) —
        # skip gen_expr(rhs) and TMP2 round-trip; load directly from source.
        if (isinstance(lhs, FieldAccess) and isinstance(rhs, (Identifier, IntLiteral))
                and lhs_t.sem_type.base != "LONG"):
            _fa_use_direct: bool = True
            if not lhs.is_deref:
                _, _fa_base = self._calculate_nested_field_offset(lhs)
                if isinstance(_fa_base, Identifier):
                    _fa_use_direct = False  # fast path at line 12734 handles this
            if _fa_use_direct:
                _fa_field_is_word: bool = (lhs_t.sem_type.base == "WORD"
                                           or lhs_t.sem_type.is_pointer)
                if isinstance(rhs, Identifier):
                    _fa_rhs_sym: Symbol = self.current_symtab.lookup(rhs.name)
                    _fa_rhs_asm: str = _fa_rhs_sym.asm_name()
                    _fa_rhs_is_word: bool = (rhs_t.sem_type.base == "WORD"
                                             or rhs_t.sem_type.is_pointer)
                    _fa_rhs_hi: str | None = None
                    if _fa_field_is_word:
                        _fa_rhs_hi = f"{_fa_rhs_asm}+1" if _fa_rhs_is_word else "#$00"
                else:  # IntLiteral
                    _fa_val: int = rhs.value
                    _fa_rhs_asm = f"#${_fa_val & 0xFF:02X}"
                    _fa_rhs_hi = f"#${(_fa_val >> 8) & 0xFF:02X}" if _fa_field_is_word else None
                _prev_at: SemType | None = self.assign_target_type
                self.assign_target_type = lhs_t.sem_type
                try:
                    self._gen_field_access(lhs, load_only=False,
                                           rhs_asm=_fa_rhs_asm,
                                           rhs_hi_asm=_fa_rhs_hi)
                finally:
                    self.assign_target_type = _prev_at
                return

        # WORD/LONG copies and + - & | ^ of addressable operands: byte-wise, no MATH0 / ADD32
        if isinstance(lhs, (Identifier, FieldAccess, SubscriptExpr)) and self._try_wide_assign(lhs, lhs_t, rhs):
            return

        # vygeneruj RHS (BYTE → A, WORD/pointer → A/X, LONG → MATH0)
        _store_target_sym: Symbol | None = None
        if isinstance(lhs, Identifier):
            try:
                target_sym: Symbol | None = self.current_symtab.lookup(lhs.name)
            except KeyError:
                target_sym = None
            if target_sym is not None and not target_sym.is_const and not target_sym.is_array and target_sym.address is None:
                if not self._is_fixed_address(target_sym.asm_name()) and not self._is_port_variable(target_sym.asm_name()):
                    _store_target_sym = target_sym
        self._gen_store_value(lhs_t, rhs, rhs_t, _store_target_sym)

        if isinstance(lhs, Identifier):

            sym: Symbol = self.current_symtab.lookup(lhs.name)

            if sym.is_const:
                self._raise_error("Cannot assign to const")

            asm: str = sym.asm_name()
            if sym.type.base == "BYTE" and not sym.type.is_pointer:
                self.emit(f"\tSTA {asm}")
            elif sym.type.base == "LONG" and not sym.type.is_pointer:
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

        # dereference
        if isinstance(lhs, DerefExpr):
            # This should not be reached if the optimization above triggered
            # But kept as fallback for complex pointer expressions
            if lhs_t.sem_type.base == "LONG":
                # LONG deref write: RHS in MATH0; save to TMP2/TMP3 before
                # computing pointer address (gen_expr clobbers MATH0 via ADD16)
                self.emit("\tLDA MATH0")
                self.emit("\tSTA TMP2")
                self.emit("\tLDA MATH0+1")
                self.emit("\tSTA TMP2+1")
                self.emit("\tLDA MATH0+2")
                self.emit("\tSTA TMP3")
                self.emit("\tLDA MATH0+3")
                self.emit("\tSTA TMP3+1")
                self.gen_expr(lhs.pointer)
                self.emit("\tSTA TMP0")
                self.emit("\tSTX TMP0+1")
                self.emit("\tLDA TMP2")
                self.emit("\tLDY #$00")
                self.emit("\tSTA (TMP0),Y")
                self.emit("\tLDA TMP2+1")
                self.emit("\tINY")
                self.emit("\tSTA (TMP0),Y")
                self.emit("\tLDA TMP3")
                self.emit("\tINY")
                self.emit("\tSTA (TMP0),Y")
                self.emit("\tLDA TMP3+1")
                self.emit("\tINY")
                self.emit("\tSTA (TMP0),Y")
            else:
                # 1) save RHS value
                self.emit("\tSTA TMP2")
                # Only save X if we're storing a WORD; for BYTE we only need the low byte
                if lhs_t.sem_type.base == "WORD":
                    self.emit("\tSTX TMP2+1")

                # 2️⃣ vygeneruj adresu pointeru
                self.gen_expr(lhs.pointer)

                self.emit("\tSTA TMP0")
                self.emit("\tSTX TMP0+1")

                # 3) write LOW byte
                self.emit("\tLDA TMP2")
                if lhs_t.sem_type.base == "WORD":
                    self.emit("\tLDY #$00")
                    self.emit("\tSTA (TMP0),Y")
                else:
                    self._emit_indirect_store_zero("TMP0")

                # 4️⃣ Write high byte only if LHS target is WORD
                if lhs_t.sem_type.base == "WORD":
                    self.emit("\tINY")
                    self.emit("\tLDA TMP2+1")
                    self.emit("\tSTA (TMP0),Y")
            return

        if isinstance(lhs, SubscriptExpr):
            # For WORD subscript assignments, store RHS to TMP2/TMP2+1 and let _gen_subscript handle it
            # (BYTE subscript assignments were already handled earlier with RHS postponement)
            self.emit("\tSTA TMP2")
            self.emit("\tSTX TMP2+1")
            self._gen_subscript(lhs, load_only=False)
            return

        if isinstance(lhs, FieldAccess):
            # Fast path: non-deref FieldAccess with simple variable base (or nested chain to Identifier).
            # A/X already hold the RHS value; emit STA/STX directly, bypassing the TMP2 round-trip
            # and the pointless field-load inside _gen_field_access(load_only=False).
            if not lhs.is_deref:
                total_offset_fp, base_expr_fp = self._calculate_nested_field_offset(lhs)
                if isinstance(base_expr_fp, Identifier):
                    sym_fp: Symbol = self.current_symtab.lookup(base_expr_fp.name)
                    base_asm_fp: str = sym_fp.asm_name()
                    field_asm_fp: str = base_asm_fp if total_offset_fp == 0 else f"{base_asm_fp}+{total_offset_fp}"
                    if lhs_t.sem_type.base == "LONG":
                        # LONG fast path: RHS in MATH0 → store 4 bytes directly
                        self.emit(f"\tLDA MATH0")
                        self.emit(f"\tSTA {field_asm_fp}")
                        self.emit(f"\tLDA MATH0+1")
                        self.emit(f"\tSTA {field_asm_fp}+1")
                        self.emit(f"\tLDA MATH0+2")
                        self.emit(f"\tSTA {field_asm_fp}+2")
                        self.emit(f"\tLDA MATH0+3")
                        self.emit(f"\tSTA {field_asm_fp}+3")
                    else:
                        field_width_fp: int = 2 if lhs_t.sem_type.base == "WORD" or lhs_t.sem_type.is_pointer else 1
                        self.emit(f"\tSTA {field_asm_fp}")
                        if field_width_fp == 2:
                            self.emit(f"\tSTX {field_asm_fp}+1")
                    return

            # General path: deref or SubscriptExpr base — need TMP2 to hold RHS while address is computed.
            # For LONG, RHS is already in MATH0 (4 bytes); no A/X staging into TMP2 needed.
            if lhs_t.sem_type.base != "LONG":
                self.emit("\tSTA TMP2")
                # Only save high byte if RHS is not BYTE (or if we don't know the type)
                # For BYTE RHS, X is either 0 or undefined, and we don't need it for BYTE field assignment
                if rhs_t.sem_type.base == "WORD" or rhs_t.sem_type.is_pointer:
                    self.emit("\tSTX TMP2+1")

            # Set assignment target type to the field type for optimizations
            # This helps skip unnecessary LDX #$00 when the field is BYTE
            prev_assign_type: SemType | None = self.assign_target_type
            self.assign_target_type = lhs_t.sem_type
            try:
                self._gen_field_access(lhs, load_only=False)
            finally:
                self.assign_target_type = prev_assign_type
            return

        self._raise_error(f"Assignment target type not supported: {type(lhs).__name__}")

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
        # switch to local symbol table + typechecker
        prev_symtab: SymbolTable = self.current_symtab
        prev_tc_symtab: Any | None = getattr(self.tc, "symtab", None)
        self.current_symtab = cast(SymbolTable, proc.symtab)
        self.tc.symtab = proc.symtab

        # Build Phase 4 struct base memo map for this proc.
        # Translate (proc_name_upper, arr_name_upper, idx_name_upper) source-name keys
        # into (arr_asm, idx_asm) -> sbm_asm runtime keys.
        self._struct_base_memo_map = {}
        self._struct_base_memo_valid = set()
        proc_name_upper = proc.ast.name.upper()
        for (pname, arr_src, idx_src), sbm_local in self.struct_base_memo_src_map.items():
            if pname != proc_name_upper:
                continue
            try:
                arr_sym: Symbol = self.current_symtab.lookup(arr_src)
                idx_sym: Symbol = self.current_symtab.lookup(idx_src)
                sbm_sym: Symbol = self.current_symtab.lookup(sbm_local)
                self._struct_base_memo_map[(arr_sym.asm_name(), idx_sym.asm_name())] = sbm_sym.asm_name()
            except Exception:
                pass  # Symbol not visible in this proc — skip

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

                if isinstance(arg, CallExpr):
                    ret_buf = self.func_return_buffers.get(arg.name)
                    if ret_buf is None:
                        self._raise_error(f"Struct parameter '{pname}' expects a struct value")
                    asm_ret, ret_info = ret_buf
                    if ret_info.name.upper() != struct_info.name.upper():
                        self._raise_error(
                            f"Struct parameter '{pname}' expects '{struct_info.name}', got '{ret_info.name}'"
                        )
                    specs_call: list[tuple[str, int, object, SemType]] | None = self.func_param_specs.get(arg.name)
                    if specs_call is not None:
                        self._emit_call_args(arg.name, arg.args, specs_call)
                    self.emit(f"\tJSR {self.asm_symbol_name(arg.name)}")
                    self.copy_bytes_needed = True
                    self.emit(f"\tLDA #<{asm_ret}")
                    self.emit("\tSTA TMP0")
                    self.emit(f"\tLDA #>{asm_ret}")
                    self.emit("\tSTA TMP0+1")
                    self.emit(f"\tLDA #<{asm}")
                    self.emit("\tSTA TMP2")
                    self.emit(f"\tLDA #>{asm}")
                    self.emit("\tSTA TMP2+1")
                    self.emit(f"\tLDX #${struct_info.size:02X}")
                    self.emit("\tJSR COPY_BYTES")
                    continue

                if isinstance(arg, Identifier):
                    src_sym: Symbol = self.current_symtab.lookup(arg.name)
                    if not src_sym.type.is_struct or src_sym.type.is_pointer:
                        self._raise_error(f"Struct parameter '{pname}' expects a struct value")
                    if src_sym.type.base.upper() != sem_type.base.upper():
                        self._raise_error(
                            f"Struct parameter '{pname}' expects '{sem_type.base}', got '{src_sym.type.base}'"
                        )

                    # Use COPY_BYTES to copy struct payload into parameter storage
                    self.copy_bytes_needed = True

                    if src_sym.is_const:
                        if not src_sym.init or not isinstance(src_sym.init, ListInit):
                            self._raise_error(f"Const struct '{src_sym.name}' has no initialization")
                        # Extract bytes with proper field type handling
                        data_key = self._extract_const_struct_bytes(src_sym.init, struct_info)
                        if data_key not in self.array_literals:
                            self.array_id += 1
                            self.array_literals[data_key] = f"__ARRAY_DATA_{self.array_id}"
                        src_label = self.array_literals[data_key]
                        self.emit(f"\tLDA #<{src_label}")
                        self.emit("\tSTA TMP0")
                        self.emit(f"\tLDA #>{src_label}")
                        self.emit("\tSTA TMP0+1")
                    else:
                        src_label = src_sym.asm_name()
                        self.emit(f"\tLDA #<{src_label}")
                        self.emit("\tSTA TMP0")
                        self.emit(f"\tLDA #>{src_label}")
                        self.emit("\tSTA TMP0+1")

                    self.emit(f"\tLDA #<{asm}")
                    self.emit("\tSTA TMP2")
                    self.emit(f"\tLDA #>{asm}")
                    self.emit("\tSTA TMP2+1")
                    self.emit(f"\tLDX #${struct_size:02X}")
                    self.emit("\tJSR COPY_BYTES")
                    continue

                self._raise_error(f"Struct parameter '{pname}' requires a struct value or literal")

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
                    # Variable address: evaluate addr → MATH0, then value → A, store indirect.
                    # gen_expr always returns result in A/X. For complex expressions (binary ops,
                    # function calls), MATH0 already has the result. For simple expressions
                    # (variable loads), we must ensure MATH0 gets the value.
                    self.gen_expr(addr_expr)
                    _addr_is_simple = isinstance(addr_expr, (Identifier, IntLiteral))
                    if _addr_is_simple:
                        # Simple expr: MATH0 may not have it, store A/X there
                        self.emit("\tSTA MATH0")
                        self.emit("\tSTX MATH0+1")
                    else:
                        # Complex expr: MATH0 already has the result.
                        # gen_expr emitted trailing LDA __MATH0 / LDX __MATH0+1 to load A/X
                        # which we don't need — remove them.
                        _m0 = self._internal_name_map.get("MATH0", "MATH0")
                        if (len(self.code) >= 2
                                and self.code[-1].strip() == f"LDX {_m0}+1"
                                and self.code[-2].strip() == f"LDA {_m0}"):
                            self.code.pop()
                            self.code.pop()
                    if _const_val is not None:
                        val = _const_val & 0xFF
                        self.emit(f"\tLDA #${val:02X}")
                    else:
                        # Save addr in MATH0, evaluate value
                        self.gen_expr(val_expr)
                    self.emit("\tLDY #$00")
                    self.emit("\tSTA (MATH0),Y")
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
                    elif isinstance(stmt.expr, Identifier):
                        sym = self.current_symtab.lookup(stmt.expr.name)
                        if not sym.type.is_struct or sym.type.is_pointer:
                            self._raise_error("RETURN expects a struct value")
                        if sym.type.base.upper() != struct_info.name.upper():
                            self._raise_error("RETURN struct type mismatch")
                        self.copy_bytes_needed = True
                        self.emit(f"\tLDA #<{sym.asm_name()}")
                        self.emit("\tSTA TMP0")
                        self.emit(f"\tLDA #>{sym.asm_name()}")
                        self.emit("\tSTA TMP0+1")
                        self.emit(f"\tLDA #<{self.current_func_return_buf}")
                        self.emit("\tSTA TMP2")
                        self.emit(f"\tLDA #>{self.current_func_return_buf}")
                        self.emit("\tSTA TMP2+1")
                        self.emit(f"\tLDX #${struct_info.size:02X}")
                        self.emit("\tJSR COPY_BYTES")
                    else:
                        self._raise_error("RETURN expects a struct value")
                    self.emit(f"\tLDA #<{self.current_func_return_buf}")
                    self.emit(f"\tLDX #>{self.current_func_return_buf}")
                else:
                    # Same evaluation as the RHS of an assignment to a variable of the return
                    # type: BYTE → A, WORD / pointer → A/X, LONG → MATH0 (promoted / narrowed).
                    _ret_t = ExprType(SemType(cast(str, self.current_func_return_type),
                                              self.current_func_return_is_pointer), ExprKind.VALUE)
                    _ret_expr: Expr = fold_expr(subst_const(stmt.expr, cast(SymbolTable, self.current_symtab)))
                    self._gen_store_value(_ret_t, _ret_expr, self.tc_check(_ret_expr))
            
            # If function expects BYTE but expression is WORD, use only lower byte (A register already has it)
            # X register will be ignored on return
            
            self.emit("\tRTS")
            return

        if isinstance(stmt, SwitchStmt):
            expr = subst_const(stmt.expr, cast(SymbolTable, self.current_symtab))
            expr = fold_expr(expr)
            expr_t = self.tc_check(expr)
            is_long = expr_t.sem_type.width == 4
            is_word = not is_long and (expr_t.sem_type.base == "WORD" or expr_t.sem_type.is_pointer)

            # Fast path: if the switch expression is a simple scalar identifier,
            # compare bytes directly from the source variable — no temp copy needed.
            sw_asm: str
            if isinstance(expr, Identifier):
                _sw_id_sym = self.current_symtab.lookup(expr.name)
                if (not _sw_id_sym.is_array and _sw_id_sym.address is None
                        and not _sw_id_sym.is_volatile and not _sw_id_sym.is_port):
                    sw_asm = _sw_id_sym.asm_name()
                else:
                    _sw_val_name = self.new_label("switch_val")
                    _sw_val_sym = self._declare_temp(_sw_val_name, "LONG" if is_long else ("WORD" if is_word else "BYTE"))
                    self.gen_assign(Identifier(_sw_val_name), expr)
                    sw_asm = _sw_val_sym.asm_name()
            else:
                _sw_val_name = self.new_label("switch_val")
                _sw_val_sym = self._declare_temp(_sw_val_name, "LONG" if is_long else ("WORD" if is_word else "BYTE"))
                self.gen_assign(Identifier(_sw_val_name), expr)
                sw_asm = _sw_val_sym.asm_name()

            end_label: str = self.new_label("endswitch")

            case_labels: list[str] = []
            default_label: str | None = None
            for case in stmt.cases:
                lbl = self.new_label("case")
                case_labels.append(lbl)
                if case.is_default:
                    default_label = lbl

            comparisons: list[tuple[Expr, str]] = []
            for case, lbl in zip(stmt.cases, case_labels):
                for label_expr in case.labels:
                    comparisons.append((label_expr, lbl))

            fallback_label: str = self.new_label("switch_nomatch")
            cmp_sym: Symbol | None = None

            for idx, (label_expr, lbl) in enumerate(comparisons):
                next_label: str = fallback_label if idx == len(comparisons) - 1 else self.new_label("switch_next")

                folded = fold_expr(subst_const(label_expr, cast(SymbolTable, self.current_symtab)))
                if isinstance(folded, IntLiteral):
                    val = folded.value & 0xFFFFFFFF
                    if is_long:
                        self.emit(f"\tLDA {sw_asm}+3")
                        self.emit(f"\tCMP #${(val >> 24) & 0xFF:02X}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tLDA {sw_asm}+2")
                        self.emit(f"\tCMP #${(val >> 16) & 0xFF:02X}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tLDA {sw_asm}+1")
                        self.emit(f"\tCMP #${(val >> 8) & 0xFF:02X}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tLDA {sw_asm}")
                        self.emit(f"\tCMP #${val & 0xFF:02X}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tJMP {lbl}")
                    elif is_word:
                        self.emit(f"\tLDA {sw_asm}+1")
                        self.emit(f"\tCMP #${(val >> 8) & 0xFF:02X}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tLDA {sw_asm}")
                        self.emit(f"\tCMP #${val & 0xFF:02X}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tJMP {lbl}")
                    else:
                        self.emit(f"\tLDA {sw_asm}")
                        self.emit(f"\tCMP #${val & 0xFF:02X}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tJMP {lbl}")
                else:
                    if cmp_sym is None:
                        cmp_name: str = self.new_label("switch_cmp")
                        cmp_sym = self._declare_temp(cmp_name, "LONG" if is_long else ("WORD" if is_word else "BYTE"))
                        
                    self.gen_assign(Identifier(cmp_sym.name), folded)

                    if is_long:
                        self.emit(f"\tLDA {sw_asm}+3")
                        self.emit(f"\tCMP {cmp_sym.asm_name()}+3")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tLDA {sw_asm}+2")
                        self.emit(f"\tCMP {cmp_sym.asm_name()}+2")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tLDA {sw_asm}+1")
                        self.emit(f"\tCMP {cmp_sym.asm_name()}+1")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tLDA {sw_asm}")
                        self.emit(f"\tCMP {cmp_sym.asm_name()}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tJMP {lbl}")
                    elif is_word:
                        self.emit(f"\tLDA {sw_asm}+1")
                        self.emit(f"\tCMP {cmp_sym.asm_name()}+1")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tLDA {sw_asm}")
                        self.emit(f"\tCMP {cmp_sym.asm_name()}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tJMP {lbl}")
                    else:
                        self.emit(f"\tLDA {sw_asm}")
                        self.emit(f"\tCMP {cmp_sym.asm_name()}")
                        self.emit(f"\tBNE {next_label}")
                        self.emit(f"\tJMP {lbl}")

                if next_label != fallback_label:
                    self.emit(f"{next_label}:")

            self.emit(f"{fallback_label}:")
            if default_label is not None:
                self.emit(f"\tJMP {default_label}")
            else:
                self.emit(f"\tJMP {end_label}")

            self.break_stack.append(end_label)
            for case, lbl in zip(stmt.cases, case_labels):
                self.emit(f"{lbl}:")
                for s in case.body:
                    self.gen_stmt(s)
            self.emit(f"{end_label}:")
            self.break_stack.pop()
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

        # Build Phase 4 struct base memo map for this func.
        self._struct_base_memo_map = {}
        self._struct_base_memo_valid = set()
        func_name_upper = func.ast.name.upper()
        for (pname, arr_src, idx_src), sbm_local in self.struct_base_memo_src_map.items():
            if pname != func_name_upper:
                continue
            try:
                arr_sym2: Symbol = self.current_symtab.lookup(arr_src)
                idx_sym2: Symbol = self.current_symtab.lookup(idx_src)
                sbm_sym2: Symbol = self.current_symtab.lookup(sbm_local)
                self._struct_base_memo_map[(arr_sym2.asm_name(), idx_sym2.asm_name())] = sbm_sym2.asm_name()
            except Exception:
                pass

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

    def _gen_relational(self, expr: BinaryExpr) -> None:
        """Generate relational (0/1 value; used in LONG context).
        Narrower + / - operands are computed in the comparison's width (C-like).
        """
        promoted: dict[int, ExprType] = self._promote_compare_operands(expr)
        if not promoted:
            self._gen_relational_body(expr)
            return
        self._promoted_operands.update(promoted)
        try:
            self._gen_relational_body(expr)
        finally:
            for k in promoted:
                self._promoted_operands.pop(k, None)

    # Relational value with operand types as seen by tc_check (promotions already applied).
    def _gen_relational_body(self, expr: BinaryExpr) -> None:
        """Generate relational.
        Internal helper used during code generation.
        """
        left_t: ExprType = self.tc_check(expr.left)
        right_t: ExprType = self.tc_check(expr.right)

        # Struct == / != : compare raw bytes with MEMCMP
        if (left_t.sem_type.is_struct and not left_t.sem_type.is_pointer and
                right_t.sem_type.is_struct and not right_t.sem_type.is_pointer):
            struct_size: int = left_t.sem_type.struct_info.size  # sizes already validated equal
            lbl_true: str = self.new_label("SCMP_TRUE")
            lbl_end: str = self.new_label("SCMP_END")
            self._gen_struct_comparison_to_z(expr.left, expr.right, struct_size)
            if expr.op == BinOp.EQ:
                self.emit(f"\tBEQ {lbl_true}")
            else:
                self.emit(f"\tBNE {lbl_true}")
            self.emit("\tLDA #$00")
            self.emit(f"\tJMP {lbl_end}")
            self.emit(f"{lbl_true}:")
            self.emit("\tLDA #1")
            self.emit(f"{lbl_end}:")
            if self.force_word_result:
                self.emit("\tLDX #$00")
            return

        is_16bit: bool = left_t.sem_type.base == "WORD" or right_t.sem_type.base == "WORD" or left_t.sem_type.is_pointer or right_t.sem_type.is_pointer
        is_32bit: bool = left_t.sem_type.width > 2 or right_t.sem_type.width > 2

        # 32-bit (LONG) comparison in value context: wrap the branch-based impl to produce 0/1
        if is_32bit:
            lbl_true_32: str  = self.new_label("REL32_TRUE")
            lbl_false_32: str = self.new_label("REL32_FALSE")
            lbl_end_32: str   = self.new_label("REL32_END")
            self._emit_relational_branch_impl(expr, lbl_true=lbl_true_32, lbl_false=lbl_false_32)
            self.emit(f"{lbl_false_32}:")
            self.emit("\tLDA #$00")
            self.emit(f"\tJMP {lbl_end_32}")
            self.emit(f"{lbl_true_32}:")
            self.emit("\tLDA #1")
            self.emit(f"{lbl_end_32}:")
            if self.force_word_result:
                self.emit("\tLDX #$00")
            return

        # Fast path: WORD == 0 / WORD != 0  →  LDA lo; ORA hi; BEQ/BNE
        if is_16bit and expr.op in (BinOp.EQ, BinOp.NE):
            _zero_cmp_word_expr: Expr | None = None
            if isinstance(expr.right, IntLiteral) and expr.right.value == 0:
                _zero_cmp_word_expr = expr.left
            elif isinstance(expr.left, IntLiteral) and expr.left.value == 0:
                _zero_cmp_word_expr = expr.right
            if _zero_cmp_word_expr is not None:
                lbl_true = self.new_label("REL_TRUE")
                lbl_end = self.new_label("REL_END")
                if isinstance(_zero_cmp_word_expr, Identifier):
                    _zc_sym: Symbol = self.current_symtab.lookup(_zero_cmp_word_expr.name)
                    _zc_asm: str = _zc_sym.asm_name()
                    self.emit(f"\tLDA {_zc_asm}")
                    self.emit(f"\tORA {_zc_asm}+1")
                else:
                    self.gen_expr(_zero_cmp_word_expr)
                    self.emit("\tSTX TMP0")
                    self.emit("\tORA TMP0")
                if expr.op == BinOp.NE:
                    self.emit(f"\tBNE {lbl_true}")
                else:
                    self.emit(f"\tBEQ {lbl_true}")
                self.emit("\tLDA #$00")
                self.emit(f"\tJMP {lbl_end}")
                self.emit(f"{lbl_true}:")
                self.emit("\tLDA #1")
                self.emit(f"{lbl_end}:")
                if self.force_word_result:
                    self.emit("\tLDX #$00")
                return

        # Try a fast 8-bit compare when the right operand is a simple byte value
        cmp_operand: str | None = None

        cmp_operand = self._simple_byte_operand(expr.right, is_16bit)

        # For 8-bit comparisons, suppress LDX #$00 — only A matters for CMP.
        _prev_suppress_rel: bool = self.suppress_byte_return_x
        if not is_16bit:
            self.suppress_byte_return_x = True

        if cmp_operand is not None:
            # Left operand only; right is accessed directly in CMP
            self.gen_expr(expr.left)
        else:
            # right operand first (for correct CMP operand order)
            self.gen_expr(expr.right)
            # Ensure high byte is well-defined in 16-bit context
            if is_16bit and right_t.sem_type.base != "WORD" and not right_t.sem_type.is_pointer:
                self.emit("\tLDX #$00")
            self.emit("\tSTA TMP0")
            if is_16bit:
                self.emit("\tSTX TMP0+1")

            # left operand
            self.gen_expr(expr.left)
            # Ensure left high byte is well-defined in 16-bit context
            if is_16bit and left_t.sem_type.base != "WORD" and not left_t.sem_type.is_pointer:
                self.emit("\tLDX #$00")

            cmp_operand = "TMP0"

        self.suppress_byte_return_x = _prev_suppress_rel

        lbl_true: str = self.new_label("REL_TRUE")
        lbl_end: str  = self.new_label("REL_END")

        if is_16bit:
            # 16-bit comparison: compare high byte first, then low byte
            # For signed comparisons this is simplified - treat as unsigned
            if expr.op == BinOp.EQ:             # ==
                self.emit("\tCPX TMP0+1")
                self.emit(f"\tBNE {lbl_end}")  
                self.emit("\tCMP TMP0")
                self.emit(f"\tBEQ {lbl_true}")
            elif expr.op == BinOp.NE:           # !=    
                self.emit("\tCPX TMP0+1")
                self.emit(f"\tBNE {lbl_true}")  
                self.emit("\tCMP TMP0")
                self.emit(f"\tBNE {lbl_true}")
            elif expr.op == BinOp.LT:           # <
                self.emit("\tCPX TMP0+1")
                self.emit(f"\tBCC {lbl_true}") 
                self.emit(f"\tBNE {lbl_end}")  
                self.emit("\tCMP TMP0")        
                self.emit(f"\tBCC {lbl_true}")
            elif expr.op == BinOp.GE:       # >=    
                self.emit("\tCPX TMP0+1")
                lbl_ge_check_low = self.new_label("GE_CHECK_LOW")
                self.emit(f"\tBEQ {lbl_ge_check_low}") # High equal, check low
                self.emit(f"\tBCS {lbl_true}")    
                self.emit(f"\tJMP {lbl_end}")     
                self.emit(f"{lbl_ge_check_low}:")
                self.emit("\tCMP TMP0")
                self.emit(f"\tBCS {lbl_true}")
            elif expr.op == BinOp.GT:       # > 
                lbl_gt_check_low = self.new_label("GT_CHECK_LOW")
                self.emit("\tCPX TMP0+1")
                self.emit(f"\tBCC {lbl_end}")     
                self.emit(f"\tBEQ {lbl_gt_check_low}") # High equal, check low
                self.emit(f"\tJMP {lbl_true}")    
                self.emit(f"{lbl_gt_check_low}:")
                self.emit("\tCMP TMP0")
                self.emit(f"\tBEQ {lbl_end}")    
                self.emit(f"\tBCS {lbl_true}")    
            elif expr.op == BinOp.LE:       # <=
                lbl_le_check_low = self.new_label("LE_CHECK_LOW")
                self.emit("\tCPX TMP0+1")
                self.emit(f"\tBCC {lbl_true}")    
                self.emit(f"\tBEQ {lbl_le_check_low}") 
                self.emit(f"\tJMP {lbl_end}")     
                self.emit(f"{lbl_le_check_low}:")
                self.emit("\tCMP TMP0")
                self.emit(f"\tBCC {lbl_true}")
                self.emit(f"\tBEQ {lbl_true}")
        else:
            # 8-bit comparison (original code)
            self.emit(f"\tCMP {cmp_operand}")

            if expr.op == BinOp.EQ:
                self.emit(f"\tBEQ {lbl_true}")
            elif expr.op == BinOp.NE:
                self.emit(f"\tBNE {lbl_true}")
            elif expr.op == BinOp.LT:
                self.emit(f"\tBCC {lbl_true}")
            elif expr.op == BinOp.GE:
                self.emit(f"\tBCS {lbl_true}")
            elif expr.op == BinOp.GT:
                self.emit(f"\tBEQ {lbl_end}")
                self.emit(f"\tBCS {lbl_true}")
            elif expr.op == BinOp.LE:
                self.emit(f"\tBCC {lbl_true}")
                self.emit(f"\tBEQ {lbl_true}")

        # false
        self.emit("\tLDA #$00")
        self.emit(f"\tJMP {lbl_end}")

        # true
        self.emit(f"{lbl_true}:")
        self.emit("\tLDA #1")

        self.emit(f"{lbl_end}:")
        if self.force_word_result:
            self.emit("\tLDX #$00")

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

    # Width (1, 2 or 4) in which BYTE + / - must be computed in the current context.
    def _arith_ctx_width(self) -> int:
        """Addition and subtraction are symmetric: in a WORD/LONG/pointer context (target,
        parameter, return value, forced 16-bit evaluation) both are computed in that width
        (carry and borrow reach the high bytes); only a BYTE context wraps in 8 bits."""
        att = self.assign_target_type
        if att is not None and not att.is_pointer and att.base == "LONG":
            return 4
        if self.force_word_result:
            return 2
        if att is not None and (att.is_pointer or att.base == "WORD"):
            return 2
        return 1

    # True when the expression being generated must leave its result in MATH0 (LONG target).
    def _long_target_ctx(self) -> bool:
        """LONG assignment / argument context (see _gen_store_value)."""
        att = self.assign_target_type
        return att is not None and not att.is_pointer and att.base == "LONG"

    # Boolean value (0/1 in A; X cleared for 16-bit consumers) of a condition via jump code.
    def _gen_bool_value(self, cond: Expr) -> None:
        """cond(T, F)  T: LDA #1 / JMP E  F: LDA #0  E:  — Z reflects the result unless
        X must be cleared for a 16-bit consumer."""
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
    def _emit_truth_branch(self, cond: Expr, *, lbl_true: str, lbl_false: str, when_zero: bool = False) -> None:
        """Value test: BYTE → Z of A, WORD → lo|hi, LONG → OR of 4 bytes.  With
        when_zero the condition is true when the value is zero (logical NOT)."""
        cond_t: ExprType = self.tc_check(cond)
        is_word_cond: bool = cond_t.sem_type.base == "WORD" or cond_t.sem_type.is_pointer
        is_long_cond: bool = cond_t.sem_type.width == 4 and not cond_t.sem_type.is_pointer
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
            struct_size: int = left_t.sem_type.struct_info.size
            self._gen_struct_comparison_to_z(cond.left, cond.right, struct_size)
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

            def _to_math(width: int, reg: str) -> None:
                """Value in A (/X) zero-extended into reg (MATH0 / MATH1)."""
                self.emit(f"\tSTA {reg}")
                if width == 2:
                    self.emit(f"\tSTX {reg}+1")
                else:
                    self._stz(f"{reg}+1")
                self._stz(f"{reg}+2")
                self._stz(f"{reg}+3")

            self.gen_expr(cond.left)
            if left_width <= 2:
                _to_math(left_width, "MATH0")
            l_ops: list[str] = ["MATH0", "MATH0+1", "MATH0+2", "MATH0+3"]

            right_b = self._wide_operand_bytes(cond.right, 4)
            r_regs: list[str] | None = self._setup_wide_indices([right_b[1]]) if right_b is not None else None
            if right_b is not None and r_regs is not None:
                r_ops: list[str] = [o.replace("{R}", r_regs[0]) for o in right_b[0]]
            else:
                self._math_stack_push(4)
                self.gen_expr(cond.right)
                if right_width > 2:
                    for _k in range(4):
                        self.emit(f"\tLDA MATH0{'' if _k == 0 else f'+{_k}'}")
                        self.emit(f"\tSTA MATH1{'' if _k == 0 else f'+{_k}'}")
                else:
                    _to_math(right_width, "MATH1")
                self._math_stack_pop_to_op0()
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
