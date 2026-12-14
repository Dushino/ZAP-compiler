; a[i + 1], a[i - 2] ...: LDY i / INY for small arrays.  The offset has 8 bits there: 255 + 1 is element 0.
struct Queue
    byte first
    byte data[12]
    byte last
end
byte a[16]
byte ring[256]
byte big[300]
Queue q
word r[40] @$9C40
byte i, j, t
word w
byte pos[3] = {2, 9, 250}
byte ^p

func byte next()
    i += 1
    return i
end

proc main()
    for w = 0 to 300
        big[w] = low(w) ^ $5A
    end
    for i = 0 to 16
        a[i] = i * 3 + 1
    end
    for w = 0 to 256
        ring[w] = low(w) ^ $FF
    end
    i = 5
    j = 9
    w = $0307
    r[0] = a[i + 1]
    r[1] = a[i - 1]
    r[2] = a[i + 3]
    r[3] = a[i - 3]
    r[4] = a[i + 4]
    r[5] = a[2 + i]
    r[6] = a[i - 1 + 3]
    r[7] = a[i] + a[i + 1] + a[i - 1]
    r[8] = a[low(w)]
    r[9] = a[low(w) + 1]
    r[10] = a[high(w) - 1]
    r[11] = a[pos[0] + 1]
    r[12] = a[pos[1]]
    ; a computed value stays in A
    a[i + 1] = t + j * 2 + a[i]
    r[13] = a[6]
    a[i - 2] += 7
    r[14] = a[3]
    a[low(w)] = j ^ a[i - 2]
    r[15] = a[7]
    a[i + 1] = a[i + 2]
    r[16] = a[6]
    a[j - 1] = next() + a[i + 1]
    r[17] = a[8]
    ; a field as the index
    q.first = 2
    q.last = 4
    q.data[q.first] = 11
    q.data[q.first + 1] = 12
    q.data[q.last] = q.data[q.first] + q.data[q.last - 1]
    r[18] = q.data[4]
    r[19] = q.data[q.last - 2]
    ; the offset wraps around
    i = 255
    r[20] = ring[i + 1]
    r[21] = ring[i + 3]
    i = 0
    r[22] = ring[i - 1]
    r[23] = ring[i - 3]
    ring[i - 2] = 5
    r[24] = ring[254]
    ; pointers and large arrays: 16 bits
    i = 255
    p = @big
    r[25] = big[i + 1]
    r[26] = p[i + 2]
    r[27] = (p + i + 3)^
    r[28] = p[pos[2] + 7]
    r[29] = peek(@big + i + 1)
    ; sort: neighbours are compared and exchanged
    a[0] = 40
    a[1] = 10
    a[2] = 30
    a[3] = 20
    for j = 0 to 3
        i = 0
        while i < 3
            if a[i] > a[i + 1]
                t = a[i]
                a[i] = a[i + 1]
                a[i + 1] = t
            end
            i += 1
        end
    end
    r[30] = a[0]
    r[31] = a[1]
    r[32] = a[2]
    r[33] = a[3]
    ; move down
    i = 0
    repeat
        a[i] = a[i + 1]
        i += 1
    until i == 3
    r[34] = a[0]
    r[35] = a[2]
end
