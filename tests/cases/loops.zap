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

;; case array-as-the-variable-of-a-loop  rule: FOR-8
word grid[3]
proc main()
    for grid = 0 to 3
    end
end
;; error 3:9: FOR loop variable must be a number or a pointer

;; case struct-as-the-variable-of-a-loop  rule: FOR-8
struct Pt
    byte x
end
Pt s
proc main()
    for s = 0 to 3
    end
end
;; error 6:9: FOR loop variable must be a number or a pointer

;; case address-as-a-step  rule: FOR-9, PTR-6
word w[4]
byte i
proc main()
    for i = 0 to 3 step w
    end
end
;; error 4:25: FOR step must be a number, not an address

;; case element-of-an-array-of-pointers-as-a-step  rule: FOR-9, PTR-6
byte ^pa[2]
byte i
proc main()
    for i = 0 to 3 step pa[1]
    end
end
;; error 4:27: FOR step must be a number, not an address

;; case field-of-a-pointer-as-the-bound-of-a-byte  rule: FOR-9, PTR-10
struct S
    byte ^p
end
S st
byte i
proc main()
    for i = 0 to st.p
    end
end
;; error 7:21: Invalid pointer comparison

;; case long-step-of-a-pointer  rule: FOR-9, PTR-5
byte ^p
long l = 2
proc main()
    for p = $9000 to $9004 step l
    end
end
;; error 4:33: Offset of a pointer must be BYTE or WORD, use LOWW() for a LONG value

;; case step-of-a-pointer-above-16-bits  rule: FOR-9, PTR-5
byte ^p
proc main()
    for p = $9000 to $9004 step 65536
    end
end
;; error 3:33: Offset of a pointer must be BYTE or WORD, 65536 is too large

;; case string-as-the-bound-of-a-word  rule: FOR-9, PTR-10
word w
proc main()
    for w = 0 to "x"
    end
end
;; error 3:18: A string cannot be compared, it is the address of its text (one character is 'A')

;; case string-as-the-bound-of-a-byte  rule: FOR-9, PTR-10
byte i
proc main()
    for i = 0 to "x"
    end
end
;; error 3:18: A string cannot be compared, it is the address of its text (one character is 'A')

;; case pointer-up-to-a-small-number  rule: FOR-8, PTR-10
; the loop compares its variable with the bound: a pointer only with pointers, words and 0
byte ^p
proc main()
    for p = 0 to 100
    end
end
;; error 4:18: Invalid pointer comparison

;; case variable-of-the-loop-in-its-bound-and-step  rule: FOR-6
; the start is assigned first, then the bound and the step are evaluated
byte i = 5, n = 0
proc main()
    for i = 1 to i + 3 step i
        n += 1
    end
end
;; expect n = 3

;; case local-variable-of-the-loop-in-its-bound  rule: FOR-6, DECL-11
byte r
proc main()
    byte i
    byte n = 0
    for i = 0 to i + 2
        n += 1
    end
    r = n
end
;; expect r = 2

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

;; case passes-of-constant-bounds  rule: FOR-1, FOR-10
; The body does not read the variable: the loop counts the remaining passes; behind it the variable has its value.
byte i
word w1, w2
word nb, nw1, nw2
proc main()
    nb = 0
    for i = 0 to 255
        nb += 1
    end
    nw1 = 0
    for w1 = 0 to 256
        nw1 += 1
    end
    nw2 = 0
    for w2 = 1 to 1002
        nw2 += 1
    end
end
;; expect nb = 255, i = 255, nw1 = 256, w1 = 256, nw2 = 1001, w2 = 1002

;; case passes-in-two-and-three-bytes  rule: FOR-1, FOR-10
;; cycles 12000000
long l1, l2
long n1, n2
proc main()
    n1 = 0
    for l1 = 0 to 65536
        n1 += 1
    end
    n2 = 0
    for l2 = 5 to 65542
        n2 += 1
    end
end
;; expect n1 = 65536, l1 = 65536, n2 = 65537, l2 = 65542

;; case last-value-at-the-top-of-the-type  rule: FOR-2, FOR-10
; The last step lands on the largest value of the type, or on 0 when counting down; the body reads the variable or not.
byte i, j
word w, v
long l, m
word ni, nw, nl, si, sw
long sl
proc main()
    ni = 0
    for i = 10 to 255 step 49
        ni += 1
    end
    si = 0
    for j = 10 to 255 step 49
        si += j
    end
    nw = 0
    for w = $FF00 to $FFF0 step $10
        nw += 1
    end
    sw = 0
    for v = $FF00 to $FFF0 step $10
        sw += v & $FF
    end
    nl = 0
    for l = $FFFFFF00 to $FFFFFFC0 step $40
        nl += 1
    end
    sl = 0
    for m = $FFFFFF00 to $FFFFFFC0 step $40
        sl += m & $FFF
    end
end
;; expect ni = 5, i = 255, si = 540, j = 255, nw = 15, w = $FFF0, sw = 1680, v = $FFF0, nl = 3, l = $FFFFFFC0, sl = $2DC0, m = $FFFFFFC0

;; case counting-down-to-zero  rule: FOR-3, FOR-10
byte i, j
word w, v
long l, m
word ni, nw, nl, si, sw
long sl
proc main()
    ni = 0
    for i = 250 to 0 step -50
        ni += 1
    end
    si = 0
    for j = 250 to 0 step -50
        si += j
    end
    nw = 0
    for w = 1200 to 0 step -300
        nw += 1
    end
    sw = 0
    for v = 1200 to 0 step -300
        sw += v
    end
    nl = 0
    for l = $30000 to 0 step -$10000
        nl += 1
    end
    sl = 0
    for m = $30000 to 0 step -$10000
        sl += m
    end
end
;; expect ni = 5, i = 0, si = 750, j = 0, nw = 4, w = 0, sw = 3000, v = 0, nl = 3, l = 0, sl = $60000, m = 0

;; case from-zero-up-to-a-variable  rule: FOR-1, FOR-10
; The number of passes comes from the bound; it is 0 when the bound is 0.
word wends[6] = {0, 1, 255, 256, 257, 1000}
long lends[6] = {0, 2, $100, $101, $1FF, $10000}
byte k
word w, nw, wn
long l, nl, ln
proc main()
    nw = 0
    for k = 0 to 6
        wn = wends[k]
        for w = 0 to wn
            nw += 1
        end
    end
    nl = 0
    for k = 0 to 6
        ln = lends[k]
        for l = 0 to ln
            nl += 1
        end
    end
end
;; expect nw = 1769, w = 1000, nl = 66562, l = $10000
;; cycles 6000000

;; case from-a-variable-down-to-zero  rule: FOR-3, FOR-10
word wstarts[5] = {0, 1, 255, 256, 300}
long lstarts[5] = {0, 1, $100, $10001, $FF}
byte k
word w, nw, ws
long l, nl, ls
proc main()
    nw = 0
    for k = 0 to 5
        ws = wstarts[k]
        for w = ws to 0 step -1
            nw += 1
        end
    end
    nl = 0
    for k = 0 to 5
        ls = lstarts[k]
        for l = ls to 0 step -1
            nl += 1
        end
    end
end
;; expect nw = 812, w = 0, nl = 66049, l = 0
;; cycles 6000000

;; case byte-counter-and-byte-bound  rule: FOR-1, FOR-3, FOR-10
; Bounds in variables; without a pass the variable keeps its start.
byte ends[4] = {0, 3, 4, 200}
byte starts[4] = {5, 6, 255, 4}
byte k, i, j, n, up, down, zero, top
byte first_up, first_down
proc main()
    up = 0
    first_up = 0
    for k = 0 to 4
        n = ends[k]
        for i = 3 to n
            up += 1
        end
        if k == 0
            first_up = i
        end
    end
    down = 0
    first_down = 0
    for k = 0 to 4
        n = starts[k]
        for j = n to 5 step -1
            down += 1
        end
        if k == 3
            first_down = j
        end
    end
    zero = 0
    for k = 0 to 4
        n = ends[k]
        for i = 0 to n
            zero += 1
        end
    end
    top = 0
    for k = 0 to 4
        n = ends[k]
        for i = n to 0 step -1
            top += 1
        end
    end
end
;; expect up = 198, first_up = 3, i = 0, down = 251, first_down = 4, j = 4, zero = 207, top = 207

;; case word-counter-up-to-a-multiple-of-256  rule: FOR-1, FOR-10
; The body reads the variable: only a carry into the high byte can end the loop.
word w, v
long sum, sum2
byte arr[512]
byte a0, a255, a256, a511
proc main()
    sum = 0
    for w = 0 to 512
        sum += w
        arr[w] = high(w) + 1
    end
    sum2 = 0
    for v = $0300 to $0400
        sum2 += v
    end
    a0 = arr[0]
    a255 = arr[255]
    a256 = arr[256]
    a511 = arr[511]
end
;; expect sum = 130816, w = 512, sum2 = 229248, v = $0400, a0 = 1, a255 = 1, a256 = 2, a511 = 2

;; case counters-between-variables  rule: FOR-1, FOR-3, FOR-10
; Step 1 or -1 between two variables, across a page and across 65536; without a pass the variable keeps its start.
word a = 250, b = 260, same = 5
long la = $FFFE, lb = $10002
word w, v, s
long l, m
word sw, sv, ss
long sl, sm
proc main()
    sw = 0
    for w = a to b
        sw += w
    end
    sv = 0
    for v = b to a step -1
        sv += v
    end
    ss = 0
    for s = same to same
        ss += 1
    end
    sl = 0
    for l = la to lb
        sl += l
    end
    sm = 0
    for m = lb to la step -1
        sm += m
    end
end
;; expect sw = 2545, w = 260, sv = 2555, v = 250, ss = 0, s = 5, sl = 262142, l = $10002, sm = 262146, m = $FFFE

;; case word-counter-with-a-long-bound  rule: FOR-9
long bound = 300
word w, sum
proc main()
    sum = 0
    for w = 0 to bound
        sum += w
    end
end
;; expect sum = 44850, w = 300

;; case step-with-a-complement-counts-upwards  rule: FOR-3, FOR-4, CONST-12
; ~55 is the number 200 in a byte, -9 / 2 is 247 / 2 = 123: neither is negative
byte n, m, last
proc main()
    byte i
    n = 0 m = 0
    for i = 0 to 200 step ~55
        n += 1
    end
    last = i
    for i = 0 to 200 step -9 / 2
        m += 1
    end
end
;; expect n = 1, last = 200, m = 2

;; case step-with-a-complement-that-is-zero  rule: FOR-5, CONST-12
proc main()
    byte i
    for i = 0 to 200 step ~65535
    end
end
;; error 3:27: FOR step cannot be 0

;; case steps-across-pages  rule: FOR-2, FOR-4
word w, v, sw, sv, wstep = 300
long l, sl, lstep = 70000
proc main()
    sw = 0
    for w = 100 to 2000 step 300
        sw += w
    end
    sv = 0
    for v = 100 to 2000 step wstep
        sv += v
    end
    sl = 0
    for l = 0 to 200000 step lstep
        sl += l
    end
end
;; expect sw = 7000, w = 2200, sv = 7000, v = 2200, sl = 210000, l = 210000

;; case byte-array-beyond-a-page  rule: FOR-1, ARR-7
byte ba[300]
word i, sum
proc main()
    for i = 0 to 300
        ba[i] = i * 7 + 3
    end
    sum = 0
    for i = 0 to 300
        sum += ba[i]
    end
end
;; expect sum = 37602

;; case word-array-with-a-byte-counter  rule: FOR-1, ARR-7
word wa[200]
byte i
word sum
proc main()
    for i = 0 to 200
        wa[i] = i * 300 + 1
    end
    sum = 0
    for i = 0 to 200
        sum += wa[i]
    end
end
;; expect sum = 6424

;; case neighbours-in-a-small-array  rule: ARR-7
byte sb[10]
byte d[9]
byte i, s
proc main()
    for i = 0 to 10
        sb[i] = i * 3
    end
    s = 0
    for i = 0 to 9
        d[i] = sb[i + 1] - sb[i]
        s += sb[i + 1]
    end
end
;; expect d = {3, 3, 3, 3, 3, 3, 3, 3, 3}, s = 135

;; case long-elements-in-a-loop  rule: ARR-1, FOR-1
long la[5]
byte i
long total
proc main()
    total = 0
    for i = 0 to 5
        la[i] = i * 100000
        total += la[i]
    end
end
;; expect la = {long 0, 100000, 200000, 300000, 400000}, total = long 1000000

;; case counting-down-through-an-array  rule: FOR-3
byte a[10] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10}
byte i, s
proc main()
    s = 0
    for i = 9 to 0 step -1
        s += a[i]
    end
end
;; expect s = 54

;; case two-arrays-with-one-index  rule: ARR-7
word src[150], dst[150]
word i, last, sum
proc main()
    for i = 0 to 150
        src[i] = i
    end
    sum = 0
    for i = 0 to 150
        dst[i] = src[i] + 1
        sum += dst[i]
    end
    last = dst[149]
end
;; expect last = 150, sum = 11325

;; case every-second-struct  rule: FOR-2, STRUCT-12
struct T
    byte x
    word y
    byte z
end
T ts[30]
byte i
word sum
proc main()
    sum = 0
    for i = 0 to 30 step 2
        ts[i].y = i * 10
        sum += ts[i].y
    end
end
;; expect sum = 2100

;; case while-with-a-word-index  rule: WHILE-1, ARR-8
byte ba[260]
word i
byte last, at_255
proc main()
    i = 0
    while i < 260
        ba[i] = low(i)
        i += 1
    end
    last = ba[259]
    at_255 = ba[255]
end
;; expect last = 3, at_255 = 255

;; case call-in-a-loop-body  rule: ARR-7
byte a[5] = {1, 2, 3, 4, 5}
byte i
func byte twice(byte x)
    return x * 2
end
proc main()
    for i = 0 to 5
        a[i] = twice(a[i])
    end
end
;; expect a = {2, 4, 6, 8, 10}

;; case nested-loops-over-a-grid  rule: ARR-11
byte g[4][5]
byte i, j, corner
word total
proc main()
    total = 0
    for i = 0 to 4
        for j = 0 to 5
            g[i][j] = i * 10 + j
            total += g[i][j]
        end
    end
    corner = g[3][4]
end
;; expect corner = 34, total = 340

;; case counter-changed-through-a-pointer  rule: FOR-11
byte a[10] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0}
byte i
byte ^pi = @i
proc main()
    for i = 0 to 10
        a[i] = 1
        pi^ = i + 1
    end
end
;; expect a = {1, 0, 1, 0, 1, 0, 1, 0, 1, 0}

;; case long-counter-as-an-index  rule: FOR-8, ARR-8
long l
byte a[5]
proc main()
    for l = 0 to 5
        a[loww(l)] = low(l) + 1
    end
end
;; expect a = {1, 2, 3, 4, 5}

;; case outer-pointer-in-an-inner-loop  rule: ARR-7, FOR-1
; The inner loop reads the elements of the outer index: the pointer of the outer loop can serve it.
word big[300]
word i
byte j
long sum
proc main()
    for i = 0 to 300
        big[i] = i
    end
    sum = 0
    for i = 0 to 299 step 3
        for j = 0 to 3
            sum += big[i] + big[i + 1] + j
        end
    end
end
;; expect sum = 89700

;; case large-steps-over-a-large-array  rule: ARR-8, FOR-2
; Steps above 255 and steps in a variable carry into the high byte of the pointer.
byte area[1000]
byte ^p = @area
word w, s = 300
word sa, sp, sv, sq
proc main()
    for w = 0 to 1000
        area[w] = low(w)
    end
    sa = 0
    for w = 0 to 1000 step 300
        sa += area[w]
    end
    sp = 0
    for w = 0 to 1000 step 300
        sp += p[w]
    end
    sv = 0
    w = 0
    while w < 1000
        sv += area[w]
        w += 257
    end
    sq = 0
    w = 0
    while w < 1000
        sq += p[w]
        w += s
    end
