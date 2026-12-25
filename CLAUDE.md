# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Git Rules — STRICT
- NEVER run `git push` under any circumstances
- NEVER run `git push --force`
- NEVER run `git revert`
- NEVER modify remote tracking branches
- Local commits are allowed
- Always ask for explicit user approval before any git operation
- The user makes the commits. After every finished step propose a commit message in the report: only keywords that say what was solved, in English like the existing history, no prose
- A numbered step or part names both numbers in its commit message: `step 20 of 20`, `planted faults part 5 of 12`, not `step 20` or `part 5`. The total comes from the plan (TEST_PLAN.md, ToDo.md …); when the plan changes, write the new total there and use it from then on

When you see `git push` in the user's prompt, STOP and ask for clarification. Do NOT interpret "push" as a command to push code. Treat "push" as a keyword that requires explicit confirmation. If you are unsure about any git operation, refuse to perform it.

---

## Memory — never run the machine out of memory

The machine has 30 GB of RAM and **no swap**, and `/tmp` (with the scratchpad) is a tmpfs: its files are RAM, too. On
2026-12-23 the OOM killer ended the desktop session twice (back to the login screen) during checks of planted faults.

- A compiler with a planted fault, a damaged or a generated program can build an endless list: every process that runs one
  gets a memory limit (`RLIMIT_AS` of 1 GiB, `faults.MEMORY` in `tests/measure/faults.py`) and a time limit; at the time limit
  kill the whole process group (`start_new_session=True`, `os.killpg`), not only the direct child. Prefer the tools of the
  project (`measure.py faults`, `check_damage.py` …), which set these limits.
- Parallel jobs multiply: a pool of N runs, each with `run_cases.py` (default `--jobs` = number of CPUs), gives N × 16
  processes. Keep the sum of processes at about the number of CPUs: give inner runs `--jobs 2` and outer pools 2–4 workers.
- Never run two heavy checks at the same time (`make certify`, `measure.py faults`, matrices, fuzzers, a full `make tests`).
- Keep the scratchpad small (under 1 GB): delete copies of the tree, mutated compilers and outputs as soon as they are not
  needed; copy the tree without `generated_tests/*/out`, `build`, `dist`, `python_venv`, `benchmarks` and `.git`.
- Look at `free -g` before a long or parallel check. When a session or process ends unexpectedly, look at
  `journalctl -k | grep -i "out of memory"` first.

---

## Common Commands

```bash
# Compile a single source file (65c02, no optimisation)
python3 compiler.py source.zap -o out.s

# Compile for 6502 with peephole optimisation
python3 compiler.py -6502 -O1 source.zap -o out.s

# Run all tests: the cases and the programs of tests/programs, in parallel (JOBS=n limits the number of processes)
make tests

# Run only the cases of tests/cases (a few seconds), or some of them
make cases
make cases CASES="initializers:string*"

# Everything before a release: the conditions of chapter 2 of TEST_PLAN.md, matrices, fuzzers, random programs, planted faults
make certify                    # several hours; QUICK=1: about 20 minutes; CHECKS="rules random": some checks

# Clean all generated artefacts
make clean
```

Compiler flags: `-6502` (target 6502 vs default 65c02), `-O1` (peephole optimisation), `-D SYMBOL` (preprocessor define), `-I dir` (include path), `-o file.s` (output), `--module` (module mode), `-cfg ld65.cfg` (linker config for ZP start), `-ZPSTART addr`.

---

## Test System

