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
    word i
    word j
    word k
    word n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 9
    j = 1
    k = 0
    n = 4
    s = 0
    b = 1
    c = 0
    d = 9
    wa[23] = 208
    la[34] = 184
    ba[7] = 64
    la[32] = 152
    wa[217] = 28528
    wa[78] = 19108
    wa[353] = 50529
    wa[86] = 57108
    wa[92] = 23499
    wa[222] = 46510
    wa[258] = 39897
    wa[122] = 13213
    wa[134] = 53013
    wa[272] = 5030
    wa[364] = 57053
    wa[345] = 19033
    wb[103] = 44348
    wb[197] = 38661
    wb[47] = 7288
    wb[315] = 43016
    wb[22] = 11925
    wb[214] = 41318
    wb[338] = 38474
    wb[364] = 41601
    wb[218] = 47098
    wb[285] = 34354
    wb[91] = 24125
    wb[311] = 31829
    la[253] = 45586
    la[348] = 46783
    la[44] = 28045
    la[214] = 58363
    la[140] = 293
    la[243] = 56967
    la[194] = 52518
    la[244] = 33465
    la[315] = 10635
    la[46] = 33947
    la[374] = 6643
    la[166] = 24660
    gs = 305
    gj = 250
    for gi = gj to gs step 64
        (pw + (gi + 1))^ += 255
        pw[gi - 1] = 1
        wb[gi + 2] = 0
    end
    s = s ^ gi
    for b = 133 to 125 step -1
        la[b + 2] &= 255
        ta[b - 1].y = 256
    end
    s = s ^ b
    gk = 128
    for b = 0 to gk
        if bs[b] >= bs[b]
            (pw + (b))^ ^= 5
        end
    end
    s = s ^ b
    i = 128
    repeat
        s = s + 5
        s = s + 5
        s = s + 4660
        i = i - 1
    until i <= 63
    s = s ^ i
    gj = 256
    gi = gj
    while gi < 415
        s = s + (ta[gi].x)
        gi = gi + 100
    end
    s = s ^ gi
    for gi = 5 to 16 step 64
        s = s + 4660
    end
    s = s ^ gi
    gk = 126
    for i = 256 to gk step -1
        if la[i] >= ba[i]
            la[i] ^= 1
        end
        s = s + 4660
    end
    s = s ^ i
    gk = 107
    gb = 63
    for b = gb to gk step 3
        s = s + 256
        s = s + 256
        s = s + 5
    end
    s = s ^ b
    gs ^= s
end
