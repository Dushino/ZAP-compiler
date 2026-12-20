# ZAP Compiler — Memory

## Project identity
- ZAP! is a high-level language that compiles to 6502/65C02 assembly using ca65/ld65
- Primary targets: Atari 8-bit, also Apple II, C64, NES
- Written in Python 3.10+; version 0.9.6
- CLI entry point: `compiler.py`

## Key source files
| File | Role |
|---|---|
| tokenizer.py | Lexer → Token list |
| token_types.py | Token type constants |
| parser.py | Recursive-descent parser → AST |
| ast_nodes.py | All AST node dataclasses |
| symbols.py | SymbolTable, ScopedSymbolTable, ProcTable, FuncTable, StructRegistry |
| sema.py | Struct/Enum/Declaration semantic analysis |
| sema_types.py | ExprKind (VALUE/LVALUE/ADDR) + ExprType |
| sema_expr.py | Expression type checker |
| sema_func.py | Function body analysis |
| sema_proc.py | Procedure body analysis |
| compiler_pipeline.py | Main orchestrator (2019 lines); DCE, liveness, variable sharing |
| codegen_expr.py | Code generator (~10,000 lines); control-flow peephole passes |
| regopt.py | -O1: value tracking + liveness of registers, flags, memory |
| asm_flow.py | -O1: control flow graph, routine summaries (call tree), facts across labels, loops |
| asm_model.py | Model of one 6502/65C02 instruction (used by regopt, asm_flow) |
| asm_blocks.py | Hides user ASM blocks from the text passes |
| constfold.py | Constant folding pass |
| constsubst.py | Replaces const/enum refs with literals |
| dce.py | Dead code elimination |
| jump_threading.py | Jump chain simplification |
| label_cleanup.py | Strips unused labels from output asm |
| preprocessor.py | .ifdef/.define conditional compilation; `kept` (lines with and without comments, ASM or not) is the only line view, also for .include/.module |
| module_system.py | Multi-file module loading & merging |
| module_names.py | One global name = one identifier; `#NOEXPORT` names that exist twice become `NAME__MODULE` before merging |
| errors.py | CompileError/SemanticError/SyntaxError/TokenizerError |
| ast_walker.py | Generic AST traversal, names in assembler text |
| sema_shared.py | Statement checks shared by procs and funcs, definite assignment |

## Compilation pipeline (in order)
1. preprocessor.py — conditional compilation (.ifdef/.define)
2. tokenizer.py — lexing
3. parser.py — AST construction (two-pass: struct names collected first)
4. module_system.py — include resolution, module merging, export collection
5. sema.py — struct/enum layout, declaration validation → symbol tables
6. sema_expr.py (via sema_func/proc) — expression type checking
7. sema_func.py / sema_proc.py — body analysis, initialization tracking
8. compiler_pipeline.py — prune unused, liveness analysis, variable slot sharing
9. codegen_expr.py — AST → 6502 assembly (tree walk; the RPN evaluator was removed 2026-12-12)
10. -O1: regopt.py and `peephole_optimize` (control flow only) alternate until nothing changes
11. jump_threading.py / label_cleanup.py — post-process assembly text

## Type system (three phases)
- **AST phase**: `TypeNode(base, is_pointer)` — syntactic only
- **Semantic phase**: `SemType(base, is_pointer, struct_info)` — with struct metadata
- **Expression phase**: `ExprType = SemType + ExprKind`
  - VALUE: r-value (literals, temporaries)
  - LVALUE: assignable memory location
  - ADDR: address/pointer of something

## Operator processing
- Type promotion: BYTE → WORD → LONG when operand widths differ
- Pointer arithmetic (C-style): PTR+INT, INT+PTR, PTR-INT allowed; PTR-PTR → WORD (element count); PTR+PTR forbidden
- Enum members → CONST nodes via constsubst.py before code gen
- Constants are exact; `~` and negative results keep ones in all higher bits (IntLiteral.width / .complement)
- Relational operators always return BYTE
- Logical ops (&&, ||, !) always return BYTE
- Bitwise ops preserve operand type

## Code generation strategy (codegen_expr.py)
- Tree walk: `_gen_binary` → `_gen_inline_alu` / `_gen_shift` / `_gen_mul_div_*` / `_gen_math_binop` (32-bit)
- Results: A (8-bit), X:A (16-bit), MATH0 (32-bit)
- 32-bit (LONG): uses 4-byte temporaries, bitwise-OR collapse for truthiness
- Power-of-2 optimizations for multiply/divide
- Value/liveness optimisations only in regopt.py; text passes only for control flow
- Zero-page prioritization: hot scalar locals placed in ZP
- Variable slot sharing: liveness-based, interference graph + greedy coloring

## Language primitives
- Types: byte (8-bit), word (16-bit), long (32-bit), struct, enum, pointers (^)
- Modifiers: const, static, port, #KEEP, #NOEXPORT, #EXPORT, #RD, #WR
- Fixed-address placement: `byte x @$4000`
- Control flow: if/elseif/else/end, while/end, repeat/until, for/next, switch/case/default/end
- Inline asm: ASM...END blocks
- Segments: .segment "name"

