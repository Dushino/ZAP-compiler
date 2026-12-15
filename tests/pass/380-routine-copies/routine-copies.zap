; #COPY: a routine that interrupt handlers call, too, gets a copy for each handler, with its own
; parameters and variables.  MIX calls ADD2 (also #COPY), ADD2 uses its variable in an ASM block,
; TICK is written in assembler.  The main program checks every result while interrupts call them.
byte out[8] @ $0200
volatile byte irqs, nmis
volatile word hsum
volatile byte ticks
word irq_vector @ $FFFE
word nmi_vector @ $FFFA

func byte add2(byte x) #copy
    byte t
    t = x
    asm
        clc
        lda _ADD2$T
        adc #2
        sta _ADD2$T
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
    inc _TICKS
    rts
end

proc on_irq() #interrupt
    hsum += mix(3, 7)
    tick()
    irqs += 1
end

proc on_nmi() #interrupt
    hsum += mix(1, 2)
    nmis += 1
end

proc main()
    byte i
    byte bad = 0
    irq_vector = @on_irq
    nmi_vector = @on_nmi
    asm
        cli
    end
    for i = 0 to 120
        if mix(i, 20) != i * 20
            bad += 1
        end
        if add2(i) != i + 2
            bad += 1
        end
        tick()
    end
    out[0] = bad
    out[1] = irqs
    out[2] = nmis
    out[3] = LOW(hsum)
    out[4] = HIGH(hsum)
    out[5] = ticks
end