end
;; expect sa = 264, sp = 264, sv = 6, sq = 264

;; case row-changed-in-the-loop  rule: ARR-11, FOR-11
; The row of an element changes during the loop: the address has to follow it.
word grid[3][100]
byte r, i, k
word n
long s1, s2, s3
proc main()
    n = 0
    for r = 0 to 3
        for i = 0 to 100
            grid[r][i] = n
            n += 1
        end
    end
    r = 0
    s1 = 0
    for i = 0 to 100
        s1 += grid[r][i]
        if i == 49
            r = 2
        end
    end
    k = 0
    s2 = 0
    for i = 0 to 100
        s2 += grid[k + 1][i]
        if i == 49
            k = 1
        end
    end
    s3 = 0
    r = 1
    for i = 0 to 100
        s3 += grid[r][i]
    end
end
;; expect s1 = 14950, s2 = 19950, s3 = 14950

;; case pointer-changed-in-the-loop  rule: ARR-7, PTR-3
; The base pointer of the elements changes during the loop.
word first[200], second[200]
word ^p
byte i
long s
proc main()
    for i = 0 to 200
        first[i] = 1
        second[i] = 100
    end
    p = @first
    s = 0
    for i = 0 to 200
        s += p[i]
        if i == 99
            p = @second
        end
    end
end
;; expect s = 10100

;; case element-of-a-changing-struct  rule: STRUCT-12, ARR-7
; The field array of the element k of a struct array, or of the struct behind a pointer; k and the pointer change.
struct Row
    byte tag
    word vals[100]
end
Row rows[2]
Row ^pr
byte i, k
long s1, s2
proc main()
    for k = 0 to 2
        for i = 0 to 100
            rows[k].vals[i] = k * 1000 + i
        end
    end
    k = 0
    s1 = 0
    for i = 0 to 100
        s1 += rows[k].vals[i]
        if i == 9
            k = 1
        end
    end
    pr = @rows[0]
    s2 = 0
    for i = 0 to 100
        s2 += pr^.vals[i]
        if i == 89
            pr = @rows[1]
        end
    end
end
;; expect s1 = 94950, s2 = 14950

;; case row-index-from-an-element  rule: ARR-11, FOR-11
; The row is an element of another array: its index or the element itself changes during the loop.
word grid[3][100]
byte rows[2] = {0, 2}
byte i, j
word n
long s1, s2, s3
proc main()
    n = 0
    for j = 0 to 3
        for i = 0 to 100
            grid[j][i] = n
            n += 1
        end
    end
    j = 0
    s1 = 0
    for i = 0 to 100
        s1 += grid[rows[j]][i]
        if i == 49
            j = 1
        end
    end
    s2 = 0
    for i = 0 to 100
        s2 += grid[rows[0]][i]
        if i == 49
            rows[0] = 1
        end
    end
    s3 = 0
    for i = 0 to 100
        s3 += grid[rows[1]][i]
    end
end
;; expect s1 = 14950, s2 = 9950, s3 = 24950

;; case row-index-from-a-field  rule: ARR-11, STRUCT-12
; The row is a field of a struct, read through its name or through a pointer, and changed during the loop.
struct Setup
    byte row
    byte other
end
word grid[3][100]
Setup cfg
Setup ^pc = @cfg
byte i, j
word n
long s1, s2, s3
proc main()
    n = 0
    for j = 0 to 3
        for i = 0 to 100
            grid[j][i] = n
            n += 1
        end
    end
    cfg.row = 1
    s1 = 0
    for i = 0 to 100
        s1 += grid[cfg.row][i]
    end
    s2 = 0
    for i = 0 to 100
        s2 += grid[cfg.row][i]
        if i == 49
            cfg.row = 2
        end
    end
    cfg.row = 0
    s3 = 0
    for i = 0 to 100
        s3 += grid[pc^.row][i]
        if i == 49
            cfg.row = 1
        end
    end
end
;; expect s1 = 14950, s2 = 19950, s3 = 9950

;; case row-index-behind-a-pointer  rule: ARR-11, PTR-3
; The row is read through a pointer to a variable that the loop changes by its name.
word grid[3][100]
byte r
byte ^pr = @r
byte i, j
word n
long s1, s2
proc main()
    n = 0
    for j = 0 to 3
        for i = 0 to 100
            grid[j][i] = n
            n += 1
        end
    end
    r = 0
    s1 = 0
    for i = 0 to 100
        s1 += grid[pr[0]][i]
        if i == 49
            r = 2
        end
    end
    r = 0
    s2 = 0
    for i = 0 to 100
        s2 += grid[pr^][i]
        if i == 49
            r = 1
        end
    end
end
;; expect s1 = 14950, s2 = 9950

;; case row-index-from-an-expression  rule: ARR-11
word grid[3][100]
byte i, j, k
word n
long s1, s2, s3
proc main()
    n = 0
    for j = 0 to 3
        for i = 0 to 100
            grid[j][i] = n
            n += 1
        end
    end
    k = 0
    s1 = 0
    for i = 0 to 100
        s1 += grid[2 - k][i]
    end
    s2 = 0
    for i = 0 to 100
        s2 += grid[~k & 1][i]
        if i == 49
            k = 1
        end
    end
    s3 = 0
    for i = 0 to 100
        s3 += grid[2 - k][i]
        if i == 49
            k = 0
        end
    end
end
;; expect s1 = 24950, s2 = 9950, s3 = 19950

;; case row-index-from-a-call  rule: ARR-11
byte chosen
func byte row_of()
    return chosen
end
word grid[3][100]
byte i, j
word n
long s1, s2
proc main()
    n = 0
    for j = 0 to 3
        for i = 0 to 100
            grid[j][i] = n
            n += 1
        end
    end
    chosen = 1
    s1 = 0
    for i = 0 to 100
        s1 += grid[row_of()][i]
    end
    s2 = 0
    for i = 0 to 100
        s2 += grid[row_of()][i]
        if i == 49
            chosen = 2
        end
    end
end
;; expect s1 = 14950, s2 = 19950

;; case pointers-of-two-loops  rule: ARR-7, ARR-8
; Both loops walk through arrays of their own; the inner one also reads elements of the outer index.
byte area[600]
word other[300]
word w, j
long s
proc main()
    for w = 0 to 600
        area[w] = low(w)
    end
    for j = 0 to 300
        other[j] = j
    end
    s = 0
    for w = 0 to 600 step 100
        for j = 0 to 300 step 50
            s += other[j] + area[w] + area[w + 1]
        end
    end
end
;; expect s = 13320

;; case byte-counter-over-a-word-array  rule: ARR-7, FOR-2
; A byte counter with a bound or a start in a variable: the pointer to the words must not wrap.
word wa[200]
byte i, k = 10, n = 150
long s1, s2, s3
proc main()
    for i = 0 to 200
        wa[i] = i * 3
    end
    s1 = 0
    for i = k to 150
        s1 += wa[i]
    end
    s2 = 0
    for i = 0 to n step 2
        s2 += wa[i]
    end
    s3 = 0
    for i = k to n
        s3 += wa[i]
    end
end
;; expect s1 = 33390, s2 = 16650, s3 = 33390

;; case word-counter-and-a-byte-bound  rule: FOR-1, FOR-3, FOR-10
byte bn, ends[3] = {0, 7, 200}
byte k
word w, v, nw, nd
proc main()
    nw = 0
    nd = 0
    for k = 0 to 3
        bn = ends[k]
        for w = 0 to bn
            nw += 1
        end
        for v = bn to 0 step -1
            nd += 1
        end
    end
end
;; expect nw = 207, w = 200, nd = 207, v = 0

;; case large-steps-in-a-row-of-a-large-array  rule: ARR-11, FOR-2
; The pointer to a row of more than 256 bytes is computed again after a step above 255 or in a variable.
byte img[3][400]
byte r
word w, s = 130
word s1, s2
proc main()
    for r = 0 to 3
        for w = 0 to 400
            img[r][w] = low(w) + r
        end
    end
    r = 2
    s1 = 0
    for w = 0 to 400 step 300
        s1 += img[r][w]
    end
    s2 = 0
    w = 0
    while w < 400
        s2 += img[r][w]
        w += s
    end
end
;; expect s1 = 48, s2 = 276

;; case two-distant-elements-of-a-large-array  rule: ARR-7
; Two elements 400 bytes apart cannot share one pointer.
word big[400]
word i
long s
proc main()
    for i = 0 to 400
        big[i] = i
    end
    s = 0
    for i = 0 to 100
        s += big[i] + big[i + 200]
    end
end
;; expect s = 29900

;; case peek-and-poke-with-a-counter  rule: FN-9, FN-10, VOL-6
; PEEK and POKE with a constant address and a counter, a WORD counter with a known high byte, and the same bytes
; as an array at a fixed address.
;; writes $0600-$060F
byte area[16] @ $0600
byte i
word s, t, u, w
proc main()
    for i = 0 to 8
        poke($0600 + i, i * 3 + 1)
    end
    s = 0
    for i = 0 to 8
        s += peek($0600 + i)
    end
    t = 0
    for w = $0100 to $0108
        t += peek($0500 + w)
    end
    for i = 8 to 16
        poke($05FA + i + 6, peek($0600 + i - 8) + 100)
    end
    u = 0
    for i = 0 to 16
        u += area[i]
    end
end
;; expect area = {byte 1, 4, 7, 10, 13, 16, 19, 22, 101, 104, 107, 110, 113, 116, 119, 122}, s = 92, t = 92, u = 984, i = 16, w = 264

;; case index-moved-by-a-variable-or-a-jump  rule: FOR-4, FOR-11
; The index of a large WORD array moves by a variable, jumps to another value, and the step of FOR is a variable.
word big[300]
word i
byte k
long s1, s2, s3
proc main()
    for i = 0 to 300
        big[i] = i * 3
    end
    k = 7
    s1 = 0
    i = 0
    while i < 297
        s1 += big[i] + big[i + 1] + big[i + 2]
        i += k
    end
    s2 = 0
    for i = 0 to 300
        s2 += big[i]
        if i == 9
            i = 289
        end
    end
    k = 13
    s3 = 0
    for i = 0 to 299 step k
        s3 += big[i] + big[i + 1]
    end
end
;; expect s1 = 57276, s2 = 8970, s3 = 19803, i = 299

;; case offsets-of-a-small-array-with-odd-steps  rule: FOR-11
; The offset of a small WORD array follows its index: steps in a variable, 0, steps of more than 255 bytes, a call
; in the loop, the index changed by a call.
struct Rec
    word a
    word b
    word c
    word d
    word e
end
word sw[100]
Rec rs[20]
byte i, j, k
word n, s1, s2, s3, s4, s5, s6, s7
func byte twice(byte v)
    return v * 2
end
proc bump()
    i += 1
end
proc main()
    n = 0
    for i = 0 to 100
        sw[i] = n
        n += 5
    end
    k = 3
    s1 = 0
    i = 0
    while i < 100
        s1 += sw[i]
        i += k
    end
    s2 = 0
    for i = 0 to 100
        s2 += sw[i]
        i += 0
    end
    s3 = 0
    i = 0
    while i < 100
        s3 += sw[i]
        i += 131
        i -= 129
    end
    s4 = 0
    for i = 0 to 100
        s4 += sw[i] + twice(i)
    end
    s5 = 0
    for i = 0 to 100
        s5 += sw[i]
        if i == 50
            bump()
        end
    end
    for i = 0 to 20
        rs[i].a = i
        rs[i].c = i + 100
    end
    s6 = 0
    s7 = 0
    j = 5
    i = 0
    while i < 20
        s6 += rs[i].a
        s7 += sw[j]
        s6 += rs[i].c
        i += 26
        i -= 25
    end
end
;; expect s1 = 8415, s2 = 24750, s3 = 12250, s4 = 34650, s5 = 24495, s6 = 2380, s7 = 500

;; case rows-that-a-loop-cannot-trust  rule: ARR-11, VOL-3
; The row of a large array comes from data behind a computed pointer, from an element whose index changes, from a
; constant array, from a WORD pointer and from a volatile variable: only the constant one is computed once.
struct Setup
    word row
    word other
end
word grid[3][100]
Setup recs[3]
Setup ^pc = @recs
const word ROWS[3] = {2, 0, 1}
word r
word ^pw = @r
volatile word vrow
word i, n
byte j
long s1, s2, s3, s4, s5
proc main()
    n = 0
    for j = 0 to 3
        for i = 0 to 100
            grid[j][i] = n
            n += 1
        end
    end
    recs[0].row = 1
    recs[1].row = 2
    recs[2].row = 0
    s1 = 0
    for i = 0 to 100
        s1 += grid[(pc + 1)^.row][i]
        if i == 49
            recs[1].row = 0
        end
    end
    j = 0
    s2 = 0
    for i = 0 to 100
        s2 += grid[recs[j].row][i]
        if i == 49
            j = 2
        end
    end
    j = 0
    s3 = 0
    for i = 0 to 100
        s3 += grid[ROWS[j]][i]
    end
    r = 1
    s4 = 0
    for i = 0 to 100
        s4 += grid[pw[0]][i]
        if i == 49
            r = 2
        end
    end
    vrow = 0
    s5 = 0
    for i = 0 to 100
        s5 += grid[vrow][i]
    end
end
;; expect s1 = 14950, s2 = 9950, s3 = 24950, s4 = 19950, s5 = 4950

;; case word-index-plus-a-byte-part  rule: ARR-7, ARR-8
; A WORD counter plus a BYTE element or a BYTE value of a built-in function as the index of a large array; the sum
; crosses a page.
word big[300]
byte offs[2] = {1, 200}
word i, w
byte j
long s1, s2
proc main()
    for i = 0 to 300
        big[i] = i * 3
    end
    j = 1
    s1 = 0
    for i = 0 to 90
        s1 += big[i + offs[j]]
    end
    w = $1234
    s2 = 0
    for i = 0 to 100
        s2 += big[i + low(w)]
    end
end
;; expect s1 = 66015, s2 = 30450

;; case volatile-array-in-a-loop  rule: VOL-1, VOL-4
; Every element of a large volatile array is written and read as written, without a hidden pointer.
volatile byte vb[300]
word w
long s
proc main()
    for w = 0 to 300
        vb[w] = low(w)
    end
    s = 0
    for w = 0 to 300
        s += vb[w]
    end
end
;; expect s = 33586, w = 300

;; case pointer-loop-from-the-name-of-an-array  rule: FOR-8, ARR-16
; The name of an array without an index is its address, also as the start of a pointer loop and of a WORD loop
; (which counts bytes).
word wa[4] = {10, 20, 30, 40}
word ^p
word w, s, c
proc main()
    s = 0
    for p = wa to @wa[3]
        s += p^
    end
    c = 0
    for w = wa to @wa[3]
        c += 1
    end
end
;; expect s = 60, c = 6

;; case asm-block-in-a-loop  rule: BLOCK-7, BLOCK-6
; A block in a loop can change the counter: the loop has no hidden pointer and reads the counter again behind it.
word big[300]
word i
long s
proc main()
    for i = 0 to 300
        big[i] = i
    end
    s = 0
    for i = 0 to 300
        s += big[i]
        asm
            inc _I          ; i is even here: its low byte does not overflow
        end
    end
end
;; expect s = 22350, i = 300

