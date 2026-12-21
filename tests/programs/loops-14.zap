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
    long i
    word j
    word k
    long n
    word s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 9
    k = 1
    n = 0
    s = 9
    b = 4
    c = 1
    d = 0
    ba[30] = 109
    ws[9] = 55
    ws[0] = 184
    wb[36] = 152
    la[d] -= sa[d].y
    for j = 1 to 513
        if ta[d].x < 5
            poke(base + (d), low(ba[622]))
            if sa[d].y
                s = s + (sa[d].x)
                s = s + (peek_ba(d))
            end
        end
    end
    s = s ^ j
    j = 200
    gj = 320
    repeat
        j = j + 40
        pw[117] = ta[d + j + 1].y
        move_pg()
        (pw + (j - 40))^ -= (peek(base + (j + j)) + ba[d])
    until j >= gj
    s = s ^ j
    gs ^= s
end
