; Shifts by every constant and * / % by powers of two for WORD and LONG: in place, into another variable,
; elements, fields, values behind pointers, narrower and wider targets, inside of expressions.
struct P
    byte x
    long v
end
long l
long l2
long fixed @$9D00
long la[4]
long big[100]
word w
word w2
word wa[4]
byte b
byte i
P s
long ^lp
word sum
word r[60] @$9C40
byte at

proc add(long v)
    sum = sum * 3 + loww(v)
    sum = sum * 3 + highw(v)
end

proc flush()
    r[at] = sum
    at += 1
    sum = 0
end

proc powers()
    l2 = 2352326641
    w2 = 46291
    l = l2 * 1
    add(l)
    l = l2 / 1
    add(l)
    l = l2 % 1
    add(l)
    l = l2
    l *= 1
    add(l)
    l = l2
    l /= 1
    add(l)
    l = l2
    l %= 1
    add(l)
    add(l2 / 1 + 1)
    w = l2 / 1
    add(w)
    w = w2 * 1
    add(w)
    w = w2 / 1
    add(w)
    w = w2 % 1
    add(w)
    w = w2
    w *= 1
    add(w)
    w = w2
    w /= 1
    add(w)
    w = w2
    w %= 1
    add(w)
    l = l2 * 2
    add(l)
    l = l2 / 2
    add(l)
    l = l2 % 2
    add(l)
    l = l2
    l *= 2
    add(l)
    l = l2
    l /= 2
    add(l)
    l = l2
    l %= 2
    add(l)
    add(l2 / 2 + 1)
    w = l2 / 2
    add(w)
    w = w2 * 2
    add(w)
    w = w2 / 2
    add(w)
    w = w2 % 2
    add(w)
    w = w2
    w *= 2
    add(w)
    w = w2
    w /= 2
    add(w)
    w = w2
    w %= 2
    add(w)
    l = l2 * 4
    add(l)
    l = l2 / 4
    add(l)
    l = l2 % 4
    add(l)
    l = l2
    l *= 4
    add(l)
    l = l2
    l /= 4
    add(l)
    l = l2
    l %= 4
    add(l)
    add(l2 / 4 + 1)
    w = l2 / 4
    add(w)
    w = w2 * 4
    add(w)
    w = w2 / 4
    add(w)
    w = w2 % 4
    add(w)
    w = w2
    w *= 4
    add(w)
    w = w2
    w /= 4
    add(w)
    w = w2
    w %= 4
    add(w)
    l = l2 * 8
    add(l)
    l = l2 / 8
    add(l)
    l = l2 % 8
    add(l)
    l = l2
    l *= 8
    add(l)
    l = l2
    l /= 8
    add(l)
    l = l2
    l %= 8
    add(l)
    add(l2 / 8 + 1)
    w = l2 / 8
    add(w)
    w = w2 * 8
    add(w)
    w = w2 / 8
    add(w)
    w = w2 % 8
    add(w)
    w = w2
    w *= 8
    add(w)
    w = w2
    w /= 8
    add(w)
    w = w2
    w %= 8
    add(w)
    l = l2 * 16
    add(l)
    l = l2 / 16
    add(l)
    l = l2 % 16
    add(l)
    l = l2
    l *= 16
    add(l)
    l = l2
    l /= 16
    add(l)
    l = l2
    l %= 16
    add(l)
    add(l2 / 16 + 1)
    w = l2 / 16
    add(w)
    w = w2 * 16
    add(w)
    w = w2 / 16
    add(w)
    w = w2 % 16
    add(w)
    w = w2
    w *= 16
    add(w)
    w = w2
    w /= 16
    add(w)
    w = w2
    w %= 16
    add(w)
    l = l2 * 128
    add(l)
    l = l2 / 128
    add(l)
    l = l2 % 128
    add(l)
    l = l2
    l *= 128
    add(l)
    l = l2
    l /= 128
    add(l)
    l = l2
    l %= 128
    add(l)
    add(l2 / 128 + 1)
    w = l2 / 128
    add(w)
    w = w2 * 128
    add(w)
    w = w2 / 128
    add(w)
    w = w2 % 128
    add(w)
    w = w2
    w *= 128
    add(w)
    w = w2
    w /= 128
    add(w)
    w = w2
    w %= 128
    add(w)
    l = l2 * 256
    add(l)
    l = l2 / 256
    add(l)
    l = l2 % 256
    add(l)
    l = l2
    l *= 256
    add(l)
    l = l2
    l /= 256
    add(l)
    l = l2
    l %= 256
    add(l)
    add(l2 / 256 + 1)
    w = l2 / 256
    add(w)
    w = w2 * 256
    add(w)
    w = w2 / 256
    add(w)
    w = w2 % 256
    add(w)
    w = w2
    w *= 256
    add(w)
    w = w2
    w /= 256
    add(w)
    w = w2
    w %= 256
    add(w)
    l = l2 * 512
    add(l)
    l = l2 / 512
    add(l)
    l = l2 % 512
    add(l)
    l = l2
    l *= 512
    add(l)
    l = l2
    l /= 512
    add(l)
    l = l2
    l %= 512
    add(l)
    add(l2 / 512 + 1)
    w = l2 / 512
    add(w)
    w = w2 * 512
    add(w)
    w = w2 / 512
    add(w)
    w = w2 % 512
    add(w)
    w = w2
    w *= 512
    add(w)
    w = w2
    w /= 512
    add(w)
    w = w2
    w %= 512
    add(w)
    l = l2 * 4096
    add(l)
    l = l2 / 4096
    add(l)
    l = l2 % 4096
    add(l)
    l = l2
    l *= 4096
    add(l)
    l = l2
    l /= 4096
    add(l)
    l = l2
    l %= 4096
    add(l)
    add(l2 / 4096 + 1)
    w = l2 / 4096
    add(w)
    w = w2 * 4096
    add(w)
    w = w2 / 4096
    add(w)
    w = w2 % 4096
    add(w)
    w = w2
    w *= 4096
    add(w)
    w = w2
    w /= 4096
    add(w)
    w = w2
    w %= 4096
    add(w)
    l = l2 * 32768
    add(l)
    l = l2 / 32768
    add(l)
    l = l2 % 32768
    add(l)
    l = l2
    l *= 32768
    add(l)
    l = l2
    l /= 32768
    add(l)
    l = l2
    l %= 32768
    add(l)
    add(l2 / 32768 + 1)
    w = l2 / 32768
    add(w)
    w = w2 * 32768
    add(w)
    w = w2 / 32768
    add(w)
    w = w2 % 32768
    add(w)
    w = w2
    w *= 32768
    add(w)
    w = w2
    w /= 32768
    add(w)
    w = w2
    w %= 32768
    add(w)
    l = l2 * 65536
    add(l)
    l = l2 / 65536
    add(l)
    l = l2 % 65536
    add(l)
    l = l2
    l *= 65536
    add(l)
    l = l2
    l /= 65536
    add(l)
    l = l2
    l %= 65536
    add(l)
    add(l2 / 65536 + 1)
    w = l2 / 65536
    add(w)
    l = l2 * 1048576
    add(l)
    l = l2 / 1048576
    add(l)
    l = l2 % 1048576
    add(l)
    l = l2
    l *= 1048576
    add(l)
    l = l2
    l /= 1048576
    add(l)
    l = l2
    l %= 1048576
    add(l)
    add(l2 / 1048576 + 1)
    w = l2 / 1048576
    add(w)
    l = l2 * 16777216
    add(l)
    l = l2 / 16777216
    add(l)
    l = l2 % 16777216
    add(l)
    l = l2
    l *= 16777216
    add(l)
    l = l2
    l /= 16777216
    add(l)
    l = l2
    l %= 16777216
    add(l)
    add(l2 / 16777216 + 1)
    w = l2 / 16777216
    add(w)
    l = l2 * 1073741824
    add(l)
    l = l2 / 1073741824
    add(l)
    l = l2 % 1073741824
    add(l)
    l = l2
    l *= 1073741824
    add(l)
    l = l2
    l /= 1073741824
    add(l)
    l = l2
    l %= 1073741824
    add(l)
    add(l2 / 1073741824 + 1)
    w = l2 / 1073741824
    add(w)
    flush()
end

proc main()
    at = 0
    sum = 0
    i = 2
    powers()
end
