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

;; case tail-call-of-a-routine-that-removes-its-return-address  rule: BLOCK-1
byte a = 0

proc leave()
    asm
        pla
        pla
        rts
    end
end

proc inner()
    a += 1
    leave()
end

proc outer()
    inner()
    a += 10
end

proc main()
    outer()
    a += 100
end
;; expect a = 111

;; case depth-of-the-stack-in-a-routine-called-at-the-end-of-another-one  rule: BLOCK-1
; Every way to TSX: in the routine, in one that its block calls, in a macro, in a scope of ca65
byte s0, s1, s2, s3, s4, d1, d2, d3, d4
byte n = 0
proc macros() #asm
    rts
.macro remember place
    tsx
    stx place
.endmacro
end
proc look1()
    asm
        tsx
        stx _S1
    end
end
proc look2()
    asm
        jsr _LOOK1
        lda _S1
        sta _S2
    end
end
proc look3()
    asm
        remember _S3
    end
end
proc look4()
    asm
        jmp behind
    .scope tools
    look:
        tsx
        stx _S4
        rts
    .endscope
    behind:                     ; (older versions of ca65 know a scope only behind it)
        jsr tools::look
    end
end
proc via1()
    n += 1
    look1()
end
proc via2()
    n += 1
    look2()
end
proc via3()
    n += 1
    look3()
end
proc via4()
    n += 1
    look4()
end
proc main()
    macros()
    via2()
    via1()
    via3()
    via4()
    asm
        tsx
        stx _S0
    end
    d1 = s0 - s1
    d2 = s0 - s2
    d3 = s0 - s3
    d4 = s0 - s4
end
;; expect d1 = 4, d2 = 6, d3 = 4, d4 = 6, n = 4

;; case results-of-functions-called-in-a-block  rule: CALL-16
; Only the block calls them: their results are in A, in A / X and in __MATH0.
byte b = 7, rb
word w = $1234, rw
long l = $12345678, rl
func byte fb()
    return b + 1
end
func word fw()
    return w + $0101
end
func long fl()
    return l + $01010101
end
proc main()
    b = 9
    asm
        jsr _FB
        sta _RB
        jsr _FW
        sta _RW
        stx _RW+1
        jsr _FL
        lda __MATH0
        sta _RL
        lda __MATH0+1
        sta _RL+1
        lda __MATH0+2
        sta _RL+2
        lda __MATH0+3
        sta _RL+3
    end
end
;; expect rb = 10, rw = $1335, rl = $13355779, b = 9

;; case procedure-called-through-names-of-the-assembler  rule: BLOCK-7
; .proc, .scope, an equate and an unnamed label: all of them lead to P, which changes n and m
byte n = 0, m = 0, r1, r2, r3, r4, r5
proc p()
    n += 1
    m = 7
end
proc start()
    n = 5
    m = 1
end
proc helpers() #asm
    rts
.proc local
    jsr _P
    rts
.endproc
.scope tools
deep:
    jsr _P
    rts
.endscope
.scope others
twice:
    rts
.endscope
.proc twice
    jsr _P
    rts
.endproc
alias = _P
end
proc main()
    helpers()
    n = 5
    m = 1
    asm
        jsr local
    end
    r1 = n + m
    n = 5
    m = 1
    asm
        jsr tools::deep
    end
    r2 = n + m
    n = 5
    m = 1
    asm
        jsr alias
    end
    r3 = n + m
    n = 5
    m = 1
    asm
        jmp :++
:       jsr _P
        rts
:       jsr :--
    end
    r4 = n + m
    n = 5
    m = 1
    asm
        jsr twice
    end
    r5 = n + m
end
;; expect r1 = 13, r2 = 13, r3 = 13, r4 = 13, r5 = 13

;; case label-in-the-middle-of-a-procedure-as-a-second-entry  rule: BLOCK-7
; Other blocks call it and jump to it: what they rely on is what the code behind the label changes.
byte n = 0, m = 0, k = 0, l = 0, i = 2, j = 5
byte a[4] = {1, 1, 1, 1}, b[4] = {1, 1, 1, 1}, d[4] = {1, 1, 1, 1}
byte c[8] = {1, 1, 1, 1, 1, 1, 1, 1}
long big = $01020304, r = 0
proc g()
    c[n] = c[j] + 1
    c[n + m] = c[n] + 1
    asm
        ldx #3
        ldy #4
    middle:
        nop
    end
    m = 5
    k = n
    l = 5
    c[7] = k
    c[6] = 5
