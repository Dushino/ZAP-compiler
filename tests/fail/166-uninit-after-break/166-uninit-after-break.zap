; BREAK leaves the loop before the assignment
byte r
proc main()
    byte x
    repeat
        if r
            break
        end
        x = 1
    until r == 3
    r = x
end
