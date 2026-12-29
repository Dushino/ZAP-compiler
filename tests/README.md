# ZAP! Compiler Test Suite

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

---

## Overview

Every program of the tests compiles in **four variants** (default 65C02, `-6502`, `-O1`, and `-6502 -O1`) to catch regressions across
the full matrix of supported targets. There are two kinds:

- the **cases** in `tests/cases/` (about 1700): many small programs in one file with the expected result next to the source, written from
  the numbered rules of `tests/RULES.md`, see [Cases](#cases);
- the **programs** in `tests/programs/` (291): generated and long systematic programs without expected values in the file, judged by
  the reference interpreter, see [Measuring the tests](#measuring-the-tests).

The older tests (`tests/pass/`, `tests/fail/`) were retired in step 19 of `TEST_PLAN.md`: their ideas became cases, their long
programs became programs. The workflow `.github/workflows/test.yml` runs `make tests` and the checks of the documentation on
every push and pull request, with the cc65 of the Ubuntu package; `make certify` runs on the machine of the developer (see [Before a release](#before-a-release)).

## Cases

```bash
make cases                              # checks of the runner and all cases
make cases CASES="loops:step*"          # FILE:CASE, also with * and ?
python3 tests/run_cases.py --list       # names and rules of all cases
python3 tests/run_cases.py --keep /tmp/x loops:step-zero        # keeps the generated code and the program
```

A case starts with `;; case NAME` and ends at the next one. Everything in between is the program, with `;;` lines that say
what is expected. They are comments for the compiler, so an editor shows the file like any other ZAP source:

```text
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

Every case is compiled alone, in all four variants. The compiler leaves out variables that the program does not read, so the runner tells it which ones it
looks at: `--keep-globals=` with the names of the `;; expect` lines, all variables (`--keep-globals`) for a case without expected values. A case that is about this gives its own
`;; flags --keep-globals…`. The compiler must print exactly the expected messages: a warning that
is not expected is a failure, too. Line 1 is the line behind `;; case`; the `;;` lines count.

| Line | Meaning |
| --- | --- |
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
| `;; crlf` | The lines of the files of the case end with CR LF, as on Windows (without it with LF, on every system) |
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
(`../6502_cmd_line_simulator`) or in the directory of the variable `ZAP_SIMULATOR`. `tests/check_runner.py` makes 43 mistakes and checks that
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
python3 tests/check_reference.py --random 300 --profile switch   # profiles: loops, switch, flow, parts, algebra, bytes (more weight on these parts)
python3 tests/check_reference.py --random 20000 --profile constants   # one constant expression in one place (about a minute)
python3 tests/check_reference.py --random 500 --profile routines   # small random routines that call each other (half a minute)
python3 tests/check_reference.py --matrix const  # the programs of a matrix of generated_tests/combo in all four variants
python3 tests/check_reference.py programs       # only the programs of tests/programs (about 30 s)
python3 tests/check_reference.py programs --some 1   # the same, but the compiler is told to keep only some of the variables (another number: others)
```

`check_reference.py` compiles a program, executes it in the simulator and in the interpreter and compares all variables by their names,
also the addresses in pointers. The programs are compiled with `--keep-globals`; two of the four variants of a random program, and all with `--some N`, get the names
of all arrays and of about a third of the other variables only, and only those are compared: so the values that nobody reads are left out as in a program of a user. A program that one of the two rejects has to be rejected by the other one, too, in the same file and
line. A random program contains only statements whose result is defined: expressions, assignments, calls, `if`, `switch` and loops with
`break` and `continue` in one line each, and local variables without a value; its statements that break a rule are tried alone, and the
compiler has to reject them as well. The profile `constants` makes another kind of program: a constant expression with many negative numbers in one
of 26 places (declaration, list, size, label, argument, index, condition, loop …), which both have to reject in the same line or compute alike. The profile `routines` makes 2 to 6 random
routines with random parameters, local and `static` variables that call each other, over few variables, so that nobody uses many of the values, results, calls and parameters
(`zapref/routine_programs.py`). A difference is a mistake in one of the two: the reference decides, or it has to be corrected.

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

## Every value in every place

```bash
python3 tests/check_statements.py                    # about 150000 programs with one statement each (9 minutes)
python3 tests/check_statements.py loops --count 2000 # one group (loops, places, assignments, operators, elements, effects), some of its programs
```

`check_statements.py` puts 60 kinds of values (numbers of every size, constants, enum members, variables, pointers, addresses, strings, structs, calls, …) into
every place of a statement: the start, bound and step of a loop with every variable, conditions, labels, indices, arguments, lists, initial values, every target
with every assignment operator, and every pair of them with every operator. The compiler and the interpreter have to accept the program, or to reject it in the same
line, and to compute the same values. The seed decides which program is compiled in which variant and where the result of an operator goes to. Random programs do not
replace it: they contain only correct statements. The group `elements` has statements with two and three elements, every pair of places (small and large arrays, fields,
behind pointers) with every pair of indices (sums, products, words, calls, volatile variables, other elements): the computation of one index must not change the register
in which another one waits. The group `effects` has values that decide nothing although a call is a part of them (`ba[fc()] == 300`, `ba[fc()] >> 8`): the call has to run once.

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

`tests/metrics.lst` contains the size and the number of cycles of every case and program in the four variants; `run_cases.py` compares
the cases with it, `check_reference.py programs` the programs of `tests/programs`, so `make tests` does both.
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
python3 tests/measure/measure.py faults --count 0 --again RESULTS.json constfold     # faster: first with the test that noticed the fault then (a copy of tests/measure/out/faults-files.json)
```

A planted fault is a small change in the compiler: another comparison, an opposite condition, a number plus one, a missing
statement. All tests that run this line are tried until one of them notices it. The faults that nobody noticed are printed:
a missing test, or a change without consequences. Those are listed in `tests/measure/harmless.lst` with the reason and do not count
any more; an entry whose fault does not exist any more is an error, one whose fault a test notices is printed. `--again` leaves out only harmless
ones whose function is the same; every other fault is tried with the present tests. `--suite cases` measures the cases with the programs, `--suite programs` the programs alone.

The programs that run a line of the optimiser are nearly all of them, and one that notices nothing takes as long as the others. So
for the optimiser and the code generator (`FILES` in `tests/measure/probes.py`), all programs are compiled once with the unchanged compiler, in which
every changed expression is evaluated beside the unchanged one (2 minutes for all faults of a file together): the largest part of it
around the change that has no side effect (`PURE` lists the functions that can be called twice). A fault is tried only with the programs in which
this value was different; in the others it cannot change anything.

`tests/programs/` holds a fixed choice of generated programs: every n-th program of the 13 matrices of `generated_tests/combo`, 66
programs of `generated_tests/flow/loopfuzz.py` and every 24th of `loopmix.py` (249 programs, written by
`tests/programs/make_programs.py`; only programs that the interpreter executes are kept). They have no expected values: the reference
interpreter computes them (on a memory with zeros, as the generators expect), and the program is compiled in all four variants. They
belong to `--suite cases`, because their result comes from the reference and not from the compiler; `--suite programs` measures them
alone. `check_reference.py` runs them as a group of its own. Write them again only when a generator changes.

The suite `cases` contains also the first 2000 programs of `generated_tests/flow/asmfuzz.py` (`asmfuzz:SEED`, `ASM_SEEDS` in
`tests/measure/suites.py`): random assembly that `regopt.optimize_registers` changes, judged by running it unchanged and optimised
in the emulator of asmfuzz.py (which also rejects an instruction with an addressing mode that the processor does not have). Its fixed
programs belong to them, too: the reduced ones that found a fault of the optimiser (`FIXED`, seeds from 1 000 001) and short ones for
the conditions that random programs hardly ever meet (`SHAPES`, seeds from 1 000 101; one line for each program). They
judge the faults of the optimiser (`regopt.py`, `asm_flow.py`, `asm_model.py`), which the programs of ZAP reach only by chance;
asmfuzz.py writes also the shapes that the rules for code of the compiler look for, and forms that the compiler writes rarely.
Their size (instructions) and speed (executed instructions) are in `tests/metrics-asmfuzz.lst`, so that a fault that only makes
the optimiser weaker is noticed, too; `make metrics ACCEPT=1` records them after a change of the optimiser or of asmfuzz.py.

The files `older-NNN-name.zap` are long programs of the older tests (`tests/pass`, retired in step 19 of TEST_PLAN.md): the
programs of `combo.py --suite` and `suite2.py` and the other long, systematic ones without assembler that the interpreter executes
(42). They are kept as they were written, judged by the interpreter like the others, and `make_programs.py` leaves them alone. The
ideas of the shorter older tests became cases.

## Directory Structure

```text
tests/
├── cases/            Files with many small cases (see above)
├── programs/         Programs judged by the reference interpreter (make_programs.py writes the generated ones)
├── RULES.md          The numbered rules of the language that the cases check
├── run_cases.py      Runner of the cases; check_runner.py checks the runner, check_cli.py the command line and the layout of the code,
│                     check_model.py what the optimiser knows about the instructions (asm_model.py) against the simulator
├── check_reference.py   The compiler against the reference interpreter (cases, programs, random programs, matrices)
├── check_invariance.py  Changes of the cases that must not change their results
├── check_statements.py  Every kind of value in every place of a statement, against the interpreter
├── check_damage.py      Damaged cases: an error with a place or code that the assembler accepts
├── certify.py        All checks before a release (make certify)
├── metrics.lst       Recorded size and speed of all cases and programs
├── measure/          Coverage, planted faults, messages without a test
└── zapref/           The reference interpreter
```

## Prerequisites

Before running the tests you need:

- **Python 3** (3.14 for the measuring tool) — to run the compiler and the tests
- **cc65 toolchain** (`ca65`, `ld65`) — to assemble and link the generated code. Install via `apt-get install cc65` (Ubuntu/Debian),
  `brew install cc65` (macOS), or from <https://cc65.github.io/> (Windows)
- **6502 simulator** — the runner imports it to execute the programs. Install it from <https://github.com/Dushino/6502_simulator>:

  ```bash
  pip install git+https://github.com/Dushino/6502_simulator.git
  ```

  A checkout next to the compiler (`../6502_cmd_line_simulator`) or in the folder of `ZAP_SIMULATOR` works as well. A simulator that
  does not count the cycles of taken branches is too old for the size and speed records; the runner says so.

## Running Tests

```bash
make tests              # the cases and the programs, as many at the same time as there are CPUs
make tests JOBS=4       # at most 4 at the same time
make cases CASES="loops:step* initializers"     # only some cases
python3 tests/run_cases.py --keep DIR loops     # keeps the sources, the generated code and the programs
```

On Windows: `make.bat tests`, and `make.bat test loops` for some cases. Every variant starts a process of its own there that loads the compiler again: the same
tests need about five times as long as on Linux (19 minutes on a machine of GitHub). The job `windows` of `.github/workflows/test.yml` first builds `zapc.exe`
with `make_dist.bat`, compares its code with that of the sources and keeps it for 14 days (page of the run, "Artifacts": `zapc-windows`), then it runs the
tests; it does so after every push.

## Before a Release

`make certify` (`python3 tests/certify.py`) checks the six conditions of chapter 2 of [TEST_PLAN.md](../TEST_PLAN.md) and runs the long
matrices, the fuzzers and random programs, one check after the other (several hours; Linux or macOS, Python 3.14):

```bash
make certify                        # everything
make certify QUICK=1                # fewer programs and faults, without the long matrices (about 20 minutes)
make certify CHECKS="rules random"  # only some checks: names, beginnings of names or groups
python3 tests/certify.py --list     # the checks and their commands
```

| Condition | Checks |
| --- | --- |
| 1. every rule has a case for what it allows and for what it forbids | `run_cases.py --rules` |
| 2. every message has a test, unreachable ones are `assert`s | `measure.py messages`, `check_messages.py` (the documented messages exist) |
| 3. the expected values are confirmed by the interpreter | the cases, `check_reference.py programs`, `check_reference.py --all cases` (prints why a case cannot be compared: assembler, a result that depends on an address or on the order of evaluation) |
| 4. every planted fault is noticed or harmless | `measure.py faults --suite cases` (300 faults, another sample in every run) |
| 5. random programs find no difference | `check_reference.py --random` with every profile, `check_statements.py` |
| 6. no exception, no code that ca65 / ld65 reject | `check_damage.py`, `check_invariance.py` (also with small zero pages), `smallzp.py` |

Then come the documentation (`check_docs.py`, `check_directives.py`), the fuzzers of `generated_tests/flow` and the matrices of
`generated_tests/combo` with their runs against the interpreter (`check_reference.py --matrix`). The output of every check is in
`tests/measure/out/certify/NAME.txt`. Checks with random programs continue where the last run stopped
(`tests/measure/out/certify.json`), so every run tries new programs; condition 5 prints how many random programs ran without a
difference since the compiler changed last. It is not run on GitHub: it needs about 2 hours on 16 processors, a job there has 4 of them and 6 hours.

## Adding New Tests

A new test is a case, see [Cases](#cases): write the expected value down before running the compiler, from the rule of
`tests/RULES.md`, then record its size and speed with `python3 tests/run_cases.py --accept FILE`. `python3 tests/check_reference.py
cases` shows whether the reference interpreter agrees.
