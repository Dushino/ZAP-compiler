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
