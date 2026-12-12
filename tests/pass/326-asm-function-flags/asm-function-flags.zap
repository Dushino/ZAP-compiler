; A function written in assembler (#asm) need not end with the processor flags of A.
word r[4] @$9C40
byte x = 5
func byte f() #asm
    lda _X
    ldx #0
    ldy #0
    rts
end
func byte g(byte a) #asm
    lda _G$A
    ldx #1
    rts
end
proc main()
    r[0] = 1
    if f()
        r[0] = 2
    end
    r[1] = 1
    if !g(0)
        r[1] = 2
    end
    r[2] = f() && g(3)
    r[3] = f() + 1
end
