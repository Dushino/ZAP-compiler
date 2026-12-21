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
    j = 4
    k = 0
    n = 4
    s = 4
    b = 4
    c = 1
    d = 1
    bs[9] = 32
    bs[1] = 20
    la[31] = 150
    wa[133] = 5224
    wa[126] = 23834
    wa[231] = 24408
    wa[380] = 52391
    wa[339] = 1098
    wa[92] = 52144
    wa[188] = 14491
    wa[259] = 11005
    wa[292] = 1513
    wa[154] = 34749
    wa[228] = 26145
    wa[163] = 31736
    wb[166] = 44138
    wb[173] = 14242
    wb[146] = 59828
    wb[47] = 43071
    wb[342] = 47926
    wb[147] = 54786
    wb[66] = 22432
    wb[288] = 21881
    wb[35] = 17256
    wb[31] = 4613
    wb[211] = 44353
    wb[121] = 25098
    la[74] = 26350
    la[43] = 7231
    la[337] = 49771
    la[124] = 29721
    la[13] = 40080
    la[137] = 17818
    la[322] = 25072
    la[170] = 42164
    la[199] = 12198
    la[387] = 34945
    la[3] = 47494
    la[375] = 39898
    b = 1
    while b < 50
        s = s + 255
        s = s + 256
        b = b + 64
    end
    s = s ^ b
    k = 259
    for i = 256 to k
        wb[i] -= 4660
        s = s + ta[i + 2].x
        if s > 30000
            continue
        end
    end
    s = s ^ i
    for i = 255 to 319
        s = s + 1
    end
    s = s ^ i
    k = 4
    gi = 134
    repeat
        s = s + 255
        s = s + 1
        s = s + 5
        gi = gi - 1
    until gi <= k
    s = s ^ gi
    gk = 4
    gi = 132
    while gi > gk
        bs[gi] = bs[gi + d] + bs[gi - 1]
        la[gi + 2] = wb[gi]
        gi = gi - 1
    end
    s = s ^ gi
    for gi = 127 to 156 step 2
        ta[gi].y = bs[gi] - pw[gi]
    end
    s = s ^ gi
    gk = 66
    for b = 64 to gk
        bs[b + 2] = ws[b + 1] + wb[b + 2]
    end
    s = s ^ b
    c = 65
    while c < 130
        ta[c + 1].y = bs[c]
        c = c + 1
    end
    s = s ^ c
    gs ^= s
end
