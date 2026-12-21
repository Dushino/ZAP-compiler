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
    word i
    long j
    long k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 9
    k = 0
    n = 9
    s = 1
    b = 0
    c = 4
    d = 9
    la[30] = 126
    la[8] = 65
    bb[8] = 229
    wa[36] = 76
    wb[32] = 153
    wa[212] = 56153
    wa[103] = 5025
    wa[291] = 31881
    wa[6] = 18437
    wa[366] = 47691
    wa[257] = 53855
    wa[346] = 17062
    wa[53] = 14165
    wa[138] = 16414
    wa[135] = 13779
    wa[30] = 7071
    wa[84] = 28550
    wb[95] = 16182
    wb[178] = 5471
    wb[187] = 57041
    wb[127] = 28005
    wb[293] = 35967
    wb[273] = 22968
    wb[40] = 31940
    wb[315] = 40994
    wb[354] = 404
    wb[100] = 6260
    wb[64] = 6947
    wb[274] = 59285
    la[211] = 43692
    la[364] = 26494
    la[291] = 1450
    la[278] = 3321
    la[119] = 19481
    la[266] = 3265
    la[366] = 38884
    la[388] = 21111
    la[234] = 49160
    la[173] = 28911
    la[78] = 31191
    la[75] = 40145
    n = 315
    gj = 65
    i = gj
    repeat
        s = s + (ba[i - 1])
        ta[i + d].x = i
        la[i + 2] = la[i + 2]
        i = i + 1
    until i >= n
    s = s ^ i
    gj = 62
    for j = gj to 190
        s = s + 256
        s = s + 5
    end
    s = s ^ j
    gj = 129
    for gi = gj to 244 step 100
        s = s + high(wa[gi + 1])
        ba[gi] = ta[gi + d].y
        ta[gi].x = 5
    end
    s = s ^ gi
    gk = 100
    for c = 0 to gk
        bs[c] = bs[c]
        bs[c + 2] = 0
    end
    s = s ^ c
    gk = 166
    for c = 126 to gk
        bs[c] = bs[c + d] & bs[c + 2]
    end
    s = s ^ c
    c = 66
    while c > 60
        bs[c - 1] = c
        c = c - 2
    end
    s = s ^ c
    for b = 1 to 9
        ws[b + 2] += 255
        ss[b + d].y = 255
        sa[b].y = 255
    end
    s = s ^ b
    n = 130
    j = 0
    while j < n
        s = s + 256
        s = s + 1
        s = s + 3
        j = j + 1
    end
    s = s ^ j
    gs ^= s
end
