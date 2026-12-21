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
    i = 0
    j = 9
    k = 9
    n = 4
    s = 9
    b = 4
    c = 9
    d = 1
    wb[26] = 153
    ba[25] = 254
    wa[6] = 219
    ws[40] = 35
    ws[12] = 144
    wa[351] = 5202
    wa[325] = 29130
    wa[57] = 58032
    wa[170] = 7601
    wa[295] = 30790
    wa[175] = 32509
    wa[339] = 48803
    wa[355] = 17716
    wa[56] = 14369
    wa[312] = 30378
    wa[269] = 16893
    wa[199] = 43148
    wb[162] = 1093
    wb[254] = 48153
    wb[136] = 13007
    wb[375] = 2429
    wb[105] = 57023
    wb[13] = 58111
    wb[354] = 28150
    wb[299] = 19450
    wb[110] = 40050
    wb[312] = 11145
    wb[269] = 17723
    wb[201] = 19596
    la[188] = 7785
    la[71] = 16769
    la[290] = 28448
    la[14] = 29643
    la[251] = 8708
    la[78] = 15999
    la[28] = 853
    la[55] = 40984
    la[268] = 34040
    la[157] = 44775
    la[248] = 34836
    la[131] = 17929
    gj = 66
    i = gj
    repeat
        ta[i + 1].x += 5
        i = i - 1
    until i <= 64
    s = s ^ i
    i = 0
    while i < 100
        s = s + 5
        s = s + 3
        s = s + 4660
        i = i + 1
    end
    s = s ^ i
    for i = 5 to 13 step 3
        la[i] = la[i + 2] + bs[i]
        wa[i] = 256
    end
    s = s ^ i
    for j = 126 to 191
        s = s + high(wa[j])
        if s > 30000
            continue
        end
    end
    s = s ^ j
    i = 190
    repeat
        wa[i] += 5
        wa[i] = 1
        if s > 30000
            break
        end
        i = i - 2
    until i <= 61
    s = s ^ i
    n = 261
    j = 5
    repeat
        s = s + 1
        s = s + 5
        j = j + 1
    until j >= n
    s = s ^ j
    gj = 0
    for gi = gj to 300
        wb[gi] = gi
    end
    s = s ^ gi
    k = 256
    for i = 0 to k
        wa[i] = wa[i]
    end
    s = s ^ i
    gs ^= s
end
