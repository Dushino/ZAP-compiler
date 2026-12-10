; Register arguments: simple values loaded straight into A/X/Y, computed ones kept in
; the register or parked on the stack; order vs. side effects of later calls; nested
; calls in arguments must not clobber the caller's locals (slot sharing); defaults.
byte r[40] @40000
byte arr[4]
byte g = 5
byte k
word lastw

proc p3(byte a, byte b, byte c)
    r[k] = a
    r[k + 1] = b
    r[k + 2] = c
    k = k + 3
end

proc pw1(word w, byte b)
    lastw = w
    r[k] = low(w)
    r[k + 1] = high(w)
    r[k + 2] = b
    k = k + 3
end

proc pw2(word w, word v, byte b)
    r[k] = low(w)
    r[k + 1] = low(v)
    r[k + 2] = b
    k = k + 3
end

func byte inc_g()           ; side effect on g
    g = g + 1
    return g
end

func byte id(byte v)
    return v
end

proc pd(byte a, byte b = 7, byte c = 8)
    r[k] = a + b + c
    k = k + 1
end

proc main()
    byte x = $11
    byte y = $22
    byte i = 2
    word w = $3344
    k = 0
    arr[2] = $55
    p3(x, y, 1)                 ; 11 22 01
    p3(x, arr[i], y)            ; 11 55 22   (complex middle argument)
    p3(arr[i], x, id(9))        ; 55 11 09   (complex first and last)
    p3(g, inc_g(), g)           ; 05 06 06   (g read before the call, after it)
    p3(id(1), id(2), id(3))     ; 01 02 03
    pw1(w, x)                   ; 44 33 11
    pw1(@arr, id(4))            ; lo(@arr) hi(@arr) 04  (address replaced below)
    r[18] = lastw == @arr       ; 01
    r[19] = 0                   ; 00
    pw2(w + 1, $1234, y)        ; 45 34 22  (y must survive id(4) above)
    pd(1)                       ; 1+7+8 = 10h
    pd(1, 2)                    ; 0Bh
    pd(id(1), id(2), id(3))     ; 06
    r[38] = k                   ; 27 bytes written → 1B
end
