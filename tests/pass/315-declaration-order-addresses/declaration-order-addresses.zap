; Pointers and addresses as 16-bit values in every assignment target and in SWITCH; calls in
; global initializers; constants, enums and structs that refer to each other in any order.
enum E
    COUNT = LAST - 1
    SIZE = SIZEOF(ST)
end
struct ST
    byte b[LAST]
    word w
end
const byte LAST = FIRST + 2
const byte FIRST = 1
const word TABLE = 40000 + E.SIZE * 4

func word inc(word x)
    calls = calls + 1
    return x + delta
end

byte delta = 3
byte calls = 0
word g1 = inc(10)
word g2 = inc(g1) * 2
word ga[2] = {inc(1), 7}
word r[16] @$9C40
byte arr[4] = {9, 8, 7, 6}
byte ^p = @arr
word ^wp
ST s
long l

func byte kind(byte ^q)
    switch q
        case 0
            return 1
        case TABLE
            return 2
        case $1234
            return 3
    end
    return 4
end

proc main()
    r[0] = g1
    r[1] = g2
    r[2] = ga[0] + ga[1]
    r[3] = calls
    r[4] = E.COUNT
    r[5] = E.SIZE
    r[6] = TABLE
    s.w = p
    r[7] = s.w == @arr
    s.w = @arr[2]
    r[8] = s.w == @arr[2]
    wp = @s.w
    wp^ = p
    r[9] = s.w == p
    s.b[1] = LOW(p)
    r[10] = s.b[1] == LOW(p)
    l = p
    r[11] = LOWW(l) == p
    r[12] = kind(0) + kind($9C54) * 16
    r[13] = kind($1234) + kind(@arr) * 16
end
