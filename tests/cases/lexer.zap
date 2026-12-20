; Names, numbers, comments, ends of lines.

;; case line-ends  rule: LEX-13, LEX-14
; A statement can go on in the next line, and a line can have several statements.
byte a = 1, b = 2, sum, both
byte ^p = @b
byte other
proc main()
    sum = a +
        b +
        10
    a = 7 b = 5
    both = a ^ b
    other = p^
    a = 1
end
;; expect sum = 13, both = 2, other = 5, a = 1

;; case name-with-a-letter-of-another-alphabet  rule: PROG-9
byte čas
proc main()
end
;; error 1:6: Unknown character: č

;; case letter-of-another-alphabet-inside-of-a-name  rule: PROG-9
byte malá
proc main()
end
;; error 1:9: Unknown character: á

;; case comment-in-another-alphabet  rule: PROG-9
/* Příliš žluťoučký kůň */
byte a = 5          ; úpěl ďábelské ódy
proc main()
end
;; expect a = 5

;; case position-of-a-global-with-the-name-of-a-local  rule: DECL-3
; A local variable of a function does not hide the place of the global one in a message.
static byte x = 1
func byte f()
    byte x = 2
    return x
end
proc main()
end
;; error 2:13: STATIC modifier can only be used on local variables
