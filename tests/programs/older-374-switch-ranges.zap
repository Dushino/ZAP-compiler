; Consecutive values of one case are tested as a range (SEC / SBC #first / CMP #count / BCS next);
; the following tests compare with values shifted by the same amount.
byte out[256] @ $0200
word wout[16] @ $0300
byte k

; characters: no jump table (the values are too far apart), ranges and single values
func byte kind(byte c)
    byte r = 0
    switch c
    case '0'
    case '1'
    case '2'
    case '3'
    case '4'
    case '5'
    case '6'
    case '7'
    case '8'
    case '9'
        r = 1
        break
    case 'A'
    case 'B'
    case 'C'
    case 'D'
    case 'E'
    case 'F'
        r = 2
        break
    case 'a'
    case 'b'
    case 'c'
    case 'd'
    case 'e'
    case 'f'
        r = 3
        break
    case ' '
        r = 4
        break
    case 253
    case 254
    case 255
        r = 5
    case 0
    case 1
    case 2
        r += 6              ; 5 falls through: 11
        break
    case 'x'
        r = 7
        break
    default
        r = 9
    end
    return r
end

; WORD: two groups with ranges
func word wkind(word w)
    switch w
    case $1000
    case $1001
    case $1002
    case $1003
        return 1
    case $1005
        return 2
    case $10FE
    case $10FF
    case $1100
        return 3                ; $1100 is in another group
    case $2000
    case $2001
    case $2002
        return 4
    end
    return 0
end

; 22 values in one group, too far apart for a table: the branch to the next group is further than
; 127 bytes (it was BNE next, the program could not be assembled)
byte zero
func byte wsparse(word w)
    byte t = 0
    switch w + zero
    case $1000
        t = 1
        t += zero
        t += zero
        break
    case $1007
        t = 2
        t += zero
        t += zero
        break
    case $100E
        t = 3
        t += zero
        t += zero
        break
    case $1015
        t = 4
        t += zero
        t += zero
        break
    case $101C
        t = 5
        t += zero
        t += zero
        break
    case $1023
        t = 6
        t += zero
        t += zero
        break
    case $102A
        t = 7
        t += zero
        t += zero
        break
    case $1031
        t = 8
        t += zero
        t += zero
        break
    case $1038
        t = 9
        t += zero
        t += zero
        break
    case $103F
        t = 10
        t += zero
        t += zero
        break
    case $1046
        t = 11
        t += zero
        t += zero
        break
    case $104D
        t = 12
        t += zero
        t += zero
        break
    case $1054
        t = 13
        t += zero
        t += zero
        break
    case $105B
        t = 14
        t += zero
        t += zero
        break
    case $1062
        t = 15
        t += zero
        t += zero
        break
    case $1069
        t = 16
        t += zero
        t += zero
        break
    case $1070
        t = 17
        t += zero
        t += zero
        break
    case $1077
        t = 18
        t += zero
        t += zero
        break
    case $107E
        t = 19
        t += zero
        t += zero
        break
    case $1085
        t = 20
        t += zero
        t += zero
        break
    case $108C
        t = 21
        t += zero
        t += zero
        break
    case $1093
        t = 22
        t += zero
        t += zero
        break
    case $2000
        t = 30
    end
    return t
end

func byte lsparse(long v)
    byte t = 0
    switch v
    case $12340000
        t = 1
        t += zero
        t += zero
        break
    case $12340009
        t = 2
        t += zero
        t += zero
        break
    case $12340012
        t = 3
        t += zero
        t += zero
        break
    case $1234001B
        t = 4
        t += zero
        t += zero
        break
    case $12340024
        t = 5
        t += zero
        t += zero
        break
    case $1234002D
        t = 6
        t += zero
        t += zero
        break
    case $12340036
        t = 7
        t += zero
        t += zero
        break
    case $1234003F
        t = 8
        t += zero
        t += zero
        break
    case $12340048
        t = 9
        t += zero
        t += zero
        break
    case $12340051
        t = 10
        t += zero
        t += zero
        break
    case $1234005A
        t = 11
        t += zero
        t += zero
        break
    case $12340063
        t = 12
        t += zero
        t += zero
        break
    case $1234006C
        t = 13
        t += zero
        t += zero
        break
    case $12340075
        t = 14
        t += zero
        t += zero
        break
    case $1234007E
        t = 15
        t += zero
        t += zero
        break
    case $12340087
        t = 16
        t += zero
        t += zero
        break
    case $12340090
        t = 17
        t += zero
        t += zero
        break
    case $12340099
        t = 18
        t += zero
        t += zero
        break
    case $123400A2
        t = 19
        t += zero
        t += zero
        break
    case $123400AB
        t = 20
        t += zero
        t += zero
        break
    case $123400B4
        t = 21
        t += zero
        t += zero
        break
    case $123400BD
        t = 22
        t += zero
        t += zero
        break
    case $00000005
        t = 30
    end
    return t
end

proc main()
    for k = 0 to 255
        out[k] = kind(k)
    end
    out[255] = kind(255)
    wout[0] = wkind($0FFF)
    wout[1] = wkind($1000)
    wout[2] = wkind($1003)
    wout[3] = wkind($1004)
    wout[4] = wkind($1005)
    wout[5] = wkind($10FD)
    wout[6] = wkind($10FE)
    wout[7] = wkind($10FF)
    wout[8] = wkind($1100)
    wout[9] = wkind($1101)
    wout[10] = wkind($2002)
    wout[11] = wkind($2003)
    wout[12] = wkind($3001)
    wout[13] = wsparse($1000) + wsparse($1093) * 256
    wout[14] = wsparse($1001) + wsparse($2000) * 256
    wout[15] = lsparse($12340000) + lsparse($123400BD) * 256
    out[0] = lsparse($12340001)
    out[1] = lsparse(5)
end
