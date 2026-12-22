; Interrupt handlers (#INTERRUPT) and the routines that they call (#COPY): rules IRQ-1 to IRQ-16.
; An interrupt is requested at the cycle of `;; irq`; it waits for CLI. Every program waits for its handler.

;; case handler-keeps-the-registers  rule: IRQ-1
; The handler changes A and Y and leaves by RETURN: the program finds its values in A, X and Y again.
volatile byte done = 0
byte ra, rx, ry
byte hits = 0
byte arr[4] = {0, 0, 0, 0}
byte k = 2
word irq_vector @$FFFE
proc tick() #interrupt
    arr[k] += 1
    hits += 1
    done = $80
    return
end
proc main()
    irq_vector = @tick
    asm
        LDA #$11
        LDX #$22
        LDY #$33
        CLI
    @wait:
        BIT _DONE
        BPL @wait
        STA _RA
        STX _RX
        STY _RY
    end
end
;; expect ra = $11, rx = $22, ry = $33, hits = 1, arr = {0, 0, 1, 0}
;; irq 2000
;; writes $FFFE-$FFFF

;; case handler-switches-the-decimal-mode-off  rule: IRQ-2
; The program runs in decimal mode when the interrupt comes; the handler adds binary.
volatile byte done = 0
volatile byte a = 5
byte sum
word irq_vector @$FFFE
proc tick() #interrupt
    sum = a + a
    done = $80
end
proc main()
    irq_vector = @tick
    asm
        SED
        CLI
    @wait:
        BIT _DONE
        BPL @wait
        CLD
    end
end
;; expect sum = 10
;; irq 2000
;; writes $FFFE-$FFFF

;; case handler-has-its-own-temporaries  rule: IRQ-3
; The interrupt comes while the program divides in a loop; the handler divides, too, with its own temporaries.
volatile byte done = 0
volatile byte k = 100
word s = 0
word h = 0
byte i
word irq_vector @$FFFE
proc tick() #interrupt
    h += k * 5 / 3
    done = 1
end
proc main()
    irq_vector = @tick
    asm
        CLI
    end
    for i = 0 to 200
        s += i * 7 / 3
    end
    repeat
    until done
end
;; expect s = 46367, h = 166
;; irq 3000
;; writes $FFFE-$FFFF

;; case handler-with-a-parameter  rule: IRQ-4
proc vbi(byte x) #interrupt
end
proc main()
end
;; error 1:15: Interrupt handler 'VBI' cannot have parameters

;; case function-as-a-handler  rule: IRQ-6
func byte vbi() #interrupt
    return 1
end
proc main()
end
;; error 1:17: #INTERRUPT is only for procedures: an interrupt handler has no result

;; case main-as-a-handler  rule: IRQ-6
proc main() #interrupt
end
;; error 1:13: 'MAIN' cannot be an interrupt handler

;; case handler-stays-without-a-call  rule: IRQ-7
byte hits
proc tick() #interrupt
    hits += 1
end
proc main()
end
;; code * =1 ^_TICK:
;; compile

;; case rti-in-a-handler  rule: IRQ-8
proc vbi() #interrupt
    asm
        RTI
    end
end
proc main()
end
;; error 3:9: RTI in a procedure with #INTERRUPT: the compiler restores the registers and adds RTI itself (leave the procedure with 'return', or write it completely in assembler: #INTERRUPT #ASM)

;; case rts-in-a-handler  rule: IRQ-8
proc vbi() #interrupt
    asm
        RTS
    end
end
proc main()
end
;; warning 3:9: RTS leaves a procedure with #INTERRUPT without restoring the registers (use 'return', or write it completely in assembler: #INTERRUPT #ASM)
;; compile

;; case jump-out-of-a-handler  rule: IRQ-8
proc vbi() #interrupt
    asm
        JMP $E462
    end
end
proc main()
end
;; warning 3:9: JMP $E462 leaves a procedure with #INTERRUPT without restoring the registers (use 'return', or write it completely in assembler: #INTERRUPT #ASM)
;; compile

;; case rts-of-a-subroutine-inside-of-a-handler  rule: IRQ-9
; The block calls its own subroutine: its RTS does not leave the handler, no warning.
volatile byte hits = 0
word irq_vector @$FFFE
proc tick() #interrupt
    asm
        JSR @bump
        JMP @done
    @bump:
        INC _HITS
        RTS
    @done:
    end
end
proc main()
    irq_vector = @tick
    asm
        CLI
    end
    repeat
    until hits
end
;; expect hits = 1
;; irq 2000
;; writes $FFFE-$FFFF

;; case handler-in-assembler  rule: IRQ-10, ASM-4
; With #ASM the body is the whole handler, its RTI included.
volatile byte hits = 0
word irq_vector @$FFFE
proc tick() #interrupt #asm
    INC _HITS
    RTI
end
proc main()
    irq_vector = @tick
    asm
        CLI
    end
    repeat
    until hits
end
;; expect hits = 1
;; code tick =1 \bRTI$
;; irq 2000
;; writes $FFFE-$FFFF

;; case routine-of-the-handler-and-of-the-program  rule: IRQ-11
byte g
func byte triple(byte x)
    return x * 3
end
proc vbi() #interrupt
    g = triple(2)
end
proc main()
    g = triple(3)
end
;; warning 2:1: 'TRIPLE' is called by the interrupt handler 'VBI' and by the main program: an interrupt during the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)
;; compile

