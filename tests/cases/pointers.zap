; Pointers: arithmetic, distances, pointers in fields.

;; case parenthesis-missing-in-a-target  rule: PTR-7
byte ^p
proc main()
    (p + 1 = 5
end
;; error 3:12: Expected ')', got '='

;; case distance-of-constant-pointers-between-elements  rule: PTR-4
const word ^P = $1000
const word ^Q = $1001
const word D = P - Q
proc main()
end
;; error 3:18: The distance of the two pointers is no whole number of elements

;; case pointer-in-every-place  rule: PTR-1
; the ^ stands between the type and the name: variables, fields, parameters, results; every name of a declaration has its own
struct Node
    byte value
    Node ^next
end
byte data[3] = {7, 8, 9}
Node a, b
byte got1 = 0, got2 = 0, got3 = 0
func byte ^second(byte ^p)
    return p + 1
end
proc main()
    byte ^q
    byte ^r, n
    q = second(@data)
    got1 = q^
    a.next = @b
    b.value = 5
    got2 = a.next^.value
    r = @data
    n = 7
    got3 = r[2] + n
end
;; expect got1 = 8, got2 = 5, got3 = 16

;; case old-form-of-a-local-pointer  rule: PTR-1
proc main()
    ^byte p
end
;; error 2:5: The '^' of a pointer belongs to its name: write 'byte ^p'

;; case old-form-of-a-global-pointer  rule: PTR-1
^byte p
proc main()
end
;; error 1:1: The '^' of a pointer belongs to its name: write 'byte ^p'

;; case old-form-of-a-constant-pointer  rule: PTR-1
const ^word P = $0600
proc main()
end
;; error 1:7: The '^' of a pointer belongs to its name: write 'byte ^p'

;; case old-form-of-a-pointer-field  rule: PTR-1
struct Pair
    byte a
    ^Pair next
end
proc main()
end
;; error 3:5: The '^' of a pointer belongs to its name: write 'byte ^p'

;; case old-form-of-a-pointer-parameter  rule: PTR-1
proc f(^byte p)
end
proc main()
end
;; error 1:8: The '^' of a pointer belongs to its name: write 'byte ^p'

;; case old-form-of-a-pointer-result  rule: PTR-1
func ^byte f()
    return 0
end
proc main()
end
;; error 1:6: The '^' of a pointer belongs to its name: write 'byte ^p'

;; case distance-of-two-arrays  rule: PTR-4, ADDR-1
; Only the linker knows it.
byte first[10], second[300]
byte same, inside
word distance
proc main()
    distance = @second[3] - @first[1]
    same = @first[1] + distance == @second[3]
    inside = @second[200] - @second[10]
end
;; expect same = 1, inside = 190

;; case pointer-field-into-long  rule: EXPR-25
; Pointer arithmetic has 16 bits, whatever the target is.
struct Node
    byte kind
    word ^place
end
word data[4] = {1, 2, 3, 4}
Node node_one = {1, @data[1]}
long wide
byte same, element
proc main()
    wide = node_one.place + 2
    same = LOWW(wide) == @data[3]
    element = HIGHW(wide) == 0
end
;; expect same = 1, element = 1

;; case last-places-of-the-y-register  rule: PTR-15
; p[constant]: the offset of the element reaches and passes 255.
word words[200]
long longs[70]
word ^pw = @words[0]
long ^pl = @longs[0]
word i, got[4]
long wide[3]
proc main()
    for i = 0 to 200
        words[i] = i + 1000
    end
    for i = 0 to 70
        longs[i] = i * 3 + 100000
    end
    got[0] = pw[126]
    got[1] = pw[127]
    got[2] = pw[128]
    got[3] = pw[129]
    wide[0] = pl[62]
    wide[1] = pl[63]
    wide[2] = pl[64]
    pw[127] = 5
    pw[128] = pw[127] + 1
end
;; expect got = {1126, 1127, 1128, 1129}, wide = {100186, 100189, 100192}

;; case low-of-an-array-name  rule: FN-1
; The name of an array is its address, also as an operand.
byte table[4] = {77, 1, 1, 1}
byte one = 1, same
proc main()
    byte sum = one + LOW(table)
    same = sum - 1 == LOW(@table[0])
end
;; expect same = 1

;; case structs-in-an-array-field  rule: STRUCT-14, STRUCT-10
struct Point
    byte x
    byte y
end
struct Shape
    byte count
    Point corners[3]
end
Shape shape_one = {3, {{1, 2}, {3, 4}, {5, 6}}}
Point got, other = {8, 9}
byte i = 2
proc main()
    got = shape_one.corners[i]
    shape_one.corners[i - 1] = other
    shape_one.corners[0] = shape_one.corners[2]
end
;; expect got = {5, 6}, shape_one = {3, 5, 6, 8, 9, 5, 6}

;; case pointer-and-string  rule: PTR-10
byte ^p
proc main()
    if p == "a"
    end
end
;; error 3:10: A string cannot be compared, it is the address of its text (one character is 'A')

;; case byte-and-string  rule: PTR-10
; The characters are compared one by one.
byte key
proc main()
    if key == "a"
    end
end
;; error 4:12: A string cannot be compared, it is the address of its text (one character is 'A')
;; case not-of-a-pointer  rule: PTR-6
byte b
byte ^p = @b
word w
proc main()
    w = ~p
end
;; error 5:9: Operator '~' cannot be used with a pointer

;; case minus-of-a-pointer  rule: PTR-6
word b
word ^p[2]
word w
proc main()
    w = -p[1]
end
;; error 5:9: Operator '-' cannot be used with a pointer

;; case minus-of-an-address  rule: PTR-6
byte b[3]
word w
proc main()
    w = -@b[1]
end
;; error 4:9: Operator '-' cannot be used with a pointer

;; case pointers-as-truth-values  rule: EXPR-14, IF-3
; The address 0 is false, $0100 and $0001 are true.
struct Node
    byte n
    Node ^next
end
Node last = {2, 0}
Node first = {1, @last}
byte ^none = 0
byte ^high = $0100
byte ^low1 = $0001
byte one = 1, zero = 0
byte a[12] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}
func byte ^where(byte k)
    if k
        return $0200
    end
    return 0
end
proc main()
    a[0] = high && low1
    a[1] = none && high
    a[2] = high && none
    a[3] = none || high
    a[4] = none || none
    a[5] = !none && !!low1
    a[6] = one && high
    a[7] = zero || low1
    a[8] = where(1) && !where(0)
    a[9] = first.next && first.next^.next
    a[10] = first.next && first.next^.n == 2
    if none && one || high && one
        a[11] = 1
    end
end
;; expect a = {1, 0, 0, 1, 0, 1, 1, 1, 1, 0, 1, 1}

;; case only-the-first-pointer-is-read  rule: EXPR-22
; The right side reads through the pointer only when it is not 0.
byte calls = 0
byte ^none = 0
func byte count(byte ^p)
    calls += 1
    return 1
end
proc main()
    if none && count(none)
        calls += 10
    end
    while none && count(none)
        calls += 10
    end
    if !none || count(none)
        calls += 100
    end
end
;; expect calls = 100

;; case negative-distance  rule: PTR-4
; As in C: @wa[2] - @wa[5] is -3, also when the pointers are only known at run time.
word wa[6]
long la[4]
word d, e, f
word ^p = @wa[5]
proc main()
    d = @wa[2] - @wa[5]
    e = @la[0] - @la[3]
    f = @wa[1] - p
end
;; expect d = 65533, e = 65533, f = 65532

;; case negative-distance-of-structs  rule: PTR-4
struct Trio
    byte a
    byte b
    byte c
end
Trio t[10]
Trio ^p = @t[7]
Trio ^q = @t[2]
word d, e
proc main()
    d = q - p
    e = p - q
end
;; expect d = 65531, e = 5

;; case number-plus-pointer-and-pointer-minus-number  rule: PTR-3
word wa[4] = {10, 20, 30, 40}
word ^p = @wa[2]
word ^q, ^r
word ahead, behind
proc main()
    q = 1 + p
    r = p - 2
    ahead = q^
    behind = r^
end
;; expect ahead = 40, behind = 10

;; case long-offset-of-a-pointer  rule: PTR-5
byte ^p
long l = 1
word r
proc main()
    r = p + l
end
;; error 5:13: Offset of a pointer must be BYTE or WORD, use LOWW() for a LONG value

;; case pointer-added-to-a-long-variable  rule: PTR-5, ASSIGN-1
byte ^p
long l = 1
proc main()
    l += p
end
;; error 4:5: Offset of a pointer must be BYTE or WORD, use LOWW() for a LONG value

;; case pointer-times-a-long  rule: PTR-6
byte ^p
long l = 1
word r
proc main()
    r = p * l
end
;; error 5:11: Invalid pointer arithmetic

;; case pointers-compared-with-addresses-words-and-zero  rule: PTR-9
; An array name, the result of a function, a word, a constant word and 0 on both sides.
byte arr[3]
byte ^p = @arr
word w
const word START = 0
byte with_array, with_result, with_word, with_constant, zero_left, zero_right
func byte ^first()
    return @arr
end
proc main()
    w = @arr
    with_array = arr == p
    with_result = first() == p
    with_word = p == w
    with_constant = p != START
    zero_left = 0 == p
    zero_right = p == 0
end
;; expect with_array = 1, with_result = 1, with_word = 1, with_constant = 1, zero_left = 0, zero_right = 0

;; case string-on-the-left-of-a-comparison  rule: PTR-10, CHAR-3
byte ^p
byte r
proc main()
    r = "ab" == p
end
;; error 4:14: A string cannot be compared, it is the address of its text (one character is 'A')

;; case pointer-result-indexed  rule: PTR-8
byte arr[3] = {5, 6, 7}
byte r
func byte ^first()
    return @arr
end
proc main()
    r = first()[2]
end
;; expect r = 7

;; case long-index-of-a-pointer  rule: ARR-9, PTR-15
byte ^p
long l = 1
byte r
proc main()
    r = p[l]
end
;; error 5:11: Array index must be BYTE or WORD, use LOWW() for a LONG value


;; case byte-compared-with-a-pointer  rule: PTR-10
byte ^p
byte b
byte r
proc main()
    r = b == p
end
;; error 5:11: Invalid pointer comparison

;; case pointer-compared-with-a-small-number  rule: PTR-10
byte ^p
byte r
proc main()
    r = p == 5
end
;; error 4:11: Invalid pointer comparison

;; case number-and-a-pointer  rule: PTR-6
byte ^p
word r
proc main()
    r = 1 & p
end
;; error 4:11: Bitwise operator requires values

;; case struct-compared-with-a-pointer-to-it  rule: EXPR-12
struct P
    byte x
end
P one
P ^ptr = @one
byte r
proc main()
    r = one == ptr
