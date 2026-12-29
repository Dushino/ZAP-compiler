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
;; warning 8:17: The value of 'CALLS' is never used (declare it with #KEEP when it has to be computed all the same)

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

;; case name-of-a-copy-that-is-only-called  rule: IRQ-12, CALL-2
; The name of the copy is no name of the program: a call of it is an error as without the copy.
word w, htotal
func word scaled(byte a) #copy
    return a * 3
end
proc tick() #interrupt
    htotal = scaled(3)
end
proc main()
    w = scaled(1) + scaled__tick(2)
end
;; error 10:21: Undefined function 'SCALED__TICK'

;; case name-of-a-copy-that-a-variable-has  rule: IRQ-12
word w, htotal
byte scaled__tick = 5
func word scaled(byte a) #copy
    return a * 3
end
proc tick() #interrupt
    htotal = scaled(3)
end
proc main()
    w = scaled(1) + scaled__tick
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

;; case code-of-handlers-in-assembler-with-own-variables  rule: IRQ-3, IRQ-17
; from the older test 343: handlers in assembler call ZAP routines; a LONG result goes from one context to the other
; Code called by an interrupt handler has its own local variables, temporaries and runtime
; routines.  The interrupt is simulated: return address and flags on the stack, JMP to the handler.
struct Point
  word x
  byte y
end

word r[16] @$9C40
word ticks
long total
word hist[8]
Point last
word seed = 7

; called only by the handler
func long scaled(long x, word n)
  long y
  y = x * n
  return y / 3
end

proc tick()
  word i
  byte k
  long l = 1000
  Point p
  ticks += 1
  for i = 0 to 8
    hist[i] += i
  end
  for k = 1 to 4
    l = scaled(l, k) + k
  end
  total += l
  p.x = ticks * 5
  p.y = 9
  last = p
end

proc handler() #keep #asm
    pha
    txa
    pha
    tya
    pha
    jsr _TICK
    pla
    tay
    pla
    tax
    pla
    rti
end

; used by both sides: a LONG result goes from one context to the other
func long triple(long x)
  return x * 3
end

proc slow_tick()
  seed = loww(triple(seed))
end

proc second_handler() #keep
  asm
    pha
    txa
    pha
    tya
    pha
  end
  slow_tick()
  asm
    pla
    tay
    pla
    tax
    pla
    rti
  end
end

word vector
word vector2

proc install() #asm
    lda #<_HANDLER
    sta _VECTOR
    lda #>_HANDLER
    sta _VECTOR+1
    lda #<_SECOND_HANDLER
    sta _VECTOR2
    lda #>_SECOND_HANDLER
    sta _VECTOR2+1
    rts
end

; as if an interrupt came here
proc interrupt() #asm
    lda #>@back
    pha
    lda #<@back
    pha
    php
    jmp (_VECTOR)
@back:
    rts
end

proc interrupt2() #asm
    lda #>@back
    pha
    lda #<@back
    pha
    php
    jmp (_VECTOR2)
@back:
    rts
end

func word work(word n)
  word i
  word s = 0
  byte k = 3
  long l = 5
  Point p
  p.x = 100
  p.y = 1
  for i = 0 to n
    s += i * k
    interrupt()
    l = l * 3 + s
    if (i & 3) == 0
      interrupt2()
    end
    p.x += p.y
  end
  r[0] = p.x                        ; 100 + n
  r[1] = loww(l)
  r[2] = highw(l)
  return s
end

proc main()
  word k
  for k = 0 to 8
    hist[k] = 0
  end
  ticks = 0
  total = 0
  install()
  r[3] = work(10)                   ; 3 * 45
  r[4] = ticks                      ; 10
  r[5] = loww(total)
  r[6] = highw(total)
  r[7] = hist[7]                    ; 70
  r[8] = last.x + last.y            ; 59
  r[9] = seed                       ; 7 * 27
  r[10] = loww(triple(100000))      ; 300000 & 65535
  r[11] = highw(triple(100000))     ; 4
end
;; expect r = {word 110, 33904, 5, 135, 10, 2270, 0, 70, 59, 189, 37856, 4, ...}
;; warning 57:1: 'TRIPLE' is called by the interrupt handler 'SECOND_HANDLER' and by the main program: an interrupt during the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)
;; writes $9C40-$9C5F
;; cycles 20000000

