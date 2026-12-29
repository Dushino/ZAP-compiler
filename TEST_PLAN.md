# Test base of the ZAP compiler: analysis and plan

Started 2026-12-20. Aim: to know that the compiler works, with numbers that show how far this is true.
Progress is ticked off here; bugs that are found go to `ToDo.md` first.

## 1. Where we are (measured 2026-12-20, commit ef5d244f)

| Question | Result |
| --- | --- |
| Does the suite pass? | yes: 358 pass tests and 234 fail tests × 4 variants |
| How much of the compiler does it run? | 91 % (lines and branches); weakest: `compiler.py` 59 %, `sema_func.py` 62 %, `cfgparser.py` 69 %, `sema_proc.py` 70 %, `module_system.py` 76 % |
| How many faults does it notice? | 186 of 300 planted faults (62 %): front end 68 %, semantics 69 %, code generation 62 %, optimiser 55 %. Of the other 114, 18 are in code that no test runs, 52 change nothing in any test and 44 change the generated code but no result |
| Do the tests complement each other? | hardly: 100 of 587 tests reach 96 % of all branches that the suite reaches, 219 tests reach none of their own |
| How much does a test check? | 143 of 358 pass tests compare one or two bytes; `016-comparison-operators` contains no comparison |
| Are the error messages tested? | about half: 147 of 282 message texts in the sources occur in no `.err` file |
| Where does the time go? | more than half is the start of programs: of 0.29 s per variant (average of 30 tests) the simulator needs 0.12 s, nearly all of it to start (PyInstaller), and the compiler 0.05 s to load |

A first probe of 213 small programs, mostly in areas without a model (numbers, initializers, loops, command line),
found 14 new items (`ToDo.md`, 2026-12-20), among them numbers above 32 bits that are cut off in silence and
`step 0`, which means something else for a constant than for a variable. The directives were not an exception.

A part of the 114 faults is harmless (an equivalent condition, a lost optimisation), so 62 % is the lower limit; which
ones are harmless has to be looked at one by one (step 4). An example of a real gap: with a damaged `tokenizer.py:239` the
compiler takes every `a*b` without spaces for the beginning of a comment, and all tests pass. The sample has an
uncertainty of about ± 6 %. Measured was `make tests`; the matrices and fuzzers of `generated_tests/`, which are run by hand
after some changes, would notice more.

### The same table after step 4 (2026-12-20, `make measure`)

| Question | Result |
| --- | --- |
| Does the suite pass? | yes: 400 programs with a result and 320 that have to be rejected, 2878 variants |
| How much of the compiler does it run? | 93 % of the lines, 83 % of the branches (counted more strictly than above: every part of a condition); weakest: `sema_func.py` 34 %, `sema_proc.py` 44 %, `compiler.py` 45 %, `cfgparser.py` 47 %, `module_system.py` 59 % |
| How many faults does it notice? | **76 %** of 300 faults that nobody had looked at before: front end 58 %, semantics 66 %, code generation 78 %, optimiser 86 %. Without 19 harmless ones 81 %; 84 % with the cases that were written for the gaps in this sample |
| Do the tests complement each other? | 100 of 720 tests reach 98 % of all branches that the suite reaches, 488 tests reach none of their own |
| How much does a test check? | 162 of 400 programs compare one or two values |
| Are the error messages tested? | 121 of 280 message texts in the sources are expected by no test |
| Where does the time go? | the compiler needs 93 % of the computing time, cc65 and the simulator 7 % |

Most of the progress comes from the recorded size and speed: 44 faults of the first sample changed the code and nobody noticed, now it is one.
A number for the future has to come from another sample (`--seed`), because cases were written for this one.

### Why errors stay hidden

1. **The compiler writes its own expected results.** A `.ref` file is the output of the simulator, looked at by a
   person at best. A wrong value that nobody noticed becomes the reference.
2. **Only what has a model is safe.** Expressions, loops, switch and arguments are checked against models in Python
   (`combo.py`, `loopfuzz.py`, …), and errors there have become rare. Everything else (lexer, preprocessor,
   declarations, initializers, modules, limits) has only examples that somebody thought of.
