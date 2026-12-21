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
    long j
    word k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 1
    j = 0
    k = 9
    n = 9
    s = 0
    b = 9
    c = 9
    d = 4
    wa[48] = 109
    wb[45] = 29
    ba[15] = 126
    wa[49] = 196
    wa[25] = 75
    ws[43] = 207
    bs[7] = 205
    la[18] = 141
    for gj = 256 to 386
        if k >= bb[d]
            wa[d] = sa[d].l
        else
            if n != ta[d].x
                gs = la[d]
            else
                s = s + ((ws[d] ^ 4660))
            end
        end
    end
    s = s ^ gj
    for k = 265 to 256 step 64
        if sa[k + d].z[0] == 0
            continue
        end
    end
    s = s ^ k
    gs ^= s
end
