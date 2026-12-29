# Rules of the ZAP language

Every statement of the [language reference](../docs/ZAP_LANGUAGE_REFERENCE.md), the [known limitations](../docs/KNOWN_LIMITATIONS.md)
and the [grammar](../docs/grammar.ebnf) that a test can check, with a number and a link to its place. The test cases in
`tests/cases/` name the rules that they check: `;; case NAME  rule: FOR-6, FOR-9`.

```bash
python3 tests/run_cases.py --rules              # the rules without a test, and the numbers for every area
python3 tests/run_cases.py --rules FOR SWITCH   # only these areas, with the names of their cases
```

The sign behind the number says what the tests have to show:

| Sign | Necessary tests |
| --- | --- |
| (+) | what the rule allows: a program with the right result |
| (-) | what the rule forbids: an error or a warning with its exact text |
| (+-) | both |

- The documentation decides what is right. A rule is only its short form; when the two differ, one of them has to be corrected.
- A number is never used for another rule. A new rule gets the next number of its area, a rule that is gone leaves a gap.
- A change of the language changes the documentation, the rule and its cases.

## LEX — Names, comments, numbers

### [Case Sensitivity](../docs/ZAP_LANGUAGE_REFERENCE.md#case-sensitivity)

- **LEX-1** (+-) Upper and lower case do not matter in keywords and names: `myVar` and `MYVAR` are the same variable, a second declaration is an error.
- **LEX-2** (+) Strings and character literals keep upper and lower case.

### [Names](../docs/ZAP_LANGUAGE_REFERENCE.md#names)

- **LEX-3** (-) A name belongs to one identifier: two global variables, constants, procedures, functions, structs, unions or enums cannot have the same name, also when they are of different kinds. A global variable, constant, procedure or function cannot have the name of a symbol of `.define` or `-D`.
- **LEX-4** (+) A parameter or a local variable hides a global identifier with the same name in its routine.
- **LEX-5** (+) `E.MEMBER` and `sizeof(S)` mean the enum and the struct, also when a local variable has the name `E` or `S`, unless this variable is a struct.

### [Comments](../docs/ZAP_LANGUAGE_REFERENCE.md#comments)

- **LEX-6** (+) `;` starts a comment up to the end of the line, also behind a statement or a declaration.
- **LEX-7** (+-) `/* … */` is a comment that may span several lines; it cannot contain another one, and without `*/` it is an error.

### [Program Structure](../docs/ZAP_LANGUAGE_REFERENCE.md#program-structure)

- **LEX-13** (+) The end of a line means nothing for statements and declarations: an expression can go on in the next line, a line can have several statements. Directives, `;` comments and `asm` blocks end with the line; the `(` of a call stands right behind the name and in its line, the value of `return` in the line of `return`.
- **LEX-14** (+) `^` behind a value is the exclusive or when an operand follows in the same line, else a dereference; behind a number literal it is always the exclusive or (behind `(5)` it is a dereference before `-`).
- **LEX-15** (+-) The last line of a file needs no line end; what is still open at the end of the file (a routine, a string, a comment) is an error there.

### [Data Types](../docs/ZAP_LANGUAGE_REFERENCE.md#data-types)

- **LEX-8** (+-) Numbers are decimal (`42`), hexadecimal (`$2A`, `0x2A`) or binary (`%101010`, `0b101010`). A letter, digit or `_` directly behind a number is an error (`0b12`, `123abc`).
- **LEX-9** (+) Zeros at the beginning of a number do not matter: `007` is 7.
- **LEX-10** (+-) A number has at most 32 bits.

### [Arithmetic Operators](../docs/ZAP_LANGUAGE_REFERENCE.md#arithmetic-operators)

- **LEX-11** (+) Behind a name, a number, `)` or `]` the sign `%` is the operator, also without spaces: `a%10`.
- **LEX-12** (+) Anywhere else `%` followed by 0 or 1 begins a binary number: `a + %10` is a + 2, `a ^ %10` the exclusive or with 2.

## TYPE — Types and the values that fit

### [byte](../docs/ZAP_LANGUAGE_REFERENCE.md#byte---8-bit-unsigned-integer)

- **TYPE-1** (+) A `byte` has 8 bits without a sign, 0 to 255.

### [word](../docs/ZAP_LANGUAGE_REFERENCE.md#word---16-bit-unsigned-integer)

- **TYPE-2** (+) A `word` has 16 bits without a sign, 0 to 65535.

### [long](../docs/ZAP_LANGUAGE_REFERENCE.md#long---32-bit-unsigned-integer)

- **TYPE-3** (+) A `long` has 32 bits without a sign, 0 to 4294967295.

### [Negative Numbers and Two's Complement](../docs/ZAP_LANGUAGE_REFERENCE.md#negative-numbers-and-twos-complement)

- **TYPE-4** (+) A negative constant is stored as two's complement in the width of its place: `-5` is $FB, $FFFB or $FFFFFFFB.
- **TYPE-5** (+-) A negative constant is accepted in initializers, assignments, arguments, `const` and `enum` values, `return` and `case`, down to -128 (`byte`), -32768 (`word`) and -2147483648 (`long`).
- **TYPE-6** (+-) A constant, also the result of a constant expression, has to fit into its place: initializers, lists, assignments, arguments, default values, `return`, `poke()`, `case`, start of a `for` loop.
- **TYPE-7** (+) A variable that is wider than its place is cut to the width of the place: `b = w` stores the low byte.
- **TYPE-8** (+) The result of an operation at run time wraps modulo the size of the type.

### [Expression Width and Promotion](../docs/ZAP_LANGUAGE_REFERENCE.md#expression-width-and-promotion)

- **TYPE-9** (-) An address, the value of a pointer and a string do not fit into a `byte`; a value computed from the address of a routine is an address, too (its bytes are taken with `low()` / `high()`).

## CHAR — Characters and strings

### [Character Literals](../docs/ZAP_LANGUAGE_REFERENCE.md#character-literals)

- **CHAR-1** (+) `'A'` is the code of one character and has the type `byte`.
- **CHAR-2** (-) A character literal has exactly one character.
- **CHAR-3** (-) `"A"` is the address of a text, not a character: it does not fit into a `byte`.
- **CHAR-4** (+) `\n` is 10, `\t` is 9, `\0` is 0; `\"`, `\'` and `\\` are the characters themselves.
- **CHAR-5** (+-) `\xHH` has 1 or 2 hexadecimal digits.
- **CHAR-6** (+-) `\OOO` has 1 to 3 octal digits and a value up to 255.
- **CHAR-7** (+-) `\bBBBBBBBB` has 1 to 8 binary digits.
- **CHAR-8** (+) The escapes work in strings as well; `\0` in the middle of a string does not end it.
- **CHAR-9** (-) Characters above 127 cannot be written directly in strings and character literals.
- **CHAR-10** (-) A string and a character literal end in their line: a line end inside of them is an error, as in C.

## CONST — Constants

### [const](../docs/ZAP_LANGUAGE_REFERENCE.md#const---constant-values)