end
proc h()
    k = 7
    asm
        jmp middle
    end
end
func long f(byte x)
    n = x
    asm
    second:
        nop
    end
    return big + 1
end
proc main()
    g()
    a[i] <<= 1
    asm
        jsr middle
    end
    b[i] <<= 1
    a[i] <<= 1
    h()
    d[i] <<= 1
    r = f(1)
    big += $10
    asm
        jsr second
        lda __MATH0
        sta _R
    end
end
;; expect a = {1, 1, 4, 1}, b = {1, 1, 2, 1}, d = {1, 1, 2, 1}, r = $01020315

;; case result-of-a-function-called-at-a-label-in-its-middle  rule: CALL-16, BLOCK-7
; Only the block uses the result: it stays in MATH0 at the end of the function.
long big = $01020304, r = 0
byte n = 0
func long f()
    n += 1
    asm
    inside:
        nop
    end
    return big + 1
end
proc main()
    asm
        jsr inside
        lda __MATH0
        sta _R
        lda __MATH0+1
        sta _R+1
        lda __MATH0+2
        sta _R+2
        lda __MATH0+3
        sta _R+3
    end
    f()
end
;; expect r = $01020305, n = 1

;; case index-in-a-register-in-front-of-a-label-that-another-block-calls  rule: BLOCK-7
; The code behind the block cannot rely on the index in Y, although the block itself does not change it.
byte n = 0, k = 3
byte a[4] = {1, 1, 1, 1}
proc show()
    a[k] = 5
    asm
    again:
        inc _N
    end
    a[k] = 6
end
proc main()
    show()
    a[3] = 7
    asm
        ldx #1
        ldy #1
        jsr again
    end
end
;; expect n = 2, a = {1, 1, 1, 6}

;; case name-of-the-operating-system-that-is-a-label-in-a-scope-too  rule: BLOCK-7
byte x = 3, r1, r2
proc main()
    asm
        jmp behind
    .scope tools
    call:
        rts
    .endscope
    ; (a routine outside of the program)
    behind:
        lda #$A9            ; lda #7 / ldx #9 / ldy #1 / rts
        sta $0610
        lda #7
        sta $0611
        lda #$A2
        sta $0612
        lda #9
        sta $0613
        lda #$A0
        sta $0614
        lda #1
        sta $0615
        lda #$60
        sta $0616
    end
    r1 = x
    asm
call = $0610
        jsr call
    end
    r2 = x
end
;; expect r1 = 3, r2 = 3
;; writes $0610-$0616

;; case loop-one-byte-longer-than-a-branch-back-reaches  rule: BLOCK-1, WHILE-2
; with 117 bytes in the block instead of 118 (the DEC does not count) one branch would be enough
volatile byte a #BSS
byte r = 0 #BSS
proc main()
    a = 3
    repeat
        asm
        DEC _A
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        NOP
        end
        r += 1
    until a == 0
end
;; expect r = 3
;; code main =1 \bJMP\b|\bBRA\b

;; case branch-one-byte-longer-than-a-branch-forward-reaches  rule: BLOCK-1, IF-1
; from the test of b behind the else part, on the 6502
volatile byte a = 1 #BSS
volatile byte b = 0 #BSS
byte r = 0 #BSS
proc main()
    if a
        if b
            r = 1
        end
    else
        asm
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        BIT $C000
        end
    end
    r += 2
end
;; expect r = 2

;; case branch-over-jumps-through-a-vector  rule: BLOCK-1, IF-1
; JMP ($FFFC) has three bytes, LDA (zp),Y only two
byte a = 1, r = 0
proc main()
    if a == 0
        asm
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        JMP ($FFFC)
        end
    end
    r += 2
end
;; expect r = 2

;; case branch-over-instructions-with-pointers  rule: BLOCK-1, IF-1
; LDA (zp),Y has two bytes: one branch reaches the end of the block
byte a = 1, r = 0
proc main()
    if a == 0
        asm
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        AND ($80),Y
        end
    end
    r += 2
end
;; expect r = 2
;; code main =0 \bJMP\b

