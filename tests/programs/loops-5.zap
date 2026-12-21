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
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 0
    k = 1
    n = 4
    s = 1
    b = 9
    c = 4
    d = 0
    bs[28] = 160
    bs[23] = 35
    wa[7] = 217
    wa[97] = 498
    wa[189] = 9566
    wa[273] = 50285
    wa[83] = 55364
    wa[191] = 58337
    wa[187] = 30644
    wa[171] = 32568
    wa[227] = 47277
    wa[93] = 11951
    wa[268] = 57842
    wa[41] = 50659
    wa[310] = 39310
    wb[244] = 34505
    wb[339] = 56784
    wb[230] = 48235
    wb[282] = 18160
    wb[201] = 42378
    wb[90] = 44387
    wb[331] = 54970
    wb[293] = 39951
    wb[277] = 39503
    wb[231] = 3977
    wb[386] = 55220
    wb[140] = 31097
    la[177] = 30417
    la[136] = 12015
    la[173] = 35134
    la[183] = 58143
    la[360] = 21586
    la[28] = 59064
    la[55] = 55367
    la[178] = 45782
    la[362] = 27491
    la[285] = 2972
    la[132] = 37906
    la[310] = 23769
    i = 0
    while i < 1
        sa[i].y = i
        s = s + high(wb[i])
        if s > 1000
            break
        end
        i = i + 1
    end
    s = s ^ i
    i = 127
    while i < 135
        s = s + (bs[i])
        wa[i] = 5
        wb[i] -= 1
        if s > 30000
            break
        end
        i = i + 64
    end
    s = s ^ i
    b = 165
    while b > 125
        bs[b - 1] = wb[b]
        b = b - 1
    end
    s = s ^ b
    gk = 117
    i = 0
    repeat
        s = s + high(ta[i].y)
        i = i + 100
    until i >= gk
    s = s ^ i
    gk = 63
    for j = 313 to gk step -1
        s = s + 4660
    end
    s = s ^ j
    gk = 192
    b = 65
    while b < gk
        s = s + 255
        s = s + 255
        b = b + 1
    end
    s = s ^ b
    for gi = 1 to 251
        if wb[gi + 2] >= wb[gi]
            ta[gi + 2].x ^= 4660
        end
        s = s + 5
        if ta[gi + 2].x >= wb[gi]
            ta[gi + d].y ^= 1
        end
    end
    s = s ^ gi
    gk = 255
    i = 263
    while i > gk
        s = s + 4660
        i = i - 1
    end
    s = s ^ i
    gs ^= s
end
