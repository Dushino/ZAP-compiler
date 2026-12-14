; Only the low bytes of a value are needed: BYTE targets of WORD expressions, LOW / HIGH / LOWW / HIGHW of
; elements, fields and data behind pointers.  LOW(arr) is a byte of the address of the array, not its content.
struct S
    byte id
    word w
    long l
end
byte res[64] @$9C40
word rw[16] @$9C80
byte n
byte small[5] = {1, 2, 3, 4, 5}
word big[200]
word ws[4] = {$1122, $3344, $5566, $7788}
long ls[4] = {$01020304, $11121314, $21222324, $31323334}
long lb[100]
S ss[4]
S sb[60]
word w1 = $1234
word w2 = $00F9
long l1 = $A1B2C3D4
byte b1 = 200
byte b2 = 100
word ^pw
long ^pl
S ^ps
byte ^pa[3]

proc put(byte x)
    res[n] = x
    n += 1
end

func word twice(word x)
    return x * 2
end

proc main()
    byte i = 2
    byte x
    word a
    lb[2] = $41424344
    sb[2].w = $5152
    sb[2].l = $61626364
    ss[2].w = $7172
    ss[2].l = $81828384
    pw = @ws[1]
    pl = @lb[2]
    ps = @sb[2]
    pa[2] = @small
    ; the address of an array
    a = small
    x = low(small)
    put(x == low(a) && x == low(@small))
    x = high(small)
    put(x == high(a) && x == high(@small))
    a = big
    put(low(big) == low(a) && high(big) == high(a))
    put(low(pa[i]) == low(@small) && high(pa[2]) == high(@small))
    ; a BYTE target of WORD expressions
    x = (w1 + 1) & 3
    put(x)
    x = w1 + w2 - 3
    put(x)
    x = w1 * 15
    put(x)
    x = w1 * w2
    put(x)
    x = w1 << 3
    put(x)
    x = -w1
    put(x)
    x = ~w1 ^ b1
    put(x)
    ; these depend on the high bytes: evaluated in 16 bits
    x = (w1 + 1) >> 4
    put(x)
    x = w2 + (b1 + b2) / 2
    put(x)
    x = w1 / 3
    put(x)
    x = (w1 - w2) % 7
    put(x)
    x = w1 >> i
    put(x)
    ; calls, elements and fields
    x = twice(w1) + 1
    put(x)
    x = ws[i] + 1
    put(x)
    x = ls[i]
    put(x)
    x = lb[i] - 1
    put(x)
    x = sb[i].w
    put(x)
    x = pw^
    put(x)
    x = pl^ + 1
    put(x)
    ; one byte or word of a value in memory
    put(high(ws[i]))
    put(high(ls[i]))
    put(high(lb[i]))
    put(high(sb[i].w))
    put(high(ss[i].l))
    put(high(ps^.w))
    put(low(ps^.l))
    put(high(w1 + $100))
    put(high(l1 + w1))
    put(low(l1 * 3))
    rw[0] = loww(ls[i])
    rw[1] = highw(ls[i])
    rw[2] = loww(lb[i])
    rw[3] = highw(lb[i])
    rw[4] = loww(ss[i].l)
    rw[5] = highw(ss[i].l)
    rw[6] = highw(sb[i].l)
    rw[7] = loww(pl^)
    rw[8] = highw(pl^)
    rw[9] = highw(ps^.l) + 1
    rw[10] = loww(l1 * 3)
    rw[11] = loww(l1 * w1)
    rw[12] = loww(l1 << 5)
    rw[13] = loww(-l1)
    rw[14] = loww((l1 + 1) >> 8)
    rw[15] = highw(l1 + $10000)
end