;; case byte-array-with-a-jumping-word-index  rule: FOR-11, ARR-7
; A hidden pointer to the page of a large BYTE array follows a WORD index that jumps over pages: by more than 255,
; by an expression, behind a pointer, and with a second variable in the index.
byte bb[700]
byte ^p
byte j
word i
word s1, s2, s3, s4
proc main()
    for i = 0 to 700
        bb[i] = low(i) + high(i) * 7
    end
    s1 = 0
    i = 3
    while i < 700
        s1 += bb[i]
        i += 260
    end
    s2 = 0
    i = 1
    while i < 700
        s2 += bb[i]
        i = i * 2 + 1
    end
    p = @bb[0]
    s3 = 0
    i = 2
    while i < 700
        s3 += p[i]
        i += 300
    end
    j = 5
    s4 = 0
    i = 0
    while i < 690
        s4 += bb[i + j] + bb[i + j]
        i += 257
    end
end
;; expect s1 = 42, s2 = 508, s3 = 159, s4 = 78

;; case index-variable-twice-in-an-address  rule: ARR-7, ARR-8
; The variable of the loop is twice in the address of an element: no hidden pointer can follow it.
byte bb[700]
byte m[20][20]
word i
byte k, j
word s1, s2, s3
proc main()
    for i = 0 to 700
        bb[i] = low(i) + high(i) * 7
    end
    for k = 0 to 20
        for j = 0 to 20
            m[k][j] = k * 20 + j
        end
    end
    s1 = 0
    for i = 0 to 340
        s1 += bb[i + i]
    end
    s2 = 0
    for k = 0 to 20
        s2 += m[k][k]
    end
    s3 = 0
    i = 0
    while i < 300
        s3 += bb[i + i + 1]
        i += 1
    end
end
;; expect s1 = 40788, s2 = 2198, s3 = 35192

;; case offsets-of-another-index-variable  rule: ARR-7, FOR-11
; The offset of a WORD array follows j, not the variable of the loop: its page changes inside of the loop.
word wbig[400]
word i, j
word s
proc main()
    for i = 0 to 400
        wbig[i] = i * 5
    end
    s = 0
    j = 120
    for i = 0 to 20
        s += wbig[j] + wbig[j]
        j += 1
    end
end
;; expect s = 25900

;; case row-at-a-fixed-address-changed-by-poke  rule: VOL-6, FN-10
; A variable with an address is volatile (VOL-6): POKE to its address changes the row of the following passes.
byte row @ $0610
byte m[4][100]
byte i, r
word s
proc main()
    for r = 0 to 4
        for i = 0 to 100
            m[r][i] = r * 37 + i
        end
    end
    s = 0
    row = 0
    for i = 0 to 100
        s += m[row][i]
        if i == 49
            poke($0610, 2)
        end
    end
end
;; expect s = 8650
;; writes $0610

;; case negative-constant-in-the-index-of-a-small-array  rule: ARR-7, ARR-8
; In a FOR loop the constant of i - c goes into the address of an element of a small array and i * size into the index
; register. That is right only while the offset of i stays below 256, and with a second variable index the whole sum.
byte m[12][20]
word sw[100]
byte i, j, k
word s1, s2, s3, s4, s5
proc main()
    for i = 0 to 12
        for j = 0 to 20
            m[i][j] = i + j * 3
        end
    end
    for i = 0 to 100
        sw[i] = i * 7
    end
    s1 = 0
    j = 19
    for i = 3 to 13
        s1 += m[i - 3][j]
    end
    s2 = 0
    for i = 3 to 13
        s2 += m[i - 3][19]
    end
    s3 = 0
    for i = 120 to 140
        s3 += sw[i - 120]
    end
    s4 = 0
    for i = 100 to 120
        s4 += sw[i - 90]
    end
    s5 = 0
    k = 11
    for i = 19 to 39
        s5 += m[k][i - 19]
    end
end
;; expect s1 = 615, s2 = 615, s3 = 1330, s4 = 2730, s5 = 790

;; case element-in-the-index-of-an-element  rule: ARR-7
; idx[i] inside of the index of another element is followed by a hidden pointer as well.
word idx[200]
byte vals[300]
byte i
word w, s
proc main()
    for i = 0 to 200
        idx[i] = i * 3 / 2
    end
    for w = 0 to 300
        vals[w] = low(w) + 1
    end
    s = 0
    for i = 0 to 200
        s += vals[idx[i]]
    end
end
;; expect s = 22320

;; case elements-in-front-of-the-first-one  rule: ARR-7, STRUCT-3
; A hidden pointer serves several elements around the index; the first access in the loop is not the lowest one, and
; elements more than 256 bytes apart cannot share it.
struct Rgb
    byte r
    byte g
    byte b
end
Rgb c[150]
word w[300]
byte i, k
word j, s1, s2
long s3
proc main()
    for i = 0 to 150
        c[i].r = i
        c[i].g = i * 2
        c[i].b = i + 100
    end
    for j = 0 to 300
        w[j] = j * 11
    end
    s1 = 0
    for i = 0 to 149
        s1 += c[i + 1].r + c[i].g
    end
    s2 = 0
    for i = 0 to 50
        s2 += c[i + 90].r + c[i + 90].g + c[i].b
    end
    k = 3
    s3 = 0
    for j = 0 to 290 step k
        s3 += w[j + 1] + w[j]
    end
end
;; expect s1 = 27851, s2 = 20328, s3 = 308363

;; case offsets-in-two-loops-over-a-small-array  rule: ARR-7
; The inner and the outer loop have offsets of the same size for different variables.
word sw[100]
byte i, j
word s
proc main()
    for i = 0 to 100
        sw[i] = i * 9
    end
    s = 0
    for i = 0 to 10
        for j = 0 to 20
            s += sw[j] + sw[j + 1]
        end
        s += sw[i] + sw[i + 2]
    end
end
;; expect s = 36990

;; case byte-counter-that-wraps-with-a-large-step  rule: FOR-2, FOR-7, FOR-10
; 250 + 10 is 4 in a BYTE: the loop goes on behind the wrap, as in C, until break; no hidden pointer can follow i.
word w[256]
word k
byte i, n
word s
proc main()
    for k = 0 to 256
        w[k] = k * 3
    end
    s = 0
    n = 0
    for i = 250 to 255 step 10
        s += w[i] + w[i]
        n += 1
        if n == 3
            break
        end
    end
end
;; expect s = 1608, n = 3, i = 14

;; case volatile-row-changed-by-an-interrupt  rule: VOL-3, VOL-1
; The row of m[vrow][i] is read again in every pass: the interrupt changes it while the loop waits. The
; loop goes round its row until then; it begins long before the interrupt in every variant.
volatile byte vrow
byte m[2][256]
word irq_vector @$FFFE
byte i, x
proc tick() #interrupt
    vrow = 1
end
proc main()
    i = 0
    repeat
        m[0][i] = 0
        m[1][i] = 5
        i += 1
    until i == 0
    vrow = 0
    irq_vector = @tick
    asm
        cli
    end
    repeat
        x = m[vrow][i]
        i += 1
    until x != 0
end
;; expect x = 5, vrow = 1
;; irq 40000
;; writes $FFFE-$FFFF

;; case last-page-with-elements-of-three-bytes  rule: FOR-1, ARR-7
; A WORD loop up to a multiple of 256 tests the high byte only after a carry; the hidden pointer to elements of 3 bytes
; moves in every pass all the same.
struct Rgb
    byte r
    byte g
    byte b
end
Rgb c[520]
word i
long s
proc main()
    for i = 0 to 520
        c[i].g = low(i)
        c[i].b = high(i)
    end
    s = 0
    for i = 0 to 512
        s += c[i].g + c[i].b + low(i)
    end
end
;; expect s = 130816

;; case counter-at-a-fixed-address-changed-by-poke  rule: VOL-6, FN-10
; A variable with an address is volatile (VOL-6): no hidden pointer follows it, POKE to its address moves the index.
word fi @ $0620
byte bb[700]
word k
long s
proc main()
    for k = 0 to 700
        bb[k] = low(k) + high(k) * 7
    end
    s = 0
    fi = 0
    while fi < 700
        s += bb[fi]
        fi += 1
        if fi == 10
            poke($0620, 200)
        end
    end
end
;; expect s = 65635
;; writes $0620-$0621

;; case volatile-counter-is-read-for-every-access  rule: VOL-1, VOL-3
; No hidden pointer follows a volatile index: every access of vi in the source (vi = 0, vi < 700, bb[vi],
; vi += 1) accesses its high byte once.
volatile word vi
byte bb[700]
word s, i
proc main()
    for i = 0 to 700
        bb[i] = 1
    end
    s = 0
    vi = 0
    while vi < 700
        s += bb[vi]
        vi += 1
    end
end
;; expect s = 700
;; code main =4 \b_VI\+1$

;; case addresses-of-elements-in-a-loop  rule: ARR-16, PTR-1
; @bb[i], @w[k] and the row m[k] are addresses, not values: they need the address, not a read of the element.
byte bb[700]
word w[300]
byte m[20][16]
word i
byte k, j
byte ^p
word ^q
long s1, s2
word s3
proc main()
    for i = 0 to 700
        bb[i] = low(i) + high(i) * 7
    end
    for i = 0 to 300
        w[i] = i * 13
    end
    for k = 0 to 20
        for j = 0 to 16
            m[k][j] = k + j
        end
    end
    s1 = 0
    for i = 0 to 600
        p = @bb[i]
        s1 += p^
    end
    s2 = 0
    for k = 0 to 250
        q = @w[k]
        s2 += q^ + w[k]
    end
    s3 = 0
    for k = 0 to 20
        p = m[k]
        s3 += p[3] + m[k][5]
    end
end
;; expect s1 = 70340, s2 = 809250, s3 = 540

;; case index-that-wraps-at-16-bits-in-a-small-array  rule: EXPR-5, ARR-8
; i + 6 and i + 32767 are computed in 16 bits and wrap to the first elements, also in large arrays: the constant
; part of the address and the index register must not pass 2^16.
byte bb[40]
word w[20]
word big[300]
byte lb[600]
word i
word s1, s2, s3
proc main()
    for i = 0 to 40
        bb[i] = low(i) * 3 + 1
    end
    for i = 0 to 20
        w[i] = i * 100 + 7
    end
    for i = 0 to 300
        big[i] = i * 11 + 3
    end
    for i = 0 to 600
        lb[i] = low(i) + 2
    end
    s1 = 0
    for i = 65530 to 65535
        s1 += bb[i + 6] + w[i + 6]
    end
    s2 = 0
    for i = 32769 to 32780
        s2 += bb[i + 32767]
    end
    s3 = 0
    for i = 65530 to 65535
        s3 += big[i + 6] + lb[i + 6]
    end
end
;; expect s1 = 1070, s2 = 176, s3 = 145

;; case word-counter-with-a-byte-end  rule: FOR-1, FOR-3, ARR-7
; From 0 up to a BYTE variable, or from it down: the high byte of i stays 0, the elements are those of the
; first page.
byte bb[600]
word i
byte n
word s1, s2
proc main()
    for i = 0 to 600
        bb[i] = low(i) + high(i) * 50
    end
    n = 200
    s1 = 0
    for i = 0 to n
        s1 += bb[i]
    end
    s2 = 0
    for i = n to 0 step -1
        s2 += bb[i]
    end
end
;; expect s1 = 19900, s2 = 20100

;; case offsets-of-two-variables-with-the-same-scale  rule: ARR-7, FOR-1
; Both loops have an offset for elements of two bytes: that of the outer loop does not serve j.
word wa[100]
word wb[100]
byte i, j
long s
proc main()
    for i = 0 to 100
        wa[i] = i * 3
        wb[i] = i * 7 + 1
    end
    s = 0
    for i = 0 to 10
        for j = 0 to 50
            s += wa[i] + wb[j]
        end
    end
end
;; expect s = 93000

;; case counter-up-to-a-wider-end  rule: FOR-1, FOR-10
; A BYTE variable never reaches the end 300 and a WORD variable never reaches 70000: the loops run until
; break, also through the values 44 and 4464 (the low bytes of the ends).
byte i
word j, n, k1, k2
long m
proc main()
    n = 300
    k1 = 0
    for i = 0 to n
        k1 += 1
        if k1 == 400
            break
        end
    end
    m = 70000
    k2 = 0
    for j = 0 to m
        k2 += 1
        if k2 == 5000
            break
        end
    end
end
;; expect k1 = 400, i = 143, k2 = 5000, j = 4999

;; case word-index-that-goes-down-by-more-than-a-page  rule: ARR-7, FOR-11
; i -= 260 changes the high byte by more than 1; the subtraction leaves the carry set.
byte bb[700]
word i
long s
proc main()
    for i = 0 to 700
        bb[i] = low(i) ^ high(i)
    end
    s = 0
    i = 690
    repeat
        s += bb[i] + bb[i + 3]
        i -= 260
    until i < 260
end
;; expect s = 710, i = 170

;; case counter-behind-a-loop-that-does-not-run  rule: FOR-1, FOR-10
; The body does not read i, so i counts the passes; when n is 0 the loop does not run and i keeps the start.
word i, n, c, k
proc main()
    i = 77
    n = 0
    c = 0
    for i = 0 to n
        c += 1
    end
    k = i
    n = 5
    for i = 0 to n
        c += 2
    end
end
;; expect k = 0, i = 5, c = 10

;; case negative-constant-at-the-end-of-a-small-array  rule: ARR-7, ARR-11
; w[i - 1] up to i = 128 and m[i - 3][j] up to the last element: i * 2 and i * 6 + j * 2 reach 256, one more
; than the index register holds.
word w[128]
word m[40][3]
byte i, j
word s1, s2
proc main()
    for i = 0 to 128
        w[i] = i * 5 + 1
    end
    for i = 0 to 40
        for j = 0 to 3
            m[i][j] = i * 10 + j
        end
    end
    s1 = 0
    for i = 1 to 129
        s1 += w[i - 1]
    end
    j = 2
    s2 = 0
    for i = 3 to 43
        s2 += m[i - 3][j]
    end
end
;; expect s1 = 40768, s2 = 7880

;; case negative-constant-in-the-index-of-a-zero-page-array  rule: DECL-17, ARR-7
; zb - 200 is below the zero page: the index is computed.
byte zb[40] #ZP
byte i
word s
proc main()
    for i = 0 to 40
        zb[i] = i + 1
    end
    s = 0
    for i = 200 to 240
        s += zb[i - 200]
    end
end
;; expect s = 820

;; case same-element-on-both-sides-next-to-a-hidden-pointer  rule: ARR-7, ASSIGN-1
; Both ws[b] are one index in X while Y walks through wb[b + d] behind a hidden pointer (wb is large).
word ws[20]
word wb[300]
byte b, d
word s, n1, n2
proc main()
    for b = 0 to 40
        wb[b] = b * 100
    end
    for b = 0 to 20
        ws[b] = 5000
    end
    d = 7
    for b = 3 to 14
        ws[b] = ws[b] - wb[b + d]
    end
    s = 0
    for b = 3 to 14
        s += ws[b]
    end
    n1 = ws[2]
    n2 = ws[14]