;; case handlers-with-interrupt-keep-registers-and-flags  rule: IRQ-1, IRQ-2
; from the older test 346: every handler leaves A, X, Y and the flags as they were; RETURN, loops, calls, 32 bits, assembler
; #INTERRUPT: the compiler saves the registers that the procedure changes and ends it with RTI.
; The interrupt is simulated: return address and flags on the stack, JMP to the handler.  Every
; handler must leave A, X, Y and the flags as they were.  A 6502 does not clear the decimal mode
; when an interrupt comes, a 65C02 does.
struct Point
    word x
    byte y
end

byte r[32] @$9C40
volatile word ticks
volatile byte flag, level
word total
long sum
byte buf[20]
word big[300]
Point last
byte ra, rx, ry, rp
byte bad

func long scaled(long x, word n)
    long y
    y = x * n
    return y / 3
end

proc on_empty() #interrupt
end

proc on_tick() #interrupt                   ; no register is changed
    ticks += 1
end

proc on_flag() #INTERRUPT #KEEP             ; only A
    byte more = 9                           ; an addition in decimal mode would give another result
    flag = flag + more
end

proc on_return() #interrupt                 ; RETURN goes to the common end
    byte i
    if level == 0
        return
    end
    for i = 0 to 20
        if i == level
            return
        end
        buf[i] += i
    end
    total = 999
    return
end

proc on_words() #interrupt                  ; hidden pointers, two local variables
    word i
    Point p
    for i = 250 to 270
        big[i] = big[i] + i
    end
    p.x = big[269]
    p.y = 7
    last = p
end

proc on_long() #interrupt                   ; a call, 32 bits, runtime routines
    word n
    for n = 1 to 4
        sum += scaled(sum + 1000, n)
    end
end

proc on_asm() #interrupt                    ; an ASM block may change any register
    byte k = 3
    asm
        ldx #5
@l:     dex
        bne @l
        stx _ON_ASM$K
    end
    total += k + 1
end

proc on_x() #interrupt                      ; only X, which a 6502 saves through A
    asm
        ldx _FLAG
        inx
        stx _FLAG
    end
end

proc on_raw() #interrupt #asm               ; completely in assembler, RTI belongs to the programmer
    inc _LEVEL
    rti
end

proc check()
    if ra != $A5 || rx != $3C || ry != $C3 || (rp & $C9) != $49 && (rp & $C9) != $41
        bad += 1
    end
end

; flags at the interrupt: N = 0, V = 1, C = 1 (and D = 1 on the 6502), changed before the handler runs
proc fire(byte n)
    asm
        .macro interrupt handler
        .local back
        lda #$41
        .ifp02
        ora #$08
        .endif
        tax
        lda #>back
        pha
        lda #<back
        pha
        txa
        pha
        pha
        plp
        lda #$A5
        ldx #$3C
        ldy #$C3
        clc
        clv
        jmp handler
back:   sta _RA
        stx _RX
        sty _RY
        php
        pla
        sta _RP
        cld
        .endmacro
    end
    switch n
    case 0
        asm
            interrupt _ON_EMPTY
        end
        break
    case 1
        asm
            interrupt _ON_TICK
        end
        break
    case 2
        asm
            interrupt _ON_FLAG
        end
        break
    case 3
        asm
            interrupt _ON_RETURN
        end
        break
    case 4
        asm
            interrupt _ON_WORDS
        end
        break
    case 5
        asm
            interrupt _ON_LONG
        end
        break
    case 6
        asm
            interrupt _ON_ASM
        end
        break
    case 7
        asm
            interrupt _ON_X
        end
        break
    default
        asm
            interrupt _ON_RAW
        end
    end
    check()
end

proc main()
    byte i, k
    ticks = 254
    flag = 8
    level = 0
    total = 0
    sum = 5
    bad = 0
    for i = 0 to 20
        buf[i] = i
    end
    for i = 0 to 250
        big[i + 49] = i * 3
    end
    for k = 0 to 4
        for i = 0 to 9
            fire(i)
        end
    end
    r[0] = bad
    r[1] = low(ticks)
    r[2] = high(ticks)
    r[3] = flag
    r[4] = level
    r[5] = low(total)
    r[6] = high(total)
    r[7] = buf[0]
    r[8] = buf[1]
    r[9] = buf[2]
    r[10] = buf[3]
    r[11] = low(last.x)
    r[12] = high(last.x)
    r[13] = last.y
    r[14] = low(sum)
    r[15] = high(sum)
    r[16] = low(highw(sum))
    r[17] = high(highw(sum))
