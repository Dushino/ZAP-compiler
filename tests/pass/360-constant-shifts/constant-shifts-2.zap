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

proc right_place()
    l = 2352326641
    l >>= 0
    add(l)
    l = 2352326641
    l >>= 1
    add(l)
    l = 2352326641
    l >>= 2
    add(l)
    l = 2352326641
    l >>= 3
    add(l)
    l = 2352326641
    l >>= 4
    add(l)
    l = 2352326641
    l >>= 5
    add(l)
    l = 2352326641
    l >>= 7
    add(l)
    l = 2352326641
    l >>= 8
    add(l)
    l = 2352326641
    l >>= 9
    add(l)
    l = 2352326641
    l >>= 10
    add(l)
    l = 2352326641
    l >>= 12
    add(l)
    l = 2352326641
    l >>= 15
    add(l)
    l = 2352326641
    l >>= 16
    add(l)
    l = 2352326641
    l >>= 17
    add(l)
    l = 2352326641
    l >>= 18
    add(l)
    l = 2352326641
    l >>= 20
    add(l)
    l = 2352326641
    l >>= 23
    add(l)
    l = 2352326641
    l >>= 24
    add(l)
    l = 2352326641
    l >>= 25
    add(l)
    l = 2352326641
    l >>= 26
    add(l)
    l = 2352326641
    l >>= 31
    add(l)
    flush()
end

proc right_copy()
    l2 = 2352326641
    l = l2 >> 0
    add(l)
    la[i] = l2 >> 0
    add(la[i])
    l = l2 >> 1
    add(l)
    la[i] = l2 >> 1
    add(la[i])
    l = l2 >> 2
    add(l)
    la[i] = l2 >> 2
    add(la[i])
    l = l2 >> 3
    add(l)
    la[i] = l2 >> 3
    add(la[i])
    l = l2 >> 4
    add(l)
    la[i] = l2 >> 4
    add(la[i])
    l = l2 >> 5
    add(l)
    la[i] = l2 >> 5
    add(la[i])
    l = l2 >> 7
    add(l)
    la[i] = l2 >> 7
    add(la[i])
    l = l2 >> 8
    add(l)
    la[i] = l2 >> 8
    add(la[i])
    l = l2 >> 9
    add(l)
    la[i] = l2 >> 9
    add(la[i])
    l = l2 >> 10
    add(l)
    la[i] = l2 >> 10
    add(la[i])
    l = l2 >> 12
    add(l)
    la[i] = l2 >> 12
    add(la[i])
    l = l2 >> 15
    add(l)
    la[i] = l2 >> 15
    add(la[i])
    l = l2 >> 16
    add(l)
    la[i] = l2 >> 16
    add(la[i])
    l = l2 >> 17
    add(l)
    la[i] = l2 >> 17
    add(la[i])
    l = l2 >> 18
    add(l)
    la[i] = l2 >> 18
    add(la[i])
    l = l2 >> 20
    add(l)
    la[i] = l2 >> 20
    add(la[i])
    l = l2 >> 23
    add(l)
    la[i] = l2 >> 23
    add(la[i])
    l = l2 >> 24
    add(l)
    la[i] = l2 >> 24
    add(la[i])
    l = l2 >> 25
    add(l)
    la[i] = l2 >> 25
    add(la[i])
    l = l2 >> 26
    add(l)
    la[i] = l2 >> 26
    add(la[i])
    l = l2 >> 31
    add(l)
    la[i] = l2 >> 31
    add(la[i])
    flush()
end

