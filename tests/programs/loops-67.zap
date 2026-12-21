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
    word j
    word k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 4
    j = 0
    k = 1
    n = 0
    s = 0
    b = 9
    c = 0
    d = 0
    ws[37] = 50
    ws[5] = 87
    ws[5] = 23
    wb[21] = 232
    wa[51] = 50172
    wa[379] = 39665
    wa[113] = 52519
    wa[279] = 30423
    wa[342] = 21759
    wa[57] = 7971
    wa[309] = 59818
    wa[299] = 7924
    wa[156] = 20068
    wa[76] = 25213
    wa[128] = 46070
    wa[232] = 47653
    wb[347] = 18608
    wb[232] = 52347
    wb[27] = 34474
    wb[291] = 18332
    wb[281] = 56256
    wb[22] = 3578
    wb[242] = 59960
    wb[84] = 17597
    wb[303] = 9302
    wb[287] = 6543
    wb[325] = 18797
    wb[259] = 14346
    la[321] = 3164
    la[64] = 35211
    la[306] = 56484
    la[305] = 53414
    la[156] = 46232
    la[206] = 52364
    la[223] = 46936
    la[262] = 53140
    la[295] = 8209
    la[90] = 10226
    la[270] = 32318
    la[246] = 16584
    for gi = 4294901889 to 4294901886 step -1
        s = s + bs[loww(gi + d)]
    end
    s = s ^ gi
    n = 189
    gj = 126
    gi = gj
    repeat
        s = s + 5
        s = s + 4660
        s = s + 4660
        if s > 30000
            break
        end
        gi = gi + 1
    until gi >= n
    s = s ^ gi
    gb = 63
    b = gb
    while b > 62
        ta[b].x = ws[b - 1]
        b = b - 1
    end
    s = s ^ b
    gi = 5
    repeat
        s = s + 255
        gi = gi + 1
    until gi >= 260
    s = s ^ gi
    gs = 300
    gj = 0
    for i = gj to gs
        wa[i] = 5
        wb[i] = 1
        ta[i].y = ta[i].x | ba[i]
    end
    s = s ^ i
    for gi = 4294901760 to 4294901886 step 64
        s = s + 3
        s = s + 4660
    end
    s = s ^ gi
    k = 128
    for j = 130 to k step -1
        if ta[j - 1].x >= wb[j + 2]
            wa[j + d] ^= 5
        end
    end
    s = s ^ j
    gk = 190
    c = 0
    while c < gk
        s = s + (bs[c + 1])
        s = s + bs[c]
        c = c + 3
    end
    s = s ^ c
    gs ^= s
end
