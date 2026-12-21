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
    k = 9
    n = 0
    s = 9
    b = 0
    c = 4
    d = 0
    wb[30] = 224
    la[4] = 250
    ba[11] = 212
    bs[42] = 86
    wa[119] = 20929
    wa[166] = 2428
    wa[89] = 47793
    wa[338] = 30730
    wa[77] = 20691
    wa[39] = 54606
    wa[316] = 21905
    wa[227] = 27520
    wa[269] = 275
    wa[12] = 50199
    wa[183] = 59386
    wa[124] = 27383
    wb[327] = 659
    wb[246] = 39273
    wb[170] = 49115
    wb[77] = 59383
    wb[152] = 18702
    wb[314] = 48055
    wb[109] = 46940
    wb[295] = 12069
    wb[346] = 7763
    wb[79] = 17934
    wb[350] = 8811
    wb[176] = 53581
    la[4] = 40313
    la[247] = 35338
    la[341] = 17374
    la[98] = 34795
    la[188] = 27099
    la[35] = 42719
    la[290] = 56411
    la[28] = 1263
    la[17] = 40460
    la[235] = 5254
    la[33] = 49315
    la[366] = 58487
    for j = 0 to 3 step 2
        s = s + high((pw + (j))^)
        if s > 1000
            break
        end
    end
    s = s ^ j
    gk = 63
    for b = 78 to gk step -1
        if ws[b + d] >= bs[b]
            wa[b - 1] ^= 256
        end
    end
    s = s ^ b
    for j = 127 to 132 step 2
        bs[j] = ba[j + 1]
        s = s + (wa[j])
    end
    s = s ^ j
    i = 0
    while i < 121
        wb[i + d] = wb[i + d]
        sa[i + 1].x = 255
        if s > 1000
            break
        end
        i = i + 64
    end
    s = s ^ i
    for j = 64 to 192
        s = s + 256
        s = s + 255
    end
    s = s ^ j
    c = 131
    while c > 125
        ta[c + 2].y = bs[c] | bs[c]
        c = c - 2
    end
    s = s ^ c
    gj = 128
    for i = gj to 143 step 2
        if bs[i + d] >= wa[i + 1]
            wb[i] ^= 4660
        end
    end
    s = s ^ i
    gk = 40
    for i = 0 to gk
        s = s + high((pw + (i))^)
    end
    s = s ^ i
    gs ^= s
end
