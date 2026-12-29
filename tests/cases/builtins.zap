; Built-in functions: low / high / loww / highw, poke, peek, their names.

;; case one-argument-for-low  rule: FN-3
byte r
proc main()
    r = low(1, 2)
end
;; error 3:9: LOW() expects exactly one argument

;; case no-struct-for-high  rule: FN-3
struct P
    byte x
end
P one
byte r
proc main()
    r = high(one)
end
;; error 7:14: HIGH() argument must be a value, not a struct

;; case bytes-2-and-3-of-a-long  rule: FN-5
long l = $12345678
byte third, fourth
proc main()
    third = low(highw(l))
    fourth = high(highw(l))
end
;; expect third = $34, fourth = $12

;; case poke-writes-one-byte  rule: FN-7
; The address is any 16-bit expression.
byte buffer[3] = {0, 0, 0}
word place
byte read_back
proc main()
    place = @buffer
    poke(place + 1, 7)
    read_back = peek(@buffer + 1)
end
;; expect buffer = {0, 7, 0}, read_back = 7

;; case poke-to-constant-data  rule: FN-7, CONST-6
; Also the address of constant data (the runner cannot follow a write to a constant: only compiled).
;; compile
const byte table[2] = {1, 2}
proc main()
    poke(@table, 9)
end

;; case poke-of-a-word-value  rule: FN-8
word w = 300
proc main()
    poke($9000, w)
end
;; error 3:5: POKE() value must be BYTE, use LOW() or HIGH() for WORD values

;; case poke-to-a-long-address  rule: FN-8
long l = $9000
proc main()
    poke(l, 1)
end
;; error 3:5: POKE() address must be BYTE or WORD, use LOWW() or HIGHW() for LONG values

;; case every-poke-and-peek-is-performed  rule: FN-9
; Two writes of the same place and two reads stay in the code of every variant.
;; code MAIN =2 \bSTA \$9000\b
;; code MAIN =2 \bLD[AXY] \$9000\b
;; writes $9000
byte first, second
proc main()
    poke($9000, 1)
    poke($9000, 2)
    first = peek($9000)
    second = peek($9000)
end
;; expect first = 2, second = 2

;; case peek-reads-one-byte  rule: FN-10
word data = $1234
byte ^p = @data
byte low_byte, high_byte
proc main()
    low_byte = peek(@data)
    high_byte = peek(p + 1)
end
;; expect low_byte = $34, high_byte = $12

;; case peek-and-poke-at-the-address-of-a-routine  rule: FN-7, FN-10, ADDR-1
; An empty procedure is one RTS ($60), which gets another value and its own again
proc empty()
end
byte code, changed, sum
proc main()
    byte i = 0
    code = peek(@empty)
    poke(@empty, 5)
    changed = peek(@empty)
    poke(@empty + i, code)
    sum = peek(@empty + i)
    empty()
end
;; expect code = $60, changed = 5, sum = $60

;; case negative-address-of-peek-and-poke  rule: FN-7, FN-10, EXPR-5
; An address is computed in 16 bits: -100 is $FF9C, also from a byte
byte n = 100
byte r, s
proc main()
    poke(-n, 7)
    r = peek($FF9C)
    poke($FF9C, 8)
    s = peek(-n)
end
;; expect r = 7, s = 8
;; writes $FF9C

;; case peek-of-a-long-address  rule: FN-10
long l = $9000
byte r
proc main()
    r = peek(l)
end
;; error 4:9: PEEK() address must be BYTE or WORD, use LOWW() or HIGHW() for LONG values

;; case procedure-named-like-a-built-in  rule: FN-11
proc poke()
end
proc main()
end
;; error 1:1: 'POKE' is a built-in keyword and cannot be used as a procedure or function name

;; case function-named-like-a-built-in  rule: FN-11
func byte low(byte x)
    return x
end
proc main()
end
;; error 1:1: 'LOW' is a built-in keyword and cannot be used as a procedure or function name

;; case poke-of-a-long-value  rule: FN-8
long l = 5
proc main()
    poke($9000, l)
end
;; error 3:5: POKE() value must be BYTE, use LOW()/HIGH()/LOWW()/HIGHW() for LONG values

;; case low-of-a-pointer-to-a-struct  rule: FN-1
struct P
    byte x
