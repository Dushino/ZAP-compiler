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

;; case no-break-space-between-words  rule: PROG-9
byte b
proc main()
end
;; error 1:5: Unknown character: U+00A0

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

;; case upper-and-lower-case  rule: LEX-1
; Keywords and names in any case: myVar and MYVAR are one variable.
byte myVar = 3
PROC Main()
    MYVAR += myvar
    If MyVar == 6 MyVar = 7 End
EnD
;; expect myvar = 7

;; case same-name-in-another-case  rule: LEX-1, LEX-3
byte count
word COUNT
proc main()
end
;; error 2:6: Variable 'COUNT' already defined

;; case name-of-a-type-in-the-line-below-its-keyword  rule: LEX-13, LEX-3
; The types are used in front of their definition.
Point p
Mode m = Mode.ON
struct
Point
    byte x
    byte y
end
enum byte
Mode
    OFF
    ON
end
proc main()
    p.x = m
    p.y = m + 1
end
;; expect p = {1, 2}, m = 1

;; case names-of-different-kinds  rule: LEX-3
struct Point
    byte x
end
proc point()
end
proc main()
end
;; error 4:1: Procedure 'POINT' conflicts with existing struct

;; case strings-keep-their-case  rule: LEX-2, CHAR-1
byte t[] = "aB"
byte c = 'a', d = 'A'
proc main()
end
;; expect t = {97, 66, 0}, c = 97, d = 65

;; case local-names-hide-global-ones  rule: LEX-4
byte n = 1, r1 = 0, r2
func byte f(byte n)
    return n * 10
end
proc main()
    byte r1 = 5
    r2 = f(2) + r1 + n
end
;; expect n = 1, r1 = 0, r2 = 26

;; case names-of-hidden-variables-of-a-for-loop  rule: PROG-10, FOR-6
; every name without `_` in front is free for the user: the hidden bound and step of the loop have other ones
byte arr[4], last
byte n = 5, k = 0
func byte g()
    n = n + 1
    return n - 3
end
proc main()
    byte for_end_1 = 7
    byte for_step_2 = 20
    byte i
    for i = 0 to g() step k + 1
        arr[i] = for_end_1
        for_end_1 = for_end_1 + 1
        for_step_2 = for_step_2 + 1
    end
    arr[3] = for_step_2
    last = for_end_1
end
;; expect arr = {7, 8, 9, 23}, last = 10, n = 6

;; case names-of-return-buffers  rule: PROG-10, CALL-20
; the result of a struct function waits in a buffer whose name nobody else can have
struct Pt
    byte x
    byte y
end
Pt retbuf_f
byte r1, r2
func Pt f(byte a)
    Pt p
    p.x = a
    p.y = a + 1
    return p
end
proc main()
    Pt q
    retbuf_f.x = 50
    retbuf_f.y = 60
    q = f(3)
    r1 = q.x + q.y
    r2 = retbuf_f.x + retbuf_f.y
end
;; expect r1 = 7, r2 = 110

;; case enum-and-struct-behind-a-local-of-their-name  rule: LEX-5
enum Mode
    SLOW = 3
end
struct Point
    byte x
    word y
end
byte r1, r2
proc main()
    byte mode = 7
    word point = 9
    r1 = Mode.SLOW + mode
    r2 = sizeof(Point) + low(point)
end
;; expect r1 = 10, r2 = 12

;; case local-struct-with-the-name-of-an-enum  rule: LEX-5
; A local struct variable wins: Mode.SLOW is its field.
struct Pair
    byte slow
    byte fast
end
enum Mode
    SLOW = 3
end
byte r
proc main()
    Pair mode = {20, 30}
    r = Mode.SLOW
end
;; expect r = 20

;; case line-comments  rule: LEX-6
byte a = 1 ; behind a declaration
; a line of its own
proc main() ; behind the head
    a += 2 ; behind a statement ; with another ;
end ; behind the end
;; expect a = 3

;; case block-comments  rule: LEX-7
byte a = 1 /* one
two */, b = /* inside */ 2
proc main() /* behind */
    a += /* in an expression */ b
/* a line of its own */
end
;; expect a = 3, b = 2

;; case block-comment-inside-of-another  rule: LEX-7
; The first */ ends the comment: the rest is code.
proc main()
    /* outer /* inner */ still */
