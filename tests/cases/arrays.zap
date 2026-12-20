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
