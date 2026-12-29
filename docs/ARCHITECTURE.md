---
nav_order: 8
---

# ZAP! Compiler Architecture

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

ZAP! is a structured, statically-typed language that compiles to 6502/65C02 assembly for the ca65/ld65 toolchain. The compiler is written in Python and produces `.s` files ready for assembly with ca65.

---

## Compilation Pipeline

The pipeline is implemented in `compiler.py` (entry point) and `compiler_pipeline.py` (orchestration). Each stage is listed in execution order.

```text
Source file (.zap)
     │
     ▼
1. Module System       module_system.py    Reads every file once, follows .include, merges
     │                                      the files into one AST; for every file:
     ├── Preprocessor  preprocessor.py     .define, .undef, .ifdef/.ifndef/.else/.endif
     ├── Tokenizer     tokenizer.py        One regular expression for every kind of token
     └── Parser        parser.py           Recursive-descent; produces AST (ast_nodes.py)
     │
     ▼
   Global names         module_names.py     One name = one identifier; own names for #NOEXPORT names of modules
   Routine copies       routine_copies.py   #COPY: own copies of routines for interrupt handlers
     │
     ▼
2. Semantic Analysis
   ├── Declarations     sema.py             Enums, structs / unions, constants and global variables,
   │                                        in any order (compiler_pipeline._analyze_global_decls)
   ├── Routines         sema_routine.py     Signatures, then locals and statements of every routine
   ├── Expressions      sema_expr.py        ExprTypeChecker: type, kind and constant value, all errors
   └── Shared checks    sema_shared.py      Values for their places, targets, ports, calls
     │
     ▼
   Default arguments    compiler_pipeline.py _fill_default_args() completes all calls
   Elements by pointer  compiler_pipeline.py _elements_behind_pointers(): p[i] → (p + i)^
     │
     ▼
3. Constant Folding     constfold.py        Folds constant expressions at compile time; x / 8 → x >> 3, x % 8 → x & 7
   & Substitution       constants.py        Values of named constants, enum members, SIZEOF(), LOW() …
                        algebra.py          Constants of computed expressions: i + 3 - 1 → i + 2, b / 10 < 3 → b < 30
     │
     ▼
4. Dead Code            dce.py              Removes unreachable statements within procedure bodies
   Elimination          compiler_pipeline.py used_routines(), prune_unused_variables(): unused routines and variables go
                        unused_values.py    Removes assignments whose value nobody reads (walks from the end of a routine to its beginning),
                                            calls that do nothing and parameters that nobody reads;
                                            warns about local variables whose values nobody uses
     │
     ▼
5. Code Generation      codegen_expr.py     Translates annotated AST to 6502/65C02 assembly
                        codegen_loops.py    Loops and the hidden pointers of arrays in them
                        write_analysis.py   Which variables can statements and calls change
                        storage.py          Which variables are in zero page, the lines that reserve memory
                        runtime.py          Texts of the runtime routines (products, 32 bits, copies)
     │
     ▼
6. Post-processing
   ├── Register Opt.    regopt.py           Values and liveness of registers, flags, memory (-O1)
   │                    asm_flow.py         Control flow, routines, loops, tail calls for regopt.py
   ├── Jumps            jumps.py            Branches, chains of jumps, unreachable code, unused labels
   ├── ASM blocks       asm_blocks.py       Hides user ASM…END blocks from the text passes
   └── Layout           compiler_pipeline.py _format_assembly(): two blank lines in front of segments and routines
     │
     ▼
Output assembly (.s)    ca65 format
```

---

## Source Files

| File | Role |
| --- | --- |
| `compiler.py` | CLI entry point; parses flags, invokes pipeline |
| `compiler_pipeline.py` | Full pipeline orchestration; `compile_program()` |
| `preprocessor.py` | Conditional compilation: the lines that stay, each with its number, its code without a comment and whether it is assembler |
| `module_system.py` | Files of a program: `.include`, `.module`, constructors, one AST |
| `module_names.py` | Private names of modules, duplicate global names |
| `tokenizer.py` | Lexer; produces token stream |
| `token_types.py` | Token type constants |
| `parser.py` | Recursive-descent parser → AST |
| `ast_nodes.py` | AST dataclass definitions |
| `sema.py` | Declaration, struct, and enum analysis |
| `sema_expr.py` | Expression type checker |
| `sema_routine.py` | Procedures and functions: signatures, parameters, locals, statements, definite assignment |
| `sema_types.py` | `ExprType` / `ExprKind` definitions |
| `symbols.py` | `SymbolTable`, `Symbol`, `SemType`, `StructInfo`, `EnumInfo`, `RoutineSymbol` |
| `constfold.py` | Constant expression folding; `/` and `%` by a power of two become a shift and a mask |
| `constants.py` | Values of constant expressions (`eval_const_expr()`), substitution of constants (`subst_const()`) |
| `algebra.py` | Constants inside of expressions and comparisons that are computed at run time: as few of them as possible |
| `initializers.py` | Which value of an initializer belongs to which element or field |
| `dce.py` | Dead code elimination |
| `jumps.py` | Jumps, branches and labels of the finished code, with and without `-O1` |
| `regopt.py` | Register / flag / memory value tracking pass (-O1) |
| `asm_flow.py` | Control flow graph of the assembly, summaries of routines, facts across labels, loops (-O1) |
| `asm_model.py` | Model of one 6502/65C02 instruction: operand, registers, flags and memory it uses |
| `asm_blocks.py` | Hides user ASM blocks from the text passes |
| `codegen_expr.py` | Code generation |
| `runtime.py` | Texts of the runtime routines |
| `storage.py` | Places of the variables: zero page or BSS |
| `codegen_loops.py` | FOR / WHILE / REPEAT, hidden pointers of arrays in loops |
| `interrupts.py` | Contexts: which routines run in interrupts, names of their temporaries and runtime routines |
| `write_analysis.py` | What can change a variable: assignments, calls, pointers, interrupt handlers |
| `errors.py` | `SemanticError` with file/line/col context |
| `ast_walker.py` | `nodes()`, the only walk through the AST, and what the analyses make of it: names, symbols, calls |
| `sema_shared.py` | Checks that several parts share: values for their places, targets, ports, calls, CASE labels, FOR bounds |
| `cfgparser.py` | Reads the zero-page start from an ld65 configuration |
| `version.py` | Version string |

---

## Type System

Types exist in three forms:

### AST Level — `TypeNode` (`ast_nodes.py`)

Syntactic type as written in source: base name string + `is_pointer` flag. Examples: `byte`, `word ^`, `MyStruct`.

### Semantic Level — `SemType` (`symbols.py`)

```python
@dataclass(frozen=True)
class SemType:
    base: str           # "BYTE", "WORD", "LONG", or struct name
    is_pointer: bool    # True if ^ (pointer-to)
    struct_info: StructInfo | None      # of a struct or union, also behind a pointer
```

Width rules: pointer → 2, BYTE → 1, WORD → 2, LONG → 4, struct → `struct_info.size` (`SemType.width`). `is_byte`, `is_long` and
`is_struct_value` are false for pointers; `pointee_size` is the step of a pointer; `pointer` and `pointee` are the types around `^`.
`StructRegistry.type_of(base, is_pointer)` makes the type that a declaration names.

