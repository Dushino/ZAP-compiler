; Struct literals at every place, and the order in which their values are stored.

;; case struct-that-contains-itself  rule: STRUCT-3
struct Node
    byte value
    Node next
end
proc main()
end
;; error 1:1: 'NODE' depends on itself: NODE -> NODE

;; case structs-that-contain-each-other  rule: STRUCT-3
struct Outer
    Inner part
end
struct Inner
    byte n
    Outer back
end
proc main()
end
;; error 1:1: 'OUTER' depends on itself: OUTER -> INNER -> OUTER

;; case pointer-to-the-own-struct  rule: STRUCT-3, STRUCT-5
struct Node
    byte value
    Node ^next
end
Node first
Node second
byte total = 0
proc main()
    first.value = 3
    second.value = 4
    first.next = @second
    total = first.value + first.next^.value
end
;; expect total = 7

;; case error-of-a-struct-inside-of-another-one  rule: STRUCT-3, ARR-2
; the error of the inner struct is reported, not that the outer one cannot use it
struct Outer
    Inner part
end
struct Inner
    byte n[0]
end
proc main()
end
;; error 6:12: Array dimension must be positive

;; case number-as-the-type-of-a-field  rule: STRUCT-3
struct Pair
    5
end
proc main()
end
;; error 2:5: Expected type in struct field, got number

;; case storage-modifier-at-a-field  rule: MODIF-7
struct Pair
    byte x #zp
end
proc main()
end
;; error 2:12: Unsupported field modifier 'ZP'

;; case older-form-of-a-port-field  rule: PORT-8, PSTRUCT-6
struct Dev
    byte data
    byte ctrl #PORT
end
Dev d
byte n = 0
proc main()
    d.data = 5
    n = d.data
end
;; expect n = 5
;; warning 3:15: #PORT is deprecated: write 'port' before the field type

;; case swap-fields  rule: STRUCT-15
; All values are evaluated before the variable changes.
struct Point
    byte x
    byte y
end
Point here = {1, 2}
proc main()
    here = {here.y, here.x}
end
;; expect here = {2, 1}

;; case swap-through-a-pointer  rule: STRUCT-15
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point there = {3, 4}
Point ^p = @here
Point ^q = @there
proc main()
    here = {p^.y, p^.x}
    q^ = {q^.y, q^.x}
end
;; expect here = {2, 1}, there = {4, 3}

;; case swap-through-a-function  rule: STRUCT-15
struct Point
    byte x
    byte y
end
Point here = {1, 2}
func byte first()
    return here.x
end
proc main()
    here = {here.y, first()}
end
;; expect here = {2, 1}

;; case swap-through-an-element  rule: STRUCT-15
; The pointer byte ^r reads the bytes of the struct.
struct Name
    byte kind
    byte text[3]
end
Name n = {1, {2, 3, 4}}
proc main()
    byte ^r = n.text
    n = {r[2], {r[1], r[0], n.kind}}
end
;; expect n = {4, 3, 2, 1}

;; case call-changes-the-target  rule: STRUCT-15
struct Point
    byte x
    byte y
end
Point p = {1, 1}
func byte change()
    p = {100, 100}
    return 5
end
proc main()
    p = {7, change()}
end
;; expect p = {7, 5}

;; case swap-long-fields  rule: STRUCT-15
struct Pair
    long a
    long b
end
Pair p = {$01020304, $0A0B0C0D}
Pair q = {$01020304, $0A0B0C0D}
proc main()
    p = {p.b, p.a}
    q = {q.a >> 8, q.a + q.b}
end
;; expect p = {$0A0B0C0D, $01020304}, q = {$00010203, $0B0D0F11}

;; case union-of-itself  rule: STRUCT-15
union Parts
    word w
    byte b[2]
end
Parts u = {$1234}
Parts v = {$1234}
proc main()
    u = {u.b[1]}
    v = {.b = {v.b[1], v.b[0]}}
end
;; expect u = {$0012}, v = {$3412}

;; case long-constant-part  rule: STRUCT-15
; The constants on both sides of the computed values are more than 8 bytes together.
struct Record
    byte a
    byte first[5]
    byte b
    byte second[6]
    word c
end
Record r = {1, {0, 0, 0, 0, 0}, 2, {0, 0, 0, 0, 0, 0}, 300}
proc main()
    r = {r.b, {1, 2, 3, 4, 5}, r.a, {6, 7, 8, 9, 10, 11}, r.c + r.a}
end
;; expect r = {byte 2, 1, 2, 3, 4, 5, 1, 6, 7, 8, 9, 10, 11, word 301}

;; case nested-values  rule: STRUCT-15
struct Point
    byte x
    byte y
end
struct Line
    Point from
    Point till
    byte name[3]
end
Line l = {{1, 2}, {3, 4}, "ab"}
proc main()
    l = {{l.till.y, l.till.x}, {l.from.y, l.from.x}, "xy"}
end
;; expect l = {byte 4, 3, 2, 1, 'x', 'y', 0}

