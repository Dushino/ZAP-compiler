; a + f() + b: the running sum must not stay in __MATH0 while f() is called.
word a[8] = {100, 101, 102, 103, 104, 105, 106, 107}
word r[6] @40000
func word mul(word x)
    return x * x * 100 / 150
end
proc main()
    word g = 1000
    word i = 3
    word ^p = @a
    r[0] = g + mul(i) + 1       ; 1007
    r[1] = g - mul(i) + i       ; 997
    r[2] = g + a[i * 2] + 1     ; 1107
    r[3] = g + (p + i * 2)^ + 1 ; 1107
    r[4] = g + 1 + mul(i)       ; 1007
end