- **CONST-1** (+-) `const` is possible for scalars, pointers, arrays and structs, global and local; it needs an initializer, which is a constant expression.
- **CONST-2** (-) A constant cannot be assigned: neither a scalar or pointer, nor an element, nor a field, also a nested one. Routines that nobody calls are checked, too.
- **CONST-3** (+) The memory behind a constant pointer can be read and written: `SCREEN^ = 1`, `SCREEN[3] = 1`, `x = (SCREEN + 3)^`.
- **CONST-4** (+) Constant scalars and pointers have no memory, their values are in the instructions: `SCREEN[3] = 1` is one `STA`.
- **CONST-5** (+-) Constant arrays and structs are in memory: `@arr` is their address. Writing through an expression with it (`(@arr + 1)^ = 0`) is an error.
- **CONST-6** (+) Nothing checks where a pointer variable, a parameter or the address in `poke()` points: a write through it changes a constant array.

### [Constant Expressions](../docs/ZAP_LANGUAGE_REFERENCE.md#constant-expressions)

- **CONST-7** (+) A constant expression consists of numbers, characters, scalar constants, enum members, `SIZEOF()`, `LOW()`, `HIGH()`, `LOWW()`, `HIGHW()` of constants and all operators.
- **CONST-8** (-) It is required in `const` declarations, array sizes, fixed addresses, `enum` values and `case` labels: a variable or a call is an error there.
- **CONST-9** (+) Constants, enums and structs can be used before they are declared.
- **CONST-10** (-) Constants that depend on each other are an error.
- **CONST-11** (+-) The result is exact, without overflow (`200 + 100` is 300) and then has to fit into its place; `<<` is exact, too. A number with more than 1024 bits on the way is an error.
- **CONST-12** (+) `~x` is -x - 1; a negative result of an expression with `~` is the unsigned number with these bits in the width of the expression: `~$0F` is $F0 in a `byte` and $FFF0 in a `word`.
- **CONST-13** (+) `/`, `%`, `>>` and comparisons work with the bit pattern of a negative number in the width of the expression: `(5 - 15) / 5` in a `word` is 65526 / 5. Such a constant counts by its widest operand, not by its value, and is a number without a sign (as a step of `for` it counts upwards). It is computed as at run time: everything in it wraps in the width of the expression (`x + (-5 / 2 + 200)` in a `byte` is x + 69). When it is a whole value for a place, or a constant is required, a result that does not fit into the width is an error. A comparison, `!`, `&&`, `||` and `low()` … in it have their own width. A division by such a part is no error when it is 0, nor is a negative count.
- **CONST-14** (-) Division by zero in a constant expression is an error.

## STATIC — Static local variables

### [static](../docs/ZAP_LANGUAGE_REFERENCE.md#static---static-local-variables)

- **STATIC-1** (+) A `static` variable keeps its value between the calls of its routine.
- **STATIC-2** (+) Its initializer is evaluated once, at the start of the program, behind those of the global variables; not when the routine is not in the program, because nothing calls it or uses its address.
- **STATIC-3** (-) `static` is only for local variables.
- **STATIC-4** (-) `static` needs an initializer.
- **STATIC-5** (-) `static` and `const` cannot be combined.
- **STATIC-6** (+) `static` and `volatile` can be combined.
- **STATIC-7** (-) Its initializer runs before any routine: it cannot read a parameter or another local variable, except constants, static variables in front of it and variables at a fixed address. Arrays and structs are not checked (DECL-12).

## VOL — Volatile variables

### [volatile](../docs/ZAP_LANGUAGE_REFERENCE.md#volatile---variables-shared-with-interrupts-or-hardware)

- **VOL-1** (+) Every read and every write of a `volatile` variable in the source is performed exactly once, in the order of the statements, with all its bytes; only `v += n` may leave out the high bytes that do not change (not of a port).
- **VOL-2** (+) `low(v)`, `high(v)`, `loww(v)` and `highw(v)` read only the bytes that they return; `high(v)` of a `byte` (0, FN-2) reads it.
- **VOL-3** (+) A `volatile` index is read again for every access; a `volatile` bound of `for` is read once.
- **VOL-4** (+) `volatile` is possible for scalars, arrays and structs, global and local; a volatile struct is copied from its first byte to its last one.
- **VOL-5** (-) `volatile` and `const` cannot be combined.
- **VOL-6** (+) Variables with a fixed address and ports are always volatile.
- **VOL-7** (+) A `volatile` pointer and the data behind it are volatile: every `p^`, `p^.field`, `p[i]` and `(p + n)^` is performed; also for an array of such pointers.

## PORT — Hardware registers

### [port](../docs/ZAP_LANGUAGE_REFERENCE.md#port---hardware-port-variables-port-rd-wr-)

- **PORT-1** (+-) `port` needs an address with `@`.
- **PORT-2** (-) `port` cannot be combined with `const` or `static`.
- **PORT-3** (+-) `port` cannot be an array, a pointer or a local variable. A variable of an ordinary struct can be one: all its fields are ports then, with the `#RD` / `#WR` of the variable.
- **PORT-4** (-) A `port` variable has no initializer.
- **PORT-5** (+-) `#RD` allows only reading, `#WR` only writing; without them both are allowed. An index and a pointer are read, also in the target of an assignment; the variable of a `for` loop is written; `@` does neither, nor does the name of an array field or a row of it (ARR-16).
- **PORT-6** (-) `#RD` and `#WR` need `port`.
- **PORT-7** (-) `port` is a reserved word.
- **PORT-8** (-) The older form `byte X @addr #PORT` still works and gives a warning.
- **PORT-9** (+) `P += n`, `P <<= n` … read a port once and write it once, all its bytes, never with an instruction like `INC` or `ASL` (it writes twice on the 6502).

## ENUM — Enumerations

### [Enums](../docs/ZAP_LANGUAGE_REFERENCE.md#enums---compile-time-named-constants-)

- **ENUM-1** (+) The base type is `byte` or `word`, without it `byte`.
- **ENUM-2** (-) Another base type is an error.
- **ENUM-3** (+) A member without a value is the one before it plus 1 (0 behind -1), the first one is 0.
- **ENUM-4** (+) A value is a constant expression, also with constants, members of other enums and `SIZEOF()` that are declared later.
- **ENUM-5** (+-) A value can use the members above it as `Name.MEMBER`, not itself or the ones below it.
- **ENUM-6** (-) A value has to fit into the base type, also one that results from counting.
- **ENUM-7** (-) A member name exists once in its enum.
- **ENUM-8** (+-) A member is used only as `Name.MEMBER`, so different enums can have the same member names.
- **ENUM-9** (+) A member has the base type of its enum and can be used wherever a constant can: initializers, array sizes, `case`, arithmetic, comparisons.
- **ENUM-10** (+) Enums need no memory.
- **ENUM-11** (+) The name of an enum is a type with its base type: variables, arrays, pointers, fields, parameters and results.

## MODIF — Declaration modifiers

### [Declaration Modifiers](../docs/ZAP_LANGUAGE_REFERENCE.md#declaration-modifiers-keep-noexport-export-rd-wr-asm-interrupt-copy-)

- **MODIF-1** (+) Upper and lower case do not matter in modifiers; several can be combined in any order.
- **MODIF-2** (+) `#KEEP` keeps a procedure, function, variable (also a local one) or constant that nothing uses. Behind several names it belongs to all of them, as every modifier.
- **MODIF-3** (+) Without it procedures, functions and variables that nothing uses are removed.
- **MODIF-4** (+-) `#NOEXPORT` in a module makes the name private: other files cannot use it and may have their own one.
- **MODIF-5** (+) `#EXPORT` changes nothing about the visibility; everything without `#NOEXPORT` is visible.
- **MODIF-6** (+) With `-O1` a routine with `#KEEP` or `#EXPORT` can be called from outside of the program: the result of a function is complete also when the program uses only a part of it. A variable with one of them, also a local one with `#KEEP`, can be read and changed by unknown code that an `asm` block calls.
- **MODIF-7** (-) A modifier at a declaration for which it is not made is an error; a local variable can have only `#KEEP`, `#ZP` and `#BSS`.
- **MODIF-8** (+-) A modifier stands at the end of its declaration, in the line where the declaration ends. At the beginning of a line it belongs to the declaration above it, too, and gives a warning.

