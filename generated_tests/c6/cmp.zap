; BYTE +/- compared against WORD; deref of pointer + BYTE difference
byte rb[8] @40000
word wa[4] = {$1111, $2222, $3333, $4444}
proc main()
    byte a = 100
    byte b = 200
    word w300 = 300
    word wn = $FF9C
    word^ p = @wa[2]
    word t
    if a + b == w300
        rb[0] = 1
    end
    if a - b == wn
        rb[1] = 1
    end
    if w300 == a + b
        rb[2] = 1
    end
    if wn == a - b
        rb[3] = 1
    end
    t = (p + (b - a - 101))^           ; p - 1 element -> $2222
    rb[4] = low(t)
    rb[5] = high(t)
    if a + b > 255
        rb[6] = 1
    end
    if a - b < w300
        rb[7] = 1
    end
end
