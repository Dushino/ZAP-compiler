long r0 @40000
long r1 @40004
byte rb @40008
byte k @40009 = 0
word wa[8]
proc main()
    word^ wp = @wa
    word w = $FFFF
    r0 = $12345678
    wa[2] = $8000
    wp = wp + 1
    r1 = wp - @wa           ; expect 00000002
    r0 = -2
    if r0 == -2
        k = 1
    end
    rb = high(wa[2] + w)    ; expect 7F
end