## ASM — Assembler

### [Pure Assembly Procedures and Functions](../docs/ZAP_LANGUAGE_REFERENCE.md#pure-assembly-procedures-and-functions-asm)

- **ASM-1** (+) The body of an `#asm` procedure or function is emitted as it is written, without `rts` at the end.
- **ASM-2** (+) The parameters are known in the body as `_NAME$PARAMETER`.
- **ASM-3** (+) An `#asm` function returns a `byte` in A, a `word` or pointer in A and X, a `long` in MATH0.
- **ASM-4** (+) `#asm` can be combined with `#keep`, `#noexport`, `#export`, `#interrupt` and `#copy`.
- **ASM-5** (+) The optimiser does not change the body.
- **ASM-6** (+-) In the line of the head only further modifiers and a comment can follow `#asm`; the body begins in the next line.

## IRQ — Interrupt handlers

### [Interrupt Handlers](../docs/ZAP_LANGUAGE_REFERENCE.md#interrupt-handlers-interrupt)

- **IRQ-1** (+) An `#interrupt` procedure saves and restores the registers that it or its calls change and ends with `rti`; `return` leaves it in the same way.
- **IRQ-2** (+) On the 6502 it switches the decimal mode off.
- **IRQ-3** (+) Its variables, parameters of calls and temporaries are separate from those of the main program.
- **IRQ-4** (-) It has no parameters.
- **IRQ-5** (-) It cannot be called, neither in ZAP nor with `jsr`.
- **IRQ-6** (-) A function, `main()` and a constructor cannot be a handler.
- **IRQ-7** (+) It stays in the program although nothing calls it.
- **IRQ-8** (-) `rti` in an `asm` block of it is an error; `rts` and a `jmp` out of its blocks give a warning.
- **IRQ-9** (+) `rts` gives no warning when a block calls a subroutine inside of the blocks.
- **IRQ-10** (+) With `#asm` the body is emitted as it is written, including the ending.

### [Routines Called by Interrupt Handlers](../docs/ZAP_LANGUAGE_REFERENCE.md#routines-called-by-interrupt-handlers-copy)

- **IRQ-11** (-) A routine that is called by the main program and by a handler, or by two handlers, gives a warning when it has parameters, local variables or temporaries of the compiler (an interrupt during the call overwrites them); one that has none is not reported.
- **IRQ-12** (+) With `#copy` the handler calls its own copy `NAME__HANDLER`, with its own variables, also static ones.
- **IRQ-13** (-) A routine that the handler reaches through another one needs `#copy` on that one, too; otherwise the warning stays.
- **IRQ-14** (+) In the `asm` blocks of a copy `_NAME$x` is the variable of the copy.
- **IRQ-15** (-) A routine whose `asm` block defines a label or an equate cannot be copied.
- **IRQ-16** (-) A handler cannot have `#copy`.
- **IRQ-17** (+) A routine without `#interrupt` that nobody calls and that ends with `rti` or with a `jmp` to the operating system is a handler, too: what it calls has its own variables and temporaries.

## DECL — Declarations

### [Variable Declaration](../docs/ZAP_LANGUAGE_REFERENCE.md#variable-declaration)

- **DECL-1** (+) A declaration is `[const | static | volatile | port] type [^]name [[size]] [@ address] [= initializer] [#modifiers]`.

### [Multiple Declarations](../docs/ZAP_LANGUAGE_REFERENCE.md#multiple-declarations)

- **DECL-2** (+) One declaration can have several names; every one has its own `^`, sizes and initializer.

### [Variable Scope](../docs/ZAP_LANGUAGE_REFERENCE.md#variable-scope)

- **DECL-3** (+-) A global variable is visible in all routines, a local one only in its own.

### [Fixed-Address Variables](../docs/ZAP_LANGUAGE_REFERENCE.md#fixed-address-variables)

- **DECL-4** (+) `@ address` puts a variable at this address, in front of or behind the initializer; the address is a constant expression.
- **DECL-5** (-) The address has 16 bits, and the variable must end inside of the memory.
- **DECL-6** (+) A variable with a fixed address is never removed.

### [Local Variables](../docs/ZAP_LANGUAGE_REFERENCE.md#local-variables)

- **DECL-7** (-) All declarations of a routine come before its first statement.

### [Variable Initialization](../docs/ZAP_LANGUAGE_REFERENCE.md#variable-initialization)

- **DECL-8** (+) The initializer of a global variable is evaluated at the start of the program in the order of the declarations; it can use variables and call functions.
- **DECL-9** (+) The initializer of a local variable is evaluated at every call, also when the variable is never used: its calls happen.

### [Lifetime of Local Variables](../docs/ZAP_LANGUAGE_REFERENCE.md#lifetime-of-local-variables)

- **DECL-10** (+) A local variable keeps its value while its routine runs, also when the routine calls others.

### [Uninitialized Variable Detection](../docs/ZAP_LANGUAGE_REFERENCE.md#uninitialized-variable-detection)

- **DECL-11** (+-) A local scalar or pointer has to get a value on every path before it is read: `if` / `else`, `switch`, loops, `break`, `continue` and `return` are followed.
- **DECL-12** (+) Constants, parameters, variables with a fixed address, the variable of a `for` loop and local arrays and structs count as initialized.
- **DECL-13** (-) The initializer of a local variable can only read what was initialized before it. As in C the local is known in its own initializer and hides a global of its name there; a scalar or pointer has no value yet, an array or a struct counts as initialized (DECL-12).
- **DECL-14** (+) `@x` does not need a value of `x`.
- **DECL-15** (+) An `asm` block that names a local variable (`_PROC$NAME`) counts as an assignment to it.
- **DECL-16** (-) The value of `return` and the values in a struct literal are checked, too.

### [Storage Modifiers](../docs/ZAP_LANGUAGE_REFERENCE.md#storage-modifiers-zp-and-bss)

- **DECL-17** (+-) `#ZP` puts a variable into the zero page before all others; it is an error when there is not enough room.
- **DECL-18** (+) `#BSS` keeps a variable out of the zero page. Both hold for local variables, too.
- **DECL-19** (-) `#ZP` and `#BSS` cannot be combined with each other, with `const`, with a fixed address or with `port`.
- **DECL-20** (+-) `#BSS` cannot be used for a pointer, but for an array of pointers.

## EXPR — Expressions

### [Arithmetic Operators](../docs/ZAP_LANGUAGE_REFERENCE.md#arithmetic-operators)

- **EXPR-1** (+) `+ - * / %` work with 8, 16 and 32 bits; `/` gives the whole part, `%` the remainder.
- **EXPR-2** (-) A division by the constant 0 is an error.

### [Expression Width and Promotion](../docs/ZAP_LANGUAGE_REFERENCE.md#expression-width-and-promotion)

