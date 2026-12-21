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
    k = 4
    n = 0
    s = 1
    b = 1
    c = 0
    d = 4
    wb[26] = 229
    ws[15] = 37
    wb[6] = 105
    wa[27] = 47
    la[9] = 61
    wa[227] = 6170
    wa[293] = 32810
    wa[213] = 8018
    wa[278] = 52228
    wa[143] = 420
    wa[31] = 18240
    wa[78] = 50488
    wa[65] = 38745
    wa[280] = 5003
    wa[298] = 46035
    wa[136] = 6555
    wa[271] = 14677
    wb[186] = 45922
    wb[65] = 32910
    wb[22] = 47725
    wb[150] = 43475
    wb[388] = 19627
    wb[179] = 33665
    wb[211] = 17924
    wb[244] = 6733
    wb[144] = 59442
    wb[245] = 26897
    wb[116] = 40848
    wb[92] = 22453
    la[264] = 28065
    la[22] = 18250
    la[314] = 44495
    la[32] = 3941
    la[206] = 9387
    la[4] = 9875
    la[244] = 46539
    la[209] = 9301
    la[211] = 57080
    la[275] = 17373
    la[104] = 2033
    la[250] = 2499
    gk = 254
    j = 127
    while j < gk
        ba[j + 1] = 52
        j = j + 1
    end
    s = s ^ j
    for b = 0 to 100
        bs[b] += 256
        s = s + ba[b + 1]
        bs[b + d] = wb[b + 1] & bs[b]
    end
    s = s ^ b
    gj = 0
    gi = gj
    while gi < 127
        wb[gi] = ta[gi + 1].y
        gi = gi + 1
    end
    s = s ^ gi
    for j = 129 to 4 step -2
        s = s + 256
    end
    s = s ^ j
    gk = 140
    for c = 64 to gk step 64
        bs[c - 1] -= 5
    end
    s = s ^ c
    j = 63
    repeat
        s = s + 3
        j = j + 1
    until j >= 127
    s = s ^ j
    for i = 192 to 128 step -1
        la[i] = 5
        ta[i + 2].y = wa[i + d]
        wb[i + 2] = 5
    end
    s = s ^ i
    gk = 193
    gb = 128
    b = gb
    repeat
        s = s + 1
        b = b + 1
    until b >= gk
    s = s ^ b
    gs ^= s
end
