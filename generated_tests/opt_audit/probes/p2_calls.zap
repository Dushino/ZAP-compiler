; Probe: procedure/function calls, parameters, defaults, nested calls
byte result @40000 = 0
word wres @40002 = 0

func byte add3(byte a, byte b, byte c)
    return a + b + c
end

func word wadd(word a, word b)
    return a + b
end

func byte clamp(byte v, byte lo=10, byte hi=200)
    if v < lo
        return lo
    end
    if v > hi
        return hi
    end
    return v
end

proc store2(byte a, byte b)
    result = result + a
    result = result + b
end

proc main()
    byte x = 5
    byte y = 7
    word w = 1000
    result = add3(x, y, 1)
    result = result + add3(add3(1, 2, 3), y, x)
    wres = wadd(w, 24)
    wres = wadd(wadd(w, w), 1)
    result = result + clamp(x) + clamp(y, 1) + clamp(250, 1, 100)
    store2(x, y)
    store2(1, 1)
    store2(0, 0)
end
