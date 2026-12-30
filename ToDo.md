# ToDO

- [x] check if HIGH(BYTE) or HIGHW(BYTE) or HIGHW(WORD) allways results in 0 - issue a warning — DONE 2026-12-12: HIGH of a BYTE expression gives a warning; HIGHW/LOWW of anything but a LONG is an error

## Loops: next steps, in this order (user, 2026-12-13)

- [x] 1. WHILE loops test at the beginning and return by JMP (3 cycles per pass); the test belongs to the bottom like in FOR loops (`JMP test / body: … / test: … / Bcc body`) — DONE 2026-12-13, with -O1 also without the JMP when the result of the first test is known (`LoopPass._known_tests`)
- [x] 2. **Faster loops over WORD arrays** (estimate: 41 → 29 cycles per pass for `wa[i] = 0`) — DONE 2026-12-13: 22 cycles; offsets for elements of 2, 4, 8 … bytes, byte-wise arithmetic, loops that count down. Before: `p += 2` costs 13 cycles per pass; with the byte offset `2 * i` in Y (`STA (p),Y / INY / STA (p),Y / INY / BNE`) it would be 2 to 5. Needs a counter of bytes instead of elements; the same for arrays of LONG (`4 * i`)
- [x] (DONE 2026-12-13, tests pass/350-352, `indexcombo.py`, `loopfuzz.py`) 3. The optimisations of the WORD loops for LONG: counters, ends and indices of type LONG (arrays of LONG are done with step 2)
  - **Found first: a LONG index gives a wrong address** (`big[l]`, `small[l]`, `p[l]`, `(p + l)^`, `@a[l]`, fields and dimensions): the value is in `MATH0`, the address is computed from A / X. The language reference allows every integer type as an index
  - then: LONG counters in hidden pointers and offsets, the test `i != end` byte by byte from the lowest one, counting down, only those bytes that can change
  - WORD counter with a LONG end
- [x] (DONE 2026-12-13: `_emit_add_const()`) `p += 3` (constants 1 to 3, also `-=`) when the step is longer than 255 bytes (`struct` of 102 bytes) → `ADC #$132`, "Range error" in ca65
- [x] (DONE 2026-12-13: `_gen_step_assign()`) `w += 2`, `w += 3` (WORD, also `-=`) generate `INC / BNE / INC` two or three times (up to 24 cycles, 24 bytes); `LDA / CLC / ADC #3 / STA / BCC / INC` needs 13 and 14: `_emit_step()` can do it
- [x] (DONE 2026-12-13: `_plan_small()`, test pass/353) Small arrays (<= 256 bytes) of WORD / LONG with a BYTE index compute `i * 2` in every pass (`LDA i / ASL A / TAY`, 7 cycles); an offset in Y would be 4, but only with -O1 (without it the step in memory costs 10)
  - (done) `-O1`: the offset in memory does not stay in Y when its step begins with `TYA` (`LDY o … TYA / CLC / ADC #2 / STA o`): `_add_in_register()` knows only `LDA o`. The same for WORD counters with a constant page (27 cycles per pass for `wa[i] = 0`, possible are 19)
  - (done) `arr[i + 1]` with a BYTE counter of a FOR loop with known bounds is computed (`LDA i / CLC / ADC #1 / TAY`), `arr + 1,Y` would be enough; also for elements of 1 byte
  - (done) `-O1`: the entry of a WHILE loop stays at the test (`JMP while`) when the body uses the register that the test loads (`LDA i / CMP #n / BCC body`, A = i in the body), although the result is known
  - (done) two small arrays with different element sizes in one loop (`bs[i] = ws[i]`) compete for Y, X stays free
- [x] (DONE 2026-12-13: `_find_counter`, `WriteAnalysis.is_private`, test pass/354) A WORD counter whose high byte is compared in X cannot use X for the low byte when A holds a constant during the loop (`for i = 0 to 300 / wa[i] = i`: INC i in memory)
  - `wa[i] = i`: A = i at the beginning of the pass, X is needed only to compare the high byte. Better: i in X, `TXA` at the beginning of the pass, the high byte is compared in A (38 → 34 cycles per pass)
  - `wa[i] = $0707`: with a local `i` the loop counts down (`_gen_countdown`, 27 cycles per pass), with a **global** `i` it does not (41): nobody can read `i` during the loop when the body calls nothing, does not leave the loop, and neither a pointer nor an interrupt handler can reach it

## Found during the work, to be solved one by one (rule of the user, 2026-12-13: write it down first)

- [x] **Wrong code with interrupts: a ZAP procedure called from an interrupt handler shares memory with the main program.** `handler() #asm … jsr _TICK … rti`: `_TICK$I` and `_MAIN$K` are both `__LVSLOT_1`, so the interrupt destroys a local of the main program. The liveness analysis sees no call of the handler. Locals of everything that a handler can call must not share slots with the rest of the program (`write_analysis.is_handler` already recognises handlers). `__TMP0` … and `__MATH0` … are shared as well: decide whether the handler has to save them, the compiler gives the routines their own set, or it is an error / a documented limitation — DONE 2026-12-13 (`interrupts.py`): own slots, own `__IRQn_…` temporaries and runtime routines for every handler; warning when a routine is used by both sides
- [x] (DONE 2026-12-13: `regopt._load_where_needed`, also with `STA v` in between → `STY v`) Find out whether this can be optimised (user, 2026-12-13; benchmarks.s, `test_b()`: `FOR I=1 TO 3001 / X=45`): a constant goes to Y through A although A is not needed behind it
    `LDA #$0C / LDX #$B8 / TAY / L: LDA #$2D …` → `LDX #$B8 / LDY #$0C / L: LDA #$2D …` (one byte and 2 cycles less).
    regopt knows `LDA m / TAY` → `LDY m` only when the two instructions are neighbours; here `LDX` is between them
- [x] (DONE 2026-12-13: `place_in_zeropage`, test `generated_tests/flow/smallzp.py`) `assign_zeropage` counts pointers with a shared slot twice (`shared_zp_sizes` and again when the pointer is placed): 2 bytes lost for every slot
- [x] (DONE 2026-12-13: `place_in_zeropage`, test `generated_tests/flow/smallzp.py`) `assign_zeropage` always reserves 50 bytes for temporaries (`MATH_STACK` 32, `MATH0/1` 8, `TMP0–4` 10), also when the program uses none of them. With `-ZPSTART 0x82` that is 40 % of zero page. The trial run that interrupt handlers have (`measure_contexts`) could find out the real need when something does not fit
- [x] (DONE 2026-12-13: `prioritize_for_zeropage`; local scalars are always in zero page, so it counts pointers, global and static variables) `prioritize_locals_to_zp` never counts anything: it is called with the statement list and looks for attributes that the AST does not have (`condition`, `then_stmt`, `init`; `lhs`, `rhs`, `then_body`, `else_body`, `cases` are missing), so `zp_priority` is always 0 and the order of declaration decides who gets zero page
- [x] (DONE 2026-12-13) Warning "Recursive call … overwrites": when the statement has no source position, `_warn_recursion` takes the routine instead, but that has no position either and `warn_once` stays silent; use `cg.proc_src` like `_warn_shared_with_interrupt`
- [x] (DONE 2026-12-15, user decision: only on request, `#COPY`: `routine_copies.py`, tests pass/380, fail/205, 206; a label or an equate in an ASM block of the routine is an error, cheap local labels are fine) A routine that is called by an interrupt handler and by the main program exists only once (warning). It could be generated twice automatically; not possible for routines with ASM blocks that define labels
- [x] (DONE 2026-12-13 by the user: A, X and Y are saved and restored) BIOS (user): `IRQ_HANDLER` in src/system.zap saves A and Y, but calls the ZAP procedure `_VGA_ON_TIMER`, which may change all registers. Today its code does not use X; add `phx` / `plx`, because another version of the compiler or a change of the procedure can use it
- [x] (DONE 2026-12-13: tests pass/346, fail/173–178, `irqfuzz.py` with three kinds of handlers) Modifier `#INTERRUPT` (proposal 2026-12-13). Handlers that end with `RTS`, because the OS calls them (Atari system timers), are not recognised today
  - `proc vbi() #interrupt`: the compiler saves and restores the registers that the procedure changes and ends it with `RTI`
  - `proc timer() #interrupt #asm`: the body stays verbatim (any ending: `rts`, `jmp $E462`), the modifier only says that it runs in an interrupt
  - no parameters, no result, a call from the program is an error, `#KEEP` is implied; recognition by `RTI` stays
  - Decision of the user (2026-12-13): do it. `rti` in an `asm` block of such a procedure is an error (it would skip the restoring of the registers)
- [x] (DONE 2026-12-14: `_static_address`, `routine_operand`, tests pass/367, 368, fail/197–202) `@vbi`, the address of a procedure, is not possible ("Undefined variable"); interrupt vectors have to be set in assembler (`lda #<_VBI`)
  - wish of the user (2026-12-14): general, `@` gives the address (a `word`) of any object: variable, pointer, element, field, procedure, function. Everything constant (also procedures and elements with constant indices) is only an expression for the assembler / linker; code only for a computed index
  - decisions of the user (2026-12-14): the address of data keeps the type of the element (`@wa + 1` is the next element), `@proc` and `@func` are a plain `word`; a procedure whose address is used can be called from anywhere (never removed, its local variables share no memory)
  - to do: `@proc`, `@func`; `@arr + 5`, `@arr[5] - @arr[2]`, `low(@wa + 3)` as expressions for the assembler; `const word t[2] = {@arr, @vbi}`; `@p^`, `@pa[1]^`; a clear error for `@K` (constant, enum member)
- [x] (DONE 2026-12-13: `write_analysis.find_exits`, test fail/182) Procedure with `#INTERRUPT`: an `asm` block that leaves it with `rts` or with `jmp` to the operating system is wrong for the same reason as `rti` (the saved registers stay on the stack), but the compiler says nothing. `rts` can also belong to a local subroutine of the block, so only a warning is possible (decision of the user, 2026-12-13: add the warning)
- [x] (DONE 2026-12-13: `_math_stack_size()`, tests pass/348, fail/183, 184) `__MATH_STACK` always takes 32 bytes of zero page, once for every context that uses it (main program, every interrupt handler): a program with LONG arithmetic in the main program and in one handler loses 64 bytes of it. The trial in `place_in_zeropage()` could measure the depth that is really used (mostly 4 or 8 bytes)
- [x] (DONE 2026-12-13, test pass/349) `#ZP` variables are refused although there is room: `byte a #zp / byte b[6] #zp` with `-ZPSTART 225` (31 bytes free, 7 needed) → "'#ZP' variable 'A' (1 bytes) cannot fit — only -19 bytes free". `assign_zeropage()` raises the error while room for all temporaries is still reserved, before `place_in_zeropage()` measures which ones are needed
- [x] (DONE 2026-12-13, test pass/349) A program that needs no temporaries at all gets no variable into a small zero page (`-ZPSTART 225`: 0 of 31 bytes used, 6 needed): `place_in_zeropage()` measures that nothing is needed and stops before it places the variables again
- [x] (DONE 2026-12-13) `Makefile` ignores the `.flags` files of pass tests (only `make.bat` and the fail tests read them, `tests/README.md` promises it for both)
- [x] (DONE 2026-12-13: `_math_stack_reserve()`, tests fail/183, 184) The limit of `MATH_STACK` is checked in two places with two messages ("Math stack overflow" / "Expression is too complex (MATH_STACK overflow)", the second one is not documented), and no test reaches it
- [x] (DONE 2026-12-13: 254) Test fail/storage-zp-overflow-forced says `-ZPSTART 254` in its comment but uses 205, where its 4 bytes fit
- [x] (DONE 2026-12-13: not a bug, no code uses `TMP5`; all temporaries are reserved now) `assign_zeropage()` does not reserve room for `TMP5` (2 bytes): suspicion that a program that uses it and fits exactly ends with "Zero page overflow" instead of moving a variable to BSS
- [x] (DONE 2026-12-13: `interrupts.TEMPS`) Sizes of the temporaries are written in five places (`_temp_size`, two tables in `gen_vars_block`, `sys_temp_names`, `share_locals_liveness`), with `TMP6`–`TMP15`, which do not exist: one table
- [x] (DONE 2026-12-13: `private_labels()`, `one_context`, test pass/359) `-O1` optimises the code of interrupt handlers less than the rest: `asm_flow._interrupt_variables` (and `WriteAnalysis.unstable`) take every variable that a handler writes as "can change at any time", also its own local variables and temporaries (`__IRQn_…`), which nobody else uses. Loops in handlers keep `LDY ofs / … / LDA ofs / CLC / ADC #2 / STA ofs` instead of `INY`. A variable used only by one context is as safe as in the main program
- [x] (DONE 2026-12-13: `ProcAnalyzer.check_calls`, tests fail/176, 179, 180) Calls of procedures **inside functions** are not checked: an unknown procedure (`nosuch(3)` → `JSR _NOSUCH`, found only by ca65), too many arguments, `#NOEXPORT` procedures of another module. `ProcAnalyzer.analyze_call` is called only for the bodies of procedures
- [x] (DONE 2026-12-13: test fail/181) `return 5` in a procedure: "Unknown type: None" at 1:1 instead of a message at the statement
- [x] (DONE 2026-12-13: an unknown mnemonic is out of range of any branch, test 346) A **macro in an ASM block** counts as 3 bytes (`CodeGen._instr_byte_size`), so a branch over the block can be out of range ("Range error" of ca65, all variants): `switch` / `if` whose body is an ASM block with a longer macro. The same for `label: instruction` on one line
- [x] (DONE 2026-12-13: `irq` / `nmi` in the `.json`, `--irq` / `--nmi`, test pass/347) Simulator (question of the user, 2026-12-13): would it help if the simulator of the computer could do IRQ and NMI? If yes, first discuss how it should work, then implement it
  - Today (`~/src/6502_cmd_line_simulator`): `RTI`, `SEI`, `CLI` are there, nothing requests an interrupt, `BRK` ends the program. Test 343 has to imitate an interrupt (address and flags on the stack, `JMP`); `irqfuzz.py` has its own emulator
  - Proposal of the user (2026-12-13): command line parameters with the number of CPU cycles after which IRQ and NMI are requested; the CPU accepts the request as soon as a real one would. No peripheral circuits needed for the tests of the compiler
  - Agreed by the user (2026-12-13), to be implemented: the same in the `.json`, several times per run; IRQ stays requested until it is accepted (nobody else could cancel it); `JMP *` and `WAI` must not end the program while requests are waiting; a request that was never accepted is an error; vectors from `$FFFE` / `$FFFA`; 7 cycles, B = 0, I = 1, D = 0 only on the 65C02; one more instruction after `CLI`; number of accepted interrupts in the output
- [x] (DONE 2026-12-13: `.gitignore`; the files still have to be removed from the index by the user) `generated_tests/combo/out` (865 files) is tracked in git, but every run of the matrices overwrites it: 250 000 changed lines without any meaning. Ignore it (question for the user)
- [x] (DONE 2026-12-13: `_emit_narrow_compare`, 760 lines less, test pass/358) **Wrong code: `if f(a) + b < g(c) + d`** (8 and 16 bits, all variants): the value of the left side waits in `MATH_STACK` at a fixed place while `g` is called; when `g` itself compares two computed values (or uses LONG arithmetic), it overwrites it. `_gen_with_saved_left()` would use the CPU stack. Found while reading `_emit_relational_branch_impl`, which contains every comparison three to five times (700 lines): one shared path
- [x] (DONE 2026-12-15: `_gen_split_index()`, also elements of 1 byte; not for a WORD index into bytes, which is one cycle slower; test pass/372, `indexcombo.py` with index 201) Elements of 2, 4 or 8 bytes in **large arrays** outside of loops (`wa[b]`, `wa[w]`): the low byte of `index * 2` could stay in Y instead of being added to the address (`LDA b / ASL A / TAY / LDA #>wa / ADC #0 / STA TMP0+1 / LDA #<wa / STA TMP0 / LDA (TMP0),Y`): 5 to 7 cycles less per access; what `TMP0` holds is remembered for the next access and needs Y as well then
- [x] (DONE 2026-12-14: `_gen_short_struct_copy`, up to 6 bytes; a loop with two index registers is not faster than the pointer; test pass/365) Structs in **small arrays** (`ps[k] = s`, `s = ps[k]`, at most 256 bytes): the copy computes a 16-bit address, `ps,Y` would be enough
- [x] (DONE 2026-12-15: in the condition of WHILE / REPEAT / FOR with a step two WORD variables are compared high bytes first (`_emit_loop_test()`); from 256 passes always faster, below 4 cycles slower per pass; not for pointers (they mostly stay in one page); test 104 -312 cycles, pass/377) `while i <= n` with two `word` variables: `LDA / CMP / LDA / SBC` takes 15 cycles always, the old form (high bytes first) 9 or 19. In a loop over more than 2 pages the old one is better (test 104, 12 %)
- [x] (DONE 2026-12-13: `_move_equates_up()`) Parameters of a procedure that is **defined later** are stored with 3-byte instructions although they are in zero page (warning of ca65 in benchmarks.zap: "Didn't use zeropage addressing for '_CIO$AUX2'"): the equate `_CIO$AUX2 = __LVSLOT_15` stands behind the call
- [x] (DONE 2026-12-14: the interpreter of the runner itself, end of line, UTF-8) `tests/run_tests.py` on Windows: calls `python3`, which is usually not there; compares the dumps byte by byte (`\r\n`); the messages of the compiler are in the code page of the console
- [x] (DONE 2026-12-14: `_stepped_index`, also `arr[low(w)]` and an index from a fixed element or field, test pass/363) Byte offsets `arr[i + 1]`, `arr[i - 1]` (small arrays, outside of FOR loops): `LDA i / CLC / ADC #1 / TAY`; `LDY i / INY` is shorter and leaves A alone (no `PHA / PLA` for a computed value)
- [x] (DONE 2026-12-14: `_multiply_steps`, new matrix `mulcombo.py`) 8-bit product with a constant that has more than 3 ones (`x * 15`, stride 15 of `m[5][15]`): calls `__MUL8_A` (about 200 cycles); shifts with one subtraction take 13
- [x] (DONE 2026-12-14: `constant_factor_right`) Found with it: a product with the constant on the left (`15 * x`) is not recognised and calls `__MUL8_A` / `__MUL16`
- [x] (DONE 2026-12-14: `_gen_memory_part`) Found with it: `HIGH(p^)` with a volatile pointer is not marked as a volatile access for the optimizer (no wrong code found, the reads stay); `LOW()`, `LOWW()`, `HIGHW()` of a LONG element or of `p^` read all 4 bytes through `__MATH0`
- [x] (DONE 2026-12-14, test pass/364) **Found with it, wrong value: `LOW(arr)`, `HIGH(arr)`** gave the first two bytes of the array instead of its address (`LOW(@arr)` was right)
- [x] (DONE 2026-12-14: `jump_threading._is_next`, all variants) `-O1`: `BCC l / l:` stays in the code when the `INX` between them was removed (`low(p + 3)`)
- [x] (DONE 2026-12-14: `_gen_low_bytes`, `_gen_low_arithmetic`, test pass/364) The low byte of a WORD expression stored into a BYTE (`b = (w + 1) & 3`): operands are loaded with the high byte, products are computed in 16 bits
- [x] (DONE 2026-12-14: `PART_BUILTINS`) `LOWW()`, `LOW()` … in an index count as a call (`_expr_has_calls`): `big[loww(i)] = l` goes through `__MATH0`, values wait on the stack
- [x] (DONE 2026-12-14, tests fail/188, 189) Found with it: a struct, a pointer, an array or a string as an index (`arr[one]`, `arr[p]`, `arr["x"]`) is accepted, its address is the index: the same error as for LONG
- [x] (DONE 2026-12-14: `ExprTypeChecker._constant`, tests fail/194–196) The bounds of an array are checked only for numbers, not for named constants (`const byte N = 10` … `arr[N]` with `byte arr[10]`)
- [x] (DONE 2026-12-14: `_check_index_type`, `LOWW()` instead of it; tests pass/350, 351, 361, fail/185–187, 190) LONG as an array index is an error (decision of the user, 2026-12-14: it makes no sense on this CPU; an index is either BYTE or WORD): sema, tests 350 / 351 and others, matrices, docs, examples, IDE_Integration
- [x] (DONE 2026-12-14: `_check_not_long`, tests fail/191–193) LONG as the offset of a pointer (`(p + l)^`, `p = p + l`, `p += l`, `p - l`, `@arr + l`) is an error, too (decision of the user, 2026-12-14): the same rule and the same hint `LOWW()` as for an index
- [x] (DONE 2026-12-14: `_gen_low_bytes`, test pass/362) Found with it: `LOWW(l + 1)`, `LOW(l - w)` compute all 32 bits in `__MATH0`; the low bytes are enough for `+ - & | ^` (`_gen_low_bytes`, used until now only for LONG indices and offsets)
- [x] (DONE 2026-12-14: `combo.py --parts`) Gap in the tests: no matrix has `LOW(e)`, `HIGH(e)`, `LOWW(e)`, `HIGHW(e)` with an expression in it
- [x] (DONE 2026-12-14: both count from 0, decision of the user) Found with the bounds: the message for an array in a struct counts the dimensions from 0 ("struct field dimension 0"), the one for other arrays from 1
- [x] (DONE 2026-12-14: simulator published by the user, the workflow passes, 4 min 53 s instead of 11 min) **GitHub Actions fail** (user, 2026-12-14): tests 347 and 359 (4 variants each) end with "Maximum cycles reached", all others pass. These are the only two tests with `irq` / `nmi` in their `.json`
  - cause (checked 2026-12-14): the workflow installs the simulator from GitHub, where `main` is still `f67a567`; "IRQ and NMI requested after a number of cycles" (`2d98ec5`) is only in the local repository. With the published version exactly these two tests fail here, too
  - the user published the simulator (`3c79e98`) and started the Actions again; no change in this repository was needed
  - (done) `tests/run_tests.py` says that the installed simulator is too old instead of "Maximum cycles reached"
- [x] (DONE 2026-12-14: 485 lines less; takes `python3` when it works, else `python`) `make.bat` has its own copy of the test runner (about 400 lines); it could call `tests/run_tests.py` (`test_parc.bat`, which calls it, works on Windows: user, 2026-12-14)
- [x] (DONE 2026-12-14: `AsmBlock.tail`, test pass/370, `asmfuzz.py`; names exported by modules no longer count as called from outside, only `#KEEP` / `#EXPORT`) `-O1`, peephole (user, 2026-12-14; `ascii_to_screen()` in lib/atari/atari_stdio.zap, seen in benchmarks.s): a load right behind an ASM block that ends with the store of the same variable is not needed:
    `sta _ASCII_TO_SCREEN$CH / ; ASM_BLOCK_END / .segment "CODE" / LDA _ASCII_TO_SCREEN$CH` → without the `LDA`. The block itself stays as it is, only the code behind it changes
  - conditions: the last instruction of the block is the store (no label, macro or directive behind it, not inside of `.if`), the variable is not volatile and has no fixed address, N and Z of the `LDA` are not needed; the same for `stx` / `LDX`, `sty` / `LDY`
  - more general: the registers and variables known at the end of the block (`lda #5 / sta v`), `regopt.py` forgets everything at a block today
