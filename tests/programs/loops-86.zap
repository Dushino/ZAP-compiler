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
    word i
    word j
    word k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @i
    i = 0
    j = 0
    k = 9
    n = 4
    s = 9
    b = 9
    c = 9
    d = 0
    ba[31] = 75
    wa[13] = 178
    bs[46] = 158
    for gj = 456 to 200 step -1
        if n <= ba[d]
            continue
        end
    end
    s = s ^ gj
    b = sa[d].y
    gs ^= s
end
