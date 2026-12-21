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
    long j
    long k
    long n
    long s
    byte b, c, d
    base = @ba
    pi = @gj
    i = 0
    j = 1
    k = 9
    n = 0
    s = 1
    b = 9
    c = 0
    d = 4
    bb[30] = 136
    la[2] = 53
    ba[11] = 33
    ba[9] = 25
    wb[48] = 139
    bb[10] = 102
    bs[8] = 88
    la[1] = 112
    b = 5
    while b < 11
        j = 250
        repeat
            j = j + 40
            add_gi()
        until j >= 256
        s = s ^ j
        b = b + 2
    end
    s = s ^ b
    n = 513
    k = 0
    for k = k to n step -1
        if d < ps[d].y
            gs = 256
            for gi = 0 to gs step 2
                if m[gb][d] != 300
                    if j > pb[d]
                        break
                    end
                end
            end
            s = s ^ gi
            if i < pg[d]
                if c == wa[d]
                    la[398] = (c | gs)
                else
                    if k < sa[d].y
                        ta[68].z = (ba[d] - i)
                    end
                end
                if ba[d] == 1
                    if la[d] == 300
                        la[d] = j
                        if pg[d]
                            bs[d] = (ba[d] + pb[d])
                            gj = 5
                            for gi = gj to 256
                                ta[d].x = (wa[d] | m[gb][d])
                            end
                            s = s ^ gi
                        end
                    end
                else
                    gi = 256
                    while gi < 292
                        wa[gi] = 171
                        add_gi()
                        wa[gi] ^= 171
                        if n != ss[d].z[2]
                            if bs[103] <= 300
                                s = s + ((m[d][7] + m[0][7]))
                                if pg[d]
                                    if ts[d].x != 5
                                        ta[d].z = j
                                    end
                                end
                            end
                        end
                        gi = gi + 3
                    end
                    s = s ^ gi
                end
            end
        end
    end
    s = s ^ k
    gs ^= s
end
