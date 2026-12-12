; Directive names in any case and with comments; END of an ASM block with a comment.
.DEFINE FLAG
.ifdef FLAG         ; defined above
byte a = 1
.Else               ; not used
byte a = 2
.EndIf ; FLAG
word r[2] @$9C40
proc main()
    asm             ; comment
        lda #5
        sta $9C42
        lda #0
        sta $9C43
    end             ; end of the block
    r[0] = a
end
