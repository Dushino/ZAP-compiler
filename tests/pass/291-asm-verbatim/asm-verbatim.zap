; ASM blocks are emitted verbatim, also with -O1: instructions that look redundant to the
; optimizer (repeated loads, TAX / STX, branch over JMP, JMP to the next line) are kept.
byte v[8] @40000
byte len

proc t1()
    asm
        LDA #7
        TAX
        STX _V
        INX             ; X must be 7 here
        STX _V+1
    end
end
proc t2()
    asm
        LDX #$00
        LDA #$80
        ASL A           ; carry out
        BCC av_skip
        JMP av_set
av_skip:
        JMP av_end
av_set:
        INX
        STX _V+2
av_end:
    end
end
proc t3()
    asm
av_start:
        LDA #$00
        STA _V+3
        LDA #$00
        STA _V+3
        LDY #$00
        LDY #$00
        BEQ av_last
        JMP av_last
av_last:
        LDA #<(av_last - av_start)
        STA _LEN
    end
    v[4] = len                  ; 5 * 2 + 2 * 3 + 2 + 3 = 19 bytes: nothing was removed
end
proc main()
    t1()
    t2()
    t3()
end
