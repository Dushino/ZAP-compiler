; Declarations: modifiers and the places where they are possible.

;; case name-without-a-type  rule: DECL-1
counter
proc main()
end
;; error 1:1: Expected declaration, PROC, FUNC, STRUCT, or UNION, got identifier 'COUNTER'

;; case local-port  rule: PORT-3
proc main()
    port byte colour @$D012
    colour = 1
end
;; error 2:15: PORT modifier can only be used on global variables

;; case port-struct-without-address  rule: PSTRUCT-4
port struct Chip
    byte data
end
Chip sound
proc main()
end
;; error 4:6: 'SOUND' is a port struct and requires address specification with @

;; case port-struct-with-value  rule: PSTRUCT-4
port struct Chip
    byte data
end
Chip sound @$D400 = {1}
proc main()
end
;; error 4:6: PORT variable cannot have initializer

;; case two-devices  rule: PSTRUCT-4
; An array without the prefix: several devices one behind the other.
port struct Chip
    byte data
    byte control
end
Chip sound[2] @$0600
byte i = 1
proc main()
    sound[0].data = 5
    sound[i].control = 6
end
;; writes $0600-$0603
;; expect sound = {byte 5, ...}

;; case local-modifier  rule: MODIF-7
func byte f()
    byte x #NOEXPORT
    x = 1
    return x
end
proc main()
end
;; error 2:12: #NOEXPORT is only for global declarations

;; case kept-local-variable  rule: MODIF-2
; A local variable that nothing in the program names has its place in memory and its label.
proc main()
    byte spare #KEEP
    byte unused
end
;; code * =1 _MAIN\$SPARE
;; code * =0 _MAIN\$UNUSED

;; case local-storage-modifier  rule: MODIF-7, DECL-18
byte result
proc main()
    byte x #BSS
    byte y #ZP
    x = 4
    y = x + 1
    result = y
end
;; expect result = 5

;; case modifiers-choose-the-place-of-local-variables  rule: DECL-17, DECL-18, MODIF-7
; the high byte of an address in the zero page is 0; the two variables could share the place of others, but have it chosen
byte r, array_page, plain_page, byte_page
proc f(byte n)
    byte a[4] #ZP
    byte plain[4]
    byte b #BSS
    byte c
    b = n
    c = b + 1
    a[b] = c
    plain[b] = a[b] + 1
    r = plain[b] + c
    asm
        lda #>_F$A
        sta _ARRAY_PAGE
        lda #>_F$PLAIN
        beq @zero
        lda #1
@zero:  sta _PLAIN_PAGE
        lda #>_F$B
        beq @last
        lda #1
@last:  sta _BYTE_PAGE
    end
end
proc main()
    f(3)
end
;; expect r = 9, array_page = 0, plain_page = 1, byte_page = 1

;; case modifier-at-the-beginning-of-a-line  rule: MODIF-8, DECL-17
; #ZP puts pa into the zero page, not zw: the high byte of its address is 0.
byte ^pa[4]
#ZP word zw[10]
byte pa_page = 9, zw_in_front = 9, second
proc main()
    pa[1] = @pa_page
    zw[1] = 5
    pa_page = high(@pa)
    zw_in_front = high(@zw) == 0
    second = low(zw[1])
end
;; warning 3:1: #ZP at the beginning of a line belongs to the declaration above it (line 2): a modifier stands at the end of its declaration
;; expect pa_page = 0, zw_in_front = 0, second = 5

;; case modifiers-at-the-beginning-of-a-line-everywhere  rule: MODIF-8
; One warning for a line, with the line where the declaration ends.
struct Chip
    #NOEXPORT
    byte a
end
port struct Device
    byte data
        #RD
end
enum Kind
    #Export
    ONE = 1
end
const byte t[2] = {3,
                   4}

; a comment

    #keep #noexport
proc spare(byte a,
           byte b)
    #KEEP
    #EXPORT
end
func byte five()
#ASM
    lda #5
    rts
end
byte r
proc main()
    byte x
    #BSS
    x = five()
    r = x + Kind.ONE + t[1]
end
;; warning 3:5: #NOEXPORT at the beginning of a line belongs to the declaration above it (line 2): a modifier stands at the end of its declaration
;; warning 8:9: #RD at the beginning of a line belongs to the declaration above it (line 7): a modifier stands at the end of its declaration
;; warning 11:5: #EXPORT at the beginning of a line belongs to the declaration above it (line 10): a modifier stands at the end of its declaration
;; warning 19:5: #KEEP at the beginning of a line belongs to the declaration above it (line 15): a modifier stands at the end of its declaration
;; warning 22:5: #KEEP at the beginning of a line belongs to the declaration above it (line 21): a modifier stands at the end of its declaration
;; warning 23:5: #EXPORT at the beginning of a line belongs to the declaration above it (line 22): a modifier stands at the end of its declaration
;; warning 26:1: #ASM at the beginning of a line belongs to the declaration above it (line 25): a modifier stands at the end of its declaration
;; warning 33:5: #BSS at the beginning of a line belongs to the declaration above it (line 32): a modifier stands at the end of its declaration
;; expect r = 10

;; case modifier-in-front-of-a-local-variable  rule: MODIF-8, MODIF-7
; It belongs to the head of the procedure.
proc main()
    #ZP byte x
    x = 1
end
;; warning 3:5: #ZP at the beginning of a line belongs to the declaration above it (line 2): a modifier stands at the end of its declaration
;; error 3:5: Unsupported declaration modifier 'ZP'

;; case modifiers-behind-a-declaration-over-several-lines  rule: MODIF-8
; Behind the last token of the declaration, in the same line: no warning.
byte a[3] = {1,
             2, 3
            } #BSS #KEEP
