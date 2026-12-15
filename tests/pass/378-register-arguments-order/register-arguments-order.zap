; Register arguments that are computed: X / Y first, A last, without the stack, when no argument
; has side effects; a value whose code changes X or Y falls back to PHA / PLA.
byte out[24] @ $0200
byte g = 10
byte h = 3
word w = $1234
volatile byte v = 5
byte n

proc two(byte a, byte b)
    out[n] = a
    out[n + 1] = b
    n += 2
end

proc three(byte a, byte b, byte c)
    out[n] = a
    out[n + 1] = b
    out[n + 2] = c
    n += 3
end

func byte twice(byte x)
    return x * 2
end

proc main()
    n = 0
    two(g + 1, g + 2)               ; 11 12
    two(g - h, g & h)               ; 7 2
    three(g + h, g - h, g ^ h)      ; 13 7 9
    three(h * 3, g * 5, h + 200)    ; 9 50 203
    two(LOW(w) + 1, HIGH(w) - 1)    ; $35 $11
    two(v + 1, g + 1)               ; volatile: order kept, 6 11
    two(twice(h), g + 1)            ; a call: order kept, 6 11
    three(g, g + 1, 7)              ; 10 11 7
end
