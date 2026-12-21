; Pointers: arithmetic, distances, pointers in fields.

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

