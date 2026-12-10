; Probe: pointer loops (strcpy/strlen/memset style)
byte src[16] = "HELLO WORLD"
byte dst[16]
byte result @40000 = 0

proc my_strcpy(byte^ d, byte^ s)
    while s^ != 0
        d^ = s^
        d = d + 1
        s = s + 1
    end
    d^ = 0
end

func byte my_strlen(byte^ s)
    byte n = 0
    while s^ != 0
        n = n + 1
        s = s + 1
    end
    return n
end

proc my_memset(byte^ d, byte v, byte n)
    while n != 0
        d^ = v
        d = d + 1
        n = n - 1
    end
end

proc main()
    my_strcpy(@dst, @src)
    my_memset(@dst + 11, 0, 5)
    result = my_strlen(@dst)
end
