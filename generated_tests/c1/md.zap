; C1 multi-dimensional small arrays
const byte ROWS = 3
const byte COLS = 4
byte m[3][4]
word wm[2][3]
long lm[2][2]
byte cube[2][3][4]
byte bigm[20][20]
const byte tbl[2][3] = { 1, 2, 3, 4, 5, 6 }
byte r[32] @40000

proc main()
    byte i
    byte j
    byte k
    byte s = 0
    for i = 0 to ROWS
        for j = 0 to COLS
            m[i][j] = i * 10 + j            ; computed value, two variable indices
        end
    end
    m[2][3] = $EE                           ; constant indices
    j = 1
    m[1][j] = $55                           ; mixed: const row, variable column
    for i = 0 to 2
        for j = 0 to 3
            wm[i][j] = i * $100 + j         ; word elements, odd stride 3*2
        end
    end
    lm[1][1] = $11223344
    i = 1
    lm[i][0] = $0A0B0C0D
    for i = 0 to 2
        for j = 0 to 3
            for k = 0 to 4
                cube[i][j][k] = i + j + k
            end
        end
    end
    bigm[19][19] = 7                        ; 400 bytes: generic path
    i = 19
    bigm[i][i] = bigm[i][i] + 1

    r[0] = m[0][0]          ; 00
    r[1] = m[1][2]          ; 0C
    r[2] = m[2][3]          ; EE
    r[3] = m[1][1]          ; 55
    i = 2
    j = 1
    r[4] = m[i][j]          ; 15
    r[5] = low(wm[1][2])    ; 02
    r[6] = high(wm[1][2])   ; 01
    r[7] = high(wm[i - 1][j])   ; 01
    r[8] = low(loww(lm[1][1]))  ; 44
    i = 1
    r[9] = high(highw(lm[i][0]))   ; 0A
    r[10] = cube[1][2][3]   ; 06
    i = 1
    j = 2
    k = 1
    r[11] = cube[i][j][k]   ; 04
    r[12] = tbl[1][2]       ; 06
    r[13] = tbl[i][j]       ; 06
    r[14] = bigm[19][19]    ; 08
    for i = 0 to ROWS
        for j = 0 to COLS
            s = s + m[i][j]
        end
    end
    r[15] = s               ; 0+1+2+3 +10+85(55h)+12+13 +20+21+22+238(EEh) = 427 → $AB
end
