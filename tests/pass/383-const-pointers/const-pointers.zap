; Writes through constant pointers: the pointer is constant, not the memory behind it.
; The address of a constant struct is the address of its data.
struct P
    byte x
    byte y
end

struct Q_T
    byte ^p
end

struct R_T
    byte x
    word y
end

const byte ^S = $0600
const byte ^T[2] = { $0610, $0620 }
const Q_T q = { $0630 }
const P c = { 11, 22 }
byte r @$0640

; reads and loops: the data are at known addresses ($0603, not through a pointer in TMP0)
const byte ^B = $0800
const word ^W = $0650
const long ^L = $0660
const R_T ^SP = $0670
byte out[8] @$0680
word k
byte j

func byte second(P ^p)
    return p^.y
end

proc main()
    S[3] = 7
    S^ = 5
    T[1][2] = 9
    T[0]^ = 8
    q.p[1] = 6
    q.p^ = 4
    r = second(@c)
    (S + 5)^ = c.x
    reads()
end

proc reads()
    word a
    W[2] = $1234
    L^ = $11223344
    SP^.y = $5566
    SP^.x = low(W[2])
    out[0] = S^                 ; 5
    out[1] = (S + 3)^           ; 7
    out[2] = high(W[2])         ; $12
    out[3] = high(SP^.y)        ; $55
    out[4] = low(highw(L^))     ; $22
    for j = 0 to 4
        B[j + 300] = j + 1      ; $092C..$092F
    end
    k = 0
    while k < 300
        B[k] = low(k)           ; $0800..$092B, over a page boundary
        k += 1
    end
    out[5] = B[299]             ; $2B
    a = @B[5]
    out[6] = low(a)
    out[7] = high(a)
end