end
;; expect s = 38500, n1 = 5000, n2 = 5000
;; code main =2 \bSBC \(

;; case negative-constant-that-fits-into-the-address  rule: ARR-7, ARR-8, STRUCT-1
; The constant of i - c goes into the address when the offsets stay below 256: a field of an element, a row of a small 2-D
; array whose last element is near enough, and not for i + i - c (i twice).
struct T
    byte x
    word y
    byte z
end
T tt[30]
byte m[5][20]
byte bb[40]
byte i, j
word s1, s2, s3, s4
proc main()
    for i = 0 to 30
        tt[i].y = i * 10
    end
    for i = 0 to 5
        for j = 0 to 20
            m[i][j] = i * 20 + j
        end
    end
    for i = 0 to 40
        bb[i] = i
    end
    s1 = 0
    for i = 6 to 30
        s1 += tt[i - 6].y
    end
    s2 = 0
    j = 7
    for i = 2 to 7
        s2 += m[i - 2][j]
    end
    s3 = 0
    for i = 3 to 20
        s3 += bb[i + i - 3]
    end
    s4 = 0
    for i = 3 to 15
        s4 += tt[i + i - 3].y
    end
end
;; expect s1 = 2760, s2 = 235, s3 = 323, s4 = 1680

;; case endless-loops-with-steps  rule: FOR-7, FOR-2, FOR-3
; The variable passes the bound: 0, 7 … 252, 259 = 3; 10, 7, 4, 1, -2 = 254; 250, 260 = 4; a word 0, 2 … 65534, 65536 = 0.
byte i
word w
proc main()
    for i = 0 to 255 step 7
    end
    for i = 10 to 0 step -3
    end
    for i = 250 to 255 step 10
    end
    for w = 0 to 65535 step 2
    end
end
;; warning 5:5: FOR loop never ends: BYTE variable 'I' cannot reach the bound 255 with step 7
;; warning 7:5: FOR loop never ends: BYTE variable 'I' cannot reach the bound 0 with step -3
;; warning 9:5: FOR loop never ends: BYTE variable 'I' cannot reach the bound 255 with step 10
;; warning 11:5: FOR loop never ends: WORD variable 'W' cannot reach the bound 65535 with step 2
;; compile

;; case loops-that-end-at-the-last-value  rule: FOR-7, FOR-2, FOR-10
; 0, 3 … 252, 255 ends at 255; 0, 5 … 250 ends at 255 (not below 255); 20, 15 … 5, 0 ends at 0: no warning.
byte i, a, b, c
proc main()
    for i = 0 to 255 step 3
    end
    a = i
    for i = 0 to 251 step 5
    end
    b = i
    for i = 20 to 0 step -5
    end
    c = i
end
;; expect a = 255, b = 255, c = 0

;; case endless-loop-with-an-unknown-start  rule: FOR-7
; A bound above the type is never reached, wherever the loop starts.
byte i, s
proc main()
    s = 3
    for i = s to 256
    end
end
;; warning 5:5: FOR loop never ends: BYTE variable 'I' cannot reach the bound 256
;; compile

;; case empty-endless-loop-behind-a-call  rule: WHILE-1
byte n = 0
proc f()
    n += 1
end
proc main()
    f()
    while 1
    end
end
;; compile
;; code main =1 \b(JMP|BRA)\b

;; case loops-that-are-left-by-break-or-return  rule: FOR-7
; A BREAK of the loop (also in an IF) or a RETURN (also in an inner loop or a SWITCH) ends it: no warning.
byte i, n, r
proc first()
    for i = 0 to 256
        if i == 9
            break
        end
    end
    n = i
end
proc second()
    for i = 0 to 256
        while 1
            if i == 7
                return
            end
            break
        end
    end
end
proc third()
    for i = 0 to 256
        switch i
            case 5
                return
        end
    end
end
proc main()
    first()
    second()
    r = i
    i = 0
    third()
end
;; expect n = 9, r = 7, i = 5

;; case break-of-an-inner-loop-or-a-switch  rule: FOR-7, WHILE-3
; That BREAK leaves only the inner loop or the switch: the warning stays.
byte i, j
proc main()
    for i = 0 to 256
        for j = 0 to 3
            break
        end
        switch i
            case 1
                break
        end
    end
end
;; warning 4:5: FOR loop never ends: BYTE variable 'I' cannot reach the bound 256
;; compile

;; case loops-that-do-not-run-give-no-warning  rule: FOR-7, FOR-1, FOR-3
; None of them runs, so none is endless: the variable keeps its start (FOR-10).
byte i, a, b, c, d
proc main()
    for i = 250 to 10 step 10
    end
    a = i
    for i = 5 to 200 step -10
    end
    b = i
    for i = 10 to 256 step -1
    end
    c = i
    for i = 10 to -1 step -1
    end
    d = i
end
;; expect a = 250, b = 5, c = 10, d = 10

;; case endless-loop-with-an-if-that-stays  rule: FOR-7
; An IF without BREAK or RETURN (also without ELSE) does not end the loop.
byte i, n
proc main()
    for i = 0 to 256
        if i == 3
            n = 1
        end
    end
end
;; warning 4:5: FOR loop never ends: BYTE variable 'I' cannot reach the bound 256
;; compile

;; case break-in-an-else  rule: FOR-7, IF-2
byte i, n = 0
proc main()
    for i = 0 to 256
        if i < 6
            n += 1
        else
            break
        end
    end
end
;; expect i = 6, n = 6

;; case index-behind-a-loop-and-after-an-assignment  rule: FOR-10, ARR-8
; the index register of the loop is not used for the next element once the variable changes (from the older test 257)
byte a[20] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19}
byte r[2]
byte last
proc main()
    byte i
    for i = 0 to 3
    end
    r[0] = a[i]
    i = i + 1
    r[1] = a[i]
    repeat
        i += 1
    until i > 5
    last = i
end
;; expect r = {3, 4}, last = 6

;; case volatile-bound-read-once  rule: VOL-3, FOR-6
; (from the older test 280)
volatile byte flag = 3
byte n
proc main()
    byte i
    n = 0
    for i = 0 to flag
        n += 1
    end
end
;; expect n = 3

;; case volatile-bound-that-the-body-does-not-change  rule: VOL-3, FOR-6
; One read in front of the loop, no comparison with the variable itself in every pass
;; code main =1 _FLAG
;; code main =0 C(MP|PX|PY) _FLAG
;; expect n = {1, 2, 3, 0}
volatile byte flag = 3
byte n[4] = {0, 0, 0, 0}
proc main()
    byte i
    for i = 0 to flag
        n[i] = i + 1
    end
end

;; case static-counter-read-through-a-pointer  rule: FOR-10, PTR-2
; The body finds the number of the pass in s
;; expect sum = 10, last = 5
byte sum = 0, last
proc main()
    static byte s = 0
    byte ^p = @s
    for s = 0 to 5
        sum += p^
    end
    last = s
end

;; case static-counter-left-by-return  rule: FOR-10, STATIC-1
; The next call finds the number of the pass in s, not that of the passes that were left
;; expect seen = {0, 2}
byte n = 0, calls = 0, seen[2]
proc early()
    static byte s = 0
    seen[calls] = s
    calls += 1
    for s = 0 to 20
        n += 1
        if n == 3
            return
        end
    end
end
proc main()
    early()
    early()
end

;; case global-counter-that-a-handler-reads  rule: FOR-10, IRQ-3
; The handler finds the number of the pass in s (about 50), not that of the passes that are left
;; irq 700
;; writes $FFFE-$FFFF
;; expect n = 250, small = 1
volatile byte done = 0
byte s, n = 0, seen = 0, small = 0
word irq_vector @$FFFE
proc tick() #interrupt
    seen = s
    done = 1
end
proc main()
    irq_vector = @tick
    asm
        cli
    end
    for s = 0 to 250
        n += 1
    end
    while done == 0
    end
    if seen > 10 && seen < 100
        small = 1
    end
end

;; case global-counter-left-by-return-and-by-break  rule: FOR-10, CALL-17
; (from the older test 354)
byte b, c = 7, after_early, after_loop
proc early()
    for b = 0 to 20
        if c == 7
            return
        end
    end
end
proc main()
    early()
    after_early = b
    for b = 3 to 20
        if b == 5
            break
        end
    end
    after_loop = b
end
;; expect after_early = 0, after_loop = 5

;; case loops-that-do-not-run-and-searches  rule: FOR-1, FOR-10
; a loop whose start is not below its bound, a search that returns from the loop or behind it, a word loop over 255
; (from the older test 265)
byte big[300]
byte trips, found, missing
word jsum
func byte find(byte v)
    byte i
    for i = 0 to 200
        if big[i] == v
            return i
        end
    end
    return $FF
end
proc main()
    byte i, z
    word j, k
    for k = 0 to 200
        big[k] = k + 1
    end
    z = 0
    trips = 0
    for i = 5 to z
        trips += 1
    end
    found = find(78)
    missing = find(250)
    jsum = 0
    for j = 250 to 260
        jsum += j
    end
end
;; expect trips = 0, found = 77, missing = $FF, jsum = 2545

;; case index-register-after-a-branch-in-a-loop-down  rule: FOR-3, ARR-8
; (from the older test 336)
word gw0 = 300
byte ab[16] = {0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16}
proc after_if()
    byte lb0 = 128
    byte i = 0
    byte ^pb = @ab
    for i = 5 to 0 step -1
        if !pb[(lb0 & 15)]
            gw0 = (pb[i] ^ 0)
        end
    end
end
proc main()
    after_if()
end
;; expect gw0 = 2

;; case word-loop-and-decimal-mode-in-assembler  rule: FOR-8, BLOCK-7
; the decimal mode that an asm block sets at the end changes nothing that was computed (from the older test 355)
word count
proc main()
    word i
    count = 0
    for i = 0 to 300
        count += 1
    end
    asm
        sed
    end
end
;; expect count = 300

;; case calls-in-the-start-and-step-of-a-for-loop  rule: DECL-10, FOR-6
; first() and stepping() are called only there: their locals must not share places with the locals of main
func byte first()
    byte t1 = 101, t2 = 102, t3 = 103
    return t1 + t2 + t3 - 306
end
func byte stepping()
    byte u1 = 111, u2 = 112, u3 = 113
    return u1 + u2 + u3 - 335
end
byte r1, r2, r3, n
proc main()
    byte a = 1, b = 2, c = 3
    byte i
    n = 0
    for i = first() to 3 step stepping()
        n += 1
    end
    r1 = a
    r2 = b
    r3 = c
end
;; expect n = 3, r1 = 1, r2 = 2, r3 = 3

;; case asm-block-that-changes-the-bound-of-a-loop  rule: FOR-6, BLOCK-7
; the bound is evaluated once: a change by an asm block in the body does not change the number of passes
byte passes = 0
byte last, last_i
proc main()
    byte i
    byte n = 5
    for i = 0 to n
        passes += 1
        asm
            lda #2
            sta _MAIN$N
        end
    end
    last = n
    last_i = i
end
;; expect passes = 5, last = 2, last_i = 5

;; case calls-in-the-conditions-of-a-loop-body-change-its-bound  rule: FOR-6, FOR-10
; the bound is evaluated once: g() in a condition, in a nested FOR, a switch and a REPEAT changes n; behind the loop the
; variable has the value that ended it
byte n = 5
byte p1 = 0, p2 = 0, p3 = 0, p4 = 0
byte i1, i2, i3, i4
func byte g()
    n = 2
    return 1
end
proc main()
    byte i, j
    for i = 0 to n
        p1 += 1
        if g() == 9
            p1 = 0
        end
    end
    i1 = i
    n = 5
    for i = 0 to n
        p2 += 1
        for j = 0 to g()
        end
    end
    i2 = i
    n = 5
    for i = 0 to n
        p3 += 1
        switch g()
            case 9
                p3 = 0
        end
    end
    i3 = i
    n = 5
    for i = 0 to n
        p4 += 1
        repeat
        until g() == 1
    end
    i4 = i
end
;; expect p1 = 5, p2 = 5, p3 = 5, p4 = 5, i1 = 5, i2 = 5, i3 = 5, i4 = 5

;; case call-in-a-list-of-a-local-initializer-changes-the-bound-of-a-loop  rule: FOR-6, FOR-10, ARR-5
; the list of a local of h() calls g(), which changes n: the loop reads its bound once
byte n = 5
byte last_i
func byte g()
    n = 2
    return 1
end
proc h()
    byte m[2] = {g(), 0}
end
proc main()
    byte i
    for i = 0 to n
        h()
    end
    last_i = i
end
;; expect last_i = 5, n = 2

;; case call-that-changes-the-bound-in-a-nested-statement  rule: FOR-6, FOR-10
; setn() changes the bound inside of an IF: the loop reads its bound once
byte n = 5
byte last_i
proc setn()
    if n > 0
        n = 2
    end
end
proc main()
    byte i
    for i = 0 to n
        setn()
    end
    last_i = i
end
;; expect last_i = 5, n = 2

;; case asm-block-of-a-called-routine-changes-the-bound  rule: FOR-6, BLOCK-7
; the asm blocks of setn() and setm() (one inside of an IF) change the bounds of the loops
byte n = 5
byte m = 5
byte last_i, last_j
proc setn()
    asm
        lda #2
        sta _N
    end
end
proc setm()
    if m > 0
        asm
            lda #2
            sta _M
        end
    end
end
proc main()
    byte i
    for i = 0 to n
        setn()
    end
    last_i = i
    for i = 0 to m
        setm()
    end
    last_j = i
end
;; expect last_i = 5, last_j = 5, n = 2, m = 2

;; case address-of-a-variable-taken-in-an-asm-block  rule: FOR-6, BLOCK-6
; the asm block takes the address of n: the store through p changes the bound
byte n = 5
byte ^p
byte last_i
proc main()
    byte i
    asm
        lda #<_N
        sta _P
        lda #>_N
        sta _P+1
    end
    for i = 0 to n
        p^ = 2
    end
    last_i = i
end
;; expect last_i = 5, n = 2

;; case call-that-changes-a-local-bound-through-a-pointer  rule: FOR-6, FOR-10
; setn() writes the local n of main through a pointer
byte ^pn
byte last_i
proc setn()
    pn^ = 2
end
proc main()
    byte i
    byte n = 5
    pn = @n
    for i = 0 to n
        setn()
    end
    last_i = i
end
;; expect last_i = 5

;; case call-that-changes-a-bound-of-a-procedure-that-is-not-the-last-one  rule: FOR-6, FOR-10
; which locals pointers can reach is asked for every routine, not only for the last one
byte ^pn
byte last_i
proc setn()
    pn^ = 2
end
proc work()
    byte i
    byte n = 5
    pn = @n
    for i = 0 to n
        setn()
    end
    last_i = i
end
proc main()
    work()
end
;; expect last_i = 5

;; case routine-reached-through-an-address-in-assembler-changes-the-bound  rule: FOR-6, BLOCK-7
; call_vec() reaches setn() through its address (RTS to an address on the stack): setn() may change n
byte n = 5
word vec
byte last_i
proc setn()
    n = 2
end
proc call_vec()
    asm
        jsr disp
        jmp done
disp:   lda _VEC+1
        pha
        lda _VEC
        pha
        rts
done:
    end
end
proc main()
    byte i
    vec = @setn - 1
    for i = 0 to n
        call_vec()
    end
    last_i = i
end
;; expect last_i = 5, n = 2

;; case static-variable-of-a-loop-without-calls  rule: STATIC-1, FOR-10
; nothing but the routine itself reads its static i: the loop may count down, behind it i has the value that ended it
byte sum = 0
proc count()
    static byte i = 0
    for i = 0 to 10
        sum += 1
    end
end
proc main()
    count()
end
;; expect sum = 10, count.i = 10

;; case loop-variable-read-through-a-pointer-in-the-loop  rule: FOR-10, PTR-3
; p points to the global i: the loop keeps i up to date in every pass, p^ reads it
byte i
byte ^p
word s = 0
proc main()
    p = @i
    for i = 0 to 5
        s += p^
    end
end
;; expect s = 10, i = 5

;; case call-that-changes-a-global-bound-through-a-pointer  rule: FOR-6, FOR-10
; setn() writes the global n through a pointer
byte n = 5
byte ^pn
byte last_i
proc setn()
    pn^ = 2
