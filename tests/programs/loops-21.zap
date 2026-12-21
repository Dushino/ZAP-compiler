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
    j = 0
    k = 9
    n = 0
    s = 9
    b = 4
    c = 0
    d = 0
    bb[7] = 100
    wa[19] = 26
    ws[42] = 94
    la[1] = 98
    wa[40] = 81
    bs[46] = 249
    ba[21] = 171
    la[31] = 69
    wa[151] = 31742
    wa[283] = 54214
    wa[220] = 22571
    wa[250] = 16650
    wa[353] = 31775
    wa[243] = 59334
    wa[145] = 4268
    wa[297] = 31247
    wa[356] = 13023
    wa[238] = 33862
    wa[334] = 12068
    wa[77] = 33283
    wb[221] = 46590
    wb[180] = 56815
    wb[254] = 12989
    wb[192] = 59630
    wb[185] = 56873
    wb[360] = 53813
    wb[191] = 14221
    wb[70] = 49416
    wb[359] = 48818
    wb[280] = 1319
    wb[250] = 57965
    wb[194] = 52772
    la[131] = 28606
    la[297] = 53407
    la[63] = 47422
    la[31] = 38123
    la[275] = 16306
    la[102] = 52220
    la[91] = 13740
    la[364] = 26153
    la[94] = 25923
    la[144] = 20613
    la[339] = 40934
    la[320] = 56242
    gs = 129
    gi = 0
    repeat
        s = s + 4660
        s = s + 5
        if s > 30000
            break
        end
        gi = gi + 1
    until gi >= gs
    s = s ^ gi
    k = 379
    i = 129
    repeat
        ta[i].x = i
        s = s + (la[i + d])
        i = i + 1
    until i >= k
    s = s ^ i
    k = 63
    for i = 0 to k
        s = s + ((pw + (i))^)
    end
    s = s ^ i
    c = 0
    repeat
        bs[c] -= 1
        wa[c] = c
        c = c + 1
    until c >= 127
    s = s ^ c
    gs = 251
    gj = 1
    gi = gj
    repeat
        wa[gi + d] |= 7
        ba[gi] = wb[gi + d]
        if s > 30000
            break
        end
        gi = gi + 1
    until gi >= gs
    s = s ^ gi
    gs = 191
    gi = 63
    while gi < gs
        if wb[gi]
            wb[gi + 1] = wb[gi] | s
        end
        gi = gi + 1
    end
    s = s ^ gi
    gi = 129
    repeat
        s = s + 255
        s = s + 5
        gi = gi + 1
    until gi >= 137
    s = s ^ gi
    j = 5
    while j < 8
        s = s + ta[j].x
        ta[j - 1].y = ba[j] - la[j + d]
        j = j + 1
    end
    s = s ^ j
    gs ^= s
end
