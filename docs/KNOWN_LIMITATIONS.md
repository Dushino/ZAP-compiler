---
nav_order: 7
---

# ZAP! Known Limitations & Workarounds

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

**A quick-reference guide to what ZAP! intentionally does not support and how to work around each constraint.**

**Version**: 1.0.0  
**Date**: December 2026  

---

## Architecture & Platform

### 6502/65C02 Target Only

ZAP! compiles exclusively to 6502/65C02 assembly (via ca65/ld65). There is no support for other CPUs or platforms.

### 16-Bit Address Space

All pointers are 2 bytes (WORD). The maximum addressable memory is 64 KB ($0000-$FFFF).

### 256-Byte Zero-Page Limit

The 6502 zero-page ($00-$FF) is shared between system temporaries (MATH_STACK, TMP0-TMP5) and user variables. Programs with many pointers or small variables can exhaust it. Use `-cfg <path>` to automatically read the ZP budget from your ld65 linker config, or `-ZPSTART <addr>` to set it manually (e.g., `-ZPSTART 0x82` for Atari 8-bit). Pointers and global scalars that do not fit go to BSS (a pointer there is copied into zero-page for every access, which is slower); `#ZP` variables, local scalars and the temporaries of the compiler that do not fit are an error at compile time ("Zero page overflow").

**Workaround:** Reduce pointer count; keep addresses in WORD variables outside of zero-page:

```zap
; Instead of many pointers:
byte ^ptr1, ^ptr2, ^ptr3      ; 6 ZP bytes

; Store addresses in words and load into one pointer when needed:
byte ^ptr                     ; 2 ZP bytes
word addr1 #BSS
word addr2 #BSS
word addr3 #BSS
```

### All Types Are Unsigned

ZAP! has no signed integer types. BYTE is 0-255, WORD is 0-65535, LONG is 0-4294967295.

**Workaround:** Implement signed logic manually. For example, treat values >= 128 as negative for BYTE:

```zap
func byte is_negative(byte val)
    if val >= 128
        return 1
    end
    return 0
end
```

### No Floating-Point

There are no float or double types. All arithmetic is integer.

**Workaround:** Use fixed-point arithmetic with lookup tables:

```zap
; Fixed-point 8.8: high byte = integer, low byte = fraction
word fixed_value = $0180     ; 1.5 in 8.8 format

; Or use pre-computed lookup tables
byte sine_table[] = {0, 13, 26, 38, 50, 61, 71, 78, 83, 86, 88}
```

### No Dynamic Memory

ZAP! does not support `malloc`/`free` or any heap allocation. All memory is statically allocated at compile time.

**Workaround:** Use fixed-size arrays as object pools:

```zap
const byte MAX_SPRITES = 10
byte sprite_x[MAX_SPRITES]
byte sprite_y[MAX_SPRITES]
byte sprite_active[MAX_SPRITES]
byte sprite_count = 0

proc spawn_sprite(byte x, byte y)
    if sprite_count < MAX_SPRITES
        sprite_x[sprite_count] = x
        sprite_y[sprite_count] = y
        sprite_active[sprite_count] = 1
        sprite_count = sprite_count + 1
    end
end
```

### No True Recursion

Parameters and local variables are stored in fixed memory locations (zero-page or BSS), not on a call stack. A recursive call overwrites the caller's locals. The compiler reports a warning when one of them is still needed after the call; recursion without such a variable (the recursive call is the last thing a procedure does) works.