## Test suite
- tests/pass/ — 209 positive tests (numbered 001–243, with some gaps)
- tests/fail/ — 139 negative tests (error detection)
- Each positive test: 4 variants (65C02, 65C02+O1, 6502, 6502+O1)
- Verification: ZAP → ca65 → ld65 → 6502 simulator → memory dump vs .ref file
- generated_tests/ — ~50 Python unit tests for focused feature testing
- `.ref` files must have exactly ONE trailing newline (two newlines → OUTPUT_MISMATCH)
- Fail tests: `.ref` is documentation-only (runner checks exit code, not output)
- Tests 209-210: use fixed absolute address 0x4200 for dump (stable across optimization variants)
- Tests 226-242: new regression tests for LONG/WORD/BYTE arithmetic, logical ops, struct fields, compound assignments
- Test 243: negative literal constants — verifies `byte a = -5` → 251, etc.

## VS Code profile gotcha — check profile before debugging syntax highlighting
- If `#asm`/keywords look wrong, verify the user is on their personal VS Code profile (not default)
- Opening a different folder can silently switch to the default profile which uses a different colour scheme

## Bugfix: Shift-add multiply wrong for y ≥ 16 (2026-06-17)

- `_gen_index_multiply` (codegen_expr.py), 16-bit shift-add path: `BCC; INC TMP4+1` after `ASL TMP3` is wrong when TMP4+1 is already non-zero — next shift should double it (ROL semantics), not increment. `40*16` computed $0180 instead of $0280; `40*29` computed $0388 instead of $0488.
- Fix: use 16-bit pair TMP3:TMP3+1 with `ASL TMP3; ROL TMP3+1` for shifts, and a full 16-bit add (`LDA TMP3+1; ADC TMP4+1; STA TMP4+1`) for each partial term.
- Test 244 added: all 4 variants pass.
- 210 pass / 139 fail — all OK

## Bugfix: Negative literal type classification (2026-06-16)

- `sema_expr.py` `check(IntLiteral)`: negative values in -128..−1 now classified as BYTE (wraps mod 256); -32768..−129 as WORD. Previously all negatives fell to LONG, causing `byte a = -5` to store 0xFF (255) instead of 0xFB (251).
- No codegen change needed — `_gen_literal` already uses `val & 0xFF` for byte emission.
- Test 243 added: all 4 variants pass.
- `docs/ZAP_LANGUAGE_REFERENCE.md`: "Negative Numbers and Two's Complement" subsection added to Data Types; Unary Operators section expanded.
- 209 pass / 139 fail — all OK

## Bugfixes: LOR/LAND Z-flag clobber + neg const indices (2026-06-15)

- `_gen_field_access` (codegen_expr.py): BYTE field load emits `LDA _R; LDX #$00`; the `LDX #$00` sets Z=1, breaking subsequent `BNE`. Fixed: added `and not self.suppress_byte_return_x` to all three BYTE-field `LDX #$00` emits.
- `_gen_logical` (codegen_expr.py): new `_gen_expr_for_branch` helper sets `suppress_byte_return_x=True` before calling `gen_expr` for BYTE operands, preventing Z-flag clobber before BNE/BEQ.
- `sema_expr.py`: `tc_check(UnaryExpr(NEG, ...))` now preserves operand type (same as BNOT). Subscript bounds check now folds index first (catches `arr[-1]`).
- `constfold.py`: `_eval_unary` now handles `UnOp.NEG` (returns `-v`).
- `sema.py`: `eval_const_expr` handles `UnaryExpr` (NEG/NOT/BNOT). Fixed-address declarations reject negative addresses.
- `tests/fail/007`: error updated from parse-error to `Array index cannot be negative: -1`.
- `tests/fail/062`: error updated from parse-error to `Fixed variable address cannot be negative: -1`.
- 208 pass / 139 fail — all OK

## LONG pointer/array/struct correctness fixes (2026-06-15)

- `codegen_expr.py` Case 2a (gen_assign, SubscriptExpr, element_width==4): loads IntLiteral constant into MATH0 byte-by-byte BEFORE calling `_gen_subscript(store)`. Fixed: `larr[byte_i] = $CONST` was writing stale MATH0 contents.
- `codegen_expr.py` Case 2b (gen_assign, SubscriptExpr, element_width==4): promotes TMP2→MATH0 (with zero-extension based on RHS width) when non-LONG variable RHS. Fixed: `larr[i] = byte_var` was writing stale MATH0.
- `codegen_expr.py` line ~14024: after gen_expr(rhs), when LHS is LONG and RHS is a simple Identifier/IntLiteral of non-LONG type, promotes A/X→MATH0 with zero-extension. Fixed: `r1.val = 1000` and `long l = byte_var` writing stale MATH0 to Identifier and FieldAccess LONG targets. Restricted to Identifier/IntLiteral only — BinaryExpr with LONG target already places result in MATH0 via ADD32/etc.
- Tests 223–225 added: LONG array variable-index read/write, LONG pointer distance/equality/for-loop, LONG struct compound += and LONG field arithmetic across two structs.
- 191 pass / 139 fail — all OK

## LONG-target widening for RHS arithmetic (2026-06-15)

