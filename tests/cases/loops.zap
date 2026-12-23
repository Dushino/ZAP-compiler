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

;; case string-as-the-bound-of-a-byte  rule: FOR-9, PTR-10
byte i
proc main()
    for i = 0 to "x"
    end
end
;; error 3:18: Invalid pointer comparison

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