end
P one
P ^ptr = @one
byte same
proc main()
    same = low(ptr) == low(@one)
end
;; expect same = 1

;; case peek-and-poke-through-pointers  rule: FN-7, FN-10
; A pointer to a long or to a struct is an address of 16 bits.
struct P
    byte x
end
long l = $12345678
long ^lp = @l
P one = {1}
P ^sp = @one
byte lowest, written
proc main()
    lowest = peek(lp)
    poke(sp, 7)
    written = one.x
end
;; expect lowest = $78, written = 7, one = {7}

;; case low-word-of-a-pointer-to-a-long  rule: FN-4
long ^lp
word r
proc main()
    r = loww(lp)
end
;; error 4:14: LOWW() requires a LONG argument

;; case high-of-bytes  rule: FN-2
; The warning is given for a byte variable and a byte field, not for constants: they may be wider in another configuration.
struct S
    byte f
end
enum E
    A = 5
end
const byte KB = 7
byte b = 1
S st
byte r1, r2, r3, r4
proc main()
    st.f = 2
    r1 = high(b)
    r2 = high(st.f)
    r3 = high(KB)
    r4 = high(E.A)
end
;; warning 14:10: HIGH() of a BYTE expression is always 0
;; warning 15:10: HIGH() of a BYTE expression is always 0
;; expect r1 = 0, r2 = 0, r3 = 0, r4 = 0

;; case comparison-with-the-high-byte-of-a-byte  rule: FN-2, EXPR-11
; The other operand is in memory: 0 is an operand of one byte like any other.
byte b = 5, c = 0
byte d = 200
byte r[24]
proc main()
    r[0] = b < high(d)
    r[1] = b >= high(d)
    r[2] = b > high(d)
    r[3] = b <= high(d)
    r[4] = b == high(d)
    r[5] = b != high(d)
    r[6] = high(d) < b
    r[7] = high(d) >= b
    r[8] = high(d) > b
    r[9] = high(d) <= b
    r[10] = high(d) == b
    r[11] = high(d) != b
    r[12] = c < high(d)
    r[13] = c >= high(d)
    r[14] = c > high(d)
    r[15] = c <= high(d)
    r[16] = c == high(d)
    r[17] = c != high(d)
    r[18] = high(d) < c
    r[19] = high(d) >= c
    r[20] = high(d) > c
    r[21] = high(d) <= c
    r[22] = high(d) == c
    r[23] = high(d) != c
end
;; warning 6:16: HIGH() of a BYTE expression is always 0
;; warning 7:17: HIGH() of a BYTE expression is always 0
;; warning 8:16: HIGH() of a BYTE expression is always 0
;; warning 9:17: HIGH() of a BYTE expression is always 0
;; warning 10:17: HIGH() of a BYTE expression is always 0
;; warning 11:17: HIGH() of a BYTE expression is always 0
;; warning 12:12: HIGH() of a BYTE expression is always 0
;; warning 13:12: HIGH() of a BYTE expression is always 0
;; warning 14:12: HIGH() of a BYTE expression is always 0
;; warning 15:12: HIGH() of a BYTE expression is always 0
;; warning 16:13: HIGH() of a BYTE expression is always 0
;; warning 17:13: HIGH() of a BYTE expression is always 0
;; warning 18:17: HIGH() of a BYTE expression is always 0
;; warning 19:18: HIGH() of a BYTE expression is always 0
;; warning 20:17: HIGH() of a BYTE expression is always 0
;; warning 21:18: HIGH() of a BYTE expression is always 0
;; warning 22:18: HIGH() of a BYTE expression is always 0
;; warning 23:18: HIGH() of a BYTE expression is always 0
;; warning 24:13: HIGH() of a BYTE expression is always 0
;; warning 25:13: HIGH() of a BYTE expression is always 0
;; warning 26:13: HIGH() of a BYTE expression is always 0
;; warning 27:13: HIGH() of a BYTE expression is always 0
;; warning 28:13: HIGH() of a BYTE expression is always 0
;; warning 29:13: HIGH() of a BYTE expression is always 0
;; expect r = {0, 1, 1, 0, 0, 1, 1, 0, 0, 1, 0, 1, 0, 1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 0}

