; Declarations: modifiers and the places where they are possible.

;; case local-port  rule: PORT-3
proc main()
    port byte colour @$D012
    colour = 1
end
;; error 2:15: PORT modifier can only be used on global variables

;; case port-struct-without-address  rule: PSTRUCT-4
port struct Chip
    byte data
end
Chip sound
proc main()
end
;; error 4:6: 'SOUND' is a port struct and requires address specification with @

;; case port-struct-with-value  rule: PSTRUCT-4
port struct Chip
    byte data
end
Chip sound @$D400 = {1}
proc main()
end
;; error 4:6: PORT variable cannot have initializer

;; case two-devices  rule: PSTRUCT-4
; An array without the prefix: several devices one behind the other.
port struct Chip
    byte data
    byte control
end
Chip sound[2] @$0600
byte i = 1
proc main()
    sound[0].data = 5
    sound[i].control = 6
end
;; writes $0600-$0603
;; expect sound = {byte 5, ...}

;; case local-modifier  rule: MODIF-7
func byte f()
    byte x #NOEXPORT
    x = 1
    return x
end
proc main()
end
;; error 2:12: #NOEXPORT is only for global declarations

;; case kept-local-variable  rule: MODIF-2
; A local variable that nothing in the program names has its place in memory and its label.
proc main()
    byte spare #KEEP
    byte unused
end
;; code * =1 _MAIN\$SPARE
;; code * =0 _MAIN\$UNUSED

;; case local-storage-modifier  rule: MODIF-7, DECL-18
byte result
proc main()
    byte x #BSS
    byte y #ZP
    x = 4
    y = x + 1
    result = y
end
;; expect result = 5

;; case field-with-address  rule: STRUCT-4
struct Chip
    byte data @$D400
end
proc main()
end
;; error 2:15: A field has no address of its own, its place is inside of the struct

;; case address-behind-the-initializer  rule: DECL-4
;; writes $0600-$0603
byte x = 5 @$0600
word w @$0602 = 1000
byte r
proc main()
    r = peek($0600) + peek($0602)
end
;; expect x = {byte 5}, w = {word 1000}, r = 237

;; case name-of-an-enum-as-a-type  rule: ENUM-11
; As in C: variables, arrays, pointers, fields, parameters and results with the base type of the enum.
enum Mode
    OFF
    SLOW
    FAST = 200
end
enum word Place
    NEAR = 300
    FAR = 1000
end
struct Car
    Mode mode
    Place at
end
Mode m = Mode.SLOW
Place where = Place.FAR
Mode list[3] = {Mode.OFF, Mode.FAST, Mode.SLOW}
Mode ^pm = @list[1]
Car auto = {Mode.FAST, Place.NEAR}
func Mode faster(Mode x, Place p = Place.NEAR)
    Mode y = x + 1
    return y + p / 100
end
proc main()
    m = faster(m)
    where += sizeof(Car)
    pm^ += 1
end
;; expect m = 5, where = 1003, list = {0, 201, 1}, auto = {byte 200, word 300}
