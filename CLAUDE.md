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
- The last but one step before every commit: all `*.md` files have to be without errors and warnings of markdownlint. Check all of them, not only the
  changed ones, correct what is found, and check again (rules: `.markdownlint.jsonc`, the same as in VS Code):
  `git ls-files -co --exclude-standard '*.md' | xargs npx --yes markdownlint-cli2`.
  `--fix` only for the form (blank lines, spaces at the end of a line): MD037 and MD038 usually mean a code span that is not closed or a `*`, `_`
  or `$` outside of code, and have to be corrected by hand
- The last step before every commit: `make pdf` writes the PDF files of all `docs/*.md` that are newer than their PDF file (`make_pdf.js`, the VS Code
  extension Markdown PDF without the editor); they belong to the commit. After it no `docs/*.md` may change, otherwise repeat both steps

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

# PDF files of docs/*.md that are older than their .md file (`make -B pdf`: all of them)
make pdf

# Clean all generated artefacts
make clean
```

Compiler flags: `-6502` (target 6502 vs default 65c02), `-O1` (peephole optimisation), `-D SYMBOL` (preprocessor define), `-I dir` (include path), `-o file.s` (output), `--module` (module mode), `--keep-globals[=NAME,ROUTINE.NAME]` (global variables count as read at the end of the program: every test that looks at them needs it), `-cfg ld65.cfg` (linker config for ZP start), `-ZPSTART addr`.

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
(cases, the programs of `tests/programs`, `--random N` programs; `--profile loops|switch|flow|parts|algebra|bytes` gives loops over
large arrays, large switch statements, deep branches with calls, `low()` … `highw()` as operands, several constants in one expression or values made of bytes (`w >> 8`,
`b << 8 | c`, unions) more weight; `--profile constants` puts one constant expression into one place,
20000 programs a minute: run it after changing `constfold.py`, `constants.py` or a check of constants; `--profile routines` makes small random routines that call each other, with
many values, results and parameters that nobody uses, 20 programs a second: run it after changing `unused_values.py` or `write_analysis.py`). Run it after changing the language, the checks or the code generation. `TEST_PLAN.md` is the plan for the new test base. After adding a case: `python3 tests/run_cases.py --accept FILE` (size and speed).
`python3 tests/check_invariance.py [--change NAME] [CASES]` (~2 min) changes every case that runs in ways that must not change its
values (other names, also those of the compiler; another zero page; dead code; main in a procedure; the declarations in an included
file, a module or in reverse order; constants and numbers as variables) and runs it in all 4 variants; run it after changing names,
the placement of variables or the code generation. A name that the compiler invents for a hidden variable starts with `_` (a user's
name cannot). The runner compiles a case with `--keep-globals=<names of ;; expect>`, one without `-cfg` / `-ZPSTART` with `-cfg cfg/my_atari.cfg`, the configuration it links with.
`--zpstart 0x82,180,205,225,240` gives the change `zero-page` several starts.
`python3 tests/check_statements.py [GROUP] [--count N] [--seed S]` (all: ~9 min) puts every kind of value into every place of a statement (groups `loops`, `places`,
`assignments`, `operators`; `elements`: every pair of elements with every pair of indices, ~1 min; `effects`: calls in values that decide nothing, `ba[f()] == 300`, ~2 min) and compares verdict and values with the interpreter; run it after changing the
semantic analysis, constants, addresses or index registers.
`python3 tests/check_damage.py [--count N] [--seed S] [CASES]` (~15 s) deletes, doubles, exchanges or replaces tokens of the cases: an
error with a place or code that ca65 / ld65 accept, never a Python exception; differences with the interpreter are listed. Run it
after changing the parser or the checks.
`make certify` (`tests/certify.py`, `--list` shows its checks) runs all checks below one after the other and prints the six conditions of
chapter 2 of TEST_PLAN.md; the output of every check is in `tests/measure/out/certify/`. It runs here, not on GitHub
(there `test.yml` runs `make tests` and the checks of the documentation with the cc65 of Ubuntu, `make.bat tests` and `make_dist.bat` on Windows, on every push). A new
matrix or fuzzer belongs into its list, and every script of `generated_tests` ends with status 1 when it finds a failure.
`make measure` prints what the tests are worth; `python3 tests/measure/measure.py coverage FILE` lists branches without a test, `… messages` messages
without a test, `… faults --count 0 FILE` planted faults that nobody notices (`--suite cases` = the cases and `tests/programs`, a fixed
choice of programs of the matrices, of loopfuzz.py and of loopmix.py judged by the interpreter, and 2000 programs of asmfuzz.py for the
optimiser, with size and executed instructions in `tests/metrics-asmfuzz.lst`; `tests/programs/make_programs.py` writes them again after a generator changed). Harmless ones go into `tests/measure/harmless.lst` with the reason.

### Programs judged by the interpreter

`tests/programs/*.zap` have no expected values: `check_reference.py programs` (part of `make tests`) compiles them in all 4 variants
and compares every variable with the reference interpreter, on a memory with zeros (`--some N`: the compiler is told to keep only some of the variables;
run it after changing `unused_values.py` or the liveness of variables). `make_programs.py` writes the programs of the
matrices, loopfuzz.py and loopmix.py again after a generator changed; the files `older-NNN-name.zap` are the long programs of the
retired older tests and are never written again.

### Four variants per program

Every case and program is compiled four ways; all four must pass:

| Variant | Flags |
| --- | --- |
| `default` | *(none — 65c02, no opt)* |
| `6502` | `-6502` |
| `O1` | `-O1` |
| `6502-O1` | `-6502 -O1` |

The runner (`tests/run_cases.py`): compile → assemble (ca65) → link (ld65, `cfg/my_atari.cfg`) → simulate (the 6502 simulator, in
the same process) → compare the variables with `;; expect`; for an error case the messages, with line and column.

### Matrices checked against a model

Run the matching one after changing code generation (all 4 variants, results computed in Python):

| Command (in `generated_tests/combo/`) | Checks |
| --- | --- |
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
| `indexcombo.py [filter]` | every form of an index (BYTE, WORD, LOWW of a LONG) × every place with an index × use, index values 13, 201, 299 (~9 min); `--constants`: indices with constants (`v - 4`, `(i - 1) * 3 + j`, `~i + 8` …) |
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
Run after changing `algebra.py` or `constfold.py`: `generated_tests/algebra/algebrafuzz.py [seed] [count]` (expressions and comparisons with
many constants before and after, a million in 30 seconds).
Run after changing `regopt.py`, `asm_flow.py` or `asm_model.py` (in `generated_tests/flow/`):
`asmfuzz.py [seed] [count]` (random assembly before and after, run in an emulator; ~400 programs/s,
`--reduce SEED` shows the shortest failing program), `fuzz.py [seed] [count]` (random ZAP programs,
4 variants, ~5/s), `check_loops.py` (which loads stay inside a loop).
Run after changing `codegen_loops.py` or `write_analysis.py`: `loopfuzz.py [seed] [count]` (random
loops over arrays against a model in Python, ~3/s), `loopmix.py` (every combination of three
elements in one statement, ~8 min) and `check_loops.py`.
Run after changing temporaries, slots, runtime routines or `interrupts.py`: `irqfuzz.py [seed] [count]`
(programs interrupted at random instructions, ~1/s).
Size and cycles of the cases and programs are recorded in `tests/metrics.lst`: a case or program that gets larger or slower fails in `make tests`.
`make metrics` shows the sums and the largest differences, `make metrics ACCEPT=1` records new values; do it only when the loss is intended and say it in the report.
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

```text
Source text
  │
  ├─ module_system.py   reads every file once, .include / .module, merged Program AST; for every file:
  ├─ preprocessor.py    .define / .ifdef / .endif → the lines that stay
  ├─ tokenizer.py       one regular expression for every kind of token
  ├─ parser.py          Recursive-descent → frozen-dataclass AST (RoutineDecl: procedure or function)
  ├─ module_names.py    one name = one identifier; internal names for #NOEXPORT names of modules
  ├─ routine_copies.py  #COPY: own copies of routines for the interrupt handlers that call them
  │
  ├─ sema.py            Declarations: structs, enums, variables, constants
  ├─ sema_routine.py    Procedures and functions: signatures, parameters, locals, statements, definite assignment
  ├─ sema_expr.py       ExprTypeChecker — type, kind and constant value of every expression
  ├─ sema_shared.py     Values for their places, targets of assignments, ports, calls
  ├─ initializers.py    Which value of an initializer belongs to which element or field (sema and codegen)
  │
  ├─ constants.py       Values of constant expressions and of the names in them
  ├─ constfold.py       Fold compile-time arithmetic; x / 8 → x >> 3, x % 8 → x & 7
  ├─ algebra.py         Constants of computed expressions and comparisons: i + 3 - 1 → i + 2, b / 10 < 3 → b < 30
  │
  ├─ unused_values.py   Leaves out assignments whose value nobody reads, also of global variables: walks from the end of a routine to its beginning
  │                     over all routines until `needed` does not grow (Symbol.is_transient: nobody needs it behind a call or a routine), calls of `quiet`
  │                     routines (they only compute), parameters that nobody reads;
  │                     the warning for a local variable whose values nobody uses (on the program as it is written)
  ├─ compound_assign.py The target of `a[f()] += 1` is evaluated once (hidden variables _ONCE_n)
  ├─ codegen_expr.py    Code generation (~4000 lines — see below)
  ├─ codegen_loops.py   FOR / WHILE / REPEAT, hidden pointers of arrays in loops
  ├─ interrupts.py      Own temporaries and slots for code that runs in interrupts
  ├─ write_analysis.py  What can change a variable (assignments, calls, pointers, interrupts)
  ├─ storage.py         Places of the variables: zero page or BSS
  ├─ runtime.py         Texts of the runtime routines
  │
  ├─ regopt.py          -O1 only: value tracking and liveness of registers, flags and memory;
  │                     alternates with jumps.py (control flow only)
  ├─ asm_flow.py        used by regopt: control flow graph, what routines do (call tree),
  │                     values across labels, loops, tail calls; asm_model.py: one instruction
  ├─ asm_blocks.py      hides user ASM blocks from the text passes
  └─ jumps.py           jumps, branches, unreachable code, unused labels (always; last pass finish_jumps)
```

### codegen_expr.py internals

This is the largest and most complex file. Key concepts:

- **Routines**: `AnalyzedRoutine` (`sema_routine.py`) is a procedure (`ret_type` None) or a function; `gen_routine()` and every analysis treat both alike.
- **Lines**: only `emit()`; it adds the prefix `__` to temporaries and runtime routines. Text of the user (ASM blocks, strings, comments) never goes through these replacements.
- **Walking the AST**: only `ast_walker.nodes()` and the functions made of it (`variable_names`, `symbols_in`, `called_names` …); no analysis of its own recursion.
- **Result registers**: byte → `A`; word/pointer → `A` (low) + `X` (high); 32-bit → `MATH0`…`MATH0+3`.
- **MATH scratch**: `MATH0`/`MATH1` are 4-byte zeropage slots used by all 32-bit routines. `MATH_STACK` saves/restores them during nested expressions.
- **`gen_value(expr, width)`**: the only way to compute a value: its low 1, 2 or 4 bytes → A, A/X, MATH0. The place that needs the value gives the
  width; there is no state for it. `_computed_width()` says in how many bytes `+ - * …` are computed (`/ % >>` need all bytes of their
  operands), `_operand_width()` how many bytes of its value are not known to be 0 (`w >> 8`: 1), `_width(expr)` how many its type has. `gen_value(e, 2)` sets X, behind `gen_value(e, 1)` it is undefined.
- **`_gen_binary`** → `_gen_alu` (8/16-bit `+ - & | ^`, inline), `_gen_pointer_arithmetic`, `_gen_shift`, `_gen_mul_const` / `_gen_mul_div_16`,
  `_gen_long` (32-bit). `_gen_operands()` decides which operand stays in memory and which one waits.
- **`_gen_with_saved_left`**: keeps a value while other code runs. It generates that code first and uses TMP1 only when the code neither mentions TMP1 nor calls anything, else the CPU stack. Never assume that a temporary survives an expression: use this function.
- **`_analyse_location` / `_gen_location`**: the only address computation for elements, fields and `p^` (load and store, also for the elements of small arrays with their index in X or Y): label or pointer + offset + Σ index × scale. Indices are evaluated first, so they may contain calls. The only store: `_gen_memory_store()` → `_store_at()`.
- **`SemType.is_long` / `pointee_size`**: use these instead of `base == "LONG"` (a `long ^` is a 16-bit value) and instead of computing the pointer scale by hand.
- **Temporaries**: write `TMP0`, `MATH0` … and `JSR ADD32` as always; `gen_routine()` renames them for code of interrupt handlers (`__IRQn_TMP0`). Never build such a name by hand after the code was generated; use `_temp_name()`.
- **Loop pointers** (`codegen_loops.py`): `plan()` runs before the variables get addresses, `location()` is asked by `_gen_location` first, `gen_index_assign()` moves the pointers at every assignment to their index variable. Ask `cg.writes.may_write()` whether a loop changes a variable; never guess it from the statements.
- **32 bits**: `_gen_long()` puts its result into MATH0; a value stays where it is until it is used: only `_gen_beside_long()` keeps one while other
  code runs (in MATH0 when that code does not use it, else in MATH_STACK, beside a call on the CPU stack: MATH_STACK has fixed offsets that a
  callee would overwrite), `+ - & | ^` and comparisons take their operands from there. `l = a + b` with a computed operand stores every byte of the
  result into the variable at once (`_gen_long_in_place()`).
- **Addresses**: `_gen_address(where, dest)` computes an address that `_analyse_location()` / `_analyse_pointer()` took apart, into A/X or a pointer; also for
  `@x`, `p + n` and the hidden pointers of loops.
- **Constants of an index** belong into the address: `split_index()` takes them out of `(i + 1) * 10 + j`; `byte_indices()` / `_byte_distance()` say
  whether an index register can hold the rest (`_range()`: least and greatest value of an index; never decide it from the type alone).
- **Constants of an expression**: `folded()` calls `algebra.py`; every place that generates code for an expression takes it from `folded()`. A new rule there must
  hold modulo 2^W for every W and must not change the width of the expression.
- **label+off**: ask `can_link()` before a constant goes into the address of a label: in zero page `label-240` is below 0 and `label+200` above $FF, ld65 rejects both.
- **`high()` of a byte** is 0 in every byte of an operand (`#$00`) and is not folded: a condition for "this is a constant 0" has to hold for it, too.
- **Volatile**: a volatile value is read with all its bytes, also when fewer are wanted (VOL-1). `_direct_operand(…, whole)` and
  `_wide_operand_bytes(…, allow_volatile)` give None when the caller would leave out bytes.
- **Byte-wise code for WORD / LONG** (`_try_wide_assign` → `_prepare_operands`): copies, `+ - & | ^` and constant shifts without
  MATH0, also behind pointers. `_wide_operand_bytes()` is the only place that gives the bytes of a value in memory, also of one that only selects or joins bytes
  (`w >> 8`, `l & $FF00`, `b << 8 | c`: `_part_of()`, `_merged_bytes()`); `_parts()` lists the places that such a value reads. A byte is stored before
  the next one is read: ask `_bytes_can_be_moved()` (parts of a union, `p = p^.next`, locals that share a place: compare `_storage()`, not names; a pointer
  into the middle of a value that is read is undefined, as in C).
- **8/16-bit comparisons**: only `_emit_narrow_compare()` / `_emit_direct_compare()`. Never park a value in `MATH_STACK` while code
  that may call something runs; `_gen_with_saved_left()` decides.
- **Copies of blocks** (structs, arrays, initial values): only `_emit_block_copy()`.
- **Values of a list and arguments that have to wait**: on the CPU stack, only with `_push_value()` / `_push_struct()` / `_push_slots()` and
  `_pop_bytes()` / `_pop_to_label()`. Never in a hidden variable: those are static, and a recursive call overwrites them. Ask `_may_run(expr, routine)`
  whether evaluating something can run a routine again (its parameters, locals and result have fixed addresses).
- **Constants**: `constants.eval_const_expr()` is the only evaluator for places that need a constant (const, enum, array size, address, case); `constfold.eval_binary` shares the operators. `IntLiteral.complement` marks the result of `~`: take its value with `const_value(lit, width)`. A negative literal has ones in all higher bits — never zero-extend it from its type. A constant with `/ % >>` of a negative number has the value `constfold.Pending` until the width of the whole expression is known (`value_in()`, for a part `CodeGen._constant_part()`); it wraps as at run time.
- **`sema_shared.check_stored_value()`**: the only check of a value for its place (assignment, argument, default, result, list, `poke`, start
  of `for`): a constant has to fit, an address does not fit into a BYTE. Generators of random programs must not write such constants.
- **`initializers.init_slots`** / `_gen_slot`: the only assignment of initializer values to memory; sema checks with the same
  function, so a wrong form must never be found only by the code generator.
- **Default arguments** are filled into the AST by `compiler_pipeline._fill_default_args`; codegen never sees a missing argument.
- **Elements behind pointers**: `p[i]` is `(p + i)^` behind the checks (`_elements_behind_pointers()`); a `SubscriptExpr` in the analyses and in codegen
  is always an element of an array or of an array field, and `root_name(target)` is the variable that an assignment writes (None: behind a pointer).
- **`_volatile_access`**: set (`_marked()`) while code that reads volatile data (also behind a pointer) or for `PEEK` is emitted; `emit()` then marks indirect accesses with `; volatile access` for regopt.
  A volatile target of an assignment needs no mark: the optimiser never leaves out a store through a pointer.

### Key data structures

- `ast_nodes.py` — frozen dataclasses for every AST node.
- `symbols.py` — `SymbolTable` (variables, `structs`, `enums`, `routines`; every scope knows `top` and `local`), `Symbol`, `SemType` (base `BYTE`/`WORD`/`LONG`/struct + `is_pointer`; `is_byte`, `is_long`, `is_struct_value`, `width`, `pointer`, `pointee`).
- `sema_types.py` — `ExprKind` (VALUE vs ADDR) + `ExprType` (SemType + kind).
- `errors.py` — `CompileError`; `print_error()` formats source-location-aware messages.

---

## Design Rules

- **Prefer generic, unified code paths.** If logic already exists (e.g. TMP-variable allocation, MATH_STACK push/pop), reuse it rather than duplicating it. Duplicate code paths mean bugs get fixed in one place but not another.
- **Consolidate duplicates.** When you find two copies of equivalent logic, unify them.

---

## Findings — write them down first

When you find a bug, a gap in the tests, or anything that is missing while you work on something
else: **first write it into `ToDo.md` (`- [ ] …`), then solve the items one by one.** This also holds for things
that you want to fix right away, and for suspicions that still have to be checked. Tick an item off
(`- [x]` … DONE date) only when it is solved and tested. The aim is that nothing that was found once is forgotten.

---

## After Every Change

| What changed | What to update |
| --- | --- |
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
- Rules that depend on register/flag/memory values or liveness belong to `regopt.py`, not to `jumps.py`; rules that look across labels, calls or loops belong to `asm_flow.LoopPass`.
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
