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
    long k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 1
    j = 1
    k = 9
    n = 9
    s = 9
    b = 1
    c = 9
    d = 4
    la[44] = 161
    la[32] = 220
    bb[36] = 156
    ws[48] = 203
    wb[44] = 241
    for k = 0 to 3
        s = s + ((b + m[d][7]))
        bs[19] -= (wa[loww(k)] & pg[loww(k + k)])
        if wa[loww(d + k + 3)]
            d = 17
            for gk = 5 to d
                i = 0
                repeat
                    wa[i] = 9
                    i = i + 2
                    wa[i] ^= 9
                    if (pw + (gk))^
                        la[gk + d] ^= peek_ba(370)
                    end
                    i = i + 1
                until i >= 2
                s = s ^ i
                ba[gk] = sa[gk + 5].l
                wa[gk] = ba[loww((k + n) - 1)]
            end
            s = s ^ gk
        end
    end
    s = s ^ k
    gi = 65736
    repeat
        gi = gi + 130
        wa[loww(gi)] = 151
        gi = gi + d
        wa[loww(gi)] ^= 151
        gb = (ba[loww(d + gi + 1)]) & 3
    until gi >= 65745
    s = s ^ gi
    gs ^= s
end
