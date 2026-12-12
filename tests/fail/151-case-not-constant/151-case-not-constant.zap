; A case value must be known at compile time
byte v
byte w
proc main()
    switch v
        case w + 1
            v = 1
    end
end