### Expression Level — `ExprType` (`sema_types.py`)

Wraps `SemType` with an `ExprKind` tag:

- `VALUE` — r-value (literal, temp result, function return)
- `LVALUE` — assignable memory location (variable, array element, struct field)
- `ADDR` — 16-bit address of something (result of `@` operator, or bare array name)

**Important**: A bare array identifier (used without a subscript) always resolves to `ExprKind.ADDR` with `is_pointer=True` in its `ExprType`, regardless of the element type. Code that needs to distinguish pointer arrays from non-pointer arrays must check the symbol's own `SemType` via `sym.type.is_pointer`, not `expr_type.sem_type.is_pointer`.

---

## Symbol Tables

One `SymbolTable` knows everything that is global: variables and constants (`lookup()`), `structs` (`StructRegistry`), `enums` (`EnumInfo`),
`routines` (`RoutineSymbol`, asked with `routine()`) and the names that are hidden in their module (`private`). Another one has the
parameters and local variables of a routine. `ScopedSymbolTable(top, local)` is what the body of a routine sees: its own names hide the
global ones, `::NAME` is always the global one. Both kinds of tables know `top` and `local`, so every analysis needs only one argument.

The names are in upper case since the tokenizer.

---

## Operator Processing

Handled in `sema_expr.py` by `ExprTypeChecker`:

- **Promotion**: the wider of the two operands; a constant counts by its value.
- **Pointer arithmetic**: Only `pointer + value` and `pointer - value` are allowed; result is same pointer type. The value must be BYTE or WORD like an index (`_check_not_long()`).
- **Addresses**: `@x` is a pointer to the type of `x` (kind `ADDR`), `@routine` a WORD value (`sema_shared.routine_operand()`). `CodeGen._static_address()` recognises every address that the linker can compute; `_wide_operand_bytes()` returns it as immediate operands and `_linker_constant()` as data. Routines whose address is used are in `WriteAnalysis.called_from_anywhere`: own storage for their locals, and every ASM block may call them.
- **Struct restrictions**: Structs cannot appear in arithmetic or bitwise expressions; only assignment and address-of are valid.
- **Compound assignment** (`+=`, `-=`, etc.): Desugared at parse time in `parser.py:parse_assign()` to `lhs = lhs op rhs` with the same object on both sides. `compound_assign.py` recognises it by this identity and stores what must not be evaluated twice (calls, volatile values, variables that `rhs` can change) in hidden local variables `_ONCE_n`: `a[f()] += 1` → `T = f()`, `a[T] = a[T] + 1`.
- **Array subscript chains**: Intermediate subscripts yield `ADDR`; final subscript yields `LVALUE`.
- **Ports**: `sema_shared.check_port()` for every read and every target: `#RD` / `#WR` of the field, of the variable, of the struct, in this order. `@` is no access.

---

## Code Generation

All code generation is in `codegen_expr.py` via the `CodeGen` class. A procedure and a function are the same for it: an
`AnalyzedRoutine` (`sema_routine.py`) with the declaration, the local variables, the symbol table and the type of the result
(`None` for a procedure). `gen_routine()` generates both.

Every line goes through `emit()`, which gives the names of temporaries and runtime routines (`TMP0`, `JSR MUL32`) their prefix `__`
and adds up offsets (`a+1+2`). Lines that contain text of the user (ASM blocks, string data, source lines in comments) are never
changed by it.

### Registers and Zero Page

```text
A           8-bit accumulator; primary arithmetic register
X           High byte of 16-bit values (X:A pair)
Y           Loop counter / indirect addressing offset

Zero page (compiler-reserved):
  MATH0       4 bytes — primary math operand / result (LONG-capable)
  MATH1       4 bytes — secondary math operand
  MATH_STACK  up to 32 bytes — spill stack for nested expressions (as many as the code uses)
  TMP0–TMP5   2 bytes each — temporary pointers and intermediate values
```

### Expressions

`gen_value(expr, width)` computes a value: its low 1, 2 or 4 bytes are in A, A/X or `MATH0` afterwards. It is the only way to do it, for the right side of
an assignment, an argument, a result, an index, an operand. The width is given by the place that needs the value; no
state of the generator says it.

`_gen_value()` may give fewer or more bytes than that and returns their number; `gen_value()` extends or shortens them. A binary
operator is computed in the width of `_computed_width()`: the wanted bytes; all bytes of the operands for `/` and `%`, for `x >> 3` those in which the wanted
ones of the result begin; only those of the operands when the result cannot be longer (`_expr_may_overflow()`). A sum below a `/ % >>` or in the count of a `<<` can have a carry
that the result needs: then all is computed in the whole width (`_needs_carries()`), see *Expression Width* in the Language Reference. `_operand_width()` is another question: how
many bytes of a value can be other than 0 (`a & b` has no more than the shorter one of both, `w >> 8` and `w % 10` have one). `_gen_binary()` chooses the generator:

| Operation | Generator |
| --- | --- |
| `+ - & \| ^`, 8/16 bits | `_gen_alu`, inline |
| `p + n`, `p - n`, `p - q` | `_gen_pointer_arithmetic`; a sum is an address, see *Memory Locations* |
| `<< >>`, 8/16 bits | `_gen_shift`; `_gen_shift_count()` makes 32 of every count above 255, when the count can have more than 8 bits (`_shift_count_width()`; 16 are enough for the sum of two BYTE values) |
| `* / %` up to 16 bits | `_gen_mul_const` (products with constants: shifts and additions), `_gen_mul_div_16` (runtime routine) |
| any operation in 32 bits | `_gen_long`. `+ - & \| ^` are inline, the operands stay where they are (in memory, `MATH0`, `MATH1`, `MATH_STACK`), the result goes to `MATH0`, or byte by byte into a LONG variable (`_gen_long_in_place()`); shifts by a constant and `*` by a power of two are inline (`_gen_long_shift`, `_emit_shifted_bytes()`: whole bytes are moved, only the remaining bits are shifted) |

`_gen_operands()` decides for 8 and 16 bits (`_gen_long_operands()` for 32 bits) how the first operand survives the evaluation of the
second one:

1. The right operand is addressable (`_late_operand()`): compute the left one, then
   `ADC m` / `SBC m` / `AND m` directly from memory.
2. The left operand is addressable and nothing in the right one can change it
   (`_can_read_late`; for a call it asks `WriteAnalysis.may_write()`): compute the right one first. Subtraction uses `EOR #$FF / SEC / ADC m`.
3. Otherwise the left value waits in `TMP1` or on the CPU stack. `_gen_with_saved_left()`
   generates the code of the right operand and then looks at it. `TMP1` is used only if that
   code neither mentions `TMP1` nor contains a `JSR`.

Rule 3 applies everywhere a value must survive other code. Where a value is kept is decided
from the code that was actually generated, not from a guess about the expression.
`MATH_STACK` has fixed offsets and is used only when the other operand contains no call;
with a call the value goes to the CPU stack.

