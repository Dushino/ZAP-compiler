; PEEK / POKE address forms: variable, variable + constant, variable + BYTE / WORD variable,
; pointer + offset, computed expressions and values with calls.
word r[16] @40000
word base
byte mem[16] @$5000
word gi = 3
func byte f(byte x)
    word w = x
    w = w * w * 3
    return x
end
proc main()
    word scr = $5000
    byte ^p = @mem
    byte j = 2
    byte v = 77
    base = $5000
    POKE(scr, 10)
    POKE(scr + 1, v)
    POKE(scr + j, 12)
    POKE(gi + scr, v + 1)
    POKE(p + 4, f(14))
    POKE(p + j + 3, 15)
    POKE(scr + f(6), f(16))
    POKE(base + j * 4 - 1, mem[j])
    POKE(scr + 300, 99)
    r[0] = PEEK(scr)            ; 10
    r[1] = PEEK(scr + 1)        ; 77
    r[2] = PEEK(j + scr)        ; 12
    r[3] = PEEK(scr + gi)       ; 78
    r[4] = PEEK(p + 4)          ; 14
    r[5] = PEEK(p + f(5))       ; 15
    r[6] = PEEK(base + 6)       ; 16
    r[7] = mem[7]               ; 12
    r[8] = PEEK(scr + 300)      ; 99
    r[9] = PEEK(scr + j) + PEEK(scr + 1)        ; 89
    j = 250
    scr = $5040
    POKE(scr + j, 5)
    r[10] = PEEK($513A)         ; 5
    mem[3] = 0
    if PEEK(scr - 61) || PEEK(scr + j) == 6
        r[11] = 1
    else
        r[11] = 2               ; 2
    end
end