;; case copy-for-the-handler  rule: IRQ-12
; The handler calls its own copy, with its own static variable; the program's calls are not disturbed.
volatile byte done = 0
word total = 0
word htotal = 0
byte i
word irq_vector @$FFFE
func word scaled(byte a, byte b) #copy
    static byte calls = 0
    word s = 0
    byte n
    calls += 1
    for n = 0 to b
        s += a
    end
    return s
end
proc tick() #interrupt
    htotal = scaled(3, 7)
    done = 1
end
proc main()
    irq_vector = @tick
    asm
        CLI
    end
    for i = 0 to 40
        total += scaled(10, 20)
    end
    repeat
    until done
end
;; expect total = 8000, htotal = 21, scaled.calls = 40
;; code tick =1 \bJSR _SCALED__TICK$
;; irq 5000
;; writes $FFFE-$FFFF

;; case copy-needed-on-the-way  rule: IRQ-13
; OUTER is copied, but its copy calls INNER, which the program calls through OUTER as well; INNER has a variable.
byte g
proc inner(byte x)
    byte t = x * 2
    g += t
end
proc outer() #copy
    inner(3)
end
proc vbi() #interrupt
    outer()
end
proc main()
    outer()
end
;; warning 3:1: 'INNER' is called by the interrupt handler 'VBI' and by the main program: an interrupt during the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)
;; compile

;; case asm-block-of-a-copy  rule: IRQ-14
; In the copy for the handler _TWICE$X and _TWICE$Y are the variables of the copy.
volatile byte done = 0
byte r1, r2
word irq_vector @$FFFE
func byte twice(byte x) #copy
    byte y
    asm
        LDA _TWICE$X
        ASL A
        STA _TWICE$Y
    end
    return y
end
proc tick() #interrupt
    r2 = twice(21)
    done = 1
end
proc main()
    irq_vector = @tick
    asm
        CLI
    end
    r1 = twice(5)
    repeat
    until done
end
;; expect r1 = 10, r2 = 42
;; irq 2000
;; writes $FFFE-$FFFF

;; case copy-of-a-routine-with-a-label  rule: IRQ-15
byte g
proc advance() #copy
    asm
    done:
        INC _G
    end
end
proc on_irq() #interrupt
    advance()
end
proc main()
    advance()