- **EXPR-3** (+) An expression is computed in the width of its target or of its widest operand, whichever is larger, modulo 2^W; then it is cut to the target.
- **EXPR-4** (+) The target is the variable, element, field, parameter or return value that receives the result.
- **EXPR-5** (+) Without a target (condition, operand of another expression) the width is that of the widest operand. An index, the offset of a pointer and the address of `peek()` / `poke()` have a target with 16 bits.
- **EXPR-6** (+) A literal counts by its value: from -128 to 255 it has 8 bits, from -32768 to 65535 16 bits, else 32 bits.
- **EXPR-7** (+) A negative number and the result of `~` have ones in all higher bits: `l & ~$0F` clears 4 bits of a `long`.
- **EXPR-8** (+-) A constant part is computed without overflow and counts by its value: `w == 200 + 100` compares with 300. It has at most 32 bits. Only where the type of a constant decides (SWITCH-2, PTR-9), a named constant, a member of an enum, `sizeof()` and `loww()` have the type that they are declared with.
- **EXPR-9** (+) A comparison is computed in the width of its wider side; `b + a > 255` with two `byte` variables is computed in 8 bits.
- **EXPR-25** (+) Pointer arithmetic has 16 bits, whatever the target is.
- **EXPR-10** (+) Carry and borrow reach the high bytes in a wider target: with `byte` `a` = 100 and `b` = 200 `w = a - b` is $FF9C.

### [Comparison Operators](../docs/ZAP_LANGUAGE_REFERENCE.md#comparison-operators)

- **EXPR-11** (+) `== != < > <= >=` compare without a sign and give the `byte` 1 or 0.
- **EXPR-12** (+-) `==` and `!=` compare two structs of the same size byte by byte, also of different types; another size is an error.
- **EXPR-13** (-) `< > <= >=` and the other operators do not work with structs.

### [Logical Operators](../docs/ZAP_LANGUAGE_REFERENCE.md#logical-operators)

- **EXPR-14** (+) `&&`, `||` and `!` work with the truth value of their operands (0 is false, also for pointers) and give the `byte` 1 or 0.

### [Unary Operators](../docs/ZAP_LANGUAGE_REFERENCE.md#unary-operators)

- **EXPR-15** (+) `-x` is 0 - x and `~x` turns all bits, in the width of the expression; without a target they have the type of x.

### [Bitwise Operators](../docs/ZAP_LANGUAGE_REFERENCE.md#bitwise-operators)

- **EXPR-16** (+) `& | ^` work bit by bit with 8, 16 and 32 bits.
- **EXPR-17** (+) `<<` and `>>` fill with 0. All bits of the count are used; a count as large as the width of the expression or larger gives 0.
- **EXPR-18** (-) A negative constant count is an error.

### [Operator Precedence](../docs/ZAP_LANGUAGE_REFERENCE.md#operator-precedence)

- **EXPR-19** (+) From the weakest to the strongest: `||`, `&&`, `|`, `^`, `&`, comparisons, shifts, `+ -`, `* / %`, unary operators, `[] . ^ ()`.
- **EXPR-20** (+) Operators of the same strength are computed from left to right: `10 - 3 - 2` is 5.
- **EXPR-21** (+) Behind a name `^` in front of `-` is a dereference: `p ^ -1` is `p^ - 1`; the exclusive or is written `p ^ (-1)`.

### [Order of Evaluation](../docs/ZAP_LANGUAGE_REFERENCE.md#order-of-evaluation)

- **EXPR-22** (+) `&&` and `||` begin with the left side; the right side is evaluated only when the left one does not decide.
- **EXPR-23** (+-) All arguments are evaluated before the routine is called, also when one of them calls the same routine; a struct with more than 64 bytes cannot wait for that call, this is an error.
- **EXPR-24** (+) A statement is finished with all its calls before the next one begins.

## ADDR — Addresses

### [Address-Of Operator](../docs/ZAP_LANGUAGE_REFERENCE.md#address-of-operator-)

- **ADDR-1** (+) `@` gives the address of a variable, an array, an element, a row, a field, the data behind a pointer, a procedure or a function; indices can be computed.
- **ADDR-2** (-) A named constant, an enum member and a computed value have no address.
- **ADDR-3** (+) `@` is applied after `^`, `[ ]` and `.`: `@p^` is the value of `p`.
- **ADDR-4** (+) An address fits into a `word` and into a pointer.
- **ADDR-5** (+) The address of data counts in elements: with `word wa[10]` is `@wa + 1` the address of `wa[1]` and `@wa[5] - @wa[2]` is 3. The address of a routine is a `word`.
- **ADDR-6** (+) An address without a computed index can be a value in a constant array or struct, also with `low()`, `high()` and constants added, behind a constant pointer (`@SCREEN^.y`), and the distance of two elements or variables. In a `byte` of constant data the distance has to fit: 255 elements of one array at most; that of two variables only the linker knows, `low()` takes a byte of it. In the list of a variable it is cut like every value (TYPE-7).
- **ADDR-7** (-) An address cannot be a scalar `const`, the size of an array or a `case`.
- **ADDR-8** (+) A routine whose address is used stays in the program, and its variables share no memory with others.
- **ADDR-9** (+) A local variable with the name of a routine hides it: `@name` is the variable.
- **ADDR-10** (+) In `asm` blocks a global variable is `_NAME`, a local one `_PROC$NAME`.

## FN — Built-in functions

### [low / high](../docs/ZAP_LANGUAGE_REFERENCE.md#lowexpr--highexpr)

- **FN-1** (+) `low(x)` and `high(x)` are the bytes 0 and 1 of a `byte`, `word`, `long` or pointer expression, of type `byte`, also in constant expressions.
- **FN-2** (-) `high()` of a `byte` is 0 and gives a warning.
- **FN-3** (-) They have exactly one argument, which is not a struct.

### [loww / highw](../docs/ZAP_LANGUAGE_REFERENCE.md#lowwexpr--highwexpr)

- **FN-4** (+-) `loww(x)` and `highw(x)` are the low and the high `word` of a `long` expression; another type is an error.
- **FN-5** (+) `low(highw(n))` and `high(highw(n))` are the bytes 2 and 3 of a `long`.

### [sizeof](../docs/ZAP_LANGUAGE_REFERENCE.md#sizeofstructname)

- **FN-6** (+-) `sizeof(S)` is the size of a struct or union in bytes, of a type name or a variable of this type; anything else is an error, also a pointer to a struct or an array of structs. It has the type `word`.

### [poke](../docs/ZAP_LANGUAGE_REFERENCE.md#pokeaddr-value)

- **FN-7** (+) `poke(address, value)` writes one byte; the address is any 16-bit expression, also that of constant data.
- **FN-8** (-) The value has to be a `byte` and the address a `byte`, `word` or pointer.
- **FN-9** (+) Every `poke()` and `peek()` in the source is performed.

### [peek](../docs/ZAP_LANGUAGE_REFERENCE.md#peekaddr)

- **FN-10** (+-) `peek(address)` reads one byte; the address is not a `long`.
- **FN-11** (-) The names of the built-in functions cannot be used for procedures and functions.

## ASSIGN — Assignments

### [Compound Assignment Operators](../docs/ZAP_LANGUAGE_REFERENCE.md#compound-assignment-operators)

- **ASSIGN-1** (+) `x op= e` has the value of `x = x op e`, for `+ - * / % & | ^ << >>`, with variables, elements, fields and data behind a pointer.
- **ASSIGN-2** (+) The target is evaluated once: `a[f()] += 1` calls `f` once, and a volatile variable or `peek()` in an index is read once.
- **ASSIGN-3** (+) `a[i] += g()` reads and writes the same element, also when `g` changes `i`; the same for `p^ += g()`.
- **ASSIGN-4** (+-) `p += n` and `p -= n` move a pointer by n elements; the other operators do not work with a pointer, and n is no pointer.

