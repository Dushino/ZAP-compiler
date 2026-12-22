; Small arrays (up to 256 bytes) with a BYTE index in loops: the offset i * size waits in a hidden variable
; or in Y, constants in the index are added to the address.  Indices at both ends of the arrays, also
; where i * size alone does not fit into a byte, changes of the index in the body, nested loops.
struct P
    byte x
    word y
end
struct T
    byte x
    word y
    byte z[3]
    long l
end
byte bs[250]
word ws[128]
long ls[64]
P ps[85]
T ts[25]
word r[19] @$9C40
word sum
byte at

proc check()
    byte k
    sum = 0
    for k = 0 to 250
        sum += bs[k]
    end
    for k = 0 to 128
        sum = sum * 3 + ws[k]
    end
    for k = 0 to 64
        sum = sum * 3 + (loww(ls[k]) ^ highw(ls[k]))
    end
    for k = 0 to 85
        sum = sum * 3 + ps[k].y + ps[k].x
    end
    for k = 0 to 25
        sum = sum * 3 + ts[k].y + ts[k].x
        sum += loww(ts[k].l)
    end
    r[at] = sum
    at += 1
end

proc main()
    byte i, j, n, m
    at = 0
    for i = 0 to 64
        ws[i + 64] = i * 300
        ls[i] = i * 1000
        ps[i + 21].y = i * 77
        bs[i * 3] = i
    end
    check()
    for i = 0 to 250
        bs[i] = bs[i] ^ 186
    end
    n = 125
    for i = 0 to n
        bs[i] = ws[i + 3] ^ 141
        ws[i] += bs[i]
    end
    for i = 60 to 0 step -1
        bs[i] = ls[i + 3] ^ 137
    end
    for i = 0 to 82 step 3
        bs[i + 1] = ps[i + 1].y ^ 81
        ps[i].y += bs[i]
    end
    check()
    i = 1
    while i < 85
        bs[i] = ps[i - 1].x + 89
        i += 1
    end
    i = 0
    repeat
        bs[i + 2] = ts[i + 3].y + 196
        ts[i].y += bs[i]
        i += 1
    until i == 22
    for i = 0 to 22
        bs[i] = ts[i + 3].l ^ 70
    end
    n = 127
    for i = 0 to n
        ws[i + 1] = bs[i + 3] ^ 168
        bs[i] += ws[i]
    end
    check()
    for i = 125 to 1 step -1
        ws[i + 2] = ws[i - 1] ^ 172
    end
    for i = 0 to 61 step 3
        ws[i + 1] = ls[i + 1] - 143
        ls[i] += ws[i]
    end
    i = 1
    while i < 82
        ws[i - 1] = ps[i + 3].y + 199
        i += 1
    end
    i = 1
    repeat
        ws[i] = ps[i - 1].x + 146
        ps[i].x += ws[i]
        i += 1
    until i == 85
    check()
    for i = 1 to 25
        ws[i - 1] = ts[i].y - 38
    end
    n = 25
    for i = 0 to n
        ws[i + 2] = ts[i].l - 137
        ts[i].l += ws[i]
    end
    for i = 61 to 0 step -1
        ls[i + 2] = bs[i + 1] - 83
    end
    for i = 1 to 62 step 3
        ls[i] = ws[i - 1] ^ 106
        ws[i] += ls[i]
    end
    check()
    i = 0
    while i < 63
        ls[i + 1] = ls[i + 1] ^ 142
        i += 1
    end
    i = 0
    repeat
        ls[i] = ps[i].y + 149
        ps[i].y += ls[i]
        i += 1
    until i == 64
    for i = 1 to 62
        ls[i + 2] = ps[i - 1].x + 70
    end
    n = 22
    for i = 1 to n
        ls[i - 1] = ts[i + 3].y ^ 64
        ts[i].y += ls[i]
    end
    check()
    for i = 21 to 0 step -1
        ls[i + 2] = ts[i + 3].l - 49
    end
    for i = 0 to 82 step 3
        ps[i + 1].y = bs[i] + 141
        bs[i] += ps[i].y
    end
    i = 0
    while i < 84
        ps[i + 1].y = ws[i] ^ 51
        i += 1
    end
    i = 0
    repeat
        ps[i + 1].y = ls[i + 1] + 75
        ls[i] += ps[i].y
        i += 1
    until i == 63
    check()
    for i = 0 to 82
        ps[i].y = ps[i + 3].y + 96
    end
    n = 84
    for i = 0 to n
        ps[i].y = ps[i + 1].x - 109
        ps[i].x += ps[i].y
    end
    for i = 23 to 0 step -1
        ps[i].y = ts[i + 1].y ^ 85
    end
    for i = 0 to 22 step 3
        ps[i + 1].y = ts[i + 1].l + 33
        ts[i].l += ps[i].y
    end
    check()
    i = 1
    while i < 85
        ps[i - 1].x = bs[i + 3] - 141
        i += 1
    end
    i = 1
    repeat
        ps[i].x = ws[i - 1] + 79
        ws[i] += ps[i].x
        i += 1
    until i == 85
    for i = 1 to 64
        ps[i - 1].x = ls[i - 1] ^ 114
    end
    n = 85
    for i = 0 to n
        ps[i].x = ps[i].y + 109
        ps[i].y += ps[i].x
    end
    check()
    for i = 82 to 0 step -1
        ps[i + 2].x = ps[i].x + 159
    end
    for i = 0 to 22 step 3
        ps[i + 1].x = ts[i + 1].y - 186
        ts[i].y += ps[i].x
    end
    i = 0
    while i < 24
        ps[i].x = ts[i + 1].l - 21
        i += 1
    end
    i = 0
    repeat
        ts[i + 2].y = bs[i + 3] + 187
        bs[i] += ts[i].y
        i += 1
    until i == 23
    check()
    for i = 0 to 25
        ts[i].y = ws[i + 1] + 91
    end
    n = 24
    for i = 0 to n
        ts[i + 1].y = ls[i] + 97
        ls[i] += ts[i].y
    end
    for i = 24 to 1 step -1
        ts[i - 1].y = ps[i].y + 157
    end
    for i = 0 to 22 step 3
        ts[i + 1].y = ps[i + 1].x ^ 78
        ps[i].x += ts[i].y
    end
    check()
    i = 0
    while i < 24
        ts[i + 1].y = ts[i + 1].y - 112
        i += 1
    end
    i = 0
    repeat
        ts[i].y = ts[i].l + 100
        ts[i].l += ts[i].y
        i += 1
    until i == 25
    for i = 1 to 25
        ts[i - 1].l = bs[i] + 7
    end
    n = 25
    for i = 1 to n
        ts[i - 1].l = ws[i + 1] + 31
        ws[i] += ts[i].l
    end
    check()
    for i = 22 to 0 step -1
        ts[i + 2].l = ls[i + 1] ^ 195
    end
    for i = 0 to 22 step 3
        ts[i + 1].l = ps[i + 3].y + 113
        ps[i].y += ts[i].l
    end
    i = 1
    while i < 25
        ts[i - 1].l = ps[i + 1].x + 180
        i += 1
    end
    i = 1
    repeat
        ts[i + 2].l = ts[i - 1].y - 140
        ts[i].y += ts[i].l
        i += 1
    until i == 23
    check()
    for i = 0 to 23
        ts[i + 2].l = ts[i].l ^ 64
    end
    check()
    for i = 130 to 250
        ws[i - 125] = i
    end
    n = 200
    for i = 100 to n
        bs[i + 20] ^= 5
    end
    for i = 250 to 199 step -1
        ps[i - 199].y += i
    end
    check()
    for i = 0 to 100
        ws[i] = i
        if i == 50
            i += 20
        end
        ws[i + 1] += 3
    end
    i = 60
    while i != 0
        ls[i] = ls[i - 1]
        i -= 1
        ts[i & 15].y = i
    end
    i = 3
    m = 120
    repeat
        ws[i] ^= i
        i = i * 2 + 1
    until i > m
    check()
    i = 250
    repeat
        ls[i & 63] = i
        i += 1
    until i == 5
    for i = 0 to 10
        for j = 0 to 6
            ws[i] += ps[j].y
            ts[j].y = ws[i]
        end
        ls[i] = j
    end
    check()
    for i = 0 to 128
        if i == 7
            continue
        end
        if i == 90
            break
        end
        ws[i] = bs[i]
    end
    r[at] = i
    at += 1
    check()
end
