; comparison promotion matrix
byte rb[24] @40000
byte arr[4] = {100, 200, 50, 7}
long lv
func byte f(byte x)
    return x
end
proc main()
    byte a = 100
    byte b = 200
    byte i = 1
    word w300 = 300
    word wn = $FF9C
    long l300 = 300
    long ln = $FFFFFF9C
    word w1 = $FFFF
    word w2 = 1
    long l10000 = $10000
    byte x
    if a + b == l300                 ; LONG
        rb[0] = 1
    end
    if a - b == ln
        rb[1] = 1
    end
    if arr[0] + arr[i] == w300       ; non-RPN-safe operand
        rb[2] = 1
    end
    if arr[0] - arr[i] == wn
        rb[3] = 1
    end
    if -a == wn                      ; unary minus: 0 - 100 = FF9C
        rb[4] = 1
    end
    x = a + b == w300                ; value context
    rb[5] = x
    if a + b == w300 && a - b == wn  ; && / ||
        rb[6] = 1
    end
    if a + b != w300 || a - b != wn
        rb[7] = 2
    else
        rb[7] = 1
    end
    if w1 + w2 == l10000             ; WORD + WORD vs LONG: carry into bit 16
        rb[8] = 1
    end
    if a + b == 300                  ; WORD literal
        rb[9] = 1
    end
    if 300 == b + a
        rb[10] = 1
    end
    if a + b > 255                   ; BYTE == BYTE literal: 8-bit (44 > 255 false)
        rb[11] = 1
    end
    if a + b > w300 - 1              ; both sides arithmetic
        rb[12] = 1
    end
    x = 0
    while a + x < w300               ; loop condition: 100..299
        x += 50
    end
    rb[13] = x                       ; 200 = C8
    if f(a) + b == w300              ; call operand
        rb[14] = 1
    end
    if a + b == w300 - 0             ; 
        rb[15] = 1
    end
    lv = (a + b == w300)             ; LONG context (RPN / _gen_relational)
    rb[16] = low(loww(lv))
    if a + b == b + a                ; equal widths (BYTE): 8-bit both
        rb[17] = 1
    end
    if (a + b) * 2 == 600            ; MUL of promoted ADD
        rb[18] = 1
    end
    if a + b < 256                   ; 300 < 256 false
        rb[19] = 2
    else
        rb[19] = 1
    end
end
