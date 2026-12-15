; LONG values computed byte after byte without MATH0 as a temporary: return values (into MATH0),
; arguments (into the parameter), elements with a constant index, shifts of elements in place
; (index in X: ASL la,X / ROL la+1,X ...), also in a zero-page array.
long a = $89ABCDEF
long b = $12345678
long la[6] = {$01020304, $80000001, $7FFFFFFF, $FFFFFFFF, $00FF00FF, $11111111}
long zla[3] @ $70
long res[24] @ $0200
long got
byte k
byte n

func long add(long x, long y)
    return x + y
end

func long sub1(long x)
    return x - 1
end

func long bits(long x)
    return x ^ $FFFF0000
end

func long shl3(long x)
    return x << 3
end

func long shr9(long x)
    return x >> 9
end

func long elem(byte i)
    return la[i] + la[i + 1]
end

proc keep(long v)
    got = v
end

proc next(long v)
    res[n] = v
    n += 1
end

proc main()
    next(add(a, b))
    next(sub1(0))
    next(bits(b))
    next(shl3(a))
    next(shr9(a))
    k = 1
    next(elem(k))
    keep(a + b)
    next(got)
    keep(a - b)
    next(got)
    keep(a & $0000FFFF)
    next(got)
    keep(b << 4)
    next(got)
    la[2] += 1
    next(la[2])
    la[3] = la[3] - b
    next(la[3])
    la[4] <<= 3
    next(la[4])
    la[5] = la[5] >> 2
    next(la[5])
    k = 1
    la[k] <<= 1
    next(la[1])
    k = 0
    la[k] = la[k] >> 1
    next(la[0])
    zla[2] = a
    k = 2
    zla[k] <<= 2
    next(zla[2])
    zla[k] = zla[k] >> 3
    next(zla[2])
end
