; An ASM block that names a local variable counts as an assignment to it.
byte res[3] @$0600

func byte constant()
    byte u
    asm
        LDA #5
        STA _CONSTANT$U
    end
    return u
end

func word both(byte n)
    word u
    byte v
    if n
        asm
            LDA #$34
            STA _BOTH$U
            LDA #$12
            STA _BOTH$U+1
        end
        v = 1
    else
        u = 0
        v = 2
    end
    return u + v
end

proc main()
    word w
    res[0] = constant()                 ; 5
    w = both(1)
    res[1] = low(w)                     ; $35
    res[2] = high(w)                    ; $12
end
