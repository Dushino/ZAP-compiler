; Calls of procedures and functions: the checks of their arguments.

;; case call-of-a-field  rule: CALL-2
byte x
proc main()
    x.y(2)
end
;; error 3:8: Expected '=', got '('

;; case number-as-the-type-of-a-result  rule: CALL-3
func 5 f()
    return 1
end
proc main()
end
;; error 1:6: Expected type for function return, got number

;; case number-as-the-type-of-a-parameter  rule: CALL-2
proc f(5 x)
end
proc main()
end
;; error 1:8: Expected type for parameter, got number

;; case unknown-type-of-a-parameter  rule: STRUCT-3, CALL-2
proc f(point p)
end
proc main()
end
;; error 1:8: Unknown type 'POINT'

;; case unknown-type-of-a-result  rule: STRUCT-3, CALL-3
func point f()
    return 1
end
proc main()
end
;; error 1:6: Unknown type 'POINT'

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

;; case end-in-front-of-a-routine-that-does-nothing  rule: CALL-1, PROG-1
; second() is only RTS, and first() goes on there: it needs no RTS of its own
;; code first =0 \bRTS
;; expect n = 1
byte n = 0
proc first()
    n += 1
end
proc second(long d) #keep
end
proc main()
    first()
    second(n)
end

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

;; case structs-of-6-and-64-bytes-that-wait  rule: EXPR-23
; A struct that the later argument could change waits on the CPU stack: up to 6 bytes one by one, up to 64 in a loop
struct Three
    word a
    word b
    word c
end
struct Block
    byte a[64]
end
Three s, t
Three ^p
Block big, other
word r, r2
byte r3
func word sum3(Three v, word n)
    if n == 9999
        s.b += 1
        t.b += 1
    end
    return v.a + v.b + v.c + n
end
func byte sum_block(Block v, byte n)
    if n == 99
        big.a[63] += 1
    end
    return v.a[0] + v.a[62] + v.a[63] + n
end
proc main()
    byte i
    for i = 0 to 64
        big.a[i] = 0
        other.a[i] = 0
    end
    s = {100, 20, 3}
    t = {1000, 200, 30}
    p = @t
    r = sum3(s, sum3(t, 4))           ; 123 + 1234
    r2 = sum3(p^, sum3(s, 5))         ; 1230 + 128
    big.a[0] = 1
    big.a[62] = 2
    big.a[63] = 3
    other.a[0] = 10
    other.a[62] = 20
    other.a[63] = 30
    r3 = sum_block(big, sum_block(other, 100))
end
;; expect r = 1357
;; expect r2 = 1358
;; expect r3 = 166

;; case struct-of-7-bytes-that-waits  rule: EXPR-23
; One byte more than those that go to the stack one by one.
struct Seven
    byte a[7]
end
Seven s = {{1, 2, 3, 4, 5, 6, 7}}, t = {{11, 12, 13, 14, 15, 16, 17}}
byte r
func byte ends(Seven v, byte n)
    if n == 99
        s.a[0] += 1
        t.a[0] += 1
    end
    return v.a[0] + v.a[6] + n
end
proc main()
    r = ends(s, ends(t, 5))
end
;; expect r = 41

;; case struct-argument-between-a-call-and-the-same-function  rule: EXPR-23
; Nothing behind the struct changes it, so it is copied into the parameter at the end; what stands in front of it does not matter.
struct Two
    byte a
    word b
end
Two s = {1, 2}, t = {3, 4}
byte r
func byte change()
    s.b += 1
    return 5
end
func byte total(byte x, Two v, byte y)
    return x + v.a + y
end
proc main()
    r = total(change(), s, total(1, t, 2))
end
;; expect r = 12, s = {byte 1, word 3}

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

;; case program-starts-at-main  rule: CALL-1
; A routine in front of main runs only when it is called.
byte r = 1
proc first()
    r = 2
end
proc main()
    r += 10
end
;; expect r = 11

;; case program-without-main  rule: CALL-1
proc start()
end
;; error 1:1: Program must have a 'main()' procedure

;; case main-with-a-parameter  rule: CALL-1
proc main(byte x)
end
;; error 1:16: 'MAIN' cannot have parameters: it is called by the start code, not by the program

;; case main-with-a-default-value  rule: CALL-1
; Nobody passes the argument, also a default value is not used.
proc main(byte x = 1)
end
;; error 2:16: 'MAIN' cannot have parameters: it is called by the start code, not by the program

;; case main-as-a-function-with-a-parameter  rule: CALL-1
func byte main(byte x)
    return x
end
;; error 1:21: 'MAIN' cannot have parameters: it is called by the start code, not by the program

;; case procedure-declared-behind-its-call  rule: CALL-2
byte r
word w
proc main()
    later(5, 1000)
end
proc later(byte x, word y)
    r = x * 3
    w = y + x
end
;; expect r = 15, w = 1005

;; case unknown-procedure  rule: CALL-2
; A call of an unknown name is reported as an undefined function, also as a statement.
proc main()
    init()
end
;; error 3:5: Undefined function 'INIT'

;; case computed-register-arguments  rule: EXPR-23, CALL-6
; arguments that are computed (in X / Y first, A last); a volatile one or a call keeps the order (from the older test 378)
byte out[24]
byte g = 10
byte h = 3
word w = $1234
volatile byte v = 5
byte n
proc two(byte a, byte b)
    out[n] = a
    out[n + 1] = b
    n += 2
