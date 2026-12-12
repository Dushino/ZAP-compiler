; Parameters with default values come last, also in a function
func byte f(byte a = 1, byte x)
    return x
end
proc main()
    byte a = f(2, 3)
end