3. **Nothing connects the tests with the language.** Nobody can say which rule of the reference has no test.
4. **What must be rejected is tested least**, and "accepted in silence" is the most frequent kind of finding.
5. **The simulator is trusted without a check.** Its own tests cover a handful of instructions.
6. **Nobody notices a lost optimisation.** A planted fault that changed the code in 322 of 1068 compilations passed all
   tests: the results were right, only size and speed were not.

## 2. What "certain" will mean

No test proves that a compiler is correct. These are the conditions that can be checked, and `make certify` (step 20)
will check them all:

1. every rule of the language reference has a number, and at least one test of what it allows and one of what it forbids;
2. every error message and warning has a test; messages that cannot be reached are `assert`s;
3. no expected value comes from the compiler: it is written by hand from the rule **and** confirmed by the reference
   interpreter;
4. every planted fault is noticed, or it is listed with the reason why it changes nothing;
5. random programs over the whole language find no difference between interpreter and compiler in all 4 variants, nor do programs with every kind of
   value in every place of a statement (`check_statements.py`, since 2026-12-27);
   how many have run since the last change is printed;
6. the compiler never ends with a Python exception and never writes code that ca65 or ld65 reject.

## 3. The main decisions

**A reference interpreter (`tests/zapref/`)** — a small second implementation of ZAP that runs the source directly
in Python. Written only from the language reference and `grammar.ebnf`, with its own lexer and parser: the bugs of
2026-12-20 were in the front end, so sharing it would hide them. Simple instead of fast, no optimisation. It stops
with "undefined" when a program reads an uninitialized variable, leaves an array or depends on an address, so such
programs are never used as a test by mistake. It replaces the separate models in the present generators.
It does not know ASM blocks and interrupts; those keep tests with values written by hand.

**A new format: many small cases in one file**, with the expectation next to the source:

```text
;; case  step-negative-constant        rule: FOR-6
proc main()
    byte i
    for i = 5 to 2 step -1
        n += 1
    end
end
;; expect  n = 3, i = 2

;; case  step-zero                     rule: FOR-7
...
;; error  4:24: FOR step cannot be 0
```

Results are read from variables by name (label file of ld65), so the programs use ordinary variables and not only
fixed addresses. Every case is compiled alone: one error does not hide the next one.

**The old tests are deleted last, not first.** Today they are the only safety net, and they contain the bugs that
really happened. They are frozen as they are, and leave when step 19 shows that the new base notices everything that
they notice. Until then they cost nothing: nobody maintains them.

## 4. Steps

Every step is one commit or a few, leaves `make tests` green, and has a condition that shows when it is done.
Bugs found in a step: `ToDo.md`, then solved before the next step begins.

### Part A — Ground to stand on

- [x] **1. Decisions about the language.** (2026-12-20) The items marked "Decision" in `ToDo.md` (2026-12-20): `step 0`, shifts by a
      WORD, `main` with parameters, empty structs, enum members that use earlier ones. *Done:* the reference says
      what is right. *Result:* decided by the user, carried out and tested: a constant `step 0`, `main` and constructors
      with parameters and structs without fields are errors; enum values can use the members above; all bits of a shift
      count are used. Two more bugs found on the way (`f() * 0` did not call `f`, `w * 0` lost the width).
- [x] **2. Check the simulator.** (2026-12-20) Run the functional tests for 6502 and 65C02 by Klaus Dormann in
      `6502_cmd_line_simulator`. *Done:* they pass, in the CI of that repository.
      *Result:* all three runs pass without a correction of the simulator (6502; the same program on the 65C02; 65C02
      extended opcodes). `test_functional.py` runs them in 40 s. Later on the same day: the cycles are exact, and all
      3 610 000 cases of the SingleStepTests by Tom Harte agree (`test_single_step.py`; registers, memory, cycles). They
      found four mistakes of the simulator in decimal mode and in `JSR`, none of which concerned the compiler.
- [x] **3. New runner `tests/run_cases.py`.** (2026-12-20) The format above; compiler and simulator in one process, a fork for every
      case (Windows has no fork: a new process for every case, slower but with the same result). The simulator is imported as a module, so it has to be installed with pip. *Done:* tests of the runner
      itself show that a wrong value, a wrong message, a missing message, a Python exception and a program that does
      not end are all reported.
      *Result:* `tests/check_runner.py` makes 39 mistakes, all are reported. 48 cases in 4 variants need 1.3 s. The runner also notices
      variables that are read before they have a value and changes outside of the variables. It found a bug at once
      (`byte text[6] = "Hi"`). The simulator does not have to be installed with pip, a checkout next to the compiler is enough.
