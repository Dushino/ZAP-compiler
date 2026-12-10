byte r @40000
proc main()
    byte^ pa[3]
    byte x = 99
    pa[1] = @x
    r = (pa[1])^
end