### Cases
`tests/cases/*.zap`: many small programs in one file, each with `;; case NAME  rule: ID` in front of it and `;; expect n = 3`,
`;; error 4:9: message` or `;; warning …` lines (also `;; code`, `;; writes`, `;; irq`, `;; file`). `tests/run_cases.py` runs them in 4
variants, `tests/check_runner.py` checks the runner.
The format is described in `tests/README.md`. Write the expected value down **before** running the compiler, from the rule in the
reference. The runner also reports variables that are read before they have a value and changes outside of the variables.
The rules of the language have numbers in `tests/RULES.md`; a change of the language changes the reference, the rule and its cases.
`python3 tests/run_cases.py --rules [AREA …]` prints the rules without a case. `tests/zapref/` is the reference interpreter, written from the
documentation only (never copy or import anything of the compiler); `python3 tests/check_reference.py` compares it with the compiler
(cases, the programs of `tests/programs`, `--random N` programs; `--profile loops|switch|flow` gives loops over
large arrays, large switch statements or deep branches with calls more weight). Run it after changing the language, the checks or the code generation. `TEST_PLAN.md` is the plan for the new test base. After adding a case: `python3 tests/run_cases.py --accept FILE` (size and speed).
`python3 tests/check_invariance.py [--change NAME] [CASES]` (~2 min) changes every case that runs in ways that must not change its
values (other names, also those of the compiler; another zero page; dead code; main in a procedure; the declarations in an included
file, a module or in reverse order; constants and numbers as variables) and runs it in all 4 variants; run it after changing names,
the placement of variables or the code generation. A name that the compiler invents for a hidden variable starts with `_` (a user's
name cannot). The runner compiles a case without `-cfg` / `-ZPSTART` with `-cfg cfg/my_atari.cfg`, the configuration it links with.
`--zpstart 0x82,180,205,225,240` gives the change `zero-page` several starts.
`python3 tests/check_damage.py [--count N] [--seed S] [CASES]` (~15 s) deletes, doubles, exchanges or replaces tokens of the cases: an
error with a place or code that ca65 / ld65 accept, never a Python exception; differences with the interpreter are listed. Run it
after changing the parser or the checks.
`make certify` (`tests/certify.py`, `--list` shows its checks) runs all checks below one after the other and prints the six conditions of
chapter 2 of TEST_PLAN.md; the output of every check is in `tests/measure/out/certify/`, a CI workflow runs it every night. A new
matrix or fuzzer belongs into its list, and every script of `generated_tests` ends with status 1 when it finds a failure.
`make measure` prints what the tests are worth; `python3 tests/measure/measure.py coverage FILE` lists branches without a test, `… messages` messages
without a test, `… faults --count 0 FILE` planted faults that nobody notices (`--suite cases` = the cases and `tests/programs`, a fixed
choice of programs of the matrices, of loopfuzz.py and of loopmix.py judged by the interpreter, and 2000 programs of asmfuzz.py for the
optimiser, with size and executed instructions in `tests/metrics-asmfuzz.lst`; `tests/programs/make_programs.py` writes them again after a generator changed). Harmless ones go into `tests/measure/harmless.lst` with the reason.

### Programs judged by the interpreter
`tests/programs/*.zap` have no expected values: `check_reference.py programs` (part of `make tests`) compiles them in all 4 variants
and compares every variable with the reference interpreter, on a memory with zeros. `make_programs.py` writes the programs of the
matrices, loopfuzz.py and loopmix.py again after a generator changed; the files `older-NNN-name.zap` are the long programs of the
retired older tests and are never written again.

### Four variants per program
Every case and program is compiled four ways; all four must pass:

| Variant | Flags |
|---|---|
| `default` | *(none — 65c02, no opt)* |
| `6502` | `-6502` |
| `O1` | `-O1` |
| `6502-O1` | `-6502 -O1` |

The runner (`tests/run_cases.py`): compile → assemble (ca65) → link (ld65, `cfg/my_atari.cfg`) → simulate (the 6502 simulator, in
the same process) → compare the variables with `;; expect`; for an error case the messages, with line and column.

### Matrices checked against a model
Run the matching one after changing code generation (all 4 variants, results computed in Python):