byte b, c
    , d #ZP
func byte sum(byte x,
              byte y) #KEEP #NOEXPORT
    return x + y
end
proc main()
    b = sum(a[1], a[2])
    c = b + 1
    d = c + 1
end
;; expect b = 5, c = 6, d = 7

;; case field-with-address  rule: STRUCT-4
struct Chip
    byte data @$D400
end
proc main()
end
;; error 2:15: A field has no address of its own, its place is inside of the struct

;; case address-that-breaks-a-rule-of-an-operator  rule: DECL-4, FN-4
byte b @ $0600 + highw(7)
proc main()
end
;; error 1:24: HIGHW() requires a LONG argument

;; case address-behind-the-initializer  rule: DECL-4
;; writes $0600-$0603
byte x = 5 @$0600
word w @$0602 = 1000
byte r
proc main()
    r = peek($0600) + peek($0602)
end
;; expect x = {byte 5}, w = {word 1000}, r = 237

;; case name-of-an-enum-as-a-type  rule: ENUM-11
; As in C: variables, arrays, pointers, fields, parameters and results with the base type of the enum.
enum Mode
    OFF
    SLOW
    FAST = 200
end
enum word Place
    NEAR = 300
    FAR = 1000
end
struct Car
    Mode mode
    Place at
end
Mode m = Mode.SLOW
Place where = Place.FAR
Mode list[3] = {Mode.OFF, Mode.FAST, Mode.SLOW}
Mode ^pm = @list[1]
Car auto = {Mode.FAST, Place.NEAR}
func Mode faster(Mode x, Place p = Place.NEAR)
    Mode y = x + 1
    return y + p / 100
end
proc main()
    m = faster(m)
    where += sizeof(Car)
    pm^ += 1
end
;; expect m = 5, where = 1003, list = {0, 201, 1}, auto = {byte 200, word 300}

;; case constants-of-every-kind  rule: CONST-1, CONST-4, CONST-5
; Scalars and pointers have no memory, arrays and structs have: @ gives their address.
;; code * =0 ^_KB:
;; code * =0 ^_KP:
struct Point
    byte x
    word y
end
const byte KB = 7
const word ^KP = $9000
const byte KA[3] = {1, 2, 3}
const Point KS = {4, 500}
byte r1, r3
word r2, r4, r5
proc main()
    const byte LOCAL = 9
    const byte LA[2] = {5, 6}
    byte ^p = @KA
    r1 = KB + LOCAL
    r2 = KP
    r3 = p[2] + LA[1] + KS.x
    r4 = KS.y
    r5 = @KA[2] - @KA
end
;; expect r1 = 16, r2 = $9000, r3 = 13, r4 = 500, r5 = 2

;; case constant-without-a-value  rule: CONST-1
const byte K
proc main()
end
;; error 1:12: CONST must have initializer (expression, list, or string)

;; case constant-with-a-variable-as-its-value  rule: CONST-1, CONST-8
byte v = 1
const byte K = v
proc main()
end
;; error 2:16: 'V' is not a const

;; case assignment-to-a-constant  rule: CONST-2
const byte K = 1
proc main()
    K = 2
end
;; error 3:5: Cannot assign to const variable 'K'

;; case assignment-to-an-element-of-a-constant  rule: CONST-2
const byte KA[3] = {1, 2, 3}
proc main()
    KA[1] = 5
end
;; error 3:5: Cannot assign to element of const array 'KA'

;; case assignment-to-a-nested-field-of-a-constant  rule: CONST-2
struct Inner
    byte a
end
struct Outer
    Inner in
end
const Outer KO = {{1}}
proc never()
    KO.in.a = 2
end
proc main()
end
;; error 9:5: Cannot assign to field of const struct 'KO'

;; case memory-behind-a-constant-pointer  rule: CONST-3
;; writes $9000-$9003
const byte ^SCREEN = $9000
byte r
proc main()
    SCREEN^ = 1
    SCREEN[3] = 4
    r = (SCREEN + 3)^ + SCREEN^
end
;; expect r = 5

;; case write-through-the-address-of-a-constant-array  rule: CONST-5
const byte KA[3] = {1, 2, 3}
proc main()
    (@KA + 1)^ = 0
end
;; error 3:5: Cannot write through pointer to const 'KA'

;; case write-to-a-constant-array-through-a-pointer  rule: CONST-6
; Nothing checks where a pointer variable points.  The constant array is in the program, not among the variables.
;; writes $2000-$BFFF
const byte KA[3] = {1, 2, 3}
byte r
proc main()
    byte ^p = @KA
    p[1] = 9
    r = KA[1]
end
;; expect r = 9

;; case forms-of-constant-expressions  rule: CONST-7, CONST-9
; Declared later, too: constants, enums and structs.
const word K = 'A' + KB * 2 + Mode.TWO + sizeof(Pair) + low($1234) + high($1234) + loww($12345678) / $100 + highw($12345678) % 7 + (KB > 3) + (KB == 7 && 1)
const byte KB = 6
enum Mode
    ONE = 1
    TWO
end
struct Pair
    word a
    word b
end
word r
proc main()
    r = K
end
;; expect r = 245

;; case constants-that-depend-on-each-other  rule: CONST-10
const byte A = B + 1
const byte B = A + 1
proc main()
end
;; error 1:12: 'A' depends on itself: A -> B -> A

;; case division-by-zero-in-a-constant  rule: CONST-14
const byte K = 10 / (5 - 5)
proc main()
end
;; error 1:19: Division by zero in constant expression

;; case static-keeps-its-value  rule: STATIC-1, STATIC-6
func byte count()
    static volatile byte calls = 0
    calls += 1
    return calls