`_wide_operand_bytes()` gives the bytes of a value that is in memory (or known to the linker) as operands, also those of a value
that only selects or joins bytes: `_part_of()` is the part of a place that `LOW(x)` … `HIGHW(x)`, `x >> 8`, `x & $FFFF` and combinations of them read, `_merged_bytes()` takes
the bytes of `hi << 8 | lo`, `x & $FF00`, `b * 256 + c` from both operands when one of each pair is known and decides nothing (`_merged_byte()`). Such values are operands like
variables: in assignments, sums, comparisons, indices and arguments. `_parts()` lists the places that they read, for the question whether they overlap with the target.
A condition with a mask looks at the bytes that the mask leaves (`_emit_masked_compare()`).
`_gen_memory_part()` reads some bytes of an element, a field or data behind a pointer. A volatile value is always read
completely (VOL-1), except for `LOW()` … `HIGHW()` of the variable itself.

Products with a constant are shifts, additions and subtractions (`_multiply_steps()`: 15 x = 16 x - x). With an 8-bit
result always, with 16 bits as long as they are short enough (`_multiplies_inline()`).

8/16-bit comparisons have one path, `_emit_narrow_compare()`. A constant is always on the right side and `x <= 5`,
`x > 5` become `x < 6`, `x >= 6`. Two addressable operands are compared in memory (`_emit_direct_compare()`: `LDA a / CMP b /
LDA a+1 / SBC b+1 / BCC`; with a constant the high byte is tested first). Otherwise one operand is computed into A / X and
the other one is compared from memory or from the place where `_gen_with_saved_left()` kept it. The first byte can decide alone,
so a volatile WORD is read into A / X before. `_gen_bool_value()` shifts
the carry into A when it is the result.

Comparisons of multi-byte values (`_emit_wide_compare_ops()`) begin with the highest byte. High bytes that are 0 on one
side (`l < 500`, `l < w`) are tested together: `LDA l+3 / ORA l+2 / BNE`.

**Byte by byte.** `_try_wide_assign()` stores `a = b`, `a = b op c` and shifts of WORD and LONG values without `MATH0`.
The destination can also be a `BytePlace`: bytes that no expression names, `MATH0` for a LONG return value and the
parameter of the called routine for a LONG argument. A shift of an element in its place keeps the index in X
(`ASL la,X / ROL la+1,X …`).
`_prepare_operands()` finds the bytes of all operands (`_wide_operand_bytes()`): variables, fields, elements of small arrays,
elements that a loop pointer follows, values behind a pointer in zero page, and at most one element whose address is
computed into `TMP0`. A byte of the destination is stored before the next byte of the sources is read. Therefore
`_bytes_can_be_moved()` refuses what could overlap (`_may_overlap()`): two parts of one variable whose distance is smaller than the
value (fields of a union, also behind one pointer; variables at fixed addresses; with an index, the distance is known up to a multiple of
the element size unless it is the same one), a shifted value and a pointer that can point to it (`p^ = w << 8`), the pointer itself as the destination (`p = p^.next`), and a local variable that shares its place with
the pointer. A copy tries the other direction, too, from the highest byte down (`l = l << 8 | b`).

### Memory Locations

Every access to an element, a field or pointed-to data goes through the same steps, for
reading and writing:

1. `_analyse_location(expr)` splits the address into *label or pointer* + constant offset +
   Σ index × scale. It emits nothing.
2. `_gen_location()` emits the address computation and returns how the data are reached:
   `abs` (label + offset), `absx` / `absy` (label + offset with the index in X or Y), `ptr` (`(p),Y` from an
   offset), `yind` (`(p),Y` with Y = index) or `xind` (`(pa,X)` for a zero-page array of pointers).
   Indices are evaluated before anything is put into a temporary, so they may contain calls.
3. `_emit_location_load()` / `_emit_location_store()` move the value.

The linker computes label + offset only when `can_link()` allows it: the label of a variable in zero page minus 240 (`a[i - 240]`) is below 0, plus 200 above $FF, which
it rejects. The offset has to lie inside of the variable or a little in front of it.
Then the label counts as a pointer. For a variable at a fixed address `emit()` writes such an address as a number with 16 bits.

`_gen_address(where, dest)` computes an address that is taken apart, into A / X or into a pointer. It is the only code that does it: for `TMP0` in step 2,
for `@x` and `p + n` (`_gen_address_ax()`, which asks the hidden pointers of the loops first) and for these pointers themselves.

`_gen_memory_store()` evaluates the value first, unless it can be copied byte by byte
(`_byte_source_operands()`). While the address is computed, a BYTE waits on the stack, a WORD in `TMP2` and a LONG in
`MATH0`, or also on the stack when the address code uses that place.

The constants of the indices belong to the offset, wherever they stand: `split_index()` takes `(i + 1) * 10 + j` apart into `i * 10 + j` and 10. An index and an
address have 16 bits, so nothing changes. `a[v - 4]` is `LDY v / LDA a-4,Y`.

An element needs no pointer when an index register can hold the rest: `byte_indices()` adds up the indices of all dimensions without their constants, or with
them when the sum is below 0 without them (`a[i - j + 3]`). `_range()` estimates the least and the greatest value of every index (from the types, the masks, the
bounds of the FOR loops), `_range_inside()` uses that a program does not read outside of its array. So this holds for arrays and structs up to 256 bytes and for
places like `big[i & 15]`. `_small_element_access()` describes such elements and fields as
`label + offset, Y` (or X, for a value that needs only A, in zero page or in a loop whose offset is in Y); behind a pointer in zero page `_byte_distance()` does the
same for `(p),Y`, there with the constants in Y. In a larger array
with elements of 1, 2, 4 or 8 bytes, `_gen_split_index()` leaves the low byte of index × size in Y
and puts only the high byte into the address in `TMP0` (`yind`); a `byte` index into an array
of bytes is `label,Y` (`absy`). An address or
index that is still in `TMP0`, X or Y is reused only when `_index_reg_holds()` proves from
the code emitted since then that it is unchanged.

### Fast Paths for `var = var op x`

`_gen_step_assign()` works in place on a variable, on a field or element at a known place and on an element with its index in X (`_places_in_x()`; `INC` and `DEC` have no
mode with Y), `_try_wide_assign()` on a scalar variable:

| Pattern | Output |
| --- | --- |
| `byte_var = byte_var + imm` | up to 3 × `INC`/`DEC` (2 × with an index), else `LDA; ADC #imm; STA` |
| `word_var`, `long_var` + or - one byte (constant or variable) | `INC; BNE; INC …` or `LDA; CLC; ADC b; STA; BCC; INC …` (`_emit_step`) |
| `word_var` + or - 256 or 512, a pointer moved by as many bytes; `long_var` + or - 256, 65536, 16777216 | only the bytes above the zeros: `INC word_var+1`, `INC long_var+2; BNE; INC long_var+3` |
| `pointer + imm` | the same, or both bytes when the distance is longer than 255 (`_emit_add_const`) |
| `var = var << N` (byte, N=1) | `ASL addr` (1 instr) |
| `var = var << N` (word) | N × `ASL addr; ROL addr+1` |
| `var = var & imm` | `LDA; AND #imm; STA` per byte that changes |
| `if byte_var == imm` | `LDA; CMP #imm; BEQ/BNE` (no temp) |
| `word_a < word_b` | `LDA a; CMP b; LDA a+1; SBC b+1` (15 cycles); in the condition of a loop the high bytes first (`_emit_loop_test`: 9 cycles while they differ) |
| `switch` | `CMP #lo; BEQ case` per value, 3 or more consecutive values of one case `SBC #first; CMP #n; BCC case` (`_case_ranges`), the body of the last test behind the chain when nothing falls into it (`_movable_cases`); 8 or more close values (6502: 14): `SEC; SBC #first; CMP #n; BCS miss; ASL A; TAX; JMP (table,X)` (6502: through `TMP0`), the table behind the constant data (`_gen_jump_table`) |

