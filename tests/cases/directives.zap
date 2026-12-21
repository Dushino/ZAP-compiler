; Directives for messages inside of routines.

;; case error-in-a-routine  rule: DIR-9
byte a
proc main()
    a = 1

    .error "stop"
end
;; error 5:5: stop

;; case warning-first  rule: DIR-10
byte a
proc main()
    .warning "hi"
    a = 1
end
;; warning 3:5: hi
;; expect a = 1

;; case behind-a-statement  rule: DIR-10
; The name of a directive with a string behind it is never a field.
struct Point
    byte x
    byte error
end
byte a, b, c, d, e
byte t[3] = {5, 6, 7}
Point p
Point ^q = @p
byte ^r = @b
func byte f(byte n)
    return n
end
func Point g()
    return p
end
proc nothing()
end
proc main()
    p.error = 9
    a = f(5)
    .info "1"
    b = a
    .warning "2"
    c = t[1]
    .warning "3"
    d = r^
    .warning "4"
    e = (a + b)
    .warning "5"
    nothing()
    .warning "6"
    q^.x = q^.error
    .warning "7"
    b = g().error
    .info "8"
    if a == b
        .warning "9"
        a = 0
    end
end
;; info 22:5: 1
;; warning 24:5: 2
;; warning 26:5: 3
;; warning 28:5: 4
;; warning 30:5: 5
;; warning 32:5: 6
;; warning 34:5: 7
;; info 36:5: 8
;; warning 38:9: 9
;; expect a = 5, b = 9, c = 6, d = 5, e = 10

;; case include-inside-a-routine  rule: MOD-4
; The declarations of a file are global: .include stands between them, like .incbin and .module.
byte r
proc main()
    r = 1
    .include "part.zap"
end
;; error 5:5: Unknown directive '.INCLUDE' (assembler directives can only be used in an ASM block)
;; file part.zap
byte shared = 7

;; case symbol-of-the-processor  rule: DIR-3
;; only default, O1
.ifdef 6502
byte cpu = 1
.else
byte cpu = 2
.endif
.ifdef 65C02
byte other = 3
.else
byte other = 4
.endif
proc main()
end
;; expect cpu = 2, other = 3