;; case comparison-of-a-computed-byte-with-the-high-byte-of-a-byte  rule: FN-2, EXPR-11
; The other operand is computed into a register before.
byte a[3] = {9, 4, 0}
byte i = 1, one = 1, d = 200
byte r[24]
proc main()
    r[0] = (a[i] | one) < high(d)
    r[1] = (a[i] | one) >= high(d)
    r[2] = (a[i] | one) > high(d)
    r[3] = (a[i] | one) <= high(d)
    r[4] = (a[i] | one) == high(d)
    r[5] = (a[i] | one) != high(d)
    r[6] = high(d) < (a[i] | one)
    r[7] = high(d) >= (a[i] | one)
    r[8] = high(d) > (a[i] | one)
    r[9] = high(d) <= (a[i] | one)
    r[10] = high(d) == (a[i] | one)
    r[11] = high(d) != (a[i] | one)
    r[12] = (a[i + one] & one) < high(d)
    r[13] = (a[i + one] & one) >= high(d)
    r[14] = (a[i + one] & one) > high(d)
    r[15] = (a[i + one] & one) <= high(d)
    r[16] = (a[i + one] & one) == high(d)
    r[17] = (a[i + one] & one) != high(d)
    r[18] = high(d) < (a[i + one] & one)
    r[19] = high(d) >= (a[i + one] & one)
    r[20] = high(d) > (a[i + one] & one)
    r[21] = high(d) <= (a[i + one] & one)
    r[22] = high(d) == (a[i + one] & one)
    r[23] = high(d) != (a[i + one] & one)
end
;; warning 6:27: HIGH() of a BYTE expression is always 0
;; warning 7:28: HIGH() of a BYTE expression is always 0
;; warning 8:27: HIGH() of a BYTE expression is always 0
;; warning 9:28: HIGH() of a BYTE expression is always 0
;; warning 10:28: HIGH() of a BYTE expression is always 0
;; warning 11:28: HIGH() of a BYTE expression is always 0
;; warning 12:12: HIGH() of a BYTE expression is always 0
;; warning 13:12: HIGH() of a BYTE expression is always 0
;; warning 14:12: HIGH() of a BYTE expression is always 0
;; warning 15:12: HIGH() of a BYTE expression is always 0
;; warning 16:13: HIGH() of a BYTE expression is always 0
;; warning 17:13: HIGH() of a BYTE expression is always 0
;; warning 18:34: HIGH() of a BYTE expression is always 0
;; warning 19:35: HIGH() of a BYTE expression is always 0
;; warning 20:34: HIGH() of a BYTE expression is always 0
;; warning 21:35: HIGH() of a BYTE expression is always 0
;; warning 22:35: HIGH() of a BYTE expression is always 0
;; warning 23:35: HIGH() of a BYTE expression is always 0
;; warning 24:13: HIGH() of a BYTE expression is always 0
;; warning 25:13: HIGH() of a BYTE expression is always 0
;; warning 26:13: HIGH() of a BYTE expression is always 0
;; warning 27:13: HIGH() of a BYTE expression is always 0
;; warning 28:13: HIGH() of a BYTE expression is always 0
;; warning 29:13: HIGH() of a BYTE expression is always 0
;; expect r = {0, 1, 1, 0, 0, 1, 1, 0, 0, 1, 0, 1, 0, 1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 0}

;; case condition-with-the-high-byte-of-a-byte  rule: FN-2, EXPR-11
; from the random programs 200447 and 200028 of check_reference.py
byte ba[2] = {1, 0}, b2 = 3, n = 0
long l2 = 1
word w = 3
proc main()
    if (ba[0] < high(b2) && ~l2) n += 1 end
    if (ba[1] < high(b2)) n += 2 end
    if (ba[0] >= high(b2)) n += 4 end
    if (w < high(ba[0])) n += 8 end
    if (w >= high(ba[0])) n += 16 end
end
;; warning 6:17: HIGH() of a BYTE expression is always 0
;; warning 7:17: HIGH() of a BYTE expression is always 0
;; warning 8:18: HIGH() of a BYTE expression is always 0
;; warning 9:13: HIGH() of a BYTE expression is always 0
;; warning 10:14: HIGH() of a BYTE expression is always 0
;; expect n = 20