- `codegen_expr.py`: LONG-target widening routes byte/word operands through ADD32/MUL32/etc. Tracks `_nat_*_width` (natural byte footprint) separately from widened widths so `emit_move_to_math` never reads beyond variable size. `_long_target_widen` flag set before fast-path byte ops; `both_byte` gains `and not _long_target_widen`; `gen_expr` fast path gains `_long_target_arith` guard. 32-bit path zero-extends pre-existing MATH0 values. Result pushed as `("MATH0", 4)`.
- `codegen_expr.py` line ~2932: JSR added as register/memory-clobbering instruction in the redundant-LDA peephole — prevents eliminating `LDA MATH0` after `JSR ADD32` under -O1.
- Tests 219–222: byte ADD/SUB → LONG, byte MUL/DIV/MOD → LONG, word operands → LONG crossing 16-bit boundary, bitwise with upper-byte zero-check.
- 188 pass / 139 fail — all OK

## WORD-target widening for RHS arithmetic (2026-06-15)

- `codegen_expr.py`: Added WORD-target widening after BYTE-narrowing block. When `assign_target_type.base == "WORD"`, operand widths are promoted to 2 for ADD/SUB/MUL/DIV/MOD/AND/OR/XOR. `_eff_width = max(left_width, right_width)` replaces `node.width` in all eval_stack appends. `_load_left/right_width` tracks natural memory widths to avoid reading `byte_var+1`. `force_word_operands` extended to all 16-bit routines. Fixes `word w = byte_a + byte_b` silently giving a 1-byte result.
- `codegen_expr.py` line ~13544: direct `word_var = var + imm` optimizer now uses `LDA #$00` instead of `LDA var+1` for byte variables (zero-extension).
- Tests 214–218 added: byte+byte→word, byte*byte→word, bitwise, byte-target narrowing regression, mixed chain
- 184 pass / 139 fail — all OK

## Shift-add result width mismatch (2026-06-15)
- `codegen_expr.py` routine ADD/SUB result: `eval_stack.append(("MATH0", node.width))` used type-system width (1=byte for `40*y`) even though shift-add hardcodes width=2 on eval_stack
- Fix: superseded by `_eff_width = max(left_width, right_width)` in widening change above
- Symptom: `p1 = 40*y + x` (word p1, byte x/y) always had high byte = 0 for y > 6
- Test 213 added: 179 pass / 139 fail — all OK

## Inline ADD16 stale MATH0+1 bug fix (2026-06-14)
- `codegen_expr.py` inline constant ADD/SUB path: when left operand in A:X and constant has non-zero high byte, `STX MATH0+1` was not emitted before `LDA MATH0+1` → stale value accumulated on each call
- Fix: changed `if _iac_a_has_low and _iac_hi == 0` to `if _iac_a_has_low` (always store X to MATH0+1 when left is in registers)
- Symptom: `cursor_ptr = $7800 + 40*y + x` gave different values on each GOTOXY call even with y=0, x=0
- Test 212 added: `212-word-const-add-stale-math0`; 178 pass / 139 fail — all OK

## label_cleanup bug fix (2026-06-07): module proc/func labels were dropped
- `label_cleanup.py` now only removes `__ZAP_*` internal labels; all other labels kept unconditionally
- Root cause: old pass removed any unreferenced label; `.word _NMI_HANDLER` vector refs were invisible to it
- All 176 pass tests still pass

## `#asm` proc/func infrastructure fix (2026-06-06)
- `#asm` now works on both `proc` AND `func` declarations
- Compiler emits param name equates (`_NAME$PARAM = slot`) BEFORE the raw body so assembly can reference them
- `sema_func.py`: suppressed "FUNC must have RETURN" check when `pure_asm=True`
- `codegen_expr.py`: `_emit_pure_asm_body()` helper shared by both gen_proc and gen_func
- `zap-ca65.injection.json`: second injection pattern for `proc/func #asm` body highlighting in VS Code
- Tests 209 (proc params) and 210 (func) added; use fixed address 0x4200 for stable cross-variant output

## LONG Datatype Gap Fixes + Subscript Speed-Up (2026-03-16)
- **Phase 1** (`_gen_subscript`): element_size=2 + constant base label: uses `ASL A / TAX / LDA #$00 / ROL A / TAY / CLC / TXA / ADC #<lbl / STA TMP0 / TYA / ADC #>lbl / STA TMP0+1` — eliminates TMP3 memory ops, saves ~10 cycles per subscript.
- **Phase 2a** (`_gen_subscript` struct field element_width ~L8357): Added `elif field_info.base_type == "LONG": element_width = 4` — was falling through to `else → nested_struct.size or 2`.
- **Phase 2b** (`gen_vars_block` ZP allocation ~L6685): Added `elif sym.type.base == "LONG": element_size = 4` — was allocating 1 byte per LONG element.
- **Phase 2c** (`_gen_multidim_subscript` ~L7997): Added `element_width == 4` LONG load/store branches using `(TMP0),Y` → MATH0 pattern.
- **Phase 3** (RPNNode `width == 2` audit): No changes needed — all `== 2` checks are preceded by `> 2` guards; LONG always hits `is_32 = left_width > 2 or right_width > 2` path first.

