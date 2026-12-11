; SWITCH with the selector evaluated once and kept in A (BYTE) / A-X (WORD) or compared
; from memory / MATH0 (LONG); case values grouped by their high bytes.
; Selectors: variable, fixed address, array element, computed, call, pointer deref, LONG array
; element (Y index), computed LONG; values 0 / 255 / $FFFF / -1; default first / middle /
; none; fall-through; nested switch; switch in a loop with break / continue; a case body
; farther than a branch can reach.
struct SS
    byte f
end
SS st
byte rb[16] @40000
word rw[4] @40016
byte hwreg @40030
byte arr[4] = {7, 255, 0, 3}
long la[3] = {$10000, -1, 5}
word wtab[3] = {$0100, $00FF, $FFFF}

func byte inc(byte x)
    return x + 1
end

; Classify a WORD (register path: several high bytes)
func byte wclass(word w)
    switch w
        case $0000
            return 1
        case $00FF
            return 2
        case $0100
            return 3
        case $0101
            return 4
        case $FFFF
            return 5
        default
            return 9
    end
    return 0
end

; Classify a LONG (memory path, groups by the upper three bytes)
func byte lclass(long l)
    switch l
        case 0
            return 1
        case 5
            return 2
        case $10000
            return 3
        case $10001
            return 4
        case -1
            return 5
    end
    return 9
end

proc main()
    byte b = 255
    byte i = 1
    byte k
    byte n = 0
    word w = $00FF
    word^ p = @wtab[2]
    long l = 5
    hwreg = 2
    ; BYTE variable, values 0 / 255, default first
    switch b
        default
            rb[0] = 9
            break
        case 0
            rb[0] = 1
            break
        case 255
            rb[0] = 2
            break
    end                                 ; 02
    ; fixed-address selector, fall-through into default in the middle
    switch hwreg
        case 1
            rb[1] = 1
        case 2
            rb[1] = rb[1] + 2
        default
            rb[1] = rb[1] + 4
            break
        case 3
            rb[1] = 8
    end                                 ; 06
    ; array element + 1 (computed), no default, no match
    rb[2] = $AA
    switch arr[i] + 1                   ; 255 + 1 = 0
        case 1
            rb[2] = 1
            break
        case 0
            rb[2] = 0
            break
    end                                 ; 00
    ; call selector, nested switch
    switch inc(arr[3])                  ; 4
        case 4
            switch arr[0]
                case 7
                    rb[3] = $47
                    break
                default
                    rb[3] = $40
            end
            break
        default
            rb[3] = $FF
    end                                 ; 47
    ; switch in a loop: break leaves the switch, continue the loop
    for k = 0 to 6
        switch k
            case 1
            case 3
                continue
            case 5
                break
            default
                n += 1
        end
        n += 10
    end
    rb[4] = n                           ; k = 0..5: k=0,2,4: +11; k=5: +10 → 43 = 2B
    ; WORD: single group (memory path) and several groups (register path)
    switch w
        case $00FF
            rb[5] = 1
            break
        case $0010
            rb[5] = 2
    end                                 ; 01
    rb[6] = wclass(0)                   ; 01
    rb[7] = wclass($FF)                 ; 02
    rb[8] = wclass($101)                ; 04
    rb[9] = wclass($FFFF)               ; 05
    rb[10] = wclass($200)               ; 09
    ; pointer dereference and struct field as selectors
    switch p^
        case $FFFF
            rb[11] = 1
    end
    st.f = 4
    switch st.f
        case 4
            rb[11] = rb[11] + 1
    end                                 ; 02
    ; LONG: variable, array element (Y index), computed (MATH0), -1
    rb[12] = lclass(l)                  ; 02
    i = 1
    switch la[i]
        case -1
            rb[13] = 5
            break
        case 5
            rb[13] = 2
    end                                 ; 05
    switch l + $FFFF                    ; $10004
        case $10004
            rb[14] = 4
            break
        case $10003
            rb[14] = 3
    end                                 ; 04
    rb[15] = lclass(la[0]) * 16 + lclass(la[1])     ; $35
    ; far case body (more than a branch can reach)
    switch b
        case 1
            rw[0] = 1
            rw[1] = 2
            rw[2] = 3
            rw[3] = 4
            rw[0] = rw[0] + rw[1] + rw[2] + rw[3]
            rw[1] = rw[0] * 3 + rw[2]
            rw[2] = rw[1] - rw[0] + rw[3]
            rw[3] = rw[2] + rw[1] + rw[0]
            rw[0] = rw[3] / 2 + rw[1] / 3
            rw[1] = rw[0] + rw[1] + rw[2] + rw[3]
            break
        case 255
            rw[0] = $1234
            rw[1] = $5678
    end                                 ; rw[0] = 1234, rw[1] = 5678
end
