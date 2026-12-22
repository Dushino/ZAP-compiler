; Pointers: arithmetic, distances, pointers in fields.

;; case old-form-of-a-local-pointer  rule: PTR-1
; `^byte p` in a routine is `byte ^p`, for the first name only
byte x = 5
byte r1, r2
proc main()
    ^byte p, q
    p = @x
    q = 7
    r1 = p^
    r2 = q
end
;; expect r1 = 5, r2 = 7

;; case old-form-of-a-global-pointer  rule: PTR-1
^byte p
proc main()
end
;; error 1:1: Expected declaration, PROC, FUNC, STRUCT, or UNION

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
;; error 2:12: Constant expression required

;; case address-as-the-size-of-an-array  rule: ADDR-7
byte g
byte arr[@g]
proc main()
end
;; error 2:6: Constant expression required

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

;; case computed-address-as-a-target  rule: PTR-7
byte ^p
proc main()
    (p + 1) = 5
end
;; error 3:13: Expected '^' after parenthesized expression in assignment target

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
;; error 3:15: Expected ']' after subscript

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
