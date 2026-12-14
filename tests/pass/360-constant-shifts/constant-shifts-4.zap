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

proc right_places()
    l2 = 2352326641
    lp = @big[7]
    w2 = 46291
    la[2] = l2
    la[i] >>= 0
    add(la[2])
    s.v = l2 >> 0
    add(s.v)
    lp^ = l2 >> 0
    add(big[i + 5])
    fixed = l2
    fixed >>= 0
    add(fixed)
    l = (l2 + 3) >> 0
    add(l)
    l = w2 >> 0
    add(l)
    la[2] = l2
    la[i] >>= 1
    add(la[2])
    s.v = l2 >> 1
    add(s.v)
    lp^ = l2 >> 1
    add(big[i + 5])
    fixed = l2
    fixed >>= 1
    add(fixed)
    l = (l2 + 3) >> 1
    add(l)
    l = w2 >> 1
    add(l)
    la[2] = l2
    la[i] >>= 2
    add(la[2])
    s.v = l2 >> 2
    add(s.v)
    lp^ = l2 >> 2
    add(big[i + 5])
    fixed = l2
    fixed >>= 2
    add(fixed)
    l = (l2 + 3) >> 2
    add(l)
    l = w2 >> 2
    add(l)
    la[2] = l2
    la[i] >>= 3
    add(la[2])
    s.v = l2 >> 3
    add(s.v)
    lp^ = l2 >> 3
    add(big[i + 5])
    fixed = l2
    fixed >>= 3
    add(fixed)
    l = (l2 + 3) >> 3
    add(l)
    l = w2 >> 3
    add(l)
    la[2] = l2
    la[i] >>= 4
    add(la[2])
    s.v = l2 >> 4
    add(s.v)
    lp^ = l2 >> 4
    add(big[i + 5])
    fixed = l2
    fixed >>= 4
    add(fixed)
    l = (l2 + 3) >> 4
    add(l)
    l = w2 >> 4
    add(l)
    la[2] = l2
    la[i] >>= 5
    add(la[2])
    s.v = l2 >> 5
    add(s.v)
    lp^ = l2 >> 5
    add(big[i + 5])
    fixed = l2
    fixed >>= 5
    add(fixed)
    l = (l2 + 3) >> 5
    add(l)
    l = w2 >> 5
    add(l)
    la[2] = l2
    la[i] >>= 7
    add(la[2])
    s.v = l2 >> 7
    add(s.v)
    lp^ = l2 >> 7
    add(big[i + 5])
    fixed = l2
    fixed >>= 7
    add(fixed)
    l = (l2 + 3) >> 7
    add(l)
    l = w2 >> 7
    add(l)
    la[2] = l2
    la[i] >>= 8
    add(la[2])
    s.v = l2 >> 8
    add(s.v)
    lp^ = l2 >> 8
    add(big[i + 5])
    fixed = l2
    fixed >>= 8
    add(fixed)
    l = (l2 + 3) >> 8
    add(l)
    l = w2 >> 8
    add(l)
    la[2] = l2
    la[i] >>= 9
    add(la[2])
    s.v = l2 >> 9
    add(s.v)
    lp^ = l2 >> 9
    add(big[i + 5])
    fixed = l2
    fixed >>= 9
    add(fixed)
    l = (l2 + 3) >> 9
    add(l)
    l = w2 >> 9
    add(l)
    la[2] = l2
    la[i] >>= 10
    add(la[2])
    s.v = l2 >> 10
    add(s.v)
    lp^ = l2 >> 10
    add(big[i + 5])
    fixed = l2
    fixed >>= 10
    add(fixed)
    l = (l2 + 3) >> 10
    add(l)
    l = w2 >> 10
    add(l)
    la[2] = l2
    la[i] >>= 12
    add(la[2])
    s.v = l2 >> 12
    add(s.v)
    lp^ = l2 >> 12
    add(big[i + 5])
    fixed = l2
    fixed >>= 12
    add(fixed)
    l = (l2 + 3) >> 12
    add(l)
    l = w2 >> 12
    add(l)
    la[2] = l2
    la[i] >>= 15
    add(la[2])
    s.v = l2 >> 15
    add(s.v)
    lp^ = l2 >> 15
    add(big[i + 5])
    fixed = l2
    fixed >>= 15
    add(fixed)
    l = (l2 + 3) >> 15
    add(l)
    l = w2 >> 15
    add(l)
    la[2] = l2
    la[i] >>= 16
    add(la[2])
    s.v = l2 >> 16
    add(s.v)
    lp^ = l2 >> 16
    add(big[i + 5])
    fixed = l2
    fixed >>= 16
    add(fixed)
    l = (l2 + 3) >> 16
    add(l)
    l = w2 >> 16
    add(l)
    la[2] = l2
    la[i] >>= 17
    add(la[2])
    s.v = l2 >> 17
    add(s.v)
    lp^ = l2 >> 17
    add(big[i + 5])
    fixed = l2
    fixed >>= 17
    add(fixed)
    l = (l2 + 3) >> 17
    add(l)
    l = w2 >> 17
    add(l)
    la[2] = l2
    la[i] >>= 18
    add(la[2])
    s.v = l2 >> 18
    add(s.v)
    lp^ = l2 >> 18
    add(big[i + 5])
    fixed = l2
    fixed >>= 18
    add(fixed)
    l = (l2 + 3) >> 18
    add(l)
    l = w2 >> 18
    add(l)
    la[2] = l2
    la[i] >>= 20
    add(la[2])
    s.v = l2 >> 20
    add(s.v)
    lp^ = l2 >> 20
    add(big[i + 5])
    fixed = l2
    fixed >>= 20
    add(fixed)
    l = (l2 + 3) >> 20
    add(l)
    l = w2 >> 20
    add(l)
    la[2] = l2
    la[i] >>= 23
    add(la[2])
    s.v = l2 >> 23
    add(s.v)
    lp^ = l2 >> 23
    add(big[i + 5])
    fixed = l2
    fixed >>= 23
    add(fixed)
    l = (l2 + 3) >> 23
    add(l)
    l = w2 >> 23
    add(l)
    la[2] = l2
    la[i] >>= 24
    add(la[2])
    s.v = l2 >> 24
    add(s.v)
    lp^ = l2 >> 24
    add(big[i + 5])
    fixed = l2
    fixed >>= 24
    add(fixed)
    l = (l2 + 3) >> 24
    add(l)
    l = w2 >> 24
    add(l)
    la[2] = l2
    la[i] >>= 25
    add(la[2])
    s.v = l2 >> 25
    add(s.v)
    lp^ = l2 >> 25
    add(big[i + 5])
    fixed = l2
    fixed >>= 25
    add(fixed)
    l = (l2 + 3) >> 25
    add(l)
    l = w2 >> 25
    add(l)
    la[2] = l2
    la[i] >>= 26
    add(la[2])
    s.v = l2 >> 26
    add(s.v)
    lp^ = l2 >> 26
    add(big[i + 5])
    fixed = l2
    fixed >>= 26
    add(fixed)
    l = (l2 + 3) >> 26
    add(l)
    l = w2 >> 26
    add(l)
    la[2] = l2
    la[i] >>= 31
    add(la[2])
    s.v = l2 >> 31
    add(s.v)
    lp^ = l2 >> 31
    add(big[i + 5])
    fixed = l2
    fixed >>= 31
    add(fixed)
    l = (l2 + 3) >> 31
    add(l)
    l = w2 >> 31
    add(l)
    flush()
end

proc main()
    at = 0
    sum = 0
    i = 2
    right_places()
end
