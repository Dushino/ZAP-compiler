; RTS and JMP out of a procedure with #INTERRUPT leave the saved registers on the stack.  Labels of
; the procedure (also in another ASM block), subroutines inside of a block and procedures written
; completely in assembler are not reported.  The warnings are printed before the error.
volatile byte n

proc leaves() #interrupt
    n += 1
    asm
        ; rts in a comment
        lda #1
        rts
    end
    if n > 5
        asm
done:       jmp $E462       ; the operating system
            jmp (old)
        end
    end
end

proc stays() #interrupt
    asm
        jmp next
    end
    n = 2
    asm
next:   jsr sub
        jmp @end
sub:    inc _N
        rts
@end:   bne :+
        jmp :+
:       nop
    end
end

proc raw() #interrupt #asm
    inc _N
    rts
end

proc tail() #interrupt
    asm
        jmp _WORK
    end
end

proc work()
    n = 3
end

proc main()
    work()
    x = 1
end
