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
    j = 4
    k = 1
    n = 1
    s = 4
    b = 0
    c = 1
    d = 0
    ba[14] = 4
    bb[26] = 137
    ws[27] = 40
    bb[37] = 137
    ba[25] = 202
    la[34] = 239
    bb[31] = 142
    wa[248] = 29668
    wa[23] = 51646
    wa[88] = 11736
    wa[14] = 33081
    wa[290] = 20547
    wa[208] = 32069
    wa[286] = 5309
    wa[34] = 4599
    wa[30] = 39908
    wa[315] = 3426
    wa[137] = 10615
    wa[346] = 12956
    wb[145] = 42113
    wb[247] = 53967
    wb[161] = 27181
    wb[343] = 1800
    wb[383] = 35581
    wb[132] = 57230
    wb[144] = 5115
    wb[315] = 31103
    wb[4] = 47331
    wb[163] = 47341
    wb[150] = 25866
    wb[190] = 1148
    la[102] = 49010
    la[18] = 33789
    la[199] = 21587
    la[300] = 27781
    la[375] = 54389
    la[42] = 248
    la[290] = 39867
    la[9] = 37590
    la[166] = 17195
    la[174] = 5141
    la[179] = 29422
    la[152] = 50591
    gb = 0
    for c = gb to 40
        s = s + (ws[c])
        ws[c] = ws[c]
    end
    s = s ^ c
    gi = 129
    while gi < 329
        ta[gi].y = ba[gi] - ta[gi].y
        s = s + (pw[gi])
        s = s + (wb[gi + d])
        gi = gi + 1
    end
    s = s ^ gi
    gi = 354
    while gi > 254
        ta[gi + 2].y += 255
        ta[gi].y = 255
        gi = gi - 1
    end
    s = s ^ gi
    gk = 194
    i = 65
    repeat
        wa[i] = 5
        if s > 30000
            break
        end
        i = i + 1
    until i >= gk
    s = s ^ i
    gj = 5
    j = gj
    repeat
        pw[j] = ta[j].y
        j = j + 2
    until j >= 130
    s = s ^ j
    for i = 0 to 285 step 100
        s = s + 256
    end
    s = s ^ i
    gj = 126
    j = gj
    while j < 127
        bs[j + 2] = bs[j] + wa[j + 1]
        s = s + (wb[j + 2])
        j = j + 1
    end
    s = s ^ j
    n = 428
    gj = 128
    i = gj
    while i < n
        wb[i] |= 4660
        i = i + 100
    end
    s = s ^ i
    gs ^= s
end
