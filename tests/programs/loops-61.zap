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
    word i
    long j
    word k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 9
    j = 0
    k = 1
    n = 0
    s = 4
    b = 4
    c = 4
    d = 1
    bb[38] = 187
    bb[5] = 68
    wa[13] = 81
    bb[12] = 54
    wa[165] = 48290
    wa[43] = 20313
    wa[221] = 46937
    wa[327] = 3431
    wa[189] = 50480
    wa[37] = 3141
    wa[121] = 51509
    wa[146] = 7653
    wa[370] = 22850
    wa[172] = 33804
    wa[212] = 48850
    wa[76] = 49923
    wb[303] = 40512
    wb[274] = 45037
    wb[322] = 18439
    wb[114] = 46162
    wb[226] = 12195
    wb[71] = 19146
    wb[210] = 50119
    wb[297] = 44914
    wb[218] = 19598
    wb[255] = 13695
    wb[43] = 20655
    wb[382] = 23101
    la[313] = 29514
    la[387] = 29246
    la[218] = 58502
    la[368] = 21187
    la[355] = 27562
    la[49] = 19554
    la[104] = 47791
    la[324] = 19006
    la[157] = 37960
    la[339] = 27960
    la[184] = 44975
    la[303] = 17550
    for j = 30 to 32
        s = s + 5
        if s > 30000
            continue
        end
    end
    s = s ^ j
    gj = 62
    for i = gj to 61 step -1
        wa[i + 1] = sa[i].y
    end
    s = s ^ i
    gk = 87
    c = 0
    while c < gk
        s = s + 256
        s = s + 1
        c = c + 100
    end
    s = s ^ c
    gk = 235
    gj = 128
    gi = gj
    while gi < gk
        wa[gi - 1] |= 5
        if wb[gi]
            wa[gi] = wb[gi] + s
        end
        gi = gi + 100
    end
    s = s ^ gi
    for i = 325 to 125 step -1
        wa[i + 2] = 255
    end
    s = s ^ i
    gj = 63
    for gi = gj to 126
        bs[gi + d] = bs[gi - 1]
        wa[gi + 2] += 4660
    end
    s = s ^ gi
    gk = 7
    c = 5
    while c < gk
        s = s + 5
        s = s + 256
        c = c + 1
    end
    s = s ^ c
    c = 64
    repeat
        s = s + bs[c + 1]
        c = c + 1
    until c >= 128
    s = s ^ c
    gs ^= s
end
