# Changelog

All notable changes to the ZAP! compiler will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.1.0] - 2026-12-30

**Shorter and faster programs, and a compiler that is checked against its own reference.** Highlights:

- what nobody needs is not in the program: values that nobody reads, calls whose result nobody uses, arguments for parameters that the routine never reads;
- constants are computed by the compiler wherever they stand: in expressions, comparisons, shifts and in the address of an element;
- more than 100 bugs are fixed, many of them wrong code; every rule of the language has a number and test cases, and a second implementation (an interpreter written from the
  documentation only) checks the results;
- names marked `#noexport` are really private, texts can be rows and fields of arrays, struct literals can be assigned everywhere;
- `zapc.exe` is built and tested on Windows after every change.

The same 291 test programs, compiled with 1.0.0 and with 1.1.0:

| | Size | Run time |
| --- | ---: | ---: |
| 65C02 | −14 % | −10 % |
| 6502 | −17 % | −10 % |
| 65C02, `-O1` | −7 % | −9 % |
| 6502, `-O1` | −7 % | −9 % |

### What programs may have to change

These change what a program does, without a message (besides the wrong results that are fixed, see below):

- **A variable that is read only outside of the program** (separately assembled code, a debugger, an emulator) needs `#KEEP`, also one with the result of a computation that you want to measure.
- **An empty procedure as a delay** needs `#KEEP`.
- **The name of an array of pointers plus a number** (`table + 1`) moves by pointers (2 bytes), as in C; it moved by the size of the data behind them.
- **Shifts use all bits of the count**: `a << n` with `n` = 256 is 0, it was `a`.

These are errors now, with a message at the place:

- the pointer form `^byte p` (accepted for local variables and struct fields): write `byte ^p`;
- constants that do not fit into their place (`b = 300`) and addresses in a `byte` (`b = @w`, `b = "A"`): use `low()` / `high()`, `'A'` for a character;
- a type and a variable, constant or routine with the same global name (`struct S` and a global `S s`);
- assignments to the name of an array (`a = 5`), a struct as a number (`b = here`), `~p` of a pointer;
- a union initialized with a value for every field;
- assignments to `const` parameters, parameters of `main()`, a `for` loop with the step 0, wrong forms of directives (`.define X 5`, a second `.else`).

The complete list is below.

### Added

- **Names marked `#noexport` are separate names**: two modules can both have a private `state` (enum, struct, union,
  variable, constant, procedure or function), and every module sees its own one.
- `.incbin` outside of procedures, as documented; it was rejected as an unknown directive.
- The value of an enum member can use the members above it: `BOTH = Flags.READ | Flags.WRITE`.
- `byte a[][3] = {{1,2,3},{4,5,6}}`: the size of the first dimension is taken from the initializer.
- **Strings as rows of `byte` arrays and as array fields**: `const byte names[][6] = {"one", "two", "three"}`,
  `Player p = {"Ann", 100}`. The rest of the row is 0.
- **Initializers of unions** name the field: `U u = {.w = $1234}`; without a name the value belongs to the first field.
- `%` behind a value is the operator also without spaces: `a%10` (it was read as the binary number 2).
- **A struct literal can be assigned to every place of a struct**: `spots[i] = {1, 2}`, `box.corner = {x, y}`, `p^ = {0, 0}`; it was only possible
  for a variable.
- Pointers can be used with `&&` and `||`: `while p && p^.next`. A pointer is true when it is not 0.
- Option `--keep-globals`: all global and `static` variables have their last values at the end of the program, also those that nobody reads; `--keep-globals=NAME,ROUTINE.NAME`: the
  named ones. For tests that look at the memory behind the end of a program.
- **Warning for values that nobody uses**: `The value of 'X' is never used (declare it with #KEEP when it has to be computed all the same)` for a local variable that is only set, or read
  only for its own next value.

### Changed

- **Values that nobody reads are not computed**, with and without `-O1`: an assignment to a variable that gets another value, or whose routine ends, before anybody reads it, is left out with
  the computation. Calls, `peek()` and reads of `volatile` data in it happen all the same. A program that measures the speed of a computation
  has to use the result, or put `#KEEP` behind the variable.
- **The same for global and `static` variables**: one that the program only sets has no place and no code, one that every routine sets before it reads it has only the stores that it needs. A
  variable that is read outside of the program (separately assembled code, a debugger, an emulator) needs `#KEEP` or `#EXPORT`.
- **Calls and arguments that nobody needs**: a call whose result is not used is left out when the routine only reads variables and computes, an argument when the routine never reads the
  parameter. Calls of routines with a loop, an `asm` block, `peek()`, `poke()`, `volatile` data or `#KEEP` stay. An empty
  procedure that is called to wait a few cycles needs `#KEEP`.
- A `for` loop whose variable nobody reads behind it does not compute the last value of the variable, and can count down also when it has a `break`.
- `-O1`: local variables that are only in registers need no memory in zero page (or BSS).
- `-O1`: the read of a `volatile` variable or a port, an element behind a pointer in an array of pointers and an `asm` block no longer keep the values of all other variables, only those
  that can be read there.
- **Constants are computed by the compiler wherever they stand.** The programs of the test suite, which are full of such expressions,
  are 4.1 % shorter and 1.9 % faster (with `-O1` 2.8 % and 1.6 %), the examples 0.7 % shorter. No value changes.
  - In an index they become a part of the address, for every kind of index, element and dimension: `a[v - 4]` with a `volatile` variable, `wa[i - 1]`, `big[f() + 3]`,
    `g[i - 1][j]`, `a[(i - 1) * 10 + j]`. Elements of large arrays whose index is small (`big[i & 15]`, or a counter with known bounds) need no pointer any more.
  - In sums, products, quotients, shifts and masks they become one constant: `i + 3 - 1`, `w + 100 + j + 200`, `10 - (i + 3)`, `i / 3 / 5` (one division), `(b & $F0) >> 4`.
  - In comparisons they go to the other side: `i + 3 == 10`, `10 - i == 3`, `b >> 4 == 3`; `b / 10 < 3` and `b / 10 == 3` need no division.
  - Quotients and shifts of negative constants, whose value depends on the width of the expression around them: `l + (-5 >> 1)`, `w * (7 / -4)`.
  - `x * -3` is computed as `0 - x * 3` and `a + x * -3` as `a - x * 3` (it was a product with 65533), `-x` as `0 - x` (`w = -w` and `l = -l` in place).
  - Bytes that are known are not computed: `l = w >> 1`, `(l & $FF) == 3` (one byte is compared), `x & $FF`, `w | $FF00`, `l *= 1`.
  - Shifts and masks of whole bytes only choose bytes: `w >> 8` is `LDA w+1`, `x = b << 8 | c` stores `c` and `b`, `l = l << 8 | b` moves the bytes in place; `if w & $8000`
    tests one byte.
  - A comparison with a constant that the value cannot reach is known: `(b & 4) == 1`, `(w & $FF) < 300`; `w < $300` compares only the high byte.
  - A shift to the right works only with the bytes that its count, a mask behind it and the target need: `(w >> 4) & 15` with the low byte of `w`, `b = l >> 20` with two
    bytes of `l`; `b = w % 10 + '0'` and `b = (l + m) >> 3` are not computed in more bytes than necessary.
  - A step of whole bytes changes only the bytes above them: `p += 256` is `INC p+1`, also `w -= 512` and `l += 65536`.
  - In the address of `peek()` / `poke()` they are an offset (`w + 300`) or a place (`$D000 + i * 2`); `poke(w + y * 40 + x, c)` has a hidden pointer in loops.
- A modifier (`#ZP`, `#BSS`, `#KEEP` …) at the beginning of a line gives a warning: it belongs to the declaration above it, not to the one behind it.
- `x.n += 1`, `wa[1] -= 1`, `la[i] += 1` use `INC` and `DEC` like a plain variable (also a step of one byte in a `word` or `long`: the upper bytes change only with a carry).
- `-O1` leaves out more stores that nobody reads: a program that calls `getchar()` (a jump to an address of the operating system) kept all of them in front of such a call, and a call counted as
  reading every variable that the routine only writes, or writes first.
