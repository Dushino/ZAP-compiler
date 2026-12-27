# ZAP Compiler — Memory

## Project identity

- ZAP! is a high-level language that compiles to 6502/65C02 assembly using ca65/ld65
- Primary targets: Atari 8-bit, also Apple II, C64, NES
- Written in Python 3.10+; version 0.9.6
- CLI entry point: `compiler.py`

## Key source files

| File | Role |
| --- | --- |
| tokenizer.py | Lexer → Token list |
| token_types.py | Token type constants |
| parser.py | Recursive-descent parser → AST |
| ast_nodes.py | All AST node dataclasses |
| symbols.py | SymbolTable, ScopedSymbolTable, ProcTable, FuncTable, StructRegistry |
| sema.py | Struct/Enum/Declaration semantic analysis |
| sema_types.py | ExprKind (VALUE/LVALUE/ADDR) + ExprType |
| sema_expr.py | Expression type checker |
| sema_routine.py | Procedures and functions: one `AnalyzedRoutine` for both |
| compiler_pipeline.py | Main orchestrator; pruning, liveness, variable sharing |
| codegen_expr.py | Code generator |
| codegen_loops.py | FOR / WHILE / REPEAT, hidden pointers of arrays in loops |
| storage.py | Places of the variables: zero page or BSS |
| runtime.py | Texts of the runtime routines |
| regopt.py | -O1: value tracking + liveness of registers, flags, memory |
| asm_flow.py | -O1: control flow graph, routine summaries (call tree), facts across labels, loops |
| asm_model.py | Model of one 6502/65C02 instruction (used by regopt, asm_flow) |
| asm_blocks.py | Hides user ASM blocks from the text passes |
| constfold.py | Constant folding pass |
| constants.py | Values of constant expressions, substitution of const / enum names |
| dce.py | Dead code elimination |
| jumps.py | Jumps, branches, unreachable code, unused labels of the finished code |
| preprocessor.py | .ifdef/.define conditional compilation; `kept` (lines with and without comments, ASM or not) is the only line view, also for .include/.module |
| module_system.py | Multi-file module loading & merging |
| module_names.py | One global name = one identifier; `#NOEXPORT` names that exist twice become `NAME__MODULE` before merging |
| errors.py | CompileError/SemanticError/SyntaxError/TokenizerError |
| ast_walker.py | `nodes()`: the only traversal of the AST; names in assembler text |
| sema_shared.py | Values for their places, targets, ports, calls: checks that several parts share |

## Compilation pipeline (in order)

1. module_system.py — reads every file once, include resolution, merging, export collection; for every file:
2. preprocessor.py — conditional compilation (.ifdef/.define)
3. tokenizer.py — lexing (one regular expression per kind of token)
4. parser.py — AST construction (`RoutineDecl` for procedures and functions)
5. sema.py — struct/enum layout, declaration validation → symbol tables
6. sema_expr.py (via sema_routine.py) — expression type checking
7. sema_routine.py — body analysis, initialization tracking
8. compiler_pipeline.py — prune unused, liveness analysis, variable slot sharing
9. codegen_expr.py — AST → 6502 assembly (tree walk; the RPN evaluator was removed 2026-12-12)
10. -O1: regopt.py and jumps.py (control flow only) alternate until nothing changes
11. jumps.finish_jumps() — last pass, always

## Type system (three phases)

- **AST phase**: `TypeNode(base, is_pointer)` — syntactic only
- **Semantic phase**: `SemType(base, is_pointer, struct_info)` — with struct metadata; `pointer` / `pointee` are the types around `^`
- **Expression phase**: `ExprType = SemType + ExprKind`
  - VALUE: r-value (literals, temporaries)
  - LVALUE: assignable memory location
  - ADDR: address/pointer of something

## Operator processing

- Type promotion: BYTE → WORD → LONG when operand widths differ
- Pointer arithmetic (C-style): PTR+INT, INT+PTR, PTR-INT allowed; PTR-PTR → WORD (element count); PTR+PTR forbidden
- Enum members → CONST nodes via constants.subst_const() before code gen
- Constants are exact; `~` and negative results keep ones in all higher bits (IntLiteral.width / .complement)
- Relational operators always return BYTE
- Logical ops (&&, ||, !) always return BYTE
- Bitwise ops preserve operand type

## Code generation strategy (codegen_expr.py)

- Tree walk: `gen_value(expr, width)` gives the low 1, 2 or 4 bytes of any value; `_gen_binary` → `_gen_alu` / `_gen_shift` / `_gen_mul_div_*` / `_gen_long` (32 bits)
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

## VS Code profile gotcha — check profile before debugging syntax highlighting

- If `#asm`/keywords look wrong, verify the user is on their personal VS Code profile (not default)
- Opening a different folder can silently switch to the default profile which uses a different colour scheme

## C1 small-array indexed addressing (2026-12-10)

- Entry point: `_small_element_access(expr)` → `Element` (label, width, offset, var, scale, symbol); used by `_gen_location` (modes `absx` / `absy`) and `_wide_operand_bytes`; `struct=True` for whole structs
- Eligibility: whole object ≤ 256 B, every non-constant index BYTE-typed, not PORT
- X is the index only when the value needs just A (`x_free`): objects in zero page, loops with an offset in Y; otherwise Y
- Index register cache (`_idx_reg_cache`, `_index_reg_holds`): valid up to the next label (except NO_CARRY / INC_WORD), call, jump or asm block; more was not worth it (measured 2026-12-25)
- Atari CIO: `$E456` looks at `ICAX1` for every command; write `ICAX1/2/3` only for OPEN, else the OS returns `$87`

