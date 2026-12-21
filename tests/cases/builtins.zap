; Built-in functions: low / high / loww / highw, poke, peek, their names.

;; case one-argument-for-low  rule: FN-3
byte r
proc main()
    r = low(1, 2)
end
;; error 3:9: LOW() expects exactly one argument

;; case no-struct-for-high  rule: FN-3
struct P
    byte x
end
P one
byte r
proc main()
    r = high(one)
end
;; error 7:9: LOW/HIGH not supported for struct values

;; case bytes-2-and-3-of-a-long  rule: FN-5
long l = $12345678
byte third, fourth
proc main()
    third = low(highw(l))
    fourth = high(highw(l))
end
;; expect third = $34, fourth = $12

;; case poke-writes-one-byte  rule: FN-7
; The address is any 16-bit expression.
byte buffer[3] = {0, 0, 0}
word place
byte read_back
proc main()
    place = @buffer
    poke(place + 1, 7)
    read_back = peek(@buffer + 1)
end
;; expect buffer = {0, 7, 0}, read_back = 7

;; case poke-to-constant-data  rule: FN-7, CONST-6
; Also the address of constant data (the runner cannot follow a write to a constant: only compiled).
;; compile
const byte table[2] = {1, 2}
proc main()
    poke(@table, 9)
end

;; case poke-of-a-word-value  rule: FN-8
word w = 300
proc main()
    poke($9000, w)
end
;; error 3:5: POKE() value must be BYTE, use LOW() or HIGH() for WORD values

;; case poke-to-a-long-address  rule: FN-8
long l = $9000
proc main()
    poke(l, 1)
end
;; error 3:5: POKE() address must be BYTE or WORD, use LOWW() or HIGHW() for LONG values

;; case every-poke-and-peek-is-performed  rule: FN-9
; Two writes of the same place and two reads stay in the code of every variant.
;; code MAIN =2 \bSTA \$9000\b
;; code MAIN =2 \bLD[AXY] \$9000\b
;; writes $9000
byte first, second
proc main()
    poke($9000, 1)
    poke($9000, 2)
    first = peek($9000)
    second = peek($9000)
end
;; expect first = 2, second = 2

;; case peek-reads-one-byte  rule: FN-10
word data = $1234
byte ^p = @data
byte low_byte, high_byte
proc main()
    low_byte = peek(@data)
    high_byte = peek(p + 1)
end
;; expect low_byte = $34, high_byte = $12

;; case peek-of-a-long-address  rule: FN-10
long l = $9000
byte r
proc main()
    r = peek(l)
end
;; error 4:9: PEEK() address must be BYTE or WORD, use LOWW() or HIGHW() for LONG values

;; case procedure-named-like-a-built-in  rule: FN-11
proc poke()
end
proc main()
end
;; error 1:1: 'POKE' is a built-in keyword and cannot be used as a procedure or function name

;; case function-named-like-a-built-in  rule: FN-11
func byte low(byte x)
    return x
end
proc main()
end
;; error 1:1: 'LOW' is a built-in keyword and cannot be used as a procedure or function name

;; case poke-of-a-long-value  rule: FN-8
long l = 5
proc main()
    poke($9000, l)
end
;; error 3:5: POKE() value must be BYTE, use LOW()/HIGH()/LOWW()/HIGHW() for LONG values