`jumps.py` removes unreferenced `__ZAP_` labels: every name in an operand counts as a reference, also in `.word` tables and
in `JMP (table,X)`.

### Math Runtime Routines

Complex operations are subroutines behind the code. Their texts are in `runtime.py` (`ROUTINES`); `_call_runtime()` notes which ones
the program needs:

| Routine | Operation |
| --- | --- |
| `MUL8_A`, `MUL16_8_A`, `MUL16_AX`, `MUL32` | unsigned multiplication (`_A`, `_AX`: the right operand is in A or A/X) |
| `DIV8_A`, `DIV16_8_A`, `DIV16_AX`, `DIV32` | unsigned division |
| `MOD8_A`, `MOD16_8_A`, `MOD16_AX`, `MOD32` | modulo |
| `LSHIFT32` / `RSHIFT32` | 32-bit shifts of MATH0, the count is in Y |
| `COPY_BYTES16` | Byte copy; TMP4/TMP4+1 = 16-bit count, for blocks > 256 bytes |
| `MEMCMP` | comparison of structs |

Operands of `* / %` that cannot be longer than their type keep their own width (`_operand_width()`), so a product or quotient of narrow
values uses the 8/16-bit routines also for a `long` target.

`generated_tests/combo/mathcheck.py` compares every operator with a model for limit values of
all operand widths.

### Array Initialization

Initial values are assigned at program start for global and static variables and at the declaration for local ones (`gen_init()`). A
number goes through `gen_assign()`, values of a list through `_emit_init_slots()`: constants in a row are stored directly up to
4 bytes (8 in a routine), more of them are copied from ROM with `_emit_block_copy()`. The rest of an array behind a string is cleared by
`_emit_clear()`.

`_emit_block_copy()` is the only code that copies a block (initial values, strings, arrays, structs, parameters):

| Size (bytes) | Code |
| --- | --- |
| ≤ 4, both addresses constant | `LDA src+n / STA dst+n` |
| ≤ 128 | a loop down: `LDX #n-1 / L: LDA src,X / STA dst,X / DEX / BPL L`, with a pointer `(p),Y` and Y |
| ≤ 256, and volatile objects | a loop up |
| more | `COPY_BYTES16` subroutine (16-bit count in TMP4/TMP4+1) |

### Array Assignment (Runtime Copy)

`dst_arr = src_arr` (where both are array identifiers of the same type and dimensions) is a copy of the whole array with `_gen_struct_copy()`.

Supported element types: BYTE, WORD, LONG, and multi-dimensional arrays of any of the above. Assignment between arrays-of-structs is rejected at compile time with an error.

### Struct Copy

`_gen_struct_copy(dst, src, size)` copies a struct or an array from any location to any location: a
variable, an array element, a field, `p^`, a const struct (ROM) or the return buffer of a
function (`__RETBUF_FUNCNAME`). `_block_place()` finds the places that need no computation (a constant address, a pointer
in zero page); one computed address goes to `TMP0`, two of them to `TMP0` and `TMP2` (`_gen_two_addresses()`). Then
`_emit_block_copy()` copies the bytes. Initializers and struct parameters use the same function; the comparison of
structs uses `_gen_two_addresses()` with `MEMCMP`.

### Constant Data

`_const_data_label()` stores the data of const arrays and structs in ROM. The bytes are laid
out by the declared types: nested structs, array fields, LONG and pointer fields,
multi-dimensional arrays. Equal data are stored once.

`initializers.init_slots()` is the only place that assigns the values of an initializer list to elements and fields
(offset, type, expression); a string in `byte` data is expanded to its characters, a union gets one value and zeros behind it.
The semantic analysis checks every declaration and every struct literal with it, the code generator (`_init_slots()`) takes the places for constant data, initialized
variables and struct literals from it; computed values go through `_gen_slot()` → `gen_value()` like the
right side of an assignment.
When a value reads or changes the destination (`p = {p.y, p.x}`, a call that comes back to the same routine), all values are evaluated first and wait on the CPU stack (`_push_slots()`); constants are stored last. A literal for a computed address does the same (`_gen_literal_assign()`).

`sema_shared.check_stored_value()` is the only check of a value for its place (assignment, argument, default value, result,
element of a list, `poke()`, start of a `for` loop): a constant has to fit (`constfold.fitting_value()`), an address does not fit
into a BYTE.

### Parameter Passing

Procedures and functions pass arguments via dedicated local variables (`_PROCNAME$PARAM`). The first parameters travel in registers: up to three BYTE parameters in A, X, Y, or a WORD/pointer first parameter in A/X followed by an optional BYTE in Y (see the Language Reference, *Register Calling Convention*). Return values are passed in A (byte) or X:A (word/pointer).

At the call site (`_emit_call_args`), simple register arguments (constants, scalar variables, `@variable`) are loaded straight into their registers after everything else; computed ones are evaluated in argument order — the last one stays in its register when nothing is emitted after it, the others are parked on the hardware stack. A simple argument is not deferred past a later argument that contains a call (the call could change it).

An argument in memory waits on the hardware stack when a later argument could overwrite its place: a number when a later argument contains any call (local variables and parameters share memory), a struct when that call can run the same routine (`_may_run()`), and both when a routine calls itself and a later argument reads the parameter. Values that nothing can change (constants, addresses, struct variables out of reach of the calls) are stored last without the stack. A struct with more than 64 bytes cannot wait; this is an error.

For struct-returning functions, the compiler generates a global BSS buffer `__RETBUF_FUNCNAME` after dead-code pruning. The function writes its result there before `RTS`; the caller copies from the buffer to the destination variable.

---

## Optimizer (-O1)

`compile_program()` alternates two passes until nothing changes: `regopt.py` and `jumps.py`. They divide the work strictly:

- everything that depends on the value or the liveness of a register, a flag or a memory
  cell, or on what a routine does (tail calls: `JSR f / RTS` → `JMP f`), belongs to `regopt.py` and `asm_flow.py`, which compute it;
- `simplify_jumps()` works only with control flow: jumps to the next label, branches to a `JMP`, `Bxx near / JMP far` → `B~xx far`,
  code behind `JMP` / `RTS`, unreferenced labels.

The last pass of all, also without `-O1`, is `finish_jumps()`: it does the same, sends a jump to a `JMP` to its target at once, puts the `RTS`
in place of a jump to it, and makes `BRA` of a `JMP` to a near label (65C02).

The older text rules (dead `LDX #0`, `LDA`/`STA` pairs, `CMP #0`, 16-bit stores through
registers, repeated immediates) were removed on 2026-12-12. They compared instruction text
and missed aliases, branch targets, changed index registers and ASM blocks.
What a rule is worth is measured with planted faults (`tests/measure/measure.py faults`).

### ASM blocks

