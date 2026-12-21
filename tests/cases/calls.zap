; Calls of procedures and functions: the checks of their arguments.

;; case wide-argument-in-a-function  rule: CALL-6
; The same check as in a procedure.
word total = 1000
proc show(byte value)
    poke($0600, value)
end
func byte f()
    show(total)
    return 1
end
proc main()
    byte r = f()
end
;; error 7:10: Argument 1 of 'SHOW': cannot pass WORD to BYTE parameter, use LOW() or HIGH()

;; case scalar-for-a-struct  rule: STRUCT-14
struct Point
    byte x
    byte y
end
proc draw(Point where)
end
proc main()
    draw(5)
end
;; error 8:10: Argument 1 of 'DRAW': expected struct 'POINT', got BYTE

;; case struct-for-a-number  rule: STRUCT-9
struct Point
    byte x
    byte y
end
Point here = {1, 2}
proc show(byte value)
    poke($0600, value)
end
proc main()
    show(here)
end
;; error 10:10: Argument 1 of 'SHOW': expected BYTE, got struct 'POINT'

;; case another-struct  rule: STRUCT-14
struct Point
    byte x
    byte y
end
struct Size
    byte width
    byte height
end
Size box = {1, 2}
func byte area(Point corner)
    return corner.x
end
proc main()
    byte r = area(box)
end
;; error 14:19: Argument 1 of 'AREA': expected struct 'POINT', got struct 'SIZE'

;; case recursion  rule: CALL-22
; Only the warning: what n is behind the inner call is not defined, so the program does not go that far.
word r
func word fac(word n)
    if n < 2
        return 1
    end
    return n * fac(n - 1)
end
proc main()
    r = fac(1)
end
;; warning 7:5: Recursive call of 'FAC' overwrites N of 'FAC', which is needed after the call (local variables are not stored on a stack)
;; expect r = 1

;; case return-mismatch  rule: CALL-20
struct Point
    byte x
    byte y
end
Point here = {1, 2}
func word f(byte n)
    if n
        return here
    end
    return 1
end
proc main()
    word w = f(0)
end
;; error 8:16: Type mismatch: expected WORD, got struct 'POINT'

;; case array-parameter  rule: CALL-24
; The address is passed: the routine reads and writes the array of the caller.
byte table[3] = {7, 8, 9}
word words[3] = {1000, 2000, 3000}
byte second, also
word last
func byte at_1(byte a[])
    return a[1]
end
func word word_at(word a[], byte i)
    return a[i]
end
proc clear(byte a[], byte n)
    byte i
    for i = 0 to n
        a[i] = i + 40
    end
end
proc main()
    byte ^p = @table[1]
    second = at_1(table)
    also = at_1(p)
    last = word_at(words, 2)
    clear(@table[1], 2)
end
;; expect second = 8, also = 9, last = 3000, table = {7, 40, 41}

;; case array-of-pointers-parameter  rule: CALL-24
proc show(byte ^a[])
end
proc main()
end
;; error 1:18: An array of pointers cannot be a parameter (there are no pointers to pointers)

;; case constant-parameter  rule: CALL-25
; It can be read like every other one, and a constant pointer lets the data be changed.
byte result = 0, data = 5
proc add(const byte n, const byte ^p)
    byte i
    for i = 0 to n
        result += n
    end
    p^ = n
end
proc main()
    add(3, @data)
end
;; expect result = 9, data = 3

;; case constant-parameter-assigned  rule: CALL-25
proc show(const byte n)
    n = 1
end
proc main()
end
;; error 2:5: Cannot assign to const variable 'N'

;; case constant-parameter-in-a-loop  rule: CALL-25
proc show(const byte n)
    for n = 0 to 3
    end
end
proc main()
end
;; error 2:5: Cannot assign to const variable 'N'

;; case constant-struct-parameter  rule: CALL-25
struct Point
    byte x
    byte y
end
func byte f(const Point where)
    where.x += 1
    return where.x
end
proc main()
end
;; error 6:5: Cannot assign to field of const struct 'WHERE'

;; case nested-call-with-a-struct  rule: EXPR-23
; The call in the last argument writes the same parameters.
struct Point
    byte x
    byte y
