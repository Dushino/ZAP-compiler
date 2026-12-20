; WORD/LONG values without MATH0 copies: byte-wise compares, copies, inline + - & | ^,
; truth tests and LONG arguments with variables, constants, struct fields and small-array
; elements; overlapping union fields, pointer arithmetic and volatile operands fall back.
struct S_T
    byte tag
    long v
    word w
end
union U_T
    long l
    word h[2]
end
long r[12] @40000
byte rb[8] @40048
S_T s
U_T u
long la[8]
word wa[8]
long lt @40100 = $01020304   ; fixed address (volatile)

proc keep(long x, word y)
    r[11] = x + y
end

proc main()
    long a = $11223344
    long b = $00000010
    word w = $FFFF
    byte i = 3
    byte k = 0
    word^ wp = @wa
    s.v = $0A0B0C0D
    s.w = $0102
    la[3] = $10000000
    wa[2] = $8000
    r[0] = a                        ; copy
    r[1] = a + b                    ; 11223354
    r[2] = a - s.v                  ; 06172737
    r[3] = la[i] + w                ; 1000FFFF (word zero-extended)
    r[4] = s.v & $FFFF0000          ; 0A0B0000
    r[5] = la[3] ^ a                ; 01223344
    la[i] = la[i] + 1000            ; 100003E8
    r[6] = la[i]
    s.v = s.v - 1                   ; 0A0B0C0C
    r[7] = s.v | b                  ; 0A0B0C1C
    r[8] = -2                       ; FFFFFFFE
    u.l = $AABBCCDD
    u.l = u.l + u.h[1]              ; AABBCCDD + AABB = AABC7798 (overlapping union fields)
    r[9] = u.l
    wp = wp + 1                     ; pointer arithmetic: + 2 bytes
    r[10] = wp - @wa                ; 1 (distance in elements)
    keep(a, s.w)                    ; r[11] = 11223446
    if a == $11223344 && s.v != 0
        k = k | 1
    end
    if la[i] > a
        k = k | 2
    end
    if s.v < la[3]
        k = k | 4
    end
    if la[i]
        k = k | 8
    end
    if !(wa[2] >= $8000)
        k = k | $80
    end
    if lt == $01020304
        k = k | $10                 ; volatile operand (generic path)
    end
    if r[8] == -2
        k = k | $20
    end
    rb[0] = k                       ; 3D (la[i] > a is false)
    rb[1] = high(wa[2] + w)         ; 7F (16-bit wrap)
    w = wa[2] + wa[2]               ; 0000 (16-bit wrap)
    rb[2] = high(w)                 ; 00
end
