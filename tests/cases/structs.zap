; Struct literals at every place, and the order in which their values are stored.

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