- `-O1` leaves out a shift whose result nobody reads, and what is computed for it.
- An operand with 32 bits on the left side (`l - x * 3`, `1000 / (l + m)`) stays where it is and is not copied twice.
- `high(v)` of a `volatile` byte always reads it (the result is 0).
- `p -= q` with two pointers is an error, as in C (p got their distance as an address).
- The head of a `for` loop is checked like a comparison and a sum: a pointer from an array or a field as the `step`, or as the bound of a number, a string as the
  bound, and a `step` above 16 bits with a pointer are errors.
- A file can have only one `.module` directive; a second one was accepted and had no effect.
- `poke(w, 1)`, `peek(w + b)` and `peek(arr + w)` in loops, and `table[i - 1]` with a small array of pointers or a `#ZP` array, need fewer instructions.
- `peek(w + x)` and `poke(w + x, …)` with a `word` variable and a computed `x` need fewer instructions everywhere.
- Loops that write through a pointer with a `word` index or into elements of more than one byte (`p[w] = 1`, `s.words[i] = 500`) are several times faster:
  the address is no longer computed in every pass.
- `l += b[w]`, `l = p^ + 1`, `l = f() + m` with a `long` variable store the sum directly into it (also `- & | ^`): half as many instructions.
- `a & b` with operands of different sizes is computed only in the bytes of the shorter one: `w & b` in 8 bits, `w & (v << n)` in 16 instead of 32 bits.
- Operations with `long` leave their operands where they are instead of moving them between the work areas; additions and subtractions are inline
  code (faster and mostly shorter). The runtime routines `__ADD32` and `__SUB32` are gone, `__LSHIFT32` / `__RSHIFT32` take the count from Y.
- `/ 2^n` and `% 2^n` of unsigned values are shifts and masks in every expression, also inside of longer ones and in conditions.
- Arguments wait on the CPU stack only when a later one can really change them: calls such as `f(a, b, g(c))` are shorter.
- An index that is computed twice in a statement (`ws[b + d] = ws[b + d] | 7`) is computed once.
- `arr[i + 3]` with a `byte` index and an array of at most 256 bytes adds the 3 to the address everywhere, not only in `for` loops with known
  bounds: `LDY i / LDA arr+3,Y`. In loops, elements of large arrays that are more than 256 bytes apart have a hidden pointer each.
- A `switch` with many neighbouring values of one `case` tests a range instead of using a jump table of up to 256 bytes.
- Elements of a `port struct` are read and written with an index register, also in loops, as those of other variables at a fixed
  address. A port is still never changed by `INC`, `ASL` … (they write twice on a 6502).
- **One form of a pointer in every place**: `^` stands between the type and the name in variables, constants, struct fields,
  parameters and function results (`byte ^p`, `Node ^next`, `proc f(byte ^s)`, `func byte ^f()`). The old form `^byte p`
  (accepted for local variables and struct fields) is an error everywhere: "The '^' of a pointer belongs to its name: write
  'byte ^p'". Messages show a pointer type the same way: `BYTE ^`, `struct 'POINT' ^`.
- A struct that contains itself, also through another struct, is reported as a circle (`'NODE' depends on itself: NODE -> NODE`),
  and the error of a struct inside of another one at its own place.
- `sizeof()` of a pointer to a struct or of an array of structs is an error, as the reference says (it gave the size of the struct).
- A `switch` without `case` and `default` is allowed, as in the grammar and in C: its value is evaluated, nothing else happens.
- `.include` inside of a routine is an error, like `.incbin` and `.module` there; the declarations of an included file are always global.
- A file below a folder `lib/NAME/` no longer gets the symbol NAME defined while it is read, and `work/lib` is no longer searched
  without `-I`: neither was documented.
- A function `main()` in a module is the error "Modules may not define 'main'", like a procedure.
- The value of a constant that uses a variable says "'V' is not a const" (it was "Undefined variable 'V'" for a declared variable), one
  that uses a constant array "'ARR' const has no value"; an unknown type of a struct or union field is "Unknown type 'NAME'".
- `sizeof()` of a global struct variable in a constant (`const byte N = sizeof(g)`) works as documented; it said "'G' is not a defined struct".
- Two `default` in one `switch` are an error also without a statement between them; `break` / `continue` outside of a loop are
  reported also in a routine that nobody calls.
- A constant expression with `sizeof()` or `low()` / `high()` is computed exactly: `sizeof(p) / $80000001` was 3 in a `byte`.
- An expression has at most 1000 binary operators; a longer one is reported at its place ("Expression has more than 1000 operators"), not
  at 1:1. Long sums are compiled faster.
- A string and a character literal end in their line, as in C: a line end inside of them is an error (`\n` is written for it).
- Behind `#asm` only further modifiers and a comment can stand in the line of the head; other text was ignored.
- An unknown type in a local declaration is reported as "Unknown type 'FOO'" (it was "Expected '=', got identifier" at the variable);
  `if x then` reports `then` in its own line.
- A constant part of an expression with more than 32 bits is an error: `l + (1 << 40)` cut it without a message. The same holds for
  the operands of a constant part whose value depends on the width (`-200 >> (5 << 1000)`, `-5 / 65536`): it is computed like a run-time
  part, in the width of the expression, and counts by its widest operand. A number above 64 bits is reported with its number of bits.
- **The name of an enum is a type**, as in C: `Mode m = Mode.SLOW`, parameters, results, arrays, pointers. It was one only for fields of
  structs.
- The reference says what was implemented: an index has 16 bits like the offset of a pointer, the name of an array is its address,
  `~5 * 5` is -30, the address of a variable can stand behind its initializer, the symbols `6502` and `65C02`.
- The reference says what is defined about the order of evaluation: as in C, only `&&` and `||`, the call behind its arguments and the order of
  the statements. The compiler has not changed.
- Wrong forms of directives are errors: a second `.else`, `.elseif`, text behind `.else`, `.endif`, `.include "file"` and
  `.module "name"`, a value (`.define X 5`) and a second symbol. They were ignored without a message.
- **A global name belongs to one identifier.** An enum, struct or union with the name of a variable, constant, procedure
  or function is an error now ("Variable 'STATE' conflicts with existing enum"). Programs with `struct S` and
  `S s` as a global variable need another name for one of them; local variables may still hide a global name.
- Enum members and `sizeof()` of a type marked `#noexport` cannot be used in other files any more.
- Errors instead of silence: a `for` loop with the constant step 0, parameters of `main()` and of a constructor, a struct or
  union without fields, a negative constant count of a shift of a variable.
- **Every list of an initializer needs exactly as many values as the array has elements**, also a row of an array with several
  dimensions and an array field of a struct. Missing values were 0, surplus ones moved the following values. Also errors for variables
  now, as for constants: lists and values mixed, strings in lists for `byte` arrays, lists for single numbers.
- **A constant that does not fit into its place is an error everywhere**: `x = 300`, `byte e = 200 + 56`, `f(200 + 100)`,
  `byte a[2] = {1, 300}`, `poke(p, 256)`, `for b = 300 to …`. Some places stored the low byte without a message. Use `LOW()`.
- **An address does not fit into a `byte`**: `b = "A"` (one character is `'A'`), `b = @w`, `b = pointer`, also in arguments, results
  and lists. Use `LOW()` or `HIGH()`. The distance of two pointers is a number.
- `~p` and `-p` of a pointer are errors, as in C; they gave a `word`.
- **Assignments to the name of an array are errors**: `a = 5` did nothing, `a = p` and `a = "ab"` neither. Only `a = b` copies an array, and only one of the same
  type and size (it read behind the smaller one).
- A `const` parameter cannot be assigned. `port` is only possible for global variables, an instance of a port struct needs an address, a field of a struct
  cannot have one (it was ignored).
- A string cannot be compared: `key == "a"` is always false, `'a'` was meant. Names consist of ASCII letters, as documented.
- **A struct is not accepted as a number any more**: `b = here`, `if here`, `!here`, `show(here)` with a `byte` parameter, `poke`, `peek` and the
  bounds of `for` used its first bytes without a message.
- `1 << 70` does not fit into a `long`, like `1 << 40`; it was 0.
- A union is initialized with one value. It needed a value for every field and stored them one over the other.
- The values of constant arrays and structs are checked also when nothing uses them.
- Numbers above 32 bits, addresses above `$FFFF` and arrays that do not fit into memory are errors at their place in the source.
- `return` is checked everywhere in a function, not only at its end: type, size of a constant, missing value, uninitialized variables.
- `-D X=5` is an error, `-I` with a directory that does not exist a warning. Constants that depend on each other are reported as such.
- Sums can be as long as you like; only values that wait for a right operand are limited (16).
- `-O1` knows where the jump table of a `switch` leads: values stay in registers across it, and a call of a routine with such a
  `switch` no longer counts as unknown code. A loop with a large `switch` takes 4 to 10 % less time.