end
byte r
proc main()
    count() count()
    r = count()
end
;; expect r = 3

;; case static-is-initialized-behind-the-globals  rule: STATIC-2
; Once, at the start, behind the global variables: s is 11 although g changes before the first call.
byte g = 10
byte r1, r2
func byte read()
    static byte s = g + 1
    s += 1
    return s
end
proc main()
    g = 50
    r1 = read()
    r2 = read()
end
;; expect r1 = 12, r2 = 13

;; case static-of-a-routine-that-is-not-in-the-program  rule: STATIC-2
; Nothing calls nobody() or uses its address: next(1) does not happen.  The others are called, have #KEEP, or their address is used.
;; expect sum = 1110
word sum = 0
byte last
func byte next(word n)
    sum += n
    return 1
end
proc nobody()
    static byte t = next(1)
    last = t
end
proc called()
    static byte t = next(10)
    last = t
end
proc kept() #keep
    static byte t = next(100)
    last = t
end
proc handler()
    static byte t = next(1000)
    last = t
end
proc main()
    word address = @handler #keep
    called()
end

;; case static-reads-a-parameter  rule: STATIC-7
; The initializer runs once, before main: the parameter has no value there (as in C).
byte r
proc f(byte q)
    static byte s = q
    r = s
end
proc main()
    f(1)
end
;; error 4:21: Use of uninitialized variable 'Q'

;; case static-reads-a-local-variable  rule: STATIC-7
byte r
proc main()
    byte q = 1
    static byte s = q + 1
    r = s
end
;; error 4:21: Use of uninitialized variable 'Q'

;; case static-reads-itself  rule: STATIC-7, DECL-13
byte s = 5
proc main()
    static byte s = s
    s = 1
end
;; error 3:21: Undefined variable 'S'

;; case what-a-static-can-read  rule: STATIC-7
; Constants, static variables in front of it, variables at a fixed address and addresses, also those of locals.
byte g = 3
byte r1, r2, r3, r4
proc main()
    const byte K = 4
    byte q = 9
    byte list[2] = {1, 2}
    byte at_600 @$0600
    static byte s1 = K + g
    static byte s2 = s1 * 2
    static byte ^p = @q
    static byte ^first = list
    static byte s3 = at_600 & 0
    r1 = s1
    r2 = s2 + s3
    r3 = p^
    r4 = first[1]
end
;; expect r1 = 7, r2 = 14, r3 = 9, r4 = 2

;; case static-global  rule: STATIC-3
static byte s = 1
proc main()
end
;; error 1:13: STATIC modifier can only be used on local variables

;; case static-const  rule: STATIC-5
proc main()
    static const byte s = 1
end
;; error 2:23: STATIC and CONST modifiers cannot be combined

;; case every-part-of-a-declaration  rule: DECL-1, DECL-2, DECL-6
; Several names in one declaration, each with its own ^, sizes and initializer; a fixed address is never removed.
;; writes $9000-$9001
;; code * >=1 \$9000
volatile word fixed @ $9000 = 5 #keep
byte a = 1, ^p = @a, arr[3] = {4, 5, 6}, b
byte r
proc main()
    b = p^ + arr[2]
    r = low(fixed)
end
;; expect b = 7, r = 5

;; case local-of-another-routine  rule: DECL-3
byte g = 1
proc other()
    byte mine = 2
end
proc main()
    g = mine
end
;; error 6:9: Undefined variable 'MINE'

;; case address-above-16-bits  rule: DECL-5
byte a @ $10000
proc main()
end
;; error 1:10: Address $10000 does not fit in 16 bits

;; case variable-that-ends-behind-the-memory  rule: DECL-5
word w @ $FFFF
proc main()
end
;; error 1:10: 'W' has 2 bytes at $FFFF and ends behind $FFFF

;; case declaration-behind-a-statement  rule: DECL-7
proc main()
    byte a = 1
    a = 2
    byte b
end
;; error 4:5: Local variable declarations must be placed before the first statement in a procedure

;; case struct-declaration-behind-a-statement  rule: DECL-7
struct Point
    byte x
end
proc main()
    byte a = 1
    a = 2
    Point p
end
;; error 7:5: Local variable declarations must be placed before the first statement in a procedure

;; case initializers-of-globals-in-their-order  rule: DECL-8, DECL-3
; They are evaluated in the order of the declarations and can call functions.
byte a = 1
byte b = a + 1
byte c = twice()
func byte twice()
    return b * 2
end
proc main()
end
;; expect a = 1, b = 2, c = 4

;; case local-keeps-its-value-during-calls  rule: DECL-10
byte r
proc other()
    byte x = 9
    byte y = x + 1
    r = y
end
proc main()
    byte k = 5
    other()
    r += k
end
;; expect r = 15

;; case local-keeps-its-value-during-a-call-from-an-asm-block  rule: DECL-10, BLOCK-1
; A routine called by JSR in an asm block shares no memory with the locals of the caller either
byte r
proc other()
    byte x = 9
    byte y = x + 1
    r = y
end
proc main()
    byte k = 5
    asm
        JSR _OTHER
    end
    r += k
end
;; expect r = 15

;; case value-on-every-path  rule: DECL-11
byte r
proc check(byte flag)
    byte x
    if flag
        x = 10
    else
        x = 20
    end
    r = x
end
proc main()
    check(0)
end
;; expect r = 20

;; case value-on-one-path-only  rule: DECL-11
byte r
proc check(byte flag)
    byte x
    if flag
        x = 10
    end
    r = x
end
proc main()
    check(1)
end
;; error 7:9: Use of uninitialized variable 'X'

;; case value-only-inside-of-a-while-loop  rule: DECL-11
byte r
proc main()
    byte x
    byte i = 0
    while i < 3
        x = i
        i += 1
    end
    r = x
