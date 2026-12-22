; Enums: base types, values, members of other enums, where members can stand.

;; case storage-modifier-at-an-enum  rule: MODIF-7
enum Color #zp
    Red
end
proc main()
end
;; error 1:12: Unsupported enum modifier 'ZP'

;; case base-types  rule: ENUM-1, ENUM-3, ENUM-10
; Without a base type byte; members count on from the one above, the first is 0. Enums need no memory.
;; code * =0 ^_SMALL\b
;; code * =0 ^_BIG\b
enum Small
    A
    B
    C = 250
    D
end
enum word Big
    X = 300
    Y
end
byte a, b, d
word y
proc main()
    a = Small.A b = Small.B d = Small.D
    y = Big.Y
end
;; expect a = 0, b = 1, d = 251, y = 301

;; case long-as-a-base-type  rule: ENUM-2
enum long Huge
    A
end
proc main()
end
;; error 1:1: Enum base type 'LONG' is not supported

;; case members-in-the-line-of-the-name  rule: ENUM-1, LEX-13
; the base type is byte or word in front of the name: a second name is the first member
enum Light Light GREEN = 7 RED
end
byte a, b, c
proc main()
    a = Light.LIGHT
    b = Light.GREEN
    c = Light.RED
end
;; expect a = 0, b = 7, c = 8

;; case values-from-constants-declared-later  rule: ENUM-4
enum Sizes
    POINT = sizeof(Point)
    LIMIT = MAX - 1
    OTHER = Later.TWO * 10
end
const byte MAX = 9
struct Point
    byte x
    word y
end
enum Later
    ONE = 1
    TWO
end
byte p, l, o
proc main()
    p = Sizes.POINT l = Sizes.LIMIT o = Sizes.OTHER
end
;; expect p = 3, l = 8, o = 20

;; case members-above  rule: ENUM-5
enum Flags
    READ = 1
    WRITE = Flags.READ << 1
    BOTH = Flags.READ | Flags.WRITE
end
byte r
proc main()
    r = Flags.BOTH
end
;; expect r = 3

;; case member-below  rule: ENUM-5
enum Flags
    READ = Flags.WRITE
    WRITE = 2
end
proc main()
end
;; error 2:5: Enum member 'FLAGS.WRITE' is used before it has a value

;; case member-of-itself  rule: ENUM-5
enum Flags
    READ = Flags.READ + 1
end
proc main()
end
;; error 2:5: Enum member 'FLAGS.READ' is used before it has a value

;; case value-too-large  rule: ENUM-6
enum Small
    A = 256
end
proc main()
end
;; error 2:5: Enum value 256 out of range for byte

;; case value-too-large-by-counting  rule: ENUM-6
enum Small
    A = 255
    B
end
proc main()
end
;; error 3:5: Enum value 256 out of range for byte

;; case negative-value  rule: ENUM-6, TYPE-4
enum word Signed
    MINUS = -2
end
enum Bytes
    LOW = -128
end
word w
byte b
proc main()
    w = Signed.MINUS b = Bytes.LOW
end
;; expect w = $FFFE, b = $80

;; case member-twice  rule: ENUM-7
enum Twice
    A
    A
end
proc main()
end
;; error 3:5: Enum member 'A' duplicated in enum 'TWICE'

;; case one-member-name-in-two-enums  rule: ENUM-8
enum Colors
    RED
    GREEN
end
enum Light
    GREEN = 7
end
byte c, l
proc main()
    c = Colors.GREEN l = Light.GREEN
end
;; expect c = 1, l = 7

;; case member-without-its-enum  rule: ENUM-8
enum Colors
    RED
    GREEN
end
byte c
proc main()
    c = GREEN
end
;; error 7:9: Undefined variable 'GREEN'

;; case members-as-constants  rule: ENUM-9
enum word Size
    THREE = 3
    BIG = 300
end
byte arr[Size.THREE] = {1, 2, Size.THREE}
const word TOTAL = Size.BIG + Size.THREE
byte r1, r2, r3
word w
proc main()
    switch arr[2]
        case Size.THREE
            r1 = 1
    end
    r2 = Size.THREE * 2 + (Size.BIG > 255)
    w = TOTAL
    r3 = (arr[Size.THREE - 1] == Size.THREE)
end
;; expect arr = {1, 2, 3}, r1 = 1, r2 = 7, r3 = 1, w = 303

;; case missing-member-in-a-constant  rule: ENUM-8
enum Mode
    A
end
const byte K = Mode.NOPE
proc main()
end
;; error 4:12: Enum 'MODE' has no member 'NOPE'

;; case complement-in-the-width-of-the-base-type  rule: ENUM-4, CONST-12
; ~1 is 254 in a byte enum and 65534 in a word enum.
enum Small
    A = ~1
end
enum word Big
    A = ~1
end
byte of_small
word of_big
proc main()
    of_small = Small.A
    of_big = Big.A
end
;; expect of_small = 254, of_big = 65534

;; case local-pointer-named-like-an-enum  rule: LEX-4, ENUM-8
; Only a local struct has fields: a pointer with the name of an enum leaves E.MEMBER to the enum.
enum E
    A
    B
end
struct P
    byte x
end
byte n
proc main()
    P ^E
    n = E.B
end
;; expect n = 1

;; case circle-through-a-member-above-the-error  rule: CONST-10, ENUM-5
; SPEED needs Mode.SLOW, Mode.FAST needs LAST and LAST needs SPEED: the declarations depend on each other, also
; when the member that SPEED uses comes before the one that needs LAST.
const byte SPEED = Mode.SLOW * 2
const byte LAST = SPEED
enum Mode
    SLOW = 1
    FAST = LAST + 1
end
proc main()
end
;; error 5:1: 'MODE' depends on itself: MODE -> LAST -> SPEED -> MODE

;; case static-loop-variable-and-enum-values  rule: ENUM-4, STATIC-1, FOR-8
; members that use members of their enum, a constant from an enum declared later; a static local as the variable of a loop and
; as the selector of an empty switch (from the older test 389)
enum Flags
    READ = 1
    WRITE = Flags.READ << 1
    BOTH = Flags.READ | Flags.WRITE
end
const byte ONE = Address.TOP - $07BF
enum word Address
    PAGE = $0400
    TOP = Address.PAGE + 40 * 24
end
byte res[12] @ $0600
byte total, one_copy
proc main()
    static byte s = Flags.WRITE
    switch s
    end
    res[11] = 0
    for s = 0 to Flags.BOTH
        res[11] += s + 1
    end
    total = res[11]
    one_copy = ONE
end
;; expect total = 6, one_copy = 1
;; writes $0600-$060B

;; case enum-with-braces  rule: ENUM-1
; from the older test enum-brace-style
; Brace-style enums are no longer supported

enum MyBitmap {
    BMP1 = 1,
    BMP2 = 2
}

proc main()
    ; use to avoid empty-file errors
    return
end
;; error 4:15: Expected enum member name or END

;; case store-of-a-call-overwritten-by-an-enum-member  rule: ENUM-3, EXPR-24
; the first store is dead, but its call is made (from the older test 386)
enum Cmd
    Open = 3
    Close = 12
end
byte calls, last_cmd, res
func byte io(byte command)
    calls += 1
    last_cmd = command
    return 99
end
func byte finish()
    byte rv
    rv = io(Cmd.Close)
    rv = Cmd.Open
    return rv
end
proc main()
    calls = 0
    res = finish()
end
;; expect res = 3, calls = 1, last_cmd = 12
