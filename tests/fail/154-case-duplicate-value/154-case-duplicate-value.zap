; Two different constant expressions with the same value
const byte C = 8
byte v
proc main()
    switch v
        case 1 << 3
            v = 1
        case C
            v = 2
    end
end