end
Point a = {5, 6}
Point b = {1, 2}
word r1, r2, r3, r4
func word add(Point p, word n)
    return p.x * 100 + p.y * 10 + n
end
func word other()
    return add(b, 3)
end
proc main()
    r1 = add(a, add(b, 3))
    r2 = add({5, 6}, add({1, 2}, 3))
    r3 = add(a, other())
    r4 = add({1, add({2, 3}, 4) / 10}, 5)
end
;; expect r1 = 683, r2 = 683, r3 = 683, r4 = 335

;; case nested-struct-results  rule: EXPR-23
struct Vec
    byte x
    word y
end
Vec a = {1, 1000}
Vec b = {2, 2000}
Vec c = {3, 3000}
Vec d = {4, 4000}
Vec r
func Vec minus(Vec p, Vec q)
    return {p.x - q.x, p.y - q.y}
end
proc main()
    r = minus(minus(d, a), minus(c, b))
end
;; expect r = {byte 2, word 2000}

;; case struct-changed-by-the-next-argument  rule: EXPR-23
; The order of the arguments is not defined, but the struct is passed as a whole.
struct Pair
    word x
    word y
end
Pair a = {1, 1}
word r
func word add(Pair p, word n)
    return p.x * 10 + p.y + n
end
func word change()
    a = {2, 2}
    return add({0, 0}, 0)
end
proc main()
    r = add(a, change())
end
;; expect r = 11

;; case long-struct-waits  rule: EXPR-23
; Copied in a loop, from a variable, an element and through a pointer.
struct Record
    byte a[10]
end
Record list[30]
Record one = {{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}}
Record ^p = @one
byte i = 29
word r1, r2, r3
func word sum(Record p, word n)
    byte k
    for k = 0 to 10
        n += p.a[k] * (k + 1)
    end
    return n
end
func word change()
    one.a[0] += 100
    return sum({{0, 0, 0, 0, 0, 0, 0, 0, 0, 1}}, 0)
end
proc main()
    list[i] = {{10, 9, 8, 7, 6, 5, 4, 3, 2, 1}}
    r1 = sum(one, change())             ; 385 + 10
    r2 = sum(p^, change())              ; 485 + 10
    r3 = sum(list[i], change())         ; 220 + 10
end
;; expect r1 = 395, r2 = 495, r3 = 230

;; case too-long-struct-waits  rule: EXPR-23
struct Record
    byte a[65]
end
Record one
byte r
func byte first(Record p, byte n)
    one.a[0] += 1
    return p.a[0] + n
end
proc main()
    r = first(one, first(one, 1))
end
;; error 11:15: A struct argument with 65 bytes cannot wait on the stack while another argument calls the same routine: store the result of that call in a variable first

;; case address-with-a-call  rule: EXPR-23
byte a[4] = {1, 2, 3, 4}
word r
func byte g(word x, word y, word z)
    return x + y + z
end
func word f(word k, word l, byte ^p, word m)
    return k + l + p^ * 100 + m
end
proc main()
    r = f(1000, 2000, @a[g(1, 1, 0)], g(10, 20, 30))
end
;; expect r = 3360

;; case call-inside-of-a-struct-literal  rule: EXPR-23
; The numbers in front of the literal wait for the calls in it.
struct Point
    byte x
    byte y
end
long r
func byte f(long n, byte k)
    return n + k
end
func long g(long n, long m, Point p)
    return n + m * 10 + p.x * 100 + p.y * 1000
end
proc main()
    r = g(1, 2, {f(1, 2), f(2, 2)})
end
;; expect r = 4321

;; case recursion-swaps-numbers  rule: CALL-22
; The new values are computed before one of the parameters changes.
word r
long l
byte b
func word gcd(word a, word b)
    if b == 0
        return a
    end
    return gcd(b, a % b)
end
func long last(long a, long b, byte n)
    if n == 0
        return a
    end
    return last(b, a, n - 1)
end
func byte gcdb(byte a, byte b)
    if b == 0
        return a
    end
    return gcdb(b, a % b)
end
proc main()
    r = gcd(4800, 1800)
    l = last(100000, 200000, 2)
    b = gcdb(48, 18)
end
;; expect r = 600, l = 100000, b = 6

;; case recursion-swaps-fields  rule: CALL-22
struct Point
    byte x
    byte y
