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
    j = 9
    k = 1
    n = 0
    s = 1
    b = 1
    c = 9
    d = 4
    ws[21] = 106
    ba[43] = 243
    wa[1] = 73
    ba[41] = 203
    ba[44] = 187
    bs[18] = 239
    wa[243] = 45724
    wa[361] = 57794
    wa[276] = 35906
    wa[134] = 42317
    wa[49] = 42169
    wa[210] = 13708
    wa[12] = 11942
    wa[268] = 14209
    wa[267] = 37960
    wa[53] = 38278
    wa[149] = 30074
    wa[137] = 18937
    wb[71] = 55473
    wb[173] = 20441
    wb[16] = 54268
    wb[156] = 5272
    wb[14] = 52166
    wb[229] = 5343
    wb[88] = 31066
    wb[195] = 16865
    wb[169] = 54159
    wb[126] = 35793
    wb[146] = 13711
    wb[239] = 53360
    la[9] = 21964
    la[104] = 19549
    la[142] = 28766
    la[289] = 6279
    la[279] = 25681
    la[292] = 43245
    la[159] = 4543
    la[363] = 7587
    la[58] = 40394
    la[134] = 37500
    la[62] = 12330
    la[21] = 46132
    for i = 128 to 155 step 64
        ta[i + 1].y = la[i]
    end
    s = s ^ i
    c = 0
    repeat
        bs[c + 2] = ta[c].y + ws[c + d]
        if (pw + (c + d))^
            ws[c + d] = (pw + (c + d))^ + s
        end
        if s > 30000
            break
        end
        c = c + 64
    until c >= 66
    s = s ^ c
    gs = 250
    i = 0
    repeat
        la[i] = la[i]
        s = s + high(pw[i + d])
        la[i + 2] = wa[i]
        i = i + 1
    until i >= gs
    s = s ^ i
    i = 64
    while i < 72
        s = s + 3
        s = s + 255
        i = i + 1
    end
    s = s ^ i
    for i = 255 to 254 step -1
        s = s + 4660
    end
    s = s ^ i
    gi = 130
    repeat
        s = s + 256
        gi = gi - 1
    until gi <= 128
    s = s ^ gi
    gk = 61
    gj = 63
    i = gj
    repeat
        wa[i] = 4660
        s = s + ta[i + 2].x
        i = i - 1
    until i <= gk
    s = s ^ i
    gj = 262
    for i = gj to 62 step -1
        s = s + 256
    end
    s = s ^ i
    gs ^= s
end
