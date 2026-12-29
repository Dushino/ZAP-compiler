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
;; error 1:8: Array dimension must be positive

;; case size-from-a-variable  rule: ARR-2
byte n = 3
byte a[n]
proc main()
end
;; error 2:8: 'N' is not a const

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
;; error 4:8: Constant expression required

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

;; case size-that-breaks-a-rule-of-an-operator  rule: FN-4, ARR-2
byte a[loww(7)]
proc main()
end
;; error 1:13: LOWW() requires a LONG argument

;; case constant-index-that-depends-on-the-width-behind-the-array  rule: ARR-10, EXPR-5, CONST-13
; an index has 16 bits: -5 >> 1 is 32765
byte a[4], r
proc main()
    r = a[-5 >> 1]
end
;; error 4:14: Array index 32765 is out of bounds for array dimension 0 with size 4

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
;; error 5:1: Expected ']', got keyword 'END'

;; case unclosed-index-in-a-target  rule: ARR-7
byte cells[4]
proc main()
    cells[1 = 5
end
;; error 3:13: Expected ']', got '='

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

;; case string-as-array-and-as-pointer  rule: ARR-17, ARR-20
; the same text is stored once when it needs no more than one 0 behind it; a longer rest of the array is cleared
byte a[6] = "hello"
byte ^p = "hello"
byte b[15] = "hello"
byte r[4]
proc main()
    r[0] = a[4]
    r[1] = a[5]
    r[2] = p[4]
    r[3] = p[5]
end
;; expect a = {104, 101, 108, 108, 111, 0}, b = {104, 101, 108, 108, 111, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}
;; expect r = {111, 0, 111, 0}

;; case element-and-field-plus-a-constant-as-an-index  rule: ARR-8
; the assembler adds the distance to the address
struct Pos
    byte x
    byte y
end
byte a[20] = {0, 1, 4, 9, 16, 25, 36, 49, 64, 81, 100, 121, 144, 169, 196, 225, 0, 0, 0, 0}
byte n[4] = {3, 5, 7, 11}
volatile byte v = 9
Pos s = {4, 12}
byte r[4]
proc main()
    r[0] = a[n[2] + 1]
    r[1] = a[s.y - 2]
    r[2] = a[v + 1]
    r[3] = a[v - 3]
end
;; expect r = {64, 100, 100, 36}
;; code main =2 LDA _A\+1,[XY]$
;; code main =1 LDA _A-2,[XY]$
;; code main =1 LDA _A-3,[XY]$
;; code main =0 \b(IN|DE)[XY]$

;; case element-and-variable-plus-four-as-an-index  rule: ARR-8
; a larger distance as well
byte a[20] = {0, 1, 4, 9, 16, 25, 36, 49, 64, 81, 100, 121, 144, 169, 196, 225, 0, 0, 0, 0}
byte n[4] = {3, 5, 7, 11}
volatile byte v = 9
byte r[2]
proc main()
    r[0] = a[n[2] + 4]
    r[1] = a[v - 4]
end
;; expect r = {121, 25}
;; code main =0 \b(ADC|SBC) #
;; code main =0 \b(IN|DE)[XY]$

;; case two-indices-in-a-large-array-outside-of-loops  rule: ARR-11
; the second element needs its own address, also when a row has 8 bytes
byte m[50][8]
byte i = 40
byte j = 3
byte k = 6
byte r[3]
proc main()
    m[i][j] = 1
    m[i][k] = 2
    m[j][k] = 3
    r[0] = m[40][3]
    r[1] = m[40][6]
    r[2] = m[3][6]
end
;; expect r = {1, 2, 3}

;; case computed-words-into-elements-in-zero-page  rule: ARR-7, DECL-17
; the value is in A and X, the index goes into Y
word zw[8] #ZP
word a, b
byte i = 3
word w = $1200
func word f(word v)
    return v + 5
end
proc main()
    zw[i] = f(w)
    zw[i + 1] = w * 3
    a = zw[3]
    b = zw[4]
end
;; expect a = $1205, b = $3600

;; case index-that-overflows-8-bits-on-the-way  rule: EXPR-5, ARR-8, EXPR-17
; An index has 16 bits: 300 / 100, 250 / 256, a shift by 256; the operands of a comparison and of ! have their own width (EXPR-9)
byte t[8] = {10, 11, 12, 13, 14, 15, 16, 17}
byte r1, r2, r3, r4, r5, r6, r7, r8, r9, r10
byte one
proc main()
    byte i = 100
    one = 1
    r1 = t[(i + 200) / 100]             ; 3
    r2 = t[250 / (i + 156)]             ; 0
    r3 = t[one + (i + 200) / 100]       ; 4
    r4 = t[5 - (i + 200) / 100]         ; 2
    r5 = t[-((i + 200) / 100) + 5]      ; 2
    r6 = t[one << (i + 156)]            ; 1 << 256 = 0
    r7 = t[(i + 200) / 100 << one]      ; 6
    r8 = t[(i + 200) % 8]               ; 300 % 8 = 4
    r9 = t[!(i + 156) + 1]              ; !0 + 1 = 2
    r10 = t[4 >> ((i + 200) > 255)]     ; 44 > 255: 4 >> 0
end
;; expect r1 = 13, r2 = 10, r3 = 14, r4 = 12, r5 = 12
;; expect r6 = 10, r7 = 16, r8 = 14, r9 = 12, r10 = 14

;; case truth-of-a-division-as-an-index  rule: EXPR-5, ARR-8
; The operand of `!` and those of a comparison have a width of their own, 8 bits: (200 + 200) mod 256 is 144, 144 / 7 is 20.
byte a[4] = {10, 20, 30, 40}
byte b = 200, c = 56, x, y, z
proc main()
    x = a[(b + 200) / 7 == 20]
    y = a[!((b + c) / 7)]
    z = a[!((b + 200) / 7)]
end
;; expect x = 20, y = 20, z = 10

;; case low-byte-of-a-sum-as-an-index  rule: ARR-7, FN-1
; low() cuts the index to 8 bits: 254 + 3 is 1, 1 - 3 is 254
byte t[256]
byte i, r1, r2, r3, r4
proc main()
    for i = 0 to 255
        t[i] = i ^ $55
    end
    i = 254
    r1 = t[low(i + 3)]
    i = 253
    r2 = t[low(i + 4)]
    i = 1
    r3 = t[low(i - 3)]
    i = 1
    r4 = t[low(i - 4)]
end
;; expect r1 = $54, r2 = $54, r3 = $AB, r4 = $A8

;; case negative-number-plus-an-index  rule: ARR-8, EXPR-5
; The number is a part of the address, nothing is added when the program runs.
byte a[4] = {11, 12, 13, 14}
byte i = 3, r1, r2
proc main()
    r1 = a[-1 + i]
    r2 = a[i + ~1]
end
;; expect r1 = 13, r2 = 12
;; code MAIN =1 LDA _A-1,[XY]
;; code MAIN =1 LDA _A-2,[XY]

;; case index-minus-more-than-the-address-of-the-array  rule: EXPR-5, ARR-8
; The arrays are in zero page: label - 240 is no address that the linker accepts, the index is right nevertheless.
byte a[4] = {11, 12, 13, 14} #ZP
word wa[4] = {1001, 1002, 1003, 1004} #ZP
long la[2] = {100001, 100002} #ZP
byte i = 241
word w = 502
byte r1, r2, r3, r4, sum = 0
word s1, s2, wsum = 0
long l1
proc main()
    r1 = a[i - 240]
    r2 = a[-239 + i]
    r3 = a[w - 499]
    r4 = (@a + i - 240)^
    a[i - 241] = 99
    s1 = wa[i - 240]
    s2 = wa[w - 500]
    l1 = la[i - 240]
    for i = 250 to 254
        sum += a[i - 250]
        wsum += wa[i - 250]
    end
    for w = 600 to 604
        sum += a[w - 600]
        wsum += wa[w - 600]
    end
end
;; expect r1 = 12, r2 = 13, r3 = 14, r4 = 12, a = {99, 12, 13, 14}, s1 = 1002, s2 = 1003, l1 = 100002
;; expect sum = 20, wsum = 8020

;; case elements-in-front-of-an-index-at-the-begin-of-the-memory  rule: ARR-7, DECL-4
; An address below 0 goes on at $FFFF, and $FFFF,X at 0: the constant is a part of the address.
byte near[8] @ $0002
byte r1, r2
proc third(byte i)
    near[i - 3] = 33
    r1 = near[2]
end
proc fourth(byte i)
    near[i - 4] = 44
    r2 = near[3]
end
proc main()
    third(5)
    fourth(7)
end
;; expect r1 = 33, r2 = 44
;; writes $0002-$0009
;; code THIRD =1 STA \$FFFF,[XY]
;; code FOURTH =1 STA \$FFFE,[XY]

;; case elements-on-both-sides-of-the-end-of-zero-page  rule: ARR-7, DECL-4, PTR-15
; The address has 16 bits: element 20 of the array at $F0 is at $0104, not at $04.  Instructions with X (ASL, LDX with Y) have a short form
; that stays in zero page.
byte across[32] @ $00F0
word words[16] @ $00F0
const word ^SAME = $00F0
byte behind[8] @ $0102
byte n, i = 20, j = 10, k = 5, high1, high2
word copy, sum
proc main()
    for n = 0 to 32
        across[n] = n
    end
    across[i] <<= 1
    across[i] += 1
    words[j + 1] <<= 1
    copy = words[j]
    sum = SAME[j] + words[j + 1]
    high1 = high(words[j])
    behind[k - 3] = 99
    behind[k - 3] <<= 1
    high2 = peek($00F0 + i)
end
func word pick(byte at) #keep
    return words[at]
end
;; expect copy = $1529, sum = $4355, high1 = $15, high2 = 198
;; writes $00F0-$010F

;; case byte-index-in-an-array-of-257-bytes  rule: ARR-8, EXPR-5
; b + 1 is 256 here: the last element, not the first one
byte t[257]
byte r, s, first, last
proc main()
    byte b = 255, c = 255
    t[0] = 1
    t[256] = 2
    r = t[b + 1]
    s = t[(b & c) + 1]
    t[b + 1] = 7
    first = t[0]
    last = t[256]
end
;; expect r = 2, s = 2, first = 1, last = 7

;; case two-indices-that-are-products-or-sums  rule: ARR-7, EXPR-1
; Two different indices need two registers, the second one is computed while the first one waits
word wa[8] = {100, 200, 300, 400, 500, 600, 700, 800}
byte ba[4] = {3, 1, 0, 2}
word r1, r2, r3, r4, r5, r6
proc main()
    byte i = 1, j = 2, k = 6
    wa[i * 5] = wa[j * 3]               ; wa[5] = 700
    r1 = wa[5]
    wa[i + j] = wa[k - j]               ; wa[3] = 500
    r2 = wa[3]
    wa[i] = wa[k / 3]                   ; wa[1] = 300
    r3 = wa[1]
    wa[j] = wa[ba[j] + 7]               ; wa[2] = 800
    r4 = wa[2]
    wa[k] = wa[k / 3 + 5]               ; wa[6] = 800
    r5 = wa[6]
    wa[i] = wa[j + ba[i]]               ; wa[1] = wa[3] = 500
    r6 = wa[1]
end
;; expect r1 = 700, r2 = 500, r3 = 300, r4 = 800, r5 = 800, r6 = 500

;; case three-indices-in-one-statement  rule: ARR-7, EXPR-1
word wa[4] = {1000, 2000, 3000, 4000}
word wb[4] = {1, 2, 3, 4}
word wc[4] = {500, 600, 700, 800}
word r, s
proc main()
    byte i = 1, j = 2, k = 3
    wa[i] = wb[j] + wc[k]
    r = wa[1]
    wa[i] = wa[j] << 1
    s = wa[1]
end
;; expect r = 803, s = 6000

;; case index-with-a-call-in-a-shift  rule: EXPR-23, ARR-7
; f() is called for every element that the statement names
word wa[4] = {5, 6, 7, 8}
byte n, ok
func byte f()
    n += 1
    return n & 1
end
proc main()
    n = 0
    wa[f()] = wa[f()] << 1              ; wa[1] = 10 or wa[0] = 12
    ok = wa[0] + wa[1] == 5 + 10 || wa[0] + wa[1] == 12 + 6
end
;; expect n = 2, ok = 1

;; case elements-of-a-word-array-in-zero-page  rule: ARR-7, ARR-8, DECL-17
word zw[4] = {$1234, $2345, $3456, $4567}   #ZP
byte zb[5] = {1, 2, 3, 4, 5}                #ZP
long zl[2] = {$11223344, $55667788}         #ZP
word r1, r2
byte b1, b2, b3
long l
proc main()
    byte i = 2, j = 1
    word w1 = $0102, w2 = $0304
    r1 = zw[i]
    zw[i] = w1 + w2
    r2 = zw[2]
    zb[i] = 0
    b1 = zb[2]
    zb[i + 1] = zb[i - 1] + zb[i + 2]   ; 2 + 5
    b2 = zb[3]
    b3 = zb[4]
    l = zl[j]
    zl[j] = 0
    l += zl[1]
end
;; expect r1 = $3456, r2 = $0406
;; expect b1 = 0, b2 = 7, b3 = 5
;; expect l = $55667788

;; case elements-of-large-arrays-with-computed-indices  rule: ARR-8, EXPR-3
; The value waits while the address is computed: a word in TMP2, a long in MATH0
word wa[300]
long la[100]
word r1, r2
long l1, l2
proc main()
    word x = 200, y = 90
    long k = 64
    word w1 = $1111, w2 = $2222
    long m = $01020304
    wa[x + y] = w1 + w2
    r1 = wa[290]
    la[loww(k + y - 60)] = m * 2
    l1 = la[94]
    wa[loww(k + y)] = w2 - w1
    r2 = wa[154]
    la[x - y - 20] = m + k
    l2 = la[90]
end
;; expect r1 = $3333, r2 = $1111
;; expect l1 = $02040608, l2 = $01020344

;; case index-in-a-register-behind-a-block-or-a-branch  rule: ARR-7, BLOCK-7
; The register with the index is loaded again behind a block that changes it (in lower case) and behind a branch that was not taken.
byte t[8] = {10, 11, 12, 13, 14, 15, 16, 17}
byte i, a, b, c, d, s
proc main()
    i = 3
    c = 0
    a = t[i]
    asm
        ldy #5
    end
    b = t[i]
    i = 4
    if c
        a = t[i]
    end
    d = t[i]
    s = t[i]
    repeat
        s += t[i]
        s += t[c]
        c += 1
    until c == 2
end
;; expect a = 13, b = 13, d = 14, s = 63

;; case high-byte-of-an-index-changed-behind-an-access  rule: ARR-8
; Only the high byte of the index changes between two accesses to a large array: its address is computed again.
byte large[600]
word w
byte a, b
proc main()
    large[10] = 1
    large[266] = 2
    w = 10
    a = large[w]
    w += 256
    b = large[w]
end
;; expect a = 1, b = 2, w = 266

;; case column-minus-one-in-an-array-of-255-bytes  rule: ARR-7, ARR-11
; The largest array whose last element can be one byte behind the index: 14 * 17 + 17 is 255.
byte grid[15][17]
byte i, j, a, b
proc main()
    grid[14][16] = 7
    grid[0][0] = 5
    i = 14
    j = 17
    a = grid[i][j - 1]
    i = 0
    j = 1
    b = grid[i][j - 1]
end
;; expect a = 7, b = 5

;; case constant-in-front-of-an-index  rule: ARR-7
; 1 + x and 3 - x with an index in a register: only the sum can be counted upwards from x.
byte t[8] = {10, 11, 12, 13, 14, 15, 16, 17}
byte u[4] = {0, 1, 2, 3}
byte i, a, b, c, d
proc main()
    i = 1
    a = t[1 + u[2]]
    b = t[3 - u[2]]
    c = t[3 - i]
    d = t[1 + i]
end
;; expect a = 13, b = 11, c = 12, d = 12

;; case row-of-an-array-as-a-value  rule: ARR-16, ADDR-4
; A row is an address with 16 bits in every expression.
byte grid[3][4] #BSS
byte ^p
byte i = 2, a, b, c, d, e
word w
long l
proc main()
    p = grid[i]
    a = high(grid[i]) == high(p)
    b = grid[i] == p
    w = grid[i] + 1
    c = p + 1 == w
    l = grid[i]
    d = loww(l) == p
    e = highw(l)
end
;; expect i = 2, a = 1, b = 1, c = 1, d = 1, e = 0

;; case computed-index-beside-a-plain-one  rule: ARR-7, EXPR-1
; Two elements of WORD arrays in one statement: the index that needs a call, a runtime routine or another element is computed first.
byte i = 2, j = 3, k = 1, h = 6, n
byte t[4] = {4, 3, 2, 1}
word into[16] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}, out[8]
word from[16] = {1000, 1001, 1002, 1003, 1004, 1005, 1006, 1007, 1008, 1009, 1010, 1011, 1012, 1013, 1014, 1015}
func byte four()
    return 4
