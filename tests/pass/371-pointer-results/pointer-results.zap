; The pointer returned by a function is used like a pointer variable: f()^, f()[i],
; (f() + n)^, f()^.field, also as assignment target; the function is called once per use.
struct PT_T
    byte x
    word y
end

byte arr[8] = {10, 20, 30, 40, 50, 60, 70, 80}
word warr[300]
long larr[3] = {$11223344, $55667788, $99AABBCC}
PT_T pts[3]
byte out[48] @ $0200
byte calls
byte sel

func byte ^first()
    calls += 1
    return @arr[1]
end

; returns @arr[1] and @arr[0] in turn
func byte ^pick()
    calls += 1
    sel += 1
    return @arr[sel & 1]
end

func word ^wp(byte k)
    calls += 1
    return @warr[k]
end

func long ^lp()
    return @larr[1]
end

func PT_T ^pt(byte k)
    calls += 1
    return @pts[k]
end

proc main()
    byte i
    word w
    byte s = 0
    pts[1].x = 7
    pts[1].y = $ABCD
    ; reads
    out[0] = first()^
    out[1] = (first() + 1)^
    out[2] = first()[2]
    out[3] = pt(1)^.x
    out[4] = HIGH(pt(1)^.y)
    out[5] = HIGHW(lp()^)
    out[6] = LOW((lp() - 1)^)
    out[7] = LOW(lp()[1])
    ; writes
    first()^ = 99
    first()[2] = 55
    (first() + 3)^ = 66
    pt(2)^.y = $1234
    wp(5)[1] = $4455
    lp()^ = $01020304
    out[8] = arr[1]
    out[9] = arr[3]
    out[10] = arr[4]
    out[11] = HIGH(pts[2].y)
    out[12] = HIGH(warr[6])
    out[13] = LOW(larr[1])
    ; compound assignment: one call
    calls = 0
    first()^ += 1
    pt(1)^.y += $0101
    (pt(0) + 1)^.x -= 2
    out[14] = arr[1]
    out[15] = LOW(pts[1].y)
    out[16] = pts[1].x
    out[17] = calls
    ; in loops: a call in every iteration
    calls = 0
    for i = 0 to 3
        s += pick()[i]
    end
    out[18] = s
    for i = 0 to 3
        pick()[i] = i + 100
    end
    out[19] = arr[0]
    out[20] = arr[2]
    out[21] = calls
    calls = 0
    for w = 0 to 150
        wp(100)[w] = w
    end
    out[22] = calls
    out[23] = LOW(warr[249])
    out[24] = LOW(warr[250])
    calls = 0
    i = 0
    while pick()[i] != 99 + 1
        i += 1
    end
    out[25] = i
    out[26] = calls
    ; comparisons and differences
    if first() == @arr[1] && pick() != @arr[7]
        out[27] = 1
    end
    out[28] = first() - @arr[0]
    out[29] = LOW(wp(10) + 1 - @warr[0])
    if pt(2) > pt(1)
        out[30] = 1
    end
    ; as argument and in a condition
    out[31] = LOW(wp(6)^)
    if first()^ == 100
        out[32] = 1
    end
end