- [x] (DONE 2026-12-15: the call is an address like a pointer variable, also as assignment target; `f() = x` is an error; test pass/371, fail/203, 204, `ptrcombo.py`) Found 2026-12-14: the result of a function that returns a pointer cannot be used directly: `f()^`, `(f() + 1)^`, `f()^.field` → "Cannot dereference non-pointer" (`ExprTypeChecker`: the call is a VALUE, not an address). It has to be assigned to a pointer variable first
- [x] (DONE 2026-12-14: `CodeGen.scope()`, static locals, too; test pass/369) **Found 2026-12-14, wrong data**: the initializer of a global constant array or struct is evaluated in the scope of the routine that uses it first: `const byte N = 3 / const byte t[2] = {N, 1}` and a routine with its own `const byte N = 50` → `t[0]` is 50. Check the initializers of static local variables, too (evaluated in the global scope?)
- [x] (DONE 2026-12-15: the rest is counted in X in the routine itself, 18 cycles per byte whatever LoopPass decides; `CPY TMP4` without X would be 19) COPY_BYTES16: since regopt knows the flags behind branches, LoopPass leaves X to the callers in `block-copies` and the loop for the rest stays with `DEC TMP4` (21 cycles per byte, +160 cycles)
- [x] (DONE 2026-12-15: table from the comments of benchmarks.zap, factor = time of Action! / time of ZAP!, total 2.05x; README.md and docs/index.md said "~44% faster" and say "about 2x as fast" now) (user, 2026-12-15) Fix BENCHMARKS.md: the new values and times from the comments in benchmarks/benchmarks.zap; the comparison of speed as how many times ZAP! is faster (e.g. 1.78x), not in percent
- [x] (DONE 2026-12-15 in lib/string.zap: the pointers go back by rest + 1 first; test pass/379, `generated_tests/memblock/memcheck.py`; the BIOS has the new copy since 2026-12-15, user) **Found 2026-12-15, wrong data (lib/string.zap, also in the copy of the BIOS)**: `memcpy` with dst > src (the backward copy) copies the rest of the block (length mod 256) from behind the pointer instead of from in front of it: the bytes `dst .. dst + rest` get the values of `src + rest .. src + 2 * rest`, even for one byte without overlap (`generated_tests/memblock/memcheck.py`: 28 of 100 cases). Copies with dst < src (scrolling up) are right
- [x] (DONE 2026-12-15, considered: the compiler has the variants already (up to 4 bytes one by one, up to 256 a loop inline, larger COPY_BYTES16); `memcpy` / `memset` test the whole pages first anyway, a separate routine for short blocks would save only about 10 cycles per call (the page test and one byte of the parameter). Faster loops instead: pages unrolled 4x, the rest of memset backwards with DEY, backward pages without CPY: the scroll of atari_stdio (memcpy 920 + memset 40 bytes) -8.4 %) (user, 2026-12-15) Block copy and fill routines (`memcpy`, `memset` in lib/string.zap, COPY_BYTES16 of the compiler): consider two variants of each, for blocks of less than 256 bytes and for larger ones (a length known at compile time could choose the short one; a WORD length tested once at the start)
- [x] (DONE 2026-12-15: prism-zap.js knows the words of the tokenizer, `volatile`/`port` coloured like `const`/`static`, all attributes; ```` ```zap-syntax ```` for 15 syntax forms (coloured, not compiled); VS Code grammar compared) (user, 2026-12-15) Complete check of the documentation and of its highlighting on <https://dushino.github.io/ZAP-compiler/>: e.g. the syntax of `enum` (ZAP_LANGUAGE_REFERENCE, "Syntax (END-style)") has no colours, because it is a ```` ```text ```` block (placeholders like `[byte|word]` are no valid ZAP, and check_docs.py compiles every ```` ```zap ```` block): such syntax blocks need a language that Prism highlights and check_docs.py skips (about 15 ```` ```text ```` blocks in docs/). `volatile` and `port` should get the colour of `const` and `static` (the same kind of prefix; docs/assets/prism/prism-zap.js knows only `const|static`). prism-zap.js also lacks `#ASM`, `#INTERRUPT`, `#COPY`, `#ZP`, `#BSS`; compare it with the VS Code grammar (IDE_Integration/…/zap.tmLanguage.json), which should get the same rules
  - [x] (DONE 2026-12-15, also in the VS Code grammar (vsix to be rebuilt)) found 2026-12-15: prism-zap.js highlights words that the language does not have (`exit`, `procx`, `funcx`, `TRUE`, `FALSE`, `NULL`) and lacks `union`; the VS Code grammar also has `exit`, `procx`, `funcx`
  - [x] (DONE 2026-12-15: docs/assets/prism/prism-asm.js (asm6502 + 65C02), C and Rust loaded) found 2026-12-15: the website loads no Prism language for the ```` ```asm ```` (14), ```` ```c ```` and ```` ```rust ```` blocks; Prism's `asm6502` knows no 65C02 instructions (`STZ`, `PHX`, `BRA`, …)
  - [x] (DONE 2026-12-15: ```` ```asm ```` and ```` ```bash ````) found 2026-12-15: about 10 blocks without a language in ADVANCED_TOPICS are assembly listings, 3 in STDLIB are command lines (no colours)
  - [x] (DONE 2026-12-15: only ```` ```zap ````) found 2026-12-15: check_docs.py takes every block whose tag starts with `zap` (```` ```zap-syntax ```` would be compiled)
  - [x] (DONE 2026-12-15: `unique_structs()`, check_docs.py has 0 FAIL) found 2026-12-15: the known FAIL of check_docs.py (ZAP_LANGUAGE_REFERENCE "Field Access": "Struct 'POINT' already defined") is an error of the checker: it completes `Point` and `Rectangle` from earlier blocks, and `Rectangle` brings `Point` along a second time
  - [x] (DONE 2026-12-15) found 2026-12-15: IDE_Integration/…/README.md "Supported Syntax" lists `CONST` among the declarations and lacks `UNION`, `#ZP`, `#BSS` and the built-in functions (`PEEK`, `POKE`, `LOW`, …, coloured as keywords)
  - [x] (DONE 2026-12-15: both fixed, check_docs.py checks local links (ids as kramdown makes them, verified against the website)) found 2026-12-15: 2 internal links lead nowhere: ADVANCED_TOPICS → `#declaration-modifiers-keep-noexport-export-rd-wr-asm-` (the heading has `#INTERRUPT, #COPY` since), ZAP_LANGUAGE_REFERENCE "Getting Started" → `#compilation-1` (means "Compilation and Linking"); nothing checks the anchors (check_docs.py should)
- [x] (DONE 2026-12-15: `sema_shared.check_const_write()` for every assignment and `for` variable, the checks of codegen removed; tests fail/207–212, pass/383. POKE stays a write to any address: decision of the user 2026-12-15, a constant may give the address of a port that POKE writes to; documented at `poke()`) **Found 2026-12-15 (check_docs.py, ZAP_LANGUAGE_REFERENCE "Const Structs"), writes to constants are accepted**: (1) the checks of an assignment to `const` data run in the code generation (`codegen_expr.py` `_gen_assign`), so a routine that is never called is not checked: `K = 2`, `A[0] = 2`, `c.m = 2`, `(@d + 1)^ = 99` in such a routine compile (the documentation says ERROR); (2) only the outermost name is checked, so also in a called routine `c.in.m = 2` (nested struct), `c.a[1] = 5` (array field), `c[1].m = 5` (array of structs) and `t[1][0] = 5` (2D array) overwrite const data. The check belongs to the semantic analysis, which sees every routine, and has to follow the target to its variable. Open question: `poke(@A, 3)` on a const array is accepted (POKE writes to any address)
  - [x] (DONE 2026-12-15: allowed, test pass/383) found with it: with a constant pointer (`const byte ^S = $BC40`) `S^ = 1` was accepted and `S[3] = 1` rejected as "element of const array 'S'" (S is no array; the pointer is constant, not the memory behind it)
  - [x] (DONE 2026-12-15: allowed in sema_expr.py, test pass/383) found with it: `@c` of a `const` struct is rejected with "A constant has no address (only constant arrays and structs are in memory)" (sema_expr.py takes every const name for a value without memory)
  - [x] (DONE 2026-12-15: `_analyse_pointer` gives the address `$hhhh` of a constant pointer: `STA $0303`, in loops `$hhhh,Y` or a hidden pointer; code of all other tests unchanged; test pass/383 with `.expect`) found with it, -O1: `S[3] = 7` with a constant pointer goes through TMP0 (`LDX #$03 / STZ TMP0 / STX TMP0+1 / LDY #$03 / STA (TMP0),Y`) although the address $0303 is known (user, 2026-12-15: do it)
    - [x] (DONE 2026-12-15: constsubst leaves the pointer of a dereference as written, test pass/383) found 2026-12-15: reading through a constant pointer is rejected: `r = S^`, `r = (S + 9)^` give "Cannot dereference non-pointer" (constsubst.py replaces `S` in a dereference by its number, which has no pointer type); `S[9]` and writes work
  - [x] (DONE 2026-12-26: `analyse_address()`, `peeked_labels`) found with it: `poke(@A + 1, v)` / `peek(@A + 1)` go through TMP0 although the linker knows the address; `STA __ARRAY_DATA_1+1` would need the volatile mark of emit() for direct accesses, too (only tests use POKE / PEEK with `@`)
- [x] (DONE 2026-12-15) (user, 2026-12-15) The same indentation in all examples of the documentation (4 spaces; e.g. "Call counters and sequences" and "State machines" in ZAP_LANGUAGE_REFERENCE indent the body by 1 space)
  - [x] (DONE 2026-12-15: the 6 blocks are indented into their items; every code block of the website was compared with the sources, no other differences) found 2026-12-15: the sources have 4 spaces there; the cause is a fence right below a list item (`1. **Call counters:**` and ```` ```zap ```` on the next line): kramdown takes the block as lazy lines of the item and removes the indentation of the item's text (3 columns) from every line (the HTML of the website has 1 space). Also in ADVANCED_TOPICS ("Call counters", "State machines", "Resource pools"); find all such places by comparing the code blocks of the website with the sources
  - [x] (DONE 2026-12-15: the `switch` example has 4/8/12; line 105 is the inside of a block comment, IDE_INTEGRATION 203 aligns a parameter list (both stay)) found 2026-12-15: 3 blocks indent by 2 or 3 spaces (ZAP_LANGUAGE_REFERENCE lines 105, 1926/1944; IDE_INTEGRATION 203 aligns a continued parameter list)
- [x] (DONE 2026-12-15: ZAP_LANGUAGE_REFERENCE "`static`, global variables and optimisation" with a table) (user, 2026-12-15, question answered) `static` only for local variables, but -O1 optimises global variables, too — a contradiction? No: `static` says where a local variable lives and how long (own memory, value kept between calls, initialised once; without it locals share memory with other routines and are initialised at every call); global variables always have that, so `static` would mean nothing for them. -O1 never changes the values that the program sees, for globals, static and other locals alike: it only leaves out accesses that cannot change anything; only `volatile` says that something else (hardware, an interrupt) can change a variable. To do: write this difference into the reference (`static` = lifetime, `volatile` = what the optimiser may assume, -O1 = same values)
  - [x] (DONE 2026-12-15: moved to `static`) found 2026-12-15: ZAP_LANGUAGE_REFERENCE: "Rules for static variables" and the "Common use cases" of `static` stand after the section on enums, away from "static - Static Local Variables"
  - [x] (DONE 2026-12-15: one section `switch Statement`, the example with several labels and the rules of the second one moved into the first) found 2026-12-15: ZAP_LANGUAGE_REFERENCE has two sections on `switch` in "Control Flow" ("Switch Statement" and "switch Statement" after the `for` loop)
  - [x] (DONE 2026-12-15: removed (ADVANCED_TOPICS has it, linked)) found 2026-12-15: the rules of `volatile` end with a list item after the example that repeats "What it does not guarantee" (multi-byte values)
  - [x] (DONE 2026-12-15: complete) found 2026-12-15: the tables of contents lack sections: ZAP_LANGUAGE_REFERENCE the last 7 (Common Patterns … Additional Resources), GETTING_STARTED "Arrays", "Key Takeaways", "Appendix: Cheat Sheet", ADVANCED_TOPICS "Best Practices", "Troubleshooting Advanced Issues"; check_docs.py could compare them with the headings
  - [x] (DONE 2026-12-15) found 2026-12-15: the example "`continue` inside `switch`" (ZAP_LANGUAGE_REFERENCE) writes `case` at the column of `switch`, all other examples indent it
- [ ] (user, 2026-12-30) Release 1.1.0: the user makes the release on GitHub
  - [x] (DONE 2026-12-30) the version in version.py, the extension (package.json), README, SECURITY.md and the documentation; CHANGELOG: section 1.1.0 with what is new and with a list of what programs have to change
  - [x] (DONE 2026-12-30) found 2026-12-30: `zap-language-1.0.0.vsix` in the repository is older than its sources (`extension.js`, `ai-completion.js`: still the pointer form `^byte p`); build it as 1.1.0
  - [x] (DONE 2026-12-30) found 2026-12-30: the links of the CHANGELOG lead to the tag `v1.0.0`, it is `1.0.0`; there is no tag for 0.9.0
  - [x] (DONE 2026-12-30) found 2026-12-30: benchmarks/BENCHMARKS.md, README, docs/index.md and docs/PROGRESS.md have the times of 1.0.0, not those that the user measured on 2026-12-29 (`benchmarks.zap`)
  - [x] (DONE 2026-12-30: a measured example, the section "Variables in a Debugger") found 2026-12-30: ADVANCED_TOPICS "Timing Critical Sections" shows a loop whose sum nobody uses: the compiler leaves the sum out, the loop measures nothing. The chapters for
        debuggers do not say that a variable can be missing or have an older value (`#KEEP`, `--keep-globals`)
  - [x] (DONE 2026-12-30: the counters are used, a sentence says why the others give it) found 2026-12-30: 19 examples of the documentation give the warning "The value of 'X' is never used"; the counters with `static` do nothing at all
  - [x] (DONE 2026-12-30) found 2026-12-30: docs/PROGRESS.md does not list `#interrupt`, `#copy`, `#zp` / `#bss`, `#asm`, struct literals and the newer work of the code generator
  - [x] (DONE 2026-12-30) found 2026-12-30: `check_docs.py` does not know the option `--keep-globals` in a command line
- [x] (DONE 2026-12-15) (user, 2026-12-15) Release 1.0.0: the version in version.py, the extension (package.json), README, CHANGELOG, SECURITY.md and the documentation; the user commits and makes the release on GitHub (tag `v1.0.0`, the links of the CHANGELOG expect it)
  - [x] (DONE 2026-12-15: the `.vsix` is described) found 2026-12-15: GETTING_STARTED (lines 124, 129), IDE_INTEGRATION ("Install the Extension") and the README of the extension tell to run `install_vscode_extension.sh` / `.bat` / `.ps1`; these scripts were removed in 89a256e9 ("vsix extension created"), the extension is a `.vsix` file now
  - [x] (DONE 2026-12-15) found 2026-12-15: docs/PROGRESS.md (not on the website) is old: version 0.9.6, 297 / 178 tests, the benchmark of 0.830 s "45.4 % faster"; its open item "Auto short-branch generation" was done 2026-12-13
  - [x] (DONE 2026-12-30: removed by the user) found 2026-12-15: examples/advanced/adv_03_inline_asm.s is the only generated file in the repository (header "Generated by Zap Compiler 0.9.6", from the investigation of `--cpu`): remove it (user, git) or regenerate it
  - [x] (DONE 2026-12-15) my mistake: the last step was dated 2026-12-16 in ToDo.md and PROGRESS.md
- [x] (DONE 2026-12-29: the job `windows` of `test.yml` does this after every push and passed with `a0372b2f`: 46 checks of the command line, 1927 cases, 291 programs; `test_parc.bat` is gone) Install the current simulator on Windows, too (the cases with interrupts need it). Try the new `make.bat tests` and `make.bat test loops` on Windows (user); then `test_parc.bat` is not needed any more
  - [ ] (user, when a Windows machine is at hand) `make.bat test loops`: the job runs `make.bat tests` only, without a pattern
- [x] (DONE 2026-12-13, test pass/355) `-O1`: the other arithmetic with known values is not folded either: `i = 0 / while i < 300 / wa[i] = …` computes the first offset by `LDA #$00 / STZ __TMP4 / ASL A / ROL __TMP4 / LDA __TMP4 / CLC / ADC p+1 / STA p+1` (A, TMP4 and p+1 are known)
- [x] (DONE 2026-12-13: `regopt._known_result`, test pass/355) `-O1`: `LDA #known / SEC / SBC #k / STA v / BCS l` is not folded when A, the carry and the operand are known (`regopt.py` follows the values, but not the arithmetic with a known carry). Test 259: `w = 256 / w -= 2` was computed at compile time as long as it was two `DEC`
- [x] (DONE 2026-12-13: both tables are built once, 31 times faster; to be committed and installed by the user) Simulator (other repo): `execute_instruction()` builds the table of all instructions again for every instruction; built once (in `__init__`), the same program runs several times faster (question for the user)
- [x] (DONE 2026-12-13: `tests/run_tests.py`, 8 min 41 s → 1 min 37 s; `make.bat` see below) `make tests` runs one test after the other (7 minutes on a machine with 16 cores): run them in parallel, same output and the same report (decision of the user, 2026-12-13)
  - found with it: `make test fail/NNN` runs a fail test as a pass test; `make test` with a wrong name runs nothing and says "All tests behaved as expected"; error messages of ca65 and ld65 are not in the report; the message of a fail test is compared only in the first of the 4 variants
- [x] (DONE 2026-12-14: published, the Actions pass) Simulator with interrupts (other repo): its working copy was 9 commits behind `origin/main`. Commit, rebase, build (`prepare_env.sh` first, the old `python_venv` is for Python 3.12) and install it, otherwise test 347 fails. The CI installs the simulator from GitHub, so the simulator has to be published before the compiler
- [x] (DONE 2026-12-13: ADVANCED_TOPICS "Procedures Called by an Interrupt Handler") Documentation: a handler cannot interrupt itself (an NMI during the NMI handler), its variables have fixed addresses
- [x] (DONE 2026-12-13: ADVANCED_TOPICS "Values Longer Than One Byte", language reference "volatile") Documentation: values shared with an interrupt handler that are **longer than 1 byte** (`word`, `long`, pointers, structs, strings, several variables that belong together) are read and written byte by byte, an interrupt can come between the bytes; `volatile` does not prevent it (`SEI` / `CLI`, or read it twice until both values agree). The same holds for a change of a single byte that takes more instructions (`x = x * 2`)
- [x] (DONE 2026-12-13) Parser: a variable with the name of a type (`struct T` … `word t`) cannot be assigned in the first statement of a routine (`t = 1` → "Expected identifier, got '='"; also `p^ += 4` with `struct P`), but behind any other statement it works: the first statement is taken for a declaration. Look at the token behind the name
- [x] `CodeGen.gen_vars` is a second, unused copy of `gen_vars_block` (about 350 lines): remove it — DONE 2026-12-13
- [x] (DONE 2026-12-13) A hidden loop pointer that gets no place in zero page still takes 2 bytes in BSS
- [x] (DONE 2026-12-13) Base of a hidden pointer that needs a multiplication (`row[k][i]`) is computed in TMP0 and then copied: `STA __TMP0 / … / LDA __TMP0 / STA p`
- [x] (DONE 2026-12-13: `_emit_wide_relational_branch` for WORD, too; `_walk`) `if wa[i] >= wb[i]` and other comparisons of elements that a loop pointer follows load both values into registers and TMP; they could be compared byte by byte like copies and `+ -`
- [x] (DONE 2026-12-13) `_setup_wide_indices`: `ws[b] = wt[b]`, `ws[b] >= wt[b]` load the same index twice, into Y and into X, because it compares the objects of the AST and not the variables
- [x] (DONE 2026-12-13, also N and Z after a comparison of two known values) regopt: `LDA m` with a known value of m becomes `LDA #n`, but `CMP m`, `ADC m`, `AND m` … do not become `CMP #n` … (one cycle, and the result of a comparison can then be known)
- [x] (DONE 2026-12-13, rounds until nothing changes; 17 are needed at most in the tests) The rounds of regopt and the control-flow passes (-O1) stop after 6 even when they are not finished: a chain of known conditions (`k == 1 || k == 2 || …`, test 258) keeps unreachable `JMP`s and the rest of the program stays unoptimised (654 → 913 bytes)
- [x] (DONE 2026-12-13: `_place_operands`, test 345; new matrix `generated_tests/flow/loopmix.py`) **Invalid assembly in loops over WORD arrays** (since the loops over WORD/LONG/struct arrays, 2026-12-13; loopfuzz 5200461, 5200527): `wb[c + d] = ta[c].x | wa[c]` in a FOR loop: three elements with three different offsets need three index registers, and the internal operand `(p)@(...)` gets into the code: `STA (_MAIN$FOR_PTR_16)@('_MAIN$C', …)+0`
- [x] `loopfuzz.py`: errors put into the new code on purpose must be found. The first version of the test missed 8 of 12 — DONE 2026-12-13: directed loops; all that make the code wrong are found (one of them by test 342)

## Values and code that nobody uses (requested by the user, 2026-12-28)

Example of the user, `test_a()` of benchmarks.zap: behind `FOR I=1 TO 501 … end` the program stores the last value of `I` (`LDA #$F5 / STA _TEST_A$I / LDA #$01 / STA _TEST_A$I+1`),
although nothing reads `I` until the end of the routine. Question of the user: can the compiler follow whether a local variable is used between the assignment and the end of its
routine? Yes: this is liveness, computed from the end of the routine to its beginning.

What there is today (tried 2026-12-28 with one small routine for every kind):

- `-O1` has it already for the registers and the memory (`regopt.global_liveness()`): stores into locals that nobody reads go, also in branches, in loops, for elements of a local array
  and for the parameters. In `test_a()` it gives up: `finish()` ends with `getchar()`, which jumps to the handler of the keyboard with `PHA / PHA / RTS`
  (lib/atari/atari_stdio.zap), and a routine with an unknown target "reads every variable" (`Routine.give_up()`: `odd` sets `wild`). So every caller of `getchar()` loses the optimisation.
- Without `-O1` only `x = 1 / x = 2` right behind each other (`_elim_dead_stores()`); every other dead store stays, with the computation of its value.
- With `-O1` the store goes, but not always the computation in front of it (`ASL A / ASL A / RTS`, `ASL A` in a loop: A could be a result), and never a call of a routine without
  effects whose result is not used.
- A global variable that is only written keeps its place and its stores; a parameter that the routine never reads is still loaded by its callers.

Proposal, in this order (every step is useful alone):

- [x] (DONE 2026-12-29: `Routines.system`, `Code.entries`, 13 cases in `asm.zap`, `calls.zap` and `expressions.zap`) Step 1, `-O1`: code with an unknown target (`PHA / PHA / RTS`, `JMP (vector)`) reads only what it can know: variables whose address is taken (`code.taken`, as for a `JSR` to a
      fixed address today), variables with a name for others (exported, `#KEEP`, in an ASM block) and what the routines with a taken address read. The locals of the callers stay out of it.
      Solves the example, for all programs that call `getchar()`
  - [x] (DONE 2026-12-29: `asm:code-at-a-fixed-address-calls-a-procedure`) (bug, found 2026-12-28 while preparing step 1) `-O1`: `jsr $E459` counts only with changes of variables whose address is taken; code at a fixed address can also call a
        procedure of the program whose address it was given (a vector of the operating system): `g = 1 / jsr $0600 / n = g` stored 1, although the handler behind `$0600` had set
        `g = 7`. The same set as for an unknown target: also what the routines with a taken address read and write
  - [x] (DONE 2026-12-29: `regopt.py`, `expressions:shift-in-a-loop-whose-result-nobody-reads`) (found 2026-12-29) `-O1`: `ASL A`, `LSR A`, `ROL A`, `ROR A` with a result that nobody reads stay,
        and with them the whole computation in front of them (`c = (c - b) / 2` in `test_d()` of benchmarks.zap)
  - [ ] (idea, 2026-12-28) `-O1`: V counts as needed up to the next call of unknown code (`outside`: all registers and flags), so `TYA / CLC / ADC #2 / TAY` stays in `GRAPHICS()` of atari_stdio.zap
        when no `ADC` follows in the program. V that generated code leaves means nothing to anybody
  - [x] (DONE 2026-12-29: `asm_flow._mention()`) (idea, 2026-12-28) `-O1`: every name in an `asm` block counts as a variable whose address is used (`Code.taken`), also in `lda _CIO$ADR`; only `#<`, `#>`, data and macros use an address.
        A local that shares its place with such a one is stored in front of every call of the operating system (`STX _TEST_D$B`)
  - [x] (DONE 2026-12-29: `Routines.update_needs()`) (idea, 2026-12-28) `-O1`: a call counts as reading every variable that the routine mentions, also one that it writes first: a store into a local that shares its slot with a local of
        the routine stays (`STX _TEST_D$B` in front of `JSR _FINISH`). What a routine reads before it writes it would be enough (`Routine.looks_at`)
- [x] (DONE 2026-12-29: `unused_values.py`, PROG-11, `unused.zap`; also `static` and global variables, which are needed at every call and at the end) (approved by the user, 2026-12-29) Step 2, both with and without `-O1`: liveness of the scalar locals and parameters in the AST, one walk from the end of a routine to its beginning (loops until nothing changes; `break`,
      `continue` and `return` with their targets), in front of the code generation. An assignment to a variable that is not live behind it is left out together with the computation; when the
      value has an effect (a call, a volatile variable, a port, `peek()`), only the store goes. Replaces `_elim_dead_stores()`
  - Not for: `static`, `volatile`, `#KEEP`, a taken address (`@x`), a name in an ASM block (DECL-15), variables that an interrupt handler or a recursive call reads
    (`write_analysis.py` knows them)
  - [x] (DONE 2026-12-29: `unused:local-variable-with-keep`, `unused:local-variable-with-keep-and-a-call-of-unknown-code`) (bug, found 2026-12-29 with `test_b()` of benchmarks.zap)
    `#KEEP` of a local variable only kept its place: `-O1` left out its stores like those of any other local (`word X #KEEP` in a loop that only computes X: an empty loop), kept its
    value in a register across a `jsr` to unknown code, and the variable shared its place with other locals
  - [x] (DONE 2026-12-29: `compile_program()`, `unused:static-variable-that-only-an-unused-value-reads`) (bug of step 2, found 2026-12-29 with a planted fault that nobody noticed) `static byte s = 45` that only a value reads which is left out (`x = s`, nobody reads x): s has no place
    any more, but the start of the program stores its initial value (`Symbol '_WORK$S' is undefined`). `gen_start()` runs in front of the pass
- [x] (DONE 2026-12-29: `ForStmt.needs_last`, `Storage.leave_out_unused()`, 11 cases in `unused.zap`) (approved by the user, 2026-12-29) Step 3: the loops ask the same analysis: no last value of the variable behind a `for` loop (`_gen_countdown()`, `ForRange.final`) when it is not live there, and a variable with
      no access left gets no place
  - [x] (DONE 2026-12-29: `regopt._mem_before_block()`; the same for the read of a volatile variable) (found 2026-12-29 with step 3) `-O1`: in front of every `asm` block all variables count as needed: the counter of a loop that nobody reads any more is stored in every pass
        when a block follows (`interrupts:variables-only-a-handler-uses`). A block of known instructions reads only what it names, what a pointer reaches and what its calls read
  - [x] (DONE 2026-12-29: `regopt._mem_before()`) (found 2026-12-29 with step 3) `-O1`: `LDA (pa,X)` with an array of pointers counts as reading every variable, not only the pointers and what they can point to
  - [x] (DONE 2026-12-29: 7 cases, `Symbol.has_place` replaced by the rule of `Storage.leave_out_unused()`) (found 2026-12-29 by all planted faults of the tree of step 3) 8 faults that
        no test notices any more: six conditions that programs with unused values had shown, two for hidden pointers without room in zero page
  - [x] (DONE 2026-12-29: `WriteAnalysis.named_elsewhere`, 6 cases in `asm.zap`) (bug, older than step 2, found 2026-12-29 with planted faults that nobody noticed) a local variable that an `asm` block of **another** routine names (`lda _MAIN$X` in `reader()`)
        can share its place with other variables of its routine and of the routines that are called: the block reads a wrong value. When only the block uses it, it is removed
        (`Symbol '_MAIN$X' is undefined`), against KNOWN_LIMITATIONS ("names that occur in an asm block count as used")
  - [x] (DONE 2026-12-29: `is_private()`, `loops:static-counter-read-through-a-pointer`) (bug, older than step 2, found 2026-12-29 while solving the one above) a `static` variable as the variable of a `for` loop that the body reads through a pointer
        (`p = @s / for s = 0 to 5 / sum += p^`): the loop counts down, the sum is 15 instead of 10 (`WriteAnalysis.is_private()` asks only global variables for their address)
  - [ ] (idea, 2026-12-29) `-O1`: `TYA / CLC / ADC #2 / TAY` → `INY / INY` when nobody needs A, C and V behind it (tried: better in some programs, 2 bytes worse in one)
- [x] (DONE 2026-12-29: `unused_values.py`, `Symbol.is_transient`, option `--keep-globals`, PROG-13, 13 cases) (approved by the user, 2026-12-29) Step 4: global variables that are only written (not exported, no `#KEEP`, address not taken, not in an ASM block, not volatile): the stores
      and the variable go, as in step 2. The cases, `check_reference.py` and the matrices compare the global and static variables at the end of a program, nearly all of them only
      written: they need a way to say which variables somebody looks at behind the end of the program
  - [x] (DONE 2026-12-29: error, 4 checks in `check_cli.py`) (found 2026-12-29 with step 4) `--keep-globals=RESLUT`: a name that is not in the program was ignored without a word
  - [x] (DONE 2026-12-29: `#KEEP` and a sentence) (found 2026-12-29 with step 4) the first program with a variable in GETTING_STARTED (`message_code = 65`) was empty: nobody reads the variable
  - [x] (DONE 2026-12-29: `has_macro()`, `asm:pointer-moved-by-a-routine-that-a-macro-names`) (bug, older than step 4, found 2026-12-29 while solving step 4) a macro in an `asm` block can make the name of a routine (`.ident(.concat("_", name))`) and lead a vector to it: the
        analysis of the loops does not know that this routine is called and keeps the hidden pointer of `p[i]`, although it moves `p` (`WriteAnalysis.writes`); the optimiser counts with
        everything in this case (`asm_flow.py`)
  - [x] (DONE 2026-12-29: `compile_program()`, `initializers:call-beside-a-variable-in-the-initial-value-of-a-global-variable`) (bug, older than step 4, found 2026-12-29 by the new random programs with random routines) `word late = h0 - r0(g0)`: a call beside a variable in the initial value of a global
        variable is an internal error (`KeyError: 'R0'`): `gen_start()` runs before the analysis of the writes is made
  - [x] (DONE 2026-12-29: reference, STATIC-2, `declarations:static-of-a-routine-that-is-not-in-the-program`) (gap, found 2026-12-29 by the same programs) the reference does not say that the initial value
        of a `static` variable is not computed when nothing calls its routine
  - [ ] (idea, 2026-12-30, no bug) `-O1` with `#KEEP`: a value that is in a register is read from memory again (`LDY k / … / LDA k` instead of `TYA`, test E of the benchmark: 35 instead of 34 jiffies), and
        `CLC / ADC k+1` whose result nobody needs stays. `#KEEP` asks for the stores, not for the reads
  - [ ] (idea, 2026-12-29) a global variable that every routine sets before it reads it (`Symbol.is_transient`) could share its place with others, like a local variable
- [x] (DONE 2026-12-29: `unused_values.py`, `_leave_out_unused()`, PROG-14, PROG-15, 29 cases) (approved by the user, 2026-12-29) Step 5: a call whose result is not used and whose routine has no
      effect goes; a parameter that is never read is not loaded by the callers (not for routines with a taken address or with an exported name)
  - [ ] (idea, 2026-12-29) a function whose result no call uses still computes the value of its `return`
  - [ ] (idea, 2026-12-29) a `switch` whose branches are empty behind the pass stays, with the computation of its value (an `if` goes)
  - [ ] (idea, 2026-12-29) a parameter that a routine only passes on in a call of itself counts as read; the walks would have to begin with "not needed", as for the global variables
- [x] (DONE 2026-12-29: `warn_unused_values()`, PROG-12, 3 cases) (approved by the user, 2026-12-29) Step 6: a warning for a local variable whose values nobody uses (as `-Wunused-but-set-variable` of gcc), found in the source as it is written:
      a use in a branch with a constant condition (`if DEBUG`) counts
- [x] (DONE 2026-12-29: reference, MODIF-2, `unused:keep-behind-several-names`) (question of the user, 2026-12-29) the reference does not say in plain words that a modifier belongs to every name of its declaration (`word I,X #KEEP`: both)
- [x] (DONE 2026-12-29: `unused.zap`, 71 cases) Tests: cases with `;; code` for what goes and for everything that has to stay (list of step 2)

## One name = one identifier, private names of modules (found in the BIOS, user decision 2026-12-19)

Rules of the user: in one module a name belongs to one identifier (enum, struct, union, variable, constant, proc, func), also
for a struct and a variable. A name marked `#NOEXPORT` may be the same as a name in another module; every module sees its own.

- [x] (DONE 2026-12-19: `module_names.check_global_names()`, test fail/213) **Two enums with one name are accepted, the second one replaces the first** (`EnumAnalyzer.analyze` does not look). Two modules with a private
    `enum State`: the first one gets the values of the second, wrong code without a message
- [x] (DONE 2026-12-19: the same check, tests fail/214–217) An enum or a struct / union may have the name of a variable, constant, procedure or function. `A.P` then writes the field and reads the enum member
- [x] (DONE 2026-12-19: `module_names.separate_private_names()`, tests pass/384, fail/220) Names marked `#NOEXPORT` in two modules collide (variables, constants, functions, structs; procedures: "'N' is not exported by …")
- [x] (DONE 2026-12-19: `symbols.type_key()`, test pass/385; only a struct variable hides the enum) A local variable or parameter with the name of an enum is ignored in `E.P`: the global enum wins (`E.P = 3 / x = E.P` gives the member)
- [x] (DONE 2026-12-19: `symbols.type_key()`, tests fail/218, 219) `State.Busy` and `sizeof(Rec)` reach an enum / a struct marked `#NOEXPORT` in another module
- [x] (DONE 2026-12-19: `_expr_reads_port()`, test pass/386) **"Undefined variable 'ICCOM_COMMANDS'" for a program with `fopen()`** (docs/STDLIB.md "Writing a file to disk"), also in 1.0.0. `check_docs.py` hid it: it
    declared `byte ICCOM_COMMANDS`, which is an error now
- [x] (obsolete 2026-12-26: `suite2.py` and tests/pass were retired in step 19 of TEST_PLAN.md) `suite2.py` writes other sources for tests/pass 302–305 than those in git (also before this change): the generator or the recorded rejects have moved on
- [x] (DONE 2026-12-19, also tests/fail 189, 195) Tests and generators that use one name for a struct and a variable have to be changed (tests/pass 169, 211, 262, 264, 286, 292–305, 324, 331, 350, 356, 361, 368, 371, 382, 383; `combo.py`, `cmpcombo.py`, `indexcombo.py`, `ptrcombo.py`, `storecombo.py`, `exprpos.py`, `loopfuzz.py`)

## Directives: check of all forms (2026-12-20)

- [x] (DONE 2026-12-20: `preprocessor._code()`, test pass/387) **`.undef X ; comment` does nothing** (`preprocessor.py` takes `X ; comment` as the symbol): X stays defined, the wrong branch is compiled without a message
- [x] (DONE 2026-12-20: the same, test pass/387) **`.define X;comment`, `.undef X;comment`, `.ifdef X;comment`, `.ifndef X;comment`** (no space before the `;`): the symbol is `X;COMMENT`, wrong branch without a message. The directive is recognised on the line without the comment, the symbol is taken from the line with it
- [x] (DONE 2026-12-20: the same, tests pass/387, fail/228) **Directives in block comments are carried out**: `.define` defines, `.include` includes the file, `.module` makes a module; `.ifdef`, `.else`, `.endif` are errors. `preprocessor.process()` and `module_system._split_directives()` do not know `/* */`
- [x] (DONE 2026-12-20: errors, tests fail/221–224, 227) Wrong forms accepted in silence: a second `.else`; `.elseif Y` in an inactive block (dropped with the block, in an active one "Unknown directive"); `.else Y` (ignored in an inactive block); text behind the symbol (`.define X 5`, `.ifdef X Y`)
- [x] (DONE 2026-12-20: test fail/225) `.define` and `.undef` without a symbol: "Unknown directive '.DEFINE'" instead of "Missing symbol in .define" as for `.ifdef`
- [x] (DONE 2026-12-20: `parser._parse_directive()`, tests pass/388, fail/226) `.incbin` outside of ASM blocks is documented (ZAP_LANGUAGE_REFERENCE, ADVANCED_TOPICS, KNOWN_LIMITATIONS, grammar.ebnf) but rejected: "Unknown directive '.INCBIN'". The parser does not create `IncbinDirective` any more, the code behind it (module_system, compiler_pipeline, codegen_expr) is dead. Implement it or change the documentation
- [x] (DONE 2026-12-20: `check_directives.py`) `.incbin` is not coloured: zap.tmLanguage.json, ca65.tmLanguage.json (ASM blocks), prism-zap.js

## Found with probes of the language, before the new test base (2026-12-20, see TEST_PLAN.md)

Checked with `-` (65C02) and `-6502 -O1`, both behave the same. "Decision" = the documentation said nothing, decided by the user on 2026-12-20 (step 1 of the plan).

- [x] **Numbers above 32 bits are cut off without a message**: `rl[0] = 4294967296` stores 0, `$1FFFFFFFF` stores `$FFFFFFFF`, `long a = $123456789`, `if a == 4294967296` is true for a = 0. `const` and `case` do report it — DONE 2026-12-20 (fail/237, 238)
- [x] **`for i = 5 to 9 step 0` runs 0 times, with a variable `step s` (s = 0) it runs without end.** A constant 0 (also a named one) is taken as a negative step: `BCC end` / `BCS body`; `for i = 9 to 5 step 0` runs. Decision: a constant step 0 is an error; a variable step is not checked (documented) — DONE 2026-12-20 (fail/229, 230)
- [x] **Too many or too few values in a nested initializer are accepted**: `byte z[2][2] = {{1,2,3},{4}}` is stored as 1 2 3 4 (the rows shift), `{{1,2},{3}}` gets a 0, `{{1,2},{3,4},{5,6}}` loses the last row. With one dimension it is an error ("Array initializer size mismatch") — DONE 2026-12-20 (`initializers.py`, pass/395, fail/239–247)
- [x] **The number of bits of a shift: only the low byte of a WORD variable counts**: `a >> s` with s = 256 gives a, `a >> 256` gives 0. Decision: all bits count, as for a constant — DONE 2026-12-20 (pass/390–392, `combo.py --shift`); BYTE sums as a count (`b1 << (b2 + b3)` into a WORD) were wrong, too
- [x] `byte z[65536]`, `byte z[70000]` and `byte z @$12345` are accepted, the error comes from ca65 without a position in the ZAP source — DONE 2026-12-20 (fail/251–253)
- [x] Long expressions end with a Python exception: a sum of 300 operands or 400 parentheses → "1:1: error: RecursionError: maximum recursion depth exceeded" — DONE 2026-12-20 (fail/266; 300 operands 1.7 s)
- [x] A sum of 20 WORD variables is rejected: "Expression too complex: requires 19 temporary slot(s) but hard limit is 16"; a chain of `+` needs no temporaries (100 BYTE variables are accepted) — DONE 2026-12-20: `_waiting_values()` counts what really waits
- [x] `proc main(byte a)` is accepted, nobody passes the argument. Decision: an error — DONE 2026-12-20 (fail/231)
- [x] `struct S` without fields is accepted, `SIZEOF(S)` is 0. Decision: an error, also for a union — DONE 2026-12-20 (fail/233, 234)
- [x] `-D X=5` is accepted in silence (the symbol is `X=5`); `.define X 5` is an error since 2026-12-20. The same for `-D 5`; `-I` with a directory that does not exist says nothing — DONE 2026-12-20 (fail/263–265; `-I`: a warning)
- [x] `byte z[-1]`: "Array size required" instead of "Array dimension must be positive" — DONE 2026-12-20 (fail/254, 255)
- [x] grammar.ebnf allows `SIZEOF(byte)` (`type_or_ident`), the compiler rejects it: "Expected expression, got type 'BYTE'" — DONE 2026-12-20: the grammar names only structs and unions, as the reference does
- [x] A member of an enum cannot use an earlier member of the same enum (`B = A + 2` "Undefined variable 'A'", `B = E.A + 2` "Constant expression required"). Decision: allowed, written `E.A` as everywhere else — DONE 2026-12-20 (pass/389, fail/235)
- [x] `a %10` is the binary number 2 behind `a`, not a modulo: "Expected identifier or '(' in assignment target". Document it at `%` (a space is needed) or give a better message — DONE 2026-12-20 (pass/394)
- [x] **The optimiser is very slow for large routines**: tests/pass/351 (876 lines) needs 45 s with `-O1` and 0.42 s without (nothing else running); then 356, 353, 365. Find out why — DONE 2026-12-20: 45 s → 13 s; it analysed the whole program after every changed loop. Now one change per web of a register in a round (212 → 72 rounds), and instructions are analysed once per text

Found while the decisions were carried out (2026-12-20):

- [x] **`f() * 0` does not call f()**: the folding `x * 0` → `0` drops a call (and a volatile access) in silence — DONE 2026-12-20 (pass/393)
- [x] **`x * 0` loses the width of x**: `byte q = (z * 0 + a + b) / 2` with a WORD z is computed in 8 bits (22 instead of 150 for a = 200, b = 100) — DONE 2026-12-20 (pass/393)
- [x] A constructor of a module with a parameter is accepted (`proc constructor(byte a)`), nobody passes the argument; the same as `main` — DONE 2026-12-20 (fail/232)
- [x] `1 << (N - 2)` with N = 1: "Negative shift count in constant expression" is reported at 1:1 (folding drops the position of the nodes); `a << -1` with a variable a is accepted and gives 0 — DONE 2026-12-20 (fail/236)
- [x] Constants that depend on each other in a circle (`const byte C = D`, `const byte D = C`; an enum value that uses a constant made of the same enum) are reported as "Undefined variable 'D'" — DONE 2026-12-20 (fail/159, 261, 262)
- [x] `irqfuzz.py`: every third program was rejected since structs and variables need different names (30b1f4bc, 2026-12-19; `S p` instead of `S_T p`), so a third of the checks was missing. Were other generators forgotten, too? — DONE 2026-12-20: corrected, 120 programs ok; all other generators run without rejected programs
- [x] **Too many values of a flat list write behind the array**: `byte z[2][2] = {1,2,3,4,5}` stores 5 bytes (variables; const is an error), the next variable is overwritten — DONE 2026-12-20 (fail/242)
- [x] **Strings in lists store parts of their address**: `byte z[2][3] = {"ab","cd"}`, a `byte a[3]` field with "ab" (variables; const is an error) — DONE 2026-12-20 (fail/245)
- [x] Lists and values mixed (`{{1,2},3,4}`), lists for scalars (`byte z[3] = {{1},{2},{3}}`) are accepted for variables, const is an error; the size `[]` of any dimension is replaced by the number of outer values (`byte z[][3]`) — DONE 2026-12-20 (fail/243, 244, 248)
- [x] (DONE 2026-12-20) **An address is stored into a BYTE without a message**: `b = "A"` (meant was 'A'), `b = @w`, `b = ptr`, `f("ab")` with a BYTE parameter; a WORD argument for a BYTE parameter is an error, and so is an address in constant BYTE data. **Decided by the user 2026-12-20: an error everywhere** (assignment, argument, default value, return, initializer, list, poke)
- [x] (DONE 2026-12-20) **A constant that does not fit is handled in two ways** (BYTE target; "cut" = low byte without a message; `CodeGen._check_constant_fits()` checks nothing). **Decided by the user 2026-12-20: an error everywhere**, with one check for all places

    | value | variable = | const | x = v | argument | return | list | poke |
    | --- | --- | --- | --- | --- | --- | --- | --- |
    | `300` | error | error | cut | error | error | cut | error |
    | `200 + 100`, `-129` | cut | error | cut | cut | error | cut | cut |
    | `BIG` (const word 300) | cut | error | cut | error | error | cut | error |

    The reference documents `byte e = 200 + 56` as 0, and says in "Constant Expressions" that a value must fit into its place
- [x] (DONE 2026-12-20) An initializer of a union needs a value for every field, the later ones overwrite the first (`U u = {1,2}` is 2). **Decided by the user 2026-12-20**: the initializer is optional; a value without a name belongs to the first field (number 0), another field is chosen by its name as in C: `U u = {.w = $1234}`. The bytes behind a shorter field are 0
- [x] `const byte t[3] = 5` is accepted as a scalar constant; a string for an array with two dimensions may be longer than the array (`byte t[2][2] = "abcdef"`, and `const byte t[2] = "abc"`) — DONE 2026-12-20 (fail/249, 250)
- [x] **`return` inside of `if`, loops and `switch` is not checked**: `func byte f()` with `if w`, `return p1` (a struct), `return 300`, `return` without a value; only returns at the top level are — DONE 2026-12-20 (fail/256–258)
- [x] **`return u` with a local variable that has no value is accepted** (the check of uninitialized variables skips returns) — DONE 2026-12-20 (fail/260)
- [x] A local variable that only an ASM block writes counts as uninitialized (`STA _F$U` … `v = u` is rejected) — DONE 2026-12-20 (pass/396, fail/267)
- [x] Values in a struct literal are not checked where it is used (`return {1, undefined}`), only when the code is generated — DONE 2026-12-20 (fail/259)
- [x] (DONE 2026-12-20) (agreed by the user 2026-12-20) Strings as rows of BYTE arrays (`const byte names[3][6] = {"one","two","three"}`) and for BYTE array fields, filled with 0 as in one dimension
- [x] (DONE 2026-12-22: one `RoutineAnalyzer` in `sema_routine.py`, the call statements are checked while the body is checked, one `raise_with_stmt_info()`) **`sema_func.py` and `sema_proc.py` contain two copies of the same code** (found 2026-12-20 by the coverage: 41 % and 44 % of the branches, the lowest of all): `_on_call_stmt`, `_get_callee_param_types`, `validate_expr`, and the mapping of positions that `sema_shared._raise_with_stmt_info()` has, too. One function for both; a planted fault in the copy for functions (no check of the arguments of a call statement) is noticed by no test (step 13)
- [x] (DONE 2026-12-20; **decided by the user: as in C**, the order is not defined except for `&&`, `||`, the call behind its arguments and the order of the statements; reference, "Order of Evaluation") **The order of evaluation is not documented** (found 2026-12-20): arguments of a call, operands of `+` and the other operators, the target and the right side of an assignment, when one of them calls a function that changes the others. The compiler evaluates arguments from left to right (tests/pass has examples), but no rule says so (step 5; decision of the user)
- [x] (DONE 2026-12-20, `tests/cases/values.zap`, `calls.zap`) **A struct is accepted for a number**: `show(here)` with a struct `here` and a BYTE or WORD parameter passes its first bytes without a message (found 2026-12-20 by a planted fault in `check_param_value_width`)
- [x] (DONE 2026-12-20, `tests/cases/values.zap`) **`1 << 70` is 0 without a message**, `1 << 40` is an error ("does not fit in LONG"): `constfold._exact_binary()` cuts counts above 64 (found 2026-12-20 the same way)
- [x] (DONE 2026-12-25, parts 9 to 11: `LDA b / LDY n / BEQ / ASL A …`) A shift by a variable moves its value through two temporaries: `b << n` is `LDA b / STA TMP1 / LDA n / STA TMP2 / LDA TMP1 / STA TMP0 / LDX TMP2`, also with `-O1`; `LDA b / STA TMP0 / LDX n` is enough when the count is a plain variable, and a BYTE could be shifted in A (found 2026-12-20)
- [ ] The order of evaluation is the same in all 4 variants, and always from left to right, with one exception: `n < next()` with LONG operands reads `n` behind the call (132 expressions tried, 2026-12-20). Not an error by the rule of C; the other widths do it the other way round

## Findings of step 5 (numbering the rules, 2026-12-20)

Bugs (the documentation says what is right):

- [x] (DONE 2026-12-20) **A parameter `byte a[]` never worked**: the grammar says that it is a pointer to the array, the compiler treats it as a BYTE (before 2026-12-20 only the low byte of the address was passed without a message, now "an address does not fit into a BYTE")
- [x] (DONE 2026-12-20) **Assignments to the name of an array are accepted and do nothing or something else**: `a = 5`, `a = p`, `a = "ab"`, `a += 1`, `m[0] = m[1]`; `a = b` copies the array (tested, not documented), but also when the size or the type of the elements is different, then it reads behind `b`
- [x] (DONE 2026-12-20) **A `const` parameter can be assigned** (`proc q(const byte n)` with `n = 1`, `n += 1`, `for n = …`)
- [x] (DONE 2026-12-20) A name with a character above 127 (`byte č`) is accepted; KNOWN_LIMITATIONS says it is an error
- [x] (DONE 2026-12-20) `p == "a"` with a pointer is accepted, the reference says it is an error
- [x] (DONE 2026-12-20) `port` in a routine is accepted (the reference: a global declaration), an instance of a port struct needs no address and can be an array without the prefix `port`
- [x] (DONE 2026-12-20) `#NOEXPORT`, `#EXPORT` at a local variable are accepted and mean nothing (an error now; `#KEEP` is right there: it keeps a variable that only assembler code uses, documented now); `#EXPORT #NOEXPORT` together is accepted, `#NOEXPORT` counts in any order

Decisions of the user:

- [x] (DONE 2026-12-20, `tests/cases/pointers.zap`) (agreed by the user 2026-12-20: as in C) `~p` and `-p` of a pointer are accepted (a WORD); the reference and C do not allow it
- [x] (DONE 2026-12-20, `tests/cases/pointers.zap`) (agreed by the user 2026-12-20: as in C) `p && x` with a pointer is an error ("Logical operator requires values"), `if p` and `!p` are possible
- [x] (DONE 2026-12-20, implemented, `tests/cases/structs.zap`) (agreed by the user 2026-12-20: as in C) A struct literal can only be assigned to a variable, not to an element, a field or behind a pointer (`items[1] = {1, 2}`): implement it or document it?

- [x] (DONE 2026-12-20, `tests/cases/structs.zap`, `calls.zap`; the values wait on the CPU stack) **`here = {here.y, here.x}` gives {2, 2} instead of {2, 1}** (found 2026-12-20 with the decision about struct literals): the values are stored one by one, so a later value reads a field that is already changed; the same through a pointer, through a function, for `return {n, f(n - 1).x}` in a recursive function and for a literal argument of a recursive call. C evaluates all values first

- [x] (DONE 2026-12-20, `calls.zap:recursion-swaps-numbers`) **`return gcd(b, a % b)` with WORD parameters gives a wrong result** (found 2026-12-20 the same way): the second argument is stored in the parameter `b` before the first one is read. The reference says that recursion works when the call is the last thing that a routine does

- [x] (DONE 2026-12-20, `calls.zap:nested-call-with-a-struct` and the cases behind it) **`add(a, add(b, 3))` with a struct parameter calculates with `b` twice** (found 2026-12-20 while testing the literals, old bug without a message): a struct argument is stored in the parameter at once and the call in a later argument, also one inside of another routine, overwrites it; numbers wait on the CPU stack, structs do not. The same inside of a literal: `add({1, add(b, 3)}, 4)`, and for `return {1, f(n - 1).x}` and `Point p = {1, f(n - 1)}` in a recursive function

- [x] (DONE 2026-12-20, it was wrong; `calls.zap:address-with-a-call`) `f(x, @a[g()], h())`: the address is evaluated after the other parameters were stored (found by reading the code, to be checked)

- [x] (DONE 2026-12-20, `tests/cases/directives.zap`) **A directive behind a statement that ends with a name, a call or `]` is read as a field** (found 2026-12-20 while changing test 171): `r = f(5)` and `.error "stop"` in the next line is `f(5).error`, "Expected identifier or '(' in assignment target"

- [x] (DONE 2026-12-20, `tests/cases/directives.zap`) **Wrong position of `.error`, `.warning` and `.info` inside of a routine** (found 2026-12-20 the same way): the statement in front of it, or `<input>:1:1` for the first statement

- [x] (DONE 2026-12-20, `calls.zap:words-beside-a-call`) **`word p[3] = {g(5, 6), n, m}` reads `n` and `m` that the called routine has overwritten, without recursion** (found 2026-12-20 the same way): the variables in the initial value of a local variable were not counted as needed during the call, so they could share their memory with the variables of `g`

- [x] (DONE 2026-12-20, `calls.zap:parameter-behind-a-call`) **No warning when the initial value of a local variable needs a parameter behind a recursive call** (found 2026-12-20 with the cases for literals): `byte p[2] = {down(n), n}` reads the `n` of the inner call; the same expression in an assignment gives the warning

- [x] (DONE 2026-12-20, `calls.zap:call-inside-of-a-struct-literal`) Calls inside of a struct literal were not seen by `_expr_has_calls()`: the numbers in front of it did not wait (found by reading the code)

- [x] (DONE 2026-12-20) `loopfuzz.py` wrote constants that do not fit into a BYTE element (`wrapping()`), seed 7

Found while writing the reference interpreter (step 6, from 2026-12-20):

- [x] (DONE 2026-12-20, `tests/cases/expressions.zap:exclusive-or-with-not`) `c ^ !c` is an error ("Expected identifier or '(' in assignment target"): the list of operands that make `^` the exclusive or (grammar, parser) does not contain `!`; the reference (LEX-14) says "when an operand follows in the same line"

- [x] (DONE 2026-12-20, documented, `expressions.zap:statements-that-begin-with-a-parenthesis`) The reference says that the end of a line means nothing, but the `(` of a call and the value of `return` have to be in the same line (which is right: `b = c` with `(p + 1)^ = 9` below it would be a call); not documented

- [x] (DONE 2026-12-20, `ExprType.constant`, `expressions.zap:constant-part-of-an-argument`) **A constant part counts by the type of its operands, not by its value, in the checks of arguments and indices**: `make(300 + b2 - 65536 / 11)` with a WORD parameter is "cannot pass LONG", `@ba[KL & 3]` with `const long KL` "must be BYTE or WORD" (random programs, seeds 175 and 258)

- [x] (DONE 2026-12-20, `expressions.zap:constant-part-above-32-bits*`) **A constant part above 32 bits inside of a run-time expression is cut without a message**: `b == ($80000000 << 4)`, `(5 << 200) + b` (seeds 172, 226, 232, 321); as a whole value it is an error already

- [x] (DONE 2026-12-20, `calls.zap:high-of-a-byte-function`) **`high(count(5))` with a function that returns a BYTE does not call it** (random programs, seeds 5189, 5588): the value is 0, but the call has to happen

- [x] (DONE 2026-12-20, `flag_functions`, `calls.zap:truth-of-a-part-of-a-result`) **`ba[0] += !!(low(count(x)))` adds 0** (random program, seed 5318)

- [x] (DONE 2026-12-20, `_expr_reads_var()` looks into literals, `structs.zap:copy-and-then-a-literal-of-it`) **`p1 = pp^` and then `p1 = {low(p1.y), p1.x}` gives the values of p1 from before the copy** (random program, seed 5396)

- [x] (DONE 2026-12-20, `sema.natural_width()`) **`low(255 / (-5 | 1))` is 0 instead of 1**: the argument of low(), high(), loww() and highw() was computed in 16 bits; it has no target, so the width of
its operands counts (random program, seed 9118). The same width is missing for the type of `-5 / 65536` (65535, a WORD), which was a LONG (seed 9472)

- [x] (DONE 2026-12-20, `expressions.zap:high-of-a-negative-constant`) **`high(-5)` was 255**: the value of the argument of low() and high() was shifted as a negative number of Python, not taken in its width (random programs, seeds 40223, 40425, 40752)

- [x] (DONE 2026-12-20, `expressions.zap:huge-count-of-a-constant`) **`la = -200 >> (5 << 1000)` was -200 instead of 0**: the count stayed a literal with more than 32 bits and the code used its low 32 bits (seed 40061)

- [x] (DONE 2026-12-20, `expressions.zap:sizeof-in-two-assignments`) **"Undefined variable 'ITEM'" at 1:1** for `b = … sizeof(Item) …` followed by another assignment to b: the removal of dead stores looked for the struct as a variable (seeds 40144, 40615)

- [x] (DONE 2026-12-20, `arrays.zap:index-with-a-division-of-a-borrow`, `constant-index-that-depends-on-the-width`) **An index of a small array was computed in
8 bits also with / % >> or a comparison**: `small[(b - 200) / 7 & 3]` took the element of 61 / 7 instead of 65341 / 7; an index has 16 bits
(`_is_byte_index()` asks `_low_byte_exact()`; random program, seed 60703)

- [x] (DONE 2026-12-20) A constant part whose value depends on the width (`-5 / 65536`) counts by its widest operand; the reference says so now
(CONST-13). The type by value made the code compute `~100000 / 305419896` in 16 bits

- [x] (DONE 2026-12-20, `pointers.zap:negative-distance*`) **The distance of two pointers known only at run time was positive when it was negative**:
`@wa[1] - p` with `p = @wa[5]` was 32764 instead of -4 ($FFFC), constant addresses gave -4 already

- [x] (DONE 2026-12-26: `_operand_width()`: `a & b` is computed in the bytes of the shorter operand) `tw = (200 - 300) & b2`: since -100 counts as a BYTE, the code loads $FF into X and then 0 (`LDA #$9C / LDX #$FF / AND _B2 / LDX #$00`);
`& byte` makes the high byte 0 anyway (2 bytes more in tests 318, 319, 321, accepted 2026-12-20)

- [x] (DONE 2026-12-20, `leafw()`, `lit_w()`) combo.py: its model computes the width of a constant part from the numbers in it, not from its value (`(c_b1 - c_w2) % b2`: -100 has 8 bits, EXPR-8)

- [x] (DONE 2026-12-20, `sema_expr._operands()`) A constant part with a negative result of `~` (`~$80000000 | n`) is reported as a number above 32 bits by the new check

- [x] (DONE 2026-12-20, `constfold._result()`, `expressions.zap:negative-constants-with-16-bits`) **A negative constant that does not fit into a BYTE counts as one**: `b2 >= -200` compares with 56, `-200 / b1` is computed in 8 bits (the width of 200 instead of that of the value; random programs, seeds 1135, 1246, 1270)

- [x] (DONE 2026-12-20, `expressions.zap:shift-there-and-back`) `(1 << 100) >> 99` is 0 instead of 2: shift counts of constants are cut at 64, the reference says that `<<` is exact

- [x] (DONE 2026-12-20, reference corrected, `arrays.zap:index-with-a-carry`) The reference says that an index is computed in the width of its operands; the compiler computes it in 16 bits like the offset of a pointer (`far[b3 + 150 - 1]` with b3 = 200 is far[349]). 16 bits are right, as in C: correct the reference

- [x] (DONE 2026-12-20, `declarations.zap:name-of-an-enum-as-a-type`) The name of an enum is a type only for fields of structs (`Mode m` as a variable or parameter: "Unknown type"); in C it is one everywhere

- [x] (DONE 2026-12-20, documented, cases in arrays, declarations, directives, calls) Not documented: the name of an array is its address (`a^`, `a + 1`, `p = a`), the address can also stand behind the initializer (`byte x = 5 @40002`), the symbols `6502` / `65C02`, the byte order mark of UTF-8, `byte memory[65536] @0`, what a constant expression with a negative result of `~` is (`~5 * 5` is -30, the bits of the width), what a default value that calls its own function is

Contradictions and gaps in the documentation:

- [x] (DONE 2026-12-20) volatile: "in source order", but the order inside of an expression is not defined; `#EXPORT`: "accepted for compatibility" and "use it if you want the symbol to be visible"; enum values: "0-255" and "negative constants are accepted everywhere"; KNOWN_LIMITATIONS: "8-slot math stack", "Math stack overflow" (the limit is 16 waiting values, another message); grammar: only one unary operator, array parameters with a size, any expression as a statement, the rule for `^`
- [x] (DONE 2026-12-20) not documented: the value of the loop variable behind `for`, the copy of arrays `a = b`, `p[i]` as `(p + i)^`, array and `const` parameters, operators of the same strength from left to right, line ends do not matter, a field with an address (`byte x @$2000` in a struct)

- [x] (DONE 2026-12-26, parts 9 to 12: the files are measured whole, every fault is noticed or in harmless.lst) Places found by planted faults that no test checks (2026-12-20), besides the list of `measure.py faults`: a bound `to ps[i].n` with a struct pointer (`LoopCodegen._stable`), the upper limit of a loop that counts down (`_for_range`, `rng.top`), the range of a branch (`_branch_threading`, `displacement`), a store in front of the read of a volatile variable (`regopt._live_before`), `a[f()] += b[i]` when f changes b (`compound_assign.value_of`) (steps 12, 14, 15)
- [x] (decided 2026-12-26: no, a pointer that follows a WORD step has to be computed again as for any other sum, nothing is saved) (the dead block in `CodeGen._gen_assign` is removed, 2026-12-20) `LoopCodegen._step_of` allows only a BYTE variable as a step, a WORD one gives correct and not slower code in all tests: allow it?
- [x] (DONE before step 11, checked 2026-12-21: "Constant value 4294967296 (0x100000000) does not fit in LONG", `expressions.zap` has the comparison) Constant arithmetic above 32 bits in a comparison: `if l == $FFFFFFFF + 1` compares with the low 32 bits (true for l = 0) (step 11)
- [x] Numbers with leading zeros (`007`) end with a Python exception: "1:1: error: ValueError: invalid literal for int() with base 0". They are decimal — DONE 2026-12-20 (pass/394)
- [x] `a%10`, `low(w)%10`, `m[0]%10` without spaces are an error, `%10` is taken as a binary number also behind an operand; `a%2` works (the general form of the item about `a %10`) — DONE 2026-12-20 (pass/394)
- [x] (DONE 2026-12-25: the nodes ExprInit and StringInit are gone, ARR-20, `initializers.zap:text-as-the-initial-value-of-a-pointer`) (found
    2026-12-25 by check_damage.py) `byte ^p = "hello"` and `word w = "hello"` are errors ("String initializer for scalar"), though
    `p = "hello"`, parameters and lists for pointers take the address of a text, as in C
- [x] (DONE 2026-12-25: `_needs_value(sym, at_start)`, STATIC-7, 4 cases in `declarations.zap`, also in the interpreter) (found 2026-12-25 by
    check_damage.py) `static byte s = q` with a parameter or another local variable is accepted: the initializer runs at the start of the
    program and reads memory that nobody has written. The interpreter accepts `static byte s = s`, the compiler does not
- [x] (DONE 2026-12-25: `module_names.new_name()`, `ast_walker.all_names()`, 2 cases in `interrupts.zap`) (found 2026-12-25 by check_damage.py) A
    call of `scaled__tick()` without such a routine calls the copy that #COPY made of SCALED for TICK; with a variable of this name ca65
    reports a double label. The name of a copy counted only the routines, not all names of the program
- [x] (DONE 2026-12-25: at most 1024 bits, CONST-11, 4 cases in `values.zap`) (found 2026-12-25 by check_damage.py) `1 << 60 << 14300` ends with a ValueError of Python (a number with more
    than 4300 digits cannot be printed) in nearly every place of a constant; a shift by more than 65536 was cut without a message
- [x] (DONE 2026-12-25: `_parse_object()`, the address of a text is known to `_analyse_pointer()`, PTR-15) (found 2026-12-25 by check_damage.py) `"0123456789ABCDEF"[n]` and `"abc"^` are rejected ("Expected identifier or '(' in assignment target"),
    though grammar.ebnf has a string as a primary atom of a postfix expression and C allows it; `("abc")[n]` works
- [ ] The optimiser needs a round for every known condition of a chain (found 2026-12-25): a LONG sum of 250 variables whose values are all
    known takes 47 s with `-O1` (100 terms 3 s, unknown values 0.7 s); `BCC` over an `INC` whose carry is known ends the values of a pass
- [ ] The optimiser still analyses the whole program in every round (13 s for 876 lines). When it matters: analyse only the routines that changed, the summaries of the others stay valid
- [x] (DONE 2026-12-20) The simulator does not count the extra cycles of taken branches and page crossings (its README says so), so cycles are only comparable between versions of the same program. **Decided by the user 2026-12-20: count them**, before step 4 records cycles. Checked with the SingleStepTests by Tom Harte (3 610 000 cases). The simulator has to be committed and installed by the user (`make_dist.sh`); the suite passes with both versions
- [x] (DONE 2026-12-20, `tests/cases/initializers.zap`) **`byte text[6] = "Hi"` does not fill the rest of a variable with 0**, as the reference says (constants do). Found 2026-12-20 by the new runner, which fills the memory with random bytes; the simulator starts with zeros, so no test noticed it. All old tests were run once with random memory and a check of reads before the first write: 236 variables get no value from the test itself, no temporary of the compiler is concerned
- [x] (DONE 2026-12-20) The cycles per byte of `memcpy` and `memset` in docs/STDLIB.md were measured without the cycles of taken branches: measure again with the new simulator (found 2026-12-20)

Found while writing the reference interpreter, part 2 (step 7, from 2026-12-21):

- [x] (DONE 2026-12-21: the interpreter checks DECL-13 and the rules of handlers; how long a struct can wait is a limit of the compiler, `OUTSIDE` in check_reference.py) The interpreter accepts what the compiler rejects (the 5 differences at the end of step 6): a struct argument with more than 64 bytes that waits for a call of the same routine (`calls.zap:too-long-struct-waits`, EXPR-23), a local read in its own initializer (`fail/034`, DECL-13), a handler with parameters (`fail/174`, IRQ-4), a function as a handler (`fail/175`, IRQ-6), `#copy` on a handler (`fail/205`, IRQ-16)

- [x] (DONE 2026-12-21, `expressions.zap:sizeof-of-a-pointer`, `sizeof-of-an-array-of-structs`, test 159 checks a variable instead) **`sizeof(p)` with a pointer to a struct gives the size of the struct** (`pass/159`, check 4); FN-6 and the reference allow only a struct type or a variable of this type, and in C it would be the size of the pointer: an error. The same for an array of structs

- [x] (DONE 2026-12-21, `statements.zap:switch-without-cases`; the old test is deleted) **`switch x` without `case` and `default` is an error** ("SWITCH requires at least one CASE or DEFAULT", `fail/switch-no-case-error`); the grammar allows it (`{ switch_clause }`), and so does C: the value is evaluated, nothing else happens

- [x] (DONE 2026-12-21, `directives.zap:include-inside-a-routine`, `check_directives.py`) **`.include` inside of a routine is accepted** (`directives.zap:behind-a-statement`), its declarations become global; the grammar has `include_decl` only among the declarations, and `.incbin` and `.module` are errors there already: an error

- [x] (DONE 2026-12-21, `expressions.zap:parenthesis-behind-an-element-in-one-line`) **`b = a[0] (p + 1)^ = 5` in one line is an error** ("Expected identifier or '(' in assignment target"; random programs with control flow, seeds 34, 60, 76, 100): a `(` in the line of a name is taken as a call also behind `a[0]` or `f(1)`, a call of `a`; LEX-13: the `(` of a call follows the name

- [x] (DONE 2026-12-21) The interpreter takes `^` behind `(257)` as the exclusive or, like behind the number 257 (seed 88): LEX-14 and the grammar mean a number literal, the compiler dereferences `(-(257) ^ -200)`; and a loop without end in a called routine stopped the generator (the line was not one of main())

- [x] (DONE 2026-12-21: `_emit_cond_branch` and `_negate_condition` ask `const_is_true()`, `expressions.zap:complement-of-a-constant-as-a-condition`) **`w && ~$FFFF` is true** (random program, seed 1309: `if (make(…).y && ~($FFFFFFFF))`): the complement of a constant is 0 in the bits of its operands (CONST-12), alone it is false, behind `&&` true; also `b && ~$FF`

- [ ] Limits of the interpreter (step 9 and later): MOD-10 is not followed (in files that include each other the types of both are known
in both); an address put together from its bytes (`lows[0] + (highs[0] << 8)`, `pass/368`) is "undefined" although it is the address again

- [x] (DONE 2026-12-21) The interpreter took `!(b2) (pw - 0)^ = …` as a call of `b2`: a parenthesized name is no name for a call (random programs, seeds 5507, 5574)

Found in step 8 (lexer and numbers, from 2026-12-21):

- [x] (DONE 2026-12-21, `lexer.zap:octal-escapes`) **`'\012'` is an error** ("Expected closing quote"): `\0` is read as the zero byte, the reference says `\OOO` has 1 to 3 octal digits (`\012` is 10, as in C); in a string `"\0123"` gives 0, '1', '2', '3'
- [x] (DONE 2026-12-21, `lexer.zap:character-above-127-in-a-character-literal`) **`'é'` is accepted** (its code point, 233 or more): CHAR-9 forbids characters above 127 in character literals, too
- [x] (DONE 2026-12-21, CHAR-10, `lexer.zap:line-end-inside-of-a-string` and three more) **A line end inside of a string is accepted** (the string goes on in the next line): as in C an error; the reference says nothing (LEX-13 lists what ends with the line)
- [x] (DONE 2026-12-21, also in the interpreter, `lexer.zap:number-with-many-digits`) **A decimal number with more than 4300 digits ends with a Python exception** (ValueError of `int()`), instead of "does not fit in 32 bits"

- [x] (DONE 2026-12-21, ASM-6, `lexer.zap:text-behind-asm`; the interpreter rejected it one line later) **Text behind `#asm` in the line of the routine is ignored**: `proc f() #asm xyz` is accepted, `#asm #` as well (the tokenizer skips every other character up to the end of the line); the interpreter rejects it
- [x] (DONE 2026-12-21) Dead code in the tokenizer (found by the coverage of the cases): `TOK_PTR` and `TOK_SQB` are never made (`^`, `[`, `]` are `TOK_OP`), the parser asks for them in 10 places; "Binary digit expected" behind `%` cannot happen (a 0 or 1 is checked before); `_emit()` without a value

- [x] (DONE 2026-12-21, LEX-15, `lexer.zap:routine-without-end-at-the-end-of-a-file`; fail/039, 042, 043 expect the new text) A routine that is open at the end of the file gave "Expected identifier or '(' in assignment target"; now "Expected END, got end of file"

Found in step 9 (preprocessor, modules, command line, from 2026-12-21):

- [x] (DONE 2026-12-21: documented as MOD-11, the interpreter follows it, `modules.zap:type-of-a-module-beside-this-one`) **The types of a file are known only in the files that include it**: a module cannot use the struct of a module that the program includes next to it (`SC t` in a.zap with SC in c.zap, both included by main), variables and routines are known everywhere. The reference says only that files which include each other do not know the types of the other one (MOD-10): document the rule (MOD-11), the interpreter knows all types everywhere
- [x] (DONE 2026-12-21: `parse_stmt()`, fail/008, 024, 030, 032 report `then` / `DO` as an unknown type in their own line) **An unknown type in a local declaration gives "Expected '=', got identifier"** at the variable (`Foo f`, also in one file); the reference promises "Unknown type": two names at the beginning of a statement can only be a declaration

- [x] (DONE 2026-12-21: `emit_incbin()` puts them between the markers of a user block, `directives.zap:incbin-between-routines`) **With -O1 the bytes of `.incbin` between routines are removed** (behind the `RTS` of the routine in front of it, as unreachable code); DIR-8: they are part of the program

- [x] (DONE 2026-12-21: reference, KNOWN_LIMITATIONS, PTR-14, PROG-3 corrected, `modules.zap:pointers-beyond-the-zero-page`) **The documentation contradicts itself about pointers in the zero page**: the reference ("Pointer Constraints": always in the zero page), KNOWN_LIMITATIONS and the rules PTR-14 and PROG-3 (too many pointers are an error) against ADVANCED_TOPICS and the compiler: a pointer that does not fit goes to BSS and is copied to `__TMP0` for every access; only `#ZP` variables and local scalars that do not fit are an error

- [x] (DONE 2026-12-21 in `module_system.py` and `compiler.py`; the maps are gone, see the next item) **Dead code for line numbers** (found by planted faults, half of the 459 that survive in the files of step 9): the preprocessor keeps removed lines as empty ones, so `orig_line_map` / `cleaned_line_map` is the identity, but `module_system.py` and `compiler.py` map every error position through it, with many defensive conditions

- [x] (DONE 2026-12-22: removed in sema_shared.py, compiler_pipeline.py, codegen_expr.py and errors.py; `print_error()` has no source parameter) The readers of the removed line maps are dead code now: `map_debug_line()`, `attach_source_text()` and the map in `map_stmt_info()` (sema_shared.py), the copies in `sema_func.py` and `sema_proc.py`, `_map_debug_line()` in `compiler_pipeline.py`, `_line_mapped` and `source_text` of the errors (`print_error()` never prints the source) (steps 11 and 13)

- [x] (DONE 2026-12-21: `module_system.read_source()`, `tests/check_cli.py`) **A source file that is not UTF-8 gives "UnicodeDecodeError: 'utf-8' codec can't decode byte 0xe9 …" at 1:1** (the class of a Python exception); PROG-9: the source is UTF-8, the message should name the place of the byte
- [x] (DONE 2026-12-21: removed) `compiler.compile_source()` is used nowhere (dead code, found by planted faults)

- [x] (DONE 2026-12-21, `modules.zap:configuration-with-a-symbol`, `…-with-a-sum-of-three`) **A start of the zero page that ld65 computes (`start = %S + 2`, `$80 + 2 + 2`) ends with a Python exception** (TypeError: the text of the value is used as a number); it is "Cannot resolve ZEROPAGE start address" now

- [x] (DONE 2026-12-21: removed, also the hidden include folder `work/lib`) **A file below `lib/NAME/` gets the symbol NAME defined while it is read** (`module_system.py`, twice): not documented, the library does not use it (lib/stdio.zap even gets the symbol `STDIO.ZAP`); a folder `lib/foo/` of a user would define FOO without being asked. Remove it, as C has no hidden symbols

- [x] (DONE 2026-12-21, `modules.zap:function-main-in-a-module`) A function `main` in a module was not MOD-2, only a conflict with the main() of the program (in the file of the program)

- [x] (DONE 2026-12-21: at most 1000 binary operators, "Expression has more than 1000 operators" at the expression, PROG-8, the reference interpreter knows it; the type check remembers its results, a sum of 1000 terms needs 11 s instead of 18 s) **A sum of 20 000 terms gives "Expression too long or nested too deeply" at 1:1** (a RecursionError in a left-deep tree); PROG-8 says that an expression can have any number of operands (step 11: fix it or state the limit, and give the place)

- [x] (DONE 2026-12-26: `modules.zap:names-of-a-module-checked-alone-that-others-can-use`) `program.exports` (module_system.build_program) is used only with `--module -O1`: names that unknown callers may use; no case shows what -O1 does differently for them (planted faults in the flag `visible` survive) (step 13). Part 6 (2026-12-23): with `--module` only what a constructor or #KEEP reaches stays, and -O1 assumes nothing at the entry of a routine from its callers, so the line changes no code today (harmless.lst); a case is possible only when the optimiser uses the values of the callers

Found in step 10 (declarations and initializers, from 2026-12-21):

- [x] (DONE 2026-12-21: "'V' is not a const", as ERROR_MESSAGES documents it, `declarations.zap:constant-with-a-variable-as-its-value`) **`const byte K = v` with a global variable v says "Undefined variable 'V'"**, at the name of the constant: v is defined, the value of a constant has to be a constant expression (CONST-8)

- [x] (DONE 2026-12-21, `structs.zap:field-of-an-unknown-type`) An unknown type of a struct field gave "Expected type in struct field, got identifier"; "Unknown type 'NOTHING'" as for variables (STRUCT-3)
- [x] (DONE 2026-12-21) The interpreter read asm blocks as raw text: ZAP conditions inside of them (BLOCK-3), `end` in one branch, conditions of ca65 and `asm end` in one line (cases of step 9 that were in "other line")

- [x] (DONE 2026-12-25: the text is "'N' is not a const" at the size, as for variables; `structs.zap:variable-as-the-size-of-an-array-field`) The size of an array field with a global variable says "Invalid array size in struct field 'A': Undefined variable 'N'" (the variable exists; the analyzer of structs has no debug maps to tell it from a missing name); "Unsupported field type" of structs and unions is never shown (the parser reports unknown types, enum names are replaced before), but it is raised for a field of a struct that is defined later, which the loop of `_analyze_global_decls()` tries again (step 14)

Planted faults of step 10 (543 of 723 noticed, 2026-12-21):

- [x] (DONE 2026-12-21) Dead code: the enum branches of the struct and union analyzers (`_enum_types` replaces enum names before), the branch of a self-referencing pointer (the same as every pointer), the field widths are computed twice (struct and union), `StructFieldInfo.width` and `StructRegistry.is_union` are not used, `Symbol.array_len` duplicates `array_dims`, `_attach_decl_error_context` reads line maps that nobody writes, `getattr` of fields that every Declaration has, `hasattr(_enums)`
- [x] (DONE 2026-12-21) Without a case: rows of `[]` in a 2-dimensional array, a union with a scalar value, the size of a variable in SIZEOF of a constant, a dimension of 1, a union of 255 bytes, a string for `byte ^p[]` and for `[][3]`, a list for a pointer to a struct, an undefined name as the value of a constant, #RD / #WR without PORT, the width of `~k` in an enum value, a private enum of another module behind `E.X`, a local struct named like a type in SIZEOF
- [x] (DONE 2026-12-21: `_analyze_global_decls()` analyses the global variables in the loop of the constants, `declarations.zap:size-of-variables-in-constants`) **`const byte N = sizeof(g)` with a global struct variable g says "'G' is not a defined struct"** (FN-6: a variable works in constant expressions): scalar constants are analysed before the global variables exist; `sizeof(b)` of a byte variable says the same instead of "SIZEOF expects a struct type"
- [x] (DONE 2026-12-21, as in C: an error, the interpreter changed, ARR-3 / ARR-19 documented) `byte a[][3] = "ab"` is "Array size required" although `byte a[2][3] = "ab"` is allowed, the interpreter counted the rows; `{"ab", {"c", "d"}}` for a `byte cube[2][2][3]` (a string as a block of rows) was accepted by the interpreter
- [x] (DONE 2026-12-26, parts 9 to 12: the files are measured whole, every fault is noticed or in harmless.lst) Survivors of step 10 that belong to later steps: the flags of ports and port structs in `_analyze_declarator()` (step 15), the
    defaults of `Symbol.zp_priority` and `Symbol.in_zeropage` for symbols that the compiler makes (step 15), `FuncTable.defines()` and the
    `::name` lookup of default values in `ScopedSymbolTable` (step 13)
- [x] (DONE 2026-12-21: `subst_const()` replaces SIZEOF() and LOW/HIGH/LOWW/HIGHW() of constants by their values, `expressions.zap:constant-with-sizeof-and-a-wide-divisor`) **Random program `check_reference.py --random 1 --seed 2323`: variant default only, BA[2] is $03, the interpreter says $00**, in the
    statement `spot((Place.NEAR >> 7))^ = ((sizeof(p1) / ($80000000 | 1)) % ((l4 << 7) | 1))` inside of a repeat loop; also with the
    compiler of commit aafa0be4, so not from step 10. Reduced: `r = sizeof(p1) / $80000001` with a BYTE r is 3 in all variants (0 with a
    LONG target or with `3` instead of sizeof): the constant is evaluated in the width of the target, $80000001 is cut to $01 (CONST-13)
- [x] (DONE 2026-12-25, part 8: files of other cases stayed in the folder of a program; every program has an empty one now) `measure.py faults` gave different numbers for the same sources (444 of 480 with harmless 8, 467 of 487 with harmless 1, 472 of 489)
    after a run beside `make tests` had built its reference: delete `tests/measure/out/reference.pickle` then; find out why the number of
    faults and the harmless ones change between runs (never run the measuring tool beside other tests). Seen again in step 15:
    `interrupts.py` 113 of 130 noticed, after a change of `routine_copies.py` / `write_analysis.py` 106 of 130 (twice, alone), although
    the code of the interrupt cases is the same; faults like the size of MATH_STACK in TEMPS went from noticed to "nothing changed"
- [x] (DONE 2026-12-21: `check_stored_value()` type-checks every value, `expressions.zap:low-word-of-a-small-constant-as-an-argument`) `loww(7)` as an argument or in an initializer was rejected only by the code generator ("LOWW() requires a LONG argument"); after `subst_const()` folded it, not at all (random programs 3003 … 3288)
- [x] (DONE 2026-12-21: `_check_value()` of conditions and bounds, `expressions.zap:constant-condition-above-32-bits`) `if ($FFFFFFFF * 100) >> 1` was accepted, a constant part has at most 32 bits (EXPR-8, random program 3084)
- [x] (DONE 2026-12-22: `const_literal()` and `subst_const()` know constant pointers (`pointee_of_constant()`), `pointers.zap:constant-pointer-moves-by-elements`, `data-behind-a-constant-pointer`, `constant-pointers-in-a-list`) **`SCREEN + 1` with `const word ^SCREEN = $0400` is $0401** (PTR-3: a pointer moves by elements, $0402; the interpreter agrees):
    a constant pointer is folded as a number in several places (`subst_const()`, `_try_eval_const()`); case for step 14:
    `const word ^SCREEN = $0400` / `q = SCREEN + 1` expects $0402. Checked in step 14: also `SCREEN + i` with a variable,
    `SCREEN - 2`, `const word ^ROW2 = SCREEN + 40`, a pointer to a struct and `(SCREEN + 1) + 1` move by bytes; the difference
    of two constant pointers is not divided by the size of the element
- [x] (DONE 2026-12-22: `array_field_addresses()` writes `@st.a` for an array field in a value place, in bodies, locals and global initializers; `ExprTypeChecker.is_array_field()`; ARR-23; `arrays.zap:array-field-as-an-address` and two more) **`st.a == p` with an array field `st.a` reads the bytes of `st`** instead of comparing the address of the field (the interpreter: 1)
    (also `p = st.a` and `w = st.a` copy the bytes of the field; the type check and every value path of the code generator have to
    treat an array field like the name of an array, best by one pass that writes `@st.a`; case for step 14: `S st` with `byte a[2]`,
    `p = @st`, `same = st.a == p` expects 1)
- [x] (DONE 2026-12-22: the parser makes `(e)[i]` into `(e + i)^` (PTR-15), in expressions and targets; `pointers.zap:index-behind-a-computed-address`) `(p + 1)[1]` is rejected by the parser ("Expected identifier or '(' in assignment target"); the interpreter and C allow an index behind
    any address in parentheses (step 14); `_array_shape()` has a branch for it
- [x] (DONE 2026-12-26, parts 9 to 12: the files are measured whole, every fault is noticed or in harmless.lst) Survivors of `sema_expr.py` that belong to later steps (362 of 396 noticed, 2026-12-21): the read checks of port fields and of
    `ptr^.field` of a port (step 15), the visibility of a private routine behind `@` (`_check_routine_visible`, step 13), the branch of
    `_array_shape()` for an index behind another address (step 14); some `and` / `or` operands that the invariants make redundant
    (constant parts above 32 bits in `_operands()` / `_arithmetic_type()`, `f()[i]`, the operands of the struct comparison)
- [x] (DONE 2026-12-27, parts 9 to 12: every file is measured whole, every fault is noticed or in harmless.lst) **`codegen_expr.py` with the cases alone: 188 of 293 planted faults noticed (sample of `faults --count 300`, seed 1, 2026-12-21)**,
    215 of 293 with the generated programs of `tests/programs` (25 not run, 39 change nothing); before: 39 faults in code that no case ran:
    MATH_STACK with words, step assignments, struct copies of a few bytes, DIV8_16 / NEG16 routines, the zero page of structs and
    pointers in `gen_vars_block`, splitting an index, wide comparisons where the high bytes decide, indexed stores from MATH0, shift
    loops with a 16-bit result, register arguments in X / Y, switch selectors in memory. Cases for them are needed before step 19 (the
    older tests may only go when the cases notice everything they notice)
- [x] (DONE 2026-12-21: the parser keeps a second `default` as a case of its own, `statements.zap:two-defaults`) Two `default` without a statement between them were merged into one and accepted (SWITCH-6; the interpreter rejects them)
- [x] (DONE 2026-12-21: `_Exits.breakable / continuable` in sema, `statements.zap:break-in-a-routine-nobody-calls`) `break` and `continue` outside of a loop were reported only by the code generator: accepted in a routine that nobody calls (WHILE-5)
- [x] (DONE 2026-12-26, parts 9 to 12: the files are measured whole, every fault is noticed or in harmless.lst) **`codegen_loops.py` with the cases alone: 700 of 1560 planted faults noticed (2026-12-21)**: 593 change nothing in the code of the
    cases, 248 are in code that no case runs (the planner of hidden pointers and offsets, the ranges of counters, the last page). Its
    correctness and its quality are checked by loopfuzz.py, loopmix.py and check_loops.py, which the measuring tool does not count.
    Decided by the user 2026-12-21: a fixed choice of generated programs counts (`tests/programs`, judged by the interpreter, part of
    `--suite cases`): 857 of 1560 noticed with them; the rest needs cases (step 12, before step 19).
    Later the same day: 1038 with 26 planner cases, 1066 with 249 programs (loopmix.py included), 1118 of 1555 with 10 more cases
    (every line runs now; 314 change nothing, 123 change the code without a wrong result: classify them)
    End of step 12 (2026-12-22): **1267 of 1517 noticed**, 54 equivalent in harmless.lst, none changes the code unnoticed; **250 change
    nothing** in the code of the cases and programs. Left for later (before step 19): `_for_range` 26 (the ranges of counters with
    negative or variable ends), `_known_location` 18, `_serves` 16, `_in_expr` 14, `location` 12, `gen_for` 12, `_stable` 11
    (`address`), `_is_free` 11, `_cannot_wrap` 10, `_without_index` 9, `_value_bytes` 8, `_use_offsets` 8, `_sum_width` /
    `_store_address` / `_split` / `_plan_loop` 7, `_step_of` / `_high_operand` 6, 55 in 22 more functions: limits that no case reaches
    (write a case) or conditions that the callers make redundant (prove it, then harmless.lst or remove)
- [x] (DONE 2026-12-22: recorded with `measure.py metrics --suite cases --accept`; 91 of the 123 survivors are noticed with them) The 249 programs of `tests/programs` have no size and speed in `tests/metrics.lst` (they came after the last `make metrics ACCEPT=1`):
    a planted fault that makes their code larger or slower is counted as "code changed" (part of the 123 survivors in `codegen_loops.py`)
- [x] (DONE 2026-12-22: `split_index(…, last)` checks the offset of the last element plus -c × scale, `loops.zap:negative-constant-in-the-index-of-a-small-array`, `…-at-the-end-of-a-small-array`) **Wrong element of a small 2-D array** (found in step 12 while classifying the survivors of `split_index()`): `byte m[12][20]`,
    `j = 19`, `for i = 3 to 13` / `s += m[i - 3][j]` gives a wrong sum. `split_index()` moves `-3` into the constant offset and checks
    only `i * 20 < 256`, but the offset `i * 20 + j` of several variable indices is computed in 8 bits and passes 255 (12 * 20 + 19)
- [x] (DONE 2026-12-22: lines of the files of the cases are replaced, all others kept) `run_cases.py --accept` removes every line of `tests/metrics.lst` with a `:` that is no case, also the `programs:` lines that
    `make metrics ACCEPT=1` wrote (found in step 12): keep everything that does not belong to a file of the cases
- [x] (DONE 2026-12-22: `_known_location()` and the fixed pages of `_use_offsets()` are not used when the offset passes $FF00, a pointer wraps with the sum; `loops.zap:index-that-wraps-at-16-bits-in-a-small-array`) **Range error of ld65 for an index that wraps at 16 bits** (found in step 12): `word i`, `for i = 65530 to 65535` /
    `s += bb[i + 6]` with a small array gives `LDA _BB+65286,Y`: `_known_location()` adds 256 × the constant high byte of i to the
    offset without wrapping it to 16 bits (EXPR-5: the index is computed modulo 2^16, so the element is bb[0 … 4])
- [x] (DONE 2026-12-22: cases `counter-behind-a-loop-that-does-not-run`, `word-counter-with-a-byte-end`, `counter-up-to-a-wider-end`,
    `offsets-of-two-variables-with-the-same-scale`, `word-index-that-goes-down-by-more-than-a-page`, the volatile row waits; the
    equivalent ones are in `tests/measure/harmless.lst`) Faults of `codegen_loops.py` that change the code without a wrong result
    (step 12, 18 of 1562):
  - `_gen_countdown()` keeps `i = start` when the setup counts from the end (`for i = 0 to n` with a body that does not read i):
      not superfluous, the test at the entry skips a loop that does not run and i keeps the start (FOR-10); only the older test 354
      had such a loop
  - `split_index()` checks `rng.top + c < 256` for c >= 0: stricter than needed, it serves BYTE indices only (i + c < 2^16)
  - `rng.high` of a WORD counter with BYTE bounds (`for i = 0 to n`, `for i = n to 0 step -1`), the end test of a WORD counter
      with a LONG end, offsets of two variables with the same scale, `i -= 260` behind a hidden pointer: no case
  - `volatile-row-changed-by-an-interrupt` is interrupted before the loop (the IRQ waits for CLI): let the loop wait for it
- [x] (DONE 2026-12-22: one `_same_index()` for both, `loops.zap:same-element-on-both-sides-next-to-a-hidden-pointer`, loopmix-216 54 bytes shorter) **Same index compared by identity** (found in step 12, the last two survivors of `split_index()` that change the code):
    `_place_operands()` takes two indices as one only when they are the same object, `_setup_wide_indices()` also when they are the
    same ordinary variable. `ws[b] = ws[b] - wb[b + d]` in a FOR loop (wb behind a hidden pointer) needs one index for both `ws[b]`,
    but the two `b` are different objects: no byte-wise code, a value in TMP1 and on the stack (tests/programs/loopmix-216). A planted
    fault that makes `split_index()` return the counter object also for a plain index gives better code. One comparison for both
- [x] (DONE 2026-12-22: `check_param_value_width()` compares a pointer parameter as 16 bits, also a pointer to a struct; message "cannot pass LONG to pointer parameter", `calls.zap:long-argument-for-a-pointer-parameter`, `…-default-value-for-a-pointer-to-a-struct`) **A LONG argument for a pointer parameter is accepted** (found in step 13 by a planted fault in `check_param_value_width()`):
    `proc f(byte ^p)` / `f(l)` with a `long l` passes the low word without a message; CALL-6 (an argument is not wider than its
    parameter) and the interpreter reject it. The check returns for every pointer parameter before it compares the widths; the
    same for default values of pointer parameters
- [x] (DONE 2026-12-22: `is_considered_initialized()`; `check_uninitialized()` asks `find_enum()` for `E.MEMBER` like the type check, so a local pointer named like an enum is not read; `declarations.zap:uninitialized-pointer-in-front-of-a-field`) **An uninitialized local pointer to a struct can be read** (found in step 13 with the cases for DECL-11): `Pt ^p` / `r = p^.x`
    is accepted, the interpreter rejects it (DECL-11). `is_considered_initialized()` counts every symbol with a struct type as
    initialized, also a pointer to a struct (DECL-12 means struct variables)
- [x] (DECIDED 2026-12-22: kept, the older test fail/034 expects "Undefined variable 'C'" for `byte c = a + b + c`; rejected as in C, only the wording differs; the unreachable strict mode of `check_uninitialized()` is removed, `declarations.zap:local-in-its-own-initializer`) `byte b = b + 1` in a routine says "Undefined variable 'B'" (found in step 13): the initializer of a local is checked before
    the local is defined, so the check of DECL-13 in `build_init_set()` (strict) is never reached. As in C the name is known in its
    own initializer and has no value there yet: "Use of uninitialized variable 'B'", as the interpreter says
- [x] (DONE 2026-12-22: "a hidden variable of a FOR loop", `calls.zap:recursion-needs-only-the-bound-of-a-loop`) The recursion warning names an internal variable when only it is needed behind the call (found in step 13):
    `for g = 0 to limit` with a global g and a bound that the body changes says "overwrites FOR_END_1 of 'WALK'"
- [x] (DONE 2026-12-22: cases in `declarations.zap`, `statements.zap`, `loops.zap`; the redundant checks removed, `build_init_set()` and `_initializer_exprs()` simplified, one formula for the passes of FOR-7) Gaps of the checks of routine bodies (found in step 13, survivors of `sema_shared.py`): no case reads an uninitialized local
    in the condition of IF / WHILE / REPEAT, the start, bound or step of FOR, the selector of SWITCH, the index of a target, a
    unary operand, an element or field behind an uninitialized pointer, the argument of a function in an expression, the
    initializer of another local (DECL-11, DECL-13); no case has a path through BREAK or CONTINUE that skips an assignment
    (REPEAT, SWITCH); no error inside the body of WHILE or FOR; no CONTINUE outside of loops; no struct as a WHILE condition; no
    pointer to a struct as a SWITCH selector; FOR-7 has one case (steps, negative steps, word counters, unknown starts, BREAK
    and RETURN in IF, inner loops and SWITCH). Probably redundant: the checks of CASE labels besides `case_label_value()`, the
    type check of the start of FOR besides `_check_stored()`, `build_init_set()` skipping symbols of other routines, optional
    callbacks of `validate_body_exprs()`
- [x] (DONE 2026-12-26, parts 9 to 12: the files are measured whole, every fault is noticed or in harmless.lst) Survivors of `sema_shared.py` for later steps: the write and read checks of ports in assignments and FOR variables
    (`check_port_write()`, `read_check_enabled` of targets, the element of a port array in `get_base_ident()`; step 15), a variable
    with a fixed address that is not volatile changes the code without a failing case (`_analyze_declarator()`, VOL-6; step 15),
    `_const_storage()` and `_const_storage_of_address()` (writes through pointers to constants; step 14), `check_stored_value()`
    with struct literals and nested lists, `check_array_assignment()` with a pointer to a struct, `routine_operand()` and
    `_is_routine_address()` (`@routine` with an offset, in tables of other routines; step 14)
- [x] (DONE 2026-12-22: in memory are only constant arrays and structs, `pointers.zap:address-of-a-constant-pointer-to-a-struct`) **`@CW` of a constant pointer is accepted** (found in step 14, survivor of `sema_expr.py`): `const word ^CW = $0600` /
    `w = @CW` compiles; a named constant has no address (ADDR-2), the interpreter rejects it. The check of `@` asked for the kind VALUE,
    a constant pointer has the kind ADDR
- [x] (DONE 2026-12-22: `_is_routine_address()` follows + - * / % & | ^ << >> and - ~, not comparisons, && / || and !; the interpreter treats - and ~ the same; TYPE-9 and ERROR_MESSAGES; `pointers.zap:computed-routine-address-in-a-byte`, `routine-address-on-the-right-of-an-operator`, `negated-routine-address-in-a-byte`, `truth-of-a-routine-address`) **A value computed from the address of a routine fits into a BYTE** (found in step 14, survivor of `_is_routine_address()`):
    `b = @helper * 2`, `@helper & 255`, `@helper >> 8`, `@helper - @main`, `-@helper` are accepted; only `@helper ± n` is
    rejected. The interpreter rejects them (TYPE-9), as in C no arithmetic but + and - with a function address exists. Decided as
    in C and the interpreter: every value computed from the address of a routine is an address, its bytes are taken with
    low() / high()
- [x] (DONE 2026-12-22: the instance is read-checked only for a field without a modifier, at its name as the older test fail/136 expects; `ports.zap:direction-of-an-instance`) **A field with #RD of a port struct cannot be read through an instance with #WR** (found in step 15 with the cases of PSTRUCT-3):
    `port struct Dev` / `byte B #RD`, `port Dev D2 @$0640 #WR`, `r = D2.B` says "Read from write-only port"; the reference says
    that a modifier of the field always wins over the direction of the instance, and the interpreter accepts it
- [x] (DONE 2026-12-22: one `port_access_allowed()` for reads and writes, `ports.zap:write-to-a-read-only-port-field-of-a-struct`, `read-of-a-write-only-port-field-of-a-struct`) **A port field with #RD or #WR in an ordinary struct is not checked** (found in step 15 with the cases of PSTRUCT-6):
    `struct Unit` / `port byte HW #RD`, `Unit u @$0660`, `u.HW = 1` is accepted (the interpreter: PSTRUCT-1); the checks of writes
    and reads look at the fields only when the instance is a port
- [x] (DONE 2026-12-22: `ast_walker.initializer_statements()` for `routine_copies._called()` and `WriteAnalysis._statements()`, also for the warning and the contexts of the handlers; `interrupts.zap:copy-for-a-call-in-an-initializer`, `shared-routine-called-in-an-initializer`) **A call in the initializer of a local is not seen by #COPY** (found in step 15, survivor of `routine_copies._called()`): it reads
    `decl.init`, but a declarator has `initializer`; `proc tick() #interrupt` / `word t = scaled(3, 7)` calls the original
    `_SCALED`, which the program calls as well: no copy, no warning (check also the calls that the warning counts)
- [x] (DONE 2026-12-26, parts 9 to 12: the files are measured whole, every fault is noticed or in harmless.lst) Survivors of step 15 (2026-12-22): `write_analysis.py` 79 of 138 noticed before the cases of handlers in assembler (`may_write()`
    with variables whose address is taken and recursive routines, `is_private()`, `unstable` / `seen_by_handlers`: a variable that a
    handler changes without `volatile` has no guarantee (ADVANCED_TOPICS), so a case could only test an optimisation; the loops with
    taken addresses and recursion still need cases), `interrupts.py` 106 of 130 (`private_labels()`, the sizes in TEMPS, `rename()`;
    see the variance of the measuring tool above), `asm_blocks.py` 20 of 22 (an unterminated block)

Found in step 17 (changes that must not change the result, 2026-12-22):

- [x] (DONE 2026-12-22: `_FOR_END_n`, `_FOR_STEP_n`, `_FOR_PTR_n`, `_FOR_OFS_n` from `symbols.for_temp_name()`; the other invented names
    start with `_` already (`_ONCE_n`, `__IRQn_…`, `__LVSLOT_n`) or are checked against the taken ones (copies `f__h`, private names
    `name__module`), except the return buffers (next item); `lexer.zap:names-of-hidden-variables-of-a-for-loop`)
    **A local named `for_end_1` is the hidden end variable of a FOR loop**: `new_for_var()` names the hidden variables `FOR_END_n` /
    `FOR_STEP_n`, which are valid names of the user; in `main` with `byte for_end_1 = 7` and `for i = 0 to g() step g() - 2` both are
    `_MAIN$FOR_END_1`, the loop overwrites the variable of the user. Hidden names must be impossible names (a name cannot start with `_`);
    check every other name that the compiler invents for the same fault
- [x] (DONE 2026-12-22: `_RETBUF_F`, label `__RETBUF_F` as ARCHITECTURE.md describes it; `lexer.zap:names-of-return-buffers`)
    **A global named `retbuf_f` is the return buffer of a struct function `f`** (found while checking the other invented names):
    `compiler_pipeline` defines `RETBUF_F` and reuses an existing symbol of that name, so `q = f(3)` overwrites the user's `retbuf_f`
- [x] (DONE 2026-12-22: not the compiler: without `-cfg` / `-ZPSTART` it may use all 256 bytes (documented), but the runners linked
    with `cfg/my_atari.cfg` (from $82) without telling it; `run_cases.case_flags()` passes `-cfg cfg/my_atari.cfg` to a case without
    its own zero page, also for check_reference.py; no size or speed changed; `modules.zap:more-variables-than-the-zero-page-holds`)
    **More global variables than the zero page holds are all put into it**: 140 used `byte` globals and a `word` give 142 bytes in the
    segment ZEROPAGE (126 free from $82), ld65 rejects the program ("Segment 'ZEROPAGE' overflows memory area 'ZP'"). Found by
    `check_invariance.py --change literals` (`statements:table-of-128-values`). The rest has to go into BSS (or an error with a place,
    never code that ld65 rejects)

Found in step 18 (damaged programs, `tests/check_damage.py --count 20`, 18 480 programs: no exception, no hang, every error with a
place, all accepted code assembled; 8 differences with the interpreter, 2026-12-22):

- [x] (DONE 2026-12-22: the compiler is right: the base type stands in front of the name (`enum word E`), a second name is the first member, LEX-13; the interpreter guessed a type from two names in one line, now only `byte` / `word` / `long` there; `enums.zap:members-in-the-line-of-the-name`)
    **`enum Light Light` is accepted**: a second name behind the name of an enum is its base type, which has to be `byte` or `word`
    (ENUM-1, ENUM-2); the compiler accepts any name there in silence (also `enum E E`)
- [x] (DONE 2026-12-22: `DeclarationAnalyzer` defines a local before its initializer is checked; `_reads_itself()` keeps the message of fail/034 for a scalar or pointer; a struct copies itself, `@w` is allowed; DECL-13 and the reference say it; 4 cases in `declarations.zap`)
    **A local variable is not visible in its own initializer**: with a global `c`, `byte c = c + 1` in a routine silently uses the
    global (the interpreter, as in C: the local, read before it has a value); `Pt s = s` copies the global struct. Without a global,
    `Pt s = s` is "Undefined variable 'S'" (as in C a struct copies itself; DECL-12: a local struct counts as initialized). Decided
    as in C: the local is visible from its own initializer on; a scalar read there keeps the message "Undefined variable 'C'" of the
    frozen fail/034 until step 19. The rule is in no document: write it down (DECL-3)
- [x] (DONE 2026-12-22: "FOR loop variable must be a number or a pointer" for an array or a struct, FOR-8 (+-); `loops.zap:array-as-the-variable-of-a-loop`, `struct-as-…`)
    **`for grid = 0 to 100` with an array `grid` is accepted** (FOR-8: the variable of a loop is a number or a pointer)
- [x] (DONE 2026-12-22: the compiler is right: ASSIGN-1, `w += img` is `w = w + img`, a number plus an address (PTR-6 forbids `p + q`, `*` …); the interpreter checks and executes it as `w + img` now, TYPE-9 for a byte; `statements.zap:address-added-to-a-word`, `…-to-a-byte`)
    **`w += img` with a word `w` and an array `img` is accepted**, the interpreter says PTR-6 ("a number is necessary, not byte ^"):
    check PTR-6 and what `w = w + img` and `w += @img` do in both
- [x] (DONE 2026-12-22: the old form `^byte p` exists in the compiler only for locals (the frozen pass/246 uses it); the interpreter allows it only there now; PTR-1 and the reference describe it; `pointers.zap:old-form-of-a-local-pointer`, `…-global-pointer`. Question for the user at step 19: drop the old form together with test 246?)
    **The interpreter accepts `byte p^` and `^ byte^p` as global declarations** (the compiler: "Expected declaration, PROC, FUNC,
    STRUCT, or UNION"): a `^` behind the name or in front of the type
With `--count 40 --seed 2` and `--seed 3` (73 700 programs):

- [x] (DONE 2026-12-22: "A pointer has no fields: write '^' in front of '.'" for a pointer variable and a pointer field; `structs.zap:field-behind-a-pointer-field-without-a-caret`, `…-variable-…`)
    **`first.next.n` with a pointer field `next` is accepted and reads wrong bytes** (26 or 28 instead of 2): a field behind a
    pointer needs `^` (STRUCT-8; the interpreter: "struct NODE ^ has no fields")
- [x] (DONE 2026-12-22: `_const_storage_of_address()` takes the name of a constant array as its address; `declarations.zap:write-through-the-name-of-a-constant-array`, `write-behind-…`)
    **`(KA + 1)^ = 0` with the name of a constant array is accepted** (CONST-5 forbids `(@KA + 1)^ = 0`; the name is the same
    address, ARR-23)
- [x] (DONE 2026-12-22: "Invalid character 'w' in number" at the character, as the interpreter, LEX-8 (+-); the frozen fail/068 and 113 keep their messages; `lexer.zap:letters-behind-a-number`, `digit-behind-a-binary-number`)
    **A number with letters directly behind it is accepted**: `0b101word w4 = 123` is read as `0b101` and a new declaration (as in
    C an error; the interpreter: LEX-8 "this character does not belong to the number"), also `…long`
- [x] (DONE 2026-12-22: "FOR step must be a number, not an address"; `loops.zap:address-as-a-step`)
    **An address as the step of a FOR loop is accepted**: `step w` with an array `w` (the interpreter: PTR-6, a number is necessary)
- [x] (DONE 2026-12-22: one `address_comparable()` for comparisons and FOR bounds: "Invalid pointer comparison", also a pointer up to a small number; FOR-9 (+-); `loops.zap:string-as-the-bound-of-a-byte`, `pointer-up-to-a-small-number`)
    **An address as the bound of a loop over a byte is accepted**: `for i = 0 to "x"` (PTR-10: a pointer is compared with pointers,
    words and 0)
- [x] (DONE 2026-12-22: checked as the expression and generated with its result dropped; a `peek()` nobody uses still reads (also with -O1); the interpreter checks and executes it as an expression; `calls.zap:built-in-functions-as-statements`, `peek-as-a-statement-reads`)
    **A built-in function as a statement is "Undefined function 'LOW'"** (also SIZEOF, PEEK): CALL-3 allows a call as a statement,
    its result is not used; the interpreter accepts it but ends with a KeyError when it executes it
- [x] (DONE 2026-12-22: the variable counts as initialized behind the start; FOR-6 and the reference say the order; `loops.zap:variable-of-the-loop-in-its-bound-and-step`, `local-variable-of-the-loop-in-its-bound`)
    **`for i = 0 to i` is "Use of uninitialized variable 'I'"**: the start is assigned before the bound is evaluated (both do so:
    `for i = 0 to i + 3` with i = 5 runs 3 times), so the bound and the step can read the variable of the loop
- [x] (DONE 2026-12-22: a union without fields (rejected before) gives no exception in its list)
    The interpreter ends with StopIteration for a union with a field `byte b[]` (no size) and a list for it
- [x] (DONE 2026-12-22: an element has the direction of its array in `check_port()`; `ports.zap:read-of-an-element-of-a-write-only-port-union`)
    The interpreter accepts reading an element of an array field of a `port union … #WR` (`r = dev.b[1]`); a scalar field is
    rejected (PSTRUCT-1)
- [x] (DONE 2026-12-22: a call in parentheses is no call statement; `calls.zap:call-in-parentheses-as-a-statement`)
    The interpreter accepts a statement in parentheses without `^`: `(low(r))` followed by `r = 2` (the compiler: "Expected '^'
    after parenthesized expression in assignment target")
- [x] (DONE 2026-12-22: "too large for the memory", not counted as a failure)
    `check_damage.py`: an ld65 error "overflows memory area" is a program that does not fit into the memory of the configuration
    (an array of 65 520 bytes is allowed, ARR-12), not a fault of the code: count it apart
- [x] (DONE 2026-12-22: the parser rejects them without `port` or `#PORT`, the interpreter, too; `ports.zap:direction-of-an-ordinary-union`, `…-struct`)
    **`#RD` / `#WR` behind the name of an ordinary struct or union are accepted** (found with the damaged case
    `ports:read-of-an-element-of-a-write-only-port-union`, `port` deleted): PORT-6 says they need `port`; the compiler ignores them in
    silence, the interpreter applies them to the fields
- [x] (DONE 2026-12-22) **Step 19**: the older tests are retired: their branches are reached and their noticed faults are noticed by
    cases and programs (see TEST_PLAN.md), `tests/pass`, `tests/fail` and `run_tests.py` are deleted
- [x] (DONE 2026-12-25: deleted, `measure.py metrics` and `measure.py faults` measure the same) `generated_tests/opt_audit/bench.py` and `rule_ablation.py` compile the older tests of `tests/pass` (their `.json` / `.ref`), which
    step 19 retires: measure with `measure.py metrics --compiler DIR` over the cases and programs instead (docs/ARCHITECTURE.md names
    rule_ablation.py)
- [x] (DONE in parts 8 to 12: asm_flow.py, interrupts.py and jumps.py measured whole, every fault noticed or in harmless.lst) Branches that only the older tests reached and no case reaches (step 19): `asm_flow.LoopPass._decided` (1016 -> 1062, test 258),
    `asm_flow.LoopPass._store_from` (1322, test 341), `interrupts.private_labels` (156, test 367), the tail call of
    `peephole_optimize()` with a comment between JSR and RTS (900 -> 901, test 305): find what reaches them, or prove them dead
- [x] (DONE 2026-12-22: a comment marks its code wrong only when it begins with such a word or contains ERROR, error:, ❌ or ✗) `generated_tests/docs/check_docs.py` counts the port struct of ZAP_LANGUAGE_REFERENCE.md:3309 as "ACCEPTED although documented as
    error": its comments say what would be a compile error, the declarations are right (the same at HEAD; the check should look for
    `ERROR` behind a statement, not for "error" in any comment)
- [x] (DONE 2026-12-26: `_gen_jump_table()` counts the tests of the chain, a range has 7 bytes, `statements.zap:range-of-a-case-instead-of-a-table`; a `switch` with 9 values in 5 tests
    is 7 bytes shorter and 6 % slower now) `_gen_jump_table()` compares a table with a chain of single values (4 bytes each), but `_case_ranges()` makes a chain of
    runs much shorter: `case 0` / `case 1` … `case 126` (one body) / `case 127` gives a table of 256 bytes instead of three tests
    (found in step 12; code size only, the result is right). Count the ranges in the cost first
- [x] (DONE 2026-12-21: the values are cut to the field in the program and the model, 936 programs ok; fuzz.py, irqfuzz.py, loopfuzz.py,
    switchcombo.py and the matrices write only fitting constants; 39 of its programs are now in `tests/programs`)
    `generated_tests/flow/loopmix.py` writes initial values that do not fit (`ta[21].x = 399` into a BYTE field, `ta[21].y = 104979`
    into a WORD): since constants are checked for their place, the compiler rejects every one of its programs and the matrix reports
    936 wrong programs (found in step 12, when its programs were to become part of `tests/programs`). Cut the values to the width of
    the field in the program and in the model; check the other generators for the same fault
- [x] (DONE 2026-12-21: both removed; make tests, check_loops.py, loopmix.py, loopfuzz.py and check_reference.py unchanged) Two checks of
    `codegen_loops.py` can never hold (found in step 12, their planted faults are never run): `_step_of()` returns
    None for a variable that is no counter, but all its callers pass one (`_writes()` gets the variables of `_index_variables()`
    and `_plan_small()`, which yield only counters; `_gen_step()` gets the variable of planned pointers or a counter of `gen_for`);
    `_in_call()` skips an argument None, but `_fill_default_args()` fills every omitted argument of a routine and the built-in
    functions reject an empty one. Remove both
- [x] (DONE 2026-12-22) **Step 20**: `make certify` (tests/certify.py) checks the conditions of chapter 2 of TEST_PLAN.md and runs the long matrices and
    random programs; the scripts of `generated_tests` end with status 1 when they find a failure (combo, storecombo, mulcombo,
    ptrcombo, switchcombo, memcheck, check_docs, check_messages); a nightly workflow runs it
- [x] (DONE 2026-12-22: `modules.zap:dead-code-is-not-in-the-program`, `…where-the-variables-are`, `…scalars-in-bss-when-the-zero-page-is-full`, `…only-instructions-of-the-6502`, `…optimisation-keeps-the-values`) Condition 1 of chapter 2 (step 20): PROG-1, PROG-2, PROG-6 and PROG-7 have no case for what they allow
- [x] (DONE 2026-12-22: 0 of 243; 17 + 4 cases, 2 checks of the command line, 26 asserts with the reason why the state cannot occur, one message in `messages.UNTESTABLE`: the RecursionError of Python) Condition 2 of chapter 2 (step 20): 49 of 271 messages are expected by no test (`measure.py messages`): a case for every message
    that a program can reach, an `assert` (or a message of the parser that is already reported elsewhere) for the others; prove
    each one unreachable before it becomes an `assert`
- [x] (DONE 2026-12-22: `_first_without_failed()`, `_needs()`; `structs.zap:struct-that-contains-itself`, `…structs-that-contain-each-other`, `…error-of-a-struct-inside-of-another-one`) **A struct with an error of its own is reported at the struct that contains it** (found in step 20 with the untested message
    "Unsupported field type"): `struct Aa / Bb b / end` + `struct Bb / byte x[0] / end` says "Unsupported field type 'BB' in struct"
    at `Aa` instead of the size error of `Bb`; a struct that contains itself (`struct Aa / Aa a / end`, also through another one)
    gets the same message. `_analyze_global_decls` reports the first item that failed, and `_check_circle` does not see the
    types of fields. Report the error of an item that waits for no other failed one, and a circle of structs as a circle (CONST-10)
- [x] (DONE 2026-12-22) `measure.py`: `version_of` still reads `tests/pass` and `tests/fail`, the docstring names the suite `old` (both gone in step 19)
- [x] (DONE 2026-12-22: `_reject_caret_before_type()` in declarations, fields, parameters, results and statements; interpreter `type_name()`; one spelling `byte ^p` in docs, library, generators, extension; messages show `BYTE ^`) **Remove the old pointer form `^byte p`** (decision of the user 2026-12-22): the compiler accepts it for local variables and
    for struct fields (the documentation and the interpreter know only locals), a global gives "Expected declaration …". One
    message in all three places, PTR-1, the reference, grammar.ebnf and the text of the VS Code extension (ai-completion.js
    describes pointers as `^byte`) follow; only the cases of PTR-1 use it (also nothing in the other projects of ~/src)
- [x] (DONE 2026-12-22: `run_cases.include_folders()` in check_damage, check_invariance and check_reference) **`-I` of a case for the interpreter is looked for in three ways** (found 2026-12-22 by the first full `make certify`, damage seed
    198005: `modules:memcpy-and-memset-of-the-library #2` "accepted by the compiler only", the interpreter: "the file string.zap does
    not exist"): `check_damage.interpreter()` and `check_invariance.interpret()` take `-I lib` inside the temporary folder,
    `check_reference.Program.folders` from the working folder, the compiler gets `runner.case_flags()` (the folder of the case when it
    is there, otherwise the working folder). One function of the runner for all of them
- [x] (DONE 2026-12-22: `outside_files()`, `Source.fixed`; 4511 changed programs instead of 4506) `check_invariance.py`: the changes `rename` and `long-names` also rename the names that a case uses from a file of the library
    (`memcpy` of lib/string.zap through `-I lib`): "Undefined function". Unnoticed until now, because the interpreter did not find
    the file (item above) and the case was left out as "the interpreter rejects the case". Names of files that a case includes from
    outside of it stay
- [x] (DONE 2026-12-27, parts 9 to 12: every file is measured whole, every fault is noticed or in harmless.lst) Condition 4 of chapter 2 (step 20): planted faults that no test notices. `make certify QUICK=1` (seed 198001, 40 faults): 31 of
    39 noticed, 7 "nothing changed" (asm_flow `_known_tests` 984, ast_walker `walk_stmt` 262, codegen `gen_vars_block` 3322,
    `_gen_low_arithmetic` 5896, `_emit_call_args` 7783, compiler_pipeline 1917, compound_assign `_Target.place` 62), 1 "not run"
    (codegen `_gen_assign` 7281). Second quick run (seed 198041): 34 of 40; not run: codegen `_is_plain_index_expr` 4672,
    `_gen_rshift` 6547, parser `parse_declaration` 831; nothing changed: codegen `_expr_may_read_indirectly` 705, codegen_loops
    `_for_range` 1055, compiler_pipeline `_liveness_block` 821. Every night another sample of 300: a case for each, or a proof
    that it changes nothing (harmless.lst). First full run (seed 198081, 300 faults): 251 of 297 noticed (85 %), not run 6,
    nothing changed 33, code changed 7, harmless 3; the list is in tests/measure/out/certify/faults.txt of that night
    Parts (the numbers of the commit messages, 12 in all, 2026-12-23): 1 samples and the 17 small files measured, 2 ast_walker and
    compound_assign, 3 write_analysis, 4 messages, text passes and one process, 5 the rest of the small files and the asmfuzz
    programs as a suite, 6 compiler_pipeline, 7 regopt, 8 asm_flow and asm_model, 9–12 codegen_expr.py in four parts
    Plan (user agreed 2026-12-22): the known faults of the three samples, then the files that were never measured one by one
    (`measure.py faults --count 0 FILE`), then compiler_pipeline, regopt, asm_flow and codegen_expr.py in parts. 20091 faults in all.
  - [x] (DONE 2026-12-23: removed) `_gen_math_routines()` and `_gen_copy_bytes16_routine()` add the temporaries of the runtime routines to `used_temps` after
      `gen_vars_block()` has placed them (the only reader besides `_measure_temporaries()`, which runs before): dead, a second copy of
      the table in `_detect_temp_usage()` (faults at codegen_expr 2705, 2707: nothing changed)
  - [x] (DONE 2026-12-23: `_target_is_byte()`, one test for `_gen_identifier` and `_byte_load_needs_x`) `_gen_identifier`: `hasattr(self.assign_target_type, 'base')` and `getattr(..., 'is_pointer', False)`: a SemType always has
      them (fault 3853: nothing changed)
  - [x] (DONE 2026-12-23: `arrays.zap:array-field-of-an-element-with-a-variable-index`) "not run": `_small_struct_field_access`
      (array field of an element of a small struct array, 4220)
  - [x] (DONE 2026-12-23: `declarations.zap:struct-declaration-behind-a-statement`, `…:local-keeps-its-value-during-a-call-from-an-asm-block`)
      parser 1629 (a struct declaration behind a statement), compiler_pipeline 667 (a call from an asm block keeps the locals of the caller)
  - [x] (DONE 2026-12-23: the test is gone, one return; the struct field return is needed in loops: `structs.zap:struct-fields-of-elements-copied-in-a-loop`; the read check cannot fail there, the base is no port: `_small_struct_size`) `_small_struct_field_access`: `if expr.is_deref: return None` changes nothing: every `^.` of the parser has a `DerefExpr` as
      its object, so the base is never `arr[i]` (away with it); `width not in (1, 2, 4)` is always false behind the tests of array and
      struct fields; the struct field return 4204 is never run (a struct field of an element as a value: is there such a use?)
  - [x] (DONE 2026-12-23: `structs.zap:unknown-field-behind-a-pointer-in-parentheses`) `(q)^.zz` in an expression reports an unknown field at the beginning of the statement (8:5), `q^.zz` and the target `(q)^.zz = 1`
      at the field: the `FieldAccess` of parser.py 1378 has no `filename` (the interpreter: 8:14); found by fault analysis 2026-12-23
  - [x] (DONE 2026-12-23: `port_place_allowed()` for reads and writes, interpreter `check_port`, 10 cases in ports.zap) The direction of a port field (`#RD` / `#WR`, PSTRUCT-1, PSTRUCT-6) is checked only for `instance.field` (and the read of
      `(p)^.f`, but not of `p^.f`): reads of a `#WR` field through `a[i].f`, `s.inner.f`, `p^.f`, `f().f` and writes to a `#RD` field
      through `s.inner.f`, `p^.f`, `(p)^.f` are accepted, though the reference says "read is a compile error" without a limit; the
      interpreter accepts them too (and `a[i].f = 1`). `check_port_write` looks for the field by name in the struct of the root
      variable: `w.u.mode = 1` is rejected when Wrap has a field `mode` with `#RD`, Unit.mode is an ordinary field (found by the faults
      of `_small_struct_field_access`, read_check_enabled, 2026-12-23). The direction of a field holds for every access; the direction
      of an instance holds where the instance is named. KNOWN_LIMITATIONS "Port Dereference Checks" says the opposite of what happens
  - [x] (DONE 2026-12-23: indices and pointers are checked as reads; `ports.zap:read-of-a-write-only-port-in-the-index-of-a-target*`, `read-of-a-field-of-a-write-only-instance` at 7:12) The type checker passes `read_check_enabled=False` of a target (or of the object of a field) to its indices and pointers:
      `a[WP] = 1`, `units[WP].mode = 1` and `r = units[WP].HW` read the `#WR` port WP without an error (the interpreter rejects them,
      PORT-5); an index and a pointer are always read. A direction error of a field without a modifier is reported at the name of
      the instance for a read (`r = P.DATA`: 8:9), at the field for a write and by the interpreter: one place, the field
  - [x] `FieldAccess.is_deref` was set by two paths of the parser only (not for `p^.f` in an expression) and is redundant with
      the DerefExpr object: removed (DONE 2026-12-23, together with the dead `through_pointer` of compound_assign)
  - [x] (DONE 2026-12-23: `_initializer_has_effect()` keeps such a local; `initializers.zap:unused-local-whose-initializer-calls-a-function`, DECL-9, reference, changelog) An unused local loses its initializer with the calls in it: `proc h()  byte m = g()` compiles to RTS, g() is never
      called (the interpreter calls it, as C does); also in a list `{g(), 0}` (found 2026-12-23 by a probe for initializer_exprs)
  - [x] (DONE 2026-12-23: bound and step count in every pass, PROG-2, `modules.zap:zero-page-for-the-step-of-a-loop`) The zero-page priority (`prioritize_for_zeropage`) does not count the step of a FOR loop, which is read like its start
  - [x] (DONE 2026-12-27, parts 9 to 12: every file is measured whole, every fault is noticed or in harmless.lst) Part 2 (2026-12-23): ast_walker and compound_assign checked fault by fault against the cases (with the recorded
      metrics), simplified, 15 harmless entries; the files are measured whole again at the end of the small files. Next:
      (write_analysis DONE 2026-12-23, part 3) errors, jump_threading, compiler, module_system, dce, preprocessor, sema_routine, label_cleanup,
      module_names, asm_blocks, symbols; asm_model with the optimiser suite
  - [x] (DONE 2026-12-23: `reset_warnings()`, check_cli `two-compilations-in-one-process`) State of one compilation leaks into the next one in the same process: `errors._warned` is never emptied (a second
      compilation prints no warning that the first one printed); `module_system` (loaded modules, include stack) and
      `module_names.internal_names` are emptied, but no test notices when they are not (every test compiles in a forked
      process): a check of the command line that compiles the same program twice in one process
  - [x] (DONE 2026-12-23: DCE before the pruning, `modules.zap:routine-that-only-dead-code-calls-is-not-in-the-program`) A routine that only dead branches call (`if 0`) stays in the program: `prune_unused` runs before `dce_block`, and the
      code generator removes the constant branches itself, so dce.py changes no code (its planted faults change nothing). Run
      DCE before the pruning (PROG-1), with a case
  - [x] (DONE 2026-12-25: `dce.live_statements()` computes the conditions, the generator has no branch of its own for them; `modules.zap:routine-that-only-a-false-named-constant-calls-is-not-in-the-program`) DCE sees only literal conditions: a routine called only in `if DEBUG` (a named constant 0) stays in the program, the
      code generator removes the branch later (PROG-1 holds for the statements); substitute the constants of conditions first
  - [x] (DONE 2026-12-25: at the argument, also `loww()` of no LONG) `low(s)` with a struct: the compiler reports at the call (7:5), the interpreter at the argument (7:9, FN-3); one place
  - [x] (DONE 2026-12-23, parts 2 to 5: measured again 1460 of 1593, the rest resolved) The 17 small files measured whole (2026-12-23): 1456 of 1777 noticed; survivors per file: asm_model 69, compound_assign 63,
      ast_walker 56, write_analysis 33, errors 26, jump_threading 20, compiler 12, module_system 10, dce 9, preprocessor 8,
      sema_routine 4, label_cleanup 4, module_names 3, asm_blocks 3, symbols 1
  - [x] (DONE 2026-12-23: 2000 programs of asmfuzz.py are the suite `asm:SEED`; asm_model 220 of 281 noticed, the rest is in instructions that asmfuzz does not generate: BIT #, PLP/RTI, BRK, JSR of unknown routines, %binary, equates with offsets — part 8 extends its generator) The planted faults of the optimiser files (regopt, asm_flow, asm_model, jump_threading, label_cleanup: about 4000) are
      judged only by the cases and tests/programs; asmfuzz.py is the strong judge for them (most survivors of asm_model are in the
      model of instructions, `_use_def` of single opcodes): a fixed choice of asmfuzz programs as a suite of the measuring tools
  - [x] (DONE 2026-12-25: a type error found by the generator is an AssertionError, both `except SemanticError` are gone) The code generator type checks expressions again (`tc_check`) and so reports errors that sema missed: a check of sema
      that is left out changes nothing (on_call_stmt). Parts 9–12: a SemanticError in the code generator as an internal error,
      the `except SemanticError` around its tc_check calls away
  - [x] (DONE 2026-12-23: `check_stored_value()` evaluates in max(place, value), as the code does; `values.zap:shift-of-a-negative-number-in-a-word-expression-stored-in-a-byte`) Random program seed 193 (`check_reference.py --random`, found 2026-12-23 in the checks of part 6, also with the
      compiler of the last commit): `b = Place.FAR / ((-5 >> 7) | 1)` with a word enum member FAR = -2. The compiler takes the
      part `-5 >> 7` in its own width (byte: 1, CONST-13 "a part counts by its widest operand"), 65534 / 1 does not fit into
      the byte (CONST-11); the interpreter takes the part in the width of the whole expression (511) and accepts 128. The
      pieces alone agree. Decide by the rule, then correct the interpreter or the compiler, with a case
  - [x] (DONE 2026-12-24: `_expr_postfixes` / `_lvalue_postfixes` behind `(e)^` and `(s).`, PTR-7, STRUCT-8; `pointers.zap:postfixes-behind-a-computed-address`, `…:second-caret-behind-a-computed-address-in-front-of-a-minus`, `…:exclusive-or-behind-a-computed-address`, `structs.zap:field-of-a-struct-in-parentheses`) Random program seed 394 (`check_reference.py --random 400`, found 2026-12-24): `!(pw - 1)^ ^ -grid[0][3]` is accepted
      by the compiler as an exclusive or; the interpreter reads `^ -` behind `(pw - 1)^` as a second dereference (EXPR-21: only
      behind a number literal is `^` always the exclusive or) and rejects it (PTR-2). The parser stops behind `(e)^` and
      `(e)^.f`, in expressions and in targets: `x = (sp)^.a[1]`, `y = (sp)^.p^ + 1`, `(sp)^.p^ = 9`, `(sp)^.a[2] = 8` are
      errors of the compiler (the interpreter accepts them); `x = (sp)^.p^` takes the `^` at the end of the line as an exclusive
      or with the next statement. The postfixes behind `(e)^` go on like those behind a name, in any order
  - [x] (DONE 2026-12-27, parts 9 to 12: every file is measured whole, every fault is noticed or in harmless.lst) "not run" in the full sample: `_gen_rshift` (6543), `_gen_assign` WORD `v = v ± constant` (7265), `_byte_mem_operand` (8415), asm_flow `LoopPass._decided`
      (1060), asm_model `Resolver.resolve` (152): a case, or a proof that nothing reaches them and away with them
  - [x] (DONE 2026-12-23: 503 faults left after the simplifications, all noticed or harmless, see PROGRESS.md) Part 6 (2026-12-23): compiler_pipeline measured whole: 693 of 960 noticed; not run 28, nothing changed 197, code
      changed 42. Survivors: the layout of the output (`_format_assembly`: blank lines, dividers, no test looks at them),
      `prune_unused` (checks for None that cannot fire, two copies of the walk for procedures and functions, addresses and sizes
      of declarations), `_liveness_block` / `share_locals_liveness` (edges that other edges cover?), `_predeclare_for_loop_temps`,
      `prioritize_for_zeropage`, `compile_program`
  - [x] (DONE 2026-12-25) Part 7: regopt measured whole four times: 1249 of 1487 noticed, 1225 of 1315, 1171 of 1176,
      1174 of 1174 (2 harmless ones).
      Survivors were checks that an invariant makes redundant (simplified), forms that neither the compiler nor asmfuzz.py wrote
      (asmfuzz: `rare()`, `pattern()`, `SHAPES`) and rules whose loss only makes the code worse (`tests/metrics-asmfuzz.lst`)
  - [x] (DONE 2026-12-25: an empty folder for every program; the files of parts 1 to 7 measured again in part 12) The measuring tool counts faults as noticed that no test notices (found 2026-12-25 by the probes in asm_flow): `try_fault()` compiles
      many programs in one folder and leaves the files of a case there; `.include "c.zap"` of `modules:search-for-included-files`
      then finds the `c.zap` of another case instead of the one of `-I inc` ("Undefined function 'FC'", r = 29). 20 of the 300 faults
      of the sample of 2026-12-22 are "noticed" this way. An empty folder for every program, then the files of parts 1 to 7 measured again
  - [x] (DONE 2026-12-25: `LoopPass._moved` / `_taken`, a shape in asmfuzz.py) -O1 writes wrong code (found 2026-12-25 while reading `LoopPass._move_out` for part 8): in one pass a loop lets a register
      in Y (or X) in front of it, relying on "Y = 5" at one of its two entries, though another loop, handled just before,
      has taken Y for its test `LDA i / CMP n` (Y is dead there only because the first loop loads it again). Program: Y = 5 /
      outer loop { if v: JMP a; Y = w; a: loop { Y = 5 / STY … } loop { A = 7 / STA … / LDA i / CMP n } }: STY stores the counter
  - [x] (DONE 2026-12-25: only in front of the first branch or label and behind the last label, a shape in asmfuzz.py) -O1 writes wrong code (found 2026-12-25 while reading `_block_sets` for part 8): what an ASM block sets "for sure" counts all
      instructions in front of its first label, also those that a branch skips: `CMP #5` / asm `lda v0 / beq @z / lsr a / @z: sta v1` /
      `BCC`: the CMP is removed because `lsr a` sets the carry
  - [x] (DONE 2026-12-25: `Flow.callers` with the calls of the blocks, `Code.jumped`; `asm.zap:procedure-with-a-loop-called-from-a-block-in-a-loop`, `…-that-a-block-jumps-to`) -O1 writes wrong code (found 2026-12-25 for part 8 while looking at who `Flow.returns` knows as callers): a loop keeps its counter in X
      across an asm block with `jsr _P`, because P keeps X; then the loop in P takes X, too: `register_liveness` knows only the calls
      of the generated code, for a procedure called from asm nothing is needed at its RTS. The loop ends too early. The calls of the
      blocks are callers like the others; a procedure that asm code jumps to needs all registers
  - [x] (DONE 2026-12-25: `Routine.returns_elsewhere`, shapes in asmfuzz.py) -O1 writes wrong code (found 2026-12-25 with a shape of asmfuzz.py for part 8): a routine that removes its return address
      (`pla / pla / rts`) returns to the caller of its caller, but the registers that its caller loaded in front of the JSR count as
      not needed there (`LDX v1 / LDY v2 / JSR _F0`: both loads are removed). The same with TXS
  - [x] (DONE 2026-12-25: `Resolver.resolve()`, `Ins.anywhere`; `asm.zap:block-changes-an-element-written-as-a-sum`, shapes in asmfuzz.py) -O1 writes wrong code (found 2026-12-25 with shapes of asmfuzz.py for part 8), all in asm blocks: an operand with more than one
      number (`inc table+2-1`, `inc table+0*2+1`, an equate `x = v+1-1`) is no change of the variable for it; `pha / plp` in a routine:
      the register is not "read"; a routine with `tsx / inx / inx / txs`
  - [x] (DONE 2026-12-25) Part 8: asm_flow (2091 faults) and asm_model (293) measured whole three times, the survivors worked through as in
      part 7: simplified, a shape in asmfuzz.py, a case, or harmless.lst with the reason. 1522 of 1630 noticed, then 2746 of 2771 together with
      regopt; the last 25 are noticed by 20 more shapes (each of them tried again)
  - [x] (DONE 2026-12-25: `LoopPass`, no tail call of such a routine; `asm.zap:tail-call-of-a-routine-that-removes-its-return-address`) -O1 writes wrong code (found 2026-12-25 while reading the text passes for part 9): `JSR f / RTS` → `JMP f` also when f takes its
      return address from the stack (`asm / pla / pla / rts / end`): proc inner() calls leave() as its last statement, leave() then
      returns one routine too far (a = 65, expected 111). No tail call of a routine that `Routine.returns_elsewhere` knows
  - [x] (DONE 2026-12-25: jumps.py, also behind regopt in asmfuzz.py) Part 9: the passes for jumps and labels are written four times (`codegen_expr.peephole_optimize`, `_branch_threading`,
      `_branch_inversion`, `_eliminate_dead_after_jump`, `short_jumps`, `_remove_unreferenced_labels`, jump_threading.py, label_cleanup.py),
      each with its own reading of a line, and only the cases judge them: one module `jumps.py`, which asmfuzz.py runs behind regopt
  - [x] (DONE 2026-12-25: storage.py; `declarations.zap:modifiers-choose-the-place-of-local-variables`) `#ZP` and `#BSS` of a local variable do nothing (found 2026-12-25 while reading `assign_zeropage()` for part 9): the shared places
      of local variables are laid out before the modifiers are looked at. `byte a[4] #ZP` in a procedure is in BSS, `byte b #BSS` in the zero
      page (DECL-17, DECL-18 without a word about local variables; the case `declarations:local-storage-modifier` looks only at the values)
  - [x] (DONE 2026-12-25: storage.py, one list of places) Part 9: the placement of variables is computed three times (`assign_zeropage`, `gen_vars_block`: segments, sizes, sum for the check;
      about 560 lines), and the temporaries of the compiler go through `system_temp_slots` although they never share a place (each one
      interferes with each other): one module `storage.py` with one list of places
  - [x] (DONE 2026-12-25: `calls.zap:address-of-a-hidden-global-as-default-value`) A `for` loop reads its bound again although a call inside changes it (found 2026-12-25 while reading the walkers for part 9): the
      default value `@n` of a parameter becomes `::N` in a caller with its own local `n`; write_analysis did not recognise `::N` as the
      global variable whose address is taken (`for i = 0 to n`, the call changes n from 6 to 3: i is 3 behind the loop, expected 6; FOR-6,
      CALL-10)
  - [x] (DONE 2026-12-25: text of the user goes past `emit()`'s replacements; `lexer.zap:text-that-looks-like-assembler`) The text of a string changes when it looks like assembler (found 2026-12-25 while reading `emit()` for part 9): `p = "X+1+2 TMP0"`
      is stored as `"X+3 __TMP0"`. The `.byte` lines of the strings go through `emit()`, which folds chains of offsets and gives the names of
      temporaries and runtime routines (TMP0, MATH0, MUL16_AX …) their underscores (PROG-9)
  - [x] (DONE 2026-12-25: the place of `elseif`) The IfStmt of an `elseif` has the place of the token behind its body: in the assembler file the comment in front of its code
      shows the wrong line (found 2026-12-25 with the comparison of the outputs for part 9)
  - [x] (DONE 2026-12-25: `initializers.zap:table-of-texts-as-a-constant`, reference, ARR-20) A list of texts cannot be a constant (found 2026-12-25 while reading `_init_scalar()` for part 9): `const byte ^NAMES[2] =
      {"red", "green"}` is "Initializer of constant data must be a constant expression", although the linker knows the address of a text
      like that of a variable; in C it is the usual table of texts (ARR-20, CONST-1). The same list for a variable works
  - [x] (DONE 2026-12-25: the same check as for a condition; `expressions.zap:constant-selector-above-32-bits`) `switch ($FFFFFFFF << 1)` is accepted (random program seed 198509 of `check_reference.py --random`, found 2026-12-25 in the checks of
      part 8): the constant has more than 32 bits, an error in every other expression (EXPR-8)
  - [x] (DONE 2026-12-25: `_may_overlap()` compares the distance; `structs.zap:fields-of-a-union-that-overlap`, `expressions.zap:variables-at-addresses-that-overlap`) Wrong value when the target overlaps with its source (found 2026-12-25 while reading the stores for part 10), all variants: in a union with
      `word pair[3]` and a struct that begins with a byte, `m.pair[i] = m.s.rest` stores the low byte into the high byte of the source
      before that is read ($2222 instead of $3322). `_wide_overlap_conflict()` compares the texts of the operands, `m+2,Y` and `m+2` are
      different ones; with constant indices it is right. Compare the distance of the two places instead (offset, scale of the index)
  - [x] (DONE 2026-12-25: `_direct_operand(…, whole)`, also comparisons; `ports.zap:every-byte-of-a-volatile-value-is-read`, VOL-1, reference) A `volatile` WORD / LONG (also a port, a variable at a fixed address) is not read completely when only its low bytes are wanted in
      an operation (found 2026-12-25 while reading the arithmetic for part 11), all variants: `b = c + vw`, `b = c * vw`, `w = w + vl` and
      `w = vl` leave out the high bytes, `b = vw` reads both (VOL-1, VOL-2: only LOW() … read a part). A register of the hardware can depend on it
  - [x] (DONE 2026-12-25: `Checker.moved_pointer()`, `_exact()`; `pointers:distance-of-constant-pointers-is-a-constant`) The reference
      interpreter did not know that the distance of two constant pointers is a constant (`const word D = P - Q`, CONST-7 with PTR-4; found
      by check_damage.py, seed 198029)
  - [x] (DONE 2026-12-25: `LDA (_Q)`, or `(_P),Y` on the 6502) asmfuzz.py wrote programs that read behind the variable a pointer points to
      (`LDA (_Q),Y` with any Y, seeds 213636 and 217609): not allowed as in C, and the optimiser relies on it
  - [x] (DONE 2026-12-25: `_width()` of a struct is that of its address; `structs.zap:element-of-an-array-field-of-a-result`) A computed index into an array field of a result, `f(10).arr[i]`, ends with an AssertionError of the code generator (found
      2026-12-25 while testing part 11; only in the changes of part 10, never in a commit): no case had it. A case for structs of
      1, 2, 4 and 5 bytes, because their size could be taken for the size of a value
  - [x] (DONE 2026-12-25: `initializers.zap:data-of-unused-constants`) The constants of the program that nothing uses leave the data in the program that their initializers mention (`const word P =
      {@TABLE, 0}` keeps TABLE; found 2026-12-25 in the same place): `check_constant_data()` gives out labels
  - [x] (DONE 2026-12-25: `ast_walker.nodes()`) Part 9: about fifteen functions walk through the syntax tree on their own (three walkers with callbacks in ast_walker.py, their
      wrappers in compiler_pipeline.py, `_expr_has_calls`, `_expr_reads_port` … in codegen_expr.py): one generator `nodes()`; the names in the
      tree are in upper case (tokenizer.py), the many `.upper()` behind it do nothing
  - [x] (DONE 2026-12-25: runtime.py) Part 9: the assembler texts of the runtime routines are written with `emit()` in codegen_expr.py, each with a list of its
      temporaries kept by hand; most of their entries are called by one name only: one module `runtime.py` with texts
  - [x] (DONE 2026-12-25: `set_limits()`, an alarm in `check()`) asmfuzz.py runs without a limit of time and memory (found 2026-12-25: a wrong rule replaced TXA and LDA by each other for
      ever, 16 processes until they were stopped by hand): RLIMIT_AS 1 GiB and an alarm for every program (CLAUDE.md, Memory)
  - [x] (DONE 2026-12-25: 43 of them) The shapes that decide the last conditions of regopt are too rare in random programs (a branch or a JMP between TAY and
      TYA, a store through an alias of a pointer, a call between two stores of one constant …; pattern 0 begins with LDA, which
      `_load_where_needed` turns into LDY before `_store_bytes_early` sees it): short fixed programs in asmfuzz.py (`SHAPES`)
  - [x] (DONE 2026-12-25: `asm.zap:sum-in-decimal-mode-compared-with-zero`, BLOCK-8, KNOWN_LIMITATIONS) `-6502 -O1` in decimal mode (`asm / sed / end`, found 2026-12-25 with the fault `without operand 3` of the BNE rule in
      regopt `_transfer`): Z behind ADC and SBC is not the one of the result on the NMOS 6502 ($80 + $80 = $60 with Z = 1). regopt
      takes the flags as those of A and removes the `LDA b` in `b = b + c / if b == 0`: wrong branch. The flags behind a decimal
      ADC / SBC get a value of their own; the test of the BNE rule goes away then
  - [x] (DONE 2026-12-25: `tests/measure/probes.py`; regopt.py whole: 14 minutes) `measure.py faults` of a file of the optimiser takes hours (found 2026-12-25): a fault that nobody notices is tried with every
      program that runs its line (about 1000 s of computing time each), though its expression mostly has the value of the unchanged
      one. One pass over all programs that evaluates the changed expressions beside the unchanged one finds the programs in
      which a fault can matter at all (2 minutes for all faults together); only these are compiled with the fault. Scratchpad
      `infect.py` / `judge.py`; take it over into `tests/measure/faults.py` before part 8 (asm_flow has 2113 faults)
  - [x] (DONE 2026-12-24: a scope of `@` labels is one asm block, directives are left out; 51 of 2000 are skipped now, all
      because they run longer than the limit) asmfuzz.py skips 235 of the 2000 programs of the suite (12 %): `assemble()` starts a new scope of `@` labels at every
      definition of one, so a reference in front of the definition (`beq @z` … `@z:` of two BLOCKS, one of them the only `BIT`)
      raises KeyError, and a program that cannot run unchanged is skipped. A scope of `@` labels is one asm block. Also
      `.segment "CODE"` behind a block was read as an instruction (120 programs)
  - [x] (DONE 2026-12-24: `Gen.rare()` and `Gen.pattern()`, the emulator knows them; it rejects an instruction with a mode that
      the processor does not have, `check_legal()`; `_ARR` also as a variable, `_VOL` also as an operand) asmfuzz.py writes no `INC A` / `DEC A`, BIT, TRB / TSB, PHP / PLP, NOP, CLV, SEI / CLI, read-modify-write with an
      index, `DEC _VOL` and no access marked volatile through a pointer (its emulator knows none of them): regopt treats
      each of them in a branch of its own that only these programs could judge
  - [x] (DONE 2026-12-24: `tests/metrics-asmfuzz.lst`, test names `asmfuzz:SEED`; a failing optimised program is a problem of
      the program, no tool error) The programs of asmfuzz.py in the measuring tools have no size and steps: a fault that only makes the optimiser
      weaker is never noticed there (`_mem_union`, `nz_from` of `_live_before`: 39 and 63 of 2000 other programs execute more
      instructions). `tests/metrics-asmfuzz.lst`, written by `measure.py metrics --accept`
  - [x] (DONE 2026-12-24: no fault of the optimiser. The trace of `_VOL` held the names of the instructions, CPX for CMP is the
      same read: it holds reads and writes now; `STX _W0+1,Y` of the new generator wrote into another variable, which no
      index of the compiler does: indexed STX / STY only in the array `_ZA` of the zero page) The extended asmfuzz.py (2026-12-24) finds programs that the optimiser makes wrong, also the one of the last commit:
      seeds 1611 and 2019 (another order of the accesses to `_VOL`), 3494, 3503 (other values). Reduce and fix them
  - [x] (DONE 2026-12-24: the TYA of the heads is inserted first; the reduced program is `asmfuzz.FIXED` 1 000 001, part of the
      suite of the measuring tools) asmfuzz seed 17958 (found 2026-12-24 with the extended generator, also wrong with the optimiser of the last commit):
      a counter `DEC _C9 / BNE body` becomes `DEY / TYA / STY _C9 / BNE body`, the TYA overwrites A, which `STA _ARR,X` behind
      the loop needs (PHP / PLP in the loop and behind it)
  - [x] (DONE 2026-12-25, decided as in C: such variables have to be `volatile`, the protection stays without a promise;
      harmless.lst) regopt protects ordinary variables that an interrupt handler reads or changes
      (`interrupt_uses`: their stores stay, `interrupt_writes`: their values are not known behind a label; `handlers`,
      `private`, `scratch` of `optimize_registers`). The reference says such variables must be `volatile`, "otherwise the
      program may reuse a stale value" (as in C), ADVANCED_TOPICS says for the bound of `for` that a global that a handler
      changes counts as changed. No test notices when the protection is gone (4 faults: the handlers ignored, both tests of
      `interrupt_uses`, `private` / `scratch`). Guarantee it (documentation, cases with `;; irq`) or remove it
  - [x] (DONE 2026-12-24: `ports.zap:variable-written-through-a-volatile-pointer`; one branch of `store()` for every access through a
      pointer) regopt: a volatile store through a pointer clears the values of the variables that a pointer can reach
      (`store()` of `_transfer`); no test notices when it does not (all 6 changes of that line survive): a case with a
      `volatile byte ^` to a variable whose address is taken
  - [x] (DONE 2026-12-23: the normalisation is gone, `asm.zap:text-of-a-block-is-not-changed`) `_format_assembly` writes `#$00` for `#0` also inside asm blocks: `.byte "a#0", 0` of a user's block becomes
      `.byte "a#$00", 0` (other bytes in memory; the text of a block is kept as it is, BLOCK rules). Found 2026-12-23 (part 6).
      The compiler itself never writes `#0` (all cases compiled: only lines of users changed): the normalisation goes away
  - [x] (DONE 2026-12-23: `_emit_user_asm()` / `_emit_verbatim()` for blocks, #asm bodies and .incbin, `asm.zap:byte-operator-in-front-of-a-sum`) The body of an `#asm` routine goes through `_canonical_offsets()` (only asm blocks are protected by `_in_asm_block`):
      `LDA #>$1234+1` becomes `LDA #>($1234+1)`, ca65 reads the first as `(>$1234)+1` = $13, the second gives $12 (ASM-1).
      Two copies of the emitter of user text (`_emit_pure_asm_body` and the AsmBlock branch of the statements): one function
  - [x] (DONE 2026-12-23: the text of users does not go through emit(), `asm.zap:text-of-a-block-is-not-changed`) `emit()` renames `TMP0`…, `MATH0`…, `MUL16`… to `__TMP0`… also in the text of users: a label `TMP0:` in an asm block
      is then defined twice (ca65 error), `.byte "MUL16"` becomes `"__MUL16"`; the renaming is there to leave these names to
      the user (the documentation uses `__TMP0` in blocks)
  - [x] (DONE 2026-12-23: one set of reachable routines, `modules.zap:kept-function-keeps-what-it-calls`, `…:routines-that-a-function-reaches-through-a-procedure`, `…:function-hidden-by-a-local-is-left-out`) `prune_unused` walks the body of a `#keep` procedure but not of a `#keep` function: a function that only a kept
      function calls is removed, ca65 stops with "Symbol '_HELPER' is undefined" (MODIF-2). Two copies of the walk (procedures,
      functions) and two sets of names: one queue. The walks of addresses and array sizes find nothing (CONST-8: constants
      only, and a constant has an initializer, so it is never removed); the checks for None in the results cannot fire
  - [x] (DONE 2026-12-23: only non-volatile ones are left out, `ports.zap:assignment-to-itself-is-performed`) `P = P`, `v = v`, `w = w` with a port, a volatile variable and one at a fixed address compile to nothing:
      `_gen_assign` leaves out every assignment of a variable to itself (VOL-1: every read and write is performed)
  - [x] (DONE 2026-12-23: `compile_program` sets `volatile_labels` and `port_labels` before any code; `fixed_address_labels` is gone) `port_labels` is filled by `gen_vars_block()`, after the code of the routines: its tests in `_emit_wide_shift_assign`
      and codegen_loops (353, 775) never see a port; `fixed_address_labels` repeats `volatile_labels`, which
      `assign_zeropage()` fills only after the code of the global initializers (sema marks ports and fixed addresses
      volatile): one set of volatile labels before any code is generated
  - [x] (DONE 2026-12-23: `initializers.zap:unused-local-constant-with-variable`) An unused local constant list with a variable (`const byte t[2] = {w, 1}`) is reported only by
      `check_constant_data()` of the locals, which no case runs (found 2026-12-23, part 6)
  - [x] (DONE 2026-12-23: the buffer is no generated symbol, `_emit_routine_head()` for both) The label of the return buffer of a struct function is `___RETBUF_F` (is_generated adds `__` to `_RETBUF_F`), the
      documentation says `__RETBUF_F`; the function heads have no source line, those of procedures have one
- [x] (DONE 2026-12-25: `jumps._Places` follows the jumps behind a label once: 2500 levels 2 s instead of 58 s; about 9000 levels end with the message of a program that is nested too deeply) A program with thousands of nested statements needs minutes (9000 nested `if`: about 3 minutes; found in step 20 while
    looking for a way to reach the RecursionError): find the quadratic part. No limit of the nesting of statements is documented
- [x] (DONE 2026-12-25: `RoutineDecl`, `_struct`, `_modifiers`, `_binary`, `_postfixes`; 1557 lines became 755) (found 2026-12-25, part 12) The parser is full of copies: procedures and functions, structs and unions, five loops over modifiers, nine
    functions for the levels of the binary operators, postfixes in expressions and in targets. One node `RoutineDecl`, one function for each.
    With it: (1) in a target the `(` of a call was also taken from the next line: `foo` / `(p)^ = 1` was read as `foo(p)^ = 1` (LEX-13:
    in the line of the name); (2) a missing `end` in front of the next `proc` said "Expected identifier or '(' in assignment target",
    now "Expected END, got keyword 'PROC'"; (3) an unknown type of a parameter or result is "Unknown type 'X'", as for variables (STRUCT-3);
    (4) `x = += 1` named the token COMPOUNDASSIGN
- [x] (DONE 2026-12-25: the parser sees it; case in `directives.zap`) (found 2026-12-25, part 12) `.module "x"` inside of a routine is accepted (ERROR_MESSAGES.md: "Unknown directive", as `.include` there):
    `_split_directives` takes the line away before the parser sees it
- [x] (DONE 2026-12-25: `ModuleSystem.load()` reads a file once) (found 2026-12-25, part 12) An error of the preprocessor in an included file (`.endif` without `.ifdef`) names the main file:
    `a.zap:2:1` instead of `b.zap:2:1`; module_system.py reads and preprocesses every file twice with the same result
- [x] (DONE 2026-12-25: one regular expression per kind) (found 2026-12-25, part 12) The tokenizer accepts the blanks of Unicode (no-break space, line separator …) between tokens; PROG-9: characters
    above 127 only in comments. It goes through the text character by character with a loop of its own for every kind of token: one regular
    expression per kind, operators in one table
- [x] (DONE 2026-12-25: `sema_shared.check_port()`, cases in `ports.zap`) (found 2026-12-25, part 12) A pointer variable to a `port struct` with `#RD` / `#WR` behind its name counts as a port itself: `Pad ^p`, `p = @keys`
    is "Write to read-only port" (PSTRUCT-2 speaks about fields, PSTRUCT-4 about instances); with `#WR` the pointer has the labels of a port.
- [x] (DONE 2026-12-25: `@` is no access, PORT-5) (found 2026-12-25, part 12) The address of a port that can only be written is rejected as a read: `p = @WSYNC`, `@keys.b` is "Read from
    write-only port". As in C `@` reads nothing (PORT-5, ADDR-1).
- [x] (DONE 2026-12-25: both are errors, PSTRUCT-4 corrected) (found 2026-12-25, part 12) A read-only port as the variable of a `for` loop is accepted (PORT-5: it is written); an instance of a
    `port struct` as a local variable, too (PSTRUCT-4: an instance is global); PSTRUCT-4 in RULES.md says "is no array", but an array without
    the prefix `port` is documented and has a case (`two-devices`)
- [x] (DONE 2026-12-25: field, variable, struct in this order, also in the interpreter) (found 2026-12-25, part 12) `#RD` / `#WR` behind the name of a port struct (PSTRUCT-2: the default for its fields) does not hold behind a
    pointer, in the result of a function and for a nested struct: `p^.b = 1` is accepted for a `port struct Pad #RD`. The other way round
    `s.ptr[i] = 1` behind a pointer field with `#RD` is rejected, although only the pointer is read
- [x] (DONE 2026-12-25: `check_assignment()`, `pointers.zap:pointer-added-to-a-long-variable`) (found 2026-12-25 by check_damage.py) The interpreter accepts `l += p` with a `long` and a pointer; `l = l + p` is rejected (PTR-5: the offset of
    a pointer is no `long`), the compiler rejects both
- [x] (DONE 2026-12-25: `subst_const()` puts constants also into indices, dereferenced addresses and fields, `gen_assign()` folds its target; three cases in `enums.zap`) (found 2026-12-25 by check_reference.py --random, seed 199551; my change of the same day) A member of an enum in the offset of a dereferenced
    pointer, `(p + (Place.NEAR & 1))^ = x`, `(pp + (Mode.SLOW & 1))^.x`: "1:1: Undefined variable 'PLACE'". `_is_volatile_data_access()` looks up
    every name; the `except` that hid it was removed and no case has an enum there
- [x] (DONE 2026-12-25: `check_right()` of the interpreter, CONST-13 and reference more precise, case in `expressions.zap`) (found 2026-12-25, same seed) A constant part that depends on the width of the expression (CONST-13) has no value at compile time: the compiler
    accepts `w >>= (200 % (-5 | 1) - 300)` and `x / ((3 / (-5 | 1)) * low('A'))`, the interpreter rejects them (EXPR-18, EXPR-2)
- [x] (DONE 2026-12-25: `_linker_constant(expr, width)`, `const_value()` in `_check_number()`; cases in `initializers.zap`, `values.zap`) (found 2026-12-25 by check_reference.py --random, seed 300112) `~$FFFFFFFF` (0 in 32 bits) as an argument, in constant data, as a condition or a
    bound: "Constant value -4294967296 does not fit in LONG"; as the value of an assignment it is right (CONST-12). The same with
    `~$FFFF` in a `const word` array
- [x] (DONE 2026-12-25: the same change, `initializers.zap:constant-data-that-depends-on-the-width-of-its-place`) (found with it) A part that depends on the width in the list of a constant array or struct: `const byte t[1] = {-5 >> 1}` is "Initializer of
    constant data must be a constant expression", `byte b = -5 >> 1` works (CONST-13): `_linker_constant()` does not know the width of the place
- [x] (DONE 2026-12-25: PTR-15, `pointers.zap:negative-index-of-a-pointer`) (found with it) A negative constant index of a pointer variable, `p[-1]`, is "Array index cannot be negative"; `h.p[-1]` behind a pointer field and
    `(p - 1)^` are accepted (PTR-7: `p[i]` is `(p + i)^`; as in C). ARR-10 speaks of arrays
- [x] (DONE 2026-12-25: `own_type()` of the interpreter, EXPR-8, two cases) (found 2026-12-25 by check_reference.py --random --profile switch, seed 410688) `switch sizeof(p1)` with the labels
    255 and -1: a `word` for the compiler (FN-6), a `byte` by its value for the interpreter, which calls them the same label; also `p == sizeof(R)`
- [x] (DONE 2026-12-25: the type of the selector as sema sees it, `statements.zap:value-of-a-switch-with-a-declared-type`) (found with it) `switch K` / `case 300` with `const word K = 7`: accepted by sema, "CASE label out of
    range for BYTE" from the code generator, which takes the type of the folded value
- [x] (DONE 2026-12-26: an error, MOD-1, `modules.zap:file-with-two-module-names`, also in the interpreter) (found 2026-12-26 by a planted fault) A second `.module` directive
    in a file is accepted without a word, the last name counts
- [x] (DONE 2026-12-26: an error, `declarations.zap:local-constant-that-reads-itself`) (found 2026-12-26 by a planted fault) `const byte K = K + 1` in a routine takes the value of a
    global constant K; DECL-13 says that the local one is known in its own initializer (the interpreter rejects it: CONST-10)
- [x] (DONE 2026-12-26: `Checker.add_name()`, `is_constructor()`, `decayed()`) (found 2026-12-26 by new cases) The interpreter rejects a private name of a module when a file in front of it
    has a public one with the same name, takes a function named `constructor` for the constructor, and the name of an array field in a `#WR` port for a read
- [x] (DONE 2026-12-26: "Cannot open 'x.zap': No such file or directory", one message for all files, checks in `check_cli.py`) (found 2026-12-26 by planted faults without a test) A source that does
    not exist and an output that cannot be written give an error like a mistake of the compiler: `x.zap:1:1: error: FileNotFoundError: [Errno 2] …`
- [x] (DONE 2026-12-26: behind the checks `p[i]` with a pointer becomes `(p + i)^`, `compiler_pipeline._elements_behind_pointers()`, so that every analysis sees where a
    target begins; the generator has no second way for such elements any more; `loops.zap:loops-that-write-through-pointers`, `…:loops-whose-writes-change-their-pointers`)
    (found 2026-12-26 by a planted fault) A loop that writes through a pointer gets no hidden pointer: `p[w] = 1` with a WORD index and a pointer variable p,
    `s.q[w] = 1`, `s.v[i] = 7` with a pointer field, compute the address in every pass (about 20 cycles more), because `stmts_may_write()` and
    `WriteAnalysis._direct_writes()` take the name at the beginning of the target (`root_name()`) as written, also when the target is behind that
    pointer; reading (`x = p[w]`) is fast. The walkers know no types: the place has to be followed with the symbols, as in `sema_shared._origin()`
- [x] (DONE 2026-12-26: one way for all variables at a fixed address, `ports.zap:elements-of-a-port-in-a-loop`; what is special about a port is now a
    rule, PORT-9, `ports.zap:port-is-written-once`) (found 2026-12-26 by a planted fault without a case) Elements in a port struct are computed with a
    pointer, also in loops, although an index register does the same accesses; and no case shows why a port differs from another variable at a fixed
    address: neither `INC` nor `ASL` may change it, they write twice on a 6502
- [x] (DONE 2026-12-26) (found 2026-12-26 by `measure.py metrics`, which nobody had run since part 10: 61 programs worse than recorded, the sums 3 to 8 % better)
  - [x] (DONE 2026-12-26: `_gen_beside_long()`, `_gen_long_operands()` gives the bytes of both operands) LONG operations move their operands: the left
      value goes to MATH_STACK and back also when the code of the right operand (the count of a shift) does not touch MATH0, and a right value is
      copied from MATH0 to MATH1 only to be added from there. A value has to stay where it is
  - [x] (DONE 2026-12-26: a pointer into the middle of the source is undefined as in C; hidden pointers for `s[i].a[k]`; the rest is intended, see PROGRESS)
      the other programs of the list (`loops-71`, `older-365-short-struct-copies`, `const-field_L-3`, …): look at every one before recording
  - [x] (DONE 2026-12-26: `check_reference.py programs` compares them) `make tests` compares size and speed of the cases only: a loss in a program of
      `tests/programs` has to be noticed, too
- [x] (DONE 2026-12-27: `asm.zap:label-in-the-middle-of-a-procedure-as-a-second-entry`) (found 2026-12-27 while looking for a case for `Flow.returns()`) `-O1`: a label in an ASM block in the middle of a procedure (`mid:`) that another block calls or jumps to:
    the caller relies on the registers that the code behind the label keeps at first, but the optimiser uses them there afterwards (`a[i] <<= 1`, `jsr mid`, `b[i] <<= 1`:
    X is not the index any more). `Flow.returns()` knows only the entries at the labels of the compiler
- [x] (DONE 2026-12-27: `asm.zap:procedure-called-through-names-of-the-assembler`, `…:name-of-the-operating-system-that-is-a-label-in-a-scope-too`) (found 2026-12-27 while looking for a case for `needs_caller = True` of `Routines.unclear`) `-O1`: `jsr name` with a routine that an ASM block defines with `.proc name`,
    in a `.scope` (`jsr tools::name`) or through an equate (`alias = _P`) counts as a call of the operating system, which changes only variables
    whose address the program has given away: when that routine calls a procedure, the variables that it changes keep their old values in the caller
- [x] (DONE 2026-12-27: `pointers.zap:addresses-of-variables-that-overlap`) (found 2026-12-27 while testing the next item) `(@w[1])^ = x`, `(w + 1)^ = x`, `x = (@z - 1)^` with variables at fixed addresses that overlap partly: a byte is
    overwritten before it is read, `w[1] = x` is right. `CodeGen._storage()` knows the address of a variable only when the place begins with its name
- [x] (DONE 2026-12-27: `Memory.check_overlap()`, PTR-2 and the reference say it for both directions and structs) (found 2026-12-27 by `check_invariance.py`, change `unconst`) The interpreter does not know that `p^ = q^` has no defined value when the two places overlap
    partly (Pointer Constraints of the reference): two cases with constant pointers, where the compiler knows the addresses, fail when the
    pointers become variables. It has to call such a program undefined; the reference says it only for a pointer into the middle of a
    `word` or `long`, not for the other direction (`w = p^` with p one byte in front of w) and for structs
- [x] (DONE 2026-12-27: `loops.zap:bound-and-step-that-are-a-variable-with-a-neutral-operand`) (found 2026-12-27 by loopfuzz.py, program 27136; my own regression of part 12) `for j = 511 to n + 0`: the bound is the variable n behind the
    simplification, so it gets no hidden variable (`needs_variable()`), but `loop_operand()` gives the expression as it was written:
    "AttributeError: 'BinaryExpr' object has no attribute 'name'". One simplification for both
- [x] (DONE 2026-12-27: no mark for targets, `ports.zap:value-behind-a-pointer-for-a-volatile-target`, `…:same-value-written-again-through-a-volatile-pointer`) (found 2026-12-26, programs of `tests/programs`
    that got larger with -O1) An assignment to a volatile target marks every indirect
    access of the statement `; volatile access`, also the read behind an ordinary pointer on the right side (`res[0] = qb^`, res at a
    fixed address): the optimiser keeps the read of a value that it knows. Only the stores belong to the target; a volatile source
    marks its reads itself. The same for `poke()`
- [x] (DONE 2026-12-27: the interpreter evaluates such a part in the width of the expression, wrapped as at run time: `tests/zapref/constants.py`, cases in `expressions.zap`) (found 2026-12-27 by `make certify`, `random-flow` seed 199681; the rejection with CONST-11 is my own regression of part 12, the rest is older) The interpreter computes a constant part whose value depends on the width of
    the expression (CONST-13) exactly instead of at run time: `(l2 >> 1) ^ 'A' << ((0 - 300) >> 3)` is rejected (CONST-11, more than 1024 bits), `c ^ 5 / ((0 - 5) >> 8)` in a
    `byte` is rejected (CONST-14) instead of undefined; the other way round it accepts `b = 5 << (200 % (-5 | 1) - 300)`, where the whole expression is constant and the
    negative count an error (EXPR-18). Compare the whole group of such expressions with the compiler, not only this one
- [x] (DONE 2026-12-27: `constfold.Pending`, one evaluation for every place, PROGRESS.md; 140000 programs of the new profile without a difference) (found 2026-12-27 by a generator of constant expressions with negative numbers in every kind of place, written for the item above; 1 of 40 programs differs) The compiler
    evaluates constants that depend on the width (CONST-13) in three places with different widths:
  - [x] `if w > ((-255 >> (~100000 / 1)) * 2)`: AssertionError "not found by the semantic analysis: Negative shift count" (`x / 1` → x also for a negative constant)
  - [x] `const byte K = …`, `case …` and constant data compute each operator in the width of the place or of its own operands, not in that of the whole
      expression (EXPR-3): `const byte K = 1 << ((255 / -100) % 7) + 0 * 70000`; comparisons, `!`, `&&`, `||` and `low()` … inside of a constant use the width of the place instead
      of their own (EXPR-9): `word w = (-5 >> 1) == 125` in front of main() is 0, in a statement 1; `const long R[1] = {high(3 % -200)}` is rejected
  - [x] an assignment, an argument … computes such a constant at run time with overflow, the check computes it exactly: `w = ((-5 >> 1) * 1000) / 1000`
  - [x] the labels of `case`, array sizes, addresses and members of enums are not checked for the rules of the operators: `case 300 >> -7`, `byte a[loww(7)]` are accepted (EXPR-18, FN-4)
  - [x] `(@a[3] + ~2)^`: ld65 / ca65 "Range error" (the offset 65533 is -3)
  - [x] the interpreter: `200 % ~255` in a byte ends with a ZeroDivisionError in Python
  - [x] the generator becomes a part of `check_reference.py` (`--profile constants`) and of `make certify`
- [x] (DONE 2026-12-27: `show_faults()` names them and ends with status 1; it also prints listed faults that a test notices: 14 of them went away) (found 2026-12-27) Entries of `tests/measure/harmless.lst` whose fault does not exist any more (the code was simplified) stay in the file and count as harmless: 14, 6
    and 4 of them were found by hand. `measure.py faults` has to name them.
- [x] (DONE 2026-12-27: the cases look at the size of `__MATH_STACK` in the code, `;; code`) (found 2026-12-27 by `make certify`, `invariance`) The new cases `asm.zap:places-of-intermediate-results-in-a-block` and `…:intermediate-results-with-an-index-in-a-block` expect a
    fixed address of a variable: the changes `dead-code` and `reverse-order` move it. They have to measure the distance to `__MATH_STACK` without other variables in between
- [x] (DONE 2026-12-27: `builtins.zap:comparison-with-the-high-byte-of-a-byte` and the cases behind it; the other conditions: 8200 random programs, 3200 of them of the new profile, without a difference) (found 2026-12-27 by the second `make certify`, `random-all` seed 200447, `random-switch` 200186 and 200273, `random-flow` 200028; a regression of part 12) `b < high(c)` with a BYTE c:
    `LDX` without an operand, ca65 "Illegal addressing mode". `_emit_direct_compare()` and `_emit_narrow_compare()` take a low byte `#$00` for that of a WORD: "with one byte it is a comparison
    with 0, which is known" is wrong for `high()` of a byte. The condition `wide` was removed because no test noticed the fault. Look at the other conditions that part 12 removed for the same reason
  - [x] (DONE: `builtins.zap:arithmetic-with-the-high-bytes-of-two-bytes`, `random-parts` in `make certify`) `long l = high(b) - high(c)` stores what A holds: `_emit_alu_bytes()` looks at the byte in front of the first one (the condition `k` was removed). Not found by 5000 random programs:
      `high()` of a byte is rare in them. A generator with many parts of values as operands (`check_reference.py --profile parts`) has to become a part of `make certify`
  - [x] (DONE: yes, VOL-2, `ports.zap:high-byte-of-a-volatile-byte`) does `high(v)` of a volatile byte read it (VOL-1), also as an operand?
  - [x] (DONE: `pointers.zap:constant-that-changes-one-byte-of-a-value-behind-a-pointer`) (found by the profile `parts`, seeds 1189 and 1440; regression of part 12) `pl^ ^= 65536` with a `long ^pl` changes byte 3 instead of 2: `_walk()` adds the number of the byte to an index
      that was moved already, when two bytes are left out
  - [x] (DONE: `expressions.zap:upper-word-of-a-value-shifted-into-the-same-value`) (profile `parts`, seed 1498; regression of part 12) `la[1] = highw(la[1]) << 0` is 0: `_may_overlap()` does not know that the first expression can be a part, too
- [x] (DONE 2026-12-27: `CodeGen._inside_memory()` for fixed addresses, `CodeGen.can_link()` for the others, `pointers.zap:addresses-at-both-ends-of-the-memory` and three more cases) (found 2026-12-27 by the second `make certify`, `damage` seed 198077; older) `word z @ 1` and `x = (@z - 1)^`: ca65 "Range error (-1 not in [0..255])". An address below 0 has to wrap to 16 bits like
    the one of a constant pointer
- [x] (DONE 2026-12-27: `can_link()`: the offset lies in the variable or a little in front of it, `pointers.zap:address-behind-the-end-of-the-zero-page-or-of-the-memory`) (found 2026-12-27 by `check_damage.py`, seed 600001; older) `(@a + 200)^`, `a[i + 200]`, `m[i + 3][j + 60]` with a small variable in zero page: label + 200 is above $FF, ld65 "Range error".
    Where that leads is not defined, but the program has to be linked, as with a distance in front of a variable (`can_link()`); the same for BSS above $8000 and `(@b + 30000)^`
- [x] (DONE 2026-12-27: `from_asm_block()`) (found 2026-12-27 by `check_damage.py`, seed 600001) The tool counts an undefined name in an asm block as a failure when the block is in a copy of a routine (`#copy`): the name in
    the message is that of the copy
- [x] (DONE 2026-12-27: `_gen_constant_data()`, `pointers.zap:address-far-in-front-of-a-variable-in-zero-page`) (found 2026-12-27 while looking at the code for the item above; my own mistake of the same day) `const S s = {1, @a - 200}` and `f(@a - 200)`: the mask `$FFFF&` stood behind `<` and `>`, which ca65
    computes first: the high byte was the low one. It belongs into the `.word` lines only
- [x] (DONE 2026-12-27: `statements.zap:pointer-minus-assigned-a-pointer`, reference, ERROR_MESSAGES) (found 2026-12-27 by `check_damage.py`, seed 800001; older) `p -= q` with two pointers is accepted and gives p the distance as an address; the interpreter rejects it (ASSIGN-4). As in C: an error
- [x] (DONE 2026-12-27: `arrays.zap:element-and-variable-plus-four-as-an-index`) (found 2026-12-27 by the third `make certify`, sample 198981) The planted fault `_MAX_INDEX_STEPS` 3 → 4 is noticed by nobody any more: its only case, `near[i - 4]` in
    `arrays.zap:elements-in-front-of-an-index-at-the-begin-of-the-memory`, has the constant in the address since addresses below 0 are allowed there: a case of its own
- [x] (DONE 2026-12-27: `faults.run(…, before)`; all faults in 27 minutes) (found 2026-12-27 at the same time) `measure.py faults --again` takes over a result while the function of the fault is the same, also when the test that noticed it has changed, or another
    function in front of it: "11922 of 11922" was partly the result of older versions. Try the test that noticed the fault first, and all others when it does not any more
- [x] (DONE 2026-12-27: `measure.percent()`) (found 2026-12-27 at the same time) The table of the faults rounds: "298 of 299 noticed (100 %)"
- [x] (DONE 2026-12-27: 4 cases, one condition less; 11926 of 11926 noticed) (found 2026-12-27 with the changed `--again`) Six faults of 11922 are noticed by nobody any more, or never were: `_math_stack_size()` 1 -> 2 and 0 -> 1, `_emit_wide_shift_assign()` without
    `startswith("#")`, `LoopCodegen._without_index()` `rest[1:]` -> `rest[2:]`, `_predeclare_for_loop_temps()` without `cg.writes.enter(r)`, and
    `_emit_source_line()` NotEq -> Eq, one part of whose programs did not end within 3600 seconds
- [x] (DONE 2026-12-27: `LoopCodegen._summands()`, `loops.zap:peek-and-poke-with-the-counter-at-any-place-of-the-sum`) (found 2026-12-27 by the fault `rest[1:]` above; my own regression of 2026-12-26) `poke(w1 + w2 + i, x)`, `peek(i + w)` in a loop over a WORD variable i: `analyse_address()` calls i
    the pointer, and the plan of the loop looks for its counter only beside the pointer: no hidden pointer, the whole address is computed in every pass
- [x] (DONE 2026-12-27: `check_cli.layout()`, a code that does not match is reported in 0.3 s) (found 2026-12-27 by the fault in `_emit_source_line()`) `tests/check_cli.py`, `one-comment-for-a-statement`: with `(?s)` a line of `layout()` matches over line ends, and a code that
    does not match takes exponential time: `make tests` would hang instead of naming the failure
- [x] (DONE 2026-12-27: no findings any more, the rules are in `.markdownlint.jsonc`) (user, 2026-12-27) Go through what markdownlint reports in the *.md files: 2329 findings in 25 files (34 in docs/PROGRESS.md); some of them are texts that are shown wrongly
    (`*` and `_` taken for emphasis, a code span that is not closed), the others only form
- [x] (DONE 2026-12-27: `CodeGen._check_constant()`, `initializers.zap:distances-in-bytes-of-a-list-of-a-variable` and the two cases in front of it) (found 2026-12-27 by the fourth `make certify`, `check_damage.py` seed 198093) The distance of two addresses in a BYTE of a list of a variable is rejected:
    `byte b[2] = {@x - @y, 1}` ("An address does not fit into a BYTE"), `s = {@x - @y, 3}`, `{@wa[300] - @wa[0], 1}` ("Constant value 300 does not fit"); the
    assignment `b[0] = @x - @y` takes the low byte. In constant data it stays an error; there the interpreter accepts `{@wa[300] - @wa[0], 1}`
- [x] (DONE 2026-12-27: the interpreter accepts it, PORT-3 and the reference say it, `ports.zap:port-of-an-ordinary-struct`) (found 2026-12-27 by `check_damage.py`, seeds 1700001 to 1700016) `port Dev D @ $0640` with an ordinary struct: the compiler accepts it (every field is a port,
    `#RD` / `#WR` hold for them), the interpreter does not; the reference forbids `port` only for arrays, pointers and local variables, and says nothing about it
- [x] (DONE 2026-12-27: the analysis checks the step, `loops.zap:long-step-of-a-pointer`; `check_statements.py` looks for others) (found 2026-12-27 while looking at the next item; my own regression of part 12) `for p = a to b step l` with a pointer p and a `long l`: AssertionError "not found
    by the semantic analysis" instead of "Offset of a pointer must be BYTE or WORD". Look for other messages of the code generator that the analysis does not find
- [x] (DONE 2026-12-27: `loops.zap:step-of-a-pointer-above-16-bits`) (found 2026-12-27 by `check_damage.py --count 150 --seed 1800001`) `for p = a to b step $90004` with a pointer is accepted, `p += $90004` is an error (PTR-5)
- [x] (DONE 2026-12-27: the interpreter, PTR-9, PTR-10, `pointers.zap:pointer-compared-with-a-constant-declared-as-a-byte`) (found 2026-12-27 by the same run) `p == K` with `const byte K = 0`, an enum member or `1 - 1`: the interpreter accepts it as the number 0, the compiler and the
    reference only the literal 0
- [x] (DONE 2026-12-27: `check_comparison()` for expressions and loops, four cases in `loops.zap`) (found 2026-12-27 by 20126 heads of loops, every variable x bound x step against the interpreter) Accepted as a head of `for`: an element of an array of pointers (or
    a pointer field) as the step, or as the bound of a number (`step pa[1]`, `for b = 1 to pa[1]`); a string as the bound of a word or pointer (`to "ab"`)
- [x] (DONE 2026-12-27: `_take_apart()`, `builtins.zap:peek-and-poke-at-the-address-of-a-routine`) (found 2026-12-27 by 21000 statements, every value in every place, against the interpreter; my own regression of part 12) `peek(@main)`, `poke(@main, x)` with the
    address of a routine: internal error "Undefined variable 'MAIN'"
- [x] (DONE 2026-12-27: `pointers.zap:routine-address-added-to-a-byte`, `builtins.zap:negative-address-of-peek-and-poke`) (found 2026-12-27 by the same programs) The interpreter: `b += @main` is accepted (`b = b + @main` is not, TYPE-9); the address of `poke(-b, x)` is computed in 8 bits
- [x] (DONE 2026-12-27: `tests/check_statements.py`, a check of `make certify`) (found 2026-12-27) These matrices belong into the project and into `make certify`: heads of loops, every value in every place, operators with every pair of values
- [x] (DONE 2026-12-27: `ExprTypeChecker(checked=True)`, `pointers.zap:result-of-a-comparison-with-a-small-constant-declared-as-a-word`) (found 2026-12-27 by 60552 pairs of operands with every operator against the interpreter; older than part 1) `b = p == K` with a pointer and `const word K = 5` (a
    small value, also `sizeof()` or an enum member of a word): rejected, `if p == K` works. The code generator checks the types again behind the folding, where K is 5
- [x] (DONE 2026-12-27: `_static_sum()`, `_static_operand()`, `pointers.zap:sums-with-a-known-distance-in-a-long`) (found 2026-12-27 by `check_statements.py operators`; older than part 1) `l = @wa[3] - @wa - 4`, `l = 2 + (@wa[3] - @wa[5])` in a long: the sum of a known distance and a
    constant is computed in 16 bits, the high word is 0 (EXPR-3: 32 bits, -1 is $FFFFFFFF)
- [x] (DONE 2026-12-27: `pointers.zap:sums-with-the-distance-of-two-variables`) (found 2026-12-27 while looking at the item above; older than part 1) `(@x - @y) - (@z - @y)`: the linker gets `_X-_Y-_Z-_Y`, without parentheses
- [x] (DONE 2026-12-27: `pointers.zap:distance-computed-from-the-address-of-a-routine-in-a-byte`) (found 2026-12-27 by the same programs) The interpreter: `b = @main + p - @arr` is computed from the address of a routine, too (TYPE-9)
- [x] (DONE 2026-12-28: `algebra.py`, `split_index()`, `_wide_operand_bytes()`; PROGRESS.md) (idea 2026-12-27, no bug) `a[v - 4]` with a volatile variable, an element or a field as the index: `LDY v` / `LDA a-4,Y` as for a plain variable, instead of
    `INY` / `DEY` or the sum in A: `_small_element_access()` moves a constant into the address only for a plain variable
  - The user likes the idea (2026-12-28) and wants it in general: **where constants take part in a computation, the compiler does that part, not the program**.
  - [x] (found 2026-12-28 with one procedure for each of 126 accesses) Outside of loops the constant of an index is added at run time nearly everywhere: `wa[i - 1]`,
        `ps[i + 1].k`, `g[i - 1][j]`, `big[v - 4]` (15 instructions instead of 3), `a[w - 4]`, `a[(i & 7) + 5]`, `a[get() + 3]`, `a[i + j + 3]`, `a[(i + 1) << 2]`,
        `a[(i - 1) * 10 + j]`, `q[i + 1]` and `pp^.f[i - 1]` behind a pointer. The constant belongs into the address (`_analyse_location()`)
  - [x] (found 2026-12-28 with one procedure for each of 145 statements) Constants in other expressions, computed at run time:
    - [x] sums with several constants: `i + 3 - 1`, `w + 100 + j + 200`, `(w + 5) - 5`, `10 - (i + 3)`, `-(i - 3)`, `(i + 1) * 10 + 5`, also as arguments and offsets of pointers
    - [x] products, quotients, shifts and masks behind each other: `i * 2 * 3`, `i / 3 / 5` (two divisions), `(i & 15) & 7`, `i ^ 5 ^ 3`; masks that change nothing:
          `(b >> 4) & 15`, `(b & $F0) >> 4`
    - [x] comparisons: `i + 3 == 10` (is `i == 7`), `10 - i == 3`, `~i == 3`, `i >> 4 == 3`, `i / 10 < 3` (is `i < 30`, without a division), `w - w2 == 0`
    - [x] addresses of `peek()` / `poke()`: `w + 300`, `w + i - 1`, `w + 5 + i`, `$D000 + i * 2`
    - [x] 0 + x and 0 | x in the bytes of `i * 256 + j` and `(i << 8) | j`: `LDA #0 / CLC / ADC j`
    - [x] (found 2026-12-28 while writing the cases) comparisons of quotients whose result is known (`b / 10 > 25`), with one value (`b / 10 == 3`: `b - 30 < 10`) and of
          products with an odd constant (`b * 3 == 9`) still divide or multiply
  - [x] (found 2026-12-28 by the speed of `tests/programs/loopmix-*`: up to 27 % slower) Elements of large arrays that need no pointer any more (`la[i + 60]` in
        `for i = 3 to 14`) did not share the hidden offset of a pointer beside them: the statement was no longer computed byte after byte (`_waiting_index()`,
        `_follower()`, `_gain_of_offset()`)
  - [x] (found 2026-12-28 by random programs) `check_reference.py` called it a difference when the compiler finds a division by 0 in a constant whose value depends on the
        width (`w * (30 % (100 / -300))`) and the interpreter finds it at run time
  - [x] (found 2026-12-28 while looking at the planted faults of `algebra.py`) `b * -3` in 16 bits is a product with 65533: 15 shifts and three additions (about 70 bytes)
        instead of `-(b * 3)`; `w * -15` calls `MUL16`
  - [x] (found 2026-12-28) `-x` is longer than `0 - x` (`w = -w`: 22 instead of 17 bytes, `l = -l`: a call of `NEG32` and 8 needless copies): two ways for the same value.
        `algebra.py` makes `0 - x` of it, `_gen_long()` takes `NEG32` for a computed value without a place
  - [x] (found 2026-12-28) 32 bits: the left operand of `5 - l * 3`, `l2 - l * 3`, `1000 / (l + l2)` is copied to `MATH0` and `MATH_STACK` although it can stay where it is
        (as with 16 bits, `_gen_operands()`), `(l + l2) * 5` copies `l` to `MATH0` before the addition
  - [x] (found 2026-12-28 with a scan of the code of all cases and programs for `LDA #a` / `op #b`) `l = w >> 1` shifts the bytes above `w`, which are 0; `(l & $FF) == 3` compares
        `#$00` with `#$00` three times (a comparison needs only as many bytes as its operands can have); `AND #$FF`; `l *= 1` and `w = w & $FFFF` copy a variable to itself
  - [x] (found 2026-12-28 with a case for a planted fault) Values that only select bytes are computed: `b = w >> 8` loads both bytes and clears X, `(w >> 8) == 3` compares
        two bytes, `l >> 16` copies all of `l`, `b << 8 | c` goes through A and X, `if w & $8000` computes 16 bits and tests both bytes, `(w & $FF00) == $300` too.
        `_wide_operand_bytes()` has to know shifts by whole bytes, masks of whole bytes and values made of bytes, `_emit_truth_branch()` only the bytes of the mask that are not 0
  - [x] (found 2026-12-28) `(b & 4) == 1` and `(b | 1) == 2` can never be true: known to the compiler. The same for constants that the value cannot reach (`(w & $FF) < 300`,
        `b >> 4 > 15`), and `w < $300` compares a low byte that does not matter
  - [x] (found 2026-12-28 while looking at the code of the item above) A shift to the right by a constant works with all bytes of the value: `b = l >> 20` copies `l` to `MATH0` and
        calls `RSHIFT32`, `(l >> 9) & 7` shifts three bytes, `(w >> 4) & $F` both bytes of `w`. The count, the mask and the number of bytes that are wanted say which bytes matter
  - [x] (found 2026-12-28 by the new random programs of the profile "bytes", all three in the changes of this day) `lap.w[1] = lap.l << 8 | (m << 16 | lap.s.v)` in a union: a
        byte was read after it had been overwritten; `w = (l >> 8) * 3` lost the high byte; `255 - (b + $FFFFFFFF)`: internal error, the sum of the constants has more than 32 bits. Later that day: `pw^ = wa[i] << 8` when
        pw points to that element, `b * (~256 << 255)` (264 bits, allowed for the complement), and by the matrix `shift` `(b >> (b + c)) - w`, whose count needs 16 bits
  - [x] (found 2026-12-28 by random program 61092; my own regression of the same day) `la[i] += pb[f(b)]`, `la[i] |= (pb + (pw - @wa[0] & 1))^`: the index of `la` waits in X while
        the distance behind `pb` is computed, which uses X, too, or calls a routine (`_place_operands()`)
  - [x] (DONE 2026-12-28: `_MAX_JOINS`, `check_cli.py`: `long-sums-in-time`) (found 2026-12-28 by `check_damage.py` with a time limit; my own regression of the same day) A sum of 300 variables is compiled in 12 s instead of 0.4 s: `_merged_bytes()` searches the
        whole rest of the expression at every addition. Nothing in the tests notices a slow compiler
  - [x] (found 2026-12-28 by the user: test E of benchmarks.zap needs 35 instead of 34 jiffies; my own regression of the same day) `while k <= max - 1` in the sieve compares the high byte
        in A (`k >> 8 < $20`), not in X, where the next pass can use it: `LDA k+1` instead of `TXA`. `make tests` has no sieve: a case with the inner loop of test E
  - [x] (found 2026-12-28 by random program 62025 of the profile "bytes"; older than this day) `u.w[2] = u.s.v >> 16` in a union with v at an odd offset: the low byte is written over the
        high one before that is read: `_emit_wide_shift_assign()` looks for overlapping bytes only in the first two of the four bytes of v
  - [x] (found 2026-12-28) A constant whose value depends on the width of the expression around it (`w + 5 / -3`, `l + (-5 >> 1)`: CONST-13) is computed at run time, with
        a call of the division
  - [x] (found 2026-12-28) `measure.py faults --count 0` ends with "the probes change the code": a probe asks for the label of constant data before the program does, so that the labels
        have other numbers; `_multiply_steps()` keeps its results and must not be in `PURE`
  - [x] (found 2026-12-28 by the planted faults that nobody noticed, 293 of 13132, nearly all in the code of this day) Go through all of them: a case, a simpler compiler or a reason in
        `harmless.lst`. Found that way until now:
    - [x] my own regression of the same day: `a[b * c * d + 5]`, `t[b * c + 600]` read a wrong element when the sum passes 65536 (`13 * 71 * 71 + 5` is 2): `_range_inside()` answers
          "0 to 65535" when it knows nothing, and 0 as the least value counts as proof that the index fits into 8 bits
    - [x] `((b + c) >> 1) & 127` in 32 bits is computed in 16 bits: `_low_bytes_shifted()` leaves out only bytes above the type of the operand, not those above its low bytes
    - [x] `NEG32` (0 - x with a computed x that has no place) makes the code longer and slower than the subtraction from 0 byte after byte
    - [x] `poke()` / `peek()` at a constant address counted as an access that needs Y when a loop is planned; a hidden pointer for `@ps[i]` of a small array costs more than it
          saves
    - [x] `p += 256`, `w -= 512`, `l += 65536`: `LDA p+1 / CLC / ADC #1 / STA p+1` instead of `INC p+1`
    - [x] a compiler that keeps what it knows about `p^` when p changes was not noticed (`x = p^ / p += 256 / y = p^`, -O1)
- [x] (DONE 2026-12-29; bug 2026-12-28, found by the matrix `reference-truth-leaves` of `make certify`, a regression of this work) `(sb[f(1)] >> 8) == 0`: the value is always 0, and the call in the
      index is left out together with the element (a comparison whose result is known asked only whether the element is an operand in memory). `sb[f(1)] >= 0` and `sb[f(1)] > 65535` had
      this bug before; two cases, `check_statements.py effects` (new group, 1287 of 13860 programs showed it).
- [x] (DONE 2026-12-29: `Machine.fixed`, `check_runner.check_interpreter()`; at most 78 of 13313 results have to be judged again) (bug of the measuring tool, found 2026-12-29) `measure.py faults` keeps the machine of the interpreter for every program (`suites.interpreted()`), but the memory at fixed addresses is one object
      for all of them (`FIXED`): a process that runs several programs with a fault compares it with the values of the last one ("the memory: 282 byte(s) differ"), and the
      fault counts as noticed. 11 of 12839 faults of the last complete run, 7 of 11958 on 2026-12-27, and perhaps some with a variable at a fixed address
- [ ] Ideas of this work, no bugs:
  - [x] (DONE 2026-12-29: `_gen_step_assign()`, `_places_in_x()`; 6 cases `statements:step*`) (idea 2026-12-28, no bug) `x.n += 1`, `ww[1] += 1`, `ww[i] += 1`, `bb[i] -= 1`: `LDA / CLC / ADC #1 / STA` with a carry into the next byte; only a plain variable gets
        `INC`. A place that the linker knows needs `INC x+6` (`INC / BNE / INC` for a word), an element with its index in X `INC _BB,X` (7 instead of 13 cycles)
  - [ ] (idea 2026-12-28, no bug) `@g[i][j]` and `q = @ps[i]` of a small array: the distance is computed in 16 bits although it fits into 8 (index in A, then `+ <label`)
  - [ ] (idea 2026-12-28, no bug) `sa[i].data^` and `g[i]^` (the first element of an array field or of a row) compute an address, `sa[i].data[0]` uses an index register:
        `_take_apart()` takes only the name of an array apart
  - [ ] (idea 2026-12-28, tried) -O1: `LDX m` of a value that is already in X, only for N and Z: `CPX #0` (1 cycle and with an absolute address 1 byte less, when the carry
        is not needed). -0.07 % bytes in the cases (recursion), but `older-351` gets longer: `asm_flow.py` takes the register of a loop from the loads and does not know `CPX #0`
  - [ ] (idea 2026-12-28, no bug) A mask with a zero byte (`w & 256`) loads that byte in A/X: `LDA w / AND #$00`
  - [ ] (idea 2026-12-28, no bug) -O1: `STA MATH0` … `LDA MATH0` / `STA MATH_STACK` of a value that is not needed in `MATH0` any more: store it into its last place at once
- [x] (DONE 2026-12-29: `Tests` and Pages passed with `a0372b2f`) (found 2026-12-28 by the user: failed runs on GitHub)
  - [x] (DONE 2026-12-28: `check_docs.py`, `liquid_tags()`) Pages: the website is not built since 2026-12-20: Liquid takes `{{1, 2}` in docs/ERROR_MESSAGES.md for a variable. `check_docs.py` has to find `{{` and `{%` outside of
        `{% raw %}`
  - [x] (DONE 2026-12-28: the scope stands in front of its call) Tests: `asm:depth-of-the-stack-in-a-routine-called-at-the-end-of-another-one` uses a scope of ca65 before its definition; ca65 2.19 of Ubuntu (it calls itself 2.18) rejects that,
        the newer one on the machine of the user accepts it. So do the 5 programs of `check_invariance.py` made of it, and `measure.py faults` cannot begin
  - [x] (DONE 2026-12-28) `check_damage.py` does not find the line in the messages of that version (`x.s(36): Error`, not `x.s:36: Error`): 7 programs called failed
  - [x] (DONE 2026-12-28, decided by the user: `make certify` runs locally, `certify.yml` is deleted; `test.yml` checks the documentation, too) Certify: never finished, the job ends
        after 5 h 55 min
- [x] (DONE 2026-12-29: all noticed or harmless) (found 2026-12-29 by all planted faults of the tree of `8d326523`: 13381 faults, 13373 noticed, 229 harmless) The programs of the tests got shorter in the steps 4 and 5 of the unused
    values: 8 faults that no test notices any more, and one entry of `harmless.lst` that a test notices. One by one: a case, a simpler source, or an entry with the reason
  - [x] (DONE: `check_cli.py`: longer sums and `--keep-globals`) `CodeGen.folded` (3): the program of `long-sums-in-time` was left out as a whole, nobody read its results
  - [x] (DONE: parameters of three cases are read again; two simpler sources) `CodeGen._may_run` (1), `CodeGen._emit_init_slots` (1), `_emit_word_div_const.negate` (1, code changed)
  - [x] (DONE: 2 cases in `loops.zap`) `WriteAnalysis.__init__` (`with_asm`), `WriteAnalysis.is_private` (1); entry `self.recursive.add(name)`
- [x] (DONE 2026-12-29; the job passed with `a0372b2f`) (found 2026-12-29 by GitHub Actions, reported by the user) The job `windows` of `test.yml` failed at its first real run (18.5 minutes of tests, 6 failures; `zapc.exe` was built; the
    screenshot does not show the result of its trial):
  - [x] (DONE 2026-12-29: `module_system._decoded()`, option `;; crlf` of a case, `lexer.zap:line-ends-of-windows` and two more, `check_cli.py`: `line-ends-with-cr`) (bug of the compiler) A source with the line ends of Windows (CR LF): the CR belongs to the line, so the column of a message at the end of a line is one too large (`if` open at the end of
        the file: 7:2 instead of 7:1) and `'` or `'\` at the end of a line gives another message (`lexer:character-literal-at-the-end-of-a-line`, `…:escape-of-a-character-at-the-end-of-a-line`,
        `…:if-open-at-the-end-of-a-file`). `module_system.read_source()` reads bytes. PROG-9 and the reference do not say which line ends are allowed
  - [x] (DONE 2026-12-29: `check_cli.py`: `byte-that-is-not-utf-8-behind-a-byte-order-mark`) (bug of the compiler, found while looking at it) "The source is not a UTF-8 text" in a file with a byte order mark names another byte and a place 3 bytes in front of the right one, and
        the column counts bytes, not characters as in all other messages
  - [x] (DONE 2026-12-29: `Case.write()` for all tools, `directives.zap:incbin-does-not-change-the-bytes-of-a-file`) (tests) `run_cases.py` and `check_reference.py` write the files of a case with the line ends of the system: the text for `.incbin` is 2 bytes longer on Windows (`directives:incbin-between-routines`)
  - [x] (DONE 2026-12-29) (tests) `check_model.py`: takes the line out of a message of ca65 with `split(":")`, which finds the drive (`C:\…`)
  - [x] (DONE 2026-12-29: reference, Module Search) (tests) `check_cli.py`: `include-with-an-absolute-path` writes a path with `\` into a string of ZAP, where `\U` is an unknown escape. The reference has to say that a path in a source is written
        with `/` on every system
  - [x] (DONE 2026-12-29) (user) The order of the steps: `zapc.exe` is built and tried only behind 18 minutes of tests. The build (11 s) and its trial do not need the tests (`make.bat tests` runs the Python sources):
        first build and try, then the tests, so that a broken build is seen after 2 minutes
- [x] (DONE 2026-12-28; the job passed with `a0372b2f`, 2026-12-29) (found 2026-12-28 while preparing a Windows job of `test.yml`: nothing of the new test base was ever tried there; read and simulated here with the code page
    1252, line ends of Windows and processes that are not forked)
  - [x] (DONE: `compiler._use_utf8()`, `check_cli.py`: `output-with-a-code-page-of-windows`) The compiler: the listing on the standard output (no `-o`) ends with "UnicodeEncodeError" when a comment has a character that the code page of a pipe or a file
        does not know; file names in messages are written in that code page, not in UTF-8 as editors expect
  - [x] (DONE: `ModuleSystem._find_file()`) The compiler: names of missing files are shown with `\\` instead of `/`, and `/folder/x.zap` counts as relative there ("searched in …")
  - [x] (DONE: `make.bat`; `.gitattributes`: batch files with the line ends of Windows) `make.bat tests`: `check_runner.py`, `check_cli.py`, `run_cases.py` … end with UnicodeEncodeError at their first ✅ when the output is a pipe or a file (`PYTHONUTF8`)
  - [x] (DONE: `run_cases.load()`, `child()`) `check_reference.py programs` fails at once: processes that are not forked have no compiler (`runner.LOADED` is empty)
  - [x] (DONE: `run_cases.shown_path()`) `run_cases.py`, `check_damage.py`: `os.path.relpath()` raises ValueError when the cases are on another drive (`check_runner.py`: `C:` for temporary files, `D:` for the project)
  - [x] (DONE) `check_cli.py` expects texts of Linux for the errors of files
- [x] (DONE 2026-12-28: MODIF-8, `Parser._parse_modifiers()`, `declarations.zap:modifier-at-the-beginning-of-a-line` and three more cases) (found 2026-12-26 by a mistake in a new case; a decision of the user) A modifier belongs to the declaration in front of it, also over a line end:
    `byte ^pa[4]` / `#ZP word zw[10]` in two lines puts `pa` into the zero page, not `zw`, without a message. Proposal: `#ZP`, `#BSS`, `#KEEP` …
    at the beginning of a line are an error with a hint ("stands behind the declaration"); a list over several lines ends with `}` in the same line.
    **Decided by the user 2026-12-28: a warning**, for all modifiers (they are all read in one place, `Parser._parse_modifiers()`)
- [x] (DONE 2026-12-28) (found 2026-12-28) docs/PROGRESS.md describes the test suite that was deleted in step 19 of TEST_PLAN.md (363 pass-tests, `make test pass/…`)
- [x] (DONE 2026-12-28; not tried on Windows) (found 2026-12-28) `make.bat tests` does not run `tests/check_model.py`, `make tests` does
- [x] (DONE 2026-12-26: `CodeGen.peeked_labels`, volatile for regopt.py, `builtins.zap:every-peek-and-poke-of-an-element-is-performed`) (found 2026-12-26 with the older item about `poke(@A + 1, v)`) My own regression of the same day: `peek()` / `poke()` of the name of an array with an
    offset reach the element directly, without the mark for the optimiser: with -O1 the first of `poke(A + 1, 5)`, `poke(A + 1, 6)` and
    a repeated `peek(A + 1)` are left out (FN-9). emit() has to mark direct accesses, too.
- [x] (DONE 2026-12-26: `CodeGen.analyse_address()`, `loops.zap:peek-of-a-sum-in-a-loop`, `…:peek-with-a-word-counter`) (found 2026-12-26 while looking at the code of a new case) `for w = $9000 to $9400: poke(w, 1)`, `peek(w + b)` in a loop: the plan of the loop
    does not know that `peek()` / `poke()` use a WORD variable in zero page directly, so a hidden pointer is set and moved that nobody uses.
    `peek(arr + w)` computes the whole address in every pass, `arr[w]` does not. One analysis of the address for both
    (`_gen_raw_location()` and `LoopCodegen._raw()`), with `_analyse_pointer()` for pointers and names of arrays.
- [x] (DONE 2026-12-26: `check_for_bounds()` in the width of the variable, `loops.zap:bounds-with-a-complement`) (found 2026-12-26 by a new case for a planted fault) `for b = s to ~200` with a BYTE ends at 55 (CONST-12, correct), but the check of the
    bounds computes `~200` in 32 bits and warns that the loop never ends (`sema_shared.check_for_bounds()`).
- [x] (DONE 2026-12-26: `Symbol.has_place`, `loops.zap:offset-of-a-loop-without-room-in-zero-page`) (found 2026-12-26 by irqfuzz.py 5036 …) My own regression of the same day: with a full zero page the hidden offset of a loop had no place ("Symbol '_MAIN$_FOR_OFS_11'
    is undefined" from ca65): since the morning an offset is used outside of zero page, too, but storage.py left it out like a pointer
- [x] (DONE 2026-12-26: `ast_walker.variables_in()`, `enums.zap:member-as-an-argument-in-an-index`) (found 2026-12-26 by the random programs 910069 … 910382) My own regression of the same day:
    `poke(@ba[f(Mode.SLOW)], 1)` was rejected ("Undefined variable 'MODE'"): the search for loop counters in an index took the enum for a variable
- [x] (DONE 2026-12-26: `asm_flow.Return`, `regopt.global_liveness()`, asmfuzz shapes 1 000 239 to 1 000 242) (found 2026-12-26 with `loops-73`) -O1: MATH0 … count as needed at the `RTS` of every routine, because a function can return a LONG value in them; at the end of a
    procedure they are not: stores into them stay behind the last use
- [x] (DONE 2026-12-26: `_gen_long_in_place()`, `expressions.zap:long-sums-with-a-computed-operand`) (found 2026-12-26 while looking at the code of a new case) `l += b[w]`, `l += p^ + 1`, `l = f() + m` with a `long` variable l: the sum is computed into MATH0 and
    copied to l, four times LDA / STA too much; when both operands are ready, every byte can be stored where it belongs
- [x] (DONE 2026-12-26: `SemType.to_pointer`, `pointers.zap:arrays-of-pointers-as-addresses`, `…:address-of-a-pointer`) (found 2026-12-26 by a new case for `peek()` in loops) The name of an array of pointers plus a number moves by the size of what the pointers point to: with `byte ^table[4]`
    `table + 1` is one byte behind the beginning, not the element `table[1]`; with an array of pointers to a struct it is the size of the struct. In C, and for the
    interpreter, it is one element (2 bytes, PTR-3)
- [x] (DONE 2026-12-26) (found 2026-12-26 by `calls.zap:comma-behind-the-last-parameter`) The interpreter accepted a comma behind the last parameter: `proc f(byte a,)` (`tests/zapref/parser.py`)
- [x] (DONE 2026-12-26: `_marked(self._is_volatile_object(…))`, `ports.zap:elements-of-a-large-volatile-array`) (found 2026-12-26 while checking a planted
    fault) -O1: elements of a volatile array with more than 256 bytes are reached with a pointer that is not marked for
    the optimiser: `a = va[i]` / `b = va[i]` reads once, `x = va[i]` twice as well (VOL-1). Only data behind volatile pointers were marked
- [x] (DONE 2026-12-26: `_emit_wide_shift_assign()`, `ports.zap:shifts-of-volatile-variables`) (found 2026-12-26 by a planted fault) `v <<= 8` and
    `v = v >> 8` with a volatile `word` / `long` read only the bytes that they keep, `v <<= 2` reads and writes every byte twice (an interrupt sees the
    value between), against VOL-1. Only a shift by one bit can be done in the variable
- [x] (DONE 2026-12-26: `_emit_call_args()`, `calls.zap:plain-arguments-in-front-of-a-call-that-does-not-change-them`) (found 2026-12-26 by planted faults)
    Arguments wait on the CPU stack without need: values for memory beside every later call, although the slots are never shared with it; plain variables for
    registers also when the later call cannot change them; `f(n, p + 1, q + 2)` and `g(w + 1, p + 2)` although X and Y can be filled first
- [x] (DONE 2026-12-26: `probes.tried`; the probes of 1889 faults take 2 minutes) (found 2026-12-26, part 3 of the measurement of codegen_expr.py) `tests/measure/probes.py`: a probe in a function that calls itself (`_width()`,
    `_wide_operand_bytes()` …) computed the values of all faults on every level, so the work grew with a power of the depth of an expression:
    not finished after one hour. While the value for one fault is computed, the calls below take this fault and compare nothing
- [x] (DONE 2026-12-26: `run_cases.child()` ends them) (found 2026-12-26 at the same time) `run_cases.run_jobs()`: a job that reaches its time limit left the processes that it had started; they
    went on with their work, each with its own limit
- [x] (DONE 2026-12-26: `ports.zap:port-behind-a-pointer-read-although-its-value-is-overwritten`) (found 2026-12-26 while reading `_elim_dead_stores()`) `x = p^.status` in front of `x = 2` is left out as a dead store also when `p` is an
    ordinary pointer to a port struct (or to a struct with a port): the read has to stay (PSTRUCT-7). `_expr_reads_port()` looks only at the
    variables, not at the data behind the pointers; `high(p^.data)` asks the same function
- [x] (DONE 2026-12-26: `builtins.zap:part-of-a-computed-value-as-an-address`) (found 2026-12-26 by `loopfuzz.py`, seed 92740; my own regression of part 10) `poke(loww(base + k), 7)`, also `peek()`: "KeyError: 'LOWW'"
    (`_gen_location_at()` looks for the result of the routine LOWW)
- [x] (DONE 2026-12-26: rule PSTRUCT-7, `ports.zap:ports-behind-pointers-and-in-structs`) (found 2026-12-26 by a planted fault: `StructField.is_port` is never read) Accesses to a port that is no variable are optimised with -O1: `v^.status` with a pointer to a
    `port struct` read twice is loaded once, `d.ctrl = 1` / `d.ctrl = 2` with a field `port byte ctrl` of an ordinary struct stores once. A port is
    volatile (reference), like a volatile member in C
- [x] (DONE 2026-12-26: `constants._subst()` returns the pointer with the values of its parts, `pointers.zap:number-plus-a-constant-pointer`) (found 2026-12-26 by a planted fault)
    `(P + Color.GREEN)^ = x` with a constant pointer P and a member of an enum: "Undefined variable 'COLOR'" at 1:1
- [x] (DONE 2026-12-26: `routine_operand()` is asked first, `pointers.zap:sums-with-the-address-of-a-routine`) (found 2026-12-26 by `expressions.zap:address-in-a-long`; my own regression of the same day) `w = @f + 1 + w` with a procedure f: "Undefined variable 'F'" at 1:1
    (`_is_volatile_data_access()` takes the name of the routine for a variable); no other test adds something computed to the address of a routine
- [x] (DONE 2026-12-26: `tests/zapref/checker.py`, ADDR-6 completed) (found 2026-12-26 by `check_reference.py cases` with new cases) The interpreter rejected `@SCREEN^.y` behind a
    constant pointer and `@data[3] - @data[1]` in constant arrays, accepted `struct S #PORT` without an address and `proc f() #PORT`; the reference did not mention the distance
- [x] (DONE 2026-12-26: `calls.zap:main-as-a-function-with-a-parameter`) (found 2026-12-26 by a planted fault without a case) `func byte main(byte a)` was accepted, only a
    procedure `main` with a parameter was an error (CALL-1); nobody passes the argument
- [x] (DONE 2026-12-26: `split_index()`, `CodeGen.crossing_labels`, `arrays.zap:elements-in-front-of-an-index-at-the-begin-of-the-memory`,
    `…:elements-on-both-sides-of-the-end-of-zero-page`) (found 2026-12-26 by a new case for a planted fault) `near[i - 3]` of an array at the fixed address $0002: `STA _NEAR-3,X` is an address below 0, ca65
    rejects the code ("Range error (-1 not in [0..65535])", condition 6)
  - [x] (DONE 2026-12-26: `a:` in front of such operands in `emit()`) An array at a fixed address that begins in zero page and ends behind it (`byte across[32] @ $00F0`), and an
      address in zero page plus an index (`P[i]` with `const word ^P = $00F0`): `ASL _ACROSS,X` and `LDX _ACROSS+1,Y` have a short form that ca65
      takes; there $F0 + 20 is $04, not $0104 (every variant)
- [x] (DONE 2026-12-26: `arrays.zap:index-that-overflows-8-bits-on-the-way`) (found 2026-12-26 while writing cases for planted faults of `_low_byte_exact()`) The count of a shift in an index of BYTE values is computed in 8 bits:
    `t[one << (i + 156)]` with i = 100 reads t[1] instead of t[0] (EXPR-5: an index has 16 bits, so the count is 256)
- [x] (DONE 2026-12-25: one `SymbolTable` with structs, enums and routines, `constants.py`, `check_call()`, 3140 → 2360 lines) (part 12) Semantic analysis: the same things are said twice: `is_struct` beside `struct_info`, `is_array` beside `array_dims`, the tables of structs,
    procedures and functions passed beside the symbol table that knows them, the scope of a routine built in four places, the check of the number of arguments
    in calls and call statements, addresses of `peek` and `poke`, place of a statement added in five wrappers, constants evaluated in sema.py and constsubst.py.
- [x] (DONE 2026-12-25: `constants._subst` / `_evaluate` give value and element size together: 250 terms 0.3 s, 1000 terms 4 s, also with `-O1` when the values are not known) A long chain `a + b + c + …` is compiled very slowly (a sum of 1000 terms: 11 s on 2026-12-22; since the constant pointers of PTR-3 /
    PTR-4 `pointee_of_constant()` walks through both operands at every level again: 80 terms 7 s, 250 terms more than 100 s, found
    2026-12-25): evaluate the operands first, ask for the constant only where both operands have one, fold and check a part once
- [x] (DONE 2026-12-22: `ProcTable` and `FuncTable` share `_RoutineTable`, one routine per name, hidden procedures in `private` like the functions; namecombo.py unchanged) `ProcTable` keeps several procedures of one name, but `module_names.py` makes every name unique before: the lookup by file and the export checks look dead (step 13)

- [x] (DONE 2026-12-21, `modules.zap:enum-of-an-included-module-as-a-type`) My simplification of the exported types left out the enums (they are declarations, not top-level items): `lib/types.zap` could not use ERRNO of `lib/errno.zap`. The planted faults of that loop survived because no case used an included enum as a type, not because the loop was dead; the older tests noticed it
- [x] (DONE 2026-12-20) The parser has the code for a list `{ … }` three times (`parse_init_value`, the initializer of a declarator, struct literals): one function (found 2026-12-20)
- [x] (DONE 2026-12-20) The initializer of a constant array or struct is only checked when the code generator needs its data: a wrong value in an unused constant is not reported (found 2026-12-20)

- [x] (DONE 2026-12-29: 13337 faults, 13099 noticed, 238 harmless, none left) (found 2026-12-29 by all planted faults of the tree of `0b9de133`: 13335 faults, 13062 noticed, 227 harmless) 46 faults that no test notices and 6 entries of
    `harmless.lst` that a test notices now. One by one: a case, a simpler source, or an entry with the reason
  - [x] (DONE 2026-12-29: 14 cases in `asm.zap`; `Code.is_code()`: no code behind a jump when data follow; three conditions without an effect removed) `asm_flow.py` (28): code that the program enters behind a jump to an unknown place (`_leave()`), what such code reads and changes, `update_needs()`
  - [x] (DONE 2026-12-29: `Code._parse()`, `asm.zap:machine-code-in-an-array`) (bug, found 2026-12-29 while looking at them) `-O1`: machine code in a variable (`jsr _BUFFER` or `jmp _BUFFER` in an `asm` block, `byte buffer[20]`): the optimiser takes the label for the code
        behind the variables, the start of the program, so the variables that the code in the array changes keep their old values
  - [x] (DONE 2026-12-29: `arrays.zap:constants-deep-inside-of-an-index`, `expressions.zap:long-result-with-an-element-and-a-shifted-value`, 4 harmless) `codegen_expr.py` (11): `_without_constant()` / `split_index()`, `_may_overlap()`, numbers of labels
  - [x] (DONE 2026-12-29: `builtins.zap:poke-through-a-pointer-beside-an-element-in-a-loop`, the others harmless) `codegen_loops.py` (2), `compiler_pipeline.py` (4), `compound_assign.py` (1): conditions of small arrays in loops, numbers of hidden names
  - [x] (DONE 2026-12-29: removed, a case or `long-sums-in-time` notices them) Entries of `harmless.lst`: `CodeGen.folded` (3), `_plan_small`, `_gain_of_offset`, `constfold._simplified`
  - [x] (DONE 2026-12-29: `Code._find_entries()`, `asm.zap:address-of-code-without-a-name`, `…:second-jump-of-a-table-of-jumps`) (bug of step 1 of the unused values, found 2026-12-29) `-O1`: unknown code can reach a place in an `asm` block that has no name: `lda #<(*+9)` / `sta _VECTOR`, `here = *`, and
        `vector = @jumps + 3` with a table of `jmp`. What the code there changes is not known to the callers
  - [ ] (idea, no bug) `(l << 24) >> 4` with 32 bits: all four bytes are shifted twice (28 instructions); `algebra.py` could make one shift and a mask of two shifts in different directions

## Follow-ups of optimisation C1 — indexed addressing of small arrays (2026-12-10)

- [x] (REJECTED by the user 2026-12-14: an index is either BYTE or WORD and the two types are handled differently; a WORD index always counts with all 16 bits, also for a small array) WORD index into a small array (<= 256 B) still uses the TMP0 pointer path; could use the low byte in Y (changes only out-of-bounds behaviour)
- [x] Pointer-variable subscripts `p[i]` (p in zero page, byte element, BYTE index) → `LDY i / LDA (p),Y` instead of TMP0 arithmetic (rare in current code: 6 uses) — DONE 2026-12-12
- [x] (DONE 2026-12-26: elements in a port struct are reached with an index register, `ports.zap:elements-of-a-port-in-a-loop`) PORT arrays keep the TMP0 path (deliberately; revisit if indexed port access is needed)
- [x] Multiplication by a constant is inefficient: `i * $100` → 8× ASL/ROL instead of a byte move; `i * 10` goes through TMP3/TMP4 in 16 bit; several variable indices of a multi-dim array with an odd stride call `__MUL8_A` — DONE 2026-12-12: Horner scheme in `_gen_index_multiply`, byte moves for multiples of 256
- [x] `switch arr[i]` is rejected ("SWITCH expression must be a value" — array element is an LVALUE); `switch` of any element expression should be allowed — DONE in C7 (sema accepts element / field selectors)
- [x] `_gen_field_access`: the `ptr^.array_field` branch emits `INC A+1` (not valid code); currently unreachable because `p^.arr` is rejected earlier — remove or fix together with supporting `p^.arr` — DONE 2026-12-12: it was reachable (`p^.arr[0] = v`); replaced by `_gen_location`, `p^.arr[i]` works
- [x] Struct base memo slots (`__SBM_n`, `_predeclare_struct_base_memos`) are still declared for small struct arrays that no longer use them (harmless shared slot, but dead locals) — DONE 2026-12-12: removed: the memo was wrong after branches and calls
- [x] Loop strength reduction (running pointer, arrays > 256 B) costs +2 cycles/iteration on 6502 after the Y=0 / hoisted-constant fixes (`LDY #0` and `LDA #k` per access); a correct hoisting needs a register the loop condition does not clobber — DONE 2026-12-13: replaced by the hidden pointers of `codegen_loops.py` (the old version was also wrong, see PROGRESS)
- [x] (obsolete 2026-12-26: `_index_reg_holds()` ends at every label except the one behind a skipped carry) Index register cache treats only `__ZAP_(then|else|endif|REL_*|endwhile|CMP_*|INC_WORD)_N` labels as forward-only; extend carefully when new label kinds appear

## Follow-ups of optimisation C2 — conditions as jump code (2026-12-10)

- [x] Boolean values assigned to a LONG target (`l = a && b`, `l = a < b`) and booleans nested inside arithmetic (`x = (a<b) + 1`) still go through the RPN / `_gen_logical` LAND/LOR code; route them through `_gen_bool_value` (+ zero-extension into MATH0) and remove the duplicate logic — DONE 2026-12-12: all booleans go through `_gen_bool_value`
- [x] (DONE 2026-12-13: `_emit_direct_compare`) `_emit_relational_branch_impl` emits `CPX #$00` / `BCC` for constants with a zero high byte; fixed only by the -O1 peephole `_drop_never_taken_bcc` — emit the short form directly (also helps the default variant)
- [x] (DONE 2026-12-13: `_gen_bool_value`, when the carry decides) Single relation as a value could be branchless (e.g. `a < b` → `LDA a / CMP b / LDA #0 / ROL / EOR #1`)

## Follow-ups of optimisation step 3 — register value tracking `regopt.py` (2026-12-11)

- [x] `volatile` modifier implemented (2026-12-11, variant B: all variables optimised, `volatile` / `@addr` / `#PORT` never) — BIOS (other repo) must declare its interrupt-shared variables volatile: `SYS_TMR`, `ACIA_WPOS`, `ACIA_BUFPTR`, the ACIA receive buffer and everything `VGA_ON_TIMER` (called from the IRQ) shares with the main program
- [x] (DONE 2026-12-15: the shift was folded already when its carry is not needed; what was missing: `LDA #0 / ADC #>label` with the carry clear → `LDA #>label` (a result that is the operand itself); -0.09 % code; `asmfuzz.py` with symbolic immediates) Found 2026-12-15: regopt does not fold shifts of a known A: `LDA #$01 / ASL A / TAY` stays (with `LDA #$02` the carry is known, too); seen in test 147 after `_gen_split_index()`, where the index is known only to regopt
- [x] (DONE before, checked 2026-12-15: `asm_flow.Facts` gives regopt the values that all paths leave in A / X / Y and in variables (`_entry_state()`): behind `endif:` no reload of what both branches stored. Tried 2026-12-15 and dropped: the carry behind labels that only BCC / BCS reach. In the same round another segment can delete the branch (never taken) or make it a JMP and then remove the CMP / SEC in front of it, because the liveness of the round does not know that the carry is used (`asmfuzz.py`: 18 of 30 000 programs wrong). With the carry made live at such labels it is correct, but costs as much as it gains: +8 bytes, -71 cycles in all tests, up to +15 cycles in a test) Values are not carried across labels: reloads after a merge point (e.g. `else:` reached only by branches with the same A) remain — needs predecessor-aware merging, safe only together with `volatile`
- [x] Peephole rules overlapping with regopt removed by measurement (2026-12-11, `generated_tests/opt_audit/rule_ablation.py`, see PROGRESS "Peephole consolidation")
- [x] Remaining peephole rules with a small measured benefit that regopt could absorb: Rule A (STA/STZ same address, +4 B), 8-instruction AND/ORA/EOR temp shuffle (+2 B), OPT-10 `LDA addr / TAX` → `LDX addr` (+2 B), OPT-7 CMP #0 incl. carry use (+340 B — regopt handles only the N/Z case); re-run rule_ablation.py after every regopt extension — DONE 2026-12-12: all value-dependent rules moved to regopt.py
- [x] (DONE 2026-12-13: `_pointed_bytes`, test pass/357) Indirect WORD load into a variable is emitted as `LDA (p),Y / TAX / DEY / LDA (p),Y / STA d / STX d+1`; emit `STA d+1` directly in codegen (the peephole pass that did it was removed — it hurt more than it helped, and after regopt it is unsafe)
- [x] (DONE 2026-12-15: LONG through MATH0 see `BytePlace`; constants of register arguments are loaded directly already; regopt removes `PHr … PLr` when the register holds the same value again (also `PHA / PHX … PLX / PLA` around the stores of memory parameters) and makes `LDr #n` of a pull of a number; -0.20 % code with -O1; `asmfuzz.py` with a branch between push and pull) Remaining audit findings are codegen-level: copies through `__MATH0` (LONG, ~170), PHA/PLA of constants for 3 register arguments (~130) — see plan C3/C5
- [x] (DONE 2026-12-15: `_gen_reg_args_a_last()`: only register parameters and values without side effects (`_order_free()`): X / Y first, A last; when the code of a later value changes a filled register it is generated again the old way (argcombo: 604 times new, 116 times the old way). regopt loads a symbolic value on the stack again in its spelling (`_immediate_spelling()`); -0.11 % / -0.27 % code; test pass/378) Found 2026-12-15: two computed register arguments (`p2(g + 1, g + 2)`): the first one waits on the stack while the second one is computed (`PHA … PLA`); the one for X / Y could be computed first when nothing in it has side effects. Also the register arguments in front of memory parameters (`LDA #<v / PHA / LDA #1 / STA _FILL$N … / PLA / JSR`): symbolic values (`#<v`) could be loaded again like numbers

## Follow-ups of optimisation C3 — register arguments, 8-bit memory operands (2026-12-11)

- [x] (DONE 2026-12-13: `_can_read_late` asks `WriteAnalysis.may_write`) `global + f()` (left operand a global that the call might change) still keeps the left value on the stack (`LDA g / PHA / JSR f / STA TMP0 / PLA / CLC / ADC TMP0`); evaluating f() first and using `ADC g` needs per-function side-effect information (which globals a function may write)
- [x] 16-bit `+ - & | ^` with an addressable operand still goes through ADD16/SUB16 or TMP spills in some paths (`LDA lo / CLC / ADC m / TAY / TXA / ADC m+1 / TAX / TYA` would avoid MATH0) — DONE 2026-12-12: `_gen_inline_alu`; ADD16/SUB16 no longer exist
- [x] SUB with a computed right operand and an addressable left (`3 - f(x)`) needs a temporary; `EOR #$FF / SEC / ADC m` (negate-and-add) would avoid it — DONE 2026-12-12
- [x] (DONE 2026-12-14: `_multiply_steps`, 8-bit products never call a routine) Several variable indices of a multi-dim array with an odd stride build the offset via `__MUL8_A` (expression MUL); use `_gen_index_multiply` per term

## Follow-ups of optimisation C5 — WORD/LONG without MATH0 copies (2026-12-11)

- [x] (DONE 2026-12-13: `_pointed_bytes`, `_prepare_operands`, `_emit_shifted_bytes`, tests pass/357, 360) Remaining copies through `__MATH0` (~100 in tests): elements of LARGE arrays (TMP0 pointer path), dereferences (`l + p^` — could use `(zp),Y` with Y = 0..3), `l *= 2` (shift chain `ASL / ROL ×3`)
- [x] (DONE 2026-12-15: `BytePlace`: `return x + y` byte after byte into MATH0, an argument `f(a + b)` into the parameter, elements with a constant index of small arrays through `_try_wide_assign()`, shifts in place with the index in X; -0.8 % code with -O1; test pass/375. The result of a call stays in MATH0 and is copied from there, as is a nested expression `x & m | a`) Copies through `__MATH0`: LONG function results and arguments; shifts of elements in their place (`la[2] <<= 2`, `la[b] = la[b] << 1`: `ASL la+8` is possible, with an index only in X)
- [x] BYTE arithmetic semantics are asymmetric — resolved 2026-12-10: ADD/SUB promotion is symmetric in every wider context (WORD/LONG target, element, field, argument, return, pointer offset, array index, WORD-typed operand); see PROGRESS "Symmetric ADD/SUB promotion"
- [x] A comparison is evaluated in the width of its wider side (C-like) — user decision 2026-12-11, implemented (`_promote_compare_operands`)
- [x] (checked 2026-12-13: the code is already `LDX #0 / ASL A / BCC / INX` for × 2 and `STZ TMP4 / ASL A / ROL TMP4 …` for more) Promoted BYTE index/argument arithmetic: `LDA i / ASL / LDA #0 / ROL` would be shorter than the generic 16-bit `STA TMP0 / STZ TMP0+1 / ASL TMP0 / ROL TMP0+1` for byte × 2^k
- [x] Tests 200/206/207 dump a fixed zero-page window, so any change of temporary allocation shifts their expected output; dump the variables by label instead (simulator config) to make them layout-independent — DONE 2026-12-12: tests 200, 205, 206, 207 record their results at fixed addresses

## Requested by the user (2026-12-11)

- [x] (DONE 2026-12-13: 13 of some thousand places in the tests are left, the sizes are only estimated; `BRA` for near jumps on the 65C02, `short_jumps()`) Short branches (Bxx) vs JMP: check that a short branch is used wherever the target is in range. It depends on code size; typically loops and SWITCH, possibly other constructs. Goal: a short branch wherever possible (today codegen emits "Bxx skip / JMP target" and relies on `_branch_inversion`, which uses conservative size estimates — audit the cases where the JMP stays)
- [x] The Action! compiler gets slightly better results for `test_f()` in benchmarks/benchmarks.zap: find out why and whether ZAP can do a similar optimisation — DONE 2026-12-12: the inner loop built the address of `POKE(scr + j, 255)` in TMP0 with a 16-bit addition; now `LDY j / LDA #$FF / STA (scr),Y` (15 → 7 instructions in the loop). Confirmed by the user's measurement on 2026-12-12: Action! 0.52 s, ZAP! 0.16 s
- [x] Fix the broken VS Code plugin zap-language: no icon, no name "ZAP! Language", no Details and no Features in the extension view. First findings (2026-12-11): package.json has `displayName` "Zap language support" (not "ZAP! Language") and `icon` icons/icon.png (present in the .vsix); the .vsix was repackaged at 11:28 by IDE_Integration/create_vsix.sh (modified in the working tree) — check the generated extension.vsixmanifest / [Content_Types].xml, the README/CHANGELOG pickup (Details, Features) and the packaging script — DONE 2026-12-11: after rebuilding the .vsix (vsce installed) the user confirmed icon, name, Details and Features are shown
- [x] Raise the language version to 0.9.6 — DONE 2026-12-11: version.py was already 0.9.6; README badge, plugin package.json (zap-language-0.9.6.vsix) and CHANGELOG ([0.9.6], [0.9.5] recovered from the old [Unreleased]) updated
- [x] (DONE 2026-12-13: `_gen_countdown`, `_emit_block_copy`) Loops generally run better from N down to 0: a counting loop such as the array-copy loop
    `LDX #$00 / L: … / INX / CPX #4 / BNE L` becomes `LDX #$03 / L: … / DEX / BNE L` (no CPX
    in every pass). Agreed form (user, 2026-12-11): `LDX #n-1 / L: … / DEX / BPL L` — `DEX / BNE`
    would stop before X = 0. BPL needs n ≤ 128; for 129..256 iterations use `LDX #n` with
    base-1 operands (`LDA data-1,X / STA dst-1,X`) and `DEX / BNE L`. Candidates: array/struct/string copy loops (`__ZAP_ARR_COPY`,
    COPY_BYTES), `for` loops whose variable is used only as a counter / index where the
    order does not matter, math routine loops

## Optimisations proposed by the user (2026-12-12) — after the open errors are solved

- [x] **Register loads that do not change in a loop → before the loop.** Example from benchmarks.s (`test_e()`, `for i=0 to max / flags[i] = 1`):
    `L: LDA #$01 / LDY #$00 / STA (__TMP0),Y / INC __TMP0 … / INC i … / LDX i+1 / CPX #$20 / BCC L`
    → `LDY #$00` (and `LDA #$01`) once before `L`. In general: any register that is set to the same value in every pass and not changed elsewhere in the loop.
    A longer peephole window does not help, because the loop can have any length. Proposal (regopt.py, which already has segments, branch targets and liveness over the whole program):
    1. build the control flow graph; a loop = a label `L` with a backward branch / `JMP L` and everything between them;
    2. for `LDr #k` (or `LDr m`, if nothing in the loop writes `m` and it is not volatile) inside the loop: `r` has no other definition in the loop and is not live at `L` from outside → move the load in front of `L`; when the loop is entered by `JMP __ZAP_for_next_N`, in front of that jump;
    3. the length of the loop does not matter, only the sets "registers / cells written in the loop". The same information lets values be carried across labels (see the item in the regopt section: value at a label = what all predecessors agree on), and solves the +2 cycles per pass of the running pointer (section C1).
    Estimate for the example: 34 → 30 cycles per pass. When `i` is used only for the running pointer, the test could compare the pointer with its end address and `INC i` disappears: → about 22 cycles
    — DONE 2026-12-12 (`asm_flow.py`, tests 334 and 335, `generated_tests/flow/`): constants and variables; also the loop variable stays in X / Y (`LDA i / CMP #40` → `INY / CPY #40`), so `for i = 0 to 40 / a[i] = 7` has 4 instructions per pass (before: 7)
- [x] **Registers that a called routine does not change.** Today every `JSR` makes A, X, Y unknown. Compute for every routine the set of registers it changes, over the call tree (fixed point; recursion and unknown targets = all registers; runtime routines `__MUL8` … included; ASM blocks: all registers, or read the instructions of the block). Then
  - a loop that contains a call can use the optimisation above,
  - a sequence of calls need not load the same value again (`LDA #1 / JSR f / LDA #1 / JSR g`).
    A register also counts as unchanged when the routine saves and restores it: `PHA … PLA`, `TXA / PHA … PLA / TAX`, `TYA / PHA … PLA / TAY`, on the 65C02 also `PHX / PLX / PHY / PLY`, and transfers `TAX / TXA / TAY / TYA` (`TSX / TXS` → give up). regopt already follows values through transfers and the stack, so the condition is: at every `RTS` the register holds the value it had at the entry of the routine.
    The same summary for memory (cells a routine reads / writes) would help the item "every JSR keeps all memory live". Do both proposals together: they need the same control flow graph and routine summaries
    — DONE 2026-12-12: `asm_flow.Routines` (registers kept, read, passed through; variables written), #asm routines included
Follow-ups:
- [x] A constant that is stored in a loop where A is busy: use a free X or Y, outside of loops, too — DONE 2026-12-12 (`LoopPass._constant_in_free_register`, `regopt._constant_in_free_register`)
- [x] WORD loop variable used only for a running pointer: compare the pointer with its end address and drop `INC i` — DONE 2026-12-13 differently: for elements of 1 byte the low byte of `i` is the index in Y, so one register serves both
- [x] Loops with a WORD counter: keep the low byte in X / Y like a BYTE counter — DONE 2026-12-13: `codegen_loops.py` and `LoopPass`; `for i = 0 to 2000 / flags[i] = 1`: 31 → 16 cycles per pass
- [x] (DONE 2026-12-15: the inner instructions of the blocks count, too) Found 2026-12-15: `Routines._interrupt_variables()` (variables that interrupt handlers write, for regopt) took only the instructions of the handlers, not those of their ASM blocks; a variable that only an ASM block of a handler writes counted as unchanged by interrupts (when it is not `volatile`)
- [x] (DONE 2026-12-15, user decision B: what a block reads keeps the value that the generated code gives it, as without -O1, but the language does not promise which one; a known block (only known instructions, labels @x of its own, branches to them, balanced pushes, no exit) has a summary: what it reads, what it may change, what it sets for sure) ASM blocks in a loop make all registers live; a block whose instructions are all known could be analysed like a #asm routine (needs a decision: may a block rely on registers set by the code before it?)

## One treatment of \<expression> in every place (requested by the user, 2026-12-12)

Checked with `python3 generated_tests/exprpos/exprpos.py` (49 expression shapes in 35 places of the grammar): no wrong value; what is rejected is documented. Done on 2026-12-12:

- [x] `case` accepts every constant expression (decided by the user) — one evaluator `sema.eval_const_expr()` for const, enum values, array sizes, addresses and case labels; all operators, SIZEOF, LOW / HIGH / LOWW / HIGHW
- [x] Struct initializers and struct literals: values evaluated like the right side of an assignment (`_init_slots`)
- [x] Default parameter values: calls, constants, global scope, width check; completed in the AST (`_fill_default_args`)
- [x] `until <constant>` with `break`; `if 0 ... else` lost the ELSE branch (dce.py)
- [x] Constants and SIZEOF visible in enum values and in array sizes of struct fields; enums, structs and constants may refer to each other in any order
- [x] Pointers and addresses can be stored in WORD fields and through `word ^`; `switch` accepts pointers
- [x] Function calls in global initializers
- [x] `~` and negative constants in the width of the evaluation; negative constants accepted in const, enum, return and case

Still open:

- [x] (DONE 2026-12-15: `_gen_in_context()` is the only call of `gen_expr()` outside of itself; `_gen_byte_op_with_mem_operand` uses `_gen_byte_value()`, deferred arguments `_gen_arg_value()`, POKE with a constant address `_gen_operand()`; the code of all tests, examples and benchmarks is the same byte for byte) Direct `gen_expr()` calls outside the shared functions remain in `_emit_call_args`, `_gen_byte_op_with_mem_operand`, `_emit_index_to_reg_uncached`; the matrices find no wrong value there

Intended differences (documented, no change): LONG passed to a WORD parameter, WORD to POKE / a BYTE parameter and LONG to PEEK need LOW() / LOWW(); a constant must fit into its type in const, enum, return, case

## Found during the check of the documentation (2026-12-12)

- [x] `#NOEXPORT` checked for functions, variables and constants, too — DONE 2026-12-12: an error (`symbols.check_exported`; decided by the user)
- [x] BIOS (other repo): src/system.zap:70 writes `CURSOR_CNT`, which is `#noexport` in src/vga.zap — an error now; remove the modifier or add a procedure to vga.zap — DONE 2026-12-12 (by the user)
- [x] Types of an included file without `.module` needed `#EXPORT`, procedures and variables did not — DONE 2026-12-12: everything of a plain file is visible
- [x] Conditional directives of ca65 (`.if` ... `.endif`) inside ASM blocks collided with the ZAP preprocessor — DONE 2026-12-12 (test 330)
- [x] `for i = 0 to 256` with a BYTE `i` never ends — DONE 2026-12-12: warning (`warn_endless_for`)
- [x] Recursive calls compiled without a warning, although locals are not on a stack — DONE 2026-12-12: warning when a local is needed after the call
- [x] BIOS (other repo): lib/atari/PIA.zap contains `.moduloe "PIA.zap"`, which is an error now (nothing includes the file); delete the line like in this repo — DONE 2026-12-12 (by the user)
- [x] (DONE before 2026-12-15 by the user: `phy` / `ply` in src/system.zap) BIOS (other repo): `IRQ_HANDLER` in src/system.zap saves only A, but changes Y (`ldy _ACIA_WPOS` … `iny`) — add `phy` / `ply`. With -O1 the program now keeps values in Y much longer (e.g. `LDY _ACIA_RPOS / CPY _ACIA_WPOS` … `LDA (buffer),Y`), so a received character can destroy them
- [x] (DONE 2026-12-27: `make pdf`, `make_pdf.js`; the last step before every commit) PDF versions in docs/ are older than the *.md files — regenerate (checked 2026-12-15: they were made by the VS Code extension Markdown PDF, yzane.markdown-pdf, "Markdown PDF: Export (pdf)" in each .md file; it runs only in VS Code (user). PDFs from 2026-06-16: ADVANCED_TOPICS, ARCHITECTURE, ERROR_MESSAGES, GETTING_STARTED, IDE_INTEGRATION, index, KNOWN_LIMITATIONS, ZAP_LANGUAGE_REFERENCE; STDLIB.md has no PDF)
- [x] VS Code extension: snippet `ford` and the AI prompt used `downto`, which does not exist — corrected in the sources, the .vsix has to be rebuilt — DONE 2026-12-12 (rebuilt and deployed by the user)

## Follow-ups of the operand / address rewrite (2026-12-12)

- [x] regopt: a local whose address is never taken (`#<LABEL` nowhere in the code) cannot be read or written through a pointer or by a called routine; today every indirect access and every JSR keeps all memory live (dead `STA _P$I` stores of parameters remain) — DONE 2026-12-12 (`Code.taken`, `Routine.looks_at`; for globals, too)
- [x] regopt: liveness of the registers at RTS from the actual callers (as is done for the flags) — DONE 2026-12-12 (`Flow.returns`)
- [x] `h.ptr[i]`, `pa[k][i]` and `(h.ptr + i)^` (pointer in a field or array element) — DONE 2026-12-12 (`pointer_subscript`, test 331)
- [x] `word_array[k] = pointer` is rejected ("Cannot assign address to lvalue") while `word_var = pointer` is allowed — DONE 2026-12-12: allowed for every target
- [x] (DONE 2026-12-14: `compound_assign.py`, test pass/366, `storecombo.py`) `a[f()] op= e` evaluates `f()` twice (documented: exactly `a[f()] = a[f()] op e`); evaluating the target once like C would need a temporary address — decision of the user (2026-12-14): once, like in C
  - found with it, the same cause: `a[i] += g()`, when `g()` changes the global `i`, reads one element and writes another one; `a[peek(x)] += 1` and `a[v] += 1` with a volatile `v` may read it twice
- [x] `@` of complex operands (`@arr[i + 1]`, `@p^.f`, `@m[i][j]`) — DONE 2026-12-12 (`_gen_address_of` uses `_gen_location`, test 324)
- [x] (DONE 2026-12-13: `_emit_block_copy`, test pass/356; loops instead of COPY_BYTES, which is gone) Small struct copies (≤ 4 bytes) could be inline instead of COPY_BYTES
- [ ] BIOS (other repo): rebuild with the new compiler and test on the hardware; interrupt-shared data must be `volatile` first (see below)

## Requested by the user (2026-12-12)

- [x] Documentation: the option for the 6502 is `-6502`, not `--cpu 6502` (user, 2026-12-12: `zapc adv_03_inline_asm.zap --cpu 6502 -O1` generated `STZ`, i.e. 65C02 code; `-6502` works). Correct docs/GETTING_STARTED.md lines 155 and 175 and docs/index.md line 28; no `--cpu` option will be added (the ca65 command lines with `--cpu` are right) — DONE 2026-12-12, also `--peepholes` → `-O1`
- [x] `compiler.py` silently ignored unknown options and extra arguments, which is why the wrong option went unnoticed — DONE 2026-12-12: an error (decided by the user); the same for unknown directives and stray names at the top level
- [x] Emit `.SETCPU` into the generated assembler according to the target processor (`.SETCPU "6502"` / `.SETCPU "65C02"`), so that ca65 rejects an instruction the CPU does not have — DONE 2026-12-12; for the 65C02 only when ca65 runs in plain 6502 mode, so that `--cpu w65c02` stays in effect
- [x] After that, check all tests and all examples — DONE 2026-12-12
- [x] After correcting the option also check the examples in the documentation (README, docs/*.md, IDE_Integration), not only the stand-alone source files: every command line must work as written, every ZAP code block must compile (fragments wrapped in a small program) and assemble for both CPUs — DONE 2026-12-12: `generated_tests/docs/check_docs.py` (389 blocks) and `check_messages.py`; run them after every change of the documentation or the language
- [x] examples/advanced/adv_03_inline_asm.zap: the locals `result` and `total` of `proc compute()` disappear (`_COMPUTE$RESULT` is undefined at assembly), `volatile` does not help. Cause: `prune_unused_locals()` (compiler_pipeline.py) removes locals not used by ZAP statements and does not look into ASM blocks, although the same scan exists for globals (`_walk_stmt`, AsmBlock). Solution: the `#KEEP` modifier after the initializer (`byte result = 0 #KEEP`; `byte result #KEEP = 0` is a syntax error) — DONE 2026-12-12: solved by the user with the `#KEEP` modifier in the example

## Follow-ups of VOLATILE (2026-12-11)

- [x] BIOS (other repo): replace the deprecated `#PORT` suffix (src/via.zap, src/acia.zap, lib/atari copies) by the `port` prefix; then remove the deprecated `#PORT` alias from the parser after a transition period
- [x] (DONE 2026-12-15: `*.expect` files of pass tests are checked by tests/run_tests.py in every variant; check_volatile.py became test pass/382-volatile-accesses and was removed) The test runner cannot observe volatile behaviour (no interrupts in the simulator); `generated_tests/volatile/check_volatile.py` checks the generated code — consider an "asm expectations" file type for tests/pass so such checks run in `make tests`
- [x] A FOR loop with a plain non-volatile variable as bound compares against the variable in every pass; if the body changes the variable, this differs from the documented "bound evaluated once" (pre-existing) — use a temp when the body assigns the variable or calls a procedure that may change a global bound — DONE 2026-12-11 (`ast_walker.stmts_may_write`, test 282)
- [x] Pointer to volatile data: `p^` reads are value-tracked by regopt (key = pointer); only the pointer variable itself can be volatile today — DONE 2026-12-12: a `volatile` pointer protects the data too; PEEK / POKE always performed

## Follow-ups of optimisation C7 — SWITCH (2026-12-11)

- [x] (DONE 2026-12-15: `label_cleanup.label_references()` for all three) Found 2026-12-15 (needed for a jump table): three passes remove `__ZAP_` labels that they think are unreferenced, each with its own idea of a reference (`_remove_unreferenced_labels`, `_branch_inversion`, `label_cleanup.py`): only jump and branch operands, `#<` / `#>` and equates count, a label in a `.word` table or in `JMP (table,X)` would be removed
- [x] (DONE 2026-12-15: `_gen_jump_table()`, also groups of WORD / LONG selectors; test pass/373, `switchcombo.py`) Jump table for dense BYTE switches (8+ consecutive values): `SEC / SBC #min / CMP #n / BCS default / ASL / TAX / LDA tbl+1,X / PHA / LDA tbl,X / PHA / RTS` (or `JMP (tbl,X)` on 65C02); real code (BIOS, examples) has 2–8 cases, so it pays off only for larger state machines
- [x] (DONE 2026-12-15: `_measure_temporaries()` restores the list of tables, too; found by `smallzp.py`; test pass/376: a table in an interrupt handler, which fails with the committed version) **Found 2026-12-15, in the commit of the jump tables**: with a small zero page (or temporaries of interrupt handlers) the code is generated on trial first; its jump tables stayed in the list → a table with case labels of the trial ("`__ZAP_case_103` is undefined") or a label twice ("`__ZAP_jumptable_63` is already defined"), the program could not be assembled
- [x] (DONE 2026-12-15: `_case_ranges()`, from 3 values; the following tests compare with shifted values, A is not restored; test pass/374, `switchcombo.py` with ranges) Range cases: consecutive values with the same body could be tested as a range (`SEC / SBC #lo / CMP #n / BCC case`)
- [x] (DONE 2026-12-15: `_transfer()`: behind BCC C = 1, behind BCS C = 0, behind BNE the value of N and Z is 0 (not in decimal mode); -0.06 % / -0.17 % code with -O1; COPY_BYTES16 now keeps X for its callers, its rest loop is 3 cycles slower per byte) Found 2026-12-15: regopt does not know the flags behind a branch that was not taken (`CMP #3 / BCC case / SEC`: C is 1 already, `BNE x` → Z = 1); the switch ranges leave out such a `SEC` themselves
- [x] (DONE 2026-12-15, no error of the compiler: all 4 variants give 1899 = $076B, like a model of the same algorithm in Python. The sieve of BYTE magazine (e.act) keeps only odd numbers, flags[i] is 2·i+3: 8192 flags are the odd numbers 3 … 16385, with 1899 primes (1900 up to 16385 with the 2). The calculator counts the primes up to 8192: 1028. The comment "should be 1028" in benchmarks.zap is wrong) (user, 2026-12-15) `test_e()` in benchmarks/benchmarks.zap gives another number of primes than <https://pocitat.cz/prvocisla-kalkulacka/> — find out where the error is (compiler, the benchmark or the comparison)
- [x] (DONE 2026-12-15: `_emit_far_branch()`: `BEQ near / JMP next`, branch inversion shortens it when the label is near; test pass/374 (WORD and LONG), which the committed version cannot assemble) **Found 2026-12-15 by `switchcombo.py` (seed 34), older than the jump tables**: a SWITCH over a WORD / LONG value branches over the tests of a group of the same high bytes with `BNE next`; with about 20 values in one group that are not close enough for a table the distance is more than 127 bytes ("Range error", the program cannot be assembled)
- [x] (DONE 2026-12-15: `_movable_cases()`: the order of the tests stays (the first case is the fastest one), the body of the last test follows the chain when nothing falls into it or out of it; BYTE selectors) Case bodies are placed in source order; placing the body of the last test right after the chain would save its JMP
- [x] (DONE 2026-12-25: `Code.tables`, `Flow`; loops with a large switch 4 to 10 % faster) -O1 knows little about a routine with a jump table (found 2026-12-25 with a shape of asmfuzz.py; the code is right, only longer than
  necessary): (1) `Routines._interrupt_variables` takes `JMP (table,X)` / `JMP (TMP0)` for the end of an interrupt handler that goes on in
  the operating system, so nothing is assumed about any variable of the routine; (2) the labels of the table can be entered "from anywhere":
  all registers are needed at the RTS behind them, no loop with a case label is closed. Leaving out the jump in (1) alone is wrong: a
  handler with a `switch` would not be found any more. `Flow` should know where the jump goes: `.word` lines behind `__ZAP_jumptable_n`,
  the table of `JMP (TMP0)` is the one of the last `LDA __ZAP_jumptable_n,X` in front of it (then `_place()` must not put code in front of it)

## Follow-ups of the mixed-width expression audit (2026-12-11)

- [x] (obsolete 2026-12-26: `make certify` runs all matrices; `--suite` and tests/pass are gone) Full matrix check: `python3 generated_tests/combo/combo.py [context-filter]` (205 expressions × 30 contexts × 4 variants, ~1 min on 16 cores); run it after every change to expression codegen. `--suite` regenerates tests/pass/267–276 (do not edit those by hand)
- [x] (DONE 2026-12-13: `_emit_wide_alu`) BYTE operands promoted to LONG use the ADD32 / SUB32 routines (`l = b1 + b2`); the C5 inline ALU could handle zero-extended byte operands too (`CLC / LDA b1 / ADC b2 / STA d / LDA #0 / ADC #0 / STA d+1 …`)
- [x] (DONE 2026-12-13) 8/16-bit compare with a computed right operand and a plain left one stores the right one in TMP0; swapping the operands (mirrored relation) would CMP the plain one directly
- [x] `MUL16_8` is documented as "16x8=24 multiply" but shifts the multiplicand only within 16 bits (bits beyond 16 are lost); it is used only where the low 16 bits matter — fix the routine or the comment — DONE 2026-12-12: comment corrected; LONG products use MUL16
- [x] gen_assign still has many store paths for array elements / derefs (Case 1, 2a, 2b, ZP pointer, pointer arrays, small arrays); all now evaluate the RHS through `_gen_store_value`, the address part could be unified as well — DONE 2026-12-12: `_analyse_location` / `_gen_location` / `_gen_memory_store`
- [x] Peephole rules compare instruction text; check the remaining rules for whole-line comparisons like the `"JSR DIV32" in {"JSR", …}` bug — DONE 2026-12-12: audit: 12 rules were unsound; they were removed and replaced in regopt.py

## Follow-ups of optimisation C6 — FOR loops: constant bounds, loop rotation (2026-12-10)

- [x] `continue` in a `for` performs the step, then the test (C-like) — user decision 2026-12-11, implemented (`for_cont` label)
- [x] Variable step uses the same rotated loop (`_gen_for`; `_gen_for_general` removed); a variable step is treated as positive (documented)
- [x] BYTE loops counting up to a constant could count a hidden register (`LDX #n / … / DEX / BNE`) when the variable is not used after the loop; this needs liveness of the loop variable — DONE 2026-12-13 (`_gen_countdown`): BYTE and WORD, when the body does not use the variable
- [x] (`LDA i` → `LDA #0` after `STZ i`: DONE 2026-12-12, `0 < n` 2026-12-13); `0 < n` could be `LDA n / BEQ`
- [x] `high(big[299])` with a constant index into a large array builds the pointer at run time (`LDA #$56 / LDX #$02 / ADC #<_BIG …`); a constant index should give `LDA _BIG+599` — DONE 2026-12-12

Here is the full audit report with implementation plan.

```text
ZAP! Compiler — Datatype Coverage Audit
Coverage Matrix
Datatype	Arith (+-*/%)	Logic (&&||!)	Bitwise (&|^~<<>>)	Unary (-~!)	Assign (same)	Assign (cross)	Compare (==<>)	Ptr arith	Array idx	Compound (+=etc)
BYTE	✓	✓	✓	✓	✓	✓	✓	n/a	✓	✓
WORD	✓	~ no &&|| test	~ byte→word only	~ only ! tested	✓	✓	✓	n/a	✓	~ +=−= only
LONG	✓	✗ missing	✓	✗ -LONG crashes linker	✓	✓	~ only in if, not as value	n/a	✓	~ +=−= only
byte^	~	~	n/a	~	✓	n/a	✓	✓	~	~
word^	~	~	n/a	~	✓	n/a	✓	✓	~	✗ untested
long^	~	~	n/a	~	✓	n/a	✓	✓	✓	~
struct^	n/a	n/a	n/a	n/a	✓	n/a	~	✓	n/a	✗ untested
Array[BYTE]	~	n/a	n/a	n/a	✓	n/a	n/a	n/a	✓	✓
Array[WORD]	~	n/a	n/a	n/a	✓	n/a	n/a	n/a	✓	~
Array[LONG]	✓	n/a	n/a	n/a	✓	n/a	n/a	n/a	✓	~
Struct	~ field ops	n/a	n/a	n/a	✓	n/a	✗ not supported	n/a	n/a	~ LONG only
Array[Struct]	~	n/a	n/a	n/a	✗ rejected	n/a	n/a	n/a	✓	~ LONG only
Legend: ✓ tested · ~ code exists, untested · ✗ gap/missing/broken

P1 — Critical Bugs (definite failures today)
Bug 1: NEG32 emitter is missing
Any z = -long_var compiles and assembles to JSR NEG32, but _gen_math_routines has no entry for NEG32. Result: linker fails with undefined symbol. No test exercises this.

Bug 2: _gen_logical has no BinOp.LOR branch
When operands are not RPN-safe (array subscript, field access, deref, call), gen_expr falls back to _gen_logical. Only LAND is handled there; LOR silently generates no code at all. Example: if arr[i] || arr[j] compiles to a no-op.

Bug 3: _gen_relational value-context path is 16-bit only
flag = (long_a == long_b) uses _gen_relational (not _emit_relational_branch_impl). The is-16-bit check only branches for WORD, not LONG — falls into 8-bit CMP. The result is wrong for any LONG pair where bytes 1-3 differ.

P2 — Semantic Bugs (wrong results for valid programs)
Bug 4: _gen_logical truncates LONG to low byte
For LONG operands, _is_word_value returns False (it only checks for WORD), so _branch_if_zero emits a plain BEQ that tests only A (low byte). A LONG like $FF000000 has zero low byte — treated as false.

Bug 5: RPN LAND/LOR section also checks only MATH0 byte 0
Same issue in the fast path: LAND/LOR in the RPN evaluator tests only MATH0 (1 byte). LONG values with zero low byte are treated as false.

P2 — Untested Paths (code likely correct, no regression coverage)
#	Gap	Notes
P2.1	WORD bitwise: word & word, word | word, word ^ word, ~word	Only byte-widened-to-word tested
P2.2	WORD unary: -word, ~word	Only !word tested indirectly
P2.3	LONG && and || in conditions	All existing cond-tests use simple idents → fast path
P2.4	LONG compound: *=, /=, %=, &=, |=, ^=	Only +=, -=, <<=, >>= tested
P2.5	WORD compound: *=, /=, %=, &=, |=, ^=	Same gap
P2.6	Cross-type LONG vs BYTE/WORD compare in if-condition	e.g. if long_var == byte_var
P2.7	Deref compound assign: wptr^ += N, lptr^ += N	Only byte deref compound tested
P2.8	Struct WORD field compound: s.wfield += N	Only LONG field compound tested (test 225)
P2.9	Array[LONG] compound: larr[i] += N	Only scalar LONG += tested
P2.10	LONG comparison as value: byte f = (long_a < long_b)	Only if-context comparison tested
P3 — Documentation Gaps
KNOWN_LIMITATIONS.md — no entry for unary negation of LONG (linker crash)
KNOWN_LIMITATIONS.md — no entry for &&/|| upper-byte truncation on LONG
ZAP_LANGUAGE_REFERENCE.md — no note that || with complex LONG operands generates no code
ZAP_LANGUAGE_REFERENCE.md — cross-type comparison described as supported but value-context LONG compare is broken
ARCHITECTURE.md — _gen_relational description does not note the 32-bit value-context gap
Implementation Plan
Priority	Task	Files	New tests
P1-A	Add emit_neg32 routine + register it in _gen_math_routines emitters list	codegen_expr.py	226
P1-B	Add BinOp.LOR branch to _gen_logical (mirror of LAND, with _branch_if_nonzero)	codegen_expr.py	227
P1-C	Fix _gen_relational to detect LONG and delegate to 32-bit comparison path	codegen_expr.py	228
P2-A	Fix _gen_logical + RPN LAND/LOR section to check all 4 bytes for LONG operands	codegen_expr.py	229
P2-B	Add tests: WORD bitwise ops (& | ^ ~)	tests/pass/230	230
P2-C	Add tests: WORD unary - and ~	tests/pass/231	231
P2-D	Add tests: LONG compound *= /= %= &= |= ^=	tests/pass/232	232
P2-E	Add tests: WORD compound *= /= %= &= |= ^=	tests/pass/233	233
P2-F	Add tests: cross-type LONG vs BYTE/WORD comparisons	tests/pass/234	234
P2-G	Add tests: wptr^ += N, lptr^ += N	tests/pass/235	235
P2-H	Add tests: s.wfield += N struct WORD compound	tests/pass/236	236
P2-I	Add tests: larr[i] += N Array[LONG] compound	tests/pass/237	237
P2-J	Add tests: LONG && and || in conditions	tests/pass/238	238
P3	Update docs: KNOWN_LIMITATIONS, LANGUAGE_REFERENCE, ARCHITECTURE	docs/	—
Suggested order: P1-A → P1-B → P1-C (all are small, isolated fixes) → P2-A (touches same area as P1-B/C) → P2-B through P2-J (pure test additions, no code changes expected) → P3 docs.

Should I proceed with implementation, starting from P1-A (NEG32 emitter)?
```