end
proc three(byte a, byte b, byte c)
    out[n] = a
    out[n + 1] = b
    out[n + 2] = c
    n += 3
end
func byte twice(byte x)
    return x * 2
end
proc main()
    n = 0
    two(g + 1, g + 2)
    two(g - h, g & h)
    three(g + h, g - h, g ^ h)
    three(h * 3, g * 5, h + 200)
    two(LOW(w) + 1, HIGH(w) - 1)
    two(v + 1, g + 1)
    two(twice(h), g + 1)
    three(g, g + 1, 7)
end
;; expect out = {byte 11, 12, 7, 2, 13, 7, 9, 9, 50, 203, $35, $11, 6, 11, 6, 11, 10, 11, 7, ...}, n = 19

;; case built-in-functions-as-statements  rule: CALL-3, FN-9
; their result is not used; the arguments are evaluated
struct Pt
    byte x
end
byte r = 0
word w = $1234
byte a[2] = {5, 6}
func word f()
    r += 1
    return 3
end
proc main()
    low(w)
    high(f())
    sizeof(Pt)
    peek(@a + r)
end
;; expect r = 1

;; case peek-as-a-statement-reads  rule: CALL-3, FN-9
; a register of the hardware that is read only for the effect of the read
proc main()
    peek($D010)
end
;; compile
;; code main =1 LDA \$D010

