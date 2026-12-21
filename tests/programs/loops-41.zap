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
    long j
    word k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 4
    k = 0
    n = 4
    s = 4
    b = 1
    c = 9
    d = 4
    ws[21] = 227
    ba[41] = 200
    ws[47] = 173
    wa[1] = 250
    la[48] = 248
    la[43] = 145
    bb[14] = 90
    wa[23] = 143
    wa[278] = 2500
    wa[62] = 1434
    wa[322] = 51150
    wa[296] = 26055
    wa[127] = 52622
    wa[218] = 26273
    wa[30] = 332
    wa[363] = 2468
    wa[330] = 10766
    wa[119] = 7204
    wa[368] = 48133
    wa[255] = 18190
    wb[175] = 43963
    wb[8] = 43583
    wb[217] = 28338
    wb[126] = 11683
    wb[147] = 36392
    wb[74] = 14366
    wb[81] = 17834
    wb[101] = 7547
    wb[325] = 10552
    wb[276] = 25293
    wb[362] = 10118
    wb[7] = 53987
    la[146] = 12442
    la[43] = 55925
    la[171] = 30232
    la[202] = 3950
    la[287] = 13087
    la[343] = 34673
    la[370] = 37336
    la[88] = 59341
    la[17] = 40237
    la[350] = 10455
    la[233] = 45927
    la[21] = 50185
    for i = 127 to 227
        if la[loww(i + d)]
            wb[loww(i + d)] = la[loww(i + d)] - s
        end
        if ta[loww(i)].y >= ba[loww(i + d)]
            wb[loww(i + d)] ^= 1
        end
    end
    s = s ^ i
    for i = 77 to 62 step -1
        s = s + 3
    end
    s = s ^ i
    for i = 4294901889 to 4294901904
        s = s + 4660
    end
    s = s ^ i
    gk = 253
    for j = 64 to gk step 3
        ta[loww(j)].y = (pw + (loww(j - 1)))^ | wb[loww(j + d)]
    end
    s = s ^ j
    for j = 4294901760 to 4294901761
        if ws[loww(j + 1)] >= ba[loww(j)]
            wa[loww(j)] ^= 5
        end
    end
    s = s ^ j
    n = 381
    gj = 126
    for i = gj to n
        ta[loww(i)].y &= 255
        s = s + high((pw + (loww(i - 1)))^)
        wb[loww(i + d)] = wb[loww(i + 2)]
    end
    s = s ^ i
    gs = 212
    for gi = 128 to gs step 64
        wa[gi] = wb[gi] | wa[gi + 2]
        s = s + high(wb[gi + 2])
        s = s + 4660
    end
    s = s ^ gi
    for j = 127 to 126 step -1
        s = s + 255
    end
    s = s ^ j
    gs ^= s
end
