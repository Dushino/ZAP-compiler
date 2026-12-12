; Constants in the width of the evaluation: ~ and negative numbers with BYTE, WORD and LONG
; operands; parts of a LONG constant.
const long BIG = $12345678
const long NBIG = ~$0F
const word CW = $ABCD
const word NW = ~$0F
const byte NB = ~$0F
long r[30] @$9C40
byte b = $A5
word w = $1234
long l = $12345678
byte f = $F0

func byte fb()
    return ~$0F
end
func word fw()
    return ~$0F
end
func long fl()
    return ~$0F
end

proc main()
    r[0] = l & ~$0F
    r[1] = w & ~$0F
    r[2] = b & ~$0F
    r[3] = ~$0F
    r[4] = 0
    if f == ~$0F
        r[4] = 1
    end
    if l != ~$0F
        r[4] = r[4] + 2
    end
    r[5] = NBIG
    r[6] = NW
    r[7] = NB
    r[8] = fb()
    r[9] = fw()
    r[10] = fl()
    r[11] = b * -3
    r[12] = (200 - 300) % b
    r[13] = -100 + b
    w = ~$0F >> 1
    r[14] = w
    b = ~$0F >> 1
    r[15] = b
    r[16] = LOW(BIG)
    r[17] = HIGH(BIG)
    r[18] = LOWW(BIG)
    r[19] = HIGHW(BIG)
    r[20] = HIGH(CW)
    r[21] = HIGH(LOWW(BIG))
    r[22] = ~5 > 100
    r[23] = (CW & $FF | 1 << 4) ^ 3
    asm
        lda #<_BIG
        sta $9CA0
        lda #>_BIG
        sta $9CA1
        lda #^_BIG
        sta $9CA2
        lda #0
        sta $9CA3
    end
end
