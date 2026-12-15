; A switch with a jump table inside an interrupt handler: the code of handlers is generated on trial
; first (temporaries of the handler); the tables of the trial must not stay.
volatile byte ticks
volatile word sum
word log[8] @ $0200
byte i
word vec @ $FFFE

proc on_irq() #interrupt
    switch ticks & 15
    case 0
        sum += 1
        break
    case 1
        sum += 4
        break
    case 2
        sum += 7
        break
    case 3
        sum += 10
        break
    case 4
        sum += 13
        break
    case 5
        sum += 16
        break
    case 6
        sum += 19
        break
    case 7
        sum += 22
        break
    case 8
        sum += 25
        break
    case 9
        sum += 28
        break
    case 10
        sum += 31
        break
    case 11
        sum += 34
        break
    case 12
        sum += 37
        break
    case 13
        sum += 40
        break
    case 14
        sum += 43
        break
    case 15
        sum += 46
        break
    end
    ticks += 1
end

proc main()
    vec = @on_irq
    asm
        cli
    end
    i = 0
    while ticks < 8
        if ticks > i
            log[i] = sum
            i += 1
        end
    end
    log[7] = sum
end
