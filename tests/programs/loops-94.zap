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
word gs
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
    word j
    long k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 9
    k = 9
    n = 0
    s = 1
    b = 1
    c = 1
    d = 4
    wa[18] = 255
    bb[23] = 98
    wa[1] = 1
    ws[19] = 8
    la[29] = 108
    ba[48] = 110
    ws[18] = 53
    bb[25] = 125
    for k = 65493 to 65793
        pb[d] ^= (wa[d] - 256)
    end
    s = s ^ k
    gs = 130
    k = 0
    for j = k to gs
        s = s + (wa[j])
    end
    s = s ^ j
    for j = 200 to n + 713
        s = s + (sa[69].z[2])
    end
    s = s ^ j
    gs ^= s
end