- `-O1` compiles large procedures 1.4 to 6.4 times faster (measured with the four slowest tests).
- A sum with many terms is compiled in a fraction of the time (250 terms: 0.5 s, it was more than 100 s).
- An instance of a `port struct` as a local variable is the error "'X' is a port struct and can only be a global variable" (it was accepted
  and lay at its address nevertheless), a read-only port as the variable of a `for` loop is a write to it.
- `.module` inside of a routine is an error, as documented; blanks of Unicode between tokens (no-break space …) are errors like all other
  characters above 127 outside of comments and texts.
- A text can be the initial value of a pointer or a `word`: `byte ^p = "hello"`, as in C; only assignments and lists could use it.
- An error in the value of a constant, in the size of an array or in the value of an enum member is reported at the wrong name or operator,
  not at the name of the constant, array or member.
- A text can have an index: `digit = "0123456789ABCDEF"[n]`, `"abc"^`, as in C and as the grammar says; it is as fast as a table.
- A number in a constant expression has at most 1024 bits (`1 << 2000` ended with an exception of Python or was cut).
- A routine that only branches with a false named constant call (`if DEBUG`) is not in the program, as with `if 0`.
- Messages: a missing `end` in front of the next `proc` or `func` says "Expected END", an unknown type of a parameter or result
  "Unknown type 'X'"; a wrong number of arguments and a wrong use of a port are reported at the call and at the field.

### Fixed

- Sources with the line ends of Windows (CR LF): messages at the end of a line had a wrong column or another text. A file whose lines end with CR only is read, too.
- "The source is not a UTF-8 text" shows the right place in a file with a byte order mark, and counts characters.
- A local variable that an `asm` block of another routine names (`lda _MAIN$X`): it could share its memory with another variable, so that the block read a wrong value, and it was missing in
  the program when nothing else used it.
- A `static` variable as the variable of a `for` loop, read through a pointer in the body: the pointer gave the number of the passes that were left.
- `word late = h0 - f(x)`, a call beside a variable in the initial value of a global variable, was an internal error (`KeyError`).
- A loop over `p[i]` did not notice that a routine moves `p` whose name only a macro in an `asm` block puts together (`.ident(.concat("_", name))`).
- `-O1`: `#KEEP` of a local variable had no effect on its values: assignments that nobody reads were left out, a value stayed in a register across a call of unknown code (`jsr $0600`), and
  the variable shared its place in memory with others.
- `-O1`: a variable that a procedure changes was not read again behind `jsr` to a fixed address when the code there calls this procedure (its address was given to it, as to the operating
  system): `g = 1`, `jsr $0600`, `n = g`.
- `-O1`: machine code in an array (`jsr _CODE` or `jmp _CODE` in an `asm` block) could change registers and variables without the program behind the call knowing it.
- A call or a `volatile` variable in the index of an element was not evaluated when the comparison is known without the element: `a[f()] >= 0`, `a[f()] > 65535`.
- Windows: the generated code on the standard output (without `-o`) and the messages are UTF-8, not in the code page of the system, where a comment with
  `✅` or `日` ended the compilation with an error; the name of a missing file is shown as it stands in the source.
