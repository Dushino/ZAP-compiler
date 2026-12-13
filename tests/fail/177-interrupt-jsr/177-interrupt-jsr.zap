byte n

proc vbi() #interrupt
    n += 1
end

proc install()
    asm
        lda #<_VBI      ; the address may be used
        sta $FFFA
        jsr _VBI
    end
end

proc main()
    install()
end
