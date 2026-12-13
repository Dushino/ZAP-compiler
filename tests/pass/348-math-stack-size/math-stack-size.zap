; __MATH_STACK has only as many bytes as the program uses.  Every procedure needs a different number
; of them, up to the limit of 32; the variables around it must keep their values.
long r[14] @$9C40
long a
word w, v
byte before #zp
byte after #zp

proc shallow()
    long x = 1234567
    r[0] = (a + 1) ^ (a + 2)
    r[1] = (a + 1) ^ ((a + 2) * (a + 3))
    r[2] = x
end

proc middle(long x)
    long y = 89
    r[3] = (a + 1) ^ ((a + 2) * ((a + 3) ^ (a + 4)))
    r[4] = (a + 1) ^ ((a + 2) * ((a + 3) ^ ((a + 4) * ((a + 5) ^ (a + 6)))))
    r[5] = x - y
end

proc full(long x, word z)
    r[6] = (a + 1) ^ ((a + 2) * ((a + 3) ^ ((a + 4) * ((a + 5) ^ ((a + 6) * ((a + 7) ^ (a + 8)))))))
    r[7] = (a + 1) ^ ((a + 2) * ((a + 3) ^ ((a + 4) * ((a + 5) ^ ((a + 6) * ((a + 7) ^ ((a + 8) * (a + 9))))))))
    r[8] = x + z
end

; both sides of a comparison are computed: 2 bytes, also inside of another expression
proc compare()
    byte n = 0
    if (w + v) * 3 > (w - v) * (v - 4)
        n += 1
    end
    if (w + v) * 3 < (w - v) * (v - 4)
        n += 2
    end
    r[9] = n
    r[10] = (a + 1) ^ ((a + 2) * ((w + v) * 3 > (w - v) * (v - 4)))
end

proc main()
    before = $5A
    after = $A5
    a = 70000
    w = 500
    v = 7
    shallow()
    middle(7654321)
    full(99999999, 12345)
    compare()
    r[11] = before
    r[12] = after
    r[13] = a + w + v
end
