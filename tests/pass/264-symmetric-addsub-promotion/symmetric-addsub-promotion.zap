; Symmetric ADD/SUB promotion: a BYTE +/- sub-expression in a wider context
; (WORD / LONG target, element, field, return value, argument, pointer offset,
; array index, WORD-typed condition) is computed in that width — carry for '+'
; and borrow for '-' alike (100 - 200 -> $FF9C in WORD, $FFFFFF9C in LONG).
struct S_T
    word w
    long l
end
word rw[12] @40000
long rl[8] @40024
byte rb[4] @40056
word mw[6] @40060
long ml @40072
byte mb[4] @40076
byte big[400]
S_T s
word wa[4]
long la[4]
word gw
word wv[300]
word wt[4] = {$1111, $2222, $3333, $4444}

func word fw(byte a, byte b)
    return a - b
end

proc pw(word x)
    gw = x
end

proc main()
    byte a = 100
    byte b = 200
    byte c = 50
    word w1 = $0010
    word w2 = $0020
    word w = 1000
    long l = 100000
    word^ p = @wv
    word^ q
    word^ r = @wt[2]
    rw[0] = b + a           ; 012C
    rw[1] = a - b           ; FF9C
    rw[2] = (a + c) - b     ; FFCE (150-200)
    rw[3] = a - (b + c)     ; FF6A (100-250)
    rw[4] = a - b + c       ; FFCE
    wa[1] = a - b           ; FF9C (array element)
    rw[5] = wa[1]
    s.w = a - b             ; FF9C (struct field)
    rw[6] = s.w
    rw[7] = fw(a, b)        ; FF9C (return value)
    pw(a - b)               ; FF9C (argument)
    rw[8] = gw
    rw[9] = w1 - w2         ; FFF0
    rw[10] = a - 1 - b      ; FF9B (99-200)
    rl[0] = b + a           ; 0000012C
    rl[1] = a - b           ; FFFFFF9C
    rl[2] = w1 - w2         ; FFFFFFF0
    la[1] = a - b
    rl[3] = la[1]           ; FFFFFF9C
    s.l = a - b
    rl[4] = s.l             ; FFFFFF9C
    big[300] = $77
    big[56] = $11
    rb[0] = big[b + a]              ; index 300 -> 77
    rb[1] = big[b - a + 256 - 300]  ; index 56 -> 11
    rb[2] = b - a           ; 64 (BYTE target wraps)
    rb[3] = a - b           ; 9C (BYTE target wraps)
    ; BYTE sub-expressions inside WORD / LONG / pointer expressions
    mw[0] = (a - b) + w     ; 0384 (1000 - 100)
    mw[1] = w + (a - b)     ; 0384
    ml = l + (a - b)        ; 0001863C (100000 - 100)
    q = p + (b - a)         ; +100 elements
    mw[2] = q - p           ; 0064
    q = q + (a - b)         ; -100 elements
    mw[3] = q - p           ; 0000
    if (a - b) + w == 900   ; WORD-typed condition
        mb[0] = 1
    end
    wv[b + a - 1] = $5678   ; index 299
    mw[4] = wv[299]         ; 5678
    wv[200] = $ABCD
    mw[5] = wv[(a - b) + 300]   ; index 200 -> ABCD
    w = (r + (b - a - 101))^    ; r - 1 element -> 2222
    mb[1] = low(w)
    mb[2] = high(w)
end
