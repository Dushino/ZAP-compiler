; The value has to fit.
struct Point
    byte x
    byte y
end
Point p = {1,2}
byte b
func byte get()
    switch b
        case 1
            return 256
        default
            b = 1
    end
    return 0
end
proc main()
end
