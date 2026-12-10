word r0 @40000
word wa[8]
proc main()
    word^ wp = @wa
    wp = wp + 1
    r0 = wp - @wa
end
