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
    pi = @i
    i = 1
    j = 0
    k = 9
    n = 1
    s = 4
    b = 9
    c = 9
    d = 1
    ba[38] = 25
    wb[4] = 174
    bb[25] = 125
    la[26] = 64
    bs[13] = 180
    wa[9] = 153
    bs[2] = 176
    wa[308] = 45235
    wa[158] = 3263
    wa[17] = 16919
    wa[14] = 52807
    wa[212] = 52594
    wa[76] = 11586
    wa[291] = 50250
    wa[235] = 18222
    wa[178] = 57076
    wa[55] = 15732
    wa[133] = 13183
    wa[161] = 34596
    wb[5] = 34388
    wb[121] = 28431
    wb[117] = 55989
    wb[218] = 16969
    wb[309] = 59815
    wb[248] = 40985
    wb[385] = 56925
    wb[193] = 52722
    wb[162] = 11635
    wb[257] = 44898
    wb[45] = 57742
    wb[333] = 32333
    la[305] = 39165
    la[283] = 142
    la[65] = 59605
    la[372] = 11991
    la[298] = 42464
    la[83] = 19435
    la[243] = 49942
    la[311] = 39386
    la[131] = 5540
    la[15] = 25352
    la[187] = 2958
    la[328] = 16293
    for i = 128 to 129
        s = s + high((pw + (i + 2))^)
    end
    s = s ^ i
    for i = 1 to 129 step 2
        ta[i].x = ba[i - 1]
        pw[i + d] &= 7
        if wa[i - 1] >= bs[i - 1]
            wa[i + 1] ^= 255
        end
        if s > 30000
            continue
        end
    end
    s = s ^ i
    j = 63
    repeat
        s = s + 1
        s = s + 5
        j = j + 1
    until j >= 127
    s = s ^ j
    n = 356
    gj = 256
    j = gj
    repeat
        ta[j].y = j
        j = j + 1
    until j >= n
    s = s ^ j
    gk = 127
    for c = 0 to gk
        bs[c + 2] = 255
        s = s + (wa[c + 1])
        if bs[c + 1] >= bs[c]
            (pw + (c))^ ^= 1
        end
    end
    s = s ^ c
    i = 30
    repeat
        s = s + (ta[i].x)
        i = i + 1
    until i >= 286
    s = s ^ i
    gb = 65
    for c = gb to 165
        s = s + 4660
    end
    s = s ^ c
    for gi = 127 to 227
        la[gi] = 5
        if s > 30000
            continue
        end
    end
    s = s ^ gi
    gs ^= s
end