end
;; expect r = {byte 0, 2, 1, $30, 4, 4, 0, 0, 3, 4, 3, $C8, 6, 7, $5E, $F7, 5, 0, ...}
;; writes $9C40-$9C5F
;; cycles 20000000

;; case real-interrupts-during-calculations  rule: IRQ-1, IRQ-3
; from the older test 347: IRQ and NMI requested by the simulator during long calculations; every one is accepted once
; Interrupts requested by the simulator ("irq" and "nmi" in the .json file) during calculations of the
; main program.  Every request is accepted exactly once, so the results do not depend on the place
; where the program was interrupted.  Both handlers need local variables, temporaries and runtime
; routines, and an NMI can come during the IRQ handler.  The requests of NMI are far enough from each
; other (the handler takes up to 7300 cycles): an NMI handler that interrupts itself cannot work.
struct Sample
    word count
    long sum
end

word r[20] @$9C40
volatile word irqs
volatile byte nmis
long irq_sum
long nmi_mix
word history[40]
Sample last
byte small

func long scaled(long x, word n)
    long y
    y = x * n
    return y / 7
end

proc on_irq() #interrupt
    word i
    Sample s
    irqs += 1
    for i = 0 to 40
        history[i] += i
    end
    irq_sum += scaled(100000, irqs)
    irq_sum += irqs % 5
    s.count = irqs
    s.sum = irq_sum
    last = s
end

proc on_nmi() #interrupt
    byte k
    long l
    nmis += 1
    l = nmis
    for k = 0 to 4
        l = l * 13 + k
    end
    nmi_mix ^= l
    if nmis & 1
        return
    end
    small += 1
end

proc install()
    asm
        lda #<_ON_IRQ
        sta $FFFE
        lda #>_ON_IRQ
        sta $FFFF
        lda #<_ON_NMI
        sta $FFFA
        lda #>_ON_NMI
        sta $FFFB
        cli
    end
end

proc main()
    word i
    word w = 5
    long a = 123456
    long b = 0
    byte c = 77
    irqs = 0
    nmis = 0
    irq_sum = 0
    nmi_mix = 0
    small = 0
    for i = 0 to 40
        history[i] = 0
    end
    install()

    for i = 1 to 40
        a = a * 7 + i
        b = a / (i + 2)
        a = a - b % 1000
        w = w * i + (w / 3) % 7
        c = c * 3 / 2 + low(w)
        a ^= (b << 3) + (w - c)
    end
    r[0] = loww(a)
    r[1] = highw(a)
    r[2] = loww(b)
    r[3] = highw(b)
    r[4] = w
    r[5] = c

    repeat                              ; the rest of the interrupts
    until irqs == 12 && nmis == 9
    r[6] = loww(irq_sum)
    r[7] = highw(irq_sum)
    r[8] = loww(nmi_mix)
    r[9] = highw(nmi_mix)
    r[10] = history[1]
    r[11] = history[39]
    r[12] = last.count
    r[13] = loww(last.sum)
    r[14] = small
end
;; expect r = {word 9479, 17301, 17886, 523, 56427, 144, 191, 17, 29527, 3, 12, 468, 12, 191, 4, ...}
;; irq 4001, 9002, 14003, 19104, 24205, 29306, 34407, 39508, 44609, 49710, 49711, 61000
;; nmi 3500, 14100, 25000, 37000, 49750, 61200, 74000, 88000, 101000
;; writes $9C40-$9C67, $FFFA-$FFFF
;; cycles 5000000

;; case variables-only-a-handler-uses  rule: IRQ-3, STATIC-1
; from the older test 359: locals, statics and globals of a handler keep their values from one interrupt to the next
; Variables that only an interrupt handler uses (local, static and global ones) are kept in registers like those
; of the main program; their values have to last from one interrupt to the next one, the main program gives
; them the first value, and a routine called from both sides and a variable read by both sides stay as they were.
word r[24] @$9C40
volatile byte ticks
word buf[300]
byte level = 3          ; used only by the handler
word total = 1000
word position
byte shown              ; written by the handler, read by the main program when it has finished
word main_sum
word both

