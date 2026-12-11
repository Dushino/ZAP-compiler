# ToDO

[ ] check if HIGH(BYTE) or HIGHW(BYTE) or HIGHW(WORD) allways results in 0 - issue a warning

## Follow-ups of optimisation C1 — indexed addressing of small arrays (2026-12-10)

[ ] WORD index into a small array (<= 256 B) still uses the TMP0 pointer path; could use the low byte in Y (changes only out-of-bounds behaviour)
[ ] Pointer-variable subscripts `p[i]` (p in zero page, byte element, BYTE index) → `LDY i / LDA (p),Y` instead of TMP0 arithmetic (rare in current code: 6 uses)
[ ] PORT arrays keep the TMP0 path (deliberately; revisit if indexed port access is needed)
[ ] Multiplication by a constant is inefficient: `i * $100` → 8× ASL/ROL instead of a byte move; `i * 10` goes through TMP3/TMP4 in 16 bit; several variable indices of a multi-dim array with an odd stride call `__MUL8_A`
[ ] `switch arr[i]` is rejected ("SWITCH expression must be a value" — array element is an LVALUE); `switch` of any element expression should be allowed
[ ] `_gen_field_access`: the `ptr^.array_field` branch emits `INC A+1` (not valid code); currently unreachable because `p^.arr` is rejected earlier — remove or fix together with supporting `p^.arr`
[ ] Struct base memo slots (`__SBM_n`, `_predeclare_struct_base_memos`) are still declared for small struct arrays that no longer use them (harmless shared slot, but dead locals)
[ ] Loop strength reduction (running pointer, arrays > 256 B) costs +2 cycles/iteration on 6502 after the Y=0 / hoisted-constant fixes (`LDY #0` and `LDA #k` per access); a correct hoisting needs a register the loop condition does not clobber
[ ] Index register cache treats only `__ZAP_(then|else|endif|REL_*|while_body|endwhile|CMP_*|INC_WORD)_N` labels as forward-only; extend carefully when new label kinds appear

## Follow-ups of optimisation C2 — conditions as jump code (2026-12-10)

[ ] Boolean values assigned to a LONG target (`l = a && b`, `l = a < b`) and booleans nested inside arithmetic (`x = (a<b) + 1`) still go through the RPN / `_gen_logical` LAND/LOR code; route them through `_gen_bool_value` (+ zero-extension into MATH0) and remove the duplicate logic
[ ] `_emit_relational_branch_impl` emits `CPX #$00` / `BCC` for constants with a zero high byte; fixed only by the -O1 peephole `_drop_never_taken_bcc` — emit the short form directly (also helps the default variant)
[ ] Single relation as a value could be branchless (e.g. `a < b` → `LDA a / CMP b / LDA #0 / ROL / EOR #1`)

## Follow-ups of optimisation step 3 — register value tracking `regopt.py` (2026-12-11)

[x] `volatile` modifier implemented (2026-12-11, variant B: all variables optimised, `volatile` / `@addr` / `#PORT` never) — BIOS (other repo) must declare its interrupt-shared variables volatile: `SYS_TMR`, `ACIA_WPOS`, `ACIA_BUFPTR`, the ACIA receive buffer and everything `VGA_ON_TIMER` (called from the IRQ) shares with the main program
[ ] Values are not carried across labels: reloads after a merge point (e.g. `else:` reached only by branches with the same A) remain — needs predecessor-aware merging, safe only together with `volatile`
[x] Peephole rules overlapping with regopt removed by measurement (2026-12-11, `generated_tests/opt_audit/rule_ablation.py`, see PROGRESS "Peephole consolidation")
[ ] Remaining peephole rules with a small measured benefit that regopt could absorb: Rule A (STA/STZ same address, +4 B), 8-instruction AND/ORA/EOR temp shuffle (+2 B), OPT-10 `LDA addr / TAX` → `LDX addr` (+2 B), OPT-7 CMP #0 incl. carry use (+340 B — regopt handles only the N/Z case); re-run rule_ablation.py after every regopt extension
[ ] Indirect WORD load into a variable is emitted as `LDA (p),Y / TAX / DEY / LDA (p),Y / STA d / STX d+1`; emit `STA d+1` directly in codegen (the peephole pass that did it was removed — it hurt more than it helped, and after regopt it is unsafe)
[ ] Remaining audit findings are codegen-level: copies through `__MATH0` (LONG, ~170), PHA/PLA of constants for 3 register arguments (~130) — see plan C3/C5
[ ] Example `examples/advanced/adv_03_inline_asm.zap`: local `total` referenced from an ASM block is not allocated (`_COMPUTE$TOTAL` undefined at assembly) — pre-existing

