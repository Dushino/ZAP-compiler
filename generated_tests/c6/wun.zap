word r[5] @40000
byte b1 = 200
byte b2 = 100
word w2 = 300
proc main()
    word t
    t = -b2
    r[0] = t
    t = b1 << 1
    r[1] = t
    t = b1 ^ w2
    r[2] = t
    t = (b1 - w2) & b2
    r[3] = t
end
