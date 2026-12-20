; Pointers stored in struct fields and arrays: subscript, arithmetic with dereference, store,
; difference in elements; also through pointers and for structs, WORD and LONG data.
struct P
    byte x
    word y
end
struct H_T
    byte tag
    byte ^bp
    word ^wp
    long ^lp
    P ^sp
    byte ^two[2]
end
word r[24] @$9C40
byte ba[300]
word wa[5] = {10, 20, 30, 40, 50}
long la[3] = {70000, 80000, 90000}
P pa[4] = {{1, 100}, {2, 200}, {3, 300}, {4, 400}}
byte ^ptab[3] = {@ba, @ba[10], @ba[20]}
P ^stab[2] = {@pa, @pa[2]}
H_T h
H_T ^hp = @h
byte i = 2
word wi = 260

func byte idx(byte x)
    ba[0] = ba[0] + 1
    return x
end

proc main()
    word k
    for k = 0 to 300
        ba[k] = k
    end
    h.bp = @ba
    h.wp = @wa
    h.lp = @la
    h.sp = @pa
    h.two[0] = @ba[30]
    h.two[1] = @ba[40]
    r[0] = h.bp[5] + hp^.bp[i]
    r[1] = h.bp[wi] + (h.bp + wi)^ + (hp^.bp + 1)^
    r[2] = h.wp[i] + hp^.wp[i + 1] + (h.wp + 4)^
    r[3] = LOWW(h.lp[i] - (h.lp + 1)^)
    r[4] = h.sp[i].y + hp^.sp[3].x
    r[5] = ptab[1][i] + ptab[i][3]
    r[6] = (ptab[i] + i)^ + (ptab[1] - 1)^
    r[7] = stab[1][1].y + stab[0][i].x
    r[8] = h.two[1][i] + hp^.two[0][1]
    h.bp[7] = 99
    hp^.bp[i + 6] = 88
    (h.bp + 9)^ = 77
    r[9] = ba[7] + ba[8] + ba[9]
    h.wp[i] = 1234
    h.wp[1] += 5
    r[10] = wa[2] + wa[1]
    h.lp[1] = $12345678
    r[11] = LOWW(la[1])
    r[12] = HIGHW(la[1])
    h.sp[i].y = 777
    stab[0][1].x = 66
    r[13] = pa[2].y + pa[1].x
    ptab[idx(1)][idx(2)] = 55
    r[14] = ba[12] + ba[0] * 256
    h.wp = h.wp + 1
    r[15] = h.wp^ + h.wp[1]
    r[16] = h.wp - @wa
    r[17] = ptab[2] - ptab[0]
    r[18] = h.bp[idx(3)] + i
    r[19] = h.wp == @wa[1]
    r[20] = @h.bp[i + 1] == @ba[3]
    h.bp[300 - 1] = 11
    r[21] = ba[299]
    r[22] = h.two[idx(1)][idx(3)]
    r[23] = stab[1] - stab[0]
end
