; An index is BYTE or WORD.  A WORD index counts with all 16 bits, also for a small array; a LONG value
; needs LOWW().  The value of a constant decides, not the type it was declared with.
struct S
    byte x
    word y
end
struct H_T
    byte ^p
end
const long FIVE = 5
const long TWO = 2
enum Color
    RED
    GREEN
    BLUE
end
byte small[10]
word ws[10]
S rs[10]
byte grid[4][5]
byte big[600]
word r[30] @$9C40
H_T h
byte ^pb
byte ^pa[3]
word adr
byte b
word w
long l

func long same(long x)
    return x
end

proc main()
    for w = 0 to 600
        big[w] = w * 3 + 1
    end
    for b = 0 to 10
        small[b] = b + 100
        ws[b] = 1000 + b
        rs[b].y = 2000 + b
    end
    grid[2][3] = 23
    pb = @big
    h.p = @big
    pa[1] = @big
    ; constants declared as LONG
    r[0] = small[FIVE]
    r[1] = ws[FIVE + 1]
    r[2] = grid[TWO][FIVE - TWO]
    r[3] = small[70000 / 10000]
    r[4] = small[Color.BLUE]
    w = 1
    r[5] = small[w + FIVE]
    r[6] = pb[w + FIVE]
    ; LONG values
    l = $70002
    r[7] = small[loww(l)]
    r[8] = ws[loww(l + 1)]
    r[9] = rs[loww(l)].y
    r[10] = grid[loww(l)][loww(l) + 1]
    r[11] = pb[loww(l)]
    r[12] = h.p[loww(l)]
    r[13] = pa[loww(l - 1)][loww(l)]
    r[14] = small[loww(same(l))]
    r[15] = small[low(l)]
    r[16] = small[l == $70002]
    ; the distance of two pointers is a WORD
    r[17] = small[@big[9] - pb]
    ; a WORD index of a small array reaches memory behind it, LOW() gives an 8-bit offset
    adr = @small
    w = 258
    poke(adr + 258, 77)
    r[18] = small[w]
    r[19] = small[low(w)]
    small[w] = 78
    r[20] = peek(adr + 258)
    r[21] = small[2]
    adr = @ws
    poke(adr + 516, 79)
    poke(adr + 517, 1)
    r[22] = ws[w]
    r[23] = ws[low(w)]
    ; loops with a LONG counter
    for l = 0 to 600
        big[loww(l)] = loww(l) + 7
    end
    r[24] = big[0]
    r[25] = big[599]
    l = 1
    while l < 10
        ws[loww(l)] = ws[loww(l - 1)] + 1
        l += 1
    end
    r[26] = ws[9]
    r[27] = ws[1]
end
