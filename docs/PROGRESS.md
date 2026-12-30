# ZAP! Compiler — Progress & Status

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

**Current version**: 1.1.0 (2026-12-30)
**Test suite**: 1927 cases for 350 numbered rules of the language · 291 programs compared with a reference interpreter · all passing in 4 variants
(65C02, 6502, each with and without `-O1`)
**Benchmark**: 6 tests against Action! — ZAP! 7.12 s vs Action! 16.02 s, **2.25x** as fast in total (1.75x to 12.85x per
test, see [benchmarks/BENCHMARKS.md](../benchmarks/BENCHMARKS.md))

---

## Completed Features

### Language

| Feature | Status |
| --- | --- |
| `byte`, `word`, `long` scalar types | Done |
| Pointer types (`byte^`, `word^`) and dereference (`ptr^`) | Done |
| Address-of operator (`@var`) | Done |
| `const` variables and arrays | Done |
| `static` local variables (initialized once at program start) | Done |
| `port` prefix for hardware-mapped variables | Done |
| `volatile` variables and pointers | Done |
| `#RD` / `#WR` modifiers for read/write-only ports | Done |
| `#KEEP` — prevent dead-stripping | Done |
| `#NOEXPORT` / `#EXPORT` — module visibility control | Done |
| `#ZP` / `#BSS` — place of a variable | Done |
| `#INTERRUPT` — interrupt handlers in ZAP!, `#COPY` — own copies of routines for them | Done |
| `#ASM` — procedures and functions written completely in assembler | Done |
| One-dimensional arrays with explicit or inferred size | Done |
| Multi-dimensional arrays (2D, 3D, …) | Done |
| Array `ListInit` initializer `{v0, v1, …}` | Done |
| String as the initializer of an array | Done |
| Large array initialization (> 255 bytes) via `COPY_BYTES16` | Done |
| Array-to-array copy (`dst = src`) for BYTE, WORD, LONG, and multi-dim arrays | Done |
| Structs with field offsets, nested structs | Done |
| `port struct` / field `#rd` / `#wr` modifiers | Done |
| Unions | Done |
| Struct copy: const → var, var → var, function-return → var | Done |
| Struct literals `{x, y}` and comparison of structs | Done |
| Enum declarations with `EnumName.Member` qualified access, the name of an enum as a type | Done |
| `proc` declarations with default parameters | Done |
| `func` declarations with return types and default parameters | Done |
| Function return type validation (scalar, pointer, struct) | Done |
| Arithmetic operators: `+` `-` `*` `/` `%` | Done |
| Bitwise operators: `&` `\|` `^` `~` | Done |
| Shift operators: `<<` `>>` | Done |
| Comparison operators: `==` `!=` `<` `<=` `>` `>=` | Done |
| Logical operators: `&&` `\|\|` `!` | Done |
| Compound assignment: `+=` `-=` `*=` `/=` `%=` `&=` `\|=` `^=` `<<=` `>>=` | Done |
| `if / else / end` | Done |
| `while / end` | Done |
| `for / to / step / end` | Done |
| `repeat / until` | Done |
| `switch / case / default / end` | Done |
| `break` | Done |
| Inline `asm … end` blocks | Done |
| `low()` / `high()` / `loww()` / `highw()` / `sizeof()` built-in functions | Done |
| `continue` | Done |
| `elseif` | Done |
| String literals with escape sequences (`\n`, `\t`, `\0`, `\"`, `\'`, `\\`, `\xHH`, `\OOO`, `\bBBBBBBBB`) | Done |
| Character literals | Done |
| Integer literals: decimal, hex (`$`), binary (`%`) | Done |
| Fixed-address variables (`@address`) | Done |

### Preprocessor

| Feature | Status |
| --- | --- |
| `.define NAME` / `.undef NAME` | Done |
| `.ifdef` / `.ifndef` / `.else` / `.endif` | Done |
| `.include "file"` | Done |
| `.incbin "file"` | Done |
| `.error "msg"` / `.warning "msg"` / `.info "msg"` | Done |
| `-D NAME` command-line defines | Done |
| `-I path` include search path | Done |
| CPU symbols (`6502` / `65C02`) auto-defined based on target | Done |
| Unknown options and directives are reported as errors | Done |
| `.SETCPU` in the generated assembly | Done |
| `-SEGZ/-SEGB/-SEGC` configurable segment names | Done |
| `-cfg <path>` auto-read ZP start from ld65 linker config | Done |
| `-ZPSTART <addr>` manual ZP start address | Done |
| `--keep-globals[=NAME,…]` global variables have their last values at the end of the program | Done |
| Zero page overflow detection at compile time | Done |

### Code Generation & Optimization

| Feature | Status |
| --- | --- |
| One evaluation path for every expression (width rule, constants, addresses) | Done |
| Fast-path BYTE arithmetic (3–9 instr instead of 15+) | Done |
| Fast-path WORD arithmetic | Done |
| In-place shift optimization (`var = var << N`) | Done |
| In-place bitwise optimization (`var = var & imm`) | Done |
| IF condition optimization (direct `BEQ`/`BNE`) | Done |
| Optimizer (`-O1`): value and liveness tracking of registers, flags and memory | Done |
| Dead code elimination within proc/func bodies | Done |
| Unused proc/func/global pruning | Done |
| Values that nobody reads, calls without an effect and arguments that nobody needs are left out | Done |
| Constants of expressions, comparisons and indices computed at compile time | Done |
| Hidden pointers for arrays in loops | Done |
| `switch` with jump tables and tests of ranges | Done |
| Registers across calls, branches and `asm` blocks (`-O1`) | Done |
| Own temporaries for code that runs in interrupts | Done |
| Zero page priority allocation for hot locals | Done |
| Liveness-based variable slot sharing (reduces BSS/ZP usage) | Done |
| Jump threading | Done |
| Unused label removal | Done |
| Block copies: inline loops up to 256 bytes, `COPY_BYTES16` for more | Done |
| Math runtime routines for 8, 16 and 32 bits | Done |
| 65C02 vs NMOS 6502 code paths (target-specific instruction selection) | Done |
| Source-level debug comments in generated assembly | Done |

