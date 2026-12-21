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
    j = 4
    k = 0
    n = 0
    s = 1
    b = 4
    c = 0
    d = 1
    bb[35] = 109
    wb[18] = 227
    wa[45] = 61
    wb[7] = 117
    wb[21] = 150
    bs[3] = 135
    wa[348] = 23814
    wa[106] = 22684
    wa[40] = 25439
    wa[285] = 55153
    wa[263] = 34435
    wa[247] = 39600
    wa[93] = 7357
    wa[126] = 30114
    wa[99] = 45286
    wa[62] = 41915
    wa[103] = 56545
    wa[227] = 6697
    wb[169] = 14254
    wb[222] = 53090
    wb[251] = 1349
    wb[14] = 17772
    wb[172] = 21304
    wb[386] = 38277
    wb[26] = 13297
    wb[310] = 9748
    wb[27] = 21948
    wb[0] = 19516
    wb[216] = 39024
    wb[327] = 44661
    la[42] = 10692
    la[281] = 44013
    la[40] = 14709
    la[355] = 48038
    la[343] = 40345
    la[305] = 56648
    la[48] = 59775
    la[256] = 1483
    la[64] = 4667
    la[205] = 19826
    la[60] = 975
    la[201] = 15392
    n = 137
    j = 129
    repeat
        ba[j] = j
        j = j + 1
    until j >= n
    s = s ^ j
    gb = 5
    for b = gb to 133
        s = s + 4660
        s = s + 1
        s = s + 3
    end
    s = s ^ b
    n = 72
    gj = 64
    for j = gj to n
        if pw[j]
            wa[j] = pw[j] & s
        end
    end
    s = s ^ j
    j = 127
    repeat
        s = s + 5
        s = s + 4660
        j = j + 100
    until j >= 366
    s = s ^ j
    gj = 167
    for j = gj to 127 step -1
        bs[j] |= 1
        if s > 1000
            continue
        end
    end
    s = s ^ j
    gs = 126
    gj = 326
    i = gj
    while i > gs
        if la[i + 2] >= ta[i + 2].y
            wa[i] ^= 256
        end
        ta[i + 1].y = ta[i - 1].y | ta[i + d].y
        if ba[i + d]
            ta[i + 2].y = ba[i + d] & s
        end
        if s > 1000
            break
        end
        i = i - 1
    end
    s = s ^ i
    for gi = 0 to 217 step 100
        ta[gi + 2].y = wa[gi] + ba[gi]
    end
    s = s ^ gi
    k = 277
    for i = 0 to k step 100
        la[i] = 256
        s = s + (wb[i])
        if s > 30000
            break
        end
    end
    s = s ^ i
    gs ^= s
end
