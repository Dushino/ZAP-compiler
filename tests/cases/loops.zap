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
