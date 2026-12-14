; Comparisons of two computed values when the right side calls a function that compares computed values
; itself: the left value must survive the call.  Also variables, elements, constants on either side, and
; variables that the called function changes.
byte n
word w
long l
byte seen
byte ba[8]
word wa[8]
word r[40] @$9C40
word acc
byte at
const word LIMIT = 513

func byte f8(byte x)
    if (x & 15) + n < (x >> 1) + 3
        return x + 1
    end
    return x
end

func word f16(word x)
    if (x >> 1) + n > (x >> 2) + 100
        return x + 1
    end
    return x
end

func long f32(long x)
    if (x >> 3) + w > (x ^ 65537) + n
        return x + 1
    end
    return x
end

func word change(word x)
    w += 1
    seen += 1
    return x
end

proc bit(byte b)
    acc = acc * 2 + b
end

proc flush()
    r[at] = acc
    at += 1
    acc = 0
end

proc t8_0()
    acc = 0
    if f8(20) + 1 == f8(21) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(21) + 1 == f8(20) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(50) + 1 == f8(50) + 1
        bit(1)
    else
        bit(0)
    end
    if n == f8(6)
        bit(1)
    else
        bit(0)
    end
    if n + 13 == f8(20)
        bit(1)
    else
        bit(0)
    end
    if f8(6) == n
        bit(1)
    else
        bit(0)
    end
    if ba[n - 4] == f8(20)
        bit(1)
    else
        bit(0)
    end
    if ba[n - 3] == ba[n - 2]
        bit(1)
    else
        bit(0)
    end
    if ba[2] == 200
        bit(1)
    else
        bit(0)
    end
    if 255 == ba[n]
        bit(1)
    else
        bit(0)
    end
    if ba[6] == 0
        bit(1)
    else
        bit(0)
    end
    if n == 300
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t16_0()
    acc = 0
    if f16(500) + 3 == f16(501) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(501) + 3 == f16(500) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(100) + 3 == f16(100) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(600) + 3 == f16(90) + 2
        bit(1)
    else
        bit(0)
    end
    if w == f16(599)
        bit(1)
    else
        bit(0)
    end
    if f16(600) == w
        bit(1)
    else
        bit(0)
    end
    if w - 88 == f16(511)
        bit(1)
    else
        bit(0)
    end
    if wa[n - 5] == LIMIT
        bit(1)
    else
        bit(0)
    end
    if wa[n - 6] == LIMIT
        bit(1)
    else
        bit(0)
    end
    if LIMIT == wa[n - 4]
        bit(1)
    else
        bit(0)
    end
    if w == 512
        bit(1)
    else
        bit(0)
    end
    if 512 == wa[1]
        bit(1)
    else
        bit(0)
    end
    if wa[5] == 65535
        bit(1)
    else
        bit(0)
    end
    if wa[6] == 0
        bit(1)
    else
        bit(0)
    end
    if n == w
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t32_0()
    acc = 0
    if f32(100000) + 3 == f32(100001) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(70000) + 3 == f32(70000) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(65600) + 3 == f32(65601) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(8) + 3 == f32(9) + 2
        bit(1)
    else
        bit(0)
    end
    if l == f32(99999)
        bit(1)
    else
        bit(0)
    end
    if f32(100000) == l
        bit(1)
    else
        bit(0)
    end
    if w == f32(600)
        bit(1)
    else
        bit(0)
    end
    if l == 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 == 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 == 1
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t8_1()
    acc = 0
    if f8(20) + 1 != f8(21) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(21) + 1 != f8(20) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(50) + 1 != f8(50) + 1
        bit(1)
    else
        bit(0)
    end
    if n != f8(6)
        bit(1)
    else
        bit(0)
    end
    if n + 13 != f8(20)
        bit(1)
    else
        bit(0)
    end
    if f8(6) != n
        bit(1)
    else
        bit(0)
    end
    if ba[n - 4] != f8(20)
        bit(1)
    else
        bit(0)
    end
    if ba[n - 3] != ba[n - 2]
        bit(1)
    else
        bit(0)
    end
    if ba[2] != 200
        bit(1)
    else
        bit(0)
    end
    if 255 != ba[n]
        bit(1)
    else
        bit(0)
    end
    if ba[6] != 0
        bit(1)
    else
        bit(0)
    end
    if n != 300
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t16_1()
    acc = 0
    if f16(500) + 3 != f16(501) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(501) + 3 != f16(500) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(100) + 3 != f16(100) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(600) + 3 != f16(90) + 2
        bit(1)
    else
        bit(0)
    end
    if w != f16(599)
        bit(1)
    else
        bit(0)
    end
    if f16(600) != w
        bit(1)
    else
        bit(0)
    end
    if w - 88 != f16(511)
        bit(1)
    else
        bit(0)
    end
    if wa[n - 5] != LIMIT
        bit(1)
    else
        bit(0)
    end
    if wa[n - 6] != LIMIT
        bit(1)
    else
        bit(0)
    end
    if LIMIT != wa[n - 4]
        bit(1)
    else
        bit(0)
    end
    if w != 512
        bit(1)
    else
        bit(0)
    end
    if 512 != wa[1]
        bit(1)
    else
        bit(0)
    end
    if wa[5] != 65535
        bit(1)
    else
        bit(0)
    end
    if wa[6] != 0
        bit(1)
    else
        bit(0)
    end
    if n != w
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t32_1()
    acc = 0
    if f32(100000) + 3 != f32(100001) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(70000) + 3 != f32(70000) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(65600) + 3 != f32(65601) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(8) + 3 != f32(9) + 2
        bit(1)
    else
        bit(0)
    end
    if l != f32(99999)
        bit(1)
    else
        bit(0)
    end
    if f32(100000) != l
        bit(1)
    else
        bit(0)
    end
    if w != f32(600)
        bit(1)
    else
        bit(0)
    end
    if l != 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 != 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 != 1
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t8_2()
    acc = 0
    if f8(20) + 1 < f8(21) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(21) + 1 < f8(20) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(50) + 1 < f8(50) + 1
        bit(1)
    else
        bit(0)
    end
    if n < f8(6)
        bit(1)
    else
        bit(0)
    end
    if n + 13 < f8(20)
        bit(1)
    else
        bit(0)
    end
    if f8(6) < n
        bit(1)
    else
        bit(0)
    end
    if ba[n - 4] < f8(20)
        bit(1)
    else
        bit(0)
    end
    if ba[n - 3] < ba[n - 2]
        bit(1)
    else
        bit(0)
    end
    if ba[2] < 200
        bit(1)
    else
        bit(0)
    end
    if 255 < ba[n]
        bit(1)
    else
        bit(0)
    end
    if ba[6] < 0
        bit(1)
    else
        bit(0)
    end
    if n < 300
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t16_2()
    acc = 0
    if f16(500) + 3 < f16(501) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(501) + 3 < f16(500) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(100) + 3 < f16(100) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(600) + 3 < f16(90) + 2
        bit(1)
    else
        bit(0)
    end
    if w < f16(599)
        bit(1)
    else
        bit(0)
    end
    if f16(600) < w
        bit(1)
    else
        bit(0)
    end
    if w - 88 < f16(511)
        bit(1)
    else
        bit(0)
    end
    if wa[n - 5] < LIMIT
        bit(1)
    else
        bit(0)
    end
    if wa[n - 6] < LIMIT
        bit(1)
    else
        bit(0)
    end
    if LIMIT < wa[n - 4]
        bit(1)
    else
        bit(0)
    end
    if w < 512
        bit(1)
    else
        bit(0)
    end
    if 512 < wa[1]
        bit(1)
    else
        bit(0)
    end
    if wa[5] < 65535
        bit(1)
    else
        bit(0)
    end
    if wa[6] < 0
        bit(1)
    else
        bit(0)
    end
    if n < w
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t32_2()
    acc = 0
    if f32(100000) + 3 < f32(100001) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(70000) + 3 < f32(70000) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(65600) + 3 < f32(65601) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(8) + 3 < f32(9) + 2
        bit(1)
    else
        bit(0)
    end
    if l < f32(99999)
        bit(1)
    else
        bit(0)
    end
    if f32(100000) < l
        bit(1)
    else
        bit(0)
    end
    if w < f32(600)
        bit(1)
    else
        bit(0)
    end
    if l < 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 < 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 < 1
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t8_3()
    acc = 0
    if f8(20) + 1 <= f8(21) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(21) + 1 <= f8(20) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(50) + 1 <= f8(50) + 1
        bit(1)
    else
        bit(0)
    end
    if n <= f8(6)
        bit(1)
    else
        bit(0)
    end
    if n + 13 <= f8(20)
        bit(1)
    else
        bit(0)
    end
    if f8(6) <= n
        bit(1)
    else
        bit(0)
    end
    if ba[n - 4] <= f8(20)
        bit(1)
    else
        bit(0)
    end
    if ba[n - 3] <= ba[n - 2]
        bit(1)
    else
        bit(0)
    end
    if ba[2] <= 200
        bit(1)
    else
        bit(0)
    end
    if 255 <= ba[n]
        bit(1)
    else
        bit(0)
    end
    if ba[6] <= 0
        bit(1)
    else
        bit(0)
    end
    if n <= 300
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t16_3()
    acc = 0
    if f16(500) + 3 <= f16(501) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(501) + 3 <= f16(500) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(100) + 3 <= f16(100) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(600) + 3 <= f16(90) + 2
        bit(1)
    else
        bit(0)
    end
    if w <= f16(599)
        bit(1)
    else
        bit(0)
    end
    if f16(600) <= w
        bit(1)
    else
        bit(0)
    end
    if w - 88 <= f16(511)
        bit(1)
    else
        bit(0)
    end
    if wa[n - 5] <= LIMIT
        bit(1)
    else
        bit(0)
    end
    if wa[n - 6] <= LIMIT
        bit(1)
    else
        bit(0)
    end
    if LIMIT <= wa[n - 4]
        bit(1)
    else
        bit(0)
    end
    if w <= 512
        bit(1)
    else
        bit(0)
    end
    if 512 <= wa[1]
        bit(1)
    else
        bit(0)
    end
    if wa[5] <= 65535
        bit(1)
    else
        bit(0)
    end
    if wa[6] <= 0
        bit(1)
    else
        bit(0)
    end
    if n <= w
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t32_3()
    acc = 0
    if f32(100000) + 3 <= f32(100001) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(70000) + 3 <= f32(70000) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(65600) + 3 <= f32(65601) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(8) + 3 <= f32(9) + 2
        bit(1)
    else
        bit(0)
    end
    if l <= f32(99999)
        bit(1)
    else
        bit(0)
    end
    if f32(100000) <= l
        bit(1)
    else
        bit(0)
    end
    if w <= f32(600)
        bit(1)
    else
        bit(0)
    end
    if l <= 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 <= 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 <= 1
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t8_4()
    acc = 0
    if f8(20) + 1 > f8(21) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(21) + 1 > f8(20) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(50) + 1 > f8(50) + 1
        bit(1)
    else
        bit(0)
    end
    if n > f8(6)
        bit(1)
    else
        bit(0)
    end
    if n + 13 > f8(20)
        bit(1)
    else
        bit(0)
    end
    if f8(6) > n
        bit(1)
    else
        bit(0)
    end
    if ba[n - 4] > f8(20)
        bit(1)
    else
        bit(0)
    end
    if ba[n - 3] > ba[n - 2]
        bit(1)
    else
        bit(0)
    end
    if ba[2] > 200
        bit(1)
    else
        bit(0)
    end
    if 255 > ba[n]
        bit(1)
    else
        bit(0)
    end
    if ba[6] > 0
        bit(1)
    else
        bit(0)
    end
    if n > 300
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t16_4()
    acc = 0
    if f16(500) + 3 > f16(501) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(501) + 3 > f16(500) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(100) + 3 > f16(100) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(600) + 3 > f16(90) + 2
        bit(1)
    else
        bit(0)
    end
    if w > f16(599)
        bit(1)
    else
        bit(0)
    end
    if f16(600) > w
        bit(1)
    else
        bit(0)
    end
    if w - 88 > f16(511)
        bit(1)
    else
        bit(0)
    end
    if wa[n - 5] > LIMIT
        bit(1)
    else
        bit(0)
    end
    if wa[n - 6] > LIMIT
        bit(1)
    else
        bit(0)
    end
    if LIMIT > wa[n - 4]
        bit(1)
    else
        bit(0)
    end
    if w > 512
        bit(1)
    else
        bit(0)
    end
    if 512 > wa[1]
        bit(1)
    else
        bit(0)
    end
    if wa[5] > 65535
        bit(1)
    else
        bit(0)
    end
    if wa[6] > 0
        bit(1)
    else
        bit(0)
    end
    if n > w
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t32_4()
    acc = 0
    if f32(100000) + 3 > f32(100001) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(70000) + 3 > f32(70000) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(65600) + 3 > f32(65601) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(8) + 3 > f32(9) + 2
        bit(1)
    else
        bit(0)
    end
    if l > f32(99999)
        bit(1)
    else
        bit(0)
    end
    if f32(100000) > l
        bit(1)
    else
        bit(0)
    end
    if w > f32(600)
        bit(1)
    else
        bit(0)
    end
    if l > 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 > 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 > 1
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t8_5()
    acc = 0
    if f8(20) + 1 >= f8(21) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(21) + 1 >= f8(20) + 1
        bit(1)
    else
        bit(0)
    end
    if f8(50) + 1 >= f8(50) + 1
        bit(1)
    else
        bit(0)
    end
    if n >= f8(6)
        bit(1)
    else
        bit(0)
    end
    if n + 13 >= f8(20)
        bit(1)
    else
        bit(0)
    end
    if f8(6) >= n
        bit(1)
    else
        bit(0)
    end
    if ba[n - 4] >= f8(20)
        bit(1)
    else
        bit(0)
    end
    if ba[n - 3] >= ba[n - 2]
        bit(1)
    else
        bit(0)
    end
    if ba[2] >= 200
        bit(1)
    else
        bit(0)
    end
    if 255 >= ba[n]
        bit(1)
    else
        bit(0)
    end
    if ba[6] >= 0
        bit(1)
    else
        bit(0)
    end
    if n >= 300
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t16_5()
    acc = 0
    if f16(500) + 3 >= f16(501) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(501) + 3 >= f16(500) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(100) + 3 >= f16(100) + 2
        bit(1)
    else
        bit(0)
    end
    if f16(600) + 3 >= f16(90) + 2
        bit(1)
    else
        bit(0)
    end
    if w >= f16(599)
        bit(1)
    else
        bit(0)
    end
    if f16(600) >= w
        bit(1)
    else
        bit(0)
    end
    if w - 88 >= f16(511)
        bit(1)
    else
        bit(0)
    end
    if wa[n - 5] >= LIMIT
        bit(1)
    else
        bit(0)
    end
    if wa[n - 6] >= LIMIT
        bit(1)
    else
        bit(0)
    end
    if LIMIT >= wa[n - 4]
        bit(1)
    else
        bit(0)
    end
    if w >= 512
        bit(1)
    else
        bit(0)
    end
    if 512 >= wa[1]
        bit(1)
    else
        bit(0)
    end
    if wa[5] >= 65535
        bit(1)
    else
        bit(0)
    end
    if wa[6] >= 0
        bit(1)
    else
        bit(0)
    end
    if n >= w
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc t32_5()
    acc = 0
    if f32(100000) + 3 >= f32(100001) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(70000) + 3 >= f32(70000) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(65600) + 3 >= f32(65601) + 2
        bit(1)
    else
        bit(0)
    end
    if f32(8) + 3 >= f32(9) + 2
        bit(1)
    else
        bit(0)
    end
    if l >= f32(99999)
        bit(1)
    else
        bit(0)
    end
    if f32(100000) >= l
        bit(1)
    else
        bit(0)
    end
    if w >= f32(600)
        bit(1)
    else
        bit(0)
    end
    if l >= 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 >= 0
        bit(1)
    else
        bit(0)
    end
    if l - 100000 >= 1
        bit(1)
    else
        bit(0)
    end
    flush()
