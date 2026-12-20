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
