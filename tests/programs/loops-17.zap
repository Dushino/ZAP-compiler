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
word gs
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
    long k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 4
    j = 1
    k = 9
    n = 9
    s = 4
    b = 0
    c = 1
    d = 1
    ws[16] = 97
    la[40] = 45
    bb[18] = 23
    wb[10] = 215
    ba[41] = 7
    bb[19] = 182
    ba[23] = 189
    wa[51] = 43153
    wa[27] = 21055
    wa[205] = 59150
    wa[30] = 21828
    wa[124] = 22221
    wa[132] = 59278
    wa[78] = 5742
    wa[43] = 24632
    wa[116] = 27796
    wa[287] = 27366
    wa[240] = 22993
    wa[3] = 44375
    wb[298] = 6317
    wb[146] = 6803
    wb[305] = 13182
    wb[215] = 15935
    wb[251] = 23282
    wb[243] = 38499
    wb[18] = 35595
    wb[325] = 32384
    wb[257] = 44220
    wb[184] = 42197
    wb[314] = 14863
    wb[76] = 46141
    la[126] = 18319
    la[284] = 44081
    la[104] = 30412
    la[230] = 51115
    la[250] = 31026
    la[36] = 55858
    la[135] = 48350
    la[370] = 53889
    la[329] = 36615
    la[87] = 47051
    la[169] = 6716
    la[153] = 47825
    for gi = 257 to 249 step -1
        (pw + (loww(gi)))^ &= 4660
    end
    s = s ^ gi
    for j = 0 to 257
        s = s + 5
    end
    s = s ^ j
    b = 126
    while b < 155
        s = s + 4660
        s = s + 1
        s = s + 1
        b = b + 2
    end
    s = s ^ b
    for gi = 65 to 124 step 64
        s = s + high(wb[loww(gi)])
        ws[loww(gi)] = 5
        if s > 1000
            continue
        end
    end
    s = s ^ gi
    for j = 0 to 25 step 64
        s = s + 255
        s = s + 3
        if s > 30000
            break
        end
    end
    s = s ^ j
    gk = 4
    for b = 134 to gk step -1
        bs[b] = bs[b - 1] ^ bs[b]
    end
    s = s ^ b
    for j = 0 to 129
        s = s + 1
    end
    s = s ^ j
    gj = 127
    for gi = gj to 289 step 100
        s = s + 1
    end
    s = s ^ gi
    gs ^= s
end
