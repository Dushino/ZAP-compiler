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
    word i
    long j
    word k
    word n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 1
    j = 9
    k = 1
    n = 1
    s = 4
    b = 4
    c = 9
    d = 0
    ws[0] = 155
    ws[37] = 180
    wa[12] = 246
    ba[45] = 9
    c = 1
    d = 10
    repeat
        if bs[d]
            if ba[d]
                add_gk()
            else
                ps[d].y = (ba[d] | ps[11].y)
            end
            if ba[d] < 0
                wa[d] = ps[d].y
                s = s + ((n - ba[d]))
            end
        end
        c = c + 64
    until c >= d
    s = s ^ c
    s = s + ((c + bs[d]))
    gs ^= s
end
