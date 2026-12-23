; Arrays as a whole: what can be assigned to the name of an array.

;; case copy-of-an-array  rule: ARR-22
byte bytes[3], other_bytes[3] = {1, 2, 3}
word words[2][2], other_words[2][2] = {{1000, 2000}, {3000, 4000}}
long longs[200], other_longs[200]
byte ^pointers[2], ^others[2] = {@bytes[0], @bytes[2]}
word i, sum = 0
byte behind = 77, through
proc main()
    for i = 0 to 200
        other_longs[i] = i
        longs[i] = 7
    end
    bytes = other_bytes
    words = other_words
    longs = other_longs
    pointers = others
    for i = 0 to 200
        sum += loww(longs[i])
    end
    through = pointers[1]^
end
;; expect bytes = {1, 2, 3}, words = {1000, 2000, 3000, 4000}, sum = 19900, through = 3, behind = 77

;; case number-into-an-array  rule: ARR-22
byte a[3]
proc main()
    a = 5
end
;; error 3:5: Cannot assign to an array, only another array can be copied into an array variable: a = b

;; case pointer-into-an-array  rule: ARR-22
byte a[3]
byte ^p
proc main()
    a = p
end
;; error 4:5: Cannot assign to an array, only another array can be copied into an array variable: a = b

;; case string-into-an-array  rule: ARR-22
byte a[3]
proc main()
    a = "ab"
end
;; error 3:5: Cannot assign to an array, only another array can be copied into an array variable: a = b

;; case compound-assignment-to-an-array  rule: ARR-22
byte a[3]
proc main()
    a += 1
end
;; error 3:5: Cannot assign to an array, only another array can be copied into an array variable: a = b

;; case row-into-a-row  rule: ARR-22
byte a[2][3]
proc main()
    a[0] = a[1]
end
;; error 3:6: Cannot assign to an array, only another array can be copied into an array variable: a = b

;; case array-into-a-field  rule: ARR-22
struct Bag
    byte things[3]
end
Bag one
byte a[3]
proc main()
    one.things = a
end
;; error 7:9: Cannot assign to an array, only another array can be copied into an array variable: a = b

;; case copy-of-a-smaller-array  rule: ARR-22
byte a[4], b[3]
proc main()
    a = b
end
;; error 3:5: Array 'B' has another type or size than 'A' and cannot be copied into it

;; case copy-of-another-type  rule: ARR-22
word a[2]
byte b[4]
proc main()
    a = b
end
;; error 4:5: Array 'B' has another type or size than 'A' and cannot be copied into it

;; case index-with-a-carry  rule: EXPR-5, ARR-8
; An index has 16 bits: 200 + 150 is 350, and 100 - 200 + 300 is 200.
word far[400]
byte small[20]
byte b = 200, c = 100
byte ^p = @small[10]
proc main()
    far[b + 150] = 1
    far[c - b + 300] = 2
    p[c - b + 98] = 3           ; 2 elements before p
    b = far[350] + far[200] * 10 + small[8] * 20
end
;; expect b = 81

;; case name-of-an-array-is-its-address  rule: PTR-2, CALL-24
byte a[3] = {5, 6, 7}
word g[2][2] = {{1, 2}, {3, 4}}
byte ^p = a
byte r1, r2, r3
word w
func byte first(byte ^q)
    return q^
end
proc main()
    r1 = a^
    r2 = (a + 1)^
    r3 = first(a) + first(p + 2)
    a^ = 9
    w = g[1]^ * 10 + (g[0] + 1)^
end
;; expect r1 = 5, r2 = 6, r3 = 12, a = {9, 6, 7}, w = 32

;; case constant-index-that-depends-on-the-width  rule: EXPR-5, CONST-13
; -5 / 7 in 16 bits is 65531 / 7 = 9361; 9361 & 3 is 1.
word list[4] = {10, 11, 12, 13}
word r
proc main()
    r = list[(-5 / 7) & 3]
end
;; expect r = 11

