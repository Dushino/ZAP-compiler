; Operands that are calls, elements and dereferences: the left value must survive the
; evaluation of the right one (it used to wait in TMP1 / the assignment target).
word r[16] @40000
word a[8] = {100, 101, 102, 103, 104, 105, 106, 107}
byte b[8] = {1, 2, 3, 4, 5, 6, 7, 8}
word gt
func word mul(word x)
    return x * x * 100 / 150
end
func word rdgt(word x)
    return gt + x
end
proc main()
    word g = 1000
    word i = 3
    byte k = 5
    word ^p = @a
    word ^q
    word t
    r[0] = g & mul(i)           ; 1000 & 6 = 0
    r[1] = g | mul(i)           ; 1006
    r[2] = g ^ mul(i)           ; 1006
    r[3] = g << mul(2)          ; 1000 << 2 = 4000
    r[4] = g - a[i] * 2         ; 1000 - 206 = 794
    r[5] = g - mul(i) * 2       ; 988
    gt = 50
    gt = g + rdgt(1)            ; 1051
    r[6] = gt
    t = 7
    q = @t
    t = g + q^                  ; 1007
    r[7] = t
    r[8] = g + (@b[k] - @b[0])  ; 1005
    r[9] = k & b[k + 1]         ; 5 & 7 = 5
    r[10] = g + (a[i] - a[i - 1]) ; 1001
    r[11] = (g + a[i]) - (a[i + 1] + a[i + 2]) ; 1103 - 209 = 894
    r[12] = mul(i) - mul(2)     ; 6 - 2 = 4
    r[13] = g % mul(i)          ; 4
    r[14] = mul(g - 990) / mul(i) ; 66/6 = 11
    r[15] = (p + mul(2))^ + (p + k)^ ; 102+105 = 207
end