end
;; error 3:32: Expected '=', got '*'

;; case block-comment-without-end  rule: LEX-7
;; error 4:1: Missing */ at EOF
proc main()
end
/* not closed

;; case forms-of-numbers  rule: LEX-8, LEX-9
byte a = 42, b = $2A, c = 0x2A, d = %101010, e = 0b101010, f = 0X2a, g = $2a, h = 0B101010
byte z1 = 007, z2 = $0010, z3 = 0b0001, z4 = 000, z5 = %00011
proc main()
end
;; expect a = 42, b = 42, c = 42, d = 42, e = 42, f = 42, g = 42, h = 42, z1 = 7, z2 = 16, z3 = 1, z4 = 0, z5 = 3

;; case largest-numbers  rule: LEX-10
long a = 4294967295, b = $FFFFFFFF, c = 0b11111111111111111111111111111111, d = 0000000004294967295
proc main()
end
;; expect a = $FFFFFFFF, b = $FFFFFFFF, c = $FFFFFFFF, d = $FFFFFFFF

;; case decimal-number-above-32-bits  rule: LEX-10
long a = 4294967296
proc main()
end
;; error 1:10: Number 4294967296 does not fit in 32 bits

;; case hexadecimal-number-above-32-bits  rule: LEX-10
long a = $100000000
proc main()
end
;; error 1:10: Number $100000000 does not fit in 32 bits

;; case binary-number-above-32-bits  rule: LEX-10
long a = %100000000000000000000000000000000
proc main()
end
;; error 1:10: Number %100000000000000000000000000000000 does not fit in 32 bits

;; case number-with-many-digits  rule: LEX-10
; More digits than Python converts at once.
long a = 0
proc main()
    a = 9999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999
end
;; error 4:9: Number 999999999999999999999999999999999999… does not fit in 32 bits

;; case percent-behind-a-value  rule: LEX-11
byte a = 17, r1, r2, r3, r4, r5
byte arr[2] = {9, 23}
proc main()
    r1 = a%10
    r2 = 23%10
    r3 = (a)%10
    r4 = arr[1]%10
    r5 = a%%101
end
;; expect r1 = 7, r2 = 3, r3 = 7, r4 = 3, r5 = 2

;; case percent-as-a-binary-number  rule: LEX-12
byte a = 5, r1, r2, r3, r4, r5
proc main()
    r1 = a + %10
    r2 = a ^ %11
    r3 = %10 + 1
    r4 = -%11 + 10
    r5 = %1 + 1
end
;; expect r1 = 7, r2 = 6, r3 = 3, r4 = 7, r5 = 2

;; case letters-behind-a-number  rule: LEX-8
; as in C: `0b101word` is no number followed by a new declaration
word w1 = 0b101word w2 = 5
proc main()
end
;; error 2:16: Invalid character 'w' in number

;; case underscore-behind-a-number  rule: LEX-8
byte a = 5_
proc main()
end
;; error 1:11: '_' is not allowed as first character

;; case digit-behind-a-binary-number  rule: LEX-8
byte b = 0b12
proc main()
end
;; error 1:13: Invalid character '2' in number

;; case hexadecimal-without-digits  rule: LEX-8
byte a = $
proc main()
end
;; error 1:10: Hexadecimal digit expected

;; case zero-x-without-digits  rule: LEX-8
byte a = 0xG
proc main()
end
;; error 1:10: Hexadecimal digit expected

;; case zero-b-without-digits  rule: LEX-8
byte a = 0b2
proc main()
end
;; error 1:10: Binary digit expected

;; case character-literal-with-two-characters  rule: CHAR-2
byte a = 'AB'
proc main()
end
;; error 1:12: Expected closing quote in character literal

;; case empty-character-literal  rule: CHAR-2
byte a = ''
proc main()
end
;; error 1:12: Expected closing quote in character literal

;; case character-literal-at-the-end-of-a-line  rule: CHAR-10
byte a = '
proc main()
end
;; error 1:10: Missing end of character literal

;; case text-that-looks-like-assembler  rule: CHAR-3, CHAR-8
; The names and the sums of the compiler are not looked for in the texts of the user.
byte text[22] = ""
proc main()
    byte ^p
    byte i = 0
    p = "TMP0+1+2 #<a+3 \"MUL32"
    while p[i]
        text[i] = p[i]
        i += 1
    end
end
;; expect text = {'T', 'M', 'P', '0', '+', '1', '+', '2', ' ', '#', '<', 'a', '+', '3', ' ', '"', 'M', 'U', 'L', '3', '2', 0}

;; case escapes  rule: CHAR-4, CHAR-8
byte n = '\n', t = '\t', z = '\0', dq = '\"', sq = '\'', bs = '\\'
byte s[] = "a\0b\"\'\\\n\t"
proc main()
end
;; expect n = 10, t = 9, z = 0, dq = 34, sq = 39, bs = 92, s = {97, 0, 98, 34, 39, 92, 10, 9, 0}

;; case hexadecimal-escapes  rule: CHAR-5
byte a = '\x4', b = '\x41', c = '\xff', d = '\x0'
byte s[] = "\x41F\x9B"
proc main()
end
;; expect a = 4, b = 65, c = 255, d = 0, s = {65, 70, 155, 0}

;; case hexadecimal-escape-without-digits  rule: CHAR-5
byte a = '\xG'
proc main()
end
;; error 1:11: Expected hex digit after \x

;; case octal-escapes  rule: CHAR-6
byte a = '\7', b = '\101', c = '\377', d = '\012', e = '\0'
byte s[] = "\1234\08"
proc main()
end
;; expect a = 7, b = 65, c = 255, d = 10, e = 0, s = {83, 52, 0, 56, 0}

;; case octal-escape-above-255  rule: CHAR-6
byte a = '\400'
proc main()
end
;; error 1:11: Octal escape out of range (0-377): \400

;; case binary-escapes  rule: CHAR-7
byte a = '\b1', b = '\b11111111', c = '\b01000001'
byte s[] = "\b111111111\b0"
proc main()
end
;; expect a = 1, b = 255, c = 65, s = {255, 49, 0, 0}

;; case binary-escape-without-digits  rule: CHAR-7
byte a = '\b2'
proc main()
end
;; error 1:11: Unknown escape sequence: \b

;; case unknown-escape  rule: CHAR-4
byte s[] = "a\qb"
proc main()
end
;; error 1:14: Unknown escape sequence: \q

;; case character-above-127-in-a-character-literal  rule: CHAR-9
byte a = 'é'
proc main()
end
;; error 1:11: Non-ASCII character in character literal (U+00E9). Use \xE9 escape instead.

;; case character-above-127-in-a-string  rule: CHAR-9
byte s[] = "aé"
proc main()
end
;; error 1:14: Non-ASCII character in string literal (U+00E9). Use \xE9 escape instead.

;; case character-above-255-in-a-string  rule: CHAR-9
byte s[] = "a€"
proc main()
end
;; error 1:14: Non-ASCII character in string literal (U+20AC). A character is one byte, use an \xHH escape.

;; case line-end-inside-of-a-string  rule: CHAR-10
; As in C: a string ends in its line.
byte s[] = "ab
cd"
proc main()
end
;; error 2:12: Missing end of string

;; case string-without-end  rule: CHAR-10
proc main()
end
byte s[] = "ab
;; error 3:12: Missing end of string

;; case escape-at-the-end-of-a-line  rule: CHAR-10
byte s[] = "ab\
cd"
proc main()
end
;; error 1:12: Missing end of string

;; case byte-order-mark  rule: PROG-9
﻿byte a = 5
proc main()
end
;; expect a = 5

;; case name-beginning-with-an-underscore  rule: PROG-10
byte _x
proc main()
end
;; error 1:6: '_' is not allowed as first character

;; case modifier-without-a-name  rule: MODIF-1
byte x #1
proc main()
end
;; error 1:8: Expected identifier after '#'

;; case modifiers-and-a-comment-behind-asm  rule: ASM-4, ASM-6, MODIF-1
byte r
proc set() #asm #keep	#NoExport ; the body begins in the next line
    lda #5
    sta _R
    rts
end
proc main()
    set()
end
;; expect r = 5

;; case text-behind-asm  rule: ASM-6
byte r
proc set() #asm xyz
    rts
end
proc main()
    set()
end
;; error 2:17: Only modifiers and a comment can follow #ASM in its line

;; case asm-block-without-end  rule: BLOCK-5
byte r
proc main()
    asm
        lda #5
        sta _R
;; error 3:8: Missing END for ASM block

;; case operators-of-two-and-three-characters  rule: LEX-13, ASSIGN-1
byte a = 3, b = 200, r1, r2, r3
proc main()
    a <<= 2 b >>= 3 a += 1 a -= 2 a *= 3 a /= 2 a %= 7 a &= $F a |= $10 a ^= 1
    r1 = (a == 16) + (a != 16) * 2 + (a <= 17) * 4 + (a >= 18) * 8 + (a < b) * 16 + (b > a) * 32
    r2 = (a << 1) + (b >> 1) + ((a && b) || 0)
    r3 = $ff - 0xfe + 0xA0 - $A0
end
;; expect a = 19, b = 25, r1 = 58, r2 = 51, r3 = 1

;; case comments-of-few-characters  rule: LEX-7
byte a = 1 /**/ + 2
/*/ still a comment */
proc main()
end
;; expect a = 3

