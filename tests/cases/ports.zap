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

;; case writes-of-an-older-port-stay  rule: PORT-8, VOL-1
byte x @ $0610 #PORT
proc main()
    x = 1
    x = 2
end
;; warning 1:16: #PORT is deprecated: write 'port' before the type (port byte NAME @address)
;; code main =2 ^\s*STA\s
;; writes $0610

;; case older-form-of-a-port-struct-needs-an-address  rule: PORT-8, PSTRUCT-4
struct Olds #PORT
    byte f
end
Olds x
proc main()
end
;; warning 1:13: #PORT is deprecated: write 'port struct OLDS'
;; error 4:6: 'X' is a port struct and requires address specification with @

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

;; case port-of-an-ordinary-struct  rule: PORT-3, PORT-9
; Every field is a register: every access is performed, and none twice
struct Dev
    byte A
    word B
end
port Dev D2 @ $0640
byte r
proc main()
    D2.A = 3
    D2.A = 3
    r = D2.A
    r = D2.A
    D2.A += 1
    D2.B = $1234
    r += low(D2.B)
end
;; expect r = $37
;; writes $0640-$0642
;; code main =3 STA _D2(?!\+)
;; code main =3 LDA _D2(?!\+)

;; case direction-of-a-port-of-an-ordinary-struct  rule: PORT-3, PORT-5
struct Dev
    byte A
    byte B
end
port Dev D2 @ $0640 #WR
byte r
proc main()
    D2.A = 1
    r = D2.B
end
;; error 9:12: Read from write-only port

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

;; case high-byte-of-a-volatile-byte  rule: VOL-2, FN-2
; It is 0, and the byte is read nevertheless: it can be the register of a chip.
volatile byte v = 200
volatile byte va[3] = {1, 2, 3}
byte b = 7, r1, r2, r3 = 5
byte i = 1
long l
proc main()
    r1 = high(v)
    r2 = b < high(v)
    l = high(v) - b
    if high(v) == 0 r3 = 6 end
    r3 += high(va[i])
end
;; warning 8:10: HIGH() of a BYTE expression is always 0
;; warning 9:14: HIGH() of a BYTE expression is always 0
;; warning 10:9: HIGH() of a BYTE expression is always 0
;; warning 11:8: HIGH() of a BYTE expression is always 0
;; warning 12:11: HIGH() of a BYTE expression is always 0
;; expect r1 = 0, r2 = 0, l = $FFFFFFF9, r3 = 6
;; code main =4 \b_V$
;; code main =1 \b_VA,[XY]$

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
;; error 9:13: Read from write-only port

;; case read-of-an-element-of-a-write-only-field  rule: PSTRUCT-1
port struct Chip
    byte STATUS
    byte DATA[4] #WR
end
Chip chip1 @ $0630
byte r
proc main()
    chip1.DATA[1] = 3
    r = chip1.DATA[r]
end
;; error 9:15: Read from write-only port

;; case write-to-an-element-of-a-read-only-field  rule: PSTRUCT-1
port struct Chip
    byte STATUS
    byte DATA[4] #RD
end
Chip chip1 @ $0630
proc main()
    chip1.DATA[1] = 3
end
;; error 7:11: Write to read-only port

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

;; case every-byte-of-a-volatile-value-is-read  rule: VOL-1, VOL-2
; Also when only its low bytes are wanted: a read of a register can have an effect.  LOW() and LOWW() read a part.
volatile word vw
volatile long vl
volatile word va[4]
volatile long ^vp = @vl
byte b[9]
byte c = 3
byte i = 2
word w[4]
proc byte_sum()
    b[0] = c + vw
end
proc byte_product()
    b[1] = c * vw
end
proc byte_shift()
    b[2] = vw << 1
end
proc byte_negation()
    b[3] = -vw
end
proc byte_element()
    b[4] = c - va[i]
end
proc byte_copy()
    b[5] = vw
end
func byte result()
    return vw
end
proc word_sum()
    w[0] = w[0] + vl
end
proc word_copy()
    w[1] = vl
end
proc word_behind_a_pointer()
    w[2] = c | vp^
end
proc comparisons()
    if vw == 5 || c > vw || vw < 256 || vw >= $1300
        b[0] = 0
    end
