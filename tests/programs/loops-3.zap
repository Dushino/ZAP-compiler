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
    i = 4
    j = 0
    k = 9
    n = 4
    s = 9
    b = 1
    c = 1
    d = 0
    bs[23] = 147
    bb[40] = 64
    la[6] = 230
    la[38] = 129
    la[32] = 235
    la[3] = 177
    wa[33] = 40909
    wa[151] = 13337
    wa[148] = 53023
    wa[327] = 53699
    wa[285] = 24649
    wa[36] = 19778
    wa[260] = 50728
    wa[140] = 49248
    wa[294] = 52699
    wa[179] = 53361
    wa[9] = 57186
    wa[44] = 2265
    wb[301] = 58497
    wb[88] = 56901
    wb[24] = 42031
    wb[374] = 44281
    wb[246] = 57410
    wb[227] = 25877
    wb[27] = 15605
    wb[316] = 42972
    wb[138] = 26807
    wb[346] = 12326
    wb[100] = 53797
    wb[349] = 18330
    la[72] = 9931
    la[266] = 50023
    la[167] = 52143
    la[232] = 5885
    la[219] = 53869
    la[122] = 1668
    la[189] = 17563
    la[385] = 44191
    la[300] = 28261
    la[337] = 42708
    la[326] = 13681
    la[205] = 38986
    n = 128
    for j = 0 to n
        s = s + 3
        s = s + 5
    end
    s = s ^ j
    gj = 129
    for i = gj to 256
        s = s + high(wb[i + 2])
    end
    s = s ^ i
    k = 61
    for j = 188 to k step -1
        bs[j] = bs[j] - bs[j]
    end
    s = s ^ j
    k = 380
    for i = 126 to k step 2
        wb[i] = wb[i]
    end
    s = s ^ i
    n = 195
    gj = 65
    i = gj
    repeat
        s = s + 4660
        i = i + 1
    until i >= n
    s = s ^ i
    gj = 250
    for i = gj to 124 step -2
        s = s + 3
    end
    s = s ^ i
    gi = 0
    repeat
        s = s + 1
        gi = gi + 64
    until gi >= 67
    s = s ^ gi
    for b = 134 to 126 step -1
        s = s + (bs[b])
        bs[b + 2] = bs[b + 2] & bs[b]
    end
    s = s ^ b
    gs ^= s
end
