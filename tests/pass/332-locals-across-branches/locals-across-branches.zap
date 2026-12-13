; Memory shared by local variables: a value that is needed after a SWITCH without a matching
; branch, in the next branch (fall-through) or after a loop that is not executed must survive.
word r[10] @$9C40
byte g = 1
byte zero = 0

proc trace(byte v)
    g += v
end

proc no_match()
    byte x
    byte y
    x = 77
    y = g + 1
    switch y
        case 9
            x = 1
            break
        case 8
            x = 2
    end
    r[0] = x
end

proc while_skipped()
    byte x
    byte y
    byte z
    x = 77
    z = g + 4
    r[1] = z
    y = g + 1
    while y < zero
        x = 1
        y += 1
    end
    r[1] += x
end

proc for_skipped()
    byte x
    byte z
    byte i
    x = 77
    z = g + 4
    r[2] = z
    for i = g to zero
        x = 1
    end
    r[2] += x
end

proc fall_through()
    byte x
    byte y
    x = 77
    switch g
        case 1
            y = g + 5
            r[3] = y
        default
            r[3] += x
    end
end

proc call_in_branch(byte n)
    byte x
    x = 77
    switch n
        case 1
            trace(n - 1)
        case 2
            r[4] = x
    end
end

proc repeat_break()
    byte x
    byte z
    byte i
    x = 77
    z = g + 4
    r[5] = z
    i = 3
    repeat
        i += g
        if i > 2
            break
        end
        x = 1
    until i > 100
    r[5] += x
end

func byte default_first(byte n)
    byte x
    byte y
    x = n + 10
    switch n
        default
            y = n + 1
            trace(y - y)
        case 200
            return x
    end
    return y
end

proc main()
    no_match()
    while_skipped()
    for_skipped()
    fall_through()
    call_in_branch(1)
    repeat_break()
    r[6] = default_first(5)
    r[7] = default_first(200)
end
