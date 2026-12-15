; ASM blocks in loops with -O1: a known block (only known instructions, labels @x of its own) is read:
; what it does not touch keeps its value across it, what it reads keeps the value that the code in front
; of it gives it.  Every block here is checked against the same loop without the optimisation.
byte out[24] @ $0200
byte hits, v, w
word sum

proc bump()
    hits += 1
end

proc main()
    byte i
    byte k
    ; a block that uses neither X nor Y: the counter can stay in a register
    for i = 0 to 10
        out[i] = i + 1
        asm
            inc _HITS
        end
    end
    ; a block that reads A as the code in front of it leaves it (decision B)
    v = 7
    asm
        sta _W
    end
    out[10] = w
    ; a block with its own loop (cheap local label) that changes X and the flags
    for i = 0 to 4
        asm
            ldx #3
@l:         inc _V
            dex
            bne @l
        end
        out[11 + i] = v
    end
    ; a block that calls a procedure and writes a variable that the loop reads
    k = 0
    while k < 3
        asm
            jsr _BUMP
            lda #$40
            sta _W
        end
        sum += w
        k += 1
    end
    ; an empty block between the setting of the carry and its use
    w = 200
    v = w + 100
    asm
    end
    out[16] = v
    out[17] = hits
    out[18] = LOW(sum)
    out[19] = HIGH(sum)
end
