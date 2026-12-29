; Expressions: what is defined about the order of evaluation.

;; case seventeen-values-waiting  rule: PROG-8
word w = 1, u = 1
word v
proc main()
    v = w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u)
end
;; error 4:5: Expression too complex: 17 values wait for the right operand at the same time, the limit is 16. Store a part of it in a variable.

;; case upper-word-of-a-value-shifted-into-the-same-value  rule: FN-4, EXPR-17
; The zeros go into the bytes that are read.
long a[3] = {1, $AABBCCDD, 3}
long b = $11223344, c = $11223344, d = $11223344, e = $11223344
proc main()
    a[1] = highw(a[1]) << (256 & 15)
    b = highw(b) << 8
    c = high(c) << 16
    d = highw(d) >> 4
    e = loww(e) << 16
end
;; expect a = {1, $AABB, 3}, b = $112200, c = $330000, d = $112, e = $33440000

;; case right-side-only-when-needed  rule: EXPR-22
byte calls = 0, yes = 1, no = 0
byte after_and, after_or, both
func byte count(byte result)
    calls += 1
    return result
end
proc main()
    if no && count(1)
        after_and = 99
    end
    after_and = calls
    if yes || count(1)
        after_or = calls
    end
    both = (yes && count(0)) || count(5)
end
;; expect after_and = 0, after_or = 0, both = 1, calls = 2

;; case left-side-first  rule: EXPR-22
; The left side makes the right one possible.
byte index = 200, checked = 0
byte table[4] = {1, 2, 3, 4}
func byte in_range()
    checked += 1
    return index < 4
end
func byte element()
    checked += 100
    return table[index & 3]
end
proc main()
    byte found = 0
    if in_range() && element() == 1
        found = 1
    end
    index = found
    if in_range() && element() == 1
        found = 2
    end
    index = found
end
;; expect checked = 102, index = 2

;; case arguments-before-the-call  rule: EXPR-23
; The inner call has finished before the outer one gets its parameters.
word total = 0
func word add(word a, byte b)
    total += 1
    return a + b
end
proc main()
    word result = add(add(1000, 20), 3) + add(5, 1)
    total += result
end
;; expect total = 1032

;; case exclusive-or-with-not  rule: LEX-14
; Every operand in the same line makes ^ the exclusive or, also one that begins with !.
byte c = 1, d = 6
byte r1, r2, r3
proc main()
    r1 = c ^ !c                 ; 1 ^ 0
    r2 = d ^ !!d                ; 6 ^ 1
    r3 = 6 ^ -1                 ; a number cannot be dereferenced
end
;; expect r1 = 1, r2 = 7, r3 = $F9