end
proc comparison_with_long()
    if vl == 5
        b[0] = 0
    end
end
proc parts()
    b[7] = low(vw)
    b[8] = c + low(vw)
    w[3] = loww(vl)
end
proc main()
    vw = $1207
    vl = $56781234
    va[2] = $3401
    w[0] = 1
    byte_sum()
    byte_product()
    byte_shift()
    byte_negation()
    byte_element()
    byte_copy()
    b[6] = result()
    word_sum()
    word_copy()
    word_behind_a_pointer()
    comparisons()
    comparison_with_long()
    parts()
end
;; expect b = {10, 21, 14, 249, 2, 7, 7, 7, 10}, w = {$1235, $1234, $1237, $1234}
;; code byte_sum =2 \b[A-Z]{3} _VW(\+1)?$
;; code byte_product =2 \b[A-Z]{3} _VW(\+1)?$
;; code byte_shift =2 \b[A-Z]{3} _VW(\+1)?$
;; code byte_negation =2 \b[A-Z]{3} _VW(\+1)?$
;; code byte_element =2 \b[A-Z]{3} \(?_VA(\+1)?\)?,[XY]$
;; code byte_copy =2 \b[A-Z]{3} _VW(\+1)?$
;; code result =2 \bLD[AXY] _VW(\+1)?$
;; code word_sum =4 \b[A-Z]{3} _VL(\+[123])?$
;; code word_copy =4 \b[A-Z]{3} _VL(\+[123])?$
;; code word_behind_a_pointer =4 \bLDA \(_VP\)
;; code comparisons =8 \b[A-Z]{3} _VW(\+1)?$
;; code comparison_with_long =4 \b[A-Z]{3} _VL(\+[123])?$
;; code parts =4 \b[A-Z]{3} _V[WL](\+[123])?$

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

;; case address-of-a-write-only-port  rule: PORT-5, ADDR-1
; As in C the address of something does not read it.
port struct Chip
    byte DATA
    byte CTRL #WR
end
port byte OUT @ $0622 #WR
Chip sound @ $0630
byte ^p
byte ^q
word w
proc main()
    p = @OUT
    q = @sound.CTRL
    w = @OUT + 1
    p^ = 3
    q^ = 4
end
;; expect p = $0622, q = $0631, w = $0623
;; writes $0622, $0631

;; case write-only-port-behind-the-address-operator  rule: PORT-5
; The index in the address is read.
port byte OUT @ $0622 #WR
byte a[4]
byte ^p
proc main()
    p = @a[OUT]
end
;; error 6:12: Read from write-only port

;; case read-only-port-as-the-variable-of-a-loop  rule: PORT-5, FOR-8
port byte IN @ $0621 #RD
byte n
proc main()
    for IN = 0 to 3
        n += 1
    end
end
;; error 4:9: Write to read-only port

;; case pointer-to-a-read-only-port-struct  rule: PSTRUCT-2
; The pointer itself is an ordinary variable.
port struct Pad #RD
    byte A
    byte B
end
Pad keys @ $0630
Pad ^p
byte x
proc main()
    poke($0631, 7)
    p = @keys
    x = p^.B
end
;; expect x = 7, p = $0630
;; writes $0631

;; case write-behind-a-pointer-to-a-read-only-port-struct  rule: PSTRUCT-2, PSTRUCT-1
port struct Pad #RD
    byte A
    byte B
end
Pad keys @ $0630
Pad ^p
proc main()
    p = @keys
    p^.B = 1
end
;; error 9:8: Write to read-only port

;; case default-of-a-nested-port-struct  rule: PSTRUCT-2
; The nearest name that says something counts: the default of Pad for B, the modifier of the field for C.
port struct Pad #RD
    byte B
    byte C #WR
end
port struct Board
    byte A
    Pad pads
end
Board one @ $0630
byte x
proc main()
    poke($0631, 7)
    one.A = 1
    one.pads.C = 2
    x = one.pads.B
end
;; expect x = 7
;; writes $0630-$0632

;; case write-to-a-field-of-a-nested-read-only-port-struct  rule: PSTRUCT-2, PSTRUCT-1
port struct Pad #RD
    byte B
end
port struct Board
    byte A
    Pad pads