For the same reason a routine that an interrupt handler calls while the main program is in it loses its
variables. The compiler warns; mark the routine
[`#copy`](ZAP_LANGUAGE_REFERENCE.md#routines-called-by-interrupt-handlers-copy) to give the handler its own copy.

**Workaround:** Rewrite recursive algorithms iteratively, using explicit arrays as a manual stack:

```zap
; Instead of recursive tree traversal:
byte stack[32]
byte sp = 0

proc push(byte val)
    stack[sp] = val
    sp = sp + 1
end

func byte pop()
    sp = sp - 1
    return stack[sp]
end
```

---

## Type System

### Enum Base Types: BYTE and WORD Only

Enums cannot use LONG as a base type.

```zap
enum byte Color          ; OK
    RED, GREEN, BLUE
end

enum word BigEnum        ; OK
    LARGE_VAL = 1000
end

; enum long X ... end    ; ERROR: unsupported base type
```

### Single-Character Literals Only

Character literals produce a BYTE value. Multi-character literals are not supported.

```zap
byte c = 'A'             ; OK: c = 65
; byte c = 'AB'          ; ERROR
```

### Enum Qualification: Dot Notation Only

An enum member is always written `EnumName.Member`, also in the values of the same enum (`BOTH = Flags.READ | Flags.WRITE`, only members above); its name alone is not visible. Colon syntax (`EnumName:Member`) is not supported.

```zap
byte val = Color.RED     ; OK
; byte val = Color:RED   ; ERROR
```

---

## Variables & Declarations

### Declarations Must Precede Statements

Inside a procedure or function body, all local variable declarations must appear before the first executable statement.

```zap
proc valid()
    byte x = 10          ; declarations first
    byte y = 20
    x = x + y            ; then statements
end
```

```zap
proc invalid()
    byte x = 10
    x = x + 1            ; statement
    byte y = 20          ; ERROR: declaration after statement
end
```

### CONST Restrictions

- Must have an initializer (`const byte X` alone is invalid)
- Cannot have a fixed address (`const byte X @$2000` is invalid)
- The initializer must be a constant expression: numbers, other constants, enum members, `SIZEOF()`, `LOW()`, `HIGH()`, `LOWW()`, `HIGHW()` and all operators. Constants, enums and structs may be declared in any order

### STATIC Restrictions

- Only allowed on **local** variables (not globals)
- Must have an initializer
- Cannot be combined with CONST
- Cannot be combined with PORT

```zap
proc counter()
    static byte count = 0    ; OK
    count = count + 1
end
```

### PORT Restrictions

- Requires a fixed address (`@$xxxx`)
- Cannot be used on arrays or pointers
- Cannot have an initializer
- `#RD` and `#WR` modifiers are only valid together with `port`

```zap
port byte GTIA_HPOS0 @$D000 #WR    ; OK: write-only port
; port byte arr[10] @$D000          ; ERROR: port cannot be array
```

### Array Size Must Be Compile-Time Constant

No variable-length arrays. Array dimensions must be positive integer constants.

```zap
const byte SIZE = 10
byte data[SIZE]              ; OK
; byte data[some_variable]   ; ERROR
```

### No Scalar Array Initialization

You cannot initialize an entire array to a single value in the declaration.

```zap
byte arr[10]                 ; OK: not initialized
byte list[] = {1, 2, 3}      ; OK: explicit initializer list
; byte buf[10] = 0           ; ERROR: scalar init not supported
```

**Workaround:** Use a loop to fill the array:

```zap
byte arr[10]
byte i
proc fill_array()
    for i = 0 to 10
        arr[i] = 0
    end
end
```

---

## Control Flow

### FOR Loops: Negative Step Only as a Constant

A constant negative step counts down. The bound is exclusive, so the loop runs while
`i > end`:

```zap
byte i
proc count_down()
    for i = 10 to 0 step -1
        ; process i = 10, 9, 8, ... 1
    end
end
```

A step held in a variable is always treated as positive (unsigned). To count down by a
variable amount, use a `while` loop.

A constant step of 0 is an error. The value of a variable is not checked: with 0 the loop does not end.

### FOR Loop Bound Is Exclusive

`for i = 0 to N` iterates from 0 through N-1 (N iterations total). The upper bound is **not** included.

```zap
byte i
proc example()
    for i = 0 to 5
        ; i takes values: 0, 1, 2, 3, 4  (NOT 5)
    end
end
```

The loop variable must be able to exceed the last value: `for i = 0 to 256` with a BYTE `i`
never ends (255 + 1 wraps to 0). Use a WORD variable for 256 iterations. The compiler reports
a warning when the bounds are constants.

### BREAK and CONTINUE Target Innermost Loop Only

There is no labeled break or multi-level break. `break` exits only the immediately enclosing loop or switch. `continue` skips to the next iteration of the immediately enclosing loop.

**Workaround:** Use a flag variable:

```zap
byte done = 0
byte i, j

proc nested_search()
    for i = 0 to 10
        for j = 0 to 10
            if found_it(i, j)
                done = 1
                break           ; exits inner loop only
            end
        end
        if done
            break               ; exits outer loop
        end
    end
end
```

### SWITCH: Case Labels Must Be Constants

Every constant expression is allowed: numbers, constants, enum members, `SIZEOF()`, `LOW()`,
`HIGH()`, `LOWW()`, `HIGHW()` and all operators (`case 1 << 3`, `case MAX - 1`). Variables and
function calls are not. The value must fit into the type of the `switch` expression.

```zap
const byte STATE_PLAY = 1
byte state = STATE_PLAY

proc update()
    switch state
        case STATE_PLAY         ; OK: constant
            ; ...
            break
        case 2                  ; OK: literal
            ; ...
            break
        ; case some_var         ; ERROR: not a constant
    end
end
```

### SWITCH: No Duplicate Case Labels

Each case value must be unique within the same switch statement.

---

## Expressions

### Expression Nesting Depth Limited

An expression can have at most 1000 binary operators, also counted in its arguments and indices ("Expression has more than 1000 operators"); at most 16 values can wait for their right operand at the same time ("Expression too complex: … values wait for the right operand at the same time"), and parentheses can be nested 500 times.

**Workaround:** Break complex expressions into temporary variables:

```zap
; Instead of one huge expression:
; result = a + b * (c + d * (e + f * (g + h * (i + j))))

; Use temps:
long t1 = i + j
long t2 = h * t1
long t3 = g + t2
; ... and so on
```

### No Pointer Addition

Adding two pointers is not allowed (`ptr1 + ptr2`). You can add a pointer and an integer, or subtract two pointers of the same type.

### No Struct Arithmetic

A struct variable holds a group of fields, not a single number, so the
compiler cannot add, subtract, multiply, order-compare, or apply logical/bitwise
operators to two structs as a whole.
The following operators on struct values are rejected at compile time:
`+`, `-`, `*`, `/`, `%`, `<`, `>`, `<=`, `>=`, `&&`, `||`.

**Exception: `==` and `!=` are supported** for two struct values of the same
size (the struct types do not need to match — only their byte sizes must be
equal). The compiler generates a byte-by-byte memory comparison (MEMCMP
subroutine, included only when used):

```zap
struct Point
    byte x
    byte y
end

struct Vec2     ; different type, but same size (2 bytes)
    byte dx
    byte dy
end

Point p1
Point p2
Vec2  v

; Allowed: == and != between same-size structs
if p1 == p2
    ; ...
end
if p1 != v      ; OK: Point (2 bytes) vs Vec2 (2 bytes)
    ; ...
end

; NOT allowed: size mismatch
; struct Big  byte a  byte b  byte c  end
; if p1 == big_var   ; ERROR: Cannot compare structs of different sizes (2 vs 3 bytes)

; NOT allowed: arithmetic or ordering on structs
; byte sum = p1 + p2          ; ERROR: Struct values cannot be used in binary expressions
; if p1 < p2 ...              ; ERROR: Struct values cannot be used in binary expressions
```

This restriction applies **only to whole struct values**. Individual struct
fields behave like ordinary scalars, and pointers to structs behave like
ordinary pointers:

```zap
struct Point
    byte x
    byte y
end

proc fields_and_pointers(Point p1, Point p2)
    Point ^a = @p1
    Point ^b = @p2
    byte sum = p1.x + p2.x     ; OK: BYTE + BYTE

    if p1.x == p2.x            ; OK: comparing scalar fields
        sum = 0
    end
    if a == b                  ; OK: pointer comparison (compares addresses)
        sum = 1
    end
    a = a + 1                  ; OK: pointer arithmetic
end
```

**Workaround for unsupported operators:** Operate on fields one by one, or
write a helper PROC that does the field-wise work for you.

### No Bitwise Operations on Pointers

Bitwise operators (`&`, `|`, `^`, `~`, `<<`, `>>`) and the negation `-p` cannot be applied to pointer types. `!p`, `p && x` and `p || x` are
possible: a pointer is true when it is not 0.

**Workaround:** Copy the pointer into a WORD variable if you truly need bit manipulation on an address.

### Address-Of (@) Needs an Object in Memory

The `@` operator works with variables, array elements, struct fields, data behind pointers, procedures and
functions, also with computed indices. A value that has no address is rejected:

```zap
byte arr[10]
byte i = 5
word addr = @arr[i + 1]     ; OK
; word bad = @(i + 1)       ; ERROR: Cannot take address of this expression
const byte K = 5
; word bad2 = @K            ; ERROR: A constant has no address
```

### LOW/HIGH: Not for Structs

`low()` and `high()` work on scalar and pointer types only. Passing a struct value is an error.

### LOWW/HIGHW: LONG Only

`loww()` and `highw()` accept only LONG-type expressions. Passing BYTE or WORD is an error.

---

## Pointers

### Pointers Must Reside in Zero-Page

The 6502's indirect addressing mode `(addr),Y` requires the pointer to be in zero-page. The compiler places all pointers in ZP. If zero-page is exhausted, pointer allocation fails.

### No Pointer-to-Pointer Chains

You cannot create a pointer that points to another pointer. Assigning one pointer to another copies the *address value*, not a reference to the pointer itself.

```zap
byte x = 100
byte ^ptr1 = @x
byte ^ptr2 = ptr1    ; ptr2 gets the same address as ptr1 (copy)
                     ; NOT a pointer to ptr1
```

### Pointer Comparison Restricted

Pointers can be compared against other pointers (also of a different type), WORD values and the literal constant `0`. Comparing a pointer to a BYTE variable or a constant from 1 to 255 is rejected.

```zap
byte ^ptr = @data
if ptr != 0          ; OK: compare to NULL/0
    ; ...
end
; if ptr > 100       ; ERROR: Invalid pointer comparison (100 is a BYTE)
```

### Port Directions Behind a Pointer: Only the Field

The modifier of a field (`#RD`, `#WR`) holds for every access to it, also behind a pointer (`p^.f`, `(p + 1)^.f`). The direction of
an instance (`port Dev D @$D000 #WR`) and the default of its `port struct` belong to the instance: they are checked where the
instance is named (`D.f`), not behind a pointer to it.

---

## Structs & Arrays

### No Whole Struct-Array Copy

Assigning one struct array to another (`dst = src` where both are arrays of structs) is not supported.

**Workaround:** Copy element by element in a loop:

```zap
struct Point
    byte x
    byte y
end

Point src[5]
Point dst[5]
byte i

proc copy_points()
    for i = 0 to 5
        dst[i] = src[i]     ; single struct copy IS supported
    end
end
```

### Local Structs Always Considered Initialized

The definite-assignment analysis does not track per-field initialization for struct variables. Local structs are always treated as initialized, which means reading uninitialized fields is not caught at compile time.

**Best practice:** Always initialize struct fields explicitly after declaration.

### Local Arrays Always Considered Initialized

Similarly, local arrays bypass uninitialized-variable detection. The memory is not cleared: an element that was never written contains whatever the memory contained before.

### No Runtime Array Bounds Checking

The compiler does not insert bounds checks at runtime. Accessing an out-of-bounds index silently reads/writes incorrect memory.

**Best practice:** Always validate indices against array size before access.

### Struct Field Access on Function Call Re-Evaluates

Accessing different fields of a function return value causes the function to be called multiple times:

```zap
struct Point
    byte x
    byte y
end

func Point make_point(byte x, byte y)
    Point p = {x, y}
    return p
end

proc two_calls()
    ; Each field access calls make_point() separately:
    byte x = make_point(10, 20).x   ; call 1
    byte y = make_point(10, 20).y   ; call 2
end
```

**Workaround:** Store the result in a temporary struct:

```zap
proc one_call()
    Point p = make_point(10, 20)    ; single call
    byte x = p.x
    byte y = p.y
end
```

---

## Functions & Procedures

### No Function Overloading

Each function or procedure name must be unique. You cannot define two functions with the same name but different parameter lists.

### No Variadic Parameters

Functions and procedures accept a fixed number of parameters. There is no `...` or variable-argument mechanism.

### Parameters Are Pass-By-Value

All parameters (including structs) are copied when passed. Modifying a parameter inside a procedure does not affect the caller's variable.

**Workaround:** Pass a pointer to modify the original:

```zap
proc set_value(byte ^ptr, byte val)
    ptr^ = val
end

proc main()
    byte x = 0
    set_value(@x, 42)    ; x is now 42
end
```

### FUNC Must Have Top-Level RETURN

A function must have a `return` statement reachable at the function's top level. Having `return` only inside `if`/`else` branches is not sufficient.

```zap
; This works:
func byte min(byte a, byte b)
    if a < b
        return a
    end
    return b             ; top-level return required
end

; This does NOT work:
; func byte min(byte a, byte b)
;     if a < b
;         return a
;     else
;         return b       ; ERROR: no top-level return
;     end
; end
```

### Return Type Validation

The compiler validates that `return` expressions match the declared return type:

- **Scalar widening/narrowing** is allowed freely (BYTE ↔ WORD ↔ LONG)
- **Pointers are WORD-compatible** — returning a pointer where WORD is expected (or vice versa) is allowed
- **Struct returns require exact type match** — returning a different struct type, or a scalar where a struct is expected, is a compile-time error
- **Missing `return` expression** in a `func` is a compile-time error

```zap
func Point make()       ; Returns struct
    return 42           ; ERROR: expected struct 'POINT', got BYTE
end

func byte get_val()
    Point p
    return p            ; ERROR: expected BYTE, got struct 'POINT'
end
```

### Default Parameters Must Follow Required Parameters

Parameters with default values must come after all required parameters.

```zap
proc draw(byte x, byte y, byte color = 1)    ; OK
end

; proc plot(byte x = 0, byte y)              ; ERROR
; end
```

---

## Module System

### No Shared Types in Circular Includes

If module A includes module B and module B includes module A, the structs, unions and enums of one of them are not known in the other.

**Workaround:** Extract shared definitions into a third module that both A and B include.

### Module Files Cannot Define main()

The `main()` entry point must be in the top-level program file, not in a module.

### Module Name Must Be Quoted

The `.module` directive requires a quoted string:

```zap
.module "math_lib"       ; OK
; .module math_lib       ; ERROR
```

---

## Inline Assembly

### Assembler Directives Only Inside asm...end Blocks

Assembler directives like `.segment` and `.byte` are only allowed inside `asm ... end` blocks; elsewhere they are reported as unknown directives. The exception is `.incbin`, which ZAP! also accepts outside of procedures.

```zap
proc load_data() #keep
    asm
        .segment "DATA"
        .byte 1, 2, 3
    end
end
```

`.ifdef` and `.ifndef` are processed by the ZAP! preprocessor everywhere, also inside `asm` blocks, and test the symbols of ZAP! (`.define`, `-D`). A `.define NAME text` with a text in an `asm` block is also passed on to the assembler, where it is a macro. The other conditional directives of ca65 (`.if`, `.ifblank`, ... with their `.else` and `.endif`) are left to the assembler.

**Notes:**

- The compiler automatically restores the CODE segment after each `asm ... end` block, so manual `.segment "CODE"` is not needed.
- ZAP compiler does not check anything inside an `asm` block — the content is copied verbatim into the generated assembly.
- If you need assembly only to include data (as shown above), use `#keep` to prevent the procedure from being optimized away when it is not called.
- If you happen to call `load_data()`, nothing catastrophic happens — the compiler emits only `RTS` in the `CODE` segment at the end of the procedure, and the data resides in the `DATA` segment. However, if you place raw data into the `CODE` segment and then call the procedure, the CPU will attempt to execute the data as instructions, with unpredictable results.
- ZAP language is case-insensitive, but the ca65 assembler is not. Remember this when referring to ZAP variables from an `asm` block.

### Do Not Use END as an Assembly Label

The keyword `END` terminates the `ASM` block. Using it as a label or instruction operand prematurely closes the block.

### Calling Convention Is Not Stable

Parameter passing is optimized per compilation. Register assignments (A, X, Y) for procedure parameters may change. Avoid calling ZAP procedures with more than 3 bytes of parameters from inline assembly.

### ASM Blocks Are Opaque to the Optimizer

No optimization pass changes the code inside `asm ... end` blocks, with or without `-O1`. The
instructions appear in the output exactly as written. With `-O1` they are read to find out which
registers and variables they change. A block in a loop keeps the optimizer from holding values
in registers across it, because the block may need any of them.

Names that occur in an `asm` block (`_NAME`, `_PROC$NAME`) count as used, so the variables,
procedures and functions behind them are not removed. When assembler code from another file
uses them, declare them with `#KEEP`; without it a global variable that the program only sets is
left out, with the values.

### Decimal Mode: Only for Sums That Are Stored

ZAP! computes in binary. After an `asm` block with `sed`, `+` and `-` of bytes give packed decimal results (`$19 + 1` is
`$20`), until a block with `cld`. Everything else, for example loops, indices, products and comparisons with `<`, needs the binary mode.

On the 6502 the flags behind such a sum are not those of the result. Store the sum and compare the variable:

```zap
byte score = $99
byte over
proc main()
    asm
        sed
    end
    score = score + 1
    if score == 0            ; right on both processors; `if score + 1 == 0` is not on the 6502
        over = 1
    end
    asm
        cld
    end
end
```

---

## Identifiers

### Leading Underscore Forbidden

Identifiers starting with `_` are reserved for compiler-generated symbols. Source code cannot use them.

```zap
; byte _count = 0        ; ERROR: leading underscore reserved
byte count = 0           ; OK
```

### Case-Insensitive

ZAP! identifiers are case-insensitive. `myVar`, `MyVar`, and `MYVAR` all refer to the same symbol.

---

## Source File Encoding

### ASCII Only in Code and Strings

Source files are read as UTF-8. Other than ASCII characters are allowed only in comments; in a string literal or an identifier they are an error:

```zap
byte title[] = "Skore"       ; comment in any language: skóre → OK
; byte name[] = "Skóre"      ; ERROR: Non-ASCII character in string literal
```

String literals support escape sequences for special characters: `\n`, `\t`, `\xHH`, `\\`, `\"`, etc. See the Language Reference for the full list.

---

## Uninitialized Variable Detection Gaps

The definite-assignment analysis catches most uninitialized reads but has known blind spots:

- **Inter-procedural initialization**: If a procedure writes through a pointer, the caller still sees the variable as uninitialized.
- **Pointer aliasing**: `ptr^ = 42` does not mark the pointed-to variable as initialized.
- **WHILE loop bodies**: Variables initialized only inside a WHILE may be flagged since the loop might not execute.
- **Globals**: Only local variables are tracked; globals are not analyzed.

See [Safety Features](ADVANCED_TOPICS.md#safety-features) in the Advanced Topics for full details.

---

*For complete language syntax and semantics, see the [ZAP! Language Reference](ZAP_LANGUAGE_REFERENCE.md).*
*For advanced techniques and workarounds, see [Advanced Topics](ADVANCED_TOPICS.md).*