;; case constants-in-a-block  rule: BLOCK-6, CONST-4
; A constant is an equate with the bits of its type
const byte K = 7
const byte MASK = ~5
const byte MINUS = -3
const word W = $1235
const word FAR = ~$0F
const long L = $12345679
byte r1, r2, r3, r4, r5, r6, r7, r8
proc main()
    asm
        lda #_K
        sta _R1
        lda #_MASK
        sta _R2
        lda #_MINUS
        sta _R3
        lda #<_W
        sta _R4
        lda #>_W
        sta _R5
        lda #>_FAR
        sta _R6
        lda #^_L
        sta _R7
        lda #<_FAR
        sta _R8
    end
end
;; expect r1 = 7, r2 = $FA, r3 = $FD, r4 = $35, r5 = $12, r6 = $FF, r7 = $34, r8 = $F0

;; case constant-of-a-routine-in-its-block  rule: BLOCK-6, CONST-4
; Its name is a number, too, and not the place of a variable
;; expect n = 8
byte n = 3
proc main()
    const byte K = 5
    byte x = n
    asm
        lda #_MAIN$K
        sta _N
    end
    n = n + x
end

;; case local-variable-that-another-routine-reads-in-its-block  rule: BLOCK-6, DECL-15
; x shares its place neither with y (its value is needed behind the call) nor with z of reader()
;; expect n = {5, 3, 8}
byte n[3], g = 3
proc reader()
    byte z = g
    z += g
    n[2] = z + 2
    asm
        lda _MAIN$X
        sta _N
    end
end
proc main()
    byte x, y
    y = g
    x = 5
    reader()
    n[1] = y
end

;; case local-variable-that-only-another-routine-uses  rule: BLOCK-6, DECL-9
; Its place and its initial value stay in the program
;; expect n = {5, 3}
byte n[2], g = 3
proc reader()
    asm
        lda _MAIN$X
        sta _N
    end
end
proc main()
    byte y = g
    byte x = 5
    reader()
    n[1] = y
end

;; case local-variable-that-another-routine-writes-in-its-block  rule: BLOCK-7, FOR-6, DECL-15
; In a loop, its value is read again behind every call, but the bound of the loop is evaluated once
;; expect n = {3, 6}
byte n[2] = {0, 0}
proc writer()
    asm
        inc _MAIN$X
    end
end
proc main()
    byte x = 3, i
    for i = 0 to x
        writer()
        n[0] += i
    end
    n[1] = x
end

;; case local-variable-that-a-handler-writes-in-its-block  rule: IRQ-3, FOR-6
; The bound of the loop is evaluated once, although no statement of the loop can change x
;; irq 400
;; writes $FFFE-$FFFF
;; expect n = 19900, seen = 100
volatile byte done = 0
word n = 0
byte seen
word irq_vector @$FFFE
proc tick() #interrupt
    done = 1
    asm
        lda #100
        sta _MAIN$X
    end
end
proc main()
    byte x = 200, i
    irq_vector = @tick
    asm
        cli
    end
    for i = 0 to x
        n += i
    end
    while done == 0
    end
    seen = x
end

;; case parameter-that-an-argument-writes-in-its-block  rule: CALL-22, BLOCK-7
; g() writes the parameters of f() in memory: the values of the arguments in front of it have to wait
;; expect r = 51, s = 9
byte r, s
byte x = 50
func byte f(byte a, byte b, byte c, byte d, byte e)
    return a + b + c + d - e
end
func byte g()
    asm
        lda #9
        sta _F$D
        sta _F$E
    end
    s = 9
    return 5
end
proc main()
    r = f(1, 2, 3, x, g())
end

;; case local-counter-that-a-handler-reads-in-its-block  rule: BLOCK-6, FOR-10
; The handler finds the number of the pass in s (about 50), not that of the passes that are left
;; irq 700
;; writes $FFFE-$FFFF
;; expect n = 250, small = 1
volatile byte done = 0
byte n = 0, seen = 0, small = 0
word irq_vector @$FFFE
proc tick() #interrupt
    done = 1
    asm
        lda _MAIN$S
        sta _SEEN
    end
end
proc main()
    byte s
    irq_vector = @tick
    asm
        cli
    end
    for s = 0 to 250
        n += 1
    end
    while done == 0
    end
    if seen > 10 && seen < 100
        small = 1
    end
end

;; case negative-constants-in-a-block  rule: CONST-4, TYPE-4
; Their names are numbers for the assembler with the bits of their type.
const byte B = -1
const word W = -2
byte r, lo, hi
proc main()
    asm
        lda #_B
        sta _R
        lda #<_W
        sta _LO
        lda #>_W
        sta _HI
    end
