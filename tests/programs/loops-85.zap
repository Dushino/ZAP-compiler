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
    long i
    long j
    word k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 9
    j = 9
    k = 0
    n = 4
    s = 9
    b = 0
    c = 9
    d = 4
    ba[13] = 200
    bb[25] = 224
    bb[43] = 147
    wa[9] = 57
    bs[5] = 152
    ba[42] = 95
    wa[366] = 31330
    wa[37] = 58021
    wa[157] = 22361
    wa[347] = 23697
    wa[251] = 20029
    wa[58] = 14772
    wa[302] = 50274
    wa[220] = 50730
    wa[108] = 11166
    wa[221] = 34447
    wa[31] = 15482
    wa[228] = 29804
    wb[52] = 47829
    wb[330] = 49787
    wb[221] = 57320
    wb[33] = 40803
    wb[96] = 49817
    wb[32] = 35921
    wb[236] = 23887
    wb[183] = 55431
    wb[184] = 35703
    wb[382] = 14379
    wb[258] = 3955
    wb[111] = 25405
    la[185] = 9821
    la[264] = 3618
    la[212] = 23791
    la[160] = 51592
    la[294] = 25512
    la[383] = 21110
    la[151] = 22647
    la[175] = 32412
    la[22] = 17928
    la[38] = 22593
    la[229] = 59021
    la[245] = 5958
    gj = 62
    for i = gj to 317
        if la[loww(i + 1)]
            la[loww(i + 1)] = la[loww(i + 1)] - s
        end
        ba[loww(i)] = ta[loww(i + d)].x + ta[loww(i + 1)].y
        ta[loww(i + 2)].x &= 7
    end
    s = s ^ i
    gk = 128
    gb = 63
    for c = gb to gk
        s = s + 1
    end
    s = s ^ c
    gk = 124
    i = 140
    while i > gk
        la[loww(i)] = ta[loww(i + d)].x + ta[loww(i)].y
        if bs[loww(i)] >= wa[loww(i)]
            wa[loww(i)] ^= 256
        end
        if s > 1000
            break
        end
        i = i - 2
    end
    s = s ^ i
    gj = 5
    for gi = gj to 133
        s = s + 4660
    end
    s = s ^ gi
    gk = 61
    gb = 189
    for c = gb to gk step -2
        bs[c] = c
        wa[c] = 4660
    end
    s = s ^ c
    gb = 127
    b = gb
    repeat
        bs[b] = b
        b = b + 100
    until b >= 175
    s = s ^ b
    gj = 4294901948
    for i = gj to 4294901885 step -1
        s = s + 255
    end
    s = s ^ i
    for gi = 262 to 63 step -2
        (pw + (gi + d))^ = 4660
        la[gi] = gi
        if wb[gi]
            ba[gi + d] = wb[gi] ^ s
        end
    end
    s = s ^ gi
    gs ^= s
end
