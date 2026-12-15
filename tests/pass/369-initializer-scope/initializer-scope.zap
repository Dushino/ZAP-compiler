; The names in an initializer belong to the scope of the declaration: constants of the routine that uses
; a global constant array do not hide the global ones, and static locals see the constants of their routine.
const byte N = 3
const byte t[3] = {N, N + 1, 9}
struct P
    byte a
    word b
end
const P cp = {N, N * 1000}
const P list[2] = {{N, 1}, {N + 7, 2}}
word r[14] @$9C40
byte i
byte v = N

func word first()
    const byte N = 60
    return t[i] + N
end

proc main()
    const byte N = 50
    const byte M = 20
    static byte s = N
    static byte u = M + 1
    static byte w[3] = {N, M, 1}
    const byte c[2] = {N, M}
    r[0] = t[i]
    r[1] = t[i + 1]
    r[2] = cp.a
    r[3] = cp.b
    r[4] = list[i + 1].a
    r[5] = N
    r[6] = first()
    r[7] = s
    r[8] = u
    r[9] = w[i]
    r[10] = w[1]
    r[11] = c[i]
    r[12] = c[i + 1]
    r[13] = v
end
