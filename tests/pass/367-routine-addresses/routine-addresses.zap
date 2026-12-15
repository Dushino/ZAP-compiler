; @procedure and @function are words: interrupt vectors, tables of routines, calls from assembler.
; A routine whose address is used can be called from anywhere: it is never removed and its
; variables share no memory with others.
word irq_vector @$FFFE
word nmi_vector @$FFFA
word r[32] @$9C40
volatile word irqs, nmis
word vec
word total
byte idx
byte big[300]

proc on_irq() #interrupt
    byte k
    for k = 0 to 3
        irqs += k
    end
end

proc on_nmi() #interrupt
    nmis += 1
end

; only their addresses are used
proc add_one()
    word a = 1
    word b = 2
    total += a * b - 1
end

proc add_ten()
    byte k
    word sum = 0
    for k = 0 to 5
        sum += k
    end
    total += sum
end

proc add_all()
    long l = 1000
    l = l / 10
    total += loww(l)
    idx += 1
end

func word twice(word x)
    word t = x
    return t + t
end

func byte flags(byte x)
    return x & $0F
end

const word jobs[4] = {@add_one, @add_ten, @add_all, @add_one}
const byte jobs_lo[3] = {low(@add_one), low(@add_ten), low(@add_all)}
const byte jobs_hi[3] = {high(@add_one), high(@add_ten), high(@add_all)}
word changed[4] = {@add_ten, @add_ten, @add_all, @add_one + 0}
word one_vector = @add_ten

; the only code that calls through a vector
proc call_vector()
    asm
        jsr go
        jmp done
    go:
        jmp (_VEC)
    done:
    end
end

proc call(word address)
    vec = address
    call_vector()
end

; RTS jumps behind the address on the stack
proc call_by_rts(word address)
    word before
    before = address - 1
    asm
        jsr go2
        jmp done2
    go2:
        lda _CALL_BY_RTS$BEFORE+1
        pha
        lda _CALL_BY_RTS$BEFORE
        pha
        rts
    done2:
    end
end

func word call_twice(word x)
    word result
    vec = @twice
    asm
        lda _CALL_TWICE$X
        ldx _CALL_TWICE$X+1
        jsr go3
        sta _CALL_TWICE$RESULT
        stx _CALL_TWICE$RESULT+1
        jmp done3
    go3:
        jmp (_VEC)
    done3:
    end
    return result
end

; the locals must survive the calls
proc use_table()
    byte k
    word a = 111
    word b = 222
    word c = 333
    long l = 444444
    for k = 0 to 4
        call(jobs[k])
        a += 1
        b += 2
    end
    r[0] = total
    r[1] = a
    r[2] = b
    r[3] = c
    r[4] = loww(l)
    r[5] = k
end

proc main()
    byte k
    word add_one = 5            ; hides the procedure in this routine
    irq_vector = @on_irq
    nmi_vector = @on_nmi
    asm
        cli
    end
    use_table()
    total = 0
    for k = 0 to 3
        call(jobs_lo[k] + (jobs_hi[k] << 8))
    end
    r[6] = total
    total = 0
    for k = 0 to 4
        call(changed[k])
    end
    r[7] = total
    call(one_vector)
    r[8] = total
    total = 0
    call_by_rts(@add_ten)
    r[9] = total
    call_by_rts(@add_all)
    r[10] = total
    r[11] = call_twice(1234)
    ; a called routine changes the index: it is not kept in the loop
    idx = 290
    idx = 2
    vec = @add_all
    for k = 0 to 5
        big[idx] = k + 1
        call_vector()
    end
    r[12] = big[2] + big[3] * 10
    r[13] = big[6]
    r[14] = idx
    ; comparisons and arithmetic
    vec = @twice
    r[15] = vec == @twice
    r[16] = vec == @add_ten
    r[17] = vec - @twice
    r[18] = @twice + 5 - vec
    if @add_ten != jobs[1] || @add_all != jobs[2]
        r[19] = 1
    end
    r[20] = low(@twice) == low(vec) && high(@twice) == high(vec)
    r[21] = add_one
    vec = @add_one
    r[22] = vec == @add_one
    asm
        sei
    end
    r[23] = irqs
    r[24] = nmis
end
