; .incbin outside of a procedure: the bytes are between the routines, at the place of the directive
byte r[5] @$0600

proc first() #asm #keep
        lda _FIRST+16       ; the code has 7 bytes: this is data[9]
        sta _R
        rts
end
.incbin "data.bin"          ; 0123456789 and a line feed
.INCBIN "data.bin"

proc main()
    byte i
    byte ^p = @first

    first()                 ; '9'
    for i = 0 to 4
        r[i + 1] = p[16 + i]        ; '9', line feed, '0', '1' of the second one
    end
end
