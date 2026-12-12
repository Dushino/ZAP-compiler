; Names used only in ASM blocks: procedures and functions (also from an #asm procedure),
; locals without #KEEP, constant tables; their locals do not share memory.
word r[6] @$9C40
byte g1 = 3
byte tab[3] = {7, 8, 9}

proc called()
    r[0] = r[0] + 1
end
func byte value(byte a)
    byte b = a + 1
    return b * 2
end
proc deep()
    byte q = 5
    r[2] = helper() + q
end
func byte helper()
    byte z = 100
    z = z + 1
    return z
end
proc irq() #keep #asm
    jsr _PURE
    rts
end
proc pure()
    r[3] = 77
end
proc compute()
    byte result = 0
    byte other = 9
    asm
        lda #42
        sta _COMPUTE$RESULT
        jsr _DEEP
        lda _TAB+1
        sta $9C48
        lda #0
        sta $9C49
    end
    other = other + 1
    r[1] = other
    asm
        lda _COMPUTE$RESULT
        sta $9C4A
        lda #0
        sta $9C4B
    end
end
proc main()
    r[0] = 0
    asm
        jsr _CALLED
        lda #4
        jsr _VALUE
        jsr _IRQ
    end
    compute()
end