end
byte r1, r2, r3, r4
func byte last(Point p, byte n)
    if n == 0
        return p.x * 16 + p.y
    end
    return last({p.y, p.x}, n - 1)
end
func byte change(Point p, Point q, byte n)
    if n == 0
        return p.x * 16 + q.y
    end
    return change({q.x, p.y}, {p.x + 1, q.y + p.y}, n - 1)
end
func byte swap(Point p, Point q, byte n)
    if n == 0
        return p.x * 16 + q.y
    end
    return swap(q, p, n - 1)
end
proc main()
    r1 = last({1, 2}, 1)
    r2 = last({1, 2}, 2)
    r3 = change({1, 2}, {3, 4}, 2)
    r4 = swap({1, 2}, {3, 4}, 2)
end
;; expect r1 = $21, r2 = $12, r3 = $28, r4 = $14

;; case recursion-in-a-condition  rule: CALL-22
struct Point
    byte x
    byte y
end
byte r
func byte last(Point p, byte n)
    if n == 0
        return p.x
    end
    while last({p.y, p.x}, n - 1) != 2
        return 8
    end
    return 9
end
proc main()
    r = last({1, 2}, 1)
end
;; expect r = 9

;; case recursion-in-a-result  rule: CALL-22
; The result of the inner call has the same place as the one of the outer call.
struct Point
    byte x
    byte y
end
Point r
func Point count(byte n)
    if n == 0
        return {50, 60}
    end
    return {1, count(n - 1).x}
end
proc main()
    r = count(1)
end
;; expect r = {1, 50}

;; case recursion-in-initial-values  rule: CALL-22
byte r
func byte count(byte n)
    byte p[2] = {n, down(n)}
    return p[0] * 10 + p[1]
end
func byte down(byte n)
    if n == 0
        return 7
    end
    return count(n - 1)
end
proc main()
    r = count(1)
end
;; warning 3:21: Recursive call of 'DOWN' overwrites N of 'COUNT', which is needed after the call (local variables are not stored on a stack)
;; expect r = 17

;; case recursion-needs-a-parameter  rule: CALL-22
; The value is right here, but the compiler does not promise it.
struct Point
    byte x
    byte y
end
byte r
func byte count(byte n)
    Point p
    if n == 0
        return 1
    end
    p = {n, count(n - 1)}
    return p.x + p.y
end
proc main()
    r = count(3)
end
;; warning 12:5: Recursive call of 'COUNT' overwrites N of 'COUNT', which is needed after the call (local variables are not stored on a stack)
;; expect r = 7

;; case variables-beside-a-call  rule: ARR-5
; The called routine must not have its variables at the place of N and M.
word r, s
func byte g(byte a)
    byte x = a * 2
    byte y = x + 1
    byte z = y + 1
    return x + y + z
end
func word f(byte n)
    byte p[2] = {g(5), n}
    return p[0] * 10 + p[1]
end
func word h(byte n)
    byte k = g(5) + n
    return k
end
proc main()
    r = f(7)
    s = h(7)
end
;; expect r = 337, s = 40

;; case words-beside-a-call  rule: ARR-5
word r
func word g(word a, word b)
    word x = a * 2
    word y = x + b
    return x + y
end
func word f(word n, word m)
    word p[3] = {g(5, 6), n, m}
    return p[0] + p[1] + p[2]
end
proc main()
    r = f(1000, 2000)
end
;; expect r = 3026

;; case parameter-behind-a-call  rule: CALL-22
; The value of p[1] is the N of the inner call.
byte r, done = 0
func byte count(byte n)
    byte p[2] = {down(n), n}
    return p[0] * 10 + p[1]
end
func byte down(byte n)
    if n == 0
        return 7
    end
    return count(n - 1)
end
proc main()
    r = count(1)
    done = 1
end
;; warning 4:18: Recursive call of 'DOWN' overwrites N of 'COUNT', which is needed after the call (local variables are not stored on a stack)
;; expect done = 1

;; case parameter-in-an-initial-value  rule: CALL-22
byte r
func byte count(byte n)
    byte k = down(n) + n
    return k
end
func byte down(byte n)
    if n == 0
        return 7
    end
    return count(n - 1)
