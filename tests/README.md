# ZAP! Compiler Test Suite

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

---

## Overview

The test suite provides comprehensive validation of the ZAP! compiler across multiple optimization levels and CPU targets. Every positive test compiles in **four variants** (default 65C02, `-6502`, `-O1`, and `-6502 -O1`) to catch regressions across the full matrix of supported targets.

As of the current release, the suite contains roughly **360 positive tests** (in `tests/pass/`) and **240 negative tests** (in `tests/fail/`). The CI workflow runs the full suite on every push and pull request.

There are two formats. The **cases** in `tests/cases/` are new (since 2026-12-20): many small programs in one file with the
expected result next to the source. All new tests are written as cases, see [Cases](#cases). The directories `tests/pass/` and
`tests/fail/` stay until the cases cover everything that they check (see `TEST_PLAN.md`).

## Cases

```bash
make cases                              # checks of the runner and all cases
make cases CASES="loops:step*"          # FILE:CASE, also with * and ?
python3 tests/run_cases.py --list       # names and rules of all cases
python3 tests/run_cases.py --keep /tmp/x loops:step-zero        # keeps the generated code and the program
```

A case starts with `;; case NAME` and ends at the next one. Everything in between is the program, with `;;` lines that say
what is expected. They are comments for the compiler, so an editor shows the file like any other ZAP source:

```
;; case step-negative-constant  rule: FOR-6
byte n = 0
proc main()
    byte i
    for i = 5 to 2 step -1
        n += 1
    end
end
;; expect n = 3

;; case step-zero  rule: FOR-7
byte i
proc main()
    for i = 0 to 5 step 0
    end
end
;; error 3:25: FOR step cannot be 0
```

Every case is compiled alone, in all four variants. The compiler must print exactly the expected messages: a warning that
is not expected is a failure, too. Line 1 is the line behind `;; case`; the `;;` lines count.

| Line | Meaning |
|---|---|
| `;; case NAME  rule: FOR-6, FOR-9` | Begin of a case; the numbers of the rules in [RULES.md](RULES.md) that it checks |
| `;; expect n = 3, w = {-3, 1000}` | Values of global and static variables at the end of the program. A list has a value for every element; `'c'` is one character, `"text"` the list of its characters (without a 0 at the end). `routine.name` is a static variable of a routine |
| `;; expect p = {byte 1, word 1000}` | `byte`, `word` or `long` sets the width of this value and the following ones: for structs and for variables with a fixed address. `...` as the last value: the rest is not checked |
| `;; error 3:25: message` | The program is rejected with this message |
| `;; warning 3:9: message` | Also `;; info`. In another file: `;; warning part.zap:3:9: message` |
| `;; code main =2 \bSTA _FLAG$` | Lines of the generated code of a routine (`*`: of the program) that match the regular expression: `=n`, `>=n`, `<=n` |
| `;; file part.zap` | The following lines are another file of this case, for `.include` and modules |
| `;; flags -D FAST` | Additional options of the compiler; a value that names a file or folder of the case (`-cfg small.cfg`, `-I inc`) means that one. A case without `-cfg` and `-ZPSTART` is compiled with `-cfg cfg/my_atari.cfg`, the configuration that it is linked with (zero page from $82) |
| `;; only 6502, 6502-O1` | Only these variants (`default`, `6502`, `O1`, `6502-O1`), for `asm` blocks of one CPU |
| `;; irq 500, 1000` / `;; nmi 3000` | Interrupts after these numbers of cycles. The program waits for the last one |
| `;; writes $0600-$0603` | Addresses outside of the variables that the program changes |
| `;; cycles 5000000` | Limit for long programs (default: 1 000 000) |
| `;; noeol` | The files of the case end without a line end (and without the blank lines in front of the next case) |
| `;; compile` | The case is only compiled, not linked and run (a module, other segments): its messages and `;; code` lines are checked |

What the runner checks without being asked:

- No variable and no temporary is read before something was written there. The memory and the registers have random values at the start.
- The program changes nothing except its variables, the stack and the addresses of `;; writes`.
- It ends at the `JMP *` behind `main()`, with the stack pointer of the start.
- An exception in Python, an endless loop and a crash of the compiler are reported as such.
- The program is not larger and not slower than recorded in `tests/metrics.lst` (see below).

[RULES.md](RULES.md) contains all rules of the language with their numbers. `python3 tests/run_cases.py --rules` prints those without a
case, `--rules FOR` the rules of one area with the names of their cases.

The expected value is written down **before** the compiler is run: from the rule of the language reference, not from the
output of the compiler.

The runner imports the simulator as a Python module. It finds it when it is installed with pip, next to the compiler
(`../6502_cmd_line_simulator`) or in the directory of the variable `ZAP_SIMULATOR`. `tests/check_runner.py` makes 41 mistakes and checks that
the runner reports all of them.

## The reference interpreter

`tests/zapref/` is a second implementation of ZAP in Python: it reads a program, checks it and executes it without the compiler.
It is written from [the language reference](../docs/ZAP_LANGUAGE_REFERENCE.md) and the grammar only, so a mistake of the compiler
does not hide itself in it. **Nothing of the compiler may be copied into it or imported by it.** Every error it reports names the rule of
[RULES.md](RULES.md) that the program breaks.

```bash
cd tests; python3 -m zapref program.zap         # the variables at the end, or why there is no result
python3 tests/check_reference.py                # every case and older test: the compiler against the interpreter
python3 tests/check_reference.py cases --all    # also the programs that cannot be compared, with the reason
python3 tests/check_reference.py --random 600   # random programs in all four variants, shortened when they differ
python3 tests/check_reference.py --random 300 --profile switch   # profiles: loops, switch, flow (more weight on these parts)
python3 tests/check_reference.py --matrix const  # the programs of a matrix of generated_tests/combo in all four variants
python3 tests/check_reference.py programs       # only the programs of tests/programs (about 30 s)
```

`check_reference.py` compiles a program, executes it in the simulator and in the interpreter and compares all variables by their names,
also the addresses in pointers. A program that one of the two rejects has to be rejected by the other one, too, in the same file and
line. A random program contains only statements whose result is defined: expressions, assignments, calls, `if`, `switch` and loops with
`break` and `continue` in one line each, and local variables without a value; its statements that break a rule are tried alone, and the
compiler has to reject them as well. A difference is a mistake in one of the two: the reference decides, or it has to be corrected.

The older tests were written for a simulator that starts with zeros in the memory, and some of them read global variables that have
no value. For them both start with zeros (only global variables and memory with numbers, not local ones, which share their memory);
the cases start with random bytes. An older test is compiled in its own folder (with the files that it includes), the files of a case
are written into a folder of their own. Errors that are limits of the compiler, not rules of the language (options, room in the zero
page, the stack of the processor) are counted as "not the language".

The interpreter answers with the values of the variables, or

- `Rejected`: the program breaks a rule (with its number);
- `Undefined`: the reference does not say what it does: a variable is read before it has a value, an access leaves its object, the
  result depends on an address (where a variable is) or on the order of evaluation. Expressions with calls are evaluated in both
  orders when one part changes what another one uses; different results are `Undefined`, as in C;
- `NotYet`: assembler (`asm` blocks and `#asm` routines), which it never executes. It checks their rules, also those of interrupt
  handlers, but a handler never runs in it.

## Changes that must not change the result

```bash
python3 tests/check_invariance.py                       # every change of every case that runs (about 2 minutes)
python3 tests/check_invariance.py --change rename loops # one change, the cases of loops.zap
python3 tests/check_invariance.py --verbose --keep DIR  # also why a change is not used; keeps the changed programs
```

`check_invariance.py` changes every case that is executed and expects values, and runs the changed program in all four variants
against the same `;; expect` (`;; code` is left out, a change may move instructions). It needs no model, so it works for `asm`, too:

- `zero-page`: `-ZPSTART 0xE0`, fewer variables in the zero page;
- `dead-code`: variables and a routine with `#keep` in front of the program: other addresses, other numbers of labels;
- `rename`: every name gets another one, also one that the compiler or the assembler uses (`tmp0`, `for_end_1`, `a`, `lda`); labels
  in assembler (`_N`, `_MAIN$N`) follow, strings stay;
- `long-names`: names of 100 characters;
- `main-in-a-procedure`: the body of `main()` is a procedure that `main()` calls;
- `include`, `module`: everything except `main()` is in an included file, or in a module;
- `unconst`, `literals`: constants and numbers in routines become variables with the same value.

The interpreter checks a change first: a change that it rejects, or after which it computes other values, is not used (`--verbose`
lists them with the reason); `unconst` and `literals` keep only the constants and numbers for which it computes the same values.

## Damaged programs

```bash
python3 tests/check_damage.py                       # every case, 8 damaged programs of each one (about 15 s)
python3 tests/check_damage.py --count 30 --seed 5 loops
python3 tests/check_damage.py --verbose             # also the programs that both reject in different lines
```

`check_damage.py` deletes, doubles or exchanges a token of a case, or replaces it by another token of the file (the same seed gives
the same programs). The compiler has to reject a damaged program with an error at a place of the source, or write code that ca65
and ld65 accept (default and `-6502 -O1`); it never ends with a Python exception (`file:1:1: error: KeyError: …`) and never hangs.
The interpreter is asked, too: a program that only one of them accepts is a difference. A ca65 error in a line of an `asm` block of
the program is the user's assembler, which the compiler copies as it is. Both rejecting in different lines is listed only with
`--verbose`: a syntax error can be found one token earlier or later.

## Size and speed

`tests/metrics.lst` contains the size and the number of cycles of every program in the four variants, also of the older tests.
A program that gets larger or slower is an error, so that a lost optimisation is noticed although all results are right. When
the change is intended (a corrected bug can need more code), accept the new values and commit the file; `git diff` then shows
what the change costs:

```bash
make metrics                                    # compares all programs, prints the sums and the largest differences
make metrics ACCEPT=1                           # records the new values
python3 tests/run_cases.py --accept FILE        # only the cases of one file, for example after adding a case
```

## Measuring the tests

`tests/measure/measure.py` answers how much the tests are worth (Linux or macOS, Python 3.14; no other packages):

```bash
make measure                                                # the table of TEST_PLAN.md, chapter 1
python3 tests/measure/measure.py coverage                   # lines and branches of every file
python3 tests/measure/measure.py coverage sema_routine      # the places of the branches that no test runs
python3 tests/measure/measure.py messages                   # messages that no test expects
python3 tests/measure/measure.py faults --count 300         # plants 300 faults, one at a time
python3 tests/measure/measure.py faults --count 0 constfold # all possible faults of a file
```

A planted fault is a small change in the compiler: another comparison, an opposite condition, a number plus one, a missing
statement. All tests that run this line are tried until one of them notices it. The faults that nobody noticed are printed:
a missing test, or a change without consequences. Those are listed in `tests/measure/harmless.lst` with the reason and do not count
any more. `--suite cases` and `--suite old` measure only one of the two formats.

`tests/programs/` holds a fixed choice of generated programs: every n-th program of the 13 matrices of `generated_tests/combo`, 66
programs of `generated_tests/flow/loopfuzz.py` and every 24th of `loopmix.py` (249 programs, written by
`tests/programs/make_programs.py`; only programs that the interpreter executes are kept). They have no expected values: the reference
interpreter computes them (on a memory with zeros, as the generators expect), and the program is compiled in all four variants. They
belong to `--suite cases`, because their result comes from the reference and not from the compiler; `--suite programs` measures them
alone. `check_reference.py` runs them as a group of its own. Write them again only when a generator changes.

The files `older-NNN-name.zap` are long programs of the older tests (`tests/pass`, retired in step 19 of TEST_PLAN.md): the
programs of `combo.py --suite` and `suite2.py` and the other long, systematic ones without assembler that the interpreter executes
(42). They are kept as they were written, judged by the interpreter like the others, and `make_programs.py` leaves them alone. The
ideas of the shorter older tests became cases.

## Directory Structure

```
tests/
├── cases/         Files with many small cases (see above)
├── RULES.md       The numbered rules of the language that the cases check
├── run_cases.py   Runner of the cases; check_runner.py checks the runner
├── run_tests.py   Runner of pass/ and fail/
├── metrics.lst    Recorded size and speed of all programs
├── measure/       Coverage, planted faults, messages without a test
├── programs/      Generated programs judged by the reference interpreter (make_programs.py)
├── zapref/        The reference interpreter; check_reference.py compares it with the compiler
├── pass/          Tests that SHOULD compile, link, and produce expected output
│   └── NNN-descriptive-name/
│       ├── NNN-descriptive-name.zap    Test source
│       ├── NNN-descriptive-name.json   Simulator config (REQUIRED)
│       ├── NNN-descriptive-name.ref    Reference memory dump (REQUIRED)
│       ├── NNN-descriptive-name.flags  (optional) extra compiler flags
│       └── NNN-descriptive-name.expect (optional) expectations about the generated code
└── fail/          Tests that SHOULD be rejected by the compiler
    └── descriptive-name/
        ├── descriptive-name.zap        Test source (must fail to compile)
        ├── descriptive-name.err        Expected error message (REQUIRED)
        └── descriptive-name.flags      (optional) extra compiler flags
```

Each test lives in its own subdirectory, numbered for positive tests (`001-` through the current count) to give a rough complexity ordering.

## Prerequisites

Before running the test suite locally you need:

- **Python 3.x** — to run the compiler
- **cc65 toolchain** (`ca65`, `ld65`, `da65`) — to assemble and link the generated code. Install via `apt-get install cc65` (Ubuntu/Debian), `brew install cc65` (macOS), or from https://cc65.github.io/ (Windows)
- **6502 simulator** — required by every positive test to run the compiled binary and produce a memory dump for comparison against the `.ref` file. Install it from https://github.com/Dushino/6502_simulator:
  ```bash
  pip install git+https://github.com/Dushino/6502_simulator.git
  ```
  The pip entry point installs as `6502-simulator` (hyphen). On Linux/macOS the `Makefile` expects `6502_simulator` (underscore) to be in `PATH` — create a symlink, e.g.:
  ```bash
  ln -sf "$(command -v 6502-simulator)" ~/.local/bin/6502_simulator
  ```
  On Windows, `make.bat tests` starts the same runner, which locates `6502_simulator.exe` in `PATH` — build a standalone binary with PyInstaller if you need that name exactly.

Without the simulator, all positive tests will fail with `[SIM_ERROR]` because there's nothing to produce the memory dump the test harness compares against. A simulator without the options `--irq` and `--nmi` is too old for the tests with interrupts; the runner says so. Negative tests (in `tests/fail/`) don't need the simulator — they only require the ZAP! compiler.

## Running Tests

### Linux/Unix
```bash
make tests              # as many tests at the same time as there are CPUs
make tests JOBS=4       # at most 4 at the same time
```

`make tests` removes the files of the last run and starts `tests/run_tests.py`. The results are printed in the order of the directories, and `tests/tests_report.txt` contains every command with its output in the same order, so a command can be copied from there and run again.

### Windows
```batch
make.bat tests
```

### Running single directories

You can select the tests by their directories, also with a pattern (on Windows `make.bat test` with the same arguments):

```bash
make test pass/015-for-loop
make test "pass/35*" fail/181-procedure-returns-value
```

## Test Execution Flow

For each positive test (in `tests/pass/NNN-name/`), the test harness:

1. **Checks for required files**: `.zap` (source), `.json` (simulator config), `.ref` (expected output)
2. **Compiles in 4 variants**:
   - Default (65C02 target, no optimization)
   - `-6502` (NMOS 6502 target, no optimization)
   - `-O1` (65C02 + peephole optimization)
   - `-6502 -O1` (NMOS 6502 + peephole optimization)
3. **For each variant**:
   - Compiles ZAP! → assembly with `zapc`
   - Assembles → object file with `ca65`
   - Assembles the Atari executable header (`lib/atari/exehdr.s`)
   - Links with `ld65` using `cfg/my_atari.cfg`
   - Runs the binary in the **6502 simulator** and dumps memory ranges specified in the `.json`
   - Compares the dump against the `.ref` file byte-for-byte
   - Checks the generated code against the `.expect` file, when there is one
4. **Reports results** — pass only if all 4 variants succeed and all memory dumps match

For negative tests (in `tests/fail/`):

- Compiles with each of the 4 variants; every variant must **fail**
- The compiler's error output is compared against the `.err` file (line:column must match the expected error)
- Test passes if all 4 variants correctly reject the source and the error message matches

## Test Results Output

Each test shows one of these results:

| Result | Meaning |
|---|---|
| ✅ **PASS (all 4 variants)** | Positive test: all 4 variants compiled, linked, ran, and memory dumps matched |
| ✅ **PASS (correctly rejected, error message verified)** | Negative test: compiler rejected all 4 variants with the expected error |
| ❌ **FAIL (X/4 variants failed)** | Positive test: one or more variants broke. Error codes indicate which stage |
| ❌ **FAIL (X/4 variants passed)** | Negative test: compiler incorrectly accepted code that should fail |
| ❌ **FAIL (wrong error message)** | Negative test: rejected but with the wrong error message (all 4 variants are compared) |

Error codes in FAIL lines indicate the failing stage:

The output of the stage that failed is printed below the line.

- `[ZAP_ERROR]` — ZAP! compiler crashed or rejected a positive test
- `[CA65_ERROR]` — ca65 assembler failed
- `[LD65_ERROR]` — ld65 linker failed
- `[DA65_ERROR]` — da65 disassembler failed (non-fatal, treated as a warning)
- `[SIM_ERROR]` — 6502 simulator couldn't run the binary
- `[OUTPUT_MISMATCH]` — memory dump didn't match the `.ref` file
- `[WORSE_CODE]` — the program is larger or slower than recorded in `tests/metrics.lst`
- `[ASM_EXPECTATION]` — the generated code does not fulfil a line of the `.expect` file (the line and the count found are shown)
- `[NO_REF_FILE]`, `[NO_ERR_FILE]` — the required reference file is missing
- `[UNEXPECTED_PASS]` — negative test compiled without error (should have failed)
- `[MSG_MISMATCH]` — negative test rejected with the wrong error message

## Adding New Tests

New tests are [cases](#cases). The rest of this chapter describes the older format.

### Positive Test

1. Pick the next available number: `ls tests/pass/` and pick `NNN+1`
2. Create a directory: `tests/pass/NNN-descriptive-name/`
3. Write your test source as `NNN-descriptive-name.zap`:
   ```zap
   byte result

   proc main()
       result = 2 + 3
   end
   ```
4. Create `NNN-descriptive-name.json` with simulator config:
   ```json
   {
       "max_cycles": 10000,
       "verbose": true,
       "dump_memory": ["0x4000-0x4007"]
   }
   ```
   The `dump_memory` ranges should cover the memory addresses your test populates. The test harness compares these ranges against the `.ref` file.

   `"irq": [2000, 4000]` and `"nmi": 3000` request interrupts after the given numbers of CPU cycles (see `tests/pass/347-real-interrupts`). The program sets the vectors `$FFFE` (IRQ) and `$FFFA` (NMI) and executes `CLI`. An interrupt that was not accepted before the end of the program is an error, so the program should wait for the last one. The four variants run at different speeds, so the result must not depend on the place where the program was interrupted. Older versions of the simulator ignore these settings.
5. Generate the `.ref` file by running the compile-and-dump pipeline manually:
   ```bash
   cd tests/pass/NNN-descriptive-name
   python3 ../../../compiler.py NNN-descriptive-name.zap -o test.s
   ca65 -I ../../../lib -t none --cpu 65c02 -g test.s -o test.o
   ca65 -I ../../../lib -t none --cpu 65c02 -g ../../../lib/atari/exehdr.s -o exehdr.o
   ld65 -C ../../../cfg/my_atari.cfg test.o exehdr.o -o test.com
   6502_simulator --cpu 65c02 --config NNN-descriptive-name.json --verbose --dump-file NNN-descriptive-name.ref test.com
   ```
6. Inspect `NNN-descriptive-name.ref` to confirm the memory contents are what you expect
7. Run `make tests` (or `make test pass/NNN-descriptive-name` for just your test) to validate all 4 variants

### Negative Test

1. Create a directory: `tests/fail/descriptive-name/` (no numeric prefix required, but consistent numbering helps)
2. Write your test source as `descriptive-name.zap` — it must be rejected by the compiler
3. Create `descriptive-name.err` with the expected error output. The first line must match the compiler's output exactly, including line:column:
   ```
   3:5: error: Use of uninitialized variable 'X'
   ```
4. Run `make tests` — the test passes if all 4 variants are rejected and the error message matches

### Per-test compiler flags (optional)

If your test requires extra flags (for example `-ZPSTART 0x80` to reproduce a zero-page budget scenario), put them in a `.flags` file next to the `.zap`:

```
-ZPSTART 0x80
```

The test harness appends these to every variant's invocation.

### Expectations about the generated code (optional)

Some things cannot be seen in a memory dump, for example that every access to a `volatile` variable stays
in the code. A `.expect` file next to the `.zap` counts lines of the generated assembler code; it is checked
in every variant after the memory dump matched (see `tests/pass/382-volatile-accesses`):

```
# comment
MAIN =2 ^\s*(STA|STZ|STX|STY)\s+_FLAG(,[XY])?$
P_RD =2 ^\s*(?!STA)[A-Z]{3}\s+\(
* >=1 JSR\s+_PUTCHAR
[O1,6502_-O1] MAIN <=3 ^\s*LDA\s+_X$
```

- `MAIN` is the routine whose code is searched (from its label `_MAIN:` to the next routine); `*` is the
  whole file.
- `=n`, `>=n`, `<=n`: how many lines must match the regular expression (Python, searched in every line
  without its comment).
- `[…]` at the start limits the line to some variants: `default`, `6502`, `O1`, `6502_-O1`.

## Naming Convention

Positive tests use `NNN-descriptive-name` where `NNN` is a zero-padded 3-digit number. Numeric prefixes keep tests running in a predictable order that roughly mirrors complexity. Negative tests can use any slug, though most match the positive test they correspond to (e.g., `025-structs-simple-error`).

Use dashes, not underscores, in directory and file names.
