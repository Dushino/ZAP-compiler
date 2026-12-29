; Statements for the control flow: if, switch, while, repeat, break, continue (the for loop is in loops.zap).

;; case number-as-a-target  rule: EXPR-4
byte x
proc main()
    5 = x
end
;; error 3:5: Expected identifier or '(' in assignment target

;; case until-without-repeat  rule: WHILE-2
proc main()
    until 1
end
;; error 2:5: Expected END, got keyword 'UNTIL'

;; case missing-end-in-front-of-a-procedure  rule: IF-1, LEX-13
; Reported where the next procedure begins, not as a mistake in an assignment.
byte x
proc f()
    if x
        x = 1
end
proc main()
end
;; error 7:1: Expected END, got keyword 'PROC'

;; case repeat-closed-with-end  rule: WHILE-2
byte x
proc main()
    repeat
        x = 1
    end
end
;; error 5:5: Expected UNTIL, got keyword 'END'

;; case else-without-if  rule: IF-1
proc main()
    else
end
;; error 2:5: Expected END, got keyword 'ELSE'

;; case statement-before-the-first-case  rule: SWITCH-6
byte x
proc main()
    switch x
        x = 1
        case 1
    end
end
;; error 4:9: SWITCH requires CASE or DEFAULT before statements

;; case switch-without-cases  rule: SWITCH-7
; The grammar allows a switch without labels, as C does: the value is evaluated, nothing else happens.
byte calls = 0
func byte next()
    calls += 1
    return calls
end
proc main()
    switch next()
    end
end
;; expect calls = 1

;; case if-else-and-nesting  rule: IF-1
byte a = 0, b = 5
byte r1, r2, r3
proc main()
    r1 = 1
    if a
        r1 = 2
    end
    if b
        r2 = 1
    else
        r2 = 2
    end
    if b
        if a
            r3 = 1
        else
            r3 = 2
        end
    end
end
;; expect r1 = 1, r2 = 1, r3 = 2

;; case elseif-chain-stops-at-the-first-true  rule: IF-2
; The conditions behind the first true one are not evaluated: count() is called twice.
byte calls
byte which
func byte count(byte v)
    calls += 1
    return v
end
proc main()
    calls = 0
    if count(0)
        which = 1
    elseif count(1)
        which = 2
    elseif count(1)
        which = 3
    else
        which = 4
    end
end
;; expect calls = 2, which = 2

;; case struct-as-a-condition  rule: IF-4
struct P
    byte x
end
P one
proc main()
    if one
    end
end
;; error 6:8: Condition must be a value, not a struct

;; case switch-on-every-type  rule: SWITCH-1
byte b = 2
word w = 300
long l = 70000
byte arr[2]
byte ^p = @arr
byte rb, rw, rl, rp
proc main()
    switch b
        case 2
            rb = 1
    end
    switch w
        case 300
            rw = 1
    end
    switch l
        case 70000
            rl = 1
    end
    switch p
        case 0
            rp = 2
        default
            rp = 1
    end
end
;; expect rb = 1, rw = 1, rl = 1, rp = 1

;; case switch-on-an-array-name  rule: SWITCH-1
byte arr[2]
proc main()
    switch arr
        case 1
    end
end
;; error 3:12: SWITCH expression must be a value

;; case switch-on-a-struct  rule: SWITCH-1
struct P
    byte x
end
P one
proc main()
    switch one
        case 1
    end
end
;; error 6:12: SWITCH expression must be a value, not a struct

;; case case-labels-are-constant-expressions  rule: SWITCH-2
const byte K = 3
enum E
    A = 7
end
byte v = 10
byte r
proc main()
    switch v
        case K + 7
            r = 1
            break
        case E.A
            r = 2
    end
end
;; expect r = 1

;; case case-label-with-a-negative-count  rule: SWITCH-2, EXPR-18
byte r
proc main()
    switch r
        case 300 >> -7
            r = 1
    end
end
;; error 4:18: Negative shift count

;; case case-label-with-the-word-of-a-byte  rule: SWITCH-2, FN-4
byte r
proc main()
    switch r
        case loww(7)
            r = 1
    end
end
;; error 4:19: LOWW() requires a LONG argument

;; case case-labels-in-the-width-of-the-whole-expression  rule: SWITCH-2, CONST-13
; 255 / -100 is 1 in 8 bits and 0 in the 32 bits of 70000; the value of the switch is computed in its own width: -5 >> 1 is 125
byte r = 1, s
proc main()
    switch r
        case 255 / -100 + 70000 - 70000
            r = 7
            break
        case 255 / -100
            r = 8
            break
    end
    switch -5 >> 1
        case 125
            s = 1
            break
        default
            s = 2
    end
end
;; expect r = 8, s = 1

;; case case-label-with-a-variable  rule: SWITCH-2
byte v, other
proc main()
    switch v
        case other
    end
end
;; error 4:14: CASE label must be constant

;; case case-label-too-large  rule: SWITCH-2
byte v
proc main()
    switch v
        case 256
    end
end
;; error 4:14: CASE label out of range for BYTE

;; case duplicate-case-labels  rule: SWITCH-3
byte v
proc main()
    switch v
        case 1
        case 2 - 1
    end
end
;; error 5:16: Duplicate CASE label

;; case labels-share-a-body  rule: SWITCH-4
byte v = 2
byte r
proc main()
    switch v
        case 1
        case 2
        case 3
            r = 5
    end
end
;; expect r = 5

;; case fall-through-without-break  rule: SWITCH-5
byte v = 1
byte r
proc main()
    r = 0
    switch v
        case 1
            r += 1
        case 9
            r += 10
            break
        case 2
            r += 100
    end
end
;; expect r = 11

;; case default-when-nothing-matches  rule: SWITCH-6
byte v = 7
byte r1, r2
proc main()
    switch v
        case 1
            r1 = 1
        default
            r1 = 2
    end
    r2 = 3
    switch v
        case 1
            r2 = 4
    end
end
;; expect r1 = 2, r2 = 3

;; case two-defaults  rule: SWITCH-6
byte v
proc main()
    switch v
        default
        default
    end
end
;; error 3:5: Duplicate DEFAULT in SWITCH

;; case switch-expression-evaluated-once  rule: SWITCH-8
byte v = 1
byte r
proc main()
    r = 0
    switch v
        case 1
            v = 2
            r += 1
        case 2
            r += 10
    end
end
;; expect r = 11, v = 2

;; case continue-inside-a-switch  rule: SWITCH-9
; continue belongs to the loop: the rest of the pass is skipped (the bound 4 is not included, FOR-1).
byte i, sum
proc main()
    sum = 0
    for i = 1 to 4
        switch i
            case 2
                continue
        end
        sum += i
    end
end
;; expect sum = 4

