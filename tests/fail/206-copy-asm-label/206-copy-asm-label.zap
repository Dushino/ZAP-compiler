; A copy of a routine whose ASM block defines a label would define it twice
word vec @ $FFFE
byte count
proc advance() #copy
    asm
        inc _COUNT
        bne done
        inc _COUNT
done:
    end
end
proc on_irq() #interrupt
    advance()
end
proc main()
    vec = @on_irq
    advance()
end