end
proc main()
    byte i
    pn = @n
    for i = 0 to n
        setn()
    end
    last_i = i
end
;; expect last_i = 5, n = 2

;; case row-from-an-element-of-a-local-array-changed-through-its-name  rule: ARR-7, PTR-3
; small[0] chooses the row and is changed through p = small (no @): the row follows it from the second pass on
byte m[3][120]
byte r00, r01, r11, r0x
proc main()
    byte small[2]
    byte ^p
    byte i
    small[0] = 0
    p = small
    for i = 0 to 120
        m[0][i] = 0
        m[1][i] = 0
    end
    for i = 0 to 120
        m[small[0]][i] = 1
        p^ = 1
    end
    r00 = m[0][0]
    r01 = m[0][1]
    r11 = m[1][1]
    r0x = m[1][119]
end
;; expect r00 = 1, r01 = 0, r11 = 1, r0x = 1

;; case call-of-a-call-changes-the-bound  rule: FOR-6, FOR-10
; a() calls b(), b() calls c(), which changes the bound
byte n = 5
byte last_i
proc c()
    n = 2
end
proc b()
    c()
end
proc a()
    b()
end
proc main()
    byte i
    for i = 0 to n
        a()
    end
    last_i = i
end
;; expect last_i = 5, n = 2

;; case call-in-a-local-initializer-of-a-routine-with-an-array-field-value  rule: FOR-6, STRUCT-10
; h() has an array field as a value in its body and calls g() in the initializer of a local: g() changes the bound of the loop
struct Box
    byte n
    byte a[3]
end
Box bx
byte n = 5
byte last_i
word w
func byte g()
    n = 2
    return 1
end
proc h()
    byte m = g()
    w = bx.a
end
proc main()
    byte i
    for i = 0 to n
        h()
    end
    last_i = i