## IF — if

### [if-else Statement](../docs/ZAP_LANGUAGE_REFERENCE.md#if-else-statement)

- **IF-1** (+) `if` runs its body when the condition is not 0, else the `else` part, which is optional; statements can be nested.
- **IF-2** (+) The conditions of an `elseif` chain are tested in order; the first true one runs its body, the rest is skipped, also the evaluation of its conditions.

### [Zero/Non-Zero Evaluation](../docs/ZAP_LANGUAGE_REFERENCE.md#zeronon-zero-evaluation)

- **IF-3** (+) 0 is false and every other value is true for `byte`, `word`, `long` and pointers, with all their bytes: 65536 is true.
- **IF-4** (-) A struct cannot be a condition.

## SWITCH — switch

### [switch Statement](../docs/ZAP_LANGUAGE_REFERENCE.md#switch-statement)

- **SWITCH-1** (+-) The expression is a `byte`, `word`, `long` or pointer value; the name of an array and a struct are errors.
- **SWITCH-2** (+-) A label is a constant expression that fits into the type of the switch expression; variables and calls are errors. The rules of the operators hold in it, too.
- **SWITCH-3** (-) Two labels with the same value are an error.
- **SWITCH-4** (+) Several labels below each other share the body that follows.
- **SWITCH-5** (+) Without `break` the execution goes on into the next `case`, whatever its value is.
- **SWITCH-6** (+-) `default` runs when no label matches; it is optional and can appear only once.
- **SWITCH-7** (+) Without `default` and without a matching label nothing is executed.
- **SWITCH-8** (+) The expression is evaluated once: a change of its variable in a body does not select another `case`.
- **SWITCH-9** (+) `continue` in a `switch` belongs to the enclosing loop.

## WHILE — while and repeat

### [while Loop](../docs/ZAP_LANGUAGE_REFERENCE.md#while-loop)

- **WHILE-1** (+) `while` tests its condition before every pass; with a false condition the body never runs.

### [repeat-until Loop](../docs/ZAP_LANGUAGE_REFERENCE.md#repeat-until-loop)

- **WHILE-2** (+) `repeat` runs its body at least once and stops when the condition behind `until` is true.

### [break Statement](../docs/ZAP_LANGUAGE_REFERENCE.md#break-statement)

- **WHILE-3** (+) `break` leaves the innermost loop or `switch`.

### [continue Statement](../docs/ZAP_LANGUAGE_REFERENCE.md#continue-statement)

- **WHILE-4** (+) `continue` goes on with the next pass of the innermost loop: in `while` with the condition, in `repeat` with the condition behind `until`, in `for` with the step and the test.
- **WHILE-5** (-) `break` outside of a loop or `switch` and `continue` outside of a loop are errors.

## FOR — for

### [for Loop](../docs/ZAP_LANGUAGE_REFERENCE.md#for-loop)

- **FOR-1** (+) `for i = a to b` runs while i < b: the bound is not included; when a is not below b the body never runs.
- **FOR-2** (+) `step n` adds n after every pass, without it 1.
- **FOR-3** (+) With a negative constant step the loop runs while i > b. (A result of `~` and one that depends on the width are not negative, CONST-12, CONST-13.)
- **FOR-4** (+) A step in a variable or expression always counts upwards.
- **FOR-5** (-) The constant step 0 is an error.
- **FOR-6** (+) The bound and the step are evaluated once, before the first pass and behind the assignment of the start (they can read the variable): changing their variables in the body does not change the number of passes.
- **FOR-7** (-) A loop with constant bounds whose variable cannot reach the bound gives a warning (`for i = 0 to 256` with a `byte`), unless the body contains `break` or `return`.
- **FOR-8** (+-) The variable can be a `byte`, `word`, `long` or pointer; a pointer moves by elements. An array or a struct is an error.
- **FOR-9** (+-) The bound and the step can be any expression, also `p^`, and have up to 32 bits; the step of a pointer has at most 16 (PTR-5). The step is a number, not an address; the bound is compared with the variable as in PTR-10.
- **FOR-10** (+) Behind the loop the variable has the value that ended it, behind `break` the value of that pass: `for i = 0 to 10 step 3` leaves 12.
- **FOR-11** (+) A change of the variable in the body has an effect on the following passes.

## CALL — Procedures and functions

### [Program Structure](../docs/ZAP_LANGUAGE_REFERENCE.md#program-structure)

- **CALL-1** (+-) The program starts with `main()`; it must exist and has no parameters.

### [Procedures](../docs/ZAP_LANGUAGE_REFERENCE.md#procedures)

- **CALL-2** (+-) A procedure is called by its name with arguments in parentheses; it can be declared behind its call. An unknown name is an error.

### [Functions](../docs/ZAP_LANGUAGE_REFERENCE.md#functions)

- **CALL-3** (+) A function call is an expression with the type of the function; as a statement its result is not used.

### [Parameters](../docs/ZAP_LANGUAGE_REFERENCE.md#parameters)

- **CALL-4** (-) The number of arguments has to match the parameters without a default value.
- **CALL-5** (-) A local variable cannot have the name of a parameter or of another local variable.
- **CALL-24** (+) A parameter `byte a[]` is the same as `byte ^a`: the address of an array is passed.
- **CALL-25** (+-) The routine cannot change a `const` parameter.

### [Argument Width Rules](../docs/ZAP_LANGUAGE_REFERENCE.md#argument-width-rules)

- **CALL-6** (+-) An argument can be narrower than its parameter, not wider (a pointer parameter has 16 bits); a constant counts by its value.

### [Default Parameters](../docs/ZAP_LANGUAGE_REFERENCE.md#default-parameters)

- **CALL-7** (+) A parameter with a default value can be omitted at the end of the arguments.
- **CALL-8** (-) Behind a parameter with a default value every parameter needs one.
- **CALL-9** (+) A default value is any expression that is valid as an argument; it is evaluated at every call that omits the argument.
- **CALL-10** (+) The names in a default value belong to the global scope, also when the caller has a local variable of the same name.
- **CALL-26** (-) A default value cannot call its own function without the argument.

### [Skipping Arguments](../docs/ZAP_LANGUAGE_REFERENCE.md#skipping-arguments)

- **CALL-11** (+-) An argument can be left empty between commas when its parameter has a default value: `setup(1,,3)`.
- **CALL-12** (-) More commas than parameters are an error.

### [Parameter Passing](../docs/ZAP_LANGUAGE_REFERENCE.md#parameter-passing)

- **CALL-13** (+) Parameters are copies: a change in the routine does not reach the argument, also for structs.
- **CALL-14** (+) A pointer parameter is a copy of the address; the data behind it can be changed.

### [Register Calling Convention](../docs/ZAP_LANGUAGE_REFERENCE.md#register-calling-convention-procfunc)

- **CALL-15** (+) The first parameters are in registers: `byte` in A; `word` in A/X; 2 or 3 `byte` in A, X, Y; `word` and `byte` in A/X and Y. The others, every `long` and every struct are stored in `_PROC$PARAM`.

### [Return Values](../docs/ZAP_LANGUAGE_REFERENCE.md#return-values)

- **CALL-16** (+) The result is in A (`byte`), A/X (`word`, pointer), MATH0 (`long`) or in a buffer whose address is in A/X (struct).

