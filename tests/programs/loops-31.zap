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
long gs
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
    word i
    long j
    long k
    word n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 9
    j = 1
    k = 9
    n = 4
    s = 9
    b = 9
    c = 9
    d = 1
    ws[38] = 33
    ba[28] = 239
    bb[5] = 82
    wb[6] = 2
    bb[7] = 162
    la[4] = 89
    wa[10] = 180
    wa[39] = 231
    wa[327] = 45594
    wa[290] = 49239
    wa[137] = 32785
    wa[11] = 43983
    wa[9] = 38170
    wa[51] = 40473
    wa[145] = 59387
    wa[25] = 9495
    wa[55] = 26718
    wa[74] = 45530
    wa[76] = 40749
    wa[361] = 31762
    wb[200] = 58013
    wb[365] = 54081
    wb[31] = 4991
    wb[282] = 2089
    wb[105] = 27611
    wb[171] = 6437
    wb[314] = 41468
    wb[165] = 50335
    wb[381] = 13767
    wb[352] = 5878
    wb[350] = 828
    wb[63] = 18746
    la[349] = 4743
    la[152] = 35978
    la[103] = 18525
    la[296] = 25395
    la[162] = 25054
    la[163] = 43187
    la[181] = 49348
    la[128] = 59970
    la[159] = 8662
    la[164] = 54224
    la[218] = 15282
    la[266] = 27320
    for b = 191 to 126 step -1
        if ta[b].y
            ba[b + 1] = ta[b].y + s
        end
    end
    s = s ^ b
    gj = 0
    for i = gj to 63
        wa[i] = 0
        s = s + (wa[i + 1])
    end
    s = s ^ i
    gj = 126
    gi = gj
    repeat
        pw[loww(gi + 1)] = 255
        s = s + (pw[loww(gi + 1)])
        gi = gi + 1
    until gi >= 381
    s = s ^ gi
    gk = 62
    for j = 125 to gk step -1
        s = s + 4660
    end
    s = s ^ j
    for i = 255 to 317 step 64
        s = s + 3
    end
    s = s ^ i
    gk = 104
    for j = 64 to gk
        s = s + 1
        s = s + 5
        s = s + 1
    end
    s = s ^ j
    for c = 64 to 127
        bs[c - 1] = c
        if bs[c - 1]
            wa[c] = bs[c - 1] ^ s
        end
    end
    s = s ^ c
    gk = 63
    for i = 62 to gk
        s = s + 256
    end
    s = s ^ i
    gs ^= s
end
