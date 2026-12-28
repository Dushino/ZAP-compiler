# Contributing to ZAP! Compiler

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

Thank you for your interest in contributing to the ZAP! compiler! This document explains how to report bugs, request features, and submit pull requests.

---

## Table of Contents

1. [Bug Reports](#bug-reports)
2. [Feature Requests](#feature-requests)
3. [Pull Request Rules](#pull-request-rules)
4. [Commit Messages](#commit-messages)
5. [Code of Conduct](#code-of-conduct)
6. [Getting Help](#getting-help)

---

## Bug Reports

### Required Information

- **ZAP! source code** — a minimal `.zap` file that reproduces the problem (strip out everything unrelated)
- **Compiler command** — exact flags used (e.g., `zapc -6502 -O1 bug.zap -o bug.s`)
- **What happened** — the actual compiler output, error message, or generated assembly
- **What should have happened** — expected behavior or correct output
- **Environment** — OS, Python version (if running from source), ZAP! version (`zapc --version`)

### Good Bug Report Example

```text
File: bug.zap
---
byte x = 10
proc main()
    if x > 5
        x = 0
    end
end
---
Command: zapc -6502 -O1 bug.zap -o bug.s
Result: Compiler crashes with "IndexError: list index out of range"
Expected: Should compile successfully
Environment: Windows 11, zapc 1.0
```

### What Makes a Good Report

- The `.zap` file compiles (or fails) on its own — no external dependencies unless using standard library
- If the bug is in generated code, include the relevant `.s` output and describe what the 6502 code does wrong
- If the bug only appears with specific flags (e.g., only with `-O1`, or only with `-6502`), say so explicitly
- One bug per issue — don't combine unrelated problems

### Suggested Labels

`bug`, `crash`, `codegen`, `optimizer`, `parser`, `sema`

---

## Feature Requests

- Describe the feature and **why** it's useful for 6502/Atari development
- Show a proposed syntax example in ZAP! code
- Note if this affects the grammar (`docs/grammar.ebnf`), standard library, or code generation
- Consider backward compatibility — will existing programs still compile?

---

## Pull Request Rules

### Before You Start

- Open an issue first to discuss non-trivial changes — this avoids wasted effort if the design doesn't fit
- One PR per feature or fix — don't bundle unrelated changes
- Base your branch on `main`

### Code Requirements

- **Python 3.x** compatible, no external dependencies in the compiler itself (PyInstaller is build-only)
- Follow existing code style — no auto-formatters that rewrite untouched code
- Add docstring comments before new functions/methods
- Never break the compilation pipeline order: modules (preprocessor → tokenizer → parser for every file) → names → sema → constants / constfold → DCE → codegen → regopt (`-O1`) ↔ jumps

### Testing Requirements (Mandatory)

Every PR must pass the full test suite. Run:

**Windows:**

```batch
make.bat tests
```

**Linux/macOS:**

```bash
make tests
```

Every case and program runs in all 4 variants (65C02, 6502, 65C02+O1, 6502+O1). **All must pass.** Before a release `make certify`
(Linux or macOS, several hours; `make certify QUICK=1` in about 20 minutes) runs the long matrices, the fuzzers, random programs and
planted faults. On GitHub `make tests` (also on Windows) and the checks of the documentation run on every push and pull request.

#### Prerequisites for Running Tests Locally

To run the full suite you need:

- **Python 3.x** — to run the ZAP! compiler (3.14 for the measuring tool and `make certify`)
- **cc65 toolchain** (`ca65`, `ld65`, `da65`) — to assemble and link. See [cc65.github.io](https://cc65.github.io/) for installation
- **6502 simulator** — the test runner imports it to execute the programs. Install from <https://github.com/Dushino/6502_simulator>:

  ```bash
  pip install git+https://github.com/Dushino/6502_simulator.git
  # some matrices of generated_tests call it as a command: pip installs '6502-simulator' (hyphen), they expect an underscore
  ln -sf "$(command -v 6502-simulator)" ~/.local/bin/6502_simulator
  ```

See [tests/README.md](tests/README.md) for more details on the test harness and how to create new tests.

#### For New Features — Add Tests

Tests are small **cases** in the files of `tests/cases/`, each with its expected result next to the source:

```text
;; case step-negative-constant  rule: FOR-3
byte n = 0
proc main()
    byte i
    for i = 5 to 2 step -1
        n += 1
    end
end
;; expect n = 3

;; case step-zero  rule: FOR-5
byte i
proc main()
    for i = 0 to 5 step 0
    end
end
;; error 3:25: FOR step cannot be 0
```

Add at least one case for what the feature allows and one for what it forbids. Write the expected value down before you run the
compiler: it comes from the rule in the language reference, not from the output. `make cases` runs all cases in a few seconds.
The whole format is described in [tests/README.md](tests/README.md#cases).

#### For Bug Fixes — Add a Regression Test

A case that fails before your fix: a wrong value, a missing error or a wrong message.

### ASM Block Rules

- `ASM...END` blocks must never be modified by optimizer passes
- Only `__ZAP_*` prefixed labels are compiler-internal — all other labels in ASM blocks are user-controlled and must be preserved verbatim

### Documentation Requirements

For any change that affects language syntax, semantics, or compiler behavior:

- Update `docs/ZAP_LANGUAGE_REFERENCE.md` — the language spec
- Update `docs/grammar.ebnf` — if grammar rules changed
- Update `docs/ERROR_MESSAGES.md` — if new errors are introduced
- Update `docs/KNOWN_LIMITATIONS.md` — if a limitation is removed or added
- Update `docs/STDLIB.md` — if standard library functions changed
- Cross-check examples in `examples/` still compile
- Cross-check IDE extension in `IDE_Integration/` (syntax highlighting covers new keywords, etc.)

### Standard Library Changes

- Platform-agnostic code goes in `lib/` root (e.g., `string.zap`, `stdio.zap`)
- Atari-specific code goes in `lib/atari/`
- New library functions need documentation in `docs/STDLIB.md`
- Library changes must not break existing programs that `.include` the library

### What NOT to Include in a PR

- IDE/editor config files (`.vscode/`, `.idea/`)
- Build artifacts (`*.o`, `*.com`, `*.xex`, `dist/`, `__pycache__/`)
- Unrelated formatting or style changes to files you didn't modify
- Changes to `PROGRESS.md` — maintainer will update this on merge

---

## Commit Messages

- Use imperative mood: "Fix word comparison codegen" not "Fixed" or "Fixes"
- First line under 72 characters
- If the change is non-trivial, add a blank line and a short explanation of **why**
- Reference the issue number: "Fix #42: off-by-one in for loop codegen"

---

## Code of Conduct

- Be respectful and constructive
- This is a hobby/educational project — patience is appreciated
- Focus on the code, not the person
- Questions are welcome — there are no stupid questions about 6502 programming

---

## Getting Help

- **Questions about ZAP! language:** open a Discussion (not an Issue)
- **Compiler internals:** see `docs/ARCHITECTURE.md`
- **Test failures:** include the full test output and which variant failed (6502/65C02/O1)

---

**Ready to contribute? Fork the repo, create a branch, and submit a PR!**
