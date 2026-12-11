; FOR loops with the test at the bottom (loop rotation) and constant bounds as
; immediates: entry test omitted / duplicated (BYTE) / JMP to the test (WORD, LONG,
; pointer), zero-trip loops, break, continue (step, then test), step > 1, step -1,
; variable step, nested loops,
; running-pointer (strength-reduced) loop, constant names as bounds.
const byte LIMIT = 7
byte rb[16] @40000
word rw[4] @40016
long rl @40024
byte big[300]
word wa[4] = {10, 20, 30, 40}

func byte count_to(byte n)
    byte i
    byte c = 0
    for i = 0 to n
        c += 1
    end
    return c
end

func byte find(byte v)
    byte i
    for i = 0 to 200
        if big[i] == v
            return i
        end
    end
    return $FF
end

proc main()
    byte i, k, n, z
    word j, ws
    long l
    word^ p
    z = 0
    ; constant bounds, entry test omitted
    n = 0
    for i = 0 to 10
        n += i
    end
    rb[0] = n                       ; 45 = 2D
    rb[1] = i                       ; 0A
    ; variable end (BYTE), zero trips and some trips
    rb[2] = count_to(0)             ; 00
    rb[3] = count_to(5)             ; 05
    n = 0
    for i = 5 to z                  ; start >= end: zero trips
        n += 1
    end
    rb[4] = n                       ; 00
    ; constant name as bound, step 2
    n = 0
    for i = 1 to LIMIT step 2          ; 1, 3, 5
        n += i
    end
    rb[5] = n                       ; 09
    ; step -1 counts down (exclusive end)
    n = 0
    for i = 5 to 0 step -1          ; 5, 4, 3, 2, 1
        n += i
    end
    rb[6] = n                       ; 0F
    ; break and continue (continue performs the step, then the test)
    n = 0
    for i = 0 to 10
        if i == 3
            i = 5
            continue                ; → i = 6
        end
        if i == 8
            break
        end
        n += 1
    end
    rb[7] = n                       ; 0, 1, 2, 6, 7 → 05
    rb[8] = i                       ; 08
    n = 0
    k = 2
    for i = 0 to 9 step k           ; variable step: 0, 2, 4, 6, 8
        if i == 4
            continue
        end
        n += i
    end
    rb[13] = n                      ; 16 = 10
    rb[14] = i                      ; 0A
    ; nested loops
    n = 0
    for i = 0 to 4
        for k = i to 4
            n += 1
        end
    end
    rb[9] = n                       ; 4+3+2+1 = 0A
    ; strength-reduced running pointer, return from inside the loop
    for j = 0 to 300
        big[j] = low(j)
    end
    for i = 0 to 200
        n = big[i]
    end
    rb[10] = n                      ; C7
    rb[11] = find(77)               ; 4D
    rb[12] = find(250)              ; FF (not below 200)
    ; WORD loop, constant end > 255 and zero-trip WORD loop
    ws = 0
    for j = 250 to 260
        ws += j
    end
    rw[0] = ws                      ; 250+...+259 = 2545 = 09F1
    ws = 0
    for j = 300 to 300
        ws += 1
    end
    rw[1] = ws                      ; 0000
    ; pointer loop variable
    ws = 0
    for p = @wa to @wa[3] + 1       ; end: expression → FOR_END temp
        ws += p^
    end
    rw[2] = ws                      ; 100 = 0064
    ; LONG loop across 16 bits
    l = 0
    for l = $FFFE to $10002
        rl += 1
    end                             ; 4 iterations
    rw[3] = low(loww(l)) + 256 * high(loww(l))  ; 0002
end
