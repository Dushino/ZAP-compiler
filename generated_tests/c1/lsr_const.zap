; LSR fill with constant RHS (A hoisted before loop) + 3-arg call variant
byte big[300]
byte r0 @40000 = 0
byte r1 @40001 = 0
byte r2 @40002 = 0

proc main()
    byte i
    for i = 0 to 10
        big[i] = 5
    end
    r0 = big[0]
    r1 = big[9]
    r2 = big[10]
end