;; case boundaries-of-ascii  rule: CHAR-9
; U+007F is the last character that can stand in a string.
byte s[] = "a"
proc main()
end
;; expect s = {97, 127, 0}

;; case character-128  rule: CHAR-9
byte s[] = "a"
proc main()
end
;; error 1:14: Non-ASCII character in string literal (U+0080). Use \x80 escape instead.

;; case character-255  rule: CHAR-9
byte s[] = "ÿ"
proc main()
end
;; error 1:13: Non-ASCII character in string literal (U+00FF). Use \xFF escape instead.

;; case character-256  rule: CHAR-9
byte s[] = "Ā"
proc main()
end
;; error 1:13: Non-ASCII character in string literal (U+0100). A character is one byte, use an \xHH escape.

;; case number-of-40-characters-in-a-message  rule: LEX-10
long a = %100000000000000000000000000000000000000
proc main()
end
;; error 1:10: Number %100000000000000000000000000000000000000 does not fit in 32 bits

;; case number-of-41-characters-in-a-message  rule: LEX-10
long a = %1000000000000000000000000000000000000000
proc main()
end
;; error 1:10: Number %10000000000000000000000000000000000… does not fit in 32 bits

;; case number-with-very-many-digits  rule: LEX-10
; More digits than int() of Python converts (4300).
long a = 99999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999
proc main()
end
;; error 2:10: Number 999999999999999999999999999999999999… does not fit in 32 bits

