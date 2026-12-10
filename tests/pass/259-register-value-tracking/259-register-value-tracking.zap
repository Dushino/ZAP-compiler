; Register / flag / memory value tracking pass (regopt.py, -O1): values reused across
; forward branches, liveness at branch targets, aliases through pointers, indexed stores,
; calls changing globals, carry chains, loops, zero stores and transfers between registers.
byte r[40] @40000
byte g
byte garr[8]
word gw

proc setg(byte v)
    g = v
end

func byte twice(byte v)
    return v + v
end

func byte bump()
    g = g + 1
    return g
end

proc main()
    byte a = 7
    byte b = 7
    byte c = 0
    byte d
    byte e
    byte i
    byte k
    byte^ p
    byte arr[8]
    word w

    ; same value in two locals, then branch on it and reuse
    if a == b
        c = a
    end
    r[0] = c                    ; 07
    ; register value reused after a forward branch, target needs A
    d = a
    if d != 7
        d = 1
    end
    r[1] = d                    ; 07
    ; value changed through a pointer (alias of a local)
    e = 3
    p = @e
    p^ = 9
    r[2] = e                    ; 09
    ; indexed store must invalidate knowledge about the array
    arr[2] = 4
    k = arr[2]
    i = 2
    arr[i] = 6
    r[3] = arr[2]               ; 06
    r[4] = k                    ; 04
    ; call changes a global between two reads
    g = 1
    setg(5)
    r[5] = g                    ; 05
    k = bump()
    r[6] = k                    ; 06
    r[7] = g                    ; 06
    ; same constant to several targets, then other constants
    garr[0] = 0
    garr[1] = 0
    garr[2] = 1
    garr[3] = 0
    r[8] = garr[1]              ; 00
    r[9] = garr[2]              ; 01
    ; word arithmetic with carry chains
    w = $00FF
    w = w + 1
    r[10] = low(w)              ; 00
    r[11] = high(w)             ; 01
    w = w - 2
    r[12] = low(w)              ; FE
    r[13] = high(w)             ; 00
    gw = w + w
    r[14] = low(gw)             ; FC
    r[15] = high(gw)            ; 01
    ; repeated reads in a loop, value changes each iteration
    k = 0
    for i = 0 to 5
        k = k + i
        arr[i] = k
    end
    r[16] = k                   ; 0A
    r[17] = arr[3]              ; 06
    ; function results used twice
    r[18] = twice(a) + twice(3) ; 0E + 06 = 14
    ; zero stores mixed with live A
    a = 0
    b = 0
    c = a + 5
    r[19] = c                   ; 05
    r[20] = b                   ; 00
    ; a value stored and the same variable re-read after a label
    d = 2
    while d < 5
        d = d + 1
    end
    r[21] = d                   ; 05
    ; the same local written twice, read in between through a branch
    e = 1
    if r[0] == 7
        e = e + 10
    end
    e = e + 1
    r[22] = e                   ; 0C
    ; x/y registers reused for values
    k = 9
    i = k
    arr[i - 4] = k
    r[23] = arr[5]              ; 09
    r[24] = i                   ; 09
end
