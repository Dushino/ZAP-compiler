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
    word i
    long j
    long k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 4
    j = 9
    k = 1
    n = 4
    s = 1
    b = 9
    c = 1
    d = 0
    ws[31] = 37
    wa[45] = 182
    wa[44] = 228
    bb[1] = 196
    la[34] = 120
    ws[49] = 243
    bb[34] = 46
    ws[45] = 28
    gs = 256
    for i = 0 to gs
        s = s + ((pb + (d))^)
    end
    s = s ^ i
    d = 3
    for c = 0 to d
        s = s + (sa[d].l)
    end
    s = s ^ c
    s = s + ((bs[d] | sa[21].z[1]))
    gs ^= s
end
