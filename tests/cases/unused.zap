; Values that nobody reads: what goes with them, and everything that has to stay.

;; case value-of-a-local-variable-that-nobody-reads  rule: PROG-11
; The assignment goes with the computation of its value, also in a branch and through several variables
;; expect n = 3
;; code work =0 \$(A|B|C|D)\b
byte n

proc work(byte p)
    byte a, b
    word c, d = 1000
    a = p * 5
    b = a + 1
    if b > 7
        c = b * 300
    else
        c = 2
    end
    d = c
    n = p
end

proc main()
    work(3)
end

;; case value-with-an-effect-that-nobody-reads  rule: PROG-11, VOL-1, FN-8
; The call, the volatile variable and peek() stay, only the assignment goes
;; expect calls = 2
;; expect n = 4
;; code main =1 \bLDA _V\b
;; code main =1 \bLDA \$0600
byte calls = 0, n
volatile byte v = 3

func byte count(byte k)
    calls += 1
    return k
end

proc main()
    byte x, y, z
    x = count(1)
    x = count(2)
    y = v
    z = peek($0600)
    n = 4
end

;; case value-read-in-the-next-pass-of-a-loop  rule: PROG-11
; `last` is read at the beginning of the next pass, `twice` behind `continue`, `kept` behind `break`
;; expect sum = 45
;; expect changes = 5
;; expect n = 6
byte sum = 0, changes = 0, n

proc main()
    byte i, last = 0, twice = 0, kept = 0
    for i = 0 to 10
        sum += last                 ; 0 + 0 + 1 + ... + 8
        last = i
    end
    sum += last                     ; 9
    i = 0
    while i < 10
        i += 1
        if twice
            changes += 1
            twice = 0
            continue
        end
        twice = 1
    end
    repeat
        kept = i - 4
        if kept == 6
            break
        end
        kept = 0
    until i == 0
    n = kept
end

;; case value-read-behind-a-branch-of-switch  rule: PROG-11, SWITCH-5
; Without break the next branch reads it, behind break the statement below
;; expect r = {12, 20, 7}
byte r[3]

proc select(byte k)
    byte x = 7
    switch k
        case 0
            x = 2
        case 1
            x += 10
            break
        case 2
            x = 20
            break
    end
    r[k] = x
end

proc main()
    byte x = 7
    select(0)
    select(2)
    r[1] = r[2]
    switch r[0]
        case 5
            x = 1
    end
    r[2] = x
end

;; case value-that-others-read  rule: PROG-11, DECL-15
; Through a pointer, by the name in an asm block and in a routine that is called
;; expect n = {1, 2, 3, 4, 5}
byte n[5], g = 0

proc reader()
    n[2] = g
    g = 9
end

proc block()
    asm
        lda _MAIN$BY_NAME
        sta _N+1
    end
end

proc keep()
    static byte still = 4
    n[3] = still
    still = 5
end

proc main()
    byte by_pointer, by_name
    byte ^p = @by_pointer
    by_pointer = 1
    n[0] = p^
    by_pointer = 2
    by_name = 2
    block()
    by_name = 3
    g = 3
    reader()
    keep()
    keep()
    n[4] = n[3]
    n[3] = 4
end

;; case variable-that-a-recursive-call-overwrites  rule: PROG-11, CALL-18
; Local variables have fixed addresses: behind the call x has the value of the innermost one
;; expect r = {0, 0, 0}
;; warning 9:9: Recursive call of 'F' overwrites X of 'F', which is needed after the call (local variables are not stored on a stack)
byte r[3]
proc f(byte n)
    byte x
    x = n
    if n
        f(n - 1)
    end
    r[x] = x
end
proc main()
    r[1] = 0
    r[2] = 0
    f(2)
end

;; case condition-with-an-effect-and-nothing-to-do  rule: PROG-11
; The call in the condition runs, the assignments in the branches go
;; expect calls = 1
;; code main =0 \$X\b
byte calls = 0

func byte count()
    calls += 1
    return calls
end

proc main()
    byte x
    if count() == 1
        x = 5
    else
        x = 6
    end
end

;; case global-variable-that-is-overwritten  rule: PROG-11
; The first value is never read; the one in front of the call is
;; expect g = 4
;; expect n = 3
;; code main =0 #\$0[12]\b
byte g, n

proc copy()
    n = g