;; case percent-at-the-beginning-of-a-file  rule: LEX-12
%1
proc main()
end
;; error 1:1: Expected declaration, PROC, FUNC, STRUCT, or UNION

;; case percent-without-binary-digits  rule: LEX-12
byte a = %2
proc main()
end
;; error 1:10: Expected expression, got '%'

;; case numbers-with-an-odd-number-of-digits  rule: LEX-8
byte r1 = (0x5), r2 = (0b1), r3 = (5)
word w1 = $123, w2 = 0x123, w3 = 0b101, w4 = 123, w5 = %10101
proc main()
end
;; expect r1 = 5, r2 = 1, r3 = 5, w1 = $123, w2 = $123, w3 = 5, w4 = 123, w5 = 21

;; case modifier-with-digits-and-underscores  rule: MODIF-7
byte x #keep_2
proc main()
end
;; error 1:8: Unsupported declaration modifier 'KEEP_2'

;; case asm-routine-without-end  rule: BLOCK-5, ASM-6
proc set() #asm
    rts
;; error 2:1: Missing END for ASM block

;; case file-without-a-line-end  rule: LEX-15
;; noeol
;; expect a = 3
byte b = 3
proc main()
end
byte a = b

;; case file-ending-with-numbers  rule: LEX-15
;; noeol
;; expect a = 42, b = 31, c = 31, d = 5, e = 65, f = 5
proc main()
end
byte a = 42, b = $1F, c = 0x1F, d = 0b101, e = 'A', f = %101

;; case file-ending-with-a-hexadecimal-number  rule: LEX-15
;; noeol
;; expect b = 31
proc main()
end
byte b = $1F

;; case file-ending-with-zero-x  rule: LEX-15
;; noeol
;; expect b = 31
proc main()
end
byte b = 0x1F

