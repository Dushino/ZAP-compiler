---
nav_order: 6
---

# ZAP! Compiler Error Messages

The author of this software stands in solidarity with 🇺🇦 Ukraine.
We believe in a world where international borders are respected and human rights are upheld.
We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

This guide explains the most common error messages you may encounter when compiling ZAP! programs, with examples and solutions.

## Reading Error Messages

All errors follow the format:

```text
filename:line:column: error: message
```

For example:

```text
main.zap:15:5: error: Undefined variable 'COUNT'
```

Names are printed in upper case, because ZAP! does not distinguish the case of letters.

This tells you:

- **File**: main.zap
- **Line**: 15
- **Column**: 5
- **Message**: The variable `count` was used but never declared

---

## Tokenizer Errors

These occur when the compiler cannot understand the raw text of your source file.

### Invalid character in number

```text
error: Invalid character 'w' in number
```

**Cause**: A letter, a digit that does not belong to the kind of the number (`0b12`), or `_` stands directly behind a number:
`0b101word`, `123abc`, `$12xy`.
**Fix**: Put a space or an operator between the number and the next word, or correct the number.

### Unknown character

```text
error: Unknown character: ?
```

**Cause**: A character that is not part of ZAP! syntax.
**Fix**: Check for typos or unsupported characters.

### Missing end of string

```text
error: Missing end of string
error: Missing end of character literal
```

