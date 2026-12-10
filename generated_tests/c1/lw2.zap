long r0 @40000
long r1 @40004
long r2 @40008
long r3 @40012
long r4 @40016
long r5 @40020
long r6 @40024
long r7 @40028
struct S
    byte a
    word wf
end
S gs
func byte bf()
    return $77
end
proc main()
    word w = $ABCD
    byte b = $EE
    word^ p = @w
    gs.wf = $4321
    r0 = $FFFFFFFF
    r0 = b + 1          ; byte binary: EF (byte wrap) or 0EF
    r1 = $FFFFFFFF
    r1 = -w             ; unary
    r2 = $FFFFFFFF
    r2 = ~b             ; unary on byte
    r3 = $FFFFFFFF
    r3 = high(w)        ; builtin
    r4 = $FFFFFFFF
    r4 = gs.wf          ; field
    r5 = $FFFFFFFF
    r5 = p^             ; deref
    r6 = $FFFFFFFF
    r6 = bf()           ; byte call
    r7 = $FFFFFFFF
    r7 = w >> 4         ; binary shift
end
