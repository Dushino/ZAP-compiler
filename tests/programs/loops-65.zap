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
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 0
    k = 9
    n = 9
    s = 0
    b = 0
    c = 9
    d = 4
    wa[24] = 221
    wa[8] = 216
    ws[22] = 150
    wa[34] = 104
    bb[6] = 9
    wa[369] = 35476
    wa[118] = 35796
    wa[63] = 57794
    wa[338] = 5421
    wa[44] = 29527
    wa[14] = 35778
    wa[322] = 47792
    wa[314] = 36516
    wa[72] = 33302
    wa[368] = 59972
    wa[206] = 52849
    wa[70] = 33452
    wb[360] = 51056
    wb[358] = 59844
    wb[225] = 32785
    wb[51] = 36486
    wb[40] = 38995
    wb[57] = 8857
    wb[213] = 38367
    wb[130] = 39377
    wb[169] = 43496
    wb[386] = 22561
    wb[219] = 59474
    wb[180] = 42297
    la[358] = 32752
    la[127] = 48037
    la[54] = 59608
    la[210] = 16044
    la[106] = 16361
    la[76] = 10229
    la[283] = 6796
    la[209] = 30081
    la[352] = 56617
    la[365] = 3997
    la[364] = 45979
    la[77] = 31593
    gk = 12
    gj = 0
    i = gj
    repeat
        if ss[loww(i)].y
            wa[loww(i)] = ss[loww(i)].y | s
        end
        i = i + 64
    until i >= gk
    s = s ^ i
    n = 100
    j = 5
    repeat
        s = s + high(ta[j + d].y)
        j = j + 64
    until j >= n
    s = s ^ j
    for j = 30 to 157
        wa[j + 2] = 4660
        if bs[j] >= la[j]
            wa[j] ^= 0
        end
    end
    s = s ^ j
    i = 1164378425
    while i > 1164378361
        s = s + (pw[loww(i + 2)])
        if la[loww(i)]
            wb[loww(i)] = la[loww(i)] + s
        end
        i = i - 1
    end
    s = s ^ i
    for j = 63 to 193
        wb[j] = 5
        if ba[j]
            wa[j] = ba[j] + s
        end
    end
    s = s ^ j
    gj = 62
    j = gj
    repeat
        s = s + 5
        wb[j] = la[j] & wa[j + 1]
        ta[j].x = 255
        j = j + 64
    until j >= 248
    s = s ^ j
    k = 131
    for i = 65 to k step 64
        s = s + 3
    end
    s = s ^ i
    for i = 124 to 61 step -1
        wb[loww(i + d)] ^= 5
    end
    s = s ^ i
    gs ^= s
end
