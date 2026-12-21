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