| Command (in `generated_tests/combo/`) | Checks |
|---|---|
| `combo.py [context]` | 205 BYTE/WORD/LONG expressions in 30 contexts |
| `combo.py --truth [--leaves]` | truth values (`if e`, `!e`, `e == 0`, `if f()`); run it also with `COMBO_VARS=1` and `2` |
| `combo.py --leaves [context]` | the same expressions with calls, elements, dereferences and fields as operands |
| `combo.py --parts [--leaves / --const] [context]` | `LOW` / `HIGH` / `LOWW` / `HIGHW` of the same expressions (`--leaves`: ~10 min) |
| `combo.py --const [context]` | the same expressions with numbers, named constants, `-k` and `~k` as operands (all contexts: ~20 min) |
| `combo.py --shift [--parts / --truth] [context]` | shifts with counts of every width, also above 255 (all contexts: ~6 min) |
| `mathcheck.py [BWL_div]` | every operator × operand widths × target with limit values |
| `storecombo.py [filter]` | every kind of assignment target × operator, neighbours unchanged |
| `cmpcombo.py [filter]` | every kind of operand × comparison × limit constants (multiples of 256) × use |
| `argcombo.py [filter]` | every argument in every kind of call, with garbage in X and Y (~4 min) |
| `mulcombo.py` | products with constants from 0 to 600 and special values (~1 min) |
| `../memblock/memcheck.py [seed]` | `memcpy` / `memset` of lib/string.zap: both directions, overlapping, lengths around 256, against a model |
| `ptrcombo.py [filter]` | every pointer source × sink for byte ^ / word ^ / long ^ / struct ^ |
| `indexcombo.py [filter]` | every form of an index (BYTE, WORD, LOWW of a LONG) × every place with an index × use, index values 13, 201, 299 (~9 min) |
| `../names/namecombo.py [filter]` | one name for two things: every pair of kinds × private / public × includes or the same module (~2 min); run after changing `module_names.py` or `module_system.py` |
| `switchcombo.py [seed] [count]` | random `switch` statements (jump tables, groups, default, fall-through, every selector) against a model |

