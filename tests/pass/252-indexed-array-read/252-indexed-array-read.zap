; Indexed absolute addressing (base+k,Y) for reads from small 1-D arrays (<= 256 bytes)
; with BYTE / expression / nested / call / constant indices; also const arrays with
; inferred size, boundary indices, pointer arrays and a large array (generic path).
const byte IDX3 = 3
byte  gb[256]
word  gw[128]
long  gl[8]
const byte cb[] = { 10, 20, 30, 40 }
const word cw[] = { $1234, $5678, $9ABC }
byte big[300]
byte r[24] @40000

func byte pick(byte v)
    return v + 1
end

proc main()
    byte lb[5] = { 5, 6, 7, 8, 9 }
    byte i = 2
    byte j = 255
    word w
    long l
    byte^ pa[3]
    byte x = 99

    gb[255] = $AB
    gb[2] = $11
    gb[3] = $22
    gw[127] = $BEEF
    gw[2] = $0102
    gl[7] = $11223344
    big[299] = $77
    pa[1] = @x

    r[0] = gb[j]            ; AB  boundary index 255
    r[1] = gb[i]            ; 11
    r[2] = gb[i + 1]        ; 22  expression index
    r[3] = lb[i]            ; 07  local (ZP) array
    r[4] = lb[IDX3]         ; 08  constant (named) index
    r[5] = cb[i]            ; 1E  const byte array
    w = cw[i]               ; 9ABC const word array
    r[6] = low(w)           ; BC
    r[7] = high(w)          ; 9A
    w = gw[127]             ; BEEF boundary index 127
    r[8] = low(w)           ; EF
    r[9] = high(w)          ; BE
    w = gb[i]               ; byte element into word: X must be 0
    r[10] = high(w)         ; 00
    r[11] = low(w)          ; 11
    l = gl[i + 5]           ; 11223344
    r[12] = low(loww(l))    ; 44
    r[13] = high(highw(l))  ; 11
    r[14] = lb[lb[0] - 4]   ; lb[1] = 06  nested subscript index
    r[15] = gb[pick(1)]     ; gb[2] = 11  call in index
    r[16] = big[299]        ; 77  large array (generic path)
    r[17] = (pa[1])^        ; 63  pointer array element
    w = gw[i] + gw[i]       ; 0204
    r[18] = low(w)          ; 04
    r[19] = cb[3] + cb[i]   ; 28 + 1E = 46
    if gb[j] == $AB
        r[20] = 1           ; 01
    end
    r[21] = pick(gb[i])     ; 12
end
