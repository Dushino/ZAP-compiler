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
end
