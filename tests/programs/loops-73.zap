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
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 9
    j = 4
    k = 1
    n = 0
    s = 4
    b = 4
    c = 9
    d = 9
    bs[49] = 191
    la[36] = 77
    bb[4] = 26
    wa[208] = 25945
    wa[130] = 51173
    wa[222] = 23895
    wa[159] = 10394
    wa[144] = 58897
    wa[108] = 37503
    wa[335] = 40656
    wa[265] = 28124
    wa[57] = 44110
    wa[336] = 25940
    wa[271] = 22015
    wa[97] = 38895
    wb[199] = 23639
    wb[353] = 48773
    wb[237] = 18019
    wb[185] = 50982
    wb[52] = 50111
    wb[295] = 1631
    wb[310] = 12855
    wb[150] = 3460
    wb[76] = 15569
    wb[238] = 2835
    wb[362] = 53658
    wb[10] = 10457
    la[277] = 48379
    la[12] = 54158
    la[108] = 40982
    la[272] = 46785
    la[385] = 14852
    la[371] = 31562
    la[223] = 38201
    la[190] = 12085
    la[133] = 59053
    la[173] = 57956
    la[248] = 26899
    la[111] = 51510
    i = 12
    while i > 4
        ws[loww(i + 1)] = ta[loww(i)].y ^ ta[loww(i)].y
        la[loww(i)] = pw[loww(i)]
        la[loww(i)] |= 4660
        i = i - 1
    end
    s = s ^ i
    i = 313
    while i > 63
        if ta[loww(i + 2)].y
            la[loww(i + 1)] = ta[loww(i + 2)].y ^ s
        end
        i = i - 1
    end
    s = s ^ i
    gs = 1164378149
    for i = 1164378112 to gs step 64
        wb[loww(i)] = i
    end
    s = s ^ i
    gk = 190
    for c = 65 to gk step 2
        bs[c] = 0
        s = s + (bs[c])
    end
    s = s ^ c
    gs = 205
    for i = 126 to gs step 2
        pw[loww(i)] = 0
    end
    s = s ^ i
    gk = 130
    for gi = 0 to gk
        s = s + high(wa[loww(gi + d)])
        s = s + (ba[loww(gi)])
        if s > 1000
            break
        end
    end
    s = s ^ gi
    for gi = 0 to 4 step 100
        s = s + (wb[loww(gi + 1)])
    end
    s = s ^ gi
    gs = 65785
    i = 65849
    while i > gs
        s = s + 256
        i = i - 1
    end
    s = s ^ i
    gs ^= s
end
