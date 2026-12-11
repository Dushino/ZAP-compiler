; ADD/SUB promotion matrix: BYTE-result expressions in wider contexts
struct S
    word w
    long l
end
word rw[12] @40000
long rl[8] @40024
byte big[400]
byte rb[4] @40056
S s
word wa[4]
long la[4]
word gw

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
    rw[0] = b + a           ; 012C
    rw[1] = a - b           ; FF9C expected
    rw[2] = (a + c) - b     ; FFB4 (150-200)
    rw[3] = a - (b + c)     ; 100-250 = FF6A
    rw[4] = a - b + c       ; FFCE
    wa[1] = a - b           ; FF9C (array element)
    rw[5] = wa[1]
    s.w = a - b             ; FF9C (struct field)
    rw[6] = s.w
    rw[7] = fw(a, b)        ; FF9C (return value)
    pw(a - b)               ; FF9C (argument)
    rw[8] = gw
    rw[9] = w1 - w2         ; FFF0
    rw[10] = a - 1 - b      ; 99-200 = FF9B
    rl[0] = b + a           ; 0000012C
    rl[1] = a - b           ; FFFFFF9C
    rl[2] = w1 - w2         ; FFFFFFF0
    la[1] = a - b
    rl[3] = la[1]           ; FFFFFF9C
    s.l = a - b
    rl[4] = s.l             ; FFFFFF9C
    big[300] = $77
    big[56] = $11
    rb[0] = big[b + a]      ; index 300 → 77
    rb[1] = big[b - a + 256 - 300] ; index -44 → wraps? (diagnostic)
    rb[2] = b - a           ; 64 (BYTE target, wrap)
    rb[3] = a - b           ; 9C (BYTE target, wrap)
end
