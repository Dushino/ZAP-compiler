word r0 @40000
word r1 @40002
long r2 @40004
long r3 @40008
word r4 @40012
proc main()
    byte a = 200
    byte b = 100
    word w = $FFF0
    r0 = a + b          ; WORD target, byte+byte
    r1 = b - a          ; WORD target, byte-byte
    r2 = a + b          ; LONG target, byte+byte
    r3 = w + w          ; LONG target, word+word
    r4 = a & b          ; WORD target, byte&byte
end