- [x] **4. Measuring tools `tests/measure/`.** (2026-12-20) Coverage, planted faults (the tool of this analysis is in
      `generated_tests/measure/`, its paths have to be adapted; it is checked with a run without a fault) and the list of untested messages. *Done:* one command prints the table of chapter 1.
      The runner also records size and cycles of every case; a case that gets worse is reported and has to be accepted
      (takes over `compare_metrics.py`).
      *Result:* `make measure`, `make metrics`, `tests/README.md`. Two samples of 300 faults were looked at one by one; 35 harmless ones are in
      `harmless.lst` with the reason. This found two bugs (a struct was accepted as a number in 16 places, `1 << 70` was 0) and gaps:
      some got a case, the others are in `ToDo.md` for their step. Part C uses `faults --count 0 FILE` for every file.

### Part B — An independent opinion

- [x] **5. Number the rules.** (2026-12-20) `tests/RULES.md`: every statement of the reference, KNOWN_LIMITATIONS and the grammar that can
      be checked, with a number (`FOR-6`, `INIT-3`), linked to its place. Contradictions and gaps are findings. *Done:*
      the runner prints the rules without a test.
      *Result:* 332 rules in 29 areas, each says whether a case has to show what it allows, what it forbids, or both
      (`run_cases.py --rules`). The plan for part C is this list: 52 rules have their cases now. Reading the documentation in one go found
      9 bugs (a parameter `byte a[]` passed only the low byte of the address, `a = 5` with an array did nothing, …) and 15
      contradictions and gaps in the documentation; all are corrected except for three decisions in `ToDo.md`.
- [x] **6. Reference interpreter, part 1:** lexer, preprocessor, parser, types, constants, expressions, assignments. (2026-12-20)
      *Result:* `tests/zapref/` (lexer with preprocessor, parser of the whole grammar, checker with the rule numbers, machine with
      symbolic addresses; 2700 lines) and `tests/check_reference.py`. It knows structs, unions, pointers and calls already; the statements
      for the control flow and modules come with step 7. Of the programs without them, all 142 older tests and 62 cases give the same values
      in the compiler and in the interpreter (17 500 bytes); it rejects 196 of the older and 71 of the new programs that the compiler rejects,
      in the same line. Random programs (`--random`) compare about 570 bytes of variables per program in all four variants and try the
      statements that break a rule: the last 600 had no difference. Found on the way: 16 bugs of the compiler (`high(f())` did not call f,
      `p = q` was removed in front of `p = {p.y, …}`, the flags of `low(f())`, an index of a small array in 8 bits with `/ % >>`, negative
      distances of pointers, negative constants with 16 bits, constant parts with the type of their operands and above 32 bits, `high(-5)`,
      `low()` of a constant in 16 bits, inexact shifts of constants, `x ^ !y`, the name of an enum as a type, "Undefined variable" with `sizeof`
      in front of a dead store, …) and 15 gaps or mistakes of the reference, among them the width of indices and of constant parts.
- [x] **7. Reference interpreter, part 2:** statements, procedures, structs, unions, pointers, modules. (2026-12-21)
      *Done (6, 7):* it gives the `.ref` values of all old tests without ASM, `PEEK` / `POKE` of hardware and interrupts.
      Every difference is a bug in one of the two and is decided by the reference.
      The order of evaluation is not defined, as in C (decision of the user, 2026-12-20): the interpreter runs an expression with calls
      in both orders and stops with "undefined" when the results differ.
      *Result:* the interpreter knows the whole language apart from assembler: the control flow, the uninitialized variables of DECL-11
      (`zapref/assigned.py`), modules with private names and constructors, the rules of interrupt handlers. Of the 366 older pass tests 315
      give the same values (63 000 bytes), 30 contain assembler, 19 are not defined by the reference: they depend on the order of evaluation (9),
      on addresses or on accesses outside of an object (8), or read local arrays without a value (2); one of them (368, an address put
      together from its bytes) is a limit of the interpreter. 250 older fail tests are rejected in the same line, 13 in another one (positions of
      syntax errors, step 18). The older tests start with zeros in both, as their `.ref` files assume; the cases with random bytes. 2 000 random
      programs with `if`, loops, `switch`, `break`, `continue` and local variables (1.2 million bytes, 25 000 wrong statements) end without a
      difference. Found: 5 bugs of the compiler (`(` behind `a[0]` in one line was a call, `w && ~$FFFF` was true, `sizeof()` of a pointer,
      an empty `switch` was an error, `.include` inside of a routine), 6 mistakes of the interpreter, and gaps of the reference and the grammar
      (the call is a primary, `^` behind `(5)`, the place of `.include`).

