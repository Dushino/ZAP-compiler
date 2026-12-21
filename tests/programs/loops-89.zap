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
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 4
    j = 0
    k = 4
    n = 0
    s = 9
    b = 4
    c = 9
    d = 9
    bb[25] = 59
    ba[16] = 218
    bb[34] = 215
    wa[11] = 126
    wb[0] = 35
    wa[338] = 10944
    wa[239] = 25717
    wa[111] = 51706
    wa[40] = 58094
    wa[62] = 47678
    wa[207] = 51735
    wa[41] = 14557
    wa[208] = 40344
    wa[80] = 34500
    wa[380] = 48725
    wa[367] = 10436
    wa[255] = 29591
    wb[214] = 30221
    wb[29] = 48430
    wb[381] = 5651
    wb[231] = 13445
    wb[15] = 11172
    wb[230] = 54173
    wb[181] = 14306
    wb[81] = 30348
    wb[103] = 16073
    wb[127] = 10844
    wb[164] = 58110
    wb[157] = 25912
    la[69] = 45100
    la[146] = 51535
    la[108] = 58822
    la[202] = 17207
    la[363] = 44631
    la[126] = 53755
    la[125] = 10287
    la[243] = 59159
    la[67] = 23804
    la[271] = 55391
    la[80] = 12429
    la[346] = 43435
    gs = 126
    i = 129
    repeat
        wa[i] = la[i + 1]
        wa[i + d] = 4660
        wb[i - 1] = 1
        i = i - 1
    until i <= gs
    s = s ^ i
    n = 314
    gi = 250
    repeat
        wb[gi + 2] = gi
        gi = gi + 1
    until gi >= n
    s = s ^ gi
    gk = 142
    c = 127
    while c < gk
        s = s + 1
        c = c + 1
    end
    s = s ^ c
    n = 1
    for j = 0 to n
        ta[j].x &= 256
        wb[j + 1] = wa[j] & ta[j].y
        s = s + 256
    end
    s = s ^ j
    i = 129
    while i < 256
        s = s + 5
        s = s + 255
        i = i + 1
    end
    s = s ^ i
    gj = 5
    j = gj
    while j < 255
        wa[j] = ba[j] ^ ta[j + d].x
        j = j + 1
    end
    s = s ^ j
    for c = 0 to 139 step 64
        bs[c] = bs[c + d] + bs[c]
    end
    s = s ^ c
    gj = 65
    for i = gj to 257 step 3
        s = s + 255
        if s > 1000
            break
        end
    end
    s = s ^ i
    gs ^= s
end
