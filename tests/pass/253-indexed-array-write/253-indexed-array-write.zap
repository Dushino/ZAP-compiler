; Indexed absolute addressing (base+k,Y) for stores into small 1-D arrays (<= 256 bytes):
; plain / expression / call indices, literal / variable / call / subscript values,
; BYTE, WORD, LONG and pointer elements, loop fill (no running pointer), compound op.
const byte K2 = 2
byte  gb[256]
word  gw[128]
long  gl[8]
byte^ gp[4]
byte  big[300]
byte r[40] @40000

func byte pick(byte v)
    return v + 1
end

func word wpick(byte v)
    return $1000 + v
end

proc main()
    byte lb[6]
    byte i = 3
    byte j = 255
    word w = $1234
    long l = $11223344
    byte x = $5A
    byte k

    gb[j] = $AB             ; boundary, plain LDY
    gb[i] = x               ; variable value
    gb[i + 1] = $CD         ; expr index, literal value (index first)
    gb[i + 2] = x           ; expr index, identifier value
    gb[pick(i)] = pick(10)  ; call index + call value (stack path) → gb[4] = 0B overwrites CD
    lb[i] = gb[j]           ; local ZP array, value from indexed load
    lb[K2] = 7              ; named const index
    gw[127] = $BEEF         ; boundary word, literal
    gw[i] = w               ; word identifier value
    gw[i + 1] = wpick(2)    ; word call value + expr index (stack path) → $1002
    gw[0] = x               ; byte value widened into word element (const index)
    gw[1] = gb[j]           ; byte subscript value into word element → $00AB
    gl[i] = l               ; long, plain index identifier
    gl[i + 1] = w           ; word into long element (index first) → $00001234
    gl[0] = -1              ; negative literal into long (const idx)
    gl[7] = $01020304
    gp[i] = @x              ; pointer array element
    big[299] = $77          ; large array (generic path)
    k = 0
    for k = 0 to 6
        lb[k] = k + $30     ; loop fill (no LSR for small arrays)
    end
    lb[5] += 2              ; compound

    r[0] = gb[255]          ; AB
    r[1] = gb[3]            ; 5A
    r[2] = gb[4]            ; 0B
    r[3] = gb[5]            ; 5A
    r[4] = lb[3]            ; 33 (overwritten by loop: 3+$30)
    r[5] = lb[2]            ; 32
    r[6] = low(gw[127])     ; EF
    r[7] = high(gw[127])    ; BE
    r[8] = low(gw[3])       ; 34
    r[9] = high(gw[3])      ; 12
    r[10] = low(gw[4])      ; 02
    r[11] = high(gw[4])     ; 10
    r[12] = low(gw[0])      ; 5A
    r[13] = high(gw[0])     ; 00
    r[14] = low(gw[1])      ; AB
    r[15] = high(gw[1])     ; 00
    l = gl[3]
    r[16] = low(loww(l))    ; 44
    r[17] = high(highw(l))  ; 11
    l = gl[4]
    r[18] = low(loww(l))    ; 34
    r[19] = high(loww(l))   ; 12
    r[20] = low(highw(l))   ; 00
    l = gl[0]
    r[21] = high(highw(l))  ; FF
    l = gl[7]
    r[22] = low(loww(l))    ; 04
    r[23] = (gp[3])^        ; 5A
    r[24] = big[299]        ; 77
    r[25] = lb[5]           ; 37
    r[26] = lb[0]           ; 30
end