### [Return Statement](../docs/ZAP_LANGUAGE_REFERENCE.md#return-statement)

- **CALL-17** (+-) `return` leaves a procedure; a value behind it is an error there.
- **CALL-18** (+-) `return` in a function needs a value.

### [Return Type Validation](../docs/ZAP_LANGUAGE_REFERENCE.md#return-type-validation)

- **CALL-19** (+) A number is extended with 0 or cut to the type of the function; pointers and `word` are converted into each other.
- **CALL-20** (+-) A struct function returns a struct of exactly this type or a struct literal; a struct and a number are never converted into each other.

### [FUNC Must Have Top-Level RETURN](../docs/KNOWN_LIMITATIONS.md#func-must-have-top-level-return)

- **CALL-21** (-) A function has a `return` outside of `if`, loops and `switch`.

### [Recursive Calls](../docs/ZAP_LANGUAGE_REFERENCE.md#recursive-calls)

- **CALL-22** (+-) A routine can call itself, but its parameters and local variables are overwritten, and what they contain behind the call is not defined; a warning is given when one of them is needed there. All arguments are evaluated before a parameter changes.

### [No Function Overloading](../docs/KNOWN_LIMITATIONS.md#no-function-overloading)

- **CALL-23** (-) Two routines cannot have the same name, also with different parameters.

## ARR — Arrays

### [Array Declaration](../docs/ZAP_LANGUAGE_REFERENCE.md#array-declaration)

- **ARR-1** (+) Arrays can have elements of every type: `byte`, `word`, `long`, pointers, structs, unions.

### [Array Size Must Be Compile-Time Constant](../docs/KNOWN_LIMITATIONS.md#array-size-must-be-compile-time-constant)

- **ARR-2** (-) The size is a constant expression and at least 1.

### [Array Initialization](../docs/ZAP_LANGUAGE_REFERENCE.md#array-initialization)

- **ARR-3** (+-) With `[]` the size is the number of values in the list; with several dimensions the number of rows of a list of rows or of a list of all values. A string alone gives only the size of an array with one dimension, as in C.
- **ARR-4** (-) With a size the list has exactly as many values.
- **ARR-5** (+) The values can be computed at run time.
- **ARR-6** (-) One number is no initializer for an array: `byte a[10] = 0`.

### [Array Subscripting](../docs/ZAP_LANGUAGE_REFERENCE.md#array-subscripting)

- **ARR-7** (+) `a[i]` is the element i, counted from 0, for reading and writing.
- **ARR-8** (+) An index is a `byte` or a `word`; a `word` counts with all 16 bits, also for a small array.
- **ARR-9** (-) A `long`, a pointer and a struct cannot be an index; the value of a constant decides, not its type.
- **ARR-10** (-) A constant index outside of the array is an error, also a negative one. Nothing is checked at run time.

### [Multidimensional Arrays](../docs/ZAP_LANGUAGE_REFERENCE.md#multidimensional-arrays)

- **ARR-11** (+) An array can have any number of dimensions; the last index changes first in memory.
- **ARR-12** (+-) An array has at most 65535 bytes; with a fixed address it ends at $FFFF at the latest, and at the address 0 it can have 65536 bytes.
- **ARR-13** (+) A list has one list for every element of the first dimension, or all values in the order of the memory.
- **ARR-14** (-) Every inner list has exactly as many values as its row; lists and values cannot be mixed.
- **ARR-15** (+-) Only the first size can be left out.
- **ARR-16** (+) Fewer indices than dimensions give the address of the row: `byte ^row = grid[1]`.

### [Array Address-Of Operator](../docs/ZAP_LANGUAGE_REFERENCE.md#array-address-of-operator)

- **ARR-23** (+) The name of an array is its address, also that of an array field (`st.a`, `p^.a`): it is assigned to a pointer or a `word`, compared, moved and passed; an address does not fit into a `byte`.

### [Array Assignment](../docs/ZAP_LANGUAGE_REFERENCE.md#array-assignment)

- **ARR-22** (+-) `a = b` copies all elements; both are arrays of `byte`, `word` or `long` with the same type and the same number of elements. Nothing else can be assigned to the name of an array or to a row.

### [Strings](../docs/ZAP_LANGUAGE_REFERENCE.md#strings)

- **ARR-17** (+) A string initializes an array of `byte`: its characters, a 0 behind them, and 0 up to the end of the array.
- **ARR-18** (-) A string with its 0 has to fit into the array or row.
- **ARR-19** (+-) In a list for an array of `byte` with several dimensions a string is a row (of the last size), not a block of rows; strings and lists can be mixed. A string alone fills all dimensions in the order of the memory.
- **ARR-20** (+) A string is the address of its text as the initial value of a `word` or a pointer, also in a list; a list with strings can be a constant.
- **ARR-21** (-) The characters of a string are only for `byte` arrays, not for a `byte` or an array of another type.

## STRUCT — Structs

### [Struct Definition](../docs/ZAP_LANGUAGE_REFERENCE.md#struct-definition)

- **STRUCT-1** (+) The fields are in memory in the order of their declaration without gaps.

### [Constraints](../docs/ZAP_LANGUAGE_REFERENCE.md#constraints)

- **STRUCT-2** (+-) A struct has 1 to 255 bytes.
- **STRUCT-3** (+-) A field is a `byte`, `word`, `long`, pointer, struct or an array of them; another type is an error, and so is a struct that contains itself, also through another struct (a pointer to it is allowed).
- **STRUCT-4** (-) The names of the fields are different, and a field has no address of its own.

### [Pointer Fields](../docs/ZAP_LANGUAGE_REFERENCE.md#pointer-fields)

- **STRUCT-5** (+) A pointer field works like a pointer variable: `h.p^`, `h.p[i]`, `(h.p + 1)^`, `h.sp^.field`.

### [Struct Initialization](../docs/ZAP_LANGUAGE_REFERENCE.md#struct-initialization)

- **STRUCT-6** (+-) A list for a struct has exactly one value for every field, in their order; a nested struct has its own list.
- **STRUCT-7** (+) The values can be computed at run time, in the width of their field.

### [Field Access](../docs/ZAP_LANGUAGE_REFERENCE.md#field-access)

- **STRUCT-8** (+-) `s.field` reads and writes a field, also a nested one and of a struct in parentheses (`(s).field`); an unknown field is an error.
- **STRUCT-9** (-) A struct is not a number: it cannot be used in arithmetic, conditions, as an index or for a number parameter.

### [Array Fields](../docs/ZAP_LANGUAGE_REFERENCE.md#array-fields)

- **STRUCT-10** (+) A field can be an array: `s.a[i]` with constant and computed indices; a copy of the struct copies it, too.
- **STRUCT-11** (+-) An array field has its own list in the initializer; a `byte` array can be a string.

### [Struct Arrays](../docs/ZAP_LANGUAGE_REFERENCE.md#struct-arrays)

- **STRUCT-12** (+) `items[i].field` works with constant and computed indices.
- **STRUCT-13** (-) An array of structs cannot be assigned as a whole.

### [Deep Copy Semantics](../docs/ZAP_LANGUAGE_REFERENCE.md#deep-copy-semantics)

- **STRUCT-14** (+-) A struct can be copied from any place to any place: variable, element, field, data behind a pointer, constant, function result; the type has to be the same.

### [Struct Literals as Call Arguments](../docs/ZAP_LANGUAGE_REFERENCE.md#struct-literals-as-call-arguments)

