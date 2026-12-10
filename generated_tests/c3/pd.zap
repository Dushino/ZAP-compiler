word r0 @40000
word r1 @40002
long r2 @40004
word r3 @40008
struct P3
    byte a
    byte b
    byte c
end
word wa[8]
P3 pa[4]
proc main()
    word^ wp = @wa
    word^ wq = @wa
    P3^ pp = @pa
    wp = wp + 3
    r0 = wp - @wa           ; 3
    r1 = wp - wq            ; 3
    r2 = wp - @wa           ; 00000003
    pp = pp + 2
    r3 = pp - @pa           ; 2 (element size 3)
end
