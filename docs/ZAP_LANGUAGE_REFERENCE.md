---
nav_order: 3
---

# ZAP! Language Reference Manual

{% raw %}

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

**Complete Guide to the ZAP! Programming Language**  
**Version**: 1.1.0  
**Date**: December 2026  
**Target Platforms**: Atari 8-bit, 6502-based systems

---

## Table of Contents

1. [Getting Started](#getting-started)
2. [Basic Concepts](#basic-concepts)
3. [Data Types](#data-types)
4. [Variables](#variables)
5. [Operators](#operators)
6. [Control Flow](#control-flow)
7. [Procedures & Functions](#procedures--functions)
8. [Arrays & Strings](#arrays--strings)
9. [Structs](#structs)
10. [Unions](#unions)
11. [Pointers](#pointers)
12. [Module System](#module-system)
13. [Directives](#directives)
14. [Advanced Topics](#advanced-topics)
15. [Common Patterns](#common-patterns)
16. [Compilation and Linking](#compilation-and-linking)
17. [Error Messages and Debugging](#error-messages-and-debugging)
18. [Performance Considerations](#performance-considerations)
19. [Appendix: Complete Example Program](#appendix-complete-example-program)
20. [Revision History](#revision-history)
21. [Additional Resources](#additional-resources)

---

## Getting Started

### Your First ZAP Program

```zap
proc main()
end
```

This simple program defines a main procedure. Every ZAP program must have a `main` procedure as its entry point.

### Compilation

```bash
zapc -6502 -O1 program.zap -o program.s
```

This generates 6502 assembly code for the ca65 assembler. Without `-6502` the compiler
generates code for the 65C02. See [Compilation and Linking](#compilation-and-linking) for all options and for
assembling and linking.

---

## Basic Concepts

### Program Structure

A ZAP program consists of:

- **Global variable declarations** - Data shared across procedures
- **Procedure definitions** - Blocks of code called by other procedures. The program starts with `main()`, which every
  program must have; it has no parameters, because nobody could pass them
- **Function definitions** - Procedures that return values
- **Module directives** - For multi-file compilation

### Case Sensitivity

ZAP! is case-insensitive:

```zap
byte myVar
byte x = MYVAR  ; Reference to myVar - valid
; byte MYVAR    ; Same name as myVar - error: duplicate!
```

However, strings and character literals preserve case:

```zap
byte x = 'A'    ; Character 'A' (value 65)
byte msg[] = "Hello"  ; String preserved as-is
```

### Names

A name belongs to one identifier. A global variable, constant, procedure, function, struct, union or enum must not have
the name of another one of them, also when the two are of different kinds (remember that upper and lower case do not
matter):

```zap-syntax
enum State
    IDLE
end
byte state = 0          ; ERROR: Variable 'STATE' conflicts with existing enum
```

A global variable, constant, procedure or function cannot have the name of a symbol that `.define` or `-D` defines either
(as in C, where `#define A` would replace the name).

Two exceptions:

- **Private names of modules.** A name marked [`#NOEXPORT`](#declaration-modifiers-keep-noexport-export-rd-wr-asm-interrupt-copy-)
  in a `.module` file belongs to that module. Other modules and the program may use the same name; every file sees its own one:

```zap-syntax
; uart.zap                          ; disk.zap
.module "uart"                      .module "disk"
enum State #noexport                enum State #noexport
    IDLE = 1                            IDLE = 10
    BUSY = 2                            BUSY = 20
end                                 end
```

  When a private name exists in another file, too, its label in the generated assembly gets the name of the module:
  `_STATE__DISK`. Characters of the module name other than letters, digits and `_` become `_`, and when that label is
  taken already, a number follows (`_STATE__DISK2`). In the `asm` blocks of the module write `_STATE` as always.

- **Local names.** A parameter or a local variable hides a global identifier of the same name in its routine. `E.MEMBER` and
  `sizeof(S)` still mean the enum and the struct, unless the local `E` or `S` is a struct variable.

### Comments

Single-line comments begin with `;` and extend to end of line:

```zap
proc main()
    ; This is a comment
    byte x = 5  ; Initialize x to 5
end
```

A semicolon always starts a comment; statements are not terminated by it.

The end of a line does not end a statement either: a long expression goes on in the next line, and one line can have several
statements. Only directives, `;` comments and the lines of an `asm` block end with the line, and a string or character literal ends in its
line, as in C (`\n` is a line end inside of it). Three things have to stand in one line,
because the next line could begin a statement of its own:

- the name of a routine and the `(` of its arguments: `b = c` with `(p + 1)^ = 9` in the next line are two statements. Only a `(`
  right behind a name is a call: `b = a[0] (p + 1)^ = 9` in one line are two statements as well;
- `return` and its value;
- the two sides of the exclusive or: a `^` at the end of a line is always a [dereference](#dereferencing).

The source is a UTF-8 text, with or without a byte order mark. A line ends with LF, CR LF (Windows) or CR; the places in messages and the
code do not depend on it. The last line needs no line end.

Block comments are written between `/*` and `*/` and may span several lines, but do not contain each other (not in `asm`
blocks, which have only the comments of ca65):

```zap
/* This is a comment
   with two lines */
proc main()
end
```

---

## Data Types

Numbers are written in decimal (`42`), hexadecimal (`$2A` or `0x2A`) or binary (`%101010` or `0b101010`). Zeros at the beginning do
not matter (`007` is 7). A number has at most 32 bits: "Number 4294967296 does not fit in 32 bits".

ZAP! supports three fundamental data types for 6502 systems. **All types are unsigned** — there are no signed integer types. Negative values are represented using two's complement bit patterns, just as the 6502 processor does natively.

### byte - 8-bit Unsigned Integer

```zap
byte x              ; Uninitialized byte variable
byte y = 42         ; Byte with initializer
byte z = $FF        ; Hex notation
byte w = %10101010  ; Binary notation
byte n = -5         ; Negative literal: wraps to 251 ($FB) via two's complement
```

**Range**: 0-255  
**Negative literals**: Values -128 through -1 are valid and wrap modulo 256 (e.g., `-5` = 251).

### word - 16-bit Unsigned Integer

```zap
word address        ; Uninitialized word variable
word counter = 1000 ; Word with initializer
word value = $1234  ; Hex notation (4 digits for 16-bit)
word neg = -200     ; Negative literal: wraps to 65336 ($FF38)
```

**Range**: 0-65535  
**Negative literals**: Values -32768 through -1 are valid and wrap modulo 65536.

### long - 32-bit Unsigned Integer

```zap
long big_num        ; Uninitialized long variable
long population = 1000000
long mask = $FFFFFFFF
```

**Range**: 0-4294967295

### Negative Numbers and Two's Complement

ZAP! has no signed integer types, but the 6502 processor represents negative values naturally using two's complement arithmetic. ZAP! supports negative constants as a shorthand for their two's complement bit patterns. The place where the constant is used decides the width:

| Literal | in a `byte` | in a `word`   | in a `long`            |
| ------- | ----------- | ------------- | ---------------------- |
| `-1`    | 255 ($FF)   | 65535 ($FFFF) | 4294967295 ($FFFFFFFF) |
| `-5`    | 251 ($FB)   | 65531 ($FFFB) | 4294967291 ($FFFFFFFB) |
| `-128`  | 128 ($80)   | 65408 ($FF80) | 4294967168 ($FFFFFF80) |
| `-200`  | —           | 65336 ($FF38) | 4294967096 ($FFFFFF38) |

A negative constant is accepted everywhere: in initializers, assignments, arguments, `const`
and `enum` values, `return` and `case`. It must not be lower than -128 (`byte`), -32768
(`word`) or -2147483648 (`long`).

```zap
byte a = -5         ; a = 251 ($FB)  — byte two's complement
word w = -5         ; w = 65531 ($FFFB)
byte b = -1         ; b = 255 ($FF)
byte c = -128       ; c = 128 ($80)

byte d = 0 - 5      ; d = 251 ($FB)  — identical result
; byte e = 200 + 56 ; ERROR: Constant value 256 (0x100) does not fit in BYTE (0-255)
```

**A constant has to fit into its place**, also the result of a [constant expression](#constant-expressions): in
initializers and lists, assignments, arguments and default values, `return`, `poke()`, `case` and the start of a `for` loop.
Take a part of a larger one with `LOW()`, `HIGH()`, `LOWW()` or `HIGHW()`.

> **Note**: Overflow and underflow at runtime always wraps modulo the type size (256 for byte, 65536 for word): with a `byte` `b` of 200, `b + 56` stored into a `byte` is 0. No exception is raised.

### Character Literals

Character literals are written with single quotes and are converted to their ASCII numeric values.
A character literal always produces a **BYTE** value. Multi-character literals are not supported.
`"A"` is not a character but a string, that is the address of its text: `b = "A"` with a `byte` `b` is an error.

```zap
byte c = 'A'        ; Character literal (value 65)
byte newline = '\n' ; Newline character (value 10)
byte tab = '\t'     ; Tab character (value 9)
byte quote = '\''   ; Single quote (value 39)
byte backslash = '\\' ; Backslash (value 92)
byte null = '\0'    ; Null terminator (value 0)
byte hex_255 = '\xFF' ; Hex escape (value 255)
byte octal_65 = '\101' ; Octal escape (value 65, same as 'A')
byte binary_65 = '\b01000001' ; Binary escape (value 65, same as 'A')
```

**Character Escapes** (in character and string literals):

Standard Control Characters:

- `\n` - Line feed (10). The Atari ends a line with EOL (155), write `\x9B` there
- `\t` - Tab (9)
- `\0` - Null byte (0)

Quote and Backslash:

- `\"` - Double quote
- `\'` - Single quote
- `\\` - Backslash

Numeric Escape Sequences:

- `\xHH` - Hexadecimal byte (1-2 hex digits: 0-9, a-f, A-F)
  - Example: `\xFF` (255), `\x41` (65/'A'), `\x0` (0)
- `\OOO` - Octal byte (1-3 octal digits: 0-7)
  - Example: `\377` (255), `\101` (65/'A'), `\0` (0), `\012` (10)
- `\bBBBBBBBB` - Binary byte (1-8 binary digits: 0-1)
  - Example: `\b11111111` (255), `\b01000001` (65/'A'), `\b00000000` (0)

All numeric escapes produce a single **BYTE** value (0-255). Multibyte escape sequences are not supported — each escape encodes exactly one byte.

**Non-ASCII characters**: Raw non-ASCII characters (ordinal > 127) are **not** allowed directly in string or character literals. Use `\xHH` escapes for byte values 128–255. This includes platform-specific control characters such as the Atari EOL (`\x9B`).

Examples:

```zap
byte arr[] = "Hello\0World"       ; String with embedded null
byte data[] = "\xFF\x00\x42"      ; Binary data using hex escapes
byte atari_eol[] = "HELLO\x9B"    ; Atari end-of-line terminator ($9B)
byte mask = '\b11110000'           ; Mask value using binary
byte code = '\101'                 ; Letter 'A' using octal
```

The compiler emits string literals in readable ca65 assembly format, keeping printable ASCII as quoted strings and encoding non-printable or high bytes as individual `$XX` hex values:

```asm
; "HELLO\x9B" compiles to:
.byte "HELLO", $9B, $00
```

### Type Modifiers

#### const - Constant Values

```zap
const byte VERSION = 1          ; Compile-time constant (byte)
const word MAX_SIZE = 1024      ; Compile-time constant (word)
const long CLOCK = 1773447      ; Compile-time constant (long)
const byte ^SCREEN = $BC40      ; Constant pointer (a number, not the address of a variable)
const byte arr[] = { 1, 2, 3 }  ; Constant array
```

The initializer is a [constant expression](#constant-expressions).

The `const` modifier can be applied to any variable type. Constant values are evaluated at compile-time and cannot be modified at runtime. This includes:

- **Scalars** (byte, word, long)
- **Pointers** (byte ^, word ^, long ^): the pointer cannot change, but the memory it points to
  can be read and written: `SCREEN^ = 1`, `SCREEN[3] = 1` and `x = (SCREEN + 3)^` are allowed.
  The address is known, so `SCREEN[3] = 1` is a single `STA $BC43`. For hardware registers use
  `poke()` / `peek()` or a `port` variable: only they guarantee that every access is performed
- **Arrays** (array elements cannot be modified)
- **Structs** (struct instances cannot be modified, nor can their fields, also nested ones)

Constant scalars and pointers have no memory: the compiler writes their values into the
instructions. Constant arrays and structs are in memory, so `@arr` and `@p` give their address;
writing through such an address (`(@arr + 1)^ = 0`) is an error as well. Every routine is
checked, also one that is never called.

As in C, the check covers only a write in which the constant itself appears. Once its address
is in a pointer variable or a parameter, or is given to `poke()`, the compiler does not follow
where the pointer points: `byte ^p = @arr` / `p[1] = 0` is accepted and changes the constant
array. A constant can therefore give the address of a hardware register that the program writes
to (`const word AUDC1 = $D201`, `poke(AUDC1 + 5, 0)`), but the constant itself never changes
(`AUDC1 = $D202` is an error).

Attempting to modify a const variable results in a compile-time error:

```zap
struct Point
    byte x
    byte y
end

const byte LIMIT = 10
const byte arr[] = { 1, 2, 3 }
const Point p = { 5, 10 }

proc main()
    LIMIT = 20          ; ERROR: Cannot assign to const variable 'LIMIT'
    arr[0] = 5          ; ERROR: Cannot assign to element of const array 'ARR'
    p.x = 20            ; ERROR: Cannot assign to field of const struct 'P'
end
```

#### static - Static Local Variables

The `static` modifier creates local variables that retain their value between procedure calls. Static variables are initialized once at program startup (after global variables) and maintain their state across multiple invocations of the procedure.

**Syntax:**

```zap
proc counter()
    static byte count = 0       ; Initialized once at startup, retains value
    count = count + 1
    poke(710, count)            ; without a use the compiler would leave count out
end

proc main()
    counter()  ; count becomes 1
    counter()  ; count becomes 2
    counter()  ; count becomes 3
end
```

**Rules:**

- Can **only be used on local variables** (inside procedures/functions)
- Cannot be combined with `const` modifier
- **Must have an initializer** - static variables require an initial value
- The initializer is evaluated once at program startup: it cannot read parameters and other local variables, which have no value there
  (constants, other static variables in front of it, variables at a fixed address and addresses are possible)
- The variable retains its value between calls

**Invalid usage:**

```zap
static byte global_var = 5      ; ERROR: static only for local variables

proc test()
    static byte x              ; ERROR: static requires initializer
end

proc test2()
    static const byte y = 10   ; ERROR: cannot combine static and const
end
```

**`static`, global variables and optimisation**

`static` decides where a local variable lives and for how long, nothing else. Without it a
local exists only while its routine runs: routines that never run at the same time share the
memory of their locals, and the initializer is executed at every call, also when the variable
is never used: the calls in it happen, as in C (see
[Lifetime of Local Variables](#lifetime-of-local-variables)). With `static` the local gets
its own memory like a global variable: its value survives between calls and its initializer
is executed once. A global variable always has its own memory, so `static` would mean
nothing for it and is not allowed there.

Optimisation (`-O1`) is a different matter. It treats global, static and other local
variables alike and never changes a value that the program sees: it only leaves out loads and
stores that cannot change anything, for example it uses a value that is still in a register
instead of reading the variable again. That is correct because nothing but the program
accesses the variable between two of its statements. When something else can (an interrupt
handler, the hardware), declare the variable
[`volatile`](#volatile---variables-shared-with-interrupts-or-hardware); that is possible for
global and local variables, also together with `static`.

| Variable | Memory | Value between calls | Initializer executed | `-O1` may reuse a value it has read or written |
| ---------- | -------- | --------------------- | ---------------------- | ------------------------------------------------ |
| local | only while its routine runs, shared with other routines | lost | at every call | yes |
| `static` local | its own, the whole time | kept | once, at the start | yes |
| global | its own, the whole time | kept | once, at the start | yes |
| `volatile` (any of the above) | as above | as above | as above | no: every access in the source is performed |

**Common use cases:**

1. **Call counters and sequences:**

   ```zap
   func byte get_next_id()
       static byte next_id = 1
       byte result = next_id
       next_id = next_id + 1
       return result
   end
   ```

2. **State machines:**

   ```zap
   proc update_game_state()
       static byte state = 0  ; 0=init, 1=running, 2=paused

       if state == 0
           initialize_game()
           state = 1
       elseif state == 1
           run_game()
       elseif state == 2
           handle_pause()
       end
   end
   ```

3. **Resource tracking:**

   ```zap
   func byte allocate_handle()
       static byte handle_count = 0

       if handle_count < 10
           handle_count = handle_count + 1
           return handle_count - 1
       end
       return 255  ; no handle is free
   end
   ```

#### volatile - Variables Shared with Interrupts or Hardware

The compiler optimises every variable, global or local. It may keep a value in a register
instead of reading the variable again, and it may drop a store that is overwritten before
anything in the program reads it. That is correct as long as only the program itself
accesses the variable. An interrupt handler (or the OS, DMA or hardware) can read or change
memory between two instructions. Declare such variables `volatile`:

```zap
volatile byte tick          ; incremented by the VBI interrupt handler
volatile byte rx_head       ; written by the serial IRQ, read by the program
volatile byte busy          ; the interrupt handler checks it

proc wait_tick()
    byte t = tick
    while tick == t         ; tick is read again in every pass
    end
end

proc job()
    busy = 1                ; both stores are kept even though nothing reads busy
    work()
    busy = 0
end
```

**Guarantees for a `volatile` variable:**

- Every read and every write in the source is performed exactly once, in the order of the statements (inside of an expression the
  [order is not defined](#order-of-evaluation)).
- The value is never kept in a register for a later read.
- A store is never removed, even when it is overwritten before the program reads it.
- A read of a `word`, a `long` or a pointer reads all its bytes, also when fewer are enough for the result (`b = c + vw`,
  `vw < 256`). Only `low(v)`, `high(v)`, `loww(v)` and `highw(v)` read just the bytes that they return (`high(v)` of a `byte` reads it, too).
- `v = v + n`, `v += n` and `v -= n` with a constant or a `byte` may leave out the high bytes that do not change; a `port` is
  always read and written as a whole.
- A copy of a `volatile` struct begins with its first byte and ends with its last one.
- An array index or loop variable that is `volatile` is reloaded for every access, and a
  `volatile` `for` bound is read once into a hidden temporary (like an expression).

**What it does not guarantee:** values longer than one byte (`word`, `long`, pointers, structs) are read and
written byte by byte, and an interrupt can come between the bytes. See
[Values Longer Than One Byte](ADVANCED_TOPICS.md#values-longer-than-one-byte).

**Rules:**

- `volatile` is a prefix modifier like `const` and `static`: `volatile byte x`,
  `static volatile byte n = 0`, `volatile word buf[16]`. It applies to scalars, arrays and
  structs, global or local.
- `volatile` cannot be combined with `const` (a constant has no memory that could change).
- Fixed-address variables (`@address`) and `port` variables are always volatile.
- A `volatile` pointer makes **both** the pointer variable and the data it points to
  volatile: every `p^`, `p^.field`, `p[i]` and `(p + n)^` in the source is performed. An
  array of volatile pointers (`volatile byte ^pa[2]`) works the same way.
- An ordinary pointer to a volatile variable (`p = @flag`) does not protect the accesses
  through it. Declare the pointer `volatile`. (Only a pointer to a [port struct](#port-structs-port-struct-with-field-level-rd--wr) needs it not.)

```zap
volatile byte flag             ; changed by an interrupt handler
volatile byte ^vp = @flag      ; every vp^ reads memory

while vp^ == 0                 ; never reduced to a single read
end
```

#### port - Hardware Port Variables (port, #RD, #WR) 🔌

The `port` prefix marks a hardware register mapped into memory. It belongs to the same
family as `const`, `static` and `volatile`, and means: volatile + hardware rules. A port
declaration is a global variable declaration with an `@` address. Optionally attach `#RD`
and/or `#WR` after it to restrict the access direction.

**Syntax:**

```zap
port byte POKEY_AUDF1 @$D200         ; read/write port (default)
port byte STATUS_PORT @$FFF0 #RD     ; read-only port
port byte DATA_PORT @$D201 #WR       ; write-only port
```

**Rules and semantic constraints (enforced by `sema.py`):**

- `port` requires an explicit address (`@ NUMBER`); e.g., `@$D200`.
- `port` **cannot** be combined with `const` or `static`.
- `port` cannot be used on arrays, pointer types or local variables. A variable of an ordinary struct can be a port: `port Dev D @$D300 #RD` makes
  every field of D a port with this direction, as for an instance of a [port struct](#port-structs-port-struct-with-field-level-rd--wr).
- `port` variables **cannot** have initializers (hardware ports cannot be initialized).
- `#RD` and `#WR` are only valid together with `port`. If neither `#RD` nor `#WR` is specified, the port allows both read and write accesses by default.
- Every read and write of a port is performed (ports are volatile). `P += n`, `P <<= n` … read the port once and write it once, all its bytes, and
  never with an instruction like `INC` or `ASL`, which writes twice on a 6502.
- `port` is a reserved word; it cannot be used as a name.
- The older suffix spelling `byte X @addr #PORT` is still accepted with a deprecation warning.
- A write to a port with only `#RD` (an assignment, or a `for` loop with it as its variable) and a read of a port with only `#WR` are errors. `@PORT` is
  neither, nor is the name of an array field: as in C, the address of something does not read it.

Use cases:

- Represent memory-mapped or I/O ports in platform-specific library modules.
- Document hardware access permissions with `#RD`/`#WR` so semantic checks can catch misuse.
- For devices with multiple registers, declare a `port struct` and use field-level `#RD`/`#WR`. See **Port Structs** in the Structs chapter.

Examples:

```zap
port byte POKEY_AUDF1 @$D200        ; standard read/write
port byte JOYSTICK @$D300 #RD       ; reading joystick status
port byte SOUND_OUT @$D400 #WR      ; writing audio registers
```

#### Enums - Compile-time named constants 🧾

Enums provide a concise syntax for defining a set of named integer constants. They are compile-time only — no runtime storage or overhead.

**Syntax (END-style):**

```zap-syntax
enum [byte|word] Name
    ITEM1 [= expr]
    ITEM2
    ITEM3 = 5
    ITEM4
END
```

**Key points:**

- The base type is optional and defaults to `byte`. Use `word` when values may exceed the `byte` range.
- If a member has no explicit value, it takes the previous member's value + 1 (0 behind -1), or 0 for the first member.
- An explicit value is any [constant expression](#constant-expressions): it may use constants, members of other enums and `SIZEOF()`, also those declared later.
- It may also use the members of the same enum that are written above it, with the name of the enum: `BOTH = Flags.READ | Flags.WRITE`.
- Values must fit into the base type like every constant: -128 to 255 for `byte`, -32768 to 65535 for `word`. A negative value is stored as two's complement.
- Each member is a typed compile-time constant with the enum's base type (`byte` or `word`) — usable anywhere a `const` value is accepted.
- Duplicate member names within the same enum are reported as a compile-time error.
- Enums do not allocate runtime memory.
- The name of an enum is a type, as in C: `Mode m = Mode.SLOW`, `Mode list[3]`, `Mode ^p`, a field, a parameter or the result of a function
  has the base type of the enum.

**Access — qualified syntax only:**

Enum members are accessible **exclusively** via the qualified `EnumName.Member` syntax. Unqualified access (using the member name alone) is not supported. This allows different enums to have members with the same name without any conflict.

```zap
enum Colors
    RED
    GREEN
    BLUE
END

enum Direction
    UP
    DOWN
    LEFT
    RIGHT
END

byte c = Colors.GREEN      ; c == 1
byte d = Direction.DOWN    ; d == 1 (no conflict with Colors.GREEN)
byte arr[Colors.BLUE + 1]  ; use enum value in an array size
```

Explicit values and auto-increment:

```zap
enum byte E
    A = 1
    B       ; B == 2
    C = 5
    D       ; D == 6
END

const byte v = E.D
```

Values made of other members:

```zap
enum Flags
    READ = 1
    WRITE = Flags.READ << 1             ; 2
    BOTH = Flags.READ | Flags.WRITE     ; 3
END
```

Word-sized enum and large values:

```zap
enum word Big
    A = 300
    B
    C = 65535
END

const word w1 = Big.A
```

**Common errors (semantic checks of `sema.py`):**

- "Enum value N out of range for byte" — an explicit or inferred value does not fit into the base type.
- "Enum member 'NAME' duplicated in enum 'X'" — duplicate member names within the same enum.
- "Enum member 'X.NAME' is used before it has a value" — a value uses its own member or one below it.
- "Enum base type 'TYPE' is not supported" — only `byte` and `word` are supported base types.

**Usage notes:**

- Use enums for readable, self-documenting constants and to define sets of related identifiers or flags.
- Enum members can be used wherever `const` values are allowed: initializers, array dimensions, compile-time expressions, arithmetic expressions (+, -, *, /, %), logical expressions (&&, ||, !), bitwise expressions (&, |, ^, <<, >>) and comparison operations (<, >, ==, <=, >=).
- Only `.` is supported for qualification (colon `:` is not supported).

#### Declaration Modifiers (#KEEP, #NOEXPORT, #EXPORT, #RD, #WR, #ASM, #INTERRUPT, #COPY) 🔖

ZAP! supports a set of trailing declaration modifiers that influence export behaviour, dead-code elimination, and port access direction. (How a variable behaves — `const`, `static`, `volatile`, `port` — is written as a prefix before the type.) Modifiers are case-insensitive and are written after a declaration header (after the `)` of `proc`/`func`, or after a variable declarator list).

Examples:

```zap
proc atari_file_data_area() #KEEP #NOEXPORT
    ; never called from ZAP code, but kept in the program
end

byte KEEPVAR #KEEP
const byte CVAL = 10 #EXPORT
port byte POKEY_AUDF1 @$D200 #RD
port byte STATUS_PORT @$FFF0 #RD
port byte DATA_PORT @$D201 #WR
```

Modifiers:

- `#KEEP` — Prevents the symbol (procedure, function, variable, or const) from being removed by dead-code elimination even if it is not referenced elsewhere. Every value assigned to such a variable is computed and stored, also one that nobody reads, and every call of such a routine happens, with all its arguments.
- `#NOEXPORT` — In a `.module` file: the name belongs to the module. Using it in another file is an error, and other files may use the same name for something else (see [Names](#names)).
- `#EXPORT` — Changes nothing about the visibility: everything without `#NOEXPORT` is visible. It only says that code outside of the program may use the routine or variable.
- `#RD` / `#WR` — Read/write qualifiers used together with the `port` prefix to indicate whether the port is readable and/or writable. If neither `#RD` nor `#WR` is specified, both are allowed by default. See the "Port Variables" section.
- `#PORT` — Deprecated suffix form of the `port` prefix (accepted with a warning).
- `#ASM` — Marks a `proc` or `func` as a **pure assembly procedure/function**. The entire body between the declaration and `end` is treated as raw ca65 assembly text. The parameter name equates are still emitted before the body so that assembly code can reference them. No automatic `RTS` is emitted. This is intended for hardware access routines and other low-level code that must control its own exit sequence.
- `#INTERRUPT` — The procedure is an **interrupt handler**. The compiler saves and restores the registers and ends it with `RTI`. See [Interrupt Handlers](#interrupt-handlers-interrupt).
- `#COPY` — A `proc` or `func` that interrupt handlers call as well as the main program gets its own copy for each handler. See [Routines Called by Interrupt Handlers](#routines-called-by-interrupt-handlers-copy).

#### Pure Assembly Procedures and Functions (#ASM)

The `#asm` modifier turns the entire body into verbatim assembly code. The compiler still emits the standard infrastructure before the body:

- Parameter name equates (`_PROCNAME$PARAMNAME = actual_slot`) so the assembly can reference parameters by name
- Register→slot stores for register-passed arguments

After that infrastructure, the raw assembly body is emitted verbatim. No automatic `RTS` or return sequence is appended — the programmer is responsible.

**Interrupt handlers** can be written in assembler as well, see [below](#interrupt-handlers-interrupt).

**Parameterized proc — write a byte to an address:**

```zap
proc my_poke(byte val) #asm
    ; _MY_POKE$VAL is an equate pointing to val's ZP slot
    lda _MY_POKE$VAL
    sta $4200
    rts
end
```

**Pure-asm func — returns a value in register A:**

```zap
func byte add_bytes(byte a, byte b) #asm
    ; _ADD_BYTES$A and _ADD_BYTES$B are equates for the ZP slots
    clc
    lda _ADD_BYTES$A
    adc _ADD_BYTES$B
    rts    ; result in A per ZAP calling convention
end
```

Rules and notes for `#asm` procedures and functions:

- `#asm` is valid on both `proc` and `func` declarations.
- Parameter name equates (`_PROCNAME$PARAM`) are emitted before the body so the assembly can reference ZAP parameters by name.
- The body may contain any ca65 assembly syntax: instructions, directives, labels, comments.
- **No automatic `RTS` is appended.** The programmer is responsible for the exit sequence (`rts`, `rti`, `jmp`, etc.).
- No local variable declarations or ZAP statements are allowed in the body.
- `#asm` may be combined with `#keep`, `#noexport`, `#export`, `#interrupt` and `#copy`.
- In the line of the head only further modifiers and a comment can follow `#asm`; the body begins in the next line.
- The body is emitted verbatim into the output assembly surrounded by `; ASM_BLOCK_BEGIN` / `; ASM_BLOCK_END` markers.
- Optimization passes never change the body. They read it to find out which registers and variables the routine uses and changes; code they do not know (macros, data) counts as "changes everything".

#### Interrupt Handlers (#INTERRUPT)

A procedure with `#interrupt` is started by the processor, not by a call:

```zap
volatile word ticks
volatile byte key
byte frames = 0

proc on_irq() #interrupt
    ticks += 1
    if key == 0
        return                  ; the same as reaching the end
    end
    frames += 1
end

word irq_vector @$FFFE

proc install()
    asm
        sei
    end
    irq_vector = @on_irq
    asm
        cli
    end
end
```

- The compiler saves the registers that the procedure, or anything it calls, changes, restores them at
  the end and adds `RTI`. Without `-O1` it saves all three when the procedure calls something. On the
  6502 it also switches the decimal mode off (the 65C02 does that itself).
- The body is ordinary ZAP: local variables, calls, `return`, `asm` blocks. Its variables and
  temporaries are separate from those of the main program, see
  [Interrupt Handlers](ADVANCED_TOPICS.md#interrupt-handlers) in the advanced topics.
- It has no parameters and cannot be called, neither in ZAP nor with `jsr`. Only a `proc` can be a
  handler, not a `func`, `main()` or a constructor.
- `#keep` is implied: the procedure stays in the program although nothing calls it.
- **`rti` in an `asm` block of the body is an error.** It would leave the procedure with the saved
  registers on the stack. Use `return`. `rts`, and `jmp` to anything that is not a label in the `asm`
  blocks of the procedure, are wrong for the same reason, but the compiler gives only a warning,
  because it cannot always know what they do. `rts` is not reported when a block calls a subroutine
  that is inside of the blocks.
- A handler must end before the next interrupt of the same kind comes, see
  [Interrupt Handlers](ADVANCED_TOPICS.md#procedures-called-by-an-interrupt-handler).

**With `#asm`** the body is emitted exactly as written, including the saving of the registers and the
ending. `#interrupt` then only tells the compiler that the code runs in an interrupt. It is needed
when the handler does not end with `rti`, for example when the operating system calls it:

```zap
volatile byte ticks

proc on_timer() #interrupt #asm     ; called by the OS, which saves the registers
    inc _TICKS
    rts
end

proc on_vbi() #interrupt #asm       ; deferred vertical blank interrupt of the Atari OS
    inc _TICKS
    jmp $E462
end
```

The interrupted program can have a value in any register at any time, so a handler in assembler must
restore `A`, `X` and `Y` if it, or a procedure it calls, changes them.

#### Routines Called by Interrupt Handlers (#COPY)

Parameters, local variables and temporaries of a routine have fixed addresses. When an interrupt comes
while the main program is in a routine and the handler calls the same routine, it overwrites them; the
compiler warns about it. With `#copy` the routine gets a copy for every handler that calls it and that
is not its first user, with its own memory. The handler calls the copy:

```zap
volatile word total
word irq_vector @$FFFE

func word scaled(byte a, byte b) #copy
    word s = 0
    byte k
    for k = 0 to b
        s += a
    end
    return s
end

proc on_irq() #interrupt
    total += scaled(3, 7)       ; calls the copy SCALED__ON_IRQ
end

proc main()
    irq_vector = @on_irq
    asm
        cli
    end
    total += scaled(10, 20)     ; the original, unchanged by the interrupt
end
```

- The copy is called `NAME__HANDLER` (`_SCALED__ON_IRQ` in the assembler code). Only the code that
  runs for that handler alone calls it: the handler, the routines only it calls, and other copies.
- A routine that the handler reaches through another routine needs `#copy` on that one, too;
  otherwise the call goes to the original and the warning stays.
- Every copy is code of its own: the program grows by the size of the routine for every handler.
- `static` variables are not shared between the copies either.
- In `asm` blocks of a copy, `_NAME$x` (the variables of the routine) refers to the variables of the
  copy. A routine whose `asm` block defines a label or an equate cannot be copied: it would exist
  twice. That is an error when a copy is needed.
- An interrupt handler itself cannot have `#copy`.

Rules and notes (general modifiers):

- What an including file sees:

  - from a `.module` file: everything except the names marked `#NOEXPORT`;
  - from a plain file: everything. `#EXPORT` and `#NOEXPORT` have no effect there.
- Code outside of the program (a program loaded later, a separate assembler file, a routine of the operating system) may call
  only routines and read or change only variables with `#KEEP` or `#EXPORT`. The compiler assumes that it sees all uses of the others, also without `-O1`:
  a global variable that only such code reads has no value, and often no place, without one of these modifiers.
- `#RD` and `#WR` are only valid on port declarations (`port` prefix; see "Port Variables"), on port struct definitions and on their fields.
- Modifiers may be combined (e.g., `#KEEP #NOEXPORT`) and are parsed in any order.
- A modifier belongs to **every** name of its declaration: `word i, x #KEEP` keeps `i` and `x`. For only one of them write two declarations.
- A modifier stands at the end of its declaration, in the line where the declaration ends (behind the `}` of a list over several lines). At the
  beginning of a line it still belongs to the declaration above it, not to the one behind it, and the compiler gives a warning.
- `#NOEXPORT` and `#EXPORT` are for global variables, constants, types, `proc` and `func`. A local variable can have `#KEEP`, when only
  assembler code outside of the program uses it or when its values have to be computed although nobody reads them (a measurement of the speed), and [`#ZP` or `#BSS`](#storage-modifiers-zp-and-bss). The parser emits these as `TOK_DECLMOD` tokens and the semantic checks enforce the constraints (see `parser.py` / `sema.py`).

#### Pointer Types

`^` is written between the type and the name, in front of the name (C-style, per-declarator). The same form holds in every
place where a pointer is declared: variables, constants, struct fields, parameters and function results:

```zap
struct Point
    byte x
    Point ^next           ; field: pointer to a struct
end
byte ^ptr                 ; pointer to byte
word ^addr                ; pointer to word
Point ^p                  ; pointer to struct
byte ^p1, ^p2             ; two independent byte pointers
byte ^ptr2, plain         ; ptr2 is a pointer, plain is a plain byte
const byte ^SCREEN = $BC40    ; constant pointer

func byte ^skip(byte ^s)      ; parameter and result
    return s + 1
end
```

A `^` in front of the type (`^byte p`) is an error everywhere: "The '^' of a pointer belongs to its name: write 'byte ^p'".
Messages show the type of a pointer the same way, without the name: `BYTE ^`, `struct 'POINT' ^`.

See [Pointers](#pointers) section for detailed information.

---

## Variables

### Variable Declaration

Basic syntax:

```zap-syntax
[const | static | volatile | port] type [^]name [[size]] [@ address] [= initializer] [#modifiers]
```

### Global Variables

```zap
byte global_x = 0                   ; Global variable
byte screen[40] @$9C40              ; Array at a fixed address
word counter = 0
const byte VERSION = 1              ; Compile-time constant
```

### Local Variables

```zap
proc main()
    byte local_var                  ; Local to main
    byte temp = 0                   ; Local with initialization
    const byte MAX_LOCAL = 100      ; Local constant
    
    ; Use variables here
end
```

### Variable Scope

**Global variables** are visible from all procedures and functions.

**Local variables** are visible only within their procedure/function:

```zap
byte x = 10             ; Global x

proc test1()
    byte x = 20         ; Local x shadows the global one
    x = x + 1           ; Uses local x, not global
end

proc test2()
    x = x + 1           ; Uses global x
end
```

### Fixed-Address Variables

Specify exact memory address for hardware registers or memory-mapped I/O:

```zap
byte SCREEN_DMA @$D400      ; ANTIC DMA control
word DISPLAY_LIST_PTR @$D402
byte PLAYER0_X @$D000       ; Atari GTIA register
```

The address is a [constant expression](#constant-expressions). It can also stand behind the initializer: `byte x = 5 @$0600`.

Fixed-address variables are always preserved (never optimized away) regardless of usage,
and they are always volatile: every read and write in the source is performed (they are
usually hardware registers or locations shared with the OS, e.g. the VBI frame counter).

### Variable Initialization

**Scalar initialization**:

```zap
byte x = 42
word y = 1000
```

**Array initialization** (see [Arrays](#arrays--strings)):

```zap
byte arr[] = {1, 2, 3, 4, 5}
```

**String initialization** (see [Strings](#strings)): an array gets the characters, a pointer the address of the text.

```zap
byte text[] = "Hello"
byte ^message = "Hello"
```

### Uninitialized Variable Detection

The ZAP! compiler performs **definite-assignment analysis** to detect when variables are read before initialization. This catches bugs at compile time:

```zap
proc safe()
    byte x = 0          ; Must initialize
    byte y = x + 10     ; OK: x is initialized
end

proc unsafe()
    byte x              ; Not initialized
    byte y = x + 10     ; ERROR: Use of uninitialized variable 'X'
end
```

As in C, a local variable is known in its own initializer and hides a global variable of the same name there. A `byte`,
`word`, `long` or pointer has no value yet in it: `byte c = c + 1` is an error ("Undefined variable 'C'"), also when a global
`c` exists. An array or a struct counts as initialized, and `@x` reads nothing: `word w = @w` is allowed.

The compiler tracks initialization through control flow:

```zap
func byte example(byte flag)
    byte x
    
    if flag
        x = 10
    else
        x = 20
    end
    
    return x            ; OK: x initialized in all paths
end
```

**Behavior by type and context:**

| Variable without an initializer | Global | Local | Static local |
| --------------------------------- | -------- | ------- | -------------- |
| byte / word / long / pointer | not checked, undefined value | **Compile error** if read before write | **Compile error** (initializer required) |
| array, struct | not checked, undefined value | not checked, undefined value | **Compile error** (initializer required) |

> **Memory is not cleared.** Neither the compiler nor the Atari loader sets variables to zero
> at program start. A variable without an initializer contains whatever was in the memory
> before. Give it an initializer or assign it before the first use.

Additional rules:

- `const` variables, fixed-address (`@addr`) variables, and parameters are always considered initialized.
- FOR loop variables are initialized by the loop start expression.
- **Local arrays** and **local structs** are not checked by definite-assignment analysis (a known limitation).
- Initializers of locals run in the order of the declarations; an initializer may only read what was declared and initialized before it.
- **Static local** variables always require an explicit initializer — `static byte x` without `= value` is a compile error.
- Taking the address (`@`) of a variable does not require it to be initialized.
- An `asm` block that names a local variable (`STA _PROC$NAME`) counts as an assignment to it.
- The value of a `return` is checked like every other expression, also the values in a struct literal.

For complete details on the analysis rules, control flow handling, and limitations, see [Safety Features](ADVANCED_TOPICS.md#safety-features).

### Lifetime of Local Variables

A local variable exists only while its procedure runs. Procedures that never run at the same
time share the memory of their locals, so a value is **not** preserved between two calls. A
variable that must keep its value is declared [`static`](#static---static-local-variables):

```zap
proc counter_increment()
    static byte count = 0   ; Persists between calls
    count = count + 1
    poke(710, count)
end

proc main()
    counter_increment() ; count = 1
    counter_increment() ; count = 2
    counter_increment() ; count = 3
end
```

### Multiple Declarations

Multiple variables of the same base type can be declared on one line. `^` is written per-declarator (C-style), so each variable independently decides whether it is a pointer:

```zap
byte x, y, z           ; Three plain bytes
byte a = 1, b = 2      ; With initialization
byte ^p1, ^p2          ; Two byte pointers
byte ^ptr, plain       ; ptr is a pointer; plain is a plain byte
word ^wp1, ^wp2        ; Two word pointers
Point ^sp1, ^sp2       ; Two pointers-to-struct
byte ^arr1[10], ^arr2[20]  ; Two pointer arrays
```

This mirrors C's `type *name` style: the `^` belongs to the name, not the type, so `byte ^p1, p2` declares `p1` as a pointer and `p2` as a plain byte.
A `^` in front of the type (`^byte p`) is an error, see [Pointer Types](#pointer-types).

### Storage Modifiers: `#ZP` and `#BSS`

By default, the compiler automatically decides where to allocate global and local variables:

- Pointer scalars and frequently-used variables go to **zero-page** (faster access)
- Arrays and structs go to **BSS** (RAM that is not part of the program file and is not cleared)

You can override this automatic placement with `#ZP` or `#BSS` at the end of a declaration (after any initializer):

```zap
byte   fast   = 0  #ZP   ; force into zero-page — even if ZP quota would skip it
word   speed  = 0  #ZP   ; word forced to ZP (2 bytes consumed)
long   tick   = 0  #ZP   ; long forced to ZP (4 bytes consumed)
SPoint pos        #ZP    ; struct forced to ZP (sizeof(SPoint) bytes)
byte   buf[16]    #ZP    ; array forced to ZP (16 bytes consumed)

byte   data[256]  #BSS   ; force into BSS — skip ZP, even if it would normally be promoted
```

Both also work for local variables. Such a variable has a place of its own; other local variables share theirs when they are never needed at the
same time.

**`#ZP`** has highest priority in zero-page allocation — these variables are placed first, before the automatic promotion heuristics run. If the zero-page budget is exhausted, the compiler reports an error pointing to the declaration.

**`#BSS`** prevents a variable from being placed in zero-page under any circumstances, even if the automatic allocator would normally promote it. Useful for large buffers that should never consume precious ZP space.

**Restrictions:**

- `#ZP` and `#BSS` cannot be combined on the same variable
- Neither modifier can be used with `const` (constants have no storage)
- Neither modifier can be used with fixed-address variables (`@ address`)
- Neither modifier can be combined with `port`
- `#BSS` cannot be used on a pointer scalar — pointer dereference on 6502 requires zero-page indirect addressing; if you need a BSS pointer array, that is allowed

**Modifier placement** — the modifier comes after the initializer (or after the declarator if there is no initializer):

```zap
byte x = 42 #ZP       ; correct: modifier after initializer
byte y      #ZP       ; correct: modifier after declarator (no initializer)
```

At the beginning of a line a modifier belongs to the declaration above it. The compiler gives a warning, because it is usually meant for the
declaration behind it:

```zap
byte a
#ZP byte b            ; warning: #ZP holds for a, not for b
```

---

## Operators

### Arithmetic Operators

| Operator | Example | Result | Notes |
| ---------- | --------- | -------- | ------- |
| `+` | `5 + 3` | `8` | Addition (8/16/32-bit) |
| `-` | `5 - 3` | `2` | Subtraction (8/16/32-bit) |
| `*` | `5 * 3` | `15` | Multiplication (8/16/32-bit) |
| `/` | `15 / 3` | `5` | Integer division |
| `%` | `17 % 5` | `2` | Modulo (remainder) |

Behind a value (a name, a number, `)` or `]`) the sign `%` is the operator, also without spaces: `a%10` is the remainder of
a / 10. Anywhere else `%` followed by 0 or 1 begins a binary number: `a + %10` is a + 2, and `a ^ %10` the exclusive or with 2.

```zap
proc arithmetic_example()
    byte a = 10
    byte b = 3
    byte sum = a + b        ; 13
    byte diff = a - b       ; 7
    byte prod = a * b       ; 30
    byte quot = a / b       ; 3
    byte rem = a % b        ; 1
end
```

### Expression Width and Promotion

ZAP evaluates arithmetic at 8, 16 or 32 bits. All values are unsigned.

**Rule.** An expression is evaluated in the width **W = max(width of its target, width of
its widest operand)**. Every operation in it is computed in W bits, modulo 2^W. The result
is then truncated to the target.

- **Operands.** `byte` = 8, `word` and pointers = 16, `long` = 32 bits. A literal counts
  by its value: -128 to 255 → 8, -32768 to 65535 → 16, others → 32. A negative number and the result
  of `~` have ones in all higher bits, whatever W is: `l & ~$0F` clears 4 bits of a `long`.
- **Constant parts** are computed by the compiler without overflow, and the result counts by
  its value: `w = 200 + 100` as well as `if w == 200 + 100` use 300. A constant part with more than 32 bits
  (`l + (1 << 40)`) is an error. See [Constant Expressions](#constant-expressions).
- **Operators.** The rule covers `+ - * / % & | ^ << >>` and unary `-` and `~`.
- **Target.** The target is the variable, array element, struct field, parameter or return
  value that receives the result.
- **Indices.** An array index, the offset of a pointer and the address of `peek()` / `poke()` are addresses in memory, their target has 16 bits: `far[b + 1]` with a `byte` `b`
  of 255 is `far[256]`.
- **Neutral contexts.** An `if` / `while` condition or the operand of
  another expression have no target. There W is just the width of the widest operand.
- **Comparisons.** `==`, `!=`, `<`, `<=`, `>`, `>=` compare in the width of their wider
  side. The narrower side is evaluated in that width.
- **Pointers.** Pointer arithmetic is always 16-bit. The offset is a `byte` or a `word` and
  is scaled by the element size.

**Summary table:**

| Target | Operands | Evaluation Width | Result Behavior |
| -------- | ---------- | ------------------ | ----------------- |
| `byte` | all `byte` | 8-bit | Wraps 0-255 |
| `word` | all `byte` | 16-bit | Carry / borrow kept |
| `long` | all `byte` | 32-bit | Carry / borrow kept |
| `byte` | any `word` | 16-bit | Truncated to low byte |
| `byte` | pointer, address | — | **Error**: use `LOW()` or `HIGH()` |
| `word` | any `word`/pointer | 16-bit | Full 16-bit result |
| `long` | any `word`/pointer | 32-bit | Carry / borrow kept |
| `any` | any `long` | 32-bit | Truncated if target is narrower |

Addition and subtraction are symmetric: a carry (`+`) and a borrow (`-`) both reach the
high bytes.

```zap
byte a = 100
byte b = 200
word w300 = 300
word ^p
byte x
byte arr[256]
word w = a - b          ; $FF9C   (not $009C)
long l = a - b          ; $FFFFFF9C
word s = b + a          ; $012C
word n = -a             ; $FF9C   (unary minus in 16 bits)
word t = b << 1         ; $0190
byte r = a - b          ; $9C     (byte target: 8-bit wrap)
byte q = (b + a) / w300 ; 1       (word operand: 300 / 300, then truncated)
w = (a - b) + 1000      ; 900     (operand of a word expression)
x = arr[a - b + 300]    ; index 200 (16-bit: -100 + 300)
p = p + (a - b)         ; word ^p: moves back by 100 elements
if a + b == w300        ; true    (compared in 16 bits)
    x = 1
end
if a + b > 255          ; false   (byte > byte constant: 8 bits, 300 wraps to 44)
    x = 2
end
```

Because everything is unsigned, a borrow makes a value large rather than negative:
`if a - b < w300` is false (`$FF9C` is not below `300`).

### Comparison Operators

All comparison operators work on `byte`, `word`, and `long` operands. The result is always a `byte` (`0` for false, `1` for true).

| Operator | Example | Meaning |
| ---------- | --------- | --------- |
| `==` | `x == 5` | Equal |
| `!=` | `x != 5` | Not equal |
| `<` | `x < 5` | Less than |
| `>` | `x > 5` | Greater than |
| `<=` | `x <= 5` | Less than or equal |
| `>=` | `x >= 5` | Greater than or equal |

#### Struct equality (`==` and `!=`)

`==` and `!=` also work on **struct values**, provided both operands have the
same size in bytes (the struct types do not need to be identical). The
comparison is a byte-by-byte memory compare. The MEMCMP helper subroutine is
included in the output only when struct comparison is used.

Structs can be up to 255 bytes; the comparison is always exact (all bytes must
match for `==`). Ordering operators (`<`, `>`, `<=`, `>=`) are **not** supported
on struct values.

```zap
struct Point
    byte x
    byte y
end

struct Vec2     ; same size (2 bytes) as Point
    byte dx
    byte dy
end

proc main()
    Point p1 = {3, 7}
    Point p2 = {3, 7}
    Vec2  v = {3, 7}

    if p1 == p2     ; TRUE: same bytes
        ; ...
    end
    if p1 == v      ; TRUE: same size and same byte content
        ; ...
    end
    p2.y = 99
    if p1 != p2     ; TRUE: bytes differ
        ; ...
    end
end
```

```zap
proc comparison_example()
    byte x = 42
    
    if x == 42
        ; x equals 42
    end

    if x > 40 && x < 50
        ; x is between 40 and 50
    end
end
```

### Logical Operators

| Operator | Example | Meaning |
| ---------- | --------- | --------- |
| `&&` | `a && b` | Logical AND (short-circuit) |
| `\|\|` | `a \|\| b` | Logical OR (short-circuit) |
| `!` | `!a` | Logical NOT |

```zap
proc logical_example()
    byte x = 5
    byte y = 10
    
    ; AND operator
    if x > 0 && y > 0
        ; Both conditions true
    end

    ; OR operator
    if x == 5 || y == 5
        ; At least one condition true
    end

    ; NOT operator
    if !(x == 0)
        ; x is not zero
    end
end
```

#### Boolean Representation

ZAP! represents boolean results as **byte** values. The compiler emits `0` for false and `1` for true. When a boolean is used in a word context, it is zero-extended to 16 bits. This keeps logic operations compact while preserving correct behavior in mixed-width expressions.

### Unary Operators

| Operator | Example | Meaning | Result type |
| ---------- | --------- | --------- | ------------- |
| `-` | `-x` | Arithmetic negation | Same as operand (byte/word/long) |
| `!` | `!flag` | Logical NOT (0→1, non-zero→0) | byte |
| `~` | `~mask` | Bitwise NOT | Same as operand (byte/word/long) |
| `@` | `@arr[i]`, `@proc` | Address-of | pointer to the element type; `word` for a routine |

The result type is the type of a standalone expression; with a wider target the operation is
computed in the width of the target (see [Expression Width and Promotion](#expression-width-and-promotion)).

A negative constant (`-5`) and the negation of a variable (`-x`) give the same bit pattern.

`-` and `~` need a number: `-p` and `~p` of a pointer are errors, as in C. `!p` is 1 when the pointer is 0.

```zap
byte x = 5
byte neg_lit = -5       ; literal: byte 251 ($FB) — no runtime subtraction
byte neg_var = -x       ; runtime: 0 - x = 251 ($FB)
word wx = 1000
word wneg = -wx         ; word negation: 64536 ($FC18)
long lx = 100000
long lneg = -lx         ; long negation wraps in 32-bit

byte flag = 1
byte notflag = !flag    ; logical NOT → 0
byte inv = ~flag        ; bitwise NOT → 254 ($FE)
```

> **Note**: Negative constant array indices are not allowed. `arr[-1]` is a compile-time error.
> Behind a pointer they are: `p[-1]` is `(p - 1)^`, the element in front of the one `p` points to.

### Bitwise Operators

Bitwise operators perform bit-level manipulation on numeric values. They work on `byte`, `word`, and `long` operands. The result type matches the widest operand.

| Operator | Example | Meaning |
| ---------- | --------- | --------- |
| `&` | `a & b` | Bitwise AND |
| `\|` | `a \| b` | Bitwise OR |
| `^` | `a ^ b` | Bitwise XOR |
| `~` | `~a` | Bitwise NOT (unary) |
| `<<` | `a << b` | Bitwise Left Shift |
| `>>` | `a >> b` | Bitwise Right Shift |

**Number of bits.** All bits of the count are used, whatever its type is. When the count is as large as the
[width of the expression](#expression-width-and-promotion) (8, 16 or 32) or larger, the result is 0, also for 256 or 65536.
A `byte` is the fastest count; `1 << (w & 7)` with a `word` `w` needs no more code. A negative constant count is an error
("Negative shift count").

```zap
proc bitwise_example()
    byte mask = $0F
    byte value = $FF
    long flags = $FFFF0000

    byte and_result = value & mask     ; $0F - AND operation
    byte or_result = value | mask      ; $FF - OR operation
    byte xor_result = value ^ mask     ; $F0 - XOR operation
    byte not_result = ~value           ; $00 - Bitwise NOT

    ; Bitwise operations on long (32-bit)
    long masked = flags & $00FF0000    ; $00FF0000
    long shifted = flags >> 8          ; $00FFFF00

    ; Common pattern: check if bit is set
    if value & $80
        ; High bit is set
    end

    if flags & $01000000
        ; Bit 24 is set
    end
end
```

### Address-Of Operator (@)

The `@` operator (when used in expressions) gives the 16-bit address of any object in memory. This is distinct from the `@` address specifier used in declarations.

| Example | Address of | Arithmetic |
| --------- | ------------ | ------------ |
| `@var`, `@p` | a variable, also a pointer variable itself | in elements |
| `@arr`, `@arr[i]`, `@m[1]` | an array, an element, a row | in elements |
| `@s.field`, `@sp^.field` | a field | in elements |
| `@p^`, `@pa[i]^` | data behind a pointer: the value of the pointer | in elements |
| `@routine` | a procedure or a function | in bytes |

Indices may be computed (`@arr[i + 1]`, `@points[f(x)].y`) and the object may be reached
through a pointer (`@p[i]`, `@sp^.field`). A named constant or an enum member has no address;
constant arrays and structs have one. `@` is applied after `^`, `[ ]` and `.`: `@p^` is the address of `p^`, the value
behind an address is `(@x)^`.

**Type.** The address can be assigned to a `word` and to a pointer. The address of data remembers the type
of the element: with `word wa[10]`, `@wa + 1` is the address of `wa[1]` (2 bytes further), `(@wa + 1)^` is its
value and `@wa[5] - @wa[2]` is 3. The address of a routine is a plain `word`.

**No code for constant addresses.** An address without a computed index, also with constants added or subtracted, is
an expression for the assembler: `@arr + 5`, `low(@wa[3])`, `@vbi - 1`; so is a place behind a constant pointer (`@SCREEN^.y`)
and the distance of two elements of an array (`@wa[5] - @wa[2]`) or of two variables. It can be used in the data of constant arrays
and structs (in a `byte` the distance of two variables needs `low()`, because only the linker knows whether it fits):

```zap
byte title[20]
byte score[6]

proc draw()
end

proc sound()
end

const word jobs[2] = {@draw, @sound}
const word screens[2] = {@title, @score + 1}
const byte jobs_low[2] = {low(@draw), low(@sound)}
```

The value is known only to the linker, so it cannot be the value of a scalar `const`, an array size or a `case`.

**Routines.** `@on_irq` is used for interrupt vectors and for tables of routines. ZAP has no call through a variable;
an `asm` block can do it:

```zap
word vector

proc blink()
end

proc call_vector()
    asm
        jsr go
        jmp done
    go:
        jmp (_VECTOR)
    done:
    end
end

proc main()
    vector = @blink
    call_vector()
end
```

A routine whose address is used can be called from anywhere: it stays in the program, and its variables, and those of
the routines that it calls, share no memory with others. An interrupt handler needs `#interrupt` in any case.
A local variable with the name of a routine hides the routine.

```zap
byte data = 42
word addr = @data              ; Get address of data

byte arr[] = { 1, 2, 3 }
word elem_addr = @arr[1]       ; Get address of arr[1] (value 2)

struct Point
    byte x
    byte y
end

Point p = { 10, 20 }
word x_addr = @p.x             ; Get address of p.x field
```

The address-of operator is particularly useful for passing variable addresses to assembly code or storing memory locations. In an `asm` block a global variable is called `_NAME` and a local one `_PROC$NAME` (always in upper case):

```zap
byte buffer[256]

proc setup_pointers()
    word buf_addr = @buffer    ; Store buffer address
    
    ; Can pass to assembly routines
    asm
        LDA _SETUP_POINTERS$BUF_ADDR
        STA $CB
        LDA _SETUP_POINTERS$BUF_ADDR+1
        STA $CC
    end
end
```

### Built-in Pseudofunctions

ZAP provides a few compiler built-ins that look like function calls but are handled directly by the compiler. They do not generate real function calls.

#### low(expr) / high(expr)

Extract the low or high byte of a value.

- Accepts any numeric expression (`byte`, `word`, `long`, or pointer).
- Returns a `byte`.
- For `byte` expressions, `high()` returns `0` (the compiler reports a warning); a call in the argument is executed all the same.
- For `long` expressions: `low()` returns byte 0 (the least-significant byte), `high()` returns byte 1.
- Works in constant expressions (e.g., array sizes, addresses, const initializers).
- Works on struct fields, array elements, and dereferenced pointers.

Examples:

```zap
word addr = $1234
byte lo = low(addr)     ; $34
byte hi = high(addr)    ; $12

byte b = 7
byte h = high(b)        ; 0

long n = $12345678
byte n0 = low(n)        ; $78  — byte 0 (lowest)
byte n1 = high(n)       ; $56  — byte 1
```

#### loww(expr) / highw(expr)

Extract the low or high **word** (16-bit half) of a `long` value.

- Accepts a `long` expression only (compile error on `byte` or `word`).
- Returns a `word`: `loww()` returns bits 0–15 (bytes 0-1), `highw()` returns bits 16–31 (bytes 2-3).
- Works in constant expressions.
- Can be combined with `low()`/`high()` to extract any individual byte of a `long`:

| Expression       | Result for `$12345678` |
| ---------------- | ---------------------- |
| `low(n)`         | `$78` — byte 0         |
| `high(n)`        | `$56` — byte 1         |
| `loww(n)`        | `$5678` — bytes 0-1    |
| `highw(n)`       | `$1234` — bytes 2-3    |
| `low(highw(n))`  | `$34` — byte 2         |
| `high(highw(n))` | `$12` — byte 3         |

```zap
long  varL = $12345678
word  varW
byte  varB

varW = highw(varL)      ; varW = $1234
varB = high(varW)       ; varB = $12  (byte 3 of varL)
varB = high(highw(varL)); varB = $12  (same, inline chain)
```

#### sizeof(StructName)

Returns the size of a struct type in bytes.

- Argument must be a struct type name or a variable declared as that struct; a pointer to a struct and an array of structs are errors.
- Returns a `word`.
- Works in constant expressions.

Examples:

```zap
struct Point
    byte x
    byte y
end

const word PT_SIZE = sizeof(Point)
byte buffer[sizeof(Point)]

Point p
word sz = sizeof(p)
```

#### poke(addr, value)

Write a byte value to a memory address. Generates inline code — no function call overhead.

- `addr` is any expression evaluating to a word (the target memory address).
- `value` is any expression evaluating to a byte (the value to write).
- When both `addr` and `value` are constants, generates a direct `LDA #val / STA addr`.
- When `addr` is constant and `value` is variable, generates `STA addr` (absolute store).
- When `addr` is variable, uses indirect addressing via a ZP temporary (a WORD or pointer variable in zero page is used directly).
- The write is always performed, as for a `volatile` variable.
- `poke()` writes to any address and is not checked against constants: a named constant can
  give the address of a hardware register, and even the address of constant data is accepted.

```zap
const word AUDC1 = $D201    ; address of a POKEY register

POKE($D020, 0)              ; write 0 to address $D020
POKE(screen + offset, 255)  ; computed address
POKE(AUDC1, $A8)            ; STA $D201
```

#### peek(addr)

Read a byte value from a memory address. Returns a `byte`.

- `addr` is any expression evaluating to a word (the source memory address).
- When `addr` is a constant, generates a direct `LDA addr` (absolute load).
- When `addr` is variable, uses indirect addressing via a ZP temporary (a WORD or pointer variable in zero page is used directly).
- The read is always performed: two `PEEK` calls in a row read the address twice.

```zap
byte val = PEEK($D01F)          ; read joystick register
byte ch  = PEEK(screen + pos)   ; read from computed address
if PEEK($D20F) & $04            ; check keyboard status
    ; key pressed
end
```

> **Note**: POKE/PEEK are compiler built-in keywords. They cannot be redefined as user procedures or functions. Their names are case-insensitive (POKE, Poke, poke all work).

### Operator Precedence

From lowest to highest (the same order as in C):

1. `||` (Logical OR)
2. `&&` (Logical AND)
3. `|` (Bitwise OR)
4. `^` (Bitwise XOR)
5. `&` (Bitwise AND)
6. `==`, `!=`, `<`, `>`, `<=`, `>=` (Comparison)
7. `<<`, `>>` (Bitwise Shift)
8. `+`, `-` (Addition, Subtraction)
9. `*`, `/`, `%` (Multiplication, Division, Modulo)
10. `-`, `!`, `~`, `@` (Unary, also several of them: `!!x`)
11. `[]`, `.`, `^`, `()` (Element, field, dereference, call)
12. Primary (literals, variables, parentheses)

Operators of the same level are computed from left to right: `10 - 3 - 2` is 5.

> **Note**: A comparison binds tighter than `&`, `^` and `|`: `a & 1 == 0` means
> `a & (1 == 0)`. Write `(a & 1) == 0`.
>
> **Note**: After a name, `^` followed by `-` is a dereference: `p ^ -1` means `p^ - 1`, and so is `(5) ^ -1`.
> For XOR write `p ^ (-1)`. Only behind a number literal `^` is always the XOR: `5 ^ -1`.

```zap
proc precedence_example()
    byte a = 1, b = 0, c = 1
    byte result
    
    ; Standard precedence
    result = 2 + 3 * 4      ; 14 (multiply first)
    result = (2 + 3) * 4    ; 20 (parentheses first)
    
    ; Logical precedence
    if a && b || c          ; (a && b) || c = true
    end
    
    ; Bitwise precedence
    result = 5 & 3 | 1      ; ((5 & 3) | 1) = (1 | 1) = 1
end
```

### Order of Evaluation

As in C, it is **not defined** in which order these parts are evaluated:

- the operands of an operator: `f() + g()`, `n + f()`
- the arguments of a call: `show(n, f())`
- the values of a list: `{n, f()}`
- the target and the right side of an assignment: `a[i] = f()`, `a[i] += f()`

It matters only when one part calls a function that changes what another part reads, or when both read a hardware register.
The result does not depend on the options (`-O1`, `-6502`), but another version of the compiler can take another order. Write
such a program with several statements:

```zap
byte n = 1

func byte next()
    n += 1
    return n
end

proc order()
    byte x
    x = n + next()          ; 3 or 4
    x = n                   ; the old value ...
    x += next()             ; ... and then the new one
end
```

Defined is:

- `&&` and `||` begin with the left side. The right side is evaluated only when the left one does not decide the result.
- All arguments are evaluated before the routine is called, also when an argument calls the same routine: `add(a, add(b, 3))`.
- All values of a [struct literal](#struct-literals) are evaluated before the target changes: `p = {p.y, p.x}` exchanges the fields.
- A statement is finished, with all its calls, before the next one begins. Initial values are assigned in the order of the
  declarations.

### Compound Assignment Operators

ZAP supports C-style compound assignment. `lhs op= expr` has the value of `lhs = lhs op expr`, but
the target `lhs` is evaluated only once, like in C:

- `a[f()] += 1` calls `f()` once; `a[f()] = a[f()] + 1` calls it twice.
- `a[i] += g()` reads and writes the same element, also when `g()` changes `i`. The same holds for pointers
  (`p^ += g()`).
- A `volatile` variable or `peek()` in an index is read once.

| Operator     | Equivalent to   | Types                                 |
| ------------ | --------------- | ------------------------------------- |
| `x += expr`  | `x = x + expr`  | byte, word, long, pointer (`+=` only) |
| `x -= expr`  | `x = x - expr`  | byte, word, long, pointer (`-=` only) |
| `x *= expr`  | `x = x * expr`  | byte, word, long                      |
| `x /= expr`  | `x = x / expr`  | byte, word, long                      |
| `x %= expr`  | `x = x % expr`  | byte, word, long                      |
| `x &= expr`  | `x = x & expr`  | byte, word, long                      |
| `x \|= expr` | `x = x \| expr` | byte, word, long                      |
| `x ^= expr`  | `x = x ^ expr`  | byte, word, long                      |
| `x <<= expr` | `x = x << expr` | byte, word, long                      |
| `x >>= expr` | `x = x >> expr` | byte, word, long                      |

A pointer is moved by a number of elements: `p -= q` with two pointers is an error, as in C. Their distance is `p - q`.

All lvalue forms are supported on the left-hand side: plain variables, array elements,
struct fields, and pointer dereferences.

```zap
proc compound_assign_example()
    byte b = 10
    word w = 1000
    long l = 65536
    byte arr[4] = {1, 2, 3, 4}
    byte ^ptr = @arr

    b += 5          ; b = 15
    b *= 2          ; b = 30
    b >>= 1         ; b = 15

    w += 256        ; w = 1256
    w &= $00FF      ; w = 232 ($E8)

    l <<= 1         ; l = 131072
    l -= 1          ; l = 131071

    arr[1] += 10    ; arr[1] = 12

    ptr += 2        ; advance pointer by 2 elements
end
```

---

## Control Flow

### if-else Statement

```zap
proc if_example()
    byte x = 5

    ; Simple if
    if x == 5
        ; This executes
    end

    ; if-else
    if x > 10
        ; x is greater than 10
    else
        ; x is 10 or less
    end

    ; Nested if
    if x > 0
        if x < 100
            ; x is between 0 and 100
        end
    end

    ; if-elseif-else chain
    if x == 1
        ; handle case 1
    elseif x == 2
        ; handle case 2
    elseif x == 3
        ; handle case 3
    else
        ; handle all other cases
    end
end
```

The `elseif` keyword chains multiple conditions without nesting. Any number of `elseif` branches may appear between `if` and the optional `else`. Each condition is tested in order; the first true branch executes and the rest are skipped.

### switch Statement

The `switch` statement selects a code block to execute based on the value of an expression. It supports `case` labels for specific values and an optional `default` label.

**Syntax:**

```zap-syntax
switch expression
    case value1
        statements
        break
    case value2
    case value3
        statements          ; for value2 and value3
        break
    default
        statements
end
```

**Key Features:**

1. **Expression Type**: The switch expression can be a `byte`, `word`, `long` or pointer value: a variable, an array element, a struct field, a dereference (`p^`) or any other expression. An array name or a whole struct is rejected.
2. **Case Labels**: Any [constant expression](#constant-expressions): `case 5`, `case MAX - 1`, `case 1 << 3`, `case Color.RED`, `case SIZEOF(Point)`. The value must fit into the type of the switch expression (of `switch K` with a `const word K` a `word`, whatever its value is). Variables and function calls are not allowed, and two labels with the same value are an error. Several labels written one below the other share the body that follows them.
3. **Fall-through**: ZAP! `switch` statements have **C-like fall-through behavior**. If a `case` block does not end with `break`, execution continues into the next `case` block.
4. **Default**: The `default` block executes if no case matches. It is optional and can appear only once.
5. **Break**: The `break` statement exits the `switch` structure.
6. **Continue**: The `continue` statement inside a `switch` is **not** a switch operation — it targets the nearest *enclosing loop* and jumps to its next iteration. This lets you skip the rest of the current loop iteration from inside a switch case.
7. **One-time dispatch**: The switch expression is evaluated once before any case body runs. Modifying the switch variable inside a case body does not cause a different case to be selected.

**Example with Break (No Fall-through):**

```zap
byte x = 1

switch x
    case 1
        x = 10
        break       ; Exit switch
    case 2
        x = 20
        break       ; Exit switch
    default
        x = 0
end
; Result: x is 10
```

**Example with Fall-through:**

```zap
byte x = 1
byte y = 0

switch x
    case 1
        y = 1       ; No break, falls through to case 2
    case 2
        y = 2       ; Executes if x is 1 OR 2
        break
    default
        y = 0
end
; Result: If x is 1, y becomes 2.
```

**Example with several labels for one body:**

```zap
byte PLAYF4 @712
const byte COLOR_RED1 = $22

proc print_char(byte ch)
    switch ch
        case 13
            putchar(10)   ; CRLF
            putchar(13)
            break
        case 8
            putchar(8)    ; Backspace
            putchar(32)   ; Space to clear character
            putchar(8)    ; Move back again
            break
        case 'a'
        case 'b'
        case 'c'
            PLAYF4 = COLOR_RED1 + (ch - 'a') * 2
            break
        default
            putchar(ch)
            break
    end
end
```

**Example without `default` (no match → continues normally):**

```zap
byte x = 7
byte hit = 0

switch x
    case 1
        hit = 1
        break
    case 2
        hit = 2
        break
end
; x is 7, no case matches, no default → hit stays 0
; Execution continues here normally
```

When no case matches and there is no `default`, the entire switch body is skipped and execution resumes at the statement after `end`.
A `switch` without any `case` or `default` is possible as well: its expression is evaluated, nothing else happens.

**Variable mutation inside a case body:**

The switch expression is evaluated **once** before any case body runs. All case comparisons (the dispatch table) are resolved at that point. Modifying the switch variable inside a case body has no effect on which case was selected:

```zap
byte var = 1

switch var
    case 1
        var = 2         ; changes var, but dispatch already matched case 1
        break           ; exits switch — case 2 is NOT executed
    case 2
        ; This does NOT run, even though var is now 2.
        ; The dispatch already chose case 1 before this body ran.
end
; var is 2 here (modification is retained after the switch)
```

Fall-through is sequential code flow, **not** a re-evaluation of the dispatch. If `case 1` falls through (no `break`) into `case 2`, `case 2`'s body runs because the code is physically next — not because the variable's new value matches `case 2`:

```zap
byte var = 1
byte cnt = 0

switch var
    case 1
        var = 2         ; modifies var
        cnt = cnt + 1   ; cnt = 1
    case 2              ; reached by FALL-THROUGH (no break above)
        cnt = cnt + 1   ; cnt = 2 — not because var == 2
        break
end
; cnt is 2
```

**`continue` inside `switch`:** When a `switch` is nested inside a loop, `continue` inside a `case` body skips the rest of the **current loop iteration** — not a switch operation. The `switch` itself has no concept of "next case"; only `break` exits it.

```zap
proc continue_in_switch()
    byte i = 0
    byte cnt = 0

    while i < 5
        i = i + 1
        switch i
            case 3
                continue    ; skip cnt++ for i==3; jumps to while condition check
        end
        cnt = cnt + 1   ; runs for i=1,2,4,5 — skipped when i==3
    end
    ; cnt == 4
end
```

### while Loop

```zap
proc while_example()
    byte count = 0
    byte x = 0
    
    while count < 10
        count = count + 1
    end
    
    ; Loop with break
    while 1         ; Infinite loop
        x = x + 1
        if x == 100
            break   ; Exit loop
        end
    end
end
```

### repeat-until Loop

`repeat` always runs the body at least once, then evaluates the condition at the end. The loop stops when the condition is true.

```zap
proc repeat_example()
    byte count = 0

    repeat
        count = count + 1
    until count == 5
end
```

`break` exits the loop immediately. `continue` skips the rest of the body and **jumps directly to the `until`-condition** (not back to the top of the body):

```zap
proc repeat_break_continue()
    byte i = 0
    byte j = 0
    byte cnt = 0

    ; break: stop early before condition is reached
    repeat
        i = i + 1
        if i == 3
            break           ; exits loop; i stays 3, not 10
        end
    until i == 10

    ; continue: jump to the until-condition, skipping code below it
    repeat
        j = j + 1
        if j == 2
            continue        ; skips cnt++ and re-evaluates until j==4
        end
        cnt = cnt + 1       ; runs on j=1,3,4 but NOT j=2
    until j == 4
    ; result: cnt == 3 (not 4), j == 4
end
```

**Note:** `break` and `continue` inside nested loops always target the **innermost** enclosing loop. A `break` inside a `while` nested in a `repeat` exits the `while` only; the `repeat` keeps running.

### for Loop

```zap
proc for_example()
    byte i
    
    ; Basic for loop
    for i = 0 to 9
        ; Execute 9 times (0-8)
    end
    
    ; For loop with step
    for i = 0 to 100 step 10
        ; i = 0, 10, 20, ..., 90
    end
    
    ; Descending: constant negative step
    for i = 10 to 0 step -1
        ; i = 10, 9, 8, ..., 1
    end

    ; With break
    for i = 0 to 255
        if i == 128
            break
        end
    end
end
```

**Semantics:** The `to` bound is exclusive (C-like). With a positive step the loop runs
while `i < end`. With a constant negative step it runs while `i > end`. A step held in a
variable is always treated as positive, and so are `~n` and a quotient like `-9 / 2` (they are numbers without a sign). A constant step of 0 is an error ("FOR step cannot
be 0"); a step in a variable is not checked: with the value 0 the loop does not end. The `to` bound and the step are evaluated once,
before the first iteration and after the start is assigned (`for i = 1 to i + 3` runs to 4): changing the bound or step variable inside the loop does not
change the number of passes. The loop variable must not wrap around past 0 or past its
maximum: `for i = 250 to 255 step 10` with a `byte` `i` does not stop, and neither does
`for i = 0 to 256` (use a `word` variable for 256 iterations). When the bounds are constants
and the body contains no `break` or `return`, the compiler reports a warning.
Behind the loop the variable has the value that ended it, or that of the pass with the `break`: after `for i = 0 to 10 step 3` it
is 12. A change of the variable in the body has an effect on the following passes.
To include a specific last value, set `to` one step past it (e.g., `for i = 0 to 10` includes 9 with step 1; `for i = 0 to 110 step 10` includes 100).

**Data types:** The loop variable may be `byte`, `word`, `long`, or a pointer; the name of an array or a struct is an error. The `to` bound and `step` are widened to match the loop variable type. The step is a number, also for a pointer (it moves by elements; the step is a `byte` or a `word` then, as in `p + n`); the bound is compared with the variable like in `<`: an address only with a pointer or a `word`.

**LONG bounds:** The loop variable, `to`-bound, and `step` may all be `long`. The compiler allocates 4-byte temporaries for the bounds automatically.

```zap
proc long_for_example()
    long i
    long start_val = 65536       ; Above word range
    long end_val   = 65540

    for i = start_val to end_val step 1
        ; Iterates 4 times: i = 65536, 65537, 65538, 65539
    end
end
```

**Expression bounds and variable step:** Both the `to` bound and the `step` may be runtime expressions or variables, not just constants.

```zap
proc expr_bounds_example()
    byte i
    byte a = 2
    byte b = 5
    word w
    word ws = 5

    ; Bounds from compound expressions
    for i = a + 1 to b * 2     ; start=3, end=10, runs 7 times
        ; i = 3, 4, 5, 6, 7, 8, 9
    end

    ; Step from a variable (general path)
    for w = 0 to 20 step ws    ; ws=5, runs 4 times
        ; w = 0, 5, 10, 15
    end
end
```

**Pointer as loop variable:** A pointer variable can be used as the loop variable to iterate over memory addresses.

```zap
proc pointer_loop_example()
    byte arr[4]
    byte ^ptr

    ; ptr iterates over arr[0]..arr[3] addresses
    for ptr = @arr[0] to @arr[0] + 4
        ptr^ = 1           ; Write 1 to each element
    end
    ; arr is now [1, 1, 1, 1]
end
```

**Dereferenced pointer as end bound:** A dereferenced pointer (`ptr^`) may appear in the `to` expression.

```zap
proc deref_end_example()
    byte target = 6
    byte ^ptr = @target     ; ptr points to target (= 6)
    byte i
    byte cnt = 0

    for i = 0 to ptr^       ; end = *ptr = 6, runs 6 times
        cnt = cnt + 1        ; i = 0, 1, 2, 3, 4, 5
    end
    ; cnt == 6
end
```

### break Statement

Exits the nearest enclosing loop (`while`, `for`, `repeat-until`) or `switch`. When loops are nested, `break` exits only the innermost one.

```zap
proc break_example()
    word x = 0
    byte i
    byte k = 0

    ; In while loop
    while x < 1000
        x = x + 1
        if x == 500
            break
        end
    end

    ; In for loop
    for i = 0 to 255
        if i == 50
            break
        end
    end

    ; In repeat-until loop
    repeat
        k = k + 1
        if k == 3
            break       ; exits loop; k stays 3, not 10
        end
    until k == 10
end
```

### continue Statement

Skips the remainder of the current loop body and moves to the **next iteration**:

- In `while`: jumps back to the loop condition check.
- In `for`: performs the step (`i = i + step`) and then the condition check, like C.
- In `repeat-until`: jumps directly to the `until`-condition (not back to the body start).

When loops are nested, `continue` affects only the **innermost** enclosing loop.

```zap
proc continue_example()
    byte i = 0
    byte sum = 0
    byte j = 0
    byte cnt = 0

    ; In while loop: skip even numbers
    while i < 10
        i = i + 1
        if (i & 1) == 0     ; parentheses: & binds weaker than ==
            continue        ; skip even i — jumps back to while condition
        end
        sum = sum + i       ; only odd i values accumulated
    end

    ; In for loop: continue performs the step, then the condition check
    for i = 1 to 10
        if i % 3 == 0
            continue        ; i = 3, 6, 9 are skipped; the loop goes on with i + 1
        end
        sum = sum + i
    end

    ; In repeat-until: continue jumps to until-condition
    repeat
        j = j + 1
        if j == 2
            continue        ; jumps to [until j == 5], skipping cnt++
        end
        cnt = cnt + 1
    until j == 5
    ; cnt == 4 (j=1,3,4,5 each hit cnt++; j=2 was skipped)
end
```

### Zero/Non-Zero Evaluation

In conditional statements (`if`, `while`, `repeat-until`), the condition expression evaluates as:

- **Zero** - False
- **Non-zero** - True

This rule applies to **all integer types** (`byte`, `word`, and `long`) and to **pointers**: the address 0 is false. It is the same for
the operands of `!`, `&&` and `||`, so a pointer can be tested before it is used:

```zap
struct Node
    byte value
    Node ^next
end

func byte has_two(Node ^list)
    return list && list^.next       ; the right side is only read when list is not 0
end
```

```zap
proc zero_evaluation()
    byte x = 0
    byte y = 1

    if x              ; False (x is 0)
    end

    if y              ; True (y is non-zero)
    end

    if 0              ; False
    else
        ; This executes
    end

    if 1              ; True
        ; This executes
    end
end
```

#### LONG (32-bit) Truthiness

For `long` variables, **all four bytes are tested together**: the compiler OR-s all four bytes of the value and checks whether the result is non-zero. This means a `long` value like `65536` (`$00010000`) correctly evaluates as **True**, even though its low byte is `0`.

```zap
proc long_truthiness()
    long counter = 65536    ; Value in bytes 2-3 only, low bytes are 0
    long flags = $03000000  ; Only byte 3 is set

    if counter              ; True — upper bytes are non-zero
        ; This executes
    end

    while counter           ; Loops while any of the 4 bytes is non-zero
        counter = counter - 1
    end

    repeat
        flags = flags - $01000000
    until !flags            ; Stops when all 4 bytes become zero
end
```

> **Note:** Without the 4-byte OR test, a `long` value of `65536` would appear `False` because its low byte is `0`. ZAP! handles this correctly for all control-flow statements.

---

## Procedures & Functions

### Procedures

Procedures are blocks of code that perform actions but don't return values.

```zap
proc procedure_name()
    ; Procedure body
end

proc procedure_with_params(byte x, word y)
    ; Use parameters
end

proc main()
    procedure_name()            ; Call without params
    procedure_with_params(5, 1000)  ; Call with params
end
```

### Functions

Functions return values to their caller.

```zap
func byte add_one(byte x)
    return x + 1
end

func word multiply(byte a, byte b)
    return a * b
end

proc main()
    byte result = add_one(10)   ; result = 11
    word prod = multiply(5, 6)  ; prod = 30
end
```

### Parameters

```zap
proc three_params(byte x, word y, byte c)
    ; Use x, y, c
end

; Parameters are procedure locals
proc param_example(byte value)
    byte value      ; ERROR: Duplicate local 'VALUE' in procedure
end

; But you can declare other locals
proc param_with_locals(byte value)
    byte temp = 0   ; OK: different name
end
```

A parameter `byte a[]` is the same as `byte ^a`: the address of the array is passed, not a copy of it. With `const` in front of the
type the routine cannot assign the parameter:

```zap
byte table[3] = {7, 8, 9}

func word sum(byte values[], const byte count)
    word total = 0
    byte i
    for i = 0 to count
        total += values[i]
    end
    return total
end

proc main()
    word s = sum(table, 3)  ; 24
end
```

### Argument Width Rules

Arguments must match or be narrower than the declared parameter type. Passing a wider type is a compile-time error to prevent silent data truncation; a pointer parameter has 16 bits like a `word`, so a `long` is too wide for it. Use explicit narrowing functions to convert:

```zap
proc draw(byte x, byte y)
end

word wx = $1234
long lx = $12345678

proc main()
    ; Valid — same width or narrower
    draw(10, 20)             ; constants fit in BYTE — OK
    draw(LOW(wx), HIGH(wx))  ; explicit narrowing — OK

    ; Invalid — wider than parameter
    draw(wx, 20)             ; ERROR: cannot pass WORD to BYTE
    draw(lx, 20)             ; ERROR: cannot pass LONG to BYTE
end
```

**Narrowing functions:**

| From | To | Use |
| ------ | ---- | ----- |
| WORD | BYTE | `LOW(expr)` or `HIGH(expr)` |
| LONG | WORD | `LOWW(expr)` or `HIGHW(expr)` |
| LONG | BYTE | `LOW(LOWW(expr))`, `HIGH(LOWW(expr))`, etc. |

**Exception:** Constant expressions that fit in the parameter's range are accepted without narrowing (e.g., `255` for BYTE, `65535` for WORD, `SIZEOF(Point)` or a `const word` with the value 5 for BYTE).

### Default Parameters

Parameters can have default values. Parameters with defaults must follow all required parameters:

```zap
proc draw(byte x, byte y, byte color = 1)
    ; color defaults to 1 if omitted
end

func byte clamp(byte val, byte lo = 0, byte hi = 255)
    if val < lo
        return lo
    end
    if val > hi
        return hi
    end
    return val
end

proc main()
    byte r = clamp(50)          ; lo=0, hi=255
    byte s = clamp(50, 10)      ; lo=10, hi=255
    byte t = clamp(50, 10, 100) ; lo=10, hi=100

    draw(10, 20)        ; color = 1 (default)
    draw(10, 20, 3)     ; color = 3
end
```

A default value is any expression that is valid as an argument: a constant, a global variable,
a function call, an address. It is evaluated for every call that omits the argument, and its
names always belong to the global scope, even when the caller has a local variable of the same
name. It cannot call its own function without the argument: the value would depend on itself.

```zap
const byte WIDTH = 40
byte color = 7

func byte next_color(byte c)
    return (c + 1) & 15
end

proc line(byte length = WIDTH - 1, byte col = next_color(color))
    ; ...
end
```

### Skipping Arguments

When calling a procedure or function with default parameters, you can skip individual arguments by leaving them empty between commas. The skipped parameter uses its default value:

```zap
proc setup(byte mode = 0, byte speed = 5, byte flags = $FF)
    ; ...
end

proc main()
    setup(1,,3)     ; mode=1, speed=5 (default), flags=3
    setup(,2)       ; mode=0 (default), speed=2, flags=$FF (default)
    setup(,,7)      ; mode=0 (default), speed=5 (default), flags=7
    setup(1,,,)     ; ERROR: more commas than parameters
end
```

The same syntax works for function calls in expressions:

```zap
func byte calc(byte a = 10, byte b = 20, byte c = 30)
    return a + b + c
end

proc main()
    byte r = calc(1,,3)  ; a=1, b=20 (default), c=3 → 24
end
```

**Rules:**

- A skipped argument must have a corresponding default value in the declaration.
- Trailing arguments with defaults can simply be omitted (no trailing commas needed).

### Local Variables

```zap
proc with_locals()
    byte x          ; Local variable
    byte y = 10     ; Local with initializer
    word counter = 0
    
    ; Use locals
    x = y + 1
    counter = counter + 1
end
```

### Return Statement

In procedures (returns to caller; a value is an error):

```zap
proc early_exit(byte x)
    if x == 0
        return      ; Exit early
    end
    
    ; More code
end
```

In functions (required, must have value):

```zap
func byte get_value()
    byte x = 42
    return x
end

func word calculate(byte a, byte b)
    return a + b
end
```

#### Return Type Validation

The compiler checks that the return expression is compatible with the declared return type:

- **Scalar widening** (BYTE → WORD, BYTE → LONG, WORD → LONG): allowed — zero-extended automatically.
- **Scalar narrowing** (WORD → BYTE, LONG → BYTE, LONG → WORD): allowed — truncated to lower bytes.
- **Pointer ↔ WORD**: pointers are 2-byte values and are fully compatible with WORD. A `func word` may return a pointer, and a `func byte ^name()` may return a word value. A `func byte` cannot return a pointer or an address.
- **Struct return**: the returned expression must be the exact same struct type, or a struct literal `{…}`. Returning a different struct type is an error. The same holds for assignments, arguments and initial values.
- **Struct ↔ scalar mismatch**: returning a struct where a scalar is expected (or vice versa) is an error.
- **Missing expression**: `return` without an expression in a function is an error.
- **Constant range check**: if the return expression is a compile-time constant, it must fit in the declared type (e.g., returning 256 from a `func byte` is an error). Negative constants down to -128 (`byte`) or -32768 (`word`) are allowed.

```zap
struct Point
    byte x
    byte y
end

; These are compile-time errors:
func byte bad_struct()
    Point p
    return p            ; error: expected BYTE, got struct 'POINT'
end

func Point bad_scalar()
    return 42           ; error: expected struct 'POINT', got BYTE
end

func byte bad_range()
    return $0100        ; error: 256 does not fit in BYTE (0-255)
end

func byte bad_empty()
    return              ; error: RETURN in function must have an expression
end
```

### Parameter Passing

Parameters are passed by value (copies created):

```zap
proc modify(byte x)
    x = 0           ; Modifies local copy only
end

proc main()
    byte value = 42
    modify(value)
    ; value still 42 - not affected by modify
end
```

#### Register Calling Convention (PROC/FUNC)

ZAP uses a lightweight register convention for the first parameters, with the rest passed via parameter globals.

- **1 BYTE parameter**: passed in `A`
- **1 WORD parameter**: passed in `A`/`X` (low in `A`, high in `X`)
- **2 BYTE parameters**: passed in `A`/`X` (param0 in `A`, param1 in `X`)
- **3 BYTE parameters**: passed in `A`/`X`/`Y` (param0 in `A`, param1 in `X`, param2 in `Y`)
- **WORD + BYTE (first two parameters)**: WORD in `A`/`X`, BYTE in `Y`
- **More parameters**: first parameters follow the rules above; remaining parameters are stored directly into the memory of the parameter (`_PROC$PARAM`). `long` and struct parameters are always passed this way.

At function/procedure entry, register-passed values are stored into the usual parameter locals so existing code sees the same variables. With `-O1` such a store may be omitted when the parameter local is never read afterwards (the value is used directly from the register); `asm` blocks and `@param` always see the stored parameter.

#### Return Values

- **BYTE return**: `A`
- **WORD and pointer return**: `A`/`X` (low in `A`, high in `X`)
- **LONG return**: `__MATH0` … `__MATH0+3` (zero page)
- **Struct return**: in a buffer of the function; its address is in `A`/`X`

When used in a wider context, BYTE results are zero-extended to WORD (reg. X) by the caller as needed.

#### Deep Copy Semantics

A struct value can be copied from any place to any place: variable, array element, field,
pointed-to struct, const struct, function result. The same holds for struct arguments and
for the comparison with `==` / `!=`.

```zap
struct Enemy
    byte x
    byte health
end

const Enemy template = {10, 100}
Enemy enemies[5]
Enemy ^p = @enemies[1]
byte i = 2

func Enemy make_enemy(byte x)
    Enemy e = {x, 50}
    return e
end

proc main()
    enemies[i] = template          ; element = const struct
    p^ = enemies[i]                ; pointed-to struct = element
    enemies[0] = make_enemy(3)     ; element = function result
    if enemies[i] == p^
        ; all bytes are equal
    end
end
```

Assigning one pointer to another (`p = q`) copies only the address.

ZAP passes parameters **by value**. This means the callee receives its **own copy** of the argument.

- **Scalars (byte/word/long)**: copied by value.
- **Structs**: the entire struct is copied (byte-for-byte). Changes inside the callee do not affect the caller.
- **Pointers**: the pointer value (address) is copied, **not** the data it points to. Dereferencing the pointer can modify the original data.
- **Arrays/strings**: there is no automatic deep copy. To work on array data, pass a pointer (and size if needed).

Example: struct copy vs pointer access

```zap
struct Point
    byte x
    byte y
end

proc move_local(Point p)
    p.x = p.x + 1      ; Modifies local copy only
end

proc move_in_place(Point ^p)
    p^.x = p^.x + 1    ; Modifies caller's struct via pointer
end

proc main()
    Point a = { 10, 20 }
    move_local(a)
    ; a still {10, 20}
    move_in_place(@a)
    ; a now {11, 20}
end
```

#### Struct Literals

A struct literal `{ … }` is a list with a value for every field. It can be assigned to every place that holds a struct, be an argument or a result:

```zap
struct Spot
    byte x
    byte y
end

Spot here = {1, 2}
Spot spots[10]

func Spot corner(byte n)
    return {n, n + 1}
end

proc assign(byte i, Spot ^p)
    here = {here.y, here.x}         ; exchanges the fields: all values are evaluated first
    spots[i] = {i, 0}               ; an element
    p^ = {p^.x + 1, p^.y + 1}       ; behind a pointer
end
```

#### Struct Literals as Call Arguments

You can pass a struct literal directly to a `proc` or `func` parameter that expects a struct value. The literal is copied into the parameter storage before the call.

```zap
struct Pair
    byte x
    byte y
end

struct WPair
    word wx
    word wy
end

struct Nested
    byte tag
    Pair p
end

func byte add_pair(Pair p)
    return p.x + p.y
end

func word add_wpair(WPair p)
    return p.wx + p.wy
end

func byte nested_sum(Nested n)
    return n.tag + n.p.x + n.p.y
end

proc main()
    byte a = add_pair({10, 20})         ; byte struct literal → a = 30
    word b = add_wpair({300, 400})      ; word struct literal → b = 700
    byte c = nested_sum({1, {10, 20}})  ; nested struct literal → c = 31

    ; struct literal can appear inline in any expression
    if add_pair({3, 4}) == 7
        ; ...
    end
end
```

Notes:

- The literal values must correspond to the struct fields in declaration order.
- Each value is evaluated like the right side of an assignment to its field: `{b1 + b2, 5}` keeps the carry when the first field is a `word`.
- Nested struct fields use a nested literal `{outer_field, {inner_field, ...}}`.
- For in-place updates, pass a pointer (`Pair ^`) instead.
- When a later argument calls the same routine, a struct argument waits on the stack of the processor. This is limited to structs with up
  to 64 bytes; for a longer one store the result of the inner call in a variable first.

### Recursive Calls

Procedures can call themselves:

```zap
proc countdown(byte n)
    putchar(n + 48)     ; Print digit
    
    if n > 0
        countdown(n - 1)
    end
end

proc main()
    countdown(5)    ; Prints: 5 4 3 2 1 0
end
```

Note: parameters and local variables are not stored on the stack, so recursive calls overwrite them, and what they contain behind the call is not defined; true recursion is not supported. The example works because `n` is not needed after the recursive call. When a variable is still needed (`return n * fac(n - 1)`), the compiler reports a warning.

All arguments are evaluated before a parameter changes, so they can use each other's parameters:

```zap
func word gcd(word a, word b)
    if b == 0
        return a
    end
    return gcd(b, a % b)
end
```

---

## Arrays & Strings

### Array Declaration

```zap
byte arr1[10]                   ; Array of 10 bytes, uninitialized
word arr3[5]                    ; Array of 5 words
long arr5[3]                    ; Array of 3 longs
const byte arr4[] = {1, 2, 3}   ; Constant array (cannot modify)
```

### Array Initialization

```zap
; With initializer list (the size is the number of values)
byte values[] = {1, 2, 3, 4, 5}
byte values_count = 5

; With specified size: the number of values must be the same
byte data[3] = {255, 0, 127}

; Values may be computed (for globals at program start)
word doubled[2] = {values_count * 2, 300 + 5}

; Word arrays
word addresses[] = {$2000, $3000, $4000}

; Constant arrays
const byte default_levels[] = {1, 2, 3, 4}
```

### Array Subscripting

```zap
proc array_example()
    byte arr[5] = {10, 20, 30, 40, 50}
    byte i
    byte value
    
    ; Read from array
    value = arr[0]      ; value = 10
    value = arr[2]      ; value = 30
    
    ; Write to array (not allowed for const arrays)
    arr[1] = 99
    
    ; Dynamic subscripts
    for i = 0 to 4
        arr[i] = i * 10
    end
end
```

**Index type**: An index is a `byte` or a `word`. The type decides how the address is computed:

- `byte`: an 8-bit offset in an index register when the whole array has at most 256 bytes;
- `word`: always counts with all 16 bits, also for a small array. `arr[low(w)]` gives the faster 8-bit offset.

Anything else is an error: a `long` value (the address space has 16 bits, use `loww()`), a pointer, a struct.
The value of a constant decides, not the type it was declared with: with `const long N = 5`, `arr[N]` is correct.
The same holds for the subscript of a pointer, `p[i]`, and for the offset in `p + i`. No runtime bounds check is performed.

```zap
byte arr[10]

proc index_types()
    long l = 3
    byte b
    b = arr[loww(l)]            ; not arr[l]
end
```

### Array Assignment

`a = b` copies all elements of an array variable into another one. Both must have the same type of elements (`byte`, `word`, `long` or a
pointer to them) and the same number of them. Nothing else can be assigned to the name of an array, to a row or to an array field;
arrays of structs are copied [element by element](#struct-arrays).

```zap
byte work[4], saved[4] = {1, 2, 3, 4}

proc restore()
    work = saved            ; 4 bytes
    ; work = 0              ; ERROR: Cannot assign to an array
end
```

### Array Address-Of Operator

The name of an array is its address, as in C: `byte ^p = arr`, `arr + 1`, `arr^` (the first element), `f(arr)`. The same holds for an
array field of a struct: `st.a` is `@st.a`, and `p = st.a` or `st.a == p` compare addresses. The `@` operator gives
the address of an array, too, and that of an element:

```zap
proc array_addressing()
    byte arr[] = {10, 20, 30, 40, 50}
    
    word arr_addr = @arr        ; Address of first element
    word elem_addr = @arr[2]    ; Address of arr[2]
    
    ; Useful for passing to assembly routines
    asm
        LDA _ARRAY_ADDRESSING$ARR_ADDR
        STA $CB
        LDA _ARRAY_ADDRESSING$ARR_ADDR+1
        STA $CC
    end
end
```

### Strings

Strings are byte arrays with NUL termination:

```zap
byte message[] = "Hello"    ; Stored as {72,101,108,108,111,0}
```

```zap
proc string_example()
    byte greeting[] = "Hi"
    
    ; Access characters
    byte first = greeting[0]    ; 'H' = 72
    byte second = greeting[1]   ; 'i' = 105
    byte nul = greeting[2]      ; 0 (terminator)
end
```

A text in an expression is the address of its first character, as in C. It can have an index directly:

```zap
byte n = 11
byte digit

proc show_digit()
    digit = "0123456789ABCDEF"[n]    ; 'B'
end
```

### Array Address Specification

```zap
byte screen_buffer[256] @$8000     ; Fixed address
word sprite_data[32] @$6000        ; Fixed address for word array
```

### Multidimensional Arrays

ZAP! supports multidimensional arrays of any depth. They are stored in row-major order (C-style).

#### Declaration

```zap
byte grid[3][4]              ; 3 rows, 4 columns (12 bytes)
word matrix[2][3]            ; 2x3 array of words
Point map[5][10]             ; 2D array of structs
```

A size is at least 1, and an array has at most 65535 bytes. An array with a [fixed address](#array-address-specification) must end at
`$FFFF` at the latest; `byte memory[65536] @0` is the whole memory.

#### Accessing Elements

```zap
byte grid[3][4]

proc access_grid()
    byte val
    val = grid[1][2]         ; Read element at row 1, col 2
    grid[0][0] = 42          ; Write element
end
```

#### Initialization

A list for an array with several dimensions contains either one list for every element of the first dimension, or all values
in memory order. The inner lists follow the same rule:

```zap
byte weights[2][3] = {
    {1, 2, 3},
    {4, 5, 6}
}
byte flat[2][3] = {1, 2, 3, 4, 5, 6}        ; the same values
byte rows[][3] = {{1, 2, 3}, {4, 5, 6}}     ; only the first size can be left out
byte text[2][3] = "abcd"                    ; a string fills the array in memory order, the rest is 0
byte lines[][3] = {"ab", "cd"}              ; 2 rows; a string alone needs all sizes, as in C
const byte names[][6] = {"one", "two", "three"}     ; a string for every row, the rest of a row is 0
```

- **Every list has exactly as many values as the array has elements**, not only the outer one: `{{1, 2, 3}, {4}}` for a
  `byte z[2][2]` is an error ("Array initializer size mismatch: 3 value(s) for 2 element(s)"). The same holds for
  [array fields](#array-fields) of structs. Only a string may be shorter than the array; it needs a place for its
  terminating 0.
- Lists and values cannot be mixed in one list: `{{1, 2}, 3, 4}`. Strings and lists can: `{"ab", {1, 2, 3}}`.
- In an array of `byte` a string is a row of characters, never a block of several rows: `{"ab", {"c", "d"}}` for a
  `byte cube[2][2][3]` is an error. In an array of `word` or of pointers it is the address of the text:
  `byte ^names[2] = {"one", "two"}`, also as a constant: `const byte ^names[2] = {"one", "two"}`. Such a table needs only as much
  memory as the texts, plus 2 bytes for each of them.

#### Partial Subscripting

Providing fewer indices than dimensions results in a pointer to the sub-array (e.g., a row):

```zap
byte grid[3][4]
byte ^row_ptr = grid[1]      ; Points to start of row 1
```

---

## Structs

Structs are composite data types that group multiple fields of different types together. They allow you to create structured data, similar to records or objects in other languages.

### Struct Definition

```zap
struct Point
    byte x
    byte y
end

struct Player
    byte x
    byte y
    byte health
    word score
end
```

### Constraints

- **Maximum size**: A struct may not exceed **255 bytes** total. This limit exists because field offsets are loaded as 8-bit immediate values (`LDY #offset`). The compiler rejects struct definitions that exceed this limit:

  ```text
  error: Struct 'BIGSTRUCT' is 256 bytes — maximum struct size is 255 bytes
  ```

- **At least one field**: an empty struct is an error, its size would be 0.
- The fields are in memory in the order of their declaration without gaps; a field cannot have an address of its own.
- Fields may be `byte`, `word`, `long`, pointer types (to `byte`, `word`, `long` or any struct type), nested struct types, or arrays of those types.
- As in C, a struct cannot contain itself, also not through another struct (its size would have no end): `struct Node / Node next / end`
  is an error (`'NODE' depends on itself: NODE -> NODE`); a pointer to it is allowed (`Node ^next`).

### Pointer Fields

A struct field can hold the address of another variable or struct instance. The field occupies 2 bytes (a 16-bit address). All pointer operations — assignment of an address, dereferencing, and field access through a pointer — work exactly as they do for standalone pointer variables.

```zap
struct Target
    byte  val
    word  wval
end

struct Holder
    byte   ^bptr    ; pointer to a byte variable
    word   ^wptr    ; pointer to a word variable
    Target ^sptr    ; pointer to a Target struct
end

byte   bdata = 10
word   wdata = 1000
Target tdata = { 55, 300 }
Holder h

proc use_pointer_fields()
    byte b, v
    word w

    ; Assign addresses to pointer fields
    h.bptr = @bdata
    h.wptr = @wdata
    h.sptr = @tdata

    ; Write through a pointer field
    h.bptr^ = 20        ; bdata is now 20
    h.wptr^ = 2000      ; wdata is now 2000

    ; Read through a pointer field
    b = h.bptr^         ; b == 20
    w = h.wptr^         ; w == 2000

    ; Access a field of the pointed-to struct
    h.sptr^.val = 77    ; tdata.val is now 77
    v = h.sptr^.val
end
```

A pointer field can also be indexed and used in pointer arithmetic: `h.bptr[i]`, `(h.wptr + 1)^`. The same holds for elements of arrays of pointers (`table[k][i]`). When a pointer is used many times, copy it to a pointer variable: the variable is in zero page, so the access is shorter.

A pointer field to a struct type enables access to the target struct's fields using the `ptr^.field` syntax. Note that the compiler does not perform lifetime or aliasing checks; the programmer is responsible for ensuring that the pointed-to variable remains in scope.

### Struct Initialization

```zap
; Nested: Structs containing other structs
struct Rectangle
    Point top_left
    Point bottom_right
end

byte margin = 5

; Initialize with values
Point p1 = { 10, 20 }

; Initialize with expressions, also with variables and function calls; every value is
; evaluated like the right side of an assignment to its field
Point p2 = { 100 + 50, margin * 2 }

Rectangle r = { { 0, 0 }, { 100, 100 } }
```

### Field Access

```zap
proc struct_fields()
    Point p = { 15, 30 }
    Rectangle r = { { 0, 0 }, { 100, 100 } }

    ; Read fields
    byte x_value = p.x
    byte y_value = p.y
    byte top_left_x = r.top_left.x

    ; Write to fields
    p.x = 20
    p.y = 40
    
    ; Nested field access
    r.bottom_right.y = 50
end
```

A struct in parentheses has its fields, too: `(p).x` is `p.x`, as in C.

**A struct is not a number.** Only `=` with a struct of the same type, `==` and `!=`, `@`, arguments and results use a struct as
a whole. Everywhere else a field is needed: `b = p`, `if p`, `!p` and `show(p)` with a `byte` parameter are errors.

### Array Fields

A struct field can itself be an array. When initializing such a struct, the array field requires its own nested braces inside the struct initializer — the outer braces belong to the struct, the inner braces belong to the array field. All its elements need a value. A `byte` array can be a string instead, the rest of it is 0: `Player first = {"Ann", 100}` with a field `byte name[8]`.

```zap
struct Palette
    byte color[4]
end

struct Track
    word note[3]
end

; CORRECT — outer {} = struct init, inner {} = array field init
Palette sky = {{ 10, 20, 30, 40 }}

; WRONG — the compiler rejects this (1 field but 4 values)
; Palette sea = { 10, 20, 30, 40 }   ; ERROR

; Access uses s.field[index] with constant or variable index
proc use_palette()
    Palette pal = {{ 1, 2, 3, 4 }}
    Palette dst
    byte i = 2
    byte j, v
    byte sum = 0

    pal.color[0] = 100          ; constant-index write
    v = pal.color[0]            ; constant-index read

    pal.color[i] = 55           ; variable-index write
    v = pal.color[i]            ; variable-index read

    ; Loop over an array field
    for j = 0 to 4
        sum = sum + pal.color[j]
    end

    ; Struct copy also copies array fields
    dst = pal                   ; copies all 4 bytes of color[]
end
```

Word array fields work the same way, with element offsets scaled automatically:

```zap
proc use_track()
    Track t = {{ 440, 880, 1760 }}
    word w = 0
    byte k = 1

    t.note[0] = 500
    t.note[k] = 1000
    w = t.note[k]               ; w == 1000
end
```

### Struct Arrays

Arrays of structs are fully supported with initialization:

```zap
struct Enemy
    byte x
    byte y
    byte health
end

; Array of 10 enemies
Enemy enemies[10]

; Initialize array with values
Enemy level_enemies[3] = {
    { 10, 20, 100 },
    { 30, 40, 80 },
    { 50, 60, 120 }
}

proc update_enemies()
    byte i
    for i = 0 to 3
        level_enemies[i].x = level_enemies[i].x + 1
        level_enemies[i].health = level_enemies[i].health - 5
    end
end
```

**Note:** Whole struct-array copy (`dst = src`) is **not supported**. The compiler will reject it with an error. To copy a struct array, use a for loop:

```zap
Enemy src[3] = {{ 10, 20, 100 }, { 30, 40, 80 }, { 50, 60, 120 }}
Enemy dst[3]

proc copy_enemies()
    byte i
    for i = 0 to 3
        dst[i] = src[i]     ; copies one struct element at a time
    end
end
```

### Struct Address-Of Operator

Get the address of a struct or struct field using `@`:

```zap
proc struct_addressing()
    Point p = { 50, 100 }
    
    word p_addr = @p                ; Address of entire struct
    word x_addr = @p.x              ; Address of p.x field
    word y_addr = @p.y              ; Address of p.y field
    
    word enemy_addr = @enemies[0]   ; Address of first enemy
    word health_addr = @enemies[0].health
end
```

### Const Structs

Mark structs as const to prevent modification:

```zap
const Point origin = { 0, 0 }

proc main()
    origin.x = 10           ; ERROR: Cannot assign to field of const struct 'ORIGIN'
end
```

All fields of a const struct are immutable at runtime:

```zap
struct Config
    byte mode
    byte flags
end

const Config default_config = { 1, 0 }

proc setup()
    byte mode = default_config.mode     ; OK - reading const field
    default_config.flags = 1            ; ERROR - modifying const struct field
end
```

### Struct Function Parameters

```zap
func byte distance(Point p1, Point p2)
    byte dx = p1.x - p2.x
    byte dy = p1.y - p2.y
    ; ... calculate distance
    return 0
end

proc use_structs()
    Point a = { 10, 20 }
    Point b = { 30, 40 }
    
    byte dist = distance(a, b)
end
```

Struct parameters are passed by value (copied). See the deep-copy rules in [Parameter Passing](#parameter-passing).

You can also pass a struct literal directly: `distance({ 10, 20 }, { 30, 40 })`.

### Struct Function Return

Functions can return struct values:

```zap
func Point add_points(Point p1, Point p2)
    Point result = { p1.x + p2.x, p1.y + p2.y }
    return result
end

proc combine_points()
    Point a = { 5, 10 }
    Point b = { 15, 20 }
    Point c = add_points(a, b)     ; c = { 20, 30 }
end
```

#### Field access on function call result

A single field can be read directly from the return value of a struct-returning function, without first storing the whole struct:

```zap
func Point make_point(byte px, byte py)
    Point p
    p.x = px
    p.y = py
    return p
end

proc use_fields()
    ; Read a field directly from the call result
    byte bx = make_point(10, 20).x      ; bx = 10
    byte by = make_point(10, 20).y      ; by = 20
    Point dest

    ; Assign to a struct field from a call result field
    dest.x = make_point(3, 4).x        ; dest.x = 3
    dest.y = make_point(3, 4).y        ; dest.y = 4
end
```

The call is evaluated each time: `make_point(10, 20).x` and `make_point(10, 20).y` each emit a separate `JSR`. To read multiple fields from a single call, declare the struct variable with a call initializer at the top of the proc (declarations must precede statements):

```zap
proc use_fields()
    Point tmp = make_point(10, 20)  ; single call — declaration with call initializer
    byte bx                         ; other declarations...

    ; now use tmp.x and tmp.y without calling again
    bx = tmp.x                      ; bx = 10
    ; ...
end
```

Note: ZAP declarations must appear before any executable statements in the proc body. `Point tmp = make_point(10, 20)` is valid only at the top of the proc, not after statements.

### Pointers to Structs

Create pointers to struct types:

```zap
struct Data
    byte value
    byte flag
end

proc struct_pointers()
    Data d = { 42, 1 }
    Data ^ptr = @d              ; Pointer to struct
    
    ; Access through pointer
    byte val = ptr^.value       ; Read field through pointer
    ptr^.flag = 0               ; Write field through pointer
end
```

---

### Port Structs (port struct with field-level RD / WR)

A struct type declared with the `port` prefix models a memory-mapped hardware device in
which each field is a hardware register. Field-level `#RD` and `#WR` modifiers control
read/write access per field. A field with no modifier inherits the struct-level default.

```zap
port struct VIA
    byte ORB            ; no modifier → inherits struct-level: both read and write
    byte ORA    #RD     ; read-only field (write is a compile error)
    byte CTRL   #WR     ; write-only field (read is a compile error)
    byte STATUS #RD #WR ; explicit both read and write
end

VIA VIA1 @$9C00         ; instance at fixed hardware address
```

**Field modifier rules:**

| Field declaration | Read allowed                             | Write allowed          |
| ----------------- | ---------------------------------------- | ---------------------- |
| `byte F`          | yes (inherits the struct default — both) | yes                    |
| `byte F #RD`      | yes                                      | **no** — compile error |
| `byte F #WR`      | **no** — compile error                   | yes                    |
| `byte F #RD #WR`  | yes                                      | yes                    |

**Accessing fields:**

```zap
proc use_via()
    byte v = VIA1.ORA       ; ok — #RD field: read allowed
    VIA1.CTRL = $FF         ; ok — #WR field: write allowed
    VIA1.ORB  = $01         ; ok — inherited default: both allowed
    v = VIA1.ORB            ; ok — read also allowed
    ; VIA1.ORA = 1          ; ERROR: write to read-only port
    ; v = VIA1.CTRL         ; ERROR: read from write-only port
end
```

The modifier of a field holds for every access to it: in an element (`chips[i].CTRL`), in a struct inside another one
(`board.via.CTRL`), behind a pointer (`p^.CTRL`, `(p + 1)^.CTRL`) and in the result of a function (`get().CTRL`). An index or a
pointer in front of the field is read, also when the field is written. The address of a field (`@VIA1.CTRL`) is neither a read nor a
write.

**Struct-level direction defaults:**

A port struct can also carry `#RD` or `#WR` after its name to set the default for all
unqualified fields:

```zap
port struct ReadOnlyChip #RD
    byte STATUS         ; inherits #RD → read-only
    byte DATA   #RD #WR ; overrides to both
end
```

The default holds for every access to such a field, too, also behind a pointer. The pointer itself is an ordinary variable.

A single field of an ordinary struct can be a port too: `port byte HW` inside the struct
body. Its `#RD` / `#WR` holds for every access to it, as above.

**Every access is performed:** a port struct and a struct with a port in it are `volatile` as a whole, like a struct with a volatile member in C. This
holds also behind an ordinary pointer: `while !(p^.STATUS & $80)` with `VIA ^p` reads the register in every pass.

**Instance declaration and direction override:**

An instance of a port struct is a port automatically, so the `port` prefix on the instance
is optional. With the prefix, an instance can also take `#RD` or `#WR` to override the
direction for all fields that have no field-level modifier:

| Instance declaration      | Unqualified field direction                          |
| ------------------------- | ---------------------------------------------------- |
| `MyPort P @addr`          | both read and write (inherits the struct default)    |
| `port MyPort P @addr`     | both read and write (same — the prefix is redundant) |
| `port MyPort P @addr #RD` | read-only (unqualified fields become read-only)      |
| `port MyPort P @addr #WR` | write-only (unqualified fields become write-only)    |

Field-level modifiers (`#RD`, `#WR`, `#RD #WR`) always override the instance direction:

```zap
port struct Mixed
    byte DATA           ; no modifier — takes direction from instance
    byte REG  #WR       ; explicit #WR — always writable regardless of instance
end

port Mixed P1 @$A000 #RD    ; P1 is read-only overall

proc use_p1()
    ; P1.DATA = 1           ; ERROR: DATA falls back to instance #RD — not writable
    P1.REG  = 1             ; OK:    REG has explicit #WR — overrides instance direction
end
```

**Constraint summary:**

- The `port` prefix on the instance variable is optional when the struct type is a port
  struct. With it, the instance gets the port validation checks (address required, no
  array, no pointer, no initializer).
- The instance variable is global and must have an explicit `@address`. Without the prefix it can also be an array: several devices one behind the other.
- Port variables cannot have initializers.
- `#RD` and `#WR` on an instance variable require the `port` prefix on the same
  declaration; without it they are a compile error.
- The older suffix spelling (`struct VIA #PORT`, `byte X @addr #PORT`) is still accepted
  with a deprecation warning.

## Unions

Unions are composite types where all fields **share the same memory address** (offset 0). The size of a union equals the size of its largest field. They are useful for overlaying different views of the same memory — for example, accessing a 16-bit word as two individual bytes.

### Union Definition

```zap
union UOverlay
    byte lo       ; low byte
    word val      ; full 16-bit value
end
```

All fields start at offset 0. `sizeof(UOverlay)` is 2 (max of 1, 2).

### Declaring Union Variables

Usage is identical to structs: plain variable, array, or pointer.

```zap
UOverlay u              ; variable
UOverlay buf[4]         ; array of 4 unions (each 2 bytes)
UOverlay ^uptr          ; pointer to a union
```

### Initializing Unions

An initializer is optional. It is a list with **one value**, because the fields share their memory. The value belongs to the
first field; a name in front of it chooses another field, as in C:

```zap
UOverlay first = {$34}              ; the first field: lo = $34
UOverlay named = {.val = $1234}     ; the field val
UOverlay both[2] = {{1}, {.val = 1000}}

proc reset_overlay(byte n)
    named = {n}                     ; also as a value in an assignment, an argument or return
    named = {.val = n * 2}
end
```

The bytes behind a shorter field are 0: after `named = {n}` the field `val` has the value of `n`. Names of fields are only for
unions; a list for a struct has a value for every field in their order.

### Accessing Union Fields

Use the same dot notation as structs:

```zap
proc split_word()
    UOverlay u
    byte low_part
    u.val = $1234       ; write as word
    low_part = u.lo     ; read as byte → $34
end
```

### Nested Unions and Structs

Structs can contain unions; unions can contain structs; unions can contain unions:

```zap
struct SPoint
    byte x
    byte y
end

union UData
    byte   raw       ; single-byte view
    SPoint pt        ; two-byte struct view
end

UData d = {.pt = {1, 2}}
d.pt.x = 10
d.pt.y = 20
byte r = d.raw      ; r == 10 (overlaps d.pt.x)
```

### sizeof with Unions

`sizeof(UnionName)` returns the size of the largest member:

```zap
union URaw
    byte  bytes[4]
    word  words[2]
end

; sizeof(URaw) == 4
```

### Pointer to Union

```zap
UOverlay u
UOverlay ^uptr = @u

proc write_union()
    uptr^.val = $5678
end
```

### Union Constraints

- **Maximum size**: A union may not exceed **255 bytes** (same limit as structs).
- **At least one field**, like a struct; the names of the fields must be unique within the union.
- A union can be a port union (`port union NAME [#RD|#WR]`), like a port struct; `#NOEXPORT` / `#EXPORT` work as for structs.
- **No anonymous unions**: every union must be named.
- **All local declarations** (including union variables) must precede the first statement in a `proc`/`func` body.

## Pointers

### Pointer Declaration

`^` is written before each variable name (C-style, per-declarator), in the same way for constants, struct fields, parameters
and function results (`func byte ^f()`), see [Pointer Types](#pointer-types). Multiple pointers can be declared on one line:

```zap
byte ^ptr              ; Pointer to byte
word ^addr             ; Pointer to word
byte ^p1, ^p2          ; Two independent byte pointers
byte ^ptr2, plain      ; ptr2 is a pointer; plain is a plain byte
```

### Taking Addresses

Use the `@` operator (address-of) to get the address of a variable:

```zap
byte x = 42
byte ^ptr = @x      ; ptr now points to x
```

**Note:** Use `@` for taking addresses. The `^` symbol is only used for pointer type declarations and postfix dereference (`ptr^`).

### Dereferencing

```zap
byte x = 42
byte ^ptr = @x
byte y = ptr^       ; y now = 42
ptr^ = 99           ; x now = 99
```

### Pointers as Arrays

`p[i]` is the same as `(p + i)^`: the element i of the array whose address is in `p`, for reading and writing. The pointer can also be
a field or an element (`s.p[i]`, `table[k][i]`), or any address in parentheses (`(p + 1)[i]`, as in C). The index is a `byte` or a `word`.

### Pointer Arithmetic

Pointers support strict C-style addition and subtraction. Offsets are automatically scaled by the pointed-to type:

```zap
proc pointer_arithmetic()
    byte arr[] = {10, 20, 30, 40, 50}
    word addresses[] = {$1000, $2000, $3000}
    byte ^ptr = @arr        ; ptr points to arr[0]
    word ^wptr = @addresses
    byte value
    word addr2, diff

    ; BYTE pointers: +1 moves 1 byte
    ptr = ptr + 1           ; Now points to arr[1]
    value = ptr^            ; value = 20

    ; WORD pointers: +1 moves 2 bytes
    wptr = wptr + 1         ; Skips to next WORD
    addr2 = wptr^           ; addr2 = $2000

    ; Pointer difference computes the distance in elements
    diff = wptr - @addresses ; diff = 1
end
```

**Supported Math Operations**:

- **`PTR + INT`** / **`INT + PTR`**: Moves the pointer forward by `INT` elements (scaled by `sizeof(type)`).
- **`PTR - INT`**: Moves the pointer backward by `INT` elements (scaled by `sizeof(type)`).
- **`PTR - PTR`**: Computes the difference between two pointers in elements. Both pointers must be of the same type. Returns a `WORD`;
  a negative distance is its two's complement, as in C: `@wa[2] - @wa[5]` is -3 ($FFFD).

`INT` is a `byte` or a `word`. A `long` offset is an error: write `ptr + loww(l)`.

**Unsupported Math Operations**:

- `PTR + PTR`, multiplying pointers, dividing pointers, and all bitwise operations (`&`, `|`, `^`, `<<`, `>>`) on pointers are compilation errors.

### Parenthesized Pointer Dereference

You can dereference the result of pointer arithmetic directly using `(expr)^` syntax:

```zap
byte arr[5] = {10, 20, 30, 40, 50}
byte ^ptr = @arr

; Write to arr[2] via computed pointer
(ptr + 2)^ = 99         ; arr[2] is now 99

; Read from computed pointer
byte val = (ptr + 3)^   ; val = 40

; Stride scaling works for all pointer types
word warr[3] = {$1111, $2222, $3333}
word ^wptr = @warr
(wptr + 1)^ = $ABCD     ; warr[1] = $ABCD (advances 2 bytes)

long larr[3] = {$11111111, $22222222, $33333333}
long ^lptr = @larr
(lptr + 1)^ = $DEADBEEF ; larr[1] = $DEADBEEF (advances 4 bytes)

; Struct field access via computed pointer
struct Point
    byte x
    byte y
end
Point pts[3] = {{1,2}, {3,4}, {5,6}}
Point ^sptr = @pts
(sptr + 1)^.x = 99      ; pts[1].x = 99 (advances sizeof(Point) bytes)

; Compound assignment also works
(ptr + 1)^ += 5         ; arr[1] = arr[1] + 5
```

**Rules:**

- The `^` is required immediately after `(expr)` — `(expr) = val` without `^` is not valid. (`(expr)[i]` is `(expr + i)^`, see
  [Pointers as Arrays](#pointers-as-arrays), and `(s).field` is `s.field`.)
- Behind `(expr)^` fields, elements and dereferences go on as behind a name, also in a target: `(sptr + 1)^.next^.x`,
  `(sptr)^.items[i] = 0`. A `^` in front of `-` is one more dereference, as behind a name: `(wptr - 1)^ ^ -1` dereferences a
  `word` (an error); the exclusive or is `(wptr - 1)^ ^ (-1)`.
- Writing through a pointer derived from a `const` address in the same expression is a compile
  error (a pointer variable that holds such an address is not followed, see
  [const](#const---constant-values)):

  ```zap
  const byte data[3] = {1, 2, 3}

  proc main()
      (@data + 1)^ = 99     ; ERROR: Cannot write through pointer to const 'DATA'
  end
  ```

- Port (`port`) write-permission checks do not apply to `(expr)^` writes, since the base variable cannot be statically determined from a computed pointer expression. Use `ptr^` (simple identifier) for port access where `#WR` checking is needed.

### Pointers Returned by Functions

The result of a function that returns a pointer is used like a pointer variable: it can be
dereferenced, indexed, moved by an offset and compared, also on the left side of an assignment.
The function is called once for every use:

```zap
struct Point
    byte x
    word y
end

byte buf[8]
Point pts[4]

func byte ^slot(byte k)
    return @buf[k]
end

func Point ^item(byte k)
    return @pts[k]
end

proc main()
    slot(2)^ = 5            ; buf[2] = 5
    slot(2)[1] = 6          ; buf[3] = 6
    (slot(2) + 2)^ = 7      ; buf[4] = 7
    item(1)^.y = $1234      ; pts[1].y = $1234
    item(1)^.x += 1         ; item() is called once
    if slot(4)^ == 7 && slot(0) == @buf
        buf[0] = item(1)^.x
    end
end
```

### Pointer Comparisons

Pointers can be compared using relational operators (`==`, `!=`, `<`, `>`, `<=`, `>=`).

- You can compare a pointer against another pointer (even of different types).
- You can compare a pointer against the literal constant `0` (null check). `if p`, `!p` and `p && x` test the same, see
  [Zero/Non-Zero Evaluation](#zeronon-zero-evaluation).
- You can compare a pointer against any **`word`** value — because pointers are 16-bit, `word` is the natural type for storing and testing pointer values. This enables proper null pointer checks using named constants.
- Comparing a pointer against a `byte` is a compile error, also against a `byte` constant or an enum member with the value 0, and so is every comparison with a string: `"a"` is the address
  of its text.

```zap
const word NULL = $0000
byte some_var, other_var

proc compare_pointers()
    byte ^ptr = @some_var

    ; Valid: pointer vs pointer
    if ptr == @other_var
        ; ...
    end

    ; Valid: pointer vs literal zero
    if ptr == 0
        ; ...
    end

    ; Valid: pointer vs WORD (e.g. NULL constant)
    if ptr == NULL
        ; ...
    end
end
```

### NULL Pointer Idiom

ZAP does not have a built-in `NULL` keyword, but you can define one as a `const word`:

```zap
const word NULL = $0000

proc main()
    byte ^ptr       ; not initialized
    byte value

    ; Set pointer to null
    ptr = NULL

    ; Test if pointer is null
    if ptr == NULL
        ; handle null case
    end

    ; Test if pointer is NOT null
    if ptr != NULL
        ; safe to dereference
        value = ptr^
    end
end
```

**Key rules for NULL pointer usage:**

- `ptr = NULL` — assigning a `word` value to a pointer is always allowed.
- `ptr == NULL` — comparing a pointer with a `word` value is allowed (pointer and `word` are both 16-bit).
- `NULL == ptr` — reversed comparison also works.
- `ptr == 0` — literal zero comparison is also valid for null checks.
- `byte` variables cannot be compared directly to pointers (only `word` or literal `0` is allowed).

### Pointer to Pointers (Limited)

A pointer to a pointer (`byte ^^pp`) does not exist. Arrays of pointers do:

```zap
byte a, b
byte ^table[2] = {@a, @b}

proc main()
    table[1]^ = 5       ; b = 5
    (table + 1)^^ = 6   ; the same element: table + n moves by pointers (2 bytes)
end
```

The address of a pointer variable (`@p`) moves by 2 bytes, too, and `(@p)^` is the pointer. Such an address can be kept in a `word` or passed to `peek()`.

### Fixed-Address Pointers

```zap
byte ^SAVMSC @$58                ; Address of the screen memory, set by the OS
word ^VECTOR @$0600              ; Pointer outside of zero-page
```

Both can be dereferenced. A pointer outside of zero-page is copied to zero-page for every
access, so it is slower.

### Pointer Constraints

- Pointers without a fixed address are placed in zero-page as long as there is room. A pointer that does not fit goes to BSS
  and is copied into zero-page for every access, which is slower; the most used pointers get the zero-page first
  (see [Allocation Order](ADVANCED_TOPICS.md#allocation-order))
- Fixed-address pointers are always at their specified location
- A `word`, `long` or struct that an assignment reads and its target must not overlap partly when a pointer leads to one of them:
  after `p = @w` and `p` moved by one byte (through a `byte ^`), `p^ = w` and `w = p^` have no defined value, as in C. Fields of
  a [union](#unions), variables at fixed addresses and data behind constant pointers that overlap are copied correctly

---

## Module System

### .module Directive

Mark a file as a module that can be included:

```zap
; lib_math.zap
.module "lib_math"

func byte abs_diff(byte a, byte b)
    if a > b
        return a - b
    end
    return b - a
end
```

**Notes:**

- The module name in the `.module` directive **must** be enclosed in double quotes (e.g., `.module "lib_math"`). The compiler enforces this and will raise an error for unquoted module names.
- Two modules of a program cannot have the same name, and a file has only one `.module` directive.
- The directive stands outside of procedures and functions, usually in the first line.
- Files declared as modules cannot define `main()`, neither as a procedure nor as a function. The `main()` entry point belongs in the top-level program that includes modules, not in library modules.
- The `.module` directive itself only accepts a module name (string). Use declaration modifiers (`#NOEXPORT`, `#EXPORT`, `#KEEP`) on individual declarations, `proc`, or `func` to control export and keep behavior.
- A module is checked alone with `zapc --module lib_math.zap`.

### .include Directive

Include another module's declarations and functions:

```zap
; program.zap
.include "lib_math.zap"

proc main()
    byte result = abs_diff(10, 3)   ; Use included function
end
```

The file name must be in double quotes. The directive stands between the declarations, not inside of a routine: the
declarations of the file are global.

### Module constructors

Modules may declare an optional special procedure named `Constructor()` that is invoked at program initialization. Key points:

- Declaration: `PROC Constructor()` at top level inside a `.module "name"` file. It has no parameters. A function named `constructor` is like any other function.
- Constructors are forbidden in non-module files and a compile-time error is raised if found.
- Constructors behave as if annotated `#KEEP #NOEXPORT` so they are preserved and not exported.
- The compiler mangles constructor names to `__CONSTRUCTOR__<module_name>` to avoid label collisions.
- Calls to all module constructors are emitted after global/static initialization as `JSR __CONSTRUCTOR__<module>`, in dependency order (deepest include first).

Example:

```zap
.module "drivers"
PROC Constructor()
    ; driver init
END
```

### Module Search

Includes are resolved relative to the including file's directory, then in the directories given by `-I`. The folders of a path are
separated by `/` on every system, also on Windows (`\` begins an [escape sequence](#character-literals)):

```text
project/
  main.zap          (includes "lib/math.zap")
  lib/
    math.zap
```

### Multiple Includes

```zap
.include "lib_math.zap"
.include "lib_graphics.zap"
.include "lib_sound.zap"
```

Every file is loaded only once, even when several files include it.

### Files That Include Each Other

The name of a struct, union or enum can be used as a type (of a variable, field, parameter or result) only in its own file
and in the files that include it, directly or through other files. Variables, constants and routines of all files, the members
of an enum (`Mode.SLOW`) and `sizeof(S)` can be used in every file. A module that declares a `Point` variable therefore includes
the file of `Point` itself, also when the program includes that file already.

Two files may include each other, but structs, unions and enums of one of them are then
unknown in the other ("Unknown type"). Put shared types into a third file that both include.

### Module Organization

Library modules start with `.module` and have no `main()`; the program file has `main()` and
includes them. All files use the extension `.zap`.

---

## Directives

ZAP supports several directives for conditional compilation, module management, and diagnostics. Directives start with a dot (`.`).

### Preprocessor Directives

| Directive | Description |
| ----------- | ------------- |
| `.define SYMBOL` | Defines a symbol for use in conditional blocks. |
| `.undef SYMBOL` | Undefines a previously defined symbol. |
| `.ifdef SYMBOL` | Compiles the following block only if `SYMBOL` is defined. |
| `.ifndef SYMBOL` | Compiles the following block only if `SYMBOL` is NOT defined. |
| `.else` | Alternative branch for `.ifdef`/`.ifndef`. |
| `.endif` | Ends a conditional block. |

**Example:**

```zap
.define DEBUG

.ifdef DEBUG
    .info "Debug mode enabled"
.else
    .define OPTIMIZED
.endif
```

The compiler defines the symbol `6502` or `65C02`, depending on the [processor](#compile-to-assembly): `.ifdef 6502`. A symbol consists of
letters, digits and `_`.

A symbol is only defined or not, it has no value. Every directive stands on a line of its own; a comment may
follow it, and directives inside of comments are only text. There is no `.elseif`: put another `.ifdef` into the
`.else` branch.

### Module and Inclusion Directives

| Directive | Description |
| ----------- | ------------- |
| `.module "name"` | Declares the current file as a module. Enclosed code is scoped to the module. |
| `.include "path/to/file.zap"` | Includes another ZAP source file. |
| `.incbin "path/to/file.bin"` | Includes a binary file directly into the output (outside of procedures). |

**Example:**

```zap
.module "graphics"
.include "utils.zap"
.incbin "sprite_data.bin"
```

The bytes of `.incbin` are part of the program, between the routines in front of and behind the directive. When the
data needs a label or its own segment, use the `.incbin` of the assembler in an `asm` block, see
[Assembler-only directives](ADVANCED_TOPICS.md#assembler-only-directives).

Directive names are case-insensitive. Any other directive is an error; directives of the
assembler belong into an `asm` block.

### Diagnostic Directives

| Directive | Description |
| ----------- | ------------- |
| `.error "message"` | Emits a compilation error with the specified message and stops compilation. |
| `.warning "message"` | Emits a compilation warning but processing continues. |
| `.info "message"` | Emits an informational message during compilation. |

They can be written outside of routines and between the statements of a routine.

**Example:**

```zap
.ifdef DEMO_VERSION
    .warning "Compiling demo version - features restricted"
.endif
```

## Advanced Topics

### Inline Assembly

Embed raw 6502 assembly:

```zap
proc assembly_example()
    asm
        LDA #10         ; Load accumulator with 10
        STA $D400       ; Store to hardware register
    end
end
```

The block is copied into the output exactly as written. Global variables are called `_NAME`
there, locals `_PROC$NAME`, always in upper case. See
[Inline Assembly](ADVANCED_TOPICS.md#inline-assembly) for details.

### Memory Layout

- **Pointers** are in zero-page as long as there is room; the 6502 needs them there for indirect access (a pointer
  in BSS is copied into zero-page for every access).
- **Other scalars** (globals and locals) are placed in zero-page as long as there is room,
  those that are used most first (a use inside a loop counts more, also the bound and the step of `for`); the rest
  goes to BSS.
- **Arrays and structs** are in BSS.
- **Constant arrays, constant structs and strings** are in the program itself.

`#ZP` and `#BSS` override the choice, see [Storage Modifiers](#storage-modifiers-zp-and-bss).

```zap
byte ^ptr           ; 2 bytes in zero-page (address storage)
byte x              ; 1 byte in zero-page
byte y              ; 1 byte in zero-page
byte arr[256]       ; 256 bytes in BSS
```

### Zero-Page Allocation

Zero-page is precious (only 256 bytes, 126 of them are free on the Atari). The compiler saves it:

- Unused local and global variables are removed
- Locals of procedures that never run at the same time share their memory
- Only the system temporaries that the program needs are allocated

The first free address is taken from the linker configuration (`-cfg`) or set by `-ZPSTART`.

### Constant Expressions

A constant expression is computed by the compiler. It may contain numbers, characters,
scalar constants, enum members, `SIZEOF()`, `LOW()`, `HIGH()`, `LOWW()`, `HIGHW()` of
constants and **all operators**: `+ - * / %`, `& | ^ ~ << >>`, `== != < <= > >=`, `&& || !`.

It is required in: `const` declarations, array sizes, fixed addresses (`@`), `enum` values and
`case` labels. Elsewhere constant parts of an expression are computed in advance; a value that is constant as a whole has to
fit into its place there, too.

```zap
const byte SIZE = 100
const byte MASK = ~$0F          ; $F0
const word LAST = BASE + SIZE - 1
const word BASE = 1 << 10       ; constants may be declared in any order
byte arr[SIZE + 50]             ; array size is 150
const byte X = 2 + 3 * 4        ; X = 14

proc main()
    byte y = SIZE * 2           ; y = 200 (compile-time)
end
```

- The result is **exact**, without overflow: `200 + 100` is 300. It must then fit into the
  place where it is used (`const byte A = 200 + 100` and `b = 200 + 100` with a `byte` `b` are errors).
- A negative result is stored as two's complement; a `byte` takes -128 to 255, a `word`
  -32768 to 65535.
- `~x` is `-x - 1`, as in C. A negative result of an expression with `~` is the unsigned number with the same bits in the width of the
  expression: `~$0F` is $F0 in a `byte` and $FFF0 in a `word`, `~5 * 5` (-30) is $E2 in a `byte`.
  `~$0F | $12345678` is computed in 32 bits and does not fit into a `word`; `LOWW(~$0F | $12345678)` does.
- All values are unsigned. `/`, `%`, `>>` and comparisons therefore work with the bit
  pattern of a negative number in the width of the expression: `(5 - 15) / 5` in a `word` is
  65526 / 5. Such a constant counts by its widest operand, not by its value: `-5 / 65536` is a `long`. A comparison, `!`, `&&`, `||`
  and `LOW()` … inside of it have a width of their own, as everywhere: `-5 >> 1 == 125` is 1, also in a `word`.
- What is computed with the result of such an operation wraps like at run time: `x + (-5 / 2 + 200)` in a `byte` is `x + 69`. A divisor of
  this kind that is 0 is not found by the compiler, and a count of this kind has no sign. Where the constant is the whole value for a place, or
  where a constant is required, a result that does not fit into the width is an error: `byte b = -5 / 2 + 200`.
- Division by zero is an error.
- `<<` is exact, too: `1 << 40` and `1 << 100` do not fit into a `long`, `(1 << 40) & $FF` is 0. No number on the way may have
  more than 1024 bits.

### Dead Code Elimination

Unreachable code is removed: statements after `return`, `break` and `continue`, and branches
whose condition is a constant:

```zap
const byte DEBUG = 0

proc dce_example()
    if DEBUG          ; Condition always false
        POKE(710, 15) ; not in the program
    end
    return
    POKE(710, 0)      ; never executes - removed
end
```

Procedures, functions and variables that nothing uses are removed, too, a routine together with its `static` variables: their initial values are not computed either
(`static byte t = next()` calls `next()` only when the routine is in the program). `#KEEP` prevents it.

The same holds for **values that nobody reads**: an assignment to a variable is left out, with the computation of its value, when no statement that can run
behind it reads the variable before it gets another value. A call, a read of `volatile` data and `peek()` in the value happen all the same.

```zap
byte calls              ; no place in memory: nobody reads it
byte count
byte result #KEEP       ; nobody reads it either, but it has to have its values

func byte next()
    calls += 1          ; not computed: the value is read only for the next value of `calls`
    count += 1
    return count
end

proc unused_values(byte a)
    byte x, y, i
    x = a * 5           ; not computed: x is overwritten below
    x = a + 1
    y = x * 3           ; not computed: nobody reads y
    y = next()          ; the call stays, y is not stored
    for i = 0 to 10     ; the loop stays (it can be a delay), but i does not get its last value 10
        x += 1
    end
    result = x
end
```

A local variable is not needed any more when its routine ends. A global or `static` one is needed there, and at every call, when some routine reads a value that it did
not set itself; one that every routine sets before it reads it is only a scratch variable. **What nobody in the program reads, is not there**: at the end of the
program a global variable has its last value only when the program itself reads it somewhere.

Nothing is left out

- for a variable with `#KEEP` or `#EXPORT`, a `volatile` one or one with a fixed address (`byte ch @764`);
- for a variable whose address is used (`@x`), that an `asm` block names or that an interrupt handler reads;
- for elements of arrays, fields of structs and data behind pointers.

So put `#KEEP` behind a variable whose value is wanted outside of the program: by separately assembled code, by a debugger or an emulator that shows the memory, or in a program
that measures the speed of a computation. For tests of a whole program there is the option `--keep-globals`: with it, all global and `static` variables have their last
values at the end of the program, as if something read them there; `--keep-globals=RESULT,NEXT.CALLS` does the same only for the global variable `result` and
the static variable `calls` of the routine `next`.

**Calls** go in the same way: a call whose result nobody uses is left out when the routine does nothing else than read variables and compute. An **argument** is not computed
when the routine never reads the parameter:

```zap
byte n

func byte average(byte a, byte b)
    return (a + b) / 2
end

proc draw(byte x, byte colour)      ; `colour` is for later: nobody reads it
    n += x
end

proc main()
    average(n, 5)                   ; not in the program, and so average() is not either
    draw(3, n * 7)                  ; n * 7 is not computed
end
```

A call stays when the routine, or one that it calls,

- stores into a variable that somebody reads outside of the routine, into an element of a global array or through a pointer;
- has a loop (it can be a delay) or an `asm` block, or calls itself;
- reads `volatile` data, or uses `peek()` or `poke()`;
- has `#KEEP` or `#EXPORT`.

An argument that does something (`draw(3, next())`) is evaluated in any case. Routines with `#KEEP` or `#EXPORT`, those whose address is used, those that an `asm` block names and
`#asm` routines get all their arguments: others can call them or read the parameters.

An empty procedure is therefore no delay. When you call one to wait for the 12 cycles of `JSR` and `RTS`, put `#KEEP` behind it.

The compiler gives a warning for a local variable whose values nobody uses at all:

```zap
proc measure()
    word i, x               ; warning: The value of 'X' is never used (declare it with #KEEP when it has to be computed all the same)
    word total = 0 #KEEP    ; no warning: every value is computed and stored
    for i = 1 to 3001
        x = i * 3
        total += i
    end
end
```

- A use only counts when it does something: in `x += 1` or `x = x * 2` the variable is only used for itself, in `y = x` only when somebody uses `y`.
- A use in a branch that never runs counts (`if DEBUG` with `const byte DEBUG = 0`).
- `x = STATUS` is the way to read a port without using its value: there is no warning when the value reads a port or another `volatile` variable. The result of a function needs no variable: write `f()`
  instead of `x = f()`.
- Arrays, structs whose fields get values one by one, parameters and global variables are not reported.
- Some examples of this document store a value only to show it: they give this warning, too.

### Control Flow Quirks

#### Initializers of Local Variables Run on Every Call

```zap
proc counter()
    byte count = 0      ; set to 0 in every call
    static byte calls = 0   ; set only once, at program start
    count = count + 1   ; always 1
    calls = calls + 1   ; 1, 2, 3, ...
end
```

#### Identifiers Shadow Global Names

Local variables completely shadow globals with the same name:

```zap
byte global_x = 10

proc test()
    byte global_x = 20      ; Shadows global
    global_x = global_x + 1 ; Uses local (= 21)
    ; No way to access the global variable from here
end
```

### Atari-Specific Features

#### Hardware Registers

```zap
port byte GTIA_HPOS0 @$D000 #WR     ; Player 0 horizontal position
port byte GTIA_SIZE0 @$D008 #WR     ; Player 0 size
port word ANTIC_DLIST @$D402        ; Display list pointer

proc move_player()
    GTIA_HPOS0 = 100        ; Move player 0 to X=100
end
```

#### Atari Memory Map

```text
$0000-$007F   Zero-page used by the operating system
$0080-$00FF   Zero-page free for programs (cfg/my_atari.cfg starts at $82)
$0100-$01FF   Processor stack
$0200-$05FF   Operating system variables
$0600-$06FF   Free page ("page 6")
$0700-$1FFF   DOS
$2000-$BFFF   RAM for programs; cfg/my_atari.cfg loads at $4000. Screen memory is at the
              end of the RAM ($BC40 in text mode 0 with 48 KB)
$C000-$CFFF   Operating system (XL/XE)
$D000-$D7FF   Hardware registers (GTIA $D000, POKEY $D200, PIA $D300, ANTIC $D400)
$D800-$FFFF   Operating system ROM
```

### Type Mixing in Expressions

```zap
proc type_mixing()
    byte b = 100
    word w = 1000
    
    byte result1 = b + 10       ; 8-bit arithmetic
    word result2 = w + 10       ; 16-bit arithmetic
    word result3 = b + 200      ; 16-bit because of the target: 300
    word mixed = b + w          ; Byte promoted to word
end
```

See [Expression Width and Promotion](#expression-width-and-promotion).

---

## Common Patterns

### Counted Loop with Break

```zap
proc count_until_condition()
    byte i, found = 0
    
    for i = 0 to 255
        if some_condition(i)
            found = 1
            break
        end
    end

    if found
        ; Found at index i
    end
end
```

### Initialization on First Call

```zap
proc draw_status()
    static byte first_call = 1
    
    if first_call
        first_call = 0
        ; set up the screen only once
    end
    ; ...
end
```

### Table Lookup

```zap
const byte lookup_table[] = {10, 20, 30, 40, 50}

func byte lookup(byte index)
    return lookup_table[index]
end
```

### Pointer-Based Iteration

```zap
func word sum_with_pointer()
    byte data[] = {1, 2, 3, 4, 5}
    byte ^ptr
    word sum = 0

    for ptr = @data to @data + 5
        sum = sum + ptr^
    end
    return sum
end
```

### Bit Testing

```zap
proc test_bit()
    byte flags = $0F
    
    if flags & $01
        ; Bit 0 is set
    end
    if (flags & $81) == $01     ; parentheses are necessary
        ; Bit 0 is set and bit 7 is not
    end
end
```

---

## Compilation and Linking

### Compile to Assembly

```bash
zapc -6502 -O1 program.zap -o program.s
```

`zapc` is the stand-alone compiler; from the source tree run `python3 compiler.py` with the
same arguments.

| Option | Meaning |
| -------- | --------- |
| `-6502` | Code for the 6502. Default: 65C02 |
| `-O1` | Optimizer on |
| `-o <file.s>` | Output file. Default: standard output. Both are UTF-8, messages too |
| `-D <SYMBOL>` | Defines a symbol for `.ifdef` |
| `-I <directory>` | Adds a directory for `.include` |
| `--module` | Checks a module file, which has no `main()` |
| `--keep-globals` | All global and `static` variables have their last values at the end of the program, see [Dead Code Elimination](#dead-code-elimination) |
| `--keep-globals=<name>,…` | The same for the named variables only: `NAME` or `ROUTINE.NAME` |
| `-cfg <ld65.cfg>` | Takes the start of the free zero-page from the linker configuration |
| `-ZPSTART <addr>` | Sets the start of the free zero-page (0-255, e.g. `0x82`) |
| `-SEGZ`, `-SEGB`, `-SEGC <name>` | Names of the zero-page, BSS and code segment |
| `--version` | Prints the version |

An unknown option, a second source file or a missing value is an error.

### Assemble (with cc65 tools)

```bash
ca65 -g program.s -o program.o
```

The compiler writes `.SETCPU` for its target processor into the file, so ca65 needs no
`--cpu` option and reports an instruction in an `asm` block that the processor does not
have. A processor with more instructions than the 65C02 can be selected on the ca65 command
line (`--cpu w65c02`). To use the undocumented instructions of the 6502, write
`.setcpu "6502X"` into the `asm` block.

### Link for Atari

```bash
ca65 lib/atari/exehdr.s -o exehdr.o
ld65 -C cfg/my_atari.cfg exehdr.o program.o -o program.xex
```

`exehdr.o` is the header of the executable file. Do not link it when the program includes
`lib/atari/atari_stdio.zap`, which contains the header already.

### Full Build Script

```bash
#!/bin/bash
set -e
zapc -6502 -O1 -cfg cfg/my_atari.cfg program.zap -o program.s
ca65 -g program.s -o program.o
ca65 lib/atari/exehdr.s -o exehdr.o
ld65 -C cfg/my_atari.cfg exehdr.o program.o -o program.xex
```

---

## Error Messages and Debugging

All messages are listed in [Error Messages](ERROR_MESSAGES.md).

### Common Errors

#### "Undefined variable"

```zap
proc main()
    x = 5   ; ERROR: Undefined variable 'X'
end
```

#### "Variable already defined"

```zap
byte x = 5
byte x = 10  ; ERROR: Variable 'X' already defined
```

#### Argument too wide

```zap
proc show(byte value)
end

word total = 1000

proc main()
    show(total)         ; ERROR: cannot pass WORD to BYTE parameter, use LOW() or HIGH()
end
```

An assignment of a wider variable (`some_byte = total`) is not an error; it stores the low byte. A constant that does not
fit (`some_byte = 1000`) and an address (`some_byte = @total`, `some_byte = "A"`) are errors.

**"Undefined function"** (also for procedures)

```zap
proc main()
    undefined_proc()    ; ERROR: Undefined function 'UNDEFINED_PROC'
end
```

### Debugging Tips

1. Check generated assembly (.s file) for actual output
2. Use labels and comments to trace execution
3. Test with simple cases before complex logic
4. Verify variable addresses don't collide with hardware
5. Use fixed-address variables cautiously

---

## Performance Considerations

### 8-bit Constraints

- Only 256 bytes of zero-page memory
- Multiplication and division use runtime routines, except by powers of two and other
  small constants
- `byte` arithmetic is the fastest, `long` the slowest
- Arrays up to 256 bytes are indexed directly; larger ones need a computed address
- A `switch` compares its cases one after the other (4 cycles per case tested, 3 or more consecutive values
  of one case together in 8 cycles). From 8 values close to
  each other (with the same high bytes; 14 on the 6502; values tested together count as two) it jumps through a table, when that
  is not longer: about 18 cycles on the 65C02, 31 on the 6502, whichever case is selected

### Optimization Levels

```bash
# 65C02, without optimization
zapc program.zap -o program.s

# 65C02 with optimization
zapc -O1 program.zap -o program.s

# 6502 with optimization
zapc -6502 -O1 program.zap -o program.s
```

---

## Appendix: Complete Example Program

```zap
; Fibonacci sequence generator
; Outputs the Fibonacci numbers up to 10946

.include "lib/atari/atari_stdio.zap"

const byte COUNT = 22

proc main()
    word a = 0
    word b = 1
    word next
    byte i

    for i = 0 to COUNT
        printw(a)
        putchar(' ')
        next = a + b
        a = b
        b = next
    end
end
```

(ZAP! has no true recursion, so the numbers are computed in a loop.)

---

## Revision History

| Date | Compiler | Changes |
| ------ | ---------- | --------- |
| Jan 2026 | 0.9 | Initial comprehensive reference |
| Dec 2026 | 1.0.0 | Checked against the compiler: every example compiles; describes the release 1.0.0 |
| Dec 2026 | 1.1.0 | Every rule of the language has a number and test cases; values, calls and arguments that nobody needs; constants computed at compile time |

---

## Additional Resources

- [ZAP Language Grammar (EBNF)](grammar.ebnf)
- [Error Messages](ERROR_MESSAGES.md)
- [Known Limitations](KNOWN_LIMITATIONS.md)
- [Architecture of the Compiler](ARCHITECTURE.md)

---

**For questions, issues, or suggestions regarding the ZAP! language, please visit the repository:**
<https://github.com/Dushino/ZAP-compiler>

{% endraw %}
