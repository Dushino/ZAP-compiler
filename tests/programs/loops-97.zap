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
    j = 0
    k = 0
    n = 9
    s = 1
    b = 0
    c = 4
    d = 1
    ws[18] = 230
    bs[47] = 60
    bb[47] = 156
    bb[29] = 186
    ba[36] = 62
    wa[26] = 18
    wa[379] = 32269
    wa[358] = 33555
    wa[301] = 47487
    wa[218] = 30232
    wa[323] = 36282
    wa[272] = 17197
    wa[264] = 46170
    wa[338] = 39909
    wa[190] = 1480
    wa[158] = 9529
    wa[336] = 30622
    wa[102] = 43767
    wb[72] = 14301
    wb[376] = 12863
    wb[22] = 50666
    wb[83] = 54534
    wb[38] = 51534
    wb[314] = 14273
    wb[253] = 43492
    wb[35] = 44003
    wb[273] = 51180
    wb[59] = 672
    wb[49] = 17368
    wb[347] = 32029
    la[219] = 49830
    la[379] = 46098
    la[225] = 22534
    la[129] = 20473
    la[151] = 20713
    la[256] = 44765
    la[195] = 22367
    la[322] = 41532
    la[90] = 38152
    la[47] = 35683
    la[98] = 24465
    la[361] = 43547
    for gi = 68 to 4 step -1
        if bs[gi] >= wb[gi + d]
            ba[gi] ^= 256
        end
    end
    s = s ^ gi
    gk = 70
    for c = 5 to gk
        s = s + 256
        s = s + 4660
        s = s + 255
    end
    s = s ^ c
    gj = 65
    i = gj
    while i > 64
        pw[loww(i)] = bs[loww(i)]
        s = s + high(wa[loww(i + d)])
        i = i - 1
    end
    s = s ^ i
    gk = 127
    gj = 255
    i = gj
    while i > gk
        la[loww(i)] += 7
        ta[loww(i)].x = ta[loww(i)].y + ta[loww(i + d)].y
        i = i - 1
    end
    s = s ^ i
    for c = 64 to 63 step -1
        ws[c] = bs[c]
        ws[c + 2] = bs[c + 2]
        pw[c] = ta[c].y & ws[c + d]
        if s > 30000
            continue
        end
    end
    s = s ^ c
    for b = 65 to 67
        ws[b] = b
    end
    s = s ^ b
    b = 64
    while b < 72
        s = s + 255
        b = b + 1
    end
    s = s ^ b
    for i = 65536 to 65736
        wa[loww(i + 1)] = 256
        wb[loww(i)] ^= 1
        ba[loww(i + d)] = 52
    end
    s = s ^ i
    gs ^= s
end
