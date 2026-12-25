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
;; error 7:12: Read from write-only port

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

;; case variable-written-through-a-volatile-pointer  rule: VOL-7, PTR-2
; the write through vp changes cell: the optimiser forgets the value that it read from cell before, and the second
; r = cell is not the same store as the first one
byte cell = 1
volatile byte ^vp
byte r
proc main()
    vp = @cell
    r = cell
    vp^ = 7
    r = cell
end
;; expect cell = 7, r = 7

;; case write-only-port-field-of-elements-with-a-variable-index  rule: PSTRUCT-6, STRUCT-12
; in an element of a small struct array the write-only field is written like any other field: base,Y
struct Unit
    byte mode
    port byte HW #WR
end
Unit units[3]
byte i
proc main()
    for i = 0 to 3
        units[i].mode = i
        units[i].HW = i + 10
    end
end
;; expect units = {byte 0, 10, 1, 11, 2, 12}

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

;; case read-of-a-write-only-field-of-an-element  rule: PSTRUCT-6, PSTRUCT-1
; the modifier of a field holds for every access to it, the message is at the field
struct Unit
    byte mode
    port byte HW #WR
end
Unit units[3]
byte i = 1
byte r
proc main()
    r = units[i].HW
end
;; error 10:18: Read from write-only port

;; case read-of-a-write-only-field-of-a-nested-struct  rule: PSTRUCT-6, PSTRUCT-1
; the field of the inner struct decides
struct Unit
    port byte HW #WR
end
struct Wrap
    byte k
    Unit u
end
Wrap w
byte r
proc main()
    r = w.u.HW
end
;; error 12:13: Read from write-only port

;; case read-of-a-write-only-field-behind-a-pointer  rule: PSTRUCT-6, PSTRUCT-1
; also behind a pointer, where no instance is named
struct Unit
    port byte HW #WR
end
Unit one
Unit ^p = @one
byte r
proc main()
    r = p^.HW
end
;; error 9:12: Read from write-only port

;; case read-of-a-write-only-field-of-a-function-result  rule: PSTRUCT-6, PSTRUCT-1, STRUCT-16
; the copy of the whole struct is no access to the field, the field of the result is
struct Unit
    port byte HW #WR
end
Unit one
byte r
func Unit get()
    return one
end
proc main()
    r = get().HW
end
;; error 11:15: Read from write-only port

;; case write-to-a-read-only-field-of-a-nested-struct  rule: PSTRUCT-6, PSTRUCT-1
; the field of the inner struct decides
struct Unit
    port byte HW #RD
end
struct Wrap
    Unit u
end
Wrap w
proc main()
    w.u.HW = 1
end
;; error 10:9: Write to read-only port

;; case write-to-a-read-only-field-behind-a-pointer  rule: PSTRUCT-6, PSTRUCT-1
struct Unit
    port byte HW #RD
end
Unit one
Unit ^p = @one
proc main()
    p^.HW = 1
end
;; error 7:8: Write to read-only port

;; case write-to-a-read-only-field-behind-a-pointer-in-parentheses  rule: PSTRUCT-6, PSTRUCT-1
; the same with (p)^
struct Unit
    port byte HW #RD
end
Unit one
Unit ^p = @one
proc main()
    (p)^.HW = 1
end
;; error 8:10: Write to read-only port

;; case ordinary-field-of-a-nested-struct-named-like-a-read-only-field  rule: PSTRUCT-6, STRUCT-8
; w.u.mode is the field of Unit: the read-only field mode of Wrap has nothing to do with it
struct Unit
    byte mode
end
struct Wrap
    Unit u
    port byte mode #RD
end
Wrap w
byte r
proc main()
    w.u.mode = 7
    r = w.u.mode
end
;; expect r = 7

;; case read-of-a-write-only-port-in-the-index-of-a-target  rule: PORT-5
; an index is read, also in the target of an assignment
port byte WP @ $0640 #WR
byte a[4]
proc main()
    a[WP] = 1
end
;; error 5:7: Read from write-only port

;; case read-of-a-write-only-port-in-the-index-of-a-target-field  rule: PORT-5, STRUCT-12
; the same in front of a field
struct Unit
    byte mode
end
port byte WP @ $0640 #WR
Unit units[4]
proc main()
    units[WP].mode = 1
end
;; error 8:11: Read from write-only port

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

;; case every-volatile-access-stays  rule: VOL-1, VOL-7, FN-9
; from the older test 382: the generated code is counted in every variant (the program reads a device that nobody writes)
; Volatile: every access stays in the code, in all variants (the .expect file counts them).
; Variables: flag, fixed (address) and vi are read and written as often as written in the source; g may be
; optimised.  Pointers: every access through a volatile pointer, PEEK and POKE stays.
volatile byte flag
byte g
volatile byte vi
byte arr[8]
byte fixed @40100
byte r[4] @40000
struct DEV_T
    byte status
    byte data
end
volatile byte ^vp
volatile word ^wp
volatile long ^lp
volatile DEV_T ^vd
volatile byte ^va[2]
byte ^pp
word addr = $9000
byte pr @40010
byte dev[16] @ $9000
proc p_rd(byte i)
    if vp^ == 1 || vp^ == 2
        pr += 1
    end
end
proc p_sum(byte i)
    pr = vp^ + vp^
end
proc p_off(byte i)
    if (vp + 1)^ == 1 || (vp + 1)^ == 2
        pr += 1
    end
end
proc p_sub(byte i)
    if vp[i] == 1 || vp[i] == 2
        pr += 1
    end
end
proc p_fld(byte i)
    if vd^.status == 1 || vd^.status == 2
        pr += 1
    end
