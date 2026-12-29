; Directives for messages inside of routines.

;; case dot-without-a-name  rule: DIR-7
. 5
proc main()
end
;; error 1:3: Expected identifier after '.'

;; case incbin-without-a-string  rule: DIR-8
.incbin data
proc main()
end
;; error 1:9: Expected string after .incbin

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

;; case error-of-a-conditional-in-an-included-file  rule: MOD-4, DIR-6
; The place is in the file with the mistake.
.include "part.zap"
proc main()
end
;; error part.zap:2:1: Unexpected .endif without .ifdef/.ifndef
;; file part.zap
byte shared
.endif

;; case module-inside-a-routine  rule: MOD-1
.include "m.zap"
byte r
proc main()
    r = f()
end
;; error m.zap:2:5: Unknown directive '.MODULE' (assembler directives can only be used in an ASM block)
;; file m.zap
func byte f()
    .module "m"
    return 5
end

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

;; case conditions-and-nesting  rule: DIR-1, DIR-7
;; flags -D OUTER
.define INNER
.IfDef OUTER
    .ifndef INNER
const byte A = 1
    .ELSE
const byte A = 2
    .endif
.else
const byte A = 3
.EndIf
.ifndef NOTHING
const byte B = 4
.endif
byte ra, rb
proc main()
    ra = A
    rb = B
end
;; expect ra = 2, rb = 4

;; case define-and-undef  rule: DIR-2
.define X
.undef X
.ifdef X
const byte V = 1
.else
const byte V = 2
.endif
.define X
.ifdef X
const byte W = 3
.endif
byte rv, rw
proc main()
    rv = V
    rw = W
end
;; expect rv = 2, rw = 3

;; case symbol-defined-twice  rule: DIR-2
.define X
.define X
proc main()
end
;; error 2:9: Symbol 'X' already defined

;; case symbol-with-a-value  rule: DIR-4
.define X 5
proc main()
end
;; error 1:1: Unexpected text behind .define X (a symbol has no value)

;; case condition-without-a-symbol  rule: DIR-4
.ifdef
.endif
proc main()
end
;; error 1:1: Missing symbol in .ifdef

;; case text-behind-endif  rule: DIR-4
.ifdef X
.endif x
proc main()
end
;; error 2:1: Unexpected text behind .endif

;; case comments-behind-directives  rule: DIR-4, DIR-5
.define X ; a comment
.ifdef X /* another one */
const byte V = 7
.endif ; .endif
byte rv
proc main()
    rv = V
end
;; expect rv = 7

;; case directives-in-comments  rule: DIR-5
; .error "in a line comment"
/* .error "in a block comment"
.ifdef X */
byte v = 1
/*
.define Y
*/
.ifndef Y
byte w = 2
.endif
proc main()
end
;; expect v = 1, w = 2

;; case else-without-ifdef  rule: DIR-6
.else
proc main()
end
;; error 1:1: Unexpected .else without .ifdef/.ifndef

;; case endif-without-ifdef  rule: DIR-6
proc main()
end
.endif
;; error 3:1: Unexpected .endif without .ifdef/.ifndef

;; case second-else  rule: DIR-6
.ifdef X
.else
.else
.endif
proc main()
end
;; error 3:1: Second .else for the conditional in line 1

;; case missing-endif  rule: DIR-6
.ifdef X
proc main()
end
;; error 1:1: Unclosed .ifdef/.ifndef (missing .endif)

;; case directive-of-the-assembler  rule: DIR-7
.segment "DATA"
proc main()
end
;; error 1:1: Unknown directive '.SEGMENT' (assembler directives can only be used in an ASM block)

;; case elseif  rule: DIR-7
.ifdef X
.elseif Y
.endif
proc main()
end
;; error 2:1: Unknown directive '.ELSEIF' (use .else and another .ifdef)

;; case incbin-between-routines  rule: DIR-8
;; code * =1 ^\s*\.incbin
byte a = 5
proc main()
    a += 1
end
.incbin "data.bin"
proc other()
end
;; expect a = 6
;; file data.bin
ABC

;; case incbin-does-not-change-the-bytes-of-a-file  rule: DIR-8, PROG-9
;; crlf
;; noeol
; The line ends of a source do not matter, those of other files are data.
byte seen[4]
proc main()
    word at = @other
    seen[0] = peek(at - 4)
    seen[1] = peek(at - 3)
    seen[2] = peek(at - 2)
    seen[3] = peek(at - 1)
end
.incbin "data.txt"
proc other()
    seen[0] = 0
end
;; expect seen = {66, 13, 10, 67}
;; file data.txt
AB
C

;; case incbin-of-a-file-that-does-not-exist  rule: DIR-8
proc main()
end
.incbin "nothing.bin"
;; error 3:1: Error resolving .incbin 'nothing.bin' in incbin-of-a-file-that-does-not-exist.zap: File not found: nothing.bin (searched in: current dir, and 0 include directories)