;; case arithmetic-with-the-high-bytes-of-two-bytes  rule: FN-2, EXPR-3
; Both operands are 0 in every byte: also the first byte of the result is stored.
byte b = 200, c = 9
long l1 = $11223344, l2 = $11223344, l3
word w1 = $5566, w2 = 700, w3 = 700
proc main()
    l1 = high(b) - high(c)
    w1 = high(b) - high(c)
    l2 = high(b) + high(c)
    w2 += high(b)
    w3 -= high(c)
    l3 = high(c) - b
end
;; warning 6:10: HIGH() of a BYTE expression is always 0
;; warning 6:20: HIGH() of a BYTE expression is always 0
;; warning 7:10: HIGH() of a BYTE expression is always 0
;; warning 7:20: HIGH() of a BYTE expression is always 0
;; warning 8:10: HIGH() of a BYTE expression is always 0
;; warning 8:20: HIGH() of a BYTE expression is always 0
;; warning 9:11: HIGH() of a BYTE expression is always 0
;; warning 10:11: HIGH() of a BYTE expression is always 0
;; warning 11:10: HIGH() of a BYTE expression is always 0
;; expect l1 = 0, w1 = 0, l2 = 0, w2 = 700, w3 = 700, l3 = $FFFFFF38

;; case size-of-a-byte-variable  rule: FN-6
byte b
word r
proc main()
    r = sizeof(b)
end
;; error 4:9: SIZEOF expects a struct type

;; case high-of-a-number-and-of-a-field-of-an-element  rule: FN-2
struct S
    byte x
end
S items[2]
byte r1, r2
proc main()
    items[0].x = 1
    r1 = high(5)
    r2 = high(items[0].x)
end
;; warning 9:10: HIGH() of a BYTE expression is always 0
;; expect r1 = 0, r2 = 0

;; case poke-of-a-variable-at-a-constant-address  rule: FN-9, FN-10
; a constant address and a value in a variable (from the older test 205)
byte val = $42
byte r
proc main()
    POKE($D400, val)
    r = PEEK($D400)
end
;; expect r = $42
;; writes $D400

;; case sizeof-of-a-type-word  rule: FN-6
; from the older test sizeof-non-struct-error
proc main()
  byte x = SIZEOF(byte)
end
;; error 3:19: Expected expression, got type 'BYTE'

;; case built-in-function-as-a-statement-with-a-wrong-argument  rule: FN-10, CALL-3
; its result is not used, its argument is checked nevertheless
long l
proc never()
    peek(l)
end
proc main()
end
;; error 4:5: PEEK() address must be BYTE or WORD, use LOWW() or HIGHW() for LONG values

;; case warning-for-an-expression-that-is-checked-often  rule: FN-2, ASSIGN-1
; the target of a compound assignment is a part of the value, too, and the code generator asks for types again: one warning each
byte b = 5
byte r
byte a[3] = {1, 2, 3}
proc main()
    r = high(b)
    a[high(b)] += high(b) + 1
end
;; warning 6:9: HIGH() of a BYTE expression is always 0
;; warning 7:7: HIGH() of a BYTE expression is always 0
;; warning 7:19: HIGH() of a BYTE expression is always 0
;; expect r = 0, a = {2, 2, 3}

;; case every-peek-and-poke-of-an-element-is-performed  rule: FN-9
; Also with -O1 and when the address is that of a variable of the program: nothing is left out or put together.
byte a[4], b, big[300], x
byte i = 2
word w = 299
proc main()
    byte t = 0
    poke(@a + 1, 5)
    poke(@a + 1, 6)
    poke(a + 1, 7)
    b = peek(a + 1)
    b = peek(a + 1)
    poke(big + i, 1)
    poke(big + i, 2)
    b += peek(big + i)
    b += peek(big + i)
    poke(big + w, 3)
    poke(big + w, 4)
    poke(@x, 8)
    poke(@x, 9)
    poke(@t, 1)
    poke(@t, 2)
    t = t + b
    b = t