end

proc main()
    g = 1
    g = 2
    g = 3
    copy()
    g = 4
end

;; case empty-loop-stays  rule: PROG-11, FOR-1
; A loop that does nothing can be a delay
;; expect n = 1
;; code main >=2 \bBNE|\bJMP
byte n

proc main()
    byte i, j, x = 0
    for i = 0 to 10
        for j = 0 to 100
            x += 1
        end
    end
    n = 1
end

;; case index-that-gets-its-value-in-the-loop  rule: PROG-11, FOR-1
; k has no value in front of the outer loop: the hidden pointer is not computed from it
;; expect a = {byte 0, 1, 2, 3, 0, 0, ...}
;; expect w = {0, 100, 200, 300, 0, 0}
byte a[600]
word w[6]

proc main()
    word i, k
    for i = 0 to 600
        a[i] = 0
    end
    for i = 0 to 6
        w[i] = 0
    end
    for i = 0 to 4
        for k = i to i + 1
            a[k] = low(k)
            w[k] = k * 100
        end
    end
end

;; case local-variable-with-keep  rule: MODIF-2, MODIF-6, PROG-11
; Unknown code can read it: every value is computed and stored in a place of its own, also in the last pass of a loop and with -O1
;; expect n = 1
;; code work >=1 \bST. _WORK\$X\b
;; code work >=1 #\$2D
;; code * =0 _WORK\$X\s*= __LVSLOT
byte n

proc work()
    byte i
    byte x #KEEP
    for i = 0 to 100
        x = 45
    end
end

proc main()
    work()
    n = 1
end

;; case local-variable-with-keep-and-a-call-of-unknown-code  rule: MODIF-6, BLOCK-7
; The code at $0600 (here only RTS) can read and change x and k: x is read again, and k counts from 0 to 10
;; expect n = 5
;; writes $0600
;; code main >=1 \bLD. _MAIN\$X\b
;; code main =0 \bDE[CXY]\b
byte n

proc outside()
    asm
        jsr $0600
    end
end

proc main()
    byte x = 5, k #KEEP
    poke($0600, $60)
    for k = 0 to 10
        outside()
    end
    n = x
end

;; case value-in-front-of-a-jump-to-another-block  rule: PROG-11, BLOCK-7
; The first block jumps over the second assignment, the third one leaves the procedure in front of the next one
;; expect n = 1
;; expect g = 3
byte n, g

proc jump()
    byte x
    x = 1
    asm
        jmp there
    end
    x = 2
    asm
    there:
    end
    n = x
end

proc leave()
    g = 3
    asm
        rts
    end
    g = 4
end

proc main()
    jump()
    leave()
end

;; case initializers-of-static-variables-and-constants  rule: STATIC-2, PROG-11
; work() is never called: calls keeps the value of its initializer, although work() begins with an assignment. The constant p is only read by the
; initializer of a static variable
;; expect n = 7
;; expect work.calls = 5
;; expect other.sum = 7
struct Point
    byte x
    byte y
end
byte n

proc work()
    static byte calls = 5
    calls = 1
    n += calls
end

proc other()
    const Point p = {3, 4}
    static byte sum = p.x + p.y
    n = sum
end

proc main()
    other()
    if n == 8
        work()
    end
end

;; case last-value-of-a-variable-of-a-recursive-procedure  rule: CALL-22, PROG-11
; What x is behind the inner call is not defined (the program does not go that far): the value at the end is not stored
;; expect n = 0
;; warning 11:9: Recursive call of 'DOWN' overwrites X of 'DOWN', which is needed after the call (local variables are not stored on a stack)
;; code down =0 #\$09
byte n = 5

proc down(byte k)
    byte x
    x = k
    if k > 0
        down(k - 1)
    end
    n = x
    x = 9
end

proc main()
    down(0)
end

;; case static-variable-that-only-an-unused-value-reads  rule: PROG-11, STATIC-2
; s is not used any more when x is not computed: it has no place and gets no value at the start of the program; the call in the initializer of t stays
;; expect n = 1
;; code * =0 _WORK\$S\b
;; code * =0 #\$2D
;; code work =0 ADC
byte n

func byte one()
    n = 1
    return 45 + 1
end

proc work()
    static byte s = 45
    static byte t = one()
    byte x
    x = s + t
end

proc main()
    work()
end
