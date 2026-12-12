; Negative constants are accepted in every place that has a type (-128..-1 for BYTE) and
; stored as two's complement in the width of the place.
const byte CB = -5
const word CW = -300
const long CL = -70000
const byte CA[2] = {-1, -128}
enum byte EB
    MINUS = -1
end
enum word EW
    MINUS = -1000
end
long r[18] @$9C40
byte bv = -2
word wv = -2
word wa[2] = {-1, -200}

func byte fb()
    return -5
end
func word fw()
    return -5
end
func long fl()
    return -5
end
proc pb(byte i, byte x = -3)
    r[i] = x
end
proc pw(byte i, word x = -3)
    r[i] = x
end
func byte sb(byte v)
    switch v
        case -5
            return 1
        case EB.MINUS
            return 2
    end
    return 3
end
func byte sw(word v)
    switch v
        case -5
            return 1
        case EW.MINUS
            return 2
    end
    return 3
end

proc main()
    r[0] = CB
    r[1] = CW
    r[2] = CL
    r[3] = CA[1]
    r[4] = EB.MINUS
    r[5] = EW.MINUS
    r[6] = bv
    r[7] = wv
    r[8] = wa[1]
    r[9] = fb()
    r[10] = fw()
    r[11] = fl()
    pb(12)
    pw(13)
    pb(14, -128)
    pw(15, -128)
    r[16] = sb(251) + sb(255) * 10 + sb(5) * 100
    r[17] = sw(65531) + sw(64536) * 10 + sw(251) * 100
end