end
;; error 8:13: Struct comparison requires both operands to be struct values

;; case truth-and-peek-of-a-pointer-to-a-struct  rule: EXPR-14, FN-10
struct P
    byte x
end
P one = {9}
P ^ptr = @one
byte not_null, first
proc main()
    not_null = !ptr
    first = peek(ptr)
end
;; expect not_null = 0, first = 9


;; case constant-pointer-moves-by-elements  rule: PTR-3, PTR-4
; A constant pointer is a pointer: it moves by elements with constants and variables, the distance counts elements.
struct Pt
    byte x
    byte y
    byte z
end
const word ^SCREEN = $0400
const Pt ^PTS = $0500
const word ^ROW2 = SCREEN + 40
word ^q, q2, q3, q4, q5
Pt ^pp
word d, d2
byte i = 3
proc main()
    q = SCREEN + i
    q2 = SCREEN - 2
    q3 = ROW2
    pp = PTS + 2
    q4 = (SCREEN + 1) + 1
    q5 = 2 + SCREEN
    d = ROW2 - SCREEN
    d2 = q - SCREEN
end
;; expect q = $0406, q2 = $03FC, q3 = $0450, pp = $0506, q4 = $0404, q5 = $0404, d = 40, d2 = 3

;; case distance-of-constant-pointers-is-a-constant  rule: CONST-7, PTR-4
; The distance counts elements also where a constant is necessary: a constant, the size of an array, a label of switch.
const word ^LAST = $1006
const word ^FIRST = $1000
const word COUNT = LAST - FIRST, TURNED = FIRST - LAST
byte size, found
word there, back
proc main()
    byte room[LAST - FIRST] = {1, 2, 4}
    size = room[LAST - FIRST - 1] - 1
    there = COUNT
    back = TURNED
    switch size
        case LAST - FIRST
            found = 1
            break
        default
            found = 2
    end
end
;; expect size = 3, there = 3, back = $FFFD, found = 1

;; case data-behind-a-constant-pointer  rule: PTR-3, PTR-7, PTR-15
; The words at $0610 … are reached through a constant pointer, moved and indexed; comparisons see the moved address.
const word ^CELLS = $0610
word ^q = $0612
byte same, other
word a, b
proc main()
    (CELLS + 1)^ = 300
    CELLS[2] = 400
    CELLS^ = 100
    a = CELLS[1] + (CELLS + 2)^
    b = CELLS^
    same = CELLS + 1 == q
    other = CELLS + 2 == q
end
;; expect a = 700, b = 100, same = 1, other = 0
;; writes $0610-$0615

;; case constant-pointers-in-a-list  rule: PTR-3, ADDR-6
const word ^SCREEN = $0400
const word ^ROWS[3] = {SCREEN, SCREEN + 40, SCREEN + 80}
word ^r1, r2
proc main()
    r1 = ROWS[1]
    r2 = ROWS[2]
end
;; expect r1 = $0450, r2 = $04A0

;; case address-binds-after-dereference-index-and-field  rule: ADDR-3
; @p^ is the address of the data behind p: the value of p; @arr[1] and @s.y are the addresses of an element and a field.
struct Pt
    byte x
    byte y
end
byte cells[4] = {1, 2, 3, 4}
Pt s
byte ^p
byte r1, r2, r3
proc main()
    p = @cells[1]
    r1 = @p^ == p
    r2 = @cells[1] == @cells + 1
    r3 = @s.y == @s.x + 1
end
;; expect r1 = 1, r2 = 1, r3 = 1

;; case address-in-a-word-and-in-a-pointer  rule: ADDR-4, PTR-11
byte g = 0
word w
byte ^p
proc main()
    w = @g
    p = w
    p^ = 5
end
;; expect g = 5

;; case addresses-in-constant-data  rule: ADDR-6
; Addresses without a computed index, also moved, are values of constant arrays.
byte a
byte arr[4]
const word ^T[3] = {@a, @arr + 2, @arr[1]}
byte r1, r2, r3
proc main()
    r1 = T[0] == @a
    r2 = T[1] == @arr[2]
    r3 = T[2] == @arr + 1
end
;; expect r1 = 1, r2 = 1, r3 = 1

;; case low-and-high-of-addresses-in-constant-data  rule: ADDR-6
; The bytes of an address are values of a constant array (the reference interpreter does not know addresses as numbers).
byte b
const byte L[2] = {low(@b), high(@b)}
word w
byte r
proc main()
    w = L[1]
    w = w << 8 | L[0]
    r = w == @b
end
;; expect r = 1

;; case address-as-a-scalar-constant  rule: ADDR-7
byte g
const word A = @g
proc main()
end
;; error 2:16: Constant expression required

;; case address-as-the-size-of-an-array  rule: ADDR-7
byte g
byte arr[@g]
proc main()
end
;; error 2:10: Constant expression required

;; case address-as-a-case-label  rule: ADDR-7
byte g
word w
proc main()
    switch w
        case @g
            w = 1
    end
end
;; error 5:14: CASE label must be constant

;; case routine-whose-address-is-used-stays  rule: ADDR-8
; Nobody calls helper, but its address is taken: it stays in the program.
word w
proc helper()
    byte t
    t = 1
end
proc main()
    w = @helper