### Part C — Every rule, area by area

Each step: cases for every rule of the area (allowed, forbidden, limits, combinations with the neighbours), every
message of the area, then planted faults in the files of the area until none survives without a reason.
The order follows the risk: first where there is no model today.

- [x] **8. Lexer and numbers** (`tokenizer.py`): limits of literals, escapes, `%`, comments, ends of lines, encodings. (2026-12-21)
      *Result:* all 25 rules of LEX and CHAR have cases (`tests/cases/lexer.zap`, 91 cases; LEX-15 and CHAR-10 are new: the end of a file,
      strings end in their line). Every message of the tokenizer has a case. Planted faults in `tokenizer.py`: all 471 are noticed (6 harmless
      ones with their reason), before the step 428 of 513. Found: `\012` was the zero byte and "12", `'é'` was accepted, a line end in a string
      was accepted, a number with 4300 digits ended with a Python exception (also in the interpreter), text behind `#asm` was ignored, an
      open routine at the end of the file had a misleading message; dead code (two token types, three messages, guards) is removed.
      `run_cases.py` can write files without a line end at their end (`;; noeol`).
- [x] **9. Preprocessor, modules, command line** (`preprocessor.py`, `module_system.py`, `module_names.py`, `compiler.py`,
      `cfgparser.py`): takes over `check_directives.py` and `namecombo.py`. (2026-12-21)
      *Result:* all rules of DIR, MOD (MOD-11 is new: where a type can be used) and MODIF, PROG-4 and PROG-5 have cases
      (`tests/cases/directives.zap` 37, `modules.zap` 89); what a case cannot do (no source file, `--version`, the code on the screen, a
      source that is not UTF-8) is checked by `tests/check_cli.py`, which the measuring tool counts with the cases. Planted faults in the five
      files: 505 of 511 are noticed (9 harmless ones with their reason), before the step 425 of 884; the 6 others are the message for an
      expression that is too long, which belongs to step 11. Found: `-O1` removed the bytes of `.incbin`, an unknown local type gave
      "Expected '='", a source that is not UTF-8 and a start of the zero page with a symbol of ld65 gave Python exceptions, `func main()` in a
      module was no MOD-2 error, hidden symbols of `lib/NAME/` and a hidden include folder `work/lib`; the documentation said that every
      pointer is in the zero page. Dead code removed: the line maps of the errors (the identity since the preprocessor keeps the lines),
      `compile_source()`, unused branches of the configuration parser. `check_directives.py` and `namecombo.py` stay as matrices for
      `make certify` (step 20); the cases cover their rules.
- [x] **10. Declarations and initializers** (`sema.py`, `symbols.py`): all types × global / local / static / const × scalar /
      array / nested / string / struct; too few, too many, too large. (2026-12-21)
      *Result:* all rules of TYPE, CONST, STATIC, ENUM, DECL, ARR, STRUCT and UNION have cases (152 new ones, the new file
      `tests/cases/enums.zap`, more in `declarations`, `arrays`, `structs`, `values`, `initializers`, `calls`, `modules`); every reachable
      message of `sema.py`, `symbols.py` and `initializers.py` has a case. Planted faults in the three files: 471 of 487 noticed (8 harmless ones with their reason in harmless.lst), before the
      step 543 of 723; the rest are the procedure table and the `::` lookup of default values, which belong to step 13. Found:
      `const byte N = sizeof(g)` with a global struct variable was rejected (the global variables are analysed in the loop of the
      constants now), a variable or a constant array in the value of a constant had a misleading message, an unknown type of a field gave
      "Expected type", the interpreter counted the rows of `byte a[][3] = "abcd"` (an error as in C), accepted a string as a block of
      rows and did not carry out ZAP conditions inside of asm blocks. Dead code
      removed: the enum branches of the struct analyzer (one analyzer for structs and unions), the places of errors from the debug maps,
      five unused or duplicated fields of the symbols and the declarators.
