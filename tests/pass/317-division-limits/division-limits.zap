; Division and modulo with divisors around 128 and above (the remainder of WORD / BYTE needs
; 9 bits there), limit values of WORD and LONG, distance of pointers to large structs.
struct BIG
    byte a[200]
end
word r[43] @$9C40
word wv[5] = {60001, 65436, 65535, 32768, 255}
byte bv[4] = {127, 128, 129, 251}
BIG ^p = $2000
BIG ^q = $2000 + 200 * 37
long l

proc main()
    byte i
    byte j
    byte k = 0
    byte d
    word w
    for i = 0 to 5
        w = wv[i]
        for j = 0 to 4
            d = bv[j]
            r[k] = w / d
            r[k + 20] = 0
            r[k + 20] = w % d
            k = k + 1
        end
    end
    r[40] = q - p
    l = $FEDCBA98
    r[41] = l / $FE000001
    r[42] = l % $FE000001 / $400
end