## OPT-7/OPT-8 correctness fixes (2026-03-16)
- **OPT-8 indexed addressing** — don't track `known_a_mem` for operands ending in `,X` or `,Y` (index register changes between uses, operand string alone is not sufficient to prove same address)
- **OPT-8 loop iteration** — reset `known_a_mem = None` on conditional branches (`BNE`/`BEQ`/`BMI`/`BPL`/`BVC`/`BVS`/`BCS`/`BCC`); `known_a` (immediate) is kept since A register value is unchanged by the branch
- **OPT-7 carry flag safety** — enhanced forward scan after `CMP #$00` candidate elimination: when encountering a conditional branch (`BNE`/`BEQ`/etc.), follow the branch target label and scan first 5 instructions for carry-users (`BCS`/`BCC`); stop scan at target if carry-setter or control-flow found
- **Pylance fix**: `self._line_mapped: bool = False` added to `CompileError.__init__` in `errors.py`; attribute now recognized on all subclasses (`SemanticError`, etc.)
- **Test results**: 166 pass / 125 fail — all OK

## Recent additions (2026-03-10)
- **Shift-add index multiply** (`_gen_index_multiply(n)`): replaces repeated-addition loops for array index scaling. Power-of-2 → pure shifts; ≤3 set bits (e.g. 3,5,6,10,12) → shift-add; fallback repeated-add. Used in `_gen_subscript`, pointer arithmetic, `@array[index]`, RPN MUL evaluator. Tests: `pass/164`, `pass/165`.
- **Compile-time constant array index folding** (`_try_eval_const`): when index is a const expression, offset computed at compile time — emits `LDA #<offset` directly. Covers `_gen_subscript` (both paths), `_gen_multidim_subscript` (per-index), `@array[index]`. Test: `pass/171`.
- **Shift-add for BYTE × small constant** (RPN evaluator): `a * 3/5/6/10/12` uses `_gen_index_multiply` instead of `JSR MUL8`. Test: `pass/172`.
- **String literal high-byte fix**: `\x80`–`\xFF` in string literals now works in all contexts (was crashing with `UnicodeEncodeError` as function args). New helpers: `_str_to_bytes()` (inline path) and `_str_to_asm_directive()` (data section, readable mixed format: `"ASCII", $9B, $00`). Tokenizer rejects raw non-ASCII with proper line/col error. Tests: `pass/173`, `fail/string-raw-nonascii`.
- **Peephole rules** (2026-03-10): generalized dead `LDX #0` elimination; `LDX <mem>; [non-X]; TXA → [non-X]; LDA <mem>` rule.
- **OPT-3: Wide-window LDA #imm elimination** (`_eliminate_redundant_imm_lda`): second-pass after main peephole loop; tracks `known_a: int | None`; removes `LDA #imm` when A already holds that value across any number of A-safe instructions. Resets on control-flow, labels, and any A-modifying instruction.
- **OPT-4: Register transfer instead of immediate reload** (`_replace_imm_load_with_transfer`): third-pass; tracks `known_a/known_x/known_y: int | None`; replaces `LDA #imm` with `TXA/TYA`, `LDX #imm` with `TAX`, `LDY #imm` with `TAY` when source register already holds same value. X↔Y not optimized (no TXY/TYX on 6502/65C02 — those are 65C816). Saves 1 byte per replacement.
- **OPT-5: Transfer+store → direct store** (`_replace_transfer_sta_with_direct_store`): fourth-pass; forward: `TYA;STA*`→`STY*`, `TXA;STA*`→`STX*` (removes transfer, requires A dead after block and no bad addressing modes); reverse: `TAX;STX*`→`STA*`, `TAY;STY*`→`STA*` (always safe, A unchanged). Saves 1 instruction per group. Addressing: STY valid on zp/zp,X/abs; STX valid on zp/zp,Y/abs (no ,Y for STY, no ,X for STX, no indirect).
- **Generated label fix**: `NOCARRY_*` labels used `id(expr)` suffix (long pointer value); replaced all 7 sites with `new_label()` for short sequential numbers.
- **`SymbolTable.lookup()` fix**: raises `SemanticError("Undefined variable '...'")` instead of leaking `KeyError`. `ScopedSymbolTable` catches `SemanticError` (not `KeyError`). `constsubst.py` catches `SemanticError` and returns expr unchanged for unknown identifiers.
- **`two_bytes` arg ordering fix** (`_emit_call_args` reorder_regs path): X loaded AFTER A evaluation; A evaluation (e.g. pointer field access) clobbers X, so X must be loaded last.
- **Liveness `call_live_across` fix** (`compiler_pipeline.py`): `CallStmt` now includes argument vars (`uses`) in `call_live_across`; `AssignStmt` includes `uses_rhs`. Without this, call-argument variables that had no other uses were not marked as interfering with callee locals → slot aliasing corruption.
- **Atari CIO `ICAX1` convention**: Atari OS CIO at `$E456` checks `ICAX1` as open mode for EVERY command, not just OPEN. CIO function must only write `ICAX1/ICAX2/ICAX3` when command=OPEN; all other commands must leave them unchanged or the OS returns `$87` (RDONLY).

