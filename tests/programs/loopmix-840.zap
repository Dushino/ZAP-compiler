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
    word i, j, k, n, s
    byte b, c, d
    base = @ba
    pi = @gj
    s = 0
    d = 9
    wa[3] = 33913
    wa[123] = 34033
    wa[4] = 41832
    wa[124] = 41952
    wa[7] = 53
    wa[127] = 173
    wa[12] = 39648
    wa[132] = 39768
    wa[13] = 47567
    wa[133] = 47687
    wb[3] = 33913
    wb[4] = 41832
    wb[7] = 53
    wb[12] = 39648
    wb[13] = 47567
    ws[3] = 33913
    ws[4] = 41832
    ws[7] = 53
    ws[12] = 39648
    ws[13] = 47567
    la[3] = 33066
    la[63] = 33126
    la[4] = 40985
    la[64] = 41045
    la[7] = 64742
    la[67] = 64802
    la[12] = 38801
    la[72] = 38861
    la[13] = 46720
    la[73] = 46780
    ba[3] = 40
    ba[4] = 23
    ba[7] = 228
    ba[12] = 143
    ba[13] = 126
    ta[4].x = 76
    ta[4].y = 19996
    sa[4].x = 76
    sa[4].y = 19996
    ta[5].x = 95
    ta[5].y = 24995
    sa[5].x = 95
    sa[5].y = 24995
    ta[12].x = 228
    ta[12].y = 59988
    sa[12].x = 228
    sa[12].y = 59988
    ta[13].x = 247
    ta[13].y = 64987
    sa[13].x = 247
    sa[13].y = 64987
    ta[21].x = 143
    ta[21].y = 39443
    sa[21].x = 143
    sa[21].y = 39443
    ta[64].x = 192
    ta[64].y = 57792
    sa[64].x = 192
    sa[64].y = 57792
    ta[72].x = 88
    ta[72].y = 32248
    sa[72].x = 88
    sa[72].y = 32248
    for b = 3 to 14
        if la[b + 60] >= ws[b]
            la[b + 60] ^= 5
        end
    end
    for b = 3 to 14
        if la[b + 60] >= wa[b]
            la[b + 60] ^= 5
        end
    end
    for b = 3 to 14
        if la[b + 60] >= wb[b + d]
            la[b + 60] ^= 5
        end
    end
    for b = 3 to 14
        if la[b + 60] >= wa[b + 120]
            la[b + 60] ^= 5
        end
    end
    for b = 3 to 14
        if la[b + 60] >= ta[b].y
            la[b + 60] ^= 5
        end
    end
    for b = 3 to 14
        if la[b + 60] >= ta[b + 60].x
            la[b + 60] ^= 5
        end
    end
    for b = 3 to 14
        if la[b + 60] >= ta[b + d].y
            la[b + 60] ^= 5
        end
    end
    for b = 3 to 14
        if la[b + 60] >= la[b]
            la[b + 60] ^= 5
        end
    end
    gs = s
end
