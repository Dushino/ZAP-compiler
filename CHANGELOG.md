# Changelog

All notable changes to the ZAP! compiler will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed — wrong code in all versions so far

- **An operand next to a function call** could be destroyed by the call: `a + f(x) + 1`,
  `w & f(x)`, `p + f(x)`, `g - a[i] * 2`, `g + (a[i] - a[i-1])`. The same held for an index
  with a call or a computed index (`a[f(x)] = v`, `p[f(x)]`, `p^.arr[i]`): the program wrote
  to a wrong address.
- **`x = 5` followed by `x = f()`**: the first store was removed although `f` read `x`.
- **Array fields** that do not start at offset 0 of the struct (`s.arr[i]`) were read and
  written at a wrong address.
- **`arr[i].field` after a branch or a call**: a remembered address was used although the
  code that computed it had not run or `i` had changed.
- **`p = q` for pointers to structs** copied the size of the struct instead of 2 bytes and
  overwrote the following variables.
- **`long ^` pointers** in struct fields and compound expressions were handled as 32-bit
  values. The offset of `long ^`, `word ^` and struct pointers was not scaled in some
  assignments (`word w = p + i`).
- **`p[i]` through a pointer variable** was typed as a pointer: `w[i] + 1` was wrong and
  `p[i] == 20` was rejected.
- **An array name in arithmetic** (`p = arr + i`) loaded the first bytes of the array
  instead of its address.
- **`if a * b`, `if f()`** could take the wrong branch when the BYTE result was computed from
  a wider value.
- **`PEEK` / `POKE` with a computed BYTE address** or with `LOWW()` / `HIGHW()` used a wrong
  address.
- **`w &= b`, `l |= w`** with a narrower operand used the bytes behind it.
- **LONG, pointer and array fields of const structs** were stored with a wrong size in ROM.
- **`(a & 48) ^ ~b`**: a unary operator on the right destroyed the left operand.
- **-O1 changed user `asm` blocks** (and removed jumps in them even without -O1). They are
  now emitted exactly as written.
- -O1: several optimizer rules ignored later uses of X, changed index registers, aliases
  and branch targets.

### Added

- A `volatile` pointer also protects the data behind it; `PEEK` and `POKE` are always
  performed.
- Struct values can be assigned, passed and compared at any location (`arr[i] = p^`,
  `f(arr[i])`, `arr[i] == s.field`).
- Array fields through a pointer (`p^.arr[i]`) and in nested structs.
- `a ^ (b + 1)` and `a ^ ~b` are accepted as XOR.
- Warning for `HIGH()` of a BYTE expression.
- Test matrices checked against a model: operands with calls, elements and dereferences
  (`combo.py --leaves`), assignment targets (`storecombo.py`), pointers (`ptrcombo.py`).
  New tests 283–309.

### Changed — code generation

- The RPN evaluator was replaced by direct code for `+ - & | ^` and shifts. The test suite
  is about 11 % smaller and 15 % faster.
- Multiplication by a constant uses shifts and additions for every constant where it pays
  off; shifts by 8 or more are byte moves; `p[i]`
  and `POKE(address + i, v)` are `LDY i / … (p),Y`.
- Text-based peephole rules were replaced by value and liveness analysis in `regopt.py`.

## [0.9.6] - 2026-12

### Changed — language semantics (may require source changes)

- **Expression width rule.** An expression is evaluated in max(width of its target, width
  of its widest operand) and then truncated to the target. BYTE `+` and `-` are symmetric
  in wider contexts: target, element, field, argument, return value, pointer offset, array
  index, operand of a WORD/LONG expression. For example `word w = 100 - 200` is now `$FF9C`,
  not `$009C`. Shifts and unary `-` / `~` follow the same rule.
- **Comparisons** are evaluated in the width of their wider side (`if a + b == w300`).
- **`continue` in a `for` loop** performs the step and then the test, like C. Before, it
  skipped the step.
- **A constant negative `step`** counts down while `i > end` (`for i = 10 to 0 step -1`).
- **All variables are optimised**, global and local: a value may be kept in a register, and
  a store overwritten before any read is removed. Variables shared with an interrupt
  handler, the OS or hardware must be declared `volatile`. Fixed-address and port variables
  are always volatile.
- **`port` is a prefix modifier** (`port byte AUDF1 @$D200 #WR`, `port struct VIA`,
  `port union`, `port byte F` as a struct field). `#RD` / `#WR` stay suffixes. `port` is now
  a reserved word.

### Deprecated

- The `#PORT` suffix (`byte X @addr #PORT`, `struct S #PORT`). It is still accepted with a
  warning; use the `port` prefix.

### Added

- `volatile` modifier (`volatile byte flag`, `static volatile byte n = 0`).
- Unions (`union … end`), including port unions.
- `#ZP` / `#BSS` storage modifiers.
- Struct comparison `==` / `!=` (byte-wise, equal-size structs).
- `switch` on array elements and struct fields.
- Tools:
  - `generated_tests/combo/combo.py`: BYTE/WORD/LONG expression matrix checked against
    a model;
  - `generated_tests/opt_audit/rule_ablation.py`: measures every peephole rule;
  - `generated_tests/volatile/check_volatile.py`.
- Many new regression tests (tests 250–281).

### Changed — code generation (-O1 and default)

- Small arrays and struct arrays (≤ 256 B) use `abs,X` / `abs,Y` addressing; a constant
  index gives an absolute address.
