---
nav_order: 4
---

# ZAP! Advanced Programming Topics

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

**Advanced Concepts and Techniques for Expert ZAP! Programmers**  
**Version**: 1.1.0  
**Date**: December 2026  

---

## Table of Contents

1. [Pointer Operations](#pointer-operations)
2. [Memory Management](#memory-management)
3. [Inline Assembly](#inline-assembly)
4. [Hardware Access](#hardware-access)
5. [Optimization Techniques](#optimization-techniques)
6. [Module System Deep Dive](#module-system-deep-dive)
7. [Performance Profiling](#performance-profiling)
8. [Advanced Patterns](#advanced-patterns)
9. [Debugging Assembly Output](#debugging-assembly-output)
10. [Compiler Internals](#compiler-internals)
11. [Best Practices](#best-practices)
12. [Troubleshooting Advanced Issues](#troubleshooting-advanced-issues)
13. [Memory Allocation Details](#memory-allocation-details)
14. [Safety Features](#safety-features)
15. [Debugger Symbol Support](#debugger-symbol-support)

---

## Pointer Operations

### Understanding Pointers

Pointers store memory addresses. In ZAP!, pointers are 16-bit values (word-sized):

```zap
byte x = 42
byte value
byte ^ptr               ; Pointer type

proc main()
    ptr = @x            ; Store address of x (address-of operator)
    value = ptr^        ; Dereference (read from address)
    ptr^ = 99           ; Dereference (write to address)
end
```

### Taking Addresses

The `@` operator (address-of) retrieves an address:

```zap
byte data = 100
byte ^ptr = @data   ; Get address of data, store in ptr
```

**What's stored in `ptr`?**

- The 16-bit memory address where `data` lives
- Compiler assigns this address automatically

**Note:** The `@` operator is the only supported syntax for taking addresses. Use `@var` (not `^var`) in expressions and initializers.

### Getting Addresses of Complex Expressions

The `@` operator works with arrays and struct fields:

```zap
; Array element address
byte arr[] = {10, 20, 30}
word elem_addr = @arr[1]    ; Address of arr[1]

; Struct field address
struct Point
    byte x
    byte y
end

Point p = {50, 100}
word field_addr = @p.x      ; Address of p.x field
```

Indices may be computed (`@arr[i + 1]`) and the object may be reached through a pointer
(`@sp^.x`, `@ptr[i]`).

### Dereferencing

The `^` operator also reads/writes through pointers:

```zap
byte x = 50
byte ^ptr = @x

; Read through pointer
byte value = ptr^   ; value = 50

; Write through pointer
ptr^ = 99
; Now x = 99
```

### Pointer Arithmetic

Pointers support strict C-style addition and subtraction. **Type matters**:

```zap
byte arr[] = {10, 20, 30}
word addresses[] = {$1000, $2000, $3000}

proc main()
    byte ^ptr = @arr
    word ^wptr = @addresses
    byte second
    word addr2, distance

    ; BYTE pointer: +1 moves 1 byte
    ptr = ptr + 1           ; Points to second element
    second = ptr^           ; second = 20

    ; WORD pointer: +1 moves 2 bytes (word size)
    wptr = wptr + 1         ; Points to second WORD (2 bytes later)
    addr2 = wptr^           ; addr2 = $2000

    ; Pointer Difference: Distance in elements
    distance = wptr - @addresses  ; Returns 1 (1 element apart)
end
```

**The scaling is automatic:**

- `ptr + 1` moves 1 byte for `byte ^ptr`
- 2 bytes for `word ^ptr`
- 4 bytes for `long ^ptr`
- `sizeof(Point)` bytes for `Point ^ptr`

**Pointer comparisons**:
Pointers support all relational operators (`==`, `!=`, `<`, `>`, `<=`, `>=`) against other pointers, `word` values and the literal constant `0`. Comparing a pointer to a `byte` is an error.

### Pointer Arrays

Array of pointers to data:

```zap
byte data1[] = "First"
byte data2[] = "Second"
byte ^ptrs[2] = {@data1, @data2}

proc main()
    ; Access through array
    byte char1 = ptrs[0]^   ; 'F' from data1
    byte char2 = ptrs[1]^   ; 'S' from data2
end
```

**Note:** Pointer arrays are stored in zero page if they fit; otherwise they are placed in BSS. ZP-only optimizations apply only when the array is in zero page.

### Pointer to Pointer (Limited)

ZAP! doesn't support full pointer-to-pointer chains, but you can simulate:

```zap
byte x = 100
byte ^ptr1 = @x
byte ^ptr2 = ptr1       ; NOT pointer to ptr1, but copy of address
```

### Common Pointer Pitfalls

**Invalid Dereference:**

```zap
byte x = 10
byte y = x^    ; ERROR: Cannot dereference non-pointer
```

**Non-ZP Pointers:**

```zap
byte ^ptr @$2000   ; Fixed address, not in zero-page
byte v = ptr^      ; Works via TMP0 (slower), no ZP-only optimizations
```

### Pointer Optimization

- `ptr^`, `ptr^.field`, `ptr[i]` and `(ptr + i)^` with a `byte` index or a constant up to 255
  use the pointer in zero-page directly: `LDY i / LDA (ptr),Y`; also other distances that are never
  above 255, `ptr[(i & 15) * 2 + 1]`. A `word` index needs an address calculation.
- A `for` loop that walks through a large array with its loop variable uses a running
  pointer (with `-O1`).
- Outside of loops, an element of a large array (more than 256 bytes) with 1, 2, 4 or 8 bytes is
  reached with the low byte of its offset in Y: `LDA b / ASL A / TAY / LDA #0 / ADC #>wa /
  STA TMP0+1 / LDA #<wa / STA TMP0 / LDA (TMP0),Y`. Elements of other sizes need the whole sum.
- With `-O1` a value read through a pointer is not read again as long as nothing can change
  it. Use `volatile` for memory that changes by itself.

### Advanced Example: Linked List

```zap
; Simple linked list node structure (simulated with arrays)
byte value[10]              ; Node values
byte next_index[10]         ; Next node index (255 = end)
byte list_start = 0         ; Start of list

proc traverse_list()
    byte current = list_start
    byte node_value
    
    while current != 255
        node_value = value[current]
        current = next_index[current]
    end
end
```

---

## Memory Management

### Zero-Page (ZP)

Special 256-byte area for fast operations:

```text
$00-$FF = Zero-page
```

Fastest and smallest code for:

- Variables
- Pointers
- Temporary values

```zap
byte x              ; Goes to zero-page (if space available)
byte arr[256]       ; Too big - goes to BSS (high RAM)
```

### ZP Allocation Order

The compiler allocates in this order:

1. **System temporaries** - TMP0-TMP5, MATH0/MATH1 and the math stack, only those that the program uses
2. **Variables marked `#ZP`**
3. **Pointers** - must be in ZP; if they do not fit, the compiler reports an error
4. **Other scalars** - those that are used most first; the rest goes to BSS
5. **Arrays and structs** - BSS (arrays of pointers go to ZP if they fit)

See [Zero Page Prioritization](#zero-page-prioritization) for details.

### BSS (Uninitialized RAM)

The linker places BSS behind the program (see `cfg/my_atari.cfg`). It is not part of the
program file and nothing clears it, so variables without an initializer have an undefined
value at program start.

```zap
byte large_array[256] @$3000      ; Fixed address, not in BSS
byte another[512]                 ; Auto-placed in BSS
```

### Fixed-Address Variables

Explicitly place variables for hardware access:

```zap
port byte GTIA_HPOS0 @$D000 #WR ; Hardware register
byte screen_data[256] @$BC40    ; Screen memory

proc set_player_pos(byte x)
    GTIA_HPOS0 = x          ; Direct hardware access
end
```

**Benefits:**

- Access hardware-mapped registers
- Reserve specific memory for cartridge/OS
- Create custom memory maps

### Memory Collision

Be careful with fixed addresses. The compiler checks neither whether two variables share an
address (which can be intended) nor whether the address belongs to the program:

```zap
byte var1 @$2000
byte var2 @$2000   ; the same memory as var1
```

### Dynamic Memory (Not Supported)

ZAP! doesn't support malloc/free. All memory is static.

### Static Local Variables (Persistent State)

Static variables are local variables that retain their values between procedure calls. Unlike regular local variables (which are re-initialized on each entry), static variables are initialized only once at program startup.

**Syntax and Behavior:**

```zap
func byte increment_counter()
    static byte counter = 0    ; Initialized once at program start
    counter = counter + 1
    return counter
end

proc main()
    byte x1 = increment_counter()  ; Returns 1, counter now = 1
    byte x2 = increment_counter()  ; Returns 2, counter now = 2
    byte x3 = increment_counter()  ; Returns 3, counter now = 3
end
```

**Initialization Flow:**

1. Program starts
2. Global variables are initialized
3. Static local variables are initialized (in order of procedures)
4. Module constructors are called, the most deeply included module first
5. MAIN is called
6. After MAIN ends, endless loop is performed

**Rules:**

- Only for **local variables** (inside procedures/functions)
- Cannot combine with `CONST` modifier
- Must have an initializer (static variables can't be uninitialized)
- Storage is in zero-page (ZP) if space available, otherwise in BSS

**Use Cases:**

1. **Call counters:**

   ```zap
   func byte get_object_id()
       static byte next_id = 1
       byte id = next_id
       next_id = next_id + 1
       return id
   end
   ```

2. **State machines:**

   ```zap
   proc game_state()
       static byte state = 0  ; 0=menu, 1=playing, 2=paused

       if state == 0
           ; Handle menu
           state = 1
       elseif state == 1
           ; Handle game
           if player_pressed_pause
               state = 2
           end
       elseif state == 2
           ; Handle pause
           if player_pressed_resume
               state = 1
           end
       end
   end
   ```

   `enum` and `switch` make such a state machine easier to read.

3. **Resource pools:**

   ```zap
   const byte MAX_SPRITES = 10

   func byte allocate_sprite()
       static byte sprite_count = 0

       if sprite_count == MAX_SPRITES
           return 255  ; no sprite is free
       end
       sprite_count = sprite_count + 1
       return sprite_count - 1
   end
   ```

**Memory Considerations:**

Static local variables occupy memory like global variables - they're allocated in zero-page or BSS at compile time, not on the stack. Therefore:

- Each static variable takes permanent memory
- Static variables are always available (no stack overhead)
- Good for values that need to persist but shouldn't be global

---

## Inline Assembly

### Basic ASM Block

Embed raw 6502 assembly:

```zap
proc setup_display()
    asm
        LDA #$40
        STA $D400
    end
end
```

### Assembly Labels

Create local labels:

```zap
proc loop_example()
    byte i = 10
    
    asm
    LOOP:
        INC $D000
        DEC _LOOP_EXAMPLE$I          ; Decrement local i (internal name: _LOOP_EXAMPLE$I)
        BNE LOOP
    end
end
```

Variables, procedures and functions whose names occur in an `asm` block are not removed as
unused. (Use `#KEEP` for those that only separately assembled code refers to.)

A block can also name a local variable of another routine (`_MAIN$X` in a procedure that `main` calls). Such a variable shares its
memory with no other one, and its value is read again behind every call.

### Accessing ZAP Variables

Variables are prefixed with `_` and written in upper case (ca65 distinguishes the case):

```zap
byte my_var = 0
word my_word = 0

proc use_globals()
    asm
        LDA _MY_VAR     ; Load byte variable
        LDX _MY_WORD    ; Load low byte of word
        LDY _MY_WORD+1  ; Load high byte of word
    end
end
```

### Assembly Label Naming Convention

The ZAP compiler uses a systematic naming convention to prevent collisions between your source code identifiers and compiler-generated labels. Understanding this convention is essential when writing inline assembly and referencing symbols.

#### The Rules

1. **Global identifiers** (global variables, procedures, functions) are prefixed with a **single underscore** (`_`), e.g. `my_var` → `_MY_VAR`
2. **Local identifiers** (local variables, parameters) use a **dollar sign** (`$`) to separate the procedure name from the variable name, e.g. local `result` in proc `compute` → `_COMPUTE$RESULT`
3. **Compiler-Generated Identifiers** (internal labels, temps, runtime helpers) are prefixed with **double underscore** (`__`)

The `$` separator for locals prevents naming collisions that would occur with underscore-only naming (e.g. global `test_result` and local `result` in proc `test` would both become `_TEST_RESULT` with underscores, but with `$` the local becomes `_TEST$RESULT`). This requires `.FEATURE dollar_in_identifiers` in ca65, which the compiler emits automatically.

#### Source Identifiers: Single Underscore Prefix

All symbols declared in your ZAP code receive a single `_` prefix in assembly:

```zap
byte counter = 0
word address = $2000
byte data[] = {1, 2, 3}

proc initialize()
    counter = 0
end

func byte calculate()
    return counter + 10
end

proc main()
    asm
        ; Access variables with _ prefix
        LDA _COUNTER
        STA _ADDRESS        ; low byte
        
        ; Call procedures/functions with _ prefix
        JSR _INITIALIZE
        JSR _CALCULATE
        
        ; Access array with _ prefix
        LDA _DATA           ; data[0]
        LDX _DATA+1         ; data[1]
    end
end
```

**Key Points:**

- Global variables: `my_var` → `_MY_VAR`
- Local variables: `result` in `compute()` → `_COMPUTE$RESULT`
- Parameters: `index` in `use_lookup()` → `_USE_LOOKUP$INDEX`
- Procedures: `setup()` → `_SETUP`
- Functions: `get_value()` → `_GET_VALUE`
- The first instruction of the program: `GLOBAL_START`, the only name without a prefix. It is the start address for the header of an
  executable file or for a jump that starts the program again

#### Compiler-Generated Identifiers: Double Underscore Prefix

The compiler generates many internal labels and helpers that use `__` prefix. You generally **should not reference** these directly, but knowing them helps avoid conflicts and assists debugging.

##### System Temporaries

Core 6502 working registers in zero page:

```asm
__TMP0, __TMP1, __TMP2, __TMP3, __TMP4, __TMP5  ; Temporaries (2 bytes each)
__MATH_STACK    ; Intermediate results (as many bytes as the program needs, at most 32)
__MATH0         ; Math operand 0 and result (4 bytes)
__MATH1         ; Math operand 1 (4 bytes)
```

Only those that the program needs exist, so an `asm` block should not use them. They are not
preserved between two statements.

##### Runtime Helper Routines

The compiler generates helper routines for complex operations:

**Arithmetic** (the name gives the width of the operands; `_A` / `_AX`: the right operand is
in registers):

```asm
__MUL8, __MUL16_8, __MUL16, __MUL32       ; multiplication
__DIV8, __DIV16_8, __DIV16, __DIV32       ; division
__MOD8, __MOD16_8, __MOD16, __MOD32       ; modulo
__LSHIFT32, __RSHIFT32                    ; 32-bit shifts
```

Addition, subtraction, bit operations and comparisons are inline code for all widths.

**Memory operations:**

```asm
__COPY_BYTES16  ; copy more than 256 bytes (TMP0=source, TMP2=destination, TMP4=count)
__MEMCMP        ; compare two structs
```

##### Control Flow Labels

Control structures generate labels with `__ZAP_` prefix:

```zap
proc example()
    byte i = 0
    while i < 10
        i = i + 1
    end
    
    if i == 10
        ; Do something
    end
end
```

The labels describe the structure (the numbers are unique in the whole program):

```asm
__ZAP_while_*, __ZAP_while_body_*, __ZAP_endwhile_*   ; WHILE
__ZAP_repeat_*, __ZAP_repeat_cond_*, __ZAP_endrepeat_*  ; REPEAT
__ZAP_for_body_*, __ZAP_for_cont_*, __ZAP_endfor_*    ; FOR
__ZAP_then_*, __ZAP_else_*, __ZAP_endif_*             ; IF
__ZAP_case_*, __ZAP_switch_next_*, __ZAP_endswitch_*  ; SWITCH
__ZAP_bool_*, __ZAP_REL_*                             ; logical values and comparisons
```

##### Loop Temporary Variables and Loop Shape

The bound and the step are evaluated once, before the first pass. A FOR loop gets a
hidden temporary for a bound or step that is an expression, or a variable that the loop
can change:

```zap
proc count(byte n)
    byte i
    for i = 0 to 10        ; constant: compared as an immediate (CMP #$0A), no temp
    end
    for i = 0 to n         ; variable the loop cannot change: compared directly, no temp
    end
    for i = 0 to n + 1     ; expression: evaluated once into _COUNT$_FOR_END_1
    end
    for i = 0 to n         ; n changes in the body: its start value is kept in a temp
        n = n - 1
    end
end
```

A variable counts as changed when the body assigns it, uses it as a nested loop
variable, takes its address (`@n`) or contains an `asm` block. A variable that is
`volatile` always counts as changed, and so does a global variable that an interrupt handler
changes. A call in the body changes the global variables that the called routine, or a routine
called by it, assigns or mentions in an `asm` block. `POKE` and a store through a pointer
change only variables whose address the program uses (`@n`); a local variable of this kind also
counts as changed by every call.

The test sits at the bottom of the loop, so each iteration runs one backward branch and
no `JMP`:

```asm
        LDA #0 / STA i          ; i = start
        [entry test]            ; omitted when start < end is known at compile time;
                                ; a BYTE or LONG test is duplicated here; for i = 0 to n
                                ; with a WORD or LONG i only tests n != 0; any other
                                ; WORD/pointer test is reached by JMP __ZAP_for_next_N
__ZAP_for_body_N:
        ...                     ; body
__ZAP_for_cont_N:               ; continue lands here: step, then test
        INC i                   ; i += step
__ZAP_for_next_N:
        LDA i / CMP #$0A
        BCC __ZAP_for_body_N
__ZAP_endfor_N:
```

A `word` or `long` loop variable that the body does not change is only compared for equality, the
low byte first, because it differs in nearly every pass. This needs the step 1 or -1, or a constant
start, end and step. When the end is a multiple of 256, the test is needed only when the low byte
becomes 0. Bytes that cannot change are neither counted nor compared, so `for i = 0 to 1000` costs the same
with a `long` as with a `word` variable.

A `while` loop has the same shape. It is entered at the test, and `continue` goes there, too:

```asm
        JMP __ZAP_while_N       ; -O1: omitted when the result of the first test is known
__ZAP_while_body_N:
        ...                     ; body
__ZAP_while_N:
        LDA i / CMP #$0A        ; i < 10
        BCC __ZAP_while_body_N
__ZAP_endwhile_N:
```

##### Arrays in Loops

The address of `big[i]` with a `word` index (or `big[loww(i)]` with a `long` counter) is a 16-bit sum. In a loop (`for`, `while`,
`repeat`) the compiler computes it once and keeps it in a hidden pointer in zero page
(`_PROC$_FOR_PTR_N`), which moves together with the index:

```zap
byte flags[8192]

proc clear_flags()
    word i
    for i = 0 to 8192       ;       _CLEAR_FLAGS$_FOR_PTR_1 = address of flags
        flags[i] = 0        ; loop: LDY i / LDA #$00 / STA (_CLEAR_FLAGS$_FOR_PTR_1),Y
    end                     ;       INC i / BNE loop
end                         ;       INC i+1 / INC _CLEAR_FLAGS$_FOR_PTR_1+1
                            ;       LDX i+1 / CPX #$20 / BNE loop
```

- The same holds for elements behind a pointer that the loop does not change: `p[i]`, `s.ptr[i]`.
- Elements of 1 byte: the pointer holds the address for the high byte of `i`, the low byte is
  in `Y`. Every array has its own pointer, but only once per 256 passes something has to be
  added to it.
- Elements of 2, 4, 8 … bytes (`word`, `long`, small structs): a hidden byte `_FOR_OFS_N` holds the
  low byte of `i * size` and is the index in `Y`, the pointer holds the rest. All arrays with the
  same element size share the byte, so only one addition per pass is needed for all of them.
  Values are copied and added byte by byte: `wa[i] = wb[i] + wc[i]` needs no temporary.
- Other sizes: the pointer holds the address of `arr[i]` and the size of an element is added in
  every pass. All fields of `arr[i]` share one pointer.
- It works for `arr[i]`, `arr[i + 3]`, `arr[i + x]`, `p[i]`, `(p + i)^`, `row[k][i]`,
  `PEEK(adr + i)` and `POKE(adr + i, v)`, when the loop does not change `x`, `p`, `k` and `adr`.
- The body may change the index: after `i += n` with a constant or a `byte` variable `n` the
  pointer simply moves, after any other assignment it is computed again. No pointer is used when
  the loop contains an `asm` block, or when a call or a store through a pointer could change `i`.
- The compiler uses at most 4 pointers for one loop, and only when they save time and there is
  room in zero page (2 bytes each, shared by loops that do not run at the same time).

A `word` or `long` variable whose high bytes cannot change, for example `for i = 0 to 200`, is used like a
`byte` index: `STA arr,Y`. The same holds for `i * size` when all used elements are in one page.

##### Small Arrays in Loops

For an array with at most 256 bytes and a `byte` index the offset `i * size` waits in a hidden byte
`_PROC$_FOR_OFS_N`, to which the step of `i` is added. With `-O1` it stays in `Y` when at most one other
index is used in the loop, which then gets `X`:

```zap
word values[100]
byte low_bytes[100]

proc split_values()
    byte i
    for i = 0 to 100
        low_bytes[i] = values[i]    ; loop: LDA _VALUES,Y / STA _LOW_BYTES,X
    end                             ;       INY / INY / INX / CPX #$64 / BCC loop
end
```

Without `-O1` a step in memory costs 10 cycles, so the hidden byte is used only for element sizes
that are not a power of two, or when the product would be computed several times in one pass.

Constants in an index are added to the address, also outside of loops, see [Constants](#constants). In a `for` loop with constant bounds the compiler knows the
values of the index: `big[i + 300]` in `for i = 0 to 100` is `LDA big+300,Y` without a pointer, however large the array is.

##### Loops That Only Count

When the code of the body does not need the loop variable (it is unused, or only an index that a
hidden pointer follows), the variable holds the number of the remaining passes and counts down. When a
statement behind the loop reads it, it gets the value that it would have, and there must be no `break`:

```zap
word wa[300]

proc clear_words()
    word i
    for i = 0 to 300        ;       pointer, offset and number of passes
        wa[i] = 0           ; loop: STA (p),Y / INY / STA (p),Y / INY
    end                     ;       BNE same_page / INC p+1
end                         ; same_page: DEX / BNE loop / DEC i+1 / BNE loop
```

This applies to local variables whose address is not used. Do not read such a variable from
outside of the program (a debugger, an interrupt handler) while the loop runs.

##### SWITCH Code Shape

The selector is evaluated once. A `byte` selector stays in A, a `word` selector in A
(low byte) and X (high byte). A `long` selector, or a `word` selector whose case values
all share one high byte, is compared straight from the variable, or from `__MATH0` when it
is an expression. Case values are compared as immediates, grouped by their high bytes:

```asm
        LDA sel / LDX sel+1     ; word selector, cases $0010, $0120, $0121
        CPX #$00
        BNE __ZAP_switch_next_1
        CMP #$10
        BEQ __ZAP_case_1
__ZAP_switch_next_1:
        CPX #$01
        BNE __ZAP_switch_next_2
        CMP #$20
        BEQ __ZAP_case_2
        CMP #$21
        BEQ __ZAP_case_3
__ZAP_switch_next_2:
        JMP __ZAP_case_default  ; or the end of the switch
```

A case body that is too far for a branch is reached by `BNE skip / JMP case / skip:`.

##### String and Array Data Labels

Literal strings and initial values of arrays are stored with the program and copied to the
variables at start (constant arrays are used directly):

```zap
byte msg[] = "Hello"
byte data[] = {1, 2, 3, 4, 5}
```

Generates:

```asm
__STR_DATA_1:    .byte "Hello", $00
__ARRAY_DATA_1:  .byte $01, $02, $03, $04, $05
```

##### Shared Local Variable Slots

When the compiler optimizes locals by sharing memory slots:

```asm
__LVSLOT_1:  .res 2
__LVSLOT_2:  .res 1
```

#### Practical Examples

**Calling a procedure from assembly:**

```zap
proc clear_screen()
    ; Clear screen code
end

proc main()
    asm
        JSR _CLEAR_SCREEN    ; Note: single _ prefix
    end
end
```

**Accessing local variables (note `$` separator):**

```zap
proc compute()
    byte result = 0
    word total = 0
    
    asm
        LDA #42
        STA _COMPUTE$RESULT          ; Local variable: _PROC$VAR
        
        LDA #$00
        STA _COMPUTE$TOTAL
        LDA #$10
        STA _COMPUTE$TOTAL+1
    end
end
```

**Passing through a compiler temp (advanced):**

```zap
byte some_array[300]

proc unsafe_temp_access()
    byte x
    word y = 5

    asm
        ; Store something in compiler temp
        LDA #$FF
        STA __TMP0
        
        ; WARNING: Compiler may overwrite __TMP0 after ASM block!
    end
    
    x = some_array[y + 1]   ; This operation may use __TMP0
end
```

**Referencing array data:**

```zap
byte lookup[] = {10, 20, 30, 40, 50}

proc use_lookup(byte index)
    asm
        LDX _USE_LOOKUP$INDEX   ; Parameter: _PROC$PARAM
        LDA _LOOKUP,X           ; Global array: _NAME
    end
end
```

#### Best Practices

1. **Always use `_` prefix** when referencing your ZAP variables, procedures, and functions
2. **Avoid referencing `__` prefixed symbols** unless you're doing advanced optimization
3. **Never create labels** in ASM blocks that start with `_` or `__` to avoid collisions
4. **Use descriptive local labels** in ASM blocks (e.g., `LOOP`, `SKIP`, `DONE`)
5. **Be aware of temp usage** - compiler may reuse `__TMP0-5` between statements

#### Debugging Assembly Output

To see the exact mangled names, inspect the `.s` output:

```bash
zapc myprogram.zap -o myprogram.s
grep "^_[A-Z]" myprogram.s      # See all source symbols
grep "^__" myprogram.s          # See all compiler-generated symbols
```

### Calling Procedures from Assembly

All procedures and functions are prefixed with `_` in assembly. See [Assembly Label Naming Convention](#assembly-label-naming-convention) for complete details.
The registers for the parameters are described in the Language Reference under [Register Calling Convention](ZAP_LANGUAGE_REFERENCE.md#register-calling-convention-procfunc). The compiler cannot verify hand-written calls, so compare them with the generated assembly when you change the parameters. A procedure may change all registers.

```zap
proc setup()
    ; Setup code
end

proc main()
    asm
        JSR _SETUP   ; Call setup procedure (note the _ prefix)
    end
end
```

### Assembler-only directives

Assembler directives like `.segment` are only allowed inside `asm ... end` blocks (`.incbin` also outside of procedures). Example:

```zap
proc load_font() #KEEP
    asm
        .segment "FONT"
        .res 1024, 0        ; or .incbin "font.dat"
    end
end
```

**Note:** The compiler automatically restores the CODE segment after each `asm ... end` block, so you do not need to manually add `.segment "CODE"` at the end.

For compile-time diagnostics, ZAP provides the following directives (used outside of `asm` blocks):

```zap
.warning "This is a warning"        ; Emits a warning but continues compilation
.info "Informational message"       ; Emits an info message but continues compilation
; .error "This is a compile error"  ; ERROR: Emits an error and stops compilation
```

### Assembly Gotchas

**Segment switching is safe — the compiler restores the CODE segment automatically:**

```zap
proc data_block() #KEEP
    asm
        .segment "DATA"
        .byte 1, 2, 3
        ; No need to restore CODE segment - the compiler does it for you
    end
end
```

**Be careful with labels:**

```zap
proc skip_data()
    asm
        JMP MY_LABEL    ; Unique names only
        .byte 1, 2, 3
    MY_LABEL:
        NOP
    end
end
```

Do not leave a procedure by `RTS` in the middle of a block unless you mean it; the compiler
adds its own `RTS` at the end.

**Don't use END in assembly:**

```zap
proc endless()
    asm
    LOOP:
        INC $D01A
        JMP LOOP
    end                 ; the first line that contains only END closes the block
end
```

**65C02 instructions:** the compiler writes `.SETCPU` for the target processor. With `-6502`
ca65 rejects instructions like `STZ` or `BRA` also in `asm` blocks. Use
`.ifdef 6502` ... `.else` ... `.endif` for code that depends on the processor.

**Registers at the start of a block:** a block can find in A, X and Y what the code in front of it left
there, with `-O1` as without it. Which value that is depends on the generated code and is not promised:
load what the block needs.

```zap
byte x
proc main()
    x = 5
    asm
        lda _X          ; not: count on A = 5 from the statement above
        sta $D01A
    end
end
```

**With `-O1`** the compiler never changes a block, but it reads it. When it knows all instructions of a
block (no macros or data, only labels of its own like `@loop`, no `RTS` / `RTI` / `JMP` out of it), it sees
which registers and variables the block reads and changes: a register that the block does not touch keeps its
value across it, for example a loop counter in Y. Otherwise the block counts as "reads and changes everything".

---

## Hardware Access

### Atari 8-Bit Registers

The Atari has memory-mapped hardware registers:

```zap
; GTIA (Graphics) Registers
port byte GTIA_M0PL @$D00C #RD     ; Missile 0 / Player collision (read-only)
port byte GTIA_P0PL @$D00D #RD     ; Player 0 collision (read-only)
port byte GTIA_HPOS0 @$D000 #WR    ; Player 0 horizontal position (write-only)

; ANTIC (Display) Registers
port word ANTIC_DLIST @$D402 #WR    ; Display list pointer (write-only)
port byte ANTIC_HSCROL @$D404 #WR  ; Horizontal scroll (write-only)

; POKEY (Sound/I/O) Registers
port byte POKEY_AUDF1 @$D200 #WR   ; Audio frequency 1 (write-only)
port byte POKEY_AUDC1 @$D201 #WR   ; Audio control 1 (write-only)
```

The `port` prefix marks a variable as a hardware port. The compiler uses this to:

- Skip optimization of port accesses (each read/write must happen as written; ports are volatile)
- `#RD` restricts the port to read-only (compile error if you try to write)
- `#WR` restricts the port to write-only (compile error if you try to read)
- `port` alone (without `#RD`/`#WR`) allows both read and write

### Reading Registers

```zap
port byte GTIA_M0PL @$D00C #RD

proc check_collision()
    byte collision = GTIA_M0PL
    if collision != 0
        ; Collision detected!
    end
end
```

### Writing to Registers

```zap
port byte GTIA_HPOS0 @$D000 #WR
port word ANTIC_DLIST @$D402 #WR

proc move_player(byte x)
    GTIA_HPOS0 = x      ; Set player X position
end

proc set_display_list(word address)
    ANTIC_DLIST = address
end
```

### Sound Output

```zap
port byte POKEY_AUDF1 @$D200 #WR
port byte POKEY_AUDC1 @$D201 #WR
volatile byte RTCLOK @20    ; frame counter of the OS

proc play_note(byte frequency, byte frames)
    byte start = RTCLOK

    POKEY_AUDF1 = frequency
    POKEY_AUDC1 = $A8       ; pure tone, volume 8
    while RTCLOK - start < frames
    end
    POKEY_AUDC1 = 0         ; Stop audio
end
```

### Interrupt-like Patterns

Monitor register changes:

```zap
port byte PORTA @$D300 #RD      ; joysticks
byte last_joystick = 0

proc poll_joystick()
    byte joystick = PORTA       ; Read joystick

    if joystick != last_joystick
        ; Joystick changed
        handle_input(joystick)
    end

    last_joystick = joystick
end
```

### Interrupt Handlers

The simplest way is a procedure with [`#interrupt`](ZAP_LANGUAGE_REFERENCE.md#interrupt-handlers-interrupt).
The compiler saves the registers, restores them and ends the procedure with `RTI`:

```zap
volatile word seconds
byte frames = 0

proc on_frame() #interrupt      ; calls, loops and long arithmetic are possible as well
    frames += 1
    if frames == 50
        frames = 0
        seconds += 1
    end
end
```

Only the registers that are changed are saved. The procedure above saves `A` and nothing else.

### Procedures Called by an Interrupt Handler

A handler is a procedure with `#interrupt`, or a routine that ends with `RTI` or with a `JMP` to the
operating system and that nobody calls. The handler and everything that it calls have their own
memory: local variables and parameters never share a place with those of the main program or of
another handler, and the generated code uses its own temporaries (`__IRQ1_TMP0`, `__IRQ1_MATH0`, …)
and its own copies of the runtime routines (`__IRQ1_MUL32`). Only what is needed is created, in
programs without handlers nothing.

A handler written in assembler has to save the registers itself:

```zap
volatile word seconds
byte frames = 0

proc count_time()
    frames += 1
    if frames == 50
        frames = 0
        seconds += 1
    end
end

proc vbi() #interrupt #asm
    pha
    txa
    pha
    tya
    pha
    cld                         ; only for the 6502: the program can be in decimal mode
    jsr _COUNT_TIME
    pla
    tay
    pla
    tax
    pla
    rti
end
```

- A procedure that is called by a handler **and** by the main program exists only once, so an
  interrupt during its call overwrites its variables. The compiler gives a warning. Mark it
  [`#copy`](ZAP_LANGUAGE_REFERENCE.md#routines-called-by-interrupt-handlers-copy): the handler then gets its own
  copy. Or disable the interrupts around the call in the main program (`SEI` / `CLI`).
- A handler that ends with `RTS`, because the operating system calls it, needs `#interrupt #asm`. Without
  `#interrupt` the compiler cannot know that it runs in an interrupt, and the procedures that it
  calls would use the memory of the main program.
- A handler cannot interrupt **itself**: its variables have fixed addresses, as those of every
  procedure. During an IRQ handler the processor accepts no other IRQ (unless the handler executes
  `CLI`), but an NMI always. An NMI handler therefore must need less time than there is between two
  NMIs. Long arithmetic is slow: four multiplications of `long` values take about 7000 cycles, a
  fifth of a frame on the Atari (PAL).

### Variables Shared with an Interrupt Handler

The optimiser treats every ordinary variable, global or local, as if only the program
itself accessed it. Every variable that an interrupt handler (written in ZAP or in an
`asm` block, or installed in the OS) reads or changes must be declared `volatile`. Otherwise
the program may reuse a stale value or skip a store the handler is waiting for.

```zap
volatile byte frame         ; the VBI handler increments it
volatile byte key_ready     ; set by the keyboard IRQ, cleared by the program
volatile byte key_code      ; written by the handler before key_ready is set

proc wait_frames(byte n)
    byte start = frame
    while frame - start < n     ; frame is read in every pass
    end
end

func byte get_key()
    while key_ready == 0
    end
    key_ready = 0               ; the store is always performed
    return key_code
end
```

Fixed-address variables (`byte TIMER @20`) and `port` variables are volatile
automatically.

#### Values Longer Than One Byte

The 6502 reads and writes one byte at a time, and an interrupt can come between two bytes.
`volatile` does **not** prevent it. Everything longer than a byte is affected: `word`, `long`,
pointers, structs, arrays, and also several variables that belong together. When the handler
changes `seconds` from `$00FF` to `$0100`, the program can read `$0000` or `$01FF`. A value written by the
program can be seen by the handler half finished in the same way.

```zap
volatile word seconds               ; counted by an interrupt handler

; read again until no interrupt has come in between; works with every kind of interrupt
func word get_seconds()
    word first, second
    repeat
        first = seconds
        second = seconds
    until first == second
    return second
end

; interrupts are disabled for a moment; necessary for writing
proc set_seconds(word value)
    asm
        sei
    end
    seconds = value
    asm
        cli
    end
end
```

- `SEI` stops only maskable interrupts (IRQ). An NMI must be disabled in the hardware that
  generates it; on the Atari the vertical blank and the display list interrupt are NMIs, controlled
  by `NMIEN` (`$D40E`).
- Reading twice works when the handler changes the value less often than the program reads it.
- A single byte is read and written at once, but a change of it is not: in `x = x * 2` or `x = x + y` the
  interrupt can come between the reading and the writing, and the change made by the handler
  is lost. Let only one side change a variable, or disable the interrupts around the change.

A handler written in assembler must save every register it changes (`A`, `X` and `Y`), including those
changed by the procedures it calls (with `#interrupt` and without `#asm` the compiler does it). With `-O1` the program keeps values in registers during whole loops,
so a register changed by a handler destroys a counter or a constant that is needed much later:

```zap
volatile byte ticks

proc IRQ_HANDLER() #interrupt #asm
    pha
    txa
    pha
    tya
    pha
    inc _TICKS
    pla
    tay
    pla
    tax
    pla
    rti
end
```

### Game Loop with Hardware

```zap
proc game_loop()
    while game_running
        ; Update physics
        update_game()
        
        ; Check collisions
        check_collisions()
        
        ; Poll input
        poll_joystick()
        
        ; Render
        draw_frame()
    end
end
```

---

## Optimization Techniques

### Compiler Optimizations

```bash
# 6502 code, optimized
zapc -6502 -O1 program.zap -o program.s

# without -O1: straightforward code, useful for reading and debugging
zapc -6502 program.zap -o program.s
```

Constant expressions, dead code, unused names and values, and shared memory of locals are handled always.
`-O1` adds an optimizer that follows the values of registers, flags and variables through the
whole program: it removes repeated loads, stores that nobody reads and superfluous compares,
uses registers for parameters and shortens branches. The contents of `asm` blocks are never
changed, but the code behind them is: after a block that ends with `sta _F$X`, the value of `x` is still in `A`
and need not be loaded again.

#### Constants

What needs only constants is computed by the compiler (with and without `-O1`), wherever they stand; the value is the one that the program would compute:

```zap
byte a[100]
byte big[1000]
volatile byte v = 7
byte b = 8
word w, adr = $9C40

proc constants()
    b = a[v - 4]                ; LDY v / LDA a-4,Y
    b = a[(b - 1) * 10 + 3]     ; b * 10 → Y, LDA a-7,Y
    b = big[(b & 15) + 700]     ; b & 15 → Y, LDA big+700,Y: Y can hold the index
    w = w + 100 + b + 200       ; w + b + 300
    w = w / 10 / 5              ; w / 50, one division
    w = w + b * -3              ; w - b * 3
    if b / 10 < 3               ; b < 30, no division
        poke(adr + b + 40, 1)   ; the 40 is in Y or in the address
    end
    if b + 3 == 10              ; b == 7
        b = 0
    end
    if (w & $FF) == 7           ; only the low byte is loaded and compared
        b = 1
    end
    b = w >> 8                  ; LDA w+1, as high(w)
    b = (w >> 4) & 15           ; LDA w and four times LSR: the high byte does not matter
    w = w << 8 | b              ; the bytes b and w: nothing is shifted
    if w & $8000                ; LDA w+1 / AND #$80
        w = w & $FF00           ; only the low byte is written
    end
    if w < $300                 ; LDA w+1 / CMP #$03: the low byte does not matter
        b = 2
    end
    if (w & $FF) < 300          ; always true: a byte does not reach 300, no comparison
        b = 3
    end
end
```

The width of an expression does not change by that: `b + 200 + 100` with a `byte` target or in a comparison of bytes has 8 bits, `b + 300` has 16.

In loops the optimizer

- loads a register in front of the loop when the loop does not change it (a constant that is
  stored in every pass, `LDY #$00` for a pointer, a variable that the loop does not write);
- keeps the loop variable (the low byte of a `word` one) in `X` or `Y` when it is used as an
  index, or when the loop only counts and does not need the register for anything else;
- uses hidden pointers for arrays, see [Arrays in Loops](#arrays-in-loops), and counts down when
  the body does not need the variable (both also without `-O1`).

```zap
byte a[40]

proc fill()
    byte i
    for i = 0 to 40     ;       LDY #$00
        a[i] = 7        ;       LDA #$07
    end                 ; loop: STA _A,Y
end                     ;       INY / CPY #$28 / BCC loop
```

This works across calls as well: for every routine, including those written in assembler, the
compiler finds out which registers it changes. A register that a routine saves and restores
(`PHA` ... `PLA`, `TXA` / `PHA` ... `PLA` / `TAX`, `PHX` ... `PLX`) counts as unchanged.

A pointer or `POKE` can change a variable only when the program uses the address of the
variable (`@x`, or its name in an `asm` block). Do not rely on the order of variables in memory:
writing behind the end of an array to reach the next variable is not recognised.

### Constant Folding

The compiler evaluates constants at compile-time:

```zap
const byte SIZE = 100
byte data[SIZE + 50]    ; Array size = 150

proc init()
    byte x = 2 + 3 * 4  ; LDA #$0E / STA x
end
```

### Dead Code Elimination

Unreachable code is removed:

```zap
const byte DEBUG = 0

proc dce_example()
    if DEBUG            ; Condition always false
        POKE(710, 15)   ; Removed
    end
    return
    POKE(710, 0)        ; Never reaches here - removed
end
```

Values that nobody reads are not computed, also those of global variables, see [Dead Code Elimination](ZAP_LANGUAGE_REFERENCE.md#dead-code-elimination) in the reference: put `#KEEP`
behind the variable with the result of a computation that you want to measure or to see in an emulator. A call of a routine that only computes goes, too, when nobody uses its result, and
so do arguments for parameters that nobody reads. The compiler gives a warning for a local variable whose values nobody uses (some examples of this chapter store a value
only to show it, and give it, too).

### Loop Unrolling for Small Loops

Manual optimization (the compiler does not unroll loops):

```zap
proc with_loop()
    byte i
    for i = 0 to 5      ; 5 passes
        process(i)
    end
end

proc unrolled()         ; faster, more code
    process(0)
    process(1)
    process(2)
    process(3)
    process(4)
end
```

### Lookup Tables vs Calculation

```zap
; Slow: calculated each time
func byte scale(byte x)
    return (x * 100) / 11
end

; Fast: lookup table (pre-computed)
const byte scale_table[] = {0, 9, 18, 27, 36, 45, 54, 63, 72, 81, 90}

func byte scale_fast(byte x)
    return scale_table[x]
end
```

### Keep Loops Simple

The optimizer keeps values in registers by itself. It helps when the loop variable is local, the
body does not change the base of the arrays and contains neither calls of procedures that need
all registers nor `asm` blocks. Arrays with at most 256 bytes and a `byte` index are the fastest, and elements of any array whose index the
compiler knows to be small (`big[i & 15]`, constant bounds of a `for` loop);
a `word` index into an array of bytes costs about the same:

```zap
byte data[200]

func word sum_data()
    word sum = 0
    byte i

    for i = 0 to 200
        sum = sum + data[i]
    end
    return sum
end
```

### Struct Array Index Multiply Optimization

When indexing into an array of structs, the compiler must scale the index by the element
size.  ZAP! uses the most efficient code sequence available for the element size known at
compile time.

**Power-of-2 element sizes (4, 8, 16, 32 bytes)** — pure shifts:

```zap
struct Sprite          ; 16 bytes
    word x
    word y
    byte tile
    byte flags
    byte f0[10]
end

Sprite sprites[32] @$5000

proc update(byte i)
    sprites[i].tile = 5    ; index*16 via 4 shifts
end
```

Generated code for `i * 16`:

```asm
    LDX #$00
    STX __TMP4     ; high byte of the offset
    ASL A          ; ─┐
    ROL __TMP4     ;  ├ × 4  (log2 16 = 4 shifts)
    ASL A          ;  │
    ROL __TMP4     ;  │
    ASL A          ;  │
    ROL __TMP4     ;  │
    ASL A          ;  │
    ROL __TMP4     ; ─┘
    LDX __TMP4     ; X = high byte, A = low byte of offset
```

**Non-power-of-2 element sizes (3, 5, 6, 10, 12 bytes)** — shift-add decomposition:

For struct sizes whose binary representation has ≤ 3 set bits, the compiler decomposes the
multiply into shifts and adds.  For example, size 12 = 8 + 4:

```zap
struct Entry           ; 12 bytes
    byte key[8]
    word value
    word next
end
```

`index * 12` = (`index` × 2 + `index`) × 4: one shift, one addition, two shifts.

**Compile-time constant indexes** — when the array index is a compile-time constant
expression (e.g., `SCREEN_Y_SIZE - 1` where `SCREEN_Y_SIZE` is a `const`), the compiler
evaluates the entire byte offset at compile time and addresses the element directly.
This works for simple arrays, struct arrays, and multi-dimensional arrays:

```zap
const byte ROWS = 24
word vlstart[ROWS] @50000

proc update()
    word ptr = vlstart[ROWS - 1]   ; offset = (ROWS-1)*2 = 46 = $2E — compile-time
    ; Emits:  LDA _VLSTART+46 / LDX _VLSTART+47  — no runtime multiply needed
end
```

For struct arrays that fit in 256 bytes the index multiply above is done in 8 bits and the
result goes straight to `Y` (see *How Arrays Are Accessed*).

### Multiply by Small Constant (Shift-Add)

The compiler uses shift-add decomposition for multiplying a `byte` variable by a small
non-power-of-2 constant with at most 3 set bits. This replaces the general `JSR __MUL8`
routine call with inline shifts and adds, which is several times faster:

| Expression | Decomposition |
| ---------- | ------------- |
| `a * 3`    | 2 + 1         |
| `a * 5`    | 4 + 1         |
| `a * 6`    | (2 + 1) × 2   |
| `a * 10`   | (4 + 1) × 2   |
| `a * 12`   | (2 + 1) × 4   |

Power-of-2 constants (`*2`, `*4`, `*8`, …) use pure shifts (even fewer instructions).
For a `word` operand the limit is 2 set bits. Other constants fall back to the general routine.

### Byte vs Word

```zap
; Use byte when possible (faster, smaller)
byte small_value = 100

; Use word only if necessary
word large_value = 40000
```

### Minimize Pointer Dereference

With `-O1` a value that was just read through a pointer is reused as long as nothing can
change it. A call, an `asm` block or a store through a pointer ends this; a local variable
keeps the value:

```zap
proc draw_twice(byte ^ptr)
    byte value = ptr^       ; read once

    draw(value)
    draw(value)             ; draw(ptr^) would read the memory again
end
```

### Profile Your Code

Check generated assembly for hotspots:

```bash
zapc -6502 -O1 program.zap -o program.s
# Review program.s for performance-critical sections
```

---

## Module System Deep Dive

### Module Structure

**library.zap** - Reusable module:

```zap
.module "math"

func byte abs_diff(byte a, byte b)
    if a < b
        return b - a
    end
    return a - b
end
```

**program.zap** - Main program:

```zap
.include "library.zap"

proc main()
    byte result = abs_diff(5, 12)
end
```

### Multi-Level Includes

```text
main.zap
├── lib_graphics.zap
│   └── lib_colors.zap
├── lib_math.zap
└── lib_physics.zap
    └── lib_math.zap (already loaded)
```

### Symbol Visibility

Included modules' symbols become available:

```zap
; vector.zap
.module "vector"

func word cross_product(byte ax, byte ay, byte bx, byte by)
    return (ax * by) - (ay * bx)
end
```

```zap
; main.zap
.include "vector.zap"

proc main()
    word result = cross_product(1, 2, 3, 4)
end
```

`#NOEXPORT` hides a procedure or a type of a module, see
[Declaration Modifiers](ZAP_LANGUAGE_REFERENCE.md#declaration-modifiers-keep-noexport-export-rd-wr-asm-interrupt-copy-).

### Include Organization

Best practices:

```text
project/
├── main.zap
├── lib/
│   ├── graphics.zap
│   ├── sound.zap
│   ├── physics.zap
│   └── util.zap
└── game/
    ├── player.zap
    ├── enemies.zap
    └── items.zap
```

### Files That Include Each Other

Every file is loaded only once, so files may include each other. Types are not visible across
such a cycle, however:

```text
a.zap:  .include "b.zap"    struct A ... end
b.zap:  .include "a.zap"    A value          ; ERROR: Unknown type 'A'
```

Put the types that both files need into a third file that both include.

### Standard Library Modules

ZAP! ships with a ready-to-use standard library in `lib/`. Include the modules you need:

```zap
.include "string.zap"    ; memcpy, memset, strlen, strncmp, …
.include "stdio.zap"     ; puts, putchar, getchar, fopen, fwrite, …
```

(compiled with `-I lib`)

The `stdio` module uses conditional compilation to select the right platform backend:

```text
-D ATARI  →  lib/atari/atari_stdio.zap  (screen + CIO file I/O)
-D SBC    →  lib/sbc/sbc_stdio.zap      (not yet implemented)
```

Standard library dependency tree:

```text
errno  ←  types  ←  string
                        ↑
errno  ←  types  ←  stdio  ←  [ATARI]  atari_stdio
```

For hardware register access, include the chip definition files directly:

```zap
.include "atari/atari_gtia.zap"    ; GTIA: sprites, color, collision ($D000)
.include "atari/atari_pokey.zap"   ; POKEY: sound, keyboard, paddles ($D200)
.include "atari/PIA.zap"           ; PIA: parallel I/O, joystick dirs ($D300)
```

These files have no `.module` declaration — they are plain include files with no module name.

See [STDLIB.md](STDLIB.md) for the complete API reference.

---

## Performance Profiling

### Analyzing Generated Assembly

```bash
zapc -O1 program.zap -o program.s
```

Look for:

- Excessive address calculations
- Repeated dereferences
- Inefficient loop bodies

### Code Size Analysis

```asm
; program.s - Check for:
; - Size of procedures
; - Repetitive patterns
; - Unused code (optimized away)
```

### Timing Critical Sections

Count the instructions in the generated code, or measure: read the clock of the system in front of the code and behind it. The clock of the
Atari counts the frames of the picture (50 per second with PAL, 60 with NTSC), so repeat short code many times:

```zap
volatile byte clock @20         ; the lowest byte of RTCLOK
byte data[200]
byte frames #KEEP

proc measure()
    byte i, pass, start
    byte sum = 0 #KEEP          ; without #KEEP the sum would not be computed: nobody reads it

    start = clock
    for pass = 0 to 100
        for i = 0 to 200
            sum = sum + data[i]
        end
    end
    frames = clock - start
end
```

**The result of the measured code has to be used, or its variable needs `#KEEP`.** Otherwise the compiler leaves the computation out, and what you
measure is an empty loop. The warning "The value of 'SUM' is never used" says so. `#KEEP` belongs to every name of a declaration: with
`byte i, sum #KEEP` the loop variable is stored in every pass, too, so give the result a declaration of its own.

### Memory Usage

The generated file contains the usage of the zero-page, for example:

```asm
; ZP usage: 35 of 126 bytes ($82-$A4), 91 free
```

The map file of the linker (`ld65 -m program.map`) shows the sizes of all segments.

---

## Advanced Patterns

### State Machine

```zap
const byte STATE_INIT = 0
const byte STATE_PLAY = 1
const byte STATE_PAUSE = 2
const byte STATE_OVER = 3

byte game_state = STATE_INIT

proc update_state()
    switch game_state
        case STATE_INIT
            initialize_game()
            game_state = STATE_PLAY
            break

        case STATE_PLAY
            update_game()
            check_pause()
            check_game_over()
            break

        case STATE_PAUSE
            check_unpause()
            break

        case STATE_OVER
            show_game_over()
            break
    end
end
```

### Event Handling

```zap
; Event flags
byte event_collision = 0
byte event_powerup = 0
byte event_death = 0

proc handle_events()
    if event_collision
        on_collision()
        event_collision = 0
    end
    
    if event_powerup
        on_powerup()
        event_powerup = 0
    end
    
    if event_death
        on_death()
        event_death = 0
    end
end
```

### Object Pooling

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

proc update_sprites()
    byte i
    for i = 0 to sprite_count
        if sprite_active[i]
            sprite_y[i] = sprite_y[i] + 1
            
            if sprite_y[i] > 191
                sprite_active[i] = 0
            end
        end
    end
end
```

### Message Passing

```zap
const byte MAX_MESSAGES = 5
byte message_queue[MAX_MESSAGES]
byte message_count = 0

proc send_message(byte msg)
    if message_count < MAX_MESSAGES
        message_queue[message_count] = msg
        message_count = message_count + 1
    end
end

proc process_messages()
    byte i
    for i = 0 to message_count
        process_message(message_queue[i])
    end
    message_count = 0
end
```

### Frame Timing

```zap
byte frame_counter = 0

proc game_update()
    frame_counter = frame_counter + 1
    
    ; Every 30 frames
    if frame_counter == 30
        redraw_status()
        frame_counter = 0
    end
    
    ; Do fast updates every frame
    move_objects()
end
```

---

## Debugging Assembly Output

### Reading Generated Assembly

Every statement is preceded by a comment with its source line:

```asm
; program.zap 4: proc main()
; -- Procedure MAIN --
_MAIN:
    ; Actual assembly instructions
    JSR _FUNCTION    ; Call function (note _ prefix for source symbols)
    RTS              ; Return
```

### Following Execution

```asm
LDA #10         ; Load 10 into accumulator
STA _VAR        ; Store into variable (note _ prefix)
; At this point, _VAR = 10
```

### Analyzing Procedure Calls

```asm
JSR _SETUP       ; Jump to subroutine (saves return address)
                 ; ... _SETUP executes ...
                 ; RTS (return to here)

JMP _LOOP        ; Jump (no return)
```

### Checking Variable Addresses

```asm
.segment "ZEROPAGE"
_MY_VAR:  .res 1        ; _MY_VAR at some ZP address
_MY_PTR:  .res 2        ; _MY_PTR at ZP address
```

A variable that is not there was left out, because nothing in the program reads it: see [Variables in a Debugger](#variables-in-a-debugger).

---

## Compiler Internals

### Compilation Pipeline

1. **Tokenization** - Convert source to tokens
2. **Parsing** - Build AST
3. **Semantic Analysis** - Type checking, symbol resolution
4. **Optimization** - Constant folding, DCE, etc.
5. **Code Generation** - Emit assembly
6. **Assembly Optimization** - Peephole, jump threading

### How Variables Are Named

```text
Global byte x          → _X
Local byte x in TEST   → _TEST$X
Pointer ptr            → _PTR (2 bytes)
Procedure P1           → _P1 (label)
Parameter A in P1      → _P1$A
```

### Math Runtime Registers (6502)

The compiler uses a dedicated zero-page math area when lowering `*`, `/`, and `%`:

```asm
.segment "ZEROPAGE"
__MATH_STACK: .res 4    ; as many bytes as the program needs, at most 8 slots of 4 bytes
__MATH0:      .res 4    ; 32-bit accumulator (result)
__MATH1:      .res 4    ; second operand
```

- `MATH0` holds the final result (low word in `MATH0`/`MATH0+1`). 8- and 16-bit addition, subtraction, bit operations and shifts are computed inline in `A` and `X`.
- `MATH1` holds the second operand for math routines.
- `MATH_STACK` is used to spill intermediate operands in complex expressions.
- Runtime math routines use `TMP0..TMP4` as scratch and will reserve them when emitted.

### Function Return Type Validation

The semantic analysis (`sema_routine.py`) validates every `return` statement against the function's declared return type. The rules are:

| Declared type | Return expression | Result |
| --- | --- | --- |
| Scalar (BYTE/WORD/LONG) | Any scalar or pointer | Allowed (widening/narrowing) |
| Pointer (e.g. `byte ^`) | Scalar WORD or pointer | Allowed (pointers are WORD-compatible) |
| Struct `S` | Same struct `S` | Allowed |
| Struct `S` | Different struct `T` | **Error** |
| Struct `S` | Scalar | **Error** |
| Scalar | Struct | **Error** |
| Any `func` | Missing expression | **Error** |

Pointers are treated as WORD for type-compatibility purposes, so `func word f()` can `return ptr` and `func byte ^g()` can `return some_word`. Struct returns require exact name match (no structural equivalence).

### How Arrays Are Accessed

**Small arrays (whole storage ≤ 256 bytes) with a `byte` (or constant) index** use
indexed absolute addressing — no pointer arithmetic, no temporaries:

```zap
byte arr[5]
word warr[10]
byte m[3][4]
byte i = 2
byte v = arr[i]       ; LDY _I / LDA _ARR,Y
word w = warr[i]      ; LDA _I / ASL A / TAY / LDA _WARR,Y / LDX _WARR+1,Y

proc main()
    arr[i] = v        ; LDY _I / LDA _V / STA _ARR,Y
    v = m[2][i]       ; LDY _I / LDA _M+8,Y        (constant indices fold into the address)
    v = arr[3]        ; LDA _ARR+3                 (all indices constant: absolute address)
end
```

This applies to 1-D and multi-dimensional arrays of `byte`, `word`, `long` and pointers,
to `const` arrays, and to scalar fields of struct arrays (`sprites[i].x` → `LDA _SPRITES,Y`
with `Y = i * sizeof(Sprite)`).  `low()`/`high()` of such an element read only the one byte.
Stores into zero-page arrays use `X` (`STA zp,X`).  While the index register provably still
holds the same `index * element size` (no label merge, call, write to the index variable
or to the register in between), it is not recomputed — e.g. all field accesses of
`sprites[i]` inside one loop body share a single `TAY`.

Because the offset is computed in 8 bits, an **out-of-bounds index** mostly wraps within the
first 256 bytes of the array instead of reaching memory behind it (out-of-bounds access is
undefined behaviour either way). The constant part of the index is a part of the address, so
`arr[i + 2]` can also reach a few bytes behind.

A larger array is accessed in the same way when the index and the constants in it show that the offset without the constants is below 256:
`big[(b & 15) + 700]`, `big[b + 300]`, `wa[w & 63]`.

In loops the product `i * element size` is not computed in every pass, see
[Small Arrays in Loops](#small-arrays-in-loops).

**Other accesses** — other elements of arrays larger than 256 bytes, `word` indices, subscripts of pointer
variables (`p[i]`) and `PORT` arrays — compute the element address into `TMP0` and use
`(TMP0),Y`:

```asm
LDA _I              ; index (× element size)
LDX #$00
CLC
ADC #<_BIG          ; + base address
STA TMP0
TXA
ADC #>_BIG
STA TMP0+1
LDY #$00
LDA (TMP0),Y        ; indirect indexed load
```

`for` loops over such large byte arrays (`for i = 0 to N`, step 1) may use a running
pointer instead of recomputing the address each iteration.

### How Conditions Are Compiled

Conditions of `if`, `while` and `repeat … until` are compiled as **jump code**: relations,
`&&`, `||` and `!` branch directly to the target block; no `0`/`1` value is computed.

```zap
if w > 250 && i != 3        ; word w, byte i
    result = result + 1
end
```

```asm
    LDX _W+1
    BNE next            ; high byte ≠ 0 → w > 250
    LDA _W
    CMP #$FA
    BEQ skip
    BCC skip
next:
    LDA _I
    CMP #$03
    BEQ skip
    INC _RESULT
skip:
```

- `&&` and `||` always short-circuit (the right operand is evaluated only when needed).
- `!` is folded into the test: `!(a < b)` becomes `a >= b`, `!(a && b)` becomes
  `!a || !b`, `!x` tests `x` for zero.
- A boolean used as a value (`flag = a < b && c != 0`) is evaluated the same way and
  `1`/`0` is loaded only at the end.

### Binary Number Literals

```zap
byte b1 = %10101010     ; Binary
byte b2 = 0b1010        ; 0b prefix
byte h1 = $FF           ; Hex (dollar sign)
byte h2 = 0xFF          ; 0x prefix (decimal also works)
byte d1 = 255           ; Decimal
```

### Const Storage and Immutability

The `const` modifier affects how data is stored and whether it can be modified:

#### Const Scalars — Assembler Equates

Const scalar variables occupy **no memory at all**. They are emitted as assembler symbol equates:

```zap
const byte MAX = 100
const word SCREEN = $4000
```

Produces:

```asm
_MAX = $64
_SCREEN = $4000
```

Every use of `MAX` in code is substituted with the literal value at compile time (`constants.py`). There is nothing to modify — no RAM, no ROM address.

#### Const Arrays and Structs — CODE Segment

Const arrays and const structs are stored as read-only data in the **CODE segment**:

```zap
const byte table[] = {10, 20, 30, 40, 50}
const Point origin = {0, 0}
```

Produces:

```asm
; In CODE segment (alongside executable code)
__ARRAY_DATA_1:
    .byte $0A, $14, $1E, $28, $32
__ARRAY_DATA_2:
    .byte $00, $00
```

Unlike non-const arrays (which are copied from ROM to BSS at startup and then read/written in RAM), const arrays are **accessed directly from their CODE segment location**. No RAM copy exists.

#### Compile-Time Write Protection

The compiler rejects all direct modifications to const data:

```zap
const byte MAX = 10
const byte table[] = {1, 2, 3}
const Point origin = {0, 0}

proc main()
    MAX = 20            ; ERROR: Cannot assign to const variable 'MAX'
    table[0] = 99       ; ERROR: Cannot assign to element of const array 'TABLE'
    origin.x = 5        ; ERROR: Cannot assign to field of const struct 'ORIGIN'
end
```

The compiler also detects writes through pointers when the address-of target is visibly const:

```zap
const byte table[] = {1, 2, 3}

proc main()
    (@table + 1)^ = 99  ; ERROR: Cannot write through pointer to const 'TABLE'
end
```

#### Runtime Implications: RAM vs ROM

On the 65(c)02 8-bit, a loaded program resides in **RAM**. This means the CODE segment is technically writable at the hardware level. If a pointer to a const array is stored in a word variable (bypassing the compile-time check), writing through it will silently modify the data in RAM:

```zap
const byte table[] = {1, 2, 3}

proc main()
    word addr = @table  ; Store address in plain word (no const tracking)
    byte ^ptr = addr    ; Compiler loses track of const origin
    ptr^ = 99           ; accepted, modifies table[0] in RAM
end
```

This works because the program runs from RAM. However, if the program is placed in **ROM** (e.g., an Atari cartridge image), writing to const data will have no effect or cause undefined behavior, since ROM is not writable by the CPU.

**Best practice:** Treat `const` as a logical contract. The compiler enforces it for all direct and most indirect accesses. Do not rely on the ability to bypass it through pointer laundering — future compiler versions may enforce it more strictly.

---

## Best Practices

1. **Profile before optimizing** - Measure first
2. **Use appropriate types** - byte when possible
3. **Precompute when possible** - Lookup tables
4. **Organize with modules** - Keep code maintainable
5. **Document hardware access** - Comments for registers
6. **Test incrementally** - Small, verifiable changes
7. **Check generated assembly** - Understand output
8. **Use fixed addresses carefully** - Avoid collisions
9. **Monitor zero-page usage** - Most precious resource
10. **Leverage compiler optimizations** - Use -O1

---

## Troubleshooting Advanced Issues

### Zero-page exhausted

Pointers and variables marked `#ZP` must fit into zero-page; other variables move to BSS by
themselves. Keep addresses that are not used at the same time in `word` variables outside of
zero-page and load them into one pointer:

```zap
byte ^ptr                 ; 2 bytes of zero-page
word address1 #BSS
word address2 #BSS
```

### "Unknown type" for a type from an included file

The type is marked `#NOEXPORT` in its module, or the two files include each other (see [above](#files-that-include-each-other)).

### Performance unexpectedly poor

```bash
zapc -6502 -O1 program.zap -o program.s
# Review program.s for:
# - Repeated dereferences
# - Inefficient loops
# - Unnecessary multiplications
```

---

## Memory Allocation Details

### Overview

This chapter explains where variables are stored, how local variables share memory, and which variables are placed in Zero Page.

### Memory Segments

#### ZEROPAGE Segment

The free part of the zero page is given by the linker configuration (`-cfg`) or by `-ZPSTART`; without them the compiler uses all 256 bytes.

**System variables**, only those that the program needs:

- `__TMP0`-`__TMP5`: temporaries, 2 bytes each
- `__MATH0`, `__MATH1`: 4 bytes each
- `__MATH_STACK`: intermediate results, as many bytes as the deepest expression needs (mostly 4, at most 32)

**User variables**:

- Pointers: ALL pointers without a fixed address must be in zero page
- Arrays of pointers, if they fit
- Variables marked `#ZP`
- `byte`, `word` and `long` variables, as many as fit

#### BSS Segment (RAM)

- Scalars that don't fit in zero page
- Struct variables
- Array variables (except pointer arrays that fit in zero page)
- Variables marked `#BSS`

BSS is not cleared at program start.

#### CODE Segment

Besides the code it contains the data of constant arrays and structs, string literals and the initial values of arrays.

### Variable Types and Storage

#### Fixed-Address Variables

Variables declared with `@address` syntax take no memory of the program:

```zap
word port_a @$FF00
```

They are emitted as symbols:

```asm
_PORT_A                 = $FF00
```

They are always volatile: every access in the source is performed.

#### Pointers and Pointer Arrays

The 6502 indirect addressing `(addr),Y` requires the address to be in zero page:

```zap
proc print(byte ^str)
    ; str is in zero page: LDA (_PRINT$STR),Y
end
```

#### Scalar Variables

Local variables that are never needed at the same time can share storage:

```zap
proc calculate()
    byte x = 10
    byte y
    word total

    total = x * 2       ; last use of x
    y = 20              ; y can use the memory of x
    total = total + y
end
```

#### Arrays and Structs

```zap
struct Point
    byte x
    byte y
end

proc process()
    byte buffer[256]    ; BSS
    Point p             ; BSS
    Point ^ptr_p = @p   ; the pointer is in zero page, p in BSS
end
```

`#ZP` places a small array or struct into zero page.

### Slot Sharing Strategy

#### What is Slot Sharing?

Slot sharing (or variable aliasing) is when several local variables use the same storage location because they are never live at the same time. This concerns

- variables of one procedure whose ranges of use don't overlap,
- variables of different procedures that never run at the same time (neither calls the other, directly or indirectly).

Names that occur in an `asm` block, `static` and `volatile` variables and variables whose address is taken (`@`) are treated carefully: they are not shared with anything that could be live at the same time, or not shared at all.

#### Shared Slot Naming

In assembly output the locals are aliases of a slot:

```asm
__LVSLOT_1:     .res 2
__LVSLOT_2:     .res 1

_MAIN$X                 = __LVSLOT_1
_MAIN$Y                 = __LVSLOT_2
_DRAW$COLOR             = __LVSLOT_2
```

A variable that the finished code does not use has no alias, and a slot without variables no memory: with `-O1` many local variables are
only in registers. The line `; ZP usage` counts what is left.

### Zero Page Prioritization

When zero page is too small, variables are chosen by a **frequency score**, the sum of their uses weighted by the depth of the loops around them:

- **Outside loops**: weight = 1
- **Loop depth 1**: weight = 10
- **Loop depth 2**: weight = 100
- **Deeper**: weight = 1000

```zap
proc loop_demo()
    byte counter = 0
    byte total = 0

    while counter < 10              ; accesses in the loop count ten times
        total = total + counter
        counter = counter + 1
    end
end
```

#### Allocation Order

1. **System variables**
2. **Variables marked `#ZP`** (an error is reported if they don't fit)
3. **Local scalars** (their shared slots, see below; an error is reported if they don't fit)
4. **Pointers** by their score; one that doesn't fit goes to BSS and is copied to `__TMP0` for every access.
   Pointers used as `(_NAME),y` in an `asm` block come first, because that works only in zero page
5. **Global and static scalars** by their score; those that don't fit go to BSS
6. **Hidden pointers of loops** (see [Arrays in Loops](#arrays-in-loops)); without a place they are not used

### Allocation Algorithm

1. **Liveness analysis**: for every procedure the compiler walks backwards through the statements and determines which locals still hold a value that will be read.
2. **Interference graph**: two locals that are live at the same time get an edge. Locals that are live across a call get edges to all locals of the called procedure and of everything it calls.
3. **Greedy coloring**: variables with the most conflicts first, each one gets the lowest color that no neighbor uses.
4. **Slots**: variables of one class (byte, word, pointer, array or struct of one size) with the same color share one slot `__LVSLOT_n`; a slot of arrays and structs is in BSS.

---

## Safety Features

### Uninitialized Variable Detection

The ZAP! compiler performs **definite-assignment analysis** to detect when local variables are read before being initialized. This catches a common class of bugs at compile time, preventing runtime errors and undefined behavior. Please note that this detection does NOT catch all possible uninitialized variable bugs, but it does catch the most common ones.

#### What is Detected

The compiler tracks the initialization state of all local variables (including procedure and function parameters) and reports an error if a variable is read before it has been assigned a value.

**Reads that are checked** include:

- Variable use in expressions, returns (also the values of a struct literal), and conditions
- Index expressions (e.g., `arr[i]`, where `i` must be initialized)
- Pointer dereference expressions (the pointer variable must be initialized)
- Any arithmetic or logical use on the right-hand side

**Scope of analysis**:

- This analysis applies to **local variables** in procedures and functions
- Parameters are treated as initialized at entry
- Globals are not tracked with definite-assignment; they follow normal declaration and initialization rules

#### Example

```zap
proc example()
    byte x
    byte y = x + 10    ; ERROR: Use of uninitialized variable 'X'
end
```

This code will fail to compile with the error message:

```text
example.zap:3:14: error: Use of uninitialized variable 'X'
```

### Initialization Methods

The compiler recognizes several ways a variable can be initialized:

#### 1. Explicit Initializer

Variables with explicit initialization expressions are considered initialized:

```zap
proc test()
    byte x = 42        ; x is initialized
    byte y = x + 10    ; OK: x is initialized, y becomes initialized
end
```

Initializers run in the order of the declarations, so an initializer can only use what was initialized before it.

#### 2. Assignment Statement

Variables become initialized after assignment:

```zap
proc test()
    byte x, y
    x = 42             ; x becomes initialized here
    y = x + 10         ; OK: x is initialized
end
```

#### 3. FOR Loop Variables

The loop variable in a FOR loop is considered initialized before the loop body:

```zap
proc test()
    byte i
    for i = 0 to 10    ; i is initialized by the FOR loop
        result = i     ; OK: i is initialized
    end
end
```

#### 4. ASM Blocks

An `asm` block that names a local variable counts as an assignment to it; what the block does with it is not analysed:

```zap
func byte test()
    byte x
    asm
        LDA #5
        STA _TEST$X
    end
    return x           ; OK: the block names x
end
```

### Control Flow Handling

The compiler tracks initialization state through control flow constructs:

#### IF Statements

Variables initialized in one branch are not considered initialized after the IF unless both branches initialize them:

```zap
proc test(byte flag)
    byte x
    
    if flag
        x = 10
    end
    
    result = x         ; ERROR: Use of uninitialized variable 'X'
end
```

To fix this, initialize in both branches:

```zap
proc test(byte flag)
    byte x
    
    if flag
        x = 10
    else
        x = 20
    end
    
    result = x         ; OK: x initialized in all paths
end
```

A branch that ends with `return`, `break` or `continue` does not count, because the code behind the `if` is not reached from it.

#### WHILE Loops

The loop body may execute zero times, so the compiler assumes variables initialized only inside the loop are not initialized after:

```zap
proc test()
    byte x
    byte i = 0
    
    while i < 10
        x = i          ; x initialized in loop
        i = i + 1
    end
    
    result = x         ; ERROR: x might not be initialized (loop might not run)
end
```

#### REPEAT-UNTIL Loops

The loop body always executes at least once, so variables initialized in the body are considered initialized after:

```zap
proc test()
    byte x
    
    repeat
        x = 42
    until x >= 42
    
    result = x         ; OK: x is initialized (loop runs at least once)
end
```

#### SWITCH Statements

Variables must be initialized in all cases (including DEFAULT) to be considered initialized after the SWITCH:

```zap
proc test(byte n)
    byte x
    
    switch n
        case 0
            x = 10
            break

        case 1
            x = 20
            break
            
        default
            x = 30
            break
    end
    
    result = x         ; OK: x initialized in all cases
end
```

A case without `break` continues into the next one and gets the assignments from there.

#### Nested Control Flow

Initialization tracking works across nested conditionals and loops. A variable is considered initialized after a nested block only if **all possible paths** within that block assign it.

### Special Cases

#### Address-of Operator

Taking the address of a variable does **not** initialize it. The address-of operator (`@`) is not considered a read operation:

```zap
proc set_ptr(byte ^ptr)
    ptr^ = 99
end

proc test()
    byte x
    set_ptr(@x)        ; OK: taking address doesn't require initialization
    result = x         ; ERROR: x not initialized (taking address doesn't count)
end
```

However, if you initialize the variable before passing its address, it's valid:

```zap
proc set_ptr(byte ^ptr)
    ptr^ = 99
end

proc test()
    byte x = 0         ; Initialize first
    set_ptr(@x)        ; OK
    result = x         ; OK: x was initialized
end
```

#### Subscript and Field Access

The contents of arrays and structs are not tracked. Indices and pointers are checked, also on the left side of an assignment:

```zap
proc test()
    byte arr[10]
    byte i
    
    arr[i] = 42        ; ERROR: Use of uninitialized variable 'I'
end
```

The array `arr` itself doesn't trigger an error because we're computing its address, not reading its value. But the index `i` must be initialized. In the same way `ptr^ = 1` and `ptr[2] = 1` need an initialized `ptr`.

#### Const Variables

Const variables are always considered initialized since their values are known at compile time:

```zap
proc test()
    const byte x = 42
    result = x         ; OK: const variables are always initialized
end
```

#### Fixed-Address Variables

Variables declared with fixed addresses (hardware ports) are considered always initialized:

```zap
byte PORT_A @$D000

proc test()
    result = PORT_A    ; OK: fixed-address variables are always initialized
end
```

#### Struct Variables

Struct variables are always considered initialized because:

1. They can be partially initialized through field-by-field assignments
2. They can be initialized through pointers (alias analysis is complex)
3. Tracking individual field initialization would require sophisticated analysis

```zap
struct Point
    byte x
    byte y
end

proc test()
    Point p
    Point ^pp = @p
    pp^.x = 3
    pp^.y = 4
    result = p.x       ; OK: structs are considered initialized
end
```

#### Parameters

Procedure and function parameters are always considered initialized (they receive values from the caller):

```zap
proc test(byte x)
    result = x         ; OK: parameters are always initialized
end
```

### What Is Not Detected

The current analysis is intentionally simple and does **not** attempt to prove every safe case. It errs on the side of caution and may report false positives in these scenarios:

- **Inter-procedural initialization**: If a procedure initializes a variable via pointer, the caller will still see it as uninitialized unless it was already initialized.
- **Pointer aliasing**: The compiler does not track that `ptr^ = 42` initializes the pointed-to variable.
- **Partial struct initialization**: The analysis does not track per-field initialization.
- **Conditional pointer writes**: Pointer-based assignments are not recognized as definite initialization.
- **Globals**: Local definite-assignment tracking does not extend to globals.

### Comparison with Other Languages

#### C/C++

Most C/C++ compilers warn about uninitialized variables but don't enforce it:

```c
// C code - compiles with warning
void example() {
    int x;
    int y = x + 10;    // Warning: 'x' is used uninitialized
}
```

ZAP! makes this a **compile-time error**, preventing the code from compiling.

#### Rust

Rust enforces definite-initialization strictly:

```rust
// Rust code - does not compile
fn example() {
    let x: i32;
    let y = x + 10;    // Error: borrow of possibly-uninitialized variable
}
```

ZAP!'s approach is similar to Rust's, catching errors at compile time.

#### Java/C\#

Java and C# have the same rule for local variables; fields are set to zero. ZAP! does not clear global variables either.

### Summary

- ZAP! detects uninitialized variable reads at **compile time**
- Variables must be initialized through **explicit initializers**, **assignments**, or **FOR loops**
- Control flow is tracked: initialization must occur in **all paths**
- Special cases: **const**, **fixed-address**, **structs**, and **parameters** are always considered initialized
- **Address-of** operator doesn't require initialization
- Errors are reported with precise **file**, **line**, and **column** information

This feature prevents a common source of bugs and makes ZAP! programs more reliable.

---

## Debugger Symbol Support

The generated code contains symbols, so that a debugger can show names instead of addresses.

### How It Works

1. The compiler writes `.DEBUGINFO +` into the assembly file.
2. `ca65 -g` stores all symbols in the object file.
3. `ld65 -Ln program.lbl` writes a file with the address of every label (the format of the VICE emulator, which other debuggers can read as well).

```bash
zapc -6502 -O1 program.zap -o program.s
ca65 -g program.s -o program.o
ca65 lib/atari/exehdr.s -o exehdr.o
ld65 -C cfg/my_atari.cfg -Ln program.lbl exehdr.o program.o -o program.xex
```

The label file contains lines like

```text
al 004006 ._MAIN
```

Load it in the debugger of your emulator; see its documentation for the command.

### Symbol Naming Conventions

- **Procedures and functions**: `_PROC_NAME`
- **Global variables**: `_VAR_NAME`
- **Local variables and parameters**: `_PROC_NAME$VAR_NAME`
- **Compiler-generated labels**: `__ZAP_...`, `__TMP0`, `__MATH0`

All names are in upper case.

### Variables in a Debugger

The compiler only counts with readers inside of the program. What a debugger or an emulator shows can therefore differ from the source:

- a variable that nobody reads has no place and no label;
- a value that is overwritten before somebody reads it is not stored, and a global variable has its last value at the end of the program only when the program reads it somewhere;
- with `-O1` a local variable can be in a register all the time. It has no label then.

Put `#KEEP` behind the variables that you want to look at. `--keep-globals` does it for all global and `static` variables at the end of the program, without a change of the source, and
`--keep-globals=SCORE,PLAYER.LIVES` for some of them (`static` variables as `ROUTINE.NAME`):

```bash
zapc -6502 --keep-globals program.zap -o program.s
```

### Label file not generated

Check that `ca65` is called with `-g` and `ld65` with `-Ln <file>`.