end
;; error 9:9: Use of uninitialized variable 'X'

;; case value-inside-of-a-repeat-loop  rule: DECL-11
byte r
proc main()
    byte x
    repeat
        x = 4
    until x >= 4
    r = x
end
;; expect r = 4

;; case value-in-every-case-of-a-switch  rule: DECL-11
byte r
proc check(byte n)
    byte x
    switch n
        case 0
            x = 10
            break
        default
            x = 30
    end
    r = x
end
proc main()
    check(1)
end
;; expect r = 30

;; case initial-value-of-an-array-that-gets-another-one-first  rule: DECL-9, ARR-22
; Nobody reads the initial values of a, but they must not get into the place of b, which is read later
;; expect n = {2, 5}
byte n[2], g = 1, second[3] = {4, 5, 6}
proc main()
    byte b[3] = {1, 2, 3}
    byte a[3] = {7, 8, 9}
    n[0] = b[g]
    a = second
    n[1] = a[g]
end

;; case copy-of-an-array-that-nobody-reads-behind-it  rule: ARR-22
; The second copy into a must not get into the place of b
;; expect n = {4, 2}
byte n[2], first[3] = {1, 2, 3}, second[3] = {4, 5, 6}, g = 0
proc main()
    byte a[3], b[3]
    a = second
    n[0] = a[g]
    b = first
    a = second
    n[1] = b[g + 1]
end

;; case value-missing-without-default  rule: DECL-11
byte r
proc check(byte n)
    byte x
    switch n
        case 0
            x = 10
    end
    r = x
end
proc main()
    check(0)
end
;; error 8:9: Use of uninitialized variable 'X'

;; case branch-that-returns  rule: DECL-11
; A branch that ends with return does not count.
byte r
proc check(byte flag)
    byte x
    if flag
        return
    else
        x = 6
    end
    r = x
end
proc main()
    check(0)
end
;; expect r = 6

;; case what-counts-as-initialized  rule: DECL-12, DECL-14
; Parameters, constants, a fixed address, the variable of a for loop and local arrays and structs; @v needs no value (but a write
; through the pointer gives v none: it is not read).
;; writes $9000
struct Point
    byte x
end
byte r
proc check(byte p)
    const byte K = 2
    byte hw @ $9000
    byte i
    byte arr[2]
    Point s
    byte v
    byte ^q = @v
    q^ = 1
    arr[0] = 3
    s.x = 4
    for i = 0 to 2
    end
    r = p + K + hw + i + arr[0] + s.x
end
proc main()
    poke($9000, 7)
    check(10)
end
;; expect r = 28

;; case initializer-that-reads-a-later-local  rule: DECL-13
proc main()
    byte a = 1
    byte b = a + c
    byte c = 2
end
;; error 3:18: Undefined variable 'C'

;; case local-named-in-an-asm-block  rule: DECL-15
byte r
proc main()
    byte x
    asm
        lda #4
        sta _MAIN$X
    end
    r = x
end
;; expect r = 4

;; case value-of-a-return-and-of-a-literal  rule: DECL-16
func byte f()
    byte x
    return x
end
proc main()
    f()
end
;; error 3:12: Use of uninitialized variable 'X'

;; case value-in-a-struct-literal  rule: DECL-16
struct Point
    byte x
    byte y
end
Point g
proc main()
    byte x
    g = {x, 1}
end
;; error 8:10: Use of uninitialized variable 'X'

;; case zero-page-for-zp-variables  rule: DECL-17
; Two bytes are free: the #ZP variables need four.
;; flags -ZPSTART 254
word a, b #ZP
proc main()
    a = 1
    b = 2
end
;; error 1:1: Zero page full: '#ZP' variable 'B' (2 bytes) cannot fit — only 0 bytes free in ZP range $FE-$FF

;; case zp-and-bss  rule: DECL-19
byte a #ZP #BSS
proc main()
end
;; error 1:6: #ZP and #BSS modifiers cannot be combined

;; case zp-and-const  rule: DECL-19
const byte a = 1 #ZP
proc main()
end
;; error 1:12: #ZP/#BSS modifiers cannot be used on const variables (consts have no storage)

;; case zp-and-address  rule: DECL-19
byte a @ $90 #ZP
proc main()
end
;; error 1:6: #ZP/#BSS modifiers cannot be used on fixed-address variables (@ address)

;; case bss-for-a-pointer  rule: DECL-20
byte ^p #BSS
proc main()
end
;; error 1:7: #BSS modifier cannot be used on pointer scalars (pointer dereference requires zero-page indirect addressing)

;; case bss-for-an-array-of-pointers  rule: DECL-20
byte a = 5
byte ^ps[2] #BSS
byte r
proc main()
    ps[1] = @a
    r = ps[1]^
end
;; expect r = 5

;; case zp-variable-in-the-last-byte  rule: DECL-17
; One byte is free, the #ZP variable gets it.
;; flags -ZPSTART 255
byte z = 5 #ZP
proc main()
    z += 1
end
;; expect z = 6

;; case sizeof-of-an-expression-in-a-constant  rule: FN-6
const word K = sizeof(1 + 2)
proc main()
end
;; error 1:16: SIZEOF expects a struct name

;; case sizeof-of-an-unknown-name-in-a-constant  rule: FN-6
const word K = sizeof(nothing)
proc main()
end
;; error 1:16: 'NOTHING' is not a defined struct

;; case negative-address  rule: DECL-5
byte a @ -1
proc main()
end
;; error 1:10: Fixed variable address cannot be negative: -1

;; case constant-array-as-a-value  rule: CONST-8
const byte arr[2] = {1, 2}
const byte K = arr
proc main()
end
;; error 2:16: 'ARR' const has no value

