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
word gi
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
    word i
    long j
    long k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 1
    j = 4
    k = 4
    n = 9
    s = 1
    b = 0
    c = 1
    d = 0
    ws[46] = 161
    ws[49] = 188
    ba[29] = 189
    wa[20] = 43
    ba[1] = 4
    bs[21] = 175
    bb[12] = 138
    wb[33] = 179
    gs = 301
    d = 1
    for i = 1 to gs step d
        s = s + (ts[d].x)
    end
    s = s ^ i
    s = s + (j)
    ts[d].z = d
    gs ^= s
end
