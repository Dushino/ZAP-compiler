; large multi-dim arrays (> 256 bytes): generic TMP0 path
long lbig[10][10]
word wbig[12][12]
byte bbig[20][20]
byte r[16] @40000
proc main()
    byte i = 3
    byte j = 7
    lbig[3][7] = $11223344
    r[0] = low(loww(lbig[i][j]))     ; 44
    r[1] = high(highw(lbig[i][j]))   ; 11
    lbig[i][j] = $55667788
    r[2] = low(loww(lbig[3][7]))     ; 88
    r[3] = high(highw(lbig[3][7]))   ; 55
    wbig[i - 1][j] = $ABCD
    r[4] = low(wbig[2][7])           ; CD
    r[5] = high(wbig[i - 1][j])      ; AB
    bbig[i][j + 2] = $5A
    r[6] = bbig[3][9]                ; 5A
    r[7] = bbig[i][j + 2]            ; 5A
end