;; case call-in-parentheses-as-a-statement  rule: CALL-3, PTR-7
; a statement that begins with ( is the target (p + n)^ = x
byte r
proc main()
    (low(r))
    r = 2
end
;; error 5:5: Expected '^', '[' or '.' after the expression in assignment target

;; case function-call-as-an-expression-and-a-statement  rule: CALL-3
; The call has the type of the function; as a statement its result is thrown away, but the function runs.
word counter = 0
word w1, w2
func word big(byte x)
    counter += 1
    return x * 300
end
func byte full()
    counter += 10
    return 255
end
proc main()
    w1 = big(3) + 1
    big(4)
    w2 = full() + full()
    full()
end
;; expect w1 = 901, w2 = 510, counter = 32

;; case omitted-default-arguments  rule: CALL-7
byte r, s, t
byte dx, dy, dc
func byte clamp(byte val, byte lo = 0, byte hi = 255)
    if val < lo
        return lo
    end
    if val > hi
        return hi
    end
    return val
end
proc draw(byte x, byte y, byte color = 1)
    dx = x
    dy = y
    dc = color
end
proc main()
    r = clamp(50)
    s = clamp(5, 10)
    t = clamp(150, 10, 100)
    draw(10, 20)
end
;; expect r = 50, s = 10, t = 100, dx = 10, dy = 20, dc = 1

;; case parameter-without-a-default-behind-one-with  rule: CALL-8
proc draw(byte x = 1, byte y)
end
proc main()
    draw(1, 2)
end
;; error 1:28: In procedure 'DRAW': non-default parameter 'Y' cannot follow parameters with default values

;; case function-parameter-without-a-default-behind-one-with  rule: CALL-8
func byte f(byte a, word b = 1, byte c)
    return a
end
proc main()
    byte r = f(1, 2, 3)
end
;; error 1:38: In function 'F': non-default parameter 'C' cannot follow parameters with default values

;; case default-value-evaluated-at-every-call  rule: CALL-9
; A default value can be a call, a variable, an address or a constant expression; it is computed only when the argument is omitted.
const byte WIDTH = 40
byte color = 7
byte calls = 0
byte got[3]
byte lens[3]
byte n = 0
byte buf
func byte next_color(byte c)
    calls += 1
    return (c + 1) & 15
end
proc line(byte length = WIDTH - 1, byte col = next_color(color), byte ^p = @buf)
    got[n] = col
    lens[n] = length
    n += 1
    color = col
    p^ = col
end
proc main()
    line()
    line(5, 3)
    line(6)
end
;; expect got = {8, 3, 4}, lens = {39, 5, 6}, calls = 2, color = 4, buf = 4

;; case default-value-from-the-global-scope  rule: CALL-10
; The names of a default value are global: a local variable of the caller and the parameters of the routine are not seen.
byte limit = 30
byte x = 9
byte r1, r2, r3
func byte cap(byte v, byte top = limit)
    if v > top
        return top
    end
    return v
end
func byte pick(byte x, byte y = x)
    return y
end
proc main()
    byte limit = 5
    r1 = cap(100)
    r2 = cap(100, limit)
    r3 = pick(1)
end
;; expect r1 = 30, r2 = 5, r3 = 9

;; case address-of-a-hidden-global-as-default-value  rule: CALL-10, FOR-6
;; expect passes = 6
;; expect sum = 15
;; expect behind = 6
;; expect behind2 = 6
;; expect n = 3
; The bound of the loops is evaluated once, although a call inside changes n through the address of its default value
byte n = 6
byte passes = 0, sum = 0, behind, behind2
proc hit(byte ^p = @n)
    p^ = 3
end
proc caller()
    byte n = 1
    if n == 1 hit() end
end
proc main()
    byte i
    for i = 0 to n
        caller()
        passes += 1
    end
    behind = i
    n = 6
    for i = 0 to n
        caller()
        sum += i
    end
    behind2 = i
end

;; case skipped-arguments  rule: CALL-11
byte m, sp, fl
byte r
proc setup(byte mode = 0, byte speed = 5, byte flags = $FF)
    m = mode
    sp = speed
    fl = flags
end
func byte calc(byte a = 10, byte b = 20, byte c = 30)
    return a + b + c
end
byte log[9]
proc main()
    setup(1,,3)
    log[0] = m
    log[1] = sp
    log[2] = fl
    setup(,2)
    log[3] = m
    log[4] = sp
    log[5] = fl
    setup(,,7)
    log[6] = m
    log[7] = sp
    log[8] = fl
    r = calc(1,,3)
end
;; expect log = {1, 5, 3, 0, 2, $FF, 0, 5, 7}, r = 24

;; case skipped-argument-without-a-default  rule: CALL-11
proc draw(byte x, byte y = 1)
end
proc main()
    draw(,2)
end
;; error 4:5: Parameter 'X' of 'DRAW' has no default value, the argument cannot be omitted

;; case more-commas-than-parameters  rule: CALL-12
proc setup(byte mode = 0, byte speed = 5, byte flags = $FF)
end
proc main()
    setup(1,,,)
end
;; error 4:5: Procedure 'SETUP' expects 3 parameters, but 4 were provided

;; case parameters-are-copies  rule: CALL-13
struct Point
    byte x
    byte y
end
Point a = {10, 20}
byte value = 42
word w = 1000
long l = 100000
byte seen
proc modify(byte x, word y, long z)
    x = 0
    y = 0
    z = 0
end
proc move_local(Point p)
    p.x = p.x + 1
    seen = p.x
end
proc main()
    modify(value, w, l)
    move_local(a)
end
;; expect value = 42, w = 1000, l = 100000, a = {byte 10, 20}, seen = 11

;; case pointer-parameter-is-a-copy-of-the-address  rule: CALL-14
struct Point
    byte x
    byte y
end
Point a = {10, 20}
Point b = {0, 0}
Point ^q = @a
byte r
proc move_in_place(Point ^p)
    p^.x = p^.x + 1
    p = @b
    p^.y = 5
end
proc main()
    move_in_place(q)
    r = q^.y
end
;; expect a = {byte 11, 20}, b = {byte 0, 5}, r = 20

;; case parameters-in-registers-and-in-memory  rule: CALL-15
; The caller loads the first parameters into A, X and Y and stores the others into the parameters of the routine.
struct P
    byte x
    byte y
end
byte r[4]
word wa
long la
P sp
proc one(byte a)
    r[0] = a
end
proc oneword(word w)
    wa = w
end
proc two(byte a, byte b)
    r[0] = a
    r[1] = b
end
proc three(byte a, byte b, byte c)
    r[0] = a
    r[1] = b
    r[2] = c
end
proc wordbyte(word w, byte b)
    wa = w
    r[3] = b
end
proc four(byte a, byte b, byte c, byte d)
    r[0] = a
    r[1] = b
    r[2] = c
    r[3] = d
end
proc longbyte(long l, byte b)
    la = l
    r[1] = b
end
proc structbyte(P p, byte b)
    sp = p
    r[2] = b
end
byte log[9]
proc main()
    one(11)
    log[0] = r[0]
    oneword($1234)
    two(21, 22)
    log[1] = r[0]
    log[2] = r[1]
    three(31, 32, 33)
    log[3] = r[2]
    wordbyte($5678, 35)
    log[4] = r[3]
    four(41, 42, 43, 44)
    log[5] = r[0]
    log[6] = r[3]
    longbyte($12345678, 51)
    log[7] = r[1]
    structbyte({61, 62}, 63)
    log[8] = r[2]
end
;; expect log = {11, 21, 22, 33, 35, 41, 44, 51, 63}, wa = $5678, la = $12345678, sp = {byte 61, 62}
;; code main =1 \bLDY #\$21$
;; code main =1 \bLDY #\$23$
;; code main =1 \bSTA _FOUR\$D$

;; case results-in-registers  rule: CALL-16
; The result of a call statement is still in A, A/X, MATH0 or (struct) at the address in A/X.
struct P
    byte x
    byte y
end
P sp = {7, 8}
byte r
word w
long l
byte ^pb
P ^pp
byte cell = 99
func byte fb()
    return 77
end
func word fw()
    return $1234
end
func long fl()
    return $12345678
end
func byte ^fp()
    return @cell
end
func P fs()
    return sp
end
byte got
byte gx
proc main()
    fb()
    asm
        STA _R
    end
    fw()
    asm
        STA _W
        STX _W+1
    end
    fl()
    asm
        LDA __MATH0
        STA _L
        LDA __MATH0+1
        STA _L+1
        LDA __MATH0+2
        STA _L+2
        LDA __MATH0+3
        STA _L+3
    end
    fp()
    asm
        STA _PB
        STX _PB+1
    end
    got = pb^
    fs()
    asm
        STA _PP
        STX _PP+1
    end
    gx = pp^.y
end
;; expect r = 77, w = $1234, l = $12345678, got = 99, gx = 8

;; case return-leaves-a-procedure  rule: CALL-17
byte r = 0
proc early(byte x)
    if x == 0
        return
    end
    r += x
end
proc main()
    early(0)
    early(5)
    early(0)
    early(2)
end
;; expect r = 7

;; case procedure-returns-a-value  rule: CALL-17
proc p()
    return 5
end
proc main()
    p()
end
;; error 2:5: RETURN in a procedure cannot have a value (only a function returns one)

;; case function-returns-a-value  rule: CALL-18
byte r
func byte f(byte x)
    if x
        return x + 1
    end
    return 0
end
proc main()
    r = f(4) + f(0)
end
;; expect r = 5

;; case return-without-a-value-in-a-function  rule: CALL-18
func byte f()
    return
end
proc main()
    byte r = f()
end
;; error 2:5: RETURN in function must have an expression

;; case result-extended-or-cut-to-the-type  rule: CALL-19
byte cell = 66
word w1, w3
byte b1, b2, b3, b4
long l1
byte got
func word widen(byte b)
    return b
end
func byte cut(word w)
    return w
end
func long wide(word w)
    return w
end
func word cutlong(long l)
    return l
end
func byte lowest(long l)
    return l
end
func byte minus()
    return -1
end
func word address_as_word()
    return @cell
end
func byte ^word_as_pointer(word w)
    return w
end
proc main()
    w1 = widen(200) + widen(200)
    b1 = cut($1234)
    l1 = wide($FFFF) + 1
    w3 = cutlong($12345678)
    b2 = lowest($12345678)
    b3 = minus()
    b4 = address_as_word() == @cell
    got = word_as_pointer(@cell)^
end
;; expect w1 = 400, b1 = $34, l1 = $10000, w3 = $5678, b2 = $78, b3 = 255, b4 = 1, got = 66

;; case struct-results  rule: CALL-20
struct Point
    byte x
    byte y
end
Point here = {1, 2}
Point a, b
func Point same(byte n)
    if n
        return here
    end
    return {n + 5, 9}
end
proc main()
    a = same(1)
    b = same(0)
end
;; expect a = {byte 1, 2}, b = {byte 5, 9}

;; case number-for-a-struct-result  rule: CALL-20
struct Point
    byte x
    byte y
end
func Point bad()
    return 42
end
proc main()
    Point p = bad()
end
;; error 6:12: Type mismatch: expected struct 'POINT', got BYTE

;; case function-without-a-return-at-the-top  rule: CALL-21
func byte f(byte x)
    if x
        return 1
    end
end
proc main()
    byte r = f(1)
end
;; error 1:1: FUNC must have RETURN

;; case function-with-return-only-in-a-loop  rule: CALL-21
func byte f(byte x)
    while x
        return 1
    end
end
proc main()
    byte r = f(1)
end
;; error 1:1: FUNC must have RETURN

;; case too-few-arguments-for-a-procedure  rule: CALL-4
proc draw(byte x, byte y)
end
proc main()
    draw(1)
end
;; error 4:5: Procedure 'DRAW' expects 2 parameters, but 1 was provided

;; case too-many-arguments-for-a-function-as-a-statement  rule: CALL-4, CALL-3
; The message is at the first argument too many.
byte n = 0
func byte one(byte x)
    n += x
    return x
end
proc main()
    one(1, 2)
end
;; error 8:5: Function 'ONE' expects 1 parameter, but 2 were provided

;; case skipped-argument-too-many-for-a-function-as-a-statement  rule: CALL-12, CALL-3
; An empty argument too many has no place of its own: the message is at the call.
func byte one(byte x)
    return x
end
proc main()
    one(1,)
end
;; error 6:5: Function 'ONE' expects 1 parameter, but 2 were provided

;; case too-few-arguments-for-a-function-as-a-statement  rule: CALL-4, CALL-3
func byte two(byte x, byte y)
    return x + y
end
proc main()
    two(1)
end
;; error 5:5: Function 'TWO' expects 2 parameters, but 1 was provided

;; case poke-with-one-argument  rule: FN-7
proc main()
    poke($600)
end
;; error 2:5: POKE() expects exactly two arguments: POKE(address, value)

;; case poke-with-an-empty-argument  rule: FN-7
proc main()
    poke(, 5)
end
;; error 2:5: POKE() expects exactly two arguments: POKE(address, value)

;; case peek-with-two-arguments  rule: FN-10
byte r
proc main()
    r = peek($600, 1)
end
;; error 3:9: PEEK() expects exactly one argument

;; case function-with-an-enum-result  rule: ENUM-11, CALL-19
; The result has the base type of the enum: a word here.
enum word Big
    X = 300
    Y
end
word w
func Big next(Big v)
    return v + 1
end
proc main()
    w = next(Big.X) + 1000
end
;; expect w = 1301

;; case uninitialized-local-in-an-argument  rule: DECL-11, CALL-3
byte r
proc show(byte x)
    r = x
end
proc main()
    byte v
    show(v)
end
;; error 7:10: Use of uninitialized variable 'V'

;; case interrupt-handler-called-in-zap  rule: IRQ-5
proc tick() #interrupt
end
proc main()
    tick()
end
;; error 4:5: 'TICK' is an interrupt handler (#INTERRUPT) and cannot be called

;; case procedure-with-too-many-arguments  rule: CALL-4
; The message is at the call (a function called as a statement has it at the first argument too many).
proc draw(byte x, byte y)
end
proc main()
    draw(1, 2, 3)
end
;; error 5:5: Procedure 'DRAW' expects 2 parameters, but 3 were provided

;; case poke-with-an-empty-value  rule: FN-7
proc main()
    poke($600,)
end
;; error 2:5: POKE() expects exactly two arguments: POKE(address, value)

;; case poke-with-a-word-constant-and-a-long-pointer  rule: FN-7, CALL-6
; A constant counts by its value; the address can be any pointer, also one to a long.
const word SMALL = 7
long lv = 0
long ^lp = @lv
proc main()
    poke($600, SMALL)
    poke(lp, 9)
end
;; expect lv = 9
;; writes $0600

;; case long-argument-for-a-pointer-parameter  rule: CALL-6
byte cell
long l = 1536
byte ^q
proc f(byte ^p)
    q = p
end
proc main()
    f(l)
end
;; error 8:7: Argument 1 of 'F': cannot pass LONG to pointer parameter, use LOWW() or HIGHW()

;; case long-default-value-for-a-pointer-to-a-struct  rule: CALL-6, CALL-9
struct Pt
    byte x
end
long l = 1536
Pt ^q
proc f(Pt ^p = l)
    q = p
end
proc main()
    f()
end
;; error 6:16: Default value of parameter 'P': cannot pass LONG to pointer parameter, use LOWW() or HIGHW()

;; case word-and-address-arguments-for-a-pointer-parameter  rule: CALL-6, CALL-14
; A pointer parameter takes a word, an address or the low word of a long (a fixed address, so that the numbers are known).
byte cell @ $0610
word w = $0610
long l = $0610
byte r1, r2, r3
func byte through(byte ^p)
    return p^
end
proc main()
    cell = 42
    r1 = through(w)
    r2 = through(@cell)
    r3 = through(loww(l))
end
;; expect r1 = 42, r2 = 42, r3 = 42
;; writes $0610

;; case default-value-in-a-global-initializer  rule: CALL-7, DECL-8
func byte plus(byte a, byte b = 10)
    return a + b
end
byte g = plus(5)
byte h = plus(5, 1)
proc main()
end
;; expect g = 15, h = 6

;; case recursion-inside-a-loop-with-a-variable-bound  rule: CALL-22, FOR-6
; The counter and the parameter are needed behind the call; the hidden variables of the loop are not named beside them.
word total = 0
proc walk(byte n)
    byte i
    for i = 0 to n + 1
        total += i
        if n
            walk(n - 1)
        end
    end
end
proc main()
    walk(1)
end
;; warning 8:13: Recursive call of 'WALK' overwrites I, N of 'WALK', which is needed after the call (local variables are not stored on a stack)
;; compile

;; case recursion-needs-only-the-bound-of-a-loop  rule: CALL-22, FOR-6
; The body changes limit, so the loop keeps its bound in a hidden variable, which the call overwrites.
byte g
byte limit = 2
proc walk()
    for g = 0 to limit
        limit = 1
        if g == 0
            walk()
        end
    end
end
proc main()
    walk()
end
;; warning 8:13: Recursive call of 'WALK' overwrites a hidden variable of a FOR loop of 'WALK', which is needed after the call (local variables are not stored on a stack)
;; compile

;; case struct-argument-with-fields-of-every-kind  rule: CALL-15, STRUCT-8
; a struct passed by value with a pointer, an enum and a nested struct among its fields; a constant string in a routine
; (from the older test 118)
enum Kind
    ONE = 1
    TWO
end
struct Point
    byte x
    word y
end
struct Rec
    byte a
    byte b
    word c
    byte ^ptr
    Kind e
    Point p
end
Rec item
word sum
byte length
func word total(Rec s)
    return s.a + s.b + s.c + s.p.x + s.p.y + s.e
end
proc count(byte ^str)
    byte ch = str^
    length = 0
    while ch != 0
        length += 1
        str += 1
        ch = str^
    end
end
proc main()
    const byte msg[] = "123456"
    item = {1, 2, 300, @length, Kind.TWO, {4, 1000}}
    sum = total(item)
    count(msg)
end
;; expect sum = 1309, length = 6

;; case byte-arguments-of-word-parameters  rule: CALL-6, CALL-15
; a byte argument fills the high byte of a word or long parameter with 0, also a volatile one and a sum in 8 bits
; (from the older test 337)
volatile byte vb = 5
byte g = 200
byte r[5]
proc dirty() #asm
end
func byte high_of(word p, byte q)
    return HIGH(p) + q
end
func byte only(word p)
    return LOW(p)
end
func byte high_third(word p, word q, word s)
    return HIGH(p) + HIGH(q) + HIGH(s)
end
func byte bits(long p, byte q)
    return LOW(p >> 8) + LOW(p >> 16) + q
end
func word word_of(word p)
    return p
end
proc main()
    r[0] = high_of(vb, (g + g))
    r[1] = LOW(word_of(vb)) + high_third(g, g, vb)
    r[2] = high_of(word_of(vb), g)
    r[3] = only(g ^ vb)
    r[4] = bits(g, 1)
end
;; expect r = {144, 5, 200, 205, 1}

;; case function-call-with-too-few-arguments  rule: CALL-4
; from the older test 011-procedure-call-error
func byte add(byte a, byte b)
    byte res = a + b
    return res
end

proc main()
    byte x = add(30)    ; Wrong number of arguments: expects 2, got 1
end
;; error 8:14: Function 'ADD' expects 2 parameters, but 1 was provided

;; case parameter-twice-in-main  rule: CALL-5
; from the older test 002-byte-type-error
proc main(byte x, byte x)
  ; ERROR: Duplicate parameter 'x' 'x'
end
;; error 2:24: Duplicate parameter 'X' in procedure

;; case parameter-twice  rule: CALL-5
; from the older test 035-procedures-parameters-error
proc test(byte a, byte a)
end
proc main()
  test(1, 2)
end
;; error 2:24: Duplicate parameter 'A' in procedure

;; case default-value-with-globals-behind-a-local-of-the-same-name  rule: CALL-9, LEX-4
; the default value names the global g although the caller has a local g (from the older test 312)
byte g = 9
byte ^pg = @g
word got
proc a8(word i, word x = pg^ + g)
    got = i + x
end
proc main()
    byte g = 1
    a8(11)
    g += 1
end
;; expect got = 29
;; warning 9:10: The value of 'G' is never used (declare it with #KEEP when it has to be computed all the same)

;; case register-arguments-with-an-element-first-and-a-call-last  rule: CALL-15, EXPR-23
; (from the older test 260)
byte arr[4] = {0, 0, $55, 0}
byte out[3]
proc p3(byte a, byte b, byte c)
    out[0] = a
    out[1] = b
    out[2] = c
end
func byte id(byte v)
    return v
end
proc main()
    byte x = $11
    byte i = 2
    p3(arr[i], x, id(9))
end
;; expect out = {$55, $11, 9}

;; case default-argument-in-a-sum-with-a-variable-at-a-fixed-address  rule: CALL-7, VOL-6
; (from the older test 079)
byte result @ $9C40 = 18
byte got
func byte test2(byte a, byte b, byte c = 30)
    return a + b + c
end
proc main()
    result = result + test2(4, 5)
    got = result
end
;; expect got = 57
;; writes $9C40

;; case fixed-address-variable-plus-a-call  rule: VOL-6, EXPR-23
; (from the older test 261)
byte hwreg @ $9C40 = $0F
byte got
func byte f3()
    return 3
end
proc main()
    got = hwreg + f3()
end
;; expect got = $12
;; writes $9C40

;; case address-of-a-parameter-written-through  rule: ADDR-1, CALL-15
; (from the older test 288)
byte got
proc t3(byte i)
    byte ^p = @i
    p^ = 2
    got = i
end
proc main()
    t3(1)
end
;; expect got = 2

;; case string-with-a-character-above-127-as-an-argument  rule: CHAR-9, CHAR-5
; (from the older test 173)
byte got
func byte byte_at(byte ^ptr, byte idx)
    return (ptr + idx)^
end
proc main()
    got = byte_at("X\x9B", 1)
end
;; expect got = $9B

;; case byte-and-long-sums-as-long-arguments  rule: CALL-6, EXPR-3
; (from the older test 245)
byte ok = 0
proc checkl(long b1, long b2)
    if b1 == b2
        ok += 1
    end
end
proc main()
    byte b1, b2
    long l1, l2
    b1 = 1
    b2 = 0
    checkl(b1 + b2, 1)
    l1 = $1fef5a1f
    l2 = $8122FBF2
    checkl(l1 + l2, $A1125611)
end
;; expect ok = 2

;; case default-value-with-a-call-of-a-global-hidden-by-a-local  rule: CALL-10, CALL-9
; the argument of a call in a default value is the global y, not the local y of the caller
byte y = 7
func byte twice(byte v)
    return v * 2
end
func byte f(byte x = twice(y))
    return x
end
byte r
proc main()
    byte y = 1
    r = f() + y
end
;; expect r = 15

;; case parameter-that-is-not-read  rule: CALL-15
; d and e are stored in memory; e is never read, but it may not take the place of d
byte r
func byte pick(byte a, byte b, byte c, byte d, byte e)
    return d
end
proc main()
    r = pick(1, 2, 3, 4, 5)
end
;; expect r = 4

;; case call-in-the-last-argument  rule: CALL-15, DECL-10
; d is stored before inner() runs; the variables of inner() must not take its place
byte r
func byte inner(byte v)
    byte w = v * 3
    byte x = w + 1
    return x
end
func byte outer(byte a, byte b, byte c, byte d, byte e)
    return d * 10 + e
end
proc main()
    r = outer(1, 2, 3, 4, inner(2))
end
;; expect r = 47

;; case struct-argument-in-front-of-a-call  rule: CALL-13, DECL-10
; a is stored before mk() runs; the struct variable of mk() must not take its place
struct Pt
    byte x
    byte y
end
Pt p = {1, 2}
byte r
func Pt mk(byte v)
    Pt t
    t.x = v
    t.y = v + 1
    return t
end
func byte outer(Pt a, Pt b)
    return a.x * 10 + b.y
end
proc main()
    r = outer(p, mk(3))
end
;; expect r = 14

;; case recursive-call-as-the-last-statement  rule: CALL-22
; n is not needed behind the inner call: no warning
byte r = 0
proc down(byte n)
    r += 1
    if n > 0
        down(n - 1)
    end
end
proc main()
    down(3)
end
;; expect r = 4


;; case local-keeps-its-value-during-a-call-of-a-call  rule: DECL-10
; a() calls b(): keep must not share its place with the variables of b() either
byte r, s
func byte b(byte v)
    byte w = v + 1
    byte x = w + 1
    return x
end
func byte a(byte v)
    return b(v) + 1
end
proc main()
    byte keep = 5
    r = a(1)
    s = keep
end
;; expect r = 4, s = 5

;; case recursion-through-two-other-routines  rule: CALL-22
; f calls g, g calls h, h calls f again: n is overwritten, also over two steps
byte r
func byte f(byte n)
    if n == 0
        return 1
    end
    return g(n - 1) + n
end
func byte g(byte n)
    return h(n)
end
func byte h(byte n)
    return f(n)
end
proc main()
    r = f(0)
end
;; warning 7:5: Recursive call of 'G' overwrites N of 'F', which is needed after the call (local variables are not stored on a stack)
;; expect r = 1

;; case recursion-needs-an-argument-of-another-function  rule: CALL-22
byte r
func byte twice(byte a)
    return a * 2
end
func byte down(byte n)
    if n == 0
        return 1
    end
    return down(n - 1) + twice(n)
end
proc main()
    r = down(0)
end
;; expect r = 1
;; warning 9:5: Recursive call of 'DOWN' overwrites N of 'DOWN', which is needed after the call (local variables are not stored on a stack)

;; case comma-behind-the-last-parameter  rule: CALL-4
proc f(byte a,)
end
proc main()
end
;; error 1:15: Expected type for parameter, got ')'

;; case computed-arguments-in-registers-and-in-memory  rule: CALL-15
; a, b and c are in A, X and Y; the sum for d is computed when they are known already
byte r[4]
proc f(byte a, byte b, byte c, byte d)
    r[0] = a
    r[1] = b
    r[2] = c
    r[3] = d
end
proc main()
    byte p = 10
    byte q = 20
    f(p + 1, q + 2, p + q, q - p)
end
;; expect r = {11, 22, 30, 10}

;; case computed-arguments-behind-a-plain-one  rule: CALL-15
; n is loaded at the end; the word sum has to leave Y alone or wait on the stack
byte r[3]
word w
byte b
proc f(byte a, byte x, byte y)
    r[0] = a
    r[1] = x
    r[2] = y
end
proc g(word a, byte y)
    w = a
    b = y
end
proc main()
    byte n = 7
    byte p = 10
    word v = $12F0
    f(n, p + 1, p + 2)
    g(v + 1, p + 5)
    g(v + v, p + 6)
end
;; expect r = {7, 11, 12}, w = $25E0, b = 16

;; case plain-arguments-in-front-of-a-call-that-does-not-change-them  rule: CALL-15, DECL-10
; nothing has to wait on the stack: next() changes only its own variables, which have other places than the parameters of f
byte r[5]
word s
func byte next(byte v)
    byte t1 = v + 1
    byte t2 = t1 + 1
    word t3 = t2 + 1
    return t1 + t2 + t3
end
proc f(byte a, byte b, byte c, byte d, word e, byte x)
    r[0] = a
    r[1] = b
    r[2] = c
    r[3] = d
    r[4] = x
    s = e
end
proc main()
    byte n = 7
    word m = $1234
    f(n, 1, 3, n + 2, m + 3, next(3))
end
;; expect r = {7, 1, 3, 9, 15}, s = $1237
;; code main =0 \b(PLA|PLX|PLY)$

;; case argument-changed-by-a-later-call-of-another-routine-that-calls-it  rule: CALL-22
; g() calls f() again: the value for d waits until all arguments are known
byte sum = 0
byte last
func byte g(byte v)
    if v == 0
        return 5
    end
    f(0, 0, 0, 100, 0)
    return v
end
proc f(byte a, byte b, byte c, byte d, byte e)
    sum += d
    last = d
end
proc main()
    byte n = 7
    f(1, 2, 3, n + 1, g(1))
end
;; expect sum = 108, last = 8

;; case parameter-read-through-a-pointer-by-an-argument  rule: CALL-22, ADDR-1
; look() reads d, which has the value of this call until all arguments of the next one are known
byte r
byte ^gp
func byte look()
    return gp^
end
proc f(byte a, byte b, byte c, byte d, byte e)
    if a == 0
        r = d * 10 + e + b + c
        return
    end
    gp = @d
    f(0, 0, 0, 9, look())
end
proc main()
    f(1, 0, 0, 5, 0)
end
;; expect r = 95

;; case own-call-with-a-list-that-does-not-read-the-parameter  rule: CALL-22, STRUCT-15
; nothing waits on the stack; a variable of the caller with the name of the parameter is another one
struct Pt
    byte x
    byte y
end
byte r[4]
proc f(byte n, Pt p)
    if n == 0
        r[0] = p.x
        r[1] = p.y
        return
    end
    f(0, {n + 3, n + 4})
end
proc g(byte v)
    Pt p
    p.x = v
    p.y = v + 1
    f(0, {p.y, p.x})
end
proc main()
    f(1, {8, 9})
    r[2] = r[0]
    r[3] = r[1]
    g(20)
end
;; expect r = {21, 20, 4, 5}
;; code F =0 \bPL[AXY]$
;; code G =0 \bPL[AXY]$

;; case own-call-that-passes-its-parameter-on  rule: CALL-22
; d stays as it is, so the value for e can be stored at once
byte r
proc f(byte a, byte b, byte c, byte d, byte e)
    if a == 0
        r = d + e
        return
    end
    f(0, b, c, d, d + 1)
end
proc main()
    f(1, 2, 3, 40, 0)
end
;; expect r = 81
;; code F =0 \bPL[AXY]$

;; case address-as-an-argument-beside-a-call  rule: CALL-15, ADDR-1
byte v = 6
byte r
func byte next(byte n)
    v += 1
    return n + 1
end
proc add(byte ^p, byte n)
    r = p^ + n
end
proc main()
    add(@v, next(3))
end
;; expect r = 11
;; code main =0 \bPL[AXY]$

;; case division-in-front-of-other-arguments  rule: CALL-15
; the routine for the division needs X and Y
byte r[3]
proc f(byte a, byte b, byte c)
    r[0] = a
    r[1] = b
    r[2] = c
end
proc main()
    byte x = 100
    byte y = 7
    f(x / y, y + 1, x + 1)
end
;; expect r = {14, 8, 101}

;; case argument-that-calls-the-routine-through-its-address  rule: CALL-22, ADDR-8
; The asm block of g calls f through a pointer and writes its parameters in memory: the value of x has to wait
word vector = @f
byte x = 50
byte r, s
func byte f(byte a, byte b, byte c, byte d, byte e)
    return a + b + c + d - e
end
func byte g()
    asm
        lda #9
        sta _F$D
        sta _F$E
        lda #1
        jsr @call
        jmp @done
    @call:
        jmp (_VECTOR)
    @done:
    end
    return 3
end
proc main()
    r = f(1, 2, 3, x, g())
    s = f(1, 2, 3, x, r)
end
;; expect r = 53
;; expect s = 3

;; case argument-that-calls-the-routine-that-changes-its-parameter  rule: CALL-22, ADDR-8
; g() calls f() through a pointer, and f() adds 1 to its own parameter d: the value of x has to wait until g() has run
;; expect r = 54
word vector = @f
byte x = 50
byte r
func byte f(byte a, byte b, byte c, byte d, byte e)
    d += 1
    return a + b + c + d - e
end
func byte g()
    asm
        jsr @call
        jmp @done
    @call:
        jmp (_VECTOR)
    @done:
    end
    return 3
end
proc main()
    r = f(0, 0, 0, 0, 0)
    r = f(1, 2, 3, x, g())
end

;; case plain-argument-in-front-of-calls  rule: EXPR-23
; Arguments for registers that nothing changes are loaded last, the computed ones wait on the stack
byte x = 5, y = 9
word w = $1234
word r1, r2, r3
func byte twice(byte n)
    return n * 2
end
func word join(byte a, byte b)
    return a * 256 + b
end
func word add(word a, byte b)
    return a + b
end
proc main()
    r1 = join(x, twice(3))
    r2 = add(w, twice(y))
    r3 = join(-x, y - 1)
end
;; expect r1 = $0506, r2 = $1246, r3 = $FB08

;; case arguments-computed-from-a-negative-value-and-a-sum  rule: CALL-6, EXPR-15
byte r[2], b = 5, i = 2
proc two(byte a, byte c)
    r[0] = a
    r[1] = c
end
proc main()
    two(-b, i + 1)
end
;; expect r = {251, 3}

;; case variable-that-the-called-routine-writes-first  rule: PROG-7
; -O1: `whole` and `deep` give g a value of their own before anybody reads it, so the first two assignments to g are not stored
;; expect n = {7, 9, 4, 1}
;; code main =0 #\$(63|62)\b
;; code main =1 #\$04
;; code main =1 #\$01
;; only O1, 6502-O1
byte g, k = 0
byte n[4]

proc whole()
    g = 7
    n[0] = g
end

proc deep()
    whole()
    g = 9
    n[1] = g
end

proc sometimes()
    if k
        g = 5
    end
    n[2] = g
end

proc in_a_loop()
    byte i
    for i = 0 to k + 1
        n[3] = g
        g = 6
    end
end

proc main()
    g = 99
    whole()
    g = 98
    deep()
    g = 4
    sometimes()
    g = 1
    in_a_loop()
    g = 0
end

;; case local-variable-beside-the-one-of-a-called-routine  rule: PROG-7, FOR-3
; -O1: i and t can share a place; work() writes t before it reads it, so the last value of i is not stored in front of the call
;; expect n = 5
;; code main =0 ST. _MAIN\$I
;; only O1, 6502-O1
byte n = 0

proc other()
    n += 1
end

proc work()
    byte t
    t = n + 1
    other()
    n += t
end

proc main()
    byte i
    for i = 1 to 100
        n = n ^ 1
    end
    work()
    n += 1
end

;; case bytes-of-an-argument-that-nobody-reads  rule: PROG-7, CALL-13
; -O1: `take` reads the low word of its parameter, the upper two bytes are not computed
;; expect w = $1235
;; code main =2 \bADC\b
;; only O1, 6502-O1
long l = $00011234
word w

proc take(long x)
    w = loww(x)
end

proc main()
    take(l + 1)
end