;; case incbin-inside-of-a-routine  rule: DIR-8
proc main()
    .incbin "data.bin"
end
;; error 2:5: Unknown directive '.INCBIN' (assembler directives can only be used in an ASM block)
;; file data.bin
ABC

;; case conditions-inside-of-an-asm-block  rule: BLOCK-3, DIR-1
; .ifdef belongs to ZAP, .if to the assembler: it stays in the block with its .else and .endif.
.define FAST
byte r
proc main()
    asm
.ifdef FAST
        lda #1
.else
        lda #2
.endif
.if 1 = 1
        clc
        adc #10
.else
        adc #20
.endif
        sta _R
    end
end
;; expect r = 11

;; case asm-block-inside-of-a-condition  rule: DIR-1, BLOCK-3
.define FAST
byte r, s
proc main()
.ifdef FAST
    asm
        lda #3
        sta _R
    end
.else
    r = 4
.endif
.ifndef FAST
    s = 1
.else
    s = 2
.endif
end
;; expect r = 3, s = 2

;; case define-with-a-text-in-an-asm-block  rule: BLOCK-4, DIR-2
; A macro of the assembler, and a symbol of ZAP as well.
byte r
proc main()
    asm
        lda #0
.define VALUE 7
        lda #VALUE
        sta _R
    end
end
.ifdef VALUE
byte s = 1
.endif
;; expect r = 7, s = 1

;; case symbol-that-is-not-a-name  rule: DIR-4
.define A.B
proc main()
end
;; error 1:1: Invalid symbol 'A.B' (letters, digits and _ only; a symbol has no value)

;; case comment-between-two-words  rule: LEX-7
; A comment separates words like a blank.
byte/**/a = 5
byte b = 1 /* c */+ 2
proc main()
end
;; expect a = 5, b = 3

;; case comment-without-end-in-the-middle-of-a-line  rule: LEX-7
;; error 4:12: Missing */ at EOF
proc main()
end
byte a = 1 /* not closed

;; case comment-that-goes-on-behind-a-directive  rule: DIR-4, DIR-5
.define X /* the comment
goes on */
/* another one
*/ .ifdef X
byte a = 1
.endif
proc main()
end
;; expect a = 1

;; case conditions-inside-of-an-inactive-part  rule: DIR-1
; Nothing of a part that is not compiled is compiled, also not the .else of a condition inside of it.
.define YES
const byte V = 1
.ifdef NO
.ifdef YES
const byte V = 2
.endif
.ifdef OTHER
.else
const byte V = 3
.endif
.define LATER
.endif
.ifdef LATER
const byte W = 4
.else
const byte W = 5
.endif
byte rv, rw
proc main()
    rv = V
    rw = W
end
;; expect rv = 1, rw = 5

;; case directives-next-to-comments  rule: DIR-5, LEX-7
/* a comment */.define X
.define/**/Y
.ifdef X
.ifdef Y
byte a = 1
.endif
.endif
proc main()
end
;; expect a = 1

;; case comment-without-end-in-a-condition  rule: LEX-7, DIR-6
;; error 5:12: Missing */ at EOF
.ifndef X
proc main()
end
byte a = 1 /* not closed

;; case asm-block-that-ends-inside-of-a-condition  rule: DIR-1, BLOCK-3
; Behind .endif the state of the compiled part counts: the asm block has ended, .define with a value is an error again.
.define YES
byte r, s
proc main()
    asm
        lda #4
.ifdef YES
        sta _R
    end
.else
        sta _S
.endif
.define X 5
    s = 1
end
;; error 13:1: Unexpected text behind .define X (a symbol has no value)

;; case empty-asm-block-in-one-line  rule: BLOCK-1, DIR-4
; The block has ended in its line: the next line is no assembler.
proc main()
    asm end
.define X 5
end
;; error 4:1: Unexpected text behind .define X (a symbol has no value)

;; case symbol-defined-in-an-asm-block-and-used-as-a-label  rule: BLOCK-4
; .define with one word is for ZAP only: the assembler does not see it, so READY stays a label.
byte r
proc main()
    asm
.define READY
        lda #9
        jmp READY
READY:  sta _R
    end
end
;; expect r = 9

;; case comments-at-directives-of-an-inactive-part  rule: DIR-5, LEX-7
; A comment that begins or ends at a directive of a part that is not compiled stays out, too.
.ifdef NO
/* one
*/ .define X
.define Y /* two
three */
.endif
byte a = 1
proc main()
end
;; expect a = 1

;; case two-conditions-without-endif  rule: DIR-6
; The inner one is reported.
.ifdef A
.ifdef B
proc main()
end
;; error 3:1: Unclosed .ifdef/.ifndef (missing .endif)

;; case error-directive  rule: DIR-9
; from the older test 111-error-directive
.error "This is an error"

proc main()

end
;; error 2:1: This is an error
