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
    word i
    long j
    long k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 1
    k = 0
    n = 9
    s = 0
    b = 1
    c = 4
    d = 9
    wb[23] = 92
    wa[14] = 208
    la[2] = 81
    wa[1] = 29
    wa[350] = 53867
    wa[50] = 52945
    wa[382] = 24011
    wa[189] = 89
    wa[281] = 2612
    wa[237] = 25153
    wa[138] = 37059
    wa[330] = 12754
    wa[172] = 20447
    wa[85] = 59150
    wa[209] = 53561
    wa[295] = 18276
    wb[176] = 9131
    wb[1] = 39100
    wb[306] = 24483
    wb[321] = 35824
    wb[55] = 43054
    wb[94] = 24605
    wb[18] = 49679
    wb[31] = 36556
    wb[71] = 10063
    wb[74] = 26978
    wb[264] = 36079
    wb[137] = 59210
    la[4] = 42099
    la[15] = 16250
    la[196] = 25049
    la[328] = 47609
    la[109] = 48464
    la[199] = 30648
    la[65] = 24370
    la[32] = 45867
    la[385] = 40099
    la[323] = 29241
    la[387] = 34732
    la[331] = 56833
    b = 1
    while b < 65
        s = s + 255
        ta[b + 2].y = bs[b + 2] - sa[b].y
        bs[b + 1] = bs[b - 1]
        b = b + 1
    end
    s = s ^ b
    gj = 62
    i = gj
    repeat
        ta[i].y = i
        i = i + 1
    until i >= 319
    s = s ^ i
    for j = 1164378238 to 1164378245 step 3
        la[loww(j)] ^= 255
    end
    s = s ^ j
    for i = 192 to 127 step -1
        s = s + (wb[i + d])
        s = s + (wa[i + 1])
    end
    s = s ^ i
    gi = 157
    repeat
        ta[gi + 2].y = ba[gi]
        wa[gi] = la[gi] ^ ta[gi + 2].y
        bs[gi] += 256
        gi = gi - 2
    until gi <= 128
    s = s ^ gi
    for i = 5 to 6 step 2
        if ts[i + d].x >= wb[i]
            ts[i].y ^= 5
        end
        s = s + 1
    end
    s = s ^ i
    b = 0
    while b < 63
        ws[b] ^= 7
        ws[b] = b
        b = b + 1
    end
    s = s ^ b
    c = 63
    while c > 62
        pw[c] = ws[c + 1] ^ bs[c]
        c = c - 2
    end
    s = s ^ c
    gs ^= s
end
