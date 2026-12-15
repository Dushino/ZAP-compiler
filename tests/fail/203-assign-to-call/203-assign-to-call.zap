; A call is not an assignment target; a returned pointer is written through with f()^ = …
byte buf[4]
func byte ^slot()
    return @buf[1]
end
proc main()
    slot()^ = 1
    slot() = @buf[2]
end