;; case file-ending-with-zero-b  rule: LEX-15
;; noeol
;; expect b = 5
proc main()
end
byte b = 0b101

;; case file-ending-with-a-binary-number  rule: LEX-15
;; noeol
;; expect b = 5
proc main()
end
byte b = %101

;; case file-ending-with-a-decimal-number  rule: LEX-15
;; noeol
;; expect b = 42
proc main()
end
byte b = 42

;; case file-ending-with-a-modifier  rule: LEX-15
;; noeol
;; expect b = 5
proc main()
end
byte b = 5 #keep

;; case file-ending-with-a-comment  rule: LEX-15
;; noeol
;; expect b = 5
byte b = 5
proc main()
end ; the last line

;; case file-ending-with-the-end-of-asm  rule: LEX-15
;; noeol
;; expect b = 5
byte b
proc main()
    asm
        lda #5
        sta _B
    end
end

;; case routine-without-end-at-the-end-of-a-file  rule: LEX-15
;; noeol
;; error 4:14: Expected END, got end of file
proc main()
    byte a = 1

;; case string-at-the-end-of-a-file  rule: LEX-15, CHAR-10
;; noeol
;; error 5:12: Missing end of string
proc main()
end
byte s[] = "ab

;; case escape-at-the-end-of-a-file  rule: LEX-15, CHAR-10
;; noeol
;; error 5:12: Missing end of string
proc main()
end
byte s[] = "ab\

;; case character-literal-at-the-end-of-a-file  rule: LEX-15, CHAR-10
;; noeol
;; error 5:10: Missing end of character literal
proc main()
end
byte c = '

;; case escape-of-a-character-at-the-end-of-a-file  rule: LEX-15, CHAR-10
;; noeol
;; error 5:10: Missing end of character literal
proc main()
end
byte c = '\

;; case escapes-at-the-end-of-a-file  rule: LEX-15, CHAR-5
;; noeol
;; error 5:14: Expected closing quote in character literal
proc main()
end
byte c = '\x4

;; case binary-escape-at-the-end-of-a-file  rule: LEX-15, CHAR-7
;; noeol
;; error 5:14: Expected closing quote in character literal
proc main()
end
byte c = '\b1

;; case octal-escape-at-the-end-of-a-file  rule: LEX-15, CHAR-6
;; noeol
;; error 5:14: Expected closing quote in character literal
proc main()
end
byte c = '\12