## C2 conditions as jump code (2026-12-10)

- `_emit_cond_branch(cond, lbl_true, lbl_false)`: contract = caller places lbl_true right after the emitted code (fall-through / short branches); lbl_false only via JMP. `&&`: cond(a,M,F) M: cond(b,T,F); `||`: cond(a,T1,N) T1: JMP T N: cond(b,T,F). Keep this contract in any new leaf (branch-range safety)
- `!` handled by `_negate_condition` (relation inversion, De Morgan) or `_emit_truth_branch(when_zero=True)`
- As a value: `_gen_bool_value()` gives 0 or 1 in A; N and Z behind a call of a BYTE function belong to A (`JSR _F / BEQ`)

## regopt.py — register value tracking pass (2026-12-11)

- Alternates with `jumps.simplify_jumps()` (-O1). Forward value numbering is segment-local (segments end at labels/ASM/directives, not at conditional branches); liveness (regs, flags, memory) is global over all nodes
- Rounds: global liveness → at most one rewrite per segment → repeat. Valid because a rewrite only relies on values defined inside its segment, so it never enlarges liveness at the segment entry
- Pitfalls found while writing it: `ASL A` must not be treated as a memory RMW; every indirect access `(zp),Y` READS its pointer (stores through TMP0 kept `STA __TMP0` alive only after this was modelled)
- Stores removed only for locals/temps (`$` in name or __LVSLOT/__TMP/__MATH base); slot-shared locals of the current proc are dead at RTS (statics have own labels → kept); globals' stores never removed; global LOADS may be reused inside a segment (ISR-updated globals: see ToDo `volatile`)
- Debug helpers in scratch: replay with logging by monkeypatching `regopt.optimize_registers`; A/B by replacing it with identity

## Values and arguments (rewritten 2026-12-25)

- `gen_value(expr, width, part)`: the only way to compute a value. No flags of the context: the width is an argument. `_computed_width()`: / % >> and comparisons need all bytes of their operands, everything else only those that are wanted; a value that cannot get longer than its operands (`_expr_may_overflow`) is computed in their width and extended
- `_gen_operands(left, right, lw, rw)` decides which operand stays in memory, which one is in A/X and where one waits
- `_wide_operand_bytes(expr, width)`: the bytes of a value in memory as operands, `{R}` for an index register; None for a volatile value of which only some bytes are wanted (VOL-1: all are read)
- Addresses: `_analyse_location()` takes them apart, `_gen_address(where, dest)` computes one into A/X or a pointer; `@x`, `p + n` and hidden pointers of loops go the same way
- `_emit_call_args`: simple arguments are loaded at the end unless a later one contains a call; the others wait on the CPU stack
- ADD/SUB promotion is symmetric (user decision 2026-12-10): `100 - 200` is $FF9C in a wider context. Expression width (2026-12-11): W = max(target, widest operand), comparisons in the width of the wider side
- FOR loops are rotated: `[entry test | JMP for_next] for_body: … step for_next: test → Bcc for_body endfor:`; `for_body` is the target of a backward branch: no register value survives there
- Identifiers are case-insensitive: a local `n` shadows a global const `N`
- `emit()` writes `X+3+1` as `X+4` (`_canonical_offsets`): optimisers compare operands as text
- PORT is a prefix modifier since 2026-12-11; the suffix `#PORT` gives a warning
- VOLATILE (user decision 2026-12-11): all variables are optimised, `volatile` / `@addr` / ports never. One set `CodeGen.volatile_labels`; any new memory optimisation must check it (`ports:every-volatile-access-stays`, `ports:every-byte-of-a-volatile-value-is-read`)
- Rules of the optimiser are kept or removed by measurement: planted faults with `tests/measure/measure.py faults` (size and speed count). A pair of rules that cover each other looks useless one by one: remove one, measure again. Never run a pattern pass after regopt (its removals rely on register values that the pattern may change)
- Runtime routines use TMP0–TMP4: never park a value there across the evaluation of another expression

## Operand / address rewrite (2026-12-12) — rules that must hold

- NEVER assume a temporary survives the evaluation of another expression. Use `_gen_with_saved_left()`: it generates the other code first and picks TMP1 or the CPU stack by looking at it. MATH_STACK has fixed offsets per compile-time depth: a called function overwrites it (`_push_math_operand` uses the CPU stack when the right side has a call)
- One address path: `_analyse_location` → `_gen_location` → `_emit_location_load/store`
- `sem_type.base == "LONG"` is wrong for `long ^`; use `is_long`; pointer scale = `pointee_size`
- ca65: `#<X+3` means `(#<X)+3`; `emit()` adds the parentheses
- X behind a BYTE value is undefined, `gen_value(e, 2)` sets it; Z reflects A only after `_set_flags_from_a()`
- A remembered address / register value is valid only if a scan of the code emitted since then proves it (`_index_reg_holds`); after inserting or deleting lines call `_move_cached_positions`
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
- Never limit the rounds of regopt and the control-flow passes by a number: the code is correct, only worse, and no test says so. Compare the size per test (`make metrics`), a sum that gets better hid a test that became 40 % longer
- `dataclasses.replace()` keeps the source position of an AST node, a constructor call loses it (warnings stay silent)

## User preferences

- No changes unless explicitly asked
- Update PROGRESS.md after each significant change
- Update documentation in DOC folder when needed
- Any fix mus be applicable for all datatypes, and operators and all possible use cases according to grammar
- After any change always check for pylance errors and repair them
