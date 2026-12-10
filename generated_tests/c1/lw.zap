long r0 @40000
long r1 @40004
long r2 @40008
long r3 @40012
long r4 @40016
word gw[4]
func word wf()
    return $1234
end
proc main()
    word w = $ABCD
    byte b = $EE
    byte i = 1
    r0 = $FFFFFFFF
    r1 = $FFFFFFFF
    r2 = $FFFFFFFF
    r3 = $FFFFFFFF
    r4 = $FFFFFFFF
    gw[1] = $5678
    r0 = w
    r1 = wf()
    r2 = gw[i]
    r3 = w + 1
    r4 = b
end