end
proc main()
    into[i * j] = from[k]
    into[h / j] = from[k]
    into[h / j + k] = from[k]
    into[j + t[j]] = from[k]
    into[(h / j) * 5] = from[k]
    into[j ^ four()] = from[k]
    into[h << i >> k] = from[k]
    n = 0
    out[n] = from[i * j]
    n += 1
    out[n] = from[h / j]
    n += 1
    out[n] = from[h / j + k]
    n += 1
    out[n] = from[j + t[j]]
    n += 1
    out[n] = from[(h / j) * 5]
    n += 1
    out[n] = from[j ^ four()]
    n += 1
    out[n] = from[h << i >> k]
    n += 1
    out[n] = from[t[j] + j]
end
;; expect into = {0, 0, 1001, 1001, 1001, 0, 1001, 1001, 0, 0, 1001, 0, 1001, 0, 0, 0}
;; expect out = {1006, 1002, 1003, 1004, 1010, 1007, 1012, 1004}

;; case element-in-front-of-an-array-at-its-own-address  rule: ARR-7, DECL-6
; Label - distance is address 0 for the first array: the register still holds i alone; below 0 it cannot.
byte near[8] @ $00B0
byte nearer[8] @ $00A8
byte r1, r2
proc main()
    byte i
    for i = $B0 to $B8
        near[i - $B0] = i
        nearer[i - $B0] = i
    end
    r1 = near[3]
    r2 = nearer[7]
