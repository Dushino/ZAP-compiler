; Expressions: what is defined about the order of evaluation.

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

;; case comparison-of-constants-above-32-bits  rule: EXPR-8, EXPR-11
; Inside of a constant expression the parts are exact; only the result has to fit.
byte r, s
proc main()
    r = (($FFFFFFFF * 100) >> 1) != 0
    s = ($FFFFFFFF * 100) / 100 == $FFFFFFFF
end
;; expect r = 1, s = 1
