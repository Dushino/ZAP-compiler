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
    pi = @i
    i = 0
    j = 4
    k = 9
    n = 4
    s = 0
    b = 0
    c = 9
    d = 4
    wb[30] = 40
    wb[40] = 9
    wa[45] = 216
    wa[20] = 183
    ba[6] = 146
    bs[43] = 117
    wa[379] = 38658
    wa[224] = 51219
    wa[137] = 49808
    wa[47] = 18565
    wa[226] = 13421
    wa[262] = 41133
    wa[342] = 44946
    wa[389] = 40703
    wa[9] = 6080
    wa[319] = 39862
    wa[371] = 15408
    wa[145] = 36655
    wb[107] = 55240
    wb[278] = 10577
    wb[30] = 13777
    wb[366] = 39292
    wb[313] = 46949
    wb[28] = 49024
    wb[3] = 56474
    wb[271] = 41798
    wb[297] = 30711
    wb[104] = 56781
    wb[229] = 30690
    wb[196] = 34700
    la[317] = 38324
    la[356] = 27703
    la[92] = 25948
    la[115] = 55470
    la[192] = 48056
    la[353] = 37121
    la[286] = 38780
    la[345] = 16940
    la[219] = 22058
    la[162] = 40205
    la[264] = 2529
    la[302] = 21811
    b = 67
    repeat
        ws[b] = 5
        s = s + high(ws[b])
        b = b - 2
    until b <= 62
    s = s ^ b
    gs = 1164378362
    for j = 1164378112 to gs
        s = s + 255
    end
    s = s ^ j
    gs = 4294902009
    gi = 4294902072
    while gi > gs
        s = s + 5
        if s > 30000
            break
        end
        gi = gi - 1
    end
    s = s ^ gi
    k = 1164378426
    gi = 1164378176
    while gi < k
        wa[loww(gi)] = ba[loww(gi)]
        gi = gi + 1
    end
    s = s ^ gi
    for c = 1 to 128
        ta[c + 2].y = 255
        s = s + (ta[c].y)
        if bs[c]
            bs[c + 2] = bs[c] ^ s
        end
    end
    s = s ^ c
    k = 4294901960
    gi = 4294901765
    repeat
        s = s + 256
        s = s + 1
        s = s + 4660
        gi = gi + 100
    until gi >= k
    s = s ^ gi
    gk = 250
    c = 0
    repeat
        s = s + 256
        c = c + 1
    until c >= gk
    s = s ^ c
    for i = 127 to 227
        wa[loww(i + 2)] += 1
        ta[loww(i + d)].y += 7
    end
    s = s ^ i
    gs ^= s
end