end
;; code MAIN =3 ^\s*ST[AXYZ]\s+_A\+1
;; code MAIN =2 ^\s*LD[AXY]\s+_A\+1
;; code MAIN =2 ^\s*ST[AXYZ]\s+_BIG,[XY]
;; code MAIN =2 ^\s*(LD[AXY]|ADC)\s+_BIG,[XY]
;; code MAIN =2 ^\s*ST[AXYZ]\s+\(__TMP0\)
;; code MAIN =2 ^\s*ST[AXYZ]\s+_X\b
;; expect x = 9, b = 13

;; case part-of-a-computed-value-as-an-address  rule: FN-7, FN-4
; LOWW() of a LONG sum, LOW() of an address in zero page, HIGHW()
byte buf[4] = {1, 2, 3, 4}
byte in_zeropage = 9 #ZP
long base
word page
byte k = 1
byte r1, r2, r3, r4
proc main()
    base = @buf
    poke(loww(base + k), 7)
    r1 = peek(loww(base + k))
    r2 = peek(loww(base + k + 1))
    page = @in_zeropage + $100
    r3 = peek(low(page + k - 1))
    base = base * 65536 + 5
    poke(highw(base + k), 8)
    r4 = peek(highw(base))
end
;; expect buf = {8, 7, 3, 4}, r1 = 7, r2 = 3, r3 = 9, r4 = 8

;; case peek-and-poke-with-an-offset  rule: FN-9, FN-10, EXPR-5
; A word in zero page is a pointer; with a byte or 0 to 255 added Y holds the distance
byte data[300]
word z     #ZP
word o     #BSS
byte r[10], s[7]
byte t0, t5, t255, t256, tm5, tb, tw
proc main()
    word i, w = 260
    byte b = 200
    for i = 0 to 300
        data[i] = low(i * 7)
    end
    z = @data[10]
    o = @data[10]
    r[0] = peek(z)                      ; 10 * 7
    r[1] = peek(z + 5)                  ; 15 * 7
    r[2] = peek(z + 255)                ; 265 * 7 = 1855
    r[3] = peek(z + 256)                ; 266 * 7 = 1862
    r[4] = peek(z - 5)                  ; 5 * 7
    r[5] = peek(z + b)                  ; 210 * 7 = 1470
    r[6] = peek(b + z)
    r[7] = peek(z + w)                  ; 270 * 7 = 1890
    r[8] = peek(5 + z)
    r[9] = peek(z + 0)
    s[0] = peek(o)
    s[1] = peek(o + 5)
    s[2] = peek(o + 255)
    s[3] = peek(o + 256)
    s[4] = peek(o - 5)
    s[5] = peek(o + b)
    s[6] = peek(o + w)
    poke(z, 1)
    poke(z + 5, 2)
    poke(z + 255, 3)
    poke(z + 256, 4)
    poke(z - 5, 5)
    poke(z + b, 6)
    poke(o + w, 7)
    t0 = data[10]
    t5 = data[15]
    t255 = data[265]
    t256 = data[266]
    tm5 = data[5]
    tb = data[210]
    tw = data[270]
end
;; expect r = {70, 105, 63, 70, 35, 190, 190, 98, 105, 70}
;; expect s = {70, 105, 63, 70, 35, 190, 98}
;; expect t0 = 1, t5 = 2, t255 = 3, t256 = 4, tm5 = 5, tb = 6, tw = 7

;; case peek-at-the-end-of-a-page-and-behind-it  rule: FN-10, EXPR-5
; A constant up to 255 goes into Y, a larger one is added to the address.
byte data[300]
word w = data
byte x, y, z
proc main()
    data[0] = 1
    data[255] = 2
    data[256] = 3
    x = peek(w + 0)
    y = peek(w + 255)
    z = peek(w + 256)
end
;; expect x = 1, y = 2, z = 3

;; case peek-and-poke-at-a-complement  rule: FN-9, EXPR-15
; ~w and -w are no addresses of variables
word w = $F9FF
word v = $F9FF
byte r1, r2
proc main()
    poke(~w, 5)                         ; $0600
    poke(-v, 6)                         ; $0601
    r1 = peek(~w)
    r2 = peek(-v)
end
;; expect r1 = 5, r2 = 6
;; writes $0600-$0601

;; case high-byte-of-the-address-of-an-array-field  rule: ARR-23, ADDR-5
struct Buffer
    byte n
    byte a[4]
    word v[2]
