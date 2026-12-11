; Regression: values stored into a wider target are zero-extended from their own type.
; Before the fix a WORD/BYTE call, subscript, field, deref, builtin or unary result
; assigned to a LONG kept stale bytes of __MATH0; a WORD function returning
; CONST + byte used the caller's X as high byte; storing a WORD into an element of a
; large LONG array with a variable index crashed the compiler.
long r0 @40000
long r1 @40004
long r2 @40008
long r3 @40012
long r4 @40016
long r5 @40020
long r6 @40024
long r7 @40028
word r8 @40032
long r9 @40034
struct S
    byte a
    word wf
end
S gs
word gw[4]
long bl[70]

func word wf()
    return $1234
end

func byte bf()
    return $77
end

func word wpick(byte v)
    return $1000 + v
end

proc main()
    word w = $ABCD
    byte b = $EE
    byte i = 1
    word^ p = @w
    gs.wf = $4321
    gw[1] = $5678
    r0 = $FFFFFFFF
    r0 = wf()           ; 00001234
    r1 = $FFFFFFFF
    r1 = gw[i]          ; 00005678
    r2 = $FFFFFFFF
    r2 = ~b             ; FFFFFF11 (~ is computed in the target width, like -b)
    r3 = $FFFFFFFF
    r3 = high(w)        ; 000000AB
    r4 = $FFFFFFFF
    r4 = gs.wf          ; 00004321
    r5 = $FFFFFFFF
    r5 = p^             ; 0000ABCD
    r6 = $FFFFFFFF
    r6 = bf()           ; 00000077
    r7 = $FFFFFFFF
    r7 = b + 1          ; 000000EF (computed in 32 bits)
    r8 = w              ; X = $AB before the call
    r8 = wpick(2)       ; 1002
    bl[i] = w           ; large LONG array, WORD value
    r9 = bl[i]          ; 0000ABCD
end
