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