end
proc main()
    r = count(2)
end
;; warning 3:14: Recursive call of 'DOWN' overwrites N of 'COUNT', which is needed after the call (local variables are not stored on a stack)
;; expect r = 7

;; case called-through-asm  rule: EXPR-23
; The inner call is in an ASM block of another routine.
struct Point
    byte x
    byte y
end
Point a = {5, 6}
Point b = {1, 2}
word r
func word add(Point p, word n)
    return p.x * 100 + p.y * 10 + n
end
func byte indirect()
    asm
        LDA #9
        STA _ADD$P
        STA _ADD$P+1
        LDA #0
        STA _ADD$N
        STA _ADD$N+1
        JSR _ADD
        LDA #4
        RTS
    end
    return 4
end
proc main()
    r = add(b, 0)
    r = add(a, indirect())
end
;; expect r = 564

;; case short-struct-through-a-pointer  rule: EXPR-23
; Read through a pointer byte by byte; the inner call changes the original.
struct Trio
    byte a
    byte b
    byte c
end
Trio t = {1, 2, 3}
Trio ^p = @t
word r
func word mix(Trio v, word n)
    return v.a * 100 + v.b * 10 + v.c + n
end
func word change()
    t = {7, 8, 9}
    return mix({0, 0, 1}, 1000)
end
proc main()
    r = mix(p^, change())
end
;; expect r = 1124

;; case two-bytes-through-a-pointer  rule: EXPR-23
struct Duo
    byte a
    byte b
end
Duo t = {1, 2}
Duo ^p = @t
word r
func word mix(Duo v, word n)
    return v.a * 10 + v.b + n
end
func word change()
    t = {7, 8}
    return mix({0, 1}, 1000)
end
proc main()
    r = mix(p^, change())
end
;; expect r = 1013

;; case all-kinds-of-waiting-arguments  rule: EXPR-23
struct Duo
    byte a
    word b
end
byte data[3] = {3, 4, 5}
Duo d = {1, 300}
long r
func long all(long l, Duo v, word w, byte b, byte ^q, Duo u, long last)
    return l + v.b + w + b + q^ + u.a + last
end
func long inner()
    return all(0, {0, 0}, 0, 0, @data[0], {0, 0}, 7)
end
proc main()
    byte k = 2
    r = all(100000, d, 20 * k, k, @data[k], {k * 3, 1}, inner())
end
;; expect r = 100363

;; case const-struct-argument-waits  rule: EXPR-23
struct Duo
    byte a
    byte b
end
const Duo fixed[2] = {{1, 2}, {3, 4}}
word r
func word mix(Duo v, word n)
    return v.a * 10 + v.b + n
end
proc main()
    byte k = 1
    r = mix(fixed[1], mix(fixed[k], mix(fixed[0], 1000)))
end
;; expect r = 1080

;; case default-value-of-itself  rule: CALL-26
func byte f(byte x = f())
    return x
end
proc main()
    byte a = f()
end
;; error 1:22: Default value of parameter 'X' of 'F' depends on itself

;; case high-of-a-byte-function  rule: FN-2
; The result is 0, but the function is called.
word counter = 0
byte r = 9
func byte count(byte x)
    counter += x
    return x
end
proc main()
    r = high(count(5))
end
;; warning 9:9: HIGH() of a BYTE expression is always 0
;; expect counter = 5, r = 0

;; case truth-of-a-part-of-a-result  rule: EXPR-14, FN-1
; low() of a word function: its flags belong to the high byte.
word counter = $0100
byte ba[2] = {10, 20}
byte r
func word count(byte x)
    counter += x
    return counter
end
proc main()
    ba[0] += !!(low(count($33)))
    r = !low(count(0))
end
;; expect counter = $0133, ba = {11, 20}, r = 0

;; case procedure-twice  rule: CALL-23
proc a()
end
proc a()
end
proc main()
end
;; error 3:1: Procedure 'A' already defined

;; case function-twice  rule: CALL-23
func byte a()
    return 1
end
func byte a()
    return 2
end
proc main()
end
;; error 4:1: Function 'A' already defined

;; case unknown-function  rule: CALL-2
byte r
proc main()
    r = nothing()
end
;; error 3:9: Undefined function 'NOTHING'