- Conditions (`&&`, `||`, `!`, relations) are compiled as jump code.
- New register / flag / memory value-tracking pass `regopt.py` (-O1). Overlapping peephole
  rules were removed by measurement.
- Register arguments are passed without stack round trips; 8-bit memory operands are used
  directly.
- WORD/LONG values are copied, compared and computed byte by byte without `__MATH0` copies.
- `for` loops: constant bounds compared as immediates, test at the bottom of the loop,
  `DEC` / `BNE` for count-down loops.
- `switch`: the selector is kept in A (BYTE) or A/X (WORD); case values are grouped by
  their high bytes.
- Unified power-of-2 strength reduction for `*`, `/`, `%`; optimised `low()` / `high()`
  arguments.
- On the test suite, -O1 code is about 15 % smaller and 6 % faster than before this
  optimisation work.

### Fixed

Many code-generation bugs found by the new matrix and regression tests. Among them:
- **Optimiser:**
  - `(x - y) >> 1` was computed as `x - y - 1`;
  - Y was assumed to survive `JSR`;
  - stores to LONG struct fields were dropped in -O1;
  - the first of two stores to a fixed-address register was dropped.
- **Comparisons:**
  - the right operand was lost when the left one called a math routine
    (`b1 * b2 == k[0]`, `l2 * l3 == l6`).
- **Stores and initializers:**
  - stale `__MATH0` in LONG array stores with a constant index;
  - multidimensional array initializers were emitted as garbage;
  - negative initializers (`long l = -1`) were wrong;
  - WORD array data with negative values did not assemble.
- **Runtime library and zero page:**
  - `DIV8_16` / `MOD8_16` referenced a routine that was not emitted;
  - the zero-page budget missed the dedicated `TMP1`.
- **Promotion and pointers:**
  - BYTE → WORD/LONG promotion and narrowing bugs;
  - pointer difference returned bytes instead of elements;
  - `40*y+x` was wrong for `y > 16`.
- **Ports:** a store to a write-only port instance field was rejected.

## [0.9.5] - 2026-06

### Added

- Pure assembly procedures and functions (`proc … #ASM`, `func … #ASM`). Nothing between
  `ASM` and `END` is parsed.
- VS Code extension packaged as `.vsix`.

### Fixed

- Missing labels in generated assembly for modules
- `#NOEXPORT` handling
- Syntax highlighting of `#asm` declarations and `ASM … END` blocks

### Added (documentation and project)

- **GitHub Pages documentation site** at `dushino.github.io/ZAP-compiler/` with full ZAP! syntax highlighting
  - Built with Jekyll + `just-the-docs` theme
  - Custom Prism.js language definition for ZAP! (`docs/assets/prism/prism-zap.js`)
  - Sidebar navigation, search, "Edit on GitHub" links
- "Docs" badge in `README.md` linking to the Pages site
- Public release preparation: `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CHANGELOG.md`
- GitHub issue templates (bug report, feature request) and pull request template
- GitHub Actions CI workflow that runs the test suite on Ubuntu with cc65
- "Building the Compiler from Source" section in `docs/GETTING_STARTED.md`
- Link to `CONTRIBUTING.md` in `README.md`

### Changed

- **Renamed `DOC/` → `docs/`** to match GitHub Pages conventions. All references in README, CONTRIBUTING, PR template, etc. updated.
- `make_dist.bat` and `make_dist.sh` now respect `ZAPC_INSTALL_DIR` environment variable instead of hardcoded paths
- `work/go.bat` and `benchmarks/go.bat` now respect `ALTIRRA` environment variable instead of hardcoded paths
- IDE extension version aligned with compiler version (0.9.4)
- `.gitignore` extended to cover `.venv/`, generated `.s` files, PyInstaller artifacts, and Jekyll build artifacts under `docs/`

## [0.9.4] - 2026-04

### Added

- Local variable naming collision fix using `$` separator (`_PROC$VAR` instead of `_PROC_VAR`)
- ca65 `.FEATURE dollar_in_identifiers` emitted automatically in assembly header
- Standard library redesign with Atari CIO status codes for ERRNO
- Shared BCD print engine using 6502 SED double-dabble for `printb`/`printw`/`printl`
- `putxw` for word hex output
- Argument width validation for procedure and function calls
- `PEEK`/`POKE` built-in type validation
- Word-index array subscript support
- Sieve peephole optimizations (dead low-byte cmp, TMP2 elimination, inline ADD16, 65C02 indirect)
- New regression tests: 201–207

### Fixed

- Word-vs-constant comparison codegen (LT, LE, GT, GE all rewritten)
- Slot liveness / argument evaluation order bug for nested calls
- Double-mapped line number bug in error reporting
- TMP2 round-trip elimination for struct field stores
- ZP budget calculation: `zp_start + temps` instead of `max(zp_start, temps)`

## [0.9.0] - earlier

### Added

- Initial public-ready feature set
- 32-bit `LONG` support
- C-style pointer arithmetic
- Enum support
- `-ZPSTART` and `-cfg` CLI flags for zero-page budget control
- ZP overflow detection at compile time

[Unreleased]: https://github.com/Dushino/ZAP-compiler/compare/v0.9.6...HEAD
[0.9.6]: https://github.com/Dushino/ZAP-compiler/compare/v0.9.5...v0.9.6
[0.9.5]: https://github.com/Dushino/ZAP-compiler/compare/v0.9.4...v0.9.5
[0.9.4]: https://github.com/Dushino/ZAP-compiler/releases/tag/v0.9.4
[0.9.0]: https://github.com/Dushino/ZAP-compiler/releases/tag/v0.9.0
