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
    k = 0
    n = 9
    s = 4
    b = 4
    c = 4
    d = 9
    wa[29] = 209
    ws[11] = 51
    bs[32] = 235
    bs[1] = 178
    bs[22] = 7
    bb[36] = 114
    wa[1] = 99
    wa[146] = 22252
    wa[92] = 29886
    wa[191] = 53718
    wa[360] = 31999
    wa[40] = 1176
    wa[385] = 10714
    wa[368] = 8121
    wa[216] = 33536
    wa[261] = 47240
    wa[380] = 35548
    wa[353] = 16329
    wa[176] = 56253
    wb[99] = 35149
    wb[25] = 17013
    wb[145] = 49719
    wb[148] = 20023
    wb[326] = 56751
    wb[320] = 39228
    wb[81] = 59205
    wb[114] = 44148
    wb[153] = 49122
    wb[338] = 23227
    wb[127] = 2560
    wb[380] = 4216
    la[80] = 44509
    la[113] = 13657
    la[361] = 46906
    la[27] = 9527
    la[6] = 20965
    la[98] = 28159
    la[89] = 58001
    la[170] = 45265
    la[320] = 36237
    la[193] = 1360
    la[75] = 46427
    la[47] = 27385
    gi = 0
    repeat
        wb[gi] = gi
        gi = gi + 3
    until gi >= 119
    s = s ^ gi
    for c = 0 to 115 step 64
        s = s + 5
        s = s + 5
    end
    s = s ^ c
    gk = 193
    i = 64
    while i < gk
        s = s + (la[i])
        i = i + 1
    end
    s = s ^ i
    b = 63
    while b < 142
        bs[b + d] -= 4660
        s = s + (bs[b])
        s = s + bs[b]
        b = b + 2
    end
    s = s ^ b
    n = 296
    gj = 256
    j = gj
    repeat
        ta[j + 2].y |= 256
        ta[j + d].y = j
        s = s + (wb[j])
        j = j + 1
    until j >= n
    s = s ^ j
    gj = 62
    gi = gj
    while gi < 126
        if bs[gi] >= wb[gi]
            wa[gi - 1] ^= 5
        end
        gi = gi + 1
    end
    s = s ^ gi
    for j = 129 to 132
        s = s + 255
        s = s + 3
        s = s + 256
    end
    s = s ^ j
    gj = 375
    for i = gj to 125 step -1
        if pw[i + 1]
            la[i] = pw[i + 1] | s
        end
    end
    s = s ^ i
    gs ^= s
end