`python3 tests/check_reference.py --matrix NAME` runs the programs of these matrices against the reference interpreter instead of the
model of combo.py, in all 4 variants (`expressions`, `const`, `leaves`, `truth`, `truth-1`, `truth-2`, `truth-leaves`, `parts`,
`parts-leaves`, `parts-const`, `shift`, `shift-parts`, `shift-truth`); run them after changing expressions or constants.
`generated_tests/exprpos/exprpos.py` compiles 43 expression shapes in every place where the grammar allows an expression and lists what is rejected or has a different value there.
`generated_tests/directives/check_directives.py [filter]` (~10 s) runs every directive in every form (comments, case, ASM blocks, wrong use, as a member name) and checks that the extension and the website colour the same ones. Run it after changing `preprocessor.py`, the directives in `parser.py` or the grammars.
`generated_tests/docs/check_docs.py [file.md]` compiles every ```` ```zap ```` block of the documentation and checks command lines and local links; `check_messages.py` compares docs/ERROR_MESSAGES.md with the sources. Run both after changing the language or the documentation.
In the documentation, a syntax form with placeholders is a ```` ```zap-syntax ```` block (coloured on the website, not compiled); assembly is ```` ```asm ````. A code block inside a numbered list is indented by 3 spaces with a blank line before it (kramdown removes the indentation of the item from a block right below it).
`ports.zap:every-volatile-access-stays` (its `;; code` lines) checks in `make tests` that volatile accesses stay in the code.

`python3 tests/check_model.py` (~2 s, part of `make cases`) compares the table of the instructions in `asm_model.py` with the simulator.
Run after changing `regopt.py`, `asm_flow.py` or `asm_model.py` (in `generated_tests/flow/`):
`asmfuzz.py [seed] [count]` (random assembly before and after, run in an emulator; ~400 programs/s,
`--reduce SEED` shows the shortest failing program), `fuzz.py [seed] [count]` (random ZAP programs,
4 variants, ~5/s), `check_loops.py` (which loads stay inside a loop).
Run after changing `codegen_loops.py` or `write_analysis.py`: `loopfuzz.py [seed] [count]` (random
loops over arrays against a model in Python, ~3/s), `loopmix.py` (every combination of three
elements in one statement, ~8 min) and `check_loops.py`.
Run after changing temporaries, slots, runtime routines or `interrupts.py`: `irqfuzz.py [seed] [count]`
(programs interrupted at random instructions, ~1/s).
Size and cycles of the cases and programs are recorded in `tests/metrics.lst`: a case that gets larger or slower fails in `make tests`.
`make metrics` also measures the programs and shows the sums and the largest differences, `make metrics ACCEPT=1` records new values; do it only when the loss is intended and say it in the report.
Run after changing what is placed in zero page: `smallzp.py` (the programs of tests/programs with zero pages of
different sizes against the interpreter) and `tests/check_invariance.py --change zero-page --zpstart 0x82,180,205,225,240`.

### Rules for new tests
- New regression tests are cases in `tests/cases/`, with a rule number and expected values written from the rule.
- A case that expects an error states the complete message with line and column.
- Temporary/development files go in the scratchpad of the session or in `generated_tests/`, not in the project root.

---

## Compiler Architecture

A traditional multi-phase pipeline in Python, targeting ca65 assembly for 6502/65c02. Entry point: `compiler.py`; orchestration: `compiler_pipeline.py → compile_program()`.

### Pipeline

```
Source text
  │
  ├─ tokenizer.py       Lexical analysis → token stream
  ├─ preprocessor.py    .define / .ifdef / .endif
  ├─ parser.py          Recursive-descent → frozen-dataclass AST
  ├─ module_system.py   .include resolution, merged Program AST
  ├─ module_names.py    one name = one identifier; internal names for #NOEXPORT names of modules
  ├─ routine_copies.py  #COPY: own copies of routines for the interrupt handlers that call them
  │
  ├─ sema.py            Declarations, structs, enums (DeclarationAnalyzer)
  ├─ sema_routine.py    Procedures and functions: signatures, parameters, locals, bodies, calls, results
  ├─ sema_expr.py       ExprTypeChecker — computes BYTE/WORD/LONG for every expr
  ├─ initializers.py    Which value of an initializer belongs to which element or field (sema and codegen)
  │
  ├─ constsubst.py      Replace const references with literals
  ├─ constfold.py       Fold compile-time arithmetic
  │
  ├─ compound_assign.py The target of `a[f()] += 1` is evaluated once (hidden variables _ONCE_n)
  ├─ codegen_expr.py    Code generation (~10 k lines — see below)
  ├─ codegen_loops.py   FOR / WHILE / REPEAT, hidden pointers of arrays in loops
  ├─ interrupts.py      Own temporaries and slots for code that runs in interrupts
  ├─ write_analysis.py  What can change a variable (assignments, calls, pointers, interrupts)
  │
  ├─ regopt.py          -O1 only: value tracking and liveness of registers, flags and memory;
  │                     alternates with CodeGen.peephole_optimize (control flow only)
  ├─ asm_flow.py        used by regopt: control flow graph, what routines do (call tree),
  │                     values across labels, loops; asm_model.py: one instruction
  ├─ asm_blocks.py      hides user ASM blocks from the text passes
  ├─ jump_threading.py  } post-process generated assembly
  └─ label_cleanup.py   }
