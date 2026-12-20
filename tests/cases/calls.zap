; Calls of procedures and functions: the checks of their arguments.

;; case wide-argument-in-a-function  rule: ARG-WIDTH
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

;; case scalar-for-a-struct  rule: ARG-STRUCT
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

;; case struct-for-a-number  rule: ARG-STRUCT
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

;; case another-struct  rule: ARG-STRUCT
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

;; case recursion  rule: CALL-RECURSION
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

;; case return-mismatch  rule: RETURN-TYPE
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