end
;; expect r1 = $B3, r2 = $B7
;; writes $00A8-$00B7
;; code main =1 _NEAR-176
;; code main =0 _NEARER-176

;; case element-behind-the-one-that-was-written  rule: ARR-7
; Y holds the index minus 1 behind the store, INY is enough
byte a[8] = {1, 2, 3, 4, 5, 6, 7, 8}, b[8] = {11, 12, 13, 14, 15, 16, 17, 18}
byte i = 7, j
word sum = 0
proc main()
    repeat
        j = i
        j -= 1
        a[j] = b[i]
        b[j] = 3
        sum += a[i]
        i -= 1
    until i == 0
end
;; expect a = {3, 3, 3, 3, 3, 3, 18, 8}, sum = 41, i = 0
;; code main =1 \bINY\b
;; only O1, 6502-O1

;; case index-of-a-long-loop-that-is-loaded-late  rule: ARR-7
; Y keeps i from the end of the loop to the load far behind its beginning, over the step of n.
byte a[6] = {1, 2, 3, 4, 5, 6}
byte i = 0
volatile byte n = 0
word s = 1, t = 2, u = 3
proc main()
    repeat
        t = t + s
        u = u + t
        s = s + u
        t = t + u
        s = s + a[i]
        i += 1
        n += 1
    until n == 5
