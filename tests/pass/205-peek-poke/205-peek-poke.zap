; PEEK and POKE with all valid argument types.  Every value read and every byte written
; is recorded in res[] (fixed address, independent of the memory layout).

byte result
byte val = $42
word addr = $D400
byte baddr = $F0
long laddr = $12345678
word wval = $1234
long lval = $12345678

byte res[26] @40000

proc main()
    ; known contents of the addresses that are read before they are written
    POKE($F0, $11)
    POKE($F2, $13)
    POKE($D400, $21)
    POKE($D401, $22)
    POKE($D403, $24)
    POKE($5678, $31)
    POKE($1234, $32)

    ; --- PEEK with byte address ---
    result = PEEK(baddr)
    res[0] = result

    ; --- PEEK with word address ---
    result = PEEK(addr)
    res[1] = result

    ; --- PEEK with literal address ---
    result = PEEK($D400)
    res[2] = result
    result = PEEK($F0)
    res[3] = result

    ; --- PEEK with expression address ---
    result = PEEK(addr + 1)
    res[4] = result
    result = PEEK(baddr + 2)
    res[5] = result
    result = PEEK($D400 + 3)
    res[6] = result

    ; --- PEEK with LOWW/HIGHW of long (valid: LOWW/HIGHW return WORD) ---
    result = PEEK(LOWW(laddr))
    res[7] = result
    result = PEEK(HIGHW(laddr))
    res[8] = result

    ; --- POKE with byte value ---
    POKE($D400, $42)
    res[9] = PEEK($D400)
    POKE($D400, val)
    res[10] = PEEK($D400)
    POKE(addr, val)
    res[11] = PEEK(addr)
    POKE(baddr, val)
    res[12] = PEEK(baddr)

    ; --- POKE with expression address ---
    POKE(addr + 1, val)
    res[13] = PEEK(addr + 1)
    POKE(baddr + 2, val)
    res[14] = PEEK(baddr + 2)
    POKE($D400 + 3, $FF)
    res[15] = PEEK($D400 + 3)

    ; --- POKE with LOW/HIGH of word value (valid: LOW/HIGH return BYTE) ---
    POKE(addr, LOW(wval))
    res[16] = PEEK(addr)
    POKE(addr, HIGH(wval))
    res[17] = PEEK(addr)

    ; --- POKE with LOW/HIGH of LOWW/HIGHW of long value ---
    POKE(addr, LOW(LOWW(lval)))
    res[18] = PEEK(addr)
    POKE(addr, HIGH(LOWW(lval)))
    res[19] = PEEK(addr)
    POKE(addr, LOW(HIGHW(lval)))
    res[20] = PEEK(addr)
    POKE(addr, HIGH(HIGHW(lval)))
    res[21] = PEEK(addr)

    ; --- POKE with expression value ---
    POKE(addr, val + 1)
    res[22] = PEEK(addr)
    POKE(addr, $42 + $10)
    res[23] = PEEK(addr)

    ; --- PEEK used in expressions ---
    result = PEEK(addr) + 1
    res[24] = result
    result = PEEK(addr) + val
    res[25] = result
end