end

proc main()
    byte k
    byte passes
    n = 7
    w = 600
    l = 100000
    at = 0
    seen = 0
    ba[0] = 3
    ba[1] = 50
    ba[2] = 200
    ba[3] = 20
    ba[4] = 21
    ba[5] = 22
    ba[6] = 0
    ba[7] = 255
    wa[0] = 3
    wa[1] = 512
    wa[2] = 513
    wa[3] = 514
    wa[4] = 600
    wa[5] = 65535
    wa[6] = 0
    wa[7] = 256
    t8_0()
    t16_0()
    t32_0()
    t8_1()
    t16_1()
    t32_1()
    t8_2()
    t16_2()
    t32_2()
    t8_3()
    t16_3()
    t32_3()
    t8_4()
    t16_4()
    t32_4()
    t8_5()
    t16_5()
    t32_5()
    ; the function changes the variable that stands on the left side
    acc = 0
    if w < change(601)
        bit(1)
    end
    if w == change(601)
        bit(1)
    end
    if w + 0 <= change(601)
        bit(1)
    else
        bit(0)
    end
    flush()
    r[at] = w
    r[at + 1] = seen
    ; conditions of loops
    passes = 0
    while passes + f8(3) < f8(20) - passes
        passes += 1
    end
    r[at + 2] = passes
    repeat
        passes -= 1
    until f16(passes) * 2 <= f16(5) + 1
    r[at + 3] = passes
end