end
;; expect i = 5, n = 5, s = 2166, t = 2859, u = 1628
;; code main =1 \bLDY _I\b
;; code main =1 \bINY\b
;; only O1, 6502-O1

;; case arrays-that-end-with-the-zero-page-and-one-byte-behind-it  rule: ARR-7
; The last byte of `inside` is $FF: the short form of ASL reaches all of it. The last one of `across` is $0100.
byte inside[4] @ $00FC
byte across[5] @ $00FC
byte r1, r2
proc change(byte i, byte j)
    inside[i] <<= 1
    r1 = inside[3]
    across[j] <<= 1
end
proc main()
    inside[3] = 5
    across[4] = 6
    change(3, 4)
    r2 = across[4]
end
;; expect r1 = 10, r2 = 12
;; writes $00FC-$0100
;; code change =1 ASL _INSIDE,X
;; code change =1 ASL a:_ACROSS,X

;; case array-that-begins-with-the-last-byte-of-the-zero-page  rule: ARR-7
byte across[4] @ $00FF
byte behind[4] @ $0100
byte r1, r2
proc change(byte i, byte j)
    across[i] <<= 1
    r1 = across[i]
    behind[j] <<= 1
    r2 = behind[j]
end
proc main()
    across[1] = 5
    behind[2] = 6
    change(1, 2)