end
Board one @ $0630
proc main()
    one.pads.B = 1
end
;; error 10:14: Write to read-only port

;; case data-behind-a-read-only-pointer-field  rule: PSTRUCT-1, PORT-5
; Only the pointer is a port that cannot be written.
port struct Dma
    byte ^SOURCE #RD
end
Dma dma1 @ $0630
byte buffer[2]
proc main()
    poke($0630, low(@buffer))
    poke($0631, high(@buffer))
    dma1.SOURCE[1] = 5
    dma1.SOURCE^ = 4
end
;; expect buffer = {4, 5}
;; writes $0630-$0631

;; case local-instance-of-a-port-struct  rule: PSTRUCT-4
port struct Pad
    byte A
end
byte x
proc main()
    Pad keys @ $0630
    x = keys.A
end
;; error 6:9: 'KEYS' is a port struct and can only be a global variable

;; case name-of-an-array-in-a-port-is-its-address  rule: PORT-5, PSTRUCT-1, PSTRUCT-3, ARR-16
; an array field or a row of it as a value is an address: nothing is read from the ports that can only be written
port struct Sound
    byte volume
    byte data[4] #WR
end
struct Card
    byte id
    port byte rows[2][3] #WR
end
Sound S1 @$9000
port Sound S2 @$9010 #WR
Card CD @$9020
word a
word b
word c
word d
byte i = 1
proc main()
    byte ^p = S1.data
    a = p
    p = S2.data + i
    b = p
    p = CD.rows[1]
    c = p
    p = CD.rows[i] + 2
    d = p
    S2.data[i] = 5
    S2.volume = 6
    CD.rows[i][2] = 7
end
;; expect a = $9001, b = $9012, c = $9024, d = $9026
;; writes $9010, $9012, $9026

;; case port-is-written-once  rule: PORT-9, VOL-1
; neither INC nor ASL for a port or its fields and elements, also without the prefix (PSTRUCT); for another variable they are shorter
port struct Chip
    byte control
    word count
    byte r[4]
end
port byte B @$D200
port word W @$D202
Chip C @$D300
byte i = 2, b2
word w2
proc main()
    B = $41
    B += 1
    B <<= 1
    W = $40FF
    W += 1
    W <<= 1
    C.count = $01FF
    C.count += 1
    C.count >>= 1
    C.r[i] = 7
    C.r[i] <<= 1
    C.r[3] = $80
    C.r[3] >>= 3
    b2 = B
    w2 = W + C.count + C.r[2] + C.r[3]
end
;; expect b2 = $84, w2 = $831E
;; writes $D200, $D202-$D203, $D300-$D306
;; code main =0 \b(INC|DEC|ASL|LSR|ROL|ROR) _[BWC]\b

;; case elements-of-a-port-in-a-loop  rule: PSTRUCT-1, VOL-1
; with the index in a register, as for every other array: no pointer
port struct Chip
    byte control
    byte r[4]
end
port Chip C @$D300
byte i
proc main()
    for i = 0 to 4
        C.r[i] = i + 1
        C.r[i] += i
    end
    C.control = C.r[1] + C.r[3]
    i = C.control
