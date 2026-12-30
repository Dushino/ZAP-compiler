# Progress Tracker

## Version 1.1.0 (2026-12-30)

- `version.py`, the extension (new `zap-language-1.1.0.vsix`: the old package was older than its sources), README, SECURITY.md and the documentation have the number 1.1.0.
- CHANGELOG: section 1.1.0 with the highlights, a comparison with 1.0.0 (the 291 programs of `tests/programs`: 14 to 17 % shorter and 10 % faster, with `-O1` 7 % and 9 %) and a list of what
  programs may have to change, each point tried with both versions. The links lead to the tags that exist (`1.0.0` without `v`).
- ADVANCED_TOPICS: how to measure the time of code so that it is not left out, what a debugger does not show (`#KEEP`, `--keep-globals`). The counters with `static` in the guides do something.
- BENCHMARKS.md: the times of the user of 2026-12-29 (7.12 s, 2.25x).

## Certification after the unused values, the Windows job passes (2026-12-29)

- The whole `make certify` with the tree of `02cda8b6` (137 minutes): 68 of 68 checks passed, the six conditions of chapter 2 of TEST_PLAN.md hold.
- The job `windows` of `test.yml` passed for the first time (`a0372b2f`): `zapc.exe` is built and gives the same binaries as the sources, 46 checks of the command line, 1927 cases and
  291 programs without a failure.

## All planted faults after the steps 4 and 5 of the unused values (2026-12-29)

- 13381 faults, 13373 noticed, 229 harmless: some programs of the tests had become too short, because nobody read what they compute. `long-sums-in-time` measured an empty program (now with
  `--keep-globals`, and with sums near the limit of 1000 operators), three cases had parameters that are left out. 2 new cases for loops.
- The distance of two pointers to elements of 3, 5 … bytes: a negative one is computed as `~(~d / n)` instead of `-(-d / n)`, 16 bytes shorter and about 26 cycles faster.
- `_emit_init_slots()` has no special case for global variables any more, `cg.writes` exists for them since `9626250c`.

## Line ends of Windows, first run of the Windows job on GitHub (2026-12-29)

- A source with CR LF: the CR belonged to the line, so a message at the end of a line had another column or another text. `read_source()` gives all others lines that end with LF; a file with
  CR only is read, too (it was one single comment behind the first `;`).
- "The source is not a UTF-8 text" in a file with a byte order mark named another byte and place; its column counts characters now, like that of all messages.
- Tests: `Case.write()` is the only place that writes the files of a case (it was there four times), with LF on every system or with CR LF (`;; crlf`); `check_model.py` and `check_cli.py`
  know drives and `\\` in paths.
- `test.yml`: `zapc.exe` is built, tried and kept in front of the tests, so a broken build is seen after 2 minutes instead of 20.

## Values that nobody uses, step 5 of 6: calls without an effect, parameters that nobody reads (2026-12-29)

- PROG-14: a call whose result nobody uses goes when its routine is *quiet*: what is left of it only reads variables and computes (`_Walk.does_something()`). A loop (it can be a delay), an
  `asm` block, `volatile` data, `peek()`, a store that somebody can see and a call of itself keep it, `#KEEP` and `#EXPORT` too. All routines begin as quiet ones and lose it in the same
  repetition that finds the global variables that are needed.
- PROG-15: a parameter whose value its routine never reads goes from the declaration, the signature and all calls (`_leave_out_parameters()`), unless one of the calls has an argument for it
  that does something.
- What goes can have been the last use of something else: `compiler_pipeline._leave_out_unused()` repeats the pruning of routines and the pass until nothing goes. `prune_unused()` and
  `_initializer_has_effect()` are gone, `CodeGen` gets the routines from the pipeline, `WriteAnalysis` sees only the initial values that stay.
- The examples have 2121 instructions instead of 2304 and 335 bytes in zero page instead of 348 (`-6502 -O1`: 1730 / 1816 and 298 / 305). The benchmark is the
  same, the compiler is as fast as before.
- An empty procedure is no delay any more: `#KEEP` behind it (reference).
- 29 cases, 2 rules. Planted faults of the changed functions: 259 of 275 noticed at first; four of the other conditions were not needed, two are harmless (`harmless.lst`), 9 cases for the rest.

## A macro in an asm block that makes the name of a routine (2026-12-29)

- `.ident(.concat("_", name))` in a macro can lead a vector to a routine whose name no text of the program contains. The optimiser counts with that, the analysis of the loops did not:
  `p[i]` in a large loop kept its hidden pointer although such a routine moved `p`. With a macro in the program (`asm_flow.has_macro()`) every routine with an `asm` block can call every
  other one (`WriteAnalysis.writes`). The library, the examples and the benchmark have no macro, their code is the same.
- 2 cases (`asm:pointer-moved-by-a-routine-that-a-macro-names`; without a macro the loop keeps its pointer). Planted faults of the new lines: all noticed.

## Random programs with random routines, an internal error in initial values (2026-12-29)

- `check_reference.py --random N --profile routines` (`tests/zapref/routine_programs.py`): 2 to 6 small routines with random parameters (every width, structs, default values), local and
  `static` variables, pointers to variables and calls of each other or of themselves, over few variables: many values, results, calls and parameters that nobody uses. In the other random
  programs the routines are always the same. `make certify` runs 500 of them, too.
- They found an old internal error at once: `word late = h0 - r0(g0)`, a call beside a variable in the initial value of a global variable, ended with `KeyError: 'R0'`. `gen_start()`
  ran before `cg.writes` was made (`compile_program()`).
- And a gap of the reference: the initial value of a `static` variable is not computed when its routine is not in the program (STATIC-2, Dead Code Elimination); the compiler did so all the time.
- 2 cases; 500 programs in 4 variants without a difference. The code of all other programs is the same.

## Values that nobody uses, step 4 of 6: global and static variables (2026-12-29)

- `unused_values.py`: a global or `static` variable is needed at the end of a routine and at a call only when some routine reads a value that it did not set itself. The walks through the
  routines find these variables (`_Walk.outside`) and are repeated with them until there is no new one. A variable that only gets values goes with its place and its initial value
  (`prune_unused_variables()`); one that every routine sets before it reads it is `Symbol.is_transient`: like a local variable for `WriteAnalysis.is_private()` and the optimiser.
- `#KEEP`, `#EXPORT`, `volatile`, a fixed address, `@x`, a name in an `asm` block and interrupt handlers keep every value, as before.
- Option `--keep-globals[=NAME,ROUTINE.NAME]` (PROG-13): these variables count as read at the end of the program. Every test that looks at variables uses it: the runner with the names of
  `;; expect`, `check_reference.py` with all of them or (half of the variants of random programs, `programs --some N`) with a third of them, `loopfuzz.py`, `irqfuzz.py`.
- With `--keep-globals` the code of all 2199 programs (cases, programs, examples, benchmark) in 4 variants is the same as before. Without it the examples have 2302 instructions instead of 2566
  and 347 bytes in zero page instead of 430 (`-6502 -O1`: 1814 / 2074 and 304 / 391); the benchmark is the same.
- 13 cases, 9 checks of the command line. Planted faults of the changed functions: all noticed, one harmless.

## Values that nobody uses, step 6 of 6: a warning (2026-12-29)

- `warn_unused_values()` (`unused_values.py`, PROG-12): `The value of 'X' is never used (declare it with #KEEP when it has to be computed all the same)` for a local variable (also a `static`
  one) that gets values which nothing uses, as `-Wunused-but-set-variable` of gcc. A use for its own next value or for another such variable does not count.
- It looks at the program as it is written, in front of `live_statements()`: a use under `if DEBUG` counts. No warning for `x = STATUS` with a port or another volatile variable: there is no
  other way to read one without using its value.
- The libraries have no such variable; 148 variables of the examples got `#KEEP` (their computations were not in the program any more since step 2, so the examples showed no code for them).
- The reference says in plain words that a modifier belongs to every name of its declaration (`word i, x #KEEP`; question of the user).
- 3 cases, 14 older cases expect the warning now; the generated code is the same. Planted faults of the function: 28 of 28 noticed.

## Local variables that an asm block of another routine names (2026-12-29)

- `lda _MAIN$X` in a procedure that `main()` calls: `x` could share its place with another variable of `main()` or with one of the procedure, which got into it (a wrong value), and it was
  left out when only the block uses it (`Symbol '_MAIN$X' is undefined`). `WriteAnalysis.named_elsewhere` knows these variables: they have places of their own, a call in a loop can
  change them (also the bound of `for`), a handler can change them at any time, and an argument whose routine writes the parameters of the called one is evaluated first (`_may_run()`).
- A `static` variable of a `for` loop whose address is used: `is_private()` looks at the addresses of local variables, too. The loop counted down, and `p^` in its body
  gave the number of the passes that were left.
- The code of the other cases, programs and examples is the same (2185 programs in 4 variants compared); 10 cases more.
- 6 entries of `harmless.lst` were not harmless, or are noticed now: a `static` variable of a loop that `return` leaves keeps the number of the pass for the next call
  (`loops:static-counter-left-by-return`). All faults: 13454, 13225 noticed, 229 harmless.

## Values that nobody uses, step 3: the variables of loops, places of variables (2026-12-29)

- `ForStmt.needs_last`: only when a statement behind a `for` loop reads its variable, the variable gets its last value there; without it a loop that counts down can have a `break`, and
  `i = 0` in front of `for i = 0 to n` is not needed either.
- `gen_vars_block()` runs with `-O1` again behind the optimiser: a local variable in a shared place that the code does not mention any more has no equate, a place without variables no
  memory (`Storage.leave_out_unused()`), and the line with the usage of the zero page counts only what is left.
- `regopt.py`, liveness of variables: a read of a volatile variable needs only variables whose address is used (all of them before, for the sake of interrupts; stores into the variables of
  handlers stay anyway), an `asm` block only what its instructions and calls read (`_mem_before_block()`), `LDA (pa,X)` only the pointers and what they can point to.
- Cases and programs: 0.06 % smaller, with `-O1` 0.15 % and 0.15 % faster; the shared places of the examples: 186 instead of 224 bytes of zero page with `-O1`.
- `Symbol.has_place` is gone: `leave_out_unused()` also leaves out a hidden pointer of a loop that found no room in zero page.
- 11 cases more in `unused.zap`, 7 cases for eight planted faults that nobody noticed any more, because the unused values with which other programs had shown them are left out now:
  arrays that share a place (an initial value and a copy that nobody reads), a constant of a routine in its `asm` block, an index changed through a pointer, a volatile bound, the end
  of a routine in front of one that does nothing, a loop without room in a routine whose address is used. All 13441 faults: 13206 noticed, 235 harmless with their reason
  (all of them tried again with every test: 5 entries were not harmless any more).

## Values that nobody uses, step 2: local variables, with and without -O1 (2026-12-29)

- `unused_values.py` (new, PROG-11): one walk through every routine from its end to its beginning. An assignment to a variable whose value no statement behind it reads is left out together with the
  computation, in branches, loops and `switch`, too; a value counts as read only when the statement that reads it stays (`x += 1` alone in a loop does not keep x). A call, `peek()` and the read of
  a volatile variable in the value happen all the same. A local variable without any access left gets no place.
- Global and static variables have their last value at every call and at the end of a routine. Always needed: arrays, `volatile`, `#KEEP`, `#EXPORT`, fixed addresses, a used address, names in `asm` blocks,
  what an interrupt handler reads.
- `_elim_dead_stores()` of the code generator (only two assignments that follow each other) is gone.
- A hidden pointer of a loop whose index variable gets its value only in the loop (`k = 0` in front of it is gone now) is not computed from the variable before (`WhileStmt.unset`).
- The examples have 1885 instead of 2500 instructions (-25 %), with `-O1` 1323 instead of 1432 (-8 %), benchmarks.zap 505 instead of 572 and 430 instead of 451. `test_b()`, `test_c()` and
  `test_d()` of the benchmark compute values that nobody reads: without `#KEEP` behind X and C their loops are empty.
- `#KEEP` of a local variable is honoured by `-O1` (it was only kept from being removed): its values are stored, unknown code can read and change them, and it has a place of its own (MODIF-6).
- A `static` variable that only a value reads which is left out gets no initial value (it has no place): the pass runs in front of `gen_start()`, once with `prune_unused_locals()`.
- 16 cases in `unused.zap`; two cases of `modules.zap` about a full zero page use their variables now.

## All planted faults again: 46 without a test (2026-12-29)

- All 13335 faults of the tree of `0b9de133`: 13062 noticed, 227 harmless, 46 noticed by nobody (28 of them in the code of the day before), and 6 entries of
  `harmless.lst` that a test notices now. The numbers of 2026-12-27 were a little too good: the mistake of the measuring tool described below hid some of the 46.
- A bug found while looking at them: a variable is a label with a `.res`, and for `jsr _CODE` with machine code in an array the optimiser went on behind the
  `.res`, into the start of the program. So `n[1] = 5` behind the call stored what the code in the array had left in A. The place of a variable is data for the control flow now
  (`Code._parse()`): what is called there is unknown code.
- `Code.is_code()` is the one question whether code or data stand at a place. Data behind an `RTS` with an address on the stack (a table in an `asm` block, the
  end of the program) counted as code with unknown effects before.
- A gap of step 1 of the day before: code can be called by an address that is no name (`#<(*+9)`, `here = *`, `@jumps + 3` with a table of `jmp`), and what it changes was not known
  to the callers. When the address of a routine or of a label is used, every place behind a jump of an `asm` block up to the end of the routine is an entry (`Code._find_entries()`); `*`
  counts as the address of the routine in which it stands. That replaces the rule for an address on the stack in `Routines._leave()`.
- Three conditions without an effect are gone (`Routines._leave()`, `Routines.__init__()`, `update_needs()`), each with a proof, not only because no test noticed them.
- Now all 13337 faults: 13099 noticed, 238 harmless with their reason, none without a test.
- 17 new cases. The faults of `_without_constant()` were no dead code either: `a[j - (v - 2)]`, `a[(j - 100) << 3]`, `a[900 + (w + 65000) * 2]`.

## Values that nobody uses, step 1: unknown code and calls with -O1 (2026-12-29)

Request of the user: the last value of `I` behind the loop of `test_a()` in benchmarks.zap is stored, although nobody reads it.

- The liveness of `-O1` knew that, but `finish()` calls `getchar()`, which jumps to the handler of the keyboard (`PHA / PHA / RTS`), and a routine with an unknown target "reads every
  variable". Code outside of the program knows only the variables and the routines whose address it was given: `Routines.system` has `Code.taken` and what the routines behind `Code.entries` read
  and write (they are followed like called ones, also the place behind a jump with an address on the stack). A macro or `.include` in an `asm` block still can use everything.
- The same set holds for `jsr $E459`, where the routines were missing: `g = 1 / jsr $0600 / n = g` stored 1, although the procedure called from there had changed `g`.
- A call needs only the variables that the routine reads **before** it writes them (`Routines.update_needs()`, a set of keys is a number with one bit for each of them): locals of the caller that share
  their place with one of the routine are not stored in front of the call, and the upper bytes of `take(l + 1)` are not computed when `take` uses only `loww(x)`. The compilation with `-O1` takes
  about 15 % longer.
- A shift of A whose result nobody reads (`LSR A` … `ROR A`) was never left out, and kept the whole computation in front of it: `c = (c - b) / 2` with a local `c` in `test_d()` of
  benchmarks.zap, 20 instead of 11 instructions in the loop, whose counters now fit into registers.
- A label in an `asm` block is an entry for unknown code only when its address is used (`#<name`, `.addr name`), also a local one (`@name`), not when a branch goes to it.
- 13 cases in `asm.zap`, `calls.zap` and `expressions.zap`.

## INC and DEC for fields and elements (2026-12-29)

- `x.n += 1`, `wa[1] += 1`, `la[i] -= 1` were `LDA / CLC / ADC #1 / STA` with the carry into every byte; only plain variables had `INC`. `_gen_step_assign()` works for every place that the linker
  knows and for elements with their index in X (`_places_in_x()`), `_emit_step()` and `_emit_add_const()` take the bytes of a value instead of a name (`bytes_of()`).
- Not behind pointers (there is no `INC (p),Y`), not for ports (a read-modify-write), and a byte with an index gets at most 2 × `INC`: `LDA` and `STA`
  can also have the index in Y, where the next statement looks for it. 3 × `INC` for a plain variable stays: with `-O1` it becomes `INX / INX / INX` for a counter in a register.
- The planted faults of this step showed a mistake of the measuring tool: the memory at fixed addresses was one object for all programs that the interpreter runs in a process, so
  `measure.py faults` could compare a program with the values of another one and call a fault noticed (at most 78 of 13313). `Machine.fixed` belongs to one program now.

## Windows: tests on GitHub, UTF-8 output, processes that are not forked (2026-12-28)

- `test.yml` has a job `windows`: cc65 (the snapshot for Windows), the published simulator, `make.bat tests`, `make_dist.bat`; the examples compiled with `zapc.exe` and with
  the sources in a folder with a space and `ěž` in its name have to be the same binary; `zapc.exe` is kept for 14 days. The new test base had never run on Windows.
- Read and simulated here before (code page 1252, line ends of Windows, processes started with `spawn`): the listing on the standard output and the messages were written in the
  code page of the system, a comment with `✅` or `日` ended the compilation (`compiler._use_utf8()`, `check_cli.py`: `output-with-a-code-page-of-windows`); the scripts of the
  tests ended at their first `✅` (`PYTHONUTF8` in `make.bat`); `check_reference.py` had no compiler in a process that is not forked (`run_cases.load()`); `os.path.relpath()`
  fails for a path on another drive (`run_cases.shown_path()`); the name of a missing file was shown with `\`.
- `.gitattributes`: batch files get the line ends of Windows, `cmd.exe` can miss a label without them.

## Constants are computed by the compiler (2026-12-28)

The idea was `a[v - 4]` with a volatile index; the user wants it in general: where constants take part in a computation, the compiler does that part. One procedure for each
of 271 accesses and statements showed what was still computed at run time.

- **Indices.** `CodeGen.split_index()` takes the constant out of every index (`(i + 1) * 10 + j` → `i * 10 + j`, 10), and it becomes a part of the address. Whether an index
  register can hold the rest is no longer a question of its type: `_range()` estimates the least and the greatest value, `byte_indices()` (static objects, also in the plan
  of the loops) and `_byte_distance()` (behind a pointer in zero page) use it. `big[v - 4]`: 3 instructions instead of 15.
- **Expressions.** The new module `algebra.py`, called by `CodeGen.folded()`: sums with several constants, products, quotients, shifts and masks behind each other.
  The order does not matter modulo 2^W; the width of the expression must not change, so a new constant has the width of the widest one that it replaces, or nothing happens.
- **Comparisons.** `Algebra.compared()` moves constants to the other side: `i + 3 == 10`, `b >> 4 == 3`, `l + 1 == 5` (32 → 12 instructions). `b / 10 < 3`, `b / 10 == 3` and
  `b / 10 > 25` need no division.
- **Addresses of `peek()` / `poke()`**: a constant below 256 is an offset behind the pointer, another one a place (`$D000 + i * 2`: `$D000,Y`), multiples of a variable are
  terms like those of an index, so that `poke(w + y * 40 + x, c)` gets a hidden pointer.
- `regopt.py`: `0 + x` and `0 | x` (the low byte of `i * 256 + j`), the known result behind TAX / TAY, `CLC` / `SEC` instead of a shift of which only the carry is used.
- The loops had to learn it, too: elements that need no pointer any more share the offset of the pointers beside them (`_waiting_index()`, `_follower()`), and the plan knows
  which index of a statement is in X. Without that some programs were up to 27 % slower.
- **The planted faults of `algebra.py`** showed more: `x * -3` was a product with 65533 (15 shifts), `-x` longer than `0 - x` (there is only `0 - x` now, the runtime
  routine `NEG32` is gone), and with 32 bits the left operand of `5 - l * 3` or `1000 / (l + m)` was copied to `MATH0` and `MATH_STACK` (`_gen_long_operands()`).
- **A comparison whose result is known** (`sb[f(1)] == 300`, `(sb[f(1)] >> 8) == 0`) left out the call in the index together with the element; `>= 0` and `> 65535` had this bug
  before. Found by the matrix `truth-leaves` with the interpreter; `check_statements.py effects` (new group) puts calls into values that decide nothing.
- **A scan of the code** of all cases and programs for `LDA #a` / `op #b` showed the rest: shifts of the zero bytes above a WORD, comparisons of `#$00` with `#$00` (a
  comparison has as many bytes as its operands can have), `AND #$FF`, `ORA` with ones, variables that were copied to themselves (`l *= 1`).
- **Values that only select or join bytes** (`w >> 8`, `l & $FFFF`, `w & $FF00`, `b << 8 | c`, `b * 256 + c`) are operands in memory: `_wide_operand_bytes()` gives their bytes, so
  they cost nothing in assignments, sums, comparisons, indices and arguments. `if w & $8000` looks at one byte, `w += b << 8` adds one, `l = l << 8 | b` moves the bytes in
  place from the highest one down (it went through `MATH0`). The width of the operation and the number of bytes of its value are two questions now
  (`_computed_width()`, `_operand_width()`).
- **Shifts to the right** work with the bytes that matter: `Algebra._low_bytes_shifted()` makes `((l & $FFFF) >> 9) & 7` of `(l >> 9) & 7`, `_gen_binary()` begins `l >> 20` with
  the bytes `l >> 16`, `_computed_width()` takes the wanted bytes and the count together. A `/ % >>` in an expression needs the whole width of the statement only when a sum
  below it can have a carry there (`_needs_carries()`): `w % 10 + 48` in a byte is an addition of bytes.
- **Comparisons with constants that the value cannot reach** (`(w & $FF) < 300`, `b >> 4 > 15`, `(b & 4) == 1`) are always or never true, and `w < $300` compares only the bytes above the
  zeros of the constant (`_emit_relational_branch()`).
- **Constants that depend on the width of the expression around them** (CONST-13: `w + 5 / -3`, `l + (-5 >> 1)`) are computed by the code generator, which knows the width
  (`_constant_part()`); it was a call of the division.
- **What the step itself had made worse**, found by the user and by new checks: test E of the benchmark (a comparison in the head of a `while` loop loads the high byte into X,
  where the next pass can use it: `_in_loop_test`; case `loops:sieve-of-eratosthenes`), the compile time of a sum with 300 variables (12 s instead of 0.4 s: `_MAX_JOINS`;
  `check_cli.py`: `long-sums-in-time`). An older fault came up as well: `u.w[2] = u.s.v >> 16` in a union with overlapping bytes (`_emit_wide_shift_assign()`).
- **The planted faults that nobody noticed** (293 of 13132, nearly all in the code of this day) were worth the work: `a[b * c * d + 5]` read a wrong element when the sum
  passes 65536 (`_range_inside()` answered "0 to 65535" when it knew nothing), `((b + c) >> 1) & 127` was computed in 16 bits where 8 are enough, the plan of a loop counted
  `poke($0600, i)` and `p^` on a 65C02 as accesses that need Y and took hidden pointers for `f(@ps[i])` that cost more than they save. About 100 new cases, a dozen
  conditions that decided nothing are gone, 47 faults have their reason in `harmless.lst`. Two of the removed conditions did decide something, which no test noticed but a
  comparison of the code of 55200 programs before and after: `((m % 8) >> 4) & 300` and `l ^= high(v)` with a volatile v have a case now.
- **Steps of whole bytes**: `p += 256`, `w -= 512`, `l += 65536` are `INC p+1` (`_emit_add_const()`, `_gen_step_assign()`), also for the hidden pointers of loops.
- New profile of random programs: `check_reference.py --random N --profile bytes`. It found three faults in the changes of this day (a byte of a union that was overwritten
  before it was read, a lost high byte in `(l >> 8) * 3`, `pw^ = wa[i] << 8` with a pointer to the same element).
- `check_statements.py elements` (new group): every pair of elements with every pair of indices. One of 250 random programs had shown that the index of `la[i] += pb[f(b)]`
  was lost when the distance behind the pointer needs a call or X; now 4 of 700 programs of this group notice such a fault.
- `generated_tests/algebra/algebrafuzz.py`: a million random expressions and comparisons before and after in 30 seconds, with an evaluator of its own (part of
  `make certify`); `indexcombo.py --constants`: indices with constants in every place. One of the new cases found a constant pointer into the zero page
  (`P[i * 2]` with P = $F0) whose address was not stored.
- Size and speed of all cases and programs: -4.1 % bytes and -1.9 % cycles, with `-O1` -2.8 % and -1.6 %. 76 of 1262 programs are slower or larger in one of the variants, the
  largest losses are 4.8 % cycles (`loops:index-of-a-loop-minus-more-than-the-address-of-the-array`, code 12 % shorter) and 2 to 3 % in five programs of `loopmix.py`
  (branches that cross a page). `arrays:high-byte-of-an-index-changed-behind-an-access` loses 3 bytes: with -O1 the sum of two known bytes was free, `INC` is not.
  Ordinary programs gain less: the examples are 0.7 % shorter without `-O1` and the same with it, the benchmark is the same.

## Warning for a modifier at the beginning of a line (2026-12-28)

- `byte ^pa[4]` and in the next line `#ZP word zw[10]` put `pa` into the zero page, not `zw`, without a message. Decided by the user: a warning, for all modifiers
  (`Parser._parse_modifiers()` reads them all). It names the line of the declaration that the modifier belongs to; a line gives it once. Also in front of the
  error for a modifier that does not fit there (`proc main()` / `#ZP byte x`).
- New rule MODIF-8, four cases, reference, ERROR_MESSAGES. None of the 462 ZAP sources of the user's projects gets the warning.
- docs/PROGRESS.md described the deleted test suite; `make.bat tests` runs `check_model.py`, too.

## Findings of the second certification: `high()` of a byte as an operand, addresses at the ends of the memory (2026-12-27)

- Four regressions of part 12. Conditions had been removed because no test noticed it: `b < high(c)` became `LDX` without an operand (rejected by ca65), and
  `long l = high(b) - high(c)` stored what A held. `high()` of a byte is 0 in every byte without being a constant that is folded. `wide and …` in
  `_emit_direct_compare()` / `_emit_narrow_compare()` and `k and …` in `_emit_alu_bytes()` are back, with cases that notice their absence.
  `pl^ ^= 65536` with a `long ^` changed byte 3 instead of byte 2 (`_walk()` moves the index from where it is), and `la[1] = highw(la[1]) << 0` was 0
  (`_may_overlap()`: the target and the source can both be a part of a value).
- Five thousand random programs had not found the second one: `check_reference.py --profile parts` (many short statements with `low()` … `highw()` of all widths as operands)
  finds both in 40 programs, found the other two in 1500, and is a part of `make certify`; `cmpcombo.py` compares every kind of operand with `high(byte)`, too.
- `high(v)` of a volatile byte reads it in every expression (VOL-2 says it now); as an operand, or alone, the read was left out.
- An address in front of the beginning or behind the end of the memory. `CodeGen.can_link()` is the only place that says whether label+off can be written; else the
  program computes the address. That was wrong for `a[i - 240]` with an array in zero page, a correct program that ld65 rejected. For variables at fixed addresses
  `_inside_memory()` (in `emit()`) writes the address modulo 2^16 as a number; in constant data it is `$FFFF&(label-200)`. The same behind the end:
  `(@a + 200)^` with a in zero page was above $FF; an offset inside of the variable or a little in front of it is one for the linker, no other.
- `p -= q` with two pointers is an error (ASSIGN-4, as in C); `check_damage.py` knows the names of variables in the copies of routines.
- `Symbol.always_outside` (#BSS, arrays and structs without #ZP) is the one rule for what never gets a place in zero page: storage.py gives out the places with it, and
  the loops, which are planned before that, need no hidden pointer for `a[w - 120]` of such an array.
- `measure.py faults` names entries of `harmless.lst` that have no fault any more (status 1), and those whose fault a test notices.
- `measure.py faults --again FILE` tries every fault again, first with the test that noticed it before. It took over the result while the function of the fault was
  the same, also when that test had changed: the third certification found `_MAX_INDEX_STEPS` 3 → 4, whose only case had lost its steps in the index register
  (now `arrays.zap:element-and-variable-plus-four-as-an-index`). Percentages are rounded down: 100 % only when nothing is missing.
- The whole measurement with it: six more of 11922 faults were noticed by nobody. Behind them: `poke(w1 + w2 + i, x)` / `peek(i + w)` with the counter i of the
  loop had no hidden pointer since part 12 (`LoopCodegen._summands()`: a WORD variable that `analyse_address()` calls the pointer can be the counter, too);
  `long l = high(b) << 2` went through MATH0 without need (`_emit_wide_shift_assign()`); a check of the command line took exponential time for a code that does
  not match (`check_cli.layout()`); the others got cases (`which locals pointers can reach` for a routine that is not the last one, one byte of `__MATH_STACK`).

## Findings of the fourth certification: distances in lists, ports of an ordinary struct (2026-12-27)

- The distance of two addresses in a BYTE of a list of a variable (`byte b[2] = {@x - @y, 1}`, `s = {@x - @y, 3}`, `{@wa[300] - @wa[0], 1}`) was rejected; it takes the
  low byte, as in an assignment. A regression of part 12: one function made the bytes of constant data and of the lists of variables, with the checks for
  constants. They are in `CodeGen._check_constant()` now, which only `check_constants()` calls; `_constant_bytes()` makes bytes and nothing else.
- Constant data can contain the distance of two variables (ADDR-6, the reference says it now); in a `byte` it needs `low()`.
- `port Dev D @addr` with an ordinary struct makes all fields ports. The compiler did that already; the reference says it now, the interpreter accepts it.
- `check_damage.py` found both. One run damages every case 8 times; with 150 damages of every case (218754 programs) it found two more, both in the head of `for`.
- So every kind of value was put into every place: `tests/check_statements.py` (new, 110898 programs with one statement each, a check of `make certify`) compares verdict and
  values with the interpreter. What it found, and where it is repaired:
  - internal errors, regressions of part 12: `for p = a to b step l` with a pointer and a `long` step (now "Offset of a pointer must be BYTE or WORD", also for a
    constant above 16 bits); `peek(@routine)`, `poke(@routine, x)` (`_take_apart()`; the address is used directly now, not through a pointer);
  - `b = p == K` with `const word K = 5` (`sizeof()`, an enum member of a word) was rejected, only `if p == K` worked: the code generator checked the rule again behind
    the folding, where K is the number 5. `ExprTypeChecker(checked=True)` gives types and does not check comparisons;
  - `l = @wa[3] - @wa - 4` in a `long`: a sum with a distance known to the linker or the compiler was computed in 16 bits. `_static_operand()` gives
    four bytes for a sum of words (EXPR-3), a distance in it is cut to 16 bits; `(@x - @y) - (@z - @y)` had no parentheses in the code for the linker;
  - accepted without a message: an element of an array of pointers or a pointer field as the `step`, or as the bound of a number, a string as the bound. The
    head of `for` and the comparisons have one check now (`sema_shared.check_comparison()`);
  - in the interpreter: `b += @main`, `poke(-b, x)`, a comparison of a pointer with a constant 0 that is not the literal `0`.
- The fifth `make certify` (the whole one, 117 minutes) passed all 62 checks; the six conditions of chapter 2 of TEST_PLAN.md hold.

## Form of the documents: markdownlint (2026-12-27)

- 2329 findings in 25 `*.md` files, none is left; `.markdownlint.jsonc` has the rules for this repository with the reasons (tabs in assembly, long lines, equal
  headings in the changelog, `ZAP!` at the end of a heading). The VS Code extension uses the file.
- Shown wrongly before: the paragraph about `exehdr.s` in GETTING_STARTED was a heading (a line `---` right below it); all items of a section of ToDo.md were one
  paragraph (they are `- [ ]` lists now), so an open code span changed the text behind it; `*`, `_` and `<mem>` outside of code.
- `make pdf` (`make_pdf.js`) writes the PDF files of `docs/*.md` that are older than their source, with the code of the VS Code extension Markdown PDF outside of the
  editor: the same look as by hand. Links to other documents lead to the website or the repository; they were `file:///home/…`. The tags `{% raw %}` are left out.
- The rest is form: blank lines around lists, code blocks and headings, languages of code blocks, separator lines and columns of tables. The text that a reader sees
  was compared before and after.

## Constants that depend on the width: one value in every place (2026-12-27)

- `make certify` found one statement among 1000 random programs where the compiler and the interpreter disagree (`(l2 >> 1) ^ 'A' << ((0 - 300) >> 3)`). A generator
  of constant expressions with negative numbers in 26 kinds of places (`check_reference.py --random N --profile constants`, `zapref/programs.py: constant_program()`)
  then found a difference in one of 40 programs, now none in 140000; it is a part of `make certify` (20000 programs, about a minute).
- The reason: `/ % >>` of a negative number work with its bits in the width of the whole expression (CONST-13), but const declarations, lists and labels computed
  each operator in the width of the place or of its operands. The value of such a constant is a `Pending` now (`constfold.py`), computed by `value_in()`
  when the width is known; everything that is computed with it wraps as at run time, so it does not matter whether the compiler or the program does it. For a
  whole value an overflow is an error. `ExprType.value` keeps it, `ExprType.constant` is the value that is known without a width.
- `x / 1` → x and `x % 2^n` → `x & (2^n - 1)` are no longer done for a constant x (-5 / 1 is not the negative number -5): two internal errors.
- `sema._constant()` and the labels of `switch` are checked by the type check, too: `case 300 >> -7`, `byte a[loww(7)]` were accepted.
- Enum: 0 follows -1, as in C. Offsets of addresses are 16 bits: `(@a[3] + ~2)^` is `a[0]`; an address far behind its object is computed by the program.
- The two new cases for `__MATH_STACK` look at its size in the code instead of the address of the variable behind it (`check_invariance.py` moves the variables).

## Planted faults, condition 4, part 12 of 12: the faults that were left (2026-12-26, 2026-12-27)

- **Condition 4 of chapter 2 of TEST_PLAN.md holds**: of all 12144 faults that `measure.py faults` can plant into the compiler, 11953 are noticed by the
  cases, the programs of `tests/programs` or the 2000 programs of asmfuzz.py; 191 change nothing that matters (`tests/measure/harmless.lst`, each with its reason).
- Size and cycles of the 930 cases and programs that part 8 had, too: default -11.7 % / -6.3 %, 6502 -13.8 % / -6.7 %, O1 -6.8 % / -6.0 %, 6502-O1 -6.8 % / -6.1 %.
- The small files measured again after the parts 9 to 12: 3001 of 3175 noticed; every other one got a case, went away with a simpler code or is in
  `tests/measure/harmless.lst` with its reason.
- Bugs found by the new cases: `(P + Color.GREEN)^ = x` with a constant pointer P ended with "Undefined variable 'COLOR'" (`constants._subst()` returns
  the pointer with the values of all its other parts); a second `.module` in a file was accepted; `const byte K = K + 1` in a routine took the
  global K; a source, an output or an included file that cannot be opened was reported like a mistake of the compiler (`errors.print_exception()`: one place
  for all exceptions). Interpreter: a private name behind a public one of another file, a function named `constructor`, the name of an array field of a port.
- An element of a port struct is reached with an index register like any other element (it was computed with a pointer, also in loops). What
  is special about a port is a rule now (PORT-9): it is read once and written once, never by `INC` or `ASL`.
- Simpler: `Symbol.place` (the label of the memory, also a shared one) instead of three copies; `is_volatile` alone where a port or a fixed address was asked
  for as well (both are always volatile); no `initializer_exprs()` (the walkers know lists); `else_body` is always a list; interrupts.py works on code
  without the asm blocks; storage.py counts once whether everything found room.
- Loops that write through a pointer (`p[w] = 1` with a WORD index, `s.q[w] = 1`, `t.words[i] = 500`) have a hidden pointer now, as those that read: 12 cycles
  for a byte instead of about 40. Behind the checks `p[i]` becomes `(p + i)^` (`_elements_behind_pointers()`): the name at the beginning of a target
  is the variable that is written, and the generator has only one way for data behind pointers. `transform_tree()` keeps a node that is there twice one node.
- A `switch` gets a jump table only when it is not longer than the chain with its ranges: 60 values of one body are one test of 7 bytes, not 120 bytes.
- Size and speed of the programs of tests/programs, which nobody had looked at since part 10 (61 were worse than recorded, the sums better):
  `make tests` compares them now (`check_reference.py programs`), not only the cases. Found with it and corrected: a LONG value was moved to
  MATH_STACK and back although the other operand does not use MATH0, and a right one from MATH0 to MATH1 only to be added (`_gen_beside_long()`,
  `_gen_long_operands()` returns the bytes of both operands where they are; ADD32 and SUB32 are gone, LSHIFT32 / RSHIFT32 take the count
  from Y); the check of part 10 for a pointer into the middle of the source made every `p^ = q^ + w` go through temporaries (up to 50 % slower
  loops): in C that is undefined, and now here (reference, Pointer Constraints); an element `s[i].a[k]` of a small array had no hidden pointer in
  the inner loop. What is still worse is intended: inline `+ -` of LONG instead of a call (faster, up to 10 % larger), hidden pointers for
  writes in loops with one or two passes, and `loops-39`, where the old code did not see that `pw[i] = x` can change a variable whose address was taken.
- Ports are volatile wherever they are (PSTRUCT-7): with -O1 a register read twice behind an ordinary pointer to a `port struct`, or a field `port byte`
  of an ordinary struct, was read once (`SemType.has_port`, `StructFieldInfo.is_port`).
- parser.py: `Token.matches()`, one function for binary operators; the message "Expected '}}'" had one brace too many; 24 new cases for its messages and limits.
- `table + 1` of an array of pointers moved by the size of the data behind them, not by 2 bytes: a type did not know that it is the address of a
  pointer (`SemType.to_pointer`); found by a case for `peek()` in a loop, compared with the interpreter.
- codegen_loops.py, 100 lines shorter: `ForRange` has the number of passes, the last and the final value (`_enters_once()`, `_sum_width()`, `_serves()`, a second
  table for constant high bytes and the lower limit are gone), `LoopPointer.uses` replaces a table beside the pointers, elements that are more than
  256 bytes apart get a pointer each, `split_index()` works for every BYTE index.
- Arrays at fixed addresses around the end of zero page: `emit()` writes `a:` in front of an operand with an index that begins below $0100 when the array
  ends behind it (`CodeGen.crossing_labels`), else ca65 takes the form for zero page, which wraps; `split_index()` moves no label below address 0.
- LONG sums with a computed operand (`l += b[w]`, `l = f() + m`) go directly into the variable (`_gen_long_in_place()`); a shorter left operand is only
  as wide as it is; the count of a shift that is the sum of two BYTE values is computed in 16 bits.
- -O1: `MATH0` … counted as needed at every `RTS`, so stores into them stayed at the end of procedures. Now it is computed from the calls
  (`asm_flow.Return`), a LONG result for ASM blocks stays; asmfuzz.py has such a temporary in every eighth program and four fixed shapes.
  An access to a volatile variable does not keep the temporaries either: no interrupt handler wants to have them.
- `a & b` is computed only in the bytes of the shorter operand (`_operand_width()`): `w & b` in 8 bits, `w & (v << n)` in 16 instead of 32.
- Two regressions of the same day, found by random programs: an enum in an argument inside of an index was taken for a variable
  (`ast_walker.variables_in()`), the hidden offset of a loop had no place when the zero page was full (`Symbol.has_place`).
- `peek()` / `poke()`: one analysis of their address (`analyse_address()`) for the plan of a loop and for the code: `poke(w, 1)` and `peek(w + b)` in a loop
  had a hidden pointer that was moved and never used, `peek(arr + w)` computed the whole address in every pass. `near[i - 1]` of an array in zero page
  (also every small array of pointers) needs no computation of `i - 1` (`_ZP_DISTANCE`).
- `for b = s to ~200` warned that the loop never ends: the check of the bounds computed `~` in 32 bits, not in the width of the variable.
- codegen_loops.py: 30 new cases for the faults that nobody noticed, among them `a[i - k]`, `@a[i]` beside `a[i]`, `i = i + s + t`, a BYTE counter with a WORD
  bound, the limits of `i * 2` in the index register; 28 harmless entries (weights of the estimate, places that do not exist).
- codegen_expr.py, part 1 (`_emit_*`, 1176 faults, 127 of them unnoticed): volatile variables are shifted in their place only by one bit
  (`_emit_wide_shift_assign()`: `v <<= 8` read only some bytes, `v <<= 2` wrote twice); arguments wait on the CPU stack only when a later one can run
  the routine again or change them (`_emit_call_args()`); X and Y are filled first also beside a WORD in A/X; one test for equal high bytes in
  `_emit_direct_compare()`, no second conversion of constants in `_emit_wide_compare_ops()`; `_emit_wide_store()` was not used any more; a copy of 129 bytes
  counts down, too. `peeked_labels`: what PEEK / POKE reach by the name of a variable stays with -O1.
- codegen_expr.py, part 2 (`_gen_*`, 1597 faults, 157 unnoticed): -O1 read an element of a volatile array with more than 256 bytes once for
  `a = va[i]` / `b = va[i]`: only accesses behind volatile pointers were marked. Now every volatile object is (`_is_volatile_object()`), so such
  arrays can have hidden pointers in loops and their index in Y, too. `x / 8` and `x % 8` become `x >> 3` and `x & 7` in one place (constfold.py), which
  makes the operands of a remainder narrower; `_gen_mul_const()` is only for products. `_multiply_steps()` has no
  cycles as parameters any more: for every constant up to 65535 they gave the same steps. `p += b` with a pointer to bytes is computed in its place.
- probes.py finds the programs concerned also for the code generator: it looks at the largest part of an expression around a fault that has no side effect.
- codegen_expr.py, part 3 (everything else): the read of a port behind an ordinary pointer was left out when the next statement overwrites the variable
  (`_expr_reads_port()`, every variant); `poke(loww(base + k), 7)` in a loop ended with a KeyError; `t[one << (i + 156)]` computed the count of the shift
  in 8 bits (`_low_byte_exact()`). About 50 conditions that can never decide are gone (`_may_overlap()`, `_store_extended()`, `_wide_operand_bytes()`, `_index_cache_key()`,
  `_gen_location_at()` …). Two equal computed indices share a register (`ws[b + d] = ws[b + d] | 7`), a volatile argument is loaded at the end like
  the others. 45 new cases (addresses in constant data, structs that wait on the stack, indices with overflow, sums with the address of a routine, overlapping fields …).
- probes.py: a fault in a default value of a parameter or in a constant of a class concerns only the programs that use it.
  While the value for one fault is computed, functions that call themselves compute with this fault and compare nothing (all faults on every level took
  hours). A job at its time limit ends the processes that it has started.
- codegen_expr.py, what was left (150 faults): 41 more cases (index registers behind blocks and branches, sums at the limits of a page, `peek()` with computed
  parts, structs that wait, runtime routines that only an initializer of a global variable needs …), 63 harmless entries with their reasons. Simpler:
  `analyse_address()` has one answer for the plan of a loop and for the code (a WORD variable is always the pointer: `peek(w + x)` with a computed x is
  shorter), `_index_reg_holds()` keeps the position and the line of the load, `_width()`, `_store_slots()`, `_may_overlap()`, `_value_needs()` without
  conditions that nothing reaches.
- An assignment to a volatile target has no mark for the optimiser any more: `res[0] = p^` kept the read behind an ordinary pointer although -O1 knows
  the value (up to 80 bytes in programs of `tests/programs`), and a store through a pointer is never left out, with or without a mark.
- The other files measured once more: 5089 of 5244 noticed, 114 harmless, 41 open. They got 12 cases (division by a negative constant, a local struct whose
  array field was assigned as an address keeps its place, `#PORT` behind a field, constant data with names of array fields …) or 9 entries as harmless. Simpler:
  the type check of an array name needs no `reading=False`, `crossing_labels` has one condition less, one test for a power of two in constfold.py.
- The optimiser measured again (2706 of 2726 noticed), and what was left led to two mistakes of `-O1` with ASM blocks: a `jsr` to a name that is no label of
  the program (`.proc`, `.scope`, an equate, `:+`) counted as the operating system (now only a number does, `Resolver.is_number()`; `.proc name` is a label);
  a label in the middle of a procedure was no entry (`Flow.returns()`). Simpler: `results` (label → bytes of the result) instead of two sets of names,
  the returns are computed once for registers and memory, every shared place that a routine uses is dead behind it (3 cases shorter).
- `(@w[1])^ = x` and `(w + 1)^ = x` with variables at fixed addresses that overlap partly overwrote a byte before it was read: `_storage()` takes the address
  from the label now (`CodeGen.fixed_labels`, which also replaces `crossing_labels`), not from the name at the beginning of the target.
  The interpreter calls an assignment undefined when its target and a value that it reads overlap partly and a pointer that is no constant leads to one of them (PTR-2).
- The last 33 of codegen_expr.py: one rule for volatile data (`_is_volatile_object()` works on the place that `_analyse_location()` finds; the walk over
  sums and addresses is gone), `emit()` asks `fixed_labels` for the zero page, `_marked()` knows only its own block; cases for fields of a union in a
  loop (every field can have a hidden pointer of its own with the same offset in Y, so `_may_overlap()` has to compare pointers, too), an index register
  that is still valid beside a waiting LONG value, `!` and a comparison as an index, volatile data at a computed address, a handler with a small zero page.
- The last three, all of the optimiser: a label of an ASM block that other blocks call (two cases); `_store_bytes_early()` also for a volatile target:
  only accesses to ordinary variables are between its two stores.
- `for j = 511 to n + 0` ended with an AttributeError (a regression of this part, found by loopfuzz.py): `loop_operand()` gives the simplified bound,
  `needs_variable()` asks it.
- asmfuzz.py: fixed shapes for jumps.py; `measure.py faults --again FILE` leaves out what was noticed before (or is listed as harmless) in functions that are the same, and adds the earlier results to the new ones.

## Planted faults, condition 4 (2026-12-23)

- The known faults of the three samples and the 17 small files measured whole (1456 of 1777 noticed, 82 %). Simplifications
  that remove code without an effect: the temporaries of the runtime routines were added to `used_temps` after they had been
  placed (`_gen_math_routines`, `_gen_copy_bytes16_routine`); `hasattr` / `getattr` of a SemType that always has the attribute
  (`_target_is_byte()` for `_gen_identifier` and `_byte_load_needs_x`); `_small_struct_field_access` (the `is_deref` test, an
  impossible width, one return for constant and variable indices); `_wide_operand_bytes`, `port_access_allowed`, regopt STZ,
  asm_model offsets, the read check of a variable; the parser computes the text of a line once (`_source()`).
- `FieldAccess.is_deref` is gone: the parser set it for `(p)^.f` and the target `p^.f`, not for `p^.f` in an expression, and the
  object of every `^.` is a `DerefExpr`; its readers do the same without it (compound_assign had a dead branch for it).
- Bugs: the direction of a port field (`#RD` / `#WR`) was checked only for `u.f` (and the read of `(p)^.f`): reads and writes
  through elements, nested structs, pointers and function results are errors now (PSTRUCT-1, PSTRUCT-6); `w.u.mode = 1` was
  rejected when the outer struct had a read-only field `mode` (`check_port_write` looked for the field in the struct of the root
  variable): one walk of the place, `port_place_allowed()`, for reads and writes. An index and a pointer in a target are read:
  `a[WP] = 1` with a write-only port WP is an error (PORT-5). `(q)^.zz` reported an unknown field at the beginning of the
  statement (the FieldAccess of the parser had no file name). The interpreter checks the directions the same way, the messages
  are at the field. Reference, KNOWN_LIMITATIONS (the old text said the opposite of what happened), RULES, CHANGELOG.
- New cases: array field of an element of a small struct array, struct fields of elements copied in a loop (the hidden pointer
  stays, noticed by size and cycles), a struct declaration behind a statement, a local of a caller kept during a call from an
  `asm` block, a write-only port field of elements, 11 cases of the port directions.

## Planted faults, condition 4, part 12 of 12: files, parser and semantic analysis rewritten (2026-12-25)

- tokenizer.py, preprocessor.py, module_system.py, parser.py: 1557 lines of the parser became 755 (one `RoutineDecl`, one function for structs,
  unions and port structs, one for the modifiers, one for the levels of the operators, one for the postfixes in expressions and targets);
  a table of regular expressions for the tokens; every file is read and preprocessed once.
- sema*.py, symbols.py, constants.py (new; constsubst.py is gone): 3140 → 2360 lines. One `SymbolTable` knows the structs, enums and routines of a
  program and is the only argument of the analyses; declarations are functions; `_BodyChecker` has one method for every statement;
  `sema_shared._origin()` follows a place to its variable or pointer, for ports and for constants; one check of calls for expressions and
  statements. constfold.py computes the operators with a table.
- Bugs of ports: a pointer variable to a `port struct … #RD` could not be assigned, `@` of a write-only port was a read; a read-only port as the
  variable of a `for` loop, reading an element of an array field with `#WR` and a local instance of a port struct were accepted;
  `#RD` / `#WR` behind the name of a struct had no effect behind a pointer and in a nested struct (17 cases in `ports.zap`).
- Bugs of the parser and of the files: `foo` / `(p)^ = 1` in two lines was a call; `.module` inside of a routine was accepted; an error of the
  preprocessor in an included file named the main file; blanks of Unicode were accepted. Better messages for a missing `end` and unknown types.
- A sum of 250 terms needed more than 100 s, now 0.3 s.
- dce.py computes the conditions with named constants (a routine called only in `if DEBUG` is left out), the generator has no second copy for
  constant conditions; a type error that only the generator finds is an error of the compiler (AssertionError); errors.py: one way to
  print an error, every error has a place.
- `low(s)` / `loww(b)` with a wrong argument are reported at the argument; the interpreter rejects `l += p` (PTR-5), found by check_damage.py.
- The nodes ExprInit and StringInit are gone: an initializer is an expression or a list. With it `byte ^p = "hello"` works (it was an error,
  though `p = "hello"` and lists of texts work) and errors in constant expressions are reported at their own place.
- `static byte s = q` read a parameter or a local variable at the start of the program (STATIC-7: an error now); names of copies and of private
  names of modules avoid every name that the program uses (`module_names.new_name()`).
- Found by check_damage.py, too: `"0123456789ABCDEF"[n]` was rejected (now `LDY n / LDA text,Y`); numbers with more than 4300 digits crashed the
  compiler, a constant expression has a limit of 1024 bits now.
- `subst_const()` puts constants also into indices, dereferenced addresses and fields: no name of a constant or of an enum is left
  in a folded expression (the code generator hid the error of such a name with an `except`).
- Constant data and constant arguments are computed in the width of their place: `const byte t[1] = {-5 >> 1}` was rejected, and so was `~$FFFFFFFF`
  (0 in 32 bits) in constant data, as an argument, a condition or a bound. `p[-1]` with a pointer variable is accepted, as `(p - 1)^`.
- jumps.py follows the jumps behind a label only once: a program with 2500 nested `if` needs 2 s instead of 58 s.
- The generated code is the same as before (194 programs compared, size and speed of all cases unchanged).
- check_messages.py uses the collection of `tests/measure/messages.py`: six messages of the command line had no test (`check_cli.py`).

## Planted faults, condition 4, part 11 of 12: one way to compute a value (2026-12-25)

- `gen_value(expr, width)` replaces nine functions and four flags of the generator (`assign_target_type`, `force_word_result`, `suppress_byte_return_x`,
  `_promoted_operands`) that said from outside in how many bytes something has to be computed: the width is an argument now, and
  `_computed_width()` is the only place with the rule. `_gen_operands()` decides for all operators which operand stays in memory.
  codegen_expr.py has 4030 lines (8790 before part 9).
- One function for addresses (`_gen_address()`), also for `p + n` (`p^.arr + 1` added two constants one after the other) and for the hidden
  pointers of loops, which changed the text of finished code before.
- Bugs: a `volatile` WORD or LONG was not read completely when only its low bytes are wanted, and a comparison of a volatile WORD
  stopped behind the first byte that decides (VOL-1; `ports.zap:every-byte-of-a-volatile-value-is-read`); `f(10).arr[i]` ended with an
  AssertionError (only in part 10; `structs.zap:element-of-an-array-field-of-a-result`).
- `+ - & | ^` of LONG values are computed inline when the right operand is addressable (no copy to MATH1, no `JSR ADD32`): about 40
  cycles less for each; a value of one or two bytes changes the higher bytes only after a carry.
- memory/MEMORY.md without the notes about code that no longer exists.

## Planted faults, condition 4, parts 9 and 10 of 12: codegen_expr.py taken apart (2026-12-25)

- codegen_expr.py has 4730 lines instead of 8790, the compiler 5000 lines less. Size and speed of all programs: 0.1 to 0.2 % shorter and
  0.4 to 0.5 % faster in all four variants.
- Part 9, what is no code generation got a place of its own: `jumps.py` (jumps, branches, unreachable code, labels; it was written four
  times, `jump_threading.py` and `label_cleanup.py` are gone; asmfuzz.py judges it behind regopt), `storage.py` (zero page or BSS; the
  sums were computed three times), `runtime.py` (texts of the runtime routines with their temporaries read from the text). One
  generator `ast_walker.nodes()` instead of about fifteen functions with their own recursion. A procedure and a function are one
  `AnalyzedRoutine` for every analysis and for the code generator. Text of the user never goes through `emit()`'s replacements.
- Part 10, one way for every store: `_analyse_location()` / `_gen_location()` for every address, `_gen_memory_store()` → `_store_at()` for every
  store, `_emit_block_copy()` for every copy, `_emit_init_slots()` for every list.
- Bugs: `-O1` made a tail call of a routine that takes its return address (`asm.zap:tail-call-of-a-routine-that-removes-its-return-address`);
  `#ZP` / `#BSS` had no effect for local variables; a `for` loop read its bound again when a local variable hides it
  (`::N` in a default value); the text of a string changed when it looks like assembler; a list of texts was rejected as a constant; the
  data of unused constants stayed in the program when other unused constants mention them; a store into a union whose place
  overlaps with the source of the value (also variables at overlapping fixed addresses); the comment
  in front of an `elseif` showed the wrong line.
- The checks of the two parts found two mistakes of the tools: the reference interpreter did not take the distance of two constant pointers for
  a constant (`pointers.zap:distance-of-constant-pointers-is-a-constant`), and asmfuzz.py wrote programs that read behind the variable a
  pointer points to.
- Deleted: `generated_tests/opt_audit/bench.py`, `bench_cmp.py`, `report_metrics.py`, `rule_ablation.py` (they measured the older tests).

## Planted faults, condition 4, part 8 of 12: asm_flow, asm_model (2026-12-25)

- Measured whole three times: 1522 of 1630 faults noticed; after the simplifications, together with regopt, 2746 of 2771; the last 25 were
  tried again one by one with 20 more fixed programs and four conditions less: all noticed. 2 harmless ones.
- Bugs of `-O1`, all of them wrong code: (1) in one pass a loop let a register in front of it, relying on its value at one entry, though
  the loop before it had just taken the register for its test. (2) An asm block "sets for sure" what stands in front of its first
  label, also behind a branch that skips it. (3) A loop kept its counter in X across an asm block with `jsr _P`, then the loop in `_P` took X,
  too: the calls of the blocks are callers now, and a procedure that asm code jumps to needs all registers
  (`asm.zap:procedure-with-a-loop-…`, BLOCK-7). (4) Operands with more than one number (`inc table+2-1`, `x = v+1-1`) were
  no change of the variable (`asm.zap:block-changes-an-element-written-as-a-sum`). (5) A routine that takes its return address
  (`pla / pla / rts`, `tsx … txs`) or makes flags of a register (`pha / plp`) got wrong registers.
- Rewritten: asm_model has one table for what the instructions read and set (`_USE_DEF`), checked against the simulator by
  `tests/check_model.py` (481 instructions of both processors, 0 differences; part of `make cases`); `Resolver.resolve()` for sums and
  equates; `Ins.anywhere` for an operand that can be any variable. asm_flow: `Routines` walks also odd routines to their end; one web
  of a register is changed once in a pass (`_take`), the loops in front of which a register is loaded exclude each other (`_moved`);
  conditions that follow from others are gone (both files: 250 lines less).
- `Flow` knows where a jump table leads (`Code.tables`): before, `JMP (table,X)` counted as the end of an interrupt handler, so nothing was
  assumed about any variable of the routine, and its caller took it for unknown code. Loops with a large switch: 4 to 10 % faster.
- asmfuzz.py: a new emulator (asm blocks in the fixed programs, equates, sums, instructions written as data, tables, `JMP (…)`, a real stack with
  TSX / TXS, RTI, BRK, interrupts, code outside of the program); 95 more fixed programs, each with 16 contents of the memory. It
  executes the same as the old one for all older programs.
- `measure.py faults` counted faults as noticed that no test notices: the files of the case before were still in the folder, so
  `.include` found the wrong one. Every program gets an empty folder now.
- The random programs of the checks (seed 198509) found `switch ($FFFFFFFF << 1)`: a constant selector has at most 32 bits now, too
  (EXPR-8, `expressions.zap:constant-selector-above-32-bits`).

## Planted faults, condition 4, part 7 of 12: regopt (2026-12-24, 2026-12-25)

- Measured whole four times: 1249 of 1487 noticed, then 1225 of 1315, 1171 of 1176 and in the end **1174 of 1174** (2 harmless ones).
- Size and speed of all programs: `-O1` 3331 bytes and 14000 cycles less, `-6502 -O1` 1741 bytes and 1400 cycles less. 50 programs have
  a few more cycles only because a loop now crosses a page (they execute no instruction more), one executes one instruction more,
  two of asmfuzz.py one and six more.
- Simplified (a condition that follows from another one, the same thing done twice): one branch of `store()` for every access through a
  pointer; `Ins.value` instead of `imm_value(operand)` at every place; `Resolver.annotate()` marks volatile accesses,
  `split_instruction()` reads a line (both were written twice); `_known_result` with one end; `stores_only(code, start)` and
  `STORE_RUN` for regopt and asm_flow; `_constant_in_free_register` looks once whether X or Y is free (nothing up to the last store
  writes it); one rule for the store, change or read whose result nobody needs; one rule for the store of a zero, also into a volatile
  variable (`STZ`, as the code generator writes it); known operands through a pointer become numbers, too; an AND or ORA behind
  an unknown carry is folded; `STX` of a result may go to any place, not only to the byte behind `STA`.
- Bugs: (1) a loop counter kept in X or Y: `TYA` came behind `DEY` when the step follows a label at once. (2) `-6502 -O1` in decimal
  mode: the flags of the sum were taken for those of the result, so `if b == 0` behind `b = b + c` went the wrong way
  (`asm.zap:sum-in-decimal-mode-compared-with-zero`, BLOCK-8; KNOWN_LIMITATIONS says what works in decimal mode).
- asmfuzz.py: the forms that the compiler writes rarely (`rare()`), the shapes that the rules look for (`pattern()`), instructions
  with a mode that the processor does not have are an error, `@` labels of asm blocks have a scope; short fixed programs (`SHAPES`)
  for the conditions that random programs hardly ever meet; limits of time and memory for every program. The programs in the measuring
  tools have a size and executed instructions (`tests/metrics-asmfuzz.lst`), so a rule that is lost is noticed.
- `measure.py faults` of the optimiser: one pass over all programs finds those in which a changed expression has another value
  (`tests/measure/probes.py`), only they are tried with the fault: 14 minutes for the 1176 faults of regopt.py instead of hours. Checked: all programs compile to the code of the reference with
  the probes, and 150 faults that tests had noticed before are all among the concerned ones.
- Decided as in C: a variable that an interrupt handler shares with the program has to be `volatile` (the reference says so). regopt
  is more careful than that and keeps the stores into such a variable; this is no promise of the language, so it has no case, and
  its faults are in harmless.lst.

## Postfixes behind `(e)^` (2026-12-24)

- Bug (random program 394 of `check_reference.py`): the parser stopped behind `(e)^` and `(e)^.f`, in expressions and in
  targets. `(sp)^.a[1]`, `(sp)^.p^ + 1`, `(sp)^.p^ = 9` were errors, `x = (sp)^.p^` took the `^` at the end of the line as an
  exclusive or with the next statement, and `(pw - 1)^ ^ -1` was an exclusive or (EXPR-21: a dereference, as behind a name).
  Behind `(e)^`, and behind `(s)` a field, the postfixes go on as behind a name (PTR-7, STRUCT-8, as the grammar and the
  interpreter have it); the reference said "only `.field`". 4 cases.

## A constant checked in the width of the expression (2026-12-23)

- Bug (random program 193 of `check_reference.py`): `check_stored_value()` evaluated a constant for its place in the width of
  the place, the code computes it in the wider of the place and the value: `b = Place.FAR / ((-5 >> 7) | 1)` with a word
  member FAR = -2 was rejected, the value is 128 (CONST-13). A struct value is reported before the constant is tried.

## Planted faults, condition 4, part 6 of 12: compiler_pipeline (2026-12-23)

- compiler_pipeline measured whole: 693 of 960 noticed before; after the simplifications 503 faults are left in the file.
- Bugs: the text of users was changed: `#0` became `#$00` in asm blocks (also inside strings: `.byte "a#0"`), the body of an
  `#asm` routine went through the folding of offsets (`LDA #>$1234+1` became `#>($1234+1)`, $12 instead of $13), and
  `TMP0`, `MUL16` … were renamed to `__TMP0` … in every block (a label `TMP0:` was defined twice). Blocks, #asm bodies and
  `.incbin` go through `_emit_verbatim()` now, past emit(); the compiler itself never writes `#0`.
- Bug: a `#keep` function was not walked by `prune_unused`: a function that only it calls was removed, ca65 failed (MODIF-2).
  One set of reachable routines instead of two copies of the walk; no walk of addresses and sizes (constants only).
- Bug: `v = v`, `P = P`, `w = w` of volatile memory, a port and a fixed address compiled to nothing (VOL-1).
- Bug: the zero-page priority did not count the step of a FOR loop (PROG-2 states the order now); an unused local constant
  list with a variable was reported only by a check that no case ran.
- Volatile memory and ports are known before any code is generated (`volatile_labels`, `port_labels` set by
  `compile_program`): `fixed_address_labels` is gone, the tests of `port_labels` in the code generator and the loop planner
  saw an empty set before. Return buffers are `__RETBUF_F` as documented (were `___RETBUF_F`); functions have the source line
  of their head like procedures (`_emit_routine_head()`).
- Slot sharing: one loop for procedures and functions, the temporaries of the compiler are a class of their own (no
  `__BSSSLOT` renaming any more), classes are (pointer, array, struct, size), the liveness of a block with one clique per
  statement, `_used_locals()` / `_call_names()` for expressions and initializers, While and Repeat in one branch, the hidden
  variables of FOR loops declared in one place with one type rule (`CodeGen.for_temp_type()`), the code generator takes
  them from there without a fallback.
- Layout of the output: one short `_format_assembly()` with markers for routines and runtime routines; check of the command
  line `layout-of-the-code` compares the blank lines, dividers and source lines of a small program.
- Cases: text of a block not changed, a byte operator in front of a sum, kept function keeps what it calls, routines reached
  through a procedure, function hidden by a local, locals beside calls in conditions (one routine per statement), step in a
  variable, a parameter that is not read, a call in the last argument, a struct argument in front of a call, a loop without
  body beside a parameter, a local only in the else branch, across a switch without default, only in a case, a routine
  called through its address, a variable written in front of `continue`, recursion as the last statement, six small zero
  pages (priority of loops, step, start, condition, a pointer of an asm block, the hidden pointer of a loop), assignments of
  volatile memory to itself, an unused local constant with a variable, a local only in an asm block, an unused local read
  from a volatile variable, circles of constants behind the first one, undefined sizes beside constants of their size,
  routines shared with interrupt handlers (no memory of its own, two handlers), a bound in a hidden variable in a small
  zero page, recursion through two other routines (the transitive calls), a local beside a call of a call.
- Measured again: 467 of 503 noticed after the first round, the changed functions then 128 of 135; the rest is in
  harmless.lst (weights of the zero-page priority, struct pointers as a class of their own, the exported names of a
  module that today's optimiser does not need); 14 entries of code that is gone were removed from harmless.lst.
- Rules: PROG-2 (priority of zero page), IRQ-11 (only routines with memory of their own, also two handlers); the reference
  says when pointers are in zero page.

## Planted faults, condition 4, part 5 of 12: the rest of the small files, asmfuzz programs as a suite (2026-12-23)

- The 17 small files measured again: 1460 of 1593 noticed (92 %, 82 % before), 41 harmless; the rest is resolved now.
- DCE runs before the pruning of routines: a routine that only dead branches call (behind RETURN, `if 0`, `while 0`) is left
  out (PROG-1); before, the code generator removed the branches itself and the routine stayed, so dce.py changed no code.
- module_system: the include stack is gone (a file is registered before its includes are loaded, MOD-10, so its circle check
  never fired) and so are the resets of a fresh object; `Program.debug`, `exports` and `constructors` are plain containers,
  the `getattr(…, None) or …` around them are gone; `if prog and prog.debug` is gone (the parser always makes them).
- sema_routine checks the value of RETURN once (check_stored_value with the position of the statement); the code generator
  asserts what sema reports for LOW/HIGH of a struct; errors.py keeps a column as it is (print_error prints 1 for none),
  preprocessor without defaults and initial values that process() sets; ast_walker walks every value of a struct literal as an
  initializer.
- Cases: a routine called only by dead code, a call of a call of a call that changes a bound, a local initializer with a call in
  a routine with an array field value; checks of the command line: an option without its value, `-o` in front of the source.
- `tests/measure/suites.py`: the first 2000 programs of `generated_tests/flow/asmfuzz.py` are a suite (`asm:SEED`) for the faults of
  the optimiser, judged by running the program unchanged and optimised; asmfuzz.py reads its command line only in main() and
  imports regopt when it optimises (the measuring tools load their own).
- 44 harmless faults with reasons (comments, the RecursionError path, Python exceptions, defensive normalisations).
- CLAUDE.md: rules for the usage limit of Claude and for `step N of M` / `part N of M` in commit messages.

## Planted faults, condition 4, part 4: messages, text passes, one process (2026-12-23)

- Bug: a second compilation in the same process printed no warning that the first had printed (`errors._warned` was never
  emptied): `reset_warnings()` at the beginning of `compile_file`. New check of the command line
  `two-compilations-in-one-process` (`Cli.twice`): a program with an include, a module with a private name, a condition of the
  preprocessor, an asm block and a warning compiled twice in one process prints the same; the tests compile every program in a
  forked process, so such a leak was invisible.
- errors.py: `print_error` without the second normalisation and the fallback print, `shown_names` without the early return;
  jump_threading without the pattern `ORA X ; JMP` (never generated), the look at the next line by a slice; asm_blocks with an
  assert for a block without end (the code generator ends every block); `compile_file` without defaults (only main calls it).
- Cases: a label of the compiler form in an asm block stays (BLOCK-1), an error in the first line keeps its column.

## Planted faults, condition 4, part 3: write_analysis (2026-12-23)

- `is_private`: a static local is private like a global one (only its routine reads it; no call, no RETURN in the loop), the
  branch for ASM blocks is an assert (an ASM block makes the variable touched, so the question never comes); `find_exits` takes
  the place of JMP from a group of the pattern; `all_locals`, `_statements` and `may_write` without defaults that never apply.
- 12 cases: bounds that calls change in a nested statement, in an asm block (also inside an IF), through a pointer to a local
  and to a global, through an address used in assembler (RTS to a pushed address), a variable whose address an asm block takes;
  a loop variable read through a pointer in the loop; a row chosen by an element of a local array changed through its name;
  routines that jump to a routine or a label, or that the program calls only from assembler, are no handlers (IRQ-11 stays
  quiet); a static variable of a loop.
- 10 harmless faults with reasons: the protection of variables that a handler shares without `volatile` (more than the
  language promises, as in C), recursion (locals are not kept over it), a static local only recursion can change.
- check_keys (helper of the scratchpad) runs every process with 1 GiB and a time limit, as the CLAUDE.md rule says.

## Planted faults, condition 4, part 2: ast_walker and compound_assign (2026-12-23)

- Bug: an unused local lost its initializer with the calls in it (`byte m = g()` compiled to nothing): `prune_unused_locals`
  keeps a local whose initializer calls a routine, PEEK or reads a volatile variable (`_initializer_has_effect()`, as in C; DECL-9).
- ast_walker: `stmts_may_write` is one recursive function (the test of `@name` was redundant: such a name is taken, and the
  callers pass pointers and calls for it; `indirect` was the same as "no root"); `walk_initializer`, `walk_expr`, `walk_stmt`,
  `map_identifiers`, `transform_tree`, `expr_key` without branches that change nothing (tuples, fields without init, classes).
- compound_assign: `_is_pointer_value` is gone (`value_of` gives an address as a place); `&&` and `||` in a target are always
  stored (shorter than evaluating them twice: -17 bytes in a case); redundant tests of constants, structs, ports and fixed addresses.
- Cases that make the analyses visible: calls in the start and step of FOR, in conditions, nested loops, switch and REPEAT of a
  loop body and in a list of a local of a called routine, an asm block that changes the bound (the countdown leaves the wrong
  value in the variable, FOR-10), default values with calls of hidden globals, compound targets that the value changes
  (pointers, elements, parts, pointer elements), volatile indices counted with `;; code`, a plain assignment with a call in the index.
- 15 harmless faults with reasons (comments, names of hidden variables, revisited statements, recursion, interrupt variables).
- Two OOMs ended the desktop session: my helper ran planted faults without a memory limit, 4 × 16 processes, and the scratchpad in
  /tmp held 7 GB. CLAUDE.md has a rule for memory now ("Memory — never run the machine out of memory").

## One form of pointers, check of the documentation (2026-12-22)

- Decision of the user: the old form `^byte p` is removed, and a pointer is written the same way in every place. The parser
  rejects a `^` in front of a type in declarations (global, local, constant), struct fields (they accepted it), parameters and
  results with one message (`_reject_caret_before_type()`); the interpreter the same (`type_name()`, PTR-1). Cases for every
  place and one with the right form in every place; PTR-1, the reference, grammar.ebnf, ERROR_MESSAGES.md, CHANGELOG.
- Messages show a pointer type as `BYTE ^` / `struct 'POINT' ^` (`shown_type()`), the declarations of the documentation, the
  library, the examples, the generated programs (combo.py) and the VS Code extension are written `byte ^p` (671 places; the
  code of the library is the same, the programs written again are the same). The extension knew the old form and showed
  parameters as `byte^ str`: now `byte ^str`, also for results `func byte ^f()`; its AI prompt described pointers as `^byte`.
- Check of the documentation: every block compiles (check_docs.py, 0 failures), the documented messages exist
  (check_messages.py), the 7 errors that are documented in commented lines without their context were compiled in a complete
  program: all are real. check_docs.py counted a comment like "(write is a compile error)" as a remark that its code is wrong:
  only a comment that begins with such a word or contains ERROR, `error:`, ❌ or ✗ counts now (the known false "ACCEPTED" is gone).

## Test base, step 20: `make certify` (2026-12-22)

- `tests/certify.py` (`make certify`, `QUICK=1`, `CHECKS="…"`, `--list`) runs every check one after the other and prints the six
  conditions of chapter 2 of TEST_PLAN.md: rules with their cases, messages with a test, cases confirmed by the interpreter, planted
  faults, random programs (counted per version of the compiler, `tests/measure/out/certify.json`; seeded checks go on where the last
  run stopped), damaged and changed programs; then the documentation, the fuzzers and all matrices with their runs against the
  interpreter. The output of every check goes to `tests/measure/out/certify/`. Quick: 22 checks in 13 minutes.
- The scripts of `generated_tests` end with status 1 when they find a failure (combo, storecombo, mulcombo, mathcheck, ptrcombo,
  switchcombo, memcheck, check_docs, check_messages). check_messages.py finds a documented message also when the sources build it
  from parts and values, or when a case expects it.
- `.github/workflows/certify.yml` runs `make certify` every night (and on request, also quick) and keeps the output.
- Condition 1: cases for PROG-1 (dead code is not in the program), PROG-2 (where the variables are, also with a full zero page),
  PROG-6 (`-6502` uses no instruction of the 65C02) and PROG-7: 340 of 340 rules.
- Condition 2: 0 of 243 messages without a test (49 before). Cases for 17 messages of the parser, the checks and the code generator
  that a program reaches; the measuring tool counts the checks of the command line and messages inside of others ("Error loading
  include 'x': File not found: x"); the 26 messages of states that the checks before them exclude are asserts now (names that begin
  with `_`, a body behind `asm`, `port` with `static`, unknown fields in the code generator …), the dead branch at the end of
  `_gen_assign` is gone. A configuration of the linker that is a folder gives the reason without the text of Python; one that is no
  UTF-8 text is read (ld65 takes it).
- Bug: an error of a struct was reported at the struct that contains it ("Unsupported field type 'BB'"), a struct that contains
  itself got the same message. `_analyze_global_decls` reports the error of a declaration that waits for no other failed one, and
  `_check_circle` sees the types of fields: "'NODE' depends on itself: NODE -> NODE" (STRUCT-3, reference).
- Interpreter: modifiers that are not made for an enum, a struct or a field are errors (MODIF-7); "values wait for the right
  operand" is a limit of the compiler, not of the language (like the math stack).
- First full run (136 minutes, 57 of 59 checks): condition 4 (251 of 297 planted faults noticed) and a failure of the test tools in
  check_damage. The tools looked for the `-I lib` of a case in three ways, check_damage and check_invariance inside the temporary
  folder, so the interpreter did not find lib/string.zap; now `run_cases.include_folders()` resolves it like `case_flags()` for the
  compiler. The case had been left out of check_invariance; there the changes `rename` and `long-names` renamed `memcpy` of the
  library: the names of files included from outside of a case stay (`outside_files()`).

## Test base, step 19: retire the older tests (from 2026-12-22)

- Measured with the reference of all suites: 451 branches and 222 lines of the compiler were reached only by older tests (204 of
  them; 92 are enough for all). The 42 long, systematic older programs without assembler that the interpreter executes (the
  programs of `combo.py --suite` and `suite2.py`, block copies, long loops, shifts …) are fixed programs of `tests/programs` now
  (`older-NNN-name.zap`, judged by the interpreter, kept by make_programs.py): 291 programs, 0 differences. One step limit of the
  interpreter for these programs in all tools (`check_reference.PROGRAM_STEPS`, 200 000).
- The ideas of the shorter older tests become cases, found with a reducer (the lines of an older test that its own branches need):
  register arguments that are computed (378), `#ZP` structs and longs (248), comparisons of byte sums with words (266), every
  volatile access (382, with its code counts), a struct argument with fields of every kind (118), targets of compound assignments
  with calls (366, the part that the language defines), copies and comparisons of structs at computed places (286), pointer results
  (371), indices of every width (361), byte arguments of word parameters (337), constant conditions (314), the last element of a
  page (252), poke with a variable (205), static loop variables and enum values (389), port struct forms (281), copies with asm called
  by a handler (380). With them the cases reach 132 of the 272 branches that were left.
- Part 2: cases for the ideas of all other older tests whose branches no case reached. The 24 fail tests with branches of their own became error cases with their messages (an
  enum with braces, nine values waiting in the math stack, parentheses nested too deeply, a call as an assignment target …). The
  interrupt programs 343, 346, 347 and 359 became cases with values derived by hand (also checked with the interpreter where it
  runs: the main computation of 347); 359 gets its start values (the older tests expected memory with zeros). The pointer moves
  302-305, whose pointers left their arrays, became two defined cases. The cases reach 269 of the 272 branches and all 116 lines.
- The reducer (in the scratchpad of the session) deletes lines of an older test while its branches stay reached; with one branch
  as the target it shows the statement that a case needs.
- Interpreter: `loww()` / `highw()` of an address (in a long it is the low word, the high word is 0) was "depends on an address".
- Planted faults, the same 500 over all files: the older tests noticed 356 (71 %), the cases 391 (79 %). The 3 that only the older
  tests noticed have cases now: a local long array with more than 8 bytes of computed values, `vp[i]` behind a volatile pointer with
  an index that is not 1, `b + high(w)`; each notices its fault (checked in a copy of the compiler).
- Deleted: `tests/pass` (364 tests), `tests/fail` (271), `tests/run_tests.py`, their 366 lines in `tests/metrics.lst`, the suite
  `old` of the measuring tool, the groups `pass` / `fail` of check_reference.py, the writers `combo.py --suite` and `suite2.py`,
  126 loose files of `generated_tests/` (debug_*, test_*, scripts of the older runner), `scripts/`, `test_parc.bat` and two scripts
  of `.tools/` that used the older runner. `make tests` / `make.bat tests` run the cases and the programs of tests/programs.
  `smallzp.py` runs the programs with five starts of the zero page against the interpreter; `check_invariance.py --zpstart` gives
  the cases several starts. CLAUDE.md, tests/README.md and CONTRIBUTING.md describe the new base only (the examples of
  CONTRIBUTING.md had wrong rule numbers).

## Test base, step 18: damaged programs (from 2026-12-22)

- New tool `tests/check_damage.py`: a token of every case is deleted, doubled, exchanged with the next one or replaced by another
  token of the file; the compiler has to give an error with a place or code that ca65 and ld65 accept (default and -6502 -O1), never
  a Python exception or a hang, and the interpreter is asked whether it accepts the program, too. No exception, no hang, no error
  without a place and no code that ca65 rejects were found; the differences with the interpreter:
- Bugs of the compiler: a field behind a pointer field without `^` (`first.next.n`) was accepted and read wrong bytes ("A pointer
  has no fields: write '^' in front of '.'"); `(KA + 1)^ = 0` with the name of a constant array was accepted (CONST-5); a number with
  letters behind it (`0b101word w4 = 1`) was a number and a new declaration ("Invalid character 'w' in number", LEX-8); an array or
  a struct as the variable of a FOR loop, an address as its step and a pointer bound of a byte counter were accepted (FOR-8, FOR-9,
  one `address_comparable()` with the comparisons); `low(x)`, `peek(a)` … as a statement were "Undefined function" (CALL-3: checked
  as an expression, a `peek()` nobody uses still reads); `for i = 0 to i` was "uninitialized" although the start is assigned first
  (FOR-6); as in C a local is known in its own initializer and hides a global there (`byte c = c + 1` silently used the global;
  DECL-13; the message of the frozen fail/034 stays); `#RD` / `#WR` behind the name of an ordinary struct or union were ignored
  (PORT-6). The error of a number with letters behind it is reported where the number is a value, so that `byte 1abc` keeps the
  message of the frozen fail/067.
- Bugs of the interpreter: `^byte p` (the old form of the compiler, for locals only, now in PTR-1) was accepted as a global; an
  enum took a second name in its line as a base type; `w += img` was rejected although it is `w = w + img` (ASSIGN-1); a union
  without fields ended in StopIteration; an element of an array field of a `#WR` port union could be read; `(low(r))` was a call
  statement; a built-in function as a statement ended in a KeyError; `#RD` at an ordinary struct was applied (PORT-6).
- 93 871 damaged programs (`--count 20`, and `--count 40` with the seeds 2 and 3): 0 failures; about 5 % are rejected by both in
  different lines (the order of their checks), an array of 65 520 bytes does not fit into the RAM of the configuration (ARR-12
  allows it; counted apart). make tests, check_reference.py (1655 programs), check_invariance.py (3898 programs) without differences.

## Test base, step 17: changes that must not change the result (from 2026-12-22)

- New tool `tests/check_invariance.py`: every case that runs and expects values is changed in ways that must not change these
  values, and the changed program has to give them in all four variants: `zero-page` (`-ZPSTART 0xE0`), `dead-code` (variables and
  a routine with `#keep` in front), `rename` (every name, also to names of the compiler and the assembler: `for_end_1`, `tmp0`, `a`,
  `lda`; labels in asm blocks follow, their strings stay), `long-names` (100 characters), `main-in-a-procedure`, `include` and
  `module` (everything except main() in an included file or a module), `reverse-order` (the declarations in the reverse order),
  `unconst` and `literals` (constants and numbers in routines become variables). The interpreter checks every change first; a change
  that it rejects or after which it computes other values is not used. 464 cases, 3846 changed programs in 4 variants: 0
  differences after the fixes below (about 90 s).
- Bug: a local named `for_end_1` was the hidden end variable of a FOR loop (both `_MAIN$FOR_END_1`; the loop overwrote the
  variable). The hidden variables of loops are `_FOR_END_n`, `_FOR_STEP_n`, `_FOR_PTR_n`, `_FOR_OFS_n` now (`symbols.for_temp_name()`,
  `FOR_TEMP`): a name of the user cannot start with `_` (PROG-10). Case `lexer:names-of-hidden-variables-of-a-for-loop`.
- Bug: a global named `retbuf_f` was the return buffer of a struct function `f` (`RETBUF_F`, an existing symbol was reused); the
  buffer is `_RETBUF_F` now, as ARCHITECTURE.md describes it (label `__RETBUF_F`). Case `lexer:names-of-return-buffers`.
- The runners linked every program with `cfg/my_atari.cfg` (zero page from $82, 126 bytes) but compiled it without `-cfg`, so the
  compiler used all 256 bytes (documented): 140 globals gave code that ld65 rejects. `run_cases.case_flags()` passes the
  configuration to the compiler when a case has no `-cfg` / `-ZPSTART` (also for `check_reference.py`); no size or speed changed.
  Case `modules:more-variables-than-the-zero-page-holds`.

## Test base, step 16: random programs over the whole language (from 2026-12-22)

- The generator of random programs (`tests/zapref/programs.py`) has profiles: `loops` (FOR / WHILE / REPEAT with byte, word and
  long counters over the new arrays `big[600]` and `far[200]`, offsets and steps, rows, arrays of structs, walking pointers,
  peek / poke with counters, nested loops, break / continue; earlier loopfuzz.py), `switch` (switch statements with up to 20
  labels: ranges for jump tables, sparse labels, labels that fit the selector, byte / word / long selectors from variables,
  elements, expressions and calls, shared bodies, fall-through, default also in the middle, nested switches; earlier
  switchcombo.py) and `flow` (branches and loops nested three deep with calls; earlier fuzz.py). `check_reference.py --random N
  --profile NAME`; the reducer of differing programs stays. A statement that ends with a dereference gets parentheses (`x = (p^)`),
  else the next one on the line would be an exclusive or with it (LEX-14). fuzz.py stays for the `asm` routines, which the
  interpreter does not run.
- 1200 programs (300 of every profile, seeds 1000–1299) in all four variants: 0 differences, 5.5 million bytes of variables
  compared; 11 831 statements that the interpreter rejects were rejected by the compiler as well. With long counters, arrays of
  structs, walking pointers, peek / poke in loops, calls as selectors and default in the middle: 800 more (seeds 5000–5399 of
  `loops` and `switch`), 0 differences.

## Test base, step 15: storage, asm, interrupts (from 2026-12-22)

- 42 cases in three new files: `interrupts.zap` (every IRQ rule: registers kept with values in A, X and Y while the handler
  changes them, the decimal mode switched off on the 6502, own temporaries of the handler during a division of the program,
  copies with their own static variables and asm variables, the warnings and errors of handlers and copies), `ports.zap` (every
  PORT and PSTRUCT rule, volatile parts and pointers: VOL-2, VOL-7) and `asm.zap` (ASM-1 to 5, a segment in a block, BLOCK-2).
  Before: IRQ 1 of 16, PSTRUCT 1 of 6, ASM 2 of 6, PORT 4 of 8 rules had cases.
- Bugs: a field with `#RD` of a port struct could not be read through an instance with `#WR` (the instance was read-checked
  before the field; a field modifier wins, PSTRUCT-3); a port field with `#RD` / `#WR` of an ordinary struct was not checked at all
  (PSTRUCT-6). One `port_access_allowed()` for reads and writes; for a field without a modifier the instance is still reported at
  its name, as the older test fail/136 expects.
- Bug: a call in the initializer of a local of a handler was not seen (`routine_copies._called()` read `decl.init`, a declarator
  has `initializer`; `WriteAnalysis` walked only the body): the handler called the original of a `#copy` routine that the program
  used at the same time, without a warning, and the code it reached was not known to run in the interrupt. The initializers of
  the locals are statements in front of the body for both (`ast_walker.initializer_statements()`, `initializer_exprs()` instead
  of a copy in sema_shared). Planted faults before: `interrupts.py` 113 of 130, `routine_copies.py` 57 of 110, `asm_blocks.py`
  20 of 22, `write_analysis.py` 91 of 137, the port checks 122 of 124.
- 6 cases for the paths of `routine_copies.py` (a chain of copies, a routine whose address the program uses, the second of two
  handlers (IRQ and NMI) gets the copy, a taken name gets a number, a routine that nobody calls belongs to the program, a JSR of an
  `#asm` routine); each one notices its planted fault. `routine_copies.py`: 74 of 106 planted faults noticed (57 before).
- New rule IRQ-17 (documented in ADVANCED_TOPICS only): a routine without `#interrupt` that nobody calls and that ends with `rti` or a
  `jmp` to the system is a handler; 3 cases (a handler in assembler with its own temporaries for what it calls, a JMP to the
  system, unnamed labels and `*` in a handler without a warning), each one notices its planted fault in `write_analysis.py`.

## Test base, step 14: structs, unions, arrays, pointers (from 2026-12-22)

- Bug: a constant pointer moved by bytes (`const word ^SCREEN = $0400` / `SCREEN + 1` was $0401, also `SCREEN + i`, `SCREEN - 2`,
  `const word ^ROW2 = SCREEN + 40`, pointers to structs, `(SCREEN + 1) + 1`; the distance of two constant pointers was not divided).
  `const_literal()` scales by `pointee_of_constant()`, `subst_const()` substitutes such a sum only when it is constant and leaves
  the pointer with its type otherwise.
- Bug: an array field used as a value (`st.a == p`, `p = st.a`, `w = st.a`) read the bytes of the field. One pass,
  `array_field_addresses()`, writes `@st.a` for an array field in every value place (not behind `@`, in front of an index, as a
  target or in SIZEOF), in routine bodies, local declarations and global initializers (also in the symbol, from which the code
  generator takes the initial value); `ExprTypeChecker.is_array_field()`. New rule ARR-23 (the name of an array, also of an array
  field, is its address), reference updated.
- `(p + 1)[i]` was a syntax error; as in C and PTR-15 the parser makes `(e)[i]` into `(e + i)^`, in expressions and targets (the
  postfixes of expressions are one method, `_expr_postfixes()`, those of targets `_lvalue_postfixes()`).
- Cases for every rule of ADDR and PTR (ADDR 3 of 10 and PTR 11 of 15 had them): `@` after `^`, `[ ]` and `.`, addresses in words,
  pointers and constant data (also low and high bytes), addresses as constants, array sizes and case labels, routines whose
  address is used, locals hiding routines, variables in asm blocks, data at computed addresses, arrays of pointers, pointers to
  pointers, pointers at fixed addresses; constant pointers, array fields as addresses, indices behind parentheses.
- Bugs found with planted faults: `@CW` of a constant pointer was accepted (ADDR-2; the check of `@` asked for the kind VALUE, a
  constant pointer has ADDR; in memory are only constant arrays and structs); a value computed from the address of a routine fitted
  into a BYTE (`@helper * 2`, `@helper & 255`, `@helper - @main`; as in C and the interpreter every such value is an address, its
  bytes are taken with low() / high(); TYPE-9 and the documentation say so). Simplified: `pointee_of_constant()` for every pointer
  name, `_array_shape()` without the branch that no base reaches, one branch for fields in `_const_storage()`.
- 24 more cases: sizes of array fields (variable, unknown name, 0), unclosed indices and missing field names in targets and
  expressions, a LONG index of a pointer, the comparison of two pointers to structs, the address of a scalar constant and of a
  constant pointer, constant pointers inside of sums and distances, writes to constants through elements of arrays of pointers,
  rows, moved addresses and `(@KS)^.x`, writes behind constant pointers and pointer fields of constants, `f()[i]` as a target,
  computed routine addresses in a byte, `@nothing`, `@st.a`, a copy of an array of pointers to structs.
- 6 more cases: a routine address on the right of an operator, negated (also the interpreter now takes `-@f` and `~@f` for
  addresses, TYPE-9), a comparison and `!` of a routine address (truth values fit into a byte), `p ^ q = 1` (an exclusive or is no
  target), a struct compared with a number and with a pointer to a struct. 42 equivalent faults of step 14 in harmless.lst
  (positions of tokens, flags that the later passes treat alike, symbol tables that every caller has, constants used by value).

## Test base, step 13: procedures and functions (from 2026-12-22)

- 28 cases (`calls.zap`) for the 18 rules of CALL that had none: the start at `main` (missing, with a parameter or a default
  value), a call in front of the declaration, an unknown name, a function as an expression and as a statement, omitted and
  skipped arguments, the order of default values, default values that call, use variables and addresses and are evaluated at
  every call, names of default values in the global scope (not the local of the caller, not the parameters), more commas than
  parameters, copies of numbers, longs and structs, pointer parameters, parameters in A / X / Y and in memory (also checked in the
  code), results in A, A/X, MATH0 and behind A/X (read by `asm` blocks), `return` in procedures and functions, results extended or
  cut to the type, struct results, functions without a `return` at the top. All 26 CALL rules have cases now.
- `sema_proc.py` and `sema_func.py` were two copies of the same analysis: one `RoutineAnalyzer` in `sema_routine.py` (signature,
  parameters, default values, locals, body, the RETURN of both kinds); a call statement is checked while the body is checked, not
  in a second walk. `ProcTable` and `FuncTable` share `_RoutineTable`: one routine per name (`module_names.py` makes private names
  unique), a hidden procedure is in `private` like a hidden function, so the lookup by file and the export flags are gone. Removed
  as dead: the readers of the line maps that the preprocessor no longer writes (`map_debug_line()`, `attach_source_text()`,
  `source_text`, `_line_mapped`, the source parameter of `print_error()`). An unknown name in a call is always "Undefined function"
  (the documentation said "usually"; "Undefined procedure" could not occur).
- Planted faults in the merged analyzer (64 of 97 at first) showed more copies: the positions of `stmt_src` and `proc_src` are those
  of the nodes (the parser sets both from the same token, copies of routines keep them; checked with all cases and older tests), so
  the errors of sema are at the nodes and `debug` is gone from `validate_body_exprs()`, `check_port_write()` and
  `build_local_symtab()`; every argument of a call statement was type checked twice (the check of the widths and of POKE does it);
  the code generator checked the number of the arguments of PEEK and POKE again, which sema already rejects. 13 cases for what no
  case had: too few and too many arguments for a procedure, a function as a statement with too many, an empty one too many and too
  few arguments, the singular of the message, POKE with one, an empty address and an empty value, POKE with a word constant and
  through a long pointer, PEEK with two, a function with an enum result, an uninitialized local as an argument, a call of an
  interrupt handler.
- Bugs found with the survivors of `sema_shared.py`: a LONG argument or default value for a pointer parameter was accepted and cut
  (CALL-6; `check_param_value_width()` skipped every pointer parameter, also pointers to structs; now "cannot pass LONG to pointer
  parameter, use LOWW() or HIGHW()", documented); an uninitialized local pointer to a struct could be read (`P ^p` / `p^.x`,
  DECL-11: `is_considered_initialized()` took every struct type for a struct variable). With that fix `E.MEMBER` beside a local
  pointer named E was taken for a read of E: `check_uninitialized()` asks `find_enum()` like the type check. Removed as unreachable:
  the strict mode of `check_uninitialized()` (a local is not known in its own initializer: "Undefined variable", which the older
  test fail/034 expects; as in C it would be known without a value, rejected as well), the skip of other routines in
  `build_init_set()`.
- 39 cases for what no case had: an uninitialized local in the condition of IF / WHILE / REPEAT, the start, bound and step of FOR,
  the selector of SWITCH, the index of a target, under a unary operator, behind a pointer (field, index, `^`), as the argument of a
  function in an expression, in initializers and lists of locals; paths through BREAK and CONTINUE that skip an assignment (REPEAT,
  SWITCH); errors inside WHILE and FOR bodies; CONTINUE in the body of a routine; a struct as a WHILE condition; a pointer to a
  struct as a SWITCH selector; FOR-7 with steps, negative steps, word counters, unknown starts, BREAK and RETURN in IF, inner loops
  and SWITCH, IF without an exit, BREAK in ELSE, loops that end exactly at the last value and loops that do not run (also with the
  bound -1 or 256 and a negative step); uninitialized locals inside WHILE and FOR bodies (only sema sees them); a local array
  passed before it is written; LONG, WORD and address arguments for pointer parameters. Removed as duplicates: the type checks of
  the right side and of the start of FOR besides `check_stored_value()`, the checks of CASE labels besides `case_label_value()`.
- 10 more cases: hidden procedures and functions of a module called and addressed in another file, and used in their own module
  (the hidden procedures are now in `ProcTable.private`), a default value in a global initializer, recursion in a loop with a
  variable bound and recursion that needs only the saved bound of a loop (the warning named the internal `FOR_END_1`; now "a
  hidden variable of a FOR loop"), a local struct read before an assignment (DECL-12), an uninitialized local on the right of an
  operator and in a nested struct literal. Simplified: `build_init_set()`, `_initializer_exprs()`, the reads in front of a
  field, one formula for the passes of FOR-7, required callbacks and struct registry. Planted faults: `sema_routine.py` and
  `sema_shared.py` 444 of 478 (93 %; 4 equivalent ones in harmless.lst; the rest belongs to steps 14 and 15: ports, constants
  behind pointers, struct values, addresses of routines, in ToDo), the routine tables 6 of 6, the `::` lookup of default
  values 3 of 3, filling default arguments 31 of 31 and the recursion warning 13 of 13 (one equivalent each).

## Test base, step 12: control flow (from 2026-12-21)

- Cases for every rule of IF, SWITCH, WHILE, FOR and ASSIGN (`statements.zap`, `loops.zap`), and 12 loops over arrays for the planner of
  hidden pointers (pages, element sizes 1 / 2 / 4 / structs, offsets, two arrays, counting down, steps, while, calls, nested loops,
  counters changed through a pointer, long counters). Planted faults in `codegen_loops.py` with the cases alone: 700 of 1560.
- Bugs: two `default` without a statement between them were merged into one and accepted (the parser keeps a second one as a case of
  its own, sema reports it); `break` and `continue` outside of a loop were reported only by the code generator, so a routine that
  nobody calls was accepted (sema knows whether a loop or switch encloses them: `_Exits.breakable` / `continuable`).
- Measuring tool (decided by the user: the generated programs count): `tests/programs/` holds 184 programs, every n-th program of the
  13 matrices and 60 of loopfuzz.py (`make_programs.py`), without expected values; the measuring tool (`--suite cases`, alone `--suite
  programs`) and `check_reference.py programs` compile them in 4 variants and compare all variables with the reference interpreter
  (350 000 bytes, about 30 s). Planted faults in `codegen_loops.py`: 857 of 1560 instead of 700, in a sample of `codegen_expr.py`
  215 of 293 instead of 188.
- Code of `switch`: 26 cases (`statements.zap`) for ranges of values (from 0, in any order, behind an addition that clears the
  carry), jump tables (8 and 14 values, gaps, in a page of a WORD, 128 places, 129 places where the doubled index would not fit),
  WORD selectors in one and several pages, LONG and computed LONG selectors, elements and `p^` as selectors, constants, negative
  labels, only `default`, a chain of more than 127 bytes, the order of moved cases (fall-through, empty last case, `break` behind a
  `switch`). Planted faults in the functions of `switch`: all 207 noticed (6 equivalent ones in harmless.lst). `_gen_switch`
  computes the operands of a WORD / LONG selector in place only for those (`_selector_in_place()`), also for constants (shorter
  code); an always true condition of `_match_chain` is removed. Found: the cost of a jump table ignores ranges (ToDo).
- Limits of the counters: 11 cases (`loops.zap`) for the number of passes in one, two and three bytes, the last value at the top of
  the type and counting down to 0, bounds in variables from 0 and down to 0 (0 passes, pages, 65536), byte loops between
  variables, a word counter up to a multiple of 256, counters between variables across 65536, a LONG bound of a WORD counter,
  steps across pages. Cases for the planner of hidden pointers: the pointer of an outer loop in an inner one, steps above 255
  and in a variable over a large array, a row, a base pointer and a struct element that change during the loop; rows from an
  element, a field, a pointer, an expression and a call that change, the pointers of two loops, a byte counter over a word array,
  a word counter with a byte bound, large steps in a row of a large array, two distant elements of a large array.
  Planted faults in `codegen_loops.py`: 1038 of 1560 noticed (before the step 676).
- `generated_tests/flow/loopmix.py` wrote values that do not fit into their fields (`ta[21].x = 399`): since constants are checked,
  the compiler had rejected all its 936 programs; the values are cut in the program and the model (the other generators write only
  fitting constants). `tests/programs` holds 249 programs now: 66 of loopfuzz.py (seeds 1–100) and every 24th of loopmix.py (39)
  (1066 of 1560 loop faults noticed with them).
- 10 cases for code that no case ran: `while` and `repeat` with a constant condition (a named constant or an expression reaches the
  code generator, `dce.py` removes only literals), PEEK and POKE with a counter and a constant address (also a WORD counter with a
  known high byte), an index moved by a variable or set to another value, steps in a variable, 0 and above 255 bytes for the
  offsets of small arrays, a call in such a loop and a call that changes the index, rows from data behind a computed pointer, from
  an element whose index changes, from a constant array, a WORD pointer and a volatile variable, a WORD index plus a BYTE element,
  a large volatile array, a loop that starts at the name of an array, an `asm` block that changes the counter. Two checks of
  `codegen_loops.py` that can never hold are removed (`_step_of()` for a variable that is no counter, `_in_call()` for a missing
  argument). Planted faults in `codegen_loops.py`: 1118 of 1555 noticed (1560 before the two checks were removed; 676 before the step).
- Bugs found with the survivors: a small 2-D array with a negative constant in an index gave a wrong element (`m[i - 3][j]`:
  `split_index()` checked only `i × scale < 256`, but the offset of several indices is added in 8 bits; it gets the offset of the
  last element now); an index that wraps at 16 bits (`bb[i + 6]` with `i = 65530 …`, EXPR-5) gave a range error of ld65 (`_BB+65286,Y`):
  `_known_location()` and the fixed pages of `_use_offsets()` are not used when the offset passes $FF00; two occurrences of one
  index variable were two indices for the byte-wise code next to a hidden pointer (`ws[b] = ws[b] - wb[b + d]`: `_place_operands()`
  compared them as objects, `_setup_wide_indices()` also as variables; one `_same_index()` for both, the code of such a statement is
  less than half as long). `run_cases.py --accept` removed the `programs:` lines of `tests/metrics.lst`; the 249 programs are
  recorded now (a fault that makes their code larger or slower is noticed). Tried and taken back: `_gen_countdown()` without
  `i = start` when the setup counts from the end: a loop that the entry test skips must leave the start value in i (FOR-10).
- 25 more cases (`loops.zap`, `statements.zap`): `break` and `continue` behind an inner loop, a word index that jumps over a byte
  array, one index variable twice in an address, offsets of another index variable, rows and counters at a fixed address changed by
  `poke`, negative constants in small, 2-D and zero-page arrays, an element in the index of an element, elements in front of the first
  one, offsets in two loops, a byte counter that wraps with a large step, a volatile row changed by an interrupt while the loop runs,
  a volatile counter read for every access, the last page with elements of three bytes, addresses of elements, indices that wrap at
  16 bits, word counters with a byte end and up to a wider end, a counter behind a loop that does not run, offsets of two variables
  with the same scale, a word index that goes down by more than a page, the same element on both sides next to a hidden pointer,
  negative constants that fit into the address (a field of an element, a near row of a 2-D array, the counter twice).
  54 equivalent faults are in `tests/measure/harmless.lst` with the reason. Planted faults in `codegen_loops.py`: 1267 of 1517
  noticed (84 %), 250 change nothing in the code; with the harmless ones no fault changes the code without being noticed.

## Test base, step 11: expressions and conversions (2026-12-21)

- Bug: a constant expression with `sizeof()` or `low()` was computed in the width of its value, so `r = sizeof(p) / $80000001` gave 3
  (the divisor was cut to 16 bits by `_gen_mul_div_const`); `subst_const()` replaces SIZEOF() and LOW / HIGH / LOWW / HIGHW() of constants
  by their values, the folding then computes the whole expression (found by the random program 2323 of `check_reference.py`).
- Bugs: `loww(7)` and `highw(1000)` as an argument or in an initializer were rejected only by the code generator (`check_stored_value()`
  skipped the type check of a constant; it checks every value now); a constant condition or bound above 32 bits was accepted
  (`if ($FFFFFFFF * 100) >> 1`, EXPR-8). FN-4 has its cases.
- Cases for every rule of EXPR and FN (`tests/cases/builtins.zap` is new: LOW / HIGH / LOWW / HIGHW, `poke`, `peek`, built-in names) and for
  every reachable message of `sema_expr.py` and `constfold.py`. Removed messages that cannot appear: a struct of size 0 in a comparison,
  a unary operator without a value, a missing struct registry, unknown operators of the folding.
- Planted faults in `constfold.py` and `constsubst.py`: 254 of 256 noticed, before 590 of 821 together with `sema_expr.py`. New cases:
  comparisons, `!`, `&&` and `||` of constants, the limits of the widths of literals (-128, 255, -32768, -32769, 65535), the width of
  a complement, negative constants divided in three widths, huge shift counts, constants with 64 and 65 bits, neutral elements in
  the code, array names in arithmetic, constant structs in expressions. Removed: the shortcut `1 * x` of the folding (the code generator
  puts a constant factor to the right; `x * 1` and `x / 1` stay, without them two older tests got larger, the case notices it now), the
  rewriting of an array name into its address in `subst_const()` (the code generator does it), duplicated early returns.
- The interpreter took the truth of a constant `~$FFFF && $10000`, `!~$FFFF` from the value -65536 instead of its 16 bits (true; with
  a variable beside it false): `&&`, `||` and `!` of constants use the bits now, like the compiler.
- `sema_expr.py`: one helper `_array_shape()` for the array behind a chain of indices (dimensions, pointer elements, field), used for
  the type of an element or row and for the bounds of a constant index; it replaces two analyses of the same chain (`get_subscript_info`
  twice, `_check_array_bounds()`).
- `sema_expr.py`: 362 of 396 planted faults noticed (before 590 of 821 with the folding). Simplified with the invariants of the kinds
  (after LVALUE → VALUE / ADDR only ADDR is an address): pointer arithmetic, pointer comparisons, dereference, the constant value of
  any VALUE expression in `check()`, SIZEOF through `const_sizeof()` (the same checks as in constants), no `promote()` of pointers.
  Cases: pointer ± number in both orders, long offsets and indices, pointer comparisons with arrays, results, words, constants, 0 and
  small numbers, struct versus pointer, built-ins with pointers to longs and structs, HIGH() warnings of fields and numbers, `@` of a
  routine (a word), of a number and of a constant struct, the bound of an array field.
- Found for step 14 (in ToDo): a constant pointer moves by bytes instead of elements (`SCREEN + 1`), an array field used as a value
  (`p = st.a`, `st.a == p`) copies its bytes instead of its address, `(p + 1)[1]` is a syntax error.
- `check_reference.py --matrix NAME`: the programs of the matrices of `generated_tests/combo/combo.py` (expressions, constants, leaves,
  truth values, LOW / HIGH / LOWW / HIGHW, shifts) in all four variants against the interpreter instead of the model of combo.py, on a
  memory with zeros as combo.py expects; a program that the interpreter does not run counts as a difference (nothing would be compared).
- An expression has at most 1000 binary operators ("Expression has more than 1000 operators" at the expression, `parser.parse_expr()`); a
  sum of 20000 terms ended with "Expression too long or nested too deeply" at 1:1. The type check remembers its results by node
  (`ExprTypeChecker.check()`), the reference interpreter its constant values (`zapref.constants.remembered()`); both were quadratic.

## Test base, step 10: declarations and initializers (2026-12-21)

- **Cases for every rule of DECL, CONST, STATIC, ENUM, ARR, STRUCT, UNION and TYPE** (new file `tests/cases/enums.zap`, more in
  `declarations.zap`, `arrays.zap`, `structs.zap`, `values.zap`, `initializers.zap`), and one for every reachable message of `sema.py`,
  `symbols.py` and `initializers.py`.
- Messages: a variable in the value of a constant ("'V' is not a const"), a constant array there ("'ARR' const has no value"), an unknown
  type of a field ("Unknown type", as for variables; new `.err` of the old test `fail/union-unknown-type`).
- Bug: `const byte N = sizeof(g)` with a global struct variable said "'G' is not a defined struct" (FN-6 allows it): the global variables
  are analysed in the same loop as enums, structs and constants (`_analyze_global_decls()`), so a constant waits for the variable; this also
  gives the messages above without the debug maps.
- `byte a[][3] = "abcd"` stays an error as in C (a string alone gives only one size); the interpreter counted rows from it. A string in a
  list is one row, never a block of rows (the interpreter accepted that).
- The interpreter reads asm blocks line by line: ZAP conditions inside of them, `end` in one branch, conditions of ca65, `asm end`.
- Simplified: one analyzer for structs and unions (`StructAnalyzer`, the enum branches were dead since `_enum_types()`), no
  `StructFieldInfo.width`, `StructRegistry.is_union`, `Symbol.array_len`, `Declarator.array_size` and `Declarator.is_static` (duplicates),
  no place of errors from the debug maps (`_attach_decl_error_context()`, the declarator knows its place), `natural_width()` (only the
  width of a constant was used), no `getattr` for fields that every declaration has.

## Test base, step 9: preprocessor, modules, command line (2026-12-21)

- **Cases for every rule of DIR, MOD and MODIF and for the options** (`tests/cases/directives.zap`, `tests/cases/modules.zap`): conditions,
  symbols, wrong directives, `.incbin`, modules alone, includes and their search, files loaded once, constructors and their order, private
  names, files that include each other, `#keep` / `#export`, every option and the zero page of `-ZPSTART` and `-cfg`.
- `run_cases.py`: `;; compile` (a case that is only compiled), errors of the command line (`<cli>:1:1`), flags that name a file of the case.
- Bugs: `-O1` removed the bytes of `.incbin` between routines (`emit_incbin()` puts them between the markers of a user block); an unknown
  type in a local declaration gave "Expected '=', got identifier" (`parse_stmt()`: two names begin only a declaration).
- Documentation: a struct, union or enum is a type only in its file and in the files that include it (MOD-11, the interpreter follows it),
  pointers that do not fit into the zero page go to BSS (the reference said they are always there, PTR-14, PROG-3), modules have
  different names (also checked by the interpreter, with `--module`).
- `tests/check_cli.py`: calls of the compiler that a case cannot make; the measuring tool counts them (`suites.Test.cli`).
- Removed: the line maps of the errors in `module_system.py` and `compiler.py` (the preprocessor keeps every line, the maps were the identity),
  `compile_source()`, the symbol of a folder `lib/NAME/`, the include folder `work/lib`, unused branches of `cfgparser.py`.
- `module_system.read_source()`: the only reading of source files, with the place of a byte that is not UTF-8.
- A variable, constant or routine cannot have the name of a `.define` symbol (documented, LEX-3; the interpreter knows it).
- Planted faults in the five files: 505 of 511 noticed (before 425 of 884); the measuring tool leaves the folder out of paths in the code and
  makes a new reference when the tool itself changes.

## Test base, step 8: lexer and numbers (2026-12-21)

- **Cases for every rule of LEX and CHAR** in `tests/cases/lexer.zap` (91 cases): upper and lower case, names, comments, all forms and
  limits of numbers, `%` as operator and as binary number, every escape, characters above 127, the ends of strings, `#asm` heads.
- Bugs: `\012` was the zero byte and "12" (`\0` is an octal escape now), `'é'` was accepted with its code point, a line end inside of a
  string was accepted (an error as in C, CHAR-10), a decimal number with more than 4300 digits gave a Python exception (`_emit_number()`
  counts the digits first, also in the interpreter), text behind `#asm` was ignored (`_modifiers_behind_asm()`, ASM-6).
- Errors in escapes are reported at the backslash; a number in a message is shortened behind 36 characters.
- Dead code removed: `TOK_PTR` and `TOK_SQB` (never made, asked for in 10 places of the parser), three messages that could not appear,
  guards in `_advance()` and the end of the file that nothing reaches; one helper for the comments behind `;`.
- A routine that is open at the end of the file: "Expected END, got end of file" (`parse_stmt()`); the interpreter reports the end of a
  file at its last character, like the compiler.
- `run_cases.py`: `;; noeol` writes the files of a case without a line end at the end (LEX-15).
- Planted faults in `tokenizer.py`: all 471 are noticed by the cases (6 harmless ones in `tests/measure/harmless.lst`); before the step the
  cases noticed 428 of 513.

## Test base, step 7: reference interpreter, part 2 (2026-12-21)

- **`tests/zapref/`** knows the whole language apart from assembler: `if`, `while`, `repeat`, `for`, `switch`, `break`, `continue`
  (`machine.py`), the uninitialized variables of DECL-11 to DECL-16 (`assigned.py`, paths through branches, loops and `switch`), modules
  (`__init__.Files`: `.include` with the search of MOD-8, every file once, private names of `#noexport` with internal keys `NAME\0file`,
  constructors in the order of the includes, MOD-2, MOD-7), the rules of interrupt handlers (IRQ-4 to IRQ-6, IRQ-8, IRQ-15, IRQ-16).
- **`tests/check_reference.py`**: older tests are compiled in their folder and start with zeros, like their `.ref` files (`run_cases.simulate(zeroed)`),
  cases with all their files; random programs (`zapref/programs.py`) contain control flow and locals without a value.
- Bugs of the compiler: `(` behind `a[0]` or `f(1)` in one line was a call (`Parser`, only behind a name), `w && ~$FFFF` was true
  (`_emit_cond_branch()` and `_negate_condition()` ask `const_is_true()`), `sizeof()` of a pointer or of an array of structs gave the size of the
  struct, an empty `switch` was an error, `.include` inside of a routine was accepted (`module_system` leaves the line to the parser).

## Test base, step 6: reference interpreter, part 1 (2026-12-20)

- **`tests/zapref/`**: a second implementation of ZAP, written from the reference and the grammar only: `lexer.py` (with the preprocessor),
  `parser.py` (the whole grammar), `checker.py` (names, types, constants, initializers, places; every error with its rule number),
  `constants.py`, `memory.py` (an address is an object and an offset, not a number) and `machine.py`. Parts whose order is not
  defined are evaluated in both orders when one of them changes what another one uses.
- **`tests/check_reference.py`** compares the compiler with it: cases, older tests (all variables by their names, also pointers) and
  random programs in four variants with a reducer (`zapref/programs.py`).
- Bugs of the compiler found with it: `high(f())`, the removed store in front of a literal that reads it (`_expr_reads_var()` did not look
  into literals), the flags of `low(f())` behind `JSR` (`flag_functions`), the width of negative constants (`constfold._result()`), constant parts
  by value and above 32 bits (`ExprType.constant`, computed bottom-up in `sema_expr.check()`), exact shifts, `^ !`, directives behind
  statements, the argument of `low()` in 16 bits, negative distances of pointers at run time (`_emit_word_div_const()` divides with the sign).
- The name of an enum is a type (`compiler_pipeline._enum_types()` replaces it by the base type in all declarations).
- An index of a small array is computed in 8 bits only when its low byte does not depend on the bits above it (`_low_byte_exact()`).
- `generated_tests/combo/combo.py`: the model computes constant parts exactly and counts them by their value (`leafw()`, `width_dependent()`).

## Decisions after step 5: pointers and struct literals as in C (2026-12-20)

- `~p`, `-p` of a pointer are errors; pointers are truth values in `&&` and `||`, too (`sema_expr.py`).
- **Struct literals can be assigned everywhere** (`_gen_literal_assign()`). When a value reads or changes the destination, all values wait on the CPU
  stack (`_push_slots()`, `_emit_init_slots(in_use)`); constants are stored last and need no stack. A small array uses the index register, other
  places a pointer (`_gen_struct_store()`).
- **Arguments** (`_emit_call_args()`): structs wait like numbers when a later argument runs the same routine (`_may_run()`, the call tree), or, in a
  recursive call, reads the parameter. A struct that nobody can change meanwhile is copied late and costs nothing. A struct with more than 64 bytes
  cannot wait, this is an error. `_push_value()` / `_pop_bytes()` are the only code for such values.
- A first version with hidden variables in `compound_assign.py` was thrown away: hidden variables are static, a recursive call overwrites them, too.
- **Shared memory of local variables**: `_liveness_inits()` did not count the variables in an initial value as needed during its calls.
- Directives behind a statement (`Parser._is_field_dot()`), their positions (`stmt_src`).
- New cases: `structs.zap`, `directives.zap`, and more in `calls.zap` and `pointers.zap` (49 together).

## Test base, step 5: the rules have numbers (2026-12-20)

- **`tests/RULES.md`**: 332 rules of the reference, the known limitations and the grammar, each with a number, a link to its place and the tests that it
  needs (what it allows, what it forbids). The cases name them; `tests/rules.py`, `run_cases.py --rules` prints the rules without a case.
- Contradictions and gaps of the documentation are corrected: order of volatile accesses, `#EXPORT`, values of enums, limits of expressions, the
  value of the loop variable behind `for`, array and `const` parameters, array assignment, pointers as arrays, ends of lines, the grammar.
- Bugs that were found by reading the rules: parameters `byte a[]` (only the low byte of the address was passed), assignments to the name of
  an array (`check_array_assignment()`), `const` parameters (`Symbol.is_read_only`), letters of other alphabets in names, comparisons with
  strings, rules for ports, addresses of fields, positions of locals of functions (`Parser.current_proc_name`).
- The order of evaluation was tried with 132 expressions: it is the same in all 4 variants.

## Test base, step 4: measuring tools (2026-12-20)

- **`tests/measure/measure.py`** prints the table of `TEST_PLAN.md`, chapter 1; `coverage`, `messages`, `metrics` and `faults` show the details.
  No other package is needed: the coverage uses `sys.monitoring` of Python 3.14 and counts every direction of every condition. Both
  suites are measured together or alone (`--suite`).
- **Planted faults** (`faults.py`): the results are comparable, because the choice depends on the faults and not on their number; only the programs
  that run the changed line are tried, divided among the processors (300 faults: 10 to 15 minutes). Every run checks itself with all tests and without a fault.
  Faults that change nothing are in `harmless.lst` with the reason, 35 until now.
- **`tests/metrics.lst`**: size and cycles of all programs, also of the older tests. A larger or slower program is an error in `make tests` until it is
  accepted (`make metrics ACCEPT=1`). With it the tests notice 76 % instead of 62 % of the planted faults (300 that nobody had looked at
  before); then, 44 of 300 changed the code and nobody noticed, now 3.
- Bugs found while looking at the faults that nobody noticed: **a struct was accepted as a number** in 16 places (`check_stored_value()`,
  `check_is_value()`; the checks in the code generator and the copy in `sema_func._check_return()` are gone), and `1 << 70` was 0.
- New cases for gaps that were found the same way: `tests/cases/loops.zap`, `calls.zap`, `pointers.zap`.

## Test base, step 3: the new runner (2026-12-20)

- **`tests/run_cases.py`** runs many small cases from one file (`tests/cases/*.zap`); the expectations are `;;` lines next to the source, the
  results are read by the names of the variables. Compiler and simulator run inside of a process of their own for every variant: 48 cases in 4
  variants need 1.3 s. The format is described in `tests/README.md`.
- It checks more than the old one: complete messages and no others, no variable or temporary is read before it was written, random memory and
  registers at the start, no changes outside of the variables, the stack pointer, exceptions and endless loops of the compiler.
- **`tests/check_runner.py`** makes 39 mistakes and checks that each of them is reported.
- `make cases`, and `make tests` runs the cases and the old suite. `compiler.py` has a function `main()`.
- First bug found by it: **`byte text[6] = "Hi"` left the rest of a variable undefined** (`_emit_string_init()`, `_emit_clear()`); the simulator starts
  with zeros, so no test could notice it. The same check was made once with all old tests: the compiler never reads a temporary without a value
  (236 reads, all of variables to which the test itself gives no value).

## Values and their places: one check (2026-12-20)

Decisions of the user: a constant has to fit and an address is never cut to a BYTE, everywhere; a union takes one value;
strings are rows of BYTE arrays.

- **`sema_shared.check_stored_value()`** is the only check of a value for its place: assignments, arguments, default values, results,
  initializers, lists, struct literals, `poke()`, the start of a `for` loop. It replaces `check_struct_literal()`, the checks of literals in
  `sema.py` and `sema_func.py` and the empty `CodeGen._check_constant_fits()`; the message comes from `constfold.fitting_value()`.
- **Unions**: `ListInit.field` / `StructLiteral.field` is the name in `{.FIELD = value}`; `initializers._union_slots()` adds zeros for the bytes
  behind a shorter field, so constants, variables and literals at run time have the same bytes.
- **Strings as rows**: `_string_slots()` turns a string into the values of its row; nothing else had to change in the code generator.
  `_emit_init_slots()` copies runs of more than 8 constant bytes from ROM, now also for struct literals at run time.
- The parser reads every `{ … }` with `_parse_list()` (there were three copies). `~p` and `-p` of a pointer are WORD values, not pointers.
- `CodeGen.check_constant_data()` checks the values of constants that nothing uses.
- **Simulator** (its own repository): the cycles of every instruction are exact. All 3 610 000 cases of the SingleStepTests by Tom Harte agree in
  registers, memory and cycles for both CPUs. Found with them: flags and cycles of `ADC` / `SBC` in decimal mode, `JSR` with its operand
  in the stack.

Tests: `tests/cases/values.zap`, `tests/cases/initializers.zap`. Sources of pass/296–301, 315, 318–320 and 367 had constants or addresses that were cut. The generators
of the matrices leave such constants out.

## Findings of the language probes solved (2026-12-20)

- **`initializers.py`** (new): `init_slots()` says which value belongs to which element or field. The semantic analysis checks every
  declaration and every struct literal with it, the code generator takes the places from it. Before there were three partial checks and two
  ways to lay out the values: for variables `{1,2,3,4,5}` in a `byte z[2][2]` overwrote the next variable, constants were checked.
  `DeclarationAnalyzer._analyze_declarator()` creates one symbol instead of four copies of the same code.
- **Tokenizer**: numbers with more than 32 bits are errors, leading zeros are allowed, `%` behind a value is the operator (`a%10`).
- **Returns**: `FuncAnalyzer._check_return()` runs for every `return`, not only for those at the top level; uninitialized values are found;
  an ASM block that names a local variable counts as an assignment.
- **Long expressions**: `_waiting_values()` counts the values that really wait on the stack (it was an estimate from the time of the RPN
  code); `_static_address()` does not compute types when no address is in the sum (300 operands: 33 s → 1.7 s); recursion limit, and a message
  with a position for more than 500 nested parentheses.
- **Optimiser 1.4 to 6.4 times faster** (tests 351, 353, 356, 365: 44.8 → 13.3 s, 11.8 → 2.8 s, 15.1 → 10.4 s, 9.3 → 1.5 s) with nearly the same code: `LoopPass` changed one register per part of the code and analysed everything again. Now
  changes that do not concern the same value of a register (`_web_of()`, `_take()`) are made together: 212 → 72 rounds for test 351 (45 s → 13 s).
  `asm_model` keeps the analysis of an operand.
- Command line: `-D` takes only a symbol, options do not take the next option as their value, a missing `-I` directory is a warning. Constants that
  depend on each other: "'A' depends on itself: A -> B -> A".

Tests pass/394–396, fail/237–267.

## Test base, step 1: decisions about the language (2026-12-20)

The plan is `TEST_PLAN.md`. Decisions of the user for five places where the documentation said nothing:

- **`for … step 0`** with a constant is an error (`sema_shared.check_for_bounds()`, before `warn_endless_for()`); it ran 0 times
  upwards and for ever downwards. A variable step is not checked (documented).
- **`main()` and constructors** have no parameters, **structs and unions** have at least one field (`parser.py`).
- **Enum values can use the members above** (`E.A`): `EnumAnalyzer` registers the members one by one and removes the enum again after an
  error, because enums, constants and structs are analysed in rounds. "Enum member 'E.B' is used before it has a value".
- **All bits of a shift count are used**: `_gen_shift_count()` / `_gen_shift32()` replace every count above 255 by 32. The
  width of the count is that of the evaluation (`b1 << (b2 + b3)` into a WORD), so a `<<` with such a count is not narrowed
  (`_expr_has_high_to_low_op()`). No extra code for a BYTE or `w & 7`. A negative constant count is an error for variables, too.

Found on the way: the folding `x * 0` → `0` dropped calls and the type of x (removed); `fold_expr()` and `subst_const()` lost the
positions of the nodes (errors at 1:1).

Tests pass/389–393, fail/229–236; `combo.py --shift` (new): 1716 combinations of three contexts, 537 of them were wrong before.
`irqfuzz.py` had produced invalid programs for every third seed since 2026-12-19 (struct and variable with one name): corrected.

Checked: 363 + 242 tests; `combo.py --shift` 65 248 results, `--shift --parts` 28 800, `--shift --truth` 20 592, `combo.py` 23 484;
`mathcheck.py` 325 620, `storecombo.py` 58 368, `mulcombo.py` 95 912 (now from 0), `ptrcombo.py` 32 528, `cmpcombo.py` 12 960 × 4,
`namecombo.py` 1600 × 4, `switchcombo.py`, `loopfuzz.py`, `fuzz.py`, `irqfuzz.py` 189 838 interrupts, `smallzp.py` 3 610 runs.
The 358 older tests have the same size and speed (+0.00 %).

**Step 2** is in the repository of the simulator: the functional tests of Klaus Dormann (6502, 65C02) pass without a correction of
the simulator; `test_functional.py` runs them there.

## Directives (2026-12-20)

- **`preprocessor.py`** sees comments, strings, character literals and ASM blocks like the tokenizer (`_code()`); directives
  are recognised and their symbols taken from the line without comments. Before, `.undef X ; note` and `.ifdef X;note` meant
  other symbols, and directives in `/* */` were carried out. `kept` has the compiled lines; `_split_directives()` in
  `module_system.py` uses it instead of its own search for comments and ASM blocks. Every branch of an `.ifdef` starts with
  the same state (in an ASM block or not), behind `.endif` the state of the compiled branch holds.
- Errors instead of silence: second `.else`, `.elseif`, text behind `.else` / `.endif` / `.include "file"` / `.module "name"`,
  values and second symbols; "Missing symbol in .define" / ".undef".
- `.define NAME text` in an ASM block goes to ca65, too (it got lost).
- **`.incbin` outside of procedures** works again (the parser did not create `IncbinDirective` any more).
- `parser._parse_directive()` replaces four copies of the same code. The branch for directives in the tokenizer was never
  taken (it looked at the dot instead of the character behind it): removed with `TOK_PREPROC`.
- `.incbin` is coloured in the VS Code extension and on the website.
- Tests pass/387, 388, fail/221–228; `generated_tests/directives/check_directives.py` (new): 266 programs in 2 variants and
  the colouring rules; the version before fails in 97 of them. 392 older programs: the same code.

## One name = one identifier, private names of modules (2026-12-19)

- **`module_names.py`** (new). `check_global_names()`: a global name belongs to one enum, struct, union, variable, constant,
  procedure or function; the later declaration is the error. It replaces the checks in `module_system.build_program()` and
  two in `compile_program()`. `separate_private_names()`: a `#NOEXPORT` name of a module that exists in another file, too,
  becomes `NAME__MODULE` in its file (declarations, expressions, types, calls, ASM blocks, debug maps) before the files are
  merged; a public name or else the first private one is kept. Programs without such names generate the same code.
- `errors.internal_names` / `shown_names()`: messages show the name of the source.
- `symbols.find_enum()` / `type_key()`: the only lookup of a type named in an expression (`E.MEMBER`, `SIZEOF()`): a local
  struct variable or parameter hides it (not a `byte errno` next to `enum ERRNO` as in lib/atari/atari_stdio.zap), a type marked `#NOEXPORT` in another module is an error. Before: five copies without both rules.
- `routine_copies._transform` → `ast_walker.transform_tree`, used by both passes.
- Found in a BIOS with two `enum ECIOStatus`: the second one replaced the first without a message.
- `codegen_expr._expr_reads_port()` looked up the enum of `E.MEMBER` as a variable (a call whose result is overwritten at once,
  `fclose()` in lib/atari/atari_stdio.zap). `check_docs.py` had hidden it with a variable of that name.
- `tests/run_tests.py` removes the path of an included `.zaplib` from a message, too.
- Tests pass/384–386, fail/213–220; `generated_tests/names/namecombo.py` (new): every pair of kinds, private and public, in two
  modules with three ways of including and in the same module (1600 programs × 4 variants; values in the simulator or the text of
  the error). Tests and generators that used one name for a struct and a variable are changed.

## Release 1.0.0 (2026-12-15)

- Version 1.0.0 in `version.py` (`zapc --version`, header of the generated file), the VS Code extension
  (`package.json`), the README badge, SECURITY.md and the headers of the documents (which had numbers of their own).
- CHANGELOG: `[1.0.0] - 2026-12-15` with a summary; it contains everything since 0.9.5, because 0.9.6 was never tagged
  (its section stays, without a link). The duplicate headings of the old `[Unreleased]` are merged, no item lost.
- The documentation told to run `install_vscode_extension.*`, removed with the `.vsix` packaging: it describes the
  `.vsix` now (`code --install-extension`, *Install from VSIX…*, `create_vsix.sh`). docs/PROGRESS.md has the
  numbers of 1.0.0.

## Constant pointers: known addresses (2026-12-15)

- `_analyse_pointer()`: a pointer whose value is a constant number gives the label `$hhhh` (no pointer value), so
  `S[3]`, `S^`, `(S + 3)^`, `S^.f` are `abs` locations (`STA $0303`), with an index `$hhhh,Y` or a hidden loop
  pointer like an array. `_label_plus()` adds the offset to such a number. -O1 treats numeric operands as volatile
  (asm_model), as for `poke()` with a constant address.
- `constsubst.subst_const()` leaves the pointer of a dereference as written: replaced by its number it lost the
  pointer type, and `x = S^` was rejected ("Cannot dereference non-pointer"). `_analyse_location` substitutes it.
- The code of all other tests, examples and benchmarks is unchanged; test pass/383 got reads, loops and a `.expect`.

## Writes to constants in the semantic analysis (2026-12-15)

- **`sema_shared.check_const_write()`**, called for every assignment and `for` variable by `validate_body_exprs()`
  (every routine, also one that is never called). `_const_storage()` follows the target through elements and fields
  to its variable; a step through a pointer (`p^`, `p^.f`, `p[i]` of a pointer value) leaves it, unless the pointer is
  made of the address of a constant (`@c`, `@c[i]`, `@c + n`). The four checks in `codegen_expr._gen_assign` (only
  the outermost name, only in called routines) are removed.
- `@c` of a const struct is allowed (`sema_expr.py`): its data are in memory like those of a const array.
- Tests fail/207–212, pass/383.

## Documentation: highlighting, indentation, structure (2026-12-15)

- `docs/assets/prism/prism-zap.js`: the words of `tokenizer.KEYWORDS` and `TYPEMOD`, the built-in functions, all
  attributes; ```` ```zap-syntax ```` for syntax forms (not compiled by check_docs.py). `prism-asm.js`: Prism's
  asm6502 with the 65C02 instructions, for ```` ```asm ````; C and Rust loaded as well. The VS Code grammar lost
  `exit`, `procx`, `funcx`.
- kramdown takes a fence right below a list item as lazy lines of the item and removes its indentation (3 columns)
  from every line: such blocks are indented into the item now. Found by comparing every code block of the website
  with the sources.
- `check_docs.py`: only ```` ```zap ```` blocks are compiled; local links must lead to an existing file and heading
  (ids as kramdown makes them); a struct completed from earlier blocks is not defined twice (the known FAIL).

## One call of gen_expr() with context flags (2026-12-15)

- **`_gen_in_context()`**: sets `assign_target_type`, `suppress_byte_return_x`, `force_word_result` (or leaves them),
  calls `gen_expr()` and restores them. Seven places had this pattern of their own (`_gen_index_value`, the byte index,
  `_gen_operand`, `_gen_low_bytes`, `_gen_own_width`, `_gen_store_value`, the truth test, the own width in
  `_gen_expr_node`); `_gen_byte_op_with_mem_operand` takes its operand like an index (`_gen_byte_value()`), arguments
  that are evaluated again behind the others go through `_gen_arg_value()`, POKE with a constant address through
  `_gen_operand()`.
- A pure refactoring: the code of all 385 tests, examples and benchmarks is the same byte for byte (without -O1 and with
  `-6502 -O1`).

## Expectations about the generated code in make tests (2026-12-15)

- **`*.expect`** next to a pass test: lines `[variants] ROUTINE =n regex` (also `>=n`, `<=n`, `*` = the whole file)
  count the lines of the generated code of a routine, without comments. `tests/run_tests.py`
  (`check_expectations()`) checks them in every variant after the memory dump; a failure is `[ASM_EXPECTATION:…]` with
  the line and the count found. Described in tests/README.md.
- **`generated_tests/volatile/check_volatile.py` became test pass/382-volatile-accesses**: the same probe programs (the
  routines of the pointer cases with the prefix `p_`, the pointers on a buffer so that the program runs), the same
  counts in `.expect`. The script was removed; the volatile checks run in `make tests` now.

## ASM blocks in the analyses of -O1 (2026-12-15)

- **Decision of the user (B)**: what an ASM block reads before it sets it keeps the value that the generated code gives
  it, with -O1 as without; the language does not promise which value that is.
- **Known blocks** (`AsmBlock.known`): only known instructions, labels of their own (`@x`), branches to them, no exit
  (`RTS`, `RTI`, `BRK`, indirect `JMP`), no `TSX` / `TXS`, balanced pushes and pulls in a block without labels. Their
  summary: `reads` (registers and flags read before they are set; behind a label nothing counts as set), `writes` (what
  they may change), `sets` (what they set for sure: the first and the last straight run; a `JSR` sets nothing for sure).
  The block stays a node that no rewrite touches; `effects()`, `needed_before()`, `Flow.exit_all`, `writes_cell()`,
  `Facts._step()` (a block without labels is stepped through), `update_uses()`, the routine summaries and the liveness
  of regopt use the summary. Example: a loop counter stays in Y across a block that does not use Y.
- Found on the way by `asmfuzz.py`: "may change" must not count as "set" for liveness (an empty block made the `CLC` in
  front of it dead); `_transfers_of_a()` looked only at instructions. `_interrupt_variables()` did not count the ASM
  blocks of handlers.
- Tests with -O1: -0.02 % code, -0.07 % cycles. Test pass/381 (blocks in loops, a block that reads A, one with its
  own loop, one with JSR, an empty one).
- `check_loops.py`: a block that touches no register lets the constant leave the loop (was: stays in it); new cases
  for a block that reads A and one with an unknown line. `smallzp.py` looks for `(_P),y` in the generated code, so a
  pointer of an included library without a place in a small zero page counts as "too small" (test 379).

## #COPY: own copies of routines for interrupt handlers (2026-12-15)

- **Decision of the user**: copies only on request. A `proc` or `func` with `#COPY` that an interrupt handler calls
  and the main program (or another handler) as well gets a copy `NAME__HANDLER` for every handler but its first
  user, with its own parameters, locals and (as code of the handler) temporaries.
- **`routine_copies.py`**: an AST pass at the start of `compile_program()`. The call graph comes from the AST;
  `@routine` makes a root of the main program (a handler's address goes into a vector). Only the code that runs for
  one handler alone is changed (the handler, routines only it reaches, the copies); a path through a shared
  routine without `#COPY` keeps the original and the warning. Deep copy of the declaration, `_NAME$` in its ASM blocks
  becomes `_COPY$`; a label or an equate there is an error (cheap local labels are fine). The source lines move.
- Errors: `#COPY` on an interrupt handler; a routine whose ASM block defines a name. The warning about shared routines
  suggests `#COPY`. Without `#COPY` in the program the pass does nothing.
- Test pass/380 (IRQ and NMI, a copy that calls a copy, an ASM block with its variable, `#asm`): without `#copy` the
  main program gets 10 wrong results; fail/205, 206. IDE grammar and README, grammar.ebnf, docs.

## memcpy / memset (2026-12-15)

- **Wrong data found**: `memcpy` with dst > src (backward copy) took the rest of the block (length mod 256) from behind
  the pointers instead of in front of them; copies with dst < src (scrolling up) were right. The pointers now go back
  by rest + 1 (`CLC / SBC len`) and Y counts rest .. 1 (16 cycles per byte instead of 18).
- **Two variants for short and long blocks, considered**: the compiler has them already; the library routines test the
  whole pages first, so a routine for blocks below 256 bytes would save only about 10 cycles per call. Faster loops
  instead: whole pages forwards unrolled 4x (16 → 13.75 cycles per byte), backward pages without `CPY #$FF`,
  memset pages unrolled 4x (11 → 8.75) and its rest backwards with `DEY / STA / BNE` (13 → 11). The scroll of
  atari_stdio (memcpy 920 + memset 40 bytes) -8.4 %; benchmark A scrolls about 477 times.
- The test of the direction: dst >= src backwards, so dst = src no longer needs its own branch; the forward part is
  first, otherwise the first branch is too far.
- `generated_tests/memblock/memcheck.py`: both directions, overlapping, lengths around 0, 255, 256, 512, fills;
  test pass/379 (the old library fails it).

## Register arguments without the stack, BENCHMARKS.md (2026-12-15)

- **`_gen_reg_args_a_last()`**: when all parameters are in registers and the computed values have no side effects
  (`_order_free()`: constants and ordinary scalar variables with operators; no call, no volatile, no port, no fixed
  address), the X / Y values come first (`… / TAX`) and the A value last: no `PHA … PLA`. The code of every value is
  checked for instructions that change a register filled before it; then it is removed and generated the old way.
- **regopt**: a symbolic value on the stack (`LDA #<v / PHA … PLA`) is loaded again with the spelling of an immediate
  of the segment (`_immediate_spelling()`). -0.11 % code (65C02), -0.27 % (6502) with -O1; `asmfuzz.py` finds a
  wrong spelling at once. Test pass/378.
- **benchmarks/BENCHMARKS.md**: values from the comments of benchmarks.zap, the factor is the time of Action! divided by
  the time of ZAP! (total 2.05x, 1.55x to 12.85x per test); README.md and docs/index.md said "~44% faster".

## Push and pull, COPY_BYTES16, flags across labels (2026-12-15)

- **regopt**: `PLr` together with its `PHr` goes when the register holds the same value again (value numbers) and
  N/Z of the pull are not needed; a pull of a number becomes `LDr #n`. `_matching_push()` looks for the push in the
  same straight code: pushes and pulls in between balance, a call, a jump, a branch (the other path finds the byte on
  the stack), `TSX` or `TXS` end the search. -0.20 % code (65C02), -0.09 % (6502) with -O1; `block-copies` -1541 cycles.
  `asmfuzz.py` generates a branch between a push and its pull (both paths pull); without the stop at branches 90 of
  3000 programs are wrong.
- **COPY_BYTES16** counts the rest in X itself (18 cycles per byte), whatever LoopPass decides about X.
- **Flags across labels**, tried and dropped: the carry behind labels that only BCC / BCS reach. Another segment of the
  same round can delete or replace the branch and the CMP / SEC in front of it (18 of 30 000 `asmfuzz.py` programs
  wrong); with the carry live at such labels it costs as much as it gains. Values in registers and variables are
  carried across labels by `asm_flow.Facts` already.

## Flags behind branches, WORD loop tests, SWITCH bodies (2026-12-15)

- **regopt `_transfer()`**: the next instruction of a segment follows a branch that was not taken: behind `BCC` the
  carry is 1, behind `BCS` 0, behind `BNE` the value that N and Z come from is 0, in every register and variable that
  holds it (not with the decimal mode: Z of the NMOS 6502 is not valid there). -0.06 % code (65C02), -0.17 % (6502)
  with -O1. `asmfuzz.py` finds a swapped carry and BEQ instead of BNE at once. COPY_BYTES16 now leaves X to its
  callers (a heuristic of LoopPass); its loop for the rest is 3 cycles slower per byte (`block-copies` +160 cycles).
- **`_emit_loop_test()`**: in the condition of WHILE, REPEAT and FOR with a step two WORD variables are compared high
  bytes first: 9 cycles while the high bytes differ, 19 on the last page, instead of 15 always; from 256 passes it is
  always faster. Not for pointers, which mostly stay in one page (`136-pointer-math` was 44 cycles slower). With -O1
  the bound often stays in a register: `CPX n+1 / BCC body`. Test 104 -312 cycles; pass/377.
- **`_movable_cases()`**: the body of the case tested last follows the chain when nothing falls into it and it does
  not fall into the next one (break, return, continue); the order of the tests stays. A first version tested the
  first case last instead, which would have made the first (often the most frequent) case the slowest one.
- **Found by `switchcombo.py`** (older than the jump tables): `BNE` over the tests of a group of a WORD / LONG selector
  was more than 127 bytes long with about 20 values; `_emit_far_branch()`. Test pass/374 has both cases.
- Benchmark `test_e()` (1899 primes): correct, the sieve counts the odd primes up to 16385, the calculator the primes
  up to 8192 (1028).

## LONG values without MATH0 as a temporary (2026-12-15)

- **`BytePlace`** (codegen_expr.py): bytes that no expression names, as the destination of `_try_wide_assign()`:
  `MATH0` for a LONG return value (`return x + 1` was a copy into MATH0 and MATH1 and `JMP ADD32`), the parameter
  for a LONG argument (`put(a + b)`: MATH0, `ADD32`, copy). Deferred arguments (a later argument calls something)
  are handled before, as for copies.
- **Small arrays with a constant index** (`la[2] += 1`, `la[2] <<= 2`): `_gen_indexed_array_store()` went straight to
  MATH0; it asks `_try_wide_assign()` first now, as with a variable index.
- **Shifts in place with an index**: `la[k] = la[k] << 1` → `ASL la,X / ROL la+1,X …` (`ROL abs,Y` does not exist):
  `_setup_wide_indices(first="X")` for one index; the source and the destination are compared by `expr_key`
  (the two `la[k]` are different nodes).
- Tests: without -O1 -1.1 % code, with -O1 -0.8 % code, -0.08 % cycles; no test got worse. Test pass/375.
- **Found by `smallzp.py`** (error of the jump tables): the trial generation of `_measure_temporaries()` (small zero
  page, interrupt handlers) left its tables in `jump_tables`; it restores the list now like the other state.
  Test pass/376 (a table in an interrupt handler: the committed version cannot assemble it); `switchcombo.py` has a
  fifth variant, `-O1 -ZPSTART 205`, which finds it, too.
- What stays: the result of a call is copied from MATH0; a nested expression (`x & m | a`) goes through MATH1.

## Ranges in SWITCH (2026-12-15)

- **`_case_ranges()`**: 3 or more consecutive values with the same case label are one test, `SBC #first / CMP #n /
  BCS next` (7 bytes, 8 cycles instead of 4 per value). A is not restored: the following tests compare with values
  shifted by the same amount; behind a range the carry is set (no `SEC`), a range from the current shift needs no
  `SBC`. In a WORD group A is used only up to its end, LONG groups load it again.
- `switchcombo.py`: cases with consecutive values (40 % of the switches). Test pass/374 (characters, edges 253–255 and
  0–2 with fall-through, WORD groups); no other test has such a range.

## regopt: results that are a symbolic operand (2026-12-15)

- `LDA #$01 / ASL A / TAY / LDA #$00 / ADC #>_W` stayed: `ASL A` is folded only when its carry is not needed, and the
  `ADC` gave `#>_W`, which `_known_result()` did not write (only numbers). Now a result equal to the operand of the
  instruction itself is written with that operand (`LDA #>_W`); then the rest follows: `LDY #$02 / LDA #>_W`.
- Tests with `-O1`: -0.09 % code. `asmfuzz.py`: immediates are sometimes parts of addresses (`#<_ARR`), whose value
  regopt does not know; a wrong version of the rule is found at once.

## Jump tables for SWITCH (2026-12-15)

- **`_gen_jump_table()`**: from 8 values whose low bytes are close, 14 on the 6502 (a chain costs about 2 cycles per
  value on average, the table 18 or 31); at most 128 entries, not longer than the shortest chain (2 bytes per entry +
  15 or 25 ≤ 4 per value + 3); BYTE selectors and every group of a WORD / LONG
  selector with the same high bytes. `SEC / SBC #first / CMP #n / BCS miss / ASL A / TAX / JMP (table,X)`, on the
  6502 `LDA table,X / STA TMP0 / LDA table+1,X / STA TMP0+1 / JMP (TMP0)`. Gaps go to `default` (or behind the switch,
  or to the next group). The tables are written behind the constant data.
- **Found with it**: three passes removed `__ZAP_` labels that only a table mentions, each with its own idea of a
  reference. `label_cleanup.label_references()` is the only rule now: every name in an operand. The code of all
  other tests is unchanged. For regopt a case label is entered from anywhere (it is in `.word`), `JMP (table,X)`
  leaves to an unknown place: everything is live in front of it, and the callers of the routine know nothing about
  what it keeps (it is `odd` in its summary).
- `switchcombo.py`: random switches (close, far apart, across a high byte, default in the middle, fall-through,
  every selector type and form) against a model. Test pass/373.

## Large arrays outside of loops (2026-12-15)

- **`_gen_split_index()`**: label + index × size with elements of 1, 2, 4 or 8 bytes. Y keeps the low byte of
  index × size (a multiple of the size, so Y + k does not overflow), TMP0 = label + offset + the high byte (`yind`).
  `byte` index × 2: `ASL A / TAY / LDA #0 / ADC #>a`; × 4, × 8 with the index in memory: the high byte by `ROL A` through
  the carry; `word` index × 2 in memory: `ASL A / TAY / LDA i+1 / ROL A`; `byte` index into bytes: `label,Y`.
  Not for a `word` index into bytes (one cycle slower: `STA (TMP0),Y` takes 6), nor for 4 and 8 bytes with an index
  that has to be computed.
- Byte-wise code (`_prepare_operands()`): only with an index variable, whose Y is known to `_index_reg_holds()`; the
  walker of `_place_operands()` uses its scale. `_init_pointer()` of loops asks for a whole address.
- Tests with `-O1`: -0.47 % size, -0.03 % cycles; the largest increase 10 cycles (an index known only to regopt,
  which does not fold `ASL A`). `indexcombo.py`: a third index value, 201 (a `byte` index whose offset has a high
  byte). Test pass/372.

## Pointers returned by functions (2026-12-15)

- `f()^`, `f()[i]`, `(f() + n)^`, `f()^.field` read and write: a call that returns a pointer is an address (`ExprKind.ADDR`) like a
  pointer variable; `f()[i]` means `(f() + i)^` (`pointer_subscript()`, `_is_pointer_element()`). The code was there already
  (`_analyse_pointer()` evaluates any pointer expression, indices first); compound assignment calls the function once.
- Parser: an assignment target may start with a call (`parse_lvalue()`); the three copies of the argument list are one
  (`_parse_call_args()`). `f() = x` → "Left side of assignment is not assignable".
- The code of all other tests, examples and benchmarks is unchanged. `ptrcombo.py`: 4 sources and 2 targets with calls.
- Tests pass/371, fail/203, 204.

## Addresses of everything (2026-12-14)

- **Decisions of the user**: `@` gives the address of any object. The address of data keeps the type of the element (`@wa + 1` is the next
  element), `@proc` and `@func` are plain words; a routine whose address is used can be called from anywhere.
- **`_static_address()`**: all addresses that the linker can compute, with constant sums and distances. They are immediate operands
  (`_wide_operand_bytes()`) and data (`_linker_constant()`: `const word t[2] = {@arr, @vbi}`, also in structs and initialized arrays).
- **Routines**: not pruned (`on_unary` in `_make_global_callbacks()`), own storage for their locals and for what they call
  (`WriteAnalysis.called_from_anywhere`), their writes count for every routine with an ASM block. `asm_flow` already knew labels whose address is used.
- **Found with it, wrong data**: initializers of global constant arrays were evaluated in the scope of the routine that used them first, those of
  static locals in the global scope. `CodeGen.scope()`.
- Errors in constant data are reported at the wrong value, not at the statement that uses the data.
- Tests pass/367 (vectors, tables and calls through them, with interrupts), 368, 369, fail/197–202.

## -O1 behind ASM blocks (2026-12-14)

- **Proposal of the user**: `sta _ASCII_TO_SCREEN$CH / ; ASM_BLOCK_END / LDA _ASCII_TO_SCREEN$CH`: the load is not needed. `AsmBlock.tail` are the
  instructions behind the last label of a block; `Facts._step()` follows them, so registers and variables are known behind the block. A block with a
  macro, data or a directive: nothing is known. The block itself is not changed.
- **`; ZAP_EXPORTS`** lists only what can be called from outside: `#KEEP`, `#EXPORT`, and everything exported when a module is checked alone.
  All exported names of modules used to count, although the output is one file without `.export`; their flags and registers
  had to be kept for unknown callers. Tests with `-O1`: -0.5 % size, -1.5 % cycles; BIOS 609 → 573 lines.
- `asmfuzz.py`: ten more blocks, a load of what the block stored behind them; two errors put in on purpose are found.

## Compound assignment evaluates its target once (2026-12-14)

- **Decision of the user**: `a[f()] += 1` calls `f()` once, like in C (it was documented as two calls).
- **`compound_assign.py`**: a pass over the AST in front of the liveness analysis. It recognises `lhs op= e` by the identity of `lhs` on both
  sides and stores values that could differ the second time in hidden local variables (`_ONCE_n`): calls, `PEEK`, volatile variables, and
  variables, elements and pointers that a routine called by `e` may change (`WriteAnalysis.may_write()`). Ordinary targets get the same code as before.
- **Found with it, wrong code**: `a[i] += g()`, when `g()` changes the global `i`, read one element and wrote another one.
- Not a whole index is stored but the values in it: `T = f() + 40` would be computed in 8 bits, `wa[T + 40]` in 16.
- `storecombo.py` checks one call and has 17 targets whose index or pointer the right side moves; test pass/366; 296–301 regenerated.

## An index is BYTE or WORD (2026-12-14)

- **Decision of the user**: a LONG index makes no sense on this CPU; BYTE and WORD indices are handled differently (a WORD index
  always counts with 16 bits, also for a small array; the shortcut with its low byte was rejected).
- **`ExprTypeChecker._check_index_type()`**: a LONG value, a pointer or a struct in `[ ]` is an error, also for `p[i]`, `h.p[i]` and
  every dimension. The last two used to be accepted and indexed with an address. Constants are judged by their value
  (`const long N = 5`, `arr[N]`). The offset of a pointer (`p + l`, `p += l`) follows the same rule (second decision, `_check_not_long()`).
- **`arr[loww(l)]`** is the replacement. `codegen_loops._split()` looks into `LOWW()` (in 16 bits it is the same value), so loops with a
  LONG counter have the same code as before with `arr[l]` (test 351: equal in all 4 variants).
- **`_expr_has_calls()`**: `LOW`, `HIGH`, `LOWW`, `HIGHW`, `SIZEOF` (`ast_walker.PART_BUILTINS`) are not calls; values went through `MATH0` or the stack.
- **Bounds of arrays**: `ExprTypeChecker._constant()` evaluates the index with `const_literal()`, so named constants, enum members and
  `SIZEOF()` are checked like numbers. The messages count the dimensions from 0 (decision of the user). Tests fail/194–196.
- **`_gen_low_bytes()`** is the only place where a value is narrowed (WORD and LONG): `LOW(l + w)`, `b = (w + 1) & 3`, `b = w * 5` compute
  only the bytes that are needed (it existed for LONG indices). **`_gen_memory_part()`** reads one byte or word of a value in memory for
  `LOW` / `HIGH` / `LOWW` / `HIGHW`. Found with it: `LOW(arr)` gave the content instead of the address. New matrix
  `combo.py --parts` (`LOW` / `HIGH` / `LOWW` / `HIGHW` of 205 expressions), tests pass/362, 364.
- **`_multiply_steps()`**: cheapest sequence of shifts, additions and subtractions for a product with a constant, one rule for "no
  routine needed" (`_multiplies_inline()`), constants on the left side (`constant_factor_right()`). New matrix `mulcombo.py`.
- **`_gen_short_struct_copy()`**: structs of up to 6 bytes in small arrays, test pass/365. `jump_threading`: branches to the next
  instruction are removed in all variants.
- `make.bat tests` calls `tests/run_tests.py` (its own copy of the runner, 485 lines, is gone; not tried on Windows yet).
- Measured on the 331 tests that existed before (size / cycles of all): 65C02 -3.0 / -3.4 %, `-O1` -2.3 / -3.2 %, 6502 -3.3 / -3.4 %, `-O1`
  -2.2 / -3.2 %; no test is slower.
- **`_stepped_index()`**: `arr[i + 1]` … `arr[i - 3]` in small arrays is `LDY i / INY` and leaves A alone (no `PHA / PLA`); the same for
  `arr[low(w)]` and an index that is a fixed element or a field (`_index_operand()`). Test pass/363, more forms in `indexcombo.py`.
- **GitHub Actions**: tests 347 and 359 failed there because the published simulator knew no interrupts; the user published the new one, the
  workflow passes. `run_tests.py` says now when the simulator is too old.
- `tests/run_tests.py` works on Windows (confirmed by the user 2026-12-14): its own interpreter instead of `python3`, end of line, UTF-8.
- `indexcombo.py` and `loopfuzz.py` write LONG values with `loww()`. Tests pass/361, fail/185–193.

## Parallel tests, word counters and ten more items of ToDo.md (2026-12-13)

- **`tests/run_tests.py`** replaces the shell loops in the `Makefile`: as many tests at the same time as there are CPUs (`JOBS=n`),
  8 min 41 s → 1 min 37 s. Same output and report; compared with the old runner: 509 results and the size and cycles of 1 276
  programs are equal. New: `make test` accepts several directories, patterns and fail tests, a wrong name is an error, the
  message of a fail test is compared in all 4 variants, the output of the failed stage is printed.
- **WORD counter in X** (`asm_flow._find_counter()`): when A = i is needed at the beginning of every pass, `TXA` goes there, and
  the high byte is compared in A. A counter that is only loaded goes to X as well (`loads=True`, the last choice).
- **Global FOR variables count down** (`WriteAnalysis.is_private()`).
- **`regopt.py`** computes with known values (`_sum()`, `_shift()`, `_known_result()`), `CMP` → `CPX` when X holds the same value.
  Not in programs with `SED`: in the decimal mode ADC and SBC have other results.
- **One path for comparisons** of 8 and 16 bits (`_emit_narrow_compare()`, 760 lines less). **Found first: wrong code.** The left side of
  `f(a) + 1 < g(b) + 1` waited in `MATH_STACK` while `g` was called, and `g` can use the same place. It was found by reading
  the code; no matrix had a function with such a comparison as an operand.
- **One path for copies of blocks** (`_emit_block_copy()`), the routine `COPY_BYTES` is gone.
- **Byte by byte**: values behind pointers (`_pointed_bytes()`), elements of large arrays (`_prepare_operands()`), constant shifts and powers
  of two (`_emit_shifted_bytes()`), BYTE operands with a LONG target. Two traps on the way: a local variable can have the same place
  in memory as the pointer that is read for the last time (test 103), and the shift of a narrowed value (test 360).
- **Interrupt handlers**: `InterruptContexts.private_labels()`, `WriteAnalysis.one_context`; `RTI` restores the flags.
- `_can_read_late()` asks `may_write()`: `global + f()` needs no stack when `f` does not change the variable.
- **Short branches** (question of the user): only 13 of some thousand branches over a `JMP` could be short ones, because the sizes are estimated;
  new is `BRA` for near jumps on the 65C02.

Measured on the 319 tests that existed before (size / cycles of all / mean of the tests): 65C02 -3.5 / -1.1 / -3.8 %, `-O1` -6.5 / -1.9 / -8.2 %, 6502
-2.8 / -1.1 / -3.7 %, `-O1` -6.1 / -1.7 / -8.1 %. Slower: 104 (`while i <= n` with two `word` variables, 12 %: the new comparison takes 15
cycles always, the old one 9 or 19; it is 4 bytes shorter), 3 others by at most 4 %.

Tests: pass/354–360; `asmfuzz.py` with the flag V, `ROR`, known sums and shifts. 12 deliberate errors in the new rules: 10 are found, the other
two do not change results.

Verification, 0 differences at the end: `make tests` 330 pass + 190 fail, `ptrcombo.py` 27 520, `storecombo.py` 38 376, `cmpcombo.py` 12 960,
`argcombo.py` 18 288 calls, `combo.py` 23 484 + 298 800 (`--leaves`) + 7 380 + 250 312 (`--const`), `mathcheck.py` 325 620, `indexcombo.py` 89 424,
`loopfuzz.py` 1 200 programs, `loopmix.py` 936, `asmfuzz.py` 220 000, `fuzz.py` 700, `irqfuzz.py` 260 programs with 426 002 interrupts,
`smallzp.py` 3 290 runs. The tools find the repository from their own place now (four of them had a fixed path).

## Small arrays with a BYTE index in loops (2026-12-13)

- **`codegen_loops.py`**: `_plan_small()` gives arrays up to 256 bytes a hidden offset `i * size` (a `LoopOffset` without a
  pointer), when the estimate in `_gain_of_offset()` is positive. Without `-O1` this holds only for sizes that are not a power
  of two or for several products per pass; with `-O1` the offset stays in Y when at most one more index is used. That one
  gets X (`use_x()`). `split_index()`: `arr[i + 1]` → `arr+1,Y` when the limits of the FOR variable exclude a carry.
- Hidden offsets are optional now like the hidden pointers: without a place in zero page they are not used.
- **`asm_flow.py`**: `_add_in_register()` accepts `TYA / CLC / ADC #n / STA o` and steps longer than 4 (`TAY / STY o`);
  `_decided()` takes a known test away also when the body needs the register that the test loads.
  WORD loops gain as well: `for i = 0 to 100 / wa[i] = 0` with `word i` 27 → 19 cycles per pass.
- **How it was decided**: 28 statements, alone and in pairs, in five kinds of loops (2 170 loops with `-O1`), old against new
  version, memory compared. The first version was slower in 12 of 140 loops; the rules above come from these cases.
  Now: single statements 11.7 % fewer cycles and none slower, pairs 8.1 %, 10 of 2 030 slower (at most 4 cycles per pass).
  Without `-O1` 4.0 to 4.4 % fewer, none slower. The size stays the same (-2.6 and +0.7 bytes per program).
- **Tests**: 353; `asmfuzz.py` makes loops with an offset of their own and tests that change the loaded value,
  `loopfuzz.py` uses small arrays in the directed loops. Deliberate errors in the new rules are found.
- **Simulator** (own repository): the tables of instructions and cycles are built once, not for every instruction:
  31 times faster, the output of 1 272 programs is the same.

Verification, 0 differences at the end: `make tests` 319 pass + 190 fail, `asmfuzz.py` 180 000 programs, `loopfuzz.py` 2 800, `loopmix.py` 936,
`storecombo.py` 38 376 results, `indexcombo.py` 89 424, `combo.py` 23 484 + 298 800 (`--leaves`) + 7 380, `cmpcombo.py` 12 960, `argcombo.py`
18 288 calls, `ptrcombo.py` 27 520, `smallzp.py` 3 180 runs, `irqfuzz.py` 300 programs with 490 998 interrupts, `fuzz.py` 500.

## Loops with LONG counters; LONG as an index (2026-12-13)

- **Found first: a LONG index gave a wrong address** (`arr[l]`, `p[l]`, `(p + l)^`, `@arr[l]`, fields, dimensions), in all
  versions back to April. The value was in `MATH0`, but the address was computed from A / X. No test had a LONG index.
  Corrected in one place: `_gen_operand()` leaves the low bytes of a LONG value in A / X (`_gen_low_bytes()`; `+ - & | ^`
  in 16 bits, anything that depends on the high bytes in 32).
- **`codegen_loops.py`**: LONG variables can be counters. `ForRange.span` says how many low bytes of the variable can
  change; the step, the test for the end and the countdown work only with them. All constant steps use the test
  `i != last value`, not only 1 and -1. A WORD counter with a LONG end has the short test, too.
- **`CodeGen._emit_step()`**: the only generator of `variable += one byte`, instead of four (loops, WORD, pointers, LONG).
  `l += 5` used to call `ADD32`. With it an error went away: `p += 3` over more than 255 bytes was `ADC #$132`.
- **`_emit_wide_compare_ops()`**: high bytes that are 0 on one side are tested together (`LDA / ORA / BNE`);
  `a > c` is `a >= c + 1`.
- **Tests**: `indexcombo.py` (new: 22 356 combinations of index form, place and use), `loopfuzz.py` with LONG variables in two of
  three programs, 350–352 in the suite. Errors put into the new code on purpose: `loopfuzz.py` finds the common ones; the five rare
  ones (end at a multiple of 65536, countdown over three bytes, WORD counter with an end above 65535 …) are in test 351.

| Loop, cycles with `-O1` | LONG before | LONG now | WORD |
| --- | --- | --- | --- |
| `for i = 0 to 1000 / big[i] = 7` | 69 523 | 14 100 | 14 100 |
| `for i = 0 to 500 / wa[i] = 0` | 49 269 | 11 075 | 11 075 |
| `while i < 500 / wa[i] = wa[i + 1] / i += 1` | 118 268 | 25 120 | 21 824 |
| `for i = 600 to 0 step -1 / big[i] ^= 1` | 53 038 | 12 677 | 12 677 |
| `for i = 0 to n / sum += i` (n LONG, 1000) | 153 544 | 139 104 | 133 076 |

Verification, 0 differences at the end: `make tests` 318 pass + 190 fail (351 was extended afterwards and run alone in all variants),
`indexcombo.py` 89 424 results, `loopfuzz.py` 2 000 programs, `loopmix.py` 936, `cmpcombo.py` 12 960 comparisons, `storecombo.py` 38 376,
`combo.py` 23 484 and 3 × 7 380 truth values, `ptrcombo.py` 27 520, `irqfuzz.py` 250 programs with 408 016 interrupts, `smallzp.py`
3 170 runs. The other tests need 0.07 % fewer cycles; with `-O1` only test 259 is slower (4 cycles, see ToDo.md).

## `__MATH_STACK` only as large as needed (2026-12-13)

- **`codegen_expr.py`**: `_detect_temp_usage()` returns the temporaries of a context with their sizes; the size of
  `MATH_STACK` is the highest offset in the generated code (`_math_stack_size()`). It used to take 32 bytes
  once for the main program and once for every interrupt handler; 4 bytes are enough for all older tests.
  The limit (8 slots) is the same, `_math_stack_reserve()` checks it in one place with one message.
- **One table of temporaries** (`interrupts.TEMPS`: name → bytes) instead of five, two of them with `TMP6`–`TMP15`,
  which do not exist.
- **Errors found on the way** (both only with a small zero page):
  - `#ZP` variables were refused although there was room ("only -19 bytes free"): the error came before the
    needed temporaries were measured;
  - a program without any temporaries got no variable into zero page: the measured result "nothing" was not used.
- **`Makefile`**: pass tests can have a `.flags` file, as `make.bat` and the fail tests (and as `tests/README.md` says).
- Test fail/storage-zp-overflow-forced: `-ZPSTART 254` as in its comment; with 205 its 4 bytes fit now.

All tests with 6 sets of options (1 878 compilations): 1 806 bytes of zero page less, 4 compilations more fit. Test 347:
92 bytes instead of 120.

Verification: `make tests` 315 pass + 190 fail (new: 348, 349, 183, 184). The instructions of all tests, examples, benchmarks
and of the BIOS are the same as before (697 compilations), only the reserved memory differs. No access outside of
the reserved bytes in 2 742 compilations (tests and programs of the matrices). `smallzp.py` 3 140 runs, `irqfuzz.py`
300 programs with 487 321 interrupts, `fuzz.py` 400 and `combo.py` 23 484 results without a difference. A stack that
is one byte too small is noticed by tests 347 and 348.

## Warning for `RTS` / `JMP` in `#INTERRUPT`, tests with real interrupts (2026-12-13)

- **`parser.py`**, **`write_analysis.find_exits()`**: an ASM block that leaves a procedure with `#INTERRUPT` by `RTS`, or by
  `JMP` to something that is not a label in the blocks of the procedure, gives a warning (decision of the
  user: no error, the `RTS` can belong to a subroutine of the block; then it is not reported). All blocks of the
  procedure are looked at together, at its end. Not for `#interrupt #asm`. `JMP label;comment` without a
  space is read correctly.
- **Simulator** (`~/src/6502_cmd_line_simulator`, own repository): `irq` and `nmi` in the `.json` file, `--irq` and `--nmi` on
  the command line. Every request is accepted exactly once, a request that was never accepted is an error.
- **Test 347**: both kinds of handlers with LONG arithmetic, calls, loops and structs, 12 IRQ and 9 NMI during
  calculations of the main program, results computed in Python. It needs the new simulator; with the old one
  it ends at `max_cycles`. Temporaries shared on purpose between the contexts: 14 of 22 cases are found, the rest
  (`TMP1`, NMI against the main program) needs the random moments of `irqfuzz.py`.
- The first version of the test had wrong results, because an NMI came during the NMI handler (192 runs: 68 wrong,
  all of them with such an overlap; 124 without it, all correct). Locals are static, so this cannot work; it is now
  described in ADVANCED_TOPICS.

Verification: `make tests` 313 pass + 188 fail (new: 347, 182). The code of all other tests (1 248 files), of the examples, of the
benchmarks and of the BIOS is the same as before.

## `#INTERRUPT`: interrupt handlers in ZAP (2026-12-13)

- **`proc vbi() #interrupt`**: the body is ordinary ZAP. The compiler saves the registers, `RETURN` jumps to the
  common end, which restores them and ends with `RTI`. `#KEEP` is implied. Errors: `RTI` in an ASM block of the
  body (decision of the user), parameters, `func`, `main()`, constructor, a call in ZAP or with `JSR`.
- **`#interrupt #asm`**: the body stays verbatim (and may end with `rti`, `rts` or `jmp`); the modifier only
  says that it runs in an interrupt. Handlers without the modifier are still recognised by `RTI`.
- **Which registers** (`interrupts.py`): `changed_registers()` reads the generated body; a call counts as "all".
  After the optimisation `save_fewer_registers()` decides again from the final code, where the changes of
  the called routines are known. `ticks += 1` saves nothing, a call of a small procedure often only A.
  The 6502 gets `CLD` when the handler adds or calls something (`printb` works in decimal mode, the 65C02
  clears D itself).
- **`parser.py`**: `_parse_routine_modifiers()` instead of two copies. **`sema_proc.py`**: `_stmt_error()` instead of
  two copies, `check_calls()` also for functions.
- **Found on the way**: calls of procedures inside functions were not checked at all (unknown name,
  superfluous arguments); `return 5` in a procedure → "Unknown type: None" at 1:1; a macro in an ASM block
  counted as 3 bytes, so a branch over the block could be out of range.
- `irqfuzz.py`: three kinds of handlers (assembler, `#interrupt` with calls, `#interrupt` alone), a third handler
  that changes few registers, and every `RTI` must give back A, X and Y. Five errors put into the new code
  on purpose: all are found by `irqfuzz.py` or test 346.

Verification: `make tests` 312 pass + 187 fail (new: 346, 173–181); `irqfuzz.py` 400 programs with 655 671 interrupts and
`asmfuzz.py` 20 000 programs without a difference. The code of all other programs (tests, examples, benchmarks;
1 376 compilations) and of the BIOS is the same as before, byte by byte, so the matrices were not repeated.

## Small items found during the work on loops and interrupts (2026-12-13)

- **`regopt.py`**: `_load_where_needed()`: `LDA m / … / TAY` → `LDY m`, also with `STA v` in between
  (proposal of the user); `CMP m`, `ADC m`, `AND m` … with a known value of m → immediate operand;
  a comparison of two known values sets N, Z and C.
- **`compiler_pipeline`**: regopt and the control-flow passes alternate until nothing changes. They used to
  stop after 6 rounds, and a chain of known conditions kept the rest of the program unoptimised
  (test 258 needs 17 rounds; 10 of 620 compilations needed more than 6).
- **Zero page**: `prioritize_for_zeropage()` replaces `prioritize_locals_to_zp()`, which never counted
  anything; `place_in_zeropage()` measures the temporaries on trial instead of reserving 50 bytes;
  pointers with a shared slot are counted once; hidden loop pointers without a place take no memory;
  pointers used as `(_NAME),y` in ASM blocks come first. With `-ZPSTART 225` a program with 31 bytes of
  zero page used 8 of them, now 29.
- **`codegen_expr.py`**: elements of 2 and 4 bytes are compared byte by byte (`_walk()` moves Y up and down);
  `ws[b] = wt[b]` loads the index once; `gen_vars()` (a second, unused copy, 422 lines) removed.
- **`codegen_loops.py`**: a computed base address goes directly into the hidden pointer.
- **Invalid assembly in loops over WORD arrays** (an error of the previous steps, found by `loopfuzz.py` in 2 of
  1 500 programs): in `wb[c + d] = ta[c].x | wa[c]` two elements need `(pointer),Y` with different
  offsets; `_place_operands()` did not notice it when another element had the offset of the second
  one in X, and the internal operand `(p)@(…)` got into the code. Test 345.
- **`generated_tests/flow/loopmix.py`** (new): every combination of 12 kinds of elements in four statements
  with BYTE and WORD counters. The first version found nothing in the previous compiler, because
  all its arrays stayed in one page; now 34 of the first 450 programs fail there.
- **`parser.py`**: one `_is_declaration_start()`: a variable named like a type can be assigned in the first
  statement.
- **`dce.py`** keeps source positions and looks into FOR bodies; the warning about a recursive call works
  also in conditions.
- **Documentation**: values longer than one byte shared with an interrupt handler, order of zero page.

All tests against the state before: size −1.39 % (65C02) / −1.42 % (6502) with -O1 and −0.04 % without it, cycles −0.34 % / −0.38 % and −0.07 %;
no test is larger or slower.

Verification, 0 differences at the end:

- `make tests` 311 pass + 178 fail (new: 344, 345); `asmfuzz.py` 120 000 + 30 000, `fuzz.py` 1 500, `irqfuzz.py` 80
  programs with 136 471 interrupts, `loopfuzz.py` 1 500 (2 wrong, see above) and 1 200 after the correction,
  `loopmix.py` 936 programs, `smallzp.py` 3 090 runs, `far.py` 4 105
- combo 23 484, leaves 5 × 29 880, const 19 064, truth 7 380, storecombo 38 376, ptrcombo 28 256, argcombo
  179 136, cmpcombo 12 960 × 4; examples 132 builds; the BIOS has the same size as before
- repeated after the correction of the loops: `irqfuzz.py` 60, `smallzp.py` 3 100 runs, `fuzz.py` 500, `cmpcombo.py`
  completely; not run: `--const` in all contexts, `mathcheck.py`

## Code that runs in interrupts has its own memory (2026-12-13)

A ZAP procedure called from an interrupt handler shared slots of local variables, `__TMP0` … `__MATH1`
and the runtime routines with the interrupted program.

- **`interrupts.py`** (new): contexts (main program; every handler with what it calls), names of their
  temporaries and runtime routines. A handler ends with `RTI` or jumps to the operating system and is
  never called (`JSR` or a call in ZAP; `lda #<_HANDLER` only mentions it). Handlers are separated from
  each other, too: an NMI can interrupt an IRQ.
- **`compiler_pipeline`**: no slots shared by different contexts; warning when a routine that writes its
  variables or temporaries is called from two of them.
- **`codegen_expr`**: `gen_routine()`, `use_context()`, `measure_contexts()`, `_long_results()`; one set of
  runtime routines per context. `_detect_temp_usage()` works with names of a context.
- Decision of the user: own sets instead of saving the temporaries in the handler.

Verification: `generated_tests/flow/irqfuzz.py` (new) runs programs in an emulator and interrupts them at
random instructions: 320 programs × 4 variants, 558 111 interrupts, 0 differences in the results of
the main program and of two handlers (the previous compiler: 0 of 10 programs correct, some crash).
Programs without handlers: the code of 682 compilations and of the BIOS is the same, byte by byte.
`make tests` 309 + 178 (new: 343).

## Loops over arrays of WORD, LONG and small structs (2026-12-13)

- **`LoopOffset`** (`codegen_loops.py`): for elements of 2, 4, 8 … 128 bytes the low byte of `i * size` is kept
  in a hidden BYTE variable (`FOR_OFS_n`) and is the index in Y; the pointers hold pages. One step per
  pass serves all arrays with the same element size (`_use_offsets`, `_init_offset`, `_add_to_offset`).
  No pointer at all when the used part of the array is in one page: `label,Y`.
- **`codegen_expr.py`**: `_location_byte()` is the only place that moves Y between the bytes of a value;
  copies, `+ - & | ^` and tests for zero of such elements work byte by byte (`_place_operands`,
  `_next_byte`), also `(p + i)^`.
- **`_gen_countdown`**: a FOR loop whose generated body does not mention the variable counts the
  remaining passes (`DEC i / BNE`), BYTE and WORD, also with the end in a variable.
- **`asm_flow.py`**: facts "register = variable + n"; `LDA o / CLC / ADC #2 / STA o` → `INY / STY o`
  (`_add_in_register`), a step down with a borrow (`_borrow_in_register`), `LDY i` → `INY` (`_load_by_step`);
  `INC` / `DEC` no longer forget a known constant; `DEC i / BNE` as a counter in a free register.

| 300 passes (6502, -O1) | Before | Now |
| --- | --- | --- |
| `wa[i] = 0` | 11 477 | 6 676 (−42 %) |
| `wa[i] = wb[i]` | 20 505 | 9 694 (−53 %) |
| `s += wa[i]` | 17 482 | 10 280 (−41 %) |
| `wa[i] = wb[i] + wc[i]` | 36 125 | 13 314 (−63 %) |
| `wa[i] = i` | 13 580 | 10 582 (−22 %) |
| `la[i] = 0` (LONG) | 16 318 | 11 512 (−29 %) |
| `for i = 299 to 0 step -1 / wa[i] = 1` | 13 232 | 9 044 (−32 %) |
| `for i = 0 to 1000 / n += 3` | 23 059 | 19 055 (−17 %) |

All tests: cycles −5.6 % (65C02) / −6.1 % (6502) with -O1, −4.6 % without it; size −0.2 % / ±0.

Verification on the final version, 0 differences:

- `make tests` 308 pass + 178 fail (new: 342); asmfuzz 200 000 (a new generator for the steps of an
  offset), fuzz 1 483 programs; combo 23 484, leaves 5 × 29 880, storecombo 38 376, ptrcombo 28 256,
  const 19 064, truth 7 380, argcombo 179 136, cmpcombo 12 960 × 4; `far.py` 4 105; examples 132 builds.
  Not repeated: `--const` in all contexts, `mathcheck.py`.
- `loopfuzz.py`: 2 500 + 2 500 programs. The first 2 500 said little: of 12 errors put into the new code on
  purpose the test missed 8. Now every second program consists of directed loops (beginning, length
  and step around the ends of pages, all element sizes, ends in variables). 9 of the 12 are found;
  two only make the code slower (not wrong), the last one (partly overlapping fields of a union) is
  covered by test 342.

## WHILE loops tested at the end (2026-12-13)

- **`LoopCodegen.gen_while`**: `JMP test / body / test: negated condition → end, else → body`, the
  shape of FOR. `continue` goes to the test. `while 0` emits nothing. The label `while_body` is now
  the target of a backward branch, so it was taken out of `_FWD_ONLY_LABEL_RE`.
- **`LoopPass._known_tests`** (-O1): the `JMP test` of `i = 0 / while i < 10` is omitted, because the
  result of the first test follows from known values. Only when the jump then disappears or
  the whole loop is skipped: a second way into the middle of a loop made the code worse. It is
  the last step, because the others need the test behind the entry of the loop.
- **`CodeGen._simpler_relation`**: `x <= K` → `x < K + 1`, `x > K` → `x >= K + 1`, `x < 1` → `x == 0`, for all
  types when the new constant fits into the width of x; not for a WORD and a multiple of 256.
- **Superfluous stores** across labels (`LoopPass._redundant_loads`): the variable has the value on
  all paths. Not for parameters and locals of another procedure (`lost`): they count as dead at its
  `RTS`, so the value that was there may be gone after a later round.

Measured against the previous version: -O1 size −0.7 %, no test more than 12 cycles slower;
`while i < 200 / a[i] = 7` −22 %, length of a text (`while s[n] != 0`) −24 %, the sieve 1 053 809 →
1 006 121 cycles (−4.5 %). Without -O1: unchanged size, one JMP less per pass.

Verification, 0 differences: `make tests` 307 + 178 (new: 340, 341); asmfuzz 150 000, loopfuzz 1 500,
fuzz 1 487 programs; cmpcombo 12 960 comparisons; combo 23 484, truth 7 380, leaves cmp_B 29 880;
`far.py` 4 105; examples 132 builds. Compile time unchanged.

## Loops with a WORD counter (2026-12-13)

`arr[i]` with a WORD index cost a 16-bit addition per access; the counter was incremented and
compared in memory.

### What changed

- **`codegen_loops.py`** (new): FOR / WHILE / REPEAT moved out of `codegen_expr.py`; hidden pointers
  of arrays in loops (`LoopPointer`, `plan()`, `location()`, `gen_index_assign()`). Elements of
  1 byte: the pointer holds the high byte of the index, the low byte is in Y. Wider elements: the
  pointer holds the address of `arr[i]`. All forms of access go through `_gen_location`, so
  fields, compound assignments, `p[i]`, `(p + i)^`, `row[k][i]`, `PEEK` and `POKE` use them as well.
  See docs/ARCHITECTURE.md, "Arrays in loops".
- **`write_analysis.py`** (new): one answer to "can these statements change this variable?" for
  the end and step of FOR, the index variables and the bases. Calls change only what the called
  routine (and what it calls) assigns; pointers and POKE only variables whose address is used.
- **FOR with a WORD variable**: equality test, low byte first; only at the end of a page when the
  end is a multiple of 256; no high byte at all when it cannot change; `n != 0` as the entry test.
- **`label,Y`** for a BYTE index (or a WORD index with a constant high byte) into arrays of any size,
  also `PEEK($hhhh + b)`.
- **`asm_flow.LoopPass`**: the register for a compare is chosen so that the index stays in Y; `INC i`
  in the register across the carry of a WORD; a counter that is only compared goes to a free
  register (`_counter_in_free_register`, `register_liveness`).
- Removed: both detectors of the old loop strength reduction (about 350 lines).

### Errors found

| Error | Since |
| --- | --- |
| `for i = 0 to n` over an array longer than 256 bytes used wrong elements when the body changed `i`, called a procedure with a similar loop, contained another such loop, or kept a value in TMP2 | loop strength reduction, without -O1 too |
| `w <= 256` (any multiple of 256) was true for 257 – 511; also `!(w > 256)`, `256 >= w` and loops counting down to 256 | always, without -O1 too |
| `#<LABEL-n` was emitted without parentheses: wrong high byte, or `Range error` in ca65, for `(@arr - 3 + w)^` | always |

### Verification

- `make tests`: 305 pass + 178 fail, 0 errors (new: 338, 339).
- `generated_tests/flow/loopfuzz.py` (new): random loops as ZAP and as Python; 3 000 programs with
  the final version, 4 variants each, 0 differences; earlier runs found the `<=` error above.
  13 errors put into the compiler on purpose were all found (after the generator had been
  extended several times).
- `asmfuzz.py`: 200 000 random assembly programs, 0 differences, 19 % fewer instructions
  executed. It found the only error of the new optimizer step that the test suite did not show
  (the summaries of the routines were not computed again, 4 programs of 100 000).
- `generated_tests/combo/cmpcombo.py` (new): 12 960 comparisons × 4 variants, 0 wrong; the previous
  compiler had 100 wrong ones for WORD variables only.
- `check_loops.py` 31 cases, `far.py` with FOR loops; a nearly full zero page (the pointers are then
  not used).
- Matrices on the final version, 0 wrong: combo 23 484, leaves 5 × 29 880, storecombo 38 376,
  ptrcombo 28 256, const 19 064, truth 7 380, argcombo 179 136 parameters; `fuzz.py` 1 485
  programs; examples 132 builds. Not repeated: `--const` in all contexts, `mathcheck.py`.
- Tests with -O1 against the previous version: size −0.9 %, cycles −2 % (delay loops dominate);
  without -O1 −0.9 % / −1.7 %. Compile time of benchmarks.zap with -O1: 0.38 → 0.47 s.

| Loop (6502, -O1) | Before | Now |
| --- | --- | --- |
| `for i = 0 to 8192 / flags[i] = 1` | 221 555 cycles | 82 512 (−63 %) |
| the whole sieve of `test_e()` | 1 350 132 | 1 053 809 (−22 %) |
| `test_c()`: `for I = 1 to 3001 / X = X + 1` | 64 829 | 45 166 (−30 %) |
| length of a text (`for i = 0 to max / if ptr^ == 0 … ptr += 1`) | 32 341 | 18 658 (−42 %) |

## Registers in loops and across calls (2026-12-12)

Proposed by the user: load a register in front of a loop when the loop does not change it, and
find out from the call tree which registers a called routine changes.

### What changed

- **`asm_model.py`** (new): instruction model moved out of `regopt.py`.
- **`asm_flow.py`** (new): `Code` / `Flow` (nodes, edges, callers), `Routines` (summaries over
  the call tree), `Facts` (constants and variables in registers, variables with a known value,
  on all paths to a node), `Loop` / `LoopPass` (redundant loads across labels, loads moved out of
  loops, compare in X / Y, loop variable kept in a register). See docs/ARCHITECTURE.md.
- **`regopt.py`**: a segment starts with the facts valid on all paths; `JSR` keeps what the
  routine keeps and reads only the variables the routine reads; liveness at `RTS` from the actual
  callers, a procedure returns no register; `INC m / LDY m` → `INY / STY m`; `LDA m` → `LDA #n`
  when m has a known value; a constant stored repeatedly waits in a free X / Y.
- **Aliases**: only variables whose address is used (`Code.taken`: immediates, tables, ASM text)
  can be read or written through a pointer, by `POKE` or by unknown code.
- **`codegen_expr.py`**: `WORD == 0` and `WORD > BYTE` branched directly to the end of the body.
- **`compiler_pipeline._liveness_block`**: fall-through and missing DEFAULT of SWITCH; values
  needed behind a loop are live in the whole loop.
- `#NOEXPORT` variables, constants and functions: use in another file is an error.

### Errors found by the new random tests

| Error | Since |
| --- | --- |
| Locals sharing a slot after SWITCH / a skipped loop (see above) | always, without -O1 too |
| Index register cache (`_index_reg_holds`): a label reached by a branch from before the cached load was taken for unreachable, so Y was used although the load had been skipped | since C1, without -O1 too |
| `suppress_byte_return_x` of `b = f(...)` was inherited by the arguments: BYTE → WORD parameter without `LDX #0`; the shortcut for a single argument did not use `_gen_arg_value` | always, without -O1 too |
| Direct branch over a long body (`Range error` in ca65) | always, without -O1 too |
| regopt: a branch to the next label that became `JMP` lost the liveness behind it | regopt.py |

### Verification

- `make tests`: 303 pass + 178 fail, 0 errors (new: 332 – 337).
- `generated_tests/flow/asmfuzz.py`: 200 000 random assembly programs with the final version
  (more than a million during the work), the same memory and the same volatile accesses before
  and after (−20 % executed instructions). Errors put into the optimiser on purpose are found.
- `generated_tests/combo/argcombo.py` (new): 18 288 calls (signature × position × other arguments
  × use of the result) with garbage in X and Y, 179 136 parameters checked.
- `generated_tests/flow/fuzz.py`: random ZAP programs in four variants; `check_loops.py`: 23
  loops; `far.py`: 4 088 conditions with a long body.
- Matrices with the final version, 0 wrong values: `combo.py` 23 484, `--leaves` 6 × 29 880, `--const`
  scalar_W, cmp_L, arg_B, `--truth`, `storecombo.py` 38 376, `ptrcombo.py` 28 256, `mathcheck.py` 325 620.
- `examples/` and `benchmarks/`: 132 builds, the BIOS compiles.
- Size of the tests with -O1: −5.8 % (65C02), −7.0 % (6502); cycles −1.3 % / −1.6 % (delay loops
  prevail; array loops up to −28 %). Compile time of benchmarks.zap: 0.28 s (before: 0.15 s).

## One treatment of constants, default values and initializers; documentation checked (2026-12-12)

Decided by the user: `case` accepts every constant expression; unknown command line options
are an error. The check of `<expression>` in all places (`exprpos.py`) and the check of the
documentation against the compiler found further errors, which were corrected as well.

### Errors found

| Source | Wrong result |
| --- | --- |
| `word / byte`, `word % byte`, divisor > 128 | DIV16_8 / MOD16_8 lost the 9th bit of the remainder (60001 / 251 = 0) |
| `l & ~$0F`, `b == ~$0F`, `w = b * -3` | `~` folded in 16 bits; negative constants zero-extended from 8 bits |
| `if 0 … else …` | `dce.py` removed the ELSE branch |
| `repeat … until 1` with `break` | body moved out of the loop, `break` left the outer loop (or was an error) |
| `ST s = {1, b1 + b2}`, `s = {…}` | computed in its own width, LONG fields one byte |
| `proc p(word x = f(1))` | `f` pruned, its locals shared slots with the caller, names resolved in the caller |
| `HIGHW(CONST_LONG)` | memory at the value of the constant; `_NAME` equate of a LONG constant one byte |
| `if f()` with `#asm` function | flags of the user's code tested |
| `s = {f(1), x}`, names in `asm` nested in `if` | `walk_expr` / `_walk_stmt` did not visit them: pruned |

### What changed

- **Constants** (`constfold.py`): exact arithmetic; `IntLiteral.width` (width of the operands
  for a negative result) and `IntLiteral.complement` (result of `~`). `/ % >>` of a negative
  constant is folded only when the width is known. `sema.eval_const_expr(expr, symtab,
  registry, width)` is the one evaluator for const, enum, array size, address and CASE
  (`case_label_value`); `stored_value()` decides what fits (negative down to the sign bit).
- **`_analyze_compile_time_decls`**: enums, structs and scalar constants are retried until all
  are resolved, so the order of the declarations does not matter.
- **`_init_slots`**: one function assigns initializer values to memory (constant data,
  variables, struct literals); values go through `_emit_init_value`.
- **`_fill_default_args`**: completes all calls in the AST right after the semantic analysis;
  a global hidden by a local of the caller is written `::name`.
- **Definite assignment** (`sema_shared.py`): states at BREAK / CONTINUE (`_Exits`), SWITCH with
  DEFAULT, branches that return, initializers, index and pointer of the target.
- **Names in assembler text**: `ast_walker.asm_names`, used for pruning and slot sharing.
- **`@`** uses `_gen_location`; comparisons with a constant on the left are mirrored;
  `_gen_const_value` is the only place that loads a constant.
- **Directives**: one scanner (`module_system._split_directives`) instead of four copies.
- **`compiler.py`**: unknown option, extra argument → error; `.SETCPU` in the header.
- **Pointers in fields and elements**: `sema_expr.pointer_subscript` rewrites `h.ptr[i]` to
  `(h.ptr + i)^`; a pointer read from a field is an address (`ExprKind.ADDR`) in arithmetic.
- **Warnings** (`errors.warn_once`): `warn_endless_for`, `_warn_recursion` (uses the liveness
  data: `_CallLiveness.needed` = locals read after a call), `symbols.check_exported`.
- **Line numbers**: removed lines (`.include`, inactive `.ifdef` branches) stay as empty lines
  in the parsed text, so no mapping is necessary.
- **Preprocessor**: conditionals of ca65 in ASM blocks are kept with their `.else` / `.endif`.

### Verification

- `make tests`: 297 pass + 178 fail, 0 errors.
- Matrices: 0 wrong values: `combo.py` 23 484 × 3 value sets, `--const` 250 312,
  `--truth` 73 632 + 7 380 × 2, `--leaves` 6 × 29 880, `storecombo.py` 38 376, `ptrcombo.py`
  28 256 (132 cases rejected), `mathcheck.py` 325 620.
- Size −0.02 %, cycles −1.1 % against the state before these changes; the BIOS compiles.
- `exprpos.py`: 1 499 cases, no wrong value.
- Documentation: 389 code blocks compiled (`check_docs.py`), messages compared
  (`check_messages.py`).
- Measured by the user on the Atari: `test_f()` Action! 0.52 s, ZAP! 0.16 s.

## Operands, addresses and optimizer rewritten on a checked base (2026-12-12)

Started as group 1 of the ToDo (pointer to volatile data, peephole audit, small items). Test
matrices written for it showed that many ordinary statements were compiled wrongly, so the
affected parts of the code generator were replaced instead of patched.

### Errors found (all of them also in the previous versions)

| Source | Wrong result |
| --- | --- |
| `a + f(x) + 1`, `w & f(x)`, `p + f(x)` | left operand kept in `__MATH0` / `__TMP1` / the target, destroyed by the call |
| `g - a[i] * 2`, `g + (a[i] - a[i-1])`, `(a & 48) ^ ~b` | the same without a call |
| `x = 5` / `x = f()` with `f` reading `x` | first store removed (AST dead-store elimination) |
| `s.arr[i]`, array field at offset > 0 | `#>_S+3` is `(>_S)+3` in ca65: wrong page |
| `arr[i].f` after a branch / call / changed `i` | address memo `__SBM_n` used although not computed |
| `p = q` (struct pointers) | copied sizeof(struct) bytes over the following variables |
| `s.lp = @l` (`long ^` field) | stored 4 bytes of `__MATH0` |
| `word w = p + i`, `lp = lp + 1 + 2` | offset not scaled by the element size |
| `a[f(x)] = v`, `p[f(x)]`, `p^.arr[i] = v` | address or value destroyed by the index computation |
| `w &= b` | read the byte behind `b` |
| `p[i] + 1`, `p[i] == 20` | element typed as a pointer (wrong width / rejected) |
| `arr + i` | loaded the contents of the array |
| `if a * b`, `if f()` with `return w1 * b2` | Z flag reflected X, not the BYTE result |
| `PEEK(b + 2)`, `PEEK(LOWW(l))` | read through an unset `__MATH0` |
| const struct with LONG / pointer / array fields | wrong layout in ROM |
| -O1: `LDX #0` before `ASL`, dead `LDX`, `LDX … TXA`, `TAX/STX`, `STA/LDA` rules | ignored later use of X, Y changes, aliases, branch targets |
| user ASM blocks | rewritten by three -O1 passes, by jump threading and by branch inversion |

### What changed

- **RPN evaluator removed** (about 1 500 lines). `_gen_binary` → `_gen_inline_alu`,
  `_gen_shift`, `_gen_mul_div_const`, `_gen_mul_div_16`, `_gen_math_binop`. Measured before
  the removal: without RPN the tests ran 12 % faster and were 2 % smaller.
- **`_gen_with_saved_left`** decides from the generated code of the other operand whether a
  value may stay in TMP1 or must go to the stack.
- **One address computation** for loads and stores: `_analyse_location`, `_gen_location`,
  `_emit_location_load`, `_emit_location_store`, `_gen_memory_load`, `_gen_memory_store`.
  Replaces `_gen_subscript`, `_gen_multidim_subscript`, `_gen_field_access`, `_gen_deref`,
  `_emit_field_via_ptr` and nine store paths in `gen_assign`.
- **Struct values** at any location (`_gen_struct_copy`, `_gen_two_addresses`), constant data
  laid out by types (`_const_data_label`).
- **Constant multiplication** by Horner's scheme; constant shifts with byte moves.
- **`SemType.is_long`, `SemType.pointee_size`** instead of `base == "LONG"` and eight copies
  of the pointer scaling.
- **`regopt.py`**: interprocedural register liveness (live at `JSR f` = live at the entry of
  `f`), flags at `RTS` only if a caller uses them, math routines do not touch user memory, new
  rules (see ARCHITECTURE), complete rewriting of a segment per round. The old limit of 400
  rewrites left long code without labels unoptimised. Compile time of large programs with
  -O1 dropped from 3.3 s to 0.5 s.
- **Peephole**: only control flow is left; it alternates with regopt.
- **`asm_blocks.py`**: ASM blocks are hidden from all text passes.
- **`volatile` pointers** protect the data behind them; PEEK / POKE are always performed
  (`; volatile access` mark).
- **PEEK / POKE** with `word_var + byte_var` or `+ constant` use `(p),Y` directly
  (`_gen_raw_location`). This was the reason why Action! won in `test_f()` of
  benchmarks.zap: the inner loop has 7 instructions instead of 15. Measured by the user:
  Action! 0.52 s, ZAP! 0.16 s.
- **Zero-page budget**: scalar locals with a shared slot were counted twice in
  `assign_zeropage`; in larger programs the compiler did not know that they are in zero page.
- **Parser**: `^` before `(`, `~` or `@` is XOR (`_caret_is_xor`).
- **`_set_flags_from_a()`** before every BEQ/BNE on a BYTE value and before the RTS of a BYTE
  function (callers rely on `JSR _F / BEQ`).
- **Sema**: warning for `HIGH()` of a BYTE expression; element type of `p[i]`.
- 36 unused methods removed (`generated_tests/opt_audit/unused_methods.py` lists them).
  `codegen_expr.py` went from 17 700 to 10 100 lines.

### Verification

- `combo.py --truth` (new): 7 380 results × 3 value sets.
- `combo.py`: 23 484 results; `combo.py --leaves` (new): about 20 000–30 000 per context, 10
  contexts; `storecombo.py` (new): 38 376; `ptrcombo.py` (new): 27 552. No differences from
  the models in all 4 variants.
- Tests: 275 pass + 154 fail, 0 errors. New tests 283–309; 200, 205, 206 and 207 now check
  every result at a fixed address.
- Size / speed over all old tests: default −11.1 % bytes, −14.4 % cycles; -O1 −10.8 % /
  −14.8 %; -6502 -O1 −12.4 % / −14.9 %.
- All examples assemble in 4 variants. The BIOS compiles and links (code 829 → 820 bytes,
  all 11 ASM blocks identical); it was not run.

## Fix: FOR bound / step evaluated once (2026-12-11)

### Problem (pre-existing)

A FOR loop with a plain variable as `to` bound or `step` compared against the variable in
every pass. When the loop changed the variable, the number of passes differed from the
documented "bound and step are evaluated once". Examples:

- `for i = 0 to n` with `n = 10` in the body ran 10 passes instead of 4;
- the same happened through a call that changed a global bound, through a pointer and in
  an ASM block.

### Fix

- **New shared analysis in `ast_walker.py`:**
  - `stmts_may_write(name, stmts, escapes)` — true when the body may change a variable: an
    assignment rooted at it, a nested loop variable, `@name` or an ASM block. When
    `escapes` (a global, or a local whose address is taken in the routine), also any call,
    `POKE` or store through a pointer.
  - `address_taken_names(stmts, locals)`, moved from a nested helper in
    `compiler_pipeline.share_locals_liveness`, which now calls it.
- **Decision.** `CodeGen._for_operand_direct(expr, symtab, stmt, addr_taken)` uses a
  variable bound / step directly only when it is not volatile, not the loop variable and
  not written by the loop. Otherwise the value is read once into the FOR_END / FOR_STEP
  temp.
- **One predicate.** `compiler_pipeline._predeclare_for_loop_temps` passes the same FOR
  statement and the routine's `@` names, so codegen and pipeline decide the same way.
- **Unchanged.** Loops whose variable bound cannot change still compare against it
  directly.

### Tests

- New test 282-for-bound-once: 8 cases. The old compiler gave 10/10/4/9/5/6/5/20 passes
  instead of 4/4/4/3/5/3/2/3.
- Docs: language reference (FOR semantics), ADVANCED_TOPICS (loop temporaries).

## Version 0.9.6 (2026-12-11)

- `version.py` was already `0.9.6`.
- README badge 0.9.4 → 0.9.6.
- VS Code extension `package.json` 0.9.5 → 0.9.6, packaged as `zap-language-0.9.6.vsix`.
  The old `zap-language-0.9.5.vsix` is still in the directory: removing it from git is left
  to the user.
- CHANGELOG:
  - new section [0.9.6]: language semantics changes, deprecations, additions, code
    generation, fixes;
  - the old [Unreleased] section (made after 0.9.4) became [0.9.5] and got the 0.9.5
    release items (pure ASM procedures, .vsix, fixes);
  - compare links updated.

## PORT as a prefix modifier (2026-12-11)

### Language (user decision after the analysis)

- **`port` prefix.** `port` is a prefix type modifier, like `const` / `static` / `volatile`:
  `port byte AUDF1 @$D200`, `port struct VIA … end`, `port union …`, `port VIA VIA1 @addr #RD`,
  and `port byte HW` for a single field of an ordinary struct. Meaning as before: volatile +
  hardware-register rules (address required, no initializer / array / pointer / const /
  static).
- **`#RD` / `#WR`** stay suffixes, on port variables, port struct / union definitions and
  their fields.
- **`port` is a reserved word.**
- **Deprecated suffix.** The old `#PORT` (declaration, struct, field) is still accepted with
  a warning: `#PORT is deprecated: write 'port …'`.

### Implementation

- **Front end.**
  - tokenizer `TYPEMOD` + `port`;
  - `parse_declaration` prefix;
  - top-level `port struct` / `port union` (`_at_port_struct`);
  - field prefix;
  - `Parser.warn()` for the deprecation warnings.
- **sema.** Messages now say `PORT` instead of `#PORT` ("only valid on PORT declarations",
  "cannot be combined with PORT").
- **Migration.**
  - lib/atari (GTIA, POKEY, PIA), examples (ref_05, ref_12, adv_04), tests (078, 092, 158,
    211, 248, fail tests 129–136 and port-*), docs (language reference, ADVANCED_TOPICS,
    KNOWN_LIMITATIONS, STDLIB, ERROR_MESSAGES, IDE_INTEGRATION, lib/README).
  - Variables named `port` in tests 261 / 277 renamed to `hwreg`.
  - port-init-error now reports the intended "PORT variable cannot have initializer" (the
    old suffix spelling only produced a syntax error).
- **VS Code plugin.**
  - `port` highlighted as a storage modifier; keyword sets;
  - `port struct` / `port` fields / `port` declarations parsed for symbols and outline;
  - README; snippets `portb` / `ports`;
  - `.vsix` repackaged with vsce.

### Bug fixed (pre-existing)

A store to a field of a write-only port instance (`port P P1 @addr #WR`, `P1.x = 1`) was
rejected with "Read from write-only port". Codegen's `tc_check` asked for the object's type
with the read-permission check on. Codegen now never checks permissions (sema has validated
every statement).

### Tests

- New tests:
  - 281-port-prefix: all prefix forms, RD/WR, instance override, port union, port field,
    deprecated `#PORT`;
  - fail test port-reserved-word.
- Full suite: 247 pass + 154 fail.
- The BIOS (other repo) still compiles, with 3 deprecation warnings: `via.zap`, `acia.zap`, …

## VOLATILE modifier; all variables optimised (2026-12-11)

### Semantics (user decision, variant B)

- **Optimisation scope.** Every variable, global or local, is optimised: a value may be
  reused from a register, and a store overwritten before any read is removed.
- **`volatile`.** Variables shared with an interrupt handler, the OS or hardware are
  declared with the new prefix modifier, like `const` / `static`:
  `volatile byte flag`, `static volatile byte n = 0`, `volatile word buf[4]`.
- **Guarantees.** Every read and write in the source is performed exactly once and in
  order. The value is never cached in a register and stores are never removed.
- **Implicitly volatile.** Fixed-address (`@addr`) and `#PORT` variables (sema already
  marked fixed-address variables volatile).
- **Restrictions.** `volatile const` is an error.

### Implementation

- **Front end.**
  - tokenizer `TYPEMOD` + `volatile`;
  - `Declaration.is_volatile`;
  - parser;
  - sema: `Symbol.is_volatile = @addr or volatile`, error for `volatile const`.
- **One set of volatile memory.** `CodeGen.volatile_labels` is filled in `assign_zeropage`
  (before code generation) from all VOLATILE / PORT / fixed-address symbols.
  `_is_volatile_operand` (was `_is_port_variable`, PORT only) uses it, and so do:
  - all peephole rules: Rule F dead store, load after store, INC/DEC pair, store reordering;
    the `LDX mem … TXA` move now also refuses volatile memory;
  - the memory reuse in `_eliminate_redundant_imm_lda` (it had no guard at all);
  - the AST dead-store elimination `_elim_dead_stores`;
  - regopt (`volatile_labels`).
- **regopt (variant B).** Dead stores and stores of an unchanged value are removed for
  any non-volatile variable (before: locals and temporaries only). Memory is live at
  JSR / RTS / indirect and indexed accesses, so callers, callees and pointers are safe.
- **Codegen.**
  - a volatile index is not cached in Y and not used for the struct-element address cache;
  - a volatile `for` variable is not strength-reduced;
  - a volatile `for` bound or step is read once into a temp;
  - volatile locals get their own storage (no slot sharing).
- **VS Code plugin.**
  - `volatile` (and the missing `static`) in the grammar's `storage.modifier`;
  - keyword sets;
  - symbol parsing ignores leading `static` / `volatile`;
  - README;
  - snippet `volb`.
  - The `.vsix` was not repackaged (vsce is not installed here).

### Bugs fixed (pre-existing)

- **Fixed-address variables** (hardware / OS registers without `#PORT`, e.g. `byte COLBK
  @$D01A`) were protected only by regopt. The AST dead-store elimination and the peephole
  removed the first of two stores, also without -O1.
- **`_eliminate_redundant_imm_lda`** reused a value after `STA` even for PORT memory.

### Tests and measurements

- **Tests:**
  - 280-volatile: all variable kinds, FOR bound, SWITCH, index;
  - fail test volatile-const-error;
  - `generated_tests/volatile/check_volatile.py`: counts the accesses on the generated
    code in all 4 variants, because the simulator has no interrupts.
- **200-ops-byte.** Its stores to `byte b @40000` are now kept; more code shifts the
  zero-page window the test dumps. `.ref` regenerated after checking that the user
  variables in the window have the same values.
- **Size.** Tests that assign to fixed-address result variables several times grew
  (200: +1190 B, 254: +120 B). These stores were wrongly dropped before.

## Peephole consolidation with regopt.py (2026-12-11)

### Method

New tool `generated_tests/opt_audit/rule_ablation.py`:

- It finds the rules of `peephole_optimize()` through the AST: the `if` blocks of the
  main loop and the helper passes.
- It builds a copy of the compiler with one rule disabled.
- It compiles and simulates all tests in the -O1 variants (the only ones that run
  peephole) and compares bytes, cycles and `.ref`.

There were 44 rules (the ASM-block guards were excluded). Afterwards each removed rule was
re-enabled in turn on the reduced set, because pairs of rules that cover each other both
look useless when measured one at a time. The final set is the best of all single
re-enable variants.

### Result

- **Removed:** 16 loop rules and 2 passes (`_indirect_word_load_store`,
  `_eliminate_math0_roundtrip`), 793 lines of codegen_expr.py.
- **Made redundant by regopt.py:**
  - repeated immediate loads after stores;
  - no-op stores, Rule C (STA scratch), Rule G (LDA/LDX same immediate);
  - `LDX #0` before `TAX` / `LDX` / shifts, `LDA TMP0 / TAY`;
  - conditional branch to the next label;
  - `STA __MATH0 / INC / LDA / STA`;
  - 16-bit add / logic temp shuffles;
  - OPT-11, which duplicates the `_eliminate_dead_after_jump` pass.
- **Harmful** (worse code with regopt):
  - the windowed "redundant immediate load" rule;
  - the `LDY #N … DEY … LDY #N-1` rule (the one with the JSR bug);
  - `_indirect_word_load_store`.
- **Kept after measuring the reduced set:** dead `LDX #0` and `LDX #0 … TXA` → `LDA #0`.
  Removed together with the others they cost 221 + 16 B.
- **Test suite, -O1 + 6502 -O1:** −475 B (−0.16 %), −633 cycles. 21 tests are better and
  4 are 1–2 B bigger (indirect WORD load `TAX … STX dst+1`; see ToDo).
- Running `_indirect_word_load_store` after regopt was tried and rejected: regopt may
  already rely on X holding the high byte (wrong result in test 254).
- Matrix check 23 484 results OK, all `.ref` OK.

## Optimisation C7: SWITCH selector in registers (2026-12-11)

### Summary

`_gen_switch` (new, replaces the inline handler) evaluates the selector once:

| Selector | Where it is kept | Comparisons |
| --- | --- | --- |
| BYTE | A | `CMP #k / BEQ case` |
| WORD / pointer | A (low) / X (high) | one `CPX #hi` per distinct high byte, then `CMP #lo` |
| LONG, or WORD with a single high byte | memory: the variable itself, or MATH0 for a computed one | upper bytes tested once per group, low byte in A |

- **Selector evaluation.** It uses the shared `_gen_store_value`, so there is no hidden
  `switch_val` temp variable and no store that nobody reads.
- **Order.** Case values are distinct constants (sema), so the comparisons can be
  reordered and grouped.
- **Groups.** A group that does not match falls into the next group, whose first test fails.
- **Branches.** Each match is "`BNE skip / JMP case / skip:`", and branch inversion makes
  it `BEQ case` when the case is in range. A far case body still works (test 277).
- **Removed code.** The dead codegen path for non-constant case labels (sema rejects
  them) is gone.

### Bugs fixed (pre-existing)

- **Selector check in sema.** `switch arr[i]` / `switch s.field` were rejected ("SWITCH
  expression must be a value") because elements and fields are LVALUEs. Only addresses
  (array name, pointer, `@x`) and whole structs are rejected now (fail tests
  switch-array-selector, switch-struct-selector).
- **Negative initializers.** They were not folded: `long lv = -1` stored $000000FF,
  `word wa[2] = {-1, …}` stored $00FF, and a LONG array element `-1` stored stale MATH0.
  WORD array data was emitted as `.word $-001` (assembler error).
  - Initializers are now folded first; constants are stored as bytes.
  - Other values go through the shared `_gen_store_value`. The generic scalar fallback
    used to store only 2 bytes of a LONG.
- **Multidimensional array initializers.** `byte w[2][3] = {{1, 2, 3}, {4, 5, 6}}` emitted
  nothing for the nested lists, then two `STA` of an undefined A. The nested lists are now
  flattened row-major (test 279-multidim-initializers; examples/reference/ref_09_arrays.zap
  was affected).

### Measurements and tests

- Test suite -O1: −12 B in 151-switch-var-mutation, −6 B in 148, no test got bigger.
- Without -O1 the switch code shrinks more (sw probe 228 → 195 B). BIOS −1 instruction:
  its switches are BYTE switches, which regopt already handled well.
- New tests: 277-switch-selector (all selector kinds and widths, groups, default
  first / middle / none, fall-through, nested switch, break / continue in a loop, far case
  body), 278-negative-initializers, 279-multidim-initializers; fail tests
  switch-array-selector, switch-struct-selector.
- Matrix check (`combo.py`): 23 484 results, 0 failing.

## Mixed-width expression audit: BYTE / WORD / LONG in every context (2026-12-11)

### Semantics (decided by the user)

- **Rule.** An expression is evaluated in max(target width, widest operand) and truncated
  to the target. A comparison is evaluated in the width of its wider side (C-like):
  `a + b == w300` is true for a = 100, b = 200.
- **Operators covered.** The rule applies to `+ - * / % & | ^ << >>` and unary `-` / `~`.
- **`continue` in `for`.** It now performs the step and then the test, like C. It used to
  skip the step, which made an endless loop easy to write.
- **Variable step.** `for` with a variable step uses the same rotated loop as a constant
  step (`_gen_for`; `_gen_for_general` was removed). A variable step is treated as positive.

### Matrix test

`generated_tests/combo/combo.py` builds a matrix and checks it against a Python model of
the rule:

- operands: BYTE / WORD / LONG in all pairs;
- expressions (205): all operators, shifts by constant / variable, unary, nested mixed
  expressions;
- contexts (30): variable, small / large array element (constant / variable index),
  struct field, pointer deref, argument, return value, comparison (both orders), each with
  BYTE / WORD / LONG targets.

Every program is built and simulated in all 4 variants: 23 484 results, all correct.
`combo.py --suite` writes the permanent tests 267–271 (subset, `.ref` from the model).

### Bugs found and fixed (all pre-existing unless noted)

#### Optimisation passes

1. Chained WORD "`(x ± y) op const`" optimisation treated every `op` except `+` as `-`:
   `(b1 - b2) >> 1` computed `b1 - b2 - 1`.
2. Peephole "`LDY #N … DEY … LDY #N-1`" compared whole lines with `"JSR"`, so it never
   stopped at a call and assumed Y survived `JSR DIV32`.
3. One address had two spellings (`_ST+3+1` vs `_ST+4`), and dead-store elimination
   removed stores to LONG struct fields in -O1. `emit()` now folds offset chains
   (`_canonical_offsets`, never inside ASM blocks).

**RPN evaluator**
4. Shifts took their width from the static node type (8-bit `LSR` of a 16-bit value) and
   took the operand from A after a math routine (the result is in MATH0).
5. Shifts and unary `-` / `~` were not widened in WORD/LONG contexts (`w = b << 1`,
   `l = -b`).
6. Widened BYTE operands were stored into MATH0/MATH1 without clearing the high byte
   (`(b1 - w2) & b2`, variable-count shifts).
7. Narrowing to a BYTE target was also applied under `/ % >>`: `b = (w1 + b2) / b2`.
8. Sub-expressions were evaluated narrower than the expression's widest operand:
   `(b1 * b2) / w2`, `(w1 * b2) / l2`.

**Shared evaluation paths (consolidation)**
9. Return values had their own evaluation: a LONG function left a BYTE/WORD result in
   A/X, and BYTE/WORD functions did not narrow LONG expressions. Now
   `_gen_store_value(ret_type, …)`.
10. Arguments had two duplicated paths (stacked / direct) with different rules: BYTE
    arithmetic into a LONG parameter was evaluated in 16 bits only. Now one path:
    `_gen_arg_value` → `_gen_store_value`.
11. Stores into large WORD/LONG arrays (constant index, variable index), the
    running-pointer store and `ptr^ =` evaluated the RHS without the element's context
    (stale MATH0 for LONG). All now use `_gen_store_value`.
12. `_gen_store_value` cleared X after 16-bit results (`w = -b`, `w = b << 1`) and did not
    clear it after 8-bit bitwise results.

**Comparisons**
13. 8/16-bit: the right operand parked in TMP0 was clobbered by a left operand calling a
    math routine (`b1 * b2 == kb[0]`). The left is now evaluated first and parked on
    MATH_STACK when both sides are computed.
14. 32-bit: a computed left operand destroyed the right operand in MATH1
    (`l2 * l3 == l6` was false). Now the left goes first; an addressable right operand is
    compared byte by byte (`_emit_wide_compare_ops`, shared with C5), otherwise MATH_STACK.

**Runtime and allocation**
15. MATH_STACK: RPN spills and parked values started at the same offset. They now share
    one top (`_ms_top`).
16. Math runtime: `DIV8_16` / `MOD8_16` call `DIV16` / `MOD16`, which was not emitted
    (undefined symbol). The needed routines are now closed over their `JSR`/`JMP` calls.
17. Zero-page planning did not reserve the dedicated `TMP1`, so the final check failed
    with "127 bytes needed but only 126 available".

### Semantics changes in existing tests

- 245-math: see the earlier entry.
- 254-store-widening: `r2 = ~b` into a LONG is now `$FFFFFF11`; `~` is computed in the
  target width, like `-b`.
- 265-for-loop-rotation: `continue` performs the step.

### Docs

- Language reference: "Expression Width and Promotion" rewritten; `continue` section.
- ADVANCED_TOPICS: loop shape with `for_cont`.
- examples `ref_07_control_flow.zap`: fixed a precedence trap `i & 1 == 0` that made the
  condition never true; added a `for` loop with `continue`.

## Optimisation C6: FOR loops — constant bounds, loop rotation (2026-12-10)

### Summary

- **Constant bounds and steps are immediates.** An end bound or step that folds to a
  constant (literals, const names, `-1`, `2*4`) no longer gets a hidden `FOR_END` / `FOR_STEP`
  temp: the test is `CMP #n`.
  - Codegen and `compiler_pipeline._predeclare_for_loop_temps` share one predicate,
    `CodeGen.for_operand_needs_temp`, so no slot is allocated for a temp that is never used.
- **Loop rotation.** The test is at the bottom: one backward `Bcc for_body` per
  iteration instead of a test at the top plus `JMP`. The entry test is:
  - omitted when start < end is known at compile time (constant bounds that fit the
    variable);
  - duplicated for an 8-bit test;
  - replaced by `JMP for_next` for a WORD/LONG/pointer test (no larger than before).
- **Shared shape.** The strength-reduced (running pointer) variant now uses the same
  rotated shape (one code path instead of two).
- **Negative constant step.** It is folded (`step -1` used to go through the general
  path with a temp and a runtime direction test, and the loop did not run). It counts down
  while `i > end` and is emitted as `i -= k`: `for i = 5 to 0 step -1` → `DEC i / BNE body`.
  Docs updated: language reference, GETTING_STARTED, KNOWN_LIMITATIONS, ADVANCED_TOPICS.
- **`continue`** keeps its documented meaning (test without the step). It jumps to `for_next`.
- **Case 2b store.** A BYTE element no longer saves the high byte of the value
  (`STX TMP2+1` dropped).

### Measurements and tests

Measured on the test suite, against the state after the symmetric promotion:

| Variant | Bytes | Cycles |
| --- | --- | --- |
| -O1 | −0.50 % | −0.85 % |
| no -O1 | −0.44 % | −1.46 % |

Examples: 152-for-loop-types −88 B, 204-word-index-array −544 cycles.

New test `tests/pass/265-for-loop-rotation` covers:

- constant, variable and expression bounds, zero-trip loops;
- step 2 / −1, break, continue, nested loops;
- strength-reduced loop, `return` inside a loop;
- WORD, pointer and LONG loop variables.

Full suite: 231 pass + 150 fail, 0 errors. Examples and BIOS compile.

## Symmetric ADD/SUB promotion (2026-12-10)

### Summary

A BYTE `+` or `-` sub-expression in a wider context is now computed in that width. Carry
(`+`) and borrow (`-`) behave the same: `word w = a - b` with a=100, b=200 gives `$FF9C`
(it used to give `$009C`). The context can be:

- a WORD/LONG target, array element, struct field, argument or return value;
- a pointer offset (`q + (a - b)` moves back);
- an array index (`big[a - b + 300]` → index 200);
- an operand of a WORD/pointer-typed expression (`if (a - b) + w == 900`).

A BYTE target still wraps in 8 bits. Before, `+` mostly carried but `-` was 8-bit and
zero-extended, and arguments/indices/pointer offsets were 8-bit for both.

### Implementation (codegen_expr.py)

- `_arith_ctx_width()` (new): context width 1/2/4 from `assign_target_type` / `force_word_result`.
- RPN evaluator:
  - the 8-bit fast path is skipped for ADD/SUB in a wider context;
  - the WORD widening (`_target_w`) now applies to every 16-bit context, pointer targets included.
- gen_expr:
  - the simple-operand fast path is skipped for ADD/SUB in a wider context;
  - a WORD- or pointer-typed arithmetic expression with `+`/`-` in a neutral context
    (condition, index, pointer to dereference) is re-entered with `force_word_result`.
- `_gen_index_value()` (new): evaluates an array index with promotion. Used by
  `_gen_subscript`, `_gen_multidim_subscript` and the gen_assign store paths (Case 2a/2b).
- `_gen_binary`: a promoted BYTE right operand of pointer `+` is scaled as a 16-bit value.
- RPN builder: a literal pointer offset is scaled at compile time. `(wptr + 1)^` is now
  `ADC #$02` instead of a runtime multiply: test 167 got −47 B / −256 cycles.

### Semantics change in existing tests

`tests/pass/245-math`: `checkw(b1+b2, 0)` / `checkl(b1+b2, 0)` with b1=b2=128 now expect
`$100`. This reverses the 2026-06-20 decision that BYTE arguments keep 8-bit wrap. That
decision was inconsistent with `checkw(low(w1)+b1, $1FE)` in the same test, which already
expected carry. `.ref` is unchanged: all 41 checks pass.

### Measurements and tests

- Cost on the test suite (-O1): +0.16 % bytes, +0.09 % cycles. The extra code is the
  high-byte arithmetic of promoted indices (255) and arguments (245).
- New test `tests/pass/264-symmetric-addsub-promotion`: all contexts, 4 variants.
- Full suite: 230 pass + 150 fail, 0 errors. BIOS and all examples compile.

## Optimisation C5: WORD/LONG without MATH0 copies (2026-12-11)

### Summary

One helper (`_wide_operand_bytes`) describes an addressable WORD/LONG value as byte
operands — constants, scalar variables (narrower ones zero-extended), fields of struct
variables, elements / fields of small arrays (index in Y, a second one in X). On top:

- compares (`==`, `!=`, `<`, `>=`, `>`, `<=`) byte by byte straight from memory:
  `larr2[1] == $DEADBEEF` 37 → 12 instructions;
- copies (assignments, WORD/LONG call parameters) byte by byte, no `__MATH0` round trip;
- inline `+ - & | ^` for WORD/LONG-typed results (`CLC / LDA a / ADC b / STA d` × n)
  instead of copies + `JSR ADD32` (BYTE-result expressions keep their width rules,
  pointer arithmetic is excluded, partially overlapping union fields fall back);
- truth tests `LDA b0 / ORA b1 ...`.
Test suite (-O1): −4.1 % bytes, −2.4 % cycles; cumulative since the audit −15.5 % bytes,
−6.1 % cycles. Tests 206 and 207 dump a fixed zero-page window; `__MATH0` is no longer
allocated there, the variables moved by 4 bytes — their `.ref` files were regenerated
(values verified at the variables' own addresses).

### Bugs fixed (pre-existing)

- Pointer difference `p - q` / `p - @arr` subtracted the right pointer scaled by the
  element size; it now returns the distance in elements (as documented), also for
  struct pointers of odd size (`DIV16_8`) and into LONG targets.
- Pointer arithmetic assigned to a LONG took the stale `__MATH0` instead of A/X.
- LONG compared with a negative constant (`n == -2`) zero-extended the constant to $0000FFFE.
- `high(expr)` inside a BYTE assignment narrowed `expr` to 8 bits (X undefined).

### Changes

- **codegen_expr.py**: `_wide_operand_bytes`, `_setup_wide_indices`, `_wide_overlap_conflict`,
  `_emit_wide_copy`, `_emit_wide_store`, `_emit_wide_alu`, `_emit_wide_or_test`,
  `_emit_wide_relational_branch`, `_try_wide_assign`, `_emit_word_div_const`; hooks in the
  32-bit relational branch, `_emit_truth_branch`, `gen_assign`, the small-array store and
  `_emit_call_args`; `_gen_store_value` treats pointer arithmetic as 16-bit; `HIGH()`
  evaluates its argument in its own width.

### Tests

- New: `262-long-word-direct`, `263-pointer-diff-long-const-high`.
- `make tests`: 229 pass tests (all 4 variants) + 150 fail tests, 0 errors.

---

## Optimisation C3: register arguments and 8-bit memory operands (2026-12-11)

### Summary

- **Register arguments**: simple argument values (constants, scalar variables,
  `@variable`) are loaded straight into A/X/Y at the end of argument setup; computed
  ones are evaluated in argument order, the last stays in its register, the others are
  parked on the stack. `add3(x, y, 1)` → `LDA x / LDX y / LDY #1 / JSR` (was 9
  instructions through PHA/PLA).
- **8-bit + - & | ^**: when one operand is directly addressable (constant, BYTE
  variable, `low()/high()` of a variable, small-array element) the other is evaluated
  into A and combined with `ADC/SBC/AND/ORA/EOR m` — no `__TMP1`/`__MATH0` spills.
  Commutative operands are swapped only when this cannot change the order of side
  effects. `result + low(ticks) + flags + mask + low(big)`: 18 → 10 instructions.
- Test suite (215 original tests, -O1): −0.9 % bytes, −1.1 % cycles; cumulative
  −11.4 % bytes / −3.6 % cycles. BIOS user code 732 → 634 B (−13.4 %).

### Bugs fixed

- `store2(x, arr[i])` (two BYTE register arguments, the second not a plain variable)
  passed `arr[i]` in A as well — the X argument was evaluated after A without saving it.
- Liveness slot sharing ignored calls nested in the arguments of a call statement
  (`pw1(@arr, id(4))`): a caller local live after the statement could share a slot with
  the nested callee's parameter and be overwritten.
- Peephole "repeated `LDX/LDY #imm`" looked across `JSR` (a call may change X/Y).
- `_gen_deref` evaluates the pointer in a neutral context (a BYTE assignment target
  must not narrow `(p + 1)^` pointer arithmetic).

### Changes

- **codegen_expr.py**: `_reg_arg_simple_load`, `_gen_reg_arg_value`, unified register
  handling in `_emit_call_args` (replaces the four per-register paths and the
  `_can_reorder_regs` special case); `_byte_expr_ctx_8bit`, `_byte_mem_operand`,
  `_gen_byte_op_with_mem_operand` (hooked into `gen_expr` before the RPN path).
- **compiler_pipeline.py**: `_liveness_block` records nested calls of `CallStmt`.
- **docs/ARCHITECTURE.md**: calling convention description updated.

### Tests

- New: `260-register-arguments`, `261-byte-memory-operands`.
- `make tests`: 227 pass tests (all 4 variants) + 150 fail tests, 0 errors.

---

## Optimisation step 3: register value tracking pass `regopt.py` (2026-12-11)

### Summary

Instead of adding more local peephole patterns, one generic pass tracks the values of
A/X/Y, memory cells, the stack, N/Z and C (value numbering inside segments between
labels; conditional branches do not end a segment) and uses whole-program liveness of
registers, flags and memory. It covers the planned cheap fixes in one place: symbolic
immediates (`#<SYM`, `#>SYM`), `STY x / LDA x` → `TYA` (any load of a value another
register holds becomes a transfer), loads that only re-create valid N/Z, `STZ` instead of
`LDA #0 / STA`, dead stores (now also stores of locals never read before RTS), plus
redundant loads after branches (e.g. the `switch` selector reload), redundant
transfers, `CMP #0`, `CLC`/`SEC` and dead register instructions — iterated to a fixpoint.
Test suite (215 original tests, -O1): −4.7 % bytes, −1.6 % cycles on top of C1+C2;
cumulative −10.7 % bytes / −3.2 % cycles. BIOS user code 667 → 641 B (−12.4 % vs. start).

### Changes

- **regopt.py** (new): `optimize_registers(code, is_65c02=, volatile_labels=)`.
  Safety: nothing is carried across a label (loops polling interrupt-updated variables
  keep their reloads); PORT / fixed-address operands are never tracked; stores are only
  removed for locals and compiler temporaries, never for globals; ASM blocks are opaque;
  every indirect access counts as a read of its zero-page pointer.
- **compiler_pipeline.py**: runs the pass after `peephole_optimize()` (-O1 only).
- **docs/ARCHITECTURE.md**: pass described.

### Tests

- New: `259-register-value-tracking` (25 checks).
- `make tests`: 225 pass tests (all 4 variants) + 150 fail tests, 0 errors.

---

## Optimisation C2: conditions as jump code (2026-12-10)

### Summary

Conditions of `if`, `while` and `repeat … until` branch directly to the target block:
relations, `&&`, `||` and `!` no longer compute a 0/1 value (previously `&&`/`||` of
RPN-safe operands evaluated both sides, stored 0/1 results on the MATH stack and then
tested them). `&&`/`||` always short-circuit. A boolean used as a value is produced by
the same jump code and `LDA #1` / `LDA #0` at the end.
Example: `if wv > 250 && i != 3` — about 45 instructions before, 10 now.
Test suite (215 original tests, -O1, cumulative with C1): −6.5 % bytes, −1.9 % cycles;
probe programs −12 %, examples −4.7 % on top of C1.

### Changes

- **codegen_expr.py**
  - `_emit_cond_branch` (jump code for &&, ||, !, relations, literals),
    `_negate_condition` (relation inversion, De Morgan, `!!x`), `_emit_truth_branch`
    (BYTE/WORD/LONG test; replaces three copies in if/while/repeat), `_gen_bool_value`
    (value context; LONG targets keep the MATH0 path), `_long_target_ctx`.
  - `gen_stmt` If/While/RepeatUntil use `_emit_cond_branch`; redundant local imports
    of `BinaryExpr` removed.
  - Peephole `_drop_never_taken_bcc`: `BCC` after `CMP/CPX/CPY #$00` is never taken
    (e.g. WORD compared with a constant whose high byte is 0).
  - Index register cache: `cond_next` / `cond_true` labels are forward-only.

### Tests

- New: `258-condition-jump-code` (45 checks: short-circuit order through side effects,
  negations, mixed widths, long `||` chains, loops, value contexts).
- `make tests`: 224 pass tests (all 4 variants) + 150 fail tests, 0 errors.

---

## Optimisation C1: indexed addressing for small arrays (2026-12-10)

### Summary

Element accesses of arrays whose whole storage fits in 256 bytes no longer build a
pointer in `TMP0`. With a `byte` index they use indexed absolute addressing
(`LDY i / LDA arr,Y`, `STA arr,Y`), constant indices fold into the address
(`LDA arr+K`, `m[2][j]` → `LDA m+8,Y`). Covers 1-D and multi-dimensional arrays of
byte/word/long/pointer elements, const arrays, scalar fields of struct arrays
(`sprites[i].x` → `LDA _SPRITES,Y`, `Y = i*sizeof`) and `low()/high()` of elements.
The index register is reused while it provably still holds the same value.
Measured on the test suite (215 original tests, -O1): −4.1 % bytes; on the BIOS
project −8.9 % user-code bytes; copy loop body 21 → 3 instructions.

Several pre-existing bugs found while testing were fixed (see below).

### Changes

- **codegen_expr.py**
  - New helpers: `_small_array_layout`, `_small_array_access`,
    `_small_struct_field_access`, `_small_element_access`, `_emit_index_to_reg`
    (+ index register cache `_index_cache_key` / `_index_reg_holds`),
    `_emit_small_array_load`, `_emit_small_array_byte`, `_byte_source_operands`,
    `_gen_indexed_array_store`, `_const_array_data_label`, `_byte_load_needs_x`,
    `_emit_tmp0_element_access`, `_emit_indirect_load_zero`, `_label_plus`.
  - `_gen_subscript` / `_gen_field_access` / `gen_assign` / `low()` / `high()` use the
    indexed path; the special X-indexed pointer-array store path was merged into it.
  - `_gen_store_value`: shared RHS evaluation for stores (scalar and element targets).
  - Loop strength reduction (running pointer) is no longer used for small arrays.
- **compiler_pipeline.py**: locals whose address is taken (`@x`) are excluded from
  liveness slot sharing.
- **ast_walker.py**: new `on_unary_expr` callback.
- **sema.py**: inferred size of `const` arrays is stored in `array_dims` too.

### Bugs fixed

- for-loop strength reduction assumed Y = 0 for the whole body (a call passing a 3rd
  argument in Y broke `arr[i]` reads) and hoisted a constant into A although the loop
  condition reloads A (`big[i] = 5` stored `i`).
- while-loop strength reduction (`while v <= K / arr[v] = c / v += s`) read `v+1` of a
  BYTE variable and never updated `v`; removed.
- An address-taken local (`p = @x`) could share its slot with a callee's local.
- Indexing an inferred-size `const word` array crashed the compiler.
- `la[i] = w` (WORD into a LONG element, variable index) crashed (`rhs_t` unbound).
- BYTE/WORD call, subscript, field, deref, builtin or unary results assigned to a
  LONG kept stale `MATH0` bytes.
- `func word f(byte v) return $1000 + v` used the caller's X as high byte.
- Multi-dimensional arrays (> 256 B) with a variable index and a non-power-of-two
  stride: the offset accumulator `TMP4` was clobbered by the multiply helper; LONG
  element loads/stores with variable indices read/wrote one byte only.
- Peephole `TXA/STA → STX`, `TYA/STA → STY` produced `STX abs,Y` / `STY abs,X`.

### Tests

- New: `250-loop-strength-reduction`, `251-addr-taken-local`, `252-indexed-array-read`,
  `253-indexed-array-write`, `254-store-widening`, `255-multidim-array-access`,
  `256-struct-array-indexed`, `257-index-register-cache`.
- `make tests`: 223 pass tests (all 4 variants) + 150 fail tests, 0 errors.

---

## Feature: Struct `==` and `!=` operators (2026-06-26)

### Summary

Added `==` and `!=` for struct values. Both operands must be non-pointer struct
values of the **same size in bytes** (the struct types need not be identical —
only byte sizes must match). The comparison is a byte-by-byte memory compare
via a new `MEMCMP` runtime subroutine, included in the output only when struct
comparison is used. Structs up to 255 bytes are supported (same limit as the
rest of the struct subsystem). Ordering operators (`<`, `>`, `<=`, `>=`) on
structs remain a compile-time error.

### Changes

- **sema_expr.py**: In `ExprTypeChecker.check()` for `BinaryExpr`, the "Struct
  values cannot be used in binary expressions" guard now allows `BinOp.EQ` and
  `BinOp.NE` when both operands are non-pointer struct values of equal size.
  Reports a clear error for size mismatches.
- **codegen_expr.py**:
  - Added `self.memcmp_needed: bool` flag (parallel to `copy_bytes_needed`).
  - Added `"MEMCMP"` to the internal name map so `JSR MEMCMP` is rewritten to
    `JSR __MEMCMP` in the output.
  - `_is_rpn_safe()`: struct-typed `Identifier` nodes now return `False` so
    the RPN fast-path never attempts to load a struct into registers.
  - `_gen_struct_addr_to_tmp(expr, tmp)`: emits code to load the 16-bit
    address of a struct expression (`Identifier`, `FieldAccess(Identifier)`,
    or `DerefExpr(Identifier)`) into `tmp`/`tmp+1`.
  - `_gen_struct_comparison_to_z(left, right, size)`: sets up TMP0/TMP2 and
    calls MEMCMP; leaves Z=1 if equal.
  - `_gen_relational()`: early return via `_gen_struct_comparison_to_z` +
    `BEQ`/`BNE` + produce 0/1 in A when both operands are structs.
  - `_emit_relational_branch_impl()`: same early return for branch context.
  - `_gen_memcmp_routine()`: emits the MEMCMP subroutine (only when
    `memcmp_needed`). Called from `gen_file_footer()`.
- **docs/KNOWN_LIMITATIONS.md**: Updated "No Struct Arithmetic" section —
  `==`/`!=` are no longer listed as unsupported; size-mismatch error documented.
- **docs/ZAP_LANGUAGE_REFERENCE.md**: Added "Struct equality (`==` and `!=`)"
  subsection under Comparison Operators with examples.
- **tests/pass/249-struct-comparison/**: New regression test — 3 checks:
  equal same-type, not-equal same-type, equal different-type same-size.
- **tests/fail/struct-cmp-size-mismatch/**: Rejected: `==` on structs of
  different sizes (2 vs 3 bytes).
- **tests/fail/struct-cmp-invalid-op/**: Rejected: `+` on struct values
  (non-equality operators still forbidden).

### Verification

- `make tests`: all prior tests still pass; new pass/fail tests correct.

---

## Feature: Storage modifiers `#ZP` and `#BSS` (2026-06-26)

### Summary

Added `#ZP` and `#BSS` declaration modifiers that override the compiler's automatic variable
placement. `#ZP` forces a variable into the zero-page segment with highest priority (allocated
before auto-promotion). `#BSS` forces a variable into BSS, preventing any automatic ZP promotion.

### Changes

- **ast_nodes.py**: Added `force_zp: bool = False` and `force_bss: bool = False` to `Declaration`.
- **symbols.py**: Added `force_zp: bool = False` and `force_bss: bool = False` to `Symbol`.
- **parser.py**: `parse_declaration()` modifier loop now recognises `ZP` and `BSS`; passes flags through to `Declaration`.
- **sema.py**: Validates `#ZP`/`#BSS` — rejects: combined on same variable, on `const`, on fixed-address (`@`), on `#PORT`, and `#BSS` on pointer scalars. Propagates flags to `Symbol`.
- **codegen_expr.py**: `assign_zeropage()` — added `_forced_sym_size()` helper and Pre-pass 0 that allocates all `#ZP` variables before the normal priority loops; raises `CompileError` on ZP overflow. All auto-allocation filter lists exclude `force_zp`/`force_bss` variables. `gen_vars_block()` now splits struct/array variables by `in_zeropage` so `#ZP` structs and arrays land in the ZEROPAGE segment.
- **docs/grammar.ebnf**: Added `#ZP` and `#BSS` to `decl_modifier`.
- **docs/ZAP_LANGUAGE_REFERENCE.md**: Added "Storage Modifiers: `#ZP` and `#BSS`" subsection under Variables.
- **IDE_Integration/.../syntaxes/zap.tmLanguage.json**: Added `[Zz][Pp]` and `[Bb][Ss][Ss]` to attributes regex so `#ZP`/`#BSS` are syntax-highlighted.
- **tests/pass/248-storage-modifiers/**: New regression test — 8 checks covering ZP byte/word/long/struct/array and BSS byte.
- **tests/fail/storage-zp-bss-conflict/**: Rejected: `#ZP #BSS` on same variable.
- **tests/fail/storage-bss-pointer/**: Rejected: `#BSS` on pointer scalar.
- **tests/fail/storage-zp-const/**: Rejected: `#ZP` on `const`.
- **tests/fail/storage-zp-fixed-addr/**: Rejected: `#ZP` on fixed-address variable.
- **tests/fail/storage-zp-overflow-forced/**: Rejected: ZP overflow when forced variable doesn't fit.

### Verification

- `make tests`: 214 pass-tests pass, 148 fail-tests correctly rejected — 0 regressions.

---

## Feature: Union types (2026-06-26)

### Summary

Added C-style `union` keyword. All fields share offset 0; `sizeof(union)` = size of
the largest field. Syntax: `union Name ... end`. Usage identical to structs.

### Changes

- **tokenizer.py**: Added `"union"` to KEYWORDS set.
- **ast_nodes.py**: Added `is_union: bool = False` field to `StructDef`.
- **symbols.py**: Added `is_union: bool = False` to `StructInfo`; added `StructRegistry.is_union()` method.
- **sema.py**: Added `UnionAnalyzer` class (parallel to `StructAnalyzer`; sets `offset=0` for all fields, `size=max`).
- **parser.py**: First-pass scan handles `UNION` keyword; added `parse_union_def()` and shared `_parse_structlike_body()` helper. Duplicate field error now points to the field name, not the token after.
- **compiler_pipeline.py**: Both `StructAnalyzer` and `UnionAnalyzer` dispatched in one pass.
- **docs/grammar.ebnf**: Added `union_decl` production; updated `top_level` and `base_type` rules; added UNION note.
- **docs/ZAP_LANGUAGE_REFERENCE.md**: Added "Unions" section with examples; updated Table of Contents.
- **IDE_Integration/...extension.js**: Full union support — keywords, `parseStructs()` covers unions, `parseAllSymbols()`, `findDefinitionLocation()`, `findStructFieldDefinition()`, `buildDocumentSymbols()`, hover (with "Fields (all at offset 0)" label), completion, formatter, folding ranges.
- **IDE_Integration/.../zap.tmLanguage.json**: Added `union` to keyword highlight regex.
- **tests/pass/247-unions/**: 15-check regression test (basic overlay, sizeof, union-in-struct, struct-in-union, array, pointer).
- **tests/fail/union-duplicate-name/**: Rejects duplicate union name.
- **tests/fail/union-duplicate-field/**: Rejects duplicate field within a union.
- **tests/fail/union-too-large/**: Rejects union exceeding 255 bytes.
- **tests/fail/union-unknown-type/**: Rejects unknown field type in union.

---

## Optimization: PHX/PLX for word-arg save and TAY for Y-arg (2026-06-25)

### Problem

Calls with a word first argument and a byte second argument (passed in A/X and Y
respectively) generated unnecessarily long code:

```asm
PHA        ; save A (word low byte)
TXA        ; A = X (word high byte)
PHA        ; save X via A
LDA #$03   ; compute byte arg
PHA        ; pointless push
PLA        ; pointless pop
TAY        ; Y = byte arg
PLA        ; restore X (via A)
TAX
PLA        ; restore A
```

Two problems: (1) On 65c02, `TXA;PHA` should be `PHX` and `PLA;TAX` should be `PLX`.
(2) Pushing the Y-arg to the stack then immediately popping it (`PHA;PLA;TAY`) is pointless.

### Fix (`codegen_expr.py`)

**Fix 1 — Y-arg direct load** (`_emit_call_args`, Y-register branch): when the Y-register
argument is the last argument (no memory params follow), emit `TAY` directly instead of
`PHA; restore_ops.append("Y")`. Y cannot be clobbered by later args in this case.

**Fix 2 — PHX/PLX for word arg** (`_emit_call_args`, word0/word0_byte1 branch): on 65c02
replace `TXA; PHA; restore_ops.append("X")` with `PHX; restore_ops.append("X_native")`.
The restore loop handles `"X_native"` → `PLX` (no `PLA; TAX` round-trip).

**Fix 3 — PHX/PLX in binary-expr save** (`_gen_binary`, right-has-call path): same
`TXA;PHA` / `PLA;TAX;PLA` pattern replaced with `PHX` / `PLX;PLA` on 65c02.

After all four fixes (see Fix 4 below), the 10-instruction sequence collapses to 3:

```asm
LDA #<_CIO_INIT$MSG
LDX #>_CIO_INIT$MSG
LDY #$03
JMP _ACIA_WR
```

**Fix 4 — compile-time constant Y-arg recognition** (`_try_eval_const_word`, `_y_simple_loadable`,
`_emit_load_y_simple`): added `_try_eval_const_word(expr)` which evaluates `IntLiteral`,
`sizeof(T)`, `low(const)`, and `high(const)` to integers without emitting any code.
Extended `_y_simple_loadable` to return True for any compile-time-constant expression
(not just `IntLiteral` and simple byte `Identifier`). Extended `_emit_load_y_simple` to
emit `LDY #$const` for those cases. This makes `reorder_regs = True` fire for patterns
like `low(sizeof(T))`, so the word arg is loaded into A/X first (no save needed) and Y
is loaded directly with `LDY #imm` — eliminating all save/restore overhead.

All 351 tests pass (212 pass + 139 fail variants, 0 errors).

---

## Feature: C-style per-declarator pointer declarations (2026-06-21)

### Problem

`byte ^ptr1, ^ptr2` failed with a parse error on the second `^`. Only `byte ^ptr1` (one
pointer per line) worked. This was inconsistent with `byte a, b` (multiple non-pointers
on one line).

### Fix

Three-file change to implement C-style per-declarator `^` (like C's `char *p1, *p2`):

- **`ast_nodes.py`** (`Declarator`): added `is_pointer: bool = False` field. Pointer
  status is now per-declarator, not shared across all declarators in a `Declaration`.

- **`parser.py`** (`parse_declaration`): removed type-level suffix `^` detection (old
  "order 2" check). Added per-declarator `^` detection inside `parse_declarator()`.
  The legacy prefix form `^byte name` is preserved as backward compat — it sets a
  `_prefix_caret_pending` flag that applies only to the first declarator; subsequent
  declarators need their own `^` (C-style).

- **`sema.py`** (`DeclarationAnalyzer.analyze`): moved `SemType` construction inside the
  `for d in decl.declarators` loop, using `d.is_pointer` instead of `decl.type.is_pointer`.
  Also updated the PORT-on-pointer check to use `d.is_pointer`.

### Semantics

| Syntax | ptr1 | plain |
| --- | --- | --- |
| `byte ^ptr1, ^ptr2` | pointer | pointer |
| `byte ^ptr1, plain` | pointer | plain byte |
| `byte ptr1, ptr2` | plain byte | plain byte |
| `^byte ptr1` | pointer | — (legacy, single decl) |
| `^byte ptr1, ptr2` | pointer | plain byte (C-style) |

### Regression test

`tests/pass/246-multi-ptr-decl` — 10 checks across `byte ^a, ^b`, `word ^a, ^b`,
mixed `byte ^ptr, plain`, 3-pointer `byte ^a, ^b, ^c`, and legacy prefix form.
All 4 variants pass (212 pass total, 139 fail, 0 errors).

---

## Bugfix: LONG propagation into RPN evaluator for MUL/DIV/SUB/ADD (2026-06-21)

### Problem

`checkl(w1 * w2, $10000)` with w1=w2=$100 produced $00000000 instead of $00010000.
Similarly `checkl(w1 + w2, ...)` where sum overflows 16 bits was silently truncated.

Root cause (`_emit_call_args`, `else` branch for width==4 params): when a BinaryExpr
argument is RPN-safe (leaves are all Identifiers/IntLiterals), `_emit_call_args` used
`force_word_result=True` without setting `assign_target_type = LONG`. The RPN evaluator
therefore had `_long_target_widen=False` and emitted 16-bit routines (ADD16/MUL16 → A/X),
and bytes 2–3 were hard-coded to `$00`.

### Fix

`codegen_expr.py` (`_emit_call_args` direct-store and deferred-store paths):
Split the old `else` branch into two:

- **RPN-safe BinaryExpr with `_arg_width >= 2`** (WORD-result): set
  `assign_target_type = LONG` before `gen_expr`. This triggers `_long_target_widen=True`
  in `rpn_eval_to_code`, which promotes operand widths to 4 and uses 32-bit routines
  (ADD32/MUL32 etc.), leaving a 4-byte result in MATH0. Read all 4 bytes of MATH0.
- **BYTE-result BinaryExpr or non-BinaryExpr**: keep the old `force_word_result=True`
  path. Preserves 8-bit wrap-around semantics (e.g. `checkl(b1+b2, 0)` with
  b1=b2=128 must give 0, not $100).

### Tests (manual simulation)

All 5 verified:

1. `checkl(w1 - w2 - $2000, $2000)` — SUB chain ✓
2. `checkl(w1 - w2, $4000)` — SUB 2-op ✓
3. `checkl(loww(l1) * 2, $B43E)` — MUL with CallExpr ✓
4. `checkl(w1 * w2, $10000)` — MUL overflow (w1=w2=$100) ✓ (was broken)
5. `checkl(w1 / w2, $FF)` — DIV ✓

- `checkl(b1+b2, 0)` with b1=b2=128: still 0 (8-bit wrap preserved) ✓
- Full regression suite: 211 pass + 139 fail, zero errors.

---

## Bugfix: WORD+WORD chain for LONG param loses carry beyond bit 15 (2026-06-20)

### Problem

`checkl(loww(l1) + highw(l1) + loww(l2) + highw(l2), $1f722)` failed.
With `l1=$1FEF5A1F`, `l2=$8122FBF2` the sum `$5A1F+$1FEF+$FBF2+$8122 = $1F722`
requires 17-bit arithmetic, but the chain produced a 16-bit truncated result.

Root cause (`codegen_expr.py`, `_gen_binary`):
An early optimisation `_collect_add_sub_chain` / `_gen_add_sub_chain_rpn` at lines
10730-10735 fires before the `_target_is_long` detection at line 10869. The
optimisation collects chains of 3+ simple operands (including CallExpr like `loww()`/
`highw()`) and emits them with `__ADD16` — a 16-bit routine that discards carry above
bit 15. Because this path returns early, the 32-bit routing at line 11394 (which would
call `_gen_math_binop(long_target=True)` → `ADD32`) was never reached.

### Fix

`codegen_expr.py`: Add `_is_long_assign` check in the chain optimisation guard
(line 10732). When `assign_target_type.base == "LONG"` is active, skip the ADD16
chain path so the LONG routing (`_gen_math_binop` + `ADD32`) takes over.

### Tests

- `tests/pass/245-math/245-math.zap` test $28 now passes (40/40 tests total).
- `.ref` updated from `1F` (31) to `28` (40).
- Full suite: 211 pass + 139 fail — no regressions.

---

## Bugfix: Shift-add multiply wrong result for y ≥ 16 (2026-06-17)

### Problem

`40 * 16` (and any constant × y where an intermediate ASL carry propagated into the
high-byte accumulator and then a subsequent ASL produced carry=0) gave wrong results.

Concrete symptom in GOTOXY: for row y=16, `p1 = 40*y` computed $0180 (384) instead
of $0280 (640); similarly y=29 gave $0388 (904) instead of $0488 (1160).

Root cause (codegen_expr.py `_gen_index_multiply`, 16-bit shift-add path):
The algorithm used `BCC label; INC TMP4+1` after each `ASL TMP3`. `INC` only adds 1
to the high-byte accumulator. But TMP4+1 may already be non-zero from a prior carry:
the next shift should **double** TMP4+1 and add the new carry (`ROL` semantics), not
just increment it by 1 (`INC` semantics). For 40=8+32, shift 4 sets TMP4+1=1 (correct
for 16×16=256 overflow), but shift 5 of TMP3=0 had carry=0 so no INC — the missing
doubling left TMP4+1 stuck at 1 instead of becoming 2.

### Fix

Replace the 16-bit shift-add body (`_gen_index_multiply`, `else` branch, ≤3-term
constants) with a proper 16-bit algorithm:

- TMP3:TMP3+1 is the 16-bit shifted index (using `ASL TMP3; ROL TMP3+1`)
- TMP4:TMP4+1 is the 16-bit accumulator
- Each partial term adds via a full 16-bit add (`CLC; LDA TMP3; ADC TMP4; STA TMP4; LDA TMP3+1; ADC TMP4+1; STA TMP4+1`)

### Test Added

- **244**: `40*16` → $0280, `40*29` → $0488, `24*8` → $00C0, `24*80` → $0780

210 pass / 139 fail — all OK

---

## Bugfix: Negative integer literal type classification (2026-06-16)

### Problem

`byte a = -5` compiled but stored **255** (wrong) instead of **251** (correct).

Root cause: `IntLiteral(-5)` was typed as `LONG` in `sema_expr.py` because the range
check `0 <= v <= 255` didn't cover negative values. The LONG literal generation path
loads all 4 bytes into MATH0 sequentially; at the end A holds the most-significant
byte (0xFF for -5), not the low byte (0xFB). The BYTE assignment then emits `STA var`
using the current A = 0xFF — wrong result.

### Fix

`sema_expr.py` `check(IntLiteral)` — added negative ranges:

- `-128 ... -1` → classified as **BYTE** (wraps mod 256 by `& 0xFF` already in `_gen_literal`)
- `-32768 ... -129` → classified as **WORD**
- More negative → LONG (unchanged)

The code generator already uses `val & 0xFF` and `(val >> 8) & 0xFF` when emitting
immediate values, so no codegen change was needed.

### Test Added

- **243**: Negative literal constants — `byte a = -5` (→ 251), `byte b = -1` (→ 255),
  `byte c = -128` (→ 128), `byte d = 0-5` (→ 251 via runtime subtraction)

### Documentation Updated

- `docs/ZAP_LANGUAGE_REFERENCE.md`: Added "Negative Numbers and Two's Complement"
  subsection in Data Types; expanded Unary Operators section to distinguish
  negative literals from runtime negation.

209 pass / 139 fail — all OK

---

## Bugfixes: BYTE field in LOR/LAND, negative constant array indices, NEG type inference (2026-06-15)

### Problems Fixed

1. **Struct BYTE field in LOR/LAND condition gave wrong result** (`r.flag || 0` always false):
   `_gen_field_access` for BYTE fields emits `LDA _R; LDX #$00`. The `LDX #$00` sets Z=1,
   so the following `BNE` (branch-if-nonzero) always fell through regardless of `_R`'s value.
   Root cause: `_gen_logical` called `gen_expr` for BYTE operands without suppressing `LDX #$00`.

2. **Unary NEG type inference (sema_expr.py)**: `tc_check(UnaryExpr(NEG, word_var))` returned
   BYTE because only BNOT preserved the operand type. Fixed by extending the type-preservation
   set to include NEG.

3. **RPN NEG16 path skipped for MATH0 operands**: When the RPN stack top was already in MATH0,
   the `JSR NEG16` and stack push were inside `if operand_loc != "MATH0":` — nothing happened.

4. **LONG array compound store (Case 1, constant index)**: `larr[0] += 1000` only stored 1 byte
   (WORD/BYTE path); added explicit 4-byte MATH0 → array+offset store.

5. **Negative constant array/address indices now rejected**:
   - `fold_expr` / `eval_const_expr` now handle `UnOp.NEG` on constants.
   - Bounds check in `sema_expr.py` folds the index before checking, catching `arr[-1]`.
   - Fixed-address variable declarations with negative addresses (`byte x @-1`) now error.

### Changes

- **`sema_expr.py`**: `tc_check(UnaryExpr)` — NEG now preserves operand type (same as BNOT).
  Subscript bounds check now folds the index before checking (catches `arr[-1]`).
- **`codegen_expr.py`**:
  - `_gen_field_access`: Added `and not self.suppress_byte_return_x` to all three BYTE-field
    `LDX #$00` emits (Identifier, nested FieldAccess, CallExpr object cases).
  - `_gen_logical`: Added `_gen_expr_for_branch` helper that sets `suppress_byte_return_x=True`
    before calling `gen_expr` for BYTE operands (prevents Z-flag clobber before BNE/BEQ).
  - RPN NEG16 path: `JSR NEG16` and `eval_stack.append` moved outside the
    `if operand_loc != "MATH0":` guard.
  - Case 1 (constant-index array) LONG store: added 4-byte MATH0 emit before WORD/BYTE cases.
- **`constfold.py`**: `_eval_unary` now handles `UnOp.NEG` (returns `-v`).
- **`sema.py`**: `eval_const_expr` now handles `UnaryExpr` (NEG/NOT/BNOT).
  Fixed-address variable: reject negative address values.
- **`tests/fail/007-arrays-1d-word-error/007-arrays-1d-word-error.err`**: Updated from parse
  error to semantic error ("Array index cannot be negative: -1").
- **`tests/fail/062-fixed-address-variables-error/062-fixed-address-variables-error.err`**:
  Updated from parse error to semantic error ("Fixed variable address cannot be negative: -1").

### Tests Added (226–242)

- **226**: LONG unary negation (NEG32 called, result=4)
- **227**: LOR with struct field, word array, byte array operands (result=5); fixes silent bug
- **228**: LONG comparison as value: `flag = (long_a == long_b)` (result=7)
- **229**: LONG logical in while/repeat/for conditions (result=6)
- **230**: WORD bitwise AND/OR/XOR/shifts (result=5)
- **231**: WORD unary NEG and BNOT (result=5)
- **232**: LONG compound operators +=/-=/*=/|= (result=6)
- **233**: WORD compound operators (result=6)
- **234**: Cross-type comparison BYTE==WORD, WORD==LONG (result=7)
- **235**: Deref compound `ptr^ += value` (result=4)
- **236**: Struct WORD field compound `s.w += 100` (result=4)
- **237**: LONG array compound `larr[i] += 1000` (result=4)
- **238**: LONG logical in loop conditions (result=4)
- **239–242**: Debug/minimal reproduction tests retained as regression tests

208 pass / 139 fail — all OK

---

## Feature: LONG pointer/array/struct correctness fixes (2026-06-15)

### Problem

Three LONG codegen bugs were found while adding targeted tests:

1. **LONG array store via variable index with constant RHS** (`larr[byte_i] = $AABBCCDD`):
   In `gen_assign` Case 2a (constant RHS, element_width==4), `_gen_subscript(load_only=False)`
   was called without first loading the constant into MATH0. The store wrote stale MATH0 data.

2. **LONG array store via variable index with non-LONG variable RHS** (`larr[i] = byte_var`):
   In `gen_assign` Case 2b (general RHS, element_width==4), `gen_expr(rhs)` left A/X in TMP2,
   but `_gen_subscript(load_only=False)` reads from MATH0 — stale for non-LONG RHS.

3. **LONG struct field and LONG variable assignment from non-LONG simple RHS**:
   For `r1.val = 1000` (IntLiteral) and `long l = byte_var` (Identifier), gen_expr put the
   value in A/X only. The LONG store path at line ~14034 and the LONG field fast path at
   line ~14127 always read MATH0, producing wrong values when MATH0 wasn't loaded.

### Changes

- **`codegen_expr.py`** line ~12833 (`gen_assign`, Case 2a for SubscriptExpr with element_width==4):
  Adds early-out: load the IntLiteral constant into MATH0 byte-by-byte (using `_stz` for zero
  bytes) before calling `_gen_subscript(load_only=False)`.

- **`codegen_expr.py`** line ~12949 (`gen_assign`, Case 2b for SubscriptExpr with element_width==4):
  When `rhs_t.sem_type.base != "LONG"`, promotes TMP2/TMP2+1 (where gen_expr saved A/X) into
  MATH0 with zero-extension before `_gen_subscript` reads it.

- **`codegen_expr.py`** line ~14024 (after `gen_expr(rhs)` in gen_assign):
  Adds `elif` branch: when LHS is LONG pointer-free and RHS is a simple Identifier/IntLiteral
  of non-LONG type, promotes A/X into MATH0 with zero-extension so Identifier and FieldAccess
  LONG store paths can read it correctly. BinaryExpr excluded (LONG-target widening already
  places result in MATH0 via ADD32/etc.).

### Tests Added (223–225)

- **`tests/pass/223-long-array-var-index/`**: LONG array read and write via byte/word variable
  index and expression index; LONG elements in arithmetic with variable index (result=6).
- **`tests/pass/224-long-ptr-advanced/`**: LONG pointer distance (ptr - ptr in elements),
  equality comparison, write via LONG variable RHS, for-loop walking LONG array via pointer (result=4).
- **`tests/pass/225-long-struct-compound/`**: struct with multiple LONG fields; compound
  `+=`/`-=` on LONG struct field; LONG field arithmetic; array-of-struct with variable index
  on LONG field (result=6).

191 pass / 139 fail — all OK

---

## Feature: LONG-target type-width widening for RHS arithmetic (2026-06-15)

### Problem

Expressions like `long l = byte_a + byte_b` or `long l = word_a * word_b` silently produced
wrong results. Byte operands ran through 8-bit ADD (overflow lost) and word operands ran through
16-bit MUL (upper bits lost). The LONG assignment target had no mechanism to promote operands to
32-bit arithmetic.

Additionally, the `gen_expr` fast path (lines ~12555) bypassed the RPN evaluator for simple
`byte op byte` expressions and left the result in A, while the LONG assignment handler expected
the result in MATH0 (4 bytes). This caused LONG assignments to read uninitialised MATH0 data.

A second bug: the peephole optimizer (redundant-LDA elimination) did not treat `JSR` as
clobbering registers or memory, so `LDA MATH0` after `JSR ADD32` was incorrectly removed,
causing wrong values to be stored in LONG variables under `-O1`.

### Root Cause

1. `is_32 = left_width > 2 or right_width > 2` was computed with natural operand widths; byte/word
   operands never set `is_32=True` so the 32-bit path and ADD32/MUL32 etc. were never selected.
2. `gen_expr` fast path at line ~12555 fires for `(Identifier|IntLiteral) op (Identifier|IntLiteral)`
   with byte operands regardless of `assign_target_type`.
3. The `-O1` redundant-LDA peephole scanned back through `JSR` without stopping.

### Changes

- **`codegen_expr.py`** — LONG-target widening, after popping operands from eval_stack:
  - Records `_nat_left_width` / `_nat_right_width` (natural byte footprint) immediately after pop.
  - Detects `_long_target_widen` flag when `assign_target_type.base == "LONG"`.
  - `both_byte` (fast-path byte ops) gains `and not _long_target_widen` so byte operands are not
    handled by the 8-bit fast path when the target is LONG.
  - `_long_target_widen` guard added to `gen_expr` fast path (`_long_target_arith` check at
    line ~12565): prevents the accumulator-only path for arithmetic/bitwise ops with LONG target.
  - Fast-path immediate bitwise: `is_32_bitwise |= _long_target_widen`; `width = 4` for LONG;
    uses `_nat_left_width` for `emit_move_to_math` width; zero-extends pre-existing MATH0.
  - Early widening before `is_32` check: when `_long_target_widen`, bumps both operand widths
    to 4, causing `is_32 = True` and routing to the 32-bit path.
  - 32-bit path: all `emit_move_to_math` calls now use `_nat_*_width` (not widened widths) so
    byte/word variables are not read beyond their actual memory size; zero-extends pre-existing
    MATH0/MATH1 values when their natural width < 4.
  - Line ~831: `eval_stack.append(("MATH0", 4 if _long_target_widen else node.width))` so
    downstream consumers see the 4-byte result width.

- **`codegen_expr.py`** line ~2932 — JSR added to the clobbering-instruction set in the
  redundant-LDA elimination peephole: a `JSR` between `STA X` and `LDA X` prevents removal
  since the called routine may have modified X and the registers.

### Tests Added (219–222)

- **`tests/pass/219-long-target-byte-add/`**: `long l = byte_a + byte_b` and `long l = byte_a - byte_b`;
  verifies 32-bit result (byte 200+200 = 400, not 144); all 4 sub-tests pass (result=4).
- **`tests/pass/220-long-target-byte-mul/`**: `long l = byte_a * byte_b`, `/`, `%`;
  200×200=40000, 200/5=40, 200%7=4 (result=3).
- **`tests/pass/221-long-target-word-add/`**: WORD operands widened to LONG — `$8000 + $8000 = 65536`,
  `$C000 - $4000 = 32768`, `$100 * $100 = 65536` — all requiring bits beyond 16 (result=3).
- **`tests/pass/222-long-target-byte-bitwise/`**: `long l = byte_a & byte_b` etc.; verifies
  result value AND that `HIGHW(l) == 0` (upper bytes are zero-extended) (result=6).

---

## Feature: WORD-target type-width widening for RHS arithmetic (2026-06-15)

### Problem

Expressions like `word w = byte_a + byte_b` or `word w = byte_a * byte_b` silently truncated
results to 8 bits, losing the high byte. The type system always gave byte operands width=1, so
8-bit routines were selected even when the WORD assignment target required 16-bit arithmetic.
A separate direct-optimization path for `word_var = byte_var + imm` read `byte_var+1` (garbage)
as the high byte of the byte operand.

### Root Cause

The `assign_target_type` mechanism only performed BYTE-target narrowing (reducing operands to 1
byte). No widening existed: a WORD target did not force operands or routines up to 16-bit. The
direct `word_var = var + imm` optimizer at line ~13505 assumed `var` was a WORD variable.

### Changes

- **`codegen_expr.py`** — WORD-target widening block added after the BYTE-narrowing block:
  - Saves `_load_left_width` / `_load_right_width` (natural byte sizes for memory loads) before widening, preventing `LDX var+1` reads on byte variables.
  - Adds widening: when target is WORD, `left_width = max(left_width, 2)` and same for right for ADD, SUB, MUL, DIV, MOD, AND, OR, XOR.
  - Computes `_eff_width = max(left_width, right_width)` and propagates it to all eval_stack appends in this BINOP handler (power-of-2 shift, inline const add/sub, MUL/DIV/MOD routine path, ADD/SUB routine path, bitwise ops).
  - Extends `force_word_operands` to all 16-bit routines so byte operands get MATH0+1/MATH1+1 zero-extended at store time.
  - Pre-zero-extends MATH0/MATH1/AX/A values that are being widened (clears the high byte before a word routine reads it).
  - All load calls now use `_load_left/right_width` for the `is_16bit` flag so byte variables are not read as words.
  - Inline const ADD/SUB with widened byte left: emits `LDX #$00` before `STX MATH0+1`.
  - Power-of-2 shift with widened byte: wraps load in `suppress_byte_return_x=False` to get `LDX #$00` zero-extension.
  - `_skip_math_for_inline_mul` shift-add condition uses `_load_left_width` (not `left_width`) so byte×const shift-add still triggers in WORD context.

- **`codegen_expr.py`** line ~13544 — direct `word_var = var + imm` optimizer now emits `LDA #$00` instead of `LDA var+1` when `var` is a BYTE variable (width < 2), zero-extending correctly before adding the high byte of the immediate.

### Tests Added

- **`tests/pass/214-word-target-byte-add/`**: `word w = byte_a + byte_b`, a=200, b=100 → 300 = $012C
- **`tests/pass/215-word-target-byte-mul-runtime/`**: `word w = byte_a * byte_b`, a=b=200 → 40000 = $9C40
- **`tests/pass/216-word-target-byte-bitwise/`**: `word w = a & b`, `a | b`, `a ^ b`, a=b=$FF
- **`tests/pass/217-byte-target-word-operands/`**: Narrowing regression — `byte b = word_a + word_b` still gives low byte
- **`tests/pass/218-word-target-mixed-chain/`**: Chain covering shift-add, inline const add (small and word-size constant), power-of-2 multiply — all in WORD context

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

---

## Fix: Shift-add result width mismatch drops high byte (2026-06-15)

### Problem

`p1 = 40*y + x` (with p1 word, x/y byte) always stored 0 in the high byte of p1, even when
`40*y` overflows a byte (e.g. y=7 → 280 = $0118). The correct high byte was computed by the
shift-add but then discarded.

### Root Cause

`get_expr_width(40*y)` returns 1 (byte) because 40 ≤ 255 and `y` is byte. So the `BinaryExpr`
for `40*y + x` also gets node.width = 1. The shift-add however hardcodes `eval_stack.append(("AX", 2))` — a 16-bit result. The subsequent ADD BINOP handler used `node.width` (=1) for the result
eval_stack entry: `eval_stack.append(("MATH0", node.width))` = ("MATH0", 1). With width=1, the
word store emitted `LDX #$00` instead of `LDX MATH0+1`, zeroing the high byte.

### Change

- **`codegen_expr.py`** (routine ADD/SUB eval_stack append, line ~1074): replaced `node.width`
  with `max(node.width, left_width, right_width)` for the MATH0 result entry. This respects the
  actual width carried on the eval_stack by prior operations (e.g. shift-add) even when the type
  system has narrower knowledge.
- **`tests/pass/213-shiftadd-high-byte-word-result/`**: New regression test. `test(3, 7)` verifies
  `40*7 + 3 = 283 = $011B`, checking both low byte ($1B) and high byte ($01).

## Fix: Stale MATH0+1 in inline word-constant ADD/SUB (2026-06-14)

### Problem

When computing `word_expr + word_constant` where the left operand is in A:X registers and the
constant has a non-zero high byte (e.g. `$7800 + 40*y + x`), the inline ADD16 code path read
`MATH0+1` for the high byte of the left operand without first storing X there. The result was
that `MATH0+1` retained its value from the previous computation, and each call accumulated the
constant's high byte on top of stale state. In `GOTOXY`, this caused `cursor_ptr` to grow by
`$7800` on every invocation instead of being deterministically `$7800 + 40*y + x`.

### Root Cause

In `codegen_expr.py` (`_inline_add_sub_const` path, `BinOp.ADD`/`BinOp.SUB` with non-zero high
byte): `STX MATH0+1` was only emitted when `_iac_hi == 0` (needed for the INC/DEC carry
trick). When `_iac_hi != 0`, the code did `LDA MATH0+1; ADC #$hi` without ever storing X to
MATH0+1, so it used stale data.

### Change

- **`codegen_expr.py`** (inline add/sub constant path, lines ~1022-1025): Changed condition
  from `if _iac_a_has_low and _iac_hi == 0` to `if _iac_a_has_low` so that `STX MATH0+1` is
  always emitted when the left operand is in A:X registers — regardless of the constant's high byte.
- **`tests/pass/212-word-const-add-stale-math0/`**: New regression test. Calls a proc that
  computes `$7800 + 40*y + x` (y=0, x=0) twice and verifies both calls produce `$78` (not an
  accumulating value).

## Fix: #keep local variable gets no memory slot + spurious name rewrite (2026-06-09)

### Problem

A local variable declared with `#keep` inside a proc (e.g. `word tmp1 #keep`) that is only
referenced inside an ASM block was given no memory slot and no equate was emitted. ASM blocks
are raw strings invisible to the AST walker, so `tmp1` appeared unused and was pruned.

Additionally, when the equate WAS generated (`_SET_2K_MEM$TMP1 = __LVSLOT_3`), the name was
corrupted to `_SET_2K_MEM$__TMP1` because `_rewrite_internal_names` replaced `TMP1` with
`__TMP1` inside the proc-local name — the `$` separator was not in the regex boundary set.
As a side effect, the detector incorrectly inferred that the system temp `__TMP1` was in use
and allocated an extra 2 bytes for it.

### Root Causes

1. `prune_unused_locals` kept locals only if they were referenced in the body or had a fixed
   address. The `sym.is_keep` flag was never checked.
2. `_build_internal_name_regex` used `(?<![A-Za-z0-9_])` as word boundary, which does not
   exclude `$` — so `$TMP1` (inside `_SET_2K_MEM$TMP1`) incorrectly matched the rewrite rule.

### Changes

- **`compiler_pipeline.py`** (`prune_unused_locals`) — Added `or getattr(sym, 'is_keep', False)`
  to the symbol retention predicate, so `#keep` locals are never pruned regardless of whether
  they appear in the AST body.
- **`codegen_expr.py`** (`_build_internal_name_regex`) — Added `$` to the negative
  lookbehind/lookahead character class (`(?<![A-Za-z0-9_$])`) so that proc-local names
  containing `$TMP1` (e.g. `_SET_2K_MEM$TMP1`) are not rewritten.

### Correct usage for `#keep` locals in ASM blocks

```text
word tmp1 #keep
asm
    stz _SET_2K_MEM$TMP1     ; single underscore — use the declarator name uppercased
    stx _SET_2K_MEM$TMP1+1
end
```

### Tests

All 177 pass tests compile without error.

---

## Add GLOBAL_START label before globals initialization (2026-06-09)

### Change

Added `GLOBAL_START:` label immediately after `.segment "CODE"` and before the globals
initialization block, so the reset vector can jump directly to the program entry point.

Generated output:

```asm
.segment "CODE"
GLOBAL_START:
; Globals initialization
; Call MAIN
    JSR _MAIN
    JMP *
```

### Files

- **`codegen_expr.py`** (`gen_globals_header`) — one-line addition: `self.emit("GLOBAL_START:")`

### Tests

All 177 pass tests compile without error.

---

## Fix: #port struct field reads dead-store eliminated (2026-06-07)

### Problem

`_elim_dead_stores` (AST-level pass) correctly skips elimination when the LHS is a PORT
variable, but did NOT check whether the RHS reads from a port variable or port struct field.

In code like:

```text
tmp = ACIA.STATUS
tmp = ACIA.CONTROL
tmp = ACIA.COMMAND
tmp = ACIA.DATA
```

The first three reads were eliminated as "dead stores" because `tmp` is immediately overwritten.
However, reading a hardware port has observable side effects (clearing flags, advancing FIFOs)
that must not be suppressed.

### Root Cause

`_lhs_is_port` guarded writes to port LHS, but there was no equivalent guard for RHS port reads.
`sema.py` already propagates `is_port=True` from a `#port` struct definition to any variable of
that struct type, so the information was available — it just wasn't being checked for the RHS.

### Changes

- **`codegen_expr.py`** — Added `_expr_reads_port(expr)` helper (~30 lines) that recursively
  walks an expression tree and returns True if any node reads from a PORT variable or PORT struct
  field (via `Identifier`, `FieldAccess`, `BinaryExpr`, `UnaryExpr`, `SubscriptExpr`,
  `DerefExpr`, `CallExpr`).
- **`codegen_expr.py`** (`_elim_dead_stores`) — Added `not self._expr_reads_port(stmt.rhs)`
  guard so dead-store elimination never suppresses a port read.

### Tests

- **211-port-struct-no-dead-store**: declares a 4-field `#port` struct, reads all 4 fields
  consecutively into `tmp` (the exact bug pattern), then accumulates them independently into
  a sum. Checks that `result = $0A` ($01+$02+$03+$04). All 8 LDA instructions appear in the
  generated assembly with no "dead store eliminated" comments for the port reads.
- All 177 pass tests compile without error.

---

## Fix: module proc/func labels missing when `label_cleanup` drops them (2026-06-07)

### Problem

Procedures (and functions) defined in an included module (e.g. `vectors.zap`) were compiled
correctly by `gen_proc`, which emits their entry-point label (e.g. `_NMI_HANDLER:`). However,
the standalone `cleanup_labels` pass in `label_cleanup.py` subsequently removed those labels
because they were not the target of any JSR/JMP instruction in the generated code — interrupt
handlers are referenced only via `.word _NMI_HANDLER` in a vector table, which the old pass
did not recognise as a reference.

### Root Cause

`label_cleanup.cleanup_labels` was removing any label not reachable via JMP/JSR/Bxx or a
`#<`/`#>` immediate. This violated the stated design rule (CLAUDE.md): *"Only `__ZAP_*`
prefixed labels are compiler-generated internal labels. All other labels must be preserved by
optimization passes."* The internal `_remove_unreferenced_labels` in `codegen_expr.py` already
implemented this rule correctly (only removes `__ZAP_*`); `label_cleanup.py` did not.

### Changes

- **`label_cleanup.py`** — Rewrote `cleanup_labels` to only remove `__ZAP_*` prefixed labels
  that are unreferenced. All other labels (user proc/func entries, ASM-block labels, math
  routines, variable declarations) are kept unconditionally. ASM blocks are skipped entirely.

### Tests

- All 176 pass tests still compile without error.
- Manual verification: `vectors.zap` module procs now emit `_VECTORS:`, `_NMI_HANDLER:`,
  `_IRQ_HANDLER:`, `_RESET_HANDLER:` labels in the output.

---

## `#asm` on `proc`/`func`: emit equates before body; extend to `func` (2026-06-06)

### Problem

`proc #asm` previously had an early return that fired BEFORE parameter name equates and local
variable equates were emitted. Raw assembly in the body could not reference `_PROCNAME$PARAM`
symbols. Also, `#asm` was not supported on `func` declarations at all.

### Changes

- **`ast_nodes.py`** — Added `pure_asm: bool` and `asm_body: str` fields to `FuncDecl`
- **`parser.py`** (`parse_func`) — Added `#ASM` DECLMOD handling; consumes `TOK_ASM_BLOCK` and
  returns early with `pure_asm=True`, matching the existing `parse_proc` behaviour
- **`sema_func.py`** — Suppressed "FUNC must have RETURN" check for `pure_asm` funcs
- **`codegen_expr.py`** (`gen_proc`) — Moved pure_asm body emission to AFTER param equates and
  local equates; extracted reusable `_emit_pure_asm_body()` helper
- **`codegen_expr.py`** (`gen_func`) — Added pure_asm conditional (after equates, no RTS)
- **`compiler_pipeline.py`** — Threads `pure_asm`/`asm_body` through `FuncDecl` DCE rebuild
- **`module_system.py`** — Extended `func #asm` body-skip logic alongside existing `proc #asm`

### Tests

- **209-pure-asm-proc-params**: `proc my_poke(byte val) #asm` — verifies param equate generated
  and assembly can reference `_MY_POKE$VAL`; stores to fixed address 0x4200, ref: `4200: 42`
- **210-pure-asm-func**: `func byte add_bytes(byte a, byte b) #asm` — verifies func #asm works
  end-to-end; adds 3+4 in assembly, result stored to `result @ $4200`, ref: `4200: 07`
- All 176 pass + 139 fail tests pass.

### VS Code / IDE

- **`zap.tmLanguage.json`** — Added `proc-asm-block` as the first repository entry and first
  include in the top-level patterns array. `begin` matches any `proc`/`func` declaration line
  that contains `#asm`; `beginCaptures` applies `#keywords`, `#attributes`, `#storage-types`,
  and `#numbers` sub-patterns to the header so `proc`/`func`/`byte`/`word`/`#asm`/`#noexport`
  all remain correctly coloured; body lines get `source.ca65` embedding; `end` closes the block.
  Putting it in the base grammar (not injection) avoids injection-priority issues where the base
  grammar's `keywords` rule would win at position 0 before the injection `begin` could match.
- **`zap-ca65.injection.json`** — Kept for inline `asm...end` blocks only (unchanged behaviour).
- **`zap-language-0.9.4.vsix`** — Rebuilt with `vsce package --no-dependencies`

---

## KNOWN_LIMITATIONS: "No Struct Arithmetic" rephrased for clarity (2026-04-23)

- Expanded the one-line note into a short narrative section with rationale, an
  explicit list of blocked operators, an example contrasting what is and isn't
  allowed (scalar fields and struct pointers still work), and a workaround.
- Behavior of the compiler is unchanged; pure documentation clarification.
- Cross-check: [docs/ERROR_MESSAGES.md](docs/ERROR_MESSAGES.md) and
  [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) already consistent — no changes
  needed there.

---

## GitHub Pages site with ZAP! syntax highlighting (2026-04-15)

### Phase 1 — Restructure

- Renamed `DOC/` → `docs/` (via `git mv`, preserves history)
- Updated references in: `README.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `.github/pull_request_template.md`, `.github/ISSUE_TEMPLATE/feature_request.md`, `IDE_Integration/dushino.zap-language/README.md`, `lib/README.md`, `CLAUDE.md`
- Historical log entries in `PROGRESS.md` and `memory/MEMORY.md` intentionally left as-is

### Phase 2 — Jekyll scaffold

- `docs/_config.yml` — `just-the-docs` remote theme, kramdown with highlighter disabled (so Prism handles all highlighting), search enabled, "Edit on GitHub" link
- `docs/index.md` — landing page adapted from README with quickstart and nav buttons
- `docs/Gemfile` — pins `github-pages` gem so local preview matches GitHub's build
- Front matter added to all 8 doc files with `nav_order` for sidebar ordering
- `docs/PROGRESS.md` (stale 176-line duplicate from old `DOC/`) excluded from Jekyll build via `_config.yml` — flagged for removal separately

### Phase 3 — Prism.js integration

- `docs/_includes/head_custom.html` — loads Prism 1.29.0 from cdnjs with SRI hashes, imports bash/python/json/yaml/makefile/batch built-in languages, loads custom ZAP! language, triggers `highlightAll()` on DOMContentLoaded
- Style tweaks for code blocks (border-radius, font, color accents for ZAP!-specific tokens)

### Phase 4 — Custom ZAP! language for Prism

- `docs/assets/prism/prism-zap.js` — ~100 lines of JavaScript
- Ports all patterns from `IDE_Integration/dushino.zap-language/syntaxes/zap.tmLanguage.json`
- Covers: comments (block + line), strings with escapes, preprocessor directives, attribute modifiers, types (`byte`/`word`/`long`), storage (`const`/`static`), control-flow keywords, numbers (hex/binary/decimal/char literal), function calls, `@` address operator, operators, punctuation
- Case-insensitive patterns (ZAP! is case-insensitive for identifiers)

### Phase 6 — README polish

- Added "Docs" badge linking to `dushino.github.io/ZAP-compiler/`
- Added "Browse online" callout above the doc file list

### Next (user action)

- Push changes to GitHub
- Repo Settings → Pages → Source: Deploy from a branch → `main` / `/docs` → Save
- Wait ~1 min for first build, then visit the Pages URL to verify

### Flagged for approval (destructive)

- `docs/PROGRESS.md` — stale 176-line duplicate of the root `PROGRESS.md`. Should be deleted with `git rm docs/PROGRESS.md` once confirmed it's not referenced anywhere important.

---

## Public release preparation (2026-04-14)

### Project files added

- `CONTRIBUTING.md` — bug report / feature request / PR rules
- `CODE_OF_CONDUCT.md` — short, project-specific community standards
- `SECURITY.md` — vulnerability reporting policy and scope
- `CHANGELOG.md` — Keep a Changelog format, populated from project history

### .github/ infrastructure

- Issue templates: `bug_report.md`, `feature_request.md`, `config.yml` (links blank issues to Discussions)
- Pull request template with test/docs checklist
- CI workflow `.github/workflows/test.yml`: runs `make tests` on Ubuntu with cc65, plus Python compileall lint

### Personal path cleanup

- `make_dist.bat` / `make_dist.sh` now use `ZAPC_INSTALL_DIR` env var (default `~/local/bin` / `%USERPROFILE%\local\bin`)
- `work/go.bat` / `benchmarks/go.bat` now use `ALTIRRA` env var
- `.gitignore` extended: `.venv/`, `venv/`, `*.spec`, `generated_tests/*.s`, `work/*.s`, `benchmarks/*.s`, `Internal_DOC/`

### Version sync

- IDE extension `package.json` version aligned to compiler `0.9.4` (was `1.0.0`)

### README rewrite

- Added badges (license, version, CI, PRs welcome)
- Added Quickstart with Hello World example
- Added direct install instructions (binary + source build)
- Linked CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, CHANGELOG
- Linked all DOC/ files

### Documentation

- Added "Building the Compiler from Source" section to `DOC/GETTING_STARTED.md`
- Documents `make_dist.sh` / `make_dist.bat` scripts and PyInstaller requirement
- Fixed stray unclosed code block in "Setting Up ZAP!" section

### Flagged for user approval (destructive ops)

- 226 already-tracked generated `.s` files in `generated_tests/`, `work/`, `benchmarks/` contain personal paths in source comments — need `git rm --cached` to untrack
- `_backup/amber/` contains 3 unused icon backup files — candidate for removal
- `Internal_DOC/` (todo.md, building_blocks.md, prompts.md) tracked but now gitignored — needs `git rm --cached -r` to untrack

---

## Standard library redesign: ERRNO, CIO, print functions (2026-04-02)

### ERRNO enum — Atari CIO status codes

- Replaced POSIX-based ERRNO enum (76 entries) with native Atari CIO status byte values (28 entries)
- `ERRNO.OK = 0` (API level), `ERRNO.SUCCESS = 1` (raw CIO), errors at $80-$FF
- All atari_stdio.zap references updated to new names (e.g., `EBADF` -> `NOT_OPEN`, `ENODEV` -> `NONEXISTENT_DEV`)

### CIO function redesign

- Removed special-case return semantics for single-byte GetChr (was returning char in A, now always returns status)
- Status read from Y register (`sty _CIO_RV`) instead of `IOCB[ch].ICSTA` (ICSTA was unreliable)
- Bit 7 check for success/error: `(rv & $80) == 0` -> `ERRNO.OK` (CIO returns various success codes like $01, $03)
- `cio_char` module-level byte stores accumulator value after CIO call

### File I/O fixes

- `fgetc`: uses `@cio_char` as 1-byte buffer (accumulator unreliable on EOF); returns char for both OK and EOF status
- `fputc`: implemented — stores char in `cio_char`, passes `@cio_char` with len=1 to CIO PutChr
- `fputs`: implemented — passes string pointer and `strlen(str)` to CIO PutChr
- EOF only checked on read operations (fread, fgetc), not writes — matches POSIX semantics
- `checkeof` removed from `fwrite`

### BCD decimal print engine (shared)

- Unified `printb`/`printw`/`printl` via shared 6502 BCD double-dabble algorithm (`SED` mode)
- `print_convert()`: 32-iteration ASM loop converts 32-bit binary to 10 packed BCD digits (~960 cycles fixed)
- `print_decimal()`: shared output with leading-zero suppression and right-alignment
- `printb(byte, lzero, ralign)`: 3-digit decimal (rewritten from repeated-subtraction)
- `printw(word, lzero, ralign)`: 5-digit decimal (new)
- `printl(long, lzero, ralign)`: 10-digit decimal (new)
- `putxw(word)`: 4-digit hex via `HIGH()`/`LOW()` + `putx()` (new)

### Documentation

- STDLIB.md: ERRNO table, File I/O section, CIO internals, KEY enum, print functions all updated
- atari_stdio.zap: header comments updated

### New tests

- **pass/207-print-decimal**: printb/printw/printl/putxw with all argument combinations
- **fail/printb-word-arg**: printb rejects word argument
- **fail/printw-long-arg**: printw rejects long argument
- **fail/putxw-long-arg**: putxw rejects long argument

**Files changed**: errno.zap, atari_stdio.zap, STDLIB.md

---

## Argument width validation for proc/func calls (2026-04-02)

### Compile-time type width checking

- Passing a wider type to a narrower parameter is now a compile-time error (WORD->BYTE, LONG->BYTE, LONG->WORD)
- **Exception**: constant expressions that fit in the parameter width are allowed (e.g., `foo(42)` for BYTE param)
- Error messages suggest correct narrowing functions: `LOW()`, `HIGH()`, `LOWW()`, `HIGHW()`
- Validation shared via `validate_call_arg_widths()` in sema_shared.py
- `ProcSymbol` and `FuncSymbol` now store `param_types: list[SemType]` for per-parameter type info
- All 3 call sites covered: proc body calls, func body calls, function-as-expression calls

### New tests

- **pass/206-arg-width-valid**: All valid combinations (same type, narrower-to-wider, constants that fit, LOW/HIGH/LOWW/HIGHW narrowing, pointer-to-pointer)
- **fail/145-arg-word-to-byte**: WORD var to BYTE param
- **fail/146-arg-long-to-byte**: LONG var to BYTE param
- **fail/147-arg-long-to-word**: LONG var to WORD param
- **fail/148-arg-const-overflow-byte**: Constant 256 to BYTE param

**Files changed**: symbols.py, sema_shared.py, sema_proc.py, sema_func.py, sema_expr.py, compiler_pipeline.py

---

## PEEK/POKE type validation (2026-04-02)

### Type checking added

- **PEEK(address)**: address must be BYTE or WORD; LONG rejected with hint to use LOWW()/HIGHW()
- **POKE(address, value)**: address must be BYTE or WORD (same rule); value must be BYTE — WORD rejected with LOW()/HIGH() hint, LONG rejected with LOW()/HIGH()/LOWW()/HIGHW() hint
- Validation shared via `validate_poke_types()` in sema_shared.py (called from both sema_proc.py and sema_func.py)

### New tests

- **pass/205-peek-poke**: PEEK/POKE with byte addr, word addr, literal addr, expression addr, LOWW/HIGHW of long addr; POKE with byte value, LOW/HIGH of word, LOW/HIGH of LOWW/HIGHW of long
- **fail/141-peek-long-addr**: PEEK with raw LONG address
- **fail/142-poke-long-addr**: POKE with raw LONG address
- **fail/143-poke-word-value**: POKE with raw WORD value
- **fail/144-poke-long-value**: POKE with raw LONG value

**Files changed**: sema_expr.py, sema_shared.py, sema_proc.py, sema_func.py, sema.py (import cleanup)

---

## Peephole optimization session (2026-03-26)

**Benchmark**: Sieve of Eratosthenes, ZAP! **0.830s** vs Action! 1.52s (PAL, SDMCTL=0, -6502 -O1)
**ZAP! is 45.4% faster than Action!** — down from 1.88s at start of optimization work.
**Broke the 1-second barrier (0.992s), then reached 0.830s with LSR Step 3!**

### Optimizations implemented

- **OPT-D**: Dead low-byte CMP when const_lo==0 in word-vs-constant comparisons
- **OPT-B/A**: TMP2 round-trip elimination for constant byte array stores
- **OPT-C**: Inline ADD16/SUB16 with constant (skip JSR overhead)
- **OPT-F**: 65C02 `STA (zp)` without LDY#$00 (with Y-safety fix for word stores)
- **OPT-G**: Direct hi-byte load for word Identifier index (skip LDX/TXA)
- **MATH0 round-trip peephole**: Eliminate STA/LDA MATH0 across BCC/INC/label gaps
- **Branch threading**: Bxx label → Bxx far_target when label is JMP trampoline
- **Unreferenced label removal**: Clean `__ZAP_*` labels after threading (respects ASM blocks)
- **Branch inversion fix**: BCC body / JMP end / body: → BCS end (label-aware)
- **Loop strength reduction Step 1**: Running pointer in TMP0 for `arr[loop_var]` in simple for loops
- **Loop strength reduction Step 2**: Dedicated TMP2 pointer for `arr[loop_var]` reads in complex for loops (if/while in body)
- **Loop strength reduction Step 3**: While-loop pointer walking — eliminates loop variable entirely, replaces `while k <= N; arr[k] = val; k += stride` with pointer comparison + indirect store + pointer add
- **Loop-invariant hoisting**: LDY#$00, LDA#const moved before loop when body doesn't modify them
- **Generalized inline add/sub**: Skip MATH0 store when left operand already in A/X
- **Shift scratch optimization**: Power-of-2 shift uses MATH0 directly when followed by inline add
- **Dead register elimination**: LDX addr / STX addr → remove STX; dead LDX across BCC/INC/label

### Benchmark journey

| Point | Time | vs Action! |
| ------- | ------ | ----------- |
| Start (no optimizations) | 1.88s | 24% slower |
| After peephole opts | 1.158s | 24% faster |
| After LSR Step 1 (init loop) | 1.108s | 27% faster |
| After branch fixes + hoisting | 1.052s | 30.8% faster |
| After LSR Step 2 (main loop) | **0.992s** | 34.7% faster |
| After LSR Step 3 (inner loop) | **0.830s** | **45.4% faster** |

### Code quality improvements

- Eliminated global mutable state in dce.py (stmt_src passed as parameter)
- Narrowed exception catches in compiler.py (was `except Exception`)
- Modernized type hints across 12 files (Optional→X|None, List→list, etc.)
- Added module docstrings to 6 files
- Translated all Czech comments to English
- Fixed 9 Pylance type errors across 4 files
- grammar.ebnf: added preprocessor/diagnostic/incbin rules
- New DOC/ERROR_MESSAGES.md error message guide
- Removed redundant DOC/README.md (keep root only)
- Updated CLAUDE.md with ASM block optimization rule

**Files changed**: codegen_expr.py (peephole passes, LSR, inline add/sub, branch threading), dce.py, compiler_pipeline.py, compiler.py, errors.py, symbols.py, sema_func.py, sema_expr.py, + 12 files (type hints)
**Tests**: 170 pass, 125 fail (expected), full `make tests` verified

---

## Fix word-vs-constant comparison codegen and word-index array subscript (2026-03-25)

**Problem 1 — CMP instead of CPX**: In `_gen_conditional_branch()`, the word-identifier-vs-constant fast path for LT/GT/GE used `CMP` after `LDX high_byte`, comparing the accumulator (stale value) instead of X register against the high-byte constant.

**Problem 2 — Missing BNE in LT**: After `BCC lbl_true` (high < const_hi), the code fell through to low-byte comparison even when high > const_hi. Example: `$0300 < $02FF` would incorrectly evaluate to true.

**Problem 3 — LE compared low byte first**: Starting with the low byte ignores the significance of the high byte. `$0200 <= $01FF` would be true because `$00 < $FF`.

**Problem 4 — GT/GE completely broken**: GT used `BCS lbl_true / BNE lbl_true` which covers all cases (always true). GE had similar unreachable-branch issues.

**Problem 5 — `LDX #$00` clobbered word index**: In `_gen_subscript()`, for byte-element arrays (`element_width == 1`) with a word index, the code zeroed X (`LDX #$00`) after `gen_expr(index)` loaded the 16-bit index into A/X. This discarded the high byte, making array access wrong for indices >= 256.

**Fix**: Rewrote all four relational operators (LT/LE/GT/GE) in the word-vs-constant path to match the correct algorithms already present in the A/X-preloaded path (lines 15607-15665). For the subscript bug, added a type check: only zero X when the index is BYTE-typed.

**Fix (phase 2)**: Comprehensive word-index support across all codegen paths:

1. **Dead code elimination in RPN power-of-2 multiply**: `rpn_eval_to_code()` unconditionally stored operands to MATH0/MATH1 before detecting power-of-2 optimization. Added early detection (`_skip_math_for_inline_mul`) to skip dead MATH0/MATH1 stores. Saves 4 instructions per `i * 2` pattern.

2. **`_gen_index_multiply()` upgraded with `word_index` parameter**: New `_gen_index_multiply_word()` handles 16-bit A/X index pairs. All paths (power-of-2, shift-add, fallback) use TMP3/TMP3+1 for 16-bit shift/accumulate.

3. **`_gen_subscript()` element_width==2 fast path guarded**: The `ASL A` fast path (byte index only) now checks index type. Word indices fall through to the general path which calls `_gen_index_multiply(word_index=True)`.

4. **`gen_assign()` element_width==2 inline path unified**: Replaced inline `ASL A / LDX #$00` with `_gen_index_multiply(2, word_index=...)` call, sharing logic with the read path.

5. **All `_gen_index_multiply` callers audited**: Added `word_index=True` for multi-dim stride (line 8368), pointer arithmetic `_gen_add`/`_gen_sub`, and address-of array element. X-indexed store path (`STA arr,X`) now guards against arrays where max offset > 255.

**Files changed**: `codegen_expr.py` (`rpn_eval_to_code`, `_gen_index_multiply`, `_gen_index_multiply_word` (new), `_gen_subscript`, `gen_assign`, `_gen_add`, `_gen_sub`, `_gen_multidim_subscript`, addr-of handler)
**Tests**: 170 pass (new: 203-word-compare-const, 204-word-index-array), 125 fail (expected) — no regressions

---

## Sieve peephole optimizations (2026-03-25)

Targeted optimizations identified by analyzing the Sieve of Eratosthenes generated assembly. Benchmark: ZAP! 1.88s vs Action! 1.52s on PAL Atari 800 (before these opts).

**OPT-D — Dead low-byte comparison when const_lo==0**: For word-vs-constant comparisons where the constant's low byte is $00 (e.g., `i < 8192` where 8192=$2000), the low-byte `CMP #$00 / BCC` is dead code. Eliminated for LT, LE, GT, GE. Saves 4 instructions per loop iteration for aligned constants. Applied in `_gen_conditional_branch()`.

**OPT-B/A — TMP2 round-trip elimination for constant array stores**: When storing a constant to an array element (`flags[i] = 0`), the compiler saved the constant to TMP2, computed the address, then reloaded from TMP2. Now computes the address first and stores the constant directly. Saves 4-6 instructions per store. Added early-return path in `gen_assign()` Case 2 for `IntLiteral` RHS.

**OPT-C — Inline word add-constant**: `JSR __ADD16_AX` for adding a constant (e.g., `i*2+3`) replaced with inline `CLC/ADC #imm/STA/BCC/INC` (or full 16-bit path for hi != 0). Eliminates JSR/RTS overhead + MATH1 loading. Added `_inline_add_sub_const` flag in `rpn_eval_to_code()` with both ADD and SUB support.

**OPT-F — 65C02 indirect addressing peephole**: `LDY #$00 / STA (zp),Y` → `STA (zp)` on 65C02. New `_65c02_indirect_no_y()` pass in `peephole_optimize()`. Guarded by `self.is_65c02`. Saves 2 bytes + 2 cycles per occurrence. 6502 mode unchanged.

**OPT-G — Direct hi-byte load for word Identifier index**: When the index is a simple word Identifier and the array base is a const label, load the high byte directly with `LDA var+1` instead of `LDX var+1 / TXA`. Saves 2 instructions per array access. Applied in `_gen_subscript()` and `gen_assign()` Case 2a.

**65C02 peephole Y-safety fix (2026-03-26)**: The `_65c02_indirect_no_y` peephole removed `LDY #$00` before `STA/LDA (zp),Y` → `STA/LDA (zp)` but didn't check if subsequent instructions (INY for word high-byte stores) depended on Y=0. Fixed by scanning forward after replacement to check for Y reads before the next LDY reset. Tests 162, 167, 176, 177 were affected (O1 variant only).

**Code quality review (2026-03-26)**: Eliminated global mutable state in dce.py (stmt_src passed as parameter), narrowed broad exception catches in compiler.py, modernized type hints (Optional→X|None) across 12 files, added module docstrings to 6 files, translated all Czech comments to English, removed duplicate docstrings in errors.py.

**Files changed**: `codegen_expr.py` (`_gen_conditional_branch`, `gen_assign`, `rpn_eval_to_code`, `peephole_optimize`, `_65c02_indirect_no_y`), `dce.py`, `compiler_pipeline.py`, `compiler.py`, `errors.py`, + 12 files (type hint modernization)
**Tests**: 170 pass, 125 fail (expected) — full `make tests` verified including simulator

---

## BYTE-target narrowing: 16-bit → 8-bit for byte assignments (2026-03-24)

**Problem**: `byte rv += fwrite(...)` generated 16-bit arithmetic (`JSR __ADD16`, stack-save/restore of garbage high byte, TMP0 round-trip) because `fwrite` returns WORD and the type promotion picked ADD16 for BYTE+WORD. But only the low byte of the result is stored — the high byte is wasted.

**Insight**: For ADD, SUB, AND, OR, XOR, the low byte of the result depends only on the low bytes of the operands. When the assignment target is BYTE, we can safely narrow WORD operands to BYTE and use inline 8-bit arithmetic.

**Fix**: In `_gen_binary` (codegen_expr.py), when `assign_target_type.base == "BYTE"` and the operator is ADD/SUB/AND/OR/XOR, set `result_16_temp = False` to force 8-bit path. Guards: do not narrow pointer arithmetic or address expressions. Clear `assign_target_type` after the decision to prevent leakage into sub-expression evaluation (LHS pointer computation).

Also added matching narrowing in the RPN evaluator for when the RPN path is used.

**Before** (14 instructions): `LDA rv; PHA; TXA; PHA; ...; JSR __ADD16; STA rv`
**After** (7 instructions): `LDA rv; PHA; ...; STA __TMP0; PLA; CLC; ADC __TMP0; STA rv`

**Files changed**: `codegen_expr.py` (`_gen_binary`, `rpn_eval_to_code`)

**Fix for test 167**: The narrowing leaked into pointer sub-expressions via `assign_target_type` not being cleared in `_gen_field_access` before evaluating `gen_expr(expr.object.pointer)`. `(sptr + 1)^.x = 99` narrowed the `sptr + 1` pointer arithmetic to 8-bit, losing the pointer's high byte. Fixed by saving/clearing `assign_target_type` around pointer evaluations in `_gen_field_access`.

---

## OPT-14: TMP0 round-trip elimination for 16-bit add after call (2026-03-24)

**Pattern** (11 instructions):

```asm
STA __TMP0; STX __TMP0+1; PLA; TAX; PLA; STA __MATH0; STX __MATH0+1;
LDA __TMP0; STA __MATH1; LDA __TMP0+1; STA __MATH1+1
```

**Replacement** (6 instructions):

```asm
STA __MATH1; STX __MATH1+1; PLA; STA __MATH0+1; PLA; STA __MATH0
```

**Savings**: 5 instructions per occurrence. Eliminates the TMP0 save/restore round-trip when a function call result (A/X) feeds into a 16-bit addition with a stacked operand (e.g., `rv += fwrite(...)`).

**Files changed**: `codegen_expr.py` (`peephole_optimize`, OPT-14 rule)

---

## atari_stdio.zap file I/O bug fixes (2026-03-24)

**Problem**: Multiple bugs in the Atari CIO-based file I/O functions prevented correct file read/write operations. The test program `test_stdio.zap` wrote "Hello!" to a file, read it back, but `puts(buf)` showed only 'o' instead of "Hello" (a compiler slot-aliasing bug, fixed separately) and all file operations used wrong success checks.

**Bugs fixed**:

1. `fclose`, `fread`, `fwrite`: checked `rv != 1` for error, but `CIO()` remaps Atari OK (1) → 0, so success = 0. Changed to `rv != 0`. The success path was dead code before this fix.
2. `checkeof`: checked `errno == 1` to clear EOF, but callers pass CIO's remapped value (0 = OK). Changed to `errno == 0`. EOF flag could never be cleared.
3. `fread`, `fwrite`: `checkeof` was only called in the (dead) success path. Moved before the error check so EOF (status 136) is always recorded.
4. `fgetc`: returned `buffer` (always 0) instead of the character. Rewrote to read ICSTA directly for status and return the character from CIO's accumulator result.
5. Header comment block updated to mark fread, fgetc, rename, remove as IMPLEMENTED.

**Files changed**: `work/lib/atari/atari_stdio.zap`

---

## Slot liveness / argument evaluation order bug fix (2026-03-24)

**Problem**: When a function call like `fwrite(fd, buf, strlen(buf))` had a nested call in a later argument, the codegen stored earlier memory-parameter values to their shared `__LVSLOT` slots before evaluating later arguments. If the nested call (`strlen`) used the same `__LVSLOT` for its own parameter, it clobbered the previously stored value. This caused `fwrite` to receive a corrupted buffer address — the exact bug observed in `test_stdio.zap` where `puts(buf)` showed only 'o' instead of "Hello".

**Root cause**: Two-layer problem:

1. **Codegen** (`_emit_call_args`): stored parameter slot values left-to-right immediately, without protecting them from nested `gen_expr` calls in later arguments.
2. **Liveness analysis** (`share_locals_liveness`): did not create interference edges between a callee's earlier parameters and the locals/params of functions called during evaluation of later arguments ("sibling-call" pattern).

**Fix (Layer 1 — codegen)**: Added deferred-store mechanism in `_emit_call_args`. When any later argument expression contains a function call, earlier memory-parameter values are pushed to the 6502 hardware stack instead of stored directly to `__LVSLOT`. After all argument expressions are evaluated, the deferred values are popped and stored to their parameter slots. Compile-time constant (IntLiteral) arguments use a late-store optimization that avoids the stack entirely.

**Fix (Layer 2 — liveness)**: Added a new interference phase in `share_locals_liveness` that walks all call expressions and adds edges between a callee's params `p[0..j-1]` and all locals/params of functions called during evaluation of arg `j`. This prevents the slot allocator from assigning conflicting slots in the first place.

**Files changed**: `codegen_expr.py` (`_emit_call_args`), `compiler_pipeline.py` (`share_locals_liveness`).

**Tests**: 168 pass + 128 fail tests all green. Two new regression tests added:

- `tests/pass/201-nested-call-args` — pointer/word params with nested calls
- `tests/pass/202-deferred-param-store` — exact fwrite/strlen pattern with 3 memory params

---

## `-ZPSTART` CLI parameter for Zero Page budget control (2026-03-18)

**Problem**: The compiler hardcoded `ZEROPAGE_SIZE = 256` and a heuristic offset of 64 bytes for system use, but real linker configs (e.g., Atari 8-bit: `$82`–`$FF` = 126 bytes) have much less ZP available. This caused `ld65` overflow errors.

**Solution**: New `-ZPSTART <addr>` CLI flag sets the first usable ZP address. Budget = `256 - addr`. Supports decimal and hex (`0x82`). The compiler now also accounts for shared ZP slot sizes when computing the ZP budget, preventing over-allocation.

**Files changed**: `compiler.py`, `compiler_pipeline.py`, `codegen_expr.py`, `work/go.bat`, `DOC/README.md`, `DOC/ARCHITECTURE.md`, `DOC/KNOWN_LIMITATIONS.md`.

---

## Optimisation: 16-bit → 8-bit Narrowing (OPT-A/B/C/E) (2026-03-17)

**Goal**: Minimise 16-bit operations to 8-bit when the compiler can prove at compile time that values fit in a byte.

### PREREQ: Array bounds info at codegen time

- Computed `_max_byte_offset = array_size * element_width` from `sym.array_dims` / `sym.array_len` in `_gen_subscript()`.
- `_offset_fits_byte = True` when max offset ≤ 255.

### OPT-A: Array subscript carry elimination

**Where**: `_gen_subscript()` fast path (element_width==2, const base label).
**Before** (12 instr): `ASL A; TAX; LDA #$00; ROL A; TAY; CLC; TXA; ADC #<lbl; STA TMP0; TYA; ADC #>lbl; STA TMP0+1`
**After** (7 instr): `ASL A; CLC; ADC #<lbl; STA TMP0; LDA #>lbl; ADC #$00; STA TMP0+1`
**Savings**: 5 instr × 3 instances in test_stdio = 15 instructions.

### OPT-B: Shift-multiply carry elimination

**Where**: `_gen_index_multiply()` power-of-2 and shift-add paths.
**Before** (e.g. ×16): `STA TMP3; LDA #$00; (ASL TMP3; ROL A)×4; TAX; LDA TMP3` (12 instr)
**After**: `(ASL A)×4; LDX #$00` (5 instr)
**Savings**: 7 instr × 2 instances = 14 instructions.

### OPT-C: WORD == 0 / != 0 → ORA pattern

**Where**: RPN evaluator (16-bit comparison), `_gen_relational()`, `_emit_relational_branch_impl()`.
**Before**: `LDA MATH0; CMP MATH1; BNE ...; LDA MATH0+1; CMP MATH1+1; BNE ...`
**After**: `LDA MATH0; ORA MATH0+1; BNE/BEQ ...`
**Savings**: 2 instr per comparison, 2 instances in test_stdio.

### OPT-E: WORD array index carry elimination

**Where**: `gen_assign()` subscript store path (element_width==2).
**Before**: `ASL A; LDX #$00; BCC skip; INX; skip:` (5 instr)
**After**: `ASL A; LDX #$00` (2 instr)
**Savings**: 3 instr per occurrence.

**Test results:** 166 pass / 125 fail — all OK.

---

## Bugfix: Two Peephole Optimizer Safety Issues (2026-03-17)

### Bug 1: `_replace_transfer_sta_with_direct_store` — wrong A-liveness check

**Symptom**: `-6502 -O1` variant of test 164 (struct-array-pow2-index) produced wrong values. The peephole removed `TXA; STA addr` → `STX addr`, but A's value (set by TXA) was needed by a subsequent `ASL A` sequence.

**Root cause**: `A_LOAD_MNEMONICS` included `ASL`, `LSR`, `ROL`, `ROR`, `ADC`, `SBC`, `AND`, `ORA`, `EOR`. These all **read A first** (A = A op operand), so A is live before them — they are not dead-A points. Only `LDA`, `TXA`, `TYA`, `PLA` truly reload A from scratch.

**Fix** (`codegen_expr.py`): Removed all read-modify-write mnemonics from `A_LOAD_MNEMONICS`, keeping only `{"LDA", "TXA", "TYA", "PLA"}`.

### Bug 2: `_indirect_word_load_store` — aliased pointer/store corruption

**Symptom**: `-6502 -O1` variant of test 103 (array_of_pointers) produced wrong pointer dereferences. The peephole reordered stores to write `addr+1` before the second `LDA (ptr),Y`, but `addr` and `ptr` were aliased via equates (both = `__LVSLOT_1`).

**Root cause**: Writing `addr+1` corrupted the pointer before the second indirect load when the store destination and the pointer variable shared the same zero-page slot.

**Fix** (`codegen_expr.py`): Added equate-aware alias detection — builds a map of label equates from the assembly, resolves both the pointer base and store address through the equate chain, and skips the optimization when they resolve to the same base.

**Test results:** 166 pass / 125 fail — all OK.

---

## Bugfix: Em-dash Encoding in Error Messages (2026-03-17)

**Symptom**: `struct-too-large` fail test showed `[MSG_MISMATCH]` — the em-dash character (`—`, U+2014) in the error message was corrupted by Windows console encoding (byte `0x97` instead of UTF-8 `0xE2 0x80 0x94`).

**Fix** (`sema.py`): Replaced em-dash with ASCII dash (`-`) in the struct-too-large error message. Updated `.err` and `.ref` files to match.

---

## IDE: ASM/END Keyword Highlighting in VS Code (2026-03-17)

**Symptom**: `asm` and `end` keywords inside ASM blocks were not syntax-highlighted as ZAP keywords — the injection grammar took over the entire region without preserving keyword scoping.

**Fix** (`zap-ca65.injection.json`): Added `beginCaptures` and `endCaptures` to explicitly assign `keyword.control.zap` scope to the `asm` and `end` keywords within the injection pattern.

---

## Optimisation: Indirect WORD Load-Store — Eliminate TAX Round-Trip (2026-03-17)

**Pattern**: When loading a WORD value from `(ptr),Y` (high byte first, then low byte) and immediately storing to a variable, the `TAX` / `STX var+1` round-trip is unnecessary — the high byte can be stored directly from A.

**Before** (7 instructions):

```asm
LDA (__TMP0),Y   ; high byte
TAX              ; save in X (unnecessary)
DEY
LDA (__TMP0),Y   ; low byte
STA _CURPTR
STX _CURPTR+1    ; from X (unnecessary round-trip)
```

**After** (5 instructions):

```asm
LDA (__TMP0),Y   ; high byte
STA _CURPTR+1    ; store directly from A
DEY
LDA (__TMP0),Y   ; low byte
STA _CURPTR
```

**Fix** (`codegen_expr.py`): Added `_indirect_word_load_store()` peephole pass (5th pass). Detects `LDA (ptr),Y; TAX; DEY; LDA (ptr),Y; STA addr; STX addr+1` and replaces with direct store pattern.

**Test results:** 166 pass / 125 fail — all OK.

---

## Optimisation: Branch Inversion Now Runs Unconditionally (2026-03-17)

**Change**: Moved `_branch_inversion()` from `-O1`-only (inside `peephole_optimize()`) to always run in the pipeline (before jump threading and label cleanup). This is a safe, size-reducing pass — replaces `Bxx skip; JMP target; skip:` with `B~xx target` when the target is within ±127 bytes.

**Example** (`repeat/until` loop):

```asm
; Before:                    ; After:
CMP #$03                    CMP #$03
BEQ __ZAP_endrepeat_36      BNE __ZAP_repeat_34
JMP __ZAP_repeat_34
__ZAP_endrepeat_36:
```

Saves 3 bytes per inverted branch (the JMP is eliminated).

**Fix** (`compiler_pipeline.py`): Added `cg.code = cg._branch_inversion(cg.code)` unconditionally before `jump_threading()`.

**Test results:** 166 pass / 125 fail — all OK.

---

## Optimisation: Eliminate Redundant RTS Before RTS (2026-03-17)

**Pattern**: `RTS` followed by labels/comments then another `RTS` — the first `RTS` is redundant because fall-through reaches the second one. Common in `switch/case` with `return` statements.

**Fix** (`jump_threading.py`): Added rule that scans past labels, comments, and blank lines after `RTS`. If the next real instruction is also `RTS`, the first one is dropped.

**Before**: Two separate `RTS` instructions with a label between them.
**After**: Single `RTS` after the label — serves both paths.

**Test results:** 166 pass / 125 fail — all OK.

---

## Optimisation: Eliminate Unnecessary LDX #$00 for BYTE Values (2026-03-17)

**Symptom**: `LDX #$00` was emitted after loading BYTE values in contexts where X is never used:

1. BYTE struct field loads in 8-bit comparisons (`if IOCB[i].ICHID == 255` — X unused by CMP)
2. BYTE variable loads before pointer stores (`dst^ = val` — only A stored via `STA (ptr),Y`)

**Root Cause**: Three locations did not honour `suppress_byte_return_x`:

1. `_emit_field_via_ptr` (BYTE load path) checked `target_is_byte` and `force_word_result` but NOT `suppress_byte_return_x`
2. `_gen_relational` did not set `suppress_byte_return_x` for 8-bit comparisons before evaluating operands
3. `_emit_relational_branch` (used by `if`/`while`) — same issue as above
4. DerefExpr ZP assignment path did not set `suppress_byte_return_x` before `gen_expr(rhs)` for BYTE targets

**Fix** (`codegen_expr.py`):

1. `_emit_field_via_ptr`: Added `and not self.suppress_byte_return_x` to the LDX #$00 guard
2. `_gen_relational`: Set `suppress_byte_return_x = True` for 8-bit comparisons around operand evaluation
3. `_emit_relational_branch`: Wrapper sets `suppress_byte_return_x = True` when both operands are BYTE (non-pointer)
4. DerefExpr ZP assignment: Set `suppress_byte_return_x = True` before `gen_expr(rhs)` when target is BYTE

**Test results:** 166 pass / 125 fail — all OK.

---

## Optimisation: Eliminate TMP2 Round-Trip for Struct Field Stores (2026-03-17)

**Symptom**: Assigning a simple variable or constant to a struct field accessed via pointer/subscript (e.g., `IOCB[ch].ICBL = len`) generated unnecessary `STA __TMP2` / `STX __TMP2+1` stores followed by loads from TMP2. The 9-instruction sequence could be reduced to 6.

**Root Cause**: `gen_assign` always saved the RHS value (A/X) to TMP2 before calling `_gen_field_access`, even when the RHS was a simple variable that could be reloaded directly. The store path in `_emit_field_via_ptr` then loaded from TMP2 instead of the original source.

**Fix** (`codegen_expr.py`):

1. Added `rhs_asm` / `rhs_hi_asm` optional parameters to `_emit_field_via_ptr` — when provided, loads from the original source instead of TMP2.
2. Propagated these parameters through `_gen_field_access` to all store paths (SubscriptExpr, DerefExpr, Identifier base, nested FieldAccess).
3. Added early-exit in `gen_assign` before `gen_expr(rhs)`: when LHS is FieldAccess and RHS is Identifier or IntLiteral, skip `gen_expr(rhs)` and TMP2 save entirely, passing the source ASM name directly.

**Before** (9 instructions):

```asm
LDA _CIO_LEN      ; gen_expr
LDX _CIO_LEN+1
STA __TMP2         ; save to TMP2
STX __TMP2+1
LDY #$08
STA (__TMP0),Y     ; A still had low byte
LDA __TMP2+1       ; reload high byte from TMP2
INY
STA (__TMP0),Y
```

**After** (6 instructions):

```asm
LDA _CIO_LEN       ; load directly from source
LDY #$08
STA (__TMP0),Y
LDA _CIO_LEN+1     ; load high byte directly
INY
STA (__TMP0),Y
```

**Applies to**: All struct field stores via pointer/subscript with Identifier or IntLiteral RHS (BYTE and WORD types). LONG fields are unaffected (use MATH0).

**Test results:** 166 pass / 125 fail — all OK.

---

## IDE: Code Formatting (2026-03-16)

**Document formatter** (`extension.js`): `formatZapDocument()` registered via `registerDocumentFormattingEditProvider`. Triggered by Shift+Alt+F / right-click → Format Document. Normalises indentation using two regex rules:

- Decrease level **before** line: `end`, `else`, `elseif`, `until`, `case`, `.else`, `.endif`
- Increase level **after** line: `proc`, `func`, `if`, `elseif`, `else`, `while`, `for`, `repeat`, `switch`, `case`, `asm`, `struct`, `enum`, `.ifdef`, `.ifndef`, `.else`

**Auto-indent on Enter** (`language-configuration.json`): Added `indentationRules` with `increaseIndentPattern` and `decreaseIndentPattern`. Pressing Enter after a block-opening keyword automatically indents the next line; typing `end`/`else`/etc. auto-de-indents the current line. Patterns are case-insensitive (character class style, consistent with existing folding markers).

---

## Bug Fix: Unknown Type Name Not Detected (2026-03-16)

**Symptom**: Writing `char abc` or `int abc` as a global variable produced no compiler error. The invalid type name was silently ignored.

**Root Cause**: The parser's global-scope loop had a catch-all `elif self.cur.type == TOK_IDENT: self.advance()` branch intended for stray BOM characters. When `char` (an IDENT, not a TOK_TYPE) was followed by `abc` (another IDENT), both were silently skipped.

**Fix** (`parser.py`): In the stray-identifier branch, peek at the next token. If the next token is also `TOK_IDENT` or `TOK_TYPE`, raise `"Unknown type 'X'"` immediately — this is an invalid type declaration, not a stray BOM.

**Secondary fix** (`sema.py`): Added a validation guard in `DeclarationAnalyzer.analyze()` — if the type is not a known struct and not in `{"BYTE", "WORD", "LONG"}`, raise `"Unknown type 'X'"`. This is a defense-in-depth check for declarations that reach sema with invalid types.

**New test**: `tests/fail/invalid-type-name/` — `char abc` at global scope → `1:1: error: Unknown type 'CHAR'`.

**Test results:** 166 pass / 126 fail — all OK.

---

## LONG Datatype Gap Fixes + Subscript Speed-Up (2026-03-16)

### Phase 1: element_size=2 TAY fast path in `_gen_subscript`

For `array[var_index]` where element_size=2 and base is a constant label, added a dedicated fast path that uses direct register shifts instead of TMP3 memory operations. Replaces `STA TMP3 / LDA #$00 / ASL TMP3 / ROL A / TAX / LDA TMP3` with `ASL A / TAX / LDA #$00 / ROL A / TAY / CLC / TXA / ADC #<label / STA TMP0 / TYA / ADC #>label / STA TMP0+1`. Same instruction count but eliminates 3 ZP memory accesses (~10 cycles saved per subscript). Frees TMP3 slot.

### Phase 2: LONG datatype gap fixes

Four concrete LONG gaps fixed:

1. **`_gen_subscript` struct field element_width** (`codegen_expr.py:8357`): Added `elif field_info.base_type == "LONG": element_width = 4`. Previously fell to `else → nested_struct.size or 2`.
2. **`gen_vars_block` ZP allocation** (`codegen_expr.py:6685`): Added `elif sym.type.base == "LONG": element_size = 4`. Previously allocated 1 byte per LONG element.
3. **`_gen_multidim_subscript` LONG load** (`codegen_expr.py`): Added `element_width == 4` branch for multi-dimensional LONG array subscript load (4 bytes via `(TMP0),Y` → MATH0).
4. **`_gen_multidim_subscript` LONG store**: Added `element_width == 4` branch for multi-dimensional LONG array subscript store (MATH0 → 4 bytes via `(TMP0),Y`).

### Phase 3: RPNNode `width == 2` audit

All `width == 2` comparisons in `gen_rpn_expr` are **correctly guarded** — every `== 2` check is preceded by a `> 2` guard that handles LONG first. The `is_16bit = (width >= 2)` pattern routes LONG through `is_32 = left_width > 2 or right_width > 2` before any 16-bit path. No code changes required.

**Test results:** 166 pass / 125 fail — all OK.

---

## Optimization: Constant-Base Array Subscript + Carry Tracking (2026-03-16)

### `_gen_subscript` constant-base optimization

For non-const, non-pointer array identifiers (the common case), the old code loaded the array's base address into `TMP0` (4 instructions: `LDA #<label; LDX #>label; STA TMP0; STX TMP0+1`), then evaluated the index expression, then added the scaled offset to `TMP0`. This had a latent bug: any `JSR` called during index evaluation (e.g., `MUL8_A`) would clobber `TMP0`, corrupting the base address. **Test 121 (`arr[a * b + 1]`) was returning 0 instead of 88 due to exactly this bug** — `MUL8_A` overwrites `TMP0` at its entry point.

The fix: skip the upfront `TMP0` load entirely. Instead, evaluate the index first (in the correct order), then use `ADC #<label; ADC #>label` immediate addressing in the ADD phase. Saves 4 instructions and eliminates the register-clobber hazard.

**Conditions**: `isinstance(base, Identifier)` and `not (sym.type.is_pointer and not sym.is_array)` — i.e., a static array symbol (not a pointer variable with a runtime-determined address).

### OPT-3: Carry-zero tracking after `ROL A` with A=#$00

In `_eliminate_redundant_imm_lda`, added `known_carry_zero: bool` tracking:

- After `ROL A` when `known_a == 0`: carry is provably 0 (old bit 7 of `#$00` = 0). Set `known_carry_zero = True`.
- When `CLC` and `known_carry_zero == True`: CLC is redundant — skip it.
- Reset on: labels, unconditional control flow, conditional branches, `SEC`/`CMP`/`CPX`/`CPY`, and any A-modifying instruction.

This fires for all power-of-2 element sizes (`_gen_index_multiply` emits `LDA #$00; [ASL TMP3; ROL A]×k`) — the `CLC` in the ADD phase is eliminated, saving 1 instruction per array subscript with power-of-2 element size.

**Bug fixed**: `tests/pass/121-expr-contexts/121-expr-contexts.ref` updated: `9C43: 00 → 58` (88 is the correct value of `arr[a*b+1]` = `arr[7]` after `arr[7] = 88`).

**Test results:** 166 pass / 125 fail — all OK.

---

## Bug Fix: OPT-7/OPT-8 Peephole Optimizer Correctness (2026-03-16)

Three correctness bugs fixed in peephole optimizations:

1. **OPT-8 indexed addressing** — `LDA (_MAIN_VRAM),Y` was tracked as `known_a_mem`. After `DEY`, a subsequent `LDA (_MAIN_VRAM),Y` was incorrectly eliminated (same operand string, but Y changed). Fix: don't track or eliminate indexed operands (ending in `,X` or `,Y`).

2. **OPT-8 loop iteration** — `known_a_mem` was not reset on conditional branches (`BNE`, `BEQ`, etc.), so state persisted into post-loop code, causing incorrect LDA elimination across loop iterations. Fix: reset `known_a_mem = None` on conditional branches (keep `known_a` since A register is unchanged by the branch itself).

3. **OPT-7 carry flag safety** — In LONG for-loops, the step-direction check uses `LDA addr; CMP #$00; BNE label` where `label:` has `BEQ ...; BCS ...`. OPT-7 eliminated `CMP #$00` (BNE only uses Z flag), but `CMP #$00` always sets C=1 and the `BCS` at the branch target relied on it. Fix: enhanced OPT-7 forward scan to follow conditional branch targets and check for carry-using instructions (`BCS`/`BCC`) there.

**Pylance fix**: Added `self._line_mapped: bool = False` to `CompileError.__init__` in `errors.py` so the attribute is recognized on all subclasses including `SemanticError`.

**Test results:** 166 pass / 125 fail — all OK.

---

## Bug Fix: Struct WORD/pointer field initialisation (2026-03-13)

Two related bugs fixed:

1. **`symbols.py` `StructFieldInfo.width` property** — compared `self.base_type` with lowercase literals (`"byte"`, `"word"`, `"long"`) but `sema.py` stores `base_type` in uppercase (`"BYTE"`, `"WORD"`, `"LONG"`). Result: `fi.width` always returned 0 for primitive-type fields. Fixed: normalise to uppercase via `base = self.base_type.upper()` before comparisons.

2. **`codegen_expr.py` struct `ListInit` codegen** — the `if is_struct_type` branch in `gen_init()` used `sym.type.base == "WORD"` (always False for struct types) to decide whether to store the high byte. This meant WORD and pointer fields in structs only had their low byte written during initialisation.

**Fix**: replaced the entire struct `ListInit` path with layout-aware codegen using new helper `_build_struct_init_layout(fields)`. For const initialisers emits `LDA #byte / STA dest+offset` per byte. For non-const uses `gen_expr + STA/STX` per field with correct widths. Handles byte, word, pointer, long, array sub-fields, nested structs. Removes spurious `LDX #$00` before byte-field stores.

**Test `177-struct-pointer-fields`** updated: `Target` struct now has `{ byte val1; word wval; byte val2 }`. `$9C45=01` (wval high byte) and `read_wval @$9C54=$2C $01` verify the fix.

**Test results:** 166 pass / 125 fail — all OK.

---

## Optimization: Transfer+Store → Direct Store (OPT-5) (2026-03-13)

`_replace_transfer_sta_with_direct_store()` added to `codegen_expr.py` as fourth peephole pass.

Forward: `TYA; STA addr(s)` → `STY addr(s)`, `TXA; STA addr(s)` → `STX addr(s)` — removes the transfer instruction (saves 1 byte + 2 cycles per group).

Reverse: `TAX; STX addr(s)` → `STA addr(s)`, `TAY; STY addr(s)` → `STA addr(s)` — removes the transfer, keeps STA (saves 1 byte + 2 cycles).

Safety conditions: (1) addressing mode compatible with STY/STX (no `,Y` for STY, no `,X` for STX, no indirect); (2) for forward direction, A must be dead after the STA block (next real instruction reloads A or is JMP). Reverse direction is always safe since TAX/TAY don't modify A.

Confirmed 1 site in test_stdio.zap (fopen CIO zero-init block: `TYA; STA _CIO_LEN; STA _CIO_LEN+1; STA _CIO_AUX2; STA _CIO_AUX3`).

**Test results:** 166 pass / 125 fail — all OK.

---

## Optimization: Register Transfer Instead of Immediate Reload (2026-03-13)

Third-pass peephole `_replace_imm_load_with_transfer()` added to `codegen_expr.py`.

When a register already holds a known immediate value and another register is about to be loaded with the same value, replaces the load with a register transfer instruction:

- `LDA #imm` → `TXA` (when X holds imm) or `TYA` (when Y holds imm)
- `LDX #imm` → `TAX` (when A holds imm)
- `LDY #imm` → `TAY` (when A holds imm)
- X↔Y: no direct transfer on 6502/65C02 (TXY/TYX are 65C816 only) — skipped

Saves 1 byte and 0 cycles per replacement (both `LDx #imm` and `Txy` are 2 cycles; transfer saves 1 byte).
Verified on `work/test_stdio.zap`: 6 replacements including `LDY #$00` → `TAY` and `LDA #$00` → `TYA`.

**Test results:** 166 pass / 125 fail — all OK.

---

## Documentation + Regression Test: Struct Pointer Fields (2026-03-13)

`DOC/ZAP_LANGUAGE_REFERENCE.md` line 2047 updated — pointer types (`byte^`, `word^`, `long^`, struct pointers) added to the list of valid struct field types. New "Pointer Fields" subsection added with code example covering field declaration, address assignment, write/read through pointer fields, and struct-pointer field access. Linked-list example intentionally omitted (no heap allocator).

Regression test `tests/pass/177-struct-pointer-fields` added — 4 checks:

- `byte^` field: write and read through pointer (bdata via h.bptr^)
- `word^` field: write and read through pointer (wdata via h.wptr^)
- `Target^` field: write and read a struct field through pointer (tdata.val1 via h.sptr^.val1)
- Pointer field values themselves verified in memory (h.bptr / h.wptr / h.sptr store correct addresses)

**Test results:** 166 pass / 125 fail — all OK.

**Note:** A pre-existing bug was observed during test design: struct WORD field initialization emits `LDA #lo; LDX #hi; STA addr` but omits `STX addr+1`, so only the low byte is stored. The test avoids word fields inside structs to stay clean. The bug needs a separate fix.

---

## Optimization: Pre-peephole store-reordering pass (2026-03-13)

New `_pre_optimize_reorder_stores()` method (runs before `peephole_optimize()`) detects:

```text
[Block A: LDA #imm + LDX/LDY #imm + STA/STX/STY/STZ stores]
[Block B: LDA mem_src + STA/STX/STY stores]
[Block C: LDA #same_imm + LDX/LDY #imm + STA/STX/STY/STZ stores]
```

and reorders to `[A][C][B]` so the subsequent peephole eliminates redundant `LDA #imm`.
Handles `LDX #same_imm` within blocks; safety checks: no PORT, no source/dest overlap; iterates to convergence.

**Effect on fopen() CIO call**: 4 instructions → 7 stores in one A-load.

**Test results:** 165 pass / 125 fail — all OK.

---

## Optimization: Peephole equate-line transparency for redundant LDA elimination (2026-03-13)

ca65 equate lines (e.g. `_FOPEN_I = __LVSLOT_16`) emitted between a `STA addr / STX addr+1` pair and a subsequent `LDA addr` were blocking the peephole redundant-load elimination. Added `_is_equate_line()` helper and made three scan paths treat equates as transparent (like blanks/comments): the STA/STX special-case scan, the general backward scan, and the forward clobber-check. The redundant `LDA _FOPEN_FD` in atari_stdio is now correctly eliminated.

**Test results:** 165 pass / 125 fail — all OK.

---

## Optimization: Phase 4 struct base memoization + O1 zero-word-store peephole (2026-03-13)

### Phase 4: Struct Base Address Memoization

When `arr[idx].field` appears 2+ times in a proc (across branches or JSR calls), the compiler now:

1. Pre-scans the proc body in `_predeclare_struct_base_memos()` (compiler_pipeline.py) and declares a proc-local `WORD` variable `__SBM_N` for each unique `(arr, idx)` pair.
2. On first compute: saves TMP0 to `__SBM_N` (4 extra instructions).
3. On subsequent uses (after branch/label/JSR): restores TMP0 from `__SBM_N` (4 instructions) instead of recomputing from scratch (~23 instructions).

Memo is invalidated only when `idx` is written (e.g. `i = 5`). Unlike Phase 3 (in-register cache), Phase 4 memo is in a proc-local variable that survives JSR calls.

**Net savings** for `cio()`: 2 recomputes eliminated → ~34 instructions saved.

### O1 Peephole Rule G: Redundant LDX elimination for same-immediate pair

Pattern: `LDA #imm / LDX #imm / STA addr / STX addr+1` → `LDA #imm / STA addr / STA addr+1`

When A and X hold the same immediate (most common case: #$00), LDX is redundant because STA can store both bytes. Saves 1 instruction per zero WORD store. Works on both 6502 and 65C02.

**Test results:** 165 pass / 125 fail — all OK.

---

## Feature: Struct array field access optimization + 255-byte struct limit (2026-03-13)

### Three-Phase Struct Field Access Optimization

**Phase 1:** `LDY #field_offset` + `(TMP0),Y` for struct array element field access, replacing the previous `ADC #offset; STA TMP0` approach (~7 instructions saved per access).

**Phase 2:** Direct `(ptr_asm),Y` for `ptr^.field` when the pointer is a confirmed zero-page identifier (`sym.in_zeropage = True`). Non-ZP pointers still route through TMP0.

**Phase 3:** `_struct_base_cache` tuple `(arr_asm, idx_asm)` — skips recomputation of the struct base address for consecutive `array[same_idx].field` accesses within the same expression sequence.

### Bugs Fixed

**Fix 1 — Phase 3 cache not invalidated on idx variable writes:** Cache stored `(arr_asm, idx_asm)` but `emit()` only checked for `STA TMP0`/control flow. Added `STA {_idx_asm}`, `STZ`, `INC`, `DEC` pattern checks to invalidate cache on any write to the indexed variable.

**Fix 2 — ca65 "Range error (Address size 2 does not match fragment size 1)"** for tests 037, 166: Phase 2 emitted `STA (_MAIN_PP),Y` where `_MAIN_PP` was a BSS slot equate (non-ZP). Root cause: slot placement in `gen_vars_block` checked `sym.type.is_struct` before `sym.type.is_pointer`, routing struct-pointers to BSS. Fixed by checking `is_pointer` first (pointer check precedes struct check in 4 locations: 2 in `gen_vars_block`, 2 in `compiler_pipeline.py`).

**Fix 3 — O1 peephole Y-register clobber:** Optimizer eliminated `LDA (__TMP0),Y` because it matched a prior `STA (__TMP0),Y` (same text), but Y had changed between them. Added `_uses_y_index` / `_clobbers_y` guards in the `can_remove` loop.

### 255-Byte Struct Size Limit

Added sema check in `sema.py` (~line 231): rejects any struct whose total size exceeds 255 bytes. Rationale: field offsets are loaded as 8-bit immediates (`LDY #offset`); offset 256 would overflow.

**New tests:**

- `tests/pass/174-struct-field-zp-access/` — Phase 1, 2, 3 with Point/Rect structs and struct pointer (5 checks)
- `tests/pass/175-struct-array-base-cache/` — Phase 3 cache invalidation in for loop (8 checks)
- `tests/fail/struct-too-large/` — struct with 256 bytes rejected with correct error location and message

**Test results:** 164 pass / 125 fail — all OK.

---

## Fix: `ptr += byte_var` high byte reads wrong memory (`ADC sym+1` for BYTE var) (2026-03-12)

**Bug:** `dst += m` where `dst: byte^` and `m: byte` generated:

```asm
LDA _DST+1
ADC _M+1    ← BUG: M is 1 byte wide, reads garbage
STA _DST+1
```

**Root cause:** Three direct-memory optimization paths in `gen_assign` / var-init handlers assumed both operands of a `var1 + var2` expression were 16-bit. They used raw `sym+1` or `_sym_operand(sym, low_byte=False)` for the high byte of BYTE variables.

- `_sym_operand(sym, low_byte=False)` returned `sym+1` unconditionally for non-const variables
- Lines 5688-5692 (init chained add): raw `x_asm+1` / `y_asm+1` without type check
- Lines 11249-11253 (assign chained add): same pattern
- Lines 11120-11127 (assign direct var+var): used `_sym_operand` (now fixed via fix #1)

**Fix:**

1. `codegen_expr.py:_sym_operand` — when `low_byte=False` and sym is BYTE (non-pointer, non-WORD): return `"#$00"` instead of `sym+1`. BYTE variables have a logical high byte of 0; `ADC #$00` / `LDA #$00` correctly propagates the carry.
2. Lines 5688-5692: replaced raw `x_asm+1` / `y_asm+1` with `self._sym_operand(x_sym/y_sym, low_byte=False)`.
3. Lines 11249-11253: same replacement.

**Test results:** 162 pass / 123 fail — all OK.

---

## Fix: `ptr[i]` element width used pointer size instead of pointed-to type size (2026-03-12)

**Bug:** `dst[3]` on `byte^ dst` computed offset `3*2=6` (WORD size) instead of `3*1=3` (BYTE size).

**Root cause:** `_calculate_element_width` returned 2 for any `is_pointer` symbol. This was correct for arrays of pointers (`byte^ arr[N]` — each stored element IS a pointer = 2 bytes), but wrong for pointer variables (`byte^ dst` — subscript strides through the pointed-to type: 1 for `byte^`, 2 for `word^`, 4 for `long^`, struct-size for struct pointers).

**Fix:** `codegen_expr.py:_calculate_element_width` — added `sym.is_array` check: if pointer and array → element = 2 (pointer slot); if pointer and not array → element = size of `sym.type.base`.

**Test results:** 162 pass / 123 fail — all OK.

---

## Fix: `ptr[i]` subscript through pointer parameter wrong for all types (2026-03-12)

**Extended fix** for all data types (BYTE, WORD, LONG, struct pointer parameters).

Added `_load_sym_base_addr(sym)` helper that replaces `_load_sym_addr` in all subscript code paths:

- `_gen_subscript` single-dim general path (already fixed; now uses the helper)
- `_gen_multidim_subscript` compile-time-constant index path
- `_gen_multidim_subscript` runtime index path

The helper emits `LDA sym / LDX sym+1` for pointer parameters (all types) and `LDA #<sym / LDX #>sym` for static arrays.

**Test results:** 162 pass / 123 fail — all OK.

---

## Fix: `ptr[i] = val` didn't write through pointer parameter (2026-03-12)

**Bug:** Subscript assignment through a pointer parameter (e.g. `dst[3] = 'Y'` where `dst: byte^`) wrote to the wrong address. The generated code loaded `LDA #<_DST / LDX #>_DST` (the static address *of* the pointer variable itself) instead of `LDA _DST / LDX _DST+1` (the runtime address *stored in* the pointer).

**Root cause:** `_gen_subscript` in `codegen_expr.py` (~line 7076) called `_load_sym_addr(sym.asm_name())` for all non-const non-ROM-array cases. This is correct for static arrays (whose address is a compile-time constant) but wrong for pointer-typed variables (whose value must be loaded from memory at runtime).

**Fix:** `codegen_expr.py` — in the `else` branch of `_gen_subscript`, check `sym.type.is_pointer and not sym.is_array`. If true, emit `LDA sym / LDX sym+1` (load pointer value); otherwise emit the static `#<sym / #>sym` address as before.

**Test results:** 162 pass / 123 fail — all OK.

---

## Fix: `return` on its own line consumed next statement as expression (2026-03-12)

**Bug:** `return` (with no expression) followed by code on the next line caused a confusing parse error.
The next line's identifier was consumed as the return expression, leaving the `+=`/`-=` operator stranded.
Example: `return` then `max -= m` on the next line → `error: Expected identifier or '(' in assignment target` at `-=`.

**Root cause:** `parse_stmt` RETURN handler (parser.py ~1615) checked only that the next token was not EOF/keyword, not whether it was on the same line. Any identifier on the following line was greedily consumed as the return expression.

**Fix:** `parser.py` — added `self.cur.line == start_line` guard: expression is only parsed when it appears on the **same line** as `return`.

**Test results:** 162 pass / 123 fail — all OK.

---

## Standard Library Documentation (2026-03-12)

Added comprehensive documentation for all ZAP! standard library files in `work/lib/`.

**New files:**

- `DOC/STDLIB.md` — full API reference: all modules, exports, function signatures, return values, hardware register tables, usage examples, and implementation status matrix
- `work/lib/README.md` — quick-reference index with module names, dependency graph, and summary API tables

**Updated source files (inline header comments added):**

- `work/lib/errno.zap` — module header with description and export list
- `work/lib/types.zap` — module header with description and export list
- `work/lib/string.zap` — module header with full export list and return-value convention note
- `work/lib/stdio.zap` — module header explaining platform-conditional design
- `work/lib/atari/atari_stdio.zap` — detailed module header listing all exported symbols with implementation status
- `work/lib/atari/atari_gtia.zap` — hardware file header explaining dual read/write register model
- `work/lib/atari/atari_pokey.zap` — hardware file header describing 4-channel audio model
- `work/lib/atari/PIA.zap` — hardware file header describing PORTA/PORTB roles

**Updated documentation files:**

- `DOC/README.md` — added "Standard Library" section with module table and link to STDLIB.md
- `DOC/ADVANCED_TOPICS.md` — added stdlib usage examples and reference to STDLIB.md in "Module System Deep Dive" section

No compiler source files changed. Test count unchanged: 162 pass / 123 fail.

---

## Precise identifier error positions (2026-03-12)

**Problem:** Errors about undefined variables pointed to the start of the enclosing *statement* instead of the exact identifier token.
Example: `a = b + undefined_var` reported col 5 (statement start) instead of col 13 (the identifier).

**Root cause:** `sema_expr.py` called `self.symtab.lookup(expr.name)` without `node=expr`, so `SymbolTable.lookup` raised `SemanticError` with `node=None` — `e.line=None, e.col=None`. Error handlers fell back to the statement's position.

**Fix:**

- `sema_expr.py:47` — pass `node=expr` to identifier lookup; removed dead `except KeyError` block
- `sema_expr.py:354` — pass `node=arg` in SIZEOF lookup; changed `except KeyError` → `except SemanticError`
- `symbols.py:ScopedSymbolTable.lookup` — pass `node` through to local table so errors from both local and global scope carry the node

**Updated 5 .err reference files** (column moved to exact identifier): 028, 034, 044, 045, 063.

**Test results:** 162 pass / 123 fail — all OK.

---

## Double-mapped line number fix (2026-03-12)

**Problem:** Error positions off by ~3 lines in multi-file projects (e.g. `string.zap:124:9` instead of `121:9`).

**Root cause:** Line numbers were being mapped from clean-source → original-file *twice*:

- `map_stmt_info()` (in `sema_shared.py`) correctly maps clean→original line, returns it in `(fname, orig_line, col)`
- Error handlers in `sema_proc.py` didn't set `_line_mapped = True` on the resulting error
- `compiler.py`'s except-block then re-applied `orig_map` (121 → 124)

**Files fixed:**

- `sema_proc.py` — 5 sites: `_validate_expr`, `_on_call_stmt`, `_on_return_stmt`, and 2 sites in `analyze_call()`: added `orig_map` guard (`if e.line is not None`) + `_line_mapped = True`
- `sema_shared.py` — `_raise_with_stmt_info()`: same guard + flag
- `sema_func.py` — 2 sites (`validate_expr` + return-stmt handler): guarded the already-present `orig_map` step with `if e_line is not None`
- `codegen_expr.py` — 2 sites (`_raise_error` + `tc_check`): added `e._line_mapped = True`

**Verified:** `string.zap:121:9: error: Undefined variable 'DST1'` ✓
**Test results:** 161 pass tests OK (1 pre-existing UnicodeEncodeError in test 152 — Windows charmap issue unrelated to changes), 123 fail tests OK.

---

## Fail test error message verification (2026-03-11)

- Created `.err` reference files for all 124 fail tests — each contains the portable `line:col: error: message` portion
- Modified `Makefile` fail-test section: captures compiler stderr, strips path prefix, compares against `.err` reference using prefix match
- Modified `make.bat` fail-test section: same logic using Python for reliable cross-platform comparison
- Summary now reports "verified message" vs "no .err reference" counts and "wrong error messages" count
- Special handling for test 131-include-missing: `.err` stores portable prefix (excludes machine-specific path in message body)
- Clean targets updated to remove `*.actual_err` temp files but preserve `.err` references

---

## Error reporting system repair (2026-03-11)

### Phase 1: Critical infrastructure fixes

- `compiler_pipeline.py:1536`: Fixed "missing main" detection — `ProcTable.lookup()` raises `SemanticError`, not `KeyError`; `except` now catches both. User-friendly message "Program must have a 'main()' procedure" now works.
- `codegen_expr.py`: Fixed 7 error sites using `getattr(self, 'current_expr', None)` (always None) — replaced with actual expression nodes from call context (`operand`, `struct_expr`).
- `errors.py:print_exception()`: No longer leaks Python exception class names (e.g. `SemanticError:`) in user-facing output. `CompileError` subclasses use `e.message`, non-compiler exceptions still show class name for debugging.
- `codegen_expr.py:_str_to_bytes()` and `_str_to_asm_directive()`: converted from `@staticmethod` to instance methods so they can use `_raise_error()` for proper location info.
- `codegen_expr.py:9880`: Changed bare `raise SemanticError(...)` to `self._raise_error(...)` for proper location.

### Phase 2: Preprocessor location info

- `preprocessor.py`: `.ifdef`/`.ifndef` stack now tracks opening line number; "Unclosed .ifdef/.ifndef" error reports the line of the opening directive.

### Phase 3: Message quality

- `sema_expr.py`, `sema_proc.py`: Fixed pluralization — "expects 1 parameter" (was "expects 1 parameters"), "1 was provided" (was "1 were provided").

### Phase 4: Stale .ref files updated

- 002-byte-type-error, 006-if-statement-error, 008-while-loop-error, 013-comparison-operators-error

### Phase 5: Populated 33 empty fail test directories

- 009, 012, 015, 017, 020, 021, 022, 025, 027, 029, 031, 033, 035, 036, 038, 039, 042, 043, 046, 048, 049, 051, 054, 056, 057, 058, 059, 060, 061, 062, 063, 064, 065

### Phase 6: Created 18 new fail tests for untested error paths

- missing-asm-end, static-global-error, static-const-error, static-no-init-error, port-const-error, port-no-addr-error, port-array-error, port-pointer-error, port-init-error, const-no-init-error, list-init-scalar-error, switch-no-case-error, repeat-no-until-error, continue-outside-loop, preproc-ifdef-unclosed, preproc-else-no-ifdef, preproc-endif-no-ifdef, sizeof-non-struct-error

**Test results:** 162 pass tests compile, 123 fail tests correctly rejected, 0 regressions.

---

## Generated label numbering fix (2026-03-10)

`__ZAP_NOCARRY_ARRFIELD_{id(expr)}` labels replaced with sequential `new_label()` counter.
All 7 NOCARRY_* sites in `codegen_expr.py` now emit short readable labels like `__ZAP_NOCARRY_ARRFIELD_134`.

---

## Liveness / slot-sharing and codegen fixes (2026-03-10)

### Bug 1: `KeyError` on undefined identifiers reported as `1:1`

- `SymbolTable.lookup()` now raises `SemanticError("Undefined variable '...'")` instead of leaking `KeyError`
- `ScopedSymbolTable.lookup()` catches `SemanticError` (not `KeyError`) from local table
- `constsubst.py`: wraps lookup in `try/except SemanticError`; unknown identifiers return expr unchanged
- Result: `test.zap:30:5: error: Undefined variable 'TEXT1'` instead of `test.zap:1:1: error: KeyError: 'TEXT1'`

### Bug 2: Wrong second byte argument in two-BYTE-param function calls

- `_emit_call_args` `reorder_regs` path for `"two_bytes"`: X was loaded first, then A was evaluated — but A evaluation (e.g. pointer field access) clobbers X
- Fix: evaluate A argument first, then load X (IntLiteral/simple Identifier never touches A)
- Example: `CIO(fd^.fd, 9, ...)` was passing command=garbage instead of 9

**Bug 3: Liveness analysis misses call-argument variables in `call_live_across`**

- `CallStmt`: updated `call_live_across` with `live` only, not argument variables (`uses`)
- `AssignStmt`: used `live | uses_lhs` but not `uses_rhs`
- Effect: variables used ONLY as call arguments (not live after) not marked as interfering with callee locals → slot aliasing
- Symptom: `CIO(i, ...)` — `i` aliased with `_CIO_AUX1` when `i` had no uses after the call (e.g. commenting out `putx(i)`)
- Fix: `CallStmt` → `live | uses`; `AssignStmt` → `live | uses_lhs | uses_rhs`

All 162 pass + 73 fail tests pass.

---

## OPT-3: Redundant LDA #imm elimination (wide window) (2026-03-10)

Second-pass peephole optimization: removes `LDA #imm` when A is already known to hold
that immediate value, across arbitrarily long sequences of A-safe instructions.

**Method**: `_eliminate_redundant_imm_lda(code)` in `codegen_expr.py`, called at end of
`peephole_optimize()` after the existing single-pass loop.

**Algorithm**:

- Tracks `known_a: int | None` — current known A immediate value
- `LDA #imm`: if `known_a == imm` → remove (redundant); else set `known_a = imm`
- A-safe instructions (STA/STX/STY/STZ/LDX/LDY/CMP/CPX/CPY/BIT/TAX/TAY/PHA/PHX/PHY/INX/
  INY/DEX/DEY/INC/DEC/flag ops): leave `known_a` unchanged
- Control-flow (JSR/JMP/RTS/RTI/branches) and labels: reset `known_a = None`
- All other instructions (TXA/TYA/PLA/ADC/SBC/AND/ORA/EOR/shifts/LDA mem): reset `known_a = None`

**Example eliminated pattern** (from CIO-style code):

```asm
LDA #$00           ; ← kept
LDX #$00
STA _CIO_ADR
STX _CIO_ADR+1
LDA #$00           ; ← eliminated
STA _CIO_LEN
STX _CIO_LEN+1
LDA #$00           ; ← eliminated
STA _CIO_AUX1
STA _CIO_AUX2
LDA #$00           ; ← eliminated
STA _CIO_AUX3
```

All 162 pass + 73 fail tests pass.

---

## String literal high-byte fix: unified \xHH handling (2026-03-10)

**Bugs fixed:**

1. `UnicodeEncodeError: 'ascii' codec` when string literal with `\x80`–`\xFF` was used as a
   function argument or in a short (≤3 char) variable initializer — reported as `file:1:1`
2. Divergent code paths: `const byte arr[] = "...\x9b"` worked; same string as function
   argument or variable init crashed
3. Raw non-ASCII source characters in string literals silently accepted

**Changes:**

- `codegen_expr.py`: two static helpers `_str_to_bytes()` and `_str_to_asm_directive()`;
  both `.encode('ascii')` calls replaced
- `codegen_expr.py:_gen_string_data()`: emits `.byte "ASCII", $9B, $00` readable mixed format
- `tokenizer.py`: raw chars > 0x7F in string literals → `TokenizerError` with correct line/col
- `DOC/ZAP_LANGUAGE_REFERENCE.md`: documented high-byte rule and assembly output format

**Tests:** `pass/173-string-highbyte` (7 checks); `fail/string-raw-nonascii`.
All 162 pass + 73 fail tests pass.

---

## OPT-1: Compile-time constant array index folding (2026-03-10)

When an array index is a compile-time constant expression (const identifier, enum member,
or arithmetic on consts), the compiler now evaluates the complete byte offset at compile
time and emits a direct `LDA #<offset; LDX #>offset` pair instead of a runtime multiply.

**Helper**: `_try_eval_const(expr)` — wraps `eval_const_expr` from `sema.py`, returns
`int | None`. Returns `None` for any runtime expression.

**Changed locations:**

- `_gen_subscript()` fast path: folded index replaces `isinstance(index, IntLiteral)` check
- `_gen_subscript()` general path: const-fold skips `gen_expr` + multiply block entirely
- `_gen_multidim_subscript()`: per-index fold; all-const → compile-time total offset
- `_gen_address_of()` `@array[index]` path: const-fold produces `LDA #<(label+off); LDX #>(label+off)`
- `_gen_multidim_subscript()` runtime loop bug fixed: replaced ad-hoc multi-case multiply with `_gen_index_multiply(stride_val)` call

**Tests:** `pass/171-const-fold-array-index` (8 checks: byte/word/struct arrays with const,
const-1, and const-expr indices). All 161 pass-tests pass.

---

## OPT-2: Shift-add for explicit multiply by small constant (2026-03-10)

Extended the RPN evaluator MUL power-of-2 optimization block to also handle non-power-of-2
constants with ≤3 set bits when the left operand is BYTE. Calls `_gen_index_multiply(n)`,
eliminating `JSR MUL8`.

Examples: `a * 3`, `a * 5`, `a * 6`, `a * 10`, `a * 12`, `3 * a` (commutative swap).

**Changed:** `codegen_expr.py` RPN evaluator ~line 886 — added `elif` branch after power-of-2
check. `200-ops-byte.ref` updated (ZP layout changed: TMP3/TMP4 now allocated for this test).

**Tests:** `pass/172-mul-small-const` (8 checks: ×3, ×5, ×6, ×10, ×12, commutative, ×4, ×8).
All 161 pass-tests + 72 fail-tests pass.

---

## Compile-time constant multiply optimization: shift-add decomposition (2026-03-10)

Added `_gen_index_multiply(n)` helper to `codegen_expr.py`. Replaces repeated-addition loops
for all compile-time element-size multiplications with optimal shift sequences:

- **n = 2^k**: `k × (ASL TMP3; ROL A)` — pure shifts, zero adds
- **n with ≤3 set bits** (e.g. 3, 5, 6, 10, 12, 24): shift-add decomposition — one `ASL TMP3; (BCC; INC TMP4+1)` pair per bit position + one `CLC/ADC TMP4/STA TMP4/(BCC; INC TMP4+1)` per term
- **n with >3 set bits**: fallback to repeated addition (rare for realistic struct sizes)

**Before** (e.g. struct size 16, `arr[i]`): 85 instructions (16 × 5-instruction add loop)
**After**: 14 instructions (4 shifts + bookkeeping)

**Changed locations:**

- `_gen_subscript()` — array index × element_width (replaces broken elem_width==2 path too)
- `_gen_add()` — pointer arithmetic offset scaling
- `_gen_sub()` — pointer arithmetic offset scaling (had same `ptr_elem_size==2` only bug)
- `@array[index]` — address-of subscript; now supports any element size (was error for >4)

**Tests:** `pass/164-struct-array-pow2-index` (S4/S8/S16), `pass/165-struct-array-mixed-index` (S3/S5/S6/S12). All 231 tests pass.

---

## Peephole: generalized dead LDX #0 + LDX/TXA→LDA rules (2026-03-10)

Replaced the narrow `LDA; LDX #0; STA` triple rule with two independent rules:

**1. Generalized dead LDX #0**: triggers whenever the current line IS `LDX #0` (regardless
of what precedes or follows). Forward liveness scan verifies X is overwritten before being
read; if so, the `LDX #0` is simply skipped. This covers `LDX #0; CMP`, `LDX #0; STA`,
and any other following instruction.

**2. `LDX <mem>; [non-X code]; TXA` → `[non-X code]; LDA <mem>`**: when X is loaded from a
memory address and the only subsequent use is `TXA` (copy X→A, before X is overwritten),
replace `TXA` with `LDA <mem>` and remove the `LDX`. Safe because `LDA` does not affect
carry. Both forward scans (scan1: LDX→TXA, scan2: after TXA to X overwrite) are required
to pass. Stops conservatively at JSR/JMP/RTS.

Fired on 7 of 8 occurrences in `work/test_stdio.s`; 8th cannot fire because the scan
hits `RTS` before finding an X overwrite (correct conservative behaviour).

**Tests**: all 229 tests pass. No regressions.

---

## Peephole: dead LDX #0 elimination after LDA/STA (2026-03-10)

Added a forward-liveness peephole rule to `codegen_expr.py` that removes a dead `LDX #0`
in the pattern `LDA <src>; LDX #0; STA <dst>`.

`LDX #0` appears when a BYTE value is zero-extended to WORD (`A=value, X=0`) but only the
low byte is then saved (`STA <dst>`), leaving X=0 unused.

**Liveness check**: scan forward from `i+3`, skipping blank/comment lines and labels,
stopping at JSR/JMP/RTS (unknown control flow).  If X is overwritten (`LDX`, `TAX`, `TSX`,
`PLX`) before being read (`STX`, `TXA`, `TXS`, `DEX`, `INX`, `CPX`, `PHX`, or any `,X`
operand), the `LDX #0` is dead and removed.

Works correctly for the struct-array-index multiplication pattern, where X stays dead
across 100+ lines of `CLC/LDA/ADC/STA/BCC/INC` + labels before X is overwritten.

**Tests**: all 229 tests pass. No regressions.

---

## Peephole: LDX #0 / TXA → LDA #$00 (2026-03-10)

Fixed and generalised an existing (broken) peephole rule in `codegen_expr.py`:

```text
Before:  LDX #$00 / CLC / ADC <mem> / STA <mem> / TXA
After:   CLC / ADC <mem> / STA <mem> / LDA #$00
```

`LDX #0` followed by `TXA` is just a slow way to put 0 into A.  Replace with `LDA #$00`
and drop the now-dead `LDX`.  The original rule had two bugs: the `in {…}` set
contained the same string three times (should have covered `#0`, `#00`, `#$00`), and
it hardcoded `TMP0` instead of matching any memory operand.  Also fixed: the rule was
in the section that cannot yet call `_parse_inst` (defined later in the loop body), so
the rewrite uses direct string splitting instead.

**Tests**: all 229 tests pass. No regressions.

---

## Peephole: indirect WORD load + store optimization (2026-03-10)

Added a 7→6 instruction peephole rule for loading a WORD via an indirect ZP pointer and storing it to a memory destination:

| Before | After |
| --- | --- |
| `LDY #1` | `LDY #1` |
| `LDA (ptr),Y` | `LDA (ptr),Y` |
| `TAX` | `STA dst+1` |
| `DEY` | `DEY` |
| `LDA (ptr),Y` | `LDA (ptr),Y` |
| `STA dst` | `STA dst` |
| `STX dst+1` | |

**Safety**: restricted to internal-temp pointers (`TMP*`, `__TMP*`) to avoid slot-aliased user-variable hazards.  Correctly skipped when the result feeds a `JSR` (X must hold the high byte).

**Tests**: all 229 tests pass. No regressions.

---

## Peephole: 16-bit register shuffle elimination (2026-03-10)

### What was done

Added three new peephole rules to `codegen_expr.py:peephole_optimize()` that eliminate the
`TAY / TAX / TYA` register shuffle emitted whenever a 16-bit arithmetic result is stored
directly to memory.  The shuffle was needed to pass the 16-bit result in `(A, X)` from the
generator back to the caller, but when the caller immediately stores with `STA / STX`, the
three transfer instructions are dead (STA/STX never modify the carry flag or accumulator).

| Pattern | Before | After | Saved |
| --- | --- | --- | --- |
| ADD → store | `ADC mem; TAY; LDA x; ADC mem+1; TAX; TYA; STA dst; STX dst+1` | `ADC mem; STA dst; LDA x; ADC dst+1; STA dst+1` | 3 instr |
| SUB → store | `LDA a; SBC b; TAY; LDA c; SBC d; TAX; TYA; STA dst; STX dst+1` | `LDA a; SBC b; STA dst; LDA c; SBC d; STA dst+1` | 3 instr |
| AND/ORA/EOR → store | `op mem; TAY; TXA; op mem+1; TAX; TYA; STA dst; STX dst+1` | `op mem; STA dst; TXA; op mem+1; STA dst+1` | 3 instr |

PORT-mapped destinations are excluded from the optimization.

**Tests**: all 229 tests pass. No regressions.

---

## Dead code removal sweep (2026-03-10)

### What was done

Scanned all 25 compiler `.py` files and removed 5 categories of dead code:

| | File | What | Lines |
| --- | --- | --- | --- |
| A | `identifier.py` | Entire file deleted — legacy `Identifier`/`Identifiers` classes, never imported anywhere | −147 |
| B | `label_cleanup.py` L114–116 | Unreachable `if label not in used` inner check — control only reaches that line when `label in used`; removed the dead branch and replaced comment | −5 |
| C | `compiler.py` L41 | `return ""` after unconditional `sys.exit(1)` | −1 |
| D | `compiler.py` L7 | Duplicate `import os` | −1 |
| E | `dce.py` L2 | Duplicate `Expr` in import list | −1 |

| F | `parser.py` L3–35 | 32 redundant `from ast_nodes import X` lines (all superseded by `from ast_nodes import *`) | −32 |

**Tests**: all 229 tests pass. No regressions.

---

## Refactor: parse_declarator() dead code removal (2026-03-10)

### What was done

Deleted ~160 lines of unreachable dead code from `parser.py:parse_declaration`.

**Root cause**: `parse_declaration` contained a complete second copy of its
implementation (pointer parsing, `_is_sqb`/`_expect_sqb` helpers,
`parse_declarator` closure, declarator loop, DECLMOD loop, and return statement)
starting immediately after the first `return Declaration(…)` at line 876.  The
second block was entirely unreachable and was an outdated snapshot from before
`#PORT`, `#RD`, `#WR` support was added to the first path:

| Feature | First path (active) | Second path (dead) |
| --- | --- | --- |
| `CONST`/`STATIC` modifiers | ✅ | ❌ missing |
| `#PORT`, `#RD`, `#WR` | ✅ | ❌ missing |
| `port_rd`/`port_wr` in Declaration | ✅ | ❌ missing |

**Fix**: deleted the entire dead block (−160 lines).  No logic change.

**Tests**: all 229 tests pass. No regressions.

---

## Refactor: sym_size() unification (2026-03-10)

### What was done

Extracted two identical `sym_size()` closures from `share_locals_liveness` and
`prioritize_locals_to_zp` into a single module-level `_sym_size(sym)` in
`compiler_pipeline.py`.  The second copy was also missing the `is_pointer` guard
(functionally equivalent since pointer `.type.width` == 2 either way, but the
unified version is explicit).  Removed both nested functions (−18 lines),
updated 3 call sites.

**Tests**: all 229 tests pass. No regressions.

---

## Refactor: simple_byte_operand() unification (2026-03-10)

### What was done

Extracted the duplicate `simple_byte_operand()` closure that existed in two
CodeGen methods into a single `CodeGen._simple_byte_operand(rhs, is_16bit)`
method in `codegen_expr.py`.

**Problem**: `_gen_relational` and `_emit_relational_branch_impl` each defined an
identical local closure to return a CMP-ready operand for a trivial byte RHS.
The two copies had a subtle divergence: `_gen_relational` used
`self._sym_operand(sym, low_byte=True)` (returns `#_SYMNAME` for const scalars),
while `_emit_relational_branch_impl` used `sym.asm_name()` (always memory — missing
the const-immediate optimization).

**Fix**:

- Added `CodeGen._simple_byte_operand(self, rhs, is_16bit)` after `_sym_operand`.
- Removed both local closures (−40 lines of duplicate code).
- Updated 3 call sites to `self._simple_byte_operand(…, is_16bit)`.
- Side-effect improvement: `_emit_relational_branch_impl` now emits immediate mode
  for const BYTE right-hand operands (previously always memory mode).

**Tests**: all 229 tests pass. No regressions.

---

## Refactor: cleanup_labels() unification (2026-03-10)

### What was done

- **Deleted** the weaker duplicate `cleanup_labels()` from `jump_threading.py`
  (21 lines removed).  It only tracked 5 branch mnemonics, had no `keep_always`
  runtime-label guard, and no data-label detection.  It was also dead code —
  never imported or called anywhere.
- **Rewrote** `jump_threading.py` with a module docstring explaining the pass,
  each transformation rule, and how to call it from the pipeline.
- **Rewrote** `label_cleanup.py` with a module docstring explaining the two-pass
  algorithm, what `keep_always` covers, and how to call it from the pipeline.
  Extended `keep_always` to include `LSHIFT32`, `RSHIFT32`, `COPY_BYTES`,
  `COPY_BYTES16` (already in the codegen but not guarded).
- **Wired both passes into the pipeline** (`compiler_pipeline.py`) after the
  optional peephole optimizer and before `_format_assembly`:

  ```python
  cg.code = jump_threading(cg.code)
  cg.code = cleanup_labels(cg.code)
  cg.code = _format_assembly(cg.code, …)
  ```

  Previously both modules were dead code (never called).  Now the pipeline
  matches the architecture documented in `DOC/ARCHITECTURE.md`.

**Tests**: all 229 tests (157 pass + 72 fail) pass. No regressions.

---

## Refactor: sema_proc / sema_func shared helpers (2026-03-10)

### What was done

Introduced `sema_shared.py` — a new module that centralises the semantic
analysis helpers duplicated between `ProcAnalyzer` (sema_proc.py) and
`FuncAnalyzer` (sema_func.py).

**Problem**: Both analyzer classes contained near-identical implementations of
~11 helpers and the large `validate_stmt_exprs` body validator, resulting in
~600 lines of duplicated logic. Bug fixes in one copy were at risk of not being
applied to the other.

**Solution**:

- New file `sema_shared.py` (~310 lines) with all shared module-level functions:
  - `map_debug_line` / `attach_source_text` — debug line mapping and error annotation
  - `map_stmt_info` — source-location lookup for a statement node
  - `is_considered_initialized` — pure predicate for "safe to read without assignment"
  - `get_base_ident` — extract root identifier from an LHS expression chain
  - `check_uninitialized` — walk an expression and raise on first uninit local read
  - `mark_initialized_from_lhs` — record assignment target as initialized
  - `check_port_write` — raise on write to a read-only port variable
  - `build_local_symtab` — create SymbolTable and register all parameters
  - `build_init_set` — build the initial "known-initialized" upper-case name set
  - `validate_body_exprs` — unified statement-list type-checker with init tracking
- `validate_body_exprs` accepts two optional callbacks for routine-specific logic:
  - `on_call_stmt(stmt, initialized)` — proc supplies argument uninit validation;
    func passes None
  - `on_return_stmt(stmt, initialized)` — proc supplies basic expression check;
    func passes None (top-level returns validated separately for full type checking)
- `_map_debug_line` and `_attach_source_text` in both Analyzer classes are now
  one-line delegations to `sema_shared`.
- All per-statement nested helper functions (`_map_stmt_info`, `_is_considered_initialized`,
  `_check_uninitialized`, `_mark_initialized_from_lhs`, `_get_base_ident`) removed
  from both analyzer methods.

**Files changed**:

- `sema_shared.py` — new, ~310 lines
- `sema_proc.py` — reduced from ~737 to ~210 lines (−527 lines)
- `sema_func.py` — reduced from ~565 to ~215 lines (−350 lines)
- Net: ~570 lines removed, ~310 added → **−260 lines overall**

**Tests**: all 229 tests (157 pass + 72 fail) pass. No regressions.

---

## Refactor: unified AST walker (2026-03-10)

### What was done

Introduced `ast_walker.py` — a new module that centralises all recursive AST
traversal logic for the compiler pipeline.

**Problem**: `compiler_pipeline.py` contained 11 near-identical functions
across 4 families, each re-implementing the same recursive dispatch over the
same AST node types (BinaryExpr, UnaryExpr, IfStmt, ForStmt, SwitchStmt, …).
Adding a new AST node type previously required updating all 11 functions.

**Solution**:

- New file `ast_walker.py` with three generic walkers:
  - `walk_expr(expr, *, on_identifier, on_call_expr)`
  - `walk_stmt(stmt, *, on_call_stmt, on_identifier, on_call_expr)`
  - `walk_initializer(init, *, on_identifier, on_call_expr)`
- Each walker accepts optional callbacks for semantically-interesting nodes
  (Identifier, CallExpr, CallStmt); structural recursion is handled once.
- The 11 functions in `compiler_pipeline.py` are now thin wrappers that define
  the relevant callbacks and delegate traversal to `ast_walker`.
- Added `_BUILTIN_CALLS` module-level constant (previously inlined as a literal
  set in three places: `{"LOW", "HIGH", "SIZEOF", "LOWW", "HIGHW"}`).
- Added `_make_global_callbacks()` helper to share the Identifier and CallExpr
  callback closures across the three Family-1 wrappers.

**Files changed**:

- `ast_walker.py` — new, ~170 lines (traversal logic + docstrings)
- `compiler_pipeline.py` — removed ~490 lines of duplicated traversal, added
  ~100 lines of thin wrappers and helpers; net ~−390 lines

**Tests**: all 229 tests (157 pass + 72 fail) pass. No regressions.

---

## Slot allocator: interference graph precision fixes (2026-03-10)

### What was done

Fixed two bugs in `compiler_pipeline.py:share_locals_liveness()` that caused excessive false interference edges in the graph coloring, leading to over-allocation of memory slots for local variables and parameters.

**Bug 1 — `sym_size()` checked `is_struct` before `is_pointer`** (line 1072):

- For pointer-to-struct types (e.g. `FILE^`), `sym_size()` was returning `struct_info.size` instead of `type.width` (pointer size)
- Fix: added `if sym.type.is_pointer: return sym.type.width` before the `is_struct` check

**Bug 2 — `call_live_across` incorrectly included call arguments** (line 776):

- In `_liveness_block()`, for `AssignStmt` with a call in the RHS (e.g. `rv = CIO(filename, 0, mode)`), the argument variables (`filename`, `mode`, etc.) were added to `call_live_across` via `uses_rhs`
- Arguments are consumed at the call point — they are NOT live inside the callee — so this created false interference between caller argument variables and all callee locals
- Fix: changed `update(live | uses_rhs | uses_lhs)` to `update(live | uses_lhs)` — argument variables dropped, LHS addressing variables retained

**Bug 3 — same issue in `_liveness_inits()`** (line 1035):

- Initializer argument variables were included in `call_live_across` via `uses`
- Fix: changed `update(live | uses)` to `update(live)`

### Impact on test_stdio.zap

| Metric | Before | After |
| -------- | -------- | ------- |
| User variable slots (count) | 26 | 17 |
| User variable slots (bytes, ZP) | 36 | 22 |
| User variable slots (bytes, BSS) | 6 | 4 |
| **Total user slot bytes** | **42** | **26** |
| Theoretical minimum | — | 20 bytes |

Notable improvements: FOPEN.FILENAME + FWRITE.BUFFER + MEMCPY.PTR1 + MEMSET.PTR collapsed into one 2-byte slot. Five byte-class variables now share slot 5, five more share slot 6.

**Tests**: all 229 tests (157 pass + 72 fail) still pass. No regressions.

---

## Math slot conditional allocation (2026-03-10)

### What was done

Extended the TMP-slot conditional-emission pattern to cover `MATH_STACK`, `MATH0`, and `MATH1`. Previously these three slots were **always** emitted in ZP regardless of whether the program used WORD/LONG arithmetic. Now they are only allocated when actually referenced in the generated code.

**Changes in `codegen_expr.py`**:

- `_detect_temp_usage()`: added `MATH_STACK`, `MATH0`, `MATH1` to the code scan set, and added flag-based prediction `if math_routines_needed: add MATH0+MATH1` (needed because math library routines are emitted by `gen_file_footer()` *after* the scan runs)
- `emit_memory_map()` (both `gen_vars_block` and `gen_vars` copies): added `if internal_name not in temps_in_use: continue` guard for MATH slots, mirroring the existing TMP guard
- Slot-sizing loop: extended single TMP condition to cover all system temps uniformly

**Changes in `compiler_pipeline.py`**:

- Fixed wrong sizes in `system_temps` list: `MATH_STACK` 8 → 32, `MATH1` 2 → 4 (the interference graph now uses the correct size classes)

### Impact on test_stdio.zap (BYTE-only program, no WORD/LONG arithmetic)

| Metric | Before | After |
| -------- | -------- | ------- |
| MATH_STACK (ZP) | 32 bytes | 0 (removed) |
| MATH0 (ZP) | 4 bytes | 0 (removed) |
| MATH1 (ZP) | 4 bytes | 0 (removed) |
| **Total MATH bytes saved** | **40 bytes** | — |
| Total ZP (proc/func + TMP + MATH) | ~74 bytes | 32 bytes |

Programs that use WORD/LONG arithmetic are unaffected — MATH slots are still emitted when needed.

**Side effect**: `200-ops-byte.ref` updated (ZP layout shifted 32 bytes due to MATH_STACK removal; program output at `0x9C40` unchanged).

**Tests**: all 229 tests (157 pass + 72 fail) pass. No regressions.

---

## GAP-22: NULL pointer checks — WORD/pointer comparison (2026-03-04)

### What was done

Fixed type checking in `sema_expr.py` to allow comparing a pointer with a WORD value (in addition to literal 0 already working).

**Root cause**: The comparison check (`_is_zero_literal`) only accepted `IntLiteral(0)`. Using `const word NULL = $0000` and then `if ptr == NULL` failed at sema because `NULL` is still an `Identifier` at sema time (constant substitution runs later in the pipeline).

**Fix** in `sema_expr.py` (BinaryExpr comparison section):

- Old rule: pointer vs non-pointer allowed only if non-pointer side is `IntLiteral` with value 0
- New rule: also allow if non-pointer side has base="WORD" (and is not a struct or pointer itself)

**Preserved behavior**: `x == "string"` (BYTE value vs string pointer) still fails with "Invalid pointer comparison" because `x` is BYTE, not WORD — the test `026-equality-error` is unaffected.

**Allowed patterns**:

- `ptr == NULL` — `const word NULL = $0000` compared to pointer ✓
- `ptr != NULL` — negated ✓
- `NULL == ptr` — reversed (WORD on left, pointer on right) ✓
- `ptr == word_var` — any WORD variable ✓
- `ptr == 0` — literal zero (existing, BYTE literal) ✓
- `ptr = NULL` — assignment already worked, no change needed ✓

**Test**: `tests/pass/165-null-ptr/` — 4 checks (non-null check, reversed null check, post-assignment null check, literal-zero null check), result=$0F, all 4 variants pass.

---

## GAP-20: LONG struct field read/write codegen (2026-03-03)

### What was done

Implemented full LONG (32-bit) struct field read/write support in `codegen_expr.py`.

**Load paths (L1-L6)** in `_gen_field_access`:

- L1: `ptr^.field` (is_deref=True) via 4-byte (TMP0),Y indirect load into MATH0
- L2: `ident.field` (Identifier base) via 4-byte direct load into MATH0
- L3: `arr[i].field` (SubscriptExpr base) via 4-byte (TMP0),Y indirect load into MATH0
- L4: nested `obj.f1.f2` (FieldAccess→Identifier) via 4-byte direct load
- L5: nested `arr[i].f1.f2` (FieldAccess→SubscriptExpr) via 4-byte indirect load
- L6: `myfunc().field` (CallExpr base) via 4-byte direct load from return buffer

**Store paths (S1-S7)** in `_gen_field_access` + `gen_assign`:

- S1: fast path in `gen_assign` — direct Identifier.field LONG store from MATH0 (returns early)
- S2: staging fix — skip TMP2 staging for LONG (MATH0 already has value)
- S3-S7: mirror of L1-L5 store directions (MATH0 → field via direct or indirect addressing)

**Additional bugs found and fixed**:

- **LONG store MATH0 overwrite**: In non-is_deref branch, SubscriptExpr and nested FieldAccess load sections were emitting LONG loads (clobbering MATH0) even during store operations. Fixed with `field_width == 4 and load_only` guard.
- **DerefExpr case missing**: `FieldAccess(is_deref=False, object=DerefExpr)` reached the error else-branch. Added `elif isinstance(expr.object, DerefExpr)` in both load and store sections.
- **LONG argument passing**: `_emit_call_args` used `STA asm; STX asm+1` for all non-1-byte args, truncating LONG to 2 bytes. Added `if width == 4:` case copying all 4 MATH0 bytes to parameter slot.

**Test**: `tests/pass/164-struct-long-field/` — 6 checks, all 4 variants (65C02, 65C02 -O1, 6502, 6502 -O1) pass with result=$06.

### What remains

- GAP-22, GAP-23, GAP-24, GAP-25 (see building_blocks.md).

---

## What was done

- Initialized tracking documents (`task.md` and `PROGRESS.md`).
- Reviewed project root directory and `README.md`.
- Read and summarized the overall compiler architecture (`compiler.py`, `compiler_pipeline.py`).
- Read and summarized type representation (`ast_nodes.py`, `sema_types.py`, `symbols.py`).
- Read and summarized operator processing (`sema_expr.py`).
- Read and summarized code generation (`codegen_expr.py`).
- Produced the final summary artifact.
- Found all usages of enums mapped to variables, fields, and return types in the codebase.
- Re-architected Enum `FieldAccess` handling: Enum members are now successfully mapped to expressions and evaluated identically to `CONST` declarations via `constsubst.py`.
- Verified Enums reliably support arithmetic, logical, and relational operators with correctly propagated optimizations and constant folding without entering the RPN virtual stack.
- Wrote full evaluation scripts under `generated_tests/test_enum_const.zap`.
- Ported comprehensive Enum operation tests into the official suite format at `tests/pass/134-enum-ops/134-enum-ops.zap`. This test strictly verifies every arithmetic, bitwise, relational, and logical operator across both `byte` and `word` base Enum types, asserting correct memory layout directly under the `65C02` and `6502` virtual simulator environments.
- Created `DOC/ARCHITECTURE.md` to summarize the compiler architecture out of the previous initial investigation.
- Updated `DOC/ZAP_LANGUAGE_REFERENCE.md` to explicitly list arithmetic, relational, bitwise and logical operations supported on Enum objects.
- Analyzed the codebase and generated a new fresh architecture summary artifact (`architecture_summary.md`).
- Investigated mathematical and logical expression evaluation across ALL combinations of datatypes (BYTE, WORD, LONG, pointers, arrays, enums) and operators (+, -, *, /, %, ~, !, @). Identified gaps such as pointer-distance subtractions acting invalid, and `VALUE - PTR` being permitted. Presented findings in the `expression_matrix.md` artifact table.
- Implemented C-style pointer math constraints in `sema_expr.py`.
  - Operations `PTR + INT` / `INT + PTR` and `PTR - INT` are permitted.
  - Operation `PTR - PTR` computes element-wise offset correctly.
  - Added valid boundary blocking for operations like `PTR + PTR`, multiplying pointers, etc.
- Intercepted allowed pointer arithmetic in code generation before passing expressions down to the RPN evaluation stack (`codegen_expr.py:ast_to_rpn`).
  - Successfully inject `MUL sizeof(T)` AST-to-RPN instructions for pointer incrementing natively.
  - Successfully inject `DIV sizeof(T)` AST-to-RPN instructions for calculating the difference element-count.
- Added comprehensive unit tests asserting all the above operations (and their relation checking variants / `for` loop constraints) at `tests/pass/136-pointer-math.zap`.
- Fixed a bug in `codegen_expr.py` where `for` loops conditionally lost pointer dimensionality and implicitly cleared the pointer MSB extending from an 8-bit native width.
- Fixed an issue in `sema_expr.py` where pointer relational type checking was overly permissive, unexpectedly passing failing generic integration tests (`013` and `026`).
- Documented all C-style strict pointer arithmetic constraints and allowed relational comparisons inside `DOC/ZAP_LANGUAGE_REFERENCE.md` and `DOC/ADVANCED_TOPICS.md`.
- Implemented fixes for 32-bit `LONG` truncation bugs across control flow expressions (`codegen_expr.py`).
  - **FOR Loops**: Dynamic bounds and steps natively allocate 4-byte temporary variables (instead of assuming 1-byte) when tracking 32-bit fields, maintaining data precision during high-range iterations.
  - **Truthiness Evaluation**: Branches (`IF`, `WHILE`, `REPEAT`) parsing a 32-bit condition expression safely bitwise-OR collapse (`ORA`) all four individual bytes into the central Accumulator before branching, supporting full-range truth checks without incorrectly evaluating high-byte truth values as 0.
  - **SWITCH / CASE Statements**: Dynamically sized temporary variable allocations. Native byte comparison generated statically across literal cases and dynamic variable cases up to 32-bits via multi-byte sequence checks instead of 16-bit truncations.
- Modified memory slot generation in `codegen_expr.py` to allow CA65 to successfully link `.res` shared aliased `LONG` memory overlaps.

## What remains

- None.

---

## Documentation update: LONG type coverage (2026-02-27)

Audited all user-facing documentation for correctness and completeness regarding the `long` (32-bit) type. Applied fixes across 5 files.

### Changes

**`DOC/grammar.ebnf`**:

- Added `"long"` to `base_type` production — was silently missing, making the grammar technically wrong.
- Updated header comment to record the change.
- Added a `LONG Type` section in the `NOTES` block documenting FOR bounds, SWITCH case, and truthiness rules.
- Updated the CONST note to include `long` in the list of supported types.

**`DOC/ZAP_LANGUAGE_REFERENCE.md`**:

- **SWITCH/CASE**: Corrected false claim "byte or word" → "byte, word, or long".
- **Zero/Non-Zero Evaluation**: Added sub-section explaining 32-bit truthiness: all 4 bytes are OR-ed; a value like `65536` correctly evaluates as True even though its low byte is 0. Added code examples for IF, WHILE, and REPEAT-UNTIL with `long` conditions.
- **FOR loop**: Added a `long` bounds example (start/end above word range) and a note that the compiler automatically allocates 4-byte temporaries for `long` bounds.
- **Comparison operators**: Added a leading sentence stating that all comparisons work on `byte`, `word`, and `long`.
- **Bitwise operators**: Added that operators work on all three integer types with result width matching the widest operand; added a `long` bitwise example.

**`DOC/GETTING_STARTED.md`**:

- Added `long` row to the Variable Types table with range and purpose.
- Added a `long` initialisation example to the code snippet.

**`DOC/README.md`**:

- Added a line to Language Support listing all three integer types: `byte`, `word`, `long`.

## Known issues

- None.

---

## Optimisation: direct 32-bit comparison without MATH0/MATH1 (2026-02-27)

### What was done

Added a **fast path** inside `_emit_relational_branch_impl` (`codegen_expr.py`) for 32-bit (LONG)
comparisons where both operands are simple scalar identifiers or the right operand is a compile-time
`IntLiteral`. Instead of spilling both operands through the MATH0/MATH1 zero-page registers first,
the four bytes are compared directly:

**Before** (`my_long < end_val`, LONG vs LONG):

```asm
; 8 LDA/STA to load end_val → MATH1
LDA _MAIN_END_VAL   → STA __MATH1  …  (×4 bytes)
; 8 LDA/STA to load my_long → MATH0
LDA _MAIN_MY_LONG   → STA __MATH0  …  (×4 bytes)
; 8 LDA/CMP comparing MATH0 vs MATH1
LDA __MATH0+3 → CMP __MATH1+3 → BNE decide  …
```

**After**:

```asm
LDA _MAIN_MY_LONG+3 / CMP _MAIN_END_VAL+3 / BNE decide
LDA _MAIN_MY_LONG+2 / CMP _MAIN_END_VAL+2 / BNE decide
LDA _MAIN_MY_LONG+1 / CMP _MAIN_END_VAL+1 / BNE decide
LDA _MAIN_MY_LONG   / CMP _MAIN_END_VAL
decide: BCC …
```

**Savings per comparison**: 14–16 instructions for LONG vs LONG; 8–12 for mixed widths.

**Cases covered by the new fast path**:

| Left operand | Right operand | Notes |
| --- | --- | --- |
| LONG identifier | LONG identifier | Most common (FOR loop bound check) |
| LONG identifier | WORD identifier | Right bytes 3,2 = `#$00` |
| LONG identifier | BYTE identifier | Right bytes 3,2,1 = `#$00` |
| LONG identifier | IntLiteral | Right bytes from compile-time constant |
| WORD identifier | LONG identifier | Left bytes 3,2 loaded as `#$00` |
| BYTE identifier | LONG identifier | Left bytes 3,2,1 loaded as `#$00` |

All six comparison operators (EQ, NE, LT, LE, GT, GE) are handled. The existing MATH0/MATH1
fallback path is retained unchanged for complex (non-trivial) expressions.

Also tightened the pyright guard for the MATH0/MATH1 fallback: replaced the `bool` flag
`right_is_simple_identifier` with a direct `isinstance(cond.right, Identifier)` check so pyright
can narrow the type (eliminated 2 latent errors introduced by the new isinstance checks above).

### What remains

- None.

### Verification

- `make tests`: 124/124 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.
- `pyright codegen_expr.py`: 0 errors, 0 warnings.

---

## Optimisation: eliminate dead JMP and proxy label in relational branches (2026-02-27)

### What was done

Simplified `_emit_relational_branch` (`codegen_expr.py:11808`). The old implementation created
a `REL_FALSE_PROXY` label and emitted three extra instructions per comparison:

```asm
; Old pattern (3 extra instructions, 1 always dead):
BCC lbl_true
JMP REL_FALSE_PROXY      ; to false
JMP lbl_true             ; ← DEAD — impl always ends with explicit JMP
REL_FALSE_PROXY:
JMP lbl_false
```

Root cause: `_emit_relational_branch_impl` always ends with an explicit `JMP lbl_false` (all six
operator paths return after emitting an unconditional JMP), so the fall-through `JMP lbl_true`
added by the wrapper was never reached. And since `lbl_false` is already accessed via `JMP` in the
impl (full 16-bit range), the proxy label forwarding was also redundant.

Fix: the wrapper now simply delegates:

```python
def _emit_relational_branch(self, …):
    self._emit_relational_branch_impl(cond, lbl_true=lbl_true, lbl_false=lbl_false)
```

**Result for the FOR loop bound check** (`my_long < end_val`):

```asm
; Before:
__ZAP_CMP32_DECIDE_11:
    BCC __ZAP_while_body_9
    JMP __ZAP_REL_FALSE_PROXY_10   ; indirect
    JMP __ZAP_while_body_9         ; dead
__ZAP_REL_FALSE_PROXY_10:
    JMP __ZAP_endwhile_8

; After:
__ZAP_CMP32_DECIDE_10:
    BCC __ZAP_while_body_9
    JMP __ZAP_endwhile_8
```

3 instructions eliminated per relational branch. Applies to all comparison operators in all
control-flow contexts (IF, WHILE, REPEAT-UNTIL, FOR).

### What remains

- None.

### Verification

- `make tests`: 124/124 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.
- `pyright codegen_expr.py`: 0 errors, 0 warnings.

---

## Optimisation: SWITCH direct compare without temp copy (2026-02-27)

### What was done

In the SWITCH statement codegen (`codegen_expr.py:11185`), when the switch expression is a simple
scalar identifier (not array, not port, not volatile, no fixed address), the value is now compared
directly from the source variable — no temporary copy needed.

**Before** (`switch switch_val` where `switch_val` is a LONG):

```asm
; 8 LDA/STA to copy switch_val → temp
LDA _MAIN_SWITCH_VAL   → STA _MAIN___ZAP_SWITCH_VAL_16   (×4 bytes)
; comparisons read from the temp
LDA _MAIN___ZAP_SWITCH_VAL_16+3 / CMP #$00 / BNE next
LDA _MAIN___ZAP_SWITCH_VAL_16+2 / CMP #$01 / BNE next …
```

**After**:

```asm
; no copy — read directly from the switch variable
LDA _MAIN_SWITCH_VAL+3 / CMP #$00 / BNE next
LDA _MAIN_SWITCH_VAL+2 / CMP #$01 / BNE next …
```

Savings: 8 LDA/STA instructions for LONG switch expressions (4 for WORD, 2 for BYTE), plus the
elimination of the temp variable's BSS allocation.

Applies to:

- All three data types (BYTE, WORD, LONG)
- Both literal case values (`case 65536:`) and variable case values (`case some_const:`)

The fallback path (temp copy via `_declare_temp` + `gen_assign`) is retained for complex
switch expressions that cannot be read directly.

### What remains

- None.

### Verification

- `make tests`: 124/124 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.
- `pyright codegen_expr.py`: 0 errors, 0 warnings.

---

## Fix: LONG type bugs in control-flow (2026-02-27)

Root cause investigation and repair of two bugs affecting the LONG (32-bit) type.

### What was done

**Bug 1 — `codegen_expr.py:5168`**: Removed the `val & 0xFFFF` mask that was applied before emitting 4-byte LONG initialisers. The mask silently zeroed bytes 2–3 for any constant > 65535. The downstream byte-by-byte emit already masks correctly per-byte; the 16-bit mask was simply wrong for LONG. One line deleted.

**Bug 2 — `compiler_pipeline.py:_predeclare_for_loop_temps`**:

- Changed `declare_temp(... is_word: bool)` signature to `declare_temp(... type_base: str)` so it can create LONG-typed symbols.
- Updated `end_is_word` / `step_is_word` callers to compute `max(var_width, expr_width)` and select `"LONG"` / `"WORD"` / `"BYTE"` accordingly — mirroring the logic already present in `codegen_expr.py`'s `_gen_for_const_step` and `_gen_for_general`.
- Added `RepeatUntilStmt` recursion to `scan_stmts` so FOR loops nested inside REPEAT-UNTIL bodies are also predeclared correctly.

**Test 138**: Created missing `.ref` and `.json` files. All 4 variants (65C02, 65C02+O1, 6502, 6502+O1) now produce `result = 4` as expected. Regression tests 133-long, 134-enum-ops, 136-pointer-math all still pass.

---

## Pylance/Pyright error fixes (2026-02-27)

Fixed all 36 pyright errors in `codegen_expr.py` and 1 in `ast_nodes.py`. No test regressions.

### Changes made

**`codegen_expr.py`**:

- `RPNNode.__init__` value parameter widened from `BinOp | UnOp | str | int | None` to `BinOp | UnOp | str | int | Expr | None` — `SubscriptExpr`, `FieldAccess`, `DerefExpr`, `CallExpr`, and generic `Expr` nodes are all stored there.
- Removed `BinOp` type annotation from `op` parameter of nested function `get_math_routine_for_op` (pyright could not resolve it in nested-function scope).
- Added `stx_operand: str = ""` initialiser before the STX-search loop to prevent "possibly unbound" pyright report when `stx_found` is `False`.
- Deleted dead stub `gen_vars_block` (3038-3045) — was overridden by the full implementation at line 4388.
- Deleted dead stub `gen_vars` (4250-4254) — was overridden by the implementation at line 4736.
- Added missing variable definitions to dead `gen_vars` method (4736+): `temp_sizes`, `shared_slots_zp`, `shared_slots_bss`, `pointer_scalars`, `pointer_arrays`, `byte_vars`.

**`ast_nodes.py`**:

- Added `NEG = "-"` to `UnOp` enum — `codegen_expr.py` referenced `UnOp.NEG` in two code-generation paths for unary negation; without the enum member pyright reported `reportAttributeAccessIssue`.

### Result

`pyright codegen_expr.py` reports **0 errors, 0 warnings**. All 124 pass tests and 60 fail tests still pass.

---

## Codebase Architecture Review (2026-02-27)

Read the entire codebase, all documentation, and test suite to produce the architectural summary below. No changes were made to any source files.

### Summary of findings

- Full compiler pipeline reviewed: tokenizer → parser → sema → codegen → peephole
- Type system reviewed across all phases (AST TypeNode → SemType → ExprType)
- Operator processing and code generation strategy documented
- Test suite: 125 passing tests, 60 negative tests, 4 compilation variants each

---

## Optimisation: Eliminate redundant LDA in LONG constant assignment — gen_assign + gen_init (2026-02-27)

### What was done

Applied `last_a` tracking to avoid emitting duplicate `LDA #$XX` instructions when multiple
consecutive bytes of a LONG constant share the same value.

**gen_assign** (`codegen_expr.py` LONG branch of IntLiteral assign):
Replaced 4 independent `if zero → STZ / else → LDA + STA` blocks with a `for _bi in range(4)`
loop that tracks `last_a: int | None`. If `A` already holds the required byte value, the `LDA`
is omitted.

**gen_init** (`codegen_expr.py:5167` — declaration initialisation path):
Applied the identical loop pattern to the LONG initialiser block in `gen_init()`, which previously
used the same independent-block approach.

**Before** (`long my_long = 65536`, 6502 target — bytes 0x00, 0x00, 0x01, 0x00):

```asm
LDA #$00 / STA _MAIN_MY_LONG       ; byte 0
LDA #$00 / STA _MAIN_MY_LONG+1    ; byte 1 — redundant LDA
LDA #$01 / STA _MAIN_MY_LONG+2    ; byte 2
LDA #$00 / STA _MAIN_MY_LONG+3    ; byte 3 — redundant LDA
```

**After**:

```asm
LDA #$00
STA _MAIN_MY_LONG
STA _MAIN_MY_LONG+1               ; A still $00 — no reload
LDA #$01
STA _MAIN_MY_LONG+2
LDA #$00
STA _MAIN_MY_LONG+3
```

Savings depend on byte pattern; up to 3 `LDA` instructions saved per LONG constant (when all 4
bytes are equal, e.g. `long x = 0` on 6502 saves 3 loads).

On 65C02 zero bytes still use `STZ` (which does not modify A, so `last_a` is reset to `None`).

### Verification

- `make tests`: 124/124 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.
- `pyright codegen_expr.py`: 0 errors, 0 warnings.

---

## Optimisation: Group STAs by value for multibyte constant stores (2026-02-27)

### What was done

Replaced the sequential `last_a` tracking loop with a **grouping-by-value** approach in all three
multibyte constant-store sites. Instead of emitting bytes in offset order 0→1→2→3 (which only
saves a reload when identical values are *consecutive*), bytes are now grouped by value in
first-occurrence order. Each unique byte value gets one `LDA`, followed immediately by all `STA`s
that need that value.

**Sites changed:**

| Site | Location |
| --- | --- |
| `gen_init` LONG | `codegen_expr.py:5167` |
| `gen_assign` LONG | `codegen_expr.py:~9532` |
| `_emit_store_word_const` WORD | `codegen_expr.py:1680` |

**Algorithm:** build `dict[int, list[int]]` (Python insertion-ordered) mapping each unique byte
value to the list of byte offsets that hold it. Then for each group: on 65C02 emit `STZ` for
the zero group (if any), otherwise emit `LDA #$XX` + one `STA` per offset in the group.

**Before** (`long end_val = 65540` = `$00010004`, 6502):

```asm
LDA #$04 / STA +0
LDA #$00 / STA +1
LDA #$01 / STA +2
LDA #$00 / STA +3   ← redundant LDA ($00 already loaded for +1)
```

**After** (6502):

```asm
LDA #$04 / STA +0
LDA #$00 / STA +1 / STA +3   ← both $00 bytes grouped
LDA #$01 / STA +2
```

**After** (65C02):

```asm
LDA #$04 / STA +0
STZ +1 / STZ +3               ← zero group uses STZ (no LDA)
LDA #$01 / STA +2
```

Savings (6502): one `LDA` per byte value that appears more than once.
Worst case (all 4 bytes unique): no change. Best case (all equal, e.g. `long x = 0`): 3 `LDA`s
eliminated (1 LDA + 4 STA instead of 4 LDA + 4 STA). Total `LDA` count is now always exactly
equal to the number of unique byte values — strictly optimal.

This supersedes the previous `last_a` approach which only saved consecutive repeats.

### Verification

- `make tests`: 124/124 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.
- `pyright codegen_expr.py`: 0 errors, 0 warnings.

---

## Refactor: Unify `__ARRCPY` into `__COPY_BYTES` (2026-02-27)

### What was done

Eliminated the duplicate `__ARRCPY` runtime routine and all supporting infrastructure,
routing its two former callers to the existing `__COPY_BYTES` routine instead.

**Root cause:** Both routines performed identical forward byte copies (TMP0 → TMP2),
differing only in how the count was passed: `__ARRCPY` took count in A (saved to TMP3),
while `__COPY_BYTES` took count in X (count-down, no TMP3). With 8 call sites vs 2,
adopting the `__COPY_BYTES` calling convention for all callers is the minimal change.

**Changes in `codegen_expr.py`:**

| What | Where |
| --- | --- |
| Removed `arrcpy_needed` flag | `__init__` (line ~56) |
| Removed `"ARRCPY"` from runtime name-map | `_build_internal_name_map()` (line ~1516) |
| Removed `_gen_arrcpy_routine()` call | `gen_file_footer()` (line ~3107) |
| Deleted `_gen_arrcpy_routine()` | lines 3138–3178 (~40 lines deleted) |
| Converted `_gen_string_copy()` A1 | flag: `arrcpy_needed` → `copy_bytes_needed`; `LDA #count` → `LDX #count`; `JSR ARRCPY` → `JSR COPY_BYTES` |
| Converted `gen_local_var_init()` A2 | same three changes |
| Simplified `_detect_temp_usage()` | removed `or self.arrcpy_needed` |

**`DOC/ADVANCED_TOPICS.md`:** Removed `__ARRCPY` entry; updated `__COPY_BYTES` description
to include the calling convention (`TMP0=src, TMP2=dst, X=count`).

**Net effect:** ~50 lines removed from codegen_expr.py. The two formerly-ARRCPY callers now
emit `LDX #count / JSR __COPY_BYTES` instead of `LDA #count / JSR __ARRCPY`. Binary output
is functionally identical (same bytes copied); one opcode byte differs per call site
(`A2` LDX vs `A9` LDA) but is irrelevant to program semantics.

### Verification

- `pyright codegen_expr.py`: 0 errors, 0 warnings.
- `make tests`: 125/125 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.

---

## Cleanup: Remove `.segment` directive remnants (2026-02-27)

### What was done

The `.segment` directive was already removed from the ZAP language (only valid inside `asm...end`
blocks). However, dead code and documentation references remained.

**`ast_nodes.py`**: Removed `SegmentDirective` dataclass entirely.

**`parser.py`**:

- Removed `SegmentDirective` from `from ast_nodes import …`
- Removed `SegmentDirective |` from `parse_stmt()` return type annotation

**`compiler_pipeline.py`**:

- Merged duplicate `from ast_nodes import …` lines (removed redundant line 1)
- Removed `SegmentDirective` from the import
- Removed dead `isinstance(p, SegmentDirective)` handler in the main code-gen loop

**`codegen_expr.py`**:

- Removed `SegmentDirective` from the local import inside `gen_stmt()`
- Removed dead `isinstance(stmt, SegmentDirective)` handler

**`module_system.py`**: Updated stale comment to remove `SegmentDirective` mention.

**`DOC/grammar.ebnf`**:

- Removed `| segment_directive` from `top_level` production
- Removed `| segment_directive` from `statement` production
- Removed `segment_directive ::= ".segment" STRING ;` rule definition
- Updated notes to reflect that `.segment` is only valid inside `asm...end` blocks

**`generated_tests/debug_parse_prog_inst.py`**: Removed dead `.SEGMENT` parsing branches
that would have crashed (class no longer exists).

### Verification

- `pyright` (all modified files): 0 errors, 0 warnings.
- `make tests`: 125/125 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.

---

## Feature: Compound assignment operators (2026-02-27)

### What was done

Added 10 compound assignment operators as pure **parse-time syntax sugar**. `lhs op= rhs`
desugars to `lhs = lhs op rhs` inside `parse_assign()` before semantic analysis, so all
existing type-checking and optimisations apply automatically.

**Operators:** `+=  -=  *=  /=  %=  &=  |=  ^=  <<=  >>=`

**Files changed:**

| File | Change |
| --- | --- |
| `token_types.py` | Added `TOK_COMPOUNDASSIGN = "COMPOUNDASSIGN"` |
| `tokenizer.py` | Added `COMPOUND_ASSIGN_TWO` / `COMPOUND_ASSIGN_THREE` dicts; recognition inserted before the two-char ops check (three-char `<<=`/`>>=` checked first) |
| `parser.py` | `parse_assign()` desugars `TOK_COMPOUNDASSIGN` → `AssignStmt(lhs, BinaryExpr(lhs, op, rhs))` |
| `DOC/grammar.ebnf` | Added `compound_op` production; updated `assignment` rule |
| `DOC/ZAP_LANGUAGE_REFERENCE.md` | Added "Compound Assignment Operators" section |
| `tests/pass/140-compound-assign/` | New 20-check test covering all 10 operators on BYTE/WORD/LONG scalars, array subscript, and pointer lvalue |

**Bug fixed during test development:**

`codegen_expr.py` O1 peephole optimizer at line ~2282: the redundant-LDX elimination pass
checked for arithmetic ops clobbering `A` only (`if load_op == "LDA"`), but neglected the
case where a memory-modifying instruction like `ROL __TMP0+1` modified the tracked memory
address between a `STX __TMP0+1` and a subsequent `LDX __TMP0+1`. Added a call to the
existing `_modifies_memory_operand()` helper to invalidate the elimination in that case.
This manifested as `w <<= 1` (16-bit left shift) storing the wrong high byte under `-O1`.

### Verification

- `pyright token_types.py tokenizer.py parser.py codegen_expr.py`: 0 errors, 0 warnings.
- `make tests`: 126/126 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.

---

## Optimisation: In-place shift codegen for BYTE/WORD/LONG (2026-02-28)

### What was done

Added a new handler in `gen_assign()` (`codegen_expr.py` ~line 9721) that detects
`var = var << N` / `var = var >> N` (constant-count compound shifts on a simple identifier
lvalue) and emits read-modify-write memory instructions directly, avoiding the previous
copy-through-TMP0/MATH0 path.

Also fixed the existing `BinOp.MUL`/`BinOp.DIV` power-of-2 WORD handler to use the same
direct-memory approach (previously went through `_gen_lshift(True, "A", N)` → TMP0).

**BYTE N=1:**

```asm
; before:  LDA _B; ASL; STA _B  (3 instructions)
; after:   ASL _B                (1 instruction)
```

BYTE N>1: unchanged (accumulator path `LDA; N×ASL; STA` is still optimal because A holds
the result and enables O1 comparison-LDA elimination).

**WORD `<<= N` / `>>= N`:**

```asm
; before:  LDA; LDX; STA TMP0; STX TMP0+1; N×(ASL TMP0; ROL TMP0+1); LDA; LDX; STA; STX  (12+ instr)
; after:   N × (ASL addr; ROL addr+1)   e.g. 2 instructions for N=1
```

**LONG `<<= N` / `>>= N`, N ≤ 4:**

```asm
; before:  MATH1 setup (5 instr) + MATH0 load (8) + JSR + writeback (8) = 23 instructions
; after:   N × (ASL addr; ROL addr+1; ROL addr+2; ROL addr+3) = 4 instructions for N=1
```

**LONG `<<= N` / `>>= N`, N ≥ 5:** MATH0 load + JSR + writeback = 17 instructions
(saves the 5-instruction MATH1 setup that the old path required).

**MUL/DIV WORD fix** (`w *= 2`, `w /= 2`): same improvement as WORD shift.

### Instruction count reductions

| Operation | Before (default) | After |
| --- | --- | --- |
| `b <<= 1` | 3 | 1 |
| `b >>= 1` | 3 | 1 |
| `w <<= 1` | 14 | 2 |
| `w >>= 1` | 14 | 2 |
| `w *= 2` | 14 | 2 |
| `l <<= 1` | 23 | 4 |
| `l >>= 1` | 23 | 4 |
| `l <<= 5` | 23 | 17 |

### Verification

- `pyright codegen_expr.py`: 0 errors, 0 warnings.
- `make tests`: 126/126 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.

---

## Optimisation: In-place bitwise AND/OR/XOR codegen (2026-02-28)

### What was done

Added a handler in `gen_assign()` for `BinOp.BAND`, `BinOp.BOR`, `BinOp.BXOR` (directly
after the LSHIFT/RSHIFT handler). Covers `var &= expr`, `var |= expr`, `var ^= expr` where
the lvalue is a simple identifier.

**Why this matters:** The old generic RPN path generated ~15 instructions for `w &= $00FF`
(load MATH0, load MATH1, apply BAND16, spill MATH0, store to var). The new handler emits
`LDA addr; AND/ORA/EOR #byte; STA addr` per byte — at most 3 instructions per byte.

**Smart constant handling:**

- Identity bytes are silently skipped: `AND #$FF`, `OR #$00`, `EOR #$00` leave the byte
  unchanged — no instructions emitted for that byte at all.
- AND #$00 clears the byte → emits `STZ addr` (65C02) or `LDA #$00; STA addr` (6502).

**Variable RHS** (`w &= other_word`): handled when RHS is a simple identifier (non-array,
non-port) — emits `LDA lhs_byte; AND/ORA/EOR rhs_byte; STA lhs_byte` per byte.

**Scope:** BYTE, WORD, and LONG for both constant and identifier RHS. Commutative property
is exploited: both `var op= expr` and `var = expr op var` forms are handled.

### Before vs after (`w &= $00FF` on 65C02)

**Before:** 15 instructions (`LDA _W; LDX _W+1; AND #$FF; TAY; TXA; AND #$00; TAX; TYA;
STA MATH0; STX MATH0+1; LDA MATH0; LDX MATH0+1; STA _W; STX _W+1; …`)

**After:**

```asm
STZ _MAIN_W+1   ; AND #$FF (identity) skipped; AND #$00 → STZ
```

1 instruction total.

**Other examples:**

| Expression | Before | After |
| --- | --- | --- |
| `w &= $00FF` (65C02) | 15 instr | 1 instr |
| `w \|= $0300` | 15 instr | 3 instr |
| `w ^= $FFFF` | 15 instr | 6 instr |
| `l &= $FFFFFF00` (65C02) | ~23 instr | 4 instr |

### Verification

- `pyright codegen_expr.py`: 0 errors, 0 warnings.
- `make tests`: 126/126 pass-tests pass, 60/60 fail-tests correctly rejected — 0 regressions.

---

## 2026-04-02: Regression test fixes

### Changes

- **test 205-peek-poke**: Added missing `.ref` reference file — test was producing correct simulation output but had no reference to compare against.
- **test 111-error-directive**: Fixed expected error location from `3:1` to `1:1` — the `.error` directive is on line 1; the stale `3:1` came from when error directives were processed during codegen rather than in module_system.py.

### Verification

- `make tests`: 173/173 pass-tests pass, 132/132 fail-tests correctly rejected — 0 regressions.
