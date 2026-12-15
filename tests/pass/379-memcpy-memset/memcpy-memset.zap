; memcpy (forward and backward, overlapping) and memset of lib/string.zap; every case starts from the
; same pattern and leaves a checksum of the buffer.  dst > src copied the rest from the wrong place before.
.include "../../../lib/string.zap"
byte buf[1024] @ $8000
word res[17] @ $9C40
proc init()
    word i
    for i = 0 to 1024
        buf[i] = LOW(i * 7 + 3)
    end
end
func word sum()
    word i
    word c = 0
    for i = 0 to 1024
        c = (c << 1 | c >> 15) ^ buf[i]
    end
    return c
end
proc main()
    init()
    memcpy(@buf + 0, @buf + 40, 920)
    res[0] = sum()
    init()
    memcpy(@buf + 40, @buf + 0, 920)
    res[1] = sum()
    init()
    memcpy(@buf + 52, @buf + 18, 1)
    res[2] = sum()
    init()
    memcpy(@buf + 300, @buf + 10, 257)
    res[3] = sum()
    init()
    memcpy(@buf + 10, @buf + 300, 257)
    res[4] = sum()
    init()
    memcpy(@buf + 100, @buf + 101, 511)
    res[5] = sum()
    init()
    memcpy(@buf + 101, @buf + 100, 511)
    res[6] = sum()
    init()
    memcpy(@buf + 500, @buf + 200, 152)
    res[7] = sum()
    init()
    memcpy(@buf + 200, @buf + 500, 152)
    res[8] = sum()
    init()
    memcpy(@buf + 7, @buf + 7, 100)
    res[9] = sum()
    init()
    memcpy(@buf + 0, @buf + 512, 0)
    res[10] = sum()
    init()
    memcpy(@buf + 1, @buf + 0, 1023)
    res[11] = sum()
    init()
    memset(@buf + 0, 0, 960)
    res[12] = sum()
    init()
    memset(@buf + 33, 170, 40)
    res[13] = sum()
    init()
    memset(@buf + 5, 7, 0)
    res[14] = sum()
    init()
    memset(@buf + 100, 85, 256)
    res[15] = sum()
    init()
    memset(@buf + 3, 1, 1)
    res[16] = sum()
end