;; case elements-of-a-small-array  rule: STRUCT-15
struct Point
    byte x
    byte y
end
Point a[4] = {{1, 2}, {3, 4}, {5, 6}, {7, 8}}
byte i = 1
proc main()
    a[0] = {10, 20}
    a[i] = {30, 40}
    a[i + 1] = {a[i].y, a[i + 1].x}
    a[3] = {a[3].y, a[3].x}
end
;; expect a = {10, 20, 30, 40, 40, 5, 8, 7}

;; case elements-of-a-large-array  rule: STRUCT-15
struct Item
    byte kind
    word value
    byte name[4]
end
Item a[100]
Item first, other, last
word w = 98
byte k = 9
proc main()
    a[k] = {1, 1000, "abc"}             ; constant values
    a[w] = {k, w * 10, "xyz"}
    a[w + 1] = {a[w].kind + 1, a[w].value + a[k].value, {k, 1, 2, 3}}
    first = a[9]
    other = a[98]
    last = a[99]
end
;; expect first = {byte 1, word 1000, byte 'a', 'b', 'c', 0}
;; expect other = {byte 9, word 980, byte 'x', 'y', 'z', 0}
;; expect last = {byte 10, word 1980, byte 9, 1, 2, 3}

;; case element-with-a-call  rule: STRUCT-15
; The index is evaluated once, and the values do not depend on it.
struct Point
    byte x
    word y
end
Point a[3] = {{1, 2}, {3, 4}, {5, 6}}
byte calls = 0
func byte next()
    calls += 1
    return calls
end
func word thousand(byte n)
    return n * 1000
end
proc main()
    a[next()] = {7, thousand(8)}
    a[next()] = {thousand(1) / 100, 9}
end
;; expect a = {byte 1, word 2, byte 7, word 8000, byte 10, word 9}, calls = 2

;; case fields-and-pointers  rule: STRUCT-15
struct Point
    byte x
    word y
end
struct Box
    byte kind
    Point corner[2]
end
Box boxes[40]
Box one
Point ^p
byte k = 30
word w = 33
proc main()
    byte j = 1
    p = @one.corner[0]
    p^ = {1, 2}
    p[j] = {k, w}
    boxes[k].corner[j] = {3, w + 1}
    boxes[w].corner[0] = {4, 5}
    boxes[2].corner[1] = {k + 1, w * 10}
    one.kind = boxes[30].corner[1].x + boxes[33].corner[0].x + boxes[2].corner[1].x
    p = @one.corner[0]
    p^ = {one.kind, one.kind * 256}
end
;; expect one = {byte 38, byte 38, word 9728, byte 30, word 33}

;; case place-behind-the-first-page  rule: STRUCT-15
; The offset of the element is larger than the Y register.
struct Point
    byte x
    word y
end
Point big[120]
Point r
Point ^p = @big[0]
proc main()
    p[100] = {1, 2000}
    p[101] = {p[100].x + 1, p[100].y + 1}
    r = big[101]
end
;; expect r = {byte 2, word 2001}

;; case elements-in-a-loop  rule: STRUCT-15
struct Point
    byte x
    word y
end
Point a[5]
Point big[100]
word sum = 0
proc main()
    byte i
    for i = 0 to 5
        a[i] = {i, i * 300}
    end
    for i = 0 to 100
        big[i] = {1, i}
    end
    for i = 0 to 100
        sum += big[i].x + big[i].y
    end
end
;; expect a = {byte 0, word 0, byte 1, word 300, byte 2, word 600, byte 3, word 900, byte 4, word 1200}, sum = 5050

;; case wrong-number-of-values  rule: STRUCT-15
struct Point
    byte x
    byte y
end
Point a[3]
byte i
proc main()
    a[i] = {1, 2, 3}
end
;; error 8:12: Struct 'POINT' has 2 field(s) but 3 value(s) provided

;; case value-too-large  rule: STRUCT-15, TYPE-6
struct Point
    byte x
    byte y
end
Point a[3]
byte i
proc main()
    a[i] = {1, 256}
end
;; error 8:16: Constant value 256 (0x100) does not fit in BYTE (0-255)

;; case constant-element  rule: STRUCT-15
struct Point
    byte x
    byte y
end
const Point a[2] = {{1, 2}, {3, 4}}
byte i
proc main()
    a[i] = {1, 2}
end
;; error 8:5: Cannot assign to element of const array 'A'

;; case volatile-target  rule: STRUCT-15
struct Regs
    byte a
    byte b
end
volatile Regs hw[3]
byte i = 1, x = 4, sum
proc main()
    hw[0] = {1, 2}
    hw[i] = {x, 5}
    hw[2] = {hw[1].b, hw[1].a}
    sum = hw[2].a * 10 + hw[2].b
end
;; expect sum = 54

;; case copy-and-then-a-literal-of-it  rule: STRUCT-15, STRUCT-14
; The first assignment is needed: the literal reads its result.
struct Point
    byte x
    word y