end
;; expect r = $FF, lo = $FE, hi = $FF

;; case places-of-intermediate-results-in-a-block  rule: ASM-3, BLOCK-6
;; code * =1 ^__MATH_STACK:\s+\.res 7$
; __MATH_STACK has as many bytes as the program names, all 32 when an index is used; no variable shares them
byte g        #ZP
byte r
proc main()
    g = 1
    asm
        lda #5
        sta __MATH_STACK+6       ; __MATH_STACK+20 is only a comment
; so is __MATH_STACK,X
        lda __MATH_STACK+6
        sta _R
    end
    r += g
end
;; expect r = 6

;; case one-byte-of-the-intermediate-results-in-a-block  rule: ASM-3, BLOCK-6
;; code * =1 ^__MATH_STACK:\s+\.res 1$
byte g        #ZP
byte r
proc main()
    g = 1
    asm
        lda #5
        sta __MATH_STACK
        lda __MATH_STACK
        sta _R
    end
    r += g
end
;; expect r = 6

;; case intermediate-results-with-an-index-in-a-block  rule: ASM-3, BLOCK-6
;; code * =1 ^__MATH_STACK:\s+\.res 32$
byte g        #ZP
byte r
proc main()
    g = 1
    asm
        ldx #31
        lda #5
        sta __MATH_STACK,x
        lda __MATH_STACK,x
        sta _R
    end
    r += g
end
;; expect r = 6

;; case label-at-the-start-of-the-program  rule: BLOCK-6
; GLOBAL_START is the address where the program begins
byte r1, r2
proc main()
    asm
        lda #<GLOBAL_START
        sta _R1
        lda #>GLOBAL_START
        sta _R2
    end
end
;; expect r1 = 0, r2 = $40

;; case code-at-a-fixed-address-calls-a-procedure  rule: BLOCK-7
; The program gives the address of `handler` to code at a fixed address, as to the operating system: this code can call it
;; expect n = 7
;; expect seen = 1
;; writes $0600-$0602
byte g, n, seen

proc handler()
    seen = g
    g = 7
end

proc main()
    poke($0600, $4C)                ; JMP handler
    poke($0601, low(@handler))
    poke($0602, high(@handler))
    g = 1
    asm
        jsr $0600
    end
    n = g
    g = 2
end

;; case procedure-behind-a-pushed-address  rule: BLOCK-7
; RTS goes to the address on the stack: the variables of `handler` and those that it calls are read and changed there
;; expect n = 13
;; expect seen = 5
;; expect r = 30
byte g, n, seen, r
word vector

proc deeper(byte a, byte b)
    g = a * b + 1
end

proc handler()
    byte i, sum = 0
    seen = g
    for i = 1 to 4
        sum += i
    end
    deeper(sum, 2)
end

proc call_vector()
    asm
        lda _VECTOR+1
        pha
        lda _VECTOR
        pha
        rts
    end
end

proc main()
    byte x = 10, y = 20
    vector = @handler - 1
    g = 5
    call_vector()
    n = g
    r = x + y
end

;; case unknown-code-does-not-read-the-variables-of-its-callers  rule: FOR-3
; Nobody reads the last value of `i`: `call_vector` jumps to an unknown place, but that code cannot know this variable
;; expect a = {0, 0, 0, 9, 0}
;; expect n = 1
;; only O1, 6502-O1
;; code test =0 LDA #\$F5
byte a[5] = {0, 0, 0, 0, 0}
byte n = 0
word vector

proc handler()
    n += 1
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc finish()
    call_vector()
end

proc test()
    word i
    for i = 1 to 501
        a[3] = 9
    end
    finish()
end

proc main()
    vector = @handler
    test()
end

;; case unknown-code-that-uses-the-variable-of-its-caller  rule: BLOCK-7, DECL-15
; The address of `reader` is used, and its block names the variable of `test`
;; expect n = 5
byte n
word vector

proc reader()
    asm
        lda _TEST$I
        sta _N
    end
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc test()
    byte i = 5
    call_vector()
    i = 6
end

proc main()
    vector = @reader
    test()
end

;; case macro-that-calls-a-procedure-behind-a-vector  rule: BLOCK-4, BLOCK-7
; What a macro of the assembler does is not known: it can use every variable
;; expect n = 7
byte g, n
word vector

proc handler()
    g += 5
end

proc call_vector()
    asm
        .macro go
            jmp (_VECTOR)
        .endmacro
        go
    end
