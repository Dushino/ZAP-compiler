byte r[8] @40000
byte arr[4] = {1, 2, 3, 4}
func byte f(byte x)
    return x + 1
end
proc main()
    byte b = 3
    byte i = 2
    word w = 300
    switch b
        case 1
            r[0] = 1
            break
        case 2
        case 3
            r[0] = 2
            break
        case 4
            r[0] = 4
        default
            r[0] = 9
    end
    switch arr[i] + 1
        case 4
            r[1] = 4
            break
        case 5
            r[1] = 5
    end
    switch f(b)
        case 4
            r[2] = 4
    end
    switch w
        case 100
            r[3] = 1
            break
        case 300
            r[3] = 3
            break
        case 301
            r[3] = 4
    end
end