end
;; expect last_i = 5, n = 2
;; warning 15:10: The value of 'M' is never used (declare it with #KEEP when it has to be computed all the same)

;; case step-in-a-variable-keeps-its-place  rule: FOR-6, DECL-10
; The step is read in every pass; t, which the body writes, must not take its place
byte r
proc main()
    byte s = 3
    byte i
    byte t
    byte count = 0
    for i = 0 to 20 step s
        t = i * 2
        count += 1
    end
    r = count
end
;; expect r = 7
;; warning 6:10: The value of 'T' is never used (declare it with #KEEP when it has to be computed all the same)

;; case loop-without-a-body-beside-a-parameter  rule: DECL-10, FOR-10
; p is read behind the loop; the variable of the loop must not take its place
byte r, s
proc count(byte p)
    byte i
    for i = 0 to 9
    end
    r = p
    s = i
end
proc main()
    count(6)
end
;; expect r = 6, s = 9

;; case bound-in-a-hidden-variable-in-a-small-zero-page  rule: FOR-6, PROG-2
; The bound n + 3 is kept in a hidden local variable: it has its place in zero page like the other locals, before n and hot
;; flags -ZPSTART 0xFE
byte n = 5, hot = 0
proc main()
    byte i
    for i = 0 to n + 3
        hot += 1
    end
end
;; expect hot = 8

;; case offset-of-a-loop-without-room-in-zero-page  rule: FOR-1, PROG-2
; the hidden pointers of the arrays fill the zero page, the common offset of both is outside of it
;; flags -ZPSTART 242
word wa[200], wb[200], i, s
proc main()
    for i = 0 to 200
        wa[i] = i
        wb[i] = i + 1
    end
    s = 0
    for i = 0 to 200
        wa[i] += wb[i]
        s += wa[i]
    end
end
;; expect s = 40000, i = 200

;; case loops-that-write-through-pointers  rule: FOR-1, PTR-7
; the pointers themselves do not change: every loop has a hidden pointer that moves, no address is computed in a pass
struct Target
    byte ^bytes
    word ^words
end
byte a[600]
word b[100]
Target t
byte ^p
word w, sum = 0
byte i
proc fill(byte ^dest, word n)
    word k
    for k = 0 to n
        dest[k] = 3
    end
end
proc main()
    p = @a
    t.bytes = @a[300]
    t.words = @b
    for w = 0 to 300
        p[w] = 1
    end
    for w = 0 to 300
        t.bytes[w] = 2
    end
    for i = 0 to 100
        t.words[i] = 500
    end
    fill(@a[100], 300)
    for w = 0 to 600
        sum += a[w]
    end
    for i = 0 to 100
        sum += b[i]
    end
end
;; expect sum = 51400
;; code main =0 __TMP0
;; code fill =0 __TMP0

;; case loops-whose-writes-change-their-pointers  rule: FOR-1, PTR-7
; q points to the pointer that the loop writes through, a call moves r: no hidden pointer is right there
struct Target
    byte ^dest
end
byte a[8] = {0, 0, 0, 0, 0, 0, 0, 0}, b[8] = {0, 0, 0, 0, 0, 0, 0, 0}, c[8] = {0, 0, 0, 0, 0, 0, 0, 0}
Target t
byte ^p, ^q, ^r
word i
proc move()
    r += 1
end
proc main()
    t.dest = @a
    q = @t.dest
    for i = 0 to 4
        t.dest[i] = i + 1
        t.dest[i] += 10
        if i == 1
            q[0] = low(@b)
            q[1] = high(@b)
        end
    end
    p = @a[4]
    q = @p
    for i = 0 to 4
        p[i] = i + 1
        p[i] += 20
        if i == 1
            q[0] = low(@b[4])
            q[1] = high(@b[4])
        end
    end
    r = @c
    for i = 0 to 3
        r[i] = 7
        r[i] += i
        move()
    end
end
;; expect a = {11, 12, 0, 0, 21, 22, 0, 0}, b = {0, 0, 13, 14, 0, 0, 23, 24}, c = {7, 0, 8, 0, 9, 0, 0, 0}

;; case bound-without-to  rule: FOR-1
byte i, n
proc main()
    for i = 0 step 5
        n = i
    end
end
;; error 3:15: Expected keyword 'TO', got keyword 'STEP'

;; case inner-loop-with-the-pointers-of-the-outer-one  rule: ARR-7, ARR-8
; the element depends only on the variable of the outer loop: 2 bytes, 3 bytes with several fields, 1 byte
struct Rgb
    byte r
    byte g
    byte b
end
word w[300]
Rgb c[300]
byte b[700]
word i
byte j
long s1, s2, s3
proc main()
    for i = 0 to 300
        w[i] = i * 3
        c[i].r = low(i)
        c[i].g = low(i * 3)
        c[i].b = low(i * 5)
    end
    for i = 0 to 700
        b[i] = low(i)
    end
    for i = 0 to 290
        for j = 0 to 4
            w[i] += j + i
        end
    end
    for i = 1 to 299
        for j = 0 to 3
            c[i].b += c[i].r
            c[i + 1].g += j
        end
    end
    for i = 0 to 600
        for j = 0 to 2
            b[i] += j + 1
        end
    end
    s1 = 0
    s2 = 0
    s3 = 0
    for i = 0 to 300
        s1 += w[i]
        s2 += c[i].r
        s2 += c[i].g
        s2 += c[i].b
    end
    for i = 0 to 700
        s3 += b[i]
    end
end
;; expect s1 = 303910, s2 = 105557, s3 = 83122

;; case elements-at-the-end-of-the-reach-of-a-pointer  rule: ARR-7, STRUCT-3
; (pointer),Y reaches 256 bytes: another element ends just there, one byte behind it, or starts behind it; the near one first or last
struct Three
    byte r
    byte g
    byte b
end
struct Six
    word a
    byte x
    word b
    byte y
end
Three c[250]
Six s[150]
word i
long s1, s2, s3, s4, s5
proc put(byte ^p, byte n)
    p^ += n
end
proc main()
    for i = 0 to 250
        c[i].r = low(i)
        c[i].g = low(i * 3)
        c[i].b = low(i * 7)
    end
    for i = 0 to 150
        s[i].a = i * 500
        s[i].b = i * 300
        s[i].x = 1
        s[i].y = low(i)
    end
    s1 = 0
    s2 = 0
    s3 = 0
    s4 = 0
    s5 = 0
    for i = 0 to 160
        s1 += c[i].r + c[i + 85].r          ; 255 bytes: the last one
        s2 += c[i + 85].g + c[i].r          ; 256 bytes
    end
    for i = 0 to 100
        s3 += s[i].x + s[i + 42].b          ; from 253 to 254 bytes behind x
        s4 += s[i + 43].a + s[i].b          ; from 255 to 256
        s5 += s[i].x + s[i + 42].y + s[i + 43].a
    end
    for i = 0 to 100
        put(@c[i].r, 1)
        put(@c[i + 85].r, 2)
        put(@c[i + 85].g, 3)
        c[i].b = 0
    end
    for i = 0 to 250
        s5 += c[i].r
        s5 += c[i].g
        s5 += c[i].b
    end
end
;; expect s1 = 39040, s2 = 32032, s3 = 2745100, s4 = 5389104, s5 = 3995119

;; case elements-that-stay-the-same-in-a-loop  rule: ARR-7, WHILE-1
; the index does not change: rows of 256 and 512 bytes, elements of 2 bytes, an index with a product
byte g[5][256]
word h[4][256], w[400], i, j, r[5]
byte n, k
proc main()
    i = 3
    j = 150
    k = 7
    g[3][7] = 0
    g[4][7] = 7
    h[3][7] = 0
    w[150] = 1
    w[300] = 5
    w[301] = 6
    n = 20
    while n > 0
        g[i][k] += n
        g[i + 1][k] += 1
        h[i][k] += 1000
        w[j] += 2
        w[j * 2] += w[j * 2 + 1]
        n -= 1
    end
    r[0] = g[3][7]
    r[1] = g[4][7]
    r[2] = w[150]
    r[3] = w[300]
    r[4] = h[3][7]
end
;; expect r = {210, 27, 41, 125, 20000}, n = 0

;; case steps-of-almost-and-exactly-256-bytes  rule: FOR-2, FOR-11, ARR-8
;; cycles 3000000
word w[1000]
long l[300]
word i
long s1, s2, s3, s4, s5, s6, s7
proc main()
    for i = 0 to 1000
        w[i] = i * 7
    end
    s1 = 0
    for i = 0 to 1000 step 127          ; 254 bytes
        s1 += w[i]
    end
    s2 = 0
    for i = 0 to 1000 step 128          ; 256 bytes
        s2 += w[i]
    end
    s3 = 0
    for i = 0 to 1000 step 129
        s3 += w[i]
    end
    s4 = 0
    for i = 999 to 103 step -128
        s4 += w[i]
    end
    s5 = 0
    i = 0
    while i < 1000
        s5 += w[i]
        i += 65535                      ; the same as -1
        i += 65
    end
    for i = 0 to 300
        l[i] = i * 11
    end
    s6 = 0
    for i = 0 to 300 step 63            ; 252 bytes
        s6 += l[i]
    end
    s7 = 0
    for i = 0 to 300 step 64            ; 256 bytes
        s7 += l[i]
    end
end
;; expect s1 = 24892, s2 = 25088, s3 = 25284, s4 = 30135, s5 = 53760, s6 = 6930, s7 = 7040

;; case steps-of-255-and-256-bytes-over-a-byte-array  rule: FOR-2, FOR-11, ARR-7
;; cycles 3000000
byte b[3000]
byte ^p
struct Holder
    byte tag
    byte ^data
end
Holder h
word i, w
long s1, s2, s3, s4, s5, s6
proc main()
    for i = 0 to 3000
        b[i] = low(i * 3) + high(i)
    end
    s1 = 0
    i = 0
    while i < 3000
        s1 += b[i]
        i += 255
    end
    s2 = 0
    i = 0
    while i < 3000
        s2 += b[i]
        i += 256
    end
    w = 300
    p = @b
    s3 = 0
    i = 0
    while i < 3000
        s3 += p[i]
        i = i + w
    end
    s4 = 0
    i = 0
    while i < 2995
        s4 += (p + 5 + i)^
        i = i + w
    end
    h.data = @b
    s5 = 0
    i = 0
    while i < 3000
        s5 += h.data[i]
        i = i + w
    end
    s6 = 0
    i = 0
    while i < 2700
        s6 += b[i + w]
        i = i + w
    end
end
;; expect s1 = 2673, s2 = 66, s3 = 869, s4 = 1019, s5 = 869, s6 = 869

;; case steps-of-more-than-15-bits  rule: FOR-11, EXPR-3
; the word passes 65535; the element is always in the array
word w[300]
word i
byte n
long s
proc main()
    for i = 0 to 300
        w[i] = i
    end
    s = 0
    i = 7
    for n = 0 to 30
        s += w[i]
        i += 20000
        i -= 19990
        i += 45536
        i += 20000
    end
end
;; expect s = 4560, i = 307, n = 30

;; case summands-of-an-index  rule: ARR-7, EXPR-3
;; cycles 5000000
; the index variable once with +, with - and twice; beside it variables, products, -x, ~x and constants
byte b[2000]
const word rows[4] = {0, 480, 960, 1440}
word i, j, k
byte n, lo
long s1, s2, s3, s4, s5, s6, s7, s8, s9
byte ^q
proc main()
    for i = 0 to 2000
        b[i] = low(i * 5) + i / 100
    end
    j = 7
    k = 3
    n = 200
    lo = 100
    s1 = 0
    s2 = 0
    s3 = 0
    s4 = 0
    s5 = 0
    s6 = 0
    s7 = 0
    s8 = 0
    s9 = 0
    for i = 300 to 700
        s1 += b[i + j * 40]
        s2 += b[i - j]
        s3 += b[1000 - i]
        s4 += b[i + -j]
        s5 += b[i + ~j + 10]
        s6 += b[i - i + j]
        s7 += b[i + (n + lo)]
        s8 += b[i + j + k + 1]
    end
    q = @b
    for i = 0 to 400
        s9 += b[rows[k] + i]
        q^ = 1
    end
end
;; expect s1 = 51520, s2 = 50580, s3 = 50228, s4 = 50580, s5 = 50184, s6 = 14000, s7 = 50640, s8 = 50812, s9 = 52080

;; case long-counters-cut-to-16-bits  rule: FN-2, ARR-8, EXPR-3
; the argument of loww() is computed in 32 bits, also a part of it that does not change
byte b[1200]
word w1, w2, i
long l
byte n
long s1, s2, s3, l2
proc main()
    for i = 0 to 1200
        b[i] = low(i) ^ high(i)
    end
    w1 = 300
    w2 = 700
    s1 = 0
    for l = 0 to 200
        s1 += b[loww(l + (w1 * w2 >> 8))]       ; 210000 >> 8 = 820
    end
    s2 = 0
    l = $10003
    for n = 0 to 20
        s2 += b[loww(l)]
        l = loww(l) + 65590                     ; the high word is 1 again
    end
    l2 = l
    s3 = 0
    for l = 0 to 200
        s3 += b[loww(l) + w1 + w2]
    end
end
;; expect s1 = 30300, s2 = 2369, l2 = 66619, s3 = 21244

;; case peek-and-poke-with-the-counter-at-any-place-of-the-sum  rule: FN-9, FN-10
; the counter is a summand like the others: no loop computes the whole address in every pass
;; writes $A06B-$A195
word w1 = $A000, w2 = 100, w3 = 7, w4 = $A06B
byte k = 3, n = 4
word i
word s1 = 0, s2 = 0, s3 = 0, s4 = 0
proc main()
    for i = 0 to 299
        poke(w1 + w2 + w3 + i, low(i))
    end
    for i = 0 to 299
        s1 += peek(i + w4)
    end
    for i = 0 to 100
        s2 += peek(i + w4)
    end
    for i = 0 to 298
        s3 += peek(i + (w4 + (k & 1)))
    end
    for i = 100 to 399
        s4 += peek(i + k + n + w1)
    end
end
;; expect s1 = 33543, s2 = 4950, s3 = 33543, s4 = 33543
;; code main =0 __TMP0

;; case peek-and-poke-with-several-summands  rule: FN-9, FN-10
;; writes $A000-$A257
byte b[1500]
byte ^table[4]
byte ^p
word i, w1, w2
byte n, r[4]
long s1, s2, s3
proc main()
    p = @b
    w1 = 300
    w2 = 200
    for i = 0 to 1000
        poke(p + w1 + w2 + i, low(i + w1))
    end
    s1 = 0
    s2 = 0
    for i = 0 to 1000
        s1 += b[i + 500]
        s2 += peek(p + w1 + w2 + i) ^ peek(@b + i + 500) ^ 1
    end
    table[0] = $1234
    table[1] = $5678
    table[2] = $9ABC
    table[3] = $DEF0
    for i = 0 to 4
        r[i] = peek(table + i)      ; an element has 2 bytes (PTR-3)
    end
    s3 = 0
    p = @b + 500
    for n = 0 to 200
        s3 += peek(p + 4)
        p += 1
    end
    for i = 0 to 600
        poke($A000 + i, low(i * 3))
    end
    for i = 0 to 600
        s3 += peek($A000 + i)
    end
end
;; expect s1 = 129804, s2 = 1000, r = {52, 120, 188, 240}, s3 = 105752

;; case counter-that-stays-in-the-second-page  rule: ARR-7, PTR-7
; the high byte of the index is always 1: a pointer variable cannot be used with the low byte alone
byte b[600]
word w[600]
byte ^p
word i
long s1, s2, s3
proc main()
    p = @b
    for i = 0 to 600
        b[i] = low(i) + high(i) * 50
        w[i] = i
    end
    s1 = 0
    for i = 256 to 300
        s1 += p[i]
    end
    for i = 260 to 290
        p[i] = 1
    end
    s2 = 0
    for i = 0 to 600
        s2 += b[i]
    end
    s3 = 0
    for i = 128 to 256              ; 256 to 511 bytes behind the beginning
        s3 += w[i]
    end
    for i = 129 to 257              ; the last one is in the next page
        s3 += w[i]
    end
    for i = 255 to 127 step -1
        s3 += w[i]
    end
end
;; expect s1 = 3146, s2 = 75883, s3 = 73664

;; case bounds-and-steps-at-their-limits  rule: FOR-1, FOR-3, FOR-10, FOR-11
byte i, r[8], n, small[4] = {2, 0, 0, 0}
word w, x, y
struct Pair
    byte a
    byte b
end
Pair p = {1, 3}
volatile byte v = 5
byte arr[4]
word a0, start
proc main()
    n = 0
    for i = 5 to 5 step -1
        n += 1
    end
    r[0] = n + i
    for i = 5 to 6 step -1
        n += 1
    end
    r[1] = n + i
    for w = -5 to 10                ; starts with 65531
        n += 1
    end
    r[2] = n
    x = w
    n = 0
    for w = 0 to 70000
        if w == 6000
            break
        end
    end
    y = w
    n = 0
    for w = 1 to 100                ; the body moves the variable, too
        w = w + p.a + p.b
        n += 1
    end
    r[3] = n
    r[4] = w
    n = 0
    for w = 1 to 100
        w = w + p.b + 3
        n += 1
    end
    r[5] = n
    n = 0
    for w = 0 to 100
        w = w + small[0]
        w = w + v
        n += 1
    end
    r[6] = n
    r[7] = w
    a0 = 0
    for i = 0 to 3
        a0 = a0 + arr
    end
    start = @arr
    a0 -= start * 3
end
;; expect r = {5, 5, 0, 20, 101, 15, 13, 104}, x = 65531, y = 6000, a0 = 0

;; case elements-in-the-bounds-of-an-inner-loop  rule: FOR-6, ARR-7
word first[300], last[300], i, j
long n
byte b[700]
byte ^p
word k
long s
proc main()
    for i = 0 to 300
        first[i] = i % 5
        last[i] = i % 5 + i % 3
    end
    n = 0
    for i = 0 to 300
        for j = first[i] to last[i]
            n += 1
        end
    end
    p = @b
    k = 300
    for i = 0 to 600
        poke(p + i, low(i + k))     ; only the address is a pointer, not the value
    end
    s = 0
    for i = 0 to 600
        s += b[i]
    end
end
;; expect n = 300, s = 72980

;; case structs-of-small-arrays-copied-in-a-loop  rule: STRUCT-12, ARR-16
; 6 bytes are copied one by one, 7 bytes by a loop; and a loop that needs only the addresses of elements
struct Six
    word a
    word b
    word c
end
struct Seven
    word a
    word b
    word c
    byte d
end
Six s6[40], t6[40]
Seven s7[36], t7[36]
word small[100], sum
byte i, k
long s1, s2
proc add(word ^p)
    sum += p^
end
proc main()
    for i = 0 to 40
        s6[i] = {i, i * 2, i * 3}
    end
    for i = 0 to 36
        s7[i] = {i, i * 2, i * 3, i}
    end
    k = 39
    for i = 0 to 40
        t6[i] = s6[k]
        k -= 1
    end
    k = 35
    for i = 0 to 36
        t7[i] = s7[k]
        k -= 1
    end
    s1 = 0
    for i = 0 to 40
        s1 += t6[i].a
        s1 += t6[i].b * 2
        s1 += t6[i].c * 3
    end
    s2 = 0
    for i = 0 to 36
        s2 += t7[i].a
        s2 += t7[i].b * 2
        s2 += t7[i].c * 3
        s2 += t7[i].d
    end
    for i = 0 to 100
        small[i] = i
    end
    sum = 0
    for i = 0 to 100
        add(@small[i])
    end
end
;; expect s1 = 10920, s2 = 9450, sum = 4950

;; case elements-and-registers-in-short-loops  rule: ARR-7, FOR-1
; the offset of a small array in Y beside: an index in X, a product by a power of two, by another number and by a variable,
; a field, a constant index, an expression as an index, a call
struct Rec
    byte a
    byte b
end
word w[100], v[100], t
byte b[100], i, d, k
Rec r
long s[8]
func byte half(byte n)
    return n / 2
end
proc main()
    for k = 0 to 8
        s[k] = 0
    end
    d = 7
    r = {3, 4}
    for i = 0 to 60
        w[i] = i
        b[i] = i
    end
    for i = 0 to 60
        w[i] += i * 8
        b[i] = 1
    end
    for i = 0 to 60
        w[i] += i * 7
        b[i] += 1
    end
    for i = 0 to 60
        w[i] += d * i
    end
    for i = 0 to 60
        w[i] += 300 / d
    end
    for i = 0 to 60
        s[0] += w[i]
    end
    for i = 0 to 60
        w[i] = r.a
        t = r.b
    end
    for i = 0 to 60
        v[i] = w[3]
        w[i] = 5
    end
    for i = 0 to 60
        s[1] += v[i]
        s[2] += w[i]
    end
    for i = 0 to 30
        w[i] = i
        v[i ^ 1] = i
    end
    for i = 0 to 30
        s[3] += v[i] * 2
        s[3] += w[i]
    end
    for i = 0 to 60
        w[i] = half(i)
        s[4] += b[i]
    end
    for i = 0 to 60
        s[5] += w[i]
    end
    for i = 60 to 0 step -1
        s[6] += w[i - 1]
    end
    for i = 59 to d step -1
        s[7] += w[i - 1]
    end
end
;; expect s = {43230, 292, 300, 1305, 120, 870, 870, 832}, t = 4

;; case element-before-the-counter-in-loops-down  rule: FOR-3, ARR-7
; w[i - 1] with a known start, a known end and a step of -2
word w[128]
long l[60]
byte i, e
word s1, s2, s3
long s5
proc main()
    for i = 0 to 128
        w[i] = i * 9
    end
    for i = 0 to 60
        l[i] = i * 11
    end
    e = 3
    s1 = 0
    for i = 100 to e step -1
        s1 += w[i - 1]
    end
    s2 = 0
    for i = e to 0 step -1
        s2 += w[i - 1]
    end
    s3 = 0
    for i = 127 to e step -2
        s3 += w[i - 1]
    end
    s5 = 0
    for i = 59 to 0 step -1
        s5 += l[i]
        s5 -= l[i - 1]
    end
end
;; expect s1 = 44523, s2 = 27, s3 = 36270, s5 = 649

;; case volatile-data-in-loops-with-hidden-pointers  rule: VOL-1, VOL-4, PORT-9
; beside the hidden pointer of `big` volatile data keep their accesses; a port is read and written, never changed by INC
byte big[400]
volatile byte flags[300]
volatile byte ^vp
port word count @$0600
volatile word ticks
word i
long s1, s2, s3
byte n
proc main()
    for i = 0 to 400
        big[i] = low(i)
    end
    count = 0
    ticks = 0
    for i = 0 to 300
        flags[i] = big[i]
        count += 1
        ticks = ticks + 1
    end
    vp = @flags
    s1 = 0
    s2 = 0
    for i = 0 to 299
        s1 += vp[i]
        vp[i] = 1
        vp[i] = 2
        s2 += (@flags[i])^
    end
    s3 = 0
    n = 0
    for count = 0 to 300 step 3         ; a port as the variable of a loop
        s3 += count
        n += 1
    end
end
;; writes $0600-$0601
;; code MAIN =0 ^\s*(INC|DEC|ASL)\s+_COUNT
;; expect s1 = 33543, s2 = 598, s3 = 14850, n = 100, ticks = 300

;; case differences-as-indices  rule: ARR-8, EXPR-5
; Only a sum can follow the counter: something that is subtracted stays in the index, also the counter itself.
word big[400]
word i, k = 20, sum = 0, same = 0
proc main()
    for i = 0 to 400
        big[i] = i
    end
    for i = 100 to 110
        sum += big[i - k]
        same += big[i + k - i]
        same += big[i + 3 - i]
    end
end
;; expect sum = 845, same = 230

;; case 65535-as-minus-one  rule: ARR-8, EXPR-5
; An index and a WORD are computed in 16 bits: + $FFFF is - 1.
byte small[20]
word big[300]
byte b
word i, s1 = 0, s2 = 0
long l, s3 = 0
word w[128], s4 = 0
byte from = 126, limit = 129
proc main()
    for b = 0 to 20
        small[b] = b * 3
    end
    for b = 0 to 128
        w[b] = b
    end
    for b = from to limit               ; b * 2 = 256 does not fit into an index register
        s4 += w[b + $FFFF]
        s4 += w[b + ~0]
    end
    for i = 0 to 300
        big[i] = i
    end
    for b = 1 to 4
        s1 += small[b + $FFFF]
    end
    i = 299
    while i > 290
        s2 += big[i]
        i = i + $FFFF
    end
    l = 299
    while l > 290
        s3 += big[loww(l)]
        l = l + $FFFFFFFF
    end
end
;; expect s1 = 9, s2 = 2655, s3 = 2655, i = 290, l = 290, s4 = 756

;; case element-before-the-counter-with-unknown-limits  rule: FOR-2, FOR-11, ARR-7
; The step in a variable, or a counter that the body changes: nothing is known about the greatest value.
word w[10] = {1, 2, 4, 8, 16, 32, 64, 128, 256, 512}
byte i, s = 3
word a = 0, b = 0
proc main()
    for i = 1 to 10 step s
        a += w[i - 1]
    end
    for i = 1 to 10
        b += w[i - 1]
        i += 1
    end
end
;; expect a = 73, b = 341

;; case column-of-a-small-grid  rule: ARR-11
; A small grid has no hidden pointers: the sum of both indices is in the index register.
byte grid[10][8], two[12][2]
byte r, c, d = 1
word sum = 0
proc main()
    for r = 0 to 10
        for c = 0 to 8
            grid[r][c] = 1
        end
    end
    for r = 0 to 12
        two[r][0] = 2
        two[r][1] = 3
    end
    c = 3
    for r = 0 to 10
        grid[r][c] = grid[r][c] + r
    end
    for r = 0 to 12
        two[r][d] = two[r][d] + r
    end
    sum = grid[9][3] + grid[9][4] + two[11][1] + two[11][0]
end
;; expect sum = 27

;; case more-windows-than-pointers  rule: ARR-7
; Five places with more than 256 bytes between them need five pointers; the outer loop has only four of them.
word w[700]
byte i, k
word sum = 0
proc main()
    for i = 0 to 3
        w[i] = 1
        w[i + 150] = 10
        w[i + 300] = 100
        w[i + 450] = 1000
        w[i + 600] = i
        for k = 0 to 4
            w[i] += k
            w[i + 150] += k
            w[i + 300] += k
            w[i + 450] += k
            w[i + 600] += k
        end
    end
    sum = w[2] + w[152] + w[302] + w[452] + w[602] + w[600]
end
;; expect sum = 1149

;; case last-byte-that-a-pointer-reaches  rule: ARR-7, STRUCT-12
; (p),Y with Y = 255: one pointer for both elements.
struct five
    byte a
    word b
    word c
end
five f[60]
byte i
word sum = 0
proc main()
    for i = 0 to 9
        f[i].a = i
        f[i + 51].a = i + 10
    end
    for i = 0 to 9
        sum += f[i].a * 100 + f[i + 51].a
    end
end
;; expect sum = 3726

;; case address-beside-the-elements  rule: PTR-1, ARR-7
; The hidden pointer of big[i] has only the high byte of the index: it is not the address of the element.
byte big[600]
word pairs[20]
byte ^p
word ^q
word i
byte b
long sum = 0
word s2 = 0
proc main()
    i = 0
    while i < 600
        big[i] = low(i)
        p = @big[i]
        sum += p^
        i += 1
    end
    for b = 0 to 20
        pairs[b] = b
    end
    for b = 0 to 20                 ; only addresses: nothing to be saved by an offset
        q = @pairs[b]
        s2 += q^
        q = @pairs[b]
        s2 += q^
        q = @pairs[b]
        s2 += q^
    end
end
;; expect sum = 69108, s2 = 570

;; case peek-of-a-sum-in-a-loop  rule: FN-7, FN-9, EXPR-5
; No summand of the address is taken for an index that is none: the name of an array, a WORD, a constant pointer, a pointer at a fixed place.
byte arr[16] = {7, 1, 2, 3, 4, 5, 6, 0, 8, 9, 10, 11, 12, 13, 14, 15}
word warr[8] = {$0301, $0402, 0, $0104, 0, 0, 0, 0}
word base, w
const byte ^FIXED = $9000
byte ^moved @$9100
byte n
word s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, s6 = 0
proc main()
    w = 3
    for n = 0 to 5
        s1 += peek(arr + w)
        s2 += peek(warr + w)
    end
    base = arr
    for n = 0 to 5
        s3 += peek(base + n)
        poke($9000 + n, n + 1)
        poke($9200 + n, n + 2)
    end
    moved = $9200
    for n = 0 to 5
        s4 += FIXED[n]
        s5 += moved[n]
        s6 += peek(arr + n)
    end
end
;; writes $9000-$9004, $9100-$9101, $9200-$9204
;; expect s1 = 15, s2 = 20, s3 = 17, s4 = 15, s5 = 20, s6 = 17

;; case peek-with-a-word-counter  rule: FN-7, FN-9, EXPR-5
; The high byte of the address moves with that of the counter: base in an array, a WORD, a BYTE, a constant pointer, a number.
byte arr[700]
word w, wbase
byte bbase = 9
word s1 = 0, s2 = 0, s3 = 0
proc main()
    for w = 0 to 700
        poke(arr + w, low(w) + high(w))
    end
    wbase = arr
    w = 0
    while w < 700
        s1 += peek(arr + w)
        s2 += peek(wbase + w)
        w = w + 300
    end
    w = $9000
    while w < $9400
        poke(w + bbase, high(w))
        poke(w + bbase, peek(w + bbase) + 1)
        s3 += peek(w + bbase)
        w = w + 256
    end
end
;; writes $9009, $9109, $9209, $9309
;; expect s1 = 135, s2 = 135, s3 = 586

;; case peek-at-the-end-of-the-reach-of-a-pointer  rule: FN-10, FOR-1
; One pointer is enough for the elements i and i + 51 of 5 bytes: the byte at the distance 255 has no second one behind it.
;; writes $0600-$0709
struct Five
    byte a
    long l
end
Five many[59]
word w = $0600
word s, t, u, v
proc main()
    word i
    for i = 0 to 266
        poke($0600 + i, low(i))
    end
    s = 0
    for i = 0 to 10
        s += peek(w + i) + peek(w + i + 255)
    end
    u = 0
    for i = 0 to 5
        u += peek(w + i * 2) + peek(w + i * 2 + 255)
    end
    for i = 0 to 59
        many[i].a = low(i)
    end
    v = 0
    for i = 0 to 8
        v += peek(@many[i].a) + peek(@many[i + 51].a)
    end
    t = 0
    for i = $0500 to $0508
        t += peek(256 + i)
    end
end
;; expect s = 336, t = 28, u = 291, v = 464

;; case pointer-outside-of-the-zero-page-in-a-loop  rule: ARR-7, PTR-14
; (p),Y needs the zero page: a pointer elsewhere is copied.
;; flags -ZPSTART 240
byte fill[14] #ZP
byte arr[8] = {1, 2, 3, 4, 5, 6, 7, 8}
byte ^p
byte i, sum = 0
word k = 2
proc main()
    fill[0] = 1
    p = arr
    sum = p[k]                          ; (a temporary for the address)
    for i = 0 to 8
        sum += p[i]
        p[i] = 0
        sum += p[i]
    end
end
;; expect sum = 39

;; case long-counter-shortened-by-loww  rule: ARR-9, FN-4
; loww(l) + 1 is no step of l: the high word gets lost.
byte arr[600]
word i
long l
word sum = 0, passes = 0
proc main()
    for i = 0 to 600
        arr[i] = low(i)
    end
    l = $10002
    while passes < 3
        sum += arr[loww(l)]
        l = loww(l) + 1
        passes += 1
    end
end
;; expect sum = 9, l = 5

;; case loww-of-a-sum-with-a-long  rule: ARR-9, FN-4
; The part of the index that stays the same is computed in 32 bits.
byte arr[600]
word i
long l = $8000A
word sum = 0
proc main()
    for i = 0 to 600
        arr[i] = low(i)
    end
    for i = 0 to 40
        sum += arr[loww(l * 2 + i)]
    end
end
;; expect sum = 1580

;; case elements-of-arrays-in-zero-page  rule: ARR-7, DECL-17
; label - distance would be an address below 0.
byte b1 = 1, b2 = 2, b3 = 3, b4 = 4
byte ^pa[4]
word zw[10] #ZP
byte i
word sum = 0, s2 = 0
proc main()
    pa[0] = @b1
    pa[1] = @b2
    pa[2] = @b3
    pa[3] = @b4
    for i = 101 to 105
        sum += (pa[i - 101])^ * i
    end
    for i = 1 to 11
        zw[i - 1] = i
    end
    for i = 1 to 11
        s2 += zw[i - 1]
        s2 += zw[i - 1] * 2
    end
end
;; expect sum = 1030, s2 = 165

;; case steps-of-several-summands  rule: ARR-7, WHILE-1
; A pointer follows i = i + constant and i = i + BYTE variable; for every other sum it is computed again.
word w[400]
word i, a = 0, b = 0, c = 0, d = 0
byte s = 3, t = 4
volatile byte v = 5
byte one[4] = {1, 1, 1, 1}
word n, e = 0
proc main()
    for i = 0 to 400
        w[i] = 1
    end
    i = 0
    while i < 390
        a += w[i]
        w[i] = w[i] + 1
        w[i] = w[i] * 2
        i = i + s + t
    end
    i = 0
    while i < 390
        b += w[i]
        w[i] = w[i] + 1
        w[i] = w[i] * 2
        i = i + s + 1
    end
    i = 0
    while i < 390
        c += w[i]
        w[i] = w[i] + 1
        w[i] = w[i] * 2
        i = i + s * 2
    end
    i = 0
    while i < 390
        d += w[i]
        w[i] = w[i] + 1
        w[i] = w[i] * 2
        i = i + v
    end
    n = i
    i = 0
    while i < 390                       ; the address of an array is no BYTE: one pass
        e += w[i]
        w[i] = w[i] + 1
        w[i] = w[i] * 2
        i = i + one
    end
end
;; expect a = 56, b = 140, c = 209, d = 252, n = 390, e = 46

;; case steps-that-cancel-out  rule: ARR-7, WHILE-1
; i = i + 1 - 1 moves nothing; the volatile variable of a loop is written in every pass.
word w[8] = {1, 2, 3, 4, 5, 6, 7, 8}
word x[8] = {0, 0, 0, 0, 0, 0, 0, 0}
byte i, k = 1, n = 0
word sum = 0
volatile byte v
proc main()
    i = 2
    while n < 4
        sum += w[i]
        x[n] = 1
        w[i] = w[i] + 1
        x[k] = 2
        sum += w[i]
        x[n] = 3
        w[i] = w[i] + 1
        x[k] = 4
        i = i + 1 - 1
        n += 1
    end
    for v = 0 to 3
        sum += 100
    end
    for v = 5 to 2 step -1
        sum += 100
    end
end
;; expect sum = 652, v = 2, i = 2, x = {3, 4, 3, 3, 0, 0, 0, 0}

;; case pointer-with-constant-bounds  rule: FOR-8
; The variable moves by elements: 8 passes, not 16.
word ^p
byte ^b
byte passes = 0, bytes = 0
proc main()
    for p = $9000 to $9010
        passes += 1
    end
    for b = $9010 to $9000 step -4
        bytes += 1
    end
end
;; expect passes = 8, bytes = 4, p = $9010, b = $9000

;; case element-before-a-counter-with-one-known-limit  rule: FOR-1, FOR-3, FOR-9, ARR-7
; w[i - 1] can use i * 2 as the index register only when the greatest i * 2 stays below 256.
word w[128]
byte i, s, e
word k
word a = 0, b = 0, c = 0, d = 0, f = 0, g = 0, h = 0
byte small[256]
proc main()
    for i = 0 to 128
        w[i] = i
    end
    for k = 0 to 256
        small[k] = low(k)
    end
    s = 97
    for i = s to 100
        a += w[i - 1]
    end
    e = 97
    for i = 100 to e step -1
        b += w[i - 1]
    end
    s = 126
    e = 129
    for i = s to e
        c += w[i - 1]
    end
    s = 126
    for i = s to 128                    ; 127 * 2 fits …
        g += w[i - 1]
    end
    for i = s to 129                    ; … 128 * 2 does not
        g += w[i - 1]
    end
    for i = s to 200
        g += w[i - 1]
        if i == 128
            break
        end
    end
    e = 0
    for i = 100 to e step -3            ; 100, 97 … 1 and 254, 251 … 101: the greatest i is not 100
        if i == 101
            break
        end
        h += small[i - 1]
        small[i - 1] = 1
    end
    e = 125
    for i = 127 to e step -1
        g += w[i - 1]
    end
    for i = 128 to e step -1
        g += w[i - 1]
    end
    s = 128
    for i = s to 125 step -1
        g += w[i - 1]
    end
    e = 129
    for i = 126 to -1                   ; every i is below 65535 …
        d += w[i - 1]
        if i == 128
            break
        end
    end
    e = 0
    for i = 1 to e step -3              ; 1, 254, 251, … 128
        if i <= 128
            f += w[i - 1]
        end
        if i == 128
            break
        end
    end
    for k = 126 to e + 129
        f += w[k - 1]
    end
end
;; expect a = 291, b = 294, c = 378, d = 378, f = 505, g = 2014, h = 10761

;; case byte-counter-that-starts-again-at-0  rule: FOR-1, ARR-7
; The bound is a WORD: behind 255 comes 0, and a hidden pointer would go on behind the array.
word w[300]
word i, n = 300, passes = 0
byte b, s = 250
long sum = 0
proc main()
    for i = 0 to 300
        w[i] = i
    end
    for b = s to n
        sum += w[b]
        passes += 1
        if passes == 10
            break
        end
    end
end
;; expect sum = 1521, passes = 10, b = 3

;; case byte-counter-with-a-computed-bound  rule: FOR-1, FOR-9, ARR-7
; BYTE - 1 can only be a BYTE: a hidden pointer moves with the counter.
word w[200]
byte b, s = 1, n = 200
word sum = 0
proc main()
    for b = 0 to 200
        w[b] = b
    end
    for b = s to n - 1
        sum += w[b]
        w[b] = 0
    end
    for b = s to ~200                   ; 55
        w[b] = 1
        sum += w[b]
    end
end
;; expect sum = 19755

;; case countdown-that-the-body-changes  rule: FOR-3, FOR-11
; 10 is above 0: no test in front of the loop.
byte i, passes = 0
word sum = 0
proc main()
    for i = 10 to 0 step -1
        sum += i
        passes += 1
        if i == 5
            i = 3
        end
    end
end
;; expect passes = 8, sum = 48, i = 0

;; case bounds-with-a-complement  rule: CONST-12, FOR-1, FOR-3, FOR-7
; ~200 is 55 beside a BYTE and ~$FFF0 is 15 beside a WORD: no loop runs for ever.
byte b, s = 1, c = 0
word w, n1 = 0, n2 = 0, n3 = 0, n4 = 0
proc main()
    for b = s to ~200
        n1 += 1
    end
    for b = 0 to ~200
        n2 += 1
    end
    for w = s to ~$FFF0
        n3 += 1
    end
    for b = 200 to ~240 step -1
        n4 += 1
    end
    b = 50
    if b < ~200
        c = 1
    end
end
;; expect n1 = 54, n2 = 55, n3 = 14, n4 = 185, c = 1

;; case bound-and-step-that-are-a-variable-with-a-neutral-operand  rule: FOR-1, FOR-6
; `n + 0`, `n * ONE` and `s | NONE` are the variable itself: it is read in every pass and gets no hidden copy.
const byte NONE = 0
const byte ONE = 1
word n = 508
byte m = 3
byte s = 2
word w
long l
byte b, down = 0, up = 0, bytes = 0, steps = 0, longs = 0
proc main()
    for w = 511 to n + 0 step -1
        down += 1
    end
    for w = 505 to n * ONE
        up += 1
    end
    for b = 0 to m - NONE
        bytes += 1
    end
    for b = 0 to 10 step s | NONE
        steps += 1
    end
    for l = 0 to n + NONE
        if l > 500
            longs += 1
        end
    end
end
;; expect down = 3, up = 3, bytes = 3, steps = 5, longs = 7

;; case long-distance-with-a-large-step  rule: PTR-15, WHILE-1
; 20000 * 3 bytes: more than half of the memory, the address begins again at 0.
struct three
    word w
    byte b
end
three ^p
word i, a = 0
proc main()
    p = $7000
    p^.w = 111
    (p + 20000)^.w = 222
    i = 0
    while i < 20001
        a += p[i].w
        p[i].w = p[i].w + 1
        i = i + 20000
    end
    a = a + p^.w + (p + 20000)^.w
end
;; writes $7000-$7001, $5A60-$5A61
;; expect a = 668, i = 40000

;; case register-for-the-offset-of-a-small-array  rule: ARR-7
; With -O1 i * 2 stays in Y as long as nothing else needs the register: an element at a constant place does not.
byte big[300]
word w[10]
byte i, k = 2, m = 1, few[6] = {1, 2, 3, 4, 5, 6}, more[6] = {6, 5, 4, 3, 2, 1}
word sum = 0
proc main()
    big[4] = 0
    big[299] = 0
    for i = 0 to 10
        w[i] = 5
        big[4] += 1
        big[299] += 3
    end
    for i = 0 to 10
        w[i] = few[k + m] + more[k - m]
    end
    for i = 0 to 10
        sum += w[i]
    end
    sum = sum * 100 + big[4] + big[299]
end
;; expect sum = 9040

;; case value-of-a-poke-is-no-address  rule: FN-7
byte n, k = 100
word sum = 0, w
proc main()
    for w = $9000 to $9400
        poke(w, 1)
    end
    for n = 0 to 20
        poke($9000 + n, n + k)
    end
    for n = 0 to 20
        sum += peek($9000 + n)
    end
end
;; writes $9000-$93FF
;; expect sum = 2190

;; case volatile-elements-in-a-loop  rule: VOL-7, PTR-1
; The address of a volatile element can come from a hidden pointer, the element behind a volatile pointer cannot.
struct chip
    word count
    port word hw
end
chip hws[5]
chip ^hp
byte b
volatile word vw[300]
word ^q
volatile word ^vp
word i, sum = 0
proc main()
    for i = 0 to 300
        q = @vw[i]
        q^ = 2
    end
    vp = @vw
    for i = 0 to 300
        sum += vp[i]
    end
    hp = hws
    for b = 0 to 5
        hp[b].hw = b
        hp[b].count = 10
        sum += hp[b].hw
    end
end
;; expect sum = 610

;; case pointers-in-a-large-array  rule: PTR-12, ARR-7
; The hidden pointer follows the array of pointers, not the data behind them.
byte data[200]
byte ^ptrs[200]
word i, sum = 0
proc main()
    for i = 0 to 200
        data[i] = low(i)
        ptrs[i] = @data[199 - i]
    end
    for i = 0 to 100
        sum += ptrs[i]^
    end
end
;; expect sum = 14950

;; case elements-before-the-counter-in-zero-page  rule: ARR-7, DECL-17
; label - distance has to stay in the zero page only when the array is there: 16 bytes are possible, 17 are not.
word far[100]
byte tail[120]
word near[4] #ZP
byte bytes[4] #ZP
byte i
word sum = 0
proc main()
    for i = 0 to 100
        far[i] = i
    end
    for i = 0 to 120
        tail[i] = i
    end
    for i = 8 to 12                     ; 16
        near[i - 8] = i
    end
    for i = 9 to 13                     ; 18
        sum += near[i - 9]
        sum += near[i - 9]
    end
    for i = 16 to 20
        bytes[i - 16] = i
    end
    for i = 17 to 21
        sum += bytes[i - 17]
        bytes[i - 17] = 0
    end
    for i = 101 to 111                  ; the others: any distance
        sum += far[i - 101] * 2
        sum += tail[i - 101]
    end
end
;; expect sum = 281

;; case elements-before-the-counter-at-the-begin-of-the-memory  rule: ARR-7, DECL-17
; Nothing can be 6 bytes in front of a label at the address 4.
;; flags -ZPSTART 4
word near[4] #ZP
byte i
word sum = 0
proc main()
    for i = 2 to 6
        near[i - 2] = i
    end
    for i = 3 to 7
        sum += near[i - 3]
        sum += near[i - 3]
    end
end
;; expect sum = 28

;; case constants-in-an-index-of-a-loop  rule: ARR-7, PTR-15
; i + 1 needs no computation in the index register, i + 2 - 2 is i.
word w[12] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12}
byte arr[12] = {10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120}
byte ^p
byte i = 0
word a = 0, b = 0, c = 0
proc main()
    p = arr
    while i < 10
        a += w[i + 1]
        b += w[i + 2 - 2]
        c += p[i + 1]
        i += 1
    end
end
;; expect a = 65, b = 55, c = 650

;; case index-of-a-loop-minus-more-than-the-address-of-the-array  rule: ARR-8, EXPR-5
; The first two arrays are in zero page, label - 240 is no address there; the others are never there.
word inside[8] = {1, 2, 3, 4, 5, 6, 7, 8} #ZP
word ^ pointers[8]
word outside[8] = {1, 2, 3, 4, 5, 6, 7, 8} #BSS
word plain[8] = {1, 2, 3, 4, 5, 6, 7, 8}
word w
word s1 = 0, s2 = 0, s3 = 0, s4 = 0
word window[8] @ $0600
const word ^ BEHIND = $0768
proc main()
    for w = 120 to 128
        s1 += inside[w - 120]
        inside[w - 120] = w
    end
    for w = 120 to 128
        pointers[w - 120] = @plain[w - 120]
        s2 += pointers[w - 120]^
    end
    for w = 120 to 128
        s3 += outside[w - 120]
        outside[w - 120] = w
    end
    for w = 120 to 128
        s4 += plain[w - 120]
        plain[w - 120] = w
    end
    for w = 120 to 128
        BEHIND[w - 300] = w
    end
end
;; expect s1 = 36, s2 = 36, s3 = 36, s4 = 36, inside = {120, 121, 122, 123, 124, 125, 126, 127}
;; expect outside = {120, 121, 122, 123, 124, 125, 126, 127}, plain = {120, 121, 122, 123, 124, 125, 126, 127}
;; expect window = {word 120, word 121, word 122, word 123, word 124, word 125, word 126, word 127}
;; writes $0600-$060F

;; case large-index-of-a-loop-for-an-array-at-the-begin-of-the-zero-page  rule: ARR-8, EXPR-5
; $7F00 is the same in all passes: array + $7F00 - 32654 is 142 bytes in front of the array.
word a[8] #ZP
word w #BSS
proc main()
    for w = 16327 to 16335
        a[w - 16327] = w
    end
end
;; expect a = {16327, 16328, 16329, 16330, 16331, 16332, 16333, 16334}

;; case constants-and-variables-beside-the-counter-in-an-index  rule: FOR-1, ARR-8, EXPR-5
; i + 250 goes over the end of a page; i - k and i - 5 begin at the first element.
byte big[600], r[6]
word wa[40], x[3]
byte k = 3, m = 250
proc main()
    byte i
    word j
    for j = 0 to 600
        big[j] = low(j) ^ high(j)
    end
    for i = 3 to 20
        big[i + m] = big[i - k] + 1
    end
    r[0] = big[253]
    r[1] = big[255]
    r[2] = big[256]
    r[3] = big[269]
    r[4] = big[270]
    for i = 5 to 40
        wa[i] = i * 100
        wa[i - 5] = wa[i] + 1
    end
    x[0] = wa[0]
    x[1] = wa[34]
    x[2] = wa[39]
    for i = 19 to 9 step -1
        big[i * 2 + 400 - k] = i
    end
    r[5] = big[417]
end
;; expect r = {1, 3, 4, 17, 15, 10}
;; expect x = {501, 3901, 3900}

;; case one-offset-for-a-hidden-pointer-and-for-elements  rule: FOR-1, ARR-8
; The elements of ta and la have 4 bytes: i * 4 is in Y for both, i * 2 in X, and the difference is computed byte after byte.
struct T
    byte x
    word y
    byte z
end
T ta[100]
long la[90]
word ws[20], x[3]
byte d = 9
proc sums()
    word i
    for i = 3 to 14
        ta[i + d].y = la[i + 60] - ws[i]
    end
end
proc main()
    word i
    for i = 0 to 90
        la[i] = i * 1000
    end
    for i = 0 to 20
        ws[i] = i * 7
    end
    sums()
    x[0] = ta[12].y
    x[1] = ta[13].y
    x[2] = ta[22].y
end
;; expect x = {62979, 63972, 7373}
;; code sums =0 __TMP1

;; case sieve-of-eratosthenes  rule: FOR-1, WHILE-1, ARR-7
; Test E of benchmarks.zap, shorter.  Its speed is the point (tests/metrics.lst): in the inner loop the high byte of k waits in X for the next pass.
; There are 171 odd primes up to 1025.
word count = 0
proc main()
    const word max = 512
    byte flags[max]
    word i, prime, k = 0        ; (its hidden pointer is set in front of the outer loop)
    for i = 0 to max - 1
        flags[i] = 1
    end
    for i = 0 to max - 1
        if flags[i]
            prime = i * 2 + 3
            k = i + prime
            while k <= max - 1
                flags[k] = 0
                k += prime
            end
            count += 1
        end
    end
end
;; expect count = 171

;; case values-of-the-variable-of-a-loop-as-an-index-behind-a-pointer  rule: FOR-1, FOR-3, PTR-5, EXPR-5
; An element of big is the sum of the bytes of its index, p points to 300 (45).  The bounds say whether i - 5 can be below 0.
byte big[600], i, k, n, c = 2
word s[10] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0}, j
byte ^p = @big[300]
proc main()
    for j = 0 to 600
        big[j] = low(j) + high(j)
    end
    k = 1
    for i = 10 to k step -1
        s[0] += p[i - 5]                ; 305 to 297
    end
    k = 7
    for i = k to 4 step -1
        s[1] += p[i - 5]                ; 302, 301, 300
    end
    for i = k to 4 step -1
        s[2] += p[i - 6]                ; 301, 300, 299
    end
    k = 5
    for i = 3 to k
        s[3] += p[i - 3]                ; 300, 301
    end
    k = 3
    for i = k to 6
        s[4] += p[i - 5]                ; 298, 299, 300
    end
    for i = 253 to 255
        s[5] += p[i + 2]                ; 555, 556
    end
    for i = 3 to 5
        s[6] += p[(c & 15) + i]         ; 305, 306
    end
    for i = 3 to 5
        s[7] += p[i + 4]                ; 307, 308
        s[8] += p[i + 3]                ; 306, 307
    end
    for i = 254 to 255
        s[9] = p[i * 2 - 254]           ; 554
    end