;; case byte-ranges-and-single-values  rule: SWITCH-4
; Three and more values of one case in a row are tested as one range, beside single values.
byte i
word s1, s2, s3, s4, sd
proc main()
    s1 = 0
    s2 = 0
    s3 = 0
    s4 = 0
    sd = 0
    for i = 0 to 40
        switch i
            case 0
            case 1
            case 2
                s1 += i
                break
            case 5
            case 6
            case 7
            case 8
                s2 += i
                break
            case 20
                s3 += i
                break
            case 30
            case 31
            case 32
                s4 += i
                break
            default
                sd += i
        end
    end
end
;; expect s1 = 3, s2 = 26, s3 = 20, s4 = 93, sd = 638

;; case byte-ranges-in-any-order  rule: SWITCH-4
byte i
word sa, sb, sd
proc main()
    sa = 0
    sb = 0
    sd = 0
    for i = 0 to 60
        switch i
            case 10
            case 11
            case 12
                sa += i
                break
            case 44
            case 40
            case 42
            case 41
            case 43
                sb += i
                break
            default
                sd += i
        end
    end
end
;; expect sa = 33, sb = 210, sd = 1527

;; case neighbouring-values-of-other-cases  rule: SWITCH-4
byte i
word r
proc main()
    r = 0
    for i = 0 to 12
        switch i
            case 1
            case 2
                r += 1
                break
            case 3
            case 4
            case 5
                r += 10
                break
            case 6
                r += 100
                break
            case 7
            case 8
            case 9
                r += 1000
        end
    end
end
;; expect r = 3132

;; case fall-through-into-the-last-case  rule: SWITCH-5
byte i
word r
proc main()
    r = 0
    for i = 0 to 4
        switch i
            case 1
                r += 1
            case 2
                r += 10
                break
        end
    end
end
;; expect r = 21

;; case default-falls-into-a-case  rule: SWITCH-6
byte i
word r
proc main()
    r = 0
    for i = 0 to 5
        switch i
            case 1
                r += 1
                break
            default
                r += 10
            case 3
                r += 100
        end
    end
end
;; expect r = 431

;; case table-of-close-values  rule: SWITCH-4
; Fourteen values close together: a table of addresses on both processors; gaps and values outside go to default.
byte i
word r, d
proc main()
    r = 0
    d = 0
    for i = 0 to 25
        switch i
            case 3
                r += 1
                break
            case 4
                r += 2
                break
            case 5
            case 6
                r += 4
                break
            case 7
                r += 8
                break
            case 9
                r += 16
                break
            case 10
                r += 32
                break
            case 11
                r += 64
                break
            case 13
                r += 128
                break
            case 14
                r += 256
                break
            case 15
                r += 512
                break
            case 17
                r += 1024
                break
            case 18
                r += 2048
            case 19
                r += 4096
                break
            default
                d += i
        end
    end