## Code generation optimisations
- **32-bit direct compare** (`codegen_expr.py:11831`): fast path in `_emit_relational_branch_impl` compares LONG/WORD/BYTE simple identifiers and IntLiterals byte-by-byte directly; saves 14–16 instructions vs old MATH0/MATH1 spill path. Falls back to MATH0/MATH1 for complex expressions.
- **SWITCH direct compare** (`codegen_expr.py:11192`): when switch expression is a simple scalar identifier, compare bytes directly from source variable — no temp copy or BSS allocation; saves 2/4/8 LDA/STA instructions for BYTE/WORD/LONG.
- **Dead JMP + proxy elimination** (`codegen_expr.py:11808`): `_emit_relational_branch` wrapper simplified to a single delegation call; removed always-dead `JMP lbl_true` and unnecessary `REL_FALSE_PROXY` indirection — saves 3 instructions per relational branch in all control-flow contexts.
- **Grouped STA by value for multibyte constant stores** (`codegen_expr.py:5167` gen_init, ~9532 gen_assign, 1680 `_emit_store_word_const`): bytes grouped by value in first-occurrence order using `dict[int, list[int]]`. One `LDA #$XX` per unique byte value, all its `STA`s follow immediately. 65C02 zero group uses `STZ` (no LDA). Total LDA count = number of unique byte values — strictly optimal. Supersedes sequential `last_a` approach.

## Refactoring
- **`__ARRCPY` unified into `__COPY_BYTES`** (`codegen_expr.py`): deleted `_gen_arrcpy_routine()`, `arrcpy_needed` flag, `"ARRCPY"` name-map entry; converted both former callers (`_gen_string_copy` and `gen_local_var_init` StringInit BYTE path) to `copy_bytes_needed=True` + `LDX #count` + `JSR COPY_BYTES`. Unified convention: TMP0=src, TMP2=dst, X=count (0..255), clobbers A/X/Y only (TMP3 no longer consumed).