proc right_narrow()
    l2 = 2352326641
    w2 = 46291
    b = 0
    w = l2 >> 0
    add(w)
    b = l2 >> 0
    add(b)
    w = w2
    w >>= 0
    add(w)
    w = w2 >> 0
    add(w)
    wa[i] = w2 >> 0
    add(wa[2])
    wa[2] >>= 0
    add(wa[i])
    w = l2 >> 1
    add(w)
    b = l2 >> 1
    add(b)
    w = w2
    w >>= 1
    add(w)
    w = w2 >> 1
    add(w)
    wa[i] = w2 >> 1
    add(wa[2])
    wa[2] >>= 1
    add(wa[i])
    w = l2 >> 2
    add(w)
    b = l2 >> 2
    add(b)
    w = w2
    w >>= 2
    add(w)
    w = w2 >> 2
    add(w)
    wa[i] = w2 >> 2
    add(wa[2])
    wa[2] >>= 2
    add(wa[i])
    w = l2 >> 3
    add(w)
    b = l2 >> 3
    add(b)
    w = w2
    w >>= 3
    add(w)
    w = w2 >> 3
    add(w)
    wa[i] = w2 >> 3
    add(wa[2])
    wa[2] >>= 3
    add(wa[i])
    w = l2 >> 4
    add(w)
    b = l2 >> 4
    add(b)
    w = w2
    w >>= 4
    add(w)
    w = w2 >> 4
    add(w)
    wa[i] = w2 >> 4
    add(wa[2])
    wa[2] >>= 4
    add(wa[i])
    w = l2 >> 5
    add(w)
    b = l2 >> 5
    add(b)
    w = w2
    w >>= 5
    add(w)
    w = w2 >> 5
    add(w)
    wa[i] = w2 >> 5
    add(wa[2])
    wa[2] >>= 5
    add(wa[i])
    w = l2 >> 7
    add(w)
    b = l2 >> 7
    add(b)
    w = w2
    w >>= 7
    add(w)
    w = w2 >> 7
    add(w)
    wa[i] = w2 >> 7
    add(wa[2])
    wa[2] >>= 7
    add(wa[i])
    w = l2 >> 8
    add(w)
    b = l2 >> 8
    add(b)
    w = w2
    w >>= 8
    add(w)
    w = w2 >> 8
    add(w)
    wa[i] = w2 >> 8
    add(wa[2])
    wa[2] >>= 8
    add(wa[i])
    w = l2 >> 9
    add(w)
    b = l2 >> 9
    add(b)
    w = w2
    w >>= 9
    add(w)
    w = w2 >> 9
    add(w)
    wa[i] = w2 >> 9
    add(wa[2])
    wa[2] >>= 9
    add(wa[i])
    w = l2 >> 10
    add(w)
    b = l2 >> 10
    add(b)
    w = w2
    w >>= 10
    add(w)
    w = w2 >> 10
    add(w)
    wa[i] = w2 >> 10
    add(wa[2])
    wa[2] >>= 10
    add(wa[i])
    w = l2 >> 12
    add(w)
    b = l2 >> 12
    add(b)
    w = w2
    w >>= 12
    add(w)
    w = w2 >> 12
    add(w)
    wa[i] = w2 >> 12
    add(wa[2])
    wa[2] >>= 12
    add(wa[i])
    w = l2 >> 15
    add(w)
    b = l2 >> 15
    add(b)
    w = w2
    w >>= 15
    add(w)
    w = w2 >> 15
    add(w)
    wa[i] = w2 >> 15
    add(wa[2])
    wa[2] >>= 15
    add(wa[i])
    w = l2 >> 16
    add(w)
    b = l2 >> 16
    add(b)
    w = l2 >> 17
    add(w)
    b = l2 >> 17
    add(b)
    w = l2 >> 18
    add(w)
    b = l2 >> 18
    add(b)
    w = l2 >> 20
    add(w)
    b = l2 >> 20
    add(b)
    w = l2 >> 23
    add(w)
    b = l2 >> 23
    add(b)
    w = l2 >> 24
    add(w)
    b = l2 >> 24
    add(b)
    w = l2 >> 25
    add(w)
    b = l2 >> 25
    add(b)
    w = l2 >> 26
    add(w)
    b = l2 >> 26
    add(b)
    w = l2 >> 31
    add(w)
    b = l2 >> 31
    add(b)
    flush()
end

proc main()
    at = 0
    sum = 0
    i = 2
    right_place()
    right_copy()
    right_narrow()
end
