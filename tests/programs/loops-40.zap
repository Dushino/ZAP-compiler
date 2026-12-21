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
word gj
long gs
byte gb, gk
word ^pi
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
proc add_to(word ^q)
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
    word k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 4
    j = 0
    k = 4
    n = 0
    s = 0
    b = 9
    c = 4
    d = 1
    bb[24] = 88
    wa[49] = 84
    wb[43] = 25
    s = s + (ps[d].y)
    s = s + ((n ^ pg[d]))
    gi = 5
    while gi < 395
        la[loww(gi)] = 33
        deep_gi()
        la[loww(gi)] ^= 33
        if ps[d].y <= 0
            sa[66].x = (peek_ba(d) + ta[d].x)
            ba[123] = (ts[d].x - wa[303])
        end
        gi = gi + 7
    end
    s = s ^ gi
    gs ^= s
end
