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
long gs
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
    long i
    word j
    word k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 9
    k = 9
    n = 0
    s = 9
    b = 4
    c = 9
    d = 0
    wa[49] = 209
    wa[33] = 14
    la[1] = 159
    ws[29] = 28
    ba[11] = 250
    wa[6] = 74
    wa[34] = 183
    wb[38] = 119
    wa[266] = 2823
    wa[358] = 32167
    wa[338] = 28629
    wa[352] = 47229
    wa[34] = 49434
    wa[293] = 12967
    wa[223] = 15451
    wa[269] = 58927
    wa[39] = 52104
    wa[17] = 58945
    wa[42] = 11169
    wa[370] = 35319
    wb[176] = 30758
    wb[26] = 11442
    wb[106] = 43491
    wb[7] = 34561
    wb[9] = 29868
    wb[52] = 21977
    wb[266] = 41559
    wb[225] = 17605
    wb[124] = 15418
    wb[326] = 4102
    wb[279] = 32084
    wb[249] = 2094
    la[92] = 17343
    la[264] = 19247
    la[168] = 20187
    la[311] = 9269
    la[144] = 52035
    la[113] = 4631
    la[346] = 32263
    la[372] = 6164
    la[51] = 1798
    la[366] = 43988
    la[148] = 23881
    la[141] = 28638
    gk = 64
    gj = 66
    for j = gj to gk step -1
        s = s + 5
        s = s + (sa[j - 1].y)
    end
    s = s ^ j
    gj = 63
    for gi = gj to 163
        s = s + (wa[gi])
        s = s + 256
        bs[gi] = ba[gi + 1]
    end
    s = s ^ gi
    gs = 334
    gj = 65
    j = gj
    while j < gs
        wb[j] = 256
        j = j + 100
    end
    s = s ^ j
    c = 126
    while c < 191
        wb[c + 1] += 5
        c = c + 1
    end
    s = s ^ c
    c = 128
    repeat
        s = s + 255
        c = c + 1
    until c >= 129
    s = s ^ c
    n = 134
    for i = 128 to n step 3
        ta[loww(i)].y = 255
        s = s + 255
    end
    s = s ^ i
    gj = 256
    for gi = gj to 259
        wa[gi + d] = ta[gi].y
    end
    s = s ^ gi
    for j = 260 to 4 step -1
        if pw[j] >= wb[j - 1]
            ba[j + d] ^= 5
        end
        if s > 1000
            continue
        end
    end
    s = s ^ j
    gs ^= s
end
