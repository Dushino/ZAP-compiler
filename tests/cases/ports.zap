; Ports, port structs and volatile data: rules PORT, PSTRUCT and VOL. A port is memory at its address here.

;; case port-at-its-address  rule: PORT-1, PORT-5
; Without #RD and #WR a port is read and written.
port byte P @ $0620
byte r
proc main()
    P = 5
    r = P
end
;; expect r = 5
;; writes $0620

;; case write-to-a-read-only-port  rule: PORT-5
port byte IN @ $0621 #RD
proc main()
    IN = 1
end
;; error 3:5: Write to read-only port

;; case read-of-a-write-only-port  rule: PORT-5
port byte OUT @ $0622 #WR
byte r
proc main()
    r = OUT
end
;; error 4:9: Read from write-only port

;; case directions-of-ports  rule: PORT-5
; #RD is read, #WR written.
port byte IN @ $0621 #RD
port byte OUT @ $0622 #WR
byte r
proc main()
    poke($0621, 4)
    OUT = 9
    r = IN
end
;; expect r = 4
;; writes $0621-$0622

;; case port-as-a-name  rule: PORT-7
byte port
proc main()
end
;; error 1:6: Expected identifier, got type modifier

;; case older-form-of-a-port  rule: PORT-8
byte X @ $D000 #PORT
proc main()
end
;; warning 1:16: #PORT is deprecated: write 'port' before the type (port byte NAME @address)
;; compile

;; case fields-of-a-port-struct  rule: PSTRUCT-1
; ORB has no modifier (read and write), ORA is read, CTRL written, STATUS both.
port struct VIA
    byte ORB
    byte ORA #RD
    byte CTRL #WR
    byte STATUS #RD #WR
end
VIA VIA1 @ $0630
byte r1, r2, r3
proc main()
    VIA1.ORB = 7
    VIA1.CTRL = 8
    VIA1.STATUS = 9
    poke($0631, 3)
    r1 = VIA1.ORB
    r2 = VIA1.STATUS
    r3 = VIA1.ORA
end
;; expect r1 = 7, r2 = 9, r3 = 3
;; writes $0630-$0633

;; case write-to-a-read-only-field  rule: PSTRUCT-1
port struct VIA
    byte ORA #RD
end
VIA VIA1 @ $0630
proc main()
    VIA1.ORA = 1
end
;; error 6:10: Write to read-only port

;; case default-direction-of-a-port-struct  rule: PSTRUCT-2
; #RD behind the name holds for STATUS; DATA has its own modifiers.
port struct ReadOnly #RD
    byte STATUS
    byte DATA #RD #WR
end
ReadOnly CHIP @ $0630
proc main()
    CHIP.STATUS = 1
end
;; error 8:10: Write to read-only port

;; case field-modifier-wins-over-the-default  rule: PSTRUCT-2
port struct ReadOnly #RD
    byte STATUS
    byte DATA #RD #WR
end
ReadOnly CHIP @ $0630
byte r
proc main()
    poke($0630, 1)
    CHIP.DATA = 4
    r = CHIP.DATA + CHIP.STATUS
end
;; expect r = 5
;; writes $0630-$0631

;; case direction-of-an-instance  rule: PSTRUCT-3
; #WR at the instance holds for A, which has no modifier; B keeps its #RD.
port struct Dev
    byte A
    byte B #RD
end
port Dev D2 @ $0640 #WR
byte r
proc main()
    poke($0641, 6)
    D2.A = 3
    r = D2.B
end
;; expect r = 6
;; writes $0640-$0641

;; case read-of-a-field-of-a-write-only-instance  rule: PSTRUCT-3
port struct Dev
    byte A
end
port Dev D2 @ $0640 #WR
byte r
proc main()
    r = D2.A
end
;; error 7:9: Read from write-only port

;; case direction-of-an-instance-without-port  rule: PSTRUCT-5
port struct Dev
    byte A
end
Dev D3 @ $0650 #RD
proc main()
end
;; error 4:5: #RD and #WR modifiers are only valid on PORT declarations

;; case port-field-of-an-ordinary-struct  rule: PSTRUCT-6
; Every access to HW is performed: the second read is not taken from the first.
struct Unit
    byte mode
    port byte HW
end
Unit u @ $0660
byte r
proc main()
    u.mode = 2
    u.HW = 6
    r = u.HW + u.HW + u.mode
end
;; expect r = 14
;; code main =2 \b(LDA|ADC) _U\+1$
;; writes $0660-$0661

;; case parts-of-a-volatile-word  rule: VOL-2
; high(v) and low(v) read only the byte they return.
volatile word v = $1234
byte h, l
proc main()
    h = high(v)
    l = low(v)
end
;; expect h = $12, l = $34
;; code main =1 \b_V\+1$
;; code main =1 \b_V$

;; case data-behind-a-volatile-pointer  rule: VOL-7
; p^ is read twice, also when the optimiser could keep the first value.
byte cell = 21
volatile byte ^p = @cell
byte r
proc main()
    r = p^ + p^
end
;; expect r = 42
;; code main =2 \bLDA \(

;; case write-to-a-read-only-port-field-of-a-struct  rule: PSTRUCT-6, PSTRUCT-1
; The modifier of a port field holds also in an ordinary struct.
struct Unit
    port byte HW #RD
end
Unit u @ $0660
proc main()
    u.HW = 1
end
;; error 7:7: Write to read-only port

;; case read-of-a-write-only-port-field-of-a-struct  rule: PSTRUCT-6, PSTRUCT-1
struct Unit
    port byte HW #WR
end
Unit u @ $0660
byte r
proc main()
    r = u.HW
end
;; error 7:11: Read from write-only port

;; case read-of-an-element-of-a-write-only-port-union  rule: PSTRUCT-1, UNION-2
; an element of an array field has the direction of the field
port union Reg #WR
    word w
    byte b[2]
end
Reg dev @ $9000
byte r
proc main()
    r = dev.b[1]
end
;; error 9:9: Read from write-only port

;; case direction-of-an-ordinary-union  rule: PORT-6
union Reg #WR
    word w
end
proc main()
end
;; error 1:7: #RD and #WR modifiers are only valid on PORT declarations

;; case direction-of-an-ordinary-struct  rule: PORT-6
struct S #RD
    byte a
end
proc main()
end
;; error 1:8: #RD and #WR modifiers are only valid on PORT declarations