end
;; expect r = 12291, d = 149
;; code main =1 \bJMP \(

;; case close-values-from-zero  rule: SWITCH-4
; Nine values from 0: a table on the 65C02, a chain on the 6502.
byte i
word r, d
proc main()
    r = 0
    d = 0
    for i = 0 to 13
        switch i
            case 0
                r += 1
                break
            case 1
                r += 2
                break
            case 2
                r += 4
                break
            case 3
                r += 8
                break
            case 4
                r += 16
                break
            case 6
                r += 32
                break
            case 7
                r += 64
                break
            case 8
                r += 128
                break
            case 9
                r += 256
                break
            default
                d += i
        end
    end
end
;; expect r = 511, d = 38

;; case word-values-in-several-pages  rule: SWITCH-1
word tests[11] = {5, 300, 301, 302, 303, 515, 1000, $FFFF, 261, 44, $FF05}
word w
byte k
word r, d
proc main()
    r = 0
    d = 0
    for k = 0 to 11
        w = tests[k]
        switch w
            case 5
                r += 1
                break
            case 300
            case 301
            case 302
                r += 2
                break
            case 515
                r += 4
                break
            case 1000
                r += 8
                break
            case -1
                r += 16
                break
            case 44
                r += 32
                break
            default
                d += 1
        end
    end
end
;; expect r = 67, d = 3

;; case word-values-in-one-page  rule: SWITCH-1
; All values with the same high byte: the selector is compared in its memory (element, variable, behind a pointer).
word tests[6] = {$0310, $0311, $0410, $0210, $0312, $0300}
word w
word ^pw = @w
byte k
word r, q, z
proc main()
    r = 0
    q = 0
    z = 0
    for k = 0 to 6
        switch tests[k]
            case $0310
                r += 1
                break
            case $0312
                r += 10
                break
            case $0300
                r += 100
        end
        w = tests[k]
        switch w
            case $0410
                q += 1
                break
            case $0400
                q += 10
        end
        switch pw^
            case $0210
                z += 1
                break
            case $0211
                z += 10
        end
    end
end
;; expect r = 111, q = 1, z = 1

;; case long-values  rule: SWITCH-1
long tests[7] = {5, $10005, $1000005, $1010005, -1, $FFFFFF05, 70000}
long l
byte k
word r, q
proc main()
    r = 0
    q = 0
    for k = 0 to 7
        l = tests[k]
        switch l
            case 5
                r += 1
                break
            case $10005
                r += 2
                break
            case $1000005
                r += 4
                break
            case -1
                r += 8
                break
            case 70000
                r += 16
                break
        end
        switch l + 1
            case 6
                q += 1
                break
            case 0
                q += 2
                break
            case $1010006
                q += 4
                break
        end
        switch tests[k]
            case $FFFFFF05
                q += 8
                break
            case $1010005
                q += 16
        end
    end
end
;; expect r = 31, q = 31

;; case pointer-values  rule: SWITCH-1
const byte ^SCREEN = $0400
byte ^p
byte r
proc main()
    r = 0
    p = SCREEN
    switch p
        case $0400
            r += 1
        case 0
            r += 10
            break
        case $0500
            r += 100
    end
end
;; expect r = 11

;; case negative-labels  rule: SWITCH-2
; A negative label has the bits of its value in the width of the expression.
byte b = 255, c = 128
word w = $FFFE
long l = $FFFFFFFF
byte r
proc main()
    r = 0
    switch b
        case -1
            r += 1
    end
    switch c
        case -128
            r += 2
    end
    switch w
        case -2
            r += 4
    end
    switch l
        case -1
            r += 8
    end
end
;; expect r = 15

;; case switch-with-only-default  rule: SWITCH-6
byte b = 1
word w = 2
long l = 3
byte r
proc main()
    r = 0
    switch b
        default
            r += 1
    end
    switch w
        default
            r += 10
    end
    switch l
        default
            r += 100
    end
end
;; expect r = 111

;; case long-chain-of-word-values  rule: SWITCH-1
; Twenty values of one page that are not close: a chain of more than 127 bytes behind the test of the page; the values between
; them go to default.
word w
word r, d
proc main()
    r = 0
    d = 0
    for w = $01F0 to $0310
        switch w
            case $0200
            case $0207
            case $020E
            case $0215
            case $021C
            case $0223
            case $022A
            case $0231
            case $0238
            case $023F
            case $0246
            case $024D
            case $0254
            case $025B
            case $0262
            case $0269
            case $0270
            case $0277
            case $027E
            case $0285
                r += 1
                break
            case $0305
                r += 100
                break
            default
                d += 1
        end
    end
end
;; expect r = 120, d = 267

;; case table-of-close-values-in-a-page  rule: SWITCH-4
word w
word r, d
proc main()
    r = 0
    d = 0
    for w = $04FE to $0512
        switch w
            case $0501
                r += 1
                break
            case $0502
                r += 2
                break
            case $0503
                r += 4
                break
            case $0504
                r += 8
                break
            case $0505
                r += 16
                break
            case $0506
                r += 32
                break
            case $0507
                r += 64
                break
            case $0508
                r += 128
                break
            case $0509
                r += 256
                break
            case $050A
                r += 512
                break
            case $050B
                r += 1024
                break
            case $050C
                r += 2048
                break
            case $050D
                r += 4096
                break
            case $050E
                r += 8192
                break
            case $04FF
                d += 100
                break
            default
                d += 1
        end
    end
end
;; expect r = 16383, d = 105
;; code main =1 \bJMP \(

;; case return-from-a-switch  rule: SWITCH-4
func byte kind(byte v)
    switch v
        case 1
            return 10
        case 2
        case 3
        case 4
            return 20
        default
            return 30
    end
    return 0
end
byte r
proc main()
    r = kind(1) + kind(3) + kind(9) + kind(4)
end
;; expect r = 80

;; case one-range-of-values  rule: SWITCH-4
; The only test is a range; the carry of an addition in front of it must not matter.
byte v, one = 1, s
byte r
proc main()
    r = 0
    for v = 9 to 14
        s = v + one
        switch v
            case 10
            case 11
            case 12
                r += v
                break
            default
                r += 100
        end
    end
end
;; expect r = 233

;; case one-range-from-zero  rule: SWITCH-4
byte v, r
proc main()
    r = 0
    for v = 0 to 5
        switch v
            case 0
            case 1
            case 2
                r += 1
                break
            default
                r += 10
        end
    end
end
;; expect r = 23

;; case element-as-the-selector  rule: SWITCH-1, SWITCH-5
byte codes[6] = {5, 1, 2, 3, 7, 4}
byte k, r
proc main()
    r = 0
    for k = 0 to 6
        switch codes[k]
            case 5
                r += 1
                break
            case 1
            case 2
            case 3
                r += 10
        end
    end
end
;; expect r = 31

;; case the-last-case-without-break  rule: SWITCH-5
byte v, r
proc main()
    r = 0
    for v = 0 to 5
        switch v
            case 1
                r += 1
                break
            case 2
                r += 10
                break
            case 3
                r += 100
        end
    end
end
;; expect r = 111

;; case an-empty-last-case  rule: SWITCH-4
byte v, r
proc main()
    r = 0
    for v = 0 to 4
        switch v
            case 1
                r += 1
                break
            case 2
        end
    end
end
;; expect r = 1

;; case break-behind-a-switch  rule: WHILE-3
; A switch inside of a loop: a break inside of it leaves the switch, a break behind it the loop.
byte i, r
proc main()
    r = 0
    for i = 0 to 10
        switch i
            case 3
                r += 1
                break
        end
        if i == 5
            break
        end
    end
end
;; expect r = 1, i = 5

;; case fourteen-values-over-21-places  rule: SWITCH-4
byte v
word r
proc main()
    r = 0
    for v = 0 to 23
        switch v
            case 0
            case 3
            case 6
            case 9
            case 12
            case 15
            case 18
                r += 1
                break
            case 1
            case 4
            case 7
            case 10
            case 13
            case 16
            case 20
                r += 10
                break
            default
                r += 100
        end
    end
end
;; expect r = 977

;; case constant-selector  rule: SWITCH-1
const long BIG = 70000
const word MID = $0310
byte r
proc main()
    r = 0
    switch BIG
        case 70000
            r += 1
            break
        case 5
            r += 2
    end
    switch MID
        case $0310
            r += 10
            break
        case $0311
            r += 20
    end
end
;; expect r = 11

;; case table-of-128-values  rule: SWITCH-4
; 128 values from 0 to 127 in two alternating cases: a table, its index still fits into a byte when doubled.
byte v
word r
proc main()
    r = 0
    for v = 0 to 131
        switch v
            case 0
                r += 1
                break
            case 1
            case 3
            case 5
            case 7
            case 9
            case 11
            case 13
            case 15
            case 17
            case 19
            case 21
            case 23
            case 25
            case 27
            case 29
            case 31
            case 33
            case 35
            case 37
            case 39
            case 41
            case 43
            case 45
            case 47
            case 49
            case 51
            case 53
            case 55
            case 57
            case 59
            case 61
            case 63
            case 65
            case 67
            case 69
            case 71
            case 73
            case 75
            case 77
            case 79
            case 81
            case 83
            case 85
            case 87
            case 89
            case 91
            case 93
            case 95
            case 97
            case 99
            case 101
            case 103
            case 105
            case 107
            case 109
            case 111
            case 113
            case 115
            case 117
            case 119
            case 121
            case 123
            case 125
            case 127
                r += 2
                break
            case 2
            case 4
            case 6
            case 8
            case 10
            case 12
            case 14
            case 16
            case 18
            case 20
            case 22
            case 24
            case 26
            case 28
            case 30
            case 32
            case 34
            case 36
            case 38
            case 40
            case 42
            case 44
            case 46
            case 48
            case 50
            case 52
            case 54
            case 56
            case 58
            case 60
            case 62
            case 64
            case 66
            case 68
            case 70
            case 72
            case 74
            case 76
            case 78
            case 80
            case 82
            case 84
            case 86
            case 88
            case 90
            case 92
            case 94
            case 96
            case 98
            case 100
            case 102
            case 104
            case 106
            case 108
            case 110
            case 112
            case 114
            case 116
            case 118
            case 120
            case 122
            case 124
            case 126
                r += 4
                break
            default
                r += 16
        end
    end
end
;; expect r = 429

;; case values-over-129-places  rule: SWITCH-4
; From 0 to 128 the doubled index does not fit into a byte any more: no table, 128 must not land on the case of 0.
byte v
word r
proc main()
    r = 0
    for v = 0 to 131
        switch v
            case 0
                r += 1
                break
            case 1
            case 3
            case 5
            case 7
            case 9
            case 11
            case 13
            case 15
            case 17
            case 19
            case 21
            case 23
            case 25
            case 27
            case 29
            case 31
            case 33
            case 35
            case 37
            case 39
            case 41
            case 43
            case 45
            case 47
            case 49
            case 51
            case 53
            case 55
            case 57
            case 59
            case 61
            case 63
            case 65
            case 67
            case 69
            case 71
            case 73
            case 75
            case 77
            case 79
            case 81
            case 83
            case 85
            case 87
            case 89
            case 91
            case 93
            case 95
            case 97
            case 99
            case 101
            case 103
            case 105
            case 107
            case 109
            case 111
            case 113
            case 115
            case 117
            case 119
            case 121
            case 123
            case 125
                r += 2
                break
            case 2
            case 4
            case 6
            case 8
            case 10
            case 12
            case 14
            case 16
            case 18
            case 20
            case 22
            case 24
            case 26
            case 28
            case 30
            case 32
            case 34
            case 36
            case 38
            case 40
            case 42
            case 44
            case 46
            case 48
            case 50
            case 52
            case 54
            case 56
            case 58
            case 60
            case 62
            case 64
            case 66
            case 68
            case 70
            case 72
            case 74
            case 76
            case 78
            case 80
            case 82
            case 84
            case 86
            case 88
            case 90
            case 92
            case 94
            case 96
            case 98
            case 100
            case 102
            case 104
            case 106
            case 108
            case 110
            case 112
            case 114
            case 116
            case 118
            case 120
            case 122
            case 124
            case 126
                r += 4
                break
            case 128
                r += 8
                break
            default
                r += 16
        end
    end
end
;; expect r = 435

;; case while-tests-first  rule: WHILE-1
byte n = 0, passes = 0, never = 0
proc main()
    while n < 3
        n += 1
        passes += 1
    end
    while n < 3
        never += 1
    end
end
;; expect n = 3, passes = 3, never = 0

;; case repeat-runs-at-least-once  rule: WHILE-2
byte n = 5, passes = 0
proc main()
    repeat
        passes += 1
        n += 1
    until n > 2
end
;; expect passes = 1, n = 6

;; case while-with-a-constant-condition  rule: WHILE-1, WHILE-3, WHILE-4
; A false constant (also a named one or an expression): the body never runs and has no code. A true one (also a
; named constant): only break ends it, continue goes to the next pass.
const byte FOREVER = 1, NEVER = 0
byte n, m, k, s
proc main()
    n = 0
    while 0
        n = 99
    end
    while NEVER
        n = 98
    end
    while 2 - 2
        n = 97
    end
    m = 0
    while FOREVER
        m += 3
        if m > 10
            break
        end
    end
    k = 0
    s = 0
    while 1
        k += 1
        if k > 6
            break
        end
        if k & 1
            continue
        end
        s += k
    end
end
;; expect n = 0, m = 12, k = 7, s = 12
;; code main =0 #\$6[123]

;; case repeat-with-a-constant-condition  rule: WHILE-2, WHILE-4
; until 1: one pass; until 0: only break ends it, continue goes to the next pass.
byte n, t, u
proc main()
    n = 0
    repeat
        n += 5
    until 1
    t = 0
    u = 0
    repeat
        t += 1
        if t >= 9
            break
        end
        if t < 5
            continue
        end
        u += t
    until 0
end
;; expect n = 5, t = 9, u = 26

;; case break-leaves-the-innermost-loop  rule: WHILE-3
byte i, j, count
proc main()
    count = 0
    for i = 1 to 3
        for j = 1 to 10
            if j == 2
                break
            end
            count += 1
        end
    end
end
;; expect count = 2

;; case continue-in-every-loop  rule: WHILE-4
; In while and repeat the condition is tested next, in for the step comes first.
byte n, w_sum, r_sum, f_sum, i
proc main()
    n = 0
    w_sum = 0
    while n < 5
        n += 1
        if n == 3
            continue
        end
        w_sum += n
    end
    n = 0
    r_sum = 0
    repeat
        n += 1
        if n == 3
            continue
        end
        r_sum += n
    until n >= 5
    f_sum = 0
    for i = 1 to 5
        if i == 3
            continue
        end
        f_sum += i
    end
end
;; expect w_sum = 12, r_sum = 12, f_sum = 7

;; case break-and-continue-after-an-inner-loop  rule: WHILE-3, WHILE-4
; The inner loop has ended: break and continue behind it belong to the loop or the switch around it.
byte i, j, k, n, m, a, b, c, d, e
proc main()
    a = 0
    for i = 1 to 6
        for j = 1 to 3
            a += 1
        end
        if i == 3
            break
        end
        a += 10
    end
    b = 0
    n = 0
    while n < 6
        n += 1
        j = 0
        while j < 2
            j += 1
            b += 1
        end
        if n == 2
            continue
        end
        if n == 4
            break
        end
        b += 10
    end
    c = 0
    m = 0
    repeat
        m += 1
        j = 0
        repeat
            j += 1
            c += 1
        until j == 2
        if m == 1
            continue
        end
        if m == 3
            break
        end
        c += 10
    until m == 9
    d = 0
    for k = 1 to 5
        j = 0
        while j < 3
            j += 1
            d += 1
        end
        if k & 1
            continue
        end
        d += 100
    end
    e = 0
    for i = 1 to 4
        switch i
            case 2
                for j = 1 to 4
                    e += 1
                end
                break
            case 3
                j = 0
                repeat
                    j += 1
                    e += 1
                until j == 2
                continue
            default
                e += 10
        end
        e += 100
    end
end
;; expect a = 26, b = 28, c = 16, d = 212, e = 215, n = 4, m = 3, k = 5, i = 4, j = 2

;; case break-outside-of-a-loop  rule: WHILE-5
proc main()
    break
end
;; error 2:5: BREAK outside of loop or switch

;; case continue-outside-of-a-loop  rule: WHILE-5
byte v
proc main()
    switch v
        case 1
            continue
    end
end
;; error 5:13: CONTINUE outside of loop

;; case target-evaluated-once  rule: ASSIGN-2
byte a[3] = {1, 1, 1}
byte calls
func byte where()
    calls += 1
    return 1
end
proc main()
    calls = 0
    a[where()] += 5
end
;; expect calls = 1, a = {1, 6, 1}

;; case same-element-when-the-index-changes  rule: ASSIGN-3
byte a[3] = {10, 20, 30}
byte i = 0
func byte bump()
    i = 2
    return 1
end
proc main()
    a[i] += bump()
end
;; expect a = {11, 20, 30}, i = 2

;; case element-of-a-pointer-that-the-value-moves  rule: ASSIGN-3
; p[1] += g(): the element is chosen before g moves the pointer, as for p^ += g()
byte a[4] = {10, 20, 30, 40}
byte ^p = @a
func byte g()
    p += 2
    return 5
end
proc main()
    p[1] += g()
end
;; expect a = {10, 25, 30, 40}

;; case same-element-when-the-value-changes-the-index-through-a-pointer  rule: ASSIGN-3
; g() changes the local k through a pointer: the element is the one of k before the call
byte a[4] = {0, 0, 0, 0}
byte ^pk
func byte g()
    pk^ = 2
    return 1
end
proc main()
    byte k = 0
    pk = @k
    a[k] += g()
end
;; expect a = {1, 0, 0, 0}

;; case volatile-index-of-a-compound-assignment-is-read-once  rule: ASSIGN-2, VOL-6
; a volatile variable, the data behind a volatile pointer and behind a moved volatile pointer in the index (also on the right
; side of the sum): each is read once
volatile byte v = 1
volatile byte ^vp
byte b = 2
byte k = 0
byte a[4] = {0, 0, 0, 0}
proc main()
    vp = @b
    a[v] += 1
    a[vp^] += 1
    a[(vp + k)^] += 1
    a[(k + vp)^] += 1
end
;; expect a = {0, 1, 3, 0}
;; code main =1 \bLDA _V$
;; code main =3 \(_VP\)

;; case size-in-the-index-of-a-compound-assignment  rule: ASSIGN-2, STRUCT-2
; sizeof(Pt) is a constant: nothing is stored for it
struct Pt
    byte x
    byte y
end
byte a[4] = {0, 0, 0, 0}
func byte g()
    return 1
end
proc main()
    a[sizeof(Pt)] += g()
end
;; expect a = {0, 0, 1, 0}

;; case targets-without-a-stored-part  rule: ASSIGN-2, ASSIGN-1
; nothing of these targets can change: an enum member, && without a call, a row, an array field, a constant with an #asm function,
; an element without a call
enum Color
    RED, GREEN, BLUE
end
const byte K = 1
struct Box
    byte n
    byte a[3]
end
Box bx
byte m[2][3]
byte a[4] = {0, 0, 0, 0}
byte b1 = 1, b2 = 1
byte j = 2
byte r1, r2
func byte g()
    return 1
end
func byte fa() #asm
    lda #1
    rts
end
proc main()
    bx.a[2] = 0
    m[1][2] = 0
    a[Color.BLUE] += g()
    a[b1 && b2] += 1
    m[1][j] += g()
    bx.a[j] += g()
    a[K] += fa()
    a[a[3]] += 1
    r1 = m[1][2]
    r2 = bx.a[2]
end
;; expect a = {1, 2, 1, 0}, r1 = 1, r2 = 1

;; case plain-assignment-with-a-call-in-the-index  rule: ASSIGN-1, EXPR-24
; only a compound assignment reads its target: a[f()] = b + 1 stores b + 1
byte a[4] = {5, 5, 5, 5}
byte b = 1
byte calls = 0
func byte f()
    calls += 1
    return 2
end
proc main()
    a[f()] = b + 1
end
;; expect a = {5, 5, 2, 5}, calls = 1

;; case data-behind-a-pointer-that-the-value-moves  rule: ASSIGN-3
; p^ += g(): the data is the one before g moves the pointer
byte a[4] = {10, 20, 30, 40}
byte ^p = @a
func byte g()
    p += 2
    return 5
end
proc main()
    p^ += g()
end
;; expect a = {15, 20, 30, 40}

;; case targets-that-the-value-changes  rule: ASSIGN-3
; the value changes an element of an array of pointers, an element in the index and another element of the target array:
; the target is the one before the call
byte a[4] = {10, 20, 30, 40}
byte b[2] = {1, 2}
byte ^ptrs[2]
func byte g1()
    ptrs[0] = @a[3]
    return 5
end
func byte g2()
    b[0] = 3
    return 5
end
func byte g3()
    a[2] = 7
    return 5
end
proc main()
    ptrs[0] = @a[0]
    ptrs[0]^ += g1()
    a[b[0]] += g2()
    a[1] += g3()
end
;; expect a = {15, 30, 7, 40}

;; case sum-with-a-call-in-the-index-of-a-compound-assignment  rule: ASSIGN-2, EXPR-5
; only the call is stored: the index f(200) + 100 is computed in 16 bits
byte big[310]
byte calls = 0
byte r300, r44
func byte f(byte x)
    calls += 1
    return x
end
proc main()
    big[300] = 1
    big[44] = 9
    big[f(200) + 100] += 1
    r300 = big[300]
    r44 = big[44]
end
;; expect calls = 1, r300 = 2, r44 = 9

;; case pointer-from-a-function-in-the-index  rule: ASSIGN-2
; getp() is called once
byte a[4] = {0, 0, 0, 0}
byte two = 2
byte calls = 0
func byte ^getp()
    calls += 1
    return @two
end
proc main()
    a[getp()^] += 1
end
;; expect a = {0, 0, 1, 0}, calls = 1

;; case part-of-a-variable-that-the-value-changes  rule: ASSIGN-3
; a[low(w)] += g(): the element of w before g changes it
byte a[4] = {0, 0, 0, 0}
word w = $0101
func byte g()
    w = $0203
    return 5
end
proc main()
    a[low(w)] += g()
end
;; expect a = {0, 5, 0, 0}

;; case volatile-pointer-of-an-element-stays  rule: ASSIGN-2, VOL-7
; vps[k]^ += 1: the pointer is not copied into a hidden one, the data behind it stays volatile
volatile byte ^vps[2]
byte b = 3
byte k = 0
proc main()
    vps[0] = @b
    vps[k]^ += 1
end
;; expect b = 4
;; code main =2 \(_VPS,X\)

;; case targets-with-calls-in-compound-assignments  rule: ASSIGN-2, ASSIGN-3, VOL-6
; the target is evaluated once: calls in the index, behind a moved pointer, in a pointer field, a long index, a static index,
; an index at a fixed address, an index that the value changes only in its high word (from the older test 366, without the
; order that the language leaves open)
struct Node
    word w
    byte ^p
end
byte a[10] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0}
byte b[4] = {10, 20, 30, 40}
Node nodes[3]
Node ^np
long li = 2
byte seed @ $9CF0
byte calls = 0
word w1
func byte f(byte x)
    calls += 1
    return x
end
func byte move(byte x)
    li += 1
    return x
end
func byte far(byte x)
    li += $10000
    return x
end
proc locals()
    static byte s = 6
    a[s] += move(2)
end
proc main()
    nodes[0].w = 100
    nodes[1].w = 200
    nodes[0].p = @b
    np = @nodes[0]
    seed = 4
    a[f(0) && f(1)] += 3
    a[!f(0)] += 3
    (np + f(1))^.w += 6
    nodes[f(0)].p[f(1)] += 5
    a[loww(li)] += far(8)
    locals()
    a[seed] += 1
    w1 = nodes[1].w
end
;; expect a = {3, 3, 8, 0, 1, 0, 2, 0, 0, 0}, b = {10, 25, 30, 40}, w1 = 206, li = 65539, calls = 5
;; writes $9CF0

;; case pointer-compound-assignment  rule: ASSIGN-4
word wa[4] = {1, 2, 3, 4}
word ^p = @wa
word first, third
proc main()
    p += 2
    third = p^
    p -= 2
    first = p^
end
;; expect third = 3, first = 1

;; case address-added-to-a-word  rule: ASSIGN-1, PTR-6
; `w += arr` is `w = w + arr`: the address of the array moved by w elements
word arr[4]
word w = 3, v = 3, base, dw, dv
proc main()
    base = @arr
    w += arr
    v = v + arr
    dw = w - base
    dv = v - base
end
;; expect dw = 6, dv = 6

;; case address-added-to-a-byte  rule: ASSIGN-1, TYPE-9
byte img[4]
byte b = 1
proc main()
    b += img
end
;; error 4:5: An address does not fit into a BYTE, use LOW() or HIGH()

;; case pointer-times-assigned  rule: ASSIGN-4
byte ^p
proc main()
    p *= 2
end
;; error 3:5: Invalid pointer arithmetic

;; case pointer-minus-assigned-a-pointer  rule: ASSIGN-4
; The distance of two pointers is a number; `p = p - q` assigns it.
byte ^p
byte ^q
proc main()
    p -= q
end
;; error 5:10: A pointer can only be moved by a number, not by a pointer

;; case break-in-a-routine-nobody-calls  rule: WHILE-5
; Routines that nobody calls are checked, too.
proc unused()
    break
end
proc main()
end
;; error 3:5: BREAK outside of loop or switch

;; case error-inside-a-while-body  rule: WHILE-1
byte n = 3
proc main()
    while n
        n -= nothing
    end
end
;; error 4:14: Undefined variable 'NOTHING'

;; case error-inside-a-for-body  rule: FOR-1
byte i
proc main()
    for i = 0 to 3
        i = nothing
    end
end
;; error 4:13: Undefined variable 'NOTHING'

;; case continue-in-the-body-of-a-routine  rule: WHILE-5
proc main()
    continue
end
;; error 2:5: CONTINUE outside of loop

;; case struct-as-a-while-condition  rule: WHILE-1
struct P
    byte x
end
P s = {1}
proc main()
    while s
    end
end
;; error 6:11: Condition must be a value, not a struct

;; case pointer-to-a-struct-as-a-switch-selector  rule: SWITCH-1
struct Pt
    byte x
end
Pt s = {1}
Pt ^p
byte r = 0
proc main()
    p = 0
    switch p
        case 0
            r = 1
            break
        default
            r = 2
    end
    p = @s
    switch p
        case 0
            r += 10
            break
        default
            r += 20
    end
end
;; expect r = 21

;; case constant-conditions  rule: IF-3, WHILE-1, WHILE-2
; conditions that are constants, also with more than 16 bits; a loop with a true constant left by break (from the older test 314)
word r[6]
proc main()
    byte i
    r[0] = 1
    if 0
        r[0] = 2
    end
    r[1] = 0
    if $10000
        r[1] = 5
    end
    r[2] = 0
    while $20000
        r[2] += 1
        if r[2] == 4
            break
        end
    end
    r[3] = 0
    for i = 0 to 5
        repeat
            r[3] += 1
        until 1
    end
    r[4] = 0
    if !0
        r[4] = 7
    end
    r[5] = 9
end
;; expect r = {1, 5, 4, 5, 7, 9}

;; case call-in-an-empty-if-at-the-end-of-a-routine  rule: IF-1, EXPR-24
; the condition is evaluated also when the body is empty; the call is the last thing that the routine does (from the older
; test 305)
byte calls = 0
func byte count()
    calls += 1
    return 0
end
proc tail()
    if count() != 0
    end
end
proc main()
    tail()
    tail()
end
;; expect calls = 2

;; case repeat-without-until  rule: WHILE-2
;; noeol
;; error 7:13: Expected UNTIL, got end of file
; from the older test repeat-no-until-error: the file ends in the body (without a line end, so that its end is fixed)
proc main()
  byte x = 0
  repeat
    x = x + 1

;; case compound-assignments-of-locals  rule: ASSIGN-1, ASSIGN-4
; -= and <<= of a local long, += of a local pointer into a local array (from the older test 140)
byte r[3]
long rl
proc main()
    byte b = 10
    long l = 65536
    byte arr[4] = {1, 2, 3, 4}
    byte ^ptr
    r[0] = 0
    if b == 12
        r[0] = 1
    end
    l -= 1
    l <<= 1
    r[1] = 0
    if l == 131070
        r[1] = 1
    end
    ptr = @arr
    ptr += 2
    r[2] = ptr^
    rl = l
end
;; expect r = {0, 1, 3}, rl = 131070

;; case conditions-as-jumps  rule: EXPR-22, IF-1, WHILE-1
; && stops at the first false part, ! of an ||, a chain of 17 alternatives, && in a loop condition, truth values as results
; (from the older test 258)
byte ga[4] = {0, 0, 0, 1}
byte order[4]
byte n
byte r[6]
word rw
func byte t(byte v)
    order[n] = v
    n += 1
    return v
end
func byte isbig(word w)
    return w > 1000 && w < 5000
end
func word wb(byte a, byte b)
    return a < b || a == 7
end
proc main()
    byte a = 5
    byte b = 0
    byte k
    byte i
    n = 0
    r[0] = 0
    if t(0) && t(1)
        r[0] = 1
    end
    r[1] = 0
    if !(a == 4 || b == 1)
        r[1] = 1
    end
    k = 17
    r[2] = 0
    if k == 1 || k == 2 || k == 3 || k == 4 || k == 5 || k == 6 || k == 7 || k == 8 || k == 9 || k == 10 || k == 11 || k == 12 || k == 13 || k == 14 || k == 15 || k == 16 || k == 17
        r[2] = 1
    end
    i = 0
    while i < 10 && ga[i & 3] == 0
        i += 1
    end
    r[3] = i
    r[4] = isbig(3000)
    r[5] = isbig(200)
    rw = wb(7, 3)
end
;; expect r = {0, 1, 1, 3, 1, 0}, n = 1, rw = 1, order = {byte 0, ...}

;; case stores-that-change-nothing-in-loops  rule: WHILE-1, ASSIGN-1
; the same value stored again in a loop, a store in a branch, a condition of two parts (from the older test 341)
word g = 0
word r10, wfinal
proc twice(byte ^q, word n)
    g += n
end
proc in_loops()
    byte i = 0
    word w
    w = 7
    while i < 3
        w = 7
        g += w
        i += 1
    end
    while i <= 9
        if i > 4
            w = 8
        end
        i += 1
    end
    r10 = w
    i = 255
    while i > 0 && w <= 300
        w += 50
    end
    wfinal = w
end
proc main()
    byte b = 0
    twice(@b, 5)
    in_loops()
end
;; expect g = 26, r10 = 8, wfinal = 308

;; case while-loops-with-calls-and-alternatives  rule: WHILE-1, EXPR-22
; (from the older test 340)
word n1, n2, w0
byte n3
func byte less(word x, word y)
    return x < y
end
proc evaluations()
    word i = 0
    while less(i, 5)
        i += 1
    end
    n1 = i
    while i == 2 || less(i, 6)
        i += 1
    end
    n2 = i
end
proc jumps()
    byte i = 0
    n3 = 0
    while i < 10
        if i == 3 || i == 7
            n3 += 1
        end
        i += 1
    end
end
proc long_body(byte n)
    word w = 3
    while w
        w -= 1
    end
    w0 = w
end
proc main()
    evaluations()
    jumps()
    long_body(1)
end
;; expect n1 = 5, n2 = 6, n3 = 2, w0 = 0

;; case compound-assignment-in-a-case-of-a-switch  rule: ASSIGN-2, SWITCH-4
; the target of a compound assignment in a case is evaluated once, too
byte a[4] = {0, 0, 0, 0}
byte calls = 0
byte k = 1
func byte f()
    calls += 1
    return 2
end
proc main()
    switch k
        case 1
            a[f()] += 5
    end
end
;; expect a = {0, 0, 5, 0}, calls = 1

;; case value-of-a-switch-with-a-declared-type  rule: SWITCH-2, EXPR-8
; K, the member and sizeof() are words with a small value: -1 is $FFFF, another label than 255, and 300 fits
const word K = 7
enum word Size
    SMALL = 7
end
struct Seven
    byte a[7]
end
byte r, s, t
proc main()
    r = 0 s = 0 t = 0
    switch K
        case 255
            r = 1 break
        case -1
            r = 2 break
        case 7
            r = 3
    end
    switch Size.SMALL
        case 300
            s = 1 break
        default
            s = 2
    end
    switch sizeof(Seven)
        case $FF
            t = 1 break
        case $FFFF
            t = 2 break
        case 7
            t = 3
    end
end
;; expect r = 3, s = 2, t = 3

;; case value-of-a-switch-that-counts-by-its-value  rule: SWITCH-3, EXPR-8
; 7 has 8 bits: -1 is 255
proc main()
    switch 7
        case 255
        case -1
    end
end
;; error 5:14: Duplicate CASE label

;; case pointer-in-an-element-changed-through-the-name-of-the-array  rule: FOR-1, PTR-5
; ps = list takes the address without @: ps^.p = @b changes list[0].p in the middle of the loop
struct Buffer
    byte ^p
    byte n
end
byte a[4] = {1, 2, 3, 4}, b[4] = {10, 20, 30, 40}
byte sum = 0
Buffer list[2]
Buffer ^ps
byte i
proc main()
    list[0].p = @a
    ps = list
    for i = 0 to 4
        sum += list[0].p[i]
        sum += list[0].p[i]
        if i == 1
            ps^.p = @b
        end
    end
end
;; expect sum = 146

;; case endless-loop-with-a-break-of-a-loop-inside  rule: FOR-7
; the break leaves only the loop inside, also from an if in it; the one in the second loop leaves the loop itself
byte i, n
proc main()
    for i = 0 to 256
        while n < 5
            if n == 3
                break
            end
            n += 1
        end
    end
end
proc other() #keep
    for i = 0 to 256
        if n == 3
            break
        end
    end
end
;; compile
;; warning 4:5: FOR loop never ends: BYTE variable 'I' cannot reach the bound 256

;; case range-of-a-case-instead-of-a-table  rule: SWITCH-4
; 62 values, but only three tests: a table of 124 bytes would be the wrong way; the 65C02 takes one for ten bodies
byte s, k
word r = 0
proc one()
    switch s
        case 0
            r += 1
            break
        case 1 case 2 case 3 case 4 case 5 case 6 case 7 case 8 case 9 case 10
        case 11 case 12 case 13 case 14 case 15 case 16 case 17 case 18 case 19 case 20
        case 21 case 22 case 23 case 24 case 25 case 26 case 27 case 28 case 29 case 30
        case 31 case 32 case 33 case 34 case 35 case 36 case 37 case 38 case 39 case 40
        case 41 case 42 case 43 case 44 case 45 case 46 case 47 case 48 case 49 case 50
        case 51 case 52 case 53 case 54 case 55 case 56 case 57 case 58 case 59 case 60
            r += 100
            break
        case 61
            r += 1000
            break
    end
end
proc ten()
    switch s
        case 10 r += 1 break
        case 11 r += 2 break
        case 12 r += 3 break
        case 13 r += 4 break
        case 14 r += 5 break
        case 15 r += 6 break
        case 16 r += 7 break
        case 17 r += 8 break
        case 18 r += 9 break
        case 19 r += 10 break
    end
end
proc main()
    for k = 0 to 80
        s = k
        one()
        ten()
    end
end
;; expect r = 7056
;; code one =0 \bTAX\b

;; case case-behind-default  rule: SWITCH-6, SWITCH-4
; labels that share a body with default, on both sides of it
byte r[6], i
proc main()
    for i = 0 to 6
        switch i
        case 1
            r[i] = 10
            break
        case 2 default case 3
            r[i] = 20
            break
        case 4
            r[i] = 30
        end
    end
end
;; expect r = {20, 10, 20, 20, 30, 20}

;; case tables-and-chains-at-the-limit  rule: SWITCH-4, SWITCH-1
; seven values: a chain is faster; six values and a range of three: the table is just shorter; with a gap it is not
byte s, k
long r = 0
proc seven()
    switch s
        case 1 r += 1 break
        case 2 r += 2 break
        case 3 r += 3 break
        case 4 r += 4 break
        case 5 r += 5 break
        case 6 r += 6 break
        case 7 r += 7 break
    end
end
proc with_a_range()
    switch s
        case 10 r += 10 break
        case 11 case 12 case 13 r += 100 break
        case 14 r += 14 break
        case 15 r += 15 break
        case 16 r += 16 break
        case 17 r += 17 break
        case 18 r += 18 break
    end
end
proc with_a_range_and_a_gap()
    switch s
        case 20 r += 20 break
        case 21 case 22 case 23 r += 1000 break
        case 25 r += 25 break
        case 26 r += 26 break
        case 27 r += 27 break
        case 28 r += 28 break
        case 29 r += 29 break
    end
end
proc main()
    for k = 0 to 255
        s = k
        seven()
        with_a_range()
        with_a_range_and_a_gap()
    end
end
;; expect r = 3573
;; code seven =0 \bTAX$
;; code with_a_range_and_a_gap =0 \bTAX$

;; case switch-with-as-many-values-as-a-table-needs  rule: SWITCH-1, SWITCH-7
; 8 values in 10 places and 14 values in 17: a jump table is as long as the comparisons
byte first[11], second[19]
func byte few(byte n)
    byte r = 255
    switch n
        case 0
            r = 1
            break
        case 1
            r = 4
            break
        case 2
            r = 7
            break
        case 4
            r = 13
            break
        case 5
            r = 16
            break
        case 6
            r = 19
            break
        case 8
            r = 25
            break
        case 9
            r = 28
            break
    end
    return r
end
func byte many(byte n)
    byte r = 255
    switch n
        case 20
            r = 61
            break
        case 21
            r = 64
            break
        case 22
            r = 67
            break
        case 23
            r = 70
            break
        case 25
            r = 76
            break
        case 26
            r = 79
            break
        case 27
            r = 82
            break
        case 28
            r = 85
            break
        case 30
            r = 91
            break
        case 31
            r = 94
            break
        case 32
            r = 97
            break
        case 33
            r = 100
            break
        case 35
            r = 106
            break
        case 36
            r = 109
            break
    end
    return r
end
proc main()
    byte i
    for i = 0 to 11
        first[i] = few(i)
    end
    for i = 0 to 19
        second[i] = many(i + 19)
    end
end
;; expect first = {1, 4, 7, 255, 13, 16, 19, 255, 25, 28, 255}
;; expect second = {255, 61, 64, 67, 70, 255, 76, 79, 82, 85, 255, 91, 94, 97, 100, 255, 106, 109, 255}

;; case table-of-a-switch-whose-last-case-ends-it  rule: SWITCH-1
; The jump through the table is the end of the tests: the bodies stay in their order, and the last one needs no jump behind the switch.
byte r, k
proc main()
    r = 0
    for k = 8 to 28
        switch k
        case 10
            r += 3
            break
        case 11
            r += 6
            break
        case 12
            r += 2
            break
        case 13
            r += 5
            break
        case 14
            r += 1
            break
        case 15
            r += 4
            break
        case 16
            r += 7
            break
        case 17
            r += 3
            break
        case 18
            r += 6
            break
        case 19
            r += 2
            break
        case 20
            r += 5
            break
        case 21
            r += 1
            break
        case 22
            r += 4
            break
        case 23
            r += 7
            break
        case 24
            r += 3
            break
        case 25
            r += 6
            break
        end
    end
end
;; expect r = 65

;; case return-beside-a-jump-to-the-end  rule: IF-1, CALL-17
; Both ways of the inner condition leave the procedure: nothing has to be compared
byte a = 1, b = 1, n = 0
proc f()
    if a
        if b
            return
        end
    else
        n = 1
    end
end
proc main()
    f()
    a = 0
    f()
end
;; expect n = 1

;; case steps-of-fields-and-elements-at-known-places  rule: ASSIGN-1, EXPR-10
; The carry and the borrow go through all bytes, the neighbours stay.
struct item
  byte n
  word w
  long l
  byte e
end
item x = {255, $00FF, $00FFFFFF, 7}
item y = {0, $0100, $01000000, 7}
word wa[3] = {$FFFF, $12FF, $FFFF}
byte ba[3] = {255, 9, 255}
proc main()
    x.n += 1
    x.w += 1
    x.l += 1
    y.n -= 1
    y.w -= 1
    y.l -= 1
    wa[1] += 1
    ba[1] -= 2
end
;; expect x = {byte 0, word $0100, long $01000000, byte 7}, y = {byte 255, word $00FF, long $00FFFFFF, byte 7}
;; expect wa = {$FFFF, $1300, $FFFF}, ba = {255, 7, 255}
;; code main =1 INC _X$
;; code main =0 ADC|SBC

;; case steps-of-elements-with-an-index  rule: ASSIGN-1, ARR-8
; INC and DEC know only X as an index register.
word wa[4] = {$FFFF, $12FF, 0, $FFFF}
long la[3] = {$FFFFFFFF, $00FFFFFF, $FFFFFFFF}
byte ba[4] = {255, 9, 255, 0}
byte i = 1, j = 2
proc main()
    wa[i] += 1
    wa[i + 1] -= 1
    la[i] += 1
    ba[i] += 1
    ba[j] += 1
    ba[i + 2] -= 1
    ba[i] += 2
end
;; expect wa = {$FFFF, $1300, $FFFF, $FFFF}, la = {$FFFFFFFF, $01000000, $FFFFFFFF}, ba = {255, 12, 0, 255}
;; code main >=4 INC _BA,X
;; code main =0 ADC|SBC

;; case steps-of-elements-by-more-than-1  rule: ASSIGN-1, EXPR-10
; The high byte changes only with a carry or a borrow, whole pages leave the low byte alone.
word wa[4] = {$00F0, $0110, $1234, $FF80}
long la[2] = {$0000FFF0, $00010010}
byte i = 1, n = 32
proc main()
    wa[i - 1] += 32
    wa[i] -= 32
    wa[i + 1] += 256
    wa[i + 2] += 300
    la[i - 1] += n
    la[i] -= n
end
;; expect wa = {$0110, $00F0, $1334, $00AC}, la = {$00010010, $0000FFF0}

;; case step-of-an-element-with-a-volatile-index  rule: VOL-3, ASSIGN-2
; Written twice it is read twice, with += once.
volatile byte v = 1
byte ba[3] = {5, 5, 5}
word wa[3] = {5, 5, 5}
proc twice()
    ba[v] = ba[v] + 1
end
proc once()
    wa[v] += 1
end
proc main()
    twice()
    once()
end
;; expect ba = {5, 6, 5}, wa = {5, 6, 5}
;; code twice =2 \b_V$
;; code once =1 \b_V$

;; case step-of-a-pointer-in-an-array-and-in-a-struct  rule: ASSIGN-4, PTR-12
; By elements: 3 bytes, 2 * 128 bytes and 4 bytes.
struct small
  byte a
  word b
end
struct page
  byte a[128]
end
struct node
  byte n
  long ^p
end
small ^ps[2]
page ^pp[2]
node x
word r[4]
byte i = 1
proc main()
    ps[1] = $1000
    pp[1] = $20FF
    x.p = $30FE
    ps[i] += 1
    pp[i] += 2
    x.p += 1
    r[0] = ps[1]
    r[1] = pp[1]
    r[2] = x.p
    pp[1] -= 4
    r[3] = pp[1]
end
;; expect r = {$1003, $21FF, $3102, $1FFF}

;; case step-by-3-of-an-element-with-an-index  rule: ASSIGN-1
; Three INC with an index take 21 cycles, the sum 13; two take 14 and are shorter.
byte ba[3] = {1, 2, 3}
byte i = 1
proc main()
    ba[i] += 3
    ba[i + 1] += 2
end
;; expect ba = {1, 5, 5}
;; code main =2 INC _BA\+1,X
;; code main =1 ADC #\$03
