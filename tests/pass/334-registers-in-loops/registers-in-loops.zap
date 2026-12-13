; -O1: a register with the same value during the whole loop is loaded in front of the loop.
; The results must not depend on it: calls that keep or change registers, loops without a pass,
; loops entered at the condition, variables changed behind the back of the loop.
word r[16] @$9C40
byte a[40]
byte b[300]
byte limit = 7
byte n = 0
volatile byte v = 3
byte ^q
word w

; keeps A, X and Y
proc keeps_all() #asm
    pha
    txa
    pha
    tya
    pha
    inc _N
    lda #55
    tax
    tay
    pla
    tay
    pla
    tax
    pla
    rts
end

; changes Y only sometimes
proc sometimes() #asm
    lda _N
    and #3
    bne @end
    ldy #99
@end:
    rts
end

proc change_limit()
    limit += 1
end

func word sum(byte count)
    word s = 0
    byte i
    for i = 0 to count
        s += a[i]
    end
    return s
end

proc fill_small()
    byte i
    for i = 0 to 40
        a[i] = 1
    end
    r[0] = sum(40)
end

; the pointer needs Y = 0 and A holds the constant
proc fill_big()
    word i
    for i = 0 to 300
        b[i] = 3
    end
    r[1] = b[0] + b[255] + b[256] + b[299]
end

proc with_calls()
    byte i
    for i = 0 to 10
        a[i] = 5
        keeps_all()
        a[i + 10] = 5
    end
    r[2] = sum(20) + n
    for i = 0 to 10
        a[i] = 6
        sometimes()
        a[i + 10] = 6
    end
    r[3] = sum(20)
end

; not executed: the value in front of the loop must stay
proc no_pass(byte from)
    byte i
    byte x
    x = from
    for i = from to 5
        a[i] = 9
        x = 1
    end
    r[4] = x
    while x < 3
        a[0] = 200
        x += 1
    end
    r[5] = x + a[0]
end

; the limit is changed in the loop by a call and through a pointer
proc changing_limit()
    byte i = 0
    byte passes = 0
    limit = 3
    while i < limit
        i += 1
        passes += 1
        if passes < 5
            change_limit()
        end
    end
    r[6] = passes
    q = @limit
    i = 0
    passes = 0
    while i < limit
        i += 1
        passes += 1
        if passes < 4
            q^ = q^ + 1
        end
    end
    r[7] = passes
end

proc nested()
    byte i
    byte j
    byte total = 0
    for i = 0 to 4
        for j = 0 to 5
            a[j] = 2
            total += 2
        end
        a[i + 5] = 2
        for j = 4 to 0 step -1
            a[j + 10] = 0
        end
    end
    r[8] = sum(15) + total
end

proc with_asm()
    byte i
    for i = 0 to 6
        a[i] = 4
        asm
            ldy #17
            lda #18
            sta _N
        end
        a[i + 6] = 4
    end
    r[9] = sum(12) + n
end

proc volatile_in_loop()
    byte i
    byte x = 0
    for i = 0 to 5
        x += v
        v = v + 1
    end
    r[10] = x
end

; constants of both bytes of a word
proc words()
    byte i
    word t = 0
    for i = 0 to 9
        w = 256
        if i == 4
            w = 1
            continue
        end
        t += w
    end
    r[11] = t
    i = 0
    repeat
        w = 256
        i += 1
        if i > 200
            w = 2
        end
    until i == 255
    r[12] = w
end

proc main()
    fill_small()
    fill_big()
    with_calls()
    no_pass(9)
    changing_limit()
    nested()
    with_asm()
    volatile_in_loop()
    words()
    r[13] = 1234
end