;; case index-with-a-division-of-a-borrow  rule: EXPR-5, ARR-8
; In 16 bits: (5 - 200) / 7 is 65341 / 7 = 9334, & 3 is 2; (b + 255) / 2 is 130, & 3 is 2; !(b - 5) is 1.
byte small[4] = {10, 11, 12, 13}
byte b = 5
byte r1, r2, r3, r4
proc main()
    r1 = small[(b - 200) / 7 & 3]
    r2 = small[(b + 255) / 2 & 3]
    r3 = small[(b + 251) >> 8]
    r4 = small[!(b - 5)]
end
;; expect r1 = 12, r2 = 12, r3 = 11, r4 = 11

;; case index-with-a-large-shift-count  rule: EXPR-5, EXPR-17
; The count 65534 is a word: the index has its type, also when the count is replaced by a smaller one with the same effect.
struct Point
    byte x
    word y
end
struct Item
    byte kind
    long total
    Point at
end
enum word Place
    FAR = -2
end
Item items[2] = {{8, 5, {10, 11}}, {12, 13, {14, 15}}}
byte ba[2] = {10, 20}
byte r, s
proc main()
    r = items[(ba[0] >> Place.FAR & 1)].at.x
    s = items[(ba[1] >> 60000 | 1)].at.x
end
;; expect r = 10, s = 14

;; case elements-of-every-type  rule: ARR-1, ARR-7
struct Point
    byte x
    word y
end
union Both
    word w
    byte b[2]
end
byte bs[2] = {1, 2}
word ws[2] = {300, 400}
long ls[2] = {70000, 5}
byte ^ps[2] = {@bs[0], @bs[1]}
Point pts[2] = {{1, 2}, {3, 4}}
Both us[2] = {{$1234}, {$5678}}
byte r1, r3, r4
word r2
long r5
proc main()
    bs[1] = 7
    r1 = bs[1] + ps[0]^
    r2 = ws[1] - ws[0]
    r3 = pts[1].x + low(pts[1].y)
    r4 = us[1].b[1]
    r5 = ls[0] + ls[1]
end
;; expect r1 = 8, r2 = 100, r3 = 7, r4 = $56, r5 = 70005

;; case size-zero  rule: ARR-2
byte a[0]
proc main()
end
;; error 1:6: Array dimension must be positive

;; case size-from-a-variable  rule: ARR-2
byte n = 3
byte a[n]
proc main()
end
;; error 2:6: 'N' is not a const

;; case too-few-values  rule: ARR-4
byte a[3] = {1, 2}
proc main()
end
;; error 1:8: Array initializer size mismatch: 2 value(s) for 3 element(s)

;; case too-many-values  rule: ARR-4
byte a[2] = {1, 2, 3}
proc main()
end
;; error 1:8: Array initializer size mismatch: 3 value(s) for 2 element(s)

;; case one-number-for-an-array  rule: ARR-6
byte a[10] = 0
proc main()
end
;; error 1:6: Invalid array initializer

;; case long-index  rule: ARR-9
byte a[3]
long l = 1
byte r
proc main()
    r = a[l]
end
;; error 5:11: Array index must be BYTE or WORD, use LOWW() for a LONG value

;; case pointer-index  rule: ARR-9
byte a[3]
byte ^p = @a
byte r
proc main()
    r = a[p]
end
;; error 5:11: Array index must be BYTE or WORD, not a pointer

;; case constant-index-of-a-long-type  rule: ARR-9
; The value of a constant decides: 70000 - 69999 is 1.
byte a[3] = {4, 5, 6}
const long BIG = 70000
byte r
proc main()
    r = a[BIG - 69999]
end
;; expect r = 5

;; case constant-index-outside  rule: ARR-10
byte a[3]
byte r
proc main()
    r = a[3]
end
;; error 4:11: Array index 3 is out of bounds for array dimension 0 with size 3

;; case negative-constant-index  rule: ARR-10
byte a[3]
byte r
proc main()
    r = a[-1]