end
;; expect r1 = 10, r2 = 12
;; writes $0100, $0102
;; code change =1 ASL a:_ACROSS,X
;; code change =1 ASL _BEHIND,X

;; case struct-behind-a-constant-pointer-across-the-end-of-the-zero-page  rule: CONST-3
struct Row
    byte v[20]
end
const Row ^P = $00F4
Row a = {{1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20}}
Row b
proc main()
    P^ = a
    b = P^
end
;; expect b = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20}
;; writes $00F4-$0107

;; case index-with-a-call-on-both-sides  rule: CALL-3, ARR-7
; Every call in the source happens: the index is computed two times.
byte i = 1, n = 0
word wa[4] = {10, 20, 30, 40}
func byte one()
    n += 1
    return 1
end
proc main()
    wa[i + one()] = wa[i + one()] + 5
    wa[one() - i] = wa[one() - i] ^ 1
end
;; expect wa = {11, 20, 35, 40}, n = 4

;; case long-value-beside-an-element-with-a-computed-index  rule: ARR-7, EXPR-1
; The sum waits for the element: the runtime routines for the index use the place where it is.
byte i = 2, j = 3, k = 1, h = 6
long la[12] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11}
long l = 100000, a, b, c, d, e
proc main()
    a = (l ^ 1) + la[i * j]
    b = la[(h / j) * 5] + (l ^ 1)
    c = (l ^ 1) + la[h / j + k]
    d = (l ^ 1) + la[j ^ k]
    e = (l * 3) + la[(h / j) * 5]
