; Cases that show every option of the format (see tests/README.md).  The tests of the runner itself, where it has to
; notice wrong results, are in tests/check_runner.py.

;; case values  rule: CASES
byte n = 0
word w[3]
long l
byte text[6] = "Hi"
byte ^p = @n
struct Item
    byte kind
    word price
end
Item shelf[2] = {{1, 1000}, {2, 2000}}
byte fixed[4] @$0600
proc main()
    byte i
    for i = 5 to 2 step -1
        n += 1
        w[i - 3] = 0 - i
    end
    l = $12345678
    fixed[0] = 7
    fixed[1] = 'x'
end
;; expect n = 3, w = {-3, -4, -5}, l = $12345678
;; expect text = {'H', 'i', 0, 0, 0, 0}, text = {byte "Hi", 0, ...}
;; expect shelf = {byte 1, word 1000, byte 2, word 2000}
;; expect fixed = {byte 7, 'x', ...}
;; writes $0600-$0601

;; case static-of-a-routine  rule: CASES
byte sum
proc add(byte value)
    static word calls = 0
    calls += 1
    sum = value + calls
end
proc main()
    add(1)
    add(40)
end
;; expect add.calls = 2, sum = 42

;; case error  rule: CASES
byte x
proc main()
    x = 300
end
;; error 3:9: Constant value 300 (0x12C) does not fit in BYTE (0-255)

;; case warning  rule: CASES
byte i, high_part
proc main()
    high_part = high(i)
end
;; warning 3:17: HIGH() of a BYTE expression is always 0
;; expect high_part = 0

;; case two-files  rule: CASES
.include "shapes/square.zap"
word area
proc main()
    area = square(300 / 2)
end
;; expect area = 22500
;; file shapes/square.zap
func word square(word side)
    return side * side
end

;; case error-in-another-file  rule: CASES
.include "part.zap"
proc main()
end
;; error part.zap:2:10: Undefined variable 'MISSING'
;; file part.zap
proc helper()
    poke(missing, 0)
end

;; case flags-and-variants  rule: CASES
;; flags -D FAST
;; only 6502, 6502-O1
byte cpu, speed
.ifdef FAST
const byte SPEED_VALUE = 2
.else
const byte SPEED_VALUE = 1
.endif
proc main()
    speed = SPEED_VALUE
.ifdef 6502
    cpu = 1
.endif
end
;; expect cpu = 1, speed = 2

;; case code  rule: CASES
volatile byte port_value
proc main()
    port_value = 1
    port_value = 1
end
;; expect port_value = 1
;; code main =2 \bST[AXY] _PORT_VALUE$

;; case interrupts  rule: CASES
volatile byte ticks = 0, stopped = 0
word irq_vector @$FFFE
word nmi_vector @$FFFA
proc tick() #interrupt
    ticks += 1
end
proc button() #interrupt
    stopped = 1
end
proc main()
    irq_vector = @tick
    nmi_vector = @button
    asm
        cli
    end
    while !stopped
    end
end
;; irq 500, 1000, 1500
;; nmi 3000
;; writes $FFFA-$FFFB, $FFFE-$FFFF
;; expect ticks = 3, stopped = 1