end
;; error 4:11: Array index cannot be negative: -1

;; case order-of-the-dimensions  rule: ARR-11, ARR-13
; The last index changes first; one list for every row, or all values in a row.
byte g[2][3] = {{1, 2, 3}, {4, 5, 6}}
byte flat[2][3] = {1, 2, 3, 4, 5, 6}
byte r1, r2, r3
proc main()
    byte ^p = @g
    r1 = p[4]
    r2 = flat[1][2]
    r3 = g[1][0]
end
;; expect r1 = 5, r2 = 6, r3 = 4

;; case array-of-65536-bytes  rule: ARR-12
byte a[65536]
proc main()
end
;; error 1:6: Array 'A' has 65536 bytes, more than fit into memory

;; case array-behind-the-memory  rule: ARR-12
byte a[2] @ $FFFF
proc main()
end
;; error 1:13: 'A' has 2 bytes at $FFFF and ends behind $FFFF

;; case first-size-left-out  rule: ARR-15, ARR-3
; The size of the first dimension comes from the list: three rows.
byte rows[][2] = {{1, 2}, {3, 4}, {5, 6}}
byte r
word n
proc main()
    r = rows[2][1]
    n = @rows[2][1] - @rows
end
;; expect r = 6, n = 5

;; case second-size-left-out  rule: ARR-15
byte rows[2][] = {{1, 2}, {3, 4}}
proc main()
end
;; error 1:6: Only the size of the first dimension can be left out

;; case row-of-an-array  rule: ARR-16
byte grid[3][2] = {{1, 2}, {3, 4}, {5, 6}}
byte r
proc main()
    byte ^row = grid[2]
    r = row[1]
end
;; expect r = 6

;; case string-for-a-word-array  rule: ARR-21
word w[3] = "ab"
proc main()
end
;; error 1:13: String only allowed for byte array

;; case size-with-a-call  rule: ARR-2
func byte f()
    return 2
end
byte a[f()]
proc main()
end
;; error 4:6: Constant expression required

;; case array-without-a-size-and-a-list  rule: ARR-3
byte a[]
proc main()
end
;; error 1:6: Array size required

;; case size-from-a-flat-list  rule: ARR-3
byte a[] = {5, 6, 7}
byte n
proc main()
    n = a[2]
end
;; expect n = 7

;; case size-from-a-flat-list-limits-the-index  rule: ARR-3, ARR-10
byte a[] = {5, 6, 7}
proc main()
    a[3] = 1
end
;; error 3:7: Array index 3 is out of bounds for array dimension 0 with size 3

;; case rows-from-a-flat-list  rule: ARR-3, ARR-13
byte m[][2] = {1, 2, 3, 4}
byte n
proc main()
    n = m[1][1]
end
;; expect n = 4

;; case rows-from-a-flat-list-limit-the-index  rule: ARR-3, ARR-10
byte m[][2] = {1, 2, 3, 4}
proc main()
    m[2][0] = 1
end
;; error 3:7: Array index 2 is out of bounds for array dimension 0 with size 2

;; case flat-list-without-full-rows  rule: ARR-4
; The number of rows is rounded up, then every row needs all of its values.
byte m[][2] = {1, 2, 3}
proc main()
end
;; error 2:6: Array initializer size mismatch: 3 value(s) for 4 element(s)

;; case dimension-of-one  rule: ARR-2
byte a[1] = {9}
byte n
proc main()
    n = a[0]
end
;; expect n = 9

;; case string-for-pointers  rule: ARR-21
byte ^p[] = "abc"
proc main()
end
;; error 1:13: String only allowed for byte array

;; case string-for-rows-without-their-number  rule: ARR-3, ARR-15
; A string alone gives only the size of an array with one dimension, as in C; rows need a list: {"ab"}.
byte a[][3] = "ab"
proc main()
end
;; error 2:6: Array size required

;; case string-for-a-block-of-rows  rule: ARR-19
; A string is a row (the last dimension), not a block of several rows.
byte cube[2][2][3] = {"ab", {"c", "d"}}
proc main()
end
;; error 2:23: Initializer of an array must be a list

