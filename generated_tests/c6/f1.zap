byte r[4] @40000
byte arr[10]
word big[300]
proc main()
    byte i
    word j
    byte n = 0
    for i = 0 to 10
        arr[i] = i
    end
    for j = 0 to 300
        big[j] = j
    end
    for i = 9 to 0 step -1
        n += arr[i]
    end
    r[0] = n
    r[1] = low(big[299])
    r[2] = high(big[299])
end
