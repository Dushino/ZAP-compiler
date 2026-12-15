; -O1: a value that an ASM block stores at its end is still in the register, the load behind the block is
; not needed.  Only the instructions behind the last label of the block count.
byte r[16] @$9C40
byte v, w
volatile byte vol
word total

; the function of the user's example: both paths end with the store
func byte convert(byte ch)
    asm
                    lda _CONVERT$CH
                    asl a
                    adc #$c0
                    bpl convert_ok
                    eor #$40
convert_ok:         lsr a
                    bcc convert_end
                    eor #$80
convert_end:
                    sta _CONVERT$CH
    end
    return ch
end

; stored in X and Y
func byte registers(byte a)
    byte b, c
    asm
        ldx _REGISTERS$A
        inx
        stx _REGISTERS$B
        ldy #7
        sty _REGISTERS$C
    end
    return b * 10 + c
end

; the variable changes after the store
func byte changed(byte a)
    asm
        lda _CHANGED$A
        asl a
        sta _CHANGED$A
        inc _CHANGED$A
    end
    return a
end

; the store is not always executed
func byte skipped(byte a)
    asm
        lda #1
        ldx _SKIPPED$A
        beq skipped_end
        sta _SKIPPED$A
        lda #99
skipped_end:
    end
    return a
end

; the register changes after the store
func byte reloaded(byte a)
    asm
        lda _RELOADED$A
        sta _V
        lda #200
        sta _W
        lda #50
    end
    return v + w
end

; an unknown instruction (data): nothing is known
func byte data(byte a)
    asm
        lda _DATA$A
        sta _V
        .byte $A9, 33
    end
    return v
end

; the flags of the value are needed behind the block
func byte tested(byte a)
    asm
        lda _TESTED$A
        sta _V
        ldx #1
    end
    if v == 0
        return 11
    end
    return 22
end

proc main()
    byte k
    r[0] = convert($41)
    r[1] = convert($C1)
    r[2] = convert($20)
    r[3] = registers(3)
    r[4] = changed(5)
    r[5] = skipped(0)
    r[6] = skipped(9)
    r[7] = reloaded(20)
    r[8] = data(44)
    r[9] = tested(0)
    r[10] = tested(3)
    for k = 0 to 5
        asm
            lda _MAIN$K
            sta _V
        end
        total += v
    end
    r[11] = low(total)
    asm
        lda #77
        sta _VOL
    end
    r[12] = vol
    r[13] = vol
end
