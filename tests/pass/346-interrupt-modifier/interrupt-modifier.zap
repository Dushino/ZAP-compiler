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
