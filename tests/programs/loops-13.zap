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
    long k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 1
    j = 4
    k = 9
    n = 4
    s = 1
    b = 4
    c = 4
    d = 0
    bs[28] = 54
    ba[48] = 114
    la[19] = 153
    bb[35] = 96
    bs[4] = 31
    wa[114] = 33666
    wa[161] = 44723
    wa[69] = 31006
    wa[6] = 764
    wa[35] = 14707
    wa[178] = 1443
    wa[223] = 34998
    wa[368] = 8399
    wa[117] = 32409
    wa[362] = 16713
    wa[16] = 57653
    wa[184] = 38197
    wb[310] = 30486
    wb[299] = 46728
    wb[284] = 49161
    wb[102] = 4620
    wb[83] = 21257
    wb[224] = 59471
    wb[245] = 20284
    wb[45] = 24928
    wb[183] = 43761
    wb[129] = 5711
    wb[320] = 22769
    wb[218] = 52581
    la[383] = 16968
    la[243] = 51816
    la[78] = 15579
    la[31] = 36080
    la[192] = 22205
    la[112] = 35842
    la[174] = 14112
    la[278] = 35144
    la[376] = 7939
    la[377] = 28322
    la[143] = 44473
    la[335] = 50833
    for c = 157 to 29 step -1
        (pw + (c))^ = 4660
    end
    s = s ^ c
    b = 30
    while b < 157
        (pw + (b))^ = bs[b]
        bs[b] |= 4660
        b = b + 64
    end
    s = s ^ b
    gj = 63
    for i = gj to 361 step 3
        if wa[loww(i)]
            wa[loww(i)] = wa[loww(i)] - s
        end
    end
    s = s ^ i
    gk = 125
    gb = 188
    for c = gb to gk step -1
        if wb[c - 1] >= bs[c]
            ta[c + d].y ^= 256
        end
        s = s + (bs[c])
    end
    s = s ^ c
    gb = 1
    c = gb
    while c < 49
        ts[c + d].y = ba[c + d]
        if ss[c + 2].y
            ss[c + 1].y = ss[c + 2].y + s
        end
        c = c + 64
    end
    s = s ^ c
    for j = 44 to 29 step -1
        s = s + 256
    end
    s = s ^ j
    for j = 65 to 166 step 100
        (pw + (j + 1))^ = bs[j + 2] + bs[j]
        s = s + 255
        bs[j + d] = ta[j - 1].y ^ bs[j - 1]
    end
    s = s ^ j
    gk = 130
    b = 0
    while b < gk
        s = s + ta[b + 2].x
        b = b + 1
    end
    s = s ^ b
    gs ^= s
end