;; case volatile-const  rule: VOL-5
volatile const byte K = 1
proc main()
end
;; error 1:21: VOLATILE and CONST modifiers cannot be combined

;; case rd-without-port  rule: PORT-6
byte b #RD
proc main()
end
;; error 1:6: #RD and #WR modifiers are only valid on PORT declarations

;; case port-const  rule: PORT-2
port const byte p @ $9000
proc main()
end
;; error 1:17: PORT and CONST modifiers cannot be combined

;; case port-static  rule: PORT-2
proc main()
    port static byte p = 1 @ $9000
end
;; error 2:22: PORT modifier can only be used on global variables

;; case port-without-address  rule: PORT-1
port byte p
proc main()
end
;; error 1:11: PORT modifier requires address specification with @

;; case port-array  rule: PORT-3
port byte p[2] @ $9000
proc main()
end
;; error 1:11: PORT modifier cannot be used on arrays

;; case port-pointer  rule: PORT-3
port byte ^p @ $9000
proc main()
end
;; error 1:12: PORT modifier cannot be used on pointers

;; case constant-with-an-address  rule: CONST-1, DECL-4
const byte K = 1 @ $9000
proc main()
end
;; error 1:12: CONST cannot have address

;; case wr-without-port  rule: PORT-6
byte b #WR
proc main()
end
;; error 1:6: #RD and #WR modifiers are only valid on PORT declarations

;; case constant-with-an-unknown-name  rule: CONST-8
const byte K = Q
proc main()
end
;; error 1:16: Undefined variable 'Q'

;; case size-of-variables-in-constants  rule: CONST-7
; SIZEOF() of a struct variable, global and local, is a constant.
struct P
    byte x
    word y
end
P g
byte of_global, of_local
const byte GLOBAL_SIZE = sizeof(g)
proc main()
    P q
    const byte LOCAL_SIZE = sizeof(q)
    of_global = GLOBAL_SIZE
    of_local = LOCAL_SIZE
end
;; expect of_global = 3, of_local = 3

;; case size-of-a-byte-variable-in-a-constant  rule: CONST-7
byte b
const byte N = sizeof(b)
proc main()
end
;; error 2:16: SIZEOF expects a struct type

;; case size-of-a-pointer-in-a-constant  rule: CONST-7
struct P
    byte x
end
P ^ptr
const byte N = sizeof(ptr)
proc main()
end
;; error 5:16: SIZEOF expects a struct type

;; case port-with-an-initializer  rule: PORT-4
port byte p @ $9000 = 1
proc main()
end
;; error 1:11: PORT variable cannot have initializer

;; case low-without-an-argument-in-a-constant  rule: CONST-7
const byte K = low()
proc main()
end
;; error 1:16: LOW() expects exactly one argument

;; case low-with-two-arguments-in-a-constant  rule: CONST-7
const byte K = low(1, 2)
proc main()
end
;; error 1:16: LOW() expects exactly one argument

;; case bss-on-a-constant  rule: DECL-19
const byte K = 1 #BSS
proc main()
end
;; error 1:12: #ZP/#BSS modifiers cannot be used on const variables (consts have no storage)

;; case read-of-a-write-only-port  rule: PORT-5
port byte p @ $9000 #WR
byte r
proc main()
    r = p
end
;; error 4:9: Read from write-only port

;; case uninitialized-local-in-a-while-condition  rule: DECL-11
proc main()
    byte v
    while v
        v = 0
    end
end
;; error 3:11: Use of uninitialized variable 'V'

;; case uninitialized-local-in-an-if-condition  rule: DECL-11
byte r
proc main()
    byte v
    if v + 1
        r = 1
    end
end
;; error 4:8: Use of uninitialized variable 'V'

;; case uninitialized-local-in-a-repeat-condition  rule: DECL-11
proc main()
    byte v, n
    n = 0
    repeat
        n += 1
    until v == n
end
;; error 6:11: Use of uninitialized variable 'V'

;; case uninitialized-local-as-the-start-of-for  rule: DECL-11
proc main()
    byte i, v
    for i = v to 10
    end
end
;; error 3:13: Use of uninitialized variable 'V'

;; case uninitialized-local-as-the-bound-of-for  rule: DECL-11
proc main()
    byte i, v
    for i = 0 to v
    end
end
;; error 3:18: Use of uninitialized variable 'V'

;; case uninitialized-local-as-the-step-of-for  rule: DECL-11
proc main()
    byte i, v
    for i = 0 to 10 step v
    end
end
;; error 3:26: Use of uninitialized variable 'V'

;; case uninitialized-local-as-a-switch-selector  rule: DECL-11
byte r
proc main()
    byte v
    switch v
        case 1
            r = 1
    end
end
;; error 4:12: Use of uninitialized variable 'V'

;; case uninitialized-local-in-the-index-of-a-target  rule: DECL-11
byte a[4]
proc main()
    byte v
    a[v] = 1
end
;; error 4:7: Use of uninitialized variable 'V'

;; case uninitialized-local-under-a-unary-operator  rule: DECL-11
byte r
proc main()
    byte v
    r = -v
end
;; error 4:10: Use of uninitialized variable 'V'

;; case uninitialized-pointer-in-front-of-a-field  rule: DECL-11
; A struct counts as initialized (DECL-12), a pointer to one does not.
struct Pt
    byte x
end
byte r
proc main()
    Pt ^p
    r = p^.x
end
;; error 8:9: Use of uninitialized variable 'P'

;; case uninitialized-pointer-with-an-index  rule: DECL-11
byte r
proc main()
    byte ^p
    r = p[1]
end
;; error 4:9: Use of uninitialized variable 'P'

