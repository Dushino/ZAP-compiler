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
    long j
    long k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 0
    k = 4
    n = 9
    s = 0
    b = 1
    c = 4
    d = 1
    bs[31] = 157
    la[16] = 141
    ba[27] = 18
    bb[35] = 47
    la[38] = 147
    wa[43] = 28032
    wa[309] = 37125
    wa[375] = 33670
    wa[374] = 9545
    wa[300] = 15369
    wa[140] = 47169
    wa[190] = 36468
    wa[258] = 22731
    wa[364] = 18207
    wa[4] = 25895
    wa[311] = 6450
    wa[215] = 1746
    wb[342] = 34078
    wb[21] = 15170
    wb[176] = 53321
    wb[339] = 1160
    wb[16] = 57908
    wb[333] = 43324
    wb[145] = 3877
    wb[153] = 41764
    wb[72] = 56888
    wb[3] = 10562
    wb[344] = 51288
    wb[45] = 17952
    la[386] = 33886
    la[107] = 54081
    la[57] = 57991
    la[335] = 7166
    la[237] = 27499
    la[323] = 13755
    la[158] = 23630
    la[42] = 30083
    la[1] = 33408
    la[288] = 25543
    la[12] = 13294
    la[189] = 23333
    k = 4294901947
    for i = 4294901760 to k step 64
        s = s + 1
        s = s + 3
        s = s + 5
    end
    s = s ^ i
    gi = 0
    repeat
        s = s + (ta[loww(gi)].y)
        wa[loww(gi)] ^= 255
        bs[loww(gi + d)] = ta[loww(gi + 1)].y
        gi = gi + 64
    until gi >= 88
    s = s ^ gi
    gb = 128
    for c = gb to 127 step -1
        pw[c] = 256
        bs[c + d] = bs[c + 1]
        (pw + (c))^ = 256
    end
    s = s ^ c
    k = 1164378417
    for i = 1164378117 to k
        s = s + 5
        s = s + 1
        s = s + 1
    end
    s = s ^ i
    gk = 189
    for c = 0 to gk step 3
        s = s + 3
        if s > 30000
            continue
        end
    end
    s = s ^ c
    for j = 0 to 130
        wb[loww(j + 2)] = wa[loww(j)] | bs[loww(j)]
        wa[loww(j)] = wa[loww(j)]
    end
    s = s ^ j
    c = 0
    while c < 64
        pw[c] = ws[c] + ws[c + d]
        s = s + 3
        c = c + 1
    end
    s = s ^ c
    for gi = 295 to 255 step -1
        if wa[loww(gi - 1)] >= wa[loww(gi)]
            la[loww(gi)] ^= 1
        end
        wb[loww(gi)] = 256
    end
    s = s ^ gi
    gs ^= s
end