end

proc main()
    vector = @handler
    g = 2
    call_vector()
    n = g
    g = 0
end

;; case address-behind-the-jump-pushed-as-return-address  rule: BLOCK-7
; `handler` returns to the instructions behind the RTS that called it, and they call `last`
;; expect n = 12
byte g, n

proc handler()
    g += 3
end

proc last()
    g += 4
end

proc both()
    asm
        lda #>(*+12)
        pha
        lda #<(*+9)
        pha
        lda #>(_HANDLER-1)
        pha
        lda #<(_HANDLER-1)
        pha
        rts
        jsr _LAST
    end
end

proc main()
    g = 5
    both()
    n = g
    g = 1
end

;; case vector-changed-between-two-jumps-through-it  rule: BLOCK-7
; JMP (vector) reads the variable: both addresses are stored
;; expect n = 21
byte n = 0
word vector

proc first()
    n += 1
end

proc second()
    n += 20
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc main()
    vector = @first
    call_vector()
    vector = @second
    call_vector()
    vector = 0
end

;; case variable-that-a-block-only-loads-and-a-store-through-a-pointer  rule: BLOCK-7, PTR-1
; The block names x and p directly, only the address of y is used: x keeps its value over p^ = 7, y does not
;; expect n = {5, 7, 6}
byte x, y
byte ^p
byte n[3]

proc block()
    asm
        ldy #1
        lda _X
        sta _N,y
        lda #<_Y
        sta _P
        lda #>_Y
        sta _P+1
    end
end

proc main()
    n[0] = 0
    x = 5
    y = 3
    block()
    p^ = 7
    n[0] = x
    n[1] = y
    x = 6
    n[2] = x
    x = 0
end

;; case vector-to-a-local-label-of-another-block  rule: BLOCK-7
; Only the vector leads to `@changed`: what `last` changes there is read again behind the jump
;; expect n = 5
byte h, n
word vector

proc last()
    h += 4
end

proc install()
    asm
        lda #<@changed
        sta _VECTOR
        lda #>@changed
        sta _VECTOR+1
        rts
@changed:
        jsr _LAST
    end
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc main()
    install()
    h = 1
    call_vector()
    n = h
    h = 2
end

;; case machine-code-in-an-array  rule: BLOCK-7
; What the program calls there is not known: it changes A and the variable whose address it contains
;; expect n = {5, 5, 7}
byte code[8]
byte g, n[3]

proc call_code()
    asm
        jsr _CODE
    end
end

proc main()
    code[0] = $A9                   ; LDA #7
    code[1] = 7
    code[2] = $8D                   ; STA g
    code[3] = low(@g)
    code[4] = high(@g)
    code[5] = $60                   ; RTS
    n[0] = 5
    call_code()
    n[1] = 5
    n[2] = g
end

;; case jump-into-an-array-with-something-on-the-stack  rule: BLOCK-7
; The code in the array takes A from the stack and stores it: PLA / STA g / RTS
;; expect n = {5, 3}
byte code[5]
byte g, n[2]

proc call_code()
    asm
        lda #3
        pha
        jmp _CODE
    end
end

proc main()
    code[0] = $68
    code[1] = $8D
    code[2] = low(@g)
    code[3] = high(@g)
    code[4] = $60
    n[0] = 5
    call_code()
    n[1] = g
    g = 0
end

;; case what-a-routine-behind-a-vector-calls  rule: BLOCK-7, PROG-7
; Only `show`, called by `handler`, reads g; JMP and RTS lead there
;; expect n = {5, 6}
;; expect i = 2
byte g, n[2], i = 0
word vector

proc show()
    n[i] = g
    i += 1
end

proc handler()
    show()
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc push_address()
    asm
        lda #>(_HANDLER-1)
        pha
        lda #<(_HANDLER-1)
        pha
        rts
    end
end

proc main()
    vector = @handler
    g = 5
    call_vector()
    g = 6
    push_address()
    g = 1
end

;; case address-that-ca65-computes-in-a-routine-behind-a-vector  rule: BLOCK-7
; `handler` changes an element whose place only the assembler knows
;; expect n = {1, 7}
byte a[4]
byte n[2]
word vector

proc handler()
    asm
        OFFSET = 1
        lda #7
        sta _A+OFFSET*2
    end
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc main()
    vector = @handler
    a[2] = 1
    n[0] = a[2]
    call_vector()
    n[1] = a[2]
    a[2] = 0