User `asm … end` blocks are emitted verbatim. The text passes never see them:
`asm_blocks.hide_asm_blocks()` replaces every block by one opaque line with its size, and
`restore_asm_blocks()` puts it back. For `regopt.py` a block is one node that no rewrite touches; its
instructions are only read. A *known* block (`AsmBlock.known`: labels of its own `@x`,
branches and jumps to them, left only at its end; a macro in it reads and changes everything) has a summary: `reads` (registers and
flags read before they are set), `writes` (what it may change), `sets` (what it sets for sure, for liveness: in front of
its first branch or label and behind its last label).
`effects()`, `needed_before()`, `Flow.exit_all`, `Facts.writes_cell()`, `Facts._step()`, `update_uses()` and the
routine summaries use it; any other block reads and changes everything. A block that calls a routine is a caller like the
code of the compiler (`Flow.callers`): the registers that the routine keeps have to survive it. Decision of the user: what a
block reads keeps the value that the generated code gives it, with `-O1` as without.
An operand like `table+2-1` is resolved (`Resolver.resolve()`); one with a variable in another expression (`table+IDX*2`) can
be any variable (`Ins.anywhere`).

### Register value tracking (`regopt.py`)

The code is split into segments between barriers (labels, ASM blocks, directives);
conditional branches do not end a segment. Inside a segment the values held by A/X/Y,
memory cells, the stack, N/Z and C are tracked by value numbering (numeric and symbolic
immediates, direct and indirect reads).

Liveness of registers, flags and memory is computed over the whole program:

- branch and `JMP` targets are known labels, a jump through the table of a `switch` goes to the labels in it (`Code.tables`);
  an unknown target keeps everything live;
- `JSR f`: the registers that `f` reads, the variables that it reads before it writes them (`Routines.update_needs()`; its locals can share their places with those
  of the caller), and what is live after the call and can pass through `f`;
- `RTS`: what is live after the calls that can return there, and the registers that the routine
  keeps. If it can be called from an unknown place (ASM block, data, `#KEEP`, `#EXPORT`), a
  function needs all registers and a procedure none, unless an ASM block jumps to it; behind a label of an ASM block in the middle
  of a routine that another block calls or jumps to all of them are needed; a routine that takes its return address
  (`PLA / PLA / RTS`, `TXS`) needs all of them; slot-shared locals and `__TMPn` and transient variables are dead, `__MATHn` too, unless they are live after a call or a LONG result for an ASM block (`Flow.returns()`, `register_liveness()`);
- a read of a volatile variable or of an address without a name: the variables whose address is used. Variables of interrupt handlers need no
  liveness: a store into one of them is never removed (`Routines.interrupt_uses`);
- an indirect read: the pointer (`LDA (pa,X)`: every pointer of the array) and the variables whose address is used;
- an ASM block: what its instructions read and what the routines that it calls read (`_mem_before_block()`); with a macro, or when it can be left in the
  middle, every variable.

An unknown ASM block changes everything that it can reach, a known one what its summary says; a known block
without labels is stepped through like instructions. What the last instructions of a block do, behind its last label,
is known afterwards (`AsmBlock.tail`), unless the block contains something else than instructions (macro, data, `.if`).

Rewrites, applied to a segment until nothing changes (after each one the state is updated
only where it can differ):

- redundant load / transfer removed; load of a value another register holds → `TAX/TAY/TXA/TYA`;
- dead register-only instruction removed; load that only re-creates valid N/Z removed;
- `LDA m / TAX` → `LDX m`; `LDX m … TXA` → `LDA m` when X only carries the value;
- `op lo / TAY / op hi / TAX / TYA / STA d / STX d+1` → both bytes stored directly;
- `CMP/CPX/CPY #0` with N/Z already set, redundant `CLC`/`SEC`, `INC m / DEC m` removed;
- a conditional branch with a known flag is removed or becomes `JMP`;
- store of the value a cell already holds, or store or change overwritten before it is read, removed;
- zero stored with `STZ` (65C02) or a register holding zero (6502), also into a volatile variable;
- `(p),Y` with Y = 0 → `(p)` (65C02);
- arithmetic with known values: the result of `ADC`, `SBC`, `AND`, shifts, `INX` … is loaded instead (`_known_result()`), also
  over a carry that is known; `+ 0` is removed. Not for `ADC` and `SBC` in a program that contains `SED`: there the flags
  behind them are not those of A either (6502), so a `LDA` or `CMP #0` behind the sum stays;
- `CMP n` → `CPX n` / `CPY n` when X or Y holds the same value (A may be free then);
- `INC m / LDY m` with Y = m → `INY / STY m`; `LDA m` → `LDA #n` when m has a known value;
- `LDA #n / STA a … LDA #n / STA b` → `LDX #n / STX a … STX b` when X (or Y) is free.

A segment starts with the facts that hold on every path to it (next section), limited to
registers and variables that are live there; so no rewrite in another segment can remove them.

VOLATILE, PORT and fixed-address operands are never
tracked: the code generator collects their labels in `CodeGen.volatile_labels`, which also
guards `unused_values.py`, the index-register cache and the FOR-loop
shortcuts. An indirect read that must always happen (`PEEK`, data behind a
`volatile` pointer, an element of a large volatile array) carries the comment `; volatile access` (`asm_model.VOLATILE_MARK`);
`CodeGen.emit()` adds it while `_volatile_access` is set. Only reads need it: the optimiser never leaves out a store
through a pointer. Every other variable, global or local, is optimised. A variable shared with an interrupt handler must therefore be declared
`volatile`.

### Calls and loops (`asm_flow.py`)

| Class | What it computes |
| --- | --- |
| `Code` | Lines → nodes (instruction, label, barrier). An ASM block is one opaque node in `nodes`; in `full` its instructions are nodes as well. The last node is data, so every instruction has a neighbour |
| `Code.tables` | Jump tables of `switch` (`__ZAP_jumptable_n`): the labels in them. `JMP (table,X)` names its table, for `JMP (TMP0)` it is the one that the `LDA table,X` in front of it reads |
| `Code.taken` | Variables whose address is used (`#<name`, data, names in ASM blocks). Only these can be changed or read through a pointer or by `POKE` |
| `Code.entries` | Places that unknown code, for example the operating system, can call: labels of code whose address is used, and behind them every place that follows a jump of an ASM block, up to the end of the routine (`@jumps + 3`; `*` counts as the address of its routine) |
| `Flow` | Successors, predecessors, callers; labels whose address is used can be entered from anywhere; `outside`: what is needed where a node leaves the known code |
| `Routines` | Over the call tree (fixed point, recursion included): registers a routine keeps, reads, lets through; variables it reads and writes. Registers, stack and N/Z are followed symbolically, so `PHA … PLA` and `TXA / PHA … PLA / TAX` count as "keeps". `TSX`, `TXS`, taking the return address, a stack of unknown depth at the `RTS`: everything is changed. Code outside of the program (`JSR` or `JMP` to a number, `JMP (vector)`, `PHA / PHA / RTS`) can use the variables in `Code.taken` and what the routines in `Code.entries` read and write, but no other variable of its callers (`Routines.system`). A macro or an `.include` in an ASM block can use everything, and so can any other name that is no label of the program (`scope::name`, `:+`, an equate for a label, a label that occurs twice), and machine code in a variable (`jsr _CODE`) |
| `Facts` | Forward over the whole code: constants and variables whose value A, X and Y hold on every path to a node; variables with a known value |
| `Loop` | Tree of loops = strongly connected parts of the graph, with all edges that enter them |
| `LoopPass` | The rewrites below |

