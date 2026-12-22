; LONG variables: steps of one byte at every carry and borrow, comparisons with constants and WORD values
; around 256, 65536 and 2^24 (high bytes that are 0 on one side are tested together).
long r[117] @$9C40
long l, k
long values[12] = {0, 1, 255, 256, 500, 65535, 65536, 65537, 16777215, 16777216, 4294967294, 4294967295}
word words[4] = {0, 255, 256, 65535}
word w
byte b = 200
byte n, m
byte at = 81

proc main()
    l = 0
    l += 1
    r[0] = l
    l = 0
    l -= 1
    r[1] = l
    l = 0
    l += 2
    r[2] = l
    l = 0
    l -= 3
    r[3] = l
    l = 0
    l += 255
    r[4] = l
    l = 0
    l -= 255
    r[5] = l
    l = 0
    l += b
    r[6] = l
    l = 0
    l -= b
    r[7] = l
    l = 0
    l += 256
    r[8] = l
    l = 0
    l -= 256
    r[9] = l
    l = 255
    l += 1
    r[10] = l
    l = 255
    l -= 1
    r[11] = l
    l = 255
    l += 2
    r[12] = l
    l = 255
    l -= 3
    r[13] = l
    l = 255
    l += 255
    r[14] = l
    l = 255
    l -= 255
    r[15] = l
    l = 255
    l += b
    r[16] = l
    l = 255
    l -= b
    r[17] = l
    l = 255
    l += 256
    r[18] = l
    l = 255
    l -= 256
    r[19] = l
    l = 256
    l += 1
    r[20] = l
    l = 256
    l -= 1
    r[21] = l
    l = 256
    l += 2
    r[22] = l
    l = 256
    l -= 3
    r[23] = l
    l = 256
    l += 255
    r[24] = l
    l = 256
    l -= 255
    r[25] = l
    l = 256
    l += b
    r[26] = l
    l = 256
    l -= b
    r[27] = l
    l = 256
    l += 256
    r[28] = l
    l = 256
    l -= 256
    r[29] = l
    l = 65535
    l += 1
    r[30] = l
    l = 65535
    l -= 1
    r[31] = l
    l = 65535
    l += 2
    r[32] = l
    l = 65535
    l -= 3
    r[33] = l
    l = 65535
    l += 255
    r[34] = l
    l = 65535
    l -= 255
    r[35] = l
    l = 65535
    l += b
    r[36] = l
    l = 65535
    l -= b
    r[37] = l
    l = 65535
    l += 256
    r[38] = l
    l = 65535
    l -= 256
    r[39] = l
    l = 65536
    l += 1
    r[40] = l
    l = 65536
    l -= 1
    r[41] = l
    l = 65536
    l += 2
    r[42] = l
    l = 65536
    l -= 3
    r[43] = l
    l = 65536
    l += 255
    r[44] = l
    l = 65536
    l -= 255
    r[45] = l
    l = 65536
    l += b
    r[46] = l
    l = 65536
    l -= b
    r[47] = l
    l = 65536
    l += 256
    r[48] = l
    l = 65536
    l -= 256
    r[49] = l
    l = 16777215
    l += 1
    r[50] = l
    l = 16777215
    l -= 1
    r[51] = l
    l = 16777215
    l += 2
    r[52] = l
    l = 16777215
    l -= 3
    r[53] = l
    l = 16777215
    l += 255
    r[54] = l
    l = 16777215
    l -= 255
    r[55] = l
    l = 16777215
    l += b
    r[56] = l
    l = 16777215
    l -= b
    r[57] = l
    l = 16777215
    l += 256
    r[58] = l
    l = 16777215
    l -= 256
    r[59] = l
    l = 16777216
    l += 1
    r[60] = l
    l = 16777216
    l -= 1
    r[61] = l
    l = 16777216
    l += 2
    r[62] = l
    l = 16777216
    l -= 3
    r[63] = l
    l = 16777216
    l += 255
    r[64] = l
    l = 16777216
    l -= 255
    r[65] = l
    l = 16777216
    l += b
    r[66] = l
    l = 16777216
    l -= b
    r[67] = l
    l = 16777216
    l += 256
    r[68] = l
    l = 16777216
    l -= 256
    r[69] = l
    l = 4294967295
    l += 1
    r[70] = l
    l = 4294967295
    l -= 1
    r[71] = l
    l = 4294967295
    l += 2
    r[72] = l
    l = 4294967295
    l -= 3
    r[73] = l
    l = 4294967295
    l += 255
    r[74] = l
    l = 4294967295
    l -= 255
    r[75] = l
    l = 4294967295
    l += b
    r[76] = l
    l = 4294967295
    l -= b
    r[77] = l
    l = 4294967295
    l += 256
    r[78] = l
    l = 4294967295
    l -= 256
    r[79] = l
    l = 1000
    l = b + l
    r[80] = l
    for n = 0 to 12
        l = values[n]
        k = 0
        k = k << 4
        if l < 0
            k |= 1
        end
        if l <= 0
            k |= 2
        end
        if l > 0
            k |= 4
        end
        if l >= 0
            k |= 8
        end
        k = k << 4
        if l < 1
            k |= 1
        end
        if l <= 1
            k |= 2
        end
        if l > 1
            k |= 4
        end
        if l >= 1
            k |= 8
        end
        k = k << 4
        if l < 255
            k |= 1
        end
        if l <= 255
            k |= 2
        end
        if l > 255
            k |= 4
        end
        if l >= 255
            k |= 8
        end
        k = k << 4
        if l < 256
            k |= 1
        end
        if l <= 256
            k |= 2
        end
        if l > 256
            k |= 4
        end
        if l >= 256
            k |= 8
        end
        k = k << 4
        if l < 500
            k |= 1
        end
        if l <= 500
            k |= 2
        end
        if l > 500
            k |= 4
        end
        if l >= 500
            k |= 8
        end
        k = k << 4
        if l < 65535
            k |= 1
        end
        if l <= 65535
            k |= 2
        end
        if l > 65535
            k |= 4
        end
        if l >= 65535
            k |= 8
        end
        r[at] = k
        at += 1
        k = 0
        k = k << 4
        if l < 65536
            k |= 1
        end
        if l <= 65536
            k |= 2
        end
        if l > 65536
            k |= 4
        end
        if l >= 65536
            k |= 8
        end
        k = k << 4
        if l < 65537
            k |= 1
        end
        if l <= 65537
            k |= 2
        end
        if l > 65537
            k |= 4
        end
        if l >= 65537
            k |= 8
        end
        k = k << 4
        if l < 16777215
            k |= 1
        end
        if l <= 16777215
            k |= 2
        end
        if l > 16777215
            k |= 4
        end
        if l >= 16777215
            k |= 8
        end
        k = k << 4
        if l < 16777216
            k |= 1
        end
        if l <= 16777216
            k |= 2
        end
        if l > 16777216
            k |= 4
        end
        if l >= 16777216
            k |= 8
        end
        k = k << 4
        if l < 4294967294
            k |= 1
        end
        if l <= 4294967294
            k |= 2
        end
        if l > 4294967294
            k |= 4
        end
        if l >= 4294967294
            k |= 8
        end
        k = k << 4
        if l < 4294967295
            k |= 1
        end
        if l <= 4294967295
            k |= 2
        end
        if l > 4294967295
            k |= 4
        end
        if l >= 4294967295
            k |= 8
        end
        r[at] = k
        at += 1
        k = 0
        for m = 0 to 4
            w = words[m]
            k = k << 4
            if l < w
                k |= 1
            end
            if l <= w
                k |= 2
            end
            if l > w
                k |= 4
            end
            if l >= w
                k |= 8
            end
            k = k << 4
            if w < l
                k |= 1
            end
            if w <= l
                k |= 2
            end
            if w > l
                k |= 4
            end
            if w >= l
                k |= 8
            end
        end
        r[at] = k
        at += 1
    end
end
