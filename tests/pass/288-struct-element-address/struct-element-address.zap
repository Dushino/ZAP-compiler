; The address of arr[i] (large struct array) may be reused only while it is known to be
; valid: not after a branch that skipped it, a call or a store that changes the index.
struct SS
    word x
    byte pad[20]
end
word r[6] @40000
SS bs[20]
byte gi = 1
proc setgi(byte v)
    gi = v
end
proc t1(byte c, byte i)
    if c == 1
        r[0] = bs[i].x
    end
    r[1] = bs[i].x          ; c = 0: not computed before
    r[2] = bs[i].x
end
proc t2()
    r[3] = bs[gi].x         ; 100
    setgi(2)
    r[4] = bs[gi].x         ; 200
end
proc t3(byte i)
    byte ^p = @i
    r[5] = bs[i].x
    p^ = 2
    r[5] = bs[i].x          ; 200
end
proc main()
    byte j
    for j = 0 to 4
        bs[j].x = 100 * j
    end
    r[0] = 7
    t1(0, 3)
    t2()
    t3(1)
end