;; case comment-at-the-end-of-a-file  rule: LEX-15, LEX-7
;; noeol
;; error 5:1: Missing */ at EOF
proc main()
end
/* not closed

;; case sharp-at-the-end-of-a-file  rule: LEX-15
;; noeol
;; error 5:8: Expected identifier after '#'
proc main()
end
byte x #

;; case operator-at-the-end-of-a-file  rule: LEX-15
;; noeol
;; error 5:12: Expected expression, got end of file
proc main()
end
byte x = 1 +

;; case asm-head-at-the-end-of-a-file  rule: LEX-15, BLOCK-5
;; noeol
;; error 5:20: Missing END for ASM block
proc main()
end
proc f() #asm #keep

;; case operators-without-spaces  rule: LEX-13
byte a=3,b=200,r1,r2,r3
proc main()
    a<<=2 b>>=3 a+=1 a-=2 a*=3
    r1=(a==33)+(a!=33)*2+(a<=33)*4
    r2=a<<1
    r3=a*2+b/5
end
;; expect a = 33, b = 25, r1 = 5, r2 = 66, r3 = 71

;; case digit-of-another-alphabet  rule: PROG-9
byte a = ٣
proc main()
end
;; error 1:10: Unknown character: ٣

;; case if-open-at-the-end-of-a-file  rule: LEX-15
;; error 7:1: Expected END, got end of file
proc main()
    byte x = 1
    if x == 1
        x = 2
    end

;; case escape-of-a-character-at-the-end-of-a-line  rule: CHAR-10
byte c = '\
'
proc main()
end
;; error 1:10: Missing end of character literal

;; case zero-x-at-the-end-of-a-file  rule: LEX-15, LEX-8
;; noeol
;; error 5:10: Hexadecimal digit expected
proc main()
end
byte a = 0x

;; case keyword-as-a-name  rule: LEX-1
; from the older test 124-keyword-as-ident
proc main()
    byte if = 1 ; 'if' is a keyword, not valid identifier
end
;; error 3:10: Expected identifier, got keyword 'IF'

;; case local-names-like-types  rule: LEX-4, LEX-5
; a local array named like a struct, a local struct with the name of its type (from the older test 344)
struct Node
    byte v
    word w
end
enum Color
    RED, GREEN, BLUE
end
byte r1
word r2
proc fields()
    byte node[4]
    node[2] = 6
    r1 = node[2]
end
func word two()
    Node first = {1, 100}
    Node ^p = @first
    Node node = {2, 200}
    byte shade
    shade = Color.BLUE
    return p^.w + node.w + shade
end
proc main()
    fields()
    r2 = two()
end
;; expect r1 = 6, r2 = 302

;; case texts-like-operators-and-keywords  rule: LEX-2
const byte ^p[8] = {"-", "~", "@", "!", "+", "end", "struct", "^"}
byte ^q = "-"
byte r[8]
byte i
proc main()
    for i = 0 to 8
        q = p[i]
        r[i] = q^
    end
end
;; expect r = {45, 126, 64, 33, 43, 101, 115, 94}

;; case text-in-the-place-of-an-operator  rule: LEX-2
byte a = 1, b = 2, c
proc main()
    c = a "+" b
end
;; error 3:15: Expected '^', '[' or '.' after the expression in assignment target

;; case text-with-the-name-of-a-struct  rule: LEX-2
"POINT" p
struct Point
    byte x
end
proc main()
end
;; error 1:1: Expected declaration, PROC, FUNC, STRUCT, or UNION

;; case text-in-the-place-of-a-keyword  rule: LEX-2
byte a = 1
proc main()
    a = 2
"END"
end
;; error 5:1: Expected '^', '[' or '.' after the expression in assignment target

;; case number-in-front-of-a-name  rule: LEX-13
5 x
proc main()
end
;; error 1:1: Expected declaration, PROC, FUNC, STRUCT, or UNION

;; case name-at-the-end-of-the-file  rule: LEX-15
proc main()
end
foo
;; error 3:1: Expected declaration, PROC, FUNC, STRUCT, or UNION, got identifier 'FOO'

;; case return-and-end-in-one-line  rule: LEX-13
byte a = 1, n = 0
proc f()
    if a return end
    n = 7
end
proc main()
    f()
    n += 1
end
;; expect n = 1

;; case text-at-the-beginning-of-a-statement  rule: LEX-13, PTR-15
; the text belongs to the next statement, not to the field
struct Pair
    byte x
    byte y
end
Pair s = {5, 6}
byte b, c
proc main()
    b = s.x
    "abc"[1] = 'b'
    c = s.y
end
;; expect b = 5, c = 6

;; case local-variable-with-the-name-of-its-struct  rule: LEX-4
struct Point
    byte x
    byte y
end
byte n
proc main()
    Point Point = {1, 2}
    Point.x = 7
    n = Point.x + Point.y
end
;; expect n = 9

;; case caret-without-a-type-behind-it  rule: LEX-13
^ 5
proc main()
end
;; error 1:1: Expected declaration, PROC, FUNC, STRUCT, or UNION

;; case operator-where-an-index-ends  rule: EXPR-1
byte a[4]
proc main()
    a[1 ! 2] = 3
end
;; error 3:9: Expected ']', got '!'

;; case line-ends-of-windows  rule: PROG-9, LEX-15, CHAR-3
;; crlf
; The CR belongs to the line end: not to a name of .define, a comment, a text or a line of an asm block.
.define FAST
.ifdef FAST
byte text[] = "ab\n"
.else
byte text[] = "abcd"
.endif
word sum = 1 +
    2
/* two
   lines */
byte y = 0
proc main()
    asm
        ldy #7      ; seven
        sty _Y
    end
    sum += y        ; 10
end
;; expect text = {97, 98, 10, 0}, sum = 10, y = 7

;; case character-literal-at-the-end-of-a-line-of-windows  rule: CHAR-10, PROG-9
;; crlf
byte a = '
proc main()
end
;; error 2:10: Missing end of character literal

;; case routine-open-at-the-end-of-a-file-of-windows  rule: LEX-15, PROG-9
;; crlf
;; error 4:15: Expected END, got end of file
proc main()
    byte x = 1