end
;; expect i = 10
;; writes $D300-$D304
;; code main =0 \(__TMP0

;; case port-in-front-of-an-enum  rule: PORT-1
port enum E
    A
end
proc main()
end
;; error 1:6: Expected type of a variable, got keyword 'ENUM'

;; case ports-behind-pointers-and-in-structs  rule: PSTRUCT-7, VOL-1
; every access is performed as it is written, also with -O1 and without `volatile` at the pointer
port struct Via
    byte orb
    byte status #RD
end
struct Board
    byte first
    port byte ctrl
    Via via
end
Via chip @ $D000
Via ^v
Board box
Board ^b
byte n, r1, r2
word address = $D000
proc behind_a_pointer()
    v^.orb = 1
    v^.orb = 2
    r1 = v^.status
    r2 = v^.status
end
proc field_of_a_variable()
    box.ctrl = 1
    box.ctrl = 2
    r1 = box.ctrl
    r2 = box.ctrl
end
proc fields_behind_a_pointer()
    b^.ctrl = 1
    b^.ctrl = 2
    b^.via.orb = 3
    b^.via.orb = 4
    r1 = b^.ctrl
    r2 = b^.ctrl
end
proc main()
    v = address
    b = @box
    behind_a_pointer()
    field_of_a_variable()
    fields_behind_a_pointer()
    n = box.ctrl
end
;; expect n = 2
;; code BEHIND_A_POINTER =2 ^\s*STA\s+\(_V\)
;; code BEHIND_A_POINTER =2 ^\s*LDA\s+\(_V\)
;; code FIELD_OF_A_VARIABLE =2 ^\s*ST[AXYZ]\s+_BOX\+1
;; code FIELD_OF_A_VARIABLE =2 ^\s*LD[AXY]\s+_BOX\+1
;; code FIELDS_BEHIND_A_POINTER =4 ^\s*STA\s+\(_B\)
;; code FIELDS_BEHIND_A_POINTER =2 ^\s*LDA\s+\(_B\)
;; writes $D000

;; case port-behind-a-pointer-read-although-its-value-is-overwritten  rule: PSTRUCT-7, VOL-1
; x = 1 / x = 2 is one store, but the read of a port stays, also of the other fields of a struct with a port, and of a field that HIGH() makes 0
port struct Via
    byte orb
    byte status #RD
end
struct Board
    byte first
    port byte ctrl
end
Via chip @ $D000
Via ^v = @chip
Board box
Board ^b = @box
byte r1, r2, r3, r4
proc main()
    box = {9, 7}
    r1 = v^.status
    r1 = 1
    r2 = b^.ctrl
    r2 = 2
    r3 = b^.first
    r3 = 3
    r4 = high(b^.ctrl)
end
;; warning 23:10: HIGH() of a BYTE expression is always 0
;; expect r1 = 1, r2 = 2, r3 = 3, r4 = 0
;; code main =4 LDA \(_[VB]\)

;; case field-of-a-struct-with-the-older-form-of-a-port  rule: PORT-8, VOL-1
struct Dev
    byte data
    byte ctrl #PORT
end
Dev ^d
Dev x
byte r
proc main()
    d = @x
    d^.ctrl = 1
    d^.ctrl = 2
    r = x.ctrl
end
;; expect r = 2
;; code main =2 ^\s*STA\s+\(_D\)
;; warning 3:15: #PORT is deprecated: write 'port' before the field type

;; case shifts-of-volatile-variables  rule: VOL-1, EXPR-17
; Every byte is read once and written once: only a shift by one bit can be done in the variable itself (ASL / ROL)
volatile long v = $01020304
volatile word w = $1234
volatile long u = $01020304
long k
long m
proc whole_byte()
    v <<= 8
end
proc two_bits()
    v <<= 2
end
proc one_bit()
    v <<= 1
end
proc word_down()
    w = w >> 3
end
proc everything()
    u <<= 32
end
proc copy_of_the_high_bytes()
    k = v >> 8
end
proc copy_of_a_shift()
    m = v << 1
end
proc main()
    whole_byte()                ; $02030400
    two_bits()                  ; $080C1000
    one_bit()                   ; $10182000
    word_down()
    everything()
    copy_of_the_high_bytes()
    copy_of_a_shift()
end
;; expect v = $10182000, w = $0246, u = 0, k = $00101820, m = $20304000
;; code whole_byte =4 \bLD[AXY] _V(\+[123])?$
;; code whole_byte =4 \bST[AXYZ] _V(\+[123])?$
;; code two_bits =4 \bLD[AXY] _V(\+[123])?$
;; code two_bits =4 \bST[AXYZ] _V(\+[123])?$
;; code two_bits =8 \b[A-Z]{3} _V(\+[123])?$
;; code one_bit =4 \b(ASL|ROL) _V(\+[123])?$
;; code one_bit =4 \b[A-Z]{3} _V(\+[123])?$
;; code word_down =2 \bLD[AXY] _W(\+1)?$
;; code word_down =4 \b[A-Z]{3} _W(\+1)?$
;; code everything =4 \bLD[AXY] _U(\+[123])?$
;; code everything =4 \bST[AXYZ] _U(\+[123])?$
;; code copy_of_the_high_bytes =4 \b[A-Z]{3} _V(\+[123])?$
;; code copy_of_a_shift =4 \b[A-Z]{3} _V(\+[123])?$

;; case volatile-structs-are-copied-from-the-first-byte-on  rule: VOL-4
; hardware can depend on it; ordinary structs are copied in the shorter way, which counts down
struct Regs
    byte a[10]
end
volatile Regs v
Regs s = {{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}}
Regs t
Regs u
Regs x
volatile Regs ^p = @x
byte r[8]
proc into_a_variable()
    v = s
end
proc from_a_variable()
    t = v
end
proc through_a_pointer()
    p^ = s
end
proc from_a_pointer()
    u = p^
end
proc ordinary()
    s = u
end
proc main()
    into_a_variable()
    from_a_variable()
    through_a_pointer()
    from_a_pointer()
    ordinary()
    r[0] = v.a[0]
    r[1] = v.a[9]
    r[2] = t.a[0]
    r[3] = t.a[9]
    r[4] = x.a[0]
    r[5] = x.a[9]
    r[6] = u.a[0]
    r[7] = u.a[9]
end
;; expect r = {1, 10, 1, 10, 1, 10, 1, 10}
;; code into_a_variable =1 \bIN[XY]$
;; code into_a_variable =0 \bDE[XY]$
;; code from_a_variable =1 \bIN[XY]$
;; code from_a_variable =0 \bDE[XY]$
;; code through_a_pointer =1 \bIN[XY]$
;; code through_a_pointer =0 \bDE[XY]$
;; code from_a_pointer =1 \bIN[XY]$
;; code from_a_pointer =0 \bDE[XY]$
;; code ordinary =1 \bDE[XY]$

;; case initial-values-of-volatile-variables-from-the-first-byte-on  rule: VOL-4, ARR-5
; the same holds for the values that a variable at a fixed address gets at the start of the program
struct Regs
    byte a[10]
end
Regs v @ $0630 = {{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}}
volatile byte text[8] = "volatil"
byte r1, r2, r3
proc main()
    r1 = v.a[0]
    r2 = v.a[9]
    r3 = text[6]
end
;; expect r1 = 1, r2 = 10, r3 = 'l'
;; code * =2 \bIN[XY]$
;; code * =0 \bDE[XY]$
;; writes $0630-$0639

;; case volatile-values-in-a-comparison-with-a-sum  rule: VOL-1, EXPR-9
; the comparison ends at the first byte that differs, all four bytes are read before
volatile long v = $01020304
long a = 1
long b = 2
byte r = 0
proc check()
    if v == a + b
        r += 1
    end
    if a + b < v
        r += 2
    end
end
proc main()
    check()
end
;; expect r = 2
;; code check =8 \b[A-Z]{3} _V(\+[123])?$

;; case elements-of-a-large-volatile-array  rule: VOL-4, VOL-1
; more than 256 bytes are reached with a pointer: every access stays, also in loops and beside the address of the element
volatile word va[200]
volatile byte vb[300]
word a
word b
word ^p
byte c
byte last
word i
byte k = 140
proc outside()
    a = va[i]
    b = va[i]
    va[i] = 7
    va[i] = 8
    c = vb[i]
    c = vb[i]
end
proc with_a_byte()
    c = vb[k]
    c = vb[k]
    vb[k] = 1
    vb[k] = 2
end
proc inside()
    word n
    for n = 0 to 200
        p = @va[n]
        a = va[n]
        b = va[n]
    end
end
proc main()
    for i = 0 to 200
        va[i] = 0
    end
    i = 150
    vb[150] = 6
    vb[140] = 9
    outside()
    with_a_byte()
    c = vb[140]
    va[199] = 1234
    inside()
    last = p == @va[199]
end
;; expect a = 1234, b = 1234, c = 2, last = 1
;; code outside =6 \bLDA \(
;; code outside =4 \bSTA \(
;; code with_a_byte =2 \bLDA _VB,Y$
;; code with_a_byte =2 \bSTA _VB,Y$
;; code inside =4 \bLDA \(

;; case volatile-index-of-a-long-element  rule: VOL-1, ARR-8
; The index is read once although two of its bits belong to the high byte of the distance
volatile byte i = 70
long la[100]
word wa[200]
long l
word w
proc read()
    l = la[i]
end
proc read_word()
    w = wa[i]
end
proc main()
    la[70] = $12345678
    wa[70] = $4321
    read()
    read_word()
end
;; expect l = $12345678, w = $4321
;; code read =1 \b_I$
;; code read_word =1 \b_I$

;; case data-behind-volatile-pointers-is-read-every-time  rule: VOL-7
struct Unit
    byte status
    byte x
end
byte data[3] = {1, 2, 3}
Unit u = {7, 8}
volatile byte ^vp = @data
volatile Unit ^vu = @u
volatile byte ^va[2] = {@data[0], @data[2]}
byte r, s
proc moved()
    r = (vp + 1)^
    r = (vp + 1)^
end
proc of_an_array()
    s = va[1]^
    s = va[1]^
end
proc field()
    r += vu^.x
    r += vu^.x
end
proc main()
    moved()
    of_an_array()
    field()
end
;; expect r = 18, s = 3
;; code moved =2 LDA \(
;; code of_an_array =2 LDA \(
;; code field =2 (LDA|ADC) \(

;; case value-behind-a-pointer-for-a-volatile-target  rule: VOL-1, VOL-7
; Only the store belongs to the volatile target: the value behind the ordinary pointer is the one that was just written.
byte data
byte ^p = @data
volatile byte copy
proc main()
    p^ = 7
    copy = p^
end
;; expect data = 7, copy = 7
;; code main =1 STA _COPY
;; code main =0 LDA \(
;; only O1, 6502-O1

;; case same-value-written-again-through-a-volatile-pointer  rule: VOL-1, VOL-7, FN-9
; A device can need every write, also of the value that is there already.
byte data, other, third
volatile byte ^vp = @data
byte ^p = @third
word w = $0630
proc twice()
    vp^ = 5
    vp^ = 5
end
proc strobe()
    poke(w, 5)
    poke(w, 5)
end
proc once()
    p^ = 5
    p^ = 5
end
proc main()
    twice()
    strobe()
    once()
end
;; expect data = 5, third = 5
;; code twice =2 STA \(
;; code strobe =2 STA \(
;; writes $0630

;; case volatile-data-at-a-computed-address  rule: VOL-1, VOL-7, PTR-7
; The pointer behind the constant, and an address of the array itself with a WORD beside it.
volatile byte line[600]
volatile byte ^vp = line
byte x, y
word w = 3
proc behind()
    x = (3 + vp)^
    x = (3 + vp)^
end
proc beside()
    y = (@line[1] + w)^
    y = (@line[1] + w)^
end
proc main()
    line[3] = 7
    line[4] = 9
    behind()
    beside()
end
;; expect x = 7, y = 9
;; code behind =2 LDA \(
;; code beside =2 LDA (\(|_LINE)
;; only O1, 6502-O1

;; case data-behind-a-volatile-pointer-in-an-element  rule: VOL-7
; The index is computed at run time, the pointer is copied into zero page.
byte data[3] = {1, 2, 3}
volatile byte ^va[2] = {@data[0], @data[2]} #BSS
byte r, i = 1
proc main()
    r = va[i]^
    r = 1
    r = va[i]^
end
;; expect r = 3
;; code main =2 LDA \(

;; case older-form-of-a-port-is-a-port  rule: PORT-8, PORT-9, PSTRUCT-7
; `#PORT` behind a variable or a field is the same as `port` in front of it: never an INC, read every time.
struct Unit
    byte plain
    byte count #PORT
end
struct Board
    byte id
    Unit unit
end
byte total @ $0620 #PORT
Board b
Board ^p = @b
byte r1, r2
proc change()
    total += 1
end
proc status()
    r1 = p^.unit.count
    r1 = p^.unit.count
end
proc main()
    total = 4
    change()
    b.unit.count = 6
    status()
    r2 = total
end
;; expect r1 = 6, r2 = 5
;; code change =0 INC
;; code status =2 LDA \(
;; writes $0620
;; warning 4:16: #PORT is deprecated: write 'port' before the field type
;; warning 10:20: #PORT is deprecated: write 'port' before the type (port byte NAME @address)

;; case port-behind-a-routine  rule: MODIF-7
proc f() #PORT
end
proc main()
    f()
end
;; error 1:10: Unsupported declaration modifier 'PORT'