proc add_both()
    both += 1
end

proc on_irq() #interrupt
    static byte phase = 5
    static word calls = 0
    word i
    byte k
    for i = 0 to 300
        buf[i] += i
    end
    for k = 0 to level
        total += k
        phase += 1
    end
    for position = 10 to 20
        total += position
    end
    calls += phase
    total += calls
    level += 1
    shown = phase
    ticks += 1
end

proc main()
    word i
    word round
    word sum
    for i = 0 to 300
        buf[i] = 0
    end
    ticks = 0
    both = 0
    asm
        lda #<_ON_IRQ
        sta $FFFE
        lda #>_ON_IRQ
        sta $FFFF
        cli
    end
    round = 0
    while ticks < 8
        sum = 0
        for i = 0 to 50
            sum += i
        end
        main_sum = sum
        round += 1
        add_both()
    end
    r[0] = total
    r[1] = position
    r[2] = shown
    r[3] = level
    r[4] = main_sum
    r[5] = both == round
    sum = 0
    for i = 0 to 300
        sum += buf[i]
    end
    r[6] = sum
    r[7] = ticks
end
;; expect r = {word 3074, 20, 57, 11, 1225, 1, 31120, 8, ...}
;; irq 40000, 101007, 162014, 223021, 284028, 345035, 406042, 467049
;; writes $9C40-$9C6F, $FFFE-$FFFF
;; cycles 3000000

;; case jsr-to-a-handler-in-assembler  rule: IRQ-5
; from the older test 177-interrupt-jsr
byte n

proc vbi() #interrupt
    n += 1
end

proc install()
    asm
        lda #<_VBI      ; the address may be used
        sta $FFFA
        jsr _VBI
    end
end

proc main()
    install()
end
;; error 8:1: 'VBI' is an interrupt handler (#INTERRUPT) and cannot be called (JSR in 'INSTALL')

;; case local-named-in-assembler-next-to-handlers  rule: IRQ-3, BLOCK-6
; a routine whose local an asm block names, in a program with a handler (from the older test 367)
byte ticks
word got
proc on_irq() #interrupt
    ticks += 1
end
func word call_twice(word x)
    word result
    result = x
    asm
        asl _CALL_TWICE$RESULT
        rol _CALL_TWICE$RESULT+1
    end
    return result
end
proc main()
    got = call_twice(300)
end
;; expect got = 600

;; case asm-routines-that-are-no-handlers  rule: IRQ-17, FOR-6
; setg() writes g in assembler, tail() jumps to a routine, skip() to its own label: none of them is a handler, so g is
; no variable of a handler and the bound g is read in every pass (nothing in the loop changes it)
byte g = 0
byte r = 0
word sum = 0
proc q()
    r += 1
end
proc setg()
    asm
        lda #3
        sta _G
    end
end
proc tail()
    asm
        lda #4
        sta _G
        jmp _Q
    end
end
proc skip()
    asm
        lda #5
        sta _G
        jmp over
over:
    end
end
proc main()
    byte i
    tail()
    skip()
    setg()
    for i = 0 to g
        sum += i
    end
end
;; expect sum = 3, r = 1, g = 3
;; code main >=1 \bCMP _G$

;; case routines-that-jump-are-no-handlers  rule: IRQ-17, IRQ-11
; tail() jumps to a routine, skip() to its own label: no handler, so q(), which the program calls, too, gives no warning
byte r = 0
proc q(byte k)
    byte t = k
    r += t
end
proc tail() #keep
    q(1)
    asm
        jmp _Q
    end
end
proc skip() #keep
    q(1)
    asm
        jmp over
over:
    end
end
proc main()
    q(1)
end
;; expect r = 1

;; case routine-called-only-from-assembler-is-no-handler  rule: IRQ-17, IRQ-11
; leave() ends with a jump to the system, but the program calls it (with JSR, and in a statement): it is no handler, and
; q(), which the program calls, too, gives no warning
byte r = 0
proc q(byte k)
    byte t = k
    r += t
end
proc leave()
    q(1)
    asm
        jmp $E462
    end
end
proc leave2()
    q(1)
    asm
        jmp $E462
    end
end
proc main()
    q(1)
    if r == 99
        asm
            jsr _LEAVE
        end
        leave2()
    end
end
;; expect r = 1

;; case routine-without-memory-of-its-own-shared-with-a-handler  rule: IRQ-11
; set() changes only a global variable and needs no temporary: an interrupt during the call does no harm
byte g
proc set()
    g = 1
end
proc vbi() #interrupt
    set()
end
proc main()
    set()
end
;; compile

;; case routine-of-two-handlers  rule: IRQ-11
byte g
func byte triple(byte x)
    return x * 3
end
proc vbi() #interrupt
    g = triple(2)
end
proc dli() #interrupt
    g = triple(3)
end
proc main()
end
;; warning 2:1: 'TRIPLE' is called by the interrupt handler 'VBI' and by 'DLI': an interrupt during the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)
;; compile

