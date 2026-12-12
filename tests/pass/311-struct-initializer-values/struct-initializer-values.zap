; Struct initializers and struct literals with computed values: every value is evaluated
; like the right side of an assignment to its field (width, carry, LONG, pointers, nested
; structs, array fields); initialized arrays of struct pointers.
struct P
    byte x
    word y
end
struct ST
    byte b
    word w
    long l
    byte ^p
    byte q[3]
    P in
    P arr[2]
end
word r[40] @$9C40
byte b1 = 200
byte b2 = 100
word w1 = 1000
byte n = 5
long l1 = 70000
P ^pp[2] = {0, $1234}
ST g = {1, 2, 70000, @n, {7, 8, 9}, {10, 11}, {{12, 13}, {14, 15}}}
P ga[2] = {{1, 300}, {2, 500}}

func byte f(byte x)
    return x + 1
end

proc show(word i, ST ^s)
    r[i] = s^.b
    r[i + 1] = s^.w
    r[i + 2] = LOWW(s^.l)
    r[i + 3] = HIGHW(s^.l)
    r[i + 4] = s^.p^
    r[i + 5] = s^.q[0] + s^.q[1] + s^.q[2]
    r[i + 6] = s^.in.y
    r[i + 7] = s^.arr[1].y + s^.arr[0].x
end

proc main()
    ST s = {b1 + b2, b1 + b2, b1 + b2, @b1, {b1, ~b2, f(b1)}, {1, b1 * b2}, {{f(1), 2}, {3, -b1}}}
    P t = {f(b1), l1 / 3}
    P la[2] = {{f(3), f(4)}, {b1 + b2, b1 - w1}}
    show(0, @s)
    show(8, @g)
    s = {b1 - b2, b2 - b1, b2 - b1, @b2, {1, f(2), 3}, {f(1), f(2)}, {{b2 + b1, 2}, {3, b1 << 2}}}
    show(16, @s)
    r[24] = t.x
    r[25] = t.y
    r[26] = la[0].y + la[0].x
    r[27] = la[1].x
    r[28] = la[1].y
    r[29] = pp[1]
    r[30] = ga[1].y + ga[0].y
    r[31] = sizeof(ST)
end