end
;; code * =1 ^_HELPER:
;; warning 4:10: The value of 'T' is never used (declare it with #KEEP when it has to be computed all the same)

;; case local-variable-hides-a-routine  rule: ADDR-9
proc draw()
end
byte r
proc main()
    byte draw = 0
    byte ^p = @draw
    p^ = 7
    r = draw
end
;; expect r = 7

;; case variables-in-asm-blocks  rule: ADDR-10
byte g
proc main()
    byte loc
    loc = 5
    asm
        LDA _MAIN$LOC
        CLC
        ADC #1
        STA _G
    end
end
;; expect g = 6

;; case data-at-a-computed-address  rule: PTR-7
struct Pt
    byte x
    byte y
end
byte cells[4] = {1, 2, 3, 4}
Pt pts[2] = {{1, 2}, {3, 4}}
byte ^p = @cells
Pt ^ps = @pts
byte r1, r2
proc main()
    (p + 2)^ = 9
    r1 = (p + 2)^ + (p + 3)^
    (ps + 1)^.y = 8
    r2 = (ps + 1)^.x + pts[1].y
end
;; expect cells = {1, 2, 9, 4}, r1 = 13, r2 = 11

;; case postfixes-behind-a-computed-address  rule: PTR-7, LEX-14
; behind (e)^ fields, elements and dereferences go on as behind a name, in expressions and in targets; the ^ at the end
; of the line of r3 is a dereference (found by a random program of check_reference.py)
struct Node
    byte v
    byte ^p
    byte a[3]
    Node ^next
end
byte cell = 40
Node nodes[2] = {{10, @cell, {1, 2, 3}, 0}, {20, @cell, {4, 5, 6}, 0}}
Node ^np = @nodes
byte r1, r2, r3, r4
proc main()
    nodes[0].next = @nodes[1]
    r1 = (np)^.next^.v
    r2 = (np + 1)^.a[2]
    (np)^.next^.a[0] = 9
    (np + 1)^.p^ = 7
    (np)^.a[1] = 8
    r3 = (np)^.p^
    r4 = nodes[1].a[0] + nodes[0].a[1]
end
;; expect r1 = 20, r2 = 6, r3 = 7, r4 = 17, cell = 7

;; case second-caret-behind-a-computed-address-in-front-of-a-minus  rule: EXPR-21, PTR-2
; ^ - behind (e)^ is another dereference, not the exclusive or (found by a random program of check_reference.py)
word wa[2] = {1, 2}
word ^pw = @wa[1]
byte r
proc main()
    r = (pw - 1)^ ^ -1
end
;; error 6:19: Cannot dereference non-pointer

;; case index-changed-through-a-pointer  rule: PTR-2, ARR-7
; The index register with i * 2 is not the right one any more behind the store through p
;; expect n = {21, 23}
word w[4] = {20, 21, 22, 23}
word n[2]
byte i = 1
byte ^p = @i
proc main()
    n[0] = w[i]
    p^ = 3
    n[1] = w[i]
end

;; case exclusive-or-behind-a-computed-address  rule: EXPR-21, LEX-14
word wa[2] = {$1234, 2}
word ^pw = @wa[1]
word r1, r2
proc main()
    r1 = (pw - 1)^ ^ (-1)
    r2 = (pw - 1)^ ^ $FF
end
;; expect r1 = $EDCB, r2 = $12CB

;; case computed-address-as-a-target  rule: PTR-7
byte ^p
proc main()
    (p + 1) = 5
end
;; error 3:13: Expected '^', '[' or '.' after the expression in assignment target

;; case array-of-pointers  rule: PTR-12
byte a = 1
byte b = 2
byte ^ptrs[2] = {@a, @b}
byte r
proc main()
    ptrs[1]^ = 9
    r = ptrs[0]^ + b
end
;; expect b = 9, r = 10

;; case pointer-to-a-pointer  rule: PTR-12
byte ^^p
proc main()
end
;; error 1:7: Expected identifier, got '^'

;; case pointer-at-a-fixed-address  rule: PTR-13
; The pointer is outside of the zero page: it is copied into it for every access.
byte a = 0
byte ^fp @ $0620
proc main()
    fp = @a
    fp^ = 3
end
;; expect a = 3
;; writes $0620-$0621

;; case index-behind-a-computed-address  rule: PTR-15, PTR-7
; (e)[i] is (e + i)^, as in C: read, written and with a field.
struct Pt
    byte x
    byte y
end
byte cells[6] = {1, 2, 3, 4, 5, 6}
Pt pts[3] = {{1, 2}, {3, 4}, {5, 6}}
byte ^p = @cells
Pt ^ps = @pts
byte r1, r2, r3
proc main()
    r1 = (p + 1)[2]
    (p + 2)[1] = 9
    r2 = (ps + 1)[1].y
    (ps)[0].x = 7
    r3 = (p + 1)[2] + pts[0].x
end
;; expect r1 = 4, cells = {1, 2, 3, 9, 5, 6}, r2 = 6, r3 = 16

;; case index-behind-a-text  rule: PTR-15, CHAR-3
; A text is its address, as in C: elements and the first character behind it, also as a number for the linker.
byte n = 11
word far = 4
byte digit, second, first, last, moved
byte ^p
proc main()
    digit = "0123456789ABCDEF"[n]
    second = "abc"[1]
    first = "xyz"^
    last = "hello"[far]
    p = "0123" + 2
    moved = p^
end
;; expect digit = 'B', second = 'b', first = 'x', last = 'o', moved = '2'
;; code main =1 __STR_DATA_\d,[XY]$
;; code main =1 __STR_DATA_\d\+1$

;; case element-of-a-text-as-a-target  rule: PTR-15
; As in C (the text of all places with the same text changes).  Not called: the text is in the program.
proc change() #keep
    "abc"[1] = 'X'
end
proc main()
end
;; code change =1 STA __STR_DATA_\d\+1$

;; case text-is-no-target  rule: PTR-15
byte x
proc main()
    x = 1
    "abc" = x
end
;; error 4:11: Expected '^', '[' or '.' after the expression in assignment target

;; case index-behind-a-number-in-parentheses  rule: PTR-15, PTR-2
word w = 5
byte r
proc main()
    r = (w)[1]
end
;; error 4:12: Cannot dereference non-pointer

;; case unclosed-index-behind-a-parenthesis  rule: PTR-15
byte ^p
proc main()
    (p + 1)[2 = 3
end
;; error 3:15: Expected ']', got '='

;; case comparisons-with-constant-pointers  rule: PTR-9
const word ^KP = $4000
const word ^KQ = $4010
byte r1, r2, r3, r4, r5, r6
proc main()
    word ^p = $4002
    r1 = p == KP + 1
    r2 = KP + 1 == p
    r3 = p < KQ - 2
    r4 = KP + 8 == KQ
    r5 = (KP + 1) > p
    r6 = KP != p
end
;; expect r1 = 1, r2 = 1, r3 = 1, r4 = 1, r5 = 0, r6 = 1

;; case comparison-of-pointers-to-structs  rule: PTR-9
; Two pointers to structs are compared as addresses, not as the structs behind them.
struct Pt
    byte x
end
Pt arr[2]
Pt ^p, ^q
byte same, other
proc main()
    p = @arr[0]
    q = @arr[1]
    same = p == @arr[0]
    other = p == q
end
;; expect same = 1, other = 0

;; case address-of-a-scalar-constant  rule: ADDR-2
const byte K = 5
word w
proc main()
    w = @K
end
;; error 4:9: A constant has no address (only constant arrays and structs are in memory)

;; case address-of-a-constant-pointer-to-a-struct  rule: ADDR-2
; A constant pointer is a scalar constant, not a struct in memory.
struct Pt
    byte x
end
const Pt ^CP = $0600
word w
proc main()
    w = @CP
end
;; error 8:9: A constant has no address (only constant arrays and structs are in memory)

;; case constant-pointers-inside-of-sums  rule: PTR-3, PTR-4
; A moved pointer stays a pointer, a distance is a number.
const word ^SCREEN = $0400
const word ^ROW2 = SCREEN + 40
word ^q
word d
proc main()
    q = (SCREEN - 2) + 1
    d = (ROW2 - SCREEN) + 1
end
;; expect q = $03FE, d = 41

;; case element-behind-the-result-of-a-function  rule: PTR-8, PTR-15
; f()[i] is a target: the function is called, the element behind its result is written.
byte buf[3] = {1, 2, 3}
byte calls = 0
func byte ^data()
    calls += 1
    return @buf
end
proc main()
    data()[1] = 9
    data()^ = 8
end
;; expect buf = {8, 9, 3}, calls = 2

;; case computed-routine-address-in-a-byte  rule: TYPE-9, ADDR-5
; A value computed from the address of a routine is still an address; low() and high() take its bytes.
byte b
proc helper()
end
proc main()
    b = low(@helper) + high(@helper)
    b = @helper * 2
end
;; error 7:17: An address does not fit into a BYTE, use LOW() or HIGH()

;; case address-of-an-unknown-name  rule: ADDR-1, DECL-3
word w
proc main()
    w = @nothing
end
;; error 3:10: Undefined variable 'NOTHING'

;; case routine-address-on-the-right-of-an-operator  rule: TYPE-9, ADDR-5
byte b
proc helper()
end
proc main()
    b = 2 * @helper
end
;; error 5:11: An address does not fit into a BYTE, use LOW() or HIGH()

;; case distance-computed-from-the-address-of-a-routine-in-a-byte  rule: TYPE-9, ADDR-5
byte a[4]
byte ^p
byte b
proc main()
    p = a
    b = @main + p - @a
end
;; error 6:19: An address does not fit into a BYTE, use LOW() or HIGH()

;; case routine-address-added-to-a-byte  rule: TYPE-9, ASSIGN-1
byte b
proc main()
    b += @main
end
;; error 3:5: An address does not fit into a BYTE, use LOW() or HIGH()

;; case negated-routine-address-in-a-byte  rule: TYPE-9, ADDR-5
byte b
proc helper()
end
proc main()
    b = -@helper
end
;; error 5:9: An address does not fit into a BYTE, use LOW() or HIGH()

;; case exclusive-or-in-front-of-an-assignment  rule: LEX-14
; p ^ q is the exclusive or (an operand follows in the line), which is no target.
byte ^p
byte q
proc main()
    p ^ q = 1
end
;; error 5:7: Expected '=', got '^'

;; case truth-of-a-routine-address  rule: TYPE-9, EXPR-14
; !x is a truth value, also for an address: it fits into a byte.
byte b, r
proc helper()
end
proc main()
    b = !@helper
    r = @helper != 0
end
;; expect b = 0, r = 1

;; case pointers-returned-by-functions  rule: CALL-16, PTR-7, PTR-15
; a pointer result moved, dereferenced, indexed in a loop, behind a field with += and compared (from the older test 371)
struct PT_T
    word y
end
byte arr[8] = {10, 20, 30, 40, 50, 60, 70, 80}
word warr[300]
long larr[3] = {$11223344, $55667788, $99AABBCC}
PT_T pts[3] = {{1}, {2}, {3}}
byte sel = 3
byte r[3]
word w2, wsum
func byte ^first()
    return @arr[1]
end
func byte ^pick()
    return @arr[sel & 1]
end
func word ^wp(byte k)
    return @warr[k]
end
func long ^lp()
    return @larr[1]
end
func PT_T ^pt(byte k)
    return @pts[k]
end
proc main()
    word w
    r[0] = LOW((lp() - 1)^)
    pt(1)^.y += $0101
    for w = 0 to 150
        wp(100)[w] = w
    end
    w2 = warr[249]
    r[1] = 0
    if first() == @arr[1] && pick() != @arr[7]
        r[1] = 1
    end
    r[2] = 0
    if first()^ == 100
        r[2] = 1
    end
    wsum = pts[1].y
end
;; expect r = {$44, 1, 0}, w2 = 149, wsum = 259

;; case pointers-to-structs-in-every-place  rule: PTR-7, PTR-10, STRUCT-8
; pointers to structs in pointer fields, pointer arrays and nested fields, behind pointers, as arguments, results and conditions
; (from the older tests 302-305, whose pointers left their arrays, which the language does not define); a store that the next
; one overwrites is left out only when the next value cannot read the variable
struct SS_T
    word x
end
struct HH
    SS_T ^f
    SS_T ^fa[4]
end
struct NN_T
    byte n1
    HH inn
    byte n2
end
SS_T a[12]
SS_T ^gp, ^gq, ^lq
word qw
long ql
HH k, hs[4], ks[4]
HH ^hp, ^kp1
NN_T ns[4], mm
NN_T ^np, ^mp
byte i = 1
word d[5]
byte r[8]
func byte one()
    return 1
end
func byte mul(byte x)
    return x * 2
end
func byte gbad(HH ^p)
    if p^.f == gp
        return 1
    end
    return 0
end
func SS_T ^fn()
    return @a[4]
end
proc arg2(byte x, SS_T ^p)
    d[4] = p - @a[0]
end
func SS_T ^r27()
    SS_T ^lp
    lp = 0
    lp = ns[i].inn.fa[1]
    return lp
end
proc main()
    byte n
    for n = 0 to 12
        a[n].x = 100 + n
    end
    gp = @a[2]
    gq = 0
    gq = gp + one() + i
    d[0] = gq - @a[0]
    np = @ns[2]
    np^.inn.fa[1] = @a[7]
    lq = 0
    lq = np^.inn.fa[i]
    d[1] = lq - @a[0]
    hs[1].f = @a[9]
    qw = 0
    qw = hs[i].f
    r[0] = qw == @a[9]
    hp = @hs[0]
    hs[0].fa[1] = @a[3]
    ql = 0
    ql = hp^.fa[1]
    r[1] = loww(ql) == @a[3]
    k.f = @a[5]
    r[2] = gbad(@k)
    ks[1].f = gp
    r[3] = gbad(@ks[1])
    kp1 = @ks[2]
    kp1^.f = 0
    r[4] = gbad(@ks[2])
    mp = @mm
    mp^.inn.fa[i] = gp + mul(i) + 1
    d[2] = mm.inn.fa[1] - @a[0]
    arg2(i, gp + i + 1)
    ns[1].inn.fa[1] = @a[6]
    d[3] = r27() - @a[0]
    np^.inn.f = gq
    r[5] = 0
    if np^.inn.f != gq
        r[5] = 1
    end
    r[6] = 0
    if a[1].x == 101
        r[6] = 1
    end
    switch fn()
    end
    r[7] = 0
    if gp + 1 + i
        r[7] = 1
    end
end
;; expect d = {4, 7, 5, 6, 4}, r = {1, 1, 0, 1, 0, 0, 1, 1}

;; case pointer-fields-and-pointer-arrays-copied-and-compared  rule: PTR-10, STRUCT-8, ARR-12
; pointer fields copied between nested structs and structs behind pointers, large arrays of pointers, a chain of comparisons of
; fields, words and pointer elements, a pointer sum in a long, pointers returned as words (from the older tests 302-305)
struct SS_T
    word x
end
struct HH
    SS_T ^f
    SS_T ^fa[4]
end
struct NN_T
    byte n1
    HH inn
    byte n2
end
SS_T a[12]
SS_T ^gp, ^gq
word gq1 = $5AA5
long ql, tl, pl
HH k, hs[4]
HH ^kp, ^hp
NN_T nn, mm
NN_T ^np, ^mp
SS_T ^pa[4]
SS_T ^qa[4]
SS_T ^bigqa[200]
SS_T ^bigpa[200]
byte i = 1
byte r[7]
word d[3]
func byte guards()
    byte bad = 0
    if mm.n1 != $77 || mm.n2 != $88 || gq1 != $5AA5 || qa[0] != 0 || qa[2] != 0 || bigqa[2] != 0 || bigqa[0] != 0 || pa[1] != gp
        bad = 1
    end
    return bad
end
proc gset(HH ^p)
    p^.f = @a[6]
end
func SS_T ^r27()
    return hs[i].f
end
func word r28()
    return hp^.fa[1]
end
proc main()
    gp = @a[2]
    mm.n1 = $77
    mm.n2 = $88
    qa[0] = 0
    qa[2] = 0
    bigqa[0] = 0
    bigqa[2] = 0
    pa[1] = gp
    r[0] = guards()
    pa[1] = @a[3]
    r[1] = guards()
    gset(@nn.inn)
    kp = @k
    kp^.f = nn.inn.f
    d[0] = k.f - @a[0]
    np = @nn
    mp = @mm
    mp^.inn.f = np^.inn.f
    d[1] = mm.inn.f - @a[0]
    bigpa[3] = @a[3]
    bigpa[150] = @a[8]
    d[2] = bigpa[150] - @a[0]
    ql = 70000
    tl = ql
    r[2] = 0
    if tl >= $10000
        r[2] = 1
    end
    hs[1].f = @a[9]
    r[3] = r27() == @a[9]
    hp = @hs[0]
    hs[0].fa[1] = @a[5]
    r[4] = r28() == @a[5]
    gq = 0
    gq = @a
    r[5] = gq == @a[0]
    pl = gp + i + 1
    r[6] = loww(pl) == @a[4]
end
;; expect r = {0, 1, 1, 1, 1, 1, 1}, d = {6, 6, 8}

;; case addresses-in-constant-data-and-pointer-ranges  rule: ADDR-1, PTR-10, FOR-8
; addresses and their low and high bytes in a constant array of structs, an address in a long, a pointer in a range of
; addresses, a pointer as the variable of a loop between two addresses (from the older test 368)
struct Entry
    word adr
    byte lo
    byte hi
    byte ^p
end
byte arr[10]
word wa[300]
byte ^p
const byte rom[4] = {5, 6, 7, 8}
word w2 = 3
long l
const Entry entries[2] = {{@wa[7], low(@wa[7]), high(@wa[7]), @rom[3]}, {17, 1, 2, @arr}}
byte r[4]
byte steps
proc check(word x, word y)
    r[0] = x == @wa[7]
    r[3] = y
end
proc main()
    check(entries[0].adr, w2)
    l = @arr + 3
    r[1] = loww(l) == @arr[3]
    p = @arr[2]
    r[2] = 0
    if p < @arr[3] && p >= @arr[2]
        r[2] = 1
    end
    steps = 0
    for p = @arr[1] to @arr + 4
        steps += 1
    end
end
;; expect r = {1, 1, 1, 3}, steps = 3

;; case pointer-moved-by-byte-differences  rule: EXPR-25, PTR-3
; b - a and a - b are computed in 16 bits in the offset of a pointer and in a word condition (from the older test 264)
word wv[300]
byte a = 100, b = 200
word w = 1000
word ^p, ^q
byte r[2]
word d
proc main()
    p = @wv
    q = p + (b - a)
    d = q - p
    q = q + (a - b)
    r[0] = q == p
    r[1] = 0
    if (a - b) + w == 900
        r[1] = 1
    end
end
;; expect d = 100, r = {1, 1}

;; case call-as-an-assignment-target  rule: PTR-8
; from the older test 203-assign-to-call
; A call is not an assignment target; a returned pointer is written through with f()^ = …
byte buf[4]
func byte ^slot()
    return @buf[1]
end
proc main()
    slot()^ = 1
    slot() = @buf[2]
end
;; error 9:5: Left side of assignment is not assignable

;; case long-constant-as-a-pointer-offset  rule: PTR-5
; from the older test 193-offset-constant-too-large
; The value of a constant decides, not the type it was declared with
const long SMALL = 5
const long FAR = 70000
byte arr[10]
byte ^p
proc main()
    p = @arr + SMALL
    p = @arr + FAR
end
;; error 9:16: Offset of a pointer must be BYTE or WORD, 70000 is too large

;; case address-of-an-element-behind-a-constant-pointer  rule: ADDR-1, CONST-3
; (from the older test 383)
const byte ^B = $0800
word a
proc main()
    a = @B[5]
end
;; expect a = $0805

;; case local-pointers-moved-and-read  rule: PTR-3, PTR-2
; local pointers to structs, words, longs and bytes moved by elements; a local long array with a list of 64 values
; (from the older tests 162, 163, 166)
struct MyPt
    byte x
    byte y
end
MyPt sarr[3] = {{1, 2}, {3, 4}, {5, 6}}
word earr[3] = {100, 200, 300}
long larr[2] = {$55667788, $AABBCCDD}
byte barr[3] = {$AA, $BB, $CC}
byte rx, r1, rb
long rl, r64
proc main()
    word ^wptr
    MyPt ^sptr
    long ^lptr
    byte ^bptr
    long larr64[64] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
                       16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31,
                       32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47,
                       48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63}
    sptr = @sarr
    sptr += 1
    rx = sptr^.x
    wptr = @earr
    wptr += 1
    r1 = 0
    if wptr^ == 200
        r1 = 1
    end
    lptr = @larr
    lptr = lptr + 1
    rl = lptr^
    bptr = @barr
    bptr = bptr + 2
    rb = bptr^
    r64 = larr64[63] + larr64[1]
end
;; expect rx = 3, r1 = 1, rl = $AABBCCDD, rb = $CC, r64 = 64

;; case element-of-a-pointer-array-to-a-local  rule: PTR-1, ADDR-1
; (from the older test 253)
byte ^gp[4]
byte got
proc main()
    byte i = 3
    byte x = $5A
    byte k
    gp[i] = @x
    for k = 0 to 6
    end
    got = gp[3]^
end
;; expect got = $5A

;; case store-behind-a-pointer-element-chosen-by-a-call  rule: EXPR-23, PTR-7
; the index is a call and the value is a call (from the older tests 299, 301)
long ^ppl[3]
long target
word w = 40000
byte calls
func word fw(word x)
    return x
end
func byte fi(byte x)
    calls += 1
    return x
end
proc main()
    calls = 0
    target = 7
    ppl[1] = @target
    ppl[fi(1)]^ = fw(w)
end
;; expect target = 40000, calls = 1

;; case values-behind-pointers-into-their-own-struct  rule: PTR-7, EXPR-9
; a word field copied into a long field of the same struct behind a pointer; a long pointer made from a word address
; (from the older test 357)
struct N
    N ^next
    word w
    long l
end
N list[5]
N ^first
byte buf[16]
byte r[3]
proc main()
    byte k
    N ^p
    long ^lp
    word adr
    first = @list[0]
    list[0].next = @list[1]
    list[1].next = @list[2]
    list[2].w = 1234
    p = first^.next
    p = p^.next
    p^.l = p^.w
    r[0] = list[2].l == 1234
    for k = 0 to 16
        buf[k] = k + 1
    end
    adr = @buf
    lp = adr + 4
    r[1] = lp^ == $08070605
    r[2] = lp^ <= $01020304
end
;; expect r = {1, 1, 0}

;; case byte-index-behind-a-volatile-pointer  rule: VOL-7, PTR-15
; the index variable goes into Y, not the scale 1 (found by a planted fault that only the older test 382 noticed, by the size)
byte arr[8] = {10, 11, 12, 13, 14, 15, 16, 17}
volatile byte ^vp
byte i = 3
byte r
proc main()
    vp = @arr
    r = vp[i]
end
;; expect r = 13

;; case error-in-the-first-line  rule: TYPE-9
byte b = @b
;; error 1:10: An address does not fit into a BYTE, use LOW() or HIGH()

;; case negative-index-of-a-pointer  rule: PTR-15, PTR-3
; p points to ws[2], bp to bs[1]; ~$FFFF has 16 zeros
struct Holder
  word ^p
  word ^pp[2]
end
word ws[4]
Holder h
word ^p, ^s
byte ^bp
byte bs[3]
byte a, b, c
word w, x, y, z, i
func word ^at()
  return @ws[2]
end
proc main()
  ws[0] = 10 ws[1] = 11 ws[2] = 12 ws[3] = 13
  bs[0] = 1 bs[1] = 2 bs[2] = 3
  p = @ws[2] h.p = p h.pp[1] = p bp = @bs[1]
  a = bp[-1]
  bp[-1] = 7
  b = bs[0]
  w = p[-1]
  x = p[-2] + h.p[-1]
  y = at()[-1] + h.pp[1][-2]
  p[-2] = 5
  p[-1] += 3
  s = @p[-1]
  z = s^
  c = bp[~$FFFF]
  for i = 0 to 2
    w += p[-1]
  end
end
;; expect a = 1, b = 7, c = 2, w = 39, x = 21, y = 21, z = 14, ws = {5, 14, 12, 13}

;; case pointer-compared-with-a-constant-declared-as-a-word  rule: PTR-9, EXPR-8
; their type is word, their values are small
const word K = 7
enum word Size
    SMALL = 7
end
struct Seven
    byte a[7]
end
byte ^p
byte n
proc main()
    p = 7 n = 0
    if p == K n += 1 end
    if p == Size.SMALL n += 2 end
    if p == sizeof(Seven) n += 4 end
    if p != loww($10007) n += 8 end
end
;; expect n = 7

;; case result-of-a-comparison-with-a-small-constant-declared-as-a-word  rule: PTR-9, EXPR-8
; as a value, not only in a condition
const word K = 7
enum word Size
    SMALL = 7
end
struct Seven
    byte a[7]
end
byte ^p
byte equal, member, by_size, sum
word different
long below
proc main()
    p = 7
    equal = p == K
    member = Size.SMALL == p
    by_size = p == sizeof(Seven)
    different = p != K
    below = p < K
    sum = 1 + (p >= K)
end
;; expect equal = 1, member = 1, by_size = 1, different = 0, below = 0, sum = 2

;; case pointer-compared-with-a-constant-declared-as-a-byte  rule: PTR-10
; also with the value 0: only the literal 0 is the pointer to nothing
const byte NOTHING = 0
byte ^p
byte n
proc main()
    n = p == NOTHING
end
;; error 6:11: Invalid pointer comparison

;; case pointer-compared-with-a-member-with-the-value-0  rule: PTR-10
enum Kind
    NOTHING
end
byte ^p
byte n
proc main()
    n = p != Kind.NOTHING
end
;; error 7:11: Invalid pointer comparison

;; case pointer-compared-with-a-constant-declared-as-a-long  rule: PTR-10, EXPR-8
const long K = 300
byte ^p
byte n
proc main()
    p = 7
    if p == K n = 1 end
end
;; error 6:10: Invalid pointer comparison

;; case number-plus-a-constant-pointer  rule: PTR-3, CONST-3
; the pointer moves by elements on both sides of +, also with a member of an enum as the number
const word ^P = $9000
enum Color
    RED = 1
    GREEN
end
byte n = 3
word a
word b
word c
word d
proc main()
    a = n + P
    b = P + Color.GREEN
    c = Color.GREEN + P
    (P + Color.GREEN)^ = $1234
    P[Color.RED] = $5678
    d = (Color.GREEN + P)^ + (n + P - 2)^
end
;; expect a = $9006, b = $9004, c = $9004, d = $68AC
;; writes $9002-$9005

;; case constant-pointer-as-an-index  rule: ARR-9
const byte ^P = 4096
byte a[4]
byte r
proc main()
    r = a[P]
end
;; error 5:11: Array index must be BYTE or WORD, not a pointer

;; case long-index-of-a-pointer-in-a-field  rule: ARR-9
struct S
    byte ^q
end
S s1
long l
byte r
proc main()
    r = s1.q[l]
end
;; error 8:14: Array index must be BYTE or WORD, use LOWW() for a LONG value

;; case constants-in-the-distance-of-a-pointer  rule: PTR-7, CONST-5
; a constant is only a number there: this is no write to a constant
const byte K = 3
;; writes $9003-$9004
proc main()
    byte ^p = $9000
    (p - -K)^ = 1
    (p + ~K + 8)^ = 2
end
;; expect r = 1
byte r = 1

;; case constant-pointers-between-elements-of-four-bytes  rule: PTR-4
const long ^P = $1003
const long ^Q = $1001
const word D = P - Q
proc main()
end
;; error 3:18: The distance of the two pointers is no whole number of elements

;; case caret-in-front-of-a-target  rule: PTR-1
byte ^x = 0
proc main()
    ^x = 1
end
;; error 3:5: Expected identifier or '(' in assignment target

;; case arrays-of-pointers-as-addresses  rule: PTR-3, PTR-4, PTR-7, ARR-23
; the name of an array of pointers moves by pointers (2 bytes), not by the data behind them; also array fields and rows
struct Big
    byte a
    word b
    byte c
end
struct Holder
    byte tag
    word words[4]
    byte ^ptrs[3]
    Big ^bigs[3]
    Big list[3]
end
byte ^table[4]
Big ^bp[4]
word ^wp[4]
word grid[3][4]
Holder h
Holder ^hp
word i, r[12]
byte b1 = 11, b2 = 22, q[8]
Big x = {1, 2, 3}, y = {4, 5, 6}
proc main()
    i = 2
    hp = @h
    h.words[1] = 1234
    r[0] = table + 1 - @table[0]
    r[1] = bp + i - @bp[0]
    r[2] = @table[1] + 1 - @table[0]
    r[3] = wp + 3 - wp
    r[4] = h.words + 1 - @h.words[0]
    r[5] = h.words + i - @h.words[0]
    r[6] = h.ptrs + i - @h.ptrs[0]
    r[7] = hp^.bigs + 1 - @h.bigs[0]
    r[8] = hp^.list + i - @h.list[0]
    r[9] = grid[1] + 2 - @grid[0][0]
    r[10] = @grid[2] - @grid[0][0]
    table[1] = @b1
    table[2] = @b2
    q[0] = (table + 1)^^
    q[1] = (table + i)^^
    table^ = @b2
    q[2] = table[0]^
    (table + 3)^ = @b1
    q[3] = table[3]^
    bp[1] = @x
    bp[2] = @y
    q[4] = (bp + 1)^^.a
    q[5] = (bp + i)^^.c
    h.ptrs[2] = @b2
    q[6] = (hp^.ptrs + 2)^^
    r[11] = (h.words + 1)^
    q[7] = table[1]^ + (table[2])^
end
;; expect r = {1, 2, 2, 3, 1, 2, 2, 1, 2, 6, 8, 1234}, q = {11, 22, 22, 11, 1, 6, 22, 33}

;; case address-of-a-pointer  rule: PTR-3, PTR-4, PTR-1
; @p is the address of 2 bytes, and the data there are a pointer
struct Rec
    byte ^link
    word n
end
Rec s
byte ^p
byte b = 5, r[3]
word v, w, d[3]
proc main()
    p = @b
    s.link = @b
    d[0] = @p + 1 - @p
    d[1] = @s.link + 1 - @s.link
    w = @p
    v = @p + 1
    d[2] = v - w
    r[0] = (@p)^^
    (@p)^ += 1
    p -= 1
    r[1] = p == @b
    r[2] = (@s.link)^^
end
;; expect d = {1, 1, 2}, r = {5, 1, 5}

;; case address-of-a-pointer-minus-a-pointer  rule: PTR-4
byte ^p
word w
proc main()
    w = @p - p
end
;; error 4:12: Cannot subtract pointers of different types

;; case distances-in-elements-of-several-sizes  rule: ADDR-5, EXPR-25
; more than 255 elements, in both directions; 4 bytes are divided with shifts, 3 bytes with a routine
struct Three
    byte x
    word y
end
long a[400]
Three c[400]
long ^p
long ^q
Three ^s
Three ^t
word i = 390
word j = 5
word r[4]
proc main()
    p = @a[i]
    q = @a[j]
    s = @c[i]
    t = @c[j]
    r[0] = p - q
    r[1] = q - p
    r[2] = s - t
    r[3] = t - s
end
;; expect r = {385, -385, 385, -385}

;; case pointer-minus-up-to-256-bytes  rule: PTR-3, EXPR-25
; up to 255 the high byte needs only the borrow
byte ^p = $1234
byte ^q
byte ^r
byte ^s
proc by_255()
    q = p - 255
end
proc by_256()
    r = p - 256
end
proc by_257()
    s = p - 257
end
proc main()
    by_255()
    by_256()
    by_257()
end
;; expect q = $1135, r = $1134, s = $1133
;; code by_255 =1 \bDEX$

;; case peek-of-the-sum-of-two-bytes  rule: FN-10, EXPR-3
; the address has 16 bits: $F0 + $50 is $140
byte far @$0140
byte base = $F0
byte i = $50
byte r
proc main()
    far = 77
    r = peek(base + i)
end
;; expect r = 77

;; case pointer-minus-a-variable  rule: PTR-3, EXPR-25
struct Three
    byte x
    word y
end
byte ^p = $2000
word ^q = $2000
Three ^s = $2000
byte b = 200
word w = 300
byte ^p1
byte ^p2
word ^q1
word ^q2
Three ^s1
proc main()
    p1 = p - b
    p2 = p - w
    q1 = q - b
    q2 = q - w
    s1 = s - w
    q = q - b
    p = p - w
end
;; expect p1 = $1F38, p2 = $1ED4, q1 = $1E70, q2 = $1DA8, s1 = $1C7C, q = $1E70, p = $1ED4

;; case byte-added-to-a-pointer  rule: PTR-3, ASSIGN-1
byte ^p = $20F0
word ^q = $20F0
long ^s = $20F0
byte b = 100
proc main()
    p += b
    q += b
    s = b + s
    p -= b
    p += b
end
;; expect p = $2154, q = $21B8, s = $2280


;; case elements-at-the-end-of-a-page-behind-a-pointer  rule: PTR-15
; a constant up to 255 is in Y, a larger one is added to the pointer
byte data[300]
word words[200]
byte ^p = data
word ^q = words
byte r[4]
word s[4]
proc bytes()
    r[0] = p[0]
    r[1] = p[255]
end
proc main()
    word i
    for i = 0 to 300
        data[i] = i
    end
    for i = 0 to 200
        words[i] = i * 3
    end
    bytes()
    r[2] = p[256]
    r[3] = peek(p + 255)
    s[0] = q[126]
    s[1] = q[127]
    s[2] = q[128]
    s[3] = q[199]
end
;; expect r = {0, 255, 0, 255}, s = {378, 381, 384, 597}
;; code bytes =1 \bLDY #\$FF$

;; case two-indices-behind-a-pointer  rule: PTR-3, PTR-7, PTR-14
byte data[60]
byte ^p = data
byte ^pa[3] = {@data[5], @data[20], @data[40]} #ZP
byte i = 3
byte j = 10
byte k = 2
byte r[4]
proc main()
    byte n
    for n = 0 to 60
        data[n] = n + 100
    end
    r[0] = (p + i + j)^
    r[1] = pa[k]^
    r[2] = (pa[k] + i)^
    r[3] = (pa[k] + 7)^
end
;; expect r = {113, 140, 143, 147}

;; case variable-that-is-an-address-with-an-index  rule: FN-7, FN-10
; outside of loops an element of one byte is reached with its index in Y
byte data[300]
byte i = 200
byte r
proc read()
    r = peek(data + i)
end
proc write()
    poke(data + i, 9)
end
proc main()
    write()
    read()
end
;; expect r = 9
;; code read =1 \bLDA _DATA,Y$
;; code write =1 \bSTA _DATA,Y$

;; case variable-read-through-a-pointer-by-its-next-assignment  rule: PTR-2, ADDR-1
; x = 5 stays because p points to x; nothing can read y between its two assignments
byte r, s
byte g = 7
proc main()
    byte x
    byte y
    byte ^p = @x
    byte ^q = @g
    x = 5
    x = p^ + 1
    y = 9
    y = q^ + 1
    r = x
    s = y
end
;; expect r = 6
;; expect s = 8
;; code MAIN =1 #\$05
;; code MAIN =0 #\$09

;; case index-of-a-pointer-in-a-field-or-an-element  rule: PTR-15, ARR-8
; One byte in memory goes into Y, also when it has no name of its own
struct Pos
    byte x
    byte y
end
byte data[5] = {10, 20, 30, 40, 50}
byte places[3] = {4, 1, 2}
Pos at = {3, 1}
byte ^p = @data #ZP
word w = 258
byte r, s, t
proc main()
    r = p[at.x]
    s = p[places[1]]
    p[at.y] = 7
    t = p[low(w)]
end
;; expect r = 40
;; expect s = 20
;; expect data = {10, 7, 30, 40, 50}
;; expect t = 30
;; code MAIN =3 LDA \(_P\),Y
;; code MAIN =1 STA \(_P\),Y

;; case sums-with-the-address-of-a-routine  rule: ADDR-1, ADDR-5
long la[80]
word w, r1, r2
byte r3, r4, r5
proc f()
    w += 1
end
proc main()
    la[0] = 7
    la[1] = 9
    w = 4
    r1 = @f + 1 + w
    r3 = r1 - w - 1 == @f
    w = @f
    r4 = la[w == @f]                    ; 1
    r2 = la[(w == @f) + (@f == w) - 2]  ; 0
    r5 = peek(@f + (w - @f)) != 0       ; the first instruction of f is no BRK
end
;; expect r3 = 1, r4 = 9, r2 = 7, r5 = 1

;; case negative-distance-of-pointers-to-structs-of-3-bytes  rule: PTR-4
struct Rec
    byte a
    word v
end
Rec s[6]
Rec ^p, ^q
word d1, d2, d3
long l
proc main()
    p = @s[2]
    q = @s[5]
    d1 = p - q
    d2 = q - p
    p = @s[4]
    d3 = p - q
    l = @s[0] - @s[1]
end
;; expect d1 = $FFFD, d2 = 3, d3 = $FFFF

;; case sums-with-a-known-distance-in-a-long  rule: EXPR-3, PTR-4
; A distance is a word, the sum with it is computed in 32 bits: 3 - 4 is -1, 2 + $FFFE is $10000
word a[8]
const long data[2] = {@a[3] - @a - 4, 2 + (@a[3] - @a[5])}
const word words[2] = {@a[3] - @a - 4, 7}
long below, carry, difference, first, second, negated, quotient, small
word narrow, in_words
byte equal
proc main()
    byte i = 0
    below = @a[3] - @a - 4
    carry = 2 + (@a[3] - @a[5])
    difference = (@a[3] - @a) - (@a[5] - @a)
    narrow = (@a[3] - @a) - (@a[5] - @a)
    first = data[i]
    second = data[i + 1]
    equal = below == @a[3] - @a - 4
    negated = -(@a[3] - @a - 4)
    quotient = (@a[3] - @a - 4) / 65536
    small = -(@a[3] - @a + 4)
    in_words = words[i]
end
;; expect below = $FFFFFFFF, carry = $10000, difference = $FFFFFFFE, narrow = $FFFE, first = $FFFFFFFF, second = $10000, equal = 1
;; expect negated = 1, quotient = $FFFF, small = -7, in_words = $FFFF

;; case sum-below-0-with-a-known-distance-in-a-byte-of-constant-data  rule: ADDR-6, TYPE-6
word a[8]
const byte data[2] = {@a[3] - @a - 4, 7}
byte r
proc main()
    byte i = 1
    r = data[i]
end
;; error 2:34: Constant value 65535 (0xFFFF) does not fit in BYTE (0-255)

;; case sums-with-the-distance-of-two-variables  rule: EXPR-3, PTR-4, ADDR-6
; The linker computes the same as the program
byte x[4]
byte y[5]
byte z[6]
const long data[1] = {@x - @y + 65535}
word xy, yx, zy
long sum
byte forward, backward, in_data, two, member
proc main()
    byte i = 0
    xy = @x - @y
    yx = @y - @x
    zy = @z - @y
    sum = @x - @y + 65535
    forward = sum == xy + 65535
    sum = @y - @x - 65535
    backward = sum == yx - 65535
    in_data = data[i] == xy + 65535
    two = (@x - @y) - (@z - @y) == xy - zy
    sum = (@x - @y) - (@z - @y)
    member = sum == xy - zy
end
;; expect forward = 1, backward = 1, in_data = 1, two = 1, member = 1

;; case sums-with-the-distance-of-elements-of-two-arrays  rule: EXPR-3, PTR-4, ADDR-6
; Each distance is a word (one of the two directions is above $8000), what is computed with it has 32 bits
byte x[4]
byte y[5]
word a[8]
word xy, yx, far
long sum
byte offsets, forward, backward, negated, from_number, minus_number, plus_number, twice, together
proc main()
    xy = @x - @y
    yx = @y - @x
    far = @x[2] - @y[1]
    sum = @x[2] - @y[1] + 65535
    offsets = sum == far + 65535
    sum = (@x - @y) - (@y - @x)
    forward = sum == xy - yx
    sum = (@y - @x) - (@x - @y)
    backward = sum == yx - xy
    sum = -(@x[2] - @y[1] - 4)
    negated = sum == 4 - far
    sum = (@a[3] - @a) - (@x - @y)
    from_number = sum == 3 - xy
    sum = (@x - @y) - (@a[3] - @a)
    minus_number = sum == xy - 3
    sum = (@x - @y) + (@a[3] - @a)
    plus_number = sum == xy + 3
    sum = (@x - @y) + (@x - @y)
    twice = sum == xy + xy
    sum = (@x - @y) + (@y - @x)
    together = sum == 65536
end
;; expect offsets = 1, forward = 1, backward = 1, negated = 1, from_number = 1, minus_number = 1, plus_number = 1, twice = 1, together = 1

;; case places-behind-a-constant-pointer-are-numbers  rule: ADDR-6, PTR-3
; in the code, too: no sum for the assembler
struct Pos
    byte x
    word y
end
const Pos ^SCREEN = $9610
word place
byte r
proc main()
    place = @SCREEN^.y
    SCREEN^.x = 3
    SCREEN[1].x = 4
    r = SCREEN[1].x + SCREEN^.x
end
;; expect place = $9611, r = 7
;; writes $9610, $9613
;; code main =0 \$9610\+
;; code main =1 #\$11\b

;; case distance-of-elements-of-two-arrays  rule: PTR-4, ADDR-5
; It counts words, also when only the linker knows the places
word wa[4], wb[4]
word w = 2
word d
byte r1, r2, r3
word r4, r5
proc main()
    word ^p = @wa[1]
    wa[2] = 1234
    d = @wa[3] - @wb[0]
    r1 = @wb[0] + d == @wa[3]
    r2 = (@wb + w) - @wb == 2
    r4 = p + 1                          ; the address of wa[2]
    r3 = r4 == @wa[2]
    r5 = wa + 2
    r5 = r5 == r4
end
;; expect r1 = 1, r2 = 1, r3 = 1, r5 = 1

;; case field-far-behind-a-pointer  rule: PTR-15, PTR-14
; Y reaches the bytes 0 to 255 behind a pointer: 85 * 3 = 255 is one byte too far for a word, 36 * 7 + 1 = 253 for a long
struct Three
    word v
    byte b
end
struct Seven
    byte a
    long v
    word x
end
Three t[87]
Seven s[38]
word w1, w2
long l1, l2
byte n
proc main()
    Three ^p = @t[0], ^q = @t[1]
    Seven ^r = @s[0]
    p[85].v = $1234
    w1 = p[85].v
    q[84].b = 7
    q[0].v = p[85].v
    w2 = t[1].v
    n = t[85].b
    r[36].v = $11223344
    l1 = r[36].v
    r[1].v = r[36].v + 1
    l2 = s[1].v
end
;; expect w1 = $1234, w2 = $1234, n = 7
;; expect l1 = $11223344, l2 = $11223345

;; case fields-of-two-pointers-with-other-offsets  rule: PTR-2, EXPR-3
struct Head
    byte h
    word v
    byte b
end
Head s = {1, $0203, 4}
Head t = {5, $0607, 8}
word w = $1122
word r1, r2, r3
proc main()
    Head ^p = @s, ^q = @t
    word ^x = @w
    r1 = p^.v + q^.b                    ; $0203 + 8
    p^.v = x^
    r2 = s.v
    x^ = q^.v
    r3 = w
end
;; expect r1 = $020B, r2 = $1122, r3 = $0607

;; case element-behind-the-exclusive-or-of-words  rule: EXPR-16, ARR-7
; The address of the element is computed while the left side waits; the next statement can use it again
struct Rec
    byte a
    word v
    long l
end
Rec recs[50]
word w1 = $00FF, r1, r2
long l1 = $FFFFFFFF, l2 = $0F0F0F0F, r3, r4
proc main()
    byte i = 40
    recs[i].v = 1000
    recs[i].l = 5
    r1 = (w1 ^ 3) + recs[i].v           ; $FC + 1000
    recs[i].v = 7
    r2 = recs[40].v
    r3 = (l1 ^ l2) + recs[i].l          ; $F0F0F0F0 + 5
    recs[i].l = 9
    r4 = recs[40].l
end
;; expect r1 = 1252, r2 = 7, r3 = $F0F0F0F5, r4 = 9

;; case constant-pointers-to-overlapping-data  rule: UNION-1, CONST-3, PTR-13
; No byte is overwritten before it is read
long there @$0610
const long ^NEXT = $0611
const long ^BACK = $060F
long r1, r2
proc main()
    BACK^ = 0
    there = $11223344
    NEXT^ = there
    r1 = NEXT^
    there = $55667788
    BACK^ = there
    r2 = BACK^
end
;; expect r1 = $11223344, r2 = $55667788
;; writes $060F-$0614

;; case words-one-byte-apart-at-the-limit-of-a-page  rule: PTR-2, CONST-3
; $1000 is written while the word at $0FFF is still read: both bytes are read first.
const word ^HIGHER = $1000
const word ^LOWER = $0FFF
word r
proc main()
    LOWER^ = $1234
    HIGHER^ = LOWER^
    r = HIGHER^
end
;; expect r = $1234
;; writes $0FFF-$1001

;; case offset-that-is-negative-in-16-bits  rule: PTR-3, EXPR-5, CONST-12
; ~2 and 65533 are -3 in 16 bits, also for elements with 2 bytes; the pointer of a variable moves in the same way
byte r1, r2, r3
word w1, w2
byte a[8] = {1, 2, 3, 4, 5, 6, 7, 8}
word e[4] = {100, 200, 300, 400}
byte ^p = @a[7]
proc main()
    r1 = (@a[3] + ~2)^
    (@a[5] + 65533)^ = 33
    w1 = (@e[3] + ~1)^
    w2 = (@e[2] - ~0)^
    r2 = (p + ~2)^
    p = @a[4] + ~1
    r3 = p^
end
;; expect r1 = 1, w1 = 200, w2 = 400, r2 = 5, r3 = 33, a = {1, 2, 33, 4, 5, 6, 7, 8}

;; case offset-that-depends-on-the-width  rule: EXPR-5, CONST-13
; -5 >> 14 is $FFFB >> 14 = 3 in the 16 bits of an offset
const byte ^PAGE = $0600
byte a[8] = {1, 2, 3, 4, 5, 6, 7, 8}, r
byte ^q1 = PAGE + (-5 >> 14), ^q2 = (-5 >> 14) + PAGE
proc main()
    r = (@a[0] + (-5 >> 14))^
end
;; expect r = 4, q1 = $0603, q2 = $0603

;; case offset-that-divides-by-zero-in-its-width  rule: EXPR-5, CONST-14, CONST-13
; -5 >> 20 is 0 in 16 bits; also in a procedure that nothing calls
byte ^p, r
proc unused()
    r = (p + 5 / (-5 >> 20))^
end
proc main()
end
;; error 4:16: Division by zero in constant expression

;; case constant-that-changes-one-byte-of-a-value-behind-a-pointer  rule: EXPR-1, PTR-2
; The bytes that stay are left out: Y begins at the first one that changes, also when it is the third or the last one.
long la[4] = {1, 2, 3, $00FF0004}
word wa[2] = {1, 2}
long ^pl = @la[0]
word ^pw = @wa[0]
byte i = 1
proc main()
    pl^ ^= 65536
    pl[1] |= $01000000
    pl[i + 1] ^= $100
    pl[3] &= $FF00FFFF
    pw^ |= $0100
    pw[i] ^= $8000
end
;; expect la = {65537, $01000002, $103, 4}, wa = {$0101, $8002}

;; case address-far-behind-an-array  rule: PTR-3
; Where such a pointer leads is not defined, but the program can be linked.
byte a[8], r
byte never = 0
proc main()
    if never
        r = (@a[3] + 39700)^
        (@a[3] + 60000)^ = r
        (@a[3] - 25500)^ = r
    end
end
;; expect never = 0

;; case address-far-in-front-of-a-variable-in-zero-page  rule: PTR-3, ADDR-6
; Where such a pointer leads is not defined, but the program can be linked, and the distance is right.
byte a[4] #ZP
byte r = 0, i
word w, d1, d2
byte never = 0
const word FAR_AWAY[2] = {@a - 200, @a + 60000}
struct Place
    byte kind
    word where
end
const Place BEFORE = {1, @a - 200}
word d3, d4, d5
proc distance(word where)
    d4 = w - where
end
proc main()
    w = @a
    d1 = w - FAR_AWAY[0]
    d2 = FAR_AWAY[1] - w
    d3 = w - BEFORE.where
    distance(@a - 200)
    d5 = @a + 200 - w
    if never
        r = (@a - 200)^
        (a - 200)^ = r
        poke(@a - 200, peek(@a - 201))
        for i = 0 to 9
            r += (@a - 200 + i)^
            (a + i - 200)^ = r
        end
    end
end
;; expect d1 = 200, d2 = 60000, d3 = 200, d4 = 200, d5 = 200

;; case address-behind-the-end-of-the-zero-page-or-of-the-memory  rule: PTR-3, ADDR-6
; Where such an address leads is not defined, but the program can be linked.
byte a[4] #ZP
byte m[2][3] = {{1, 2, 3}, {4, 5, 6}} #ZP
word wm[2][3] #ZP
byte outside #BSS
byte i = 1, j = 2, r = 0, right
byte never = 0
const word AWAY[1] = {@outside + 32000}
proc main()
    right = m[i][j - 1] + m[i - 1][j]
    if never
        r = (@a + 200)^
        r += a[i + 200]
        a[i + 200] = 1
        r += m[i + 1][j + 125]
        wm[i + 60][j + 60] = r
        r += (@outside + 32000)^
        r += peek(@a + 200)
        for i = 0 to 9
            r += (@a + 200 + i)^
            r += a[i + 200]
            wm[1][i + 100] = 5
        end
    end
end
;; expect right = 8, m = {1, 2, 3, 4, 5, 6}

;; case addresses-at-both-ends-of-the-memory  rule: PTR-3, EXPR-5
; An address has 16 bits: behind $FFFF comes 0.
word high[2] @ $FFE0
word low @ $0004
byte first @ $0002
word r1, r2, r3
word i = 1
const word BEHIND[1] = {@high + 18}
word zero @ $0000
word r4
proc main()
    low = $1234
    zero = $5678
    r4 = (high + 16)^
    r1 = (high + 18)^
    r2 = (high + 17 + i)^
    (@first + 65532 + 6)^ = $56
    r3 = (@first - 3 + 5)^
    r3 += (@high[1] + 17)^ - BEHIND[0]
end
;; expect r1 = $1234, r2 = $1234, r3 = $12A8, r4 = $5678
;; writes $0000-$0001, $0004-$0005

;; case index-far-behind-a-constant-address  rule: PTR-3, EXPR-5
; The compiler knows the address and the distance, the program only adds the index.
const byte ^ BEGIN = $0600
byte first @ $0600
byte data[4] @ $8600
byte i = 2
byte r1, r2
proc main()
    data[2] = 7
    r1 = (BEGIN + i + $8000)^
    (@first + i + $8001)^ = 9
    r2 = data[3]
end
;; expect r1 = 7, r2 = 9
;; writes $8602-$8603

;; case addresses-of-variables-that-overlap  rule: PTR-2, PTR-3
; The compiler knows these addresses: both bytes are read before one of them is overwritten.
word w[3] @ $0610
word x @ $0611
word z @ $0612
word i = 1
word r1, r2, r3, r4
proc fill()
    w[0] = $1101
    w[1] = $2202
    w[2] = $3305
end
proc main()
    fill()
    (@w[1])^ = x            ; x is $0211
    r1 = w[1]
    fill()
    (w + 1)^ = x
    r2 = w[1]
    fill()
    (w + i)^ = x
    r3 = w[1]
    fill()
    x = (@z - 1)^           ; $1101
    r4 = x
end
;; expect r1 = $0211, r2 = $0211, r3 = $0211, r4 = $1101
;; writes $0610-$0615

;; case address-of-a-field-beside-the-union  rule: UNION-1, PTR-2
; (@u.in.q)^ is the field u.in.q: it shares a byte with u.w
struct Inner
    byte p
    word q
end
union Both
    Inner x
    word w
    long l
end
Both u
word r1, r2
proc main()
    u.w = $1234
    (@u.x.q)^ = u.w
    r1 = u.x.q
    u.w = $5678
    u.x.q = (@u.w)^
    r2 = u.x.q
end
;; expect r1 = $1234, r2 = $5678

;; case long-fields-of-two-structs-with-other-offsets  rule: STRUCT-8
; Fields of different variables never share a byte: they are copied without a detour.
struct Late
    byte b
    long l
end
struct Early
    long l
    byte b
end
Late t = {1, 0}
Early v = {123456, 2}
proc main()
    t.l = v.l
end
;; expect t = {byte 1, long 123456}, v = {long 123456, byte 2}

;; case long-fields-behind-two-pointers-with-other-offsets  rule: PTR-2, STRUCT-8
; Two pointers do not point into one value (as in C): the copy goes from byte to byte.
struct Late
    byte b
    long l
end
struct Early
    long l
    byte b
end
Late t = {1, 0}
Early v = {123456, 2}
Late ^p = @t
Early ^q = @v
proc main()
    p^.l = q^.l
end
;; expect t = {byte 1, long 123456}, v = {long 123456, byte 2}

;; case word-in-an-array-at-the-same-address  rule: DECL-4, ARR-7
; Variables at fixed addresses that share bytes with an element whose index is known only at run time.
struct Three
    word w
    byte b
end
word wa[4] @ $0600
word single @ $0603
Three many[3] @ $0600
word r1, r2
byte i, j
proc main()
    j = 1
    i = 1
    wa[1] = $1234
    single = wa[j]
    r1 = single
    wa[1] = $5678
    many[i].w = wa[j]
    r2 = many[1].w
end
;; expect r1 = $1234, r2 = $5678
;; writes $0600-$0608

;; case peek-at-a-negated-variable  rule: FN-10, EXPR-15
; -w is a value, not the address of w.
word w = -$0600
word v = ~$0601
byte a, b, c
proc main()
    poke($0600, 11)
    poke($0601, 22)
    a = peek(-w)
    b = peek(~v)
    poke(-w, a + b)
    c = peek($0600)
end
;; expect a = 11, b = 22, c = 33
;; writes $0600-$0601

;; case peek-with-a-word-variable-and-an-offset  rule: FN-10, PTR-14
; A WORD in zero page is a pointer for peek() and poke(): alone, with a constant up to 255, or with a BYTE variable; with everything else the address
; is computed.
byte data[320] @ $0600
word w = $0600
word far = $0600 #BSS
word v = 300
byte b = 100
byte r[9]

proc main()
    byte n
    for n = 0 to 200
        data[n] = n
    end
    data[255] = 7
    data[256] = 8
    data[300] = 9
    r[0] = peek(w)
    r[1] = peek(w + 255)
    r[2] = peek(w + 256)
    r[3] = peek(w + b)
    r[4] = peek(w + v)
    r[5] = peek(w + b * 3)
    r[6] = peek(far + 1)
    r[7] = peek(far + b)
    poke(far, 5)
    r[8] = peek(far)
end
;; expect r = {0, 7, 8, 100, 9, 9, 1, 100, 5}
;; writes $0600-$073F

;; case peek-in-front-of-a-word-variable  rule: FN-10, CONST-1
; A negative constant is no offset for a pointer in zero page.
const word BACK = -1
word w = $0601
byte r1, r2
proc main()
    poke($0600, 33)
    r1 = peek(w + (-1))
    r2 = peek(w + BACK)
end
;; expect r1 = 33, r2 = 33
;; writes $0600

;; case high-bytes-of-a-long-behind-a-pointer  rule: PTR-2, EXPR-16
; A comparison begins with the last byte.
struct Two
    long a
    long b
end
Two s = {1, $12345678}
Two ^p = @s
long r, q, l = $12345679
word w = $5678
byte c1, c2, c3, c4
proc main()
    r = p^.b & $FFFFFF00
    q = p^.b & $FF000000
    c1 = p^.b < l
    c2 = p^.b == l
    c3 = loww(p^.b) >= w
    c4 = highw(p^.b) < w
end
;; expect r = $12345600, q = $12000000, c1 = 1, c2 = 0, c3 = 1, c4 = 1

;; case distance-of-constant-pointers-in-a-larger-expression  rule: PTR-3, PTR-4
; The distance is a number and no pointer: it is known when the program is compiled, also beside a variable.
const word ^SCREEN = $0610
const word ^TOP = $0600
byte b = 3
byte table[12]
word r1, r2
byte r3
proc main()
    table[11] = 7
    r1 = SCREEN - TOP + b
    r2 = (SCREEN - TOP) * b
    r3 = table[b + (SCREEN - TOP)]
end
;; expect r1 = 11, r2 = 24, r3 = 7
;; code main =0 (SBC|LSR|ROR)
;; code main =1 (LDX|LDY) _B
;; code main =1 _TABLE\+8

;; case constants-in-front-of-and-behind-a-pointer  rule: PTR-3, PTR-15
; The part of the constant that an index register can hold is added by the CPU for free.
byte a[700]
word wa[20]
long la[10]
byte ^q
word ^pw
long ^pl
byte i = 0, j = 7, r[7]
word w = 350, x[3]
long y
proc fill()
    word k
    for k = 0 to 700
        a[k] = low(k) ^ high(k)
    end
    for k = 0 to 20
        wa[k] = k * 1000
    end
    for k = 0 to 10
        la[k] = $10000 + k
    end
end
proc main()
    fill()
    q = @a + 5
    pw = wa
    pl = @la[1]
    r[0] = q[i - 1]
    r[1] = (q + i - 5)^
    r[2] = q[w - 300]
    r[3] = (q + i + 300)^
    r[4] = q[(j & 3) + 1]
    q[j - 1] = 99
    r[5] = a[11]
    r[6] = q[j * 40 + 10]
    x[0] = pw[(j & 3) + 1]
    x[1] = pw[j - 1]
    pw[(j & 7) * 2] = 77
    x[2] = wa[14]
    y = pl[(j & 1) - 2] + pl[j & 3]
end
;; expect r = {4, 0, 55, 48, 9, 99, 38}
;; expect x = {4000, 6000, 77}
;; expect y = $20004

;; case bounded-index-behind-a-pointer-in-zero-page  rule: PTR-15
; The whole distance is in Y: (p),Y without another address.
byte a[32]
word wa[16]
long la[16]
byte ^q #ZP
word ^pw #ZP
long ^pl #ZP
byte i, r[2]
word x[2]
long y
proc take()
    q = a
    pw = wa
    pl = la
    r[0] = q[(i & 7) + 2]
    x[0] = pw[i & 7]
    y = pl[(i & 3) + 1]
    q[i >> 2] = 50
    pw[(i & 3) + 1] = 60
end
proc main()
    for i = 0 to 16
        a[i] = i + 1
        wa[i] = i * 300
        la[i] = i * 70000
    end
    i = 13
    take()
    r[1] = a[3]
    x[1] = wa[2]
end
;; expect r = {8, 50}
;; expect x = {1500, 60}
;; expect y = 140000
;; code take =0 _TMP0

;; case constant-in-front-of-a-volatile-pointer  rule: VOL-7, PTR-15
; q[i - 1] of ordinary data may be read from one page below with Y = 255.  A 6502 reads the wrong page, too, on the way: not for a hardware register.
byte a[10] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10}
byte ^p
volatile byte ^q
byte i = 0, r1, r2
proc main()
    p = @a + 4
    q = @a + 4
    r1 = p[i - 1]
    second()
