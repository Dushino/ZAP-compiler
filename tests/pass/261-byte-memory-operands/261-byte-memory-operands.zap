; 8-bit + - & | ^ with a memory operand (constant, variable, low/high, small-array
; element): no temporaries; operand order kept when a call could change a variable;
; pointer arithmetic inside byte expressions stays 16-bit; WORD targets do not wrap.
byte r[32] @40000
byte hwreg @40100 = $0F     ; fixed address (treated as volatile)
byte g = 10
byte a1[4] = { 1, 2, 3, 4 }
byte a2[4] = { 10, 20, 30, 40 }
word gw = $1234
long gl = $11223344

func byte bumpg()           ; changes g
    g = g + 1
    return 100
end

func byte f3()
    return 3
end

proc main()
    byte x = 5
    byte y = 7
    byte i = 1
    byte j = 2
    byte^ bp = @a1
    word w
    r[0] = x + y + 3 + x                        ; 14h
    r[1] = low(gw) + high(gw) + low(gl)         ; 34+12+44 = 8A
    r[2] = a1[i] + a2[j] + a1[3]                ; 2+30+4 = 24h
    r[3] = (x & $0E) | (y ^ $FF)                ; 04 | F8 = FC
    r[4] = f3() + x                             ; 08 (swap: x is a local, f3 has no effect on it)
    r[5] = g + bumpg()                          ; 10 + 100 = 6Eh (g read BEFORE the call)
    r[6] = g                                    ; 0B
    r[7] = bumpg() + g                          ; 100 + 12 = 70h
    r[8] = hwreg + f3()                         ; 0F + 3 = 12h
    r[9] = x - f3()                             ; 02 (SUB with complex right: generic path)
    r[10] = (bp + 1)^ + 1                       ; a1[1]+1 = 03
    r[11] = (bp + i)^ + a2[i]                   ; 2 + 20 = 16h
    r[12] = a1[i] + a1[i + 1] + a2[i]           ; 2 + 3 + 20 = 19h
    w = x + 250                                 ; WORD target: 255 → no wrap = 00FF
    r[13] = low(w)                              ; FF
    w = y + 250                                 ; 257 → 0101 (16-bit, no 8-bit wrap)
    r[14] = high(w)                             ; 01
    r[15] = y + 250                             ; 8-bit wrap: 01
    r[16] = x - y                               ; FE
    r[17] = (x + y) - (y - x)                   ; 12 - 2 = 0A
    r[18] = 3 - x                               ; FE
end