When the segments do not change any more, `LoopPass.run()` does the first of these steps that
finds something, and the analysis starts again:

1. loads and transfers of a value that the register already has, and stores of a value that the
   variable already has, are removed (`LDA m` → `TXA` when X holds m). Locals and parameters of
   another procedure are left out: they count as dead at its `RTS`, so their value may get lost;
2. all writes of a register in a loop load the same value: the load moves in front of every
   entry of the loop (before the label, or before the `JMP` into the loop). Outer loops first.
   `LDA i / CMP #n` does not count when X or Y can be used instead;
3. `LDA i / CMP #n … TAY` → `LDY i / CPY #n`;
4. a variable loaded at the beginning of a loop is kept in the register by the end of the
   loop (`LDA i / CMP #n` → `LDY i / CPY #n`, `INC i` → `INY / STY i`); the load then remains
   only in front of the loop. If nothing reads `i`, the `STY` is removed as a dead store.
   `LDA o / CLC / ADC #2 / STA o` → `INY / STY o` when Y = o + 1 (`Facts` know the relation
   "register = variable + n" as `('off', key, n)`), and the same for a step down. It can begin with
   `TYA` when Y = o. A longer step becomes `… / ADC #8 / TAY / STY o` when `o` is loaded into Y again;
   `INC i` is also done in the register when `i` is loaded into it again behind it (the carry of
   a WORD variable is between them), and a variable that the loop only counts and compares is
   kept in a register that the loop does not use (`_counter_in_free_register()`; when A = i is needed at the
   beginning of every pass, `TXA` is put there, so that A is free for the test of the high byte). The last one may take a register that the
   routine has kept so far (`register_liveness()` finds out whether a caller needs it); the
   summaries of the routines are then computed again;
5. `LDA #n / STA v` in a loop that does not use X or Y → `LDY #n` in front of it, `STY v`;
   `LDY i` → `INY` when Y = i − 1;
6. `JMP test`, where `test` consists of loads, compares and branches whose result follows from the
   known values of variables and registers, goes directly where the test goes (the entry of a
   WHILE loop). A register that the test loads and that is needed there is loaded in front of the jump. It is the last step: the others need the test behind the entry of the loop.

Conditions: the register and N/Z are dead where the new load is inserted; the number of inserted
loads is not higher than the number of removed ones; volatile variables and variables written
by an interrupt handler (`#INTERRUPT`, code that ends with `RTI` or jumps to an unknown address) are not
considered, unless only this handler uses them (`InterruptContexts.private_labels()`). Two changes that could influence each other are
never made after one analysis. The steps 3 to 5 concern only the value that a register has between its writes: these places belong to one
*web* (`_web_of()`), and every web is changed at most once (`_take()`). The counter of a loop is put into a register in all loops
without a common node at the same time. A new analysis costs more than all rewrites, so the number of rounds decides about the time.

Tests: `generated_tests/flow/asmfuzz.py` (random assembly, both versions run in an emulator),
`fuzz.py` (random ZAP programs in four variants), `check_loops.py` (what stays in a loop),
`loopfuzz.py` (random loops over arrays, the results are computed in Python).

### Code that runs in interrupts (`interrupts.py`)

`InterruptContexts` divides the routines: context 0 is the main program, context n the n-th handler with
everything that it calls. Handlers are separated from each other as well, because an NMI can interrupt an IRQ.

A handler is a procedure with `#INTERRUPT` (`WriteAnalysis.declared`), or a routine that ends with `RTI` or
jumps to the operating system and that nobody calls.

- `#INTERRUPT`: the parser checks the header, refuses `RTI` in ASM blocks and warns about `RTS` and `JMP` that
  leave the procedure (`write_analysis.find_exits()`), `sema_routine` refuses calls and
  `_check_no_handler_called()` refuses `JSR`. `gen_routine()` generates the body, `RETURN` jumps to its end, and
  `_end_interrupt_handler()` puts `save_and_restore()` around it for the registers found by
  `changed_registers()`. After the optimisation `save_fewer_registers()` does the same again from the final
  code, where it is known what the called routines change. With `#ASM` the body stays as it is.
- `share_locals_liveness()` adds an edge between all locals of different contexts, so they never share a slot.
- `CodeGen.gen_routine()` generates a routine with the usual names (`__TMP0`, `JSR MUL32`) while
  `use_context(n)` collects the temporaries and runtime routines of the context, and then renames them
  (`rename()`; ASM blocks are left alone). The footer emits the runtime routines once per context.
- `place_in_zeropage()` generates the routines of the handlers on trial to find out which temporaries they
  need (`_measure_temporaries()`); `Storage.assign()` keeps room for them.
- A LONG result is in `__MATH0` of the context of the *function*; `_long_results()` copies it behind the
  `JSR` when the caller belongs to another context.
- A routine called from two contexts belongs to the handler; `_warn_shared_with_interrupt()` reports it.
- `routine_copies.py` runs on the merged program before everything else: a routine with `#COPY` that a handler
  calls directly (from its own code: the handler, routines only it reaches, and copies) gets the copy
  `NAME__HANDLER` for every context but its first one (the main program, else the first handler), with the call
  graph of the AST (`@routine` is a root of the main program, except for handlers). The copy is a deep copy of the
  declaration; in ASM blocks `_NAME$` becomes `_COPY$`, a label or an equate there is an error. Calls in the code
  of the handler are renamed. Everything behind
  it sees ordinary routines, so the copy gets the context of the handler.
- A variable that only one context mentions cannot be changed by an interrupt while its code runs: global ones are in
  `WriteAnalysis.one_context`, `private_labels()` adds local variables and temporaries for `regopt.py`. So loops in
  handlers are optimised like those of the main program. `RTI` restores the flags, and local variables are dead there.

Test: `generated_tests/flow/irqfuzz.py` runs programs in an emulator and interrupts them at random
instructions; the results of the main program and of the handlers must be as without the other one,
and every `RTI` must give back A, X and Y.

### Arrays in loops (`codegen_loops.py`)

`LoopCodegen.plan()` runs before the variables get their addresses. For every loop it collects the
accesses (`CodeGen._analyse_location` takes an address apart: label or pointer + offset + Σ index ×
scale), takes the index variable out of them (`_without_index`) and groups them by the rest, the
*base*; elements of a group that are more than 256 bytes apart are separate groups (`_reaches()`). A group gets a
`LoopPointer`, i.e. a hidden local pointer `_FOR_PTR_n`, when

- the loop does not change the base (`_stable_base`) and every write of the index variable is an
  assignment that the compiler sees (`_writes`); both questions are answered by
  `WriteAnalysis.may_write()`;
- the estimated number of cycles saved is positive (`_GAIN_…`, `_COST_…`).

| Element size | Value of the pointer | Access | When the index changes |
| --- | --- | --- | --- |
| 1 byte | base + high byte of the index × 256 | `LDY i / LDA (p),Y` | only together with `i+1`: `INC i / BNE / INC i+1 / INC p+1` |
| 2, 4, 8 … 128 | base + high byte of (index × size) × 256 | `LDY o / LDA (p),Y / INY …` | `o += step × size`, with the carry `INC p+1` |
| other | base + index × size | `LDY #offset / LDA (p),Y` | `p += step × size` |

