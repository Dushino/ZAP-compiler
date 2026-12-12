; Conditional directives of ca65 in ASM blocks next to those of ZAP.
.define USE_B
word r[4] @$9C40
proc main()
    r[0] = 0
    r[1] = 0
    asm
VALUE = 3
        .if VALUE > 2           ; ca65
            lda #11
        .else
            lda #12
        .endif
        sta $9C40
        .ifdef USE_B            ; ZAP
            .ifblank
                lda #21
            .elseif 1
                lda #22
            .else
                lda #23
            .endif
        .else
            .if 1
                lda #24
            .endif
        .endif
        sta $9C42
        .ifndef USE_B
            .if 0
                lda #31
            .endif
        .else
            lda #32
        .endif
        sta $9C44
        lda #0
        sta $9C45
        sta $9C47
        .if .not .definedmacro(foo)
            lda #4
        .endif
        sta $9C46
    end
end
