; ^ before a parenthesis or ~ is the XOR operator, after a pointer it is a dereference.
word r[8] @40000
proc main()
    word a = 240
    word b = 15
    word ^p = @a
    word ^q = @b
    r[0] = a ^ (b + 1)
    r[1] = (a + 1) ^ (b + 2)
    r[2] = a ^ ~b
    r[3] = (a) ^ b
    r[4] = p^ ^ q^
    r[5] = p^ ^ (b)
    r[6] = (p + 0)^ ^ (q + 0)^
    r[7] = (a & 48) ^ ~(b)
    (p + 0)^ = 5
end