`o` is a `LoopOffset`: the hidden BYTE variable `_FOR_OFS_n`, common to all pointers with the same
index variable and size. `_use_offsets()` converts the groups that `_plan_loop()` found; every
distance from the beginning of the element (a field, `arr[i + 1]`) needs a pointer of its own, so
groups with many distances keep the third form. When `index × size` stays in one page, no pointer is
needed (`LoopPointer.page`): `label + k,Y`.

`CodeGen._location_byte()` gives the operand for byte k of any location and moves Y. Copies, `+ - & | ^`
and tests for zero work byte by byte: `_wide_operand_bytes(walking=True)` returns `(p)@place` for an
element that a pointer follows, `_place_operands()` loads the registers and `_walk()` emits the `INY` or
`DEY`. Comparisons of such elements work the same way (`_emit_wide_relational_branch()`).

Elements that an index register reaches (see [Memory Locations](#memory-locations)) have only a `LoopOffset` (a `LoopPointer` with `page` 0 and no address):
`_plan_small()` decides by the estimated cycles, with -O1 under the assumption that the first index of a statement stays in Y and the second one in X. Pointers with an
offset and these elements share it (`_follower()`): `ta[i + d].y = la[i + 60] - ws[i]` has `i * 4` in Y for ta and la.
A place without an index (`poke($0600, x)`, on a 65C02 also `p^` with one byte: `LDA (p)`) leaves Y alone, every other access behind a pointer needs it.
`_waiting_index()` asks `offset_of()` before a product is computed. `ForRange.low` and `ForRange.top` are the limits of the variable for `_range()`. Pointers without a
place in zero page are not used, an offset can be outside of it.

In the code, `_gen_location()` asks `LoopCodegen.location()` first, so loads, stores, compound
assignments, fields and addresses all use the pointers. The address of a `PEEK` or `POKE` is taken apart by `analyse_address()`, for the
plan and for the code: a pointer, the name of an array and `@x` as in `(p + i)^`, a WORD variable in zero page as a pointer, too.
`gen_index_assign()` is called for every assignment to a plain variable and moves the pointers that
follow it. The pointers are ordinary locals for the liveness analysis (set in front of the loop,
needed until its end); `Storage.assign()` places them last, and a pointer without a place in zero
page is not used.

`_for_range()` finds out what is known about the variable of a FOR loop: `span` is the number of its low
bytes that can change (1 to 4, the step behind the last pass included). Steps, the test for the end and the
countdown work only with these bytes, so a LONG counter costs nothing more than a WORD. For the address
only its low 16 bits count: `big[loww(i)]` and `(p + i)^` use the same pointers as a WORD counter (`_split()` looks
into `LOWW()`). A part of the index that is computed alone must have the same value as inside of the whole index: it is a plain
variable or has 16 bits, beside a `LOWW()` 32 bits.
`CodeGen._emit_step()` is the only generator of `variable += one byte` (also outside of loops).

`_gen_countdown()`: when the code of the body (after it has been generated) does not mention the
variable of a FOR loop, the variable counts the remaining passes, every byte the rounds of the one below.
`ForStmt.needs_last` (`unused_values.py`) says whether a statement behind the loop reads the variable: only then it gets its last value there.
`_is_free()` checks that nobody can read it: no jump to the end of the loop when the last value is needed, and `WriteAnalysis.is_private()`: a
local variable whose address is not used, a global one that nobody needs behind a call or a routine (`Symbol.is_transient`, see below), or another global one when the body
calls nothing, has no `return` and no ASM block, and neither a pointer nor an interrupt handler can reach it.

A byte whose index has a constant high byte (a BYTE variable, or a WORD or LONG variable of a FOR loop
with suitable bounds) needs no pointer: `label + high × 256,Y` (`_known_location`).

---

## Values That Nobody Reads

`compiler_pipeline._leave_out_unused()` takes out of the AST what nobody needs, in front of the code generation: the routines that nothing reaches (`used_routines()`), then values, calls
and parameters (`unused_values.leave_out_unused_values()`, rules PROG-11 and PROG-13 to PROG-15). What goes can have been the last use of something else, so both run again until nothing goes. `_Walk` goes through one routine from its
end to its beginning with the set of the variables that are needed; loops are walked until the set does not grow any more. At the end of a routine its local
variables are not needed; what others need of the global and `static` ones, there and at every call, is in `needed`: the variables whose value some routine takes over from others (`_Walk.outside`: needed at the
beginning of a routine, behind a call or behind an ASM block). The walks find this set themselves and are repeated until it does not grow any more; it begins with the names of `--keep-globals`.

- An assignment that nobody needs goes; when its value has an effect (`CodeGen.has_effect()`), only the store goes, and a call becomes a statement.
- A global or `static` variable that is not in `needed` gets `is_transient` and loses its initial value. Everything behind this pass treats it like a local variable: `WriteAnalysis.is_private()`,
  and in the optimiser (parameter `transient`) its memory is dead at every `RTS` and at the end of the program.
- A routine is *quiet* when what is left of it does nothing that can be seen outside (`_Walk.does_something()`). All routines begin as quiet ones, except those with `#KEEP`, `#EXPORT`, `#asm`
  or a call of themselves, and lose it in the same repetition that lets `needed` grow. A call of a quiet routine counts as a computation.
- `_leave_out_parameters()`: a parameter that is not needed at the beginning of its routine goes from the declaration, the signature (`SymbolTable.routines`) and all calls, unless one of the
  calls has an argument for it that does something. One that the routine uses as a variable becomes a local variable. Everything behind it knows nothing about this.
- `prune_unused_variables()` then removes the variables that no statement mentions, `Storage.leave_out_unused()` the transient ones that the optimised code does not mention.

Always needed: `#KEEP`, `#EXPORT`, `volatile`, fixed addresses, arrays, variables whose address is used, that an ASM block names or that an interrupt handler reads.

---

## Module System

`.module` files export their symbols and procedures for use by including files. The module system:

- Loads every file once; files that include each other are accepted, but types are not visible across such a cycle.
- Hides names marked `#NOEXPORT` in a `.module` file: types in declarations from the parser (`exported_types`), everything else (also `E.MEMBER`, `SIZEOF()`) in `symbols.check_exported()`, which compares the file of the use with the file of the owner.
- Separates private names that exist in another file, too (`module_names.separate_private_names()`): before the files are merged, such a name becomes `NAME__MODULE` in its module, in declarations, expressions, types, calls and ASM blocks. A public name, or else the first private one, stays as it is, so everything behind the module system works with different names; messages show the name of the source (`errors.shown_names()`).
- Every global name belongs to one identifier: `module_names.check_global_names()` at the beginning of `compile_program()`.
- Reads and preprocesses every file once (`load()`); an error of the preprocessor names its own file. `.include` and `.module` are found outside of ASM blocks; the parser sees them, too, so that they are errors inside of a routine.
- Ensures module constructors (`proc Constructor()`) are always included even if not directly called.
- Propagates struct and enum definitions across module boundaries.

---

## Zero Page Allocation

`prioritize_for_zeropage()` counts the uses of every scalar variable, weighted by the loops around them (`zp_priority`). `storage.Storage` holds the place of every variable; `Storage.assign()` gives zero page first to what must be there (shared places of local scalars, `#ZP`, temporaries), then to pointers, arrays of pointers, the other scalars, the most used ones first, and finally to the hidden variables of loops. The rest and `#BSS` variables are in BSS and use absolute 3-byte addressing. `Storage.lines()` writes the `.res` lines from the same places. `gen_vars_block()` runs behind the code generation and, with `-O1`, again behind the optimiser: `Storage.leave_out_unused()` takes away the local and transient variables and the shared places that the code does not mention any more.

Temporaries (`interrupts.TEMPS`: names and largest sizes): `_temporaries_of()` reads from the generated code
which ones a context uses and how many bytes; `_math_stack_size()` takes the highest offset of `MATH_STACK`
(all 32 bytes when an ASM block uses the stack with an index). `place_in_zeropage()` first keeps room for all
temporaries of the main program. When something does not fit then, `#ZP` variables included, and always for
interrupt handlers, it generates the code on trial and places the variables again with the measured sizes.

The ZP budget is determined by the first usable ZP address:

- **`-cfg <path>`** (recommended): reads the ld65 linker config and automatically extracts the ZP start address from the `MEMORY`/`SEGMENTS` blocks. This keeps the compiler and linker in sync.
- **`-ZPSTART <addr>`**: manually sets the first usable ZP address. If both `-cfg` and `-ZPSTART` are given, `-ZPSTART` takes precedence.
- **Default** (neither given): all 256 bytes of ZP are available (`zp_start = 0`).

The available ZP space is always `256 - zp_start` bytes. The compiler detects ZP overflow at compile time and reports a clear error if allocations exceed the budget.

The same liveness data give the warning about recursion (`_warn_recursion`): a local that is read after a call that can reach its own routine again.

Locals that are live-range-disjoint are also assigned to shared slots (`__LVSLOT_N`) to reduce total memory usage. Only locals of one class share a slot (byte, word, pointer, array of pointers, array, struct, each with its size; the temporaries of the compiler are a class of their own), so a slot is either in BSS (arrays and structs) or in zero page (scalars and pointers that fit there).

---

## Enum and Const Architecture

Enums are parsed as `EnumDecl` nodes. `sema.analyze_enum()` keeps the values of the members in `SymbolTable.enums`. Before code generation, `constants.subst_const()` replaces all `Identifier` and `FieldAccess` references to consts and enum members with `IntLiteral` nodes. This ensures all constant-valued sub-expressions are visible to `constfold.py` for compile-time evaluation, and that code generation never needs to load const values from memory.

Places that need a constant (const, enum value, array size, address, CASE label) use the single evaluator `constants.eval_const_expr()`. It shares the operators with `constfold.py` and also knows `SIZEOF`, `LOW`, `HIGH`, `LOWW` and `HIGHW`.

`CodeGen.folded()` gives every expression that is computed at run time to `Algebra.collected()`. It computes all that needs only constants: the parts of a sum in any
order (`w + 100 + j + 200` → `w + j + 300`, `10 - (i + 3)` → `7 - i`, `(i + 1) * 10 + 5` → `i * 10 + 15`, `~x` is `-x - 1`), products, quotients, shifts and masks behind each
other (`i / 3 / 5` → `i / 15`, `(b & $F0) >> 4` → `b >> 4`). All operations of an expression are computed modulo 2^W (EXPR-3), so the order does not matter; W must not
change, so the new constant keeps the width of the widest one that it replaces, and the expression stays as it is when that is not possible. `Algebra.compared()` moves the
constants of a comparison to its other side: `i + 3 == 10` → `i == 7`, `b / 10 < 3` → `b < 30`, `b / 10 == 3` → `b - 30 < 10`, `b >> 4 == 3` → `(b & $F0) == $30`,
`b * 3 == 9` → `b == 3`; `(b & 4) == 1` is never true. There is one form of a negation: `-x` is `0 - x`, `a + x * -3` is `a - x * 3`. `generated_tests/algebra/algebrafuzz.py` compares the values before and after with an evaluator of its own.

Constants are computed exactly. `IntLiteral.width` keeps the width of the operands for a negative result, `IntLiteral.complement` marks the result of `~`, whose higher bits are ones in every width. `/`, `%` and `>>` of a negative number depend on the width of the whole expression (CONST-13): their value is a `Pending`, which `value_in()` computes when the width is known. A comparison, `!`, `&&`, `||` and `LOW()` … ask for it in their own width, a place (`eval_const_expr()`, `CodeGen.folded(expr, width)`) in its width or in that of the widest operand. A `Pending` part of a larger expression gets its value from the code generator, which knows the width in which the part would be computed at run time (`CodeGen._constant_part()`); only one that divides by 0 stays in the program. All ways give the same value, because everything that is computed with a `Pending` value wraps in the width of the expression; only for a whole value (`whole=True`) an overflow is an error.

## Names in ASM Blocks

`ast_walker.asm_names()` extracts `_NAME` and `_PROC$NAME` from assembler text (ASM blocks and `#ASM` routines). Pruning treats them as uses and calls; in the liveness analysis all locals of the routine are live in an ASM block, and a routine called there must not share memory with them. A local that a block of another routine names (`WriteAnalysis.named_elsewhere`) has a place of its own, every call can change it, and `_may_run()` treats an argument that calls such a routine like one that calls the routine itself.

---

## Error Reporting

All errors are reported as `SemanticError` (defined in `errors.py`) with:

- Filename, line, and column (mapped back through preprocessor includes)
- Original source text snippet
- Format: `filename:line:col: error: message`

---

## Supported Targets

| Flag | CPU | Notes |
| --- | --- | --- |
| *(default)* | 65C02 | Enables `STZ`, `PHX`/`PLX`/`PHY`/`PLY`, `BRA`, indirect-indexed improvements |
| `-6502` | NMOS 6502 | Disables 65C02-only instructions; uses `LDA #0; STA addr` instead of `STZ` |
| `-O1` | either | Enables the optimizer |
| `--keep-globals[=<names>]` | either | Global and `static` variables count as read at the end of the program (`_wanted_variables()`); for the tests |

The header of the output contains `.SETCPU "6502"`, or for the 65C02 `.IFP02 / .SETCPU "65C02" / .ENDIF`, which keeps a CPU with more instructions selected on the ca65 command line.

## Segment Name Options

The three output segment names are configurable via CLI flags. All default to the ca65 standard names.

| Flag | Default | Segment |
| --- | --- | --- |
| `-SEGZ <name>` | `ZEROPAGE` | Zero-page variables (`.zp:` storage, TMP slots, MATH_STACK) |
| `-SEGB <name>` | `BSS` | Uninitialized data (scalars that overflow ZP, arrays, structs) |
| `-SEGC <name>` | `CODE` | Executable code and runtime helpers |
| `-ZPSTART <addr>` | `0` | First usable ZP address; budget = `256 - addr` bytes |
| `-cfg <path>` | *(none)* | ld65 linker config file; auto-extracts ZP start address |

These flags affect every `.segment "..."` directive emitted by the code generator (`codegen_expr.py`) and the segment-detection logic in the pipeline (`compiler_pipeline.py`). The `-cfg` flag is parsed by `cfgparser.py`.
