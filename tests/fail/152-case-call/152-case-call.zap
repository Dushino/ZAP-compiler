; A function call is not a constant expression
byte v
func byte f()
    return 1
end
proc main()
    switch v
        case f()
            v = 2
    end
end