end
Point p1 = {1, 500}
Point p2 = {2, 600}
Point list[2] = {{3, 400}, {5, 700}}
Point ^pp = @list[0]
byte b
func byte first()
    return p2.x
end
proc main()
    p1 = pp^
    p1 = {low(p1.y), p1.x}
    p2 = list[1]
    p2 = {first(), 1}
end
;; expect p1 = {byte $90, word 3}, p2 = {byte 5, word 1}

;; case fields-without-gaps  rule: STRUCT-1, STRUCT-3, STRUCT-8
struct Rec
    byte a
    word b
    long c
end
Rec s = {1, $0302, $07060504}
byte r1, r2
proc main()
    byte ^p = @s
    r1 = p[2]
    r2 = p[6]
    s.b = $0908
    r2 += p[1]
end
;; expect r1 = 3, r2 = 15

;; case struct-of-255-bytes  rule: STRUCT-2
struct Big
    byte a[255]
end
Big b
byte r
proc main()
    b.a[254] = 1
    r = b.a[254]
end
;; expect r = 1

;; case struct-of-256-bytes  rule: STRUCT-2
struct Big
    byte a[256]
end
proc main()
end
;; error 1:1: Struct 'BIG' is 256 bytes - maximum struct size is 255 bytes

;; case field-of-an-unknown-type  rule: STRUCT-3
struct Rec
    Nothing n
end
proc main()
end
;; error 2:5: Unknown type 'NOTHING'

;; case pointer-fields  rule: STRUCT-5, STRUCT-3
struct Point
    byte x
    byte y
end
struct Holder
    byte ^p
    Point ^sp
end
byte data[4] = {1, 2, 3, 4}
Point pt = {7, 8}
Holder h
byte r
proc main()
    h.p = @data
    h.sp = @pt
    r = h.p^ + h.p[2] + (h.p + 3)^ + h.sp^.y
end
;; expect r = 16

;; case nested-lists-and-run-time-values  rule: STRUCT-6, STRUCT-7
; A nested struct has its own list; the values are computed in the width of their field.
struct Inner
    word w
end
struct Outer
    byte b
    Inner in
end
byte k = 200
proc main()
    Outer o = {k + 100, {k + 100}}
    g = o
end
Outer g
;; expect g = {44, 44, 1}

;; case too-few-values-for-a-struct  rule: STRUCT-6
struct Rec
    byte a
    byte b
end
Rec r = {1}
proc main()
end
;; error 5:5: Struct 'REC' has 2 field(s) but 1 value(s) provided

;; case field-behind-a-pointer-field-without-a-caret  rule: STRUCT-8
struct Node
    byte n
    Node ^next
end
Node last = {2, 0}
Node first = {1, @last}
byte r
proc main()
    r = first.next.n
end
;; error 9:20: A pointer has no fields: write '^' in front of '.'

;; case field-behind-a-pointer-variable-without-a-caret  rule: STRUCT-8
struct Node
    byte n
end
Node x = {2}
Node ^p = @x
proc main()
    p.n = 3
end
;; error 7:7: A pointer has no fields: write '^' in front of '.'

;; case field-of-a-struct-in-parentheses  rule: STRUCT-8
; (s).field is s.field, as in C, in expressions and in targets
struct Pt
    byte x
    byte a[2]
end
Pt pts[2] = {{1, {2, 3}}, {4, {5, 6}}}
byte r1, r2
proc main()
    r1 = (pts[1]).x + (pts[0]).a[1]
    (pts[0]).a[0] = 9
    r2 = pts[0].a[0]
end
;; expect r1 = 7, r2 = 9

;; case unknown-field  rule: STRUCT-8
struct Rec
    byte a
end
Rec s
byte r
proc main()
    r = s.b
end
;; error 7:11: Struct 'REC' has no field 'B'

;; case unknown-field-behind-a-pointer-in-parentheses  rule: STRUCT-8
; the place of the message is the field, as for q^.b
struct Rec
    byte a
end
Rec s
Rec ^q = @s
byte r
proc main()
    r = (q)^.b
end
;; error 9:14: Struct 'REC' has no field 'B'

;; case array-field-with-a-string  rule: STRUCT-11
struct Named
    byte name[4]
    byte n
end
Named x = {"ab", 2}
proc main()
end
;; expect x = {97, 98, 0, 0, 2}

;; case array-field-with-a-wrong-list  rule: STRUCT-11
struct Rec
    byte a[2]
end
Rec x = {{1, 2, 3}}
proc main()
end
;; error 4:10: Array initializer size mismatch: 3 value(s) for 2 element(s)

;; case fields-of-elements  rule: STRUCT-12
struct Point
    byte x
    byte y
end
Point items[3] = {{1, 2}, {3, 4}, {5, 6}}
byte i = 2
byte r
proc main()
    items[i].x += items[1].y
    r = items[i].x
end
;; expect r = 9

;; case array-of-structs-as-a-whole  rule: STRUCT-13
struct Point
    byte x
