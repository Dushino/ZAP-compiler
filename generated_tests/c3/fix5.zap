; Regressions: pointer difference is the distance in ELEMENTS (also into LONG and for
; struct^ of odd size), LONG == negative constant, high() of an expression in a BYTE
; assignment (the argument must not be narrowed to 8 bits).
struct P3
    byte a
    byte b
    byte c
end
word d0 @40000
word d1 @40002
long d2 @40004
word d3 @40008
long n0 @40012
byte hb @40016
byte k @40017 = 0
word wa[8]
P3 pa[4]

proc main()
    word^ wp = @wa
    word^ wq = @wa
    P3^ pp = @pa
    word w = $FFFF
    wp = wp + 3
    d0 = wp - @wa           ; 0003
    d1 = wp - wq            ; 0003
    d2 = wp - @wa           ; 00000003
    pp = pp + 2
    d3 = pp - @pa           ; 0002 (element size 3)
    n0 = -2                 ; FFFFFFFE
    if n0 == -2
        k = 1
    end
    wa[2] = $8000
    hb = high(wa[2] + w)    ; 7F
end
