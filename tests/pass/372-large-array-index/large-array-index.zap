; Elements of large arrays outside of loops: the low byte of index * size stays in Y, TMP0 holds
; the array address plus the high byte (elements of 1, 2, 4 and 8 bytes).  Every access is checked
; with a constant index, which is a different path; offsets above 255 need the high byte.
struct S8
    word a
    long b
    word c
end

byte gb[600]
word gw[300]
long gl[200]
S8 gs[100]
byte ok[40] @ $0200
byte n
volatile byte vb = 200, vc = 70, vd = 33       ; unknown to the optimiser
volatile word vw = 290

; next check: 1 when cond is true
proc check(byte cond)
    if cond
        ok[n] = 1
    else
        ok[n] = 2
    end
    n += 1
end

func word twice(word x)
    return x * 2
end

proc test(byte b, byte c, byte d, word w)
    byte m = $F0
    long l
    word v
    ; byte elements, BYTE index: label,Y
    gb[b] = 77
    check(gb[200] == 77)
    gb[b] += 3
    check(gb[200] == 80 && gb[199] == 0 && gb[201] == 0)
    ; word elements: BYTE index, offset 400
    gw[b] = $1234
    check(gw[200] == $1234 && gw[199] == 0 && gw[201] == 0)
    v = gw[b]
    check(v == $1234)
    check(twice(gw[b]) == $2468)
    gw[b] += $0F0F
    check(gw[200] == $2143)
    check(HIGH(gw[b]) == $21 && LOW(gw[b]) == $43)
    gw[b & m] = gw[b] + 1                   ; index expression: 200 & $F0 = 192
    check(gw[192] == $2144)
    check(gw[b] > gw[b & m] - 2)
    ; WORD index, offset 580
    gw[w] = $5566
    check(gw[290] == $5566 && gw[289] == 0 && gw[291] == 0)
    gw[w] -= 1
    check(gw[w] == $5565)
    ; long elements: offset 280
    gl[c] = $11223344
    check(gl[70] == $11223344 && gl[69] == 0 && gl[71] == 0)
    l = gl[c]
    check(l == $11223344)
    gl[c] += $01010101
    check(gl[70] == $12233445)
    check(LOWW(gl[c]) == $3445 && HIGH(gl[c]) == $34)
    ; struct elements of 8 bytes: offset 560 (c = 70) and 264 (d = 33)
    gs[c].b = $A1B2C3D4
    gs[c].c = $E5F6
    gs[d].a = $0102
    check(gs[70].b == $A1B2C3D4 && gs[70].c == $E5F6 && gs[70].a == 0)
    check(gs[33].a == $0102 && gs[32].c == 0 && gs[33].b == 0)
    gs[d].c = gs[c].c
    gs[d].b += 1
    check(gs[33].c == $E5F6 && gs[33].b == 1)
    check(gs[c].b == $A1B2C3D4 && LOW(gs[d].a) == 2)
    ; addresses of such elements
    check(@gw[b] == @gw[200] && @gl[c] == @gl + 70 && @gs[d].c == @gs[33].c)
end

proc main()
    test(vb, vc, vd, vw)
end
