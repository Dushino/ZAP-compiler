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