end
;; expect a = 100007, b = 100011, c = 100004, d = 100003, e = 300010

;; case volatile-index-read-twice-in-a-shift  rule: VOL-3, EXPR-17
; The element is read with the first value of the index and written with the second one: no shift in its place.
volatile byte v = 1
word wa[4] = {10, 20, 30, 40}
proc main()
    wa[v] = wa[v] << 1
end
;; expect wa = {10, 40, 30, 40}, v = 1
;; code MAIN =2 LD[AXY] _V$
;; code MAIN =0 ASL _WA

;; case word-stored-behind-a-comparison-in-the-index  rule: ARR-7, EXPR-12
; The comparison of two structs in the index uses the places where the value waits.
struct S
    byte b[3]
end
S many[150]
S ^p, ^q
word wa[200]
word w = 300
long la[100], l = 100000
long l2 = $10000, l3 = $30000
byte i = 15, j
word r
long x
proc main()
    p = @many[1]
    q = @many[i]
    p^ = {{1, 2, 3}}
    q^ = p^
    j = 1
    wa[many[j] == many[i]] = w * 3
    la[highw(l2 + l3)] = l * 3
    r = wa[1]
    x = la[4]
end
;; expect r = 900, x = 300000

;; case constants-in-an-index-are-a-part-of-the-address  rule: ARR-8, EXPR-5
; The assembler adds them, wherever they stand in the index.  Only i - j + 3 needs an addition: 7 - 9 is below 0.
byte a[100]
byte n[3] = {0, 14, 200}
byte i = 7, j = 9, k = 200
byte r[10]
func byte get()
    return i
end
proc fill()
    for i = 0 to 100
        a[i] = i + 100
    end
    i = 7
end
proc main()
    fill()
    r[0] = a[(i - 1) * 10 + j]
    r[1] = a[(i + 1) << 2]
    r[2] = a[get() + 3]
    r[3] = a[i - j + 3]
    r[4] = a[i + j - 16]
    r[5] = a[k - 195]
    r[6] = a[i * 10 + j - 11]
    r[7] = a[3 + n[i - 6] - 4]
    r[8] = a[5 - (3 - i)]
    a[n[i - 5] - 190] = 77
    r[9] = a[10]
end
;; expect r = {169, 132, 110, 101, 100, 105, 168, 113, 109, 77}
;; code main =1 \b(ADC|SBC) #
;; code main =0 \b(IN|DE)[XY]$

;; case constants-in-indices-of-wider-elements  rule: ARR-7, ARR-8, ARR-11
struct Pt
    byte n
    byte i
    word k
end
word wa[20]
long la[10]
Pt ps[10]
byte g[10][10]
word gw[6][9]
byte p = 4, q = 5
Pt s = {0, 3, 0}
volatile byte v = 6
byte rb[3]
word rw[5]
long rl[2]
proc change()
    wa[p - 1] = 500
    wa[p + 1] = wa[p - 1] + 1
    wa[v - 1] += 100
    la[s.i + 1] = $12345678
    la[s.i - 1] = la[s.i + 1]
    ps[v - 1].k = 7000
    ps[s.i + 2].k += 1
    g[p - 1][q] = 11
    g[p][q + 1] = 22
    g[p - 4][q - 5] = g[p - 1][q] + g[p][q + 1]
    gw[p + 1][q + 3] = 3333
    gw[p - 4][q - 4] = gw[p + 1][8] + 1
end
proc main()
    change()
    rw[0] = wa[3]
    rw[1] = wa[5]
    rw[2] = ps[5].k
    rw[3] = gw[5][8]
    rw[4] = gw[0][1]
    rl[0] = la[4]
    rl[1] = la[2]
    rb[0] = g[3][5]
    rb[1] = g[4][6]
    rb[2] = g[0][0]
end
;; expect rw = {500, 601, 7001, 3333, 3334}
;; expect rl = {$12345678, $12345678}
;; expect rb = {11, 22, 33}
;; code change =0 \bDE[XY]$
;; code change =0 _TMP0

;; case index-that-is-never-above-255  rule: ARR-7, ARR-8
; Its value is known to fit into an index register, although it is a word or the array is larger than 256 bytes: no address is computed.
byte a[600]
word big[300]
long l[100]
word w = $0123
byte i = 77, r[4]
word x
long y
proc fill()
    word k
    for k = 0 to 300
        a[k] = low(k)
        a[k + 300] = low(k) + 1
        big[k] = k * 3
    end
    l[35] = 35000
