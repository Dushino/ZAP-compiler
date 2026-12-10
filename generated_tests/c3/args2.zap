byte r[4] @40000
byte arr[4]
proc store2(byte a, byte b)
    r[0] = a
    r[1] = b
end
proc main()
    byte x = $11
    word w = $3322
    byte i = 2
    arr[2] = $44
    store2(x, arr[i])      ; expect 11 44
    r[2] = r[0]
    r[3] = r[1]
    store2(x, low(w))      ; expect 11 22
end