;; case string-that-fills-the-array  rule: ARR-17, ARR-18
byte a[3] = "ab"
proc main()
end
;; expect a = {97, 98, 0}

;; case string-without-room-for-its-zero  rule: ARR-18
byte a[3] = "abc"
proc main()
end
;; error 1:6: String length 3 + 1 = 4 exceeds array size 3

;; case size-with-a-complement  rule: ARR-2, CONST-12
; A size has 16 bits: ~$FFF0 is 15.
byte a[~$FFF0]
proc main()
    a[15] = 1
end
;; error 4:7: Array index 15 is out of bounds for array dimension 0 with size 15

;; case array-of-65535-bytes  rule: ARR-12
; The largest array without an address (only compiled: it does not fit beside the program).
;; compile
byte a[65535]
proc main()
    a[65534] = 1
end

;; case struct-as-an-index  rule: ARR-9
struct P
    byte x
end
P one
byte a[2]
byte r
proc main()
    r = a[one]
end
;; error 8:11: Array index must be BYTE or WORD, not a struct

;; case index-out-of-an-array-field  rule: ARR-10, STRUCT-10
struct S
    byte a[2]
end
S st
proc main()
    st.a[2] = 1
end
;; error 6:10: Array index 2 is out of bounds for struct field dimension 0 with size 2


;; case array-field-as-an-address  rule: ARR-23, PTR-9
; Like the name of an array, an array field without an index is its address: compared, assigned, moved.
struct S
    byte a[2]
    word w[3]
end
S st = {{7, 8}, {100, 200, 300}}
byte ^p
byte ^p2
word ^pw
word w
byte same, first, second
word third
proc main()
    p = @st
    same = st.a == p
    p2 = st.a
    w = st.a
    first = p2^
    second = (st.a + 1)^
    pw = st.w + 2
    third = pw^
end
;; expect same = 1, first = 7, second = 8, third = 300

;; case array-field-as-an-argument-and-a-result  rule: ARR-23, CALL-14
struct S
    byte a[2]
    byte k
end
S st = {{7, 8}, 9}
S arr[2] = {{{1, 2}, 3}, {{4, 5}, 6}}
S ^ps = @st
byte r1, r2, r3, r4, r5
func byte second(byte ^q)
    return q[1]
end
func byte ^field_of(S ^s)
    return s^.a
end
byte ^g = st.a
proc main()
    byte ^l = arr[1].a
    r1 = second(st.a)
    r2 = second(ps^.a)
    r3 = field_of(@arr[0])^
    r4 = g[1] + l^
    r5 = st.a == @st.a[0]
end
;; expect r1 = 8, r2 = 8, r3 = 1, r4 = 12, r5 = 1

;; case array-field-in-a-byte  rule: ARR-23, TYPE-9
struct S
    byte a[2]
end
S st
byte b
proc main()
    b = st.a
end
;; error 7:12: An address does not fit into a BYTE, use LOW() or HIGH()