;; case statements-that-begin-with-a-parenthesis  rule: LEX-13
; The ( of a call is in the line of the name, the value of return in that of return.
byte a[4] = {1, 2, 3, 4}
byte b, c = 7, d = 0
byte ^p = @a
proc leave()
    d = 1
    return
    d = 2
end
proc main()
    b = c
    (p + 1)^ = 9
    leave()
end
;; expect b = 7, a = {1, 9, 3, 4}, d = 1

;; case parenthesis-in-the-line-below-a-name  rule: LEX-13
; It does not belong to the name: leave without parentheses is no call, and no target of an assignment.
byte ^p
proc leave()
end
proc main()
    leave
    (p)^ = 9
end
;; error 7:5: Expected '=', got '('

;; case compound-assignment-instead-of-a-value  rule: ASSIGN-1
byte b
proc main()
    b = += 1
end
;; error 3:9: Expected expression, got '+='

;; case parenthesis-behind-an-element-in-one-line  rule: LEX-13
; Only a ( right behind a name is a call: behind a[0] or f(1) a new statement begins.
byte a[4] = {1, 2, 3, 4}
byte b, c
byte ^p = @a
func byte f(byte x)
    return x + 1
end
proc main()
    b = a[0] (p + 1)^ = 9 c = f(1) (p + 2)^ = 8
end
;; expect b = 1, c = 2, a = {1, 9, 8, 4}

;; case constant-part-of-an-argument  rule: EXPR-8, CALL-6
; 65536 / 11 is 5957: the constant part is a word, although one of its numbers is a long.
const long KL = 70001
byte b = 1
byte ba[4] = {10, 20, 30, 40}
word w
word at
func word f(word x)
    return x
end
proc main()
    w = f(b + 65536 / 11)
    b = ba[KL & 3]
    at = @ba[(KL & 3) + 1] - @ba[0]
end
;; expect w = 5958, b = 20, at = 2

;; case constant-part-above-32-bits  rule: EXPR-8
long l
byte b
proc main()
    b = l == ($80000000 << 4)
end
;; error 4:25: Constant value 34359738368 (0x800000000) does not fit in LONG (0-4294967295)

;; case constant-part-above-32-bits-in-a-sum  rule: EXPR-8
long l
proc main()
    l = l + (1 << 40)
end
;; error 3:16: Constant value 1099511627776 (0x10000000000) does not fit in LONG (0-4294967295)

;; case negative-constants-with-16-bits  rule: EXPR-6, EXPR-9
; -200 does not fit into 8 bits, so it counts as $FF38; -5 is $FB.
byte b1 = 100, b2 = 200, b3 = 56, b4 = 251
byte r[6]
word w
proc main()
    r[0] = b2 >= -200           ; 200 >= 65336
    r[1] = b3 == -200           ; 56 == 65336
    r[2] = b4 == -5             ; 251 == 251
    r[3] = b4 == 300 - 305      ; the result counts, not its operands
    r[4] = b1 > (0 - 300)       ; 100 > 65236
    r[5] = high(b1 + (0 - 200)) ; 100 - 200 = $FF9C
    w = -200 / b1               ; 65336 / 100
end
;; expect r = {0, 0, 1, 1, 0, $FF}, w = 653

;; case complement-of-constants  rule: CONST-12
; ~5 is -6 as in C, the bits of a negative result have the width of the place.
const byte K = ~5 * 5
byte b = ~5 * 5
word w = ~5 * 5
long l = ~5 * 5
byte sum = ~5 + 10
byte all = ~0 + 1
word big = loww(~$0F | $12345678)
proc main()
end
;; expect b = $E2, w = $FFE2, l = $FFFFFFE2, sum = 4, all = 0, big = $FFF8

;; case shift-there-and-back  rule: CONST-11
byte b = (1 << 100) >> 99
byte c = (5 << 40) >> 41
proc main()
end
;; expect b = 2, c = 2

;; case high-of-a-negative-constant  rule: FN-1, FN-2, EXPR-6
; -5 is a byte ($FB), -200 a word ($FF38).
byte ba[4] = {1, 2, 3, 4}
byte h, l
word w
proc main()
    poke(@ba[high(-5) & 3], 9)
    h = high(-5)
    l = low(-5)
    w = high(-200)
end
;; warning 6:14: HIGH() of a BYTE expression is always 0
;; warning 7:9: HIGH() of a BYTE expression is always 0
;; expect ba = {9, 2, 3, 4}, h = 0, l = 251, w = 255

;; case huge-count-of-a-constant  rule: EXPR-8, CONST-13
; -200 >> n depends on the width, so it is computed at run time: the count with more than 32 bits is an error.
long la
proc main()
    la = -200 >> (5 << 1000)
end
;; error 4:21: Constant value with 1003 bits does not fit in LONG

;; case negative-count-that-depends-on-the-width  rule: EXPR-18, CONST-13, EXPR-17
; -5 | 1 is -5; 200 % 251 or 200 % 65531 is 200: the counts are 200 - 300 (more than 16 bits, all of them fall out) and 200 - 198
word w, x, y
proc main()
    w = 9 x = 9
    w >>= 200 % (-5 | 1) - 300
    y = x >> (200 % (-5 | 1) - 198)
    x = x << (200 % (-5 | 1) - 300)
end
;; expect w = 0, x = 0, y = 2

;; case constant-computed-in-the-width-of-the-whole-expression  rule: CONST-13, EXPR-3
; 255 / -100 is 255 / 156 = 1 in 8 bits, but 255 / 4294967196 = 0 in the 32 bits of 70000; a comparison, an operand of ! && || and
; low() … have their own width: -5 >> 1 is 125 in 8 bits, -5 >> 8 is 0 there, -300 / 1 is $FED4.  In a const, a list and a statement alike.
const byte NARROW = 1 << (255 / -100)
const byte WIDE = (1 << (255 / -100)) + 70000 - 70000
const word EQUAL = (-5 >> 1) == 125
const long LIST[3] = {high(-300 / 1), !(-5 >> 8), (-5 >> 8) || 0}
byte r[3], b, c
word w = (-5 >> 1) == 125, v
long l0, l1, l2
proc main()
    r[0] = NARROW r[1] = WIDE r[2] = EQUAL
    l0 = LIST[0] l1 = LIST[1] l2 = LIST[2]
    b = 1 << (255 / -100)
    c = (1 << (255 / -100)) + 70000 - 70000
    v = (-5 >> 1) == 125
end
;; expect r = {2, 1, 1}, l0 = $FE, l1 = 1, l2 = 0, b = 2, c = 1, w = 1, v = 1

;; case constant-part-that-depends-on-the-width-is-computed-by-the-compiler  rule: CONST-13
; 65531 / 3 = 21843, $FFFFFFFB >> 1 = $7FFFFFFD, 251 / 50 = 5, 7 % 65532 = 7, 5 / 253 | 251 % 100 = 51
word w = 10, v
long l = 10
byte b = 10, c = 1
proc main()
    w = -5 / 3 + w
    l = l + (-5 >> 1)
    b = b * (-5 / 50)
    v = 7 % -4 + c
    c = c + (5 / -3 | -5 % 100)
end
;; expect w = 21853, l = $80000007, b = 50, v = 8, c = 52
;; code MAIN =0 JSR|LSR

;; case overflow-of-a-constant-that-depends-on-the-width  rule: CONST-13, TYPE-6
; -5 >> 1 is 32765 in 16 bits: as at run time the product has only 16 bits.
word w
proc main()
    w = ((-5 >> 1) * 1000) / 1000
end
;; error 4:20: Constant value 32765000 (0x1F3F448) does not fit in WORD (0-65535)

;; case overflow-of-such-a-part-of-an-expression  rule: CONST-13, TYPE-8
; 32765000 modulo 65536 is 62536; (125 + 200) modulo 256 is 69, also as the bound of a loop
word w, one = 1
byte b, n
proc main()
    byte i
    w = one + ((-5 >> 1) * 1000) / 1000
    b = low(one) - ((-5 >> 1) + 200)
    n = 0
    for i = 0 to (-5 >> 1) + 200
        n += 1
    end
end
;; expect w = 63, b = 188, n = 69

;; case negative-number-divided-by-one-as-a-count  rule: CONST-13, EXPR-17
; ~100000 / 1 is 4294867295 and no negative number, so is (~100 % 256) ^ ~2 in 32 bits: all bits fall out
word w = 1
byte r = 2, b = 3
long l = 4
proc main()
    if w > ((-255 >> (~100000 / 1)) * 2)
        r = 1
    end
    l = b << ((~100 % 256) ^ ~2)
end
;; expect r = 1, l = 0

;; case count-far-above-the-width-of-a-negative-constant  rule: EXPR-17, CONST-13
long l = 7
proc main()
    l = l - (-256 >> $80000000)
end
;; expect l = 7

;; case second-operand-that-is-not-needed-in-a-constant  rule: EXPR-22, CONST-13
; -5 >> 8 is 0 in 8 bits
const byte YES = 1 || 5 / (-5 >> 8), NO = 0 && 5 % (-5 >> 8)
byte r1 = YES, r2 = NO
proc main()
end
;; expect r1 = 1, r2 = 0

;; case operands-of-constant-operators-in-their-own-width  rule: EXPR-14, EXPR-9, CONST-13
; -5 >> 8 is 0 in 8 bits and -1 is 255; 0 / 70000 counts as 0 in 8 bits: (0 | -5) / 2 is 251 / 2; ~$FFFFFFF0 is 15 in 32 bits
byte both = 1 && (-5 >> 8), same = 255 == -1, half = (0 / 70000 | -5) / 2
long l = ~$FFFFFFF0 / 3
proc main()
end
;; expect both = 0, same = 1, half = 125, l = 5

;; case truth-of-a-negative-constant-above-32-bits  rule: EXPR-14
byte r1 = !(-5 << 40), r2 = (-5 << 40) && 1
proc main()
end
;; expect r1 = 0, r2 = 1

;; case condition-that-divides-by-zero-in-its-width  rule: CONST-14, CONST-13
byte r
proc main()
    if 5 / (-5 >> 8)
        r = 1
    end
end
;; error 3:10: Division by zero in constant expression

;; case part-that-divides-by-zero-is-no-error  rule: CONST-13
; as every division at run time: it is never executed here
byte r = 1, b = 0
proc main()
    if b
        r = b ^ 5 / (-5 >> 8)
    end
end
;; expect r = 1

;; case division-by-a-constant-above-32-bits  rule: EXPR-8, CONST-13
word w
proc main()
    w = -(200) / ($80000000 << 8 | 1)
end
;; error 3:34: Constant value 549755813889 (0x8000000001) does not fit in LONG (0-4294967295)

;; case sizeof-in-two-assignments  rule: FN-6
; The first assignment is overwritten; sizeof() names a type, not a variable.
struct Item
    byte kind
    long total
end
byte grid[2] = {1, 9}
byte b
proc main()
    b = grid[1] <= sizeof(Item) && grid[0]
    b = grid[0] + sizeof(Item)
end
;; expect b = 6

;; case sizeof-of-a-pointer  rule: FN-6
; Not the size of the struct behind it: sizeof() knows only structs and their variables.
struct Item
    byte kind
    long total
end
Item ^p
word w
proc main()
    w = sizeof(p)
end
;; error 9:9: SIZEOF expects a struct type

;; case sizeof-of-an-array-of-structs  rule: FN-6
struct Item
    byte kind
    long total
end
Item items[3]
word w
proc main()
    w = sizeof(items)
end
;; error 8:9: SIZEOF expects a struct type

;; case complement-of-a-part-that-depends-on-the-width  rule: CONST-12, CONST-13
; 65536 / -299 depends on the width, so it counts like 65536: 32 bits; ~0 in 32 bits does not fit into a word.
word counter
proc main()
    counter = ~(65536 / ((0 - 300) | 1))
end
;; error 4:15: Constant value 4294967295 (0xFFFFFFFF) does not fit in WORD (0-65535)

;; case complement-of-a-constant-as-a-condition  rule: CONST-12, EXPR-14
; ~$FFFF is 0 in the bits of its operand: false alone and behind && (it was true there).
word w = 3
byte b = 1
byte r1 = 0, r2 = 0, r3 = 0, r4 = 0
proc main()
    if w && ~$FFFF
        r1 = 1
    end
    if b && ~$FF
        r2 = 1
    end
    if ~($FFFFFFFF) || w
        r3 = 2
    end
    while w && ~$FFFF
        r4 = 1
        w = 0
    end
end
;; expect r1 = 0, r2 = 0, r3 = 2, r4 = 0

;; case constant-with-sizeof-and-a-wide-divisor  rule: EXPR-8, FN-6
; SIZEOF() and LOW() of constants are constant parts like numbers: the quotient is 0 in every target.
struct Point
    byte x
    word y
end
Point p1
long l4 = 65536
byte r1, r2, r3, r4
long q1
proc main()
    r1 = sizeof(p1) / $80000001
    r2 = sizeof(Point) / $80000001
    q1 = sizeof(p1) / $80000001
    r3 = (sizeof(p1) / $80000001) % l4
    r4 = low($1234) / $80000001
end
;; expect r1 = 0, r2 = 0, q1 = long 0, r3 = 0, r4 = 0

;; case expression-with-1000-operators  rule: PROG-8
; The largest expression: 1000 binary operators.
const word K = 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1
word w
proc main()
    w = K
end
;; expect w = 1001

;; case expression-with-1001-operators  rule: PROG-8
; Every operator is a level of recursion in the compiler.
const word K = 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + (1 + 1) + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1
proc main()
end
;; error 2:16: Expression has more than 1000 operators: store a part of it in a variable

;; case low-and-high-words-of-a-long  rule: FN-4
long l = $12345678
word lo, hi, sum
proc main()
    lo = loww(l)
    hi = highw(l)
    sum = loww(l + $10000) + highw($ABCD0000)
end
;; expect lo = $5678, hi = $1234, sum = $0245

;; case low-word-of-a-word  rule: FN-4
word w
word r
proc main()
    r = loww(w)
end
;; error 4:14: LOWW() requires a LONG argument

;; case low-word-of-a-small-constant-as-an-argument  rule: FN-4
; The width of the constant decides: 7 is a byte, also where the value is only passed on.
byte r
func byte first(byte x, word y)
    return x
end
proc main()
    r = first(1, loww(7))
end
;; error 7:23: LOWW() requires a LONG argument

;; case high-word-of-a-small-constant-in-an-initializer  rule: FN-4
word g = highw(1000)
proc main()
end
;; error 1:16: HIGHW() requires a LONG argument

;; case constant-condition-above-32-bits  rule: EXPR-8
; A constant condition is a constant part of its own: at most 32 bits.
byte r
proc main()
    if ($FFFFFFFF * 100) >> 1
        r = 1
    end
end
;; error 4:26: Constant value 214748364750 (0x31FFFFFFCE) does not fit in LONG (0-4294967295)

;; case constant-selector-above-32-bits  rule: EXPR-8, SWITCH-1
byte r
proc main()
    switch ($FFFFFFFF << 1)
        case 1
            r = 1
    end
end
;; error 3:23: Constant value 8589934590 (0x1FFFFFFFE) does not fit in LONG (0-4294967295)

;; case comparison-of-constants-above-32-bits  rule: EXPR-8, EXPR-11
; Inside of a constant expression the parts are exact; only the result has to fit.
byte r, s
proc main()
    r = (($FFFFFFFF * 100) >> 1) != 0
    s = ($FFFFFFFF * 100) / 100 == $FFFFFFFF
end
;; expect r = 1, s = 1

;; case arithmetic-in-8-16-and-32-bits  rule: EXPR-1
byte b1 = 200, b2 = 7
word w1 = 60000, w2 = 301
long l1 = 100000, l2 = 7
byte b_add, b_sub, b_mul, b_div, b_mod
word w_add, w_sub, w_mul, w_div, w_mod
long l_add, l_sub, l_mul, l_div, l_mod
proc main()
    b_add = b1 + b2
    b_sub = b1 - b2
    b_mul = b1 * b2
    b_div = b1 / b2
    b_mod = b1 % b2
    w_add = w1 + w2
    w_sub = w1 - w2
    w_mul = w1 * w2
    w_div = w1 / w2
    w_mod = w1 % w2
    l_add = l1 + l2
    l_sub = l1 - l2
    l_mul = l1 * l2
    l_div = l1 / l2
    l_mod = l1 % l2
end
;; expect b_add = 207, b_sub = 193, b_mul = 120, b_div = 28, b_mod = 4
;; expect w_add = 60301, w_sub = 59699, w_mul = 37600, w_div = 199, w_mod = 101
;; expect l_add = long 100007, l_sub = long 99993, l_mul = long 700000, l_div = long 14285, l_mod = long 5

;; case division-by-the-constant-zero  rule: EXPR-2
byte b = 5
byte r
proc main()
    r = b / 0
end
;; error 4:13: Division by zero

;; case width-of-the-target-or-of-the-widest-operand  rule: EXPR-3
; 200 + 100 in a word is 300; $1FF + 1 is computed in 16 bits and cut to the byte; 60000 * 301 in 32 bits.
byte b1 = 200, b2 = 100
word w1 = $1FF, w2 = 301
word sum
byte cut
long product
proc main()
    sum = b1 + b2
    cut = w1 + 1
    product = 60000 * w2
end
;; expect sum = 300, cut = 0, product = long 18060000

;; case every-kind-of-target  rule: EXPR-4
; An element, a field, a parameter and a return value of the type word are targets like a variable.
struct S
    word w
end
byte b1 = 200, b2 = 100
word elements[2] = {0, 0}
S st
word passed, returned
proc take(word x)
    passed = x
end
func word give()
    return b1 + b2
end
proc main()
    elements[1] = b1 + b2
    st.w = b1 + b2
    take(b1 + b2)
    returned = give()
end
;; expect elements = {0, 300}, st = {44, 1}, passed = 300, returned = 300

;; case ones-in-all-higher-bits  rule: EXPR-7
long l = $12345678
word w = $1235
long low_bits_cleared
word odd_cleared
proc main()
    low_bits_cleared = l & ~$0F
    odd_cleared = w & -2
end
;; expect low_bits_cleared = long $12345670, odd_cleared = $1234

;; case borrow-reaches-the-high-byte  rule: EXPR-10
byte a = 100, b = 200
word w
long l
proc main()
    w = a - b
    l = a - b
end
;; expect w = $FF9C, l = long $FFFFFF9C

;; case structs-compared-byte-by-byte  rule: EXPR-12
; The same size, different types: 01 02 03 in both.
struct P
    byte x
    word y
end
struct Q
    word a
    byte b
end
P one = {1, $0302}
Q two = {$0201, 3}
byte same, different
proc main()
    same = one == two
    different = one != two
end
;; expect same = 1, different = 0

;; case structs-of-different-sizes  rule: EXPR-12
struct P
    byte x
end
struct Q
    word a
end
P one
Q two
byte r
proc main()
    r = one == two
end
;; error 11:13: Cannot compare structs of different sizes (1 vs 2 bytes)

;; case structs-cannot-be-ordered  rule: EXPR-13
struct P
    byte x
end
P one, two
byte r
proc main()
    r = one < two
end
;; error 7:13: Struct values cannot be used in binary expressions

;; case minus-and-complement  rule: EXPR-15
; In the width of the expression; without a target -b2 has the type byte: 156.
byte b1 = 200, b2 = 100
word minus_in_word, complement_in_word
byte complement_in_byte, compared
proc main()
    minus_in_word = -b1
    complement_in_word = ~b1
    complement_in_byte = ~b1
    compared = -b2 == 156
end
;; expect minus_in_word = $FF38, complement_in_word = $FF37, complement_in_byte = $37, compared = 1

;; case bit-operators-in-8-16-and-32-bits  rule: EXPR-16
byte b1 = $F0, b2 = $3C
word w1 = $F00F, w2 = $0FF0
long l1 = $F0F0F0F0, l2 = $00FFFF00
byte b_and, b_or, b_xor
word w_and, w_or, w_xor
long l_and, l_or, l_xor
proc main()
    b_and = b1 & b2
    b_or = b1 | b2
    b_xor = b1 ^ b2
    w_and = w1 & w2
    w_or = w1 | w2
    w_xor = w1 ^ w2
    l_and = l1 & l2
    l_or = l1 | l2
    l_xor = l1 ^ l2
end
;; expect b_and = $30, b_or = $FC, b_xor = $CC, w_and = 0, w_or = $FFFF, w_xor = $FFFF
;; expect l_and = long $00F0F000, l_or = long $F0FFFFF0, l_xor = long $F00F0FF0

;; case negative-constant-shift-count  rule: EXPR-18
byte b = 1
byte r
proc main()
    r = b << -1
end
;; error 4:11: Negative shift count

;; case precedence  rule: EXPR-19
; Comparisons bind stronger than & | ^, unlike C: 2 & 3 == 3 is 2 & 1.
byte or_and, sum, bits, shifted, compared_first, unary, element
byte a[3] = {5, 6, 7}
proc main()
    or_and = 1 || 0 && 0
    sum = 2 + 3 * 4
    bits = 1 | 2 ^ 3 & 1
    shifted = 1 << 2 + 1
    compared_first = 2 & 3 == 3
    unary = -2 * -3
    element = -a[1] * 2
end
;; expect or_and = 1, sum = 14, bits = 3, shifted = 8, compared_first = 0, unary = 6, element = 244

;; case left-to-right  rule: EXPR-20
byte difference, quotient, mixed
proc main()
    difference = 10 - 3 - 2
    quotient = 100 / 10 / 5
    mixed = 20 / 4 * 2
end
;; expect difference = 5, quotient = 2, mixed = 10

;; case caret-in-front-of-a-minus  rule: EXPR-21
byte b = 200
byte ^p = @b
byte other = 100
byte dereferenced, exclusive
proc main()
    dereferenced = p ^ -1
    exclusive = other ^ (-1)
end
;; expect dereferenced = 199, exclusive = 155

;; case statement-finished-before-the-next  rule: EXPR-24
byte counter
byte both, after
func byte next()
    counter += 1
    return counter
end
proc main()
    counter = 0
    both = next() + next()
    after = counter
end
;; expect both = 3, after = 2

;; case caret-behind-a-number-variable  rule: PTR-2
byte b
byte r
proc main()
    r = b^
end
;; error 4:10: Cannot dereference non-pointer

;; case index-behind-a-number-variable  rule: ARR-7, PTR-15
byte b
byte r
proc main()
    r = b[1]
end
;; error 4:10: Subscript requires array address

;; case index-behind-a-number-result  rule: PTR-8
func byte f()
    return 1
end
byte r
proc main()
    r = f()[0]
end
;; error 6:12: Subscript requires array address

;; case struct-compared-with-a-number  rule: EXPR-12
struct P
    byte x
end
P one
byte r
proc main()
    r = one == 1
end
;; error 7:13: Struct comparison requires both operands to be struct values

;; case sum-of-two-pointers  rule: PTR-6
byte ^p, ^q
word r
proc main()
    r = p + q
end
;; error 4:11: Cannot add two pointers

;; case distance-of-pointers-of-different-types  rule: PTR-4
byte ^p
word ^q
word r
proc main()
    r = p - q
end
;; error 5:11: Cannot subtract pointers of different types

;; case product-with-a-pointer  rule: PTR-6
byte ^p
word r
proc main()
    r = p * 2
end
;; error 4:11: Invalid pointer arithmetic

;; case number-minus-a-pointer  rule: PTR-6
byte ^p
word r
proc main()
    r = 2 - p
end
;; error 4:11: Invalid pointer arithmetic

;; case pointer-compared-with-a-byte  rule: PTR-10
byte ^p
byte b
byte r
proc main()
    r = p == b
end
;; error 5:11: Invalid pointer comparison

;; case bits-of-a-pointer  rule: PTR-6
byte ^p
word r
proc main()
    r = p & 1
end
;; error 4:11: Bitwise operator requires values

;; case address-of-a-sum  rule: ADDR-2
byte b
word r
proc main()
    r = @(b + 1)
end
;; error 4:9: Cannot take address of this expression

;; case address-of-a-call  rule: ADDR-2
func byte f()
    return 1
end
word r
proc main()
    r = @f()
end
;; error 6:9: Cannot take address of this expression

;; case function-with-too-many-arguments  rule: CALL-4
func byte f(byte x)
    return x
end
byte r
proc main()
    r = f(1, 2)
end
;; error 6:9: Function 'F' expects 1 parameter, but 2 were provided

;; case field-of-an-array-of-structs  rule: STRUCT-8, STRUCT-12
struct P
    byte x
end
P arr[2]
byte r
proc main()
    r = arr.x
end
;; error 7:13: Field access requires struct value or lvalue

;; case modulo-by-zero-in-a-constant  rule: CONST-14
const byte K = 5 % 0
proc main()
end
;; error 1:18: Modulo by zero in constant expression

;; case constant-comparisons  rule: EXPR-11, CONST-13
; Comparisons of constants are 1 or 0; a negative constant is compared with its bit pattern: -1 < 5 is 255 < 5.
const byte FIVE = 5
byte lt_yes, lt_no, le_yes, le_no, ge_yes, ge_no, gt_yes, gt_no, eq_yes, ne_no, negative
proc main()
    lt_yes = 3 < FIVE
    lt_no = FIVE < 3
    le_yes = 5 <= FIVE
    le_no = 6 <= FIVE
    ge_yes = FIVE >= 5
    ge_no = 4 >= FIVE
    gt_yes = 6 > FIVE
    gt_no = FIVE > 5
    eq_yes = FIVE == 5
    ne_no = FIVE != 5
    negative = -1 < 5
end
;; expect lt_yes = 1, lt_no = 0, le_yes = 1, le_no = 0, ge_yes = 1, ge_no = 0, gt_yes = 1, gt_no = 0
;; expect eq_yes = 1, ne_no = 0, negative = 0

;; case constant-truth-values  rule: EXPR-14
const byte TWO = 2
byte not_zero, not_seven, both, one_zero, either, neither
proc main()
    not_zero = !0
    not_seven = !TWO
    both = TWO && 3
    one_zero = TWO && 0
    either = 0 || TWO
    neither = 0 || 0
end
;; expect not_zero = 1, not_seven = 0, both = 1, one_zero = 0, either = 1, neither = 0

;; case widths-of-literals-at-their-limits  rule: EXPR-6, EXPR-9
; -128 and 255 have 8 bits, -129 and 256 have 16; 65535 and -32768 have 16 bits. A comparison is computed in the
; width of its wider side.
byte b = 100
word w_max = 65535, w_zero = 0
byte low_minus, high_byte, wider_minus, wider_byte, word_max, word_min, long_min
proc main()
    low_minus = (b + -128) == 228
    high_byte = (b + 255) == 99
    wider_minus = (b + -129) == 227
    wider_byte = (b + 256) == 100
    word_max = (w_max + 65535) == 65534
    word_min = (w_zero + -32768) == 32768
    long_min = (w_zero + -32769) == 32767
end
;; expect low_minus = 1, high_byte = 1, wider_minus = 0, wider_byte = 0, word_max = 1, word_min = 1, long_min = 0

;; case width-of-a-complement  rule: EXPR-8, CONST-12
; ~-200 is 199, a positive byte; $100 + ~$FF00 is negative and keeps the 16 bits of its operands: 511.
byte b = 200
word w = 511
byte in_bytes, in_words
proc main()
    in_bytes = (b + ~-200) == 143
    in_words = w == ($100 + ~$FF00)
end
;; expect in_bytes = 1, in_words = 1

;; case negative-constants-divided  rule: CONST-13
; The bit pattern of -100 and -16 in the width of the target.
byte b_div, b_mod, b_shift
word w_div, w_mod, w_shift
long l_div, l_mod, l_shift
proc main()
    b_div = -100 / 3
    w_div = -100 / 3
    l_div = -100 / 3
    b_mod = -100 % 7
    w_mod = -100 % 7
    l_mod = -100 % 7
    b_shift = -16 >> 2
    w_shift = -16 >> 2
    l_shift = -16 >> 2
end
;; expect b_div = 52, w_div = 21812, l_div = long 1431655732, b_mod = 2, w_mod = 0, l_mod = long 2
;; expect b_shift = 60, w_shift = 16380, l_shift = long 1073741820

;; case very-large-shift-counts  rule: EXPR-17
word w = $1234
long l = $12345678
word left, right
long long_right
proc main()
    left = w << 70
    right = w >> 100
    long_right = l >> 65
end
;; expect left = 0, right = 0, long_right = long 0

;; case constant-with-64-bits  rule: EXPR-8
; Its value is printed; a value with more than 64 bits is described by its number of bits.
const long K = ($FFFFFFFF << 32) + $FFFFFFFF
proc main()
end
;; error 2:34: Constant value 18446744073709551615 (0xFFFFFFFFFFFFFFFF) does not fit in LONG (0-4294967295)

;; case constant-with-65-bits  rule: EXPR-8
const long K = 1 << 64
proc main()
end
;; error 1:18: Constant value with 65 bits does not fit in LONG

;; case neutral-elements-are-left-out  rule: EXPR-1
; x + 0, 0 + x, x * 1, 1 * x, x - 0 and x / 1 need no arithmetic (only the call of take() and its + 1).
;; code MAIN =1 \bJSR\b
;; code MAIN =4 \bADC\b
;; code MAIN =0 \bSBC\b
long l = 100000
byte b = 7
word w = 700
long sum1, sum2, product1, product2, difference, quotient, doubled
byte b_once
word w_once, w_part
long passed
proc take(long x)
    passed = x
end
proc main()
    b_once = b * 1
    w_once = 1 * w
    w_part = l / 1
    take(l / 1 + 1)
    doubled = 2 * l
    sum1 = l + 0
    sum2 = 0 + l
    product1 = l * 1
    product2 = 1 * l
    difference = l - 0
    quotient = l / 1
end
;; expect sum1 = long 100000, sum2 = long 100000, product1 = long 100000, product2 = long 100000
;; expect difference = long 100000, quotient = long 100000, doubled = long 200000, b_once = 7, w_once = 700
;; expect w_part = 34464, passed = 100001

;; case constant-shift-by-zero  rule: EXPR-17, EXPR-18
; A count of 0 is no negative count.
byte one, same
proc main()
    one = 1 << 0
    same = 200 >> 0
end
;; expect one = 1, same = 200

;; case array-name-in-arithmetic  rule: ADDR-5
; In + and - the name of an array is its address.
byte arr[3] = {5, 6, 7}
word warr[3] = {100, 200, 300}
byte ^p
word ^q
byte second
word third
proc main()
    p = arr + 1
    q = warr + 2
    second = p^
    third = q^
end
;; expect second = 6, third = 300

;; case constant-struct-in-expressions  rule: CONST-5, STRUCT-14
struct P
    byte x
    word y
end
const P origin = {9, 900}
P copy
word sum
proc main()
    copy = origin
    sum = origin.x + origin.y
end
;; expect copy = {9, 132, 3}, sum = 909

;; case equal-constants-are-not-less  rule: EXPR-11
const byte FIVE = 5
byte less, below
proc main()
    less = FIVE < 5
    below = 5 < FIVE
end
;; expect less = 0, below = 0

;; case truth-of-a-complement-of-its-own  rule: EXPR-14, CONST-12
; ~$FFFF has the 16 bits of $FFFF: it is 0 and false, also beside a wider constant, as with a variable beside it.
word w = 1
byte both, either, negated, with_variable
proc main()
    both = ~$FFFF && $10000
    either = ~$FFFF || 0
    negated = !~$FFFF
    with_variable = w && ~$FFFF
end
;; expect both = 0, either = 0, negated = 1, with_variable = 0

;; case negative-constants-compared-by-their-bits  rule: CONST-13, EXPR-9
; -1 is 255 in 8 bits and 65535 in 16; -3 / 1 keeps the bits of -3 in the width of the target.
byte with_byte, with_word, b_quotient
word w_quotient
proc main()
    with_byte = -1 == 255
    with_word = -1 == $FFFF
    b_quotient = -3 / 1
    w_quotient = -3 / 1
end
;; expect with_byte = 1, with_word = 1, b_quotient = 253, w_quotient = 65533

;; case negated-constant-needs-no-code  rule: EXPR-15, CONST-4
;; code MAIN =0 \bSBC\b
;; code MAIN =0 \bEOR\b
const byte K = 5
byte negated
proc main()
    negated = -K
end
;; expect negated = 251

;; case shift-by-a-variable-count  rule: EXPR-17
; All bits of the count are used: 257 is no count of 1.
word w = $1234
byte small = 4
word wide = 257
word left, right, wide_left
proc main()
    left = w << small
    right = w >> small
    wide_left = w << wide
end
;; expect left = $2340, right = $0123, wide_left = 0

;; case comparison-with-a-constant-is-a-byte  rule: EXPR-11, EXPR-14
; 5 < w and 5 && w are the byte 1: plus 255 it is 0 in 8 bits.
word w = 10
byte less, both
proc main()
    less = ((5 < w) + 255) == 0
    both = ((5 && w) + 255) == 0
end
;; expect less = 1, both = 1

;; case index-out-of-the-second-dimension  rule: ARR-10
byte grid[2][3]
proc main()
    grid[1][3] = 1
end
;; error 3:13: Array index 3 is out of bounds for array dimension 1 with size 3

;; case address-of-a-routine-is-a-word  rule: ADDR-5
; It counts in bytes, not in elements.
word distance
proc main()
    distance = (@main + 1) - @main
end
;; expect distance = 1

;; case address-of-a-number  rule: ADDR-2
word r
proc main()
    r = @5
end
;; error 3:9: Cannot take address of this expression

;; case address-of-a-constant-struct  rule: ADDR-1, CONST-5
struct P
    byte x
    byte y
end
const P origin = {3, 4}
P ^ptr
byte second
proc main()
    ptr = @origin
    second = ptr^.y
end
;; expect second = 4

;; case high-word-of-a-product  rule: FN-4, EXPR-1
long l1 = $12345, l2 = $10
word r
proc main()
    r = highw(l1 * l2)
end
;; expect r = $12

;; case long-compared-with-constants-with-zero-bytes  rule: EXPR-9, EXPR-11
; The high bytes of 256 and 65536 are 0: they decide alone when the other side has ones there.
long small = 200, big = $10000
byte s_less, b_less, b_not_less, s_ge, b_ge
proc main()
    s_less = small < 256
    b_less = big < 256
    b_not_less = big < 65536
    s_ge = small >= 256
    b_ge = big >= 65536
end
;; expect s_less = 1, b_less = 0, b_not_less = 0, s_ge = 0, b_ge = 1

;; case shift-of-a-part-of-an-address  rule: EXPR-17, FN-1
; a number that only the linker knows is shifted in the variable, without MATH0
byte a[3]
word lo, hi
long l, m, x, y
byte r
proc main()
    l = low(@a) << 3
    m = high(@a) << 17
    lo = low(@a)
    hi = high(@a)
    x = lo
    x *= 8
    y = hi
    y *= $20000
    r = (l == x) + 2 * (m == y)
    l = 0
    m = 0
    x = 0
    y = 0
    lo = 0
    hi = 0
end
;; expect r = 3, l = 0, m = 0
;; code main =0 MATH0

;; case byte-shifted-by-a-byte-count  rule: EXPR-17
byte b = 3, big = $81, two = 2, zero = 0, three = 3
byte shifted, unchanged, lost
proc main()
    shifted = b << two
    unchanged = b << zero
    lost = big << three
end
;; expect shifted = 12, unchanged = 3, lost = 8

;; case divisions-of-bytes-and-words  rule: EXPR-1
byte b = 200, b7 = 7
word w = 60000, w7 = 7
word byte_by_word, word_by_byte, word_mod_byte
proc main()
    byte_by_word = b / w7
    word_by_byte = w / b7
    word_mod_byte = w % b7
end
;; expect byte_by_word = 28, word_by_byte = 8571, word_mod_byte = 3

;; case product-stored-into-an-element  rule: EXPR-4
long la[3] = {0, 0, 0}
long l = $12345
byte i = 2
word wa[300]
word wi = 299
word last
proc main()
    la[i] = l * 3
    wa[wi] = 5
    last = wa[299]
end
;; expect la = {long 0, 0, $369CF}, last = 5

;; case comparisons-of-byte-sums  rule: EXPR-9
; the wider side decides: with a word the sum has 16 bits, with a byte or a byte constant 8 bits (from the older test 266)
long lv
byte r[7]
byte passes
func byte f(byte x)
    return x
end
proc main()
    byte a = 100
    byte b = 200
    word w300 = 300
    byte x
    r[0] = 0
    if a + b == w300
        r[0] = 1
    end
    r[1] = 0
    if a + b > 255
        r[1] = 1
    end
    x = 0
    passes = 0
    while a + x < w300
        x += 50
        passes += 1
    end
    r[2] = 0
    if f(a) + b == w300
        r[2] = 1
    end
    lv = (a + b == w300)
    r[3] = 0
    if a + b == b + a
        r[3] = 1
    end
    r[4] = 0
    if a + b < 256
        r[4] = 1
    end
    r[5] = 0
    if a - b < w300
        r[5] = 1
    end
    r[6] = 7
end
;; expect r = {1, 0, 1, 1, 0, 0, 7}, passes = 4, lv = 1

;; case comparisons-of-computed-values-with-calls  rule: EXPR-9, EXPR-23
; a constant on the left of an element, calls on both sides of a loop condition, shifted values in a function
; (from the older test 358)
byte n = 5
byte ba[8] = {1, 2, 3, 4, 5, 255, 7, 8}
byte r0, passes, loops
func byte f8(byte x)
    return x
end
func word f16(word x)
    if (x >> 1) + n > (x >> 2) + 100
    end
    return x
end
proc main()
    r0 = 0
    if 255 != ba[n]
        r0 = 1
    end
    passes = 0
    while passes + f8(3) < f8(20) - passes
        passes += 1
    end
    loops = 0
    repeat
        loops += 1
        passes -= 3
    until f16(passes) * 2 <= f16(5) + 1
end
;; expect r0 = 0, passes = 3, loops = 2

;; case nine-values-waiting  rule: PROG-8
; from the older test 183-math-stack-overflow
; Nine intermediate results wait at the same time, MATH_STACK has room for eight.
long a = 5
long r

proc main()
    r = (a + 1) ^ ((a + 2) * ((a + 3) ^ ((a + 4) * ((a + 5) ^ ((a + 6) * ((a + 7) ^ ((a + 8) * (a + 9))))))))
    r = (a + 1) ^ ((a + 2) * ((a + 3) ^ ((a + 4) * ((a + 5) ^ ((a + 6) * ((a + 7) ^ ((a + 8) * ((a + 9) ^ (a + 10)))))))))
end
;; error 8:5: Math stack overflow: requires more than 8 slots. Simplify the expression.

;; case eight-values-waiting-and-a-comparison  rule: PROG-8
; from the older test 184-math-stack-overflow-compare
; Eight intermediate results wait, the comparison needs two more bytes.
long a = 5
long r
long w = 3

proc main()
    r = (a + 1) ^ ((a + 2) * ((a + 3) ^ ((a + 4) * ((a + 5) ^ ((a + 6) * ((a + 7) ^ ((a + 8) * ((w + 1) * 3 > (w - 1) * 5))))))))
end
;; error 8:5: Math stack overflow: requires more than 8 slots. Simplify the expression.

;; case parentheses-nested-too-deeply  rule: PROG-8
; from the older test 266-expression-too-deep
; Parentheses and unary operators can be nested 500 times.
word w
proc main()
    w = (((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((((w)))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))
end
;; error 5:509: Expression is nested too deeply

;; case operator-at-the-end-of-a-line-before-end  rule: LEX-13
; from the older test 075-expressions-error
proc main()
    byte a = 1 + ; invalid expression (trailing operator)
end
;; error 4:1: Expected expression, got keyword 'END'

;; case operator-at-the-end-before-end  rule: LEX-13
; from the older test 056-expressions-complex-error
proc main()
  byte x = 1 +
end
;; error 4:1: Expected expression, got keyword 'END'

;; case and-assignments-then-comparisons  rule: ASSIGN-1, EXPR-9
; &= on a long and a word, then compared; a long at a fixed address with an initial value compared with a word constant
; (from the older tests 133, 232, 233)
long c @ $9C50 = 50000
byte r[3]
proc main()
    long l = 1000
    word w = 100
    l &= $FF
    r[0] = 0
    if l == $E8
        r[0] = 1
    end
    w &= $0F
    r[1] = 0
    if w == 4
        r[1] = 1
    end
    r[2] = 0
    if c > 40000
        r[2] = 1
        c = 0
    end
end
;; expect r = {1, 1, 1}
;; writes $9C50-$9C53

;; case products-with-zero  rule: EXPR-3, EXPR-1
; (from the older tests 290, 393)
byte a = 200
byte b = 100
byte c = 201
word w2, w3
func byte f()
    return 3
end
proc main()
    w2 = (a * 0 + a + b) / 2
    w3 = c * 0
end
;; expect w2 = 150, w3 = 0

;; case variables-at-addresses-that-overlap  rule: VOL-6
; a value is read completely before a byte of it is stored, also between two variables with fixed addresses
byte area[8] @ $0600
word low_part @ $0600
word high_part @ $0601
long all @ $0600
long above @ $0602
word x1, x2
long y1, y2, y3
proc fill()
    all = $44332211
    above = $88776655
end
proc main()
    fill()
    high_part = low_part
    x1 = high_part
    fill()
    low_part = high_part
    x2 = low_part
    fill()
    above = all
    y1 = above
    fill()
    all = above + 1
    y2 = all
    fill()
    above = all << 1
    y3 = above
end
;; expect x1 = $2211, x2 = $5522, y1 = $66552211, y2 = $88776656, y3 = $CCAA4422
;; writes $0600-$0605

;; case long-element-into-a-long-at-a-fixed-address  rule: VOL-6, EXPR-3
; (from the older test 254)
long r7 @ $9C40
long r9 @ $9C44
long bl[70]
long got7, got9
proc main()
    byte i = 1
    bl[1] = $ABCD
    r7 = $FFFFFFFF
    r9 = bl[i]
    got7 = r7
    got9 = r9
end
;; expect got7 = $FFFFFFFF, got9 = $0000ABCD
;; writes $9C40-$9C47

;; case high-byte-of-a-word-as-an-operand  rule: FN-1, EXPR-3
; HIGH() of a word variable is its second byte, also as the operand of a byte sum (found by a planted fault)
word w = $1234
byte b = 5
byte r
proc main()
    r = b + high(w)
end
;; expect r = $17

;; case sum-of-300-operands  rule: PROG-8, EXPR-1
; The compiler looks at every part of a long expression once: this one needed two minutes before 2026-12-25.
byte a = 1
byte b = 2
byte c = 3
byte d = 4
byte e = 5
word w
proc main()
    w = (
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e +
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e +
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e +
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e +
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e +
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e +
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e +
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e +
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e +
        a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e + a + b + c + d + e
    )
end
;; expect w = 900

;; case constant-parts-are-numbers-for-the-code-around-them  rule: EXPR-8, CONST-7, PTR-4
; also below a unary operator (the size of the code is recorded: a constant that is computed at run time makes it larger)
const word ^P = $1006
const word ^Q = $1000
const word K = 5
struct Small
    byte a[3]
end
word i = 7
word w1
word w2
word w3
word w4
word w5
long l1
proc main()
    w1 = i * (P - Q)
    w2 = (P != $1006) + i
    w3 = i * -K
    w4 = ~(i + 0)
    w5 = i - ~K
    l1 = i + sizeof(Small) / 100
end
;; expect w1 = 21, w2 = 7, w3 = $FFDD, w4 = $FFF8, w5 = 13, l1 = 7

;; case short-results-in-a-long-behind-a-long-product  rule: EXPR-3, EXPR-18
; the higher bytes are 0, whatever was in the place of the result before
byte b1 = 200, b2 = 7
word w1 = 50000, w2 = 300
long big = $01020304, l1, r1, r2, r3, r4, r5, r6, r7, r8
proc main()
    l1 = big * big
    r1 = b1 / b2
    l1 = big * big
    r2 = b1 % b2
    l1 = big * big
    r3 = w1 / b2
    l1 = big * big
    r4 = w1 % b2
    l1 = big * big
    r5 = w1 / w2
    l1 = big * big
    r6 = w1 % w2
    l1 = big * big
    r7 = b1 * b2
    l1 = big * big
    r8 = w1 * b2
end
;; expect l1 = $14191810, r1 = 28, r2 = 4, r3 = 7142, r4 = 6, r5 = 166, r6 = 200, r7 = 1400, r8 = 350000

;; case long-sums-with-a-computed-operand  rule: EXPR-3, EXPR-18
; every byte of the result goes to its place at once, except when that place is still to be read (union)
struct Behind
    byte x
    long y
end
union Both
    long l
    word w[2]
    Behind s
end
byte ba[2] = {1, $F0}, i = 1, one = 1, two = 2, b200 = 200
word wa[2] = {2, $FFFF}, w = 1, w50000 = 50000
long big = $01020304, low = $00FFFFFF, m = $10001
long ^p = @low
long r1 = $01020304, r2, r3, r4, r5, r6, r7, r8, r9, ul, vy
Both u, v
byte vx
func long all_ones()
    return $FFFFFFFF
end
proc add_element()
    r1 += wa[w]
end
proc main()
    add_element()
    r2 = p^ + 1
    r3 = all_ones() + big
    r4 = big - all_ones()
    r5 = all_ones() - wa[w]
    r6 = ba[i] | big
    r7 = big ^ (m * m)
    r8 = w50000 + b200 * b200
    r9 = (one - two) + big
    u.l = big
    u.l = big - u.w[i]
    v.l = big
    v.s.y = all_ones() + v.l
    ul = u.l
    vx = v.s.x
    vy = v.s.y
end
;; code ADD_ELEMENT =0 MATH
;; expect r1 = $01030303, r2 = $01000000, r3 = $01020303, r4 = $01020305, r5 = $FFFF0000, r6 = $010203F4, r7 = $01000305, r8 = 90000, r9 = $01020303
;; expect ul = $01020202, vy = $01020303, vx = 4

;; case long-constants-with-zero-bytes  rule: EXPR-3, EXPR-10, EXPR-16
; a byte that is 0 on both sides, a byte that is only copied behind one that is 0
byte b = 255
long m = $12345678
long r[5]
proc main()
    r[0] = b + $1000001
    r[1] = b - $1000001
    r[2] = m & $FF00FF00
    r[3] = m | $FF0000
    r[4] = m ^ $FF000000
end
;; expect r = {$01000100, $FF0000FE, $12005600, $12FF5678, $ED345678}

;; case comparisons-with-multiples-of-256  rule: EXPR-11, EXPR-9
; the value is in A and X; for < and >= only the high byte counts, for == and != both
byte r = 0
func word get(word v)
    return v
end
proc main()
    if get($300) == $300
        r += 1
    end
    if get($301) == $300
        r += 100
    end
    if get($301) != $300
        r += 2
    end
    if get($2FF) < $300
        r += 4
    end
    if get($300) < $300
        r += 100
    end
    if get($300) >= $300
        r += 8
    end
    if get($300) > $2FF
        r += 16
    end
end
;; expect r = 31

;; case comparisons-that-are-always-true-call-the-function  rule: EXPR-11, EXPR-24
byte calls = 0
byte r = 0
func byte next()
    calls += 1
    return calls
end
proc main()
    if next() <= 255
        r += 1
    end
    if next() >= 0
        r += 2
    end
    if next() > 255
        r += 100
    end
end
;; expect calls = 3, r = 3

;; case call-in-an-index-of-a-comparison-that-is-known  rule: EXPR-24, EXPR-9, EXPR-11
; The element decides nothing: it is never above 255, its upper byte is 0.  Its index is evaluated nevertheless, once.
byte n = 0
word r = 0
byte a[4] = {1, 2, 3, 4}
word wa[4] = {1, 2, 3, 4}
func byte f(byte x)
    n += 1
    return x
end
proc main()
    if a[f(1)] == 300
        r += 1
    end
    if a[f(1)] < 256
        r += 2
    end
    if a[f(1)] >= 0
        r += 4
    end
    if (a[f(1)] >> 8) == 0
        r += 8
    end
    if wa[f(2)] > 65535
        r += 16
    end
    if (wa[f(2)] >> 16) == 0
        r += 32
    end
    if (a[f(1)] | 255) == 255
        r += 64
    end
    if a[f(3)] + 1 == 600
        r += 128
    end
end
;; expect n = 8, r = 110

;; case volatile-index-of-a-comparison-that-is-known  rule: VOL-1, EXPR-11
; Every read of v is performed, also when the element decides nothing.
volatile byte v = 1
byte r = 0
byte a[4] = {1, 2, 3, 4}
proc main()
    if a[v] == 300
        r += 1
    end
    if a[v] >= 0
        r += 2
    end
    if (a[v] >> 8) == 0
        r += 4
    end
    if (a[v] | 255) > 254
        r += 8
    end
end
;; expect r = 14
;; code main =4 LD[AXY] _V$

;; case word-comparison-behind-a-loop-with-one  rule: EXPR-11, FOR-7
; the condition of a loop tests the high bytes first, which is longer; behind the loop it is the shorter form again
word a = 1
word b = 700
word c = $0205
word d = $0206
byte r
proc main()
    while a < b
        a += 100
    end
    if c < d
        r = 1
    end
end
;; expect a = 701, r = 1
;; code main =1 \bSBC _D\+1$

;; case byte-compared-with-a-long-constant-of-a-small-value  rule: EXPR-9, CONST-9
const long K = 5
byte b = 5
long l = $1000005
byte r = 0
proc main()
    if b == K
        r += 1
    end
    if b < K
        r += 100
    end
    if b >= K
        r += 2
    end
    if l < K
        r += 100
    end
    if l != K
        r += 4
    end
end
;; expect r = 7

;; case as-many-values-waiting-as-possible  rule: PROG-8, EXPR-1
; 8 LONG values, 16 values on the CPU stack
long a = 5
long r
word w = 1
word v
proc main()
    r = (a + 1) ^ ((a + 2) * ((a + 3) ^ ((a + 4) * ((a + 5) ^ ((a + 6) * ((a + 7) ^ ((a + 8) * (a + 9))))))))
    v = w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1)
end
;; expect r = $1F542, v = 1

;; case too-many-values-waiting-behind-minus-signs  rule: PROG-8
; -(...) has no operand of its own that waits, but the values in it count.
word w = 1, u = 1
word v
proc main()
    v = w & -(w & (w - (w & (w - (w & (w - (w & (w - (w & (w - (w & (w - (w & (w - (w & (w - (w + u)))))))))))))))))
end
;; error 5:5: Expression too complex: 17 values wait for the right operand at the same time, the limit is 16. Store a part of it in a variable.

;; case products-with-83-258-and-259  rule: EXPR-1, EXPR-3
; A product in 8 bits is always made of shifts and additions; 255 * 258 is the last one in 16 bits that starts without a carry.
byte b = 255, c = 200, p
word w1, w2, w3
proc main()
    p = c * 83
    w1 = b * 257
    w2 = b * 258
    w3 = b * 259
end
;; expect p = $D8, w1 = 65535, w2 = 254, w3 = 509

;; case quotient-and-remainder-of-a-negative-divisor  rule: CONST-13
; -8 and -1 are no powers of two: in the width of the operation they are large numbers.
word w = $FFFB
long l = $FFFFFFF9
word q, r, s
long ql, rl
proc main()
    q = w / -8
    r = w % -8
    s = w % -1
    ql = l / -8
    rl = l % -8
end
;; expect q = 1, r = 3, s = $FFFB, ql = 1, rl = 1

;; case sum-that-is-stored-and-used-at-once  rule: EXPR-1
; The sum is still in the registers behind the store.
word w = 3, v = $1234, r1 = 0, r2 = 0
byte zero = 0, low1
func word f(word p)
    return p + 1
end
proc g(word p)
    r2 += p
end
proc main()
    w = f(v) + v        ; $2469
    g(w)
    r1 = f(v) - v       ; 1
    if r1 == 0
        zero = 1
    end
    w = f(v) + r1       ; $1236
    if w != 0
        w = w + f(3)    ; + 4
    end
    r1 = f(v) + v
    low1 = low(r1)
end
;; expect w = $123A, r1 = $2469, r2 = $2469, zero = 0, low1 = $69

;; case index-that-stays-in-a-register-beside-a-long-value  rule: EXPR-1, ARR-7
; The second operand is computed while the product waits; its index is used again by the next statement.
byte a[4] = {1, 2, 3, 4}
byte b[4] = {200, 100, 50, 25}
byte i = 1, j = 2, x = 0
long l = $01020304, r = 0
proc main()
    r = (l * 5) + (a[i] & b[j])
    x = b[j]
end
;; expect r = $050A0F16, x = 50

;; case remainder-of-a-division-by-one  rule: EXPR-1
; It is 0; the operand is still evaluated, and no division is needed.
word w = 777
word q, r
byte calls = 0
func word next()
    calls += 1
    return w
end
proc main()
    q = next() / 1
    r = next() % 1
end
;; expect q = 777, r = 0, calls = 2
;; code main =0 JSR __(MOD|DIV)

;; case constant-in-front-of-a-call  rule: EXPR-1, CALL-3
; The constant is not kept while the function runs.
byte n = 0
byte b, c
word w, v
long l
func byte count()
    n += 1
    return n
end
func word large()
    n += 1
    return 1000
end
func long larger()
    n += 1
    return 100000
end
proc main()
    b = 3 + count()
    c = 200 - count()
    w = 1000 - large()
    v = 7 ^ large()
    l = 5 * larger()
end
;; expect b = 4, c = 198, w = 0, v = 1007, l = 500000, n = 5

;; case shifted-sum-with-a-quotient-in-a-byte  rule: EXPR-3, EXPR-9
; The quotient needs all bits of 200 + 100 although only the low byte is stored; !x has no bits above the first one.
byte a = 200, b = 100, c = 3, r, s, x, q, i, j
byte t[8] = {10, 11, 12, 13, 14, 15, 16, 17}
word w = 1, v
proc main()
    x = 0
    r = (w + (a + b) / c) << 1
    q = ((a + b) / c << 1) + w
    j = t[(c ^ 0) / b]
    i = t[c << !x >> !a]
    s = w + !(a / c)
    v = w + !x
end
;; expect r = 202, s = 1, v = 2, q = 201, i = 16, j = 10

;; case byte-minus-a-word-into-the-word  rule: EXPR-3, EXPR-10
word w = 50
word x = 300
byte b = 200
proc main()
    w = b - w
    x = b - x
end
;; expect w = 150, x = -100

;; case divisions-by-a-computed-value  rule: EXPR-1
; the divisor is computed first, the dividend stays where it is
word w = 5000
word x = 7
word y = 6
byte b = 200
byte c = 5
byte d = 4
word r[4]
long l = 100000
long q
proc main()
    r[0] = w / (x + y)
    r[1] = w % (x + y)
    r[2] = b / (c + d)
    r[3] = b % (c + d)
    q = l / (x + y)
end
;; expect r = {384, 8, 22, 2}, q = 7692

;; case quotients-and-remainders-by-powers-of-two  rule: EXPR-1, EXPR-5
; also as arguments, in sums and by more than 255
word w = 54321
long l = $12345678
byte b = 205
word r[8]
long q
byte s[2]
proc store(byte i, word value)
    r[i] = value
end
proc main()
    store(0, w % 512)
    store(1, w % 256)
    store(2, w / 512)
    r[3] = w % 1024 + b
    r[4] = b + w / 256
    r[5] = l % 65536
    r[6] = l / 65536
    r[7] = b % 256 + b
    q = l % 256 * 256
    s[0] = w % 8 + 1
    s[1] = b / 16
end
;; expect r = {49, 49, 106, 254, 417, $5678, $1234, 410}, q = $7800, s = {2, 12}

;; case products-with-constants-above-256  rule: EXPR-1, EXPR-3
byte b = 255
byte c = 200
word w = 1000
word r[6]
proc main()
    r[0] = b * 257
    r[1] = b * 258
    r[2] = b * 259
    r[3] = c * $10001
    r[4] = w * $10001
    r[5] = w * 257
end
;; expect r = {65535, 254, 509, 200, 1000, 60392}

;; case high-byte-of-an-address-and-of-a-volatile-value  rule: FN-1, ARR-16, VOL-1
; the high byte of a sum with 8 bits is 0, the volatile variables are read all the same
struct Line
    byte n
    byte text[7]
end
byte grid[4][100]
Line lines[60]
volatile byte v = 3
byte i = 3
byte r[2]
byte same[2]
byte zero
word a
proc main()
    a = grid[i]
    r[0] = high(grid[i])
    same[0] = r[0] == a / 256
    a = lines[i].text
    r[1] = high(lines[i].text)
    same[1] = r[1] == a / 256
    zero = high(v + 1)
end
;; expect same = {1, 1}, zero = 0
;; warning 21:12: HIGH() of a BYTE expression is always 0
;; code main =1 \b[A-Z]{3} _V$

;; case shift-counts-with-a-limit  rule: EXPR-17
; All bits of the count are used; n & 255 and n % 256 have only 8 of them, n & 256 and n % 257 can be 256
word w = $0F00
word n = $0102
word m = 256
word r1, r2, r3, r4, r5, r6
long l = $01000000
long l1, l2
proc main()
    r1 = w >> (n & 255)                 ; 2
    r2 = w >> (n & 256)                 ; 256
    r3 = w >> (n % 256)                 ; 2
    r4 = w >> (n % 257)                 ; 258 % 257 = 1
    r5 = w >> (m % 257)                 ; 256
    r6 = w >> (7 & n)                   ; 2
    l1 = l >> (n & 255)
    l2 = l >> (m % 257)
end
;; expect r1 = $03C0, r2 = 0, r3 = $03C0, r4 = $0780, r5 = 0, r6 = $03C0
;; expect l1 = $00400000, l2 = 0

;; case products-with-negative-powers-of-two  rule: EXPR-1, EXPR-7
long l = 100
word w = 1000
byte b = 9
long r1, r2
word r3, r4
byte r5
proc main()
    r1 = l * -2
    r2 = l * 0
    r3 = w * -4
    r4 = w * 0
    r5 = b * -8
end
;; expect r1 = -200, r2 = 0
;; expect r3 = -4000, r4 = 0
;; expect r5 = 184

;; case parts-of-a-quotient-that-is-shifted  rule: EXPR-3, EXPR-1
; The low byte of (w / 3) << 1 needs all bytes of w; a truth value has one byte
word w = 600, v = 2
byte r1, r2, r3
proc main()
    r1 = low((w / 3) << 1)              ; 400
    r2 = low(w + !(v / 3))              ; 600 + 1
    r3 = low(w + (v > 1))
end
;; expect r1 = $90, r2 = $59, r3 = $59

;; case every-byte-of-a-volatile-long-is-read  rule: VOL-1
; Also when the result has only some of them
volatile long vl = $12345678
byte b
word w
long l = 1000
byte less
proc shift_right()
    b = vl >> 1
end
proc shift_left()
    b = low(vl << 1)
end
proc compare()
    less = 0
    if l * 3 < vl
        less = 1
    end
end
proc middle()
    w = loww(vl >> 8)
end
proc main()
    shift_right()
    shift_left()
    compare()
    middle()
end
;; expect b = $F0, less = 1, w = $3456
;; code shift_right =4 \bLDA _VL
;; code shift_left =4 \bLDA _VL
;; code compare =4 \bLDA _VL
;; code middle =4 \bLDA _VL

;; case address-in-a-long  rule: ADDR-4, EXPR-3
; The bytes above an address are 0; with a constant of 32 bits the sum has 32 bits
word x
long l = $FFFFFFFF
long m, k
byte r1, r2, r3, r4
proc f()
    x = 1
end
proc main()
    l = @x
    r1 = highw(l) == 0 && loww(l) == @x
    m = @f + $10000
    r2 = highw(m) == 1 && loww(m) == @f
    k = $10000 + @f
    r3 = k == m
    x = 5 - @f
    r4 = x + @f == 5
end
;; expect r1 = 1, r2 = 1, r3 = 1, r4 = 1

;; case known-address-in-a-long  rule: ADDR-4, EXPR-3
; The compiler knows the number: the two high bytes are 0 wherever the address goes.
byte place @ $1234
long a, b, c, d
word w = 1
func long given(long x)
    return x
end
func long known()
    return @place
end
proc main()
    a = $FFFFFFFF
    a = @place
    b = given(@place)
    c = known()
    d = loww(a) + w
end
;; expect a = $1234, b = $1234, c = $1234, d = $1235

;; case long-sum-with-a-product-and-an-element  rule: EXPR-1, EXPR-11
; The index of the element is in a register while the bytes are added or compared
long la[4] = {$01020304, $7FFFFFFF, 5, 4000000000}
word w = 1000
long l
byte r1, r2
proc main()
    byte i = 1, b = 200
    l = (w * b) + la[i]                 ; 1000 * 200 = 200000 in 32 bits
    r1 = 0
    if (l * 3) < la[i + 2]
        r1 = 1                          ; ($7FFFFFFF + 200000) * 3 = 2148083647 modulo 2^32
    end
    r2 = (l * 3) > la[i - 1]
end
;; expect l = 2147683647, r1 = 1, r2 = 1

;; case byte-and-word-compared  rule: EXPR-9, EXPR-11
byte b = 200
word w = 456, v = 200
byte r1, r2, r3, r4
proc main()
    r1 = b < w
    r2 = b >= w
    r3 = b == v
    r4 = w < b
end
;; expect r1 = 1, r2 = 0, r3 = 1, r4 = 0

;; case conditions-from-the-last-operation-of-a-function  rule: EXPR-14, ASM-3
; The flags behind a call belong to the instruction in front of RTS, not always to the result
word w
byte r1, r2, r3, r4
func byte half()
    return low(w >> 1)
end
func byte zero() #asm
    LDA #0
    LDX #1
    RTS
end
func byte one() #asm
    LDA #1
    LDX #0
    RTS
end
proc main()
    r1 = 0
    r2 = 0
    r3 = 0
    r4 = 0
    w = 2
    if half()
        r1 = 1
    end
    w = 1
    if half()
        r2 = 1
    end
    if zero()
        r3 = 1
    end
    if one()
        r4 = 1
    end
end
;; expect r1 = 1, r2 = 0, r3 = 0, r4 = 1

;; case negated-and-with-a-constant  rule: EXPR-14
byte a = 0, b = 5
byte r1, r2, r3
proc main()
    r1 = 0
    if !(a && 1)
        r1 = 1
    end
    r2 = !(b && 1)
    r3 = !(b || 0)
end
;; expect r1 = 1, r2 = 0, r3 = 0

;; case constants-of-a-sum-are-one-constant  rule: EXPR-3, EXPR-15, EXPR-20
; The compiler adds them, wherever they stand.
byte b = 7, c = 20, r[12]
word w = 1000, x[5]
long l = 70000, y
proc bytes()
    r[0] = b + 3 - 1
    r[1] = 3 + b + 4
    r[2] = (b + 3) + (c + 4)
    r[3] = b - 3 + c + 3
    r[4] = 10 - (b + 3)
    r[5] = 10 - (3 - b)
    r[6] = -(b - 30)
    r[7] = ~(b - 30)
    r[8] = 1 - ~b
    r[9] = (b + 1) * 10 + 5
    r[10] = (b - 1 << 2) - 5
    r[11] = b - (c - 200) - 100
end
proc words()
    x[0] = w + 100 + b + 200
    x[1] = (w + 5) - 5
    x[2] = w + 300 - b - 300
    x[3] = 1000 - w - 5
    x[4] = (w + 1) * 10 - 10
    y = l + 5 + 70000 - 5
end
proc main()
    bytes()
    words()
end
;; expect r = {9, 14, 34, 27, 0, 14, 23, 22, 9, 85, 19, 87}
;; expect x = {1307, 1000, 993, 65531, 10000}
;; expect y = 140000
;; code bytes <=9 \b(ADC|SBC) #

;; case constants-of-a-sum-keep-the-width-of-the-expression  rule: EXPR-3, EXPR-5, EXPR-6, EXPR-9
; 300 makes it 16 bits wide, also when it is not there any more after b + 300 - 300; 200 + 100 behind a byte does not.
byte b = 10, r[8]
word x[6]
proc main()
    x[0] = b + 200 + 100
    x[1] = b - 200 - 100
    r[0] = b + 200 + 100
    x[2] = (b + 3 - 300) / 2
    x[3] = (b + 200 + 100) / 3
    r[1] = (b + 200 + 100) / 3
    r[2] = b + 200 + 100 == 54
    r[3] = b + 300 - 300 == 10
    r[4] = b + 300 - 290 + 240 > 255
    r[5] = b + 10 + 240 > 200
    r[6] = high((b + 300 - 300) * 30)
    r[7] = high(b * 200 + 256 - 256)
    x[4] = b * 100 * 5
    x[5] = (b + 100) * 10 - 1000
end
;; expect x = {310, 65246, 32624, 103, 5000, 100}
;; expect r = {54, 18, 1, 1, 1, 0, 1, 7}

;; case constants-behind-each-other-are-one-constant  rule: EXPR-1, EXPR-16, EXPR-17
byte b = 219, r[12]
word w = 65000, x[6]
long l = 4000000000, y[2]
proc main()
    r[0] = b / 3 / 5
    r[1] = b % 100 % 20
    r[2] = (b & 240) >> 4
    r[3] = (b >> 4) & 15
    r[4] = (b >> 4) & 7
    r[5] = b & 15 & 6
    r[6] = b ^ 5 ^ 3
    r[7] = b | 1 | 4
    r[8] = b >> 1 >> 2
    r[9] = b * 2 * 3
    r[10] = b >> 1 / 1 >> 7
    r[11] = (b & ~3) & ~8
    x[0] = w / 100 / 7
    x[1] = w / 300 / 300
    x[2] = w >> 3 >> 9
    x[3] = w << 3 << 4
    x[4] = w / 5 >> 3
    x[5] = b * 4 * 100
    y[0] = l / 1000 / 1000
    y[1] = l >> 20 >> 20
end
;; expect r = {14, 19, 13, 13, 5, 2, 221, 223, 27, 34, 0, 208}
;; expect x = {92, 0, 15, 62464, 1625, 22064}
;; expect y = {4000, 0}
;; code main =1 JSR __DIV8
;; code main =1 JSR __MOD8
;; code main =4 JSR __DIV16
;; code main =1 JSR __DIV32

;; case comparison-of-a-sum-with-a-constant  rule: EXPR-3, EXPR-9, EXPR-11
; The constant goes to the other side; b + 250 == 4 is true for b = 10, a sum of bytes has 8 bits.
byte b, k
word w, hits[2] = {0, 0}
byte bs[8] = {7, 10, 16, 250, 255, 0, 13, 246}
long l = $FFFFFFFF
proc main()
    for k = 0 to 8
        b = bs[k]
        w = b + 1000
        check()
    end
end
proc check()
    if b + 3 == 10          ; 7
        hits[0] += 1
    end
    if b + 250 == 4         ; 10
        hits[0] += 10
    end
    if 10 - b == 250        ; 16
        hits[0] += 100
    end
    if ~b == 5              ; 250
        hits[0] += 1000
    end
    if -b != 1              ; all but 255
        hits[0] += 10000
    end
    if (b ^ 9) - 1 == 3     ; 13
        hits[1] += 1
    end
    if b + 300 == 546       ; 246
        hits[1] += 10
    end
    if w - 1000 == 0        ; 0
        hits[1] += 100
    end
    if 2000 - w != 984      ; all but 16
        hits[1] += 1000
    end
    if l + 1 == 0           ; always
        hits[1] += 10000
    end
end
;; expect hits = {5575, 21575}
;; code check =0 \b(SBC|EOR) #

;; case comparison-of-a-quotient-with-a-constant  rule: EXPR-1, EXPR-11
; b / 10 < 3 is b < 30: without a division.
byte bs[8] = {0, 9, 10, 29, 30, 48, 63, 255}
word ws[6] = {0, 299, 300, 64, 65399, 65535}
byte b, k, r[8], s[6]
word w
func byte bytes()
    byte n = 0
    if b / 10 < 3
        n += 1
    end
    if b / 10 >= 3
        n += 2
    end
    if b / 10 == 0
        n += 4
    end
    if b >> 4 == 3
        n += 8
    end
    if b >> 4 != 3
        n += 16
    end
    if b / 10 > 25
        n += 32
    end
    if b / 10 <= 25
        n += 64
    end
    if b / 3 / 5 > 3
        n += 128
    end
    return n
end
func byte words()
    byte n = 0
    if w / 300 < 218
        n += 1
    end
    if w / 300 > 218
        n += 2
    end
    if w / 300 != 0
        n += 4
    end
    if w >> 4 == 4
        n += 8
    end
    if w >> 6 >= 1023
        n += 16
    end
    return n
end
proc main()
    for k = 0 to 8
        b = bs[k]
        r[k] = bytes()
    end
    for k = 0 to 6
        w = ws[k]
        s[k] = words()
    end
end
;; expect r = {85, 85, 81, 81, 82, 74, 202, 210}
;; expect s = {1, 1, 5, 9, 5, 20}
;; code bytes =0 JSR
;; code words =0 JSR

;; case comparison-of-a-quotient-with-one-value  rule: EXPR-1, EXPR-3, EXPR-11
; b / 10 == 3 is b - 30 < 10, b / 10 == 25 is b >= 250, b / 10 == 26 never holds.  b * 3 == 1 holds for 171: 513 has 8 bits.
byte bs[9] = {0, 29, 30, 39, 40, 249, 250, 255, 171}
word ws[6] = {899, 900, 1199, 1200, 65400, 65535}
long ls[4] = {699999, 700000, 700999, 701000}
byte b, k, r[9], s[6], t[4]
word w
func byte bytes()
    byte n = 0
    if b / 10 == 3
        n += 1
    end
    if b / 10 != 3
        n += 2
    end
    if b / 10 == 25
        n += 4
    end
    if b / 10 != 25
        n += 8
    end
    if b / 10 == 26
        n += 16
    end
    if b / 5 == 50
        n += 32
    end
    if b * 3 == 1
        n += 64
    end
    if b * 3 != 3
        n += 128
    end
    return n
end
func byte words()
    return (w / 300 == 3) + (w / 300 == 218) * 2 + (w / 300 != 218) * 4 + (w / 300 == 219) * 8 + (w / 300 != 219) * 16
end
proc main()
    for k = 0 to 9
        b = bs[k]
        r[k] = bytes()
    end
    for k = 0 to 6
        w = ws[k]
        s[k] = words()
    end
    for k = 0 to 4
        t[k] = ls[k] / 1000 == 700
    end
end
;; expect r = {138, 138, 137, 137, 138, 138, 166, 134, 202}
;; expect s = {20, 21, 21, 20, 18, 18}
;; expect t = {0, 1, 1, 0}
;; code bytes =0 JSR
;; code words =0 JSR __DIV
;; code main =0 JSR __DIV

;; case comparison-of-a-quotient-that-is-known  rule: VOL-1, EXPR-24, EXPR-11
; A byte / 10 is never above 25, and nothing is above 65535; what the comparison reads and calls stays.
volatile byte v = 5
word w = 60000
byte calls = 0, r[6] = {0, 0, 0, 0, 0, 0}
func byte next()
    calls += 1
    return calls
end
proc main()
    if v / 10 > 25
        r[0] = 1
    end
    if v / 10 < 26
        r[1] = 1
    end
    if next() / 10 == 26
        r[2] = 1
    end
    if next() / 10 != 26
        r[3] = 1
    end
    r[4] = 65535 >= w >> 1
    r[5] = w / 3 > 65535
end
;; expect r = {0, 1, 0, 1, 1, 0}
;; expect calls = 2
;; code main =2 LD[AXY] _V$
;; code main =2 JSR _NEXT

;; case volatile-value-with-several-constants  rule: VOL-1
; However few constants are left, it is read and written once.
volatile byte v = 5
volatile word vw = 500
byte r[3]
word x
proc main()
    r[0] = v + 3 - 1
    r[1] = v + 1 - 1
    if v + 3 == 8
        r[2] = 1
    end
    v = v + 1 - 1
    x = vw / 10 / 5
    vw = vw + 0
end
;; expect r = {7, 5, 1}
;; expect x = 10
;; expect v = 5
;; expect vw = 500
;; code main =4 LDA _V$
;; code main =1 STA _V$
;; code main =1 STA _VW$

;; case calls-in-sums-and-products-with-constants  rule: EXPR-3, EXPR-24
; A call stays, whatever its value is good for.
byte calls = 0, r[4]
word w
func byte next()
    calls += 1
    return calls * 10
end
proc main()
    r[0] = next() + 5 - 5
    r[1] = (next() & 0) + 3
    r[2] = 100 - (next() - 5)
    r[3] = next() * 0
    w = next() / 5 / 60
end
;; expect calls = 5
;; expect r = {10, 3, 75, 0}
;; expect w = 0

;; case whole-pages-are-added-to-the-high-byte  rule: EXPR-3, EXPR-15
byte i = 3, j = 250
word w = 1000, x[7]
proc main()
    x[0] = i * 256 + j
    x[1] = i * 256 + j + 10
    x[2] = w + 512
    x[3] = w - 256
    x[4] = w - 255
    x[5] = j + 6 + i * 256
    x[6] = w + j * 256
end
;; expect x = {1018, 1028, 1512, 744, 745, 1024, 65000}
;; code main =0 JSR

;; case negation-and-products-with-negative-constants  rule: EXPR-1, EXPR-7, EXPR-15
; -x is computed as 0 - x, x * -3 as 0 - x * 3, a + x * -3 as a - x * 3.  In a WORD the divisor -2 is 65534.
byte b = 7, c = 200, r[8]
word w = 1000, v = 5, u = 65535, x[14]
long l = 100000, m = 3, y[5]
proc main()
    r[0] = b * -3
    r[1] = b * 255
    r[2] = b * -128
    r[3] = b * 192
    r[4] = c + b * -5
    r[5] = 3 - b * -6
    r[6] = -b - c
    r[7] = b * -3 - (b ^ c)
    x[0] = c * -3
    x[1] = w * -15
    x[2] = v * $8000
    x[3] = w + c * -4
    x[4] = w * -3 * 100
    x[5] = (v + 8) * -4
    x[6] = 1 - v * -200
    x[7] = -v * 5
    x[8] = w * -1
    x[9] = u / -2 / -3
    x[10] = u / -2
    x[11] = -w - v
    x[12] = w - -v * 3
    x[13] = w * -3 - (w ^ v)
    y[0] = l + m * -5
    y[1] = 5 - m * 3
    y[2] = l - m * 3
    y[3] = 1000000 / (m + l)
    y[4] = (l + m) * 5
    b = -b
    w = -w
    l = -l
end
;; expect r = {235, 249, 128, 64, 165, 45, 49, 28}
;; expect x = {64936, 50536, 32768, 200, 27680, 65484, 1001, 65511, 64536, 0, 1, 64531, 1015, 61531}
;; expect y = {99985, 4294967292, 99991, 9, 500015}
;; expect b = 249, w = 64536, l = 4294867296
;; code main =0 JSR __NEG32
;; code main =2 JSR __MUL16

;; case constants-inside-of-other-operations  rule: EXPR-1, EXPR-5, EXPR-16
; Every operand is an expression with constants of its own; a constant can also be on the left side.
byte b = 10, c = 3, d = 130, r[13]
word w = $1234, x[4]
proc main()
    r[0] = !(b + 3 + 243)
    r[1] = (b + 3 + 4) | c
    r[2] = c | (b + 3 + 4)
    r[3] = c - (b * 2 * 5)
    r[4] = b * 2 * 5 - c
    r[5] = ~((b | 1) | 4)
    r[6] = (b + 3 + 4) & (c + 5 + 8)
    r[7] = 3 * b * 5
    r[8] = 15 & d & 6
    r[9] = 5 + b == 15
    r[10] = 3 * b == 30
    r[11] = b * 0 * 5
    r[12] = (d & 255) / 10
    x[0] = (w & $FFFF) * 3
    x[1] = ((b & $8000) & 112) - 128
    x[2] = c - (w - b - 1) * 10
    x[3] = (w >> 0) + 1
end
;; expect r = {1, 19, 19, 159, 97, 240, 16, 150, 2, 1, 1, 0, 13}
;; expect x = {13980, 65408, 19049, 4661}

;; case comparisons-of-quotients-at-their-limits  rule: EXPR-1, EXPR-11, EXPR-17
; b / 5 is 51 only for 255, w / 3 is 21845 only for 65535.
byte bs[6] = {0, 1, 200, 201, 254, 255}, r[6], s[10], b, k
word ws[10] = {0, 1, 15, 16, 31, 32, 800, 1023, 1024, 65535}, w
func byte bytes()
    return (b / 5 == 51) + (b / 5 < 51) * 2 + (b >> 1 == 100) * 4 + (b >> 2 == 50) * 8 + (b >> 4 == 0) * 16
end
func byte words()
    byte n = (w >> 1 == 0) + (w >> 4 == 1) * 2 + (w >> 8 == 3) * 4 + (w >> 9 == 1) * 8
    return n + (w >> 1 == 16) * 16 + (w >> 1 < 16) * 32 + (w / 3 == 21845) * 64 + (w / 3 < 21845) * 128
end
proc main()
    for k = 0 to 6
        b = bs[k]
        r[k] = bytes()
    end
    for k = 0 to 10
        w = ws[k]
        s[k] = words()
    end
end
;; expect r = {18, 18, 14, 14, 2, 1}
;; expect s = {161, 161, 160, 162, 162, 144, 140, 140, 128, 64}
;; code bytes =0 JSR
;; code words =0 JSR

;; case volatile-long-with-a-mask-in-a-longer-expression  rule: VOL-1, EXPR-16
; The constant decides two bytes alone; all four are read all the same.
volatile long vl = $12345678
long r1, r2, r3, r4 = 5
byte b = $7F
proc and_right()
    r1 = (vl & $FF00FF) + 1
end
proc and_left()
    r2 = ($FF00FF & vl) + 1
end
proc or_right()
    r3 = (vl | $FF0000FF) + 1
end
proc not_changed()
    vl *= 1
    vl |= 0
end
proc compared()
    if (vl & $FF) == $78
        r4 = 1000 - (vl & b)
    end
end
proc main()
    and_right()
    and_left()
    or_right()
    not_changed()
    compared()
end
;; expect r1 = $340079, r2 = $340079, r3 = $FF345700, r4 = 880, vl = $12345678
;; code and_right =4 \bLDA _VL
;; code and_left =4 \bLDA _VL
;; code or_right =4 \bLDA _VL
;; code not_changed =8 \bLDA _VL
;; code not_changed =8 \bSTA _VL
;; code compared =8 \bLDA _VL

;; case bytes-that-are-known-are-not-computed  rule: EXPR-3, EXPR-9, EXPR-16, EXPR-17
; The bytes above a WORD are 0 in a LONG; a mask gives a comparison fewer bytes; x * 1 and x & $FFFF are x.
byte b = 200, n, a[2] = {7, 9}
word w = $8001, x[6]
long l = $12345603, y[6]
proc shifts()
    y[0] = w >> 1
    y[1] = b >> 3
    y[2] = b >> 9
    y[3] = w >> 9
    y[4] = w << 9
    y[5] = b << 20
end
proc masks()
    x[0] = (w | $FF00) - 1
    x[1] = (w & $FF) - 1
    x[2] = (w | $FF) + 1
    x[3] = (w & $FF00) + 1
    x[4] = (w ^ $FF00) + 1
    x[5] = w | $FFFF
end
proc compared()
    n = ((l & $FF) == 3) + ((l & 255) == b) * 2 + ((l & w) == 1) * 4 + ((l & $FFFF) < w) * 8 + ((w & $FF) > a[0]) * 16
end
proc not_changed()
    w *= 1
    l /= 1
    b &= $FF
    w &= $FFFF
    a[n & 1] += 0
end
proc main()
    shifts()
    masks()
    compared()
    not_changed()
end
;; expect y = {$4000, 25, 0, 64, $1000200, $C800000}
;; expect x = {$FF00, 0, $8100, $8001, $7F02, $FFFF}
;; expect n = 13, w = $8001, l = $12345603, b = 200, a = {7, 9}
;; code compared =0 CMP #\$00
;; code not_changed =0 (LD|ST)

;; case comparisons-that-are-no-equations  rule: EXPR-3, EXPR-7, EXPR-9, EXPR-11
; ~b < 5 is not b < 250: only == and != allow to move ~, -, ^ and * to the other side.  An even factor has no inverse.
byte b = 252, c = 7, d = 86, e = 130, f = 10, n = 0
word w = 65535
proc main()
    if ~b < 5
        n += 1
    end
    if f - c < 5
        n += 2
    end
    if 10 - c < 5
        n += 4
    end
    if c ^ 5 < 3
        n += 8
    end
    if d * 3 < 9
        n += 16
    end
    if e * 6 == 12
        n += 32
    end
    if w / -3 == 1
        n += 64
    end
    if 100 / f == 10
        n += 128
    end
end
;; expect n = 255

;; case constants-that-must-not-be-combined  rule: EXPR-1, EXPR-3, EXPR-8, EXPR-16
; b & $FFFF has 16 bits, although all bits of b stay; the remainder by 30 is not that of the remainder by 100.
byte b = 200, c = 255, d = 50, r[5]
word w = 65535, x[4]
proc main()
    r[0] = b & 127
    r[1] = 195 % (b / 2) % 30
    r[2] = (b & $FFFF) + 100 > 255
    r[3] = ((b & $FFF0) >> 4) * 100 > 255
    r[4] = ~(b + 3) > 100
    x[0] = w & $7FFF
    x[1] = (c + 1) & 255
    x[2] = 100 / (d / 5)
    x[3] = (w - 65340) % 100 % 30
end
;; expect r = {72, 5, 1, 1, 0}
;; expect x = {32767, 0, 10, 5}

;; case values-made-of-bytes  rule: EXPR-3, EXPR-16, EXPR-17
; w >> 8, w & $FF00, hi << 8 | lo select or join bytes: nothing is computed.
; (b << 8 | c) >> 8 has 8 bits in a byte: 0, and w + u in a word loses its carry.
word w = $1234, v = $5678, u = $F678, x[12]
long l = $12345678, m = $9ABCDEF0, y[10]
byte b = $AB, c = $CD, r[9]
proc words()
    x[0] = w >> 8
    x[1] = l >> 8
    x[2] = l >> 16
    x[3] = l >> 24
    x[4] = w & $FF00
    x[5] = w << 8
    x[6] = b << 8 | c
    x[7] = b * 256 + c
    x[8] = w << 8 | w >> 8
    x[9] = (w & $FF00) | (v & $FF)
    x[10] = (w & $FF) ^ $FF00
    x[11] = (b << 8) + (l >> 24)
end
proc longs()
    y[0] = l << 8
    y[1] = l << 8 | b
    y[2] = l << 16 | w
    y[3] = l >> 8
    y[4] = (l & $FFFF) | (m & $FFFF0000)
    y[5] = w << 16
    y[6] = b << 24 | w
    y[7] = l & $FF00FF
    y[8] = l >> 24 | l << 24
end
proc bytes()
    r[0] = w >> 8
    r[1] = l >> 16
    r[2] = l >> 24
    r[3] = (w & $FF00) >> 8
    r[4] = high(w << 8)
    r[5] = low(l >> 8)
    r[6] = (b << 8 | c) >> 8
    r[8] = (l >> 8) & $FF
end
proc main()
    words()
    longs()
    bytes()
    y[9] = (w + u) >> 8
    r[7] = (w + u) >> 8
end
;; expect x = {$12, $3456, $1234, $12, $1200, $3400, $ABCD, $ABCD, $3412, $1278, $FF34, $AB12}
;; expect y = {$34567800, $345678AB, $56781234, $123456, $9ABC5678, $12340000, $AB001234, $340078, $78000012, $108}
;; expect r = {$12, $34, $12, $12, $34, $56, 0, 8, $56}
;; code words =0 \b(ASL|LSR|ROL|ROR|ADC|ORA|AND|EOR|JSR)\b
;; code longs =0 \b(ASL|LSR|ROL|ROR|ADC|ORA|AND|EOR|JSR)\b
;; code bytes =0 \b(ASL|LSR|ROL|ROR|ADC|ORA|AND|EOR|JSR)\b

;; case bytes-that-move-inside-of-their-variable  rule: EXPR-3, EXPR-16, EXPR-17, UNION-1
; A byte is read before it is overwritten: from below, from above or (rotations) with a copy.
struct Behind
    byte first
    long v
end
union Bytes
    long l
    byte b[4]
    word w[2]
    Behind s
end
long l = $12345678, r[4], la[3] = {$11223344, $55667788, $99AABBCC}
word w = $1234, s[3], wa[3] = {$1122, $3344, $5566}
byte b = $AB, c = $CD, i = 1, j = 1, k = 2
word wq[3] = {1, $1234, 2}
word ^pw
long ^pl, ^pq
long lq[3]
Bytes u, x
long t[5]
proc main()
    l = l << 8 | b
    r[0] = l
    l = l >> 8 | l << 24
    r[1] = l
    l = (l & $FF00FF) << 8 | (l & $FF00FF00) >> 8
    r[2] = l
    l = l << 16 | l >> 16
    r[3] = l
    w = w << 8 | w >> 8
    s[0] = w
    w = w >> 8
    s[1] = w
    w = w << 8 | b
    s[2] = w
    la[i] = la[i] << 8 | b
    la[j] = la[i] << 8 | c
    la[k] = la[k] >> 16
    la[0] = la[i] >> 8 | la[0] << 24
    wa[i] = wa[j] << 8 | wa[i] >> 8
    wa[k] = wa[k] << 8 | b
    u.l = $12345678
    u.w[0] = u.w[1] << 8 | u.b[0]
    t[0] = u.l
    u.w[1] = u.l >> 8
    t[1] = u.l
    u.l = u.w[0] << 16 | u.w[1]
    t[2] = u.l
    u.s.v = u.l << 8 | b
    t[3] = u.s.v
    x = u
    x.w[1] = x.l << 8 | (l << 16 | x.s.v)       ; only the two low bytes of the value are bytes in memory
    t[4] = x.l
    u.l = u.s.v >> 8
    pw = @wq[1]
    pw^ = wq[i] << 8                            ; both are the same place
    wq[2] = pw^
    wq[i] = pw^ << 8 | b
    wq[0] = pw^
    pl = @l
    pq = @l
    pl^ = l << 8 | c
    lq[0] = l
    l = pl^ >> 8 | pl^ << 24
    lq[1] = l
    pl^ = pq^ << 16 | w
    lq[2] = l
end
;; expect r = {$345678AB, $AB345678, $34AB7856, $785634AB}, s = {$3412, $34, $34AB}
;; expect la = {$447788AB, $7788ABCD, $99AA}, wa = {$1122, $4433, $66AB}
;; expect t = {$12343478, $34343478, $34783434, $783434AB, $34ABAB34}
;; expect wq = {$AB, $AB, $3400}, lq = {$5634ABCD, $CD5634AB, $34AB34AB}

;; case masks-in-conditions  rule: EXPR-9, EXPR-11, EXPR-14, EXPR-16
; Only the bytes that the mask leaves are looked at; the other ones do not matter.  With a bit outside of the mask the comparison is never true.
word w = $8234, v = $7D0F, n = 0, zero = 0
long l = $12345678, m = $10000000
byte b = $34, c = 0
word a[2] = {$0100, $00FF}
byte i = 1
proc found(word bit)
    n |= bit
end
proc main()
    if w & $8000
        found(1)
    end
    if !(w & $0D00)
        found(2)
    end
    if (w & $FF0) == $230
        found(4)
    end
    if (l & $FF0000) == $340000
        found(8)
    end
    if (l & $F0F0F0F0) != $10305070
        found($10)
    end
    if l & m
        found($20)
    end
    if (w & v) == 4
        found($40)
    end
    if (w & v) != 4 || (a[i] & $FF00) || (a[0] & a[1]) || (zero & $FFFF)
        found($80)
    end
    if (w & b) == b && (l & w) == $234 - 4
        found($100)
    end
    if (w & 4) == 1 || (w & $FF00) == $8234 || (w | 1) == $8234 || (b & c) == 1
        found($200)
    end
    if (w & 4) != 1 && (w | 1) != $8234
        found($400)
    end
    while w & $FF00
        w -= $100
    end
    if (l & $FF) >= b && (l & $FF) < $79
        found($800)
    end
end
;; expect w = $34, n = $D6F

;; case bytes-of-volatile-values  rule: VOL-1, VOL-2, VOL-7
; v >> 8 is computed from all bytes of v; only high(v), highw(v) … read less.  Every byte is read once.
volatile word vw = $1234
volatile long vl = $12345678
byte b = $AB, r[6]
word x[5]
long y[2]
volatile word ^p
proc word_shifted()
    x[0] = vw >> 8
end
proc word_masked()
    x[1] = vw & $FF00
end
proc word_moved()
    x[2] = vw << 8 | b
end
proc word_tested()
    if vw & $1000
        r[0] = 1
    end
end
proc word_compared()
    if (vw & $FF) == $34
        r[1] = 1
    end
end
proc long_shifted()
    x[3] = vl >> 16
end
proc long_joined()
    y[0] = vl << 8 | b
end
proc part_of_a_part()
    r[2] = low(vl >> 8)
end
proc parts()
    r[3] = high(vw)
    x[4] = highw(vl)
end
proc pointed()
    r[4] = p^ >> 8
end
proc moved_in_place()
    vl = vl << 8
end
proc main()
    p = @vw
    word_shifted()
    word_masked()
    word_moved()
    word_tested()
    word_compared()
    long_shifted()
    long_joined()
    part_of_a_part()
    parts()
    pointed()
    r[5] = 5
    moved_in_place()
    y[1] = vl
end
;; expect x = {$12, $1200, $34AB, $1234, $1234}, y = {$345678AB, $34567800}, r = {1, 1, $56, $12, $12, 5}
;; code word_shifted =2 \bLD[AXY] _VW
;; code word_masked =2 \bLD[AXY] _VW
;; code word_moved =2 \bLD[AXY] _VW
;; code word_tested =2 \bLD[AXY] _VW
;; code word_compared =2 \bLD[AXY] _VW
;; code long_shifted =4 \bLD[AXY] _VL
;; code long_joined =4 \bLD[AXY] _VL
;; code part_of_a_part =4 \bLD[AXY] _VL
;; code parts =1 \bLD[AXY] _VW\+1
;; code parts =2 \bLD[AXY] _VL\+[23]
;; code pointed =2 \bLDA \(\w+\)
;; code moved_in_place =4 \bLD[AXY] _VL
;; code moved_in_place =4 \bST[AXYZ] _VL

;; case bytes-of-elements-and-of-data-behind-pointers  rule: ARR-7, PTR-7, EXPR-3, EXPR-16, EXPR-17
; as values, operands, indices and arguments; an index with a call is evaluated once
struct Node
    word w
    long l
    Node ^next
end
word a[4] = {$1122, $3344, $5566, $7788}
long la[3] = {$12345678, $9ABCDEF0, $00010203}
byte bytes[300], b = $AB, i = 1, calls = 0
Node n[2] = {{$0102, $03040506, 0}, {$1112, $13141516, 0}}
Node ^p
word ^pw
long ^pl
word x[14]
long y[7]
word large[200]
word k = 150
func byte next()
    calls += 1
    return calls
end
func word swapped(word v)
    return v << 8 | v >> 8
end
func long wide(long v)
    return v >> 8
end
proc main()
    p = @n[1]
    pw = @a[2]
    pl = @la[0]
    bytes[$13] = 3
    bytes[$112] = 4
    bytes[$78] = 5
    large[k] = $C1C2
    x[0] = a[i] >> 8
    x[1] = a[i + 1] << 8 | a[i]
    x[2] = a[next()] >> 8
    x[3] = a[next()] << 8 | b
    x[4] = p^.w >> 8
    x[5] = pw^ & $FF00
    x[6] = pw^ << 8 | pl^ >> 24
    x[7] = bytes[a[0] >> 8 | $02] + bytes[loww(la[0] >> 16) >> 8 | $110 + 2] * 256
    x[8] = bytes[loww(la[0]) & $FF]
    x[9] = swapped(a[i] >> 8)
    x[10] = swapped(b << 8 | i)
    x[11] = large[k] >> 8
    x[12] = p^.l >> 16
    x[13] = (a[i] >> 8) + (p^.l >> 24)
    y[0] = p^.l << 8 | p^.w >> 8
    y[1] = la[i] >> 8
    y[2] = wide(la[i] << 8)
    y[3] = pl^ & $FFFF0000
    pl^ = pl^ << 8 | b
    y[4] = la[0]
    p^.w = p^.w >> 8
    p^.next = p
    p^.next^.l = p^.next^.l << 16 | p^.w
    large[k] = large[k] << 8 | large[k] >> 8
    y[5] = p^.l
    y[6] = large[k] + (p^.w << 16)
end
;; expect x = {$33, $7744, $33, $66AB, $11, $5500, $6612, $403, 5, $3300, $1AB, $C1, $1314, $46}, calls = 2
;; expect y = {$14151611, $9ABCDE, $BCDEF0, $12340000, $345678AB, $15160011, $11C2C1}

;; case bytes-of-elements-in-loops  rule: FOR-6, ARR-7, EXPR-3, EXPR-16, EXPR-17
; with hidden pointers and with an index in a register
word big[200], small[4] = {$1234, $5678, $9ABC, $DEF0}
long wide[70], s = 0, t = 0, ends[2]
byte lo[4], hi[4], i, n = 0
word j, x[4], u = 0
proc main()
    for i = 0 to 4
        hi[i] = small[i] >> 8
        lo[i] = small[i] & $FF
        if small[i] & $8000
            n += 1
        end
    end
    for i = 0 to 4
        x[i] = lo[i] << 8 | hi[i]
        small[i] = small[i] << 8 | small[i] >> 8
    end
    for j = 0 to 200
        big[j] = j * 256 + 200 - j
    end
    for j = 0 to 200
        s += big[j] >> 8
        t += big[j] & $FF
        big[j] = big[j] << 8 | big[j] >> 8
        if (big[j] & $FF) == 7
            u += j
        end
    end
    for j = 0 to 70
        wide[j] = big[j] << 16 | j
    end
    for j = 1 to 70
        wide[j - 1] = wide[j] >> 16
        wide[j] = wide[j] << 8 | n
    end
    ends[0] = wide[68]
    ends[1] = wide[69]
end
;; expect hi = {$12, $56, $9A, $DE}, lo = {$34, $78, $BC, $F0}, n = 2, x = {$3412, $7856, $BC9A, $F0DE}
;; expect small = {$3412, $7856, $BC9A, $F0DE}, s = 19900, t = 20100, u = 7
;; expect big = {word $C800, $C701, $C602, $C503, ...}, wide = {long $C701, $C602, $C503, ...}, ends = {$8345, $45004502}

;; case shifts-of-the-bytes-that-matter  rule: EXPR-3, EXPR-16, EXPR-17
; The count, the mask and the target say which bytes of a value are needed.  A sum below / % >> needs the carry in the width of the
; statement: (w + u) >> 9 is 8 in 16 bits, $88 in 32 bits.
word w = $F234, u = $1F78, x[8]
long l = $12345678, y[6]
byte b = $AB, r[9], n = 0
proc bytes()
    r[0] = l >> 20
    r[1] = (l >> 9) & 7
    r[2] = (w >> 4) & $F
    r[3] = (l + l) >> 3
    r[4] = w % 10 + 48
    r[5] = w / 1000 + 1
    r[6] = (w + u) >> 9
    r[7] = ((w + u) >> 9) + low(l)
    r[8] = ((w + u) >> 9) + l
end
proc words()
    x[0] = (l >> 20) + 3
    x[1] = (l >> 9) & $7F
    x[2] = l >> 28
    x[3] = ((w + u) >> 9) & $F
    x[4] = (l >> 5) & $1FF
    x[5] = (l * 3) >> 12
end
proc shifted()
    n += (l >> 9) & 7
    if (l >> 5) & 1
        n += 10
    end
    switch (w >> 4) & 15
        case 3
            n += 100
            break
        default
            n = 0
    end
end
proc main()
    bytes()
    words()
    shifted()
    y[0] = ((w + u) >> 9) & $FF
    y[1] = (l >> 9) + w
    y[2] = w / 10 + l
    y[3] = (l >> 17) & $FF
    x[6] = (l >> 8) * 3
    x[7] = (l / 1000) * 2 + (l >> 9) * 5
    y[4] = 255 - (b + $FFFFFFFF)
    y[5] = b ^ $FFFFFFFF ^ -1
end
;; expect r = {$23, 3, 3, $9E, $34, $3F, 8, $80, 0}
;; expect x = {$126, $2B, 1, 8, $B3, $69D0, $9D02, $D4ED}
;; expect y = {$88, $A0C5F, $12346EB0, $1A, $55, $AB}, n = 113
;; code shifted =0 (MATH0|TMP0)

;; case volatile-value-with-a-shift-and-a-mask  rule: VOL-1
; All bytes are read, also when the count and the mask need only one of them.
volatile word vw = $1234
volatile long vl = $12345678
byte r[4]
proc of_a_word()
    r[0] = (vw >> 4) & $F
end
proc of_a_long()
    r[1] = (vl >> 9) & 7
end
proc one_byte()
    r[2] = vl >> 20
end
proc part()
    r[3] = (low(vw) >> 4) & 3
end
proc main()
    of_a_word()
    of_a_long()
    one_byte()
    part()
end
;; expect r = {3, 3, $23, 3}
;; code of_a_word =2 \bLD[AXY] _VW
;; code of_a_long =4 \bLD[AXY] _VL
;; code one_byte =4 \bLD[AXY] _VL
;; code part =1 \bLD[AXY] _VW

;; case comparisons-with-constants-that-no-value-reaches  rule: EXPR-6, EXPR-9, EXPR-11, VOL-1
; b < 300 is always true and b == 300 never; the calls and the volatile variables of such a comparison stay.
byte b = 200, calls = 0
word w = 60000, n = 0
long l = 100000
volatile byte v = 3
proc found(word bit)
    n |= bit
end
func byte called()
    calls += 1
    return 44
end
proc never()
    if b == 300 || b > 300 || b >= 300 || w == 100000 || w >= 65536 || (w >> 8) == 300 || (l >> 16) == $12345
        found(1)
    end
    if called() == 300
        found(2)
    end
end
proc always()
    if b != 300 && b < 300 && b <= 300 && w != 100000 && w < 65536 && (w >> 8) < 256 && (l >> 24) < 300
        found(4)
    end
    if called() != 300
        found(8)
    end
    if called() < 300 && b == 200 && 300 > b && 300 != b
        found(16)
    end
end
proc read_anyway()
    if v < 300
        found(32)
    end
end
proc main()
    never()
    always()
    read_anyway()
end
;; expect n = 60, calls = 3
;; code read_anyway =1 \bLD[AXY] _V

;; case values-below-multiples-of-256  rule: EXPR-9, EXPR-11
; w < $300: only the high byte is compared.
word ws[6] = {0, 255, 256, $2FF, $300, $FFFF}
long ls[6] = {0, $FFFF, $10000, $2FFFF, $30000, $FFFFFFFF}
byte r[6], i
word w
long l
proc main()
    for i = 0 to 6
        w = ws[i]
        l = ls[i]
        r[i] = 0
        if w < 256
            r[i] = 1
        end
        if w >= $300
            r[i] += 2
        end
        if w > $2FF
            r[i] += 4
        end
        if l < 65536
            r[i] += 8
        end
        if l >= $30000
            r[i] += 16
        end
        if ls[i] <= $FFFF
            r[i] += 32
        end
        if ws[i] >= $100 && (l >> 8) < $300
            r[i] += 64
        end
        if l < $1000000
            r[i] += 128
        end
    end
end
;; expect r = {169, 169, 192, 192, 150, 22}

;; case count-of-a-shift-that-needs-a-carry  rule: EXPR-3, EXPR-8, EXPR-17
; b + c is 257 in 16 bits: the shift gives 0.  In 8 bits it is 1.
byte b = 200, c = 57, r[4]
word w = $F234, x[2]
proc main()
    r[0] = (b >> (b + c)) - w
    r[1] = b >> (b + c)
    r[2] = (b << (b + c)) + low(w)
    r[3] = c * ((~256 << 255) - 995) + c
    x[0] = (b >> (b + c)) - w
    x[1] = (w >> (b + c)) | b
end
;; expect r = {204, 100, 196, 174}, x = {3532, 200}

;; case upper-bytes-of-a-long-that-overlap-their-target  rule: UNION-1, EXPR-17
; v is at offset 1: its bytes 2 and 3 are the bytes 3 and 4 of the union, w[2] are 4 and 5.
struct Odd
    byte first
    long v
end
union Overlap
    byte b[6]
    word w[3]
    Odd s
end
Overlap p, q, r, t
byte i = 2, k
byte rp[6], rq[6], rr[6], rt[6]
proc set(Overlap ^u)
    u^.w[0] = $2211
    u^.w[1] = $4433
    u^.w[2] = $6655
end
proc main()
    set(@p)
    set(@q)
    set(@r)
    set(@t)
    p.w[2] = p.s.v >> 16            ; 44 55 into the bytes 4 and 5
    q.w[1] = q.s.v >> 16            ; 44 55 into the bytes 2 and 3
    r.w[i] = r.s.v >> 16
    t.s.v = t.s.v >> 8
    for k = 0 to 6
        rp[k] = p.b[k]
        rq[k] = q.b[k]
        rr[k] = r.b[k]
        rt[k] = t.b[k]
    end
end
;; expect rp = {$11, $22, $33, $44, $44, $55}
;; expect rq = {$11, $22, $44, $55, $55, $66}
;; expect rr = {$11, $22, $33, $44, $44, $55}
;; expect rt = {$11, $33, $44, $55, $00, $66}

;; case bytes-of-constants-that-are-joined  rule: EXPR-4, EXPR-16
; $34 | $11 is $35, $12 | $22 is $32, & $1F and $2A leave $15 and $22, ^ $0F0F gives $1A and $2D.
word w = $5678
long l
proc main()
    l = (((w << 16 ^ $1234) | $2211) & $FFFF2A1F) ^ $0F0F
end
;; expect l = $56782D1A

;; case width-of-an-operand-with-a-constant  rule: EXPR-1, EXPR-5
; w % 257 can be 256, the other ones have 8 bits.  A comparison and ! have a width of their own.
word w = 513, v[8] = {0, 0, 0, 0, 0, 0, 0, 9}
byte b = 200, c = 100, z = 0
long m = $123456C8
proc main()
    v[0] = (w % 257) / 3
    v[1] = (w % 255) * b
    v[2] = w / ((m & $FF) >> 1)             ; 513 / 100
    v[3] = w + !((b + c) >> 3)
    v[4] = w + ((b + c) >> 3 == 5)          ; (44 / 8 is 5 in 8 bits)
    b = w + !((b + c) >> 3)
    c = w + ((c + 200) >> 3 == 5)
    v[5] = b
    v[6] = c
    if z
        v[7] = (w % (100 / -300)) + 1       ; a division by 0 that never runs
    end
end
;; expect v = {85, 600, 5, 513, 514, 1, 2, 9}

;; case value-made-of-seven-operations  rule: EXPR-4, EXPR-17
byte a = 1, b = 2, c = 3, d = 4
long l, m
proc main()
    l = ((a << 8 | b) << 8 | c) << 8 | d & $FF
    m = d & $FF | (c | (b | a << 8) << 8) << 8
end
;; expect l = $01020304
;; expect m = $01020304
;; code MAIN =0 MATH

;; case part-of-a-part  rule: FN-1, FN-4, FN-5
; Nothing is left behind the bytes of the inner part.
long l = $12345678, u
word w = $ABCD, v
byte b
proc main()
    v = highw(l & $FFFF)
    b = 5 | low(w) >> 8
    u = low(w) >> 8
end
;; expect v = 0, b = 5, u = 0
;; code MAIN =0 LDA _[LW]

;; case two-values-with-an-index-in-one-word  rule: EXPR-4, EXPR-16
word wa[3] = {$1122, $3344, $5566}, wb[3] = {$7788, $99AA, $BBCC}, r[3]
byte b = 1, c = 2
proc main()
    r[0] = wa[b] & $FF00 | wb[c] & $FF
    r[1] = b << 8 | wb[c] & $FF
    r[2] = wa[b] & $FF00 | c
end
;; expect r = {$33CC, $01CC, $3302}

;; case constants-with-bytes-that-are-0  rule: EXPR-3, EXPR-9
byte b = 9, r[3]
word w
long l = $12345678, m = $FF34FF78
proc main()
    w = b + 512
    r[0] = 2
    if b >> 8
        r[0] = 1
    end
    r[1] = (l & $FF00FF) == (m & $FF00FF)
    r[2] = (l & $FF00FF) == (m & $FF00FE)
end
;; expect w = 521
;; expect r = {2, 1, 1}

;; case whole-pages-added-to-a-word  rule: EXPR-3
word w = $1234, r[4]
func word same(word x)
    return x
end
byte ^p, ^q
byte big[4]
proc main()
    r[0] = same(w + $600)
    r[1] = same(w + $700)
    r[2] = same(w - $600)
    p = @big[0]
    q = p + $600
    r[3] = q - p
end
;; expect r = {$1834, $1934, $0C34, $600}

;; case products-with-small-negative-constants  rule: EXPR-3
byte b = 7, r[4]
word w = 700, v[4]
proc main()
    r[0] = b * 254
    r[1] = b * 253
    r[2] = b * 255
    r[3] = b * 247
    v[0] = w * 65534
    v[1] = w * 65533
    v[2] = w * 65535
    v[3] = w * 65529
end
;; expect r = {242, 235, 249, 193}
;; expect v = {64136, 63436, 64836, 60636}

;; case mask-of-a-value-made-of-bytes  rule: EXPR-9, EXPR-16
word w = $12, v = $21
long m = $99991234
byte r[2]
proc main()
    r[0] = ((w << 8 | $FF) & m) == $1234
    r[1] = ((v << 8 | $FF) & m) == $1234
end
;; expect r = {1, 0}

;; case target-with-the-same-text-as-its-value-that-calls  rule: EXPR-22
byte n = 0, a[3] = {1, 2, 3}
func byte next()
    n += 1
    return n
end
proc main()
    a[next() & 1] = a[next() & 1]
end
;; expect n = 2

;; case low-byte-into-a-value-that-overlaps  rule: UNION-1
; Only the first byte of l is read: the bytes can be stored one after the other.
struct Behind
    byte first
    long v
end
union Overlap
    long l
    Behind s
end
Overlap u = {$11223344}, x = {$11223344}
long r[2]
byte s[2]
proc main()
    u.s.v = u.l & $FF
    x.s.v = x.l & $FFFF
    r[0] = u.s.v
    r[1] = x.s.v
    s[0] = u.s.first
    s[1] = x.s.first
end
;; expect r = {$44, $3344}
;; expect s = {$44, $44}

;; case all-of-a-value-shifted-out-of-an-element  rule: EXPR-17
long la[3] = {1, 2, 3}
word w = $FFFF
byte c = 1
proc main()
    la[c] = (w / 256 & 100) >> 33
end
;; expect la = {1, 0, 3}

;; case difference-of-addresses-as-a-long-argument  rule: PTR-4, EXPR-3
word wa[5]
long r[2], l = 10
func long next(long x)
    return x + 1
end
proc main()
    r[0] = next(@wa[3] - @wa[0] - 4)
    r[1] = l * (@wa[4] - @wa[1] - 1)
end
;; expect r = {0, 20}

;; case comparison-with-constants-that-cannot-move  rule: EXPR-1, EXPR-4, EXPR-11
; (b ^ 5) < 10 and (b & 4) < 1 say nothing about b alone, (b | 1) == 3 holds for 2 and 3; w / -3 divides by 65533.
byte bs[6] = {0, 2, 3, 8, 15, 132}, r[6], s[3], b, k
word w = 65533, v = 65000
proc main()
    for k = 0 to 6
        b = bs[k]
        r[k] = check()
    end
    s[0] = w / -3 == 0
    s[1] = v / -3 == 0
    s[2] = w / -3 == 1
end
func byte check()
    byte n = 0
    if (b ^ 5) < 10         ; 5, 7, 6, 13, 10, 129
        n += 1
    end
    if (b & 4) < 1          ; 0, 0, 0, 0, 4, 4
        n += 2
    end
    if (b | 1) == 3         ; 1, 3, 3, 9, 15, 133
        n += 4
    end
    if (b | 64) >= 100      ; 64, 66, 67, 72, 79, 196
        n += 8
    end
    return n
end
;; expect r = {3, 7, 7, 2, 0, 8}
;; expect s = {0, 1, 1}

;; case low-bytes-of-a-value-that-is-shifted-and-masked  rule: EXPR-3, EXPR-16, EXPR-17
; Only the bits that the mask leaves are computed: -1 leaves all of them, 300 one of the second byte, too.
byte b = 200, c = 100
word w = 1000, x[4]
long l = $10470, m = 70099, y[6]
proc main()
    x[0] = ((w + 7) >> 8) & -1          ; 1007 / 256
    x[1] = ((w | $80000000) >> 1) & 4   ; 500 & 4
    x[2] = ((l ^ 256) >> 8) & 5         ; $105 & 5
    x[3] = (b & 128) & 257
    y[0] = ((l + 5) >> 3) & 7           ; $10475 / 8 = $208E
    y[1] = ((m % 100) >> 4) & 300       ; 99 / 16
    y[2] = ((b + c) >> 1) & 127         ; 150 & 127
    y[3] = ((w - 2000) >> 4) & $FFF     ; $FC18 / 16
    y[4] = ((127 * (w >> 2)) >> 8) & 6  ; 31750 / 256 = 124
    y[5] = b * (~0 << 32) + 5           ; the shifted constant has no bit in 32 bits
end
;; expect x = {3, 4, 5, 0}
;; expect y = {6, 4, 22, $FC1, 4, 5}

;; case sixteen-values-waiting  rule: PROG-8
; 16 times "waits for the difference behind it" is allowed.
word w = 60000, u = 700, v
byte b = 5
proc main()
    v = u - (w - (u - (w - (u - (w - (u - (w - (u - (w - (u - (w - (u - (w - (u - (w - (u - b))))))))))))))))
end
;; expect v = 50583

;; case too-many-values-waiting-behind-a-complement  rule: PROG-8
; ~(...) has no operand of its own that waits, but the values in it count.
word w = 1, u = 1
word v
proc main()
    v = w - ~(w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u) + u))
end
;; error 5:5: Expression too complex: 17 values wait for the right operand at the same time, the limit is 16. Store a part of it in a variable.

;; case low-bytes-of-a-shifted-sum  rule: EXPR-3, EXPR-5, EXPR-17
; 65000 + 700 is 164 in 16 bits, the half of it 82: a mask with ones in all bits does not bring the carry back.
word w = 65000, u = 700
byte b, r = 0
proc main()
    if (((w + u) >> 1) & $FFFF) == 82
        r = 1
    end
    b = ((w & $F0) >> 2) & 15
end
;; expect r = 1, b = 8

;; case word-shifted-out-as-a-condition  rule: EXPR-5, EXPR-17
word w = 65000, u = 700, s
byte b = 7, r = 2
proc main()
    if w << 16
        r = 1
    end
    s = (b << 8) + u
end
;; expect r = 2, s = 2492

;; case comparison-and-size-as-constants-of-a-sum  rule: EXPR-8, CONST-1
struct pair
  long a
  word c
end
const byte ^SCREEN = $0700
pair t
word w = 700, r[2]
byte i = 3, a[9] = {1, 2, 3, 4, 5, 6, 7, 8, 9}, b
proc main()
    r[0] = w + (SCREEN == $700) + 1
    r[1] = w + sizeof(t) - 1
    b = a[i + low(SCREEN) + 1]
end
;; expect r = {702, 705}, b = 5

;; case steps-of-whole-bytes  rule: ASSIGN-1, EXPR-10
; Only the bytes above the zeros change, with the carry and the borrow into the next ones.
word w = $12F0, u = $0110, v = $FF05
long a = $0001FF80, b = $01FFFF80, c = $FF000001, d = $00010001, e = $02000001, f = $00000001
proc main()
    w += 256
    u -= 512
    v += 256
    a += 256
    b += 65536
    c += $1000000
    d -= 256
    e -= 65536
    f -= $1000000
end
;; expect w = $13F0, u = $FF10, v = 5
;; expect a = $00020080, b = $0200FF80, c = 1, d = $0000FF01, e = $01FF0001, f = $FF000001

;; case steps-of-three-pages  rule: ASSIGN-1
; Three times INC is slower than one addition.
word w = 1000, u = 1000 #zp
proc main()
    w += 768
    u -= 768
end
;; expect w = 1768, u = 232

;; case mask-of-0-behind-a-shift  rule: EXPR-16, EXPR-19
; A comparison is stronger than &: $FFFF == 82 is 0.
word w = 65000, u = 700, r
byte n = 0
proc main()
    r = ((w + u) >> 1) & 0
    if ((w + u) >> 1) & $FFFF == 82
        n = 1
    end
end
;; expect r = 0, n = 0

;; case low-word-of-a-shifted-long-and-a-product-with-208  rule: EXPR-3, EXPR-17
; 208 is 256 - 48: two additions more than for 128 + 64 + 16.
word w
long l = $92345678
byte b = 5, n
proc main()
    w = l << 1
    n = b * 208
end
;; expect w = $ACF0, n = 16

;; case narrow-mask-below-a-shift-and-a-wide-mask  rule: EXPR-16, EXPR-17
; The remainder has 8 bits, although the mask behind the shift has 16; with the mask 15 only the low byte of m matters.
word m = $1235, r[4]
proc main()
    r[0] = ((m % 8) >> 4) & 300
    r[1] = ((m & 127) >> 4) & 300
    r[2] = ((m & $1F0) >> 3) & 300
    r[3] = ((m & $7F0) >> 4) & 15
end
;; expect r = {0, 0, 4, 3}

;; case low-byte-of-a-volatile-value-with-an-operator  rule: FN-4, VOL-1, EXPR-16
; Only the byte that is named is read, without a copy of it.
volatile word v = $1234
volatile long k = $89ABCDEF
long l = $11
word r, s
word ^p = @s
proc main()
    l ^= high(v)
    r = low(k)
    p^ = loww(k)
end
;; expect l = 3, r = $EF, s = $CDEF
;; code * =0 MATH

;; case shift-in-a-loop-whose-result-nobody-reads  rule: PROG-7
; -O1: half is overwritten in every pass and never read; without the shift of A nothing of its value is needed
;; expect n = 49
;; code sums =0 \b(ASL|LSR|ROL|ROR|SBC|ADC)\b
;; only O1, 6502-O1
byte n = 0
word g = 300

proc sums()
    word i, half
    for i = 1 to 50
        half = (i * 3 + g) / 2
        n += 1
    end
end

proc main()
    sums()
end
;; warning 9:13: The value of 'HALF' is never used (declare it with #KEEP when it has to be computed all the same)

;; case long-result-with-an-element-and-a-shifted-value  rule: EXPR-17
; The bytes of both go to the place of the result one after the other: it cannot be a part of them, so the recorded size has no detour
;; expect r = {$03000007, $01050000}
struct S
    byte x
    long m
end

long la[3], r[2]
byte i
S x

func long joined()
    return x.m << 24 | la[i]
end

func long masked()
    return la[i] << 16 & $01FF0000
end

proc main()
    i = 1
    x.m = $12345603
    la[1] = 7
    r[0] = joined()
    la[1] = $77770105
    r[1] = masked()
end
