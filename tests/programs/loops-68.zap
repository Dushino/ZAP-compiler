struct S_T
    byte x
    word y
    byte z[3]
    long l
end
struct T_T
    byte x
    word y
    byte z
end
T_T ta[400]
T_T ts[30]
byte ba[700]
byte bb[300]
byte bs[200]
word wa[700]
word wb[700]
word ws[100]
long la[400]
S_T sa[90]
S_T ss[20]
byte m[5][130]
byte ^pb = @ba
byte ^pg = @bb
word ^pw = @wa
S_T ^ps = @sa
word base
long gi
long gj
long gs
byte gb, gk
long ^pi
proc add_gi()
    gi += 1
end
proc deep_gi()
    if gi
        add_gi()
    end
    add_gi()
end
proc bump_pi()
    pi^ += 1
end
proc add_gk()
    gk += 3
end
proc add_to(long ^q)
    q^ += 2
end
proc move_pg()
    if gs & 1
        pg += 1
    end
end
proc own_loop()
    word i
    for i = 0 to 300
        bb[i] += 1
    end
end
func byte peek_ba(word i)
    return ba[i]
end
proc main()
    long i
    long j
    long k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 9
    j = 4
    k = 9
    n = 4
    s = 4
    b = 9
    c = 0
    d = 4
    ba[48] = 6
    bb[34] = 74
    ws[34] = 130
    ba[32] = 25
    ws[20] = 98
    ws[39] = 151
    bs[3] = 200
    wb[20] = 238
    n = 200
    for i = 330 to n
        ss[loww(i)].z[1] = (wa[99] - bs[loww(5 + i)])
    end
    s = s ^ i
    s = s + (pg[d])
    gk = 0
    repeat
        ba[gk] = n
        gs ^= ba[gk]
        ba[gk] = bs[69]
        gs ^= ba[gk]
        wa[gk] = ba[510]
        gs ^= wa[gk]
        gk = gk - 1
    until gk == 252
    gs ^= s
end
