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
    word i
    word j
    word k
    word n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 9
    j = 9
    k = 0
    n = 0
    s = 9
    b = 1
    c = 0
    d = 1
    ba[41] = 251
    bs[25] = 83
    la[34] = 30
    bb[30] = 180
    gj = 0
    while gj < 40
        gj = gj + 1
        gj = gj + 3
    end
    s = s ^ gj
    n = 255
    for gi = 8 to n step -1
        wa[gi] = 28
        add_gi()
        wa[gi] ^= 28
        ps[(gi + n) - 1].y = wa[5 + gi]
    end
    s = s ^ gi
    gs ^= s
end