```

### codegen_expr.py internals

This is the largest and most complex file. Key concepts:

- **Result registers**: byte → `A`; word/pointer → `A` (low) + `X` (high); 32-bit → `MATH0`…`MATH0+3`.
- **MATH scratch**: `MATH0`/`MATH1` are 4-byte zeropage slots used by all 32-bit routines. `MATH_STACK` saves/restores them during nested expressions.
- **`assign_target_type`** (CodeGen field): carries the LHS type into expression codegen. With a LONG target the whole arithmetic tree is computed in 32 bits. ADD/SUB promotion is symmetric: a BYTE `+`/`-` in any wider context (WORD/LONG target, element, field, argument, return value, pointer offset, array index, WORD-typed operand) is computed in that width, so carry and borrow both reach the high bytes.
- **`force_word_result`**: forces 16-bit evaluation (preserves carry to bit 15) without widening to 32 bits.
- **`_gen_in_context(expr, target, suppress_x, force_word)`**: sets these flags (and `suppress_byte_return_x`), calls `gen_expr()` and restores them;
  the only call of `gen_expr()` outside of itself. `_gen_operand()`, `_gen_byte_value()`, `_gen_index_value()`, `_gen_own_width()` use it.
- **`_gen_binary`** → `_gen_inline_alu` (8/16-bit `+ - & | ^`, inline), `_gen_shift`, `_gen_mul_div_const` / `_gen_mul_div_16`, `_gen_math_binop` (32-bit). Operands are evaluated by `_gen_operand(expr, wide)`.
- **`_gen_with_saved_left`**: keeps a value while other code runs. It generates that code first and uses TMP1 only when the code neither mentions TMP1 nor calls anything, else the CPU stack. Never assume that a temporary survives an expression: use this function.
- **`_analyse_location` / `_gen_location`**: the only address computation for elements, fields and `p^` (load and store): label or pointer + offset + Σ index × scale. Indices are evaluated first, so they may contain calls.
- **`SemType.is_long` / `pointee_size`**: use these instead of `base == "LONG"` (a `long ^` is a 16-bit value) and instead of computing the pointer scale by hand.
- **Temporaries**: write `TMP0`, `MATH0` … and `JSR ADD32` as always; `gen_routine()` renames them for code of interrupt handlers (`__IRQn_TMP0`). Never build such a name by hand after the code was generated; use `_temp_name()`.
- **Loop pointers** (`codegen_loops.py`): `plan()` runs before the variables get addresses, `location()` is asked by `_gen_location` first, `gen_index_assign()` moves the pointers at every assignment to their index variable. Ask `cg.writes.may_write()` whether a loop changes a variable; never guess it from the statements.
- **`_gen_store_value(lhs_t, rhs, rhs_t)`**: the single RHS evaluation path — assignments, array elements, struct fields, `ptr^ =`, return values (`ReturnStmt`) and arguments (`_gen_arg_value`, used by `_emit_call_args` for register, stacked and memory parameters). Result: BYTE → A, WORD/pointer → A/X, LONG → MATH0. An expression is evaluated in max(target width, widest operand); narrowing to the target is used only when it cannot change the low bytes (no LONG operand, no `/ % >>`).
- **`_gen_math_binop(expr, lt, rt, width)`**: 32-bit operations in MATH0/MATH1 (and the entry for `* / %`). The left value waits in MATH_STACK, or on the CPU stack when the right operand contains a call (MATH_STACK has fixed offsets that a callee would overwrite).
- **Byte-wise code for WORD / LONG** (`_try_wide_assign` → `_prepare_operands`): copies, `+ - & | ^` and constant shifts without
  MATH0, also behind pointers (`_pointed_bytes`). A byte is stored before the next one is read: ask `_bytes_can_be_moved()`
  (pointer to the destination, `p = p^.next`, locals that share a place: compare `Symbol.shared_slot`, not names).
- **8/16-bit comparisons**: only `_emit_narrow_compare()` / `_emit_direct_compare()`. Never park a value in `MATH_STACK` while code
  that may call something runs; `_gen_with_saved_left()` decides.
- **Copies of blocks** (structs, arrays, initial values): only `_emit_block_copy()`.
- **Values of a list and arguments that have to wait**: on the CPU stack, only with `_push_value()` / `_push_struct()` / `_push_slots()` and
  `_pop_bytes()` / `_pop_to_label()`. Never in a hidden variable: those are static, and a recursive call overwrites them. Ask `_may_run(expr, routine)`
  whether evaluating something can run a routine again (its parameters, locals and result have fixed addresses).
- **Constants**: `sema.eval_const_expr()` is the only evaluator for places that need a constant (const, enum, array size, address, case); `constfold.eval_binary` shares the operators. `IntLiteral.complement` marks the result of `~`: take its value with `const_value(lit, width)`. A negative literal has ones in all higher bits — never zero-extend it from its type.
- **`sema_shared.check_stored_value()`**: the only check of a value for its place (assignment, argument, default, result, list, `poke`, start
  of `for`): a constant has to fit, an address does not fit into a BYTE. Generators of random programs must not write such constants.
- **`initializers.init_slots`** / `_emit_init_value`: the only assignment of initializer values to memory; sema checks with the same
  function, so a wrong form must never be found only by the code generator.
- **Default arguments** are filled into the AST by `compiler_pipeline._fill_default_args`; codegen never sees a missing argument.
- **`_volatile_access`**: set while code for data behind a `volatile` pointer, `PEEK` or `POKE` is emitted; `emit()` then marks indirect accesses with `; volatile access` for regopt.

### Key data structures
- `ast_nodes.py` — frozen dataclasses for every AST node.
- `symbols.py` — `SymbolTable`, `Symbol`, `SemType` (base `BYTE`/`WORD`/`LONG`/struct/enum + `is_pointer`, `is_array`, `is_const`).
- `sema_types.py` — `ExprKind` (VALUE vs ADDR) + `ExprType` (SemType + kind).
- `errors.py` — `CompileError`; `print_error()` formats source-location-aware messages.

---

## Design Rules

- **Prefer generic, unified code paths.** If logic already exists (e.g. TMP-variable allocation, MATH_STACK push/pop), reuse it rather than duplicating it. Duplicate code paths mean bugs get fixed in one place but not another.
- **Consolidate duplicates.** When you find two copies of equivalent logic, unify them.

---

## Findings — write them down first

When you find a bug, a gap in the tests, or anything that is missing while you work on something
else: **first write it into `ToDo.md`, then solve the items one by one.** This also holds for things
that you want to fix right away, and for suspicions that still have to be checked. Tick an item off
(`[x]` … DONE date) only when it is solved and tested. The aim is that nothing that was found once is forgotten.

---

## After Every Change

| What changed | What to update |
|---|---|
| Compiler source (`*.py`) | `PROGRESS.md` |
| Grammar / new language feature | `docs/` cross-check + `PROGRESS.md` |
| Grammar / implementation / docs | `IDE_Integration/` cross-check |
| Grammar / implementation / docs | `examples/` cross-check |
| Every function/method added | Short one-line comment before the `def` |
| Memory-worthy insight | `memory/MEMORY.md` |
| New language feature | New cases in `tests/cases/`: what it allows AND what it forbids |

---

## Code Generation Rules

- `ASM…END` blocks must **never** be optimised by peephole passes. Labels, instructions, and directives inside ASM blocks are user-controlled and must be emitted verbatim. New text passes run between `hide_asm_blocks()` and `restore_asm_blocks()`.
- Rules that depend on register/flag/memory values or liveness belong to `regopt.py`, not to text patterns in `peephole_optimize`; rules that look across labels, calls or loops belong to `asm_flow.LoopPass`.
- A conditional branch reaches only 127 bytes: branch to a nearby label and `JMP` to labels whose distance is not known (`lbl_false`, end of a body).
- Only `__ZAP_*`-prefixed labels are compiler-generated internal labels. All other labels must be preserved by optimisation passes.

## Compact mode

- When using compact, focus on test output and code changes.
- Then reload rules from CLAUDE.md to assure consistent approach to upcoming solutions

## Usage limit of Claude

- When the credit (usage limit) of Claude is used up, the message tells when it is available again: wait until that time
  (a `sleep` in the background or a scheduled wake-up, never a busy loop) and then go on with the interrupted step without
  asking; the limit is no reason to stop the plan.
- Before going on, look at what the interruption left: `git status`, processes that were started for the step and are still
  running or half done (stop only your own ones), outputs that were cut off; then repeat the part that did not finish.