end
;; expect s = {414, 138, 135, 91, 132, 91, 101, 105, 103, 44}

;; case addresses-of-elements-as-arguments-in-loops  rule: FOR-1, ARR-8
struct wide
  word a
  word b
end
struct odd
  word a
  byte n
end
wide pw[4] = {{0, 0}, {0, 0}, {0, 0}, {0, 0}}
odd po[4] = {{0, 0}, {0, 0}, {0, 0}, {0, 0}}
byte g[2][3] = {{0, 0, 0}, {0, 0, 0}}, i, j
word gw[2][3] = {{0, 0, 0}, {0, 0, 0}}
proc addw(word ^p)
    p^ += 1
end
proc addb(byte ^p)
    p^ += 1
end
proc main()
    for i = 0 to 4
        addw(@pw[i].b)
        addb(@po[i].n)
    end
    for i = 0 to 2
        for j = 0 to 3
            addb(@g[i][j])
            addw(@gw[i][j])
        end
    end
end
;; expect pw = {word 0, 1, 0, 1, 0, 1, 0, 1}, po = {word 0, byte 1, word 0, byte 1, word 0, byte 1, word 0, byte 1}
;; expect g = {1, 1, 1, 1, 1, 1}, gw = {1, 1, 1, 1, 1, 1}

