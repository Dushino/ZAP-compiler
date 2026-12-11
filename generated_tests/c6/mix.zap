; BYTE sub-expressions inside WORD / LONG / pointer expressions
word rw[6] @40000
long rl[2] @40012
byte rb[4] @40020
word wa[300]
proc main()
    byte a = 100
    byte b = 200
    word w = 1000
    long l = 100000
    word^ p = @wa
    word^ q
    rw[0] = (a - b) + w             ; 1000 - 100 = 900 = 0384
    rw[1] = w + (a - b)             ; 0384
    rl[0] = l + (a - b)             ; 100000 - 100 = 99900 = 0001863C
    q = p + (b - a)                 ; + 100 elements
    rw[2] = q - p                   ; 0064
    q = q + (a - b)                 ; - 100 elements
    rw[3] = q - p                   ; 0000
    if (a - b) + w == 900
        rb[0] = 1                   ; 01
    end
    if a - b < 0
        rb[1] = 1                   ; unsigned compare: never true
    end
    wa[b + a] = $1234               ; index 300 -> out of 300 elements? use 299: below
    wa[b + a - 1] = $5678           ; index 299
    rw[4] = wa[299]                 ; 5678
    rw[5] = wa[(a - b) + 300]       ; index 200 → 0
end
