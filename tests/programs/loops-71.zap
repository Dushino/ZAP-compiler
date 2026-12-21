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
    word i
    word j
    long k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 4
    k = 4
    n = 0
    s = 9
    b = 0
    c = 1
    d = 0
    wb[46] = 214
    la[32] = 37
    bs[22] = 114
    wa[2] = 43550
    wa[20] = 30122
    wa[380] = 31455
    wa[184] = 49010
    wa[181] = 38346
    wa[112] = 26239
    wa[55] = 13299
    wa[208] = 10587
    wa[382] = 20726
    wa[229] = 50987
    wa[29] = 2594
    wa[267] = 18119
    wb[265] = 33702
    wb[169] = 15015
    wb[94] = 34842
    wb[57] = 16417
    wb[152] = 16175
    wb[255] = 45752
    wb[330] = 45851
    wb[214] = 58269
    wb[236] = 41743
    wb[258] = 13149
    wb[80] = 15443
    wb[115] = 23134
    la[273] = 21889
    la[342] = 33223
    la[341] = 32473
    la[358] = 17271
    la[89] = 30096
    la[153] = 1910
    la[315] = 4158
    la[103] = 8709
    la[117] = 11203
    la[231] = 21199
    la[163] = 22152
    la[266] = 51227
    gk = 132
    gb = 5
    for b = gb to gk
        s = s + bs[b]
        s = s + high(la[b + 1])
    end
    s = s ^ b
    i = 63
    while i < 128
        s = s + high(wa[i + d])
        i = i + 1
    end
    s = s ^ i
    for i = 126 to 319 step 100
        ba[i] += 256
    end
    s = s ^ i
    gk = 142
    c = 127
    while c < gk
        bs[c - 1] = bs[c] & bs[c]
        bs[c + 2] = 0
        bs[c] = 0
        c = c + 1
    end
    s = s ^ c
    b = 63
    while b < 78
        s = s + 1
        if bs[b]
            bs[b + d] = bs[b] | s
        end
        ws[b] ^= 7
        b = b + 1
    end
    s = s ^ b
    for gi = 65664 to 65793 step 2
        (pw + (loww(gi + d)))^ = wb[loww(gi + 2)] | wb[loww(gi)]
        ta[loww(gi)].x = gi
        if s > 30000
            break
        end
    end
    s = s ^ gi
    gs = 62
    for i = 262 to gs step -1
        s = s + 4660
        s = s + 255
        s = s + 5
    end
    s = s ^ i
    b = 63
    repeat
        s = s + 1
        bs[b] += 4660
        b = b + 100
    until b >= 135
    s = s ^ b
    gs ^= s
end
