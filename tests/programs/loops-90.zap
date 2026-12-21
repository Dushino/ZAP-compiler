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
    j = 1
    k = 9
    n = 9
    s = 1
    b = 9
    c = 4
    d = 9
    ba[4] = 47
    wb[4] = 53
    la[12] = 81
    wb[26] = 116
    ws[22] = 183
    bs[3] = 211
    c = 0
    d = 150
    while c < d
        c = c + 64
        la[c] = 41
        c = c - 2
        la[c] ^= 41
        s = s + ((wa[c + 3] ^ pb[d + c + 233]))
    end
    s = s ^ c
    for gi = 200 to 230 step 7
        ba[gi] = 56
        deep_gi()
        ba[gi] ^= 56
        i = 250
        while i < 265
            add_gk()
            i = i + 3
        end
        s = s ^ i
    end
    s = s ^ gi
    j = 0
    repeat
        if c == ta[d].z
            n = (ps[j + 30].y) & 15
        end
        ss[j].z[0] = pb[j]
        j = j + 130
    until j >= 30
    s = s ^ j
    gs ^= s
end
