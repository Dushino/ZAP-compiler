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
    i = 1
    j = 1
    k = 4
    n = 4
    s = 1
    b = 4
    c = 4
    d = 1
    bb[42] = 215
    la[44] = 110
    wb[32] = 162
    wa[13] = 56148
    wa[115] = 9623
    wa[62] = 2890
    wa[34] = 17082
    wa[72] = 11623
    wa[125] = 11432
    wa[105] = 17946
    wa[241] = 28842
    wa[184] = 46
    wa[250] = 20273
    wa[128] = 49908
    wa[260] = 17516
    wb[332] = 7327
    wb[327] = 5967
    wb[41] = 7655
    wb[337] = 19194
    wb[120] = 51854
    wb[287] = 40660
    wb[222] = 6577
    wb[21] = 23005
    wb[108] = 22233
    wb[220] = 6213
    wb[103] = 55256
    wb[288] = 48441
    la[292] = 21045
    la[79] = 51248
    la[30] = 49600
    la[10] = 50408
    la[199] = 25719
    la[360] = 38127
    la[43] = 58974
    la[160] = 58118
    la[357] = 28516
    la[379] = 51947
    la[257] = 8043
    la[56] = 58651
    for j = 127 to 142
        s = s + 5
    end
    s = s ^ j
    for b = 0 to 189 step 3
        bs[b] = b
        bs[b] = bs[b + d]
        s = s + high(pw[b])
    end
    s = s ^ b
    gk = 109
    for b = 30 to gk step 2
        s = s + 3
    end
    s = s ^ b
    for gi = 30 to 286
        s = s + 5
    end
    s = s ^ gi
    for gi = 129 to 193
        s = s + (ta[gi].y)
        wa[gi] = ta[gi].y
    end
    s = s ^ gi
    for i = 374 to 248 step -2
        la[i] = wb[i + 1]
        wa[i] = la[i] + ba[i]
    end
    s = s ^ i
    k = 321
    for gi = 256 to k
        la[gi] -= 255
        ba[gi + 2] = 52
        if ba[gi + 2]
            wa[gi] = ba[gi + 2] - s
        end
    end
    s = s ^ gi
    n = 321
    for i = 64 to n
        la[i] = i
    end
    s = s ^ i
    gs ^= s
end
