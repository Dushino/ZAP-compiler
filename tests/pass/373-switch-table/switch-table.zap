; From 8 close case values a switch jumps through a table (BYTE selector, every group of a WORD or
; LONG selector with the same high bytes); gaps go to default, behind the switch or to the next group.
byte out[96] @ $0200
byte k
byte data[40] @ $3000

func byte classify(byte c)
    byte r = 0
    switch c
    case 10
        r = 1
        break
    case 11
    case 13
        r = 2
        break
    case 12
        r = 3
        break
    case 14
        r = 4
        break
    case 15
        r = 5
        break
    case 17
        r = 6
        break
    case 18
        r = 7
        break
    case 19
        r = 8
        break
    default
        r = 99
        break
    end
    return r
end

func byte nodefault(byte c)
    byte r = 50
    switch c
    case 0
        r = 1
        break
    case 1
        r = 2
        break
    case 2
        r = 3
        break
    case 3
        r = 4
        break
    case 4
        r = 5
        break
    case 5
        r = 6
        break
    case 6
        r = 7
        break
    case 7
        r = 8
        break
    end
    return r
end

func byte wsel(word w)
    switch w
    case $0300
        return 1
    case $0301
        return 2
    case $0302
        return 3
    case $0303
        return 4
    case $0304
        return 5
    case $0305
        return 6
    case $0306
        return 7
    case $0307
        return 8
    case $0400
        return 9
    end
    return 0
end

; LONG selector: one group of 9 close values (table) and a value with other high bytes
func byte lsel(long v)
    byte r = 0
    switch v
    case $12345678
        r = 1
    case $12345679
        r = 2
        break
    case $1234567A
    case $1234567B
        r = 3
        break
    case $1234567C
        r = 4
        break
    case $1234567D
        r = 5
        break
    case $1234567E
        r = 6
        break
    case $12345680
        r = 7
        break
    case $12345681
        r = 8
        break
    case $00000078
        r = 9
        break
    default
        r = 10
    end
    return r
end

; pointer selector (data is at $3000): the default case in the middle
func byte psel(byte ^p)
    byte r = 0
    switch p
    case $3000
        r = 1
        break
    case $3001
        r = 2
        break
    default
        r = 3
        break
    case $3002
        r = 4
        break
    case $3003
        r = 5
        break
    case $3004
        r = 6
        break
    case $3005
        r = 7
        break
    case $3006
        r = 8
        break
    case $3008
        r = 9
        break
    end
    return r
end

; 15 values: a table on the 6502, too
func byte big(byte c)
    byte r = 0
    switch c
    case 100
        r = 1
        break
    case 101
        r = 8
        break
    case 102
        r = 15
        break
    case 103
        r = 22
        break
    case 104
        r = 29
        break
    case 105
        r = 36
        break
    case 106
        r = 43
        break
    case 107
        r = 50
        break
    case 108
        r = 57
        break
    case 110
        r = 71
        break
    case 111
        r = 78
        break
    case 112
        r = 85
        break
    case 113
        r = 92
        break
    case 114
        r = 99
        break
    case 115
        r = 106
        break
    default
        r = 200
    end
    return r
end

proc main()
    for k = 0 to 25
        out[k] = classify(k)
    end
    for k = 0 to 10
        out[k + 26] = nodefault(k)
    end
    out[37] = wsel($0300)
    out[38] = wsel($0307)
    out[39] = wsel($0308)
    out[40] = wsel($0400)
    out[41] = wsel($0403)
    out[42] = wsel($0204)
    out[43] = wsel($0305)
    out[44] = lsel($12345678)
    out[45] = lsel($1234567B)
    out[46] = lsel($1234567F)
    out[47] = lsel($12345681)
    out[48] = lsel($12345682)
    out[49] = lsel($00000078)
    out[50] = lsel($01345678)
    for k = 0 to 10
        out[k + 51] = psel(@data[k])
    end
    for k = 98 to 118
        out[k - 98 + 64] = big(k)
    end
end
