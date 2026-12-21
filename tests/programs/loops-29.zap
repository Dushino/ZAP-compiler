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
    long k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 0
    k = 9
    n = 0
    s = 0
    b = 4
    c = 0
    d = 1
    ba[38] = 140
    bb[44] = 254
    bb[42] = 178
    bs[11] = 193
    ba[32] = 184
    wb[3] = 109
    wa[230] = 32121
    wa[310] = 8473
    wa[206] = 26736
    wa[357] = 467
    wa[307] = 12669
    wa[122] = 21060
    wa[193] = 10400
    wa[203] = 17139
    wa[347] = 10623
    wa[11] = 54288
    wa[247] = 20482
    wa[383] = 55380
    wb[279] = 32375
    wb[111] = 55466
    wb[349] = 3743
    wb[185] = 18119
    wb[252] = 14590
    wb[378] = 6944
    wb[123] = 27925
    wb[324] = 59318
    wb[233] = 13901
    wb[146] = 32366
    wb[336] = 9642
    wb[219] = 6630
    la[146] = 36464
    la[150] = 56594
    la[33] = 49157
    la[257] = 40956
    la[261] = 6064
    la[86] = 58884
    la[203] = 48776
    la[177] = 18735
    la[350] = 21882
    la[228] = 39284
    la[170] = 46240
    la[352] = 56879
    k = 254
    for i = 127 to k
        wb[i] ^= 5
        ta[i + d].y |= 4660
        if s > 30000
            continue
        end
    end
    s = s ^ i
    for c = 191 to 61 step -1
        la[c] += 1
    end
    s = s ^ c
    gk = 126
    for c = 190 to gk step -1
        if ta[c].x >= ba[c - 1]
            ta[c + 2].y ^= 255
        end
        ba[c] = wb[c + 1] - wa[c + d]
        ba[c + 1] = 1
    end
    s = s ^ c
    gj = 64
    for i = gj to 335 step 100
        wa[i - 1] = i
    end
    s = s ^ i
    gj = 0
    for gi = gj to 299 step 3
        wb[gi] = la[gi + d]
        s = s + (wb[gi])
        if s > 1000
            break
        end
    end
    s = s ^ gi
    j = 0
    while j < 3
        bs[j] += 7
        wb[j + d] = 4660
        j = j + 1
    end
    s = s ^ j
    gk = 192
    for b = 63 to gk
        s = s + 255
        if s > 30000
            break
        end
    end
    s = s ^ b
    for i = 377 to 249 step -1
        ta[i].x = i
    end
    s = s ^ i
    gs ^= s
end