## Array copy / struct copy bugs fixed (2026-02-28)
- **`_gen_string_copy` (array var→var copy)**: was BYTE-only, used deprecated `array_len` (0 for multi-dim), truncated count with 8-bit LDX. Fixed: use `get_total_array_size()`, 2-way split (>255→COPY_BYTES16, else COPY_BYTES).
- **`gen_assign()` array dispatch**: condition used `lhs_t.sem_type.is_pointer` which is ALWAYS True for bare array identifiers (sema returns is_pointer=True for ADDR kind). Fixed: use `lhs_sym.type.is_struct` instead (the symbol's own type).
- **`_gen_const_struct_copy` and struct-from-function return**: 8-bit LDX overflow for structs >255 bytes. Fixed: 2-way split (>255→COPY_BYTES16, else COPY_BYTES).
- **var→var struct copy (Group C)**: no handler existed; fell to scalar codegen. Added explicit COPY_BYTES/COPY_BYTES16 path.
- **struct-array assignment (Group D)**: was silently generating wrong code. Added `_raise_error` guard.
- **RETBUF (struct-returning func return buffer)**: symbols added to global_symtab BEFORE `prune_unused()`, which then removed them. Fixed: move RETBUF generation to AFTER `prune_unused()` in `compiler_pipeline.py`.
- **Bare array identifier ExprType**: `sema_expr.py:50-61` — for `sym.is_array`, always returns `is_pointer=True` in ExprType (correct for ADDR kind). All array copy code must check `sym.type.is_struct` (Symbol's own type), NOT `lhs_t.sem_type.is_struct`.

## Struct pointer fields + word-field init fix (2026-03-13)
- Pointer fields (`byte^`, `word^`, `long^`, struct pointers) are **fully supported** in struct definitions
- `DOC/ZAP_LANGUAGE_REFERENCE.md` updated: pointer types added to field list; "Pointer Fields" subsection added
- Regression test: `tests/pass/177-struct-pointer-fields` — `Target { byte val1; word wval; byte val2 }` verifies the word-field init fix; all 4 variants pass
- **Bug fixed (symbols.py)**: `StructFieldInfo.width` property compared lowercase but `base_type` is stored uppercase → returned 0 for all primitive fields; fixed with `.upper()` normalisation
- **Bug fixed (codegen_expr.py)**: struct `ListInit` codegen used `sym.type.base == "WORD"` (always False for struct types) → WORD/pointer fields only stored low byte; replaced with `_build_struct_init_layout(fields)` helper that uses actual `(offset, width)` per field; const path emits `LDA #byte / STA dest+offset` per byte (user-requested pattern); removes spurious `LDX #$00` for byte fields

## Optimisation audit (2026-12-10)
- Tooling in `generated_tests/opt_audit/`: `opt_audit.py` (CFG value-numbering + reg/flag/memory liveness over a `.s`; reports redundant loads/stores, dead code, STZ/transfer chances), `codegen_patterns.py` (multi-instruction anti-patterns), `ngrams.py`, `report_metrics.py` (bytes/cycles per test from `tests/tests_report.txt`), `probes/*.zap` (realistic code samples)
- Invariant: callers rely on N/Z after `JSR` of a BYTE function (`JSR _F ; BEQ`), so a BYTE function must return with N/Z reflecting A — epilogue optimisations must keep this
- Hazard: there is no `volatile` for globals written by an ISR (e.g. BIOS `SYS_TMR`, ACIA ring indexes); only PORT/fixed-address vars are treated as volatile. Any cross-statement/loop memory caching needs such a qualifier first

## C1 small-array indexed addressing (2026-12-10)
- Entry point: `_small_element_access(expr)` → (label, width, const_off, var_index, scale, sym); used by `_gen_subscript` (load), `_gen_field_access` (load), `gen_assign` → `_gen_indexed_array_store`, `low()/high()`
- Eligibility: whole array storage ≤ 256 B (`_small_array_layout`), every non-constant index BYTE-typed, not PORT; struct arrays only for scalar fields
- Loads always index with Y (X may carry the high byte / callers may expect X preserved); stores into ZP arrays use X
- Index register cache (`_idx_reg_cache`, `_index_reg_holds`) scans emitted code with a small dataflow; only `__ZAP_(then|else|endif|REL_*|while_body|endwhile|CMP_*|INC_WORD)_N` labels are treated as forward-only — loop-head labels end the scan. Adding new forward-only label kinds needs care
- Value evaluation for stores goes through `_gen_store_value` (also the general assignment path): non-BinaryExpr non-LONG values into LONG targets are evaluated in their own type and zero-extended

## C2 conditions as jump code (2026-12-10)
- `_emit_cond_branch(cond, lbl_true, lbl_false)`: contract = caller places lbl_true right after the emitted code (fall-through / short branches); lbl_false only via JMP. `&&`: cond(a,M,F) M: cond(b,T,F); `||`: cond(a,T1,N) T1: JMP T N: cond(b,T,F). Keep this contract in any new leaf (branch-range safety)
- `!` handled by `_negate_condition` (relation inversion, De Morgan) or `_emit_truth_branch(when_zero=True)`
- Value context: gen_expr routes &&, ||, !, relations to `_gen_bool_value` unless the assignment target is LONG (`_long_target_ctx`) — LONG targets still use RPN/_gen_logical expecting MATH0
- Byte functions returning a boolean rely on Z from `LDA #0/#1` (no trailing LDX when suppress_byte_return_x)

## regopt.py — register value tracking pass (2026-12-11)
- Runs after `peephole_optimize()` (-O1). Forward value numbering is segment-local (segments end at labels/ASM/directives, not at conditional branches); liveness (regs, flags, memory) is global over all nodes
- Rounds: global liveness → at most one rewrite per segment → repeat. Valid because a rewrite only relies on values defined inside its segment, so it never enlarges liveness at the segment entry
- Pitfalls found while writing it: `ASL A` must not be treated as a memory RMW; every indirect access `(zp),Y` READS its pointer (stores through TMP0 kept `STA __TMP0` alive only after this was modelled)
- Stores removed only for locals/temps (`$` in name or __LVSLOT/__BSSSLOT/__TMP/__MATH base); slot-shared locals of the current proc are dead at RTS (statics have own labels → kept); globals' stores never removed; global LOADS may be reused inside a segment (ISR-updated globals: see ToDo `volatile`)
- Debug helpers in scratch: replay with logging by monkeypatching `regopt.optimize_registers`; A/B by replacing it with identity

## C3 register arguments + 8-bit memory operands (2026-12-11)
- `_emit_call_args`: `reg_of` maps arg index → "A"/"X"/"Y"/"AX"; simple args (`_reg_arg_simple_load`) are deferred to the end unless a LATER arg contains a call; computed args evaluated in order, last kept in register (`keep_last_in_reg` only when no memory params follow and nothing is deferred-stored), others PHA'd and pulled A-last
- `_gen_byte_op_with_mem_operand` (gen_expr hook before RPN): 8-bit only (`_byte_expr_ctx_8bit`); sub-expressions generated with assign_target_type=None like `_gen_binary` — otherwise a BYTE target narrowed `(p+1)^` pointer math (found by test 167, 6502 -O1)
- Commutative swap only if left operand is constant, or right has no calls, and left is not volatile
- Liveness: `CallStmt` now records nested calls in its args (`_stmt_call_names`) — slot-sharing bug otherwise

## C5 WORD/LONG without MATH0 (2026-12-11)
- `_wide_operand_bytes(expr, width)` → operands with '{R}' placeholder for an index register; `_setup_wide_indices` gives Y to the first distinct index, X to the second (X computation never touches Y)
- Inline ALU only for WORD/LONG-typed results
- ADD/SUB promotion is SYMMETRIC (user decision 2026-12-10): a BYTE +/- in a wider context (WORD/LONG target, element, field, argument, return, pointer offset, array index, WORD-typed operand) is computed in that width — 100-200 → $FF9C / $FFFFFF9C. Helpers: `_arith_ctx_width()` (1/2/4 from assign_target_type/force_word_result), `_gen_index_value()` (index with promotion), gen_expr neutral-context hook (WORD/pointer-typed expr with +/- → force_word_result), RPN `_target_w` widening for any 16-bit context. BYTE target still wraps; BYTE expr compared with WORD stays 8-bit (open question in ToDo)
- Pointer difference = elements (docs); pointer arithmetic is never routed to 32-bit (`_gen_store_value.ptr_arith`)
- Tests that dump a fixed ZP window (206, 207) depend on variable layout — removing a temp shifts them
- FOR loops (C6, 2026-12-10) are rotated: `[entry test | JMP for_next] for_body: … step for_next: test → Bcc for_body endfor:`. `for_body` is a BACKWARD branch target — never add `for_body`/`for_next` to `_FWD_ONLY_LABEL_RE` (index-register cache would survive the loop head). FOR_END/FOR_STEP temps exist only when `CodeGen.for_operand_needs_temp()` says so — the pipeline's `_predeclare_for_loop_temps` uses the same predicate (keep them in sync through it, never duplicate the condition)
- Identifiers are case-insensitive: a local `n` shadows a global const `N` (bit me in a test)
- Expression width rule (user decisions 2026-12-11): W = max(target, widest operand), comparisons in the wider side's width, `continue` in `for` = step then test. Model + matrix: generated_tests/combo/combo.py (23k results; run after expression codegen changes)
- `_gen_store_value` is THE RHS evaluation path (assign, element, field, deref, return, args via `_gen_arg_value`); never add a raw `gen_expr(rhs)` before a store — that is how stale MATH0 / missing promotion bugs appeared
- `emit()` canonicalises `X+3+1` → `X+4` (`_canonical_offsets`, not in ASM blocks): optimisers compare operands as text, two spellings of one address broke dead-store elimination
- PORT is a PREFIX modifier since 2026-12-11 (`port byte X @a [#RD|#WR]`, `port struct S`, `port union`, field `port byte F`); `#PORT` suffix = deprecated alias with a parser warning (fail-test .err compares the start of stderr, so tests must not use deprecated syntax). Codegen `tc_check` never checks port read/write permissions (sema does)
- VOLATILE (user decision 2026-12-11, variant B): ALL variables (global + local) are optimised; `volatile` / `@addr` / `#PORT` never. One set `CodeGen.volatile_labels` (filled in assign_zeropage) guards regopt, every peephole rule (`_is_volatile_operand`), `_elim_dead_stores`, index caches, FOR shortcuts. Any new memory optimisation must check it. Verify with tests/pass/382-volatile-accesses (its .expect file; until 2026-12-15 generated_tests/volatile/check_volatile.py).
- Peephole rules are kept/removed BY MEASUREMENT: `generated_tests/opt_audit/rule_ablation.py <work>` (one rule off at a time, -O1 variants, bytes/cycles/.ref). Measure single rules AND re-enable removed ones on the reduced set — pairs of rules covering each other both look useless alone. Never run a pattern pass after regopt (regopt's removals rely on register values the pattern may change)
- SWITCH (C7, `_gen_switch`): selector once in A / A-X / memory-or-MATH0 via `_gen_store_value`; case values grouped by high bytes (order is free: sema guarantees distinct constants); sema accepts LVALUE selectors (elements, fields), rejects ADDR and whole structs
- Initializers (`gen_init`): always fold first (`-1` is UnaryExpr until folded!), constants via `_emit_const_bytes_to_addr`, other values via `_emit_init_value` → `_gen_store_value`
- MATH_STACK has one shared top `_ms_top` for RPN spills and `_math_stack_push` (they used to overlap); math routines use TMP0–TMP4, so never park a value in TMP0 across the evaluation of another expression
- Debug helpers (scratchpad): bisect which peephole line skips an instruction with sys.settrace on `peephole_optimize` (watch `i` jump past the index)

## Operand / address rewrite (2026-12-12) — rules that must hold
- Sections above that mention RPN, `_gen_subscript`, `_gen_field_access`, `_gen_deref`, `_gen_multidim_subscript`, `_gen_logical`, `ADD16/SUB16`, `__SBM` memos or OPT-n peephole rules are HISTORY: that code no longer exists
- NEVER assume a temporary survives the evaluation of another expression. Use `_gen_with_saved_left(wide, gen)`: it generates the other code first and picks TMP1 or the CPU stack by looking at it. MATH_STACK has fixed offsets per compile-time depth: a called function overwrites it (`_push_math_operand` uses the CPU stack when the right side has a call)
- One address path: `_analyse_location` → `_gen_location` → `_emit_location_load/store`. Indices first, base last
- `sem_type.base == "LONG"` is wrong for `long ^`; use `is_long`; pointer scale = `pointee_size`
- ca65: `#<X+3` means `(#<X)+3`; `emit()` adds the parentheses
- X after a BYTE load is undefined unless `_gen_operand(e, True)` was used; Z after a BYTE value reflects A only after `_set_flags_from_a()`
- A remembered address / register value is valid only if a scan of the code emitted since then proves it (`_index_reg_holds`); after inserting or deleting lines call `_forget_cached_positions`
- Text patterns over assembly must not decide anything that depends on values or liveness: 12 such rules were unsound (aliases through shared slots, ,Y operands after TAY, branch targets, ASM blocks)
- New statement or operand forms need a model-checked matrix, not single examples: the old suite was green while 713 of 4 356 operand combinations in WORD context and 2 439 of 9 594 assignments were wrong. Useful axes: operand forms, targets, widths, truth context, values with zero bytes, guard cells around the target
- Tests must record every intermediate result at a fixed address; a write and a read through the same wrong address look correct
- Matrix harness pitfalls: program growing into the result area ($9C40), `to` of FOR is exclusive, simulator ~85 k cycles/s

## Arrays in loops (2026-12-13) — `codegen_loops.py`, `write_analysis.py`
- Elements of 1 byte: hidden pointer = base + (high byte of index) * 256, low byte in Y. It changes only with the carry, so every array of the loop costs nothing per pass and one register is counter and index. Wider elements: pointer to `arr[i]`, += size per pass
- The old "loop strength reduction" looked for statement shapes and forgot cases (index changed in the body, TMP0 / TMP2 used by another expression or routine, nested loops): four kinds of wrong code for a year. A new optimisation needs a question that is answered for ANY statement (`WriteAnalysis.may_write`), not a list of allowed shapes
- Both variants with and without -O1 use the pointers, so comparing the variants proves nothing: `loopfuzz.py` generates the same program in ZAP and in Python
- A register that a routine "keeps" is a contract for the whole run of regopt (`Routines` is computed once). Taking such a register (`LoopPass._counter_in_free_register`) needs `register_liveness()`, must not be combined with another change that relies on it, and the summaries must be computed again (`breaks_contract`); asmfuzz found 4 wrong programs in 100 000 without that, the test suite none
- "N random programs without a difference" proves nothing until errors put into the code on purpose are found (mutations): the first 2 500 loopfuzz programs missed 8 of 12. Random programs rarely reach page ends, long idle loops or big steps; generate them directly
- Elements of 2, 4, 8 … bytes: one offset for all arrays (`LoopOffset`) + pointers to pages; `_location_byte()` is the only place that moves Y between the bytes of a value
- A FOR variable may count down although the source counts up (`_gen_countdown`): decided from the generated code of the body, not from the AST
- Order of the steps in `LoopPass`: a step that changes where a loop is entered (`_known_tests`) must be the last one, the others look for the test behind the entry label
- "Dead at RTS" (locals, parameters, TMP) is an assumption, not a computed fact: nothing may rely on such a value surviving a call (`LoopPass.lost`)
- Measure every optimisation per test, not only the sum: the first version of the WHILE rotation made the sum smaller and single loops slower
- `w <= 256`: a high byte that is equal does not decide `<=`; test comparisons with multiples of 256 (`cmpcombo.py`)

## Interrupts (2026-12-13) — `interrupts.py`
- Contexts: 0 = main program, n = n-th handler + everything it calls; different contexts share no slot, temporary or runtime routine. Code is generated with the usual names and renamed afterwards (`gen_routine`)
- Changing temporaries or slots: compare the code of all tests with the previous compiler (it must be identical for programs without handlers) and run `irqfuzz.py`
- `#INTERRUPT` (`ProcDecl.interrupt`, `WriteAnalysis.declared`): saving code is marked by the comments `; save registers` / `; restore registers`; `save_fewer_registers()` rewrites it from the final code, so nothing else may add or remove such lines
- Imitate an interrupt in a test: return address and flags on the stack, JMP to the handler; an NMOS 6502 keeps D set, a 65C02 clears it (test 346 uses `.ifp02`)
- Scripts with a process pool: Python 3.14 starts the workers fresh and re-imports the script, so `sys.argv` must not be changed at import; otherwise the workers test another compiler than intended. A new test must first FAIL on the old compiler

## Zero page and rounds of -O1 (2026-12-13)
- `place_in_zeropage()` generates all routines on trial to measure their temporaries; only what is used gets room. Output of `#warning` / `#info` is suppressed during the trial (`_on_trial`)
- A pointer used as `(_NAME),y` in an ASM block works only in zero page, so it is placed before every other pointer; nothing reports it when it does not fit (ca65 does)
- Never limit the rounds of regopt and the control-flow passes by a number: the code is correct, only worse, and no test says so. Compare the size per test (`bench.py`), a sum that gets better hid a test that became 40 % longer
- `dataclasses.replace()` keeps the source position of an AST node, a constructor call loses it (warnings stay silent)

## Known fixed bugs
- `codegen_expr.py` (was ~5168): `val & 0xFFFF` mask before LONG init was removed — it truncated bytes 2-3 for values > 65535
- `compiler_pipeline.py:_predeclare_for_loop_temps`: `declare_temp` now takes `type_base: str` (was `is_word: bool`); end/step temps declared as LONG when loop var or bound is LONG; `RepeatUntilStmt` added to `scan_stmts` recursion
- Pylance/pyright (2026-02-27): 36 errors in `codegen_expr.py` + 1 in `ast_nodes.py` fixed. Key: RPNNode.value type widened to include `Expr`; `UnOp.NEG` added to enum; dead stub methods deleted; nested function `op` annotation removed; `stx_operand` initialized; missing vars added to dead `gen_vars`.

## User preferences
- No changes unless explicitly asked
- Update PROGRESS.md after each significant change
- Update documentation in DOC folder when needed
- Any fix mus be applicable for all datatypes, and operators and all possible use cases according to grammar
- After any change always check for pylance errors and repair them