end
Point a[2], b[2]
proc main()
    a = b
end
;; error 6:5: Array-of-struct assignment is not supported; use a loop or pointer copy

;; case field-of-a-result  rule: STRUCT-16
; The function is called once for every use.
struct Point
    byte x
    byte y
end
byte calls = 0
func Point make(byte v)
    calls += 1
    return {v, v + 1}
end
byte r
proc main()
    r = make(3).y + make(10).x
end
;; expect r = 14, calls = 2

;; case element-of-an-array-field-of-a-result  rule: STRUCT-16, STRUCT-10
; The size of a struct says nothing about its value, which is an address: also with 1, 2 and 4 bytes.
struct OneBytes
    byte a[1]
end
struct TwoBytes
    byte a[2]
end
struct FourBytes
    byte a[4]
end
struct FiveBytes
    byte first
    word a[2]
end
func OneBytes f1(byte v)
    return {{v}}
end
func TwoBytes f2(byte v)
    return {{v, v + 1}}
end
func FourBytes f4(byte v)
    return {{v, v + 1, v + 2, v + 3}}
end
func FiveBytes f5(word v)
    return {1, {v, v + 1}}
end
byte i
byte one
byte two
byte four
word five
proc main()
    i = 0
    one = f1(7).a[i]
    i = 1
    two = f2(20).a[i]
    five = f5($1234).a[i]
    i = 3
    four = f4(40).a[i] + f2(100).a[i - 2]
end
;; expect one = 7, two = 21, four = 144, five = $1235

;; case union-of-256-bytes  rule: UNION-6
union U
    byte a[256]
end
proc main()
end
;; error 1:1: Union 'U' is 256 bytes - maximum union size is 255 bytes

;; case union-field-twice  rule: UNION-6
union U
    byte a
    word a
end
proc main()
end
;; error 3:10: Duplicate field 'A' in union 'U'

;; case port-union  rule: UNION-7
;; writes $9000-$9001
port union Reg #RD #WR
    word w
    byte b[2]
end
Reg dev @ $9000
byte r
proc main()
    dev.w = $1234
    r = dev.b[1]
end
;; expect r = $12

;; case port-union-that-can-only-be-read  rule: UNION-7, PSTRUCT-1
port union Reg #RD
    word w
    byte b[2]
end
Reg dev @ $9000
proc main()
    dev.w = 1
end
;; error 7:9: Write to read-only port

;; case fields-of-a-union-that-overlap  rule: UNION-1
; the value is read completely before a byte of it is stored: the target begins at the second byte of the source
struct Shifted
    byte first
    word rest
    long more
end
union Mix
    byte raw[8]
    word pair[4]
    long quad[2]
    Shifted s
end
Mix m, big[40]
Mix ^p = @m
byte i
word w, x1, x2, x3, x4, x5
long y1, y2, y3, y4
proc fill()
    m.quad[0] = $44332211
    m.quad[1] = $88776655
end
proc main()
    fill()
    p^.s.rest = p^.pair[0]      ; through one pointer
    x1 = m.s.rest
    fill()
    m.s.rest = m.pair[0]
    x2 = m.s.rest
    fill()
    i = 1
    m.pair[i] = m.s.rest        ; the index is known only while the program runs
    x3 = m.pair[1]
    fill()
    w = 1
    m.pair[w] = m.s.rest + 1
    x4 = m.pair[1]
    fill()
    m.s.more = m.quad[i] >> 1   ; the high byte is stored first
    y1 = m.s.more
    fill()
    m.quad[i] = m.s.more << 1   ; the low byte is stored first
    y2 = m.quad[1]
    w = 39
    big[w].quad[0] = $44332211
    big[w].s.rest = big[w].pair[0]
    x5 = big[39].s.rest
    fill()
    p^.quad[i] = p^.s.more + 1
    y3 = m.quad[1]
    fill()
    m.quad[i] = m.s.more
    y4 = m.quad[1]
end
;; expect x1 = $2211, x2 = $2211, x3 = $3322, x4 = $3323, x5 = $2211
;; expect y1 = $443BB32A, y2 = $EECCAA88, y3 = $77665545, y4 = $77665544

;; case union-of-255-bytes  rule: UNION-6
union U
    byte a[255]
    word w
end
byte n
proc main()
    n = sizeof(U)
end
;; expect n = 255

;; case pointer-field-has-two-bytes  rule: STRUCT-1, STRUCT-3
; Also a pointer to a struct that is defined later and one to the struct itself.
struct Node
    Node ^next
    Leaf ^leaf
    byte tag
end
struct Leaf
    byte x
end
byte n
Node first = {0, 0, 7}
proc main()
    n = sizeof(Node)
end
;; expect n = 5, first = {0, 0, 0, 0, 7}

;; case size-of-an-array-of-structs-in-a-constant  rule: FN-6
struct P
    byte x
end
P many[2]
const byte N = sizeof(many)
proc main()
end
;; error 5:16: SIZEOF expects a struct type

