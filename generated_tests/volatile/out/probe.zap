volatile byte flag
byte g
volatile byte vi
byte arr[8]
byte fixed @40100
byte r[4] @40000
proc main()
    byte a, b
    flag = 1
    flag = 2
    g = 1
    g = 2
    fixed = 1
    fixed = 2
    a = flag
    b = flag
    r[0] = a + b
    a = g
    b = g
    r[1] = a + b
    vi = 3
    arr[vi] = 1
    arr[vi] = 2
    r[2] = arr[3]
end
