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
    word j
    word k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @i
    i = 9
    j = 4
    k = 0
    n = 1
    s = 4
    b = 1
    c = 4
    d = 1
    bb[12] = 229
    bs[23] = 161
    wa[13] = 104
    wa[35] = 71
    wa[192] = 12625
    wa[82] = 10946
    wa[332] = 55128
    wa[326] = 1713
    wa[63] = 59886
    wa[92] = 43628
    wa[2] = 15547
    wa[308] = 29373
    wa[202] = 52390
    wa[75] = 41799
    wa[289] = 59136
    wa[83] = 25406
    wb[64] = 45205
    wb[319] = 38691
    wb[283] = 22199
    wb[387] = 34615
    wb[26] = 44684
    wb[311] = 22497
    wb[126] = 35552
    wb[367] = 55979
    wb[316] = 23790
    wb[259] = 31691
    wb[365] = 26329
    wb[148] = 49906
    la[31] = 59093
    la[51] = 38187
    la[153] = 16660
    la[333] = 9647
    la[222] = 3816
    la[129] = 44301
    la[122] = 38362
    la[361] = 56449
    la[365] = 21415
    la[223] = 10795
    la[262] = 3578
    la[252] = 49407
    for i = 260 to 61 step -2
        ba[loww(i)] += 4660
    end
    s = s ^ i
    gj = 6
    for gi = gj to 4 step -1
        s = s + 255
    end
    s = s ^ gi
    gk = 127
    for j = 1 to gk step 2
        s = s + 1
        if s > 1000
            break
        end
    end
    s = s ^ j
    gj = 129
    i = gj
    repeat
        s = s + 255
        i = i + 100
    until i >= 323
    s = s ^ i
    gj = 320
    i = gj
    repeat
        s = s + 255
        i = i - 1
    until i <= 255
    s = s ^ i
    gk = 200
    gb = 0
    for b = gb to gk
        s = s + high(wb[b])
        if wa[b + 2] >= ba[b + d]
            ta[b + 2].y ^= 5
        end
    end
    s = s ^ b
    for c = 126 to 190
        bs[c - 1] = c
    end
    s = s ^ c
    for b = 7 to 4 step -2
        s = s + (la[b - 1])
        ws[b + d] = b
    end
    s = s ^ b
    gs ^= s
end