**Cause**: A string literal was opened with `"` but not closed in the same line (a `\` at the end of the line does not continue it),
or a `'` stands at the end of a line.
**Fix**: Add the closing `"` on the same line; write `\n` for a line end inside of the text.

### Identifier starting with underscore

```text
error: '_' is not allowed as first character
```

**Cause**: Variable or identifier starts with `_`. Names starting with underscore are reserved for compiler-generated symbols.
**Fix**: Rename to start with a letter.

### Text behind #ASM

```text
error: Only modifiers and a comment can follow #ASM in its line
```

**Cause**: The body of an `#asm` routine begins in the line below its head; other text in the line of the head is not assembler.
**Fix**: Move the instruction into the next line.

### Invalid escape sequence

```text
error: Unknown escape sequence: \q
```

**Cause**: Unrecognized escape in a string or character literal.
**Fix**: Valid escapes: `\n`, `\t`, `\0`, `\\`, `\"`, `\'`, `\xHH`, `\OOO`, `\bBBBBBBBB`.

### Non-ASCII character in a string

```text
error: Non-ASCII character in string literal (U+00E9). Use \xE9 escape instead.
```

**Cause**: A string literal contains a character above 127.
**Fix**: Write the code of the character in the character set of the target computer as `\xHH`. Comments may contain any characters.

---

## Preprocessor Errors

These occur during the `.define` / `.ifdef` preprocessing pass.

### Symbol already defined

```text
error: Symbol 'ATARI' already defined
```

**Cause**: `.define ATARI` used when `ATARI` is already defined (possibly via `-D` flag).
**Fix**: Use `.ifndef ATARI` / `.define ATARI` / `.endif` to guard the definition.

### Unclosed conditional

```text
error: Unclosed .ifdef/.ifndef (missing .endif)
```

**Cause**: An `.ifdef` or `.ifndef` block was opened but never closed.
**Fix**: Add `.endif` to close the conditional block.

### Unexpected .else / .endif

```text
error: Unexpected .else without .ifdef/.ifndef
error: Unexpected .endif without .ifdef/.ifndef
```

**Cause**: `.else` or `.endif` appears without a matching `.ifdef`/`.ifndef`.
**Fix**: Check that your conditional blocks are properly nested.

### Second .else

```text
error: Second .else for the conditional in line 12
```

**Cause**: An `.ifdef` or `.ifndef` has two `.else` branches, often because an `.endif` is missing.

### Missing symbol

```text
error: Missing symbol in .define
```

**Cause**: `.define`, `.undef`, `.ifdef` or `.ifndef` without a name.

### Unexpected text

```text
error: Unexpected text behind .define VERSION (a symbol has no value)
error: Unexpected text behind .else
error: Unexpected text behind .include "string.zap"
```

**Cause**: Something other than a comment follows the directive. Symbols are only defined or not defined.
**Fix**: Use `const byte VERSION = 5` for a value, and a line of its own for every directive.

### No .elseif

```text
error: Unknown directive '.ELSEIF' (use .else and another .ifdef)
```

**Fix**: Put another `.ifdef` ... `.endif` into the `.else` branch.

---

## Syntax Errors

These occur when the parser encounters unexpected tokens.

### Expected declaration

```text
error: Expected declaration, PROC, FUNC, STRUCT, or UNION
```

**Cause**: The parser found something at the top level that is not a valid declaration, procedure, function, struct or union definition.
**Fix**: Check for misplaced statements outside of procedures/functions and for an `end` that closes a procedure too early.

### Unknown directive

```text
error: Unknown directive '.SEGMENT' (assembler directives can only be used in an ASM block)
```

**Cause**: A word with a dot that is not a directive of ZAP!, or a typing error in its name; also `.include`, `.incbin` and `.module` inside of a routine.
**Fix**: Put assembler directives into an `asm` ... `end` block.

### File names without quotes

```text
error: Invalid .include directive: file name must be enclosed in double quotes
error: Invalid .module directive: module name must be enclosed in double quotes
```

**Fix**: `.include "lib/string.zap"`, `.module "name"`.

### Unknown type

```text
error: Unknown type 'INTEGER'
```

**Cause**: A type name was used that is not `byte`, `word`, `long`, or a defined struct. Also: a struct marked `#NOEXPORT` in the module that defines it, or a struct from a file that includes the current one.
**Fix**: Use one of the built-in types or define a struct.

### Local declarations must precede statements

```text
error: Local variable declarations must be placed before the first statement in a procedure
```

**Cause**: A variable declaration appears after executable statements inside a procedure or function.
**Fix**: Move all local variable declarations to the top of the procedure, before any executable code.

```zap
proc example()
    byte x        ; OK: declaration first
    x = 10        ; OK: statement after declarations
    byte y        ; ERROR: declaration after statement
end
```

### Duplicate parameter / local

```text
error: Duplicate parameter 'VALUE' in procedure
error: Duplicate local 'COUNT' in procedure
```

**Cause**: Two parameters or locals with the same name.
**Fix**: Rename one of them.

### Missing END or UNTIL

```text
error: Expected END, got keyword 'PROC'
error: Expected END, got end of file
error: Expected UNTIL, got keyword 'END'
```

**Cause**: A procedure, function, `if`, `for`, `while` or `switch` is not closed when the next one begins or the file ends, a `repeat` block has no
`until`, or an `else` or `until` stands where nothing is open that it could belong to.
**Fix**: Add the missing `end`, or `until expression` at the end of the repeat block.

---

## Semantic Errors (Types and Declarations)

These occur after parsing when the compiler checks meaning and correctness.

### Undefined variable / procedure / function

```text
error: Undefined variable 'COUNT'
error: Undefined function 'CALCULATE'
```

**Cause**: Using a name that has not been declared. A call of an unknown name is reported as an undefined function, also as a statement.
**Fix**: Declare it, include the file that contains it, or check for typos (names are case-insensitive). Enum members are written `EnumName.Member`.

### Name is not exported

```text
error: 'COUNTER' is not exported by timer.zap (#NOEXPORT)
```

**Cause**: The name is marked `#NOEXPORT` in a module, so only that module can use it. A hidden type in a declaration is reported as unknown.
**Fix**: Use a procedure or function of the module, or remove `#NOEXPORT`.

### Use of uninitialized variable

```text
error: Use of uninitialized variable 'X'
```

**Cause**: A local variable is read before it has a value on every path to that place, also in the initializer of another local.
**Fix**: Give it an initial value: `byte x = 0`.

### Variable already defined

```text
error: Variable 'X' already defined
error: Enum 'STATE' already defined
```

**Cause**: Declaring a variable (constant, enum, procedure, function) with a name that is already in use.
**Fix**: Use a different name. In a `.module` file you can mark a name that only the module needs with `#NOEXPORT`; other files may use the same name then.

### Name conflicts with an existing one

```text
error: Variable 'STATE' conflicts with existing enum
```

**Cause**: A global name belongs to one identifier: a variable cannot have the name of an enum, struct, union, procedure or function, and so on. Upper and lower case do not matter.
**Fix**: Rename one of them, or mark it `#NOEXPORT` when the two are in different modules.

### Program must have main()

```text
error: Program must have a 'main()' procedure
```

**Cause**: No `proc main()` found in the program.
**Fix**: Every ZAP! program needs a `proc main() ... end` as the entry point.

### main() or a constructor with parameters

```text
error: 'MAIN' cannot have parameters: it is called by the start code, not by the program
error: 'CONSTRUCTOR' cannot have parameters: it is called by the start code, not by the program
```

**Cause**: Nobody could pass the arguments, also a default value is not used.
**Fix**: Use local or global variables.

### Struct or union without fields

```text
error: Struct 'NOTHING' has no fields
error: Union 'NOTHING' has no fields
```

**Cause**: The size of such a type would be 0.
**Fix**: Add a field or remove the definition.

### FOR step cannot be 0

```text
error: FOR step cannot be 0
```

**Cause**: The step is a constant with the value 0, the loop would never reach its end. The value of a variable is not checked.
**Fix**: Use another step, or a `while` loop.

### The ^ of a pointer belongs to its name

```text
error: The '^' of a pointer belongs to its name: write 'byte ^p'
```

**Cause**: A `^` in front of the type: `^byte p`, a field `^Node next`, a parameter `proc f(^byte s)`, a result `func ^byte f()`.
**Fix**: Write the `^` in front of the name, in every place: `byte ^p`, `Node ^next`, `proc f(byte ^s)`, `func byte ^f()`.

### A pointer has no fields

```text
error: A pointer has no fields: write '^' in front of '.'
```

**Cause**: `p.field` or `s.next.field` with a pointer `p` or a pointer field `next`: the struct is behind the pointer.
**Fix**: Write `p^.field` and `s.next^.field`.

### FOR step must be a number

```text
error: FOR step must be a number, not an address
```

**Cause**: The step of a `for` loop is an address: the name of an array, a pointer or a string. A pointer as the variable moves by
elements, its step is a number, too.
**Fix**: Use a number.

### FOR loop variable must be a number or a pointer

```text
error: FOR loop variable must be a number or a pointer
```

**Cause**: The variable of a `for` loop is the name of an array or a struct.
**Fix**: Count with a `byte`, `word`, `long` or a pointer, and use it as an index.

### Enum member is used before it has a value

```text
error: Enum member 'STATE.DONE' is used before it has a value
```

**Cause**: The value of an enum member uses the member itself or one that is written below it.
**Fix**: Change the order: a value can use the members above it.

### CONST must have initializer

```text
error: CONST must have initializer (expression, list, or string)
```

**Cause**: A `const` variable declared without a value.
**Fix**: Provide an initial value: `const byte MAX = 100`.

### Constant expression required

```text
error: Constant expression required
error: 'COUNT' is not a const
```

**Cause**: The value of a `const`, an array size, a fixed address or an `enum` value depends on a variable, a function call or the address of a variable.
**Fix**: Use numbers, constants, enum members, `SIZEOF()`, `LOW()`, `HIGH()` and operators only.

### Constant does not fit

```text
error: Constant value 300 (0x12C) does not fit in BYTE (0-255)
error: Constant value -200 does not fit in BYTE (-128 to 255)
error: Argument 1 of 'DRAW': constant value 300 (0x12C) does not fit in BYTE (0-255)
error: POKE() value: constant value 300 (0x12C) does not fit in BYTE (0-255)
error: Constant value with 71 bits does not fit in LONG
error: A number in a constant expression has more than 1024 bits
error: Enum value 300 out of range for byte
error: CASE label out of range for BYTE
```

**Cause**: The constant is larger than the type can hold, or a negative constant is lower than -128 (BYTE) or -32768 (WORD). The result of constant arithmetic is exact: `200 + 100` is 300. This holds for every place where a value is stored: declarations, lists, assignments, arguments, default values, `return`, `poke()` and the start of a `for` loop.
**Fix**: Use a wider type or take a part of the value with `LOW()` / `HIGH()`.

### Number does not fit in 32 bits

```text
error: Number 4294967296 does not fit in 32 bits
```

**Cause**: The largest number is 4294967295 ($FFFFFFFF).
**Fix**: Check the digits.

### Array initializer size mismatch

```text
error: Array initializer size mismatch: 3 value(s) for 2 element(s)
```

**Cause**: The number of values differs from the declared size, in the outer list, in the list of one row or in the list of an array field.
**Fix**: Write all values or leave the first size out: `byte a[] = {1, 2, 3}`.

### Other errors in initializers

```text
error: Array initializer mixes lists and values
error: Initializer of an array must be a list
error: Initializer of a scalar must be an expression
error: Initializer of struct 'POINT' must be a list
error: Struct 'POINT' has 2 field(s) but 1 value(s) provided
error: String length 5 + 1 = 6 exceeds array size 5
error: A string cannot be one element of a BYTE array (one character is 'A')
error: Only the size of the first dimension can be left out
error: Invalid array initializer
```

**Cause**: The form of the list does not fit the type: `{ {1, 2}, 3, 4}`, a list for one number, one number for an array or a struct, strings in a list for a `byte` array with one dimension, `byte z[2][]`. A string needs a place for its terminating 0, too.
**Fix**: Write one list for every row, struct and array field, see [Multidimensional Arrays](ZAP_LANGUAGE_REFERENCE.md#multidimensional-arrays).

### Initializers of unions

```text
error: Union 'U' takes one value, for its first field or for a named one { .FIELD = value }
error: Union 'U' has no field 'X'
error: Only one field of a union can have a value
error: Only a value for a union can name its field
error: Initializer of union 'U' must be a list
```

**Cause**: The fields of a union share their memory, so only one of them can have a value. A struct needs a value for every field in their order, without names.
**Fix**: `U u = {1}` for the first field, `U u = {.w = $1234}` for another one.

### Array or address outside of the memory

```text
error: Array 'Z' has 65536 bytes, more than fit into memory
error: 'Z' has 300 bytes at $FF00 and ends behind $FFFF
error: Address $12345 does not fit in 16 bits
error: Array dimension must be positive
```

**Cause**: The address space ends at `$FFFF`; a size is at least 1.
**Fix**: Check the sizes and the address behind `@`.

### STATIC and CONST cannot be combined

```text
error: STATIC and CONST modifiers cannot be combined
```

**Cause**: Using both `static` and `const` on the same variable.
**Fix**: Use one or the other. `const` is compile-time; `static` is runtime-persistent.

### PORT modifier restrictions

```text
error: PORT modifier requires address specification with @
error: 'PAD' is a port struct and requires address specification with @
error: 'PAD' is a port struct and can only be a global variable
error: PORT modifier cannot be used on arrays
error: PORT variable cannot have initializer
```

**Cause**: `port` variables (a number, or a struct whose fields are all ports) must have a fixed address and cannot be arrays or initialized.
**Fix**: Declare as `port byte REG @$D000`.

### Modifier at the beginning of a line (warning)

```text
warning: #ZP at the beginning of a line belongs to the declaration above it (line 1): a modifier stands at the end of its declaration
```

**Cause**: `#ZP`, `#KEEP` … are written behind a declaration. At the beginning of a line they belong to the declaration above, also when another one
follows in the same line: `byte a` and in the next line `#ZP byte b` puts `a` into the zero page, not `b`.
**Fix**: Write the modifier at the end of the declaration that it is meant for: `byte b #ZP`.

---

## Semantic Errors (Expressions)

### Cannot dereference non-pointer

```text
error: Cannot dereference non-pointer
```

**Cause**: Using `^` on a value that is not a pointer.
**Fix**: Ensure the variable is declared as a pointer type (e.g., `byte ^ptr`).

### Cannot add two pointers

```text
error: Cannot add two pointers
```

**Cause**: Adding two pointer values together (e.g., `ptr1 + ptr2`).
**Fix**: Add a numeric offset to a pointer instead: `ptr + 5`.

### A pointer can only be moved by a number

```text
error: A pointer can only be moved by a number, not by a pointer
```

**Cause**: `p -= q` with two pointers.
**Fix**: `p -= n` moves p by n elements. The distance of two pointers is a number: `word n = p - q`.

### Division by zero

```text
error: Division by zero
error: Division by zero in constant expression
```

**Cause**: Dividing by zero in a constant expression or detected at compile time.
**Fix**: Check divisor values.

### Negative shift count

```text
error: Negative shift count
```

**Cause**: The number of bits of `<<` or `>>` is a constant below 0, such as `a << (N - 2)` with `N` = 1.
**Fix**: Shift in the other direction with a positive number.

### Array index out of bounds

```text
error: Array index 10 is out of bounds for array dimension 0 with size 10
```

**Cause**: A constant array index exceeds the array size. Indices and dimensions are counted from 0: in `m[4][5]`, dimension 0 has size 4 and dimension 1 size 5. The same is checked for named constants,
enum members and arithmetic with them (`arr[N]` with `const byte N = 10`), and for arrays in structs.
**Fix**: For `byte arr[10]`, valid indices are 0 through 9. The address behind the last element is `@arr + 10`, not `@arr[10]`.

### Array index must be BYTE or WORD

```text
error: Array index must be BYTE or WORD, use LOWW() for a LONG value
error: Array index must be BYTE or WORD, 70000 is too large
error: Array index must be BYTE or WORD, not a pointer
error: Array index must be BYTE or WORD, not a struct
```

**Cause**: The index of an array or a pointer (`arr[i]`, `p[i]`) has another type. An address has only 16 bits.
**Fix**: Use `arr[loww(l)]` for a `long` value. For a pointer, use its distance from the beginning: `arr[p - @arr]`.

### Offset of a pointer must be BYTE or WORD

```text
error: Offset of a pointer must be BYTE or WORD, use LOWW() for a LONG value
error: Offset of a pointer must be BYTE or WORD, 70000 is too large
```

**Cause**: A `long` value is added to a pointer or subtracted from it (`p + l`, `p += l`, `@arr - l`), or is the `step` of a `for` loop with a pointer. An
address has only 16 bits.
**Fix**: Use `p + loww(l)`.

### Array index cannot be negative

```text
error: Array index cannot be negative: -1
```

**Cause**: A constant array index is negative (e.g., `arr[-1]`).
**Fix**: Array indices must be 0 or greater. Only an index of a pointer can be negative (`p[-1]` is `(p - 1)^`).

### Fixed variable address cannot be negative

```text
error: Fixed variable address cannot be negative: -1
```

**Cause**: The `@address` in a fixed-address declaration evaluates to a negative constant (e.g., `byte x @-1`).
**Fix**: Provide a valid memory address (0–65535).

### Read from write-only port

```text
error: Read from write-only port
error: Write to read-only port
```

**Cause**: Reading a variable or field declared with `#WR` (write-only), or writing one declared with `#RD` (read-only); also as the variable of a `for` loop.
**Fix**: Use `#RD #WR` or no direction modifier (`port` alone allows both read and write), if the hardware supports it.

### Invalid pointer comparison

```text
error: Invalid pointer comparison
```

**Cause**: A pointer is compared with a BYTE value, also with a `byte` constant or an enum member with the value 0, or a `for` loop with a number as its
variable has a pointer as its bound. Only pointers, WORD values and the literal `0` are allowed.
**Fix**: Compare with an address (`p == @x`) or with a `word`; for null use `0` or a `const word`.

### Operator '~' cannot be used with a pointer

```text
error: Operator '~' cannot be used with a pointer
error: Operator '-' cannot be used with a pointer
```

**Cause**: `~p` or `-p` of a pointer, or of an address like `-@table`.
**Fix**: Store the address in a `word` first. The distance of two pointers (`p - q`) is a number already.

### Cannot take address of this expression

```text
error: Cannot take address of this expression
```

**Cause**: `@` is used with a value that is not stored in memory, such as `@(i + 1)`.
**Fix**: Use `@` with a variable, an array element, a struct field, `p^`, a procedure or a function.

### A constant has no address

```text
error: A constant has no address (only constant arrays and structs are in memory)
```

**Cause**: `@` is used with a named constant or an enum member. The compiler writes its value into the instructions.
**Fix**: Use a variable or a constant array (`const byte table[1] = {5}`, `@table`).

### An address does not fit into a BYTE, use LOW() or HIGH()

```text
error: An address does not fit into a BYTE, use LOW() or HIGH()
error: A string is an address, it does not fit into a BYTE (one character is 'A')
error: Argument 1 of 'DRAW': an address does not fit into a BYTE, use LOW() or HIGH()
```

**Cause**: The value of a pointer, the address of a variable or a routine, or a string is stored into a `byte`. A value computed from the address of a routine (`@f * 2`, `@f & 255`, `@f - @g`) is still an address. In a `byte` of constant data the distance of two variables (`@x - @y`) gets this
message, too: only the linker knows whether it fits.
**Fix**: A character has single quotes: `b = 'A'`. Use `low(@name)` and `high(@name)` for the parts of an address, or a `word`.

### SWITCH errors

```text
error: SWITCH expression must be a value
error: CASE label must be constant
error: Duplicate CASE label
```

**Cause**: The `switch` expression is an array name or a struct; a `case` value depends on a variable or a function call; two `case` values are the same.
**Fix**: `case` accepts every constant expression. For run-time values use `if` / `elseif`.

### Type mismatch with a struct

```text
error: Type mismatch: expected BYTE, got struct 'POINT'
error: Type mismatch: expected struct 'POINT', got struct 'SIZE'
error: Type mismatch: expected struct 'POINT' ^, got struct 'POINT'
error: Argument 1 of 'DRAW': expected struct 'POINT', got BYTE
```

**Cause**: A struct is assigned, passed, returned or used as an initial value where a number or a pointer is needed, or the other way round, or it has another struct type. (Numbers of different width are converted.)
**Fix**: Use a field (`here.x`), or `@here` for the address. `^` behind the type means a pointer.

### Struct values in expressions

```text
error: Struct values cannot be used in binary expressions
error: Struct values cannot be used with an operator
error: Condition must be a value, not a struct
error: FOR bound must be a value, not a struct
error: FOR step must be a value, not a struct
error: POKE() address must be a value, not a struct
error: PEEK() address must be a value, not a struct
```

**Cause**: Using a struct as a number: `here + 1`, `!here`, `if here`. Only `==` and `!=` work with two structs.
**Fix**: Access individual fields: `here.x + 1`.

---

## Semantic Errors (Functions and Procedures)

### Wrong number of arguments

```text
error: Procedure 'DRAW' expects 3 parameters, but 2 were provided
error: Function 'ADD' expects 2 parameters, but 4 were provided
error: Parameter 'X' of 'DRAW' has no default value, the argument cannot be omitted
```

**Cause**: Calling with the wrong number of arguments.
**Fix**: Match the parameter count. Use `,` for skipped default parameters: `draw(1, , 3)`.

### Argument width mismatch

```text
error: Argument 1 of 'DRAW': cannot pass WORD to BYTE parameter, use LOW() or HIGH()
error: Argument 2 of 'CALC': cannot pass LONG to BYTE parameter, use LOW()/HIGH()/LOWW()/HIGHW()
error: Argument 1 of 'MOVE': cannot pass LONG to WORD parameter, use LOWW() or HIGHW()
error: Argument 1 of 'SHOW': cannot pass LONG to pointer parameter, use LOWW() or HIGHW()
error: Default value of parameter 'COLOR': cannot pass WORD to BYTE parameter, use LOW() or HIGH()
```

**Cause**: Passing a wider type to a narrower parameter would silently truncate data. A pointer parameter has 16 bits like a WORD.
**Fix**: Use explicit narrowing functions: `LOW()`, `HIGH()` for WORD-to-BYTE; `LOWW()`, `HIGHW()` for LONG-to-WORD. Constants that fit in the parameter type are allowed (e.g., `foo(42)` is valid for a BYTE parameter).

### PEEK/POKE type errors

```text
error: PEEK() address must be BYTE or WORD, use LOWW() or HIGHW() for LONG values
error: POKE() value must be BYTE, use LOW() or HIGH() for WORD values
error: POKE() value must be BYTE, use LOW()/HIGH()/LOWW()/HIGHW() for LONG values
```

**Cause**: PEEK/POKE operate on single bytes. Address must fit in 16 bits; value must be 8 bits.
**Fix**: Use narrowing functions as suggested in the error message.

### HIGH() of a BYTE expression (warning)

```text
warning: HIGH() of a BYTE expression is always 0
```

**Cause**: A BYTE value has no high byte. Often a WORD operand was intended: `HIGH(b + 1)` is computed in 8 bits.
**Fix**: Make the argument a WORD (assign it to a `word` variable first), or remove the call. Constants and enum members do not produce the warning.

### RETURN without a value

```text
error: RETURN in function must have an expression
```

**Cause**: A function has to return a value of its type.
**Fix**: Write the value behind `return`.

### Function must have RETURN

```text
error: FUNC must have RETURN
```

**Cause**: A function has no `return` statement outside of `if`, loops and `switch`.
**Fix**: Add `return expression` at the end of every function.

### Procedure cannot return a value

```text
error: RETURN in a procedure cannot have a value (only a function returns one)
```

**Fix**: Use `func` with a result type, or `return` without a value.

### Interrupt handlers (#INTERRUPT)

```text
error: RTI in a procedure with #INTERRUPT: the compiler restores the registers and adds RTI itself (leave the procedure with 'return', or write it completely in assembler: #INTERRUPT #ASM)
error: 'VBI' is an interrupt handler (#INTERRUPT) and cannot be called
error: 'VBI' is an interrupt handler (#INTERRUPT) and cannot be called (JSR in 'INSTALL')
error: Interrupt handler 'VBI' cannot have parameters
error: #INTERRUPT is only for procedures: an interrupt handler has no result
error: 'MAIN' cannot be an interrupt handler
```

**Cause**: The processor starts the handler. `RTI` expects the flags on the stack in addition to the return address, which `JSR` does not put there. `RTI` in an `asm` block would leave the saved registers on the stack.
**Fix**: Put code that is needed elsewhere, too, into an ordinary procedure. See
[Interrupt Handlers](ZAP_LANGUAGE_REFERENCE.md#interrupt-handlers-interrupt).

### ASM block leaves an interrupt handler (warning)

```text
warning: RTS leaves a procedure with #INTERRUPT without restoring the registers (use 'return', or write it completely in assembler: #INTERRUPT #ASM)
warning: JMP $E462 leaves a procedure with #INTERRUPT without restoring the registers (use 'return', or write it completely in assembler: #INTERRUPT #ASM)
```

**Cause**: The saved registers stay on the stack, so the program continues at a wrong address. `JMP` is reported when its target is not a label in the `asm` blocks of the procedure, `RTS` when no block calls a subroutine inside of the blocks.
**Fix**: Use `return`, or write the whole handler in assembler (`#interrupt #asm`), where this is allowed. See
[Interrupt Handlers](ZAP_LANGUAGE_REFERENCE.md#interrupt-handlers-interrupt).

### Default parameter values

```text
error: In procedure 'DRAW': non-default parameter 'Y' cannot follow parameters with default values
error: Default value of parameter 'X' of 'F' depends on itself
```

**Fix**: Put parameters with default values last. A default value must not call the same function without the argument.

---

### A struct argument cannot wait on the stack

```text
error: A struct argument with 80 bytes cannot wait on the stack while another argument calls the same routine: store the result of that call in a variable first
```

**Cause**: In `f(big, f(other, 1))` the inner call overwrites the parameters of the outer one. The first argument waits on the stack of the processor, which has only 256 bytes; structs with more than 64 bytes are too large for it.
**Fix**: `n = f(other, 1)`, then `f(big, n)`.

### Recursive call overwrites a variable (warning)

```text
warning: Recursive call of 'FAC' overwrites N of 'FAC', which is needed after the call (local variables are not stored on a stack)
warning: Recursive call of 'WALK' overwrites a hidden variable of a FOR loop of 'WALK', which is needed after the call (local variables are not stored on a stack)
```

**Cause**: Locals and parameters have fixed addresses. The inner call changes them.
**Fix**: Use a loop, or keep the values in an array that serves as a stack.

### Routine used by an interrupt handler and by the main program (warning)

```text
warning: 'TRIPLE' is called by the interrupt handler 'VBI' and by the main program: an interrupt during the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)
warning: 'TRIPLE' is called by the interrupt handler 'VBI' and by 'DLI': an interrupt during the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)
```

**Cause**: Local variables, parameters and temporaries of a routine have fixed addresses. When the interrupt comes while the main program is in the routine, the handler calls it again and changes them. Routines that use no such memory are not reported.
**Fix**: Mark the routine `#copy` (the handler gets its own copy), or disable the interrupts around the call. When the handler reaches it through another routine, that one needs `#copy`, too. See
[Routines Called by Interrupt Handlers](ZAP_LANGUAGE_REFERENCE.md#routines-called-by-interrupt-handlers-copy).

### Copies for interrupt handlers (#COPY)

```text
error: #COPY is not for an interrupt handler: nothing calls it
error: 'ADVANCE' cannot be copied for the interrupt handler 'ON_IRQ' (#COPY): its ASM block defines 'done'
```

**Cause**: `#copy` makes copies of a routine for the handlers that call it; a handler is not called. A label or an
equate in an `asm` block of the routine would exist twice.
**Fix**: Remove `#copy` from the handler. For the routine: use cheap local labels (`@done`), which belong to the
routine's own label, or write the code without a label of its own, or disable the interrupts around the call
instead.

### FOR loop never ends (warning)

```text
warning: FOR loop never ends: BYTE variable 'I' cannot reach the bound 256
```

**Cause**: The loop variable wraps around before it reaches the bound.
**Fix**: Use a `word` loop variable, or another bound. The warning is not reported when the loop contains `break` or `return`.

### Value that nobody uses (warning)

```text
warning: The value of 'TOTAL' is never used (declare it with #KEEP when it has to be computed all the same)
```

**Cause**: A local variable gets values, but nothing in the program uses them: it is never read, or only for its own next value (`total += 1`) or for another variable that nobody
uses. The compiler leaves out such assignments with the computation of the value, see [Dead Code Elimination](ZAP_LANGUAGE_REFERENCE.md#dead-code-elimination).
**Fix**: Use the value or remove the variable; call a function whose result is not needed as a statement (`f()`). In a measurement of the speed put `#KEEP` behind the declaration.

---

## Semantic Errors (Assignment)

### Cannot assign to const

```text
error: Cannot assign to const variable 'MAX'
error: Cannot assign to field of const struct 'CONFIG'
error: Cannot assign to element of const array 'TABLE'
error: Cannot write through pointer to const 'TABLE'
```

**Cause**: Attempting to modify a `const` value at runtime: the constant itself, any element or
field of it (also nested: `c.inner.x`, `c.list[1]`, `table[1][0]`), or its memory through its
address (`(@table + 1)^`). The name is the constant that would change. Every routine is checked,
also one that is never called. A constant pointer (`const byte ^SCREEN = $BC40`) is no
exception: the pointer cannot change, but `SCREEN^ = 1` and `SCREEN[3] = 1` write to the memory
it points to and are allowed, and so is `poke()`, which writes to any address.
**Fix**: Remove the `const` modifier if the value needs to change.

### Left side not assignable

```text
error: Left side of assignment is not assignable
```

**Cause**: The left side of `=` is not a valid target (not a variable, array element, struct field, or pointer dereference), for example a function call.
**Fix**: Ensure the left side is a writable l-value. A pointer returned by a function is written through with `f()^ = …` or `f()[i] = …`.

---

## Code Generation Errors

### Math stack overflow

```text
error: Math stack overflow: requires more than 8 slots. Simplify the expression.
```

**Cause**: An arithmetic expression is too deeply nested for the compiler's evaluation stack.
**Fix**: Break the expression into smaller parts using temporary variables.

### Expression too complex

```text
error: Expression too complex: 20 values wait for the right operand at the same time, the limit is 16. Store a part of it in a variable.
error: Expression is nested too deeply
error: Expression has more than 1000 operators: store a part of it in a variable
error: Nested too deeply: move a part into a procedure or store it in a variable
```

**Cause**: A left operand waits on the CPU stack while the right one is computed: `a - (b - (c - d))` keeps two values. Long chains such as `a + b + c + …` need none. Parentheses and unary operators can be nested 500 times. An expression has at most 1000 binary operators, also counted in its arguments and indices: every operator is a level of recursion in the compiler. The last message is about statements inside of each other: it comes at several thousand levels.
**Fix**: Store a part of the expression in a variable; call a procedure for the inner statements.

---

## CLI Errors

Errors in the command line start with `<cli>:1:1:` and are followed by the list of options.

### Unknown option or extra argument

```text
error: Unknown option '--cpu' (use -6502 to compile for the 6502; the default is the 65C02)
error: Unexpected argument 'b.zap': the source file is already 'a.zap'
error: -o requires an output filename
```

**Cause**: A typing error, an option that does not exist, a missing value or a second source file. The compiler takes one source file; other files are included with `.include`.

### Name of --keep-globals

```text
error: --keep-globals: the program has no global or static variable 'RESLUT'
```

**Cause**: The option names something that is no variable, a constant or a local variable that is not `static`.
**Fix**: Write the name of a global variable, or `ROUTINE.NAME` for a `static` variable of a routine; several names have a comma between them (without spaces).

### ZPSTART value out of range

```text
error: -ZPSTART value must be 0-255, got 300
```

**Cause**: The zero-page start address is outside the valid 8-bit range.
**Fix**: Use a value between 0 and 255.

### File that cannot be opened

```text
error: Cannot open 'game.zap': No such file or directory
error: Cannot open 'out/game.s': Permission denied
```

**Cause**: The source file, an included file or the configuration of the linker does not exist or cannot be read, or the output cannot be written.
**Fix**: Check the path and the permissions.

### Configuration file errors

```text
error: Cannot resolve ZEROPAGE start address from 'linker.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
```

**Cause**: The `-cfg` flag points to a file that is no configuration of ld65, or one without a zero page.
**Fix**: Verify the file path and ensure it contains a ZEROPAGE memory segment.

---

## Tips for Debugging

1. **Read the line number** — The error always points to the exact location.
2. **Check the line above** — Sometimes the real problem is on the previous line (e.g., missing `end`).
3. **Case does not matter** — ZAP! is case-insensitive for identifiers, so `myVar` and `MYVAR` are the same.
4. **Declare before use** — All variables must be declared before their first use.
5. **Declarations first** — Inside procedures/functions, all local variable declarations must come before any statements.
6. **Use the IDE** — The VS Code extension shows errors inline with 1.5-second delay after typing.
