; Comparisons are evaluated in the width of the wider operand (C-like): a BYTE / WORD
; operand with + / - (or unary minus) compared with a WORD / LONG one keeps its carry
; and borrow.  Operands of equal width compare in that width (BYTE == BYTE wraps).
; Also: 32-bit compare with a computed left operand no longer loses the right one.
byte rb[32] @40000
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
    long l2 = 2
    long l3 = 3
    long l6 = 6
    byte x
    if a + b == w300                 ; 0: WORD
        rb[0] = 1
    end
    if a - b == wn                   ; 1
        rb[1] = 1
    end
    if w300 == a + b                 ; 2: operands swapped
        rb[2] = 1
    end
    if a + b == l300                 ; 3: LONG
        rb[3] = 1
    end
    if a - b == ln                   ; 4
        rb[4] = 1
    end
    if l300 == b + a                 ; 5: LONG, computed right operand
        rb[5] = 1
    end
    if ln < a - b                    ; 6: FFFFFF9C < FFFFFF9C false
        rb[6] = 2
    else
        rb[6] = 1
    end
    if arr[0] + arr[i] == w300       ; 7: non-RPN-safe operand
        rb[7] = 1
    end
    if arr[0] - arr[i] == wn         ; 8
        rb[8] = 1
    end
    if -a == wn                      ; 9: unary minus
        rb[9] = 1
    end
    x = a + b == w300                ; 10: 0/1 value
    rb[10] = x
    if a + b == w300 && a - b == wn  ; 11: && / ||
        rb[11] = 1
    end
    if a + b != w300 || a - b != wn  ; 12
        rb[12] = 2
    else
        rb[12] = 1
    end
    if w1 + w2 == l10000             ; 13: WORD + WORD vs LONG: carry into bit 16
        rb[13] = 1
    end
    if a + b == 300                  ; 14: WORD constant
        rb[14] = 1
    end
    if 300 == b + a                  ; 15
        rb[15] = 1
    end
    if a + b > 255                   ; 16: BYTE vs BYTE constant: 8-bit (44 > 255 false)
        rb[16] = 2
    else
        rb[16] = 1
    end
    if a + b > w300 - 1              ; 17: both sides computed
        rb[17] = 1
    end
    x = 0
    while a + x < w300               ; 18: loop condition, x = 0, 50, ..., 200
        x += 50
    end
    rb[18] = x                       ; C8
    if f(a) + b == w300              ; 19: call operand
        rb[19] = 1
    end
    lv = (a + b == w300)             ; 20: LONG context
    rb[20] = low(loww(lv))
    if a + b == b + a                ; 21: equal widths (BYTE): both wrap
        rb[21] = 1
    end
    if (a + b) * 2 == 600            ; 22: MUL of a promoted ADD
        rb[22] = 1
    end
    if a + b < 256                   ; 23: 300 < 256 false
        rb[23] = 2
    else
        rb[23] = 1
    end
    if a - b < w300                  ; 24: unsigned: $FF9C < 300 false
        rb[24] = 2
    else
        rb[24] = 1
    end
    if l2 * l3 == l6                 ; 25: computed LONG left operand (MATH1 preserved)
        rb[25] = 1
    end
    if l2 * l3 < l2 * l6             ; 26: both computed
        rb[26] = 1
    end
    if l6 > l2 * l2                  ; 27: addressable left, computed right (swapped)
        rb[27] = 1
    end
end
