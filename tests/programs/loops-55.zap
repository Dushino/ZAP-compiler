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
    long j
    word k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 9
    j = 4
    k = 1
    n = 0
    s = 0
    b = 0
    c = 9
    d = 0
    la[22] = 60
    wb[21] = 120
    wa[1] = 43
    wa[377] = 38427
    wa[325] = 38464
    wa[203] = 8553
    wa[357] = 33194
    wa[83] = 17780
    wa[98] = 38680
    wa[152] = 11694
    wa[338] = 3392
    wa[185] = 31551
    wa[51] = 36719
    wa[230] = 55685
    wa[353] = 22298
    wb[116] = 25725
    wb[353] = 54956
    wb[78] = 42871
    wb[156] = 16296
    wb[208] = 3627
    wb[389] = 43025
    wb[232] = 33405
    wb[127] = 8411
    wb[225] = 38814
    wb[16] = 49776
    wb[249] = 50845
    wb[204] = 58613
    la[109] = 25808
    la[388] = 56337
    la[171] = 46397
    la[29] = 22100
    la[196] = 31658
    la[161] = 45589
    la[295] = 37383
    la[119] = 14671
    la[340] = 15705
    la[169] = 10180
    la[180] = 47456
    la[30] = 6825
    gk = 62
    for j = 322 to gk step -2
        wa[loww(j + 1)] = 0
        la[loww(j + d)] = wa[loww(j + d)]
    end
    s = s ^ j
    gj = 62
    for gi = gj to 304 step 100
        (pw + (gi - 1))^ = 255
    end
    s = s ^ gi
    n = 3
    for i = 1 to n step 2
        wa[loww(i - 1)] = i
    end
    s = s ^ i
    k = 162
    j = 62
    repeat
        ta[loww(j + 2)].y = 1
        wb[loww(j)] = j
        j = j + 1
    until j >= k
    s = s ^ j
    for j = 0 to 63
        s = s + high(wa[loww(j + 1)])
        ba[loww(j)] = bs[loww(j)] + pw[loww(j + 1)]
    end
    s = s ^ j
    n = 65792
    for i = 65791 to n
        ba[loww(i)] = wa[loww(i - 1)]
        s = s + 255
    end
    s = s ^ i
    n = 4294901824
    j = 4294901760
    repeat
        la[loww(j + d)] = sa[loww(j + d)].y ^ ta[loww(j)].y
        wa[loww(j + 1)] ^= 1
        s = s + 3
        j = j + 1
    until j >= n
    s = s ^ j
    gk = 71
    gi = 63
    repeat
        ba[gi - 1] = 0
        if sa[gi - 1].y
            ta[gi + 2].y = sa[gi - 1].y + s
        end
        gi = gi + 1
    until gi >= gk
    s = s ^ gi
    gs ^= s
end
