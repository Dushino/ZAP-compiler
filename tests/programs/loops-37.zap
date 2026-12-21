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
    long k
    word n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 1
    k = 4
    n = 0
    s = 0
    b = 4
    c = 4
    d = 0
    wa[3] = 73
    ws[39] = 146
    bb[31] = 186
    ba[33] = 111
    wb[31] = 11
    la[6] = 102
    wb[31] = 80
    ws[42] = 39
    wa[337] = 17029
    wa[282] = 26386
    wa[138] = 16293
    wa[205] = 52246
    wa[379] = 31987
    wa[25] = 11982
    wa[208] = 23981
    wa[335] = 5378
    wa[373] = 38151
    wa[21] = 20195
    wa[221] = 27912
    wa[375] = 46255
    wb[56] = 1756
    wb[252] = 54952
    wb[304] = 11332
    wb[45] = 50560
    wb[196] = 23783
    wb[91] = 22481
    wb[363] = 54469
    wb[28] = 14186
    wb[223] = 43849
    wb[9] = 32312
    wb[129] = 4211
    wb[54] = 57879
    la[209] = 25725
    la[64] = 30670
    la[234] = 32004
    la[241] = 13974
    la[165] = 24638
    la[152] = 51975
    la[297] = 54511
    la[23] = 48534
    la[184] = 33918
    la[172] = 59864
    la[54] = 43381
    la[389] = 50870
    for i = 65 to 80
        wb[i] = pw[i + 1] & ba[i - 1]
        wa[i + 2] = 4660
        sa[i + d].x += 4660
    end
    s = s ^ i
    for c = 65 to 66
        if bs[c - 1] >= ws[c + 1]
            ta[c + 1].y ^= 255
        end
        bs[c + 2] = ws[c + 1] + ws[c + 2]
        if ws[c]
            bs[c - 1] = ws[c] - s
        end
    end
    s = s ^ c
    for c = 0 to 64
        s = s + 1
    end
    s = s ^ c
    gk = 64
    for i = 164 to gk step -1
        s = s + 5
    end
    s = s ^ i
    j = 256
    while j < 320
        if wb[loww(j)]
            la[loww(j)] = wb[loww(j)] ^ s
        end
        j = j + 1
    end
    s = s ^ j
    gk = 126
    for c = 191 to gk step -1
        s = s + (ta[c].x)
        wb[c - 1] = (pw + (c - 1))^ + wa[c + 2]
        s = s + 5
    end
    s = s ^ c
    n = 328
    j = 128
    repeat
        s = s + ta[loww(j)].x
        ta[loww(j)].y = 4660
        wb[loww(j)] = 4660
        j = j + 1
    until j >= n
    s = s ^ j
    for j = 1164378117 to 1164378337 step 100
        wb[loww(j)] = ba[loww(j - 1)]
    end
    s = s ^ j
    gs ^= s
end