### Module System

| Feature | Status |
| --- | --- |
| `.module` file compilation | Done |
| Exported / unexported symbols per module, private names are separate names | Done |
| Module constructors (`proc Constructor()`) | Done |
| Struct and enum propagation across module boundaries | Done |
| Files that include each other (types are not shared across the cycle) | Done |

### Tooling

| Feature | Status |
| --- | --- |
| Error messages with `file:line:col: error: message` format | Done |
| Warnings for values that nobody uses, loops that never end or never run, recursion | Done |
| VS Code extension (syntax highlighting, build task) | Done |
| VS Code AI inline completions (Anthropic Claude / OpenAI) | Done |
| `ca65` / `ld65` toolchain integration | Done |
| Test suite with 4 variants per test (65C02, 65C02+O1, 6502, 6502+O1) | Done |
| Reference interpreter, random programs and planted faults (`make certify`) | Done |
| Tests on Linux and Windows after every push, `zapc.exe` built and tried (GitHub Actions) | Done |

---

## Test Suite

- `tests/cases/*.zap`: many small programs in one file, each with the rule of the language it checks and the expected values or messages.
- `tests/programs/*.zap`: longer programs. A reference interpreter, written from the documentation only, computes what every variable has to contain.
- `tests/README.md` describes the format, `tests/RULES.md` lists the rules.

**Running all tests:**

```bash
make tests
```

**Running some cases:**

```bash
make cases CASES="loops:step* initializers"
```

**Before a release** (random programs, matrices, planted faults; about two hours):

```bash
make certify
```

---

## Known Bugs Fixed

| Bug | Fix |
| --- | --- |
| Arrays with ≥ 256 bytes used 8-bit copy count → infinite loop at program start | Added `COPY_BYTES16` routine and 3-way size split in array initialization |
| `ADC #0A` emitted instead of `ADC #$0A` (ca65 rejects bare decimal) | Added `$` prefix in all hex emit paths |
| Empty array inferred from `arr[] = {}` silently produced `.res 0` | `sema.py` now raises error for zero-length `ListInit` |
| Peephole incorrectly eliminated `LDX` when intervening instruction modified the tracked address | Added `_modifies_memory_operand()` check before elimination |
| `_gen_string_copy()` (array var→var copy) was BYTE-only and used deprecated `array_len` field → multi-dim arrays silently copied 0 bytes | Fixed: use `get_total_array_size()`; 2-way COPY_BYTES / COPY_BYTES16 split |
| Array copy condition in `gen_assign()` checked `lhs_t.sem_type.is_pointer`, which is always `True` for bare array identifiers → WORD and LONG array copies fell through to scalar codegen | Fixed: check `lhs_sym.type.is_struct` on the `Symbol` object instead |
| var→var struct copy had no handler → fell through to scalar codegen, producing wrong code | Added explicit COPY_BYTES/COPY_BYTES16 dispatch path in `gen_assign()` |
| `_gen_const_struct_copy()` and struct-from-function-return used 8-bit `LDX #size` → overflow for structs > 255 bytes | Fixed: 2-way COPY_BYTES / COPY_BYTES16 split based on struct size |
| Struct-returning function return buffers (`__RETBUF_FUNCNAME`) were added to `global_symtab` before `prune_unused()`, which then removed them as unreferenced | Fixed: generate RETBUF symbols after `prune_unused()` in `compiler_pipeline.py` |
| Function return type not validated against declared type — struct returned as byte, wrong struct type, or missing return expression not caught | Added comprehensive return type checking in `sema_func.py`; pointers treated as WORD-compatible |
| Assembly name collision: global `test_testa` and local `testa` in proc `test` both produced `_TEST_TESTA` | Changed local variable separator from `_` to `$`: locals now use `_PROC$VAR` pattern. Requires `.FEATURE dollar_in_identifiers` in ca65 (emitted automatically). Collision structurally impossible since `$` cannot appear in ZAP source identifiers. |

---

## Open Items

| Item | Priority |
| --- | --- |
| Add GitHub Linguist entry for ZAP! syntax highlighting on GitHub | Low |
| VS Code: "Build: ZAP: Compile current file" command palette hotkey review | Low |
| Auto short-branch generation (replace `JMP` with `BRA`/`Bxx` where range allows) | Done |
| Unify cosmetics in generated code (mixed `#$00` vs `#0`, extra blank lines) | Done: the compiler writes `#$00` (the text of asm blocks stays as written); two blank lines only in front of segments and routines (`check_cli.py` layout-of-the-code) |
| Tutorial examples and expanded language reference | Low |
| VS Code extension: `loww`/`highw` keywords, `LONG` type, comparison operators updated | Done |
| Documentation: return type validation, `elseif`, line counts updated across all DOC files | Done |
| Examples: `gs_04_decisions.zap` updated to use `elseif` chains | Done |
| Documentation: const storage and immutability section in ADVANCED_TOPICS.md | Done |
