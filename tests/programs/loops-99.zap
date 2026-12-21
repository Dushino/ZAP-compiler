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
    j = 9
    k = 9
    n = 1
    s = 4
    b = 4
    c = 0
    d = 0
    wa[9] = 225
    wb[34] = 239
    bs[2] = 192
    wb[17] = 243
    la[26] = 38
    la[14] = 56
    wa[194] = 39626
    wa[182] = 21578
    wa[260] = 52980
    wa[110] = 59907
    wa[141] = 28157
    wa[304] = 1555
    wa[183] = 3778
    wa[188] = 54794
    wa[105] = 13034
    wa[357] = 17816
    wa[222] = 13232
    wa[364] = 43156
    wb[71] = 33440
    wb[141] = 42207
    wb[353] = 21663
    wb[171] = 58316
    wb[201] = 19434
    wb[10] = 49209
    wb[240] = 52187
    wb[175] = 32930
    wb[108] = 23773
    wb[28] = 52640
    wb[224] = 34146
    wb[30] = 25546
    la[1] = 50042
    la[93] = 23276
    la[149] = 14436
    la[291] = 33188
    la[34] = 57596
    la[349] = 50813
    la[48] = 35132
    la[143] = 32500
    la[346] = 15327
    la[376] = 12297
    la[4] = 733
    la[165] = 50448
    k = 127
    j = 142
    while j > k
        if wb[j]
            bs[j] = wb[j] + s
        end
        (pw + (j + 1))^ = bs[j] + bs[j]
        if wb[j - 1]
            wb[j] = wb[j - 1] & s
        end
        j = j - 1
    end
    s = s ^ j
    c = 192
    repeat
        s = s + high(la[c])
        c = c - 2
    until c <= 62
    s = s ^ c
    i = 311
    while i > 61
        s = s + 4660
        i = i - 1
    end
    s = s ^ i
    gk = 63
    j = 263
    while j > gk
        if wb[j]
            wa[j - 1] = wb[j] + s
        end
        s = s + (wa[j])
        j = j - 2
    end
    s = s ^ j
    for gi = 65 to 365 step 3
        s = s + 1
    end
    s = s ^ gi
    i = 257
    repeat
        wb[i] = 4660
        i = i - 1
    until i <= 249
    s = s ^ i
    gs = 313
    for i = 250 to gs step 100
        s = s + 5
        s = s + 4660
        s = s + 3
        if s > 1000
            break
        end
    end
    s = s ^ i
    c = 63
    while c < 193
        wa[c] = ba[c + 1]
        c = c + 1
    end
    s = s ^ c
    gs ^= s
end
