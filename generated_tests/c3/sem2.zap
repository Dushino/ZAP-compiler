long r0 @40000
long r1 @40004
word r2 @40008
proc main()
    word w = $0010
    word v = $0020
    long l = $00010000
    r0 = w - v          ; LONG target, word-word (negative)
    r1 = l - v          ; LONG - WORD
    r2 = w - v          ; WORD target, word-word
end