- [x] **11. Expressions and conversions** (`sema_expr.py`, `constfold.py`, `codegen_expr.py`): the matrices of
      `generated_tests/combo` move onto the interpreter; constant and variable operands must give the same. (2026-12-21)
      *Result:* `check_reference.py --matrix NAME` runs the 13 matrices (expressions, constants, leaves, truth values, parts, shifts:
      over 400 000 results in 4 variants) against the interpreter instead of the model of combo.py; all agree. All rules of EXPR, CONST
      and FN have cases (`tests/cases/builtins.zap` is new); every reachable message of `sema_expr.py` and `constfold.py` has a case,
      five unreachable ones are removed. Planted faults: `constfold.py` and `constsubst.py` 256 of 258, `sema_expr.py` 362 of 396 (the
      rest belongs to steps 13 to 15), before 590 of 821 together; `codegen_expr.py` with the cases alone 188 of a sample of 293 (a task
      before step 19, in ToDo). Found: `sizeof(p) / $80000001` was 3 (SIZEOF and LOW / HIGH of constants were not folded),
      `loww(7)` as an argument or initializer was accepted, a constant condition above 32 bits was accepted, a sum of 20000 terms ended
      at 1:1 (now at most 1000 operators, with the place), the interpreter took the truth of a constant `~$FFFF` from -65536 and
      was cubic for long constants; for step 14: a constant pointer moves by bytes, an array field as a value copies its bytes,
      `(p + 1)[1]` is a syntax error. Simplified: one analysis of the array behind a chain of indices, the kinds of pointer arithmetic
      and comparison, one SIZEOF check, the type check remembers its results.
- [x] **12. Control flow** (`codegen_loops.py`, `switch`): limits of every counter type, steps, `break` / `continue`, nesting. (2026-12-22)
      *Result:* every rule of IF, SWITCH, WHILE, FOR and ASSIGN has cases; `loops.zap` (82 cases) covers the limits of BYTE, WORD and
      LONG counters (passes in one to three bytes, bounds in variables, 0 and 65536 passes, steps across pages, wider ends, loops that
      do not run) and the planner of hidden pointers and offsets (rows, steps, nesting, calls, volatile data, interrupts, 2-D and
      zero-page arrays, indices that wrap at 16 bits). `tests/programs` (249 programs of the matrices, of loopfuzz.py and loopmix.py,
      judged by the interpreter, decided by the user) counts in the measuring tool, with size and speed in `tests/metrics.lst`.
      Planted faults: the functions of `switch` 207 of 207 (26 cases), `codegen_loops.py` 1267 of 1517 (676 before the step; 54
      equivalent ones in harmless.lst, 250 change nothing in the code: in ToDo). Found: two `default` were merged, `break` / `continue`
      outside of a loop were accepted in a routine nobody calls, loopmix.py wrote values that do not fit (all 936 programs rejected),
      a small 2-D array with a negative constant gave a wrong element, an index that wraps at 16 bits gave a range error of ld65,
      `run_cases.py --accept` removed the lines of the programs, one index variable twice was two indices next to a hidden pointer
      (now half the code), the cost of a jump table ignores ranges (ToDo). Two checks that can never hold are removed.
- [x] **13. Procedures and functions** (`sema_proc.py`, `sema_func.py`): arguments, defaults, return types, recursion warning. (2026-12-22)
      *Result:* all 26 CALL rules have cases (90 new ones in `calls.zap`, `declarations.zap`, `statements.zap`, `loops.zap`,
      `modules.zap`): the start at main, calls in front of declarations, numbers of arguments, omitted and skipped arguments,
      default values (global scope, every call, global initializers), copies and pointers, registers and results (checked in
      the code and by `asm` blocks), RETURN, results extended and cut, recursion warnings, hidden routines of modules,
      uninitialized locals in every place and on every path (DECL-11 to 13), FOR-7. `sema_proc.py` and `sema_func.py` were
      two copies: one `RoutineAnalyzer` in `sema_routine.py`, one `_RoutineTable` for procedures and functions, errors at
      the nodes, the dead line maps removed. Planted faults: `sema_routine.py` and `sema_shared.py` 444 of 478 (before 425 of
      561 with the copies; the rest belongs to steps 14 and 15), default arguments 31 of 31, recursion warning 13 of 13.
      Found: a LONG argument for a pointer parameter was accepted (CALL-6), an uninitialized pointer to a struct could be
      read (DECL-11), the recursion warning named an internal variable; decided: `byte b = b + 1` stays "Undefined variable"
      (the older test fail/034 expects it; as in C rejected as well).
