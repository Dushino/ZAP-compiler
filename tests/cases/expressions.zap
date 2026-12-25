; Expressions: what is defined about the order of evaluation.

;; case seventeen-values-waiting  rule: PROG-8
word w = 1
word v
proc main()
    v = w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w - (w + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1) + 1)
end
;; error 4:5: Expression too complex: 17 values wait for the right operand at the same time, the limit is 16. Store a part of it in a variable.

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
const word K = 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1 + 1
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
;; error 4:9: LOWW() requires a LONG argument

;; case low-word-of-a-small-constant-as-an-argument  rule: FN-4
; The width of the constant decides: 7 is a byte, also where the value is only passed on.
byte r
func byte first(byte x, word y)
    return x
end
proc main()
    r = first(1, loww(7))
end
;; error 7:18: LOWW() requires a LONG argument

;; case high-word-of-a-small-constant-in-an-initializer  rule: FN-4
word g = highw(1000)
proc main()
end
;; error 1:10: HIGHW() requires a LONG argument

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
;; error 1:12: Modulo by zero in constant expression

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
word w_once, w_part, passed
proc take(long x)
    passed = loww(x)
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
;; expect w_part = 34464, passed = 34465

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
