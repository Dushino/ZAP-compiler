; The compiler ends the handler itself: RTI in an ASM block would skip the restoring of the
; registers.  In a comment, or in a procedure written completely in assembler, it does no harm.
volatile byte n

proc on_irq() #interrupt #asm
    inc _N
    rti
end

proc vbi() #interrupt
    n += 1
    asm
        ; rti in a comment
    end
    if n > 3
        asm
            lda #0
done:       rti
        end
    end
end

proc main()
    n = 0
end
