; Statements for the control flow: if, switch, while, repeat, break, continue (the for loop is in loops.zap).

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
;; error 6:12: SWITCH expression must be a value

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

;; case pointer-times-assigned  rule: ASSIGN-4
byte ^p
proc main()
    p *= 2
end
;; error 3:5: Invalid pointer arithmetic

;; case break-in-a-routine-nobody-calls  rule: WHILE-5
; Routines that nobody calls are checked, too.
proc unused()
    break
end
proc main()
end
;; error 3:5: BREAK outside of loop or switch
