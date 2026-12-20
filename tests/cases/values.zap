; A value and the place where it is stored: assignment, argument, default value, result, initializer, list, poke(), start of a
; for loop.  A constant has to fit, an address does not fit into a BYTE, other values are cut to the width of the place.

;; case limits-of-constants  rule: VALUE-FITS
byte b1 = 255, b2 = -128, b3 = ~0, b4 = 250 + 10 - 5, b5 = 300 / 2
word w1 = 65535, w2 = -32768, w3 = 256 * 255
long l1 = 4294967295, l2 = -2147483648, l3 = 65535 + 1
byte list[3] = {255, -1, 1000 / 4}
const word BIG = 1000
byte part
func byte last()
    return 255
end
proc main()
    part = BIG >> 2
    b1 = last()
    poke(@list[2], BIG - 900)
end
;; expect b1 = 255, b2 = 128, b3 = 255, b4 = 255, b5 = 150, part = 250
;; expect w1 = 65535, w2 = $8000, w3 = $FF00, l1 = $FFFFFFFF, l2 = $80000000, l3 = $10000
;; expect list = {255, 255, 100}

;; case complement-of-a-constant  rule: VALUE-FITS
; ~ gives an unsigned number in the width of the expression.
byte b = ~$0F
word w = ~$0F
long l = ~$0F
word part
proc main()
    part = LOWW(~$0F | $12345678)
end
;; expect b = $F0, w = $FFF0, l = $FFFFFFF0, part = $FFF8

;; case complement-too-large  rule: VALUE-FITS
word w
proc main()
    w = ~$0F | $12345678
end
;; error 3:14: Constant value 4294967288 (0xFFFFFFF8) does not fit in WORD (0-65535)

;; case wider-values-are-cut  rule: VALUE-CUT
word w = 1000
long l = $12345678
byte b1, b2, b3
word w1
func byte low_part()
    return w
end
proc main()
    b1 = w
    b2 = l
    b3 = low_part()
    w1 = l
end
;; expect b1 = $E8, b2 = $78, b3 = $E8, w1 = $5678

;; case numbers-made-of-addresses  rule: VALUE-ADDRESS
; The distance of two addresses is a number, and so are ~p and -p.
byte buf[10]
byte ^p = @buf[7]
byte distance, both, sum
proc first()
end
proc main()
    distance = p - @buf[0]
    both = low(@first) ^ low(@first)
    sum = ~p + low(p)
end
;; expect distance = 7, both = 0, sum = 255

;; case assign-constant-too-large  rule: VALUE-FITS
; A constant has to fit into the variable.
byte x
proc main()
    x = 300
end
;; error 4:9: Constant value 300 (0x12C) does not fit in BYTE (0-255)

;; case assign-constant-sum-too-large  rule: VALUE-FITS
; The result of constant arithmetic is exact: 300.
byte x
proc main()
    x = 200 + 100
end
;; error 4:13: Constant value 300 (0x12C) does not fit in BYTE (0-255)

;; case initializer-constant-sum  rule: VALUE-FITS
; 256 does not fit, it is not cut to 0.
byte e = 200 + 56
proc main()
end
;; error 2:14: Constant value 256 (0x100) does not fit in BYTE (0-255)

;; case list-value-too-large  rule: VALUE-FITS
; The second value of the list.
byte a[3] = {1, 300, 2}
proc main()
end
;; error 2:17: Constant value 300 (0x12C) does not fit in BYTE (0-255)

;; case struct-literal-value-too-large  rule: VALUE-FITS
; The values of a struct literal follow the types of the fields.
struct Item
    word price
    byte count
end
Item shelf
proc main()
    shelf = {1000, 256}
end
;; error 8:20: Constant value 256 (0x100) does not fit in BYTE (0-255)

;; case poke-constant-too-large  rule: VALUE-FITS
; poke() stores one byte.
proc main()
    poke($0600, 200 + 100)
end
;; error 3:21: POKE() value: constant value 300 (0x12C) does not fit in BYTE (0-255)

;; case for-start-too-large  rule: VALUE-FITS
; The start value is assigned to the variable.
byte i
proc main()
    for i = 300 to 310
    end
end
;; error 4:13: Constant value 300 (0x12C) does not fit in BYTE (0-255)

;; case argument-constant-sum  rule: VALUE-FITS
; Both numbers fit, their sum does not.
proc show(byte b)
    poke($0600, b)
end
proc main()
    show(200 + 100)
end
;; error 6:14: Argument 1 of 'SHOW': constant value 300 (0x12C) does not fit in BYTE (0-255)

;; case target-field-constant  rule: VALUE-FITS
; Also behind a pointer.
struct Item
    word price