end

;; case routine-that-takes-its-return-address-first  rule: BLOCK-7
; What it does with the address in X and Y is not known, the assignment behind it counts nevertheless
;; expect n = 9
byte g, n

proc aside()
    asm
        pla
        tax
        pla
        tay
        lda #9
        sta _G
        tya
        pha
        txa
        pha
    end
end

proc main()
    g = 1
    aside()
    n = g
    g = 0
end

;; case loop-that-pulls-the-return-address  rule: BLOCK-7
; `leave` pulls three bytes of its own and its return address: it ends its caller, too, and g is 7 then
;; expect n = 7
byte g, n

proc leave()
    asm
        ldx #3
@push:  pha
        dex
        bne @push
        ldx #5
@pull:  pla
        dex
        bne @pull
    end
end

proc inner()
    g = 7
    leave()
    g = 8
end

proc main()
    g = 0
    inner()
    n = g
    g = 1
end

;; case jump-to-a-label-in-a-scope-of-ca65  rule: BLOCK-2, BLOCK-7
; The place behind `tools::done` is not known to the compiler
;; expect n = {9, 9}
byte g, n[2]

proc known()
    asm
        .scope tools
done:   lda #9
        sta _G
        rts
        .endscope
    end
end

proc jump()
    asm
        jmp tools::done
    end
end

proc main()
    known()
    n[0] = g
    g = 1
    jump()
    n[1] = g
    g = 0
end

;; case macro-that-makes-the-name-of-a-routine  rule: BLOCK-4, BLOCK-7
; ca65 puts the name `_MAIN` together: no text of the program says that its address is used.  The vector leads to main() again
;; expect n = 9
byte g, n, second = 0
word vector

proc install()
    asm
        .macro set_vector name
        lda #<.ident(.concat("_", name))
        sta _VECTOR
        lda #>.ident(.concat("_", name))
        sta _VECTOR+1
        .endmacro
        set_vector "MAIN"
    end
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc main()
    if second
        g = 9
        return
    end
    second = 1
    install()
    g = 1
    call_vector()
    n = g
    g = 0
end

;; case code-behind-a-jump-whose-address-is-on-the-stack  rule: BLOCK-7
; `handler` returns to the instruction behind the jump (`*+8` and `*+5` are the address in front of it)
;; expect n = 2
;; expect calls = 1
byte g, n, calls = 0
word vector

proc handler()
    calls += 1
end

proc both()
    asm
        lda #>(*+8)
        pha
        lda #<(*+5)
        pha
        jmp (_VECTOR)
        inc _G
    end
end

proc main()
    vector = @handler
    g = 1
    both()
    n = g
    g = 0
end

;; case what-unknown-code-does-not-change  rule: BLOCK-7
; -O1: behind each of the first three calls g has its known value.  Only `helper` and `increase` change it, and nothing leads there: they only stand
; behind a jump and behind `handler`.  Data are behind the RTS of `pushed`, whose address is used, and `table` is no code either; `fixed` jumps to a number;
; `count`, whose address is used, too, takes only its own value from the stack behind its jumps
;; expect n = {5, 5, 5, 6}
;; writes $0600
;; code main =0 LD. _G\b
;; only O1, 6502-O1
byte g, n[4], calls = 0
word vector

proc handler() #asm
    inc _CALLS
    rts
end

func byte one()
    return 1
end

proc count()
    calls = one() + (calls && one())
end

proc increase()
    asm
        jsr helper
    end
end

proc jump()
    asm
        jmp (_VECTOR)
helper: inc _G
        rts
    end
end

proc pushed()
    asm
        pha
        pla
        lda #>(_HANDLER-1)
        pha
        lda #<(_HANDLER-1)
        pha
        rts
        .byte 1, 2, 3
    end
end

proc fixed()
    asm
        lda #<table
        ldx #>_PUSHED
        ldy #<_COUNT
        jmp $0600
table:  .byte 1, 2, 3
    end
end

proc main()
    poke($0600, $60)                ; RTS
    vector = @handler
    g = 5
    jump()
    n[0] = g
    pushed()
    n[1] = g
    fixed()
    n[2] = g
    increase()
    asm
        lda _G
        sta _N+3
    end
end