- `b = p == K` with a pointer and a small constant of 16 bits (`const word K = 5`, `sizeof()`, an enum member of a word) was rejected ("Invalid pointer
  comparison"); only `if p == K` worked.
- `l = @w[3] - @w - 4` in a `long`: the sum of a distance and a constant had only 16 bits. `(@x - @y) - (@z - @y)` was `@x - @y - @z - @y`.
- An array at a fixed address that begins in zero page and ends behind it (`byte a[32] @ $00F0`): `a[i] <<= 1` and other accesses with the register X
  used `$00F0 + i` cut to 8 bits. `a[i - 3]` of an array at an address below 3 was rejected by the assembler.
- `a[i - 240]` with an array in zero page was rejected by the linker ("Range error"), and so were `(@a - 200)^` and other addresses in front of
  the beginning or behind the end of the memory; they have 16 bits now.
- `func byte main(byte a)`, a function `main` with a parameter, is an error like a procedure.
- The count of a shift inside of an index of `byte` values has 16 bits, like the index: `t[one << (i + 156)]` with `i` = 100 is `t[0]`; it was `t[1]`.
- `for b = s to ~200` with a `byte` ended at 55, as it has to, but the compiler warned that the loop never ends.
- The name of an array of pointers plus a number, and `@p + n` with a pointer variable `p`, move by pointers (2 bytes), as in C; they moved by the size of
  the data behind the pointers: `table + 1` was not the address of `table[1]`. `(table + 1)^` is that pointer.
- With `-O1` accesses to a port struct behind an ordinary pointer and to a `port` field of an ordinary struct could be left out.
  `x = p^.status` in front of another assignment to `x` was left out in every variant.
- `(P + Color.GREEN)^ = x` with a constant pointer P and an enum member (or another constant) was "Undefined variable 'COLOR'".
- A local constant that reads itself (`const byte K = K + 1`) took the value of a global K; it is an error, as for variables.
- "Cannot open 'x.zap': No such file or directory" for a source, an included file or an output that cannot be opened (it was
  "FileNotFoundError: …").
- `switch K` with a `const word K` of a small value takes labels of 16 bits ("CASE label out of range for BYTE").
- `p[-1]` with a pointer variable is `(p - 1)^`, as behind a pointer field (it was "Array index cannot be negative").
- `/`, `%`, `>>` of a negative number and `~` in the lists of constant arrays and structs are computed in the width of the element:
  `const byte t[1] = {-5 >> 1}` was rejected, `~$FFFFFFFF` (0 in 32 bits) in constant data, as an argument, a condition or a bound, too.
- **Ports**: a pointer variable to a `port struct … #RD` could not be assigned; `@` of a write-only port was rejected as a read (it is no
  access, as in C); `#RD` / `#WR` behind the name of a port struct had no effect behind a pointer and in a nested struct, and
  `s.ptr[i] = 1` behind a pointer field with `#RD` was rejected although it only reads the pointer.
- The `(` of a call stands in the line of its name, also in an assignment: `foo` and `(p)^ = 1` in the next line were read as `foo(p)^ = 1`.
- `static byte s = q` with a parameter or another local variable is an error, as in C: the initializer runs once at the start of the program and
  read memory without a value.
- The name of a copy that `#copy` makes of a routine (`NAME__HANDLER`) no longer meets a variable or a call of that name in the program.
- An error of the preprocessor in an included file names that file, not the main file.
- **Fields of a union that overlap**: `m.pair[i] = m.s.rest` gave a wrong value when the target begins inside of the source (a word
  behind a byte) and the index is a variable, also between two variables with overlapping fixed addresses; there also
  `(@w[1])^ = x` and `(w + 1)^ = x`.
- **A `volatile` `word` or `long` is read completely**, also when fewer bytes are enough for the result: `b = c + vw`, `w = vl` and
  `vw < 256` left out bytes. `low()`, `high()`, `loww()` and `highw()` still read only their part.
- **Shifts of a `volatile` variable** (`v <<= 2`, `v >>= 8`) read and write every byte exactly once; some counts left out a byte or accessed it twice.
- **`-O1` left out accesses to elements of a `volatile` array of more than 256 bytes** with a variable index.
- **`-O1` and routines written in `asm` blocks**: `jsr name` with a routine in a `.proc` or `.scope`, behind an equate or an unnamed label counted as a call of the
  operating system, so variables that it changed through a procedure of ZAP kept their old values; the registers behind a label in the middle of a
  procedure that another block calls could change although the caller relied on them.
- A text that looks like assembler stays as it is: `p = "X+1+2 TMP0"` was stored as `X+3 __TMP0` (PROG-9).
- `#ZP` and `#BSS` of local variables had no effect.
- A list of texts can be a constant: `const byte ^names[2] = {"one", "two"}` was rejected.
- `-O1`: a routine that takes its return address (`pla / pla` in an `asm` block) and is called at the end of another one was
  jumped to (`JMP` instead of `JSR` and `RTS`), so it took the address of the caller of that one.
- A `for` loop whose bound is a global variable that a local one hides (default value of a parameter) read the bound again in every
  pass, also when the body changes it.
- The data of constants that nothing uses are left out, also when they are mentioned by other constants that nothing uses.
- A constant in `switch` has at most 32 bits like everywhere: `switch ($FFFFFFFF << 1)` was accepted (EXPR-8).
- `-6502 -O1` in decimal mode (`sed` in an `asm` block): `b = b + c` followed by `if b == 0` tested the flags of the sum, which
  the 6502 does not set by a decimal result (BLOCK-8). The limits of the decimal mode are in KNOWN_LIMITATIONS.
- `-O1` with a procedure that an `asm` block calls (`jsr _P`) or jumps to in a loop: when both the loop and the procedure kept
  a counter in X or Y, the loop ended too early.
- `-O1` read an operand with more than one number in an `asm` block (`inc _TABLE+2-1`, `sta _TABLE+1*2`, `x = _V+1-1`) as no
  change of the variable: the old value was used behind the block.
- `-O1` with tricks in `asm` blocks: what a branch in the block skips was taken for done (`lda v / beq @x / lsr a / @x:`), a routine
  that leaves its caller (`pla / pla / rts`, `txs`) or makes flags of a register (`pha / plp`) got wrong registers.
- `-O1`: with two loops one behind the other, a register loaded in front of the second one could be overwritten by the test of the
  first one.
- `-O1`: a loop counter that the optimiser keeps in X or Y could leave the wrong value in A behind the loop (`TYA` came behind
  `DEY` when the step follows a label at once, at which A holds the counter).
- Behind `(e)^` fields, elements and dereferences go on as behind a name: `(sp)^.next^.x`, `(sp)^.a[i] = 0` were errors, and
  `x = (sp)^.p^` took the `^` at the end of the line as an exclusive or with the next line; `(s).field` is `s.field` (PTR-7).
- A constant is checked against its place in the width of the expression, as the code computes it: `b = Place.FAR / ((-5 >> 7) | 1)`
  with a word member FAR = -2 was rejected (65534 does not fit), the value is 128 (CONST-13).
- Constants with `/`, `%` or `>>` of a negative number have one value in every place. `const` declarations, lists and `case` labels computed every operator
  in the width of the place or of its own operands, statements in that of the whole expression: `const byte K = (1 << (255 / -100)) + 70000 - 70000` was 2 instead
  of 1, `word w = (-5 >> 1) == 125` 0 instead of 1, `high(-300 / 1)` in constant data was an error. An overflow of such a constant is an error (CONST-13).
- `if w > (-255 >> (~100000 / 1))` and similar conditions with `x / 1` or `x % 2^n` of a negative constant ended with an internal error, `-256 >> $80000000` with a
  "MemoryError".
- `case` labels, array sizes, fixed addresses and members of enums are checked by the rules of the operators: `case 300 >> -7` and
  `byte a[loww(7)]` were accepted.
- A member of an enum behind one with the value -1 is 0, as in C (it was rejected as 65536).
- `(@a[3] + ~2)^` and `@a[3] + 65533` were rejected by ca65 or ld65: the offset is -3 in 16 bits.
- The text of `asm` blocks and `#asm` routines stays as it is written: `#0` became `#$00` (also inside of strings), `#>label+1`
  became `#>(label+1)` in `#asm` routines (another value), and a label `TMP0:` or a string "MUL16" were renamed.
- A function with `#keep` keeps the routines that only it calls; they were left out and ca65 failed.
- `v = v` of a `volatile` variable, a port or a variable at a fixed address reads and writes it (it was left out).
- The step of a `for` loop counts for the zero page like its bound.
- The initializer of a local variable that is never used was left out with the calls in it (`byte m = g()` did not call `g`);
  it is executed at every call, as in C.
- **The direction of a port field holds for every access to it**: reading a `#WR` field and writing a `#RD` field are errors
  also in an element (`units[i].hw`), a nested struct (`w.u.hw`), behind a pointer (`p^.hw`, `(p)^.hw`) and in a function
  result (`get().hw`); only `u.hw` and the read of `(p)^.hw` were checked. `w.u.mode = 1` was rejected when the outer struct
  had a read-only field `mode`. A read of a write-only port in an index of an assignment target (`a[WP] = 1`) is an error. The
  message for a field without a modifier of a write-only instance is at the field, as for all others.
- `b = a[0] (p + 1)^ = 9` in one line: the `(` behind an element or a call was taken as a call of the name in front of them.
- `if w && ~$FFFF`, `while b && ~$FF`: the complement of a constant is 0 in the bits of its operand, but the condition was true.
- `'\012'` is the octal escape 10 (it was an error, and `"\0123"` gave 0, '1', '2', '3'); `\0` followed by octal digits is one escape.
- `'é'` and other characters above 127 in a character literal are an error, as in strings (the code point was taken as its value).
- A decimal number with more than 4300 digits gave a Python exception instead of "does not fit in 32 bits".
- `-O1` removed the bytes of `.incbin` between two routines as unreachable code.
- A source file that is not UTF-8 is reported at the place of the byte ("The source is not a UTF-8 text"); it gave a Python exception.
- A start of the zero page that ld65 computes (`start = %S + 2`) gave a Python exception with `-cfg`.
- A routine that is still open at the end of the file is reported as "Expected END, got end of file" (it was "Expected identifier or '('
  in assignment target"); errors in escapes are reported at the backslash.
- **`high(f())` with a function that returns a `byte` did not call the function.**
- **`p = q` directly in front of `p = {p.y, p.x}` was left out** as a store that the next statement overwrites, although the literal reads it.
- **`if low(f())` and `!!low(f())` with a `word` function tested the flags of the high byte.**
- **A negative constant that does not fit into a `byte` counted as one**: `b >= -200` compared with 56, `-200 / b` was computed in 8 bits.
- **A constant part counted by the types of its numbers, not by its value**: `f(b + 65536 / 11)` with a `word` parameter was an error, so was
  `a[KL & 3]` with `const long KL`.
- `(1 << 100) >> 99` was 0 instead of 2: constant shifts are exact now.
- `x ^ !y` was an error.
- `low(255 / (-5 | 1))` was 0 instead of 1: the argument of `low()`, `high()`, `loww()` and `highw()` has no target, the width of its
  operands counts.
- **An index of an array with at most 256 bytes was computed in 8 bits also when its low byte depends on the bits above it**:
  `small[(b - 200) / 7 & 3]` with b = 5 read the element 0 instead of 2. An index has 16 bits.
- `high(-5)` was 255, `la = -200 >> (5 << 1000)` was -200 instead of 0.
- "Undefined variable" for `b = … sizeof(S) …` directly in front of another assignment to b.
- **The distance of two pointers that are known only at run time was positive when it was negative**: `@wa[1] - p` with `p = @wa[5]`
  was 32764, as in C it is -4 ($FFFC); constant addresses gave -4 already.
- **Variables in the initial value of a local variable could be overwritten by a routine that the same value calls**: `word p[3] = {g(5, 6), n, m}`
  read the variables of `g` instead of `n` and `m`.
- **A struct argument was overwritten when a later argument called the same routine**, also inside of another one: `add(a, add(b, 3))`
  calculated with `b` twice. The same for calls in a struct literal, and for the address of an element with a call in its index.
- `here = {here.y, here.x}` gave `{2, 2}` instead of `{2, 1}`: a value was stored before the next one was read.
- `return gcd(b, a % b)` with `word` or `long` parameters: a parameter of the recursive call was stored before the next argument was read.
- `.error`, `.warning` and `.info` behind a statement that ends with a name, a call or `]` were read as the name of a field; inside of a routine
  they were reported at the position of the statement in front of them.
- The warning about recursion was missing when the initial value of a local variable needs a parameter behind the call.
- **Two enums with the same name were accepted and the second one replaced the first**: the program got wrong values
  without a message, for example two modules with a private `enum State`.
- A parameter or a local struct variable with the name of an enum: `e.p` read the enum member instead of the field.
- **`a << n` and `a >> n` used only the low byte of the count**: a count of 256 in a `word` gave `a` instead of 0, and
  `b << (c + d)` was wrong when the sum exceeded 255.
- **Too many values in one list for an array with several dimensions overwrote the next variable** (`byte z[2][2] = {1,2,3,4,5}`).
- **Parameters like `byte a[]` work**: the address of the array is passed, as in C. Only its low byte was passed.
- Messages about a global variable could have the position of a local variable with the same name in a function.
- **`byte text[6] = "Hi"` did not set the rest of a variable to 0**, only of a constant.
- **Numbers above 32 bits were cut off without a message**: `l = 4294967296` stored 0.
- A local variable that only an `asm` block writes counted as uninitialized.
- Python exceptions for `007`, for sums of 300 operands and for 80 parentheses.
- **`f() * 0` did not call `f()`**, and `w * 0` with a `word` `w` did not count for the width of the expression.
- "Undefined variable 'ICCOM_COMMANDS'" for programs with `fopen()` / `fclose()`: an enum member in a call whose result
  is overwritten at once.
- Two private procedures of the same name in different modules: "'N' is not exported by …".
- **`.undef X ; comment` did nothing**, and `.define`, `.undef`, `.ifdef`, `.ifndef` with a comment right behind the symbol
  (`.ifdef X;comment`) meant another symbol: the wrong branch was compiled without a message.
- **Directives in block comments** (`/* ... */`) were carried out: `.define`, `.include`, `.module`, `.ifdef` and others.
- `.define NAME text` in an `asm` block got lost; it is a macro of the assembler now.
- VS Code extension and the website: `.incbin` is coloured.
- VS Code extension and the website: an enum member or a field named like a directive (`Response.Error`, `s.info`) was
  coloured as `.error`, `.info`.

## [1.0.0] - 2026-12-15

**The first stable release.** It contains all changes since 0.9.5: version 0.9.6 was not released on its own,
its changes are listed in the next section. Highlights:

- interrupt handlers written in ZAP! (`#interrupt`), own copies of routines for them (`#copy`), `volatile` and `port`
  for data shared with interrupts and hardware;
- `switch` with jump tables and `case` with any constant expression, unions, comparison of structs;
- `@` of any object, the pointer returned by a function used directly, constant pointers at known addresses;
- loops over arrays with hidden pointers, also with `word` and `long` counters;
- an optimizer (`-O1`) that follows the values of registers, flags and memory, also across calls, branches and
  `asm` blocks;
- the whole documentation checked against the compiler; the website colours ZAP! code and 65C02 assembly.

Programs run about 2x as fast as the same programs in Action! (1.74x to 12.85x per test, see
[benchmarks/BENCHMARKS.md](benchmarks/BENCHMARKS.md)).

Some programs need changes: see "Changed — what used to be ignored is now an error" below and "Changed — language
semantics" in 0.9.6.

### Added

- **`#copy`**: a routine that interrupt handlers call as well as the main program gets its own copy for every
  handler, so an interrupt during the call no longer overwrites its variables.
- **`@` gives the address of any object**: procedures and functions (`vector = @on_irq`, `const word jobs[2] = {@draw, @sound}`),
  data behind pointers (`@p^`), addresses in constant arrays and structs. Addresses that the linker knows (`@arr + 5`,
  `low(@wa[3])`, `@wa[5] - @wa[2]`) need no code.
- **The pointer returned by a function is used directly**: `f()^`, `f()[i]`, `(f() + 1)^`, `f()^.field`, also as the
  target of an assignment (`slot(k)^ = 5`). It had to be copied to a pointer variable first.
- **Interrupt handlers in ZAP**: `proc on_irq() #interrupt`. The compiler saves the registers that the
  procedure changes, restores them at its end and adds `RTI`. The handler cannot be called and has no
  parameters; `rti` in an `asm` block of its body is an error, `rts` and `jmp` out of it give a warning. `#interrupt #asm` marks a handler that is
  written completely in assembler, also one that ends with `rts` because the operating system calls it.
- **`case` accepts every constant expression** (`case 1 << 3`, `case SIZEOF(Point)`,
  `case MAX - 1`), and `switch` accepts pointers.
- **Constant expressions** with all operators everywhere: `const`, `enum` values, array sizes
  (also in structs), addresses. Constants, enums and structs may be declared in any order.
- Negative constants in `const`, `enum`, `return` and `case` (`const byte A = -1`).
- `@` of any element or field: `@arr[i + 1]`, `@p^.field`, `@m[i][j]`.
- Function calls in initializers of global variables; initialized arrays of struct pointers.
- Pointers and addresses can be assigned to `word` fields and through `word ^` pointers.
- Procedures, functions and local variables used only in `asm` blocks are kept without
  `#KEEP`.
- `.SETCPU` in the generated file: `ca65` needs no `--cpu` option and rejects instructions
  that the target processor does not have.
- Directives in upper case and with comments, `end ; comment` after an `asm` block.
- Tools `generated_tests/docs/check_docs.py` and `check_messages.py` (documentation against
  the compiler), `combo.py --const`, `mathcheck.py`. New tests 310–331 and fail/149–172.
- `h.ptr[i]`, `table[k][i]` and `(h.ptr + i)^`: pointers stored in struct fields and arrays
  can be indexed and used in pointer arithmetic directly.
- **Warnings**: a FOR loop whose constant bounds can never be reached (`for i = 0 to 256` with
  a `byte`) and a recursive call that overwrites a local variable still needed after it.
- Conditional directives of ca65 (`.if` ... `.endif`) can be used in `asm` blocks.
- A `volatile` pointer also protects the data behind it; `PEEK` and `POKE` are always
  performed.
- Struct values can be assigned, passed and compared at any location (`arr[i] = p^`,
  `f(arr[i])`, `arr[i] == s.field`).
- Array fields through a pointer (`p^.arr[i]`) and in nested structs.
- `a ^ (b + 1)` and `a ^ ~b` are accepted as XOR.
- Warning for `HIGH()` of a BYTE expression.
- Test matrices checked against a model: operands with calls, elements and dereferences
  (`combo.py --leaves`), assignment targets (`storecombo.py`), pointers (`ptrcombo.py`).
  New tests 283–309.

### Changed

- Data behind a constant pointer (`const byte ^SCREEN = $BC40`) are accessed at their known address: `SCREEN[3] = 1`
  is `STA $BC43` instead of a pointer in TMP0, also in loops (`STA $BC48,Y`).
- `long` values without a detour through the math routines: `return x + y`, arguments like `f(a + b)` and `la[2] += 1`
  are computed byte after byte, `la[k] <<= 1` is shifted in its place. With `-O1` 0.8 % less code.
- `memcpy` and `memset` (lib/string.zap) are faster for blocks of 256 bytes and more (scrolling a text screen: 8 %).
- Calls with computed register arguments (`p(a + 1, b + 2)`) need no stack when the arguments have no side
  effects.
- `-O1` reads `asm` blocks: a register that a block does not touch keeps its value across it (e.g. a loop counter
  in Y). What a block reads keeps the value that the code in front of it gives it, as without `-O1`.
- `-O1`: saving a register on the stack is left out when it holds the same value again; a number on the stack is
  loaded again (`LDA #n` instead of `PHA … PLA`).
- `while` / `repeat` with two `word` variables (`while i < n`) compare the high bytes first: faster for loops over
  more than one page.
- `switch`: the body of the case tested last follows the tests directly (one jump less).
- `switch`: three or more consecutive values of one case are tested together (`case '0'` … `case '9'`).
- **`switch` with 8 or more close values (14 on the 6502) jumps through a table**: about 18 cycles on the 65C02,
  31 on the 6502, instead of 4 cycles per case tested before the right one.
- Elements of large arrays outside of loops (1, 2, 4 or 8 bytes, a `byte` index or a `word` index
  into an array of words) need a shorter address computation: the low byte of the offset stays in Y.
  Tests with `-O1`: 0.5 % less code.
- Structs, unions and enums of an included file without `.module` are visible like everything
  else in it; `#EXPORT` is not needed any more.
- **`target op= value` evaluates the target once**, like C: `a[f()] += 1` calls `f()` once (it was called twice), a `volatile`
  variable or `peek()` in an index is read once.
- The difference of two pointers stored in fields or array elements is the distance in
  elements, as for pointer variables.

### Changed — what used to be ignored is now an error

- **Unknown command line options**, a second source file and missing option values.
  (`--cpu 6502` in older documentation never had any effect; the option is `-6502`.)
- **Unknown directives** (`.segment` outside of an `asm` block, misspelled names), `.include`
  without quotes and stray names between declarations.
- **Uninitialized local variables** are also found in initializers of other locals
  (`byte y = x + 1`), in the index or pointer on the left side of an assignment
  (`arr[i] = 1`, `p^ = 1`) and after a `break` out of a `repeat` loop. On the other hand
  a variable that is assigned in all branches of a `switch` with `default`, or in an `if`
  whose other branch returns, is accepted.
- **`#NOEXPORT` variables, constants and functions** of a module cannot be used in other files
  (as procedures and types already could not).
- A default parameter value that is wider than the parameter, and an omitted argument
  without a default value.
- **A `long` value, a pointer or a struct as an index** (`arr[l]`, `p[l]`): an index is `byte` or `word`. Write
  `arr[loww(l)]`; loops with a `long` counter are as fast with it as with a `word` counter.
- **A constant index outside of an array** is found for named constants and enum members, too (`arr[N]` with
  `const byte N = 10` and `byte arr[10]`; only numbers were checked). The message counts the dimensions from 0.
- **A `long` value as the offset of a pointer** (`p + l`, `p += l`, `@arr + l`): write `p + loww(l)`.

### Improved optimizer (`-O1`)

- **Loops**: a register that has the same value in every pass is loaded in front of the loop,
  and a `byte` loop variable used as an index stays in `X` or `Y`. `for i = 0 to 40 / a[i] = 7`
  takes 4 instructions per pass instead of 7.
- **Loops with a `word` counter** (the pointers and the short test also without `-O1`): arrays are accessed
  through hidden pointers that move with the index, in `for`, `while` and `repeat` loops and
  also for elements wider than a byte, structs, pointers, `PEEK` and `POKE`. The end of a `for`
  loop is tested with one compare in most passes. The low byte of the counter, or the whole
  counter, stays in `X` / `Y`. `for i = 0 to 2000 / flags[i] = 1` takes 16 cycles per pass
  instead of 31.
- **Arrays of `word`, `long` and small structs in loops** (also without `-O1`): a common offset in
  `Y` instead of a pointer addition for every array, arithmetic byte by byte. `wa[i] = 0` takes 22
  cycles per pass instead of 38, `wa[i] = wb[i] + wc[i]` 44 instead of 120.
- **Small arrays (up to 256 bytes) of `word`, `long` and structs with a `byte` index in loops**: `i * size` is not
  computed in every pass; with `-O1` both `i` and the offset mostly stay in registers (`bs[i] = ws[i]`: 20 cycles
  per pass instead of 29). `arr[i + 1]` in a `for` loop is `arr+1,Y` (both also without `-O1`).
- **`word` loops over elements that stay in one page** (`for i = 0 to 100 / wa[i] = 0`) take 19 cycles per pass instead of 27.
- **Loops with a `long` counter, start or end** are as fast as with `word` (also without `-O1`): only the bytes
  that can change are counted and compared, and arrays use the same hidden pointers.
  `for i = 0 to 1000 / big[loww(i)] = 7` with `long i` takes 14 cycles per pass instead of 69.
- **`l += 5`, `l -= b`, `w += 3`** (a `long` or `word` variable and one byte) take 13 cycles in most cases; `long` used to
  call a routine (over 100), `word` took up to 24 (also without `-O1`).
- **`long` values compared with small constants or `word` values** need up to 10 cycles less (also without `-O1`).
- **`for` loops whose body does not need the variable** count down (`DEX / BNE`).
- **`while` loops** test the condition at the end (also without `-O1`): one branch per pass instead
  of a branch and a `JMP`. With `-O1` the first test is omitted when its result is known.
- **Comparisons with constants**: `x <= 5` is tested as `x < 6` and `w > 255` as `w >= 256`, which
  needs one branch, or one byte, less (also without `-O1`).
- A store of a value that the variable already has on every path is removed.
- **Calls**: the compiler knows which registers and variables every routine changes (also
  `#asm` routines that save and restore registers), so values survive a call.
- Values of registers and variables are followed across branches and labels. A variable
  whose address is never used (`@x`, `asm`) cannot change through a pointer or `POKE`.
- A constant stored repeatedly waits in a free `X` or `Y`.
- A value that goes to `X` or `Y` is loaded there at once (`LDY #$0C` instead of `LDA #$0C … TAY`), a
  variable with a known value is used as a constant in every instruction, and a comparison of
  two known values is decided by the compiler.
- **Zero page** (also without `-O1`): only the temporaries that the program really uses are reserved
  (it was always 50 bytes), pointers sharing a slot are counted once. When zero page is too
  small, the most used variables get it, counted by the depth of loops.
- **Comparisons of `word` and `long` array elements** go byte by byte without temporaries (also
  without `-O1`); an index used by both sides is loaded once.
- The test programs are 5.8 % (65C02) and 7.0 % (6502) shorter, array loops up to 28 % faster.
- **Arithmetic with values that the compiler knows** is done at compile time, also over several bytes (`w = 256 / w -= 2`).
- **Structs, arrays and strings** are copied by a short loop in place instead of a call with two addresses, up to 4 bytes
  directly; `p^ = s` and `s = p^` use the pointer itself (also without `-O1`).
- **Values behind pointers and elements of large arrays** (`word`, `long`) are copied, computed and compared byte by byte
  without temporaries: `l = l + p^`, `la[i] = la[i] + 1`, `if p^.l == l` (also without `-O1`).
- **Shifts of `long` by a constant and `* / %` by a power of two** are inline, whole bytes are only moved: `l >> 8` takes
  about 25 cycles instead of more than 250 (also without `-O1`).
- **Comparisons** of `word` values are shorter, `x < f()` needs no temporary, and `b = x < y` needs no jump (also without `-O1`).
- **`for` loops with a global variable** count down like those with a local one when nobody can read the variable during
  the loop (also without `-O1`). `for i = 0 to 300 / wa[i] = $0707` with a global `word i` takes 24 cycles per pass
  instead of 41, `wa[i] = i` 34 instead of 38.
- **Loops in interrupt handlers** are optimised like those of the main program (`buf[w] = w` 34 instead of 52 cycles per pass): variables that only the
  handler uses cannot be changed by anybody else.
- **Parts of values** (also without `-O1`): `b = (w + 1) & 3`, `b = w * 5`, `low(l + w)`, `loww(l * 3)` compute only the bytes
  that are needed; `low()`, `high()`, `loww()` and `highw()` of an element, a field or `p^` read only their bytes.
- **Products with constants** (also without `-O1`): `x * 15` is `16 * x - x`; a `byte` result never calls the multiplication
  routine (35 instead of 200 cycles at most). `15 * x` is treated like `x * 15`.
- **Neighbours in small arrays** (also without `-O1`): `arr[i + 1]`, `arr[i - 2]` use `INY` / `DEY` (up to 3 steps), so a
  computed value need not wait on the stack; `arr[low(w)]` is `LDY w`.
- **Structs of up to 6 bytes in small arrays** (`s = ps[i]`, `ps[i] = ps[j]`, also without `-O1`) are copied with index
  registers, without computing an address.
- **Behind an `asm` block** that ends with a store (`sta _F$X`) the value is not loaded again.
- **Routines of modules** are optimised like all others: the compiler knows all their calls. Only those with `#KEEP` or
  `#EXPORT` can be called from outside of the program (1.5 % fewer cycles in the tests).
- **65C02**: near jumps use `BRA`, one byte less (also without `-O1`).
- Together the test programs are 6.5 % shorter and on average 8 % faster than before these eight changes
  (3.5 % and 4 % without `-O1`).
- **An interrupt handler written in assembler must save every register it changes**, `X` and `Y`
  included: the program now keeps values in them during whole loops. (See also `#INTERRUPT`.)

### Zero page

- `__MATH_STACK` takes only as many bytes as the program needs (mostly 4 instead of 32), separately for the
  main program and for every interrupt handler.
- `#ZP` variables are accepted whenever they fit next to the temporaries that the program really uses.

### Changed — code generation

- The RPN evaluator was replaced by direct code for `+ - & | ^` and shifts. The test suite
  is about 11 % smaller and 15 % faster.
- Multiplication by a constant uses shifts and additions for every constant where it pays
  off; shifts by 8 or more are byte moves; `p[i]`
  and `POKE(address + i, v)` are `LDY i / … (p),Y`.
- Text-based peephole rules were replaced by value and liveness analysis in `regopt.py`.

### Fixed — wrong code in all earlier versions

- **`if f(a) + 1 < g(b) + 1`** (both sides computed, `byte` or `word`): the left value was lost when the function on
  the right side contained such a comparison itself, or `long` arithmetic.
- **`a[i] += g()`** when `g()` changes the global variable `i` (also `p^ += g()` with the pointer `p`): one element was read
  and another one written.
- **Constant arrays and structs** (`const byte t[2] = {N, 1}`) used in a routine with its own constant `N` got the value of
  the local one.
- **`static` variables** can be initialized with constants of their routine (these were unknown, or the global ones
  with the same name were used).
- **`low(arr)` and `high(arr)`** with the name of an array gave its first two bytes instead of its address.
- **A `long` value as an index or as the offset of a pointer** (`arr[l]`, `(p + l)^`) read or wrote a wrong
  element in nearly all cases. Both are an error now.
- **`p += 3`** (1 to 3, also `-=`) with a pointer to a struct was refused by the assembler when the distance was
  longer than 255 bytes.
- **ZAP procedures called from an interrupt handler** shared local variables, temporaries and
  runtime routines with the main program, so an interrupt could destroy a running calculation.
  They now have their own ones (`__IRQn_…`); a procedure used by both sides gives a warning.
- **`w <= 256`** (a `word` variable compared with any multiple of 256; also `!(w > 256)`,
  `256 >= w`, `until w <= 256` and loops counting down to 256) was true for 257 – 511, too.
- **`arr[i]` in a `for` loop from 0 with an array longer than 256 bytes**: wrong elements were
  used when the body changed `i`, when it called a procedure with a similar loop, when another
  such loop was inside, or when a value was computed at the same time.
- **Local variables sharing memory**: a variable needed after a `switch` without a matching
  branch, in the next branch (fall-through), or after a loop that was not executed could be
  overwritten by another local or by a called procedure.
- **A `byte` argument of a `word` parameter** could get a random high byte when the result of
  the call was stored into a `byte` or compared: `b = f(x + y)` with `byte x, y` and
  `f(word p)`.
- **`arr[i]` or `p[i]` after an `if`** whose body used the same index: when the body was
  skipped, the element was read or written with a wrong index.
- **`if w == 0` and `if w > b`** (a `word` compared with zero or a `byte`) with a body longer
  than 127 bytes could not be assembled (`Range error`).

- **`word / byte` and `word % byte`** gave a wrong result for divisors above 128
  (`60001 / 251` was 0). Also used for the distance of pointers to large structs.
- **`~` of a constant** was computed in 16 bits: `l & ~$0F` cleared the upper half of a
  `long`, `b == ~$0F` was never true for a `byte`. Negative constants as operands of wider
  operations (`w = b * -3`) had the same problem.
- **`if 0 ... else ... end`** lost the `else` branch; constants above 65535 whose low 16
  bits are zero counted as false.
- **`repeat ... until <constant>` inside another loop**: `break` left the outer loop.
- **Struct initializers and literals with computed values**: wrong carry (44 instead of
  300), `long` fields got one byte.
- **Default parameter values**: a called function was removed as unused, its locals could
  share memory with the caller, names were looked up in the caller.
- **`HIGHW()` / `LOWW()` of a `const long`** read memory instead of the constant; the
  assembler symbol of a `const long` contained one byte only.
- **`if f()` with a function written in assembler (`#asm`)** tested processor flags that the
  function did not have to set.
- Names used only in `asm` blocks nested in `if` / loops, or only in struct literals, were
  removed as unused.
- **A variable named like a type** (`word t` with `struct T`) could not be assigned in the first
  statement of a procedure.
- The warning about a **recursive call that overwrites a variable** did not appear when the call
  was in the condition of an `if` or a loop.
- **Calls of procedures inside functions** were not checked: an unknown procedure was found only by
  the assembler, and superfluous arguments were ignored.
- `return` with a value in a procedure gave a meaningless message at 1:1.
- **A macro used in an `asm` block** counted as 3 bytes, so a branch over the block could be out of
  range (`Range error` of the assembler).
- Warnings showed a wrong line number in files with `.include` or `.ifdef` lines.
- `lib/atari/PIA.zap` contained a misspelled directive.

- **An operand next to a function call** could be destroyed by the call: `a + f(x) + 1`,
  `w & f(x)`, `p + f(x)`, `g - a[i] * 2`, `g + (a[i] - a[i-1])`. The same held for an index
  with a call or a computed index (`a[f(x)] = v`, `p[f(x)]`, `p^.arr[i]`): the program wrote
  to a wrong address.
- **`x = 5` followed by `x = f()`**: the first store was removed although `f` read `x`.
- **Array fields** that do not start at offset 0 of the struct (`s.arr[i]`) were read and
  written at a wrong address.
- **`arr[i].field` after a branch or a call**: a remembered address was used although the
  code that computed it had not run or `i` had changed.
- **`p = q` for pointers to structs** copied the size of the struct instead of 2 bytes and
  overwrote the following variables.
- **`long ^` pointers** in struct fields and compound expressions were handled as 32-bit
  values. The offset of `long ^`, `word ^` and struct pointers was not scaled in some
  assignments (`word w = p + i`).
- **`p[i]` through a pointer variable** was typed as a pointer: `w[i] + 1` was wrong and
  `p[i] == 20` was rejected.
- **An array name in arithmetic** (`p = arr + i`) loaded the first bytes of the array
  instead of its address.
- **`if a * b`, `if f()`** could take the wrong branch when the BYTE result was computed from
  a wider value.
- **`PEEK` / `POKE` with a computed BYTE address** or with `LOWW()` / `HIGHW()` used a wrong
  address.
- **`w &= b`, `l |= w`** with a narrower operand used the bytes behind it.
- **LONG, pointer and array fields of const structs** were stored with a wrong size in ROM.
- **`(a & 48) ^ ~b`**: a unary operator on the right destroyed the left operand.
- **-O1 changed user `asm` blocks** (and removed jumps in them even without -O1). They are
  now emitted exactly as written.
- -O1: several optimizer rules ignored later uses of X, changed index registers, aliases
  and branch targets.

### Fixed — wrong data

- `memcpy` (lib/string.zap) with the destination above the source copied the last up to 255 bytes from a wrong
  place.

### Fixed — writes to constants that were accepted

- An assignment to a constant was checked only in routines that are called: `K = 2`, `table[0] = 1`, `c.x = 1` and
  `(@table + 1)^ = 0` in a routine that nothing calls compiled.
- Nested targets were not checked at all: `c.inner.x = 1`, `c.list[1] = 1`, `cs[1].x = 1` and `t[1][0] = 1` changed
  constant data.

### Fixed — wrong errors

- Reading through a constant pointer (`x = SCREEN^`, `x = (SCREEN + 3)^`) was rejected with "Cannot dereference
  non-pointer"; writing and `SCREEN[3]` worked.

- `@c` of a `const` struct was rejected ("A constant has no address"); constant structs are in memory like constant
  arrays.
- `SCREEN[3] = 1` with a constant pointer (`const byte ^SCREEN = $BC40`) was rejected as an element of a constant
  array; like `SCREEN^ = 1` it writes to the memory behind the pointer.

### Fixed — programs that could not be assembled

- A `switch` over a `word` or `long` value with about 20 values in a group could not be assembled
  ("Range error").
- With a small zero page, or with a jump table in an interrupt handler, a program with a `switch` jump table
  could not be assembled.

### Documentation

- The website colours `volatile`, `port`, `union`, all attributes (`#ASM`, `#INTERRUPT`, `#COPY`, `#ZP`, `#BSS`) and
  assembly with 65C02 instructions; syntax forms (```` ```zap-syntax ````) are coloured, too, but not compiled by the
  documentation check. Words that the language does not have (`exit`, `procx`, `funcx`, `TRUE`, `FALSE`, `NULL`) are
  no longer coloured, also in the VS Code extension.
- Examples in numbered lists lost 3 spaces of their indentation on the website; the two sections on `switch` are one,
  the rules and uses of `static` stand with `static`, which also explains its difference from `volatile` and `-O1`.
  Complete tables of contents, two links that led nowhere.
- The whole documentation was checked against the compiler: every example compiles, every
  listed error message exists. Corrected among others: operator precedence, memory is not
  cleared at program start, locals do not keep their values, linking for the Atari.

### Tests

- A pass test can have a `.expect` file with expectations about the generated code, checked in every variant; the
  `volatile` checks run in `make tests` (test 382).

## 0.9.6 - 2026-12 (not released on its own, part of 1.0.0)

### Changed — language semantics (may require source changes)

- **Expression width rule.** An expression is evaluated in max(width of its target, width
  of its widest operand) and then truncated to the target. BYTE `+` and `-` are symmetric
  in wider contexts: target, element, field, argument, return value, pointer offset, array
  index, operand of a WORD/LONG expression. For example `word w = 100 - 200` is now `$FF9C`,
  not `$009C`. Shifts and unary `-` / `~` follow the same rule.
- **Comparisons** are evaluated in the width of their wider side (`if a + b == w300`).
- **`continue` in a `for` loop** performs the step and then the test, like C. Before, it
  skipped the step.
- **A constant negative `step`** counts down while `i > end` (`for i = 10 to 0 step -1`).
- **All variables are optimised**, global and local: a value may be kept in a register, and
  a store overwritten before any read is removed. Variables shared with an interrupt
  handler, the OS or hardware must be declared `volatile`. Fixed-address and port variables
  are always volatile.
- **`port` is a prefix modifier** (`port byte AUDF1 @$D200 #WR`, `port struct VIA`,
  `port union`, `port byte F` as a struct field). `#RD` / `#WR` stay suffixes. `port` is now
  a reserved word.

### Deprecated

- The `#PORT` suffix (`byte X @addr #PORT`, `struct S #PORT`). It is still accepted with a
  warning; use the `port` prefix.

### Added

- `volatile` modifier (`volatile byte flag`, `static volatile byte n = 0`).
- Unions (`union … end`), including port unions.
- `#ZP` / `#BSS` storage modifiers.
- Struct comparison `==` / `!=` (byte-wise, equal-size structs).
- `switch` on array elements and struct fields.
- Tools:
  - `generated_tests/combo/combo.py`: BYTE/WORD/LONG expression matrix checked against
    a model;
  - `generated_tests/opt_audit/rule_ablation.py`: measures every peephole rule;
  - `generated_tests/volatile/check_volatile.py` (in 1.0.0 the test pass/382).
- Many new regression tests (tests 250–281).

### Changed — code generation (-O1 and default)

- Small arrays and struct arrays (≤ 256 B) use `abs,X` / `abs,Y` addressing; a constant
  index gives an absolute address.
- Conditions (`&&`, `||`, `!`, relations) are compiled as jump code.
- New register / flag / memory value-tracking pass `regopt.py` (-O1). Overlapping peephole
  rules were removed by measurement.
- Register arguments are passed without stack round trips; 8-bit memory operands are used
  directly.
- WORD/LONG values are copied, compared and computed byte by byte without `__MATH0` copies.
- `for` loops: constant bounds compared as immediates, test at the bottom of the loop,
  `DEC` / `BNE` for count-down loops.
- `switch`: the selector is kept in A (BYTE) or A/X (WORD); case values are grouped by
  their high bytes.
- Unified power-of-2 strength reduction for `*`, `/`, `%`; optimised `low()` / `high()`
  arguments.
- On the test suite, -O1 code is about 15 % smaller and 6 % faster than before this
  optimisation work.

### Fixed

Many code-generation bugs found by the new matrix and regression tests. Among them:

- **Optimiser:**
  - `(x - y) >> 1` was computed as `x - y - 1`;
  - Y was assumed to survive `JSR`;
  - stores to LONG struct fields were dropped in -O1;
  - the first of two stores to a fixed-address register was dropped.
- **Comparisons:**
  - the right operand was lost when the left one called a math routine
    (`b1 * b2 == k[0]`, `l2 * l3 == l6`).
- **Stores and initializers:**
  - stale `__MATH0` in LONG array stores with a constant index;
  - multidimensional array initializers were emitted as garbage;
  - negative initializers (`long l = -1`) were wrong;
  - WORD array data with negative values did not assemble.
- **Runtime library and zero page:**
  - `DIV8_16` / `MOD8_16` referenced a routine that was not emitted;
  - the zero-page budget missed the dedicated `TMP1`.
- **Promotion and pointers:**
  - BYTE → WORD/LONG promotion and narrowing bugs;
  - pointer difference returned bytes instead of elements;
  - `40*y+x` was wrong for `y > 16`.
- **Ports:** a store to a write-only port instance field was rejected.

## [0.9.5] - 2026-06

### Added

- Pure assembly procedures and functions (`proc … #ASM`, `func … #ASM`). Nothing between
  `ASM` and `END` is parsed.
- VS Code extension packaged as `.vsix`.

### Fixed

- Missing labels in generated assembly for modules
- `#NOEXPORT` handling
- Syntax highlighting of `#asm` declarations and `ASM … END` blocks

### Added (documentation and project)

- **GitHub Pages documentation site** at `dushino.github.io/ZAP-compiler/` with full ZAP! syntax highlighting
  - Built with Jekyll + `just-the-docs` theme
  - Custom Prism.js language definition for ZAP! (`docs/assets/prism/prism-zap.js`)
  - Sidebar navigation, search, "Edit on GitHub" links
- "Docs" badge in `README.md` linking to the Pages site
- Public release preparation: `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CHANGELOG.md`
- GitHub issue templates (bug report, feature request) and pull request template
- GitHub Actions CI workflow that runs the test suite on Ubuntu with cc65
- "Building the Compiler from Source" section in `docs/GETTING_STARTED.md`
- Link to `CONTRIBUTING.md` in `README.md`

### Changed

- **Renamed `DOC/` → `docs/`** to match GitHub Pages conventions. All references in README, CONTRIBUTING, PR template, etc. updated.
- `make_dist.bat` and `make_dist.sh` now respect `ZAPC_INSTALL_DIR` environment variable instead of hardcoded paths
- `work/go.bat` and `benchmarks/go.bat` now respect `ALTIRRA` environment variable instead of hardcoded paths
- IDE extension version aligned with compiler version (0.9.4)
- `.gitignore` extended to cover `.venv/`, generated `.s` files, PyInstaller artifacts, and Jekyll build artifacts under `docs/`

## [0.9.4] - 2026-04

### Added

- Local variable naming collision fix using `$` separator (`_PROC$VAR` instead of `_PROC_VAR`)
- ca65 `.FEATURE dollar_in_identifiers` emitted automatically in assembly header
- Standard library redesign with Atari CIO status codes for ERRNO
- Shared BCD print engine using 6502 SED double-dabble for `printb`/`printw`/`printl`
- `putxw` for word hex output
- Argument width validation for procedure and function calls
- `PEEK`/`POKE` built-in type validation
- Word-index array subscript support
- Sieve peephole optimizations (dead low-byte cmp, TMP2 elimination, inline ADD16, 65C02 indirect)
- New regression tests: 201–207

### Fixed

- Word-vs-constant comparison codegen (LT, LE, GT, GE all rewritten)
- Slot liveness / argument evaluation order bug for nested calls
- Double-mapped line number bug in error reporting
- TMP2 round-trip elimination for struct field stores
- ZP budget calculation: `zp_start + temps` instead of `max(zp_start, temps)`

## 0.9.0 - earlier (not published)

### Added

- Initial public-ready feature set
- 32-bit `LONG` support
- C-style pointer arithmetic
- Enum support
- `-ZPSTART` and `-cfg` CLI flags for zero-page budget control
- ZP overflow detection at compile time

[Unreleased]: https://github.com/Dushino/ZAP-compiler/compare/1.1.0...HEAD
[1.1.0]: https://github.com/Dushino/ZAP-compiler/compare/1.0.0...1.1.0
[1.0.0]: https://github.com/Dushino/ZAP-compiler/compare/v0.9.5...1.0.0
[0.9.5]: https://github.com/Dushino/ZAP-compiler/compare/v0.9.4...v0.9.5
[0.9.4]: https://github.com/Dushino/ZAP-compiler/releases/tag/v0.9.4