end
proc main()
    fill()
    r[0] = a[w & 15]
    r[1] = a[w >> 8]
    r[2] = a[(w & 7) + 400]
    r[3] = a[i % 10 * 20 + 300]
    x = big[(i & 63) + 1] + big[(i & 31) * 2 + 200]
    y = l[(i & 3) + 34]
end
;; expect r = {3, 1, 104, 141}
;; expect x = 720
;; expect y = 35000
;; code main =0 _TMP0

;; case index-with-a-constant-that-passes-65536  rule: ARR-8, EXPR-5
; An index has 16 bits: 65533 + 6 is 3, (21845 + 1) * 3 is 2.
byte a[100]
word big[300]
word w = 65533, third = 21845, small = 10
byte b = 190, r[6]
word x
proc fill()
    word k
    for k = 0 to 300
        big[k] = k + 1000
    end
    for k = 0 to 100
        a[k] = low(k) + 100
    end
end
proc main()
    fill()
    r[0] = a[w + 6]
    r[1] = a[(third + 1) * 3]
    r[2] = a[small + 65530]
    r[3] = a[b * 2 - 300]
    r[4] = a[w - 65530]
    r[5] = a[300 - b - 90]
    x = big[w + 259]
end
;; expect r = {103, 102, 104, 180, 103, 120}
;; expect x = 1256

;; case index-that-passes-65536-inside-of-a-product  rule: ARR-8, EXPR-5
; 164 * 200 * 2 is 65600 and 300 * 219 is 65700: what is above 16 bits is lost.
byte a[200]
word w = 300
byte b = 164, c = 250, i, r[3]
proc main()
    for i = 0 to 200
        a[i] = i
    end
    r[0] = a[b * 200 * 2 - 65500]
    r[1] = a[w * 219 - 64]
    r[2] = a[(c - 200) * (b - 161)]
end
;; expect r = {100, 100, 150}

;; case sum-of-an-index-and-a-constant-that-passes-65536  rule: ARR-8, EXPR-5
; 13 * 71 * 71 is 65533, + 5 is 2; 255 * 255 is 65025, + 600 is 89 and + 511 is 0.  An element of t is the sum of the bytes of its index.
byte b = 13, c = 71, d = 71, e = 3, f = 4, z = 0, k = 255, r[7]
byte a[200], t[700], g[9][20]
word i
proc main()
    for i = 0 to 200
        a[i] = i
    end
    for i = 0 to 700
        t[i] = low(i) + high(i)
    end
    for i = 0 to 20
        g[0][i] = i + 50
        g[1][i] = i + 100
    end
    r[0] = a[b * c * d + 5]
    r[1] = t[k * k + 600]
    r[2] = t[k * k + 511]
    r[3] = g[z * c * d][e - f + 1]
    r[4] = a[e * f * f]
    r[5] = t[5 + (k + 250)]             ; 510
    r[6] = t[(e & 3) + (k + 2)]         ; 260
end
;; expect r = {2, 89, 0, 50, 48, 255, 5}

;; case distance-in-an-array-with-more-than-28000-elements  rule: ARR-8, EXPR-5
; 0 - $8FFF - 3 is 28670 in 16 bits: the low byte of the index alone says nothing.
byte huge[28671], b = 0, r
word w = $8FFF
proc main()
    huge[28670] = 7
    huge[254] = 9
    r = huge[b - (w & $8FFF) - 3]
end
;; expect r = 7

;; case greatest-index-of-an-expression  rule: ARR-8, EXPR-5
; It decides whether 8 bits are enough.  An element of t is the sum of the bytes of its index, one of x is its index.
byte b = 200, c = 200, d = 140, e = 1, f = 2, z = 0, r[9]
byte t[700]
word w = 300, u = 513, i, x[300], s[5]
proc main()
    for i = 0 to 700
        t[i] = low(i) + high(i)
    end
    for i = 0 to 300
        x[i] = i
    end
    r[0] = t[w & 256]
    r[1] = t[w & (e - f)]               ; 300 & 65535
    r[2] = t[u % 257]                   ; 256
    r[3] = t[(w & 511) / (z | 1)]       ; 300 / 1
    r[4] = t[(d & 31) << 3]             ; 12 * 8
    r[5] = t[w / 3]
    r[6] = t[u % 255]                   ; 3
    r[7] = t[w & ~$FFF0]                ; 300 & 15
    r[8] = t[(e | f) + 254]             ; 257
    s[0] = x[(b + c) / 2]               ; 400 / 2
    s[1] = x[d * 2]
    s[2] = x[w - 1]
    s[3] = x[(d & 127) * 2]             ; 12 * 2
    s[4] = x[d & 15]