;; case variable-as-the-size-of-an-array-field  rule: ARR-2, STRUCT-3
byte n = 3
struct Box
    byte a[n]
end
proc main()
end
;; error 3:12: 'N' is not a const

;; case unknown-name-as-the-size-of-an-array-field  rule: ARR-2, STRUCT-3
struct Box
    byte a[nothing]
end
proc main()
end
;; error 2:12: Undefined variable 'NOTHING'

;; case zero-as-the-size-of-an-array-field  rule: ARR-2, STRUCT-3
struct Box
    word w[0]
end
proc main()
end
;; error 2:12: Array dimension must be positive

;; case field-name-missing-in-a-target  rule: STRUCT-8
struct Pt
    byte x
end
Pt s
proc main()
    s. = 1
end
;; error 6:8: Expected field name after '.'

;; case field-name-missing-behind-a-pointer  rule: STRUCT-8, PTR-2
struct Pt
    byte x
end
Pt ^p
proc main()
    p^. = 1
end
;; error 6:9: Expected field name after '.'

;; case struct-compared-with-a-number  rule: STRUCT-9
struct Pt
    byte x
end
Pt s
byte r
proc main()
    r = 5 == s
end
;; error 7:11: Struct comparison requires both operands to be struct values

;; case pointer-to-a-struct-compared-with-a-struct  rule: STRUCT-9, PTR-9
struct Pt
    byte x
end
Pt s
Pt ^p
byte r
proc main()
    p = @s
    r = p == s
end
;; error 9:11: Struct comparison requires both operands to be struct values

;; case copies-and-comparisons-of-structs-at-computed-places  rule: STRUCT-14, EXPR-12
; a struct copied between places behind moved pointers, compared in elements with calls in the index, in a large array, in an
; array field and with a constant; a local struct from a function (from the older test 286)
struct PT
    byte x
    word y
    long z
end
struct BX_T
    PT pa[3]
end
const PT cp = {7, 1000, 100000}
PT arr[5]
PT big[60]
BX_T bx
PT ^gp
byte r[2]
word s
func PT mk(byte a)
    PT t = {a, 1000, 100000}
    return t
end
func byte one(byte v)
    return v
end
func word sum(PT p)
    return p.x + p.y + LOWW(p.z)
end
proc main()
    byte i = 2
    PT l2 = mk(7)
    arr[2] = {9, 2000, 200000}
    big[5] = {9, 2000, 200000}
    big[52] = l2
    bx.pa[2] = cp
    gp = @arr[2]
    (gp + 1)^ = (gp - 2 + i)^
    r[0] = 0
    if arr[3] == big[one(5)] || arr[i] != gp^
        r[0] = 1
    end
    r[1] = 0
    if arr[one(2)] == gp^ && bx.pa[i] == cp && big[i + 50] == l2 && (gp + 1)^ == arr[one(3)]
        r[1] = 1
    end
    s = sum(l2)
end
;; expect r = {1, 1}, s = 35471

;; case struct-fields-of-elements-copied-in-a-loop  rule: STRUCT-14, STRUCT-12
; a struct field of an element of a small struct array in a loop: copied to and from it, its address, as the source of a copy
; to the next element; the element keeps its hidden pointer (a struct field is no scalar element)
struct In
    byte y
    byte z
end
struct S
    byte k
    In inner
end
S arr[3]
In q2, q3
In ^pp
byte i
byte sum = 0
byte n = 0
byte r0, r1, r2
proc main()
    q3.y = 4
    q3.z = 5
    for i = 0 to 3
        arr[i].inner = q3
        q3.y += 1
    end
    for i = 0 to 3
        q2 = arr[i].inner
        sum += q2.y
        pp = @arr[i].inner
        n += pp^.z
    end
    for i = 0 to 2
        arr[i + 1].inner = arr[i].inner
    end
    r0 = arr[0].inner.y
    r1 = arr[1].inner.y
    r2 = arr[2].inner.y
end
;; expect sum = 15, n = 15, q2 = {byte 6, 5}, q3 = {byte 7, 5}, r0 = 4, r1 = 4, r2 = 4

;; case union-without-fields  rule: UNION-6
; from the older test 234-empty-union
; The same for a union, also when nothing uses it.
union Nothing
end
proc main()
end
;; error 3:1: Union 'NOTHING' has no fields

;; case struct-without-fields  rule: STRUCT-2
; from the older test 233-empty-struct
; A struct without fields has the size 0: elements of an array would have one address.
struct Point
    byte x
end
struct Nothing
end
Nothing n
proc main()
end
;; error 6:1: Struct 'NOTHING' has no fields

;; case field-behind-a-byte-pointer  rule: STRUCT-8
; from the older test 031-structs-pointers-error
struct Point
  byte x
  byte y
end

proc main()
  Point p
  byte ^bp = @p
  bp^.x = 10
end
;; error 10:7: 'BYTE' is not a defined struct

