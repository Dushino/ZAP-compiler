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
    long i
    long j
    word k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 1
    j = 1
    k = 0
    n = 0
    s = 0
    b = 9
    c = 1
    d = 0
    la[45] = 132
    ws[12] = 8
    bb[6] = 212
    ws[25] = 172
    bb[43] = 106
    bb[10] = 144
    bb[41] = 97
    wa[69] = 53208
    wa[15] = 54310
    wa[361] = 28815
    wa[312] = 45732
    wa[144] = 11204
    wa[367] = 58305
    wa[180] = 1256
    wa[339] = 16319
    wa[185] = 55334
    wa[336] = 13303
    wa[292] = 12957
    wa[234] = 10555
    wb[153] = 36360
    wb[167] = 24928
    wb[62] = 9665
    wb[345] = 32284
    wb[212] = 27030
    wb[384] = 42537
    wb[17] = 54504
    wb[261] = 4108
    wb[96] = 42957
    wb[273] = 33081
    wb[163] = 8946
    wb[223] = 43102
    la[188] = 45258
    la[83] = 19803
    la[139] = 32713
    la[366] = 19869
    la[163] = 46055
    la[368] = 42149
    la[293] = 14101
    la[68] = 59038
    la[65] = 9606
    la[223] = 3046
    la[158] = 28061
    la[121] = 37241
    for c = 129 to 64 step -1
        s = s + 1
        s = s + 255
        s = s + 1
    end
    s = s ^ c
    for b = 62 to 67 step 100
        bs[b] = 255
        s = s + 255
        bs[b + d] = 255
    end
    s = s ^ b
    k = 321
    gi = 65
    while gi < k
        s = s + 4660
        s = s + 255
        s = s + 255
        gi = gi + 1
    end
    s = s ^ gi
    for c = 30 to 159 step 100
        bs[c + 2] = 1
        if bs[c - 1] >= ta[c - 1].y
            ba[c - 1] ^= 256
        end
    end
    s = s ^ c
    for b = 63 to 85 step 3
        ws[b] = 0
        ws[b + d] += 255
    end
    s = s ^ b
    for gi = 126 to 189
        ta[loww(gi)].y = ta[loww(gi)].y & la[loww(gi - 1)]
        s = s + (ba[loww(gi)])
        s = s + 5
    end
    s = s ^ gi
    i = 250
    while i < 254
        wb[loww(i + 2)] = ta[loww(i - 1)].x & wb[loww(i)]
        i = i + 3
    end
    s = s ^ i
    gs = 4294902025
    gi = 4294901825
    repeat
        wb[loww(gi - 1)] += 4660
        (pw + (loww(gi + 1)))^ = wa[loww(gi - 1)] + wb[loww(gi + d)]
        gi = gi + 1
    until gi >= gs
    s = s ^ gi
    gs ^= s
end
