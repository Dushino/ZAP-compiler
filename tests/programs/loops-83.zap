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
    word k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @i
    i = 4
    j = 1
    k = 1
    n = 0
    s = 9
    b = 0
    c = 0
    d = 0
    bs[19] = 233
    ws[45] = 39
    bs[34] = 191
    ws[9] = 56
    wa[49] = 247
    wa[47] = 9
    bs[8] = 96
    ba[46] = 25
    wa[182] = 27067
    wa[45] = 59106
    wa[317] = 11189
    wa[163] = 35464
    wa[296] = 55841
    wa[112] = 32249
    wa[286] = 54408
    wa[357] = 25681
    wa[223] = 21911
    wa[375] = 37952
    wa[361] = 18162
    wa[162] = 45113
    wb[116] = 31273
    wb[283] = 15692
    wb[31] = 16547
    wb[54] = 47640
    wb[96] = 56029
    wb[206] = 33105
    wb[256] = 56735
    wb[135] = 293
    wb[268] = 50992
    wb[284] = 35632
    wb[279] = 25815
    wb[144] = 45609
    la[376] = 25633
    la[267] = 48685
    la[132] = 1342
    la[316] = 933
    la[20] = 22445
    la[197] = 19776
    la[269] = 21649
    la[148] = 13
    la[50] = 52424
    la[170] = 7808
    la[32] = 23220
    la[102] = 50394
    j = 1
    while j < 188
        if wb[j + d]
            bs[j - 1] = wb[j + d] + s
        end
        j = j + 100
    end
    s = s ^ j
    gb = 30
    for c = gb to 149 step 3
        s = s + 256
    end
    s = s ^ c
    for i = 1164378367 to 1164378369
        (pw + (loww(i + d)))^ ^= 1
        wb[loww(i + d)] += 256
    end
    s = s ^ i
    k = 64
    i = 194
    repeat
        s = s + 5
        s = s + 5
        i = i - 1
    until i <= k
    s = s ^ i
    for c = 0 to 129
        s = s + 256
        if s > 1000
            break
        end
    end
    s = s ^ c
    n = 128
    gj = 328
    i = gj
    repeat
        wb[loww(i)] |= 7
        i = i - 1
    until i <= n
    s = s ^ i
    for gi = 62 to 63
        wa[loww(gi - 1)] = ta[loww(gi)].y
        if s > 30000
            continue
        end
    end
    s = s ^ gi
    j = 0
    repeat
        wb[j] |= 255
        j = j + 64
    until j >= 87
    s = s ^ j
    gs ^= s
end