## Follow-ups of optimisation C3 — register arguments, 8-bit memory operands (2026-12-11)

[ ] `global + f()` (left operand a global that the call might change) still keeps the left value on the stack (`LDA g / PHA / JSR f / STA TMP0 / PLA / CLC / ADC TMP0`); evaluating f() first and using `ADC g` needs per-function side-effect information (which globals a function may write)
[ ] 16-bit `+ - & | ^` with an addressable operand still goes through ADD16/SUB16 or TMP spills in some paths (`LDA lo / CLC / ADC m / TAY / TXA / ADC m+1 / TAX / TYA` would avoid MATH0)
[ ] SUB with a computed right operand and an addressable left (`3 - f(x)`) needs a temporary; `EOR #$FF / SEC / ADC m` (negate-and-add) would avoid it
[ ] Several variable indices of a multi-dim array with an odd stride build the offset via `__MUL8_A` (expression MUL); use `_gen_index_multiply` per term

## Follow-ups of optimisation C5 — WORD/LONG without MATH0 copies (2026-12-11)

[ ] Remaining copies through `__MATH0` (~100 in tests): elements of LARGE arrays (TMP0 pointer path), dereferences (`l + p^` — could use `(zp),Y` with Y = 0..3), `l *= 2` (shift chain `ASL / ROL ×3`), LONG function results
[x] BYTE arithmetic semantics are asymmetric — resolved 2026-12-10: ADD/SUB promotion is symmetric in every wider context (WORD/LONG target, element, field, argument, return, pointer offset, array index, WORD-typed operand); see PROGRESS "Symmetric ADD/SUB promotion"
[x] A comparison is evaluated in the width of its wider side (C-like) — user decision 2026-12-11, implemented (`_promote_compare_operands`)
[ ] Promoted BYTE index/argument arithmetic: `LDA i / ASL / LDA #0 / ROL` would be shorter than the generic 16-bit `STA TMP0 / STZ TMP0+1 / ASL TMP0 / ROL TMP0+1` for byte × 2^k
[ ] Tests 206/207 dump a fixed zero-page window, so any change of temporary allocation shifts their expected output; dump the variables by label instead (simulator config) to make them layout-independent

## Requested by the user (2026-12-11)

[ ] Short branches (Bxx) vs JMP: check that a short branch is used wherever the target is in range. It depends on code size; typically loops and SWITCH, possibly other constructs. Goal: a short branch wherever possible (today codegen emits "Bxx skip / JMP target" and relies on `_branch_inversion`, which uses conservative size estimates — audit the cases where the JMP stays)
[ ] The Action! compiler gets slightly better results for `test_f()` in benchmarks/benchmarks.zap: find out why and whether ZAP can do a similar optimisation
[x] Fix the broken VS Code plugin zap-language: no icon, no name "ZAP! Language", no Details and no Features in the extension view. First findings (2026-12-11): package.json has `displayName` "Zap language support" (not "ZAP! Language") and `icon` icons/icon.png (present in the .vsix); the .vsix was repackaged at 11:28 by IDE_Integration/create_vsix.sh (modified in the working tree) — check the generated extension.vsixmanifest / [Content_Types].xml, the README/CHANGELOG pickup (Details, Features) and the packaging script — DONE 2026-12-11: after rebuilding the .vsix (vsce installed) the user confirmed icon, name, Details and Features are shown
[x] Raise the language version to 0.9.6 — DONE 2026-12-11: version.py was already 0.9.6; README badge, plugin package.json (zap-language-0.9.6.vsix) and CHANGELOG ([0.9.6], [0.9.5] recovered from the old [Unreleased]) updated
[ ] Loops generally run better from N down to 0: a counting loop such as the array-copy loop
    `LDX #$00 / L: … / INX / CPX #4 / BNE L` becomes `LDX #$03 / L: … / DEX / BNE L` (no CPX
    in every pass). Agreed form (user, 2026-12-11): `LDX #n-1 / L: … / DEX / BPL L` — `DEX / BNE`
    would stop before X = 0. BPL needs n ≤ 128; for 129..256 iterations use `LDX #n` with
    base-1 operands (`LDA data-1,X / STA dst-1,X`) and `DEX / BNE L`. Candidates: array/struct/string copy loops (`__ZAP_ARR_COPY`,
    COPY_BYTES), `for` loops whose variable is used only as a counter / index where the
    order does not matter, math routine loops