;; case union-defined-twice  rule: LEX-3
; from the older test union-duplicate-name
; Test: union name must be unique
union UFoo
    byte a
    word b
end

union UFoo
    byte x
end

proc main()
end
;; error 8:1: Union 'UFOO' already defined

;; case store-behind-a-pointer-to-the-struct-that-is-read  rule: STRUCT-8, PTR-7
; the field is read by its name and written through a pointer to the same struct (from the older test 335)
struct S
    byte a
    word w
end
S st = {3, 1000}
byte ra
proc by_struct_pointer()
    S ^p = @st
    byte i
    for i = 0 to 3
        p^.a = st.a + 1
    end
end
proc main()
    by_struct_pointer()
    ra = st.a
end
;; expect ra = 6

;; case pointer-field-of-an-element-behind-a-loop  rule: STRUCT-8, FOR-10
; the counter of the loop selects the element whose pointer field is set (from the older test 256)
struct Obj
    byte ^name
end
Obj objs[4]
byte nm = $4E
byte got
proc main()
    byte i
    for i = 0 to 3
    end
    objs[i].name = @nm
    got = objs[3].name^
end
;; expect got = $4E

;; case array-field-as-a-truth-value  rule: ARR-16, EXPR-14
; its address is never 0, whatever the elements are
struct S
    byte a[4]
end
S s1 = {{0, 0, 0, 0}}
byte r1 = 9
byte r2
byte r3 = 0
proc main()
    r1 = !s1.a
    r2 = s1.a && 1
    if s1.a
        r3 = 1
    end
end
;; expect r1 = 0, r2 = 1, r3 = 1

;; case name-of-an-array-field-as-an-address-that-stays-in-use  rule: ARR-16, PTR-8
; `s.data` as a value is the address of the field, in an assignment and in a list: behind their last use by name the
; variables are still needed, so the next ones cannot get their place.
struct Pair
    byte data[2]
end
byte r1, r2, r3, r4
byte ^kept
proc keep(byte ^p)
    kept = p
end
proc main()
    Pair s, t, u, v
    byte ^p
    s = {{1, 5}}
    p = s.data
    t = {{8, 9}}
    r1 = (p + 1)^
    r2 = t.data[1]
    u = {{6, 1}}
    keep(u.data)
    v = {{8, 2}}
    r3 = kept^
    r4 = v.data[0]
end
;; expect r1 = 5, r2 = 9, r3 = 6, r4 = 8

;; case array-field-without-a-size  rule: STRUCT-3
struct S
    byte a[]
end
proc main()
end
;; error 2:12: Expected expression, got ']'

;; case name-in-front-of-a-struct  rule: STRUCT-1
foo struct S
    byte a
end
proc main()
end
;; error 1:1: Expected declaration, PROC, FUNC, STRUCT, or UNION, got identifier 'FOO'

;; case two-fields-with-one-name-that-are-no-neighbours  rule: STRUCT-4
struct S
    byte a
    byte b
    word c
    byte a
end
proc main()
end
;; error 5:10: Duplicate field 'A' in struct 'S'

;; case named-field-of-a-union-without-a-value  rule: UNION-3
union U
    byte b
    word w
end
U u = {.w = }
proc main()
end
;; error 5:13: Expected expression, got '}'

;; case structs-that-differ-in-one-byte  rule: EXPR-12
; the first, a middle or the last byte decides
struct Rec
    byte first
    byte middle[4]
    byte last
end
Rec a = {1, {2, 3, 4, 5}, 6}, b = {1, {2, 3, 4, 5}, 6}
byte r[8], n
proc compare(Rec ^p, Rec ^q)
    if p^ == q^
        r[n] = 1
    else
        r[n] = 2
    end
    if p^ != q^
        r[n] += 4
    end
    n += 1
end
proc main()
    n = 0
    compare(@a, @b)
    b.first = 9
    compare(@a, @b)
    b.first = 1
    b.middle[2] = 9
    compare(@a, @b)
    b.middle[2] = 4
    b.last = 9
    compare(@a, @b)
    b = {9, {8, 7, 9, 8}, 7}        ; no byte is the same
    compare(@a, @b)
    b = {9, {8, 7, 9, 8}, 6}        ; only the last one is
    compare(@a, @b)
    b = a
    compare(@a, @b)
    compare(@a, @a)
end
;; expect r = {1, 6, 6, 6, 6, 6, 1, 1}

;; case structs-around-128-bytes  rule: STRUCT-14
; a copy loop can count down from 128 ($80) and not from 129
struct S129
    byte f[129]
end
struct S130
    byte f[130]
end
S129 a
S129 b
S130 c
S130 d
byte r[8]
proc main()
    word i
    for i = 0 to 129
        a.f[i] = i + 1
    end
    for i = 0 to 130
        c.f[i] = i + 2
    end
    b = a
    d = c
    r[0] = b.f[0]
    r[1] = b.f[1]
    r[2] = b.f[127]
    r[3] = b.f[128]
    r[4] = d.f[0]
    r[5] = d.f[1]
    r[6] = d.f[128]
    r[7] = d.f[129]
