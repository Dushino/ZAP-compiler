; Probe: typical array loops (global/local, byte/word, read/write/copy/accumulate)
byte g_arr[32]
word g_warr[16]
byte g_sum
word g_wsum
byte result @40000 = 0

proc fill()
    byte i
    for i = 0 to 32
        g_arr[i] = i
    end
end

proc copy_inc(byte n)
    byte i
    byte tmp[32]
    for i = 0 to n
        tmp[i] = g_arr[i]
    end
    for i = 0 to n
        g_arr[i] = tmp[i] + 1
    end
end

proc sum_arr()
    byte i
    g_sum = 0
    for i = 0 to 32
        g_sum = g_sum + g_arr[i]
    end
end

proc wsum()
    byte i
    g_wsum = 0
    for i = 0 to 16
        g_warr[i] = i
    end
    for i = 0 to 16
        g_wsum = g_wsum + g_warr[i]
    end
end

func byte find(byte v)
    byte i
    for i = 0 to 32
        if g_arr[i] == v
            return i
        end
    end
    return 255
end

proc main()
    fill()
    copy_inc(32)
    sum_arr()
    wsum()
    result = g_sum + find(7) + low(g_wsum)
end