- [x] **14. Structs, unions, arrays, pointers:** every way to an element × every use. (2026-12-22)
      *Result:* every rule of ARR, STRUCT, UNION, PTR and ADDR has cases (ADDR had 3 of 10, PTR 11 of 15; 53 new cases in
      `pointers.zap`, `arrays.zap`, `structs.zap`, `declarations.zap`), new rule ARR-23. Planted faults: `sema.py` 320 of 329,
      `sema_shared.py` 407 of 425, `sema_expr.py` 364 of 388, `constsubst.py` 27 of 27, `initializers.py` 89 of 89, the new
      parser functions 76 of 80 (58 equivalent ones in harmless.lst; the rest belongs to step 15: ports, volatile variables with an
      address). Found: a constant pointer moved by bytes (`SCREEN + 1`, also with variables, in constants and distances), an array
      field as a value read its bytes (`st.a == p`; now its address, one pass `array_field_addresses()`), `(p + 1)[i]` was a syntax
      error (now `(p + 1 + i)^` as in C), `@CW` of a constant pointer was accepted, a value computed from the address of a routine
      fitted into a byte (as in C and the interpreter it is an address). ptrcombo.py and storecombo.py unchanged.
- [x] **15. Storage, ASM, interrupts** (`#ZP`, `#BSS`, `volatile`, `port`, `#ASM`, `#INTERRUPT`, `#COPY`): values by hand;
      `irqfuzz.py` and `smallzp.py` stay. (2026-12-22)
      *Result:* every rule of STATIC, VOL, PORT, PSTRUCT, MODIF, ASM, IRQ and BLOCK has cases (IRQ had 1 of 16, PSTRUCT 1 of 6, ASM
      2 of 6, PORT 4 of 8); new files `interrupts.zap`, `ports.zap`, `asm.zap` and 51 cases, values by hand with interrupts during
      the work of the program (registers, decimal mode, own temporaries, copies with own static and asm variables, two handlers,
      handlers in assembler); new rule IRQ-17 (a routine ending with RTI or a JMP to the system is a handler). Found: a field with
      #RD could not be read through a #WR instance, a port field of an ordinary struct was not checked, calls in initializers of
      locals were not seen by #COPY, the warning and the contexts of handlers (the handler called the original of a copied routine).
      Planted faults: `routine_copies.py` 74 of 106 (57 before), the port checks 122 of 124, `asm_blocks.py` 20 of 22; the write
      analysis and the contexts have survivors in ToDo. irqfuzz.py 150 programs, loopfuzz.py, loopmix.py and check_loops.py unchanged.

### Part D — Programs nobody thought of

- [x] **16. Random programs over the whole language** against the interpreter, in all 4 variants, with a reducer that makes
      a failing program as short as possible. `fuzz.py`, `loopfuzz.py` and `switchcombo.py` become profiles of it. (2026-12-22)
      *Result:* `check_reference.py --random N --profile all|loops|switch|flow` (since 2026-12-27 also `parts` and `constants`); the profiles of `tests/zapref/programs.py` cover
      what loopfuzz.py (byte, word and long counters over large arrays, offsets, steps, structs, pointers, peek / poke, nesting,
      break / continue) and switchcombo.py (ranges for jump tables, sparse labels, every selector, shared bodies, fall-through,
      default in the middle) checked against their own models, and deep branches with calls; fuzz.py stays for `asm` routines,
      which the interpreter does not run. 2000 programs in 4 variants: 0 differences, 9.2 million bytes compared, about 16 000
      statements that both reject.