;; case unclosed-index-in-an-expression  rule: ARR-7
byte cells[4]
byte r
proc main()
    r = cells[1
end
;; error 5:1: Expected ']' after subscript

;; case unclosed-index-in-a-target  rule: ARR-7
byte cells[4]
proc main()
    cells[1 = 5
end
;; error 3:13: Expected ']' after subscript

;; case long-index-of-a-pointer  rule: ARR-9, PTR-15
byte ^p
long l
byte r
proc main()
    r = p[l]
end
;; error 5:11: Array index must be BYTE or WORD, use LOWW() for a LONG value

;; case address-of-an-array-field  rule: ARR-23, ADDR-1
; @st.a and st.a are the same address.
struct S
    byte k
    byte a[3]
end
S st = {1, {7, 8, 9}}
byte ^p
byte r, same
proc main()
    p = @st.a
    r = p[2]
    same = @st.a == st.a
end
;; expect r = 9, same = 1

;; case array-field-of-an-element-with-a-variable-index  rule: ARR-23
; arr[i].a without an index is the address of the field of element i: in a word, as a pointer, in LOW and HIGH and in a loop
struct S
    byte k
    byte a[3]
end
S arr[3] = {{1, {2, 3, 4}}, {5, {6, 7, 8}}, {9, {10, 11, 12}}}
byte i = 2
byte ^p
word w
byte r1, r2, same, low_same, high_same
byte sum = 0
proc main()
    w = arr[i].a
    p = w
    r1 = p^
    p = arr[i].a + 1
    r2 = p^
    same = w == @arr[i].a[0]
    low_same = LOW(arr[i].a) == LOW(w)
    high_same = HIGH(arr[i].a) == HIGH(w)
    for i = 0 to 3
        p = arr[i].a
        sum += p[2]
    end
end
;; expect r1 = 10, r2 = 11, same = 1, low_same = 1, high_same = 1, sum = 24

;; case copy-of-an-array-of-pointers-to-structs  rule: ARR-22, PTR-12
struct Pt
    byte x
end
Pt pa, pb
Pt ^a[2] = {@pa, @pb}
Pt ^b[2]
byte r
proc main()
    b = a
    r = b[1] == @pb
end
;; expect r = 1

;; case indices-of-every-width  rule: ARR-8, PTR-15
; a word index with a long constant, low words of longs, a comparison, a byte part of a word, peek() behind a page (from the
; older test 361)
const long FIVE = 5
byte small[10] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}
word ws[10] = {100, 101, 102, 103, 104, 105, 106, 107, 108, 109}
byte row[4] = {40, 41, 42, 43}
byte ^pa[3]
word adr
word w = 2
long l = $70002
byte data[300]
word r[6] @ $9C40
proc main()
    pa[1] = @row
    adr = @data
    data[258] = 77
    r[0] = small[w + FIVE]
    r[1] = pa[loww(l - 1)][loww(l)]
    r[2] = small[l == $70002]
    r[3] = peek(adr + 258)
    r[4] = ws[low(w)]
    for l = 0 to 600
    end
    r[5] = loww(l)
end
;; expect r = {word 7, 42, 1, 77, 102, 600}
;; writes $9C40-$9C4B

;; case last-element-of-a-page-and-a-local-array-of-pointers  rule: ARR-8, PTR-1
; index 255 of an array of 256 bytes; a local array of pointers to a local (from the older test 252)
byte gb[256]
byte r1, r2
proc main()
    byte j = 255
    byte ^pa[3]
    byte x = 99
    pa[1] = @x
    gb[255] = $AB
    r1 = 0
    if gb[j] == $AB
        r1 = 1
    end
    r2 = pa[1]^
end
;; expect r1 = 1, r2 = 99

;; case word-array-with-an-odd-number-of-columns  rule: ARR-11, FOR-1
; the stride of a row is 3 words (from the older test 255)
const byte ROWS = 4
const byte COLS = 3
word wm[4][3]
proc main()
    byte i
    byte j
    for i = 0 to ROWS
        for j = 0 to COLS
            wm[i][j] = i * $100 + j
        end
    end
end
;; expect wm = {0, 1, 2, 256, 257, 258, 512, 513, 514, 768, 769, 770}

;; case long-constant-as-an-index  rule: ARR-9
; from the older test 190-index-constant-too-large
const long FAR = 70000
byte ^p
byte b
proc main()
    b = p[FAR]
end
;; error 6:11: Array index must be BYTE or WORD, 70000 is too large

;; case constant-two-dimensional-array-as-a-pointer-argument  rule: ARR-16, CONST-5
; (from the older test 395)
const byte c_a[2][2] = {{1, 2}, {3, 4}}
byte total
proc keep(byte ^from, byte n)
    byte i
    total = 0
    for i = 0 to n
        total += from[i]
    end
end
proc main()
    keep(@c_a, 4)
end
;; expect total = 10