end
proc second()
    r2 = q[i - 1]
end
;; expect r1 = 4
;; expect r2 = 4
;; code second =0 LDY #\$FF

;; case constant-pointer-into-the-zero-page-with-a-multiple-of-a-variable  rule: PTR-3, PTR-15
; $F0 + 20 * 2 is behind the zero page.
const byte ^P = $F0
byte i = 3, j = 20, r[2]
word x[2]
proc main()
    P[i * 2] = 17
    P[j * 2] = 18
    r[0] = P[6]
    r[1] = P[40]
    x[0] = @P[i * 2]
    x[1] = @P[j * 2]
end
;; expect r = {17, 18}
;; expect x = {$F6, $0118}
;; writes $00F6-$0118

;; case element-with-an-index-beside-data-at-a-computed-distance-behind-a-pointer  rule: PTR-3, PTR-7, ARR-7
; the computation of the distance (a call, a sum of 16 bits, a product) needs the register in which the index of the element could wait
byte ba[8] = { 1, 2, 4, 8, 16, 32, 64, 128 }
word wa[4] = { 10, 20, 30, 40 }
word wb[4] = { 0, 0, 500, 0 }
long la[4] = { 100, 1000, 70000, 5 }
byte ^pb = @ba[0]
word ^pw = @wa[0]
word ^pe = @wa[3]
word w = 2
byte i = 1
byte c = 0, d = 0

