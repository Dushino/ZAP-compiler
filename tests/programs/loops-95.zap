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
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 1
    j = 0
    k = 4
    n = 0
    s = 4
    b = 9
    c = 1
    d = 4
    bb[8] = 112
    wa[45] = 2
    bb[38] = 67
    la[47] = 111
    ws[26] = 45
    wa[71] = 17108
    wa[181] = 2833
    wa[148] = 8221
    wa[359] = 54415
    wa[222] = 16435
    wa[125] = 24331
    wa[330] = 20619
    wa[293] = 23553
    wa[56] = 16952
    wa[306] = 43651
    wa[100] = 59560
    wa[192] = 8111
    wb[45] = 7199
    wb[378] = 35792
    wb[17] = 3631
    wb[29] = 3412
    wb[267] = 11691
    wb[183] = 53538
    wb[280] = 23890
    wb[299] = 57334
    wb[53] = 470
    wb[227] = 35703
    wb[114] = 36056
    wb[40] = 13889
    la[91] = 580
    la[141] = 41511
    la[192] = 49319
    la[0] = 57763
    la[37] = 30891
    la[104] = 10539
    la[74] = 19878
    la[208] = 28371
    la[337] = 40153
    la[369] = 17518
    la[48] = 37539
    la[76] = 20005
    gk = 127
    gj = 64
    j = gj
    repeat
        wa[loww(j)] = 1
        j = j + 1
    until j >= gk
    s = s ^ j
    for c = 62 to 77
        s = s + ba[c]
    end
    s = s ^ c
    gj = 63
    i = gj
    repeat
        s = s + 3
        i = i + 1
    until i >= 163
    s = s ^ i
    n = 67
    for i = 64 to n
        if wa[i + 2]
            ba[i + d] = wa[i + 2] & s
        end
        pw[i + 2] = sa[i + 1].y + wb[i]
    end
    s = s ^ i
    gi = 4294902016
    repeat
        la[loww(gi)] |= 256
        la[loww(gi)] = 255
        gi = gi + 1
    until gi >= 4294902017
    s = s ^ gi
    for i = 0 to 4 step 2
        s = s + 3
    end
    s = s ^ i
    for b = 0 to 63
        if ws[b + 2]
            ws[b + 1] = ws[b + 2] & s
        end
        ws[b] = bs[b] & bs[b]
        if ws[b] >= wb[b + 2]
            sa[b].y ^= 0
        end
    end
    s = s ^ b
    n = 65700
    for j = 65600 to n
        bs[loww(j + 2)] = bs[loww(j - 1)] ^ ta[loww(j)].y
    end
    s = s ^ j
    gs ^= s
end
