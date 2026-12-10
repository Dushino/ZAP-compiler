; while-loop LSR: byte loop var, var used after loop
byte arr[300]
byte pad = 77
byte r0 @40000 = 0
byte r1 @40001 = 0
byte r2 @40002 = 0
byte r3 @40003 = 0
word r4 @40004 = 0

proc main()
    byte i = 2
    word w = 3
    while i <= 5
        arr[i] = 9
        i = i + 1
    end
    r0 = i
    r1 = arr[2]
    r2 = arr[5]
    r3 = arr[6]
    while w <= 8
        arr[w] = 4
        w = w + 1
    end
    r4 = w
end