func byte f(byte n)
    return wa[n] / 10
end

proc main()
    la[i] += pb[f(i)]                               ; f(1) = 2: 1000 + 4
    la[i + 1] |= (pb + (pe - @wa[0] & 1))^          ; the distance 3 & 1 = 1: 70000 | 2
    la[ba[i] + 1] = pb[f(2)]                        ; la[3] = ba[3]
    la[i - 1] = la[i - 1] - pb[(i + 2) * 2 + 1]     ; 100 - 128
    wb[i] = pb[(w & 3) * 3]                         ; ba[6]
    wb[i - 1] = pw[f(1)]                            ; wa[2]
    wb[i + 1] += pw[(w & 1) + f(0)]                 ; 500 + wa[1]
    wb[ba[i] + 1] = pw[f(i) + 1] ^ pb[i]            ; wa[3] ^ 2
    if la[i] == pb[f(i)] + 1000
        c = 1
    end
    if wb[i] < pw[f(i - 1)]                         ; 64 < 20
        d = 1
    end
end
;; expect la = {$FFFFFFE4, 1004, 70002, 8}
;; expect wb = {30, 64, 520, 42}
;; expect c = 1
;; expect d = 0

;; case index-behind-a-pointer-below-0-and-above-255  rule: PTR-3, PTR-5, EXPR-5
; An element of big is the sum of the bytes of its index: 299 gives 44, 556 gives 46.  The pointer is in the middle of the array.
byte big[600], u[2] = {0, 255}, b = 255, c = 15, d = 240, z = 0, r[9]
byte ^p = @big[300]
word w = 510, v = 513, i, x[3]
proc main()
    for i = 0 to 600
        big[i] = low(i) + high(i)
    end
    r[0] = p[u[0] - 1]
    r[1] = p[u[1] + 1]
    r[2] = p[(d | c) + 1]
    r[3] = p[(w % 10) - 1]
    r[4] = p[v % 257]
    r[5] = p[b + 1]
    r[6] = p[~b]                        ; -256: big[44]
    r[7] = p[(c - 16) / (z | 1) + 1]    ; 65535 + 1
    r[8] = p[1 - (z + 2)]               ; -1
    x[0] = p[256]
    x[1] = p[b + 1]
    x[2] = p[u[0] + 3]
