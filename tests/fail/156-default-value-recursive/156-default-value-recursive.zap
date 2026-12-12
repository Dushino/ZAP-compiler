; The default value needs itself
func byte f(byte x = f())
    return x
end
proc main()
    byte a = f()
end
