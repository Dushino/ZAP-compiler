byte x @40100
volatile byte ^vp
volatile word ^wp
byte ^pp
byte r[12] @40000
struct DEV
    byte status
    byte data
end
volatile DEV ^vd
volatile byte ^va[2]

proc direct()
    byte a, b
    a = vp^
    b = vp^
    r[0] = a + b
    vp^ = 1
    vp^ = 2
end

proc plain()
    byte a, b
    a = pp^
    b = pp^
    r[1] = a + b
    pp^ = 1
    pp^ = 2
end

proc offs()
    byte a, b
    a = (vp + 1)^
    b = (vp + 1)^
    r[2] = a + b
end

proc subs(byte i)
    byte a, b
    a = vp[i]
    b = vp[i]
    r[3] = a + b
end

proc words()
    word a, b
    a = wp^
    b = wp^
    r[4] = low(a) + low(b)
end

proc fields()
    byte a, b
    a = vd^.status
    b = vd^.status
    r[5] = a + b
    vd^.data = 1
    vd^.data = 2
end

proc arrs(byte i)
    byte a, b
    a = va[i]^
    b = va[i]^
    r[6] = a + b
end

proc main()
    vp = @x
    pp = @x
    direct()
    plain()
    offs()
    subs(1)
    words()
    fields()
    arrs(1)
end