;; case two-bytes-255-apart-behind-a-computed-address  rule: FN-10, FOR-1
byte m[300], i
word base, w, s = 0
proc main()
    base = @m
    for w = 0 to 300
        m[w] = w + 1
    end
    for i = 0 to 4
        s += peek(base + i * 5) + peek(base + i * 5 + 255)
    end
end
; 1 + 6 + 11 + 16 and 0 + 5 + 10 + 15: every sum is below 256.
;; expect s = 64

;; case last-elements-behind-1024-words  rule: FOR-1, ARR-8
word w, a[1028], r[3]
proc main()
    a[1023] = 5
    for w = 1024 to 1028
        a[w] = w
    end
    r[0] = a[1023]
    r[1] = a[1024]
    r[2] = a[1027]
end
;; expect w = 1028, r = {5, 1024, 1027}

;; case pointer-set-in-the-loop-and-an-index-beside-it  rule: FOR-1, PTR-15
; The indices begin at -1, at 1 and at 1 (3 - 2) and end below or above 0.
byte a[10] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10}, r[3] = {0, 0, 0}, i, c = 0, d = 3
byte ^p #zp
proc main()
    for i = c to 3
        p = @a[5]
        r[0] = r[0] * 2 + p[i - 1]
    end
    for i = 0 to 3
        p = @a[5]
        r[1] = r[1] * 2 + p[i + 1]
    end
    for i = d to 0 step -1
        p = @a[5]
        r[2] = r[2] * 2 + p[i - 2]
    end
end
;; expect r = {39, 53, 45}

;; case two-other-indices-beside-the-loop-variable  rule: FOR-1, ARR-8
word wb[5] = {0, 1, 2, 3, 4}, s = 0
byte ba[5] = {0, 1, 2, 3, 4}, bb[9] = {0, 1, 2, 3, 4, 5, 6, 7, 8}, i, j = 1, k = 1
proc main()
    for i = 0 to 4
        s += ba[j & 3] + bb[k & 7] + wb[i]
    end
end
;; expect s = 14

;; case index-minus-a-difference-or-a-complement  rule: FOR-1, EXPR-7, EXPR-15
; i - (5 - 3) from 0 to 37; ~5 is -6, i + 6 from 6 to 45.
word a[100], t = 0, u = 0, j = 5, c = 3, w
byte i
proc main()
    for w = 0 to 100
        a[w] = w
    end
    for i = 2 to 40
        t += a[i - (j - c)]
    end
    for i = 0 to 40
        u += a[i - ~j]
    end
end
;; expect t = 703, u = 1020

;; case five-structs-300-bytes-apart-in-two-loops  rule: FOR-1, STRUCT-12
struct odd
  word a
  byte n
end
odd q[710]
word t = 0, w
byte j
proc main()
    for w = 0 to 710
        q[w].n = low(w)
    end
    for w = 100 to 103
        for j = 0 to 9
            t += q[w].n + q[w + 100].n
            t += q[w + 200].n + q[w + 300].n
            t += q[w + 600].n
        end
    end
end
;; expect t = 18387

;; case loop-to-the-complement-of-a-number  rule: FOR-1, EXPR-7
; ~56 is 199 for a byte: the variable cannot pass 255.
word a[201], t = 0
byte i, c = 0
proc main()
    for i = c to ~56
        a[i] = i
    end
    a[199] = 0
    for i = c to ~56
        t += a[i]
        a[i] = t
        a[i + 1] += 1
    end
end
; 0 + 1 + ... + 198, and 198 times 1
;; expect i = 199, t = 19899

;; case peek-and-poke-beside-elements-in-a-loop  rule: FN-7, FN-10, FOR-1
; A constant address needs no index register, the one in a pointer does (6502).
byte ba[10] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}, at[2], i
word wb[40], wc[40], s = 0
byte ^p #zp
proc main()
    for i = 0 to 40
        wc[i] = i
    end
    for i = 0 to 40
        wb[i] = s
        poke($0600, i)
        poke($0601, i + 1)
    end
    for i = 0 to 40
        wb[i] = s
        poke($0600, i)
        s += wc[i]
    end
    p = @ba[5]
    for i = 0 to 40
        wb[i] = s
        s += peek(p)
        wc[i] = s
    end
    for i = 0 to 4
        poke(p, i)
        wb[i] = s
        s += peek(p)
        wc[i] = s
        poke(p, i)
        wc[i] += s
    end
    at[0] = peek($0600)
    at[1] = peek($0601)
end
; 780 = 0 + ... + 39, 980 = 780 + 40 * 5, 986 = 980 + 0 + 1 + 2 + 3
;; expect s = 986, at = {39, 40}, i = 4
;; writes $0600-$0601

;; case structs-240-bytes-behind-each-other-in-a-loop  rule: FOR-1, STRUCT-14
; 12 * 20 bytes: the last bytes of the second struct are more than 255 bytes behind the first one.
struct big
  word a[10]
end
big pa[24], sa[8], sb
byte i, j
word r[4]
proc main()
    for i = 0 to 24
        for j = 0 to 10
            pa[i].a[j] = i * 10 + j
        end
    end
    for i = 0 to 8
        sa[i] = pa[i]
    end
    for i = 0 to 12
        pa[i] = pa[i + 12]
    end
    for i = 0 to 10
        pa[i] = pa[i + 13]
        pa[i + 1] = pa[i + 14]
    end
    for i = 0 to 7
        sa[i] = sa[i + 1]
        sb = sa[i]
        sa[i + 1] = sb
    end
    r[0] = pa[0].a[9]
    r[1] = pa[10].a[0]
    r[2] = sa[7].a[3]
    r[3] = pa[11].a[9]
end
;; expect r = {139, 230, 73, 239}

;; case loops-while-the-high-byte-is-0  rule: EXPR-11
; Below 256 means that the high byte is 0: no comparison with 1.
word w = 250
byte n = 0
proc below()
    while w < 256
        w += 1
        n += 1
    end
end
proc above()
    while w >= 256
        w -= 1
        n += 10
    end
end
proc main()
    below()
    above()
end
;; expect w = 255, n = 16
;; code * =0 CPX

;; case data-behind-a-pointer-beside-an-element-in-a-loop  rule: PTR-2, PTR-15, FOR-1
; Only a byte directly behind the pointer needs no index register, on the 65C02.
byte ba[8] = {1, 2, 3, 4, 5, 6, 7, 8}, i, j = 2
word wa[40], s = 0
byte ^p = @ba #zp
word ^q = @ba #zp
proc main()
    for i = 0 to 40
        s += p^
        wa[i] = s
    end
    for i = 0 to 40
        s += q^
        wa[i] = s
    end
    for i = 0 to 40
        s += p[3]
        wa[i] = s
        s += p[4]
    end
    for i = 0 to 40
        s += p[j]
        wa[i] = s
    end
end
; 40 * (1 + $0201 + 4 + 5 + 3)
;; expect s = 21040, i = 40

;; case static-initial-value-in-a-routine-called-in-a-loop  rule: STATIC-2, WHILE-1
; next() changes i, but only at the start of the program, not in every call of count(): a hidden pointer follows table[i]
;; expect sum = 60, i = 4, count.calls = 5
;; code main =0 \(__TMP
;; code main >=1 _FOR_PTR
word i = 0, sum = 0
word table[300]

func word next()
    i += 1
    return i
end

proc count()
    static word calls = next()
    calls += 1
    sum += calls
end

proc main()
    word k
    for k = 0 to 299
        table[k] = k + 10
    end
    i = 0
    while i < 4
        sum += table[i]
        count()
        i += 1
    end
end

;; case global-counter-that-a-called-routine-reads  rule: FOR-10
; add() needs the number of the pass in i, so the loop cannot count down
;; expect sum = 17, i = 8
byte i, sum = 1
proc add()
    sum += i
end
proc main()
    for i = 0 to 7 step 2
        add()
        sum += 1
    end
end

;; case bound-changed-by-a-routine-below-the-one-with-assembler  rule: FOR-6, BLOCK-7
; work() has no asm block, but call_vec() that it calls reaches setn() through its address: the bound n is read once
;; expect last_i = 5, n = 2
byte n = 5
word vec
byte last_i
proc setn()
    n = 2
end
proc call_vec()
    asm
        jsr disp
        jmp done
disp:   lda _VEC+1
        pha
        lda _VEC
        pha
        rts
done:
    end
end
proc work()
    call_vec()
end
proc main()
    byte i
    vec = @setn - 1
    for i = 0 to n
        work()
    end
    last_i = i
end
