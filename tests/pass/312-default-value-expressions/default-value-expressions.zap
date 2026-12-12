; Default parameter values: constants, enum members, SIZEOF, globals, calls (also calls with
; default values), addresses.  Names belong to the global scope: main() has locals of the
; same names.
const byte CB = 7
const word CW = $1234
enum byte COL
    RED = 3
end
struct ST
    byte a
    word w
end
word r[16] @$9C40
byte g = 9
byte gb = 200
byte arr[3] = {4, 5, 6}
byte n = 0
byte ^pg = @g

func byte twice(byte x)
    n = n + 1
    return x * 2
end

proc a1(word i, word x = CB)
    r[i] = x
end
proc a2(word i, word x = CW + COL.RED)
    r[i] = x
end
proc a3(word i, word x = gb + gb)
    r[i] = x
end
proc a4(word i, word x = twice(21) + arr[1])
    r[i] = x
end
proc a5(word i, byte x = SIZEOF(ST), byte y = LOW(CW))
    r[i] = x + y
end
func word f1(word a = twice(g), byte b = ~15)
    return a + b
end
proc a6(word i, long x = gb * 1000)
    r[i] = LOWW(x)
    r[i + 1] = HIGHW(x)
end
proc a7(word i, byte ^p = @arr[2])
    r[i] = p^
end
proc a8(word i, word x = pg^ + g)
    r[i] = x
end

proc main()
    byte g = 1
    word gb = 55
    byte arr = 77
    byte CB = 99
    a1(0)
    a2(1)
    a3(2)
    a4(3)
    a5(4)
    r[5] = f1()
    r[6] = f1(1000)
    r[7] = f1(, 3)
    a6(8)
    a7(10)
    a8(11)
    r[12] = n
    r[13] = g + gb + arr + CB
end