- **STRUCT-15** (+-) A list can be an argument, a result or the right side of an assignment to every place of a struct: variable, element, field, data behind a pointer. All its values are evaluated before the target changes.

### [Struct Function Return](../docs/ZAP_LANGUAGE_REFERENCE.md#struct-function-return)

- **STRUCT-16** (+) `f(x).field` reads one field of a result; the function is called once for every use.

## PSTRUCT — Port structs

### [Port Structs](../docs/ZAP_LANGUAGE_REFERENCE.md#port-structs-port-struct-with-field-level-rd--wr)

- **PSTRUCT-1** (+-) In a `port struct` a field with `#RD` can only be read, with `#WR` only written, with both everything; this holds for every access to the field: `u.f`, `a[i].f`, `s.inner.f`, `p^.f`, `(p)^.f`, `f().f`. The message is at the field.
- **PSTRUCT-2** (+-) `#RD` / `#WR` behind the name of the struct are the default for its fields without a modifier, for every access to them. A pointer to such a struct is an ordinary variable.
- **PSTRUCT-3** (+-) `#RD` / `#WR` at an instance with `port` are used for the fields without a modifier; a modifier of the field always wins.
- **PSTRUCT-4** (+-) An instance is global, needs an address and has no initializer; `port` in front of it is optional, an array of instances has none.
- **PSTRUCT-5** (-) `#RD` / `#WR` at an instance need `port`.
- **PSTRUCT-6** (+-) One field of an ordinary struct can be a port: `port byte HW`; its modifier holds for every access to it, as in PSTRUCT-1.
- **PSTRUCT-7** (+) Every read and write of a field of a port struct and of a struct with a port in it is performed as it is written (VOL-1), also behind a pointer that is not `volatile`.

## UNION — Unions

### [Unions](../docs/ZAP_LANGUAGE_REFERENCE.md#unions)

- **UNION-1** (+) All fields begin at the same address; the size is that of the largest field.
- **UNION-2** (+) Unions are used like structs: variables, arrays, pointers, parameters, results, fields of structs; they can contain structs and unions.

### [Initializing Unions](../docs/ZAP_LANGUAGE_REFERENCE.md#initializing-unions)

- **UNION-3** (+-) A list for a union has one value: for its first field, or for the one that is named: `{.val = 1}`.
- **UNION-4** (+) The bytes behind a shorter field are 0.
- **UNION-5** (-) Names of fields in a list are only for unions.

### [Union Constraints](../docs/ZAP_LANGUAGE_REFERENCE.md#union-constraints)

- **UNION-6** (-) A union has 1 to 255 bytes and fields with different names.
- **UNION-7** (+-) A union can be a port union, like a port struct.

## PTR — Pointers

### [Pointer Declaration](../docs/ZAP_LANGUAGE_REFERENCE.md#pointer-declaration)

- **PTR-1** (+-) `byte ^p` is a pointer to a `byte`, also to `word`, `long`, structs and unions. The `^` stands between the type and the name in every place: variables, constants, fields, parameters and results (`func byte ^f()`); in a declaration of several names every pointer has its own `^`. `^byte p` is an error.

### [Dereferencing](../docs/ZAP_LANGUAGE_REFERENCE.md#dereferencing)

- **PTR-2** (+-) `p^` reads and writes the data behind a pointer or the name of an array, which is its address; `^` behind something else is an error. What an assignment reads and its target must not overlap partly when a pointer that is no constant leads to one of them (undefined, as in C).

### [Pointer Arithmetic](../docs/ZAP_LANGUAGE_REFERENCE.md#pointer-arithmetic)

- **PTR-3** (+) `p + n`, `n + p` and `p - n` move by n elements.
- **PTR-4** (+-) `p - q` is the distance in elements, a `word`, negative when q is behind p; both pointers have the same type.
- **PTR-5** (-) The offset is a `byte` or a `word`, not a `long`.
- **PTR-6** (-) `p + q`, `* / %` and `& | ^ << >>` with a pointer are errors, and so are `~p` and `-p`.

### [Parenthesized Pointer Dereference](../docs/ZAP_LANGUAGE_REFERENCE.md#parenthesized-pointer-dereference)

- **PTR-7** (+-) `(p + n)^` is the data at a computed address, also as a target; fields, elements and dereferences go on behind it as behind a name (`(p + n)^.next^.x`, `(p + n)^.a[i]`); `(p + n) = x` is an error.

### [Pointers Returned by Functions](../docs/ZAP_LANGUAGE_REFERENCE.md#pointers-returned-by-functions)

- **PTR-8** (+) The result of a function that returns a pointer can be dereferenced, indexed, moved and compared, also as a target; the function is called once for every use.

### [Pointer Comparisons](../docs/ZAP_LANGUAGE_REFERENCE.md#pointer-comparisons)

- **PTR-9** (+) Pointers are compared with other pointers (of any type), `word` values and the literal `0`.
- **PTR-10** (-) A pointer cannot be compared with a `byte` (also a constant, an enum member or an expression with the value 0), another small number or a string.

### [NULL Pointer Idiom](../docs/ZAP_LANGUAGE_REFERENCE.md#null-pointer-idiom)

- **PTR-11** (+) A `word` can be assigned to a pointer.

### [Pointer to Pointers](../docs/ZAP_LANGUAGE_REFERENCE.md#pointer-to-pointers-limited)

- **PTR-12** (+-) There are arrays of pointers, but no pointers to pointers (`byte ^^p`).

### [Fixed-Address Pointers](../docs/ZAP_LANGUAGE_REFERENCE.md#fixed-address-pointers)

- **PTR-13** (+) A pointer can have a fixed address, also outside of the zero page.

### [Pointer Constraints](../docs/ZAP_LANGUAGE_REFERENCE.md#pointer-constraints)

- **PTR-14** (+) Pointers without a fixed address are in the zero page as long as there is room; the others are in BSS and are copied into the zero page for every access.

### [Pointers as Arrays](../docs/ZAP_LANGUAGE_REFERENCE.md#pointers-as-arrays)

- **PTR-15** (+) `p[i]` is `(p + i)^`, for reading and writing, also with a negative constant (`p[-1]`); also with a pointer in a field or in an array, behind any address in parentheses and behind a text: `(p + 1)[i]`, `"0123456789ABCDEF"[n]`.

## MOD — Modules

### [.module Directive](../docs/ZAP_LANGUAGE_REFERENCE.md#module-directive)

- **MOD-1** (+-) `.module "name"` makes a file a module; the name is in double quotes, two modules have different names, a file has only one, and the directive stands outside of routines.
- **MOD-2** (-) A module has no `main()`.
- **MOD-3** (+) `--module` checks a module alone.

### [.include Directive](../docs/ZAP_LANGUAGE_REFERENCE.md#include-directive)

- **MOD-4** (+-) `.include "file"` makes the declarations of another file visible; the name is in double quotes, the file has to exist, and the directive stands outside of routines.

### [Module constructors](../docs/ZAP_LANGUAGE_REFERENCE.md#module-constructors)

- **MOD-5** (+) `proc constructor()` of a module runs before `main()` and behind the initializers of the global and static variables. A function with this name is like any other.
- **MOD-6** (+) The constructors of included modules run before those of the files that include them.
- **MOD-7** (-) A constructor has no parameters and is only possible in a module.

### [Module Search](../docs/ZAP_LANGUAGE_REFERENCE.md#module-search)