end
Buffer s
byte r1, r2, r3, r4
long l
proc main()
    Buffer ^p = @s
    r1 = high(p^.a) == high(@s.a[0]) && low(p^.a) == low(@s.a[0])
    r2 = high(p^.v) == high(@s.v[0]) && low(p^.v) == low(@s.v[0])
    l = $FFFFFFFF
    l = p^.a
    r3 = highw(l) == 0 && loww(l) == @s.a[0]
    r4 = high(p^.a) != 0
end
;; expect r1 = 1, r2 = 1, r3 = 1, r4 = 1

;; case one-warning-for-one-place  rule: FN-3, DIR-10
; The expression is checked again when its code is generated, the message comes once
byte b = 3
byte r, s
byte a[4] = {1, 2, 3, 4}
proc main()
    a[high(b)] += 1
    s = a[0]
    r = b * (3 + high(b))
end
;; expect r = 9, s = 2
;; warning 6:7: HIGH() of a BYTE expression is always 0
;; warning 8:18: HIGH() of a BYTE expression is always 0

;; case peek-and-poke-with-constants-in-the-address  rule: FN-6, EXPR-5
; A constant that is no offset behind a pointer is the place itself: $0600 + i * 2.
byte mem[600]
word w
byte i = 7, j = 100, r[8]
proc main()
    word k
    for k = 0 to 600
        mem[k] = low(k) ^ high(k)
    end
    w = @mem
    r[0] = peek(w + 300)
    r[1] = peek(w + i - 1)
    w += 10
    r[2] = peek(w - 1)
    r[3] = peek(w + i * 40 + j)
    r[4] = peek(w + 5 + i)
    poke(w + j + 200 + i, 99)
    r[5] = mem[317]
    poke($0600 + i * 2, 55)
    r[6] = peek($0610 - 2)
    poke($0600 + (i - 1) * 4 + 3, 66)
    r[7] = peek($061B)
end
;; expect r = {45, 6, 9, 135, 22, 99, 55, 66}
;; writes $060E-$061B

;; case peek-and-poke-in-loops-with-a-multiple-of-the-counter  rule: FN-6
; The rows of a screen.
byte x, y
word w = $0600, sum = 0
proc main()
    for y = 0 to 10
        poke(w + y * 40 + 5, y)
        poke($0600 + y * 40 + 39, y + 100)
    end
    for y = 0 to 10
        for x = 0 to 40
            sum += peek(w + y * 40 + x) * (x == 5 || x == 39)
        end
    end
end
;; expect sum = 1090
;; writes $0600-$078F

;; case address-of-peek-with-products  rule: FN-10, EXPR-5
; An element of t is its index.
byte t[300], b = 3, c = 5, r[7]
word w, half, i
proc main()
    for i = 0 to 300
        t[i] = i
    end
    w = @t
    half = w >> 1
    b = (low(w) & 1) + 3
    r[0] = peek(half * 2 + b)
    b = 3
    r[1] = peek(w + (b << 2))
    r[2] = peek(w + b * 3)
    r[3] = peek(w + b * c)
    r[4] = peek(w + b * 85)
    r[5] = peek(w + c * 51 + b)         ; 258
    r[6] = peek(w + 10 - b * 3)
end
;; expect r = {3, 12, 9, 15, 255, 2, 1}

;; case peek-does-not-read-another-page  rule: FN-10, EXPR-5
; The address could be a port: w + b - 1 is computed, it is not reached from one page below.
byte t[4] = {1, 2, 3, 4}, b = 3, r
word w = @t
proc main()
    r = peek(w + b - 1)
end
;; expect r = 3
;; code MAIN =0 LDY #\$FF

;; case poke-through-a-pointer-beside-an-element-in-a-loop  rule: FN-7, FN-10, FOR-1
; (p),Y needs Y in every round, so i * 2 does not wait in a hidden variable for wa[i]: the recorded size and speed say it
;; expect ba = {51, 40, 48}
word wa[20]
byte ba[3], i
byte ^p

proc main()
    for i = 0 to 20
        wa[i] = i * 3
    end
    p = @ba
    ba[0] = 9
    ba[1] = 40
    for i = 0 to 18
        poke(@ba + 2, peek(p))
        poke(p, low(wa[i]))
    end
end
