; Regression: a local whose address is taken (@x) must keep its own storage.
; Before the fix it could share a liveness slot with a callee's parameter,
; so reading it back through the pointer after the call returned garbage.
byte r1 @40000 = 0
byte r2 @40001 = 0
byte r3 @40002 = 0

func byte pick(byte v)
    return v + 1
end

proc second()
    byte y = 5
    byte^ q = @y            ; address taken in an initializer
    r2 = pick(3)
    r2 = q^                 ; 5
end

proc main()
    byte x = 99
    byte^ p
    p = @x                  ; address taken in a statement
    r1 = pick(1)
    r1 = p^                 ; 99 = $63
    second()
    r3 = pick(x)            ; 100 = $64
end
