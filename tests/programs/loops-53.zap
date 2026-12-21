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
    long k
    word n
    word s
    byte b, c, d
    base = @ba
    pi = @i
    i = 4
    j = 9
    k = 4
    n = 0
    s = 4
    b = 9
    c = 4
    d = 4
    ws[5] = 189
    bs[37] = 200
    la[23] = 26
    bb[0] = 184
    ba[39] = 107
    la[36] = 145
    wa[124] = 26399
    wa[6] = 23224
    wa[342] = 58767
    wa[4] = 4327
    wa[336] = 38893
    wa[82] = 3878
    wa[294] = 50828
    wa[359] = 32288
    wa[381] = 4347
    wa[350] = 37686
    wa[193] = 15024
    wa[236] = 5339
    wb[168] = 54897
    wb[203] = 16862
    wb[384] = 51273
    wb[93] = 25533
    wb[148] = 8953
    wb[387] = 57633
    wb[299] = 21640
    wb[284] = 44475
    wb[365] = 19793
    wb[62] = 51913
    wb[206] = 23030
    wb[314] = 5297
    la[193] = 1583
    la[21] = 31796
    la[216] = 5585
    la[1] = 2763
    la[13] = 53831
    la[114] = 15910
    la[186] = 39447
    la[238] = 20860
    la[253] = 1530
    la[126] = 45861
    la[181] = 46462
    la[271] = 39231
    gk = 29
    for b = 0 to gk step 2
        ws[b + d] |= 7
        s = s + high(ws[b])
    end
    s = s ^ b
    gj = 65855
    i = gj
    repeat
        if wb[loww(i + 2)]
            la[loww(i - 1)] = wb[loww(i + 2)] + s
        end
        wb[loww(i + d)] = wb[loww(i)] + wb[loww(i)]
        i = i - 1
    until i <= 65791
    s = s ^ i
    i = 155
    while i > 125
        bs[loww(i + 2)] = 1
        i = i - 2
    end
    s = s ^ i
    c = 32
    while c > 29
        wa[c] = bs[c + 2] + bs[c + 2]
        c = c - 1
    end
    s = s ^ c
    gk = 138
    j = 128
    repeat
        wa[loww(j + d)] = wb[loww(j)] + ba[loww(j)]
        s = s + high(wa[loww(j + 1)])
        la[loww(j + 2)] = wb[loww(j + 1)]
        j = j + 100
    until j >= gk
    s = s ^ j
    gj = 251
    for i = gj to 249 step -1
        ta[loww(i + 1)].y = 1
    end
    s = s ^ i
    for i = 65 to 67 step 2
        s = s + high(la[loww(i)])
        pw[loww(i + 1)] = ws[loww(i)]
    end
    s = s ^ i
    gk = 63
    gb = 143
    c = gb
    while c > gk
        bs[c] = 255
        c = c - 2
    end
    s = s ^ c
    gs ^= s
end