;; case endless-loop-that-an-interrupt-ends  rule: IRQ-1, VOL-1
; nothing behind the loop reads a to d, only the loop itself: their values from before the loop must be there
; a = 3 + 4 = 7, b = 3 ^ $11 = $12, c = 3 | 8 = 11, d = 3 + 20 = 23
volatile byte start = 3
volatile byte r, s, t, u
byte a, b, c, d
volatile byte passes = 0
word irq_vector @$FFFE
proc tick() #interrupt
    asm
        ldx #$ff
        txs
    @end:
        jmp @end
    end
end
proc main()
    irq_vector = @tick
    asm
        cli
    end
    a = start + 4
    b = start ^ $11
    c = start | 8
    d = start + 20
    while 1
        r = a + b
        s = b + c
        t = c + d
        u = d + a
        passes = 1
    end
end
;; expect r = 25, s = 29, t = 34, u = 30, passes = 1
;; irq 2000
;; writes $FFFE-$FFFF

;; case shared-routine-called-only-by-the-initializer-of-a-variable  rule: IRQ-11
; the initializers of global variables belong to the main program
func byte triple(byte x)
    return x * 3
end
byte g = triple(3)
byte h
proc vbi() #interrupt
    byte t = triple(2)
    h = t
end
proc main()
end
;; warning 2:1: 'TRIPLE' is called by the interrupt handler 'VBI' and by the main program: an interrupt during the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)
;; compile

;; case copy-of-an-assembler-routine-with-a-label  rule: IRQ-15, ASM-4
byte r
func byte count(byte n) #asm #copy
    ldx #0                  ; label: no label here
loop:
    inx
    cpx _COUNT$N
    bne loop
    txa
    rts
end
proc tick() #interrupt
    r = count(3)
end
proc main()
    r = count(5)
