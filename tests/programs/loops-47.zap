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
    word j
    long k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @i
    i = 1
    j = 9
    k = 4
    n = 0
    s = 0
    b = 1
    c = 1
    d = 0
    wa[23] = 2
    ws[24] = 254
    bb[18] = 88
    wb[29] = 126
    ws[40] = 74
    wb[46] = 101
    bb[21] = 33
    wa[58] = 8292
    wa[209] = 29496
    wa[19] = 48778
    wa[310] = 59413
    wa[356] = 26367
    wa[158] = 54679
    wa[271] = 28753
    wa[331] = 52168
    wa[256] = 43293
    wa[104] = 25599
    wa[220] = 18273
    wa[364] = 32293
    wb[222] = 57411
    wb[333] = 52038
    wb[216] = 58495
    wb[151] = 2385
    wb[147] = 58198
    wb[144] = 23978
    wb[10] = 21913
    wb[123] = 57238
    wb[212] = 43205
    wb[224] = 52405
    wb[56] = 45426
    wb[290] = 26309
    la[302] = 16922
    la[176] = 40241
    la[39] = 38208
    la[194] = 55774
    la[118] = 49191
    la[158] = 12834
    la[325] = 47453
    la[313] = 54533
    la[355] = 6394
    la[294] = 39581
    la[361] = 20510
    la[138] = 48263
    for i = 255 to 319
        wb[i + 2] = pw[i]
    end
    s = s ^ i
    n = 254
    gj = 294
    for gi = gj to n step -1
        s = s + high(wa[loww(gi + 1)])
        ta[loww(gi)].y = wb[loww(gi + 2)] + (pw + (loww(gi)))^
        wb[loww(gi + 2)] |= 5
    end
    s = s ^ gi
    n = 453
    for i = 255 to n step 100
        wa[i - 1] = 1
    end
    s = s ^ i
    gb = 65
    c = gb
    while c < 128
        bs[c] ^= 255
        c = c + 1
    end
    s = s ^ c
    i = 63
    repeat
        wa[i] = 0
        ba[i - 1] = wb[i + 2]
        ws[i + 1] = sa[i].y
        i = i + 1
    until i >= 65
    s = s ^ i
    gk = 29
    b = 31
    repeat
        s = s + high(ws[b + 1])
        s = s + ba[b]
        b = b - 1
    until b <= gk
    s = s ^ b
    gj = 0
    for gi = gj to 3 step 3
        s = s + ((pw + (loww(gi + 1)))^)
    end
    s = s ^ gi
    for i = 66 to 64 step -1
        s = s + 4660
    end
    s = s ^ i
    gs ^= s
end