;; case uninitialized-pointer-behind-a-dereference  rule: DECL-11
byte r
proc main()
    byte ^p
    r = p^
end
;; error 4:9: Use of uninitialized variable 'P'

;; case uninitialized-local-as-an-argument-in-an-expression  rule: DECL-11
byte r
func byte twice(byte x)
    return x * 2
end
proc main()
    byte v
    r = twice(v) + 1
end
;; error 7:15: Use of uninitialized variable 'V'

;; case uninitialized-local-in-the-initializer-of-another  rule: DECL-13
byte r
proc main()
    byte a
    byte b = a + 1
    r = b
end
;; error 4:14: Use of uninitialized variable 'A'

;; case local-in-its-own-initializer  rule: DECL-13
; As in C the local is known in its own initializer, without a value yet (the message is the one of the older test fail/034).
byte r
proc main()
    byte b = b + 1
    r = b
end
;; error 4:14: Undefined variable 'B'

;; case local-hides-a-global-in-its-own-initializer  rule: DECL-13, LEX-4
; As in C the initializer means the local, not the global of the same name.
byte c = 5
byte r
proc main()
    byte c = c + 1
    r = c
end
;; error 5:14: Undefined variable 'C'

;; case struct-copied-into-itself  rule: DECL-13, DECL-12
; A local struct counts as initialized: it can be its own initializer, as in C (it reads its own bytes, so it is only compiled).
struct Pt
    byte x
    byte y
end
proc main()
    Pt s = s
