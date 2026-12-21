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
    long i
    word j
    word k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 4
    j = 4
    k = 1
    n = 0
    s = 0
    b = 1
    c = 9
    d = 0
    ws[5] = 41
    la[22] = 50
    wa[21] = 141
    wb[23] = 223
    ws[15] = 90
    wa[300] = 36207
    wa[38] = 59510
    wa[287] = 51067
    wa[119] = 18787
    wa[378] = 22624
    wa[276] = 54216
    wa[279] = 24964
    wa[344] = 31189
    wa[202] = 48879
    wa[64] = 25931
    wa[139] = 53182
    wa[71] = 27378
    wb[321] = 10109
    wb[37] = 32026
    wb[364] = 11453
    wb[343] = 49819
    wb[301] = 56585
    wb[277] = 24881
    wb[289] = 23262
    wb[94] = 56106
    wb[385] = 52537
    wb[317] = 16268
    wb[44] = 37034
    wb[35] = 2002
    la[225] = 733
    la[330] = 52317
    la[351] = 25798
    la[205] = 21122
    la[133] = 56565
    la[124] = 26156
    la[118] = 22716
    la[99] = 56522
    la[126] = 3315
    la[202] = 30878
    la[196] = 58993
    la[158] = 33248
    gs = 286
    for j = 30 to gs
        wa[j + 1] = j
        pw[j - 1] = ba[j + d]
        la[j + 1] = j
    end
    s = s ^ j
    i = 0
    while i < 252
        ba[loww(i + 2)] = ta[loww(i + d)].y
        if s > 30000
            break
        end
        i = i + 100
    end
    s = s ^ i
    gj = 0
    for gi = gj to 63
        s = s + 3
    end
    s = s ^ gi
    n = 319
    for gi = 255 to n
        if wa[gi + 2]
            wb[gi] = wa[gi + 2] - s
        end
        s = s + (ta[gi + d].y)
        if ba[gi + d] >= ta[gi + 1].y
            ta[gi - 1].y ^= 1
        end
    end
    s = s ^ gi
    j = 64
    while j < 82
        s = s + (ws[j])
        j = j + 100
    end
    s = s ^ j
    i = 65
    repeat
        s = s + 5
        s = s + 256
        s = s + 255
        i = i + 1
    until i >= 195
    s = s ^ i
    gj = 319
    j = gj
    repeat
        wb[j + 1] = j
        j = j - 1
    until j <= 64
    s = s ^ j
    gk = 65
    for c = 1 to gk
        ws[c + 1] = la[c + 2]
        s = s + 255
        s = s + high(ws[c + d])
    end
    s = s ^ c
    gs ^= s
end