end
;; expect r = {44, 46, 46, 44, 46, 46, 44, 45, 44}
;; expect x = {46, 46, 48}

;; case element-at-the-end-of-a-page-behind-a-pointer  rule: PTR-3, PSTRUCT-1
; The element 127 of pw takes the bytes 254 and 255, the word of ps[85] the bytes 255 and 256.
struct Odd
    word v
    byte k
end
word wa[130], r[5]
Odd list[87]
word ^pw = @wa[0]
Odd ^ps = @list[0]
long l
proc main()
    wa[127] = 1000
    wa[128] = 1001
    list[85] = {2000, 77}
    list[0] = {5, 6}
    r[0] = pw[127]
    r[1] = pw[128]
    r[2] = ps[85].v
    l = ps[85].v
    pw[127] = ps[85].v
    ps[85].v = pw[128]
    r[3] = list[85].v
    r[4] = wa[127]
end
;; expect r = {1000, 1001, 2000, 1001, 2000}
;; expect l = 2000

;; case distance-of-long-elements-that-passes-65536  rule: PTR-3, EXPR-5
; 16384 elements of 4 bytes are 65536 bytes.
long la[3] = {5, 70000, 9}, r[2]
long ^p = @la[1]
byte b = 4
proc main()
    r[0] = (@la[0] + (b + 16381))^
    r[1] = (p + (b + 16379))^
