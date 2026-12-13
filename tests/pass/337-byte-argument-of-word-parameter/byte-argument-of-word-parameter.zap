; A BYTE argument of a WORD / LONG parameter is zero-extended also when the result of the call is
; stored into a BYTE, compared or used as an index
word r[14] @$9C40
volatile byte vb = 5
byte g = 200
byte a[300]
long l

; X must not be zero by chance
proc dirty() #asm
    ldx #$7F
    ldy #$7F
    rts
end

func byte high_of(word p, byte q)
    r[0] = q
    return HIGH(p)
end

func byte only(word p)
    r[11] = p
    return 1
end

func byte high_third(word p, word q, word s)
    return HIGH(p) + HIGH(q) + HIGH(s)
end

func byte bits(long p, byte q)
    return LOW(p >> 8) + LOW(p >> 16) + q
end

func word word_of(word p)
    return p
end

proc main()
    byte b
    word w = $7FFF
    dirty()
    b = high_of(vb, (g + g))
    r[1] = b
    w = w + 1
    dirty()
    b = high_third(1, w - $7FFF, g)
    r[2] = b
    dirty()
    b = high_third(g, vb, vb)
    r[3] = b
    dirty()
    b = bits(vb, 3)
    r[4] = b
    r[5] = 1
    w = $7F00
    dirty()
    if high_of(vb, LOW(w) + 1) == 0
        r[5] = 2
    end
    dirty()
    a[high_of(vb, g) + 1] = 77
    r[6] = a[1]
    dirty()
    b = LOW(word_of(vb)) + high_third(g, g, vb)
    r[7] = b
    dirty()
    b = HIGH(word_of(vb))
    r[8] = b
    dirty()
    b = high_of(word_of(vb), g)
    r[9] = b
    dirty()
    b = high_of(a[1], vb)
    r[10] = b
    ; a single argument
    dirty()
    b = only(g + vb)
    r[12] = r[11]
    dirty()
    if only(g ^ vb)
        r[13] = r[11]
    end
    dirty()
    b = only(w - 1)
end