end
;; expect r = {1, 2, 128, 129, 2, 3, 130, 131}

;; case shifts-between-overlapping-fields-of-a-union  rule: UNION-1, EXPR-17
; the fields share three bytes: every byte is read before it changes
struct Late
    byte first
    long rest
end
union Both
    long l
    Late s
end
Both u
long r[4]
proc main()
    u.l = $01020384
    u.s.rest = u.l << 1             ; $02040708
    r[0] = u.s.rest
    u.s.rest = $01020384
    u.l = u.s.rest >> 1             ; $008101C2
    r[1] = u.l
    u.l = $01020384
    u.s.rest = u.l >> 1
    r[2] = u.s.rest
    u.s.rest = $01020384
    u.l = u.s.rest << 1
    r[3] = u.l
end
;; expect r = {$02040708, $008101C2, $008101C2, $02040708}

;; case overlapping-fields-of-an-element-in-a-loop  rule: UNION-1, FOR-1
; In a loop every field can have its own pointer that moves; both have the same offset, but the bytes of the word that is read are
; the first and the second one, those of the word that is written the second and the third one.
struct Middle
    byte a
    word b
    byte c
end
union Cell
    Middle m
    word w[2]
    long l
end
Cell first[70]
Cell second[70]
Cell ^p = first
Cell ^q = second
long a0, a69, b0, b69, c0, c69
proc main()
    word i
    for i = 0 to 70
        p[i].l = $04030201 + i
        q[i].l = $44332211 - i
    end
    for i = 0 to 70
        p[i].m.b = p[i].w[0]
    end
    a0 = first[0].l
    a69 = first[69].l
    for i = 0 to 70
        q[i].m.b = p[i].w[0]
    end
    b0 = second[0].l
    b69 = second[69].l
    for i = 0 to 70
        first[i].m.b = first[i].w[0]
    end
    c0 = first[0].l
    c69 = first[69].l
end
;; expect a0 = $04020101
;; expect a69 = $04024646
;; expect b0 = $44010111
;; expect b69 = $444646CC
;; expect c0 = $04010101
;; expect c69 = $04464646

;; case comparison-with-an-element-of-a-large-array  rule: EXPR-12
struct S8
    long a
    long b
end
S8 many[40]
S8 one = {$11223344, $55667788}
byte i = 35
byte j = 34
byte k = 33
byte r = 0
proc main()
    many[i] = one
    many[j] = {$11223344, $55667789}
    many[k] = one
    if one == many[i]
        r += 1
    end
    if one == many[j]
        r += 100
    end
    if many[i] == one
        r += 2
    end
    if many[j] != one
        r += 4
    end
    if many[i] == many[k]
        r += 8
    end
    if many[i] != many[j]
        r += 16
    end
end
;; expect r = 31

;; case short-structs-with-calls-in-the-index  rule: STRUCT-14
struct Pt
    byte x
    byte y
end
Pt a[10]
Pt b[10]
Pt s = {3, 4}
Pt t
byte r[6]
func byte plus(byte n)
    return n + 1
end
proc main()
    a[plus(1)] = s
    t = a[plus(1)]
    s = {5, 6}
    b[7] = s
    a[plus(4)] = b[plus(6)]
    r[0] = t.x
    r[1] = t.y
    r[2] = a[5].x
    r[3] = a[5].y
    r[4] = a[2].x
    r[5] = a[2].y
end
;; expect r = {3, 4, 5, 6, 3, 4}

;; case constant-lists-for-places-that-are-computed  rule: STRUCT-15, ARR-20
; up to 4 bytes are stored one by one, more are copied; an address can be among them
struct Four
    byte ^p
    byte x
    byte y
end
struct Five
    byte v[5]
end
Four small[100]
Five wide[60]
byte n = 5
Four ^p = small
Five ^q = wide
byte r[8]
byte i = 70
word j = 50
proc main()
    p^ = {@n, 1, 2}
    q^ = {{3, 4, 5, 6, 7}}
    small[i] = {@n, 9, n + 1}
    wide[j] = {{n, 1, n + 2, 3, n + 4}}
    r[0] = p^.p^
    r[1] = p^.y
    r[2] = q^.v[4]
    r[3] = small[70].x
    r[4] = small[70].y
    r[5] = small[70].p^
    r[6] = wide[50].v[2]
    r[7] = wide[50].v[4]
end
;; expect r = {5, 2, 7, 9, 6, 5, 7, 9}

;; case elements-with-eight-bytes-in-a-large-array  rule: STRUCT-12, ARR-8
; the index times 8 has 11 bits
struct S8
    word a
    word b
    long c
end
S8 many[100]
byte i = 99
byte j = 31
byte k = 32
word r[3]
long l
proc main()
    many[i].b = $1234
    many[i].c = $01020304
    many[j].b = $5678
    many[k].b = $9ABC
    r[0] = many[99].b
    r[1] = many[31].b
    r[2] = many[32].b
    l = many[99].c
