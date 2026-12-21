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
    j = 1
    k = 0
    n = 0
    s = 9
    b = 9
    c = 4
    d = 0
    ba[18] = 168
    ws[13] = 198
    bs[27] = 114
    wb[16] = 88
    wb[6] = 63
    la[29] = 233
    wb[32] = 26
    wa[89] = 28375
    wa[117] = 26144
    wa[67] = 16332
    wa[298] = 45352
    wa[97] = 2458
    wa[272] = 56301
    wa[374] = 46292
    wa[365] = 44103
    wa[106] = 27758
    wa[389] = 36436
    wa[307] = 40087
    wa[79] = 12770
    wb[269] = 1655
    wb[285] = 43933
    wb[222] = 50264
    wb[88] = 4894
    wb[275] = 8880
    wb[340] = 15325
    wb[109] = 35888
    wb[21] = 15609
    wb[197] = 39043
    wb[322] = 37665
    wb[16] = 38394
    wb[56] = 6449
    la[316] = 55337
    la[155] = 28985
    la[216] = 42395
    la[169] = 15870
    la[228] = 15318
    la[86] = 22618
    la[168] = 40721
    la[254] = 21108
    la[142] = 6971
    la[83] = 26970
    la[248] = 45624
    la[277] = 23511
    for i = 62 to 321 step 100
        s = s + 1
        s = s + 256
    end
    s = s ^ i
    for b = 190 to 62 step -1
        if ta[b + d].y
            (pw + (b))^ = ta[b + d].y | s
        end
    end
    s = s ^ b
    i = 65
    repeat
        (pw + (i))^ = bs[i]
        i = i + 1
    until i >= 165
    s = s ^ i
    for i = 0 to 203 step 100
        wb[i + 1] = ta[i + 1].y
    end
    s = s ^ i
    for j = 129 to 209 step 2
        if wa[j - 1] >= ta[j + d].y
            ta[j + 1].x ^= 1
        end
    end
    s = s ^ j
    for j = 189 to 125 step -1
        bs[j + d] -= 256
        ta[j].y = bs[j - 1]
    end
    s = s ^ j
    gs = 294
    for j = 250 to gs step 3
        s = s + 256
    end
    s = s ^ j
    for gi = 264 to 64 step -1
        ba[gi + 2] = ta[gi + 1].x
        wb[gi] = gi
    end
    s = s ^ gi
    gs ^= s
end