end
;; expect r = {70000, 5}

;; case address-of-an-element-with-two-indices-behind-a-pointer  rule: PSTRUCT-1, PTR-1
struct Table
    byte k
    byte f[4][5]
end
Table t
Table ^p = @t
byte b = 7, c = 6, r
byte ^q
proc main()
    t.f[3][2] = 99
    q = @p^.f[b & 3][c & 3]
    r = q^
end
;; expect r = 99

;; case memory-as-an-array-that-begins-at-0  rule: PTR-3
const byte ^MEM = 0
byte x = 55, y = 66, r[2]
word w
proc main()
    w = @x
    r[0] = MEM[w]
    w = @y
    r[1] = MEM[w]
end
;; expect r = {55, 66}

;; case index-behind-a-pointer-one-below-a-computed-value  rule: PTR-3, EXPR-5
; 2 / 3 - 1, (2 >> 3) - 1 and (4 & 3) - 1 are -1: the byte in front of the pointer, not the one 255 bytes behind it.
byte a[400], b = 2, c = 4, r[3]
byte ^p = @a[100] #zp
proc main()
    a[99] = 21
    a[355] = 5
    r[0] = p[b / 3 - 1]
    r[1] = p[(b >> 3) - 1]
    r[2] = p[(c & 3) - 1]
