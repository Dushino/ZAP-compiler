; Only the result of a function that returns a pointer can be dereferenced
byte buf[4]
func byte value()
    return buf[1]
end
proc main()
    value()^ = 1
end
