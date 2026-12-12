; CASE accepts every constant expression: SIZEOF, LOW / HIGH / LOWW / HIGHW, shifts, bit
; operations, relations, ~, enum members; BYTE, WORD and LONG switch.
struct ST
    byte a
    word b
end
const word C = $1234
const long BIG = $12345678
enum E
    A
    B
end
word r[16] @$9C40
word cnt = 0
ST sv

func byte which(byte v)
    switch v
        case SIZEOF(ST)
            return 1
        case HIGH(C)
            return 2
        case LOW(C) + SIZEOF(sv)
            return 3
        case 1 << 5
            return 4
        case C & 15 | 64
            return 5
        case (C > 5) + 9
            return 6
        case ~7
            return 7
        case E.B + E.B
            return 8
        case !5
            return 9
        case LOW(HIGHW(BIG)) ^ 1
            return 10
        case 7 && 1
            return 11
        default
            return 99
    end
    return 100
end

func byte whichw(word v)
    switch v
        case ~7
            return 1
        case LOWW(BIG)
            return 2
        case C * 2
            return 3
        case C >> 4
            return 4
    end
    return 0
end

func byte whichl(long v)
    switch v
        case ~7
            return 1
        case BIG
            return 2
        case BIG / 3 + 1
            return 3
        case C
            return 4
    end
    return 0
end

proc main()
    r[0] = which(3)
    r[1] = which($12)
    r[2] = which($37)
    r[3] = which(32)
    r[4] = which(68)
    r[5] = which(10)
    r[6] = which(248)
    r[7] = which(2)
    r[8] = which(0)
    r[9] = which($35)
    r[10] = which(1) + which(50) * 256
    r[11] = whichw($FFF8) + whichw($5678) * 256
    r[12] = whichw($2468) + whichw($123) * 256
    r[13] = whichl($FFFFFFF8) + whichl(BIG) * 256
    r[14] = whichl(BIG / 3 + 1) + whichl($1234) * 256
    r[15] = whichw(7) + whichl($FFF8) * 256
end