end
;; expect r = {21, 21, 21}

;; case distance-behind-an-array-that-passes-65536  rule: PTR-3, EXPR-5
; The offset has 16 bits: 32770 + 32767 is 1.
long la[4] = {100, 200, 300, 400}, l
word w = 32770
proc main()
    l = (@la[0] + (w + 32767))^
end
;; expect l = 200

;; case words-behind-a-pointer-and-two-arrays-with-indices  rule: PTR-3, ASSIGN-1
; Y counts the bytes behind the pointer: only one other index fits into X.
word t[4] = {10, 20, 30, 40}, u[4] = {1, 2, 3, 4}, wa[8] = {0, 0, 0, 0, 0, 0, 0, 0}
byte i = 2, j = 1, k = 3, b = 3
word ^p = @wa[4] #zp
proc main()
    p[i & 3] = t[j] + u[k]
    p[0] = t[j >> 1]
    p[1] = t[(b & 15) / 3]
    p[-1] = t[j]
end
; p[2] = t[1] + u[3], p[0] = t[0], p[1] = t[1], p[-1] = t[1]
;; expect wa = {0, 0, 0, 20, 10, 20, 24, 0}

;; case address-of-peek-with-larger-factors  rule: FN-10, EXPR-5
; $0610 + 5 * 256 - 288 is $09F0, $0610 + 5 * 128 - 400 is $0700, $0610 + 2 * 256 - 272 is $0700, $0100 + 2 * 768 is $0700.
word base = $0610
byte b = 5, i = 2, r[4]
proc main()
    poke($0700, 1)
    poke($09F0, 2)
    r[0] = peek(base + b * 256 - 288)
    r[1] = peek(base + (b << 7) - 400)
    r[2] = peek(base + (i << 8) - 272)
    r[3] = peek($0100 + i * 768)
end
;; expect r = {2, 1, 1, 1}
;; writes $0700, $09F0

;; case pointer-moved-by-256-between-two-reads  rule: PTR-3
; Only the high byte of the pointer changes: what was read through it before says nothing any more, also with -O1.
byte a[520], x, y, z
byte ^p = @a[1] #zp
proc main()
    a[1] = 5
    a[257] = 6
    a[513] = 7
    x = p^
    p += 256
    y = p^
    p += 256
    z = p^
end
;; expect x = 5, y = 6, z = 7
;; code MAIN >=2 INC _P\+1

;; case pointer-and-word-and-seven-pages  rule: PTR-3
; Seven times INX is longer than the addition of the high byte.
byte a[6000], r[2]
byte ^p = @a, ^q
word w = 1000
proc main()
    a[2792] = 1
    a[4584] = 2
    q = p + w + 1792
    r[0] = q^
    q = p + (w + 1792) + 1792
    r[1] = q^
end
;; expect r = {1, 2}

;; case first-element-of-an-array-field-and-of-a-row-with-an-index  rule: PTR-2, STRUCT-10
; Everything is in zero page: the address of an array there is no pointer.
struct item
  word k
  byte data[4]
  byte m[2][2]
end
item x #zp
item sa[3] #zp
byte g[2][2] = {{1, 2}, {3, 4}} #zp
byte r[5], i = 1
proc main()
    x.data[0] = 5
    sa[1].data[0] = 6
    sa[1].m[1][0] = 7
    r[0] = x.data^
    r[1] = sa[i].data^
    r[2] = sa[i].m[i]^
    r[3] = g[i]^
    sa[i].data^ = 8
    r[4] = sa[1].data[0]
end
;; expect r = {5, 6, 7, 3, 8}
