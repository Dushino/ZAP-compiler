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
    i = 1
    j = 9
    k = 4
    n = 4
    s = 4
    b = 0
    c = 1
    d = 9
    ba[44] = 109
    wa[2] = 233
    la[1] = 163
    wb[35] = 137
    bs[48] = 48
    ba[12] = 255
    wa[52] = 33427
    wa[313] = 23948
    wa[263] = 52290
    wa[343] = 49731
    wa[226] = 44696
    wa[356] = 45586
    wa[48] = 28088
    wa[236] = 14724
    wa[68] = 9330
    wa[163] = 40050
    wa[159] = 2137
    wa[284] = 17396
    wb[62] = 17353
    wb[382] = 42670
    wb[383] = 419
    wb[312] = 57533
    wb[337] = 21601
    wb[170] = 55239
    wb[216] = 19741
    wb[67] = 4793
    wb[297] = 15331
    wb[331] = 58448
    wb[224] = 26350
    wb[208] = 318
    la[296] = 15064
    la[288] = 45084
    la[344] = 2424
    la[50] = 16868
    la[108] = 32458
    la[6] = 34158
    la[136] = 40892
    la[330] = 30000
    la[317] = 57833
    la[337] = 24368
    la[358] = 34128
    la[238] = 34702
    gk = 127
    for i = 135 to gk step -1
        if ta[i + 2].x >= ta[i + 1].x
            bs[i] ^= 256
        end
        if wb[i]
            wb[i] = wb[i] ^ s
        end
    end
    s = s ^ i
    for gi = 64 to 121 step 64
        s = s + 3
    end
    s = s ^ gi
    gk = 161
    for b = 62 to gk step 64
        s = s + 4660
    end
    s = s ^ b
    gj = 5
    for gi = gj to 6
        (pw + (gi))^ &= 4660
        s = s + high(wb[gi - 1])
        ta[gi + d].y = 255
    end
    s = s ^ gi
    for b = 250 to 251
        wa[b] = b
        la[b + 1] = wa[b] | ta[b].x
    end
    s = s ^ b
    gk = 158
    b = 65
    while b < gk
        s = s + (ws[b - 1])
        b = b + 100
    end
    s = s ^ b
    gj = 128
    for gi = gj to 265 step 64
        s = s + 256
    end
    s = s ^ gi
    for j = 0 to 130
        s = s + 5
        if s > 1000
            break
        end
    end
    s = s ^ j
    gs ^= s
end
