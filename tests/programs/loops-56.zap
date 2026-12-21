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
word gs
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
    i = 4
    j = 0
    k = 4
    n = 0
    s = 4
    b = 4
    c = 1
    d = 9
    bb[8] = 180
    wb[33] = 160
    wb[9] = 21
    wa[43] = 64
    la[30] = 80
    la[24] = 125
    ws[40] = 51
    bs[11] = 91
    b = 4
    repeat
        ba[b] = sa[d].l
        gs ^= ba[b]
        b = b - 1
    until b == 254
    for k = 301 to 255 step -1
        if ws[d] == 1
            ta[d].y ^= ss[d].y
            s = s + (ps[d].y)
        else
            bb[d] = ta[90].y
        end
    end
    s = s ^ k
    gs ^= s
end