end
Item shelf
Item ^p
proc main()
    p = @shelf
    p^.price = -32769
end
;; error 9:16: Constant value -32769 does not fit in WORD (-32768 to 65535)

;; case string-into-byte  rule: VALUE-ADDRESS
; One character is written 'A'.
byte b
proc main()
    b = "A"
end
;; error 4:9: A string is an address, it does not fit into a BYTE (one character is 'A')

;; case address-into-byte  rule: VALUE-ADDRESS
; LOW(@w) or HIGH(@w) is meant.
word w
byte b
proc main()
    b = @w
end
;; error 5:9: An address does not fit into a BYTE, use LOW() or HIGH()

;; case pointer-into-byte  rule: VALUE-ADDRESS
; The value of a pointer is an address.
byte buf[4]
byte ^p = @buf
proc main()
    buf[1] = p + 1
end
;; error 5:16: An address does not fit into a BYTE, use LOW() or HIGH()

;; case routine-address-into-byte  rule: VALUE-ADDRESS
; The address of a routine has no element type, but 16 bits.
byte b
proc main()
    b = @main + 1
end
;; error 4:15: An address does not fit into a BYTE, use LOW() or HIGH()

;; case string-argument-for-byte  rule: VALUE-ADDRESS
; The parameter is one character.
proc show(byte b)
    poke($0600, b)
end
proc main()
    show("ab")
end
;; error 6:10: Argument 1 of 'SHOW': a string is an address, it does not fit into a BYTE (one character is 'A')

;; case return-address-as-byte  rule: VALUE-ADDRESS
; The result of the function is one byte.
word w
func byte f()
    return @w
end
proc main()
    w = f()
end
;; error 4:12: An address does not fit into a BYTE, use LOW() or HIGH()

;; case default-value-address  rule: VALUE-ADDRESS
; A default value follows the rules of an argument.
word w
proc show(byte b = @w)
    poke($0600, b)
end
proc main()
    show()
end
;; error 3:20: Default value of parameter 'B': an address does not fit into a BYTE, use LOW() or HIGH()

;; case huge-shift-of-a-constant  rule: VALUE-FITS
; The result is exact, so it does not fit; a part of it does.
byte low_part = (1 << 70) & $FF
long l
proc main()
    l = 1 << 70
end
;; error 5:11: Constant value 18446744073709551616 (0x10000000000000000) does not fit in LONG (0-4294967295)

;; case whole-memory  rule: DECL-SIZE
; The largest array, and only at the address 0.
byte memory[65536] @$0000
byte at_600
proc main()
    word i = $0600
    memory[i] = 5
    at_600 = peek($0600)
end
;; expect at_600 = 5
;; writes $0600

;; case struct-into-byte  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    b = here
end
;; error 10:9: Type mismatch: expected BYTE, got struct 'POINT'

;; case struct-behind-pointer-into-byte  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    b = ph^
end
;; error 10:11: Type mismatch: expected BYTE, got struct 'POINT'

;; case struct-into-pointer  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    ph = here
end
;; error 10:10: Type mismatch: expected struct 'POINT'^, got struct 'POINT'

;; case number-into-struct  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    here = 5
end
;; error 10:12: Type mismatch: expected struct 'POINT', got BYTE

;; case pointer-into-struct  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    here = ph
end
;; error 10:12: Type mismatch: expected struct 'POINT', got struct 'POINT'^

;; case list-into-byte  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    b = {1, 2}
end
;; error 10:9: Type mismatch: expected BYTE, got a list { … }

;; case struct-with-operator  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    b = !here
end
;; error 10:9: Struct values cannot be used with an operator

;; case struct-as-poke-value  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    poke($0600, here)
end
;; error 10:17: POKE() value: expected BYTE, got struct 'POINT'

;; case struct-as-poke-address  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    poke(here, 1)
end
;; error 10:10: POKE() address must be a value, not a struct

;; case struct-as-peek-address  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    b = peek(here)
end
;; error 10:14: PEEK() address must be a value, not a struct

;; case struct-as-condition  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    if here
        b = 1
    end
end
;; error 10:8: Condition must be a value, not a struct

;; case struct-as-until-condition  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    repeat
        b = 1
    until here
end
;; error 12:11: Condition must be a value, not a struct

;; case struct-as-loop-start  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    for i = here to 5
    end
end
;; error 10:13: Type mismatch: expected BYTE, got struct 'POINT'

;; case struct-as-loop-bound  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    for i = 0 to here
    end
end
;; error 10:18: FOR bound must be a value, not a struct

;; case struct-as-loop-step  rule: VALUE-STRUCT
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point ^ph = @here
byte b
proc main()
    byte i
    for i = 0 to 5 step here
    end
end
;; error 10:25: FOR step must be a value, not a struct
