; Zero page of 16 bytes.  The program needs no temporaries of the compiler, so there is room for all 12
; bytes of its variables; none of it may be kept for temporaries that are not used.
byte r[18] @$9C40
byte table[6] #zp
byte first #zp
byte b1, b2, b3
word w

proc main()
    first = 1
    table[0] = first
    table[5] = 6
    b1 = 2
    b2 = b1
    b3 = 4
    w = $1234
    r[0] = first
    r[1] = table[0]
    r[2] = table[5]
    r[3] = b1
    r[4] = b2
    r[5] = b3
    r[6] = low(w)
    r[7] = high(w)
    asm                         ; high bytes of the addresses: 0 in zero page
        lda #>_TABLE
        sta $9C48
        lda #>_FIRST
        sta $9C49
        lda #>_B1
        sta $9C4A
        lda #>_B2
        sta $9C4B
        lda #>_B3
        sta $9C4C
        lda #>_W
        sta $9C4D
        lda #>(_W+1)
        sta $9C4E
        lda #$77
        sta $9C4F
    end
end