end
;; compile
;; warning 7:8: The value of 'S' is never used (declare it with #KEEP when it has to be computed all the same)

;; case address-of-a-local-in-its-own-initializer  rule: DECL-13, ADDR-1
; `@w` reads nothing: w holds its own address.
byte r
proc main()
    word w = @w
    r = w == @w
end
;; expect r = 1

;; case local-declared-below-an-initializer  rule: DECL-13, DECL-3
; A name below is not known yet, as in C.
byte r
proc main()
    byte b = c
    byte c = 5
    r = b
end
;; error 4:14: Undefined variable 'C'

;; case uninitialized-local-in-a-list-of-a-local-array  rule: DECL-13
byte r
proc main()
    byte a
    byte row[2] = {1, a}
    r = row[0]
end
;; error 4:23: Use of uninitialized variable 'A'

;; case continue-skips-an-assignment-in-repeat  rule: DECL-11, WHILE-4
; At UNTIL v has no value on the path through CONTINUE, and the loop can end there.
byte r
byte n = 0
proc main()
    byte v
    repeat
        n += 1
        if n == 1
            continue
        end
        v = n
    until n > 1
    r = v
end
;; error 13:9: Use of uninitialized variable 'V'

;; case break-skips-an-assignment-in-repeat  rule: DECL-11, WHILE-3
byte r
byte n = 0
proc main()
    byte v
    repeat
        n += 1
        if n == 1
            break
        end
        v = n
    until n > 1
    r = v
end
;; error 12:9: Use of uninitialized variable 'V'

;; case break-skips-an-assignment-in-switch  rule: DECL-11, SWITCH-4
byte r
byte x = 1
proc main()
    byte v
    switch x
        case 1
            break
        default
            v = 2
    end
    r = v
end
;; error 11:9: Use of uninitialized variable 'V'

;; case uninitialized-local-inside-a-while-body  rule: DECL-11, WHILE-1
byte r
byte n = 2
proc main()
    byte v
    while n
        r = v
        n -= 1
    end
end
;; error 6:13: Use of uninitialized variable 'V'

;; case uninitialized-local-inside-a-for-body  rule: DECL-11, FOR-1
byte r
byte i
proc main()
    byte v
    for i = 0 to 3
        r = v
    end
end
;; error 6:13: Use of uninitialized variable 'V'

;; case local-array-passed-before-it-is-written  rule: DECL-12
; A local array counts as initialized: its address is passed.
byte r
proc fill(byte a[])
    a[2] = 9
end
proc main()
    byte buf[4]
    fill(buf)
    r = buf[2]
end
;; expect r = 9

;; case uninitialized-local-in-a-nested-struct-literal  rule: DECL-11, STRUCT-6
struct Pt
    byte x
    byte y
end
struct Box
    byte k
    Pt p
end
Box b
proc main()
    byte v
    b = {1, {2, v}}
end
;; error 12:17: Use of uninitialized variable 'V'

;; case local-struct-counts-as-initialized  rule: DECL-12
; A local struct needs no assignment before it is read (its bytes are whatever is in memory).
struct Pt
    byte x
    byte y
end
Pt g
proc main()
    Pt s
    g = s
end
;; compile

;; case uninitialized-local-on-the-right-of-an-operator  rule: DECL-11
byte r
proc main()
    byte v
    r = 1 + v
end
;; error 4:13: Use of uninitialized variable 'V'

;; case element-of-a-constant-array-of-pointers  rule: CONST-2
byte a, b
const byte ^CP[2] = {@a, @b}
proc main()
    CP[1] = @a
end
;; error 4:5: Cannot assign to element of const array 'CP'

;; case element-of-a-row-of-a-constant-array  rule: CONST-2, ARR-11
const byte CM[3][4] = {{1, 2, 3, 4}, {5, 6, 7, 8}, {9, 10, 11, 12}}
proc main()
    CM[1][2] = 5
end
;; error 3:5: Cannot assign to element of const array 'CM'

;; case write-through-the-name-of-a-constant-array  rule: CONST-5, ARR-23
; the name of an array is its address, as @KA
const byte KA[3] = {1, 2, 3}
proc main()
    (KA + 1)^ = 0
end
;; error 4:5: Cannot write through pointer to const 'KA'

;; case write-behind-the-name-of-a-constant-array  rule: CONST-5, ARR-23
const byte KA[3] = {1, 2, 3}
proc main()
    KA^ = 1
end
;; error 3:5: Cannot write through pointer to const 'KA'

;; case write-through-a-moved-address-of-a-constant  rule: CONST-2, PTR-7
const byte CA[4] = {1, 2, 3, 4}
proc main()
    (@CA + 1)^ = 5
end
;; error 3:5: Cannot write through pointer to const 'CA'

;; case write-behind-a-constant-pointer-in-a-constant-array  rule: CONST-3, CONST-6
; Only the pointer is constant: the data behind it is written.
byte a = 1
byte b = 2
const byte ^CP[2] = {@a, @b}
proc main()
    CP[1]^ = 7
end
;; expect b = 7

;; case element-behind-a-pointer-field-of-a-constant  rule: CONST-3, PTR-15
; The constant struct holds a pointer: its data is not constant.
struct Holder
    byte ^p
end
byte buf[3] = {1, 2, 3}
const Holder CH = {@buf}
proc main()
    CH.p[1] = 9
end
;; expect buf = {1, 9, 3}

;; case write-through-the-address-of-a-constant-struct  rule: CONST-2, PTR-7
struct Pt
    byte x
end
const Pt KS = {1}
proc main()
    (@KS)^.x = 2
end
;; error 6:5: Cannot write through pointer to const 'KS'

;; case zero-page-struct-long-and-bss  rule: DECL-17, DECL-18
; a struct and a long that #ZP puts into the zero page, a byte that #BSS keeps out (from the older test 248)
struct SPoint
    byte x
    byte y
end
long zl = 70000 #ZP
SPoint zs #ZP
byte bb = 5 #BSS
byte r1, r2, r3
word r4
proc check(byte cond)
    r3 = cond
end
proc main()
    zs.x = 10
    zs.y = 20
    r1 = zs.y == 20
    check(zs.y == 20)
    r2 = bb + 1
    r4 = loww(zl)
end
;; expect zs = {10, 20}, r1 = 1, r2 = 6, r3 = 1, r4 = 4464

;; case constant-that-uses-itself  rule: CONST-10
; from the older test 262-const-uses-itself
; The shortest circle.
word w
const word SIZE = SIZE + 1
proc main()
end
;; error 4:12: 'SIZE' depends on itself: SIZE -> SIZE

;; case local-variables-at-fixed-addresses  rule: DECL-4, VOL-6
; local variables with a fixed address and an initial value: a number, members of enums of every base type, a word
; (from the older tests 080, 085, 100, 101, 102, 103); one that nobody uses is kept and gets its value
enum Color
    BLUE
end
enum byte E
    A
    B
end
enum word Big
    C = 65535
end
byte r1, r4
word r2, r3
proc main()
    byte len @ $9C47 = 6
    byte x @ $9C40 = E.B
    byte blue @ $9C41 = Color.BLUE
    word z @ $9C44 = Big.C
    word dl @ $9C42 = $1000
    byte color_bk @ $9C48
    byte kept @ $9C49 = 3
    color_bk = len + x + blue
    r1 = color_bk
    r2 = z
    r3 = dl
    r4 = peek($9C49)
end
;; expect r1 = 7, r2 = 65535, r3 = $1000, r4 = 3
;; writes $9C40-$9C49

;; case things-used-before-their-declaration  rule: CONST-1, ENUM-4
; a field size from constants declared later, a function that uses a variable declared later (from the older test 315)
struct ST
    byte b[LAST]
end
const byte LAST = FIRST + 2
const byte FIRST = 1
func word inc(word x)
    return x + delta
end
byte delta = 3
ST s
word w
byte size, k
func byte kind(byte ^q)
    return 4
end
proc main()
    s.b[2] = 5
    w = inc(10)
    size = sizeof(ST)
    k = kind(@s.b[2])
end
;; expect w = 13, size = 3, k = 4

;; case local-keeps-its-value-during-calls-in-conditions  rule: DECL-10
; keep is read behind a call in a condition; the called function has byte variables of its own.  Every condition is in a
; routine of its own with a function of its own: a call elsewhere would keep their variables apart as well
byte r1, r2, r3, r4
func byte g1(byte v)
    byte w = v + 1
    byte x = w + 1
    return x
end
func byte g2(byte v)
    byte w = v + 1
    byte x = w + 1
    return x
end
func byte g3(byte v)
    byte w = v + 1
    byte x = w + 1
    return x
end
func byte g4(byte v)
    byte w = v + 1
    byte x = w + 1
    return x
end
proc in_if()
    byte keep = 5
    if g1(1) == 3
        r1 = keep
    end
end
proc in_while()
    byte keep = 5
    byte n = 0
    while g2(n) < 4
        n += 1
    end
    r2 = keep + n
end
proc in_repeat()
    byte keep = 5
    byte n = 3
    repeat
        n -= 1
    until g3(n) == 2
    r3 = keep + n
end
proc in_switch()
    byte keep = 5
    switch g4(7)
    case 9
        r4 = keep
    end
end
proc main()
    in_if()
    in_while()
    in_repeat()
    in_switch()
end
;; expect r1 = 5, r2 = 7, r3 = 5, r4 = 5

;; case local-used-only-in-an-asm-block  rule: BLOCK-6, DECL-10
; x is named only in the block: it stays in the program
byte r
proc main()
    byte x
    asm
        LDA #5
        STA _MAIN$X
        LDA _MAIN$X
        STA _R
    end
end
;; expect r = 5

;; case unused-local-initialized-from-a-volatile-variable  rule: DECL-9, VOL-1
; The read of v is performed, also when nothing uses m
volatile byte v = 4
proc main()
    byte m = v
end
;; expect v = 4
;; code main =1 ^\s*LDA _V$

;; case circle-of-constants-behind-the-first-one  rule: CONST-10
; a waits for b, which is in a circle with c: the circle is reported, not a
const byte a = b
const byte b = c
const byte c = b
proc main()
end
;; error 3:12: 'B' depends on itself: B -> C -> B

;; case undefined-size-beside-a-constant-of-its-size  rule: CONST-8, CONST-10
; k waits for buf, buf for the unknown n; the initializer of buf is no reason to wait: the error is n, not a circle
byte buf[n] = {k}
const byte k = sizeof(buf)
proc main()
end
;; error 2:10: Undefined variable 'N'

;; case local-read-only-in-the-else-branch  rule: DECL-10
; a is needed in the else branch: b, which is written behind a, must not take its place
byte r, s, flag = 0
proc work()
    byte a
    byte b
    a = 3
    b = 7
    if flag == 1
        r = 1
    else
        r = a
    end
    s = b
end
proc main()
    work()
end
;; expect r = 3, s = 7

;; case local-live-across-a-switch-without-default  rule: DECL-10, SWITCH-7
; No case is chosen: a is needed behind the switch, also when every case returns
byte r = 0, s, sel = 9
proc work()
    byte a
    byte b
    a = 5
    b = 6
    switch sel
    case 1
        r = b
        return
    end
    s = a
end
proc main()
    work()
end
;; expect r = 0, s = 5

;; case local-read-only-in-a-case  rule: DECL-10
; a is needed in the chosen case, also when the switch has a default
byte r, s, sel = 1
proc work()
    byte a
    byte b
    a = 5
    b = 6
    switch sel
    case 1
        r = a
        break
    default
        r = 0
    end
    s = b
end
proc main()
    work()
end
;; expect r = 5, s = 6

;; case routine-called-through-its-address-keeps-its-variables-apart  rule: DECL-10
; f is called only through a pointer from an asm block: nothing says which routines call it, so its variables have places of
; their own
byte r, s
word target
proc f()
    byte t
    t = 9
    r = t
end
proc main()
    byte keep = 5
    target = @f
    asm
        JSR jump_it
        JMP back
jump_it:
        JMP (_TARGET)
back:
    end
    s = keep
end
;; expect r = 9, s = 5

;; case variable-written-in-front-of-continue  rule: DECL-10
; t is written in the pass that continues; i and k are needed in the next pass and must keep their places
byte r, s = 0
proc work()
    byte i = 0
    byte k = 10
    byte t
    while i < k
        i += 1
        if i == 2
            t = 7
            r = t
            continue
        end
        s += 1
    end
end
proc main()
    work()
end
;; expect r = 7, s = 9

;; case undefined-size-of-a-constant-array-beside-a-constant-of-its-size  rule: CONST-8, CONST-10
const byte tab[n] = {k}
const byte k = sizeof(tab)
proc main()
end
;; error 1:16: Undefined variable 'N'

;; case constant-struct-that-waits-for-its-type  rule: CONST-9, CONST-10
; K needs the size of p, but p does not need the value K for its size: this is no circle, the error is the unknown size in Pt
const Pt p = {K}
const byte K = sizeof(p)
struct Pt
    byte a[X]
end
proc main()
end
;; error 5:12: Undefined variable 'X'

;; case variable-that-waits-for-its-address  rule: CONST-9, CONST-10, DECL-4
; K needs the size of v, but v needs K only for its value, which is computed later: the error is the unknown address
Pt v @X = make(K)
const byte K = sizeof(v)
struct Pt
    byte a
    byte b
end
func Pt make(byte n)
    return {n, n}
end
proc main()
end
;; error 2:7: Undefined variable 'X'

;; case local-constant-that-reads-itself  rule: DECL-13, CONST-10
; as in C it is known in its own initializer: K is not the global constant there
const byte K = 4
byte r
proc main()
    const byte K = K + 1
    r = K
end
;; error 5:20: Undefined variable 'K'

;; case array-that-reads-itself-in-its-initializer  rule: DECL-13, DECL-12
; it counts as initialized: element 0 has its value already
byte r
proc main()
    byte a[2] = {7, a[0]}
    r = a[1]
end
;; expect r = 7

;; case fixed-address-that-reads-itself-in-its-initializer  rule: DECL-13, DECL-12
; the memory there has a value: the bytes of the global variable
byte g = 5
byte r
proc main()
    byte x @$9000 = x + 1
    byte y @$9000
    r = y
end
;; compile

;; case bss-for-a-variable-with-an-address  rule: DECL-19
byte x @$9000 #BSS
proc main()
end
;; error 1:6: #ZP/#BSS modifiers cannot be used on fixed-address variables (@ address)

;; case global-initializers-with-runtime-routines  rule: DECL-8, EXPR-1
; A product and a quotient at the start of the program, in front of main().
byte x = 7, y = 9
word w = x * y + 1000
long l = w / x
proc main()
end
;; expect x = 7, y = 9, w = 1063, l = 151

;; case address-in-a-list-of-bytes-in-a-routine-that-nobody-calls  rule: TYPE-9, PROG-1
byte x
proc never()
    byte a[2] = {@x, 1}
end
proc main()
end
;; error 3:18: An address does not fit into a BYTE, use LOW() or HIGH()

;; case number-in-a-struct-literal-in-a-routine-that-nobody-calls  rule: TYPE-6, PROG-1
struct Pt
    byte a
end
Pt p
proc never()
    p = {300}
end
proc main()
end
;; error 6:10: Constant value 300 (0x12C) does not fit in BYTE (0-255)