end
;; expect r = {1, 45, 1, 45, 96, 100, 3, 12, 2}
;; expect s = {200, 280, 299, 24, 12}

;; case index-computed-by-subtracting-from-0  rule: ARR-8, EXPR-5
; The index has 16 bits, its low byte alone is another element: -65240 is 296, -(233 * 28 * 10) as well, -65025 - 256 is 255, -65025 is 511.
byte a[300], c[512], t[8], r[5], b = 233, d = 28, e = 10, x = 255, y = 255, z = 0
word w1 = 65240, w2 = 2
proc main()
    a[296] = 11
    a[40] = 99
    a[255] = 12
    c[511] = 13
    c[255] = 98
    t[3] = 9
    r[0] = a[-w1]
    r[1] = a[-(b * d * e)]
    r[2] = a[z - x * y - 256]
    r[3] = c[-(x * y)]
    r[4] = t[5 - w2]
end
;; expect r = {11, 11, 12, 13, 9}
;; code MAIN =1 SBC _W2\+1

;; case computed-index-of-a-large-array-of-words  rule: ARR-8, EXPR-5
; The low byte of 256 is 0; 200 + 100 has more than 8 bits, the third of it not.
word big[300], w = 256, s, u
byte b = 200, c = 100
proc main()
    big[256] = 1234
    big[0] = 77
    big[100] = 4321
    big[14] = 99
    s = big[w & 256] * 3
    u = big[(b + c) / 3] * 3
end
;; expect s = 3702, u = 12963

;; case greatest-value-of-an-index-with-a-product-or-a-quotient  rule: ARR-8, EXPR-5
; 150 / 3 * 2, 20 - 2 * i and 17 - i * j are below 256, the high byte of 7 - 9 is 255, 255 + 1 is not.
word wa[200], s
byte ba[300], b = 150, c = 7, d = 9, f = 255, one = 1, i, j, r[4] = {0, 0, 0, 0}
proc main()
    wa[50] = 500
    ba[255] = 9
    ba[256] = 8
    ba[11] = 10
    ba[13] = 20
    ba[14] = 1
    ba[15] = 30
    ba[16] = 2
    ba[18] = 3
    s = wa[b / 3]
    r[0] = ba[(c - d) >> 8]
    r[1] = ba[f + (one & 1)]
    for i = 1 to 3
        r[2] += ba[20 + i * -2]
    end
    for i = 1 to 3
        for j = 1 to 3
            r[3] += ba[17 + i * (j - 4)]
        end
    end
end
; r[2] = ba[18] + ba[16], r[3] = ba[14] + ba[15] + ba[11] + ba[13]
;; expect s = 500, r = {9, 8, 5, 61}

;; case constants-of-an-index-that-need-16-bits-together  rule: ARR-8, EXPR-5, EXPR-8
; 200 + 100 has more bits than each of them: 1 + 200 + 2 + 100 = 303, 201 - (2 - 200) = 399, 302, 2 + 400 = 402, 102 * 4 = 408, 409, 203, 203.
; An element of t is the sum of the bytes of its index.
byte t[420], i = 1, j = 2, r[8]
word n
proc main()
    for n = 0 to 420
        t[n] = low(n) + high(n)
    end
    r[0] = t[(i + 200) + (j + 100)]
    r[1] = t[(i + 200) - (j - 200)]
    r[2] = t[100 + (j + 200)]
    r[3] = t[j + (i + 3) * 100]
    r[4] = t[(j + 100) << 2]
    r[5] = t[i + (j + 100) * 4]
    r[6] = t[(j + 200) + (i & 3)]
    r[7] = t[(i & 3) + (j + 200)]
end
;; expect r = {48, 144, 47, 147, 153, 154, 203, 203}

;; case constants-deep-inside-of-an-index  rule: ARR-8, EXPR-5
; An index has 16 bits, its constants belong into the address, wherever they stand: 900 + (90 + 65000) * 2 is 65544, so element 8;
; 40000 + 6400 * 4 is element 64
;; expect r = {103, 32, 15, 8, 64}
;; expect s = 4000
byte a[300], r[5]
word wa[6], s, w
byte i, j
volatile byte v

proc main()
    for w = 0 to 300
        a[w] = low(w)
    end
    for i = 0 to 6
        wa[i] = i * 1000
    end
    v = 3
    i = 7
    j = 104
    r[0] = a[j - (v - 2)]
    r[1] = a[(j - 100) << 3]
    r[2] = a[(i - 2) * 3]
    w = 90
    r[3] = a[900 + (w + 65000) * 2]
    w = 6400
    r[4] = a[40000 + w * 4]
    s = wa[v - 65535]
end
