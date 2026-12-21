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
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 1
    j = 4
    k = 9
    n = 4
    s = 9
    b = 0
    c = 9
    d = 1
    bb[31] = 141
    wb[25] = 139
    wb[0] = 35
    bs[31] = 223
    bs[30] = 129
    wa[109] = 38668
    wa[278] = 5683
    wa[357] = 21390
    wa[79] = 47871
    wa[176] = 46960
    wa[29] = 55097
    wa[148] = 28432
    wa[36] = 45878
    wa[306] = 12634
    wa[352] = 38108
    wa[74] = 44256
    wa[156] = 48162
    wb[3] = 13414
    wb[281] = 17702
    wb[15] = 49228
    wb[76] = 3660
    wb[216] = 32247
    wb[25] = 55504
    wb[119] = 7142
    wb[333] = 53982
    wb[351] = 49247
    wb[296] = 34666
    wb[142] = 38489
    wb[195] = 29142
    la[378] = 27900
    la[133] = 51897
    la[377] = 31278
    la[200] = 19631
    la[373] = 38311
    la[236] = 9380
    la[387] = 30094
    la[54] = 58065
    la[270] = 47776
    la[47] = 11676
    la[163] = 37083
    la[358] = 54218
    i = 62
    while i < 190
        ta[loww(i)].x = wa[loww(i + d)]
        i = i + 1
    end
    s = s ^ i
    i = 261
    while i > 3
        ta[loww(i - 1)].x = wb[loww(i + d)] & wa[loww(i - 1)]
        if s > 1000
            break
        end
        i = i - 2
    end
    s = s ^ i
    for i = 5 to 68
        s = s + 4660
        pw[loww(i)] = sa[loww(i - 1)].y + ta[loww(i + 2)].y
        if ba[loww(i - 1)]
            ws[loww(i + 2)] = ba[loww(i - 1)] & s
        end
    end
    s = s ^ i
    gs = 194
    for j = 64 to gs
        la[loww(j)] = ta[loww(j + 2)].y | la[loww(j)]
        ba[loww(j)] ^= 1
        s = s + 256
    end
    s = s ^ j
    gk = 62
    for c = 190 to gk step -1
        wa[c] -= 4660
    end
    s = s ^ c
    n = 65755
    for gi = 65566 to n step 100
        s = s + 3
    end
    s = s ^ gi
    gs = 321
    for j = 65 to gs
        wb[loww(j)] = wb[loww(j)] + wb[loww(j + 2)]
        if s > 30000
            break
        end
    end
    s = s ^ j
    gs = 255
    gj = 258
    i = gj
    repeat
        s = s + 5
        s = s + 3
        s = s + 3
        i = i - 1
    until i <= gs
    s = s ^ i
    gs ^= s
end