;; case stores-that-no-called-routine-needs  rule: PROG-7
; -O1: `first` is not reached through the pointer of `through`, and `plain` (with instructions of its own, but no jump) reads neither `first`
; nor x, although the address of x is used: 90 and 91 are not stored, 5 and 6 are read behind the pointer
;; expect n = {5, 6, 7}
;; expect k = 3
;; expect first = 2
;; code main =0 #\$(5A|5B)\b
;; code main =1 #\$05
;; code main =1 #\$06
;; only O1, 6502-O1
byte first = 0
byte x
byte n[3]
byte k = 0
byte ^p

proc through()
    n[k] = p^
    k += 1
end

proc plain()
    while k != 3
        k += 1
    end
    asm
        lda #7
        sta _N+2
    end
end

proc main()
    p = @x
    first = 90
    x = 5
    through()
    x = 6
    through()
    first = 91
    x = 90
    plain()
    x = 1
    first = 2
end

;; case value-for-a-routine-in-front-of-the-one-that-is-called  rule: PROG-7
; -O1: `outer` needs g only for `inner`, which stands in front of it, and only in the second round of its loop
;; expect n = {5, 6}
byte g, n[2]

proc inner(byte i)
    n[i] = g
end

proc outer()
    byte i
    for i = 0 to 2
        if i
            inner(i - 1)
        end
        inner(i)
    end
end

proc main()
    g = 5
    outer()
    n[0] = g
    g = 6
    outer()
    n[0] = 5
    g = 1
end

;; case address-of-code-without-a-name  rule: BLOCK-7
; `*` is the address of the instruction: the vector leads to `inc _G` behind the JMP, then to `inc _H` behind the RTS
;; expect n = {2, 7}
byte g, h, n[2]
word vector

proc store()
    asm
        sta _VECTOR
        stx _VECTOR+1
    end
end

proc install()
    asm
        lda #<(*+7)
        ldx #>(*+5)
        jmp _STORE
        inc _G
    end
end

proc install_other()
    asm
        lda #<here
        sta _VECTOR
        lda #>here
        sta _VECTOR+1
        rts
        here = *
        inc _H
        inc _H
    end
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc main()
    install()
    g = 1
    call_vector()
    n[0] = g
    install_other()
    h = 5
    call_vector()
    n[1] = h
    g = 0
    h = 0
end

;; case second-jump-of-a-table-of-jumps  rule: BLOCK-7, ADDR-1
; The address of the table plus 3: only `second` changes g
;; expect n = {1, 9}
;; expect h = 2
byte g, h = 0, n[2]
word vector

proc first()
    h += 2
end

proc second()
    g = 9
end

proc jumps() #asm
    jmp _FIRST
    jmp _SECOND
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc main()
    vector = @jumps
    g = 1
    call_vector()
    n[0] = g
    vector = @jumps + 3
    call_vector()
    n[1] = g
    g = 0
end

;; case pointer-moved-by-a-routine-that-a-macro-names  rule: BLOCK-4, BLOCK-7, PTR-7
; The vector leads to change(), whose name only ca65 puts together: from the second pass on p points into b
;; expect first = 1, second = 0, last = 44
byte a[300], b[300]
byte first, second, last
byte ^p
word vector

proc change() #keep
    p = @b
end

proc install()
    asm
        .macro set_vector name
        lda #<.ident(.concat("_", name))
        sta _VECTOR
        lda #>.ident(.concat("_", name))
        sta _VECTOR+1
        .endmacro
        set_vector "CHANGE"
    end
end

proc call_vector()
    asm
        jmp (_VECTOR)
    end
end

proc main()
    word i
    install()
    p = @a
    a[1] = 0
    for i = 0 to 300
        p[i] = low(i) + 1
        call_vector()
    end
    first = a[0]
    second = a[1]
    last = b[299]
end

;; case pointer-in-a-loop-beside-an-asm-block-without-a-macro  rule: BLOCK-7, PTR-7
; The block can only change what it names and call what it names: change() does not run in the loop, so the address of p[i] is not computed in every pass
;; expect first = 1, last = 44, passes = 44, second = 9
;; code main =1 \bSTA \(_MAIN\$_FOR_PTR_
byte a[300], b[2]
byte first, second, last, passes = 0
byte ^p

proc change()
    p = @b
end

proc count()
    asm
        inc _PASSES
    end
end

proc main()
    word i
    p = @a
    for i = 0 to 300
        p[i] = low(i) + 1
        count()
    end
    first = a[0]
    last = a[299]
    change()
    p^ = 9
    second = b[0]
end