end
;; expect r = {$1234, $5678, $9ABC}, l = $01020304

;; case literal-that-reads-its-target  rule: STRUCT-15, EXPR-24
; All values are evaluated before the target changes, whatever way leads to it
struct Point
    byte x
    byte y
end
struct Pair
    byte a[2]
    byte z
end
const Point ^SCREEN = $0610
Point fixed @$0620
Point g
byte r1, r2, r3, r4, r5
byte r6, r7
func byte gx()
    return g.x
end
proc by_name()
    Point s = {1, 2}
    s = {s.y, s.x}
    r1 = s.x * 16 + s.y
end
proc by_address()
    Point s = {3, 4}
    Point ^p = @s
    s = {p^.y, p^.x}
    r2 = s.x * 16 + s.y
end
proc in_an_array()
    Point a[2] = {{1, 2}, {5, 6}}
    Point ^p = a
    a[1] = {p[1].y, p[1].x}
    r3 = a[1].x * 16 + a[1].y
end
proc with_an_array()
    Pair s = {{7, 8}, 9}
    byte ^p = s.a
    s = {{p[1], p[0]}, 1}
    r4 = s.a[0] * 16 + s.a[1]
end
proc main()
    SCREEN^ = {1, 2}
    SCREEN^ = {SCREEN^.y, SCREEN^.x}
    r5 = SCREEN^.x * 16 + SCREEN^.y
    fixed = {3, 4}
    fixed = {peek($0621), peek($0620)}
    r6 = fixed.x * 16 + fixed.y
    g = {5, 6}
    g = {g.y, gx()}
    r7 = g.x * 16 + g.y
    by_name()
    by_address()
    in_an_array()
    with_an_array()
end
;; expect r1 = $21, r2 = $43, r3 = $65, r4 = $87, r5 = $21, r6 = $43, r7 = $65
;; writes $0610-$0611, $0620-$0621

;; case literal-that-reads-its-target-through-a-pointer  rule: STRUCT-15
; The values of the list are read before the first one is stored, also when the variable is a local one at a fixed address or has an array.
struct Pair
    byte a
    byte b
end
struct Array
    byte a[2]
end
byte r1, r2, r3, r4, r5
func byte five()
    return 5
end
proc main()
    Pair s @ $0600
    Array t
    Pair u
    byte ^p = $0600
    byte ^q = t.a
    s.a = 1
    s.b = 2
    s = {p[1], p^}
    r1 = s.a
    r2 = s.b
    t = {{3, 4}}
    t = {{q[1], q^}}
    r3 = t.a[0]
    r4 = t.a[1]
    u = {five(), p^}
    r5 = u.a + u.b
end
;; expect r1 = 2, r2 = 1, r3 = 4, r4 = 3, r5 = 7
;; writes $0600-$0601

;; case union-with-overlapping-long-fields  rule: UNION-1
; The source is read completely before a byte that it shares with the target changes
struct Shifted
    byte a
    byte b
    byte c
    long v
end
union Mixed
    long l
    Shifted s
end
Mixed u
Mixed m[40]                             ; 280 bytes: the address of m[i] is computed
long r1, r2, r3, r4
long x = $FF00FF00
proc main()
    byte i = 3
    u.l = $11223344
    u.s.v = highw(u.l)
    r1 = u.s.v
    m[3].l = $55667788
    m[i].s.v = x ^ m[3].l
    r2 = m[3].s.v
    m[i].s.v = $01020304
    m[i].l = m[i].s.v
    r3 = m[3].l
    m[i].l = $0A0B0C0D
    m[i].s.v = m[i].l
    r4 = m[3].s.v
end
;; expect r1 = $1122, r2 = $AA668888, r3 = $01020304, r4 = $0A0B0C0D

;; case values-of-a-list-that-read-the-target-through-a-pointer  rule: STRUCT-8
; All values are read before the first one is stored.
struct Point
    byte x
    byte y
end
Point s = {1, 2}, t = {1, 2}, u = {1, 2}
byte ^ps = @s.x, ^pt = @t.x
byte b = 10, r[6]
proc main()
    s = {9, ps^ + b}
    t = {9, b ^ pt^}
    u = {9, ~b}
    r[0] = s.x
    r[1] = s.y
    r[2] = t.x
    r[3] = t.y
    r[4] = u.x
    r[5] = u.y
end
;; expect r = {9, 11, 9, 11, 9, 245}

;; case struct-behind-a-pointer-with-computed-values  rule: STRUCT-15, PTR-3
struct point
  byte x
  word y
end
point s, a[2]
point ^p = @a #zp
byte b = 5, i = 2, j = 1
word w = 700
proc main()
    s = {-b, ~w}
    p[i & 1] = {b + 1, w + 1}
    p[j & 1] = {b + 2, 7}
end
;; expect s = {byte 251, word 64835}, a = {byte 6, word 701, byte 7, word 7}
