; x * 0 is 0, but x is evaluated (calls) and its type counts for the width of the expression.
byte calls @$0600
byte r1 @$0601
byte r2 @$0602
word w1 @$0603
byte q1 @$0605
byte q2 @$0606
word w2 @$0607
byte r3 @$0609
const byte NONE = 0
byte a = 200
byte b = 100
word z = 5
byte arr[4] = {9, 8, 7, 6}

func byte f()
    calls += 1
    return 3
end

proc main()
    r1 = 1
    r2 = 1
    r1 = f() * 0                        ; 0, f() is called
    r2 = 0 * f() + 5                    ; 5, f() is called
    w1 = z * NONE + 7                   ; 7
    q1 = (z * 0 + a + b) / 2            ; 150: a WORD operand, 16 bits
    q2 = (a * 0 + a + b) / 2            ; 22: only BYTE, 300 wraps to 44
    w2 = (a * 0 + a + b) / 2            ; 150: a WORD target
    r3 = arr[a * NONE + 2]              ; 7
end
