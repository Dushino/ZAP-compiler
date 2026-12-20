; Loops: the hidden pointers and offsets that stand for elements of arrays, and the limits of the counters.

;; case start-beyond-the-first-page  rule: FOR-1, ARR-8
; The index times the size of an element has a high byte already in the first pass, and the start is a variable.
word a[300], b[300]
word i
word start = 140, sum = 0
proc main()
    for i = 0 to 300
        a[i] = i
        b[i] = 0
    end
    for i = start to 145
        b[i] = a[i] * 2
        sum += a[i + 100]
    end
end
;; expect sum = 1210
;; code * >=1 _B

;; case start-beyond-the-first-page-results  rule: FOR-1, ARR-8
word a[300], b[300]
word i
word start = 140
word got[7]
proc main()
    for i = 0 to 300
        a[i] = i + 1000
        b[i] = 7
    end
    for i = start to 145
        b[i] = a[i] + 1
    end
    got[0] = b[139]
    got[1] = b[140]
    got[2] = b[144]
    got[3] = b[145]
    got[4] = b[11]              ; 139 - 128 and 140 - 128: the places when the high byte is lost
    got[5] = b[12]
    got[6] = b[16]
end
;; expect got = {7, 1141, 1145, 7, 7, 7, 7}

;; case byte-counter-from-255-down  rule: FOR-3
byte a[256], count = 0, first = 255
word sum = 0
proc main()
    byte i
    word k
    for k = 0 to 256
        a[k] = 1
    end
    a[255] = 100
    a[250] = 50
    for i = first to 250 step -1
        sum += a[i]
        count += 1
    end
end
;; expect count = 5, sum = 104

;; case bound-in-memory-changed-by-the-body  rule: FOR-6, FOR-9
; The bound is evaluated once, also an element, a field and a value behind a pointer.
struct Item
    byte kind
    byte limit
end
Item items[3] = {{1, 4}, {2, 5}, {3, 6}}
Item ^p = @items[0]
byte ends[2] = {7, 8}
byte n1 = 0, n2 = 0, n3 = 0, n4 = 0
proc main()
    byte i
    for i = 0 to p[1].limit
        items[1].limit = 2
        n1 += 1
    end
    for i = 0 to items[2].limit
        items[2].limit += 1
        n2 += 1
    end
    for i = 0 to ends[1]
        ends[1] = 0
        n3 += 1
    end
    for i = 0 to p^.limit
        p = @items[1]
        n4 += 1
    end
end
;; expect n1 = 5, n2 = 6, n3 = 8, n4 = 4
