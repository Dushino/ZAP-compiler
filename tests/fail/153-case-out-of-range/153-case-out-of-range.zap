; The value of a constant expression must fit into the type of the switch
const word W = 100
byte v
proc main()
    switch v
        case W * 3
            v = 1
    end
end
