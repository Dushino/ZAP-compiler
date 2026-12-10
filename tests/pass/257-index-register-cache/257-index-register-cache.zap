; The index register (Y/X) is reused between small-array accesses only while it
; provably still holds index*scale: changes of the index (assignment, +=, through a
; pointer), other indices, calls, if/else merges, loops, switch and repeat.
byte a[16]
byte b[16]
word wa[8]
byte r[24] @40000
byte g

proc bump()
    g = g + 1
end

func byte idx2()
    return 2
end

proc main()
    byte i
    byte j
    byte k
    byte^ p
    for i = 0 to 16
        a[i] = i
        b[i] = i + $40
    end
    i = 3
    r[0] = a[i]             ; 03
    i = i + 1
    r[1] = a[i]             ; 04  (index changed by assignment)
    i += 1
    r[2] = a[i]             ; 05  (INC)
    j = 9
    r[3] = a[i] + b[j]      ; 05+49 = 4E  (other index in between)
    r[4] = a[i]             ; 05  (Y reloaded after b[j])
    bump()
    r[5] = a[i]             ; 05  (after JSR)
    if a[i] == 5
        i = 7
    else
        i = 8
    end
    r[6] = a[i]             ; 07  (merge after if/else changing i)
    k = 0
    for j = 0 to 4
        k = k + a[i]        ; i constant inside loop, Y re-used? must still be right
        i = i + 1
    end
    r[7] = k                ; 7+8+9+10 = 34 = 22h
    r[8] = a[i]             ; 0B
    p = @i
    p^ = 1
    r[9] = a[i]             ; 01  (index changed through pointer)
    k = a[i]
    switch k
        case 1
            r[10] = a[i] + 1    ; 02
        case 2
            r[11] = 9           ; fall-through: 09
            break
        default
            r[12] = 99
    end
    i = 2
    wa[i] = $1234
    r[13] = high(wa[i])         ; 12
    wa[i] = wa[i] + b[i]        ; 1234 + 42 = 1276
    r[14] = low(wa[i])          ; 76
    a[i] = b[idx2() + 1]        ; a[2] = b[3] = 43
    r[15] = a[i]                ; 43
    i = 5
    while i < 8
        a[i] = a[i] + $10
        i += 1
    end
    r[16] = a[5]                ; 15
    r[17] = a[7]                ; 17
    r[18] = a[8]                ; 08
    i = 1
    repeat
        b[i] = 0
        i = i + 2
    until i > 5
    r[19] = b[3]                ; 00
    r[20] = b[4]                ; 44
end
