; Numbers with limits and leading zeros; % behind an operand is the operator, otherwise it begins a binary number.
byte res[16] @$0600
long big @$0610
long hex @$0614
byte a = 23
byte p = 47
word w = 1234
byte m[2] = {%10, 35}
byte ^ptr

func byte get()
    return %101
end

proc main()
    byte i
    big = 4294967295
    hex = $00FFFFFFFE                   ; zeros do not count
    res[0] = 007
    res[1] = 010                        ; decimal
    res[2] = 00
    res[3] = a%10                       ; 3
    res[4] = a %10
    res[5] = (a)%11                     ; 1
    res[6] = m[1]%10                    ; 5
    res[7] = get()%10                   ; 5
    res[8] = low(w)%100                 ; $D2 = 210: 10
    res[9] = a ^ %10                    ; exclusive or: 21
    res[10] = %1010%%100                ; 10 % 4 = 2
    res[11] = 23%10
    ptr = @p
    res[12] = ptr^ % 10                 ; 7
    res[13] = a + %11
    res[14] = %1 + a%10 * %10           ; 7
    for i = %1 to %101 step %10         ; 1, 3
        res[15] += i
    end
end
