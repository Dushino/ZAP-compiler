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
    word k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @i
    i = 4
    j = 4
    k = 9
    n = 9
    s = 0
    b = 4
    c = 9
    d = 9
    la[40] = 126
    bs[6] = 151
    la[14] = 107
    ba[39] = 145
    wb[45] = 35
    wa[371] = 8416
    wa[197] = 6892
    wa[353] = 32264
    wa[55] = 32770
    wa[18] = 48352
    wa[178] = 52377
    wa[256] = 43293
    wa[123] = 29721
    wa[240] = 51785
    wa[382] = 32346
    wa[138] = 59753
    wa[5] = 9484
    wb[143] = 18595
    wb[369] = 2330
    wb[92] = 46797
    wb[271] = 21845
    wb[363] = 21192
    wb[267] = 10555
    wb[57] = 48336
    wb[85] = 6561
    wb[268] = 51129
    wb[59] = 44475
    wb[260] = 33142
    wb[74] = 58999
    la[12] = 54482
    la[179] = 26889
    la[352] = 20479
    la[158] = 47924
    la[335] = 21834
    la[126] = 24932
    la[300] = 43673
    la[186] = 29638
    la[192] = 32318
    la[62] = 37932
    la[59] = 31958
    la[234] = 32554
    gs = 68
    gj = 63
    for gi = gj to gs step 3
        s = s + 255
    end
    s = s ^ gi
    gk = 192
    c = 128
    while c < gk
        s = s + 3
        s = s + 5
        c = c + 1
    end
    s = s ^ c
    for c = 6 to 4 step -1
        s = s + 5
        s = s + 3
    end
    s = s ^ c
    gj = 0
    for gi = gj to 195 step 3
        ta[gi + 1].x += 256
    end
    s = s ^ gi
    b = 64
    while b < 66
        wb[b + 1] += 4660
        b = b + 1
    end
    s = s ^ b
    gj = 5
    i = gj
    while i < 205
        ta[loww(i)].y = wa[loww(i)]
        i = i + 1
    end
    s = s ^ i
    for b = 127 to 192
        wa[b] = 256
        pw[b] = 4660
        la[b + 1] = ba[b + 2] - ba[b]
    end
    s = s ^ b
    for c = 163 to 63 step -1
        bs[c + d] = bs[c - 1]
        bs[c + 1] = c
    end
    s = s ^ c
    gs ^= s
end
