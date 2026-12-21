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

;; case step-and-default-step  rule: FOR-2
byte i, with_step, without_step
proc main()
    with_step = 0
    for i = 0 to 10 step 3
        with_step += i
    end
    without_step = 0
    for i = 0 to 4
        without_step += i
    end
end
;; expect with_step = 18, without_step = 6

;; case variable-step-counts-upwards  rule: FOR-4
; 255 in a byte is no -1: the loop counts up by 255.
byte two = 2, big = 255
byte i, sum
word w, passes
proc main()
    sum = 0
    for i = 0 to 7 step two
        sum += i
    end
    passes = 0
    for w = 0 to 600 step big
        passes += 1
    end
end
;; expect sum = 12, passes = 3, w = 765

;; case step-of-zero  rule: FOR-5
byte i
proc main()
    for i = 0 to 5 step 0
    end
end
;; error 3:25: FOR step cannot be 0

;; case loop-that-never-ends  rule: FOR-7
;; compile
byte i
proc main()
    for i = 0 to 256
    end
end
;; warning 4:5: FOR loop never ends: BYTE variable 'I' cannot reach the bound 256

;; case loop-left-by-break  rule: FOR-7, FOR-10
; With break the bound need not be reachable: no warning.
byte i
proc main()
    for i = 0 to 256
        if i == 5
            break
        end
    end
end
;; expect i = 5

;; case word-long-and-pointer-variables  rule: FOR-8
word wa[4] = {1, 10, 100, 1000}
word ^p
word sum
long l
byte count
proc main()
    sum = 0
    for p = @wa to @wa + 3
        sum += p^
    end
    count = 0
    for l = 70000 to 70003
        count += 1
    end
end
;; expect sum = 111, count = 3, l = long 70003

;; case value-behind-the-loop  rule: FOR-10
byte i, j
proc main()
    for i = 0 to 10 step 3
    end
    for j = 0 to 10 step 3
        if j == 6
            break
        end
    end
end
;; expect i = 12, j = 6

;; case variable-changed-in-the-body  rule: FOR-11
byte i, passes
proc main()
    passes = 0
    for i = 0 to 10
        i += 2
        passes += 1
    end
end
;; expect passes = 4, i = 12
