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
long gi
long gj
word gs
byte gb, gk
long ^pi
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
proc add_to(long ^q)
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
    long i
    word j
    long k
    word n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 9
    j = 1
    k = 9
    n = 0
    s = 9
    b = 0
    c = 4
    d = 0
    bs[27] = 85
    ws[49] = 193
    bb[3] = 36
    wb[26] = 147
    bs[31] = 128
    bs[43] = 202
    la[16] = 181
    wa[188] = 5206
    wa[376] = 24029
    wa[288] = 51507
    wa[379] = 33242
    wa[41] = 20736
    wa[314] = 49182
    wa[174] = 29787
    wa[98] = 57815
    wa[359] = 54601
    wa[298] = 44238
    wa[333] = 45774
    wa[364] = 57268
    wb[365] = 42243
    wb[122] = 4740
    wb[118] = 18702
    wb[72] = 38279
    wb[216] = 21910
    wb[307] = 48875
    wb[289] = 55778
    wb[73] = 27319
    wb[263] = 45179
    wb[3] = 32037
    wb[150] = 24728
    wb[47] = 9087
    la[38] = 8595
    la[44] = 5131
    la[204] = 36288
    la[190] = 9456
    la[337] = 5284
    la[283] = 50589
    la[60] = 14074
    la[6] = 14208
    la[54] = 41152
    la[316] = 55871
    la[254] = 10941
    la[359] = 58844
    for b = 65 to 80
        s = s + 255
        ws[b + d] = bs[b - 1] | ws[b]
        ws[b + d] = 4660
    end
    s = s ^ b
    k = 15
    gi = 0
    while gi < k
        wa[loww(gi)] = gi
        ws[loww(gi)] = pw[loww(gi + 1)]
        la[loww(gi)] = 4660
        gi = gi + 1
    end
    s = s ^ gi
    gk = 194
    j = 0
    repeat
        ta[j + 1].y = j
        s = s + high(wb[j])
        ba[j] -= 1
        j = j + 3
    until j >= gk
    s = s ^ j
    k = 65796
    for i = 65541 to k
        pw[loww(i)] += 1
    end
    s = s ^ i
    for j = 101 to 61 step -1
        s = s + 4660
    end
    s = s ^ j
    k = 4294901871
    for i = 4294901761 to k step 100
        wa[loww(i + 1)] = 5
        if pw[loww(i)] >= ta[loww(i + 2)].x
            la[loww(i)] ^= 5
        end
    end
    s = s ^ i
    k = 256
    gj = 255
    j = gj
    repeat
        s = s + 4660
        s = s + 256
        s = s + 256
        j = j + 2
    until j >= k
    s = s ^ j
    c = 1
    repeat
        s = s + (ta[c - 1].y)
        c = c + 1
    until c >= 66
    s = s ^ c
    gs ^= s
end