end
;; error 2:1: 'ADVANCE' cannot be copied for the interrupt handler 'ON_IRQ' (#COPY): its ASM block defines 'done'

;; case copy-of-a-handler  rule: IRQ-16
proc vbi() #interrupt #copy
end
proc main()
end
;; error 1:23: #COPY is not for an interrupt handler: nothing calls it

;; case copy-for-a-call-in-an-initializer  rule: IRQ-12
; The call in the initializer of a local of the handler goes to the copy, too.
volatile byte done = 0
word total = 0
word htotal = 0
byte i
word irq_vector @$FFFE
func word scaled(byte a, byte b) #copy
    word s = 0
    byte n
    for n = 0 to b
        s += a
    end
    return s
end
proc tick() #interrupt
    word t = scaled(3, 7)
    htotal = t
    done = 1
end
proc main()
    irq_vector = @tick
    asm
        CLI
    end
    for i = 0 to 40
        total += scaled(10, 20)
    end
    repeat
    until done
end
;; expect total = 8000, htotal = 21
;; code tick =1 \bJSR _SCALED__TICK$
;; irq 5000
;; writes $FFFE-$FFFF

;; case shared-routine-called-in-an-initializer  rule: IRQ-11
byte g
func byte triple(byte x)
    return x * 3
end
proc vbi() #interrupt
    byte t = triple(2)
    g = t
end
proc main()
    g = triple(3)
end
;; warning 2:1: 'TRIPLE' is called by the interrupt handler 'VBI' and by the main program: an interrupt during the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)
;; compile

;; case chain-of-copies  rule: IRQ-12, IRQ-13
; The copy of OUTER for the handler calls the copy of INNER; the program keeps both originals.
volatile byte done = 0
word total = 0
word htotal = 0
byte i
word irq_vector @$FFFE
func word inner(byte a) #copy
    word s = 0
    byte n
    for n = 0 to a
        s += a
    end
    return s
end
func word outer(byte a) #copy
    return inner(a) + 1
end
proc tick() #interrupt
    htotal = outer(5)
    done = 1
end
proc main()
    irq_vector = @tick
    asm
        CLI
    end
    for i = 0 to 30
        total += outer(10)
    end
    repeat
    until done
end
;; expect total = 3030, htotal = 26
;; code tick =1 \bJSR _OUTER__TICK$
;; code outer__tick =1 \bJSR _INNER__TICK$
;; irq 3000
;; writes $FFFE-$FFFF

;; case copy-of-a-routine-whose-address-the-program-uses  rule: IRQ-12, ADDR-8
; The program may call SCALED through its address: the handler gets a copy.
word w
word htotal
func word scaled(byte a) #copy
    return a * 3
end
proc tick() #interrupt
    htotal = scaled(3)
end
proc main()
    w = @scaled
end
;; code tick =1 \bJSR _SCALED__TICK$
;; compile

;; case copy-for-the-second-of-two-handlers  rule: IRQ-12
; The program does not call SCALED: the first handler keeps the original, the second one gets a copy.
volatile byte done = 0
word h1, h2
word irq_vector @$FFFE
word nmi_vector @$FFFA
func word scaled(byte a) #copy
    word s = 0
    byte n
    for n = 0 to a
        s += 3
    end
    return s
end
proc on_irq() #interrupt
    h1 = scaled(4)
    done += 1
end
proc on_nmi() #interrupt
    h2 = scaled(5)
    done += 1
end
proc main()
    irq_vector = @on_irq
    nmi_vector = @on_nmi
    asm
        CLI
    end
    repeat
    until done == 2
end
;; expect h1 = 12, h2 = 15
;; code on_irq =1 \bJSR _SCALED$
;; code on_nmi =1 \bJSR _SCALED__ON_NMI$
;; irq 2000
;; nmi 5000
;; writes $FFFA-$FFFB, $FFFE-$FFFF

;; case name-of-a-copy-that-is-taken  rule: IRQ-12
; A routine has the name of the copy already: the copy is numbered.
word w, htotal
func word scaled(byte a) #copy
    return a * 3
end
func word scaled__tick(byte a)
    return a
end
proc tick() #interrupt
    htotal = scaled(3)
end
proc main()
    w = scaled(1) + scaled__tick(2)
