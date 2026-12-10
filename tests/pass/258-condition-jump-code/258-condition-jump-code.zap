; Conditions as jump code: &&, || always short-circuit (checked through side effects),
; ! without a value (relation inversion, De Morgan, test for zero), mixed widths,
; long || chains, loops and boolean values in BYTE/WORD/LONG/return/argument contexts.
struct P
    byte x
    byte y
end
byte r[48] @40000
byte calls
byte ga[4]

func byte t(byte v)          ; records evaluation order, returns v
    calls = calls * 4 + v
    return v
end

func byte isbig(word w)
    return w > 1000 && w < 5000
end

func word wb(byte a, byte b)
    return a < b || a == 7
end

proc main()
    byte a = 5
    byte b = 0
    word w = $1200
    word wz = 0
    long l = $FF000000
    long lz = 0
    byte^ p = @a
    byte^ np = 0
    P p1
    P p2
    byte k
    byte i
    word res
    p1.x = 1
    p1.y = 2
    p2.x = 1
    p2.y = 2

    ; --- short-circuit order with side effects ---
    calls = 0
    if t(0) && t(1)
        r[0] = 1
    end
    r[1] = calls                    ; 00  (t(1) not called)
    calls = 0
    if t(2) || t(3)
        r[2] = 1                    ; 01
    end
    r[3] = calls                    ; 02  (t(3) not called)
    calls = 0
    if (t(0) || t(1)) && (t(2) || t(3))
        r[4] = 1                    ; 01
    end
    r[5] = calls                    ; 0*64+... = t0,t1,t2 → ((0*4+1)*4+2) = 6
    ; --- negation ---
    if !b
        r[6] = 1                    ; 01
    end
    if !(a > 4)
        r[7] = 1
    else
        r[7] = 2                    ; 02
    end
    if !(a == 5 && b == 0)
        r[8] = 1
    else
        r[8] = 2                    ; 02
    end
    if !(a == 4 || b == 1)
        r[9] = 3                    ; 03
    end
    if !!a
        r[10] = 4                   ; 04
    end
    if !w
        r[11] = 1
    else
        r[11] = 5                   ; 05
    end
    if !wz
        r[12] = 6                   ; 06
    end
    if l
        r[13] = 7                   ; 07  (LONG with zero low byte is true)
    end
    if !lz && l
        r[14] = 8                   ; 08
    end
    if !t(0)
        r[15] = 9                   ; 09
    end
    ; --- mixed widths and kinds ---
    if w > $1000 && l != 0 && p != np && p^ == 5
        r[16] = $10                 ; 10
    end
    if np != 0 && np^ == 5
        r[17] = 1
    end                             ; 00
    if p1 == p2 && a < 10
        r[18] = $12                 ; 12
    end
    if p1 != p2 || ga[a - 4] != 0
        r[19] = 1
    end                             ; 00
    if 1 && a
        r[20] = $14                 ; 14
    end
    if 0 || b
        r[21] = 1
    end                             ; 00
    ; --- long || chain (branch distances) ---
    k = 17
    if k == 1 || k == 2 || k == 3 || k == 4 || k == 5 || k == 6 || k == 7 || k == 8 || k == 9 || k == 10 || k == 11 || k == 12 || k == 13 || k == 14 || k == 15 || k == 16 || k == 17
        r[22] = $16                 ; 16
    end
    if (w > 1 && w < 2 && w > 3 && w < 4) || (l == $12345678 && lz == 1) || (k > 16 && k < 18 && w == $1200 && l == $FF000000)
        r[23] = $17                 ; 17
    end
    ; --- loops ---
    i = 0
    while i < 10 && ga[i & 3] == 0
        i = i + 1
        if i == 3
            ga[3] = 1
        end
    end
    r[24] = i                       ; 03 (ga[3] set at i=3, test ga[3]!=0 stops)
    i = 0
    repeat
        i = i + 1
    until i == 4 || i > 10
    r[25] = i                       ; 04
    i = 0
    while !(i >= 5)
        i = i + 2
    end
    r[26] = i                       ; 06
    ; --- value contexts ---
    k = a == 5 && b == 0
    r[27] = k                       ; 01
    k = a == 5 && b == 1
    r[28] = k                       ; 00
    k = !a
    r[29] = k                       ; 00
    res = a > 3 || b > 3
    r[30] = low(res)                ; 01
    r[31] = high(res)               ; 00
    w = $FFFF
    w = !b
    r[32] = low(w)                  ; 01
    r[33] = high(w)                 ; 00
    k = (a < 9) + (b < 9) + (a == 5 && b == 0)
    r[34] = k                       ; 03
    r[35] = isbig(1500)             ; 01
    r[36] = isbig(5000)             ; 00
    res = wb(3, 9)
    r[37] = low(res)                ; 01
    r[38] = high(res)               ; 00
    res = wb(9, 3)
    r[39] = low(res)                ; 00
    r[40] = t(a > 4 && b < 1)       ; 01
    l = $12345678
    l = a == 5 || b == 2
    r[41] = low(loww(l))            ; 01
    r[42] = high(highw(l))          ; 00
    r[43] = !lz                     ; 01
    r[44] = w > 0 && l > 0          ; 01
end
