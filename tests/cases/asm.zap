; Procedures and functions in assembler (#ASM) and blocks: rules ASM and BLOCK.

;; case procedure-in-assembler  rule: ASM-1, ASM-2
; The body is emitted as written, with its own RTS; the parameter is _PUT$V.
byte g = 0
proc put(byte v) #asm
    LDA _PUT$V
    STA _G
    RTS
end
proc main()
    put(7)
end
;; expect g = 7
;; code put =1 \bRTS$

;; case results-of-functions-in-assembler  rule: ASM-3
byte rb
word rw
long rl
func byte fb() #asm
    LDA #$12
    RTS
end
func word fw() #asm
    LDA #$34
    LDX #$12
    RTS
end
func long fl() #asm
    LDA #$78
    STA __MATH0
    LDA #$56
    STA __MATH0+1
    LDA #$34
    STA __MATH0+2
    LDA #$12
    STA __MATH0+3
    RTS
end
proc main()
    rb = fb()
    rw = fw()
    rl = fl()
end
;; expect rb = $12, rw = $1234, rl = $12345678

;; case optimiser-keeps-an-assembler-body  rule: ASM-5
byte g
proc twice_load() #asm
    LDA #1
    LDA #1
    STA _G
    RTS
end
proc main()
    twice_load()
end
;; expect g = 1
;; code twice_load =2 \bLDA #1$

;; case segment-in-a-block  rule: BLOCK-2
; The block puts a table into RODATA; behind it the code goes on in CODE.
byte r
proc main()
    asm
        .segment "RODATA"
    table:
        .byte 7, 9
    end
    asm
        LDA table+1
        STA _R
    end
end
;; expect r = 9
;; code main >=1 \.segment "CODE"
