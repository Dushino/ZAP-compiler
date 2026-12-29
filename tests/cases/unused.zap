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
;; warning 8:10: The value of 'C' is never used (declare it with #KEEP when it has to be computed all the same)
;; warning 8:13: The value of 'D' is never used (declare it with #KEEP when it has to be computed all the same)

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
;; warning 15:10: The value of 'X' is never used (declare it with #KEEP when it has to be computed all the same)
;; warning 15:16: The value of 'Z' is never used (declare it with #KEEP when it has to be computed all the same)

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
;; warning 12:10: The value of 'X' is never used (declare it with #KEEP when it has to be computed all the same)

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
;; warning 7:16: The value of 'X' is never used (declare it with #KEEP when it has to be computed all the same)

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
;; warning 14:17: The value of 'S' is never used (declare it with #KEEP when it has to be computed all the same)
;; warning 15:17: The value of 'T' is never used (declare it with #KEEP when it has to be computed all the same)
;; warning 16:10: The value of 'X' is never used (declare it with #KEEP when it has to be computed all the same)

;; case last-value-of-the-variable-of-a-loop  rule: PROG-11, FOR-10
; Nobody reads i behind the first loop: its last value is not stored; the second one is read
;; expect a = {0, 0, 0, 9}
;; expect n = 501
;; code first =0 LDA #\$F5
;; code second >=1 LDA #\$F5
byte a[4] = {0, 0, 0, 0}
word n

proc first()
    word i
    for i = 1 to 501
        a[3] = 9
    end
end

proc second()
    word i
    for i = 1 to 501
        a[3] = 9
    end
    n = i
end

proc main()
    first()
    second()
end

;; case loop-with-break-that-counts-down  rule: PROG-11, FOR-10
; Behind the first loop nobody reads i, so it can count the remaining passes; behind the second one i is 7 - 1 = 6 or, without BREAK, 100
;; expect m = 7, last = 6, whole = 100
;; code first >=1 \bDE[CXY]\b
;; code second =0 \bDE[CXY]\b
byte m = 0, last, whole

proc first(byte limit)
    byte i
    for i = 0 to 100
        m += 1
        if m == limit
            break
        end
    end
end

func byte second(byte limit)
    byte i
    byte passes = 0
    for i = 0 to 100
        passes += 1
        if passes == limit
            break
        end
    end
    return i
end

proc main()
    first(7)
    last = second(7)
    whole = second(200)
end

;; case last-value-read-in-the-next-round  rule: PROG-11, FOR-10
; i is read in front of the loop that sets it: 5, then 10 and 10; the value behind the last round is not needed, but it is the same code
;; expect sum = 25, rounds = 30
word sum = 0
byte rounds = 0

proc main()
    byte i = 5, k
    for k = 0 to 3
        sum += i
        for i = 0 to 10
            rounds += 1
        end
    end
end

;; case loops-with-variable-bounds-without-a-last-value  rule: PROG-11, FOR-1, FOR-3
; up(n) and down(n) run n times, between(n) from 3 to n; the word loops, too; with the bounds 0 and 3 no loop runs
;; expect ups = 260, downs = 260, betweens = 252, words = 1300, back = 1300
word ups = 0, downs = 0, betweens = 0, words = 0, back = 0

proc up(byte n)
    byte i
    for i = 0 to n
        ups += 1
    end
end

proc down(byte n)
    byte i
    for i = n to 0 step -1
        downs += 1
    end
end

proc between(byte n)
    byte i
    for i = 3 to n
        betweens += 1
    end
end

proc wide(word n)
    word i
    for i = 0 to n
        words += 1
    end
end

proc wide_down(word n)
    word i
    for i = n to 0 step -1
        back += 1
    end
end

proc main()
    up(0)
    up(5)
    up(255)
    down(0)
    down(5)
    down(255)
    between(0)
    between(3)
    between(255)
    wide(0)
    wide(300)
    wide(1000)
    wide_down(0)
    wide_down(300)
    wide_down(1000)
end

;; case local-variables-that-are-only-in-registers  rule: PROG-11
; i and p of work() need no memory with -O1; total does, an asm block names it
;; only O1, 6502-O1
;; expect n = 10, m = 45
;; writes $D01A
;; code * =0 _WORK\$
;; code * =1 __LVSLOT_\d+:
;; code * =1 _NAMED\$TOTAL\s*=
byte n = 0, m

proc work(byte p)
    byte i
    n = p
    for i = 0 to 10
        poke($D01A, p)
    end
end

proc named()
    byte total
    total = 45
    asm
        lda _NAMED$TOTAL
        sta _M
    end
end

proc main()
    work(10)
    named()
end

;; case counter-in-front-of-an-asm-block  rule: PROG-11, BLOCK-7
; The block does not name i: its low byte stays in a register. In the second procedure the block reads the counter behind the loop (100 = $64), in the
; third one it calls a procedure that reads count (10 passes of 1), in the last one it reads x through a pointer (3 + 4 * 2)
;; only O1, 6502-O1
;; expect m = 44, last = 100, twice = 20, far = 11
;; code quiet =0 ST[AXY] _QUIET\$I$
byte m = 0, last, twice, far, count

proc quiet()
    word i
    for i = 0 to 300
        m += 1
    end
    asm
        nop
    end
end

proc named()
    byte i
    for i = 0 to 100
    end
    asm
        lda _NAMED$I
        sta _LAST
    end
end

proc double()
    twice = count * 2
end

proc calling()
    byte i
    count = 0
    for i = 0 to 10
        count += 1
    end
    asm
        jsr _DOUBLE
    end
    count = 0
end

proc through_a_pointer()
    byte i, x = 3
    byte ^p
    p = @x
    for i = 0 to 4
        x += 2
    end
    asm
        ldy #0
        lda (_THROUGH_A_POINTER$P),y
        sta _FAR
    end
    x = 0
end

proc main()
    quiet()
    named()
    calling()
    through_a_pointer()
end

;; case counter-in-front-of-a-volatile-variable  rule: PROG-11, VOL-1
; Reading a volatile variable does not need the counter; x can be read by what stands at the address in p
;; only O1, 6502-O1
;; expect m = 44, n = 7
;; code main =0 ST[AXY] _MAIN\$I$
byte m = 0, n
volatile byte reg = 7

proc main()
    word i
    for i = 0 to 300
        m += 1
    end
    n = reg
end

;; case pointers-in-an-array-and-the-variables-behind-them  rule: PROG-11, ARR-1, PTR-1
; Every store that a pointer of the array can reach stays, and the pointers; the counter of the loop in front of them is not stored
;; only O1, 6502-O1
;; expect got = 6, other = 9
;; code main =0 ST[AXY] _MAIN\$I$
byte got, other

proc main()
    byte ^gp[3] #ZP
    word i
    byte k = 1
    byte x = 5, y = 8
    gp[1] = @x
    gp[2] = @y
    for i = 0 to 300
        k = 1
    end
    x = 6
    y = 9
    got = gp[k]^
    other = gp[k + 1]^
    x = 0
    y = 0
end

;; case variable-that-only-a-macro-reads  rule: PROG-11, BLOCK-7
; The block with the macro does not show what it reads
;; only O1, 6502-O1
;; expect n = 100
byte n

proc main()
    byte i
    asm
        .macro take
        lda _MAIN$I
        sta _N
        .endmacro
    end
    for i = 0 to 100
    end
    asm
        take
    end
end

;; case variable-that-a-block-reads-behind-a-jump  rule: PROG-11, BLOCK-7
; The first block goes to a label of the second one, which reads the counter; the assignment between them does not run
;; only O1, 6502-O1
;; expect n = 100
byte n

proc main()
    byte i
    for i = 0 to 100
    end
    asm
        jmp there
    end
    i = 7
    asm
    there:
        lda _MAIN$I
        sta _N
    end
end

;; case elements-of-a-local-array-read-with-an-index  rule: PROG-11, ARR-1
; The index decides which one is read: all values are stored; b is not read
;; expect n = 6
;; expect w = 700
;; code pick =0 _PICK\$B
byte n
word w

proc pick(byte i)
    byte a[3], b
    word c[2]
    b = 9
    a[0] = 5
    a[1] = 6
    a[2] = 7
    c[0] = 600
    c[1] = 700
    n = a[i]
    w = c[i]
end

proc main()
    pick(1)
end
;; warning 9:16: The value of 'B' is never used (declare it with #KEEP when it has to be computed all the same)

;; case warning-for-values-that-nobody-uses  rule: PROG-12
; `once` is only set, `counted` only counts itself, `first` goes only into `second`, `calls` is static; the argument of next() is used
;; expect n = 3
byte n

func byte next(byte k)
    n = k
    return k + 1
end

proc main()
    byte once = 5, counted = 0, first, second, used = 3, result
    static word calls = 0
    byte i
    calls += 1
    for i = 0 to 10
        counted = counted + 1
    end
    first = i
    second = first * 2
    result = next(used)
end
;; warning 11:10: The value of 'ONCE' is never used (declare it with #KEEP when it has to be computed all the same)
;; warning 11:20: The value of 'COUNTED' is never used (declare it with #KEEP when it has to be computed all the same)
;; warning 11:33: The value of 'FIRST' is never used (declare it with #KEEP when it has to be computed all the same)
;; warning 11:40: The value of 'SECOND' is never used (declare it with #KEEP when it has to be computed all the same)
;; warning 11:58: The value of 'RESULT' is never used (declare it with #KEEP when it has to be computed all the same)
;; warning 12:17: The value of 'CALLS' is never used (declare it with #KEEP when it has to be computed all the same)

;; case no-warning-for-values-that-somebody-uses  rule: PROG-12
; In a branch that never runs, in the initializer of another variable, through a pointer, in an asm block of this or another routine; the value of a port,
; a variable without a value, arrays, fields, parameters and global variables are not reported either
;; expect n = {7, 8}
;; writes $0600
const byte DEBUG = 0
port byte STATUS @$0600
volatile byte ticks = 0
byte n[2], written
struct pair
    byte low_part
    byte high_part
end

proc show(byte a, byte unread)
    if DEBUG
        n[0] = a
    end
    a = 1
    written = 5
end

proc other()
    asm
        lda _MAIN$BY_OTHER
        sta _N+1
    end
end

proc main()
    byte debugged = 1, in_block = 2, by_other = 8, target = 3, for_init = 7
    byte copy = for_init
    byte ^p = @target
    byte kept #KEEP
    byte acknowledge, unused, i
    byte list[2]
    pair both
    p^ = 4
    kept = 5
    both.low_part = 6
    list[0] = 7
    acknowledge = STATUS
    acknowledge = ticks
    if DEBUG
        show(debugged, 0)
    end
    asm
        lda _MAIN$IN_BLOCK
    end
    show(1, 2)
    other()
    for i = 0 to 3
    end
    n[0] = copy
end

;; case keep-behind-several-names  rule: MODIF-2, PROG-12
; #KEEP belongs to every name of the declaration: both are stored, and nobody warns
;; expect n = 1
;; code work =1 STA _WORK\$FIRST\b
;; code work =1 STA _WORK\$SECOND\b
byte n

proc work()
    byte first, second #KEEP
    first = 1
    second = 2
end

proc main()
    work()
    n = 1
end

;; case global-variable-that-nobody-reads  rule: PROG-11, PROG-13
; `only` is written, `self` read for its own next value, `chain` goes into `self`, `old` has only an initial value: they go with the
; computation of their values, also an array, a struct and a static variable without a use; the calls stay
;; expect n = 3
;; expect calls = 2
;; code * =0 _(ONLY|SELF|CHAIN|OLD|SPARE|PAIR1|WORK\$TIMES)\b
;; code * =0 __MUL
byte n, calls = 0
word only, self = 7, chain, old = 1000
byte spare[3] = {1, 2, 3}
struct Pair
    byte x
    word y
end
Pair pair1 = {1, 2}

func byte count(byte k)
    calls += 1
    return k
end

proc work(byte k)
    static word times = 5 #BSS
    times += k
    only = k * 300
    only = count(k)
    chain = k * 7
    self += chain
end

proc main()
    work(3)
    n = count(3)
end
;; warning 22:17: The value of 'TIMES' is never used (declare it with #KEEP when it has to be computed all the same)

;; case global-variables-that-somebody-reads  rule: PROG-11, MODIF-2, MODIF-6, DECL-15, VOL-1
; Through a pointer, in an asm block, by unknown code (#KEEP, #EXPORT), a volatile one, elements and fields: every value is stored
;; expect n = {4, 5}
;; code main =1 \bST. _KEPT\b
;; code main =1 \bST. _SHOWN\b
;; code main =1 \bST. _FLAG\b
;; code main =1 \bST. _LIST\+1\b
;; code main =1 \bST. _BOTH\+1\b
byte n[2], by_pointer, by_name, list[2]
byte kept #KEEP
byte shown #EXPORT
volatile byte flag
struct Pair
    byte x
    byte y
end
Pair both

proc copy(byte ^p)
    n[0] = p^
    asm
        lda _BY_NAME
        sta _N+1
    end
end

proc main()
    by_pointer = 4
    by_name = 5
    kept = 6
    shown = 7
    flag = 8
    list[1] = 9
    both.y = 10
    copy(@by_pointer)
end

;; case global-variable-as-a-counter-in-several-routines  rule: PROG-11, FOR-1
; Every routine gives i a value before it reads it: with -O1 i is only in a register, without it i has no value behind the loops
;; only O1, 6502-O1
;; expect n = {0, 1, 2, 3, 4, 5}
;; expect s = 60
;; code * =0 _I\b
byte i, n[6], s

proc fill()
    for i = 0 to 6
        n[i] = i
    end
end

func byte sum()
    byte total = 0
    for i = 0 to 6
        total += n[i] * 4
    end
    return total
end

proc main()
    fill()
    s = sum()
end

;; case value-that-a-called-routine-needs-or-changes  rule: PROG-11, CALL-1
; a is read by the routine, b changed by it and read behind the call, c read by a routine behind the next one, d in the next call of the same routine
;; expect n = {1, 12, 3, 0, 4, 5}
byte n[6], a, b, c, d = 0, at = 3

proc last()
    n[2] = c
end

proc inner()
    n[0] = a
    b += 10
    last()
end

proc remember()
    n[at] = d
    at += 1
    d = at
end

proc main()
    a = 1
    b = 2
    c = 3
    inner()
    n[1] = b
    a = 9
    remember()
    remember()
    remember()
end

;; case value-read-behind-a-call-in-the-same-expression  rule: PROG-11, FN-8
; count is set in front of the call, changed in it and read behind it; the same in a condition, in the bound of a loop and in return
;; expect n = {7, 1, 3, 9}
byte n[4], count, limit

func byte bump(byte by)
    count += by
    limit = by
    return 0
end

func byte result()
    count = 4
    bump(5)
    return bump(0) + count
end

proc main()
    byte i, passes = 0
    count = 3
    bump(4)
    n[0] = count
    limit = 1
    if bump(1) == 0 && limit == 1
        n[1] = limit
    end
    limit = 9
    for i = bump(3) to limit
        passes += 1
    end
    n[2] = passes
    n[3] = result()
end

;; case initial-values-that-somebody-reads  rule: PROG-11, DECL-8
; first is only read by the initial value of second, which main() reads; third has a call in its value, which nobody reads: the call stays
;; expect n = {6, 1}
;; expect calls = 1
;; code * =0 #\$4D
byte calls = 0, first = 5, second = first + 1, lost = 77, n[2]
byte third = bump()

func byte bump()
    calls += 1
    return calls
end

proc main()
    lost = 1
    n[0] = second
    n[1] = lost
end

;; case global-variable-behind-a-local-one  rule: PROG-11, FN-5, LEX-4
; The default value means the global g, which the local one hides in main()
;; expect n = 8
byte g = 1, n

proc set()
    g = 8
end

proc show(byte value = g)
    n = value
end

proc main()
    byte g = 3
    set()
    show()
    n += g - 3
end

;; case value-in-front-of-a-block-that-calls-a-routine  rule: PROG-11, BLOCK-7
; The block calls the routine that reads g, and the routine changes h, which is read behind the block
;; expect n = {5, 6}
byte g, h, n[2]

proc routine()
    n[0] = g
    h = 6
end

proc main()
    g = 5
    h = 1
    asm
        jsr _ROUTINE
    end
    n[1] = h
    g = 0
    h = 0
end

;; case initial-value-with-a-call-that-reads-a-variable  rule: PROG-11, PROG-13
; Nobody reads x, but the call in its initial value happens and gets the value of b
;; expect n = 5
byte n
byte b = 5
byte x = keep(b)

func byte keep(byte k)
    n = k
    return k
end

proc main()
end

;; case loop-with-a-global-variable-that-nobody-reads  rule: PROG-11, FOR-2
; Like a local variable, also with a call in the loop: it counts the passes that are left
;; expect n = 20
;; code main =1 \bDE[CXY]\b
;; code main =0 \bC(MP|PX|PY)\b
byte i, n = 0

proc add()
    n += 2
end

proc main()
    for i = 0 to 10
        add()
    end
end

;; case names-that-need-no-memory  rule: PROG-13
; A constant and a variable at a fixed address stay as names for the assembler, an array of constants needs memory and goes
;; compile
;; code * =1 ^_TEN\s+= \$0A
;; code * =1 ^_CH\s+= \$02FC
;; code * =0 _TABLE\b
const byte TEN = 10
const byte table[3] = {1, 2, 3}
byte ch @764

proc main()
end

;; case all-global-variables-kept  rule: PROG-13
; The option without names: every global and static variable has its last value at the end
;; flags --keep-globals
;; expect only = 900, main.last = 4
;; code main =1 \bSTA _OTHER\b
word only
byte other

proc main()
    static byte last = 1
    only = last * 900
    other = 3
    last = other + 1
end

;; case some-global-variables-kept  rule: PROG-13
; Only those that the option names, in upper or lower case, a static one with its routine
;; flags --keep-globals=Only,main.LAST
;; expect only = 900, main.last = 4
;; code main >=1 \bST. _MAIN\$LAST\b
;; code * =0 _OTHER\b
word only
byte other

proc main()
    static byte last = 1
    only = last * 900
    other = 3
    last = 4
end

;; case call-of-a-function-whose-result-nobody-uses  rule: PROG-14
; f() only computes, also with an array of its own and a function that it calls: nothing of it is in the program
;; expect n = 7
;; code * =0 _F\b
;; code * =0 _SQUARE\b
;; code * =0 _FACTOR\b
byte n
byte factor = 3

func word square(byte a)
    return a * a
end

func word f(byte a, byte b)
    byte t[4]
    t[a & 3] = b
    if a > b
        return t[a & 3]
    end
    return square(a) / 5 + factor
end

proc main()
    byte x #KEEP
    f(1, 2)
    n = 7
    if f(n, 3) == 9
        square(n)
    end
    f(low(f(1, 2)), low(square(4)))
    x = n
end

;; case value-of-a-function-that-nobody-reads  rule: PROG-14
; The assignment goes with the call
;; expect n = 5
;; code * =0 _HALF\b
byte n = 5

func byte half(byte a)
    return a / 2
end

proc main()
    byte x = half(n) + 1
    x = half(x) * half(3)
end

;; case calls-of-procedures-that-do-nothing  rule: PROG-14
; An empty one, one that stores only into its own variables, one that sets a global variable which nobody reads, and one that calls these
;; expect n = 2
;; code * =0 JSR _(EMPTY|OWN|UNREAD|ALL)\b
;; warning 12:10: The value of 'X' is never used (declare it with #KEEP when it has to be computed all the same)
byte n = 1
byte nobody

proc empty()
end

proc own(byte a)
    byte x = a
    if a
        x = 4
    end
    switch a
        case 1
            x = 5
            break
        case 2
            x = 6
    end
end

proc unread(byte a)
    nobody = a
end

proc all()
    empty()
    own(3)
    unread(4)
end

proc main()
    empty()
    all()
    own(n)
    n += 1
    unread(n)
end

;; case calls-that-do-something  rule: PROG-14
; Every routine does one thing that somebody can see
;; expect g = 1, e = {0, 2, 0}, s = {0, 3}, p = 4, count = 2, v = 6, r = 9
byte g
byte e[3] = {0, 0, 0}
struct Pt
    byte x
    byte y
end
Pt s = {0, 0}
byte p
byte count
volatile byte v
byte r

func byte global()
    g = 1
    return 0
end

func byte element(byte i)
    e[i] = 2
    return 0
end

func byte field_of()
    s.y = 3
    return 0
end

func byte behind(byte ^q)
    q^ = 4
    return 0
end

func byte own_static()
    static byte n = 0
    n += 1
    count = n
    return 0
end

func byte ports()
    v = 6
    return 0
end

func byte by_a_call()
    r = 8
    return inner()
end

func byte inner()
    r += 1
    return 0
end

proc main()
    global()
    element(1)
    field_of()
    behind(@p)
    own_static()
    own_static()
    ports()
    if by_a_call()
    end
end

;; case calls-of-routines-that-can-be-waited-for  rule: PROG-14
; A loop can be a delay, an asm block can do anything, a read of volatile data, PEEK and POKE have to happen; a routine that calls itself can take
; its time, too, and #KEEP says that the calls are wanted
;; expect n = 2
;; writes $0600
;; code main =1 JSR _DELAY\b
;; code main =1 JSR _BLOCK\b
;; code main =1 JSR _PURE\b
;; code main =1 JSR _READS\b
;; code main =1 JSR _PEEKS\b
;; code main =1 JSR _POKES\b
;; code main =1 JSR _DEEP\b
;; code main =1 JSR _KEPT\b
byte n = 1
volatile byte v = 0

proc delay()
    byte i
    for i = 0 to 9
    end
end

proc block()
    asm
        nop
    end
end

proc pure() #asm
    nop
    rts
end

func byte reads()
    return v
end

func byte peeks()
    return peek($0600)
end

proc pokes()
    poke($0600, 1)
end

func byte deep(byte a)
    if a == 0
        return 0
    end
    return deep(a - 1)
end

proc kept() #keep
end

proc main()
    delay()
    block()
    pure()
    reads()
    peeks()
    pokes()
    deep(3)
    kept()
    n = 2
end

;; case call-that-changes-what-the-caller-needs  rule: PROG-14
; Only main() reads r: the call in its loop moves it, the one in the value of x, too, although nobody needs x
;; expect a = {7, 0, 8, 0, 9, 0, 6}
;; warning 18:10: The value of 'Y' is never used (declare it with #KEEP when it has to be computed all the same)
byte a[7] = {0, 0, 0, 0, 0, 0, 0}
byte ^r

proc move()
    r += 1
end

func byte back()
    r -= 1
    return 0
end

proc main()
    byte i, x #KEEP
    byte y
    r = @a
    for i = 0 to 3
        r[i] = 7 + i
        move()
    end
    y = back()
    if back() + back() == 1
        y = 3
    end
    r += 6
    r^ = 6
    x = 1
end

;; case result-that-an-asm-block-takes  rule: PROG-14, CALL-16
; The result of a call statement is in A until the next statement: also behind IF and in front of BREAK
;; expect n = 6, m = 7, k = 8
;; code main =0 #\$(05|0A)
byte n, m, k

func byte same(byte a)
    return a
end

proc main()
    same(5)
    same(6)
    asm
        sta _N
    end
    if n == 6
        same(7)
    else
        same(9)
    end
    asm
        sta _M
    end
    while 1
        same(8)
        break
    end
    asm
        sta _K
    end
    same(10)
    n = 6
    asm
        nop
    end
end

;; case static-variable-of-a-call-that-does-nothing  rule: PROG-13, PROG-14
; Somebody looks at s: the routine stays
;; expect f.s = 5
byte n

func byte f()
    static byte s = 5
    return s
end

proc main()
    f()
end

;; case argument-of-a-call-that-does-nothing  rule: PROG-14
; The argument has to be evaluated: tick() counts
;; expect n = 3
byte n = 0

func byte tick()
    n += 1
    return n
end

func byte same(byte a)
    return a
end

proc nothing(byte a, byte b)
end

proc main()
    nothing(tick(), 5)
    same(tick())
    same(same(tick()))
end

;; case local-variable-of-a-call-that-an-asm-block-reads  rule: PROG-14, DECL-15
; set() stores into its own variable, but the block in main() reads it
;; expect n = 5
byte n

proc set()
    byte x = 5
end

proc main()
    set()
    n = 1
    asm
        lda _SET$X
        sta _N
    end
end

;; case parameter-that-nobody-reads  rule: PROG-15
; Neither the first, the middle nor the last one of b, w and l; the others get their values all the same
;; expect n = 6, m = 1002, k = 70000
;; code main =0 #\$(4D|4E|4F)
;; code * =0 _(FIRST\$B|MIDDLE\$W|LAST\$L)\b
byte n
word m
long k

func byte first(byte b, byte a)
    n = a
    return a
end

func word middle(word a, word w, byte c)
    m = a + c
    return m
end

func long last(long a, byte c, long l)
    k = a * c
    return k
end

proc main()
    first($4D, 6)
    middle(1000, $4E4E, 2)
    last(35000, 2, $4F4F4F4F)
end

;; case parameter-that-is-only-a-variable  rule: PROG-15
; Both routines set the parameter before they read it, the second one in both branches
;; expect n = 10, m = 25
;; code main =0 #\$(4D|4E)
byte n, m

proc sum(byte i)
    n = 0
    for i = 1 to 5
        n += i
    end
end

proc choose(byte a, byte b)
    if b
        a = 25
    else
        a = 26
    end
    m = a
end

proc main()
    sum($4D)
    choose($4E, 1)
end

;; case parameter-that-one-branch-reads  rule: PROG-15
; Without b the routine reads the argument
;; expect n = 7, m = 25
byte n, m

func byte choose(byte a, byte b)
    if b
        a = 25
    end
    return a
end

proc main()
    n = choose(7, 0)
    m = choose(8, 1)
end

;; case argument-that-has-to-be-evaluated  rule: PROG-15
; Nobody reads b: in the first call the argument does nothing, in the second one it counts
;; expect n = 1, m = 11
byte n = 0
byte m = 0

func byte tick()
    n += 1
    return n
end

proc add(byte a, byte b)
    m += a
end

proc main()
    add(4, 9)
    add(7, tick())
end

;; case parameters-of-calls-in-every-place  rule: PROG-15
; Default values, arguments of arguments, initial values, a condition, a step, an index in the target of a compound assignment
;; expect a = {0, 0, 0, 14, 0, 0}, n = 12, g = 5, m = 3
;; code * =0 #\$4D
byte a[6] = {0, 0, 0, 4, 0, 0}
byte n = 0
byte m = 0
byte g = plus(1, $4D, 4)

func byte plus(byte x, byte unused, byte y = 1)
    return x + y
end

proc main()
    static byte s = plus(2, $4D)
    byte i = plus(plus(0, $4D), $4D, plus(0, $4D, 1))
    a[plus(i, $4D)] += 10
    for i = plus(0, $4D, 0) to plus(5, $4D) step plus(1, $4D)
        n += i * 2
    end
    if plus(i, $4D, 0) == 6 && s == 3
        m = s
    end
end

;; case structs-and-pointers-that-nobody-reads  rule: PROG-15
; Parameters of every kind
;; expect n = 9
;; code * =0 _WORK\$
struct Pt
    byte x
    word y
end
Pt here = {1, 2}
byte buffer[4] = {5, 6, 7, 8}
byte n = 0

proc work(Pt p, byte ^q, Pt ^r, long l)
    n += 3
end

proc main()
    work(here, @buffer, @here, 100000)
    work({3, 4}, @buffer[2], @here, n)
    work(here, buffer + (n & 1), @here, n * 1000)
end

;; case parameter-that-only-the-next-call-reads  rule: PROG-15
; Only the call of second() reads b, and second() does not need it: both go
;; expect n = 3
;; code * =0 #\$4D
byte n

proc second(byte a, byte b)
    n = a
end

proc first(byte a, byte b)
    second(a, b)
end

proc main()
    first(3, $4D)
end

;; case parameter-of-a-routine-that-others-call  rule: PROG-15
; Code outside of the program, an asm block and a call through the address have to find the parameters in their places
;; expect n = 5, m = 6
;; only default, 6502
;; code main =1 #\$4D
;; code main =1 #\$4E
byte n, m

proc kept(byte a, byte b) #keep
    n = b
end

proc named(byte a, byte b)
    m = b
end

proc main()
    kept($4D, 5)
    named($4E, 6)
    asm
        .assert _NAMED <> 0, error
    end
end

;; case parameter-that-an-asm-block-reads  rule: PROG-15, DECL-15
; In the routine itself and in another one
;; expect n = 5, m = 6
byte n, m

proc own(byte a)
    asm
        lda _OWN$A
        sta _N
    end
end

proc other(byte b)
    m = 0
end

proc main()
    own(5)
    other(6)
    asm
        lda _OTHER$B
        sta _M
    end
end

;; case parameter-of-a-routine-that-calls-itself  rule: PROG-15
; Neither the first call nor those of the routine itself have an argument for it
;; expect n = 7
;; code * =0 #\$4[DE]
byte n

func byte down(byte k, byte unused)
    if k == 0
        return 7
    end
    return down(k - 1, $4E)
end

proc main()
    n = down(3, $4D)
end

;; case call-in-the-index-of-an-element-that-nobody-reads  rule: PROG-14
; The element belongs to work(), but next() in its index counts
;; expect count = 1
byte count = 0

func byte next()
    count += 1
    return 2
end

proc work()
    byte t[4]
    t[next()] = 1
end

proc main()
    work()
end

;; case calls-that-change-a-static-or-a-volatile-variable  rule: PROG-14, STATIC-1, VOL-1
; Nobody uses the result of the first tick(), but the second one counts on; a store into a volatile variable is an effect
;; expect n = 2
;; code main =2 \bJSR _TICK\b
;; code main =1 \bJSR _TOUCH\b
byte n

func byte tick()
    static byte s = 0
    s += 1
    return s
end

proc touch()
    volatile byte v
    v = 1
end

proc main()
    touch()
    tick()
    n = tick()
end

;; case static-variable-that-the-inner-call-changes  rule: PROG-11, STATIC-1
; The outer call returns what the inner one has stored: nobody else reads the 5
;; expect n = 5
byte n

func byte down(byte k)
    static byte s = 9
    if k
        s = 1
        down(k - 1)
        return s
    end
    s = 5
    return 0
end

proc main()
    n = down(1)
end

;; case function-that-only-the-initial-value-of-a-local-variable-calls  rule: PROG-14
; Nobody reads x: the call goes, and so one() is not in the program
;; expect n = 3
;; code * =0 _ONE\b
;; warning 12:10: The value of 'X' is never used (declare it with #KEEP when it has to be computed all the same)
byte n

func byte one()
    return 1
end

proc main()
    byte x = one()
    n = 3
end

;; case function-that-only-the-initial-value-of-a-global-variable-calls  rule: PROG-13, PROG-14
;; expect n = 3
;; code * =0 _ONE\b
byte n
byte g = one()

func byte one()
    return 1
end

proc main()
    n = 3
end

;; case function-that-only-one-routine-calls-for-nothing  rule: PROG-14
; In the routines behind first() nothing goes
;; expect n = 3
;; code * =0 _ONE\b
byte n

func byte one()
    return 1
end

proc first()
    one()
    n = 3
end

proc main()
    first()
end

;; case parameter-in-a-register-of-an-asm-routine  rule: PROG-15, CALL-15
; The text of twice() does not name the parameter: the value is in A
;; expect n = 10
byte n

func byte twice(byte value) #asm
    asl a
    rts
end

proc main()
    n = twice(5)
end

;; case what-stays-without-a-use  rule: MODIF-2, PROG-13
; Nothing names these variables and constants
;; compile
;; code * =1 ^_SPARE:
;; code * =1 ^_WORK\$ROOM:
;; code * =1 ^_LIMIT\s
;; code * =0 _WORK\$IDLE
;; code * =0 ^_NOBODY
byte spare[4] #KEEP
byte nobody
const byte LIMIT = 9

proc work()
    byte room #KEEP
    const byte IDLE = 6
    poke($0600, 1)
end

proc main()
    work()
end
