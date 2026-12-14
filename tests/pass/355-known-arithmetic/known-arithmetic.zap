; -O1 computes + - & | ^ << >> of values that it knows, also when the carry goes into the next byte.
; In the decimal mode (SED in an ASM block) ADC and SBC have other results: there it must not.
word w
word x
long l
byte a
byte b
word big[300]
word r[24] @$9C40
byte at

proc note(word v)
    r[at] = v
    at += 1
end

proc main()
    word i
    at = 0
    w = 256
    w -= 2
    note(w)
    if w == 254
        note(1)
    end
    w = $12FF
    w += 1
    x = w << 3
    note(x)
    w = $8001
    x = w >> 1
    note(x)
    w = w << 1
    note(w)
    a = 200
    b = a + 100
    x = a + 100
    note(b)
    note(x)
    b = a - 201
    x = a - 201
    note(b)
    note(x)
    l = $FFFF
    l += 1
    note(loww(l))
    note(highw(l))
    l -= 2
    note(loww(l))
    note(highw(l))
    a = $55
    b = a ^ $FF
    b = b & $F0
    b = b | a
    note(b)
    i = 0
    while i < 300
        big[i] = i
        i += 1
    end
    x = 0
    for i = 0 to 300
        x += big[i]
    end
    note(x)
    asm
        sed
    end
    a = 9
    b = a + 3
    x = $99
    w = x + 2
    asm
        cld
    end
    note(b)
    note(w)
end