## Follow-ups of VOLATILE (2026-12-11)

[ ] BIOS (other repo): replace the deprecated `#PORT` suffix (src/via.zap, src/acia.zap, lib/atari copies) by the `port` prefix; then remove the deprecated `#PORT` alias from the parser after a transition period
[ ] The test runner cannot observe volatile behaviour (no interrupts in the simulator); `generated_tests/volatile/check_volatile.py` checks the generated code — consider an "asm expectations" file type for tests/pass so such checks run in `make tests`
[ ] A FOR loop with a plain non-volatile variable as bound compares against the variable in every pass; if the body changes the variable, this differs from the documented "bound evaluated once" (pre-existing) — use a temp when the body assigns the variable or calls a procedure that may change a global bound
[ ] Pointer to volatile data: `p^` reads are value-tracked by regopt (key = pointer); only the pointer variable itself can be volatile today
[ ] Tests that dump a fixed zero-page window (200, 206, 207) depend on the variable layout; dump the variables by label instead

## Follow-ups of optimisation C7 — SWITCH (2026-12-11)

[ ] Jump table for dense BYTE switches (8+ consecutive values): `SEC / SBC #min / CMP #n / BCS default / ASL / TAX / LDA tbl+1,X / PHA / LDA tbl,X / PHA / RTS` (or `JMP (tbl,X)` on 65C02); real code (BIOS, examples) has 2–8 cases, so it pays off only for larger state machines
[ ] Range cases: consecutive values with the same body could be tested as a range (`SEC / SBC #lo / CMP #n / BCC case`)
[ ] Case bodies are placed in source order; placing the body of the last test right after the chain would save its JMP

## Follow-ups of the mixed-width expression audit (2026-12-11)

[ ] Full matrix check: `python3 generated_tests/combo/combo.py [context-filter]` (205 expressions × 30 contexts × 4 variants, ~1 min on 16 cores); run it after every change to expression codegen. `--suite` regenerates tests/pass/267–276 (do not edit those by hand)
[ ] BYTE operands promoted to LONG use the ADD32 / SUB32 routines (`l = b1 + b2`); the C5 inline ALU could handle zero-extended byte operands too (`CLC / LDA b1 / ADC b2 / STA d / LDA #0 / ADC #0 / STA d+1 …`)
[ ] 8/16-bit compare with a computed right operand and a plain left one stores the right one in TMP0; swapping the operands (mirrored relation) would CMP the plain one directly
[ ] `MUL16_8` is documented as "16x8=24 multiply" but shifts the multiplicand only within 16 bits (bits beyond 16 are lost); it is used only where the low 16 bits matter — fix the routine or the comment
[ ] gen_assign still has many store paths for array elements / derefs (Case 1, 2a, 2b, ZP pointer, pointer arrays, small arrays); all now evaluate the RHS through `_gen_store_value`, the address part could be unified as well
[ ] Peephole rules compare instruction text; check the remaining rules for whole-line comparisons like the `"JSR DIV32" in {"JSR", …}` bug

## Follow-ups of optimisation C6 — FOR loops: constant bounds, loop rotation (2026-12-10)

[x] `continue` in a `for` performs the step, then the test (C-like) — user decision 2026-12-11, implemented (`for_cont` label)
[x] Variable step uses the same rotated loop (`_gen_for`; `_gen_for_general` removed); a variable step is treated as positive (documented)
[ ] BYTE loops counting up to a constant could count a hidden register (`LDX #n / … / DEX / BNE`) when the variable is not used after the loop; this needs liveness of the loop variable
[ ] After `STZ i` the entry test reloads `LDA i` (regopt could use `LDA #0`); `0 < n` could be `LDA n / BEQ`
[ ] `high(big[299])` with a constant index into a large array builds the pointer at run time (`LDA #$56 / LDX #$02 / ADC #<_BIG …`); a constant index should give `LDA _BIG+599`

Here is the full audit report with implementation plan.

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