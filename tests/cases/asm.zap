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

;; case assembler-in-loops-and-ca65-conditionals  rule: BLOCK-3, BLOCK-7
; asm blocks inside loops change X or Y, an empty block, a block with a symbol and a condition of ca65 (from the older tests
; 330, 334, 381)
byte r1, r2, r3
proc with_asm()
    byte i
    r2 = 0
    for i = 0 to 6
        asm
            ldy #17
        end
        r2 += i
    end
end
proc main()
    byte i
    asm
    end
    r1 = 0
    for i = 0 to 4
        asm
            ldx #3
        end
        r1 += i
    end
    asm
VALUE = 3
        .if .not .definedmacro(foo)
        lda #VALUE
        sta _R3
        .endif
    end
    with_asm()
end
;; expect r1 = 6, r2 = 15, r3 = 3

;; case label-of-the-compiler-form-in-an-asm-block-stays  rule: BLOCK-1
; a label that looks like one of the compiler is kept in a block, also when nothing jumps to it
byte r = 0
proc main()
    asm
        nop
__ZAP_mine:
        nop
    end
    r = 1
end
;; expect r = 1
;; code main =1 ^__ZAP_mine:

;; case text-of-a-block-is-not-changed  rule: BLOCK-1
; `#0` in a string and the names that the compiler uses for itself (TMP0, MUL16) stay as they are written, also when the
; program uses the temporaries and the multiplication of the compiler
byte r
byte s
word w = 300
proc main()
    w = w * w
    asm
        JMP over
TMP0:
        .byte "a#0", "MUL16"
over:
        LDA TMP0+2
        STA _R
        LDA TMP0+7
        STA _S
    end
end
;; expect r = 48, s = 54

;; case byte-operator-in-front-of-a-sum  rule: ASM-1, BLOCK-1
; ca65 takes the high byte of $1234 first and adds 1 to it: neither the body of a routine nor a block may get parentheses
byte g
byte h
proc high_plus_one() #asm
    LDA #>$1234+1
    STA _G
    RTS
end
proc main()
    high_plus_one()
    asm
        LDA #>$1234+1
        STA _H
    end
end
;; expect g = $13, h = $13

;; case sum-in-decimal-mode-compared-with-zero  rule: BLOCK-8
; $80 + $80 = $60 and a carry, $99 + 1 = 0 and a carry; the Z of the 6502 behind the ADC is the one of the binary sum: 1 and 0
byte b = $80, c = $80, d = $99, one = 1, r = 5, s = 5
proc main()
    asm
        sed
    end
    b = b + c
    if b == 0
        r = 1
    else
        r = 2
    end
    d = d + one
    if d == 0
        s = 1
    else
        s = 2
    end
    asm
        cld
    end
end
;; expect b = $60, r = 2, d = 0, s = 1

;; case procedure-with-a-loop-called-from-a-block-in-a-loop  rule: BLOCK-7
; The block and the procedure both have to leave the counter of the other loop alone, wherever it is kept.
byte a[4] = {0, 0, 0, 0}, n = 0, r1, r2
proc p()
    byte k = 0
    while k < 5
        a[2] = a[2] + 1
        k += 1
    end
end
proc main()
    byte i = 0
    while i < 4
        n = n + 3
        asm
            jsr _P
        end
        i += 1
    end
    r1 = n
    r2 = a[2]
end
;; expect r1 = 12, r2 = 20

;; case procedure-with-a-loop-that-a-block-jumps-to  rule: BLOCK-7
byte a[4] = {0, 0, 0, 0}, n = 0, m = 0, r1, r2
proc p()
    byte k = 0
    while k < 5
        a[2] = a[2] + 1
        k += 1
    end
end
proc via() #asm
    inc _M
    jmp _P
end
proc main()
    byte i = 0
    while i < 4
        n = n + 3
        via()
        i += 1
    end
    r1 = n
    r2 = a[2]
end
;; expect r1 = 12, r2 = 20, m = 4

;; case block-changes-an-element-written-as-a-sum  rule: BLOCK-7
byte a[4] = {1, 2, 3, 4}, b[4] = {1, 2, 3, 4}, c[4] = {1, 2, 3, 4}, r, s, t
proc main()
    a[1] = 5
    b[1] = 5
    c[2] = 5
    asm
which = _B + 3 - 2
        inc _A+2-1
        inc which
        inc _C+1*2
    end
    r = a[1]
    s = b[1]
    t = c[2]
end
;; expect r = 6, s = 6, t = 6