end
;; code tick =1 \bJSR _SCALED__TICK2$
;; compile

;; case copy-for-a-routine-that-nobody-calls  rule: IRQ-12
; SPARE is never called: it can be called from outside, so it belongs to the program, and the handler gets a copy of SCALED.
word w, htotal
func word scaled(byte a) #copy
    return a * 3
end
proc spare() #keep
    w = scaled(1)
end
proc tick() #interrupt
    htotal = scaled(3)
end
proc main()
end
;; code tick =1 \bJSR _SCALED__TICK$
;; compile

;; case copy-for-a-call-from-an-assembler-routine  rule: IRQ-12, ASM-2
; The program reaches SCALED through the JSR of an #ASM routine.
word w, htotal
func word scaled(byte a) #copy
    return a * 3
end
proc via_asm() #asm
    LDA #2
    JSR _SCALED
    RTS
end
proc tick() #interrupt
    htotal = scaled(3)
end
proc main()
    via_asm()
end
;; code tick =1 \bJSR _SCALED__TICK$
;; compile

;; case handler-in-assembler-without-interrupt  rule: IRQ-17, IRQ-3
; VBI ends with RTI and nobody calls it: WORK runs in the interrupt and gets its own temporaries for the division.
volatile byte done = 0
volatile byte k = 100
word s = 0
word h = 0
byte i
word irq_vector @$FFFE
proc work()
    h += k * 5 / 3
    done = 1
end
proc vbi() #asm
    PHA
    TXA
    PHA
    TYA
    PHA
    CLD
    JSR _WORK
    PLA
    TAY
    PLA
    TAX
    PLA
    RTI
end
proc main()
    irq_vector = @vbi
    asm
        CLI
    end
    for i = 0 to 200
        s += i * 7 / 3
    end
    repeat
    until done
end
;; expect s = 46367, h = 166
;; code work >=1 __IRQ1_
;; irq 3000
;; writes $FFFE-$FFFF

;; case handler-that-jumps-to-the-system  rule: IRQ-17
; A JMP to the operating system ends a handler as well.
volatile byte k = 100
word h, w
proc work()
    h += k * 5 / 3
end
proc vbi() #asm
    JSR _WORK
    JMP $E462
end
proc main()
    w = @vbi
    h = k * 7 / 3
end
;; code work >=1 __IRQ1_
;; compile

;; case unnamed-labels-in-a-handler  rule: IRQ-8, IRQ-9
; Jumps to unnamed labels and to * stay in the block, the RTS belongs to a subroutine of it: no warning.
byte g
proc vbi() #interrupt
    asm
        LDA _G
        BEQ :+
        JMP :+
    :
        JSR :+
        JMP *+4
    :
        RTS
    end
end
proc main()
end
;; compile

;; case copies-with-asm-and-loops-called-by-a-handler  rule: IRQ-12, ASM-1
; a function with an asm block, a function with a loop and an #asm procedure, all #copy, called by the handler while the
; program calls them in a loop (from the older test 380)
volatile word hsum = 0
volatile byte done = 0
byte errors = 0
byte ticks = 0
word irq_vector @$FFFE
func byte add2(byte x) #copy
    byte t
    t = x
    asm
        INC _ADD2$T
        INC _ADD2$T
    end
    return t
end
func word mix(byte a, byte b) #copy
    word s = 0
    byte k
    for k = 0 to b
        s += add2(a) - 2
    end
    return s
end
proc tick() #asm #copy
    INC _TICKS
    RTS
end
proc on_irq() #interrupt
    hsum += mix(3, 7)
    tick()
    done = $80
end
proc main()
    byte i
    irq_vector = @on_irq
    asm
        CLI
    end
    for i = 0 to 120
        if mix(i, 20) != i * 20
            errors += 1
        end
        if add2(i) != i + 2
            errors += 1
        end
        tick()
    end
    while done == 0
    end
end
;; expect errors = 0, hsum = 21, ticks = 121
;; irq 5000
;; writes $FFFE-$FFFF