- [x] **17. Changes that must not change the result:** rename variables, move code into a procedure or a module, replace a
      constant by a variable, add dead code, another `-ZPSTART`. Needs no model, so it also works for ASM. (2026-12-22)
      *Result:* `tests/check_invariance.py` with ten changes of every case that runs (464): another zero page, dead code with
      `#keep` in front, other names (also names of the compiler and the assembler, labels in asm blocks follow), names of 100
      characters, main() in a procedure, the declarations in an included file, a module or in reverse order, constants and numbers
      in routines as variables (as far as the interpreter computes the same values). 3846 changed programs in 4 variants, 0
      differences after two fixes: the hidden end and step of a FOR loop (`FOR_END_1`) and the return buffer of a struct function
      (`RETBUF_F`) had names that a user can give to a variable, which was then overwritten (now `_FOR_END_1`, `_RETBUF_F`). The
      runners compiled without `-cfg` but linked with `cfg/my_atari.cfg`: 140 globals gave code that ld65 rejects; the cases are
      compiled with the configuration now.
- [x] **18. Damaged programs:** delete, double and exchange tokens of valid programs. The compiler must report an error with a
      position or write code that ca65 accepts; no Python exception. (2026-12-22)
      *Result:* `tests/check_damage.py` deletes, doubles, exchanges or replaces a token of every case and asks the interpreter,
      too. 93 871 damaged programs (seeds 1 to 3): never a Python exception, a hang, an error without a place or code that ca65
      rejects. The differences with the interpreter found 11 bugs of the compiler (among them `first.next.n` without `^`, which
      read wrong bytes, an array or struct as the variable of a loop, letters behind a number, writes through the name of a
      constant array, a local that did not hide a global in its own initializer, `#RD` / `#WR` at an ordinary struct) and 8 of
      the interpreter; all are fixed with cases. Both rejecting in different lines (about 5 %) is the order of their checks.

### Part E — Change over

- [x] **19. Retire the old tests.** For every old test: does the new base reach its branches and notice the faults that it
      notices? Yes: delete it. No: its idea becomes a case with a rule number. Then remove the loose `debug_*`, `test_*`
      files of `generated_tests/`. (2026-12-22)
      *Result:* 451 branches and 222 lines were reached only by older tests. The 42 long systematic older programs without
      assembler are fixed programs of `tests/programs` (`older-*.zap`, judged by the interpreter); the ideas of the other older
      tests with branches of their own became cases (found with a reducer that keeps the lines an older test needs for its
      branches), the fail tests became error cases. The cases reach 269 of the 272 branches and all lines that were left (the
      rest is in ToDo). Planted faults, the same 500 for both: the older tests noticed 356, the cases 391; the 3 that only the
      older tests noticed have cases now. `tests/pass` (364), `tests/fail` (271) and `run_tests.py` are deleted; `make tests` runs
      the cases and the programs; smallzp.py checks the programs, check_invariance.py the cases with small zero pages; 126 loose
      files of `generated_tests/` and `scripts/` are deleted.
- [x] **20. `make tests` (every change) and `make certify` (before a release):** the second one runs the long matrices, random
      programs, planted faults and the conditions of chapter 2. CI runs the first on every push.
      Update CLAUDE.md (the rule "update its `.ref` to match the new simulator output" goes away), tests/README.md,
      CONTRIBUTING.md. (2026-12-22)
      *Result:* `tests/certify.py` (`make certify`, `QUICK=1` in 13 minutes) prints the six conditions;
      it runs before a release on the machine of the developer (a nightly run on GitHub, given up on 2026-12-28, never fitted into the 6 hours of a job). Every script of `generated_tests` ends with status 1 after a failure.
      Conditions 1 (340 of 340 rules), 2 (0 of 243 messages without a test: 21 new cases, 26 internal states are asserts), 3
      (1025 cases confirmed by the interpreter; the others contain assembler or depend on an address, the order of evaluation or a
      limit of the compiler), 5 and 6 hold. Condition 4 did not hold then: about 80 % of a sample of planted faults were noticed.
      It holds since 2026-12-27 (12 parts, ToDo.md). On 2026-12-29: of all 13441 faults that can be planted (without `ast_nodes.py`, declarations only)
      13206 are noticed, 235 are in `tests/measure/harmless.lst` with their reason; every `make certify` tries another sample of 300.

## 5. Rules for the time in between

- A bug is fixed only together with a case that failed before.
- New features get their rules and cases in the new format as soon as step 3 is done; nothing is added to the old suite.
- The expected value is written down before the compiler is run.