end
proc p_arr(byte i)
    if va[i]^ == 1 || va[i]^ == 2
        pr += 1
    end
end
proc p_wrd(byte i)
    pr = LOW(wp^ + wp^)
end
proc p_st(byte i)
    vp^ = 1
    vp^ = 1
    vp^ = 2
end
proc p_stf(byte i)
    vd^.data = 5
    vd^.data = 5
end
proc p_sts(byte i)
    vp[i] = 1
    vp[i] = 1
end
proc p_dead(byte i)
    i = vp^
end
proc p_rmw(byte i)
    vp^ += 1
end
proc p_pk(byte i)
    if PEEK(addr) == 1 || PEEK(addr) == 2
        pr += 1
    end
end
proc p_pko(byte i)
    POKE(addr, 1)
    POKE(addr, 1)
end
proc p_pkx(byte i)
    pr = PEEK(addr + i) + PEEK(addr + i)
end
proc p_hi(byte i)
    if HIGH(wp^) == 1 || HIGH(wp^) == 2
        pr += 1
    end
end
proc p_lo(byte i)
    if LOW(wp^) == 1 || LOW(lp^) == 2
        pr += 1
    end
end
proc p_hw(byte i)
    if HIGHW(lp^) == 1 || HIGHW(lp^) == 2
        pr += 1
    end
end
proc p_nar(byte i)
    pr = wp^
    pr = lp^
end
proc main()
    byte a, b
    flag = 1
    flag = 2
    g = 1
    g = 2
    fixed = 1
    fixed = 2
    a = flag
    b = flag
    r[0] = a + b
    a = g
    b = g
    r[1] = a + b
    vi = 3
    arr[vi] = 1
    arr[vi] = 2
    r[2] = arr[3]
    vp = @dev
    wp = @dev
    lp = @dev
    vd = @dev
    va[0] = @dev
    va[1] = @dev
    dev[1] = 2
    p_rd(1)
    p_sum(1)
    p_off(1)
    p_sub(1)
    p_fld(1)
    p_arr(1)
    p_wrd(1)
    p_st(1)
    p_stf(1)
    p_sts(1)
    p_dead(1)
    p_rmw(1)
    p_pk(1)
    p_pko(1)
    p_pkx(1)
    p_hi(1)
    p_lo(1)
    p_hw(1)
    p_nar(1)
end
;; compile
;; code MAIN =2 ^\s*(STA|STZ|STX|STY)\s+_FLAG(,[XY])?$
;; code MAIN =2 ^\s*(LDA|LDX|LDY)\s+_FLAG(,[XY])?$
;; code MAIN =2 ^\s*(STA|STZ|STX|STY)\s+_FIXED(,[XY])?$
;; code MAIN =2 ^\s*(LDA|LDX|LDY)\s+_VI(,[XY])?$
;; code P_RD =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_RD =0 ^\s*STA\s+\(
;; code P_SUM =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_SUM =0 ^\s*STA\s+\(
;; code P_OFF =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_OFF =0 ^\s*STA\s+\(
;; code P_SUB =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_SUB =0 ^\s*STA\s+\(
;; code P_FLD =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_FLD =0 ^\s*STA\s+\(
;; code P_ARR =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_ARR =0 ^\s*STA\s+\(
;; code P_WRD >=2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_WRD =0 ^\s*STA\s+\(
;; code P_ST =0 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_ST =3 ^\s*STA\s+\(
;; code P_STF =0 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_STF =2 ^\s*STA\s+\(
;; code P_STS =0 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_STS =2 ^\s*STA\s+\(
;; code P_DEAD =1 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_DEAD =0 ^\s*STA\s+\(
;; code P_RMW =1 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_RMW =1 ^\s*STA\s+\(
;; code P_PK =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_PK =0 ^\s*STA\s+\(
;; code P_PKO =0 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_PKO =2 ^\s*STA\s+\(
;; code P_PKX =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_PKX =0 ^\s*STA\s+\(
;; code P_HI =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_HI =0 ^\s*STA\s+\(
;; code P_LO =2 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_LO =0 ^\s*STA\s+\(
;; code P_HW =4 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_HW =0 ^\s*STA\s+\(
;; code P_NAR =6 ^\s*(?!STA)[A-Z]{3}\s+\(
;; code P_NAR =0 ^\s*STA\s+\(

;; case forms-of-port-structs  rule: PSTRUCT-2, PORT-8
; a port struct with a direction for its fields, a port union, the older form #PORT (from the older test 281)
port struct CHIP #RD
    byte ID
end
port union PAIR
    byte LO
end
struct OLDS #PORT
    byte F
end
proc main()
end
;; compile
;; warning 8:13: #PORT is deprecated: write 'port struct OLDS'

;; case reads-of-a-port-struct-stay  rule: PORT-5, VOL-6
; the first read is no dead store (from the older test 211)
port struct CHIP_T
    byte R1
    byte R2
end
CHIP_T chip @$4211
proc main()
    byte tmp
    tmp = chip.R1
    tmp = chip.R2
end
;; compile
;; code main =1 ^\s*LDA\s+_CHIP$
;; code main =1 ^\s*LDA\s+_CHIP\+1$

;; case assignment-to-itself-is-performed  rule: VOL-1, VOL-6
; P = P reads and writes the port, v = v the volatile variable, w = w the variable at a fixed address
port byte P @ $0600
volatile byte v = 3
word w @ $0610
proc main()
    P = P
    v = v
    w = w
end
;; expect v = 3
;; code main =1 ^\s*LDA _P$
;; code main =1 ^\s*STA _P$
;; code main =1 ^\s*LDA _V$
;; code main =1 ^\s*STA _V$
;; code main =1 ^\s*STA _W\+1$