- **MOD-8** (+) A file is searched in the directory of the file that includes it, then in the directories of `-I`.

### [Multiple Includes](../docs/ZAP_LANGUAGE_REFERENCE.md#multiple-includes)

- **MOD-9** (+) A file is loaded only once.

### [Files That Include Each Other](../docs/ZAP_LANGUAGE_REFERENCE.md#files-that-include-each-other)

- **MOD-10** (+-) Two files can include each other; structs, unions and enums of one of them are then unknown in the other.
- **MOD-11** (+-) A struct, union or enum is a type only in its file and in the files that include it, also through others; variables, constants, routines, enum members and `sizeof()` are known in every file.

## DIR — Directives

### [Preprocessor Directives](../docs/ZAP_LANGUAGE_REFERENCE.md#preprocessor-directives)

- **DIR-1** (+) `.ifdef` / `.ifndef` … `.else` … `.endif` compile a part when a symbol is defined or not; they can be nested.
- **DIR-2** (+-) `.define` defines a symbol, also a second time is an error; `.undef` removes it.
- **DIR-3** (+) `-D SYMBOL` defines a symbol as well; the symbol `6502` or `65C02` is defined by the compiler.
- **DIR-4** (-) A symbol has no value; every directive stands alone on its line, only a comment can follow.
- **DIR-5** (+) Directives in comments are only text.
- **DIR-6** (-) `.else`, `.endif` without `.ifdef`, a second `.else` and a missing `.endif` are errors.
- **DIR-7** (+-) Upper and lower case do not matter; every other directive is an error outside of `asm` blocks.

### [Module and Inclusion Directives](../docs/ZAP_LANGUAGE_REFERENCE.md#module-and-inclusion-directives)

- **DIR-8** (+-) `.incbin "file"` puts the bytes of a file into the program at this place, outside of routines.

### [Diagnostic Directives](../docs/ZAP_LANGUAGE_REFERENCE.md#diagnostic-directives)

- **DIR-9** (-) `.error "text"` stops the compilation with this message.
- **DIR-10** (-) `.warning "text"` and `.info "text"` print a message, the compilation goes on.

## BLOCK — asm blocks

### [Inline Assembly](../docs/ZAP_LANGUAGE_REFERENCE.md#inline-assembly)

- **BLOCK-1** (+) `asm … end` copies its lines into the program as they are written, with every option.

### [Assembler Directives Only Inside asm...end Blocks](../docs/KNOWN_LIMITATIONS.md#assembler-directives-only-inside-asmend-blocks)

- **BLOCK-2** (+) `.segment`, `.byte` and other directives of ca65 work in a block; behind it the code segment is selected again.
- **BLOCK-3** (+) `.ifdef` and `.ifndef` in a block test the symbols of ZAP; the other conditional directives are left to the assembler.
- **BLOCK-4** (+) `.define NAME text` in a block is a macro of the assembler, too.

### [Do Not Use END as an Assembly Label](../docs/KNOWN_LIMITATIONS.md#do-not-use-end-as-an-assembly-label)

- **BLOCK-5** (-) A line `end` ends the block; a block without it is an error.

### [ASM Blocks Are Opaque to the Optimizer](../docs/KNOWN_LIMITATIONS.md#asm-blocks-are-opaque-to-the-optimizer)

- **BLOCK-6** (+) Names in a block (`_NAME`, `_PROC$NAME`) count as used: their variables and routines stay in the program, also a local variable of another routine, which shares its memory with no other one then.
- **BLOCK-7** (+) Registers and variables that a block changes are read again behind it.

### [Decimal Mode: Only for Sums That Are Stored](../docs/KNOWN_LIMITATIONS.md#decimal-mode-only-for-sums-that-are-stored)

- **BLOCK-8** (+) Behind a block with `sed`, `+` and `-` of bytes give packed decimal results; the variable with such a result compares by its value.

## PROG — The program as a whole

### [Dead Code Elimination](../docs/ZAP_LANGUAGE_REFERENCE.md#dead-code-elimination)

- **PROG-1** (+) Statements behind `return`, `break` and `continue` and branches with a constant condition are not in the program.
- **PROG-11** (+) An assignment whose value nobody reads is left out, with the computation of the value; calls, `peek()` and reads of `volatile` data in it happen. A local variable is not needed behind its routine, a global or `static` one only when a statement that can run later reads the value. Arrays, `volatile` variables and those with `#KEEP` or `#EXPORT`, whose address is used, that an `asm` block names or an interrupt handler uses keep every value.
- **PROG-12** (+-) A local variable (no array) that gets values which nobody uses gives a warning; only a use for its own next value, or for another such variable, does not count. `x = STATUS` with a port or another `volatile` variable gives none, `#KEEP` avoids it.
- **PROG-13** (+-) A global or `static` variable that nobody reads is not in the program. With `--keep-globals` all of them have their last values at the end of the program, with `--keep-globals=NAME,ROUTINE.NAME` these; another name in it is an error.
- **PROG-14** (+) A call whose result nobody uses is left out when the routine does nothing else than read variables and compute: no store that somebody outside of it can see, no loop, no `asm` block, no `volatile` data, `peek()` or `poke()`, no call of itself or of a routine that does something. Calls of routines with `#KEEP` or `#EXPORT` stay, and an argument that does something is evaluated.
- **PROG-15** (+) An argument for a parameter whose value the routine never reads is not computed, when no call has an argument for it that does something. Routines with `#KEEP` or `#EXPORT`, whose address is used or that an `asm` block names, and `#asm` routines get all arguments.

### [Memory Layout](../docs/ZAP_LANGUAGE_REFERENCE.md#memory-layout)

- **PROG-2** (+) Scalars are in the zero page as long as there is room, those that are used most first (a use in a loop counts more, also the bound and the step of `for`), then in BSS; arrays and structs are in BSS, constant data in the program.

### [256-Byte Zero-Page Limit](../docs/KNOWN_LIMITATIONS.md#256-byte-zero-page-limit)

- **PROG-3** (-) `#ZP` variables, local scalars and the variables of the compiler that do not fit into the zero page are an error.

### [Compile to Assembly](../docs/ZAP_LANGUAGE_REFERENCE.md#compile-to-assembly)

- **PROG-4** (+-) The options are `-6502 -O1 -o -D -I --module --keep-globals -cfg -ZPSTART -SEGZ -SEGB -SEGC --version`; an unknown option, a second source file and a missing value are errors.
- **PROG-5** (+) `-ZPSTART` sets the first free address of the zero page (0-255), `-cfg` takes it from the configuration of the linker.
- **PROG-6** (+) `-6502` generates only instructions of the 6502.
- **PROG-7** (+) `-O1` does not change what a program does.

### [Expression Nesting Depth Limited](../docs/KNOWN_LIMITATIONS.md#expression-nesting-depth-limited)

- **PROG-8** (+-) An expression has at most 1000 binary operators (also in its arguments and indices); values that wait for their right operand and the nesting of parentheses are limited, too.

### [ASCII Only in Code and Strings](../docs/KNOWN_LIMITATIONS.md#ascii-only-in-code-and-strings)

- **PROG-9** (+-) The source is UTF-8, with or without a byte order mark; a line ends with LF, CR LF or CR; characters above 127 are possible only in comments. The code and the messages are UTF-8 on every system.

### [Leading Underscore Forbidden](../docs/KNOWN_LIMITATIONS.md#leading-underscore-forbidden)

- **PROG-10** (-) A name cannot begin with `_`.
