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
    i = 4
    j = 1
    k = 4
    n = 0
    s = 9
    b = 4
    c = 9
    d = 4
    bb[25] = 208
    ws[3] = 134
    bs[22] = 178
    k = 0
    for gj = k to 300
        ba[d] = 52
    end
    s = s ^ gj
    d = 0
    for b = d to 10
        ss[d].x = (255 ^ m[2][59])
    end
    s = s ^ b
    b = 0
    repeat
        b = b + 40
        s = s + ((ta[b + 1].z ^ 7))
    until b >= 9
    s = s ^ b
    gs ^= s
end
