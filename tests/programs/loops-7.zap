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
    word j
    word k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 1
    j = 1
    k = 4
    n = 4
    s = 1
    b = 4
    c = 4
    d = 4
    wa[15] = 23
    wb[5] = 16
    bs[35] = 103
    la[47] = 226
    ws[36] = 9
    wa[3] = 121
    ws[38] = 21
    la[10] = 135
    wa[220] = 24270
    wa[54] = 37534
    wa[194] = 3867
    wa[24] = 41404
    wa[347] = 19771
    wa[215] = 42898
    wa[208] = 32231
    wa[358] = 32012
    wa[111] = 10743
    wa[159] = 10143
    wa[294] = 38702
    wa[180] = 39954
    wb[332] = 3729
    wb[203] = 53449
    wb[93] = 28588
    wb[283] = 58733
    wb[76] = 42189
    wb[213] = 17504
    wb[221] = 45713
    wb[10] = 12770
    wb[230] = 38608
    wb[199] = 13714
    wb[1] = 35071
    wb[281] = 41670
    la[75] = 13082
    la[338] = 11032
    la[334] = 31605
    la[6] = 51331
    la[374] = 22593
    la[38] = 41907
    la[388] = 306
    la[204] = 2339
    la[116] = 28253
    la[147] = 53316
    la[194] = 40150
    la[196] = 27461
    i = 253
    repeat
        ta[loww(i)].x = la[loww(i + 2)] | wa[loww(i + d)]
        s = s + 1
        wb[loww(i + 1)] = 1
        i = i - 1
    until i <= 126
    s = s ^ i
    gi = 4294901822
    while gi < 4294901951
        s = s + 3
        gi = gi + 1
    end
    s = s ^ gi
    i = 1
    repeat
        bs[loww(i - 1)] += 1
        if ba[loww(i + 2)] >= wa[loww(i)]
            wa[loww(i)] ^= 0
        end
        i = i + 1
    until i >= 131
    s = s ^ i
    gk = 136
    gj = 128
    gi = gj
    while gi < gk
        wb[loww(gi - 1)] += 255
        wb[loww(gi)] = ta[loww(gi)].y + wa[loww(gi)]
        wb[loww(gi + d)] -= 256
        gi = gi + 1
    end
    s = s ^ gi
    for i = 1 to 3
        ws[loww(i + 2)] = ts[loww(i + d)].y
        ba[loww(i + d)] = wa[loww(i)]
        if ta[loww(i + 1)].y
            bs[loww(i)] = ta[loww(i + 1)].y | s
        end
    end
    s = s ^ i
    j = 0
    repeat
        s = s + (wa[j])
        j = j + 1
    until j >= 300
    s = s ^ j
    for i = 64 to 320
        s = s + 4660
    end
    s = s ^ i
    for i = 63 to 141 step 64
        s = s + high(wa[loww(i)])
        wb[loww(i - 1)] = 4660
    end
    s = s ^ i
    gs ^= s
end