end
;; error 2:1: 'COUNT' cannot be copied for the interrupt handler 'TICK' (#COPY): its ASM block defines 'loop'

;; case copy-for-a-handler-when-main-calls-itself  rule: IRQ-12, CALL-22
; main() is the main program also when a routine calls it, and SCALED belongs to it
byte n = 0
word w
word htotal
func word scaled(byte a) #copy
    return a * 3
end
proc tick() #interrupt
    htotal = scaled(3)
end
proc main()
    n += 1
    w = scaled(n)
    if n < 3
        main()
    end
end
;; code tick =1 \bJSR _SCALED__TICK$
;; compile

;; case call-of-the-original-in-an-asm-block-of-a-handler  rule: IRQ-12, IRQ-11
; The call in ZAP goes to the copy, the block names the original: both are in the program, the warning stays
byte r
byte h1
byte h2
func byte add(byte a) #copy
    return a + 3
end
proc tick() #interrupt
    h1 = add(1)
    asm
        lda #2
        jsr _ADD
        sta _H2
    end
end
proc main()
    r = add(5)
end
;; warning 5:1: 'ADD' is called by the interrupt handler 'TICK' and by the main program: an interrupt during the call overwrites its variables (mark it #COPY, or SEI / CLI around the call)
;; code tick =1 \bJSR _ADD__TICK$
;; code tick =1 \bjsr _ADD$
;; compile

;; case register-changed-by-the-last-instruction-of-a-handler  rule: IRQ-1
; X is changed by nothing else
volatile byte done = 0
byte rx
word irq_vector @$FFFE
proc tick() #interrupt
    done = $80
    asm
        LDX #7
    end
end
proc main()
    irq_vector = @tick
    asm
        LDX #$22
        CLI
    @wait:
        BIT _DONE
        BPL @wait
        STX _RX
    end
end
;; expect rx = $22
;; irq 2000
;; writes $FFFE-$FFFF

;; case data-in-the-code-of-a-handler  rule: IRQ-1
; the compiler cannot know what .byte $E8 (INX) and .byte $C8 (INY) do: it saves every register
volatile byte done = 0
byte ra, rx, ry
word irq_vector @$FFFE
proc tick() #interrupt
    asm
        .byte $E8, $C8, $8A
    end
    done += $80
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
;; expect ra = $11, rx = $22, ry = $33
;; irq 2000
;; writes $FFFE-$FFFF

;; case loop-of-a-handler-over-variables-of-its-own  rule: IRQ-3
; nothing else changes level and n: the loop compares with n itself, and level stays in a register
volatile byte done = 0
byte level = 0, n = 4
byte arr[8] = {0, 0, 0, 0, 0, 0, 0, 0}
word irq_vector @$FFFE
proc tick() #interrupt
    byte i
    level += 3
    for i = 0 to n
        arr[i] = level
    end
    done = $80
end
proc main()
    irq_vector = @tick
    asm
        CLI
    @wait:
        BIT _DONE
        BPL @wait
    end
end
;; expect level = 3, arr = {3, 3, 3, 3, 0, 0, 0, 0}
;; irq 2000
;; writes $FFFE-$FFFF
;; code tick =2 \b_N$

;; case rti-in-the-third-line-of-a-block  rule: IRQ-8
proc vbi() #INTERRUPT
    asm
        nop
        nop
        rti
    end
end
proc main()
end
;; error 5:9: RTI in a procedure with #INTERRUPT: the compiler restores the registers and adds RTI itself (leave the procedure with 'return', or write it completely in assembler: #INTERRUPT #ASM)

;; case rti-in-the-line-of-asm  rule: IRQ-8
proc vbi() #INTERRUPT
    asm nop
    end
    asm rti
    end
end
proc main()
end
;; error 4:9: RTI in a procedure with #INTERRUPT: the compiler restores the registers and adds RTI itself (leave the procedure with 'return', or write it completely in assembler: #INTERRUPT #ASM)

;; case handler-with-functions-in-assembler  rule: IRQ-3, ASM-3
; The LONG result of a function in assembler is in __MATH0, the handler has temporaries of its own; a BYTE and a WORD stay in the registers
volatile byte done = 0
long total
byte b
word w, irq_vector @$FFFE
func long stamp() #asm
    LDA #$04
    STA __MATH0
    LDA #$03
    STA __MATH0+1
    LDA #$02
    STA __MATH0+2
    LDA #$01
    STA __MATH0+3
    RTS
end
func byte small() #asm
    LDA #7
    RTS
end
func word middle(word n)
    return n + 1
end
proc tick() #interrupt
    total = stamp() + 1
    b = small() + 1
    w = middle(499)
    done = 1
end
proc main()
    irq_vector = @tick
    asm
        CLI
    end
    repeat
    until done
end
;; expect total = $01020305, b = 8, w = 500
;; irq 2000
;; writes $FFFE-$FFFF

;; case warning-in-a-program-with-a-handler  rule: DIR-10, IRQ-3
; The code of a routine is generated more than once to find out which temporaries it needs: the message is printed once
volatile byte done = 0
long n
word irq_vector @$FFFE
proc tick() #interrupt
    n *= 3
    .warning "in the handler"
    done = 1
end
proc main()
    n = 5
    irq_vector = @tick
    asm
        CLI
    end
    .info "in main"
    repeat
    until done
end
;; expect n = 15
;; warning 7:5: in the handler
;; info 16:5: in main
;; irq 2000
;; writes $FFFE-$FFFF

;; case handler-with-data-in-a-block  rule: IRQ-1
; What the assembler makes of .byte or a macro is not known: all registers are saved. $A2 is LDX #, $A0 is LDY #
volatile byte done = 0
byte x, y
word irq_vector @$FFFE
proc tick() #interrupt
    asm
        .byte $A2, 1
        .byte $A0, 2
    end
    done = 1
end
proc main()
    irq_vector = @tick
    asm
        LDX #7
        LDY #8
        CLI
@wait:  LDA _DONE
        BEQ @wait
        STX _X
        STY _Y
    end
end
;; expect x = 7, y = 8
;; irq 2000
;; writes $FFFE-$FFFF

;; case index-of-a-handler-in-the-program-in-front-of-it  rule: IRQ-3, ARR-7
; The code of the handler is generated on trial first: what it left in a register says nothing about the code of main().
volatile byte done = 0
byte t[8] = {10, 11, 12, 13, 14, 15, 16, 17}
byte i = 3
byte a, b, x, y
byte g[4]
byte h[4]
word irq_vector @$FFFE
proc main()
    irq_vector = @tick
    a = 16
    g[0] = 1
    g[1] = 2
    g[2] = 3
    g[3] = 4
    b = 7
    x = t[i]
    asm
        CLI
    @wait:
        BIT _DONE
        BPL @wait
    end
end
proc tick() #interrupt
    h[0] = 1
    h[1] = 2
    h[2] = 3
    h[3] = 4
    y = t[i]
    done = $80
end
;; expect a = 16, b = 7, x = 13, y = 13, g = {1, 2, 3, 4}, h = {1, 2, 3, 4}
;; irq 2000
;; writes $FFFE-$FFFF

;; case zero-page-that-a-program-with-a-handler-fills  rule: IRQ-3, PROG-2
; The temporaries of the handler and those of the program need room beside the variables.
;; flags -ZPSTART 0xC0
volatile byte done = 0
word x = 300, y = 5, z
long l = 70000, m = 3, n
word a[10]
word c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c21, c22, c23, c24
word irq_vector @$FFFE
proc tick() #interrupt
    z = x * y + 1
    done = $80
end
proc main()
    c1 = 1
    c2 = c1 + 1
    c3 = c2 + 1
    c4 = c3 + 1
    c5 = c4 + 1
    c6 = c5 + 1
    c7 = c6 + 1
    c8 = c7 + 1
    c9 = c8 + 1
    c10 = c9 + 1
    c11 = c10 + 1
    c12 = c11 + 1
    c13 = c12 + 1
    c14 = c13 + 1
    c15 = c14 + 1
    c16 = c15 + 1
    c17 = c16 + 1
    c18 = c17 + 1
    c19 = c18 + 1
    c20 = c19 + 1
    c21 = c20 + 1
    c22 = c21 + 1
    c23 = c22 + 1
    c24 = c23 + 1
    n = l * m
    irq_vector = @tick
    asm
        CLI
    @wait:
        BIT _DONE
        BPL @wait
    end
end
;; expect z = 1501, n = 210000, c24 = 24
;; irq 9000
;; writes $FFFE-$FFFF

;; case routine-of-a-handler-that-needs-a-temporary-only-on-trial  rule: IRQ-11
; The pointer has a place in the zero page in the end, so the routine that both call has no temporaries: no warning.
;; flags -ZPSTART 220
byte data[4] = {1, 2, 3, 4}
byte ^p = data
volatile byte x #BSS
volatile byte y #BSS
proc get()
    x = p^
end
proc tick() #INTERRUPT
    get()
end
proc main()
    word w = 300
    get()
    y = low(w / 7)
end
;; expect x = 1, y = 42

;; case global-variables-of-the-handler-alone  rule: IRQ-3, FOR-1
; Nothing else mentions n, sum and last: in the handler they are variables like any other, also in its loops
volatile byte done = 0
word n, sum, last
word table[150]
word irq_vector @$FFFE
proc tick() #interrupt
    for n = 0 to 150
        table[n] = n * 2
    end
    sum = 0
    for n = 0 to 150
        sum += table[n]
        last = sum
        last += 1
    end
    done = 1
end
proc main()
    irq_vector = @tick
    asm
        CLI
    end
    repeat
    until done
end
;; expect n = 150, sum = 22350, last = 22351
;; irq 2000
;; writes $FFFE-$FFFF
