; Only an argument with a default value can be omitted
func byte f(byte x, byte y = 2)
    return x + y
end
proc main()
    byte a = f(, 2)
end
