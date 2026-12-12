byte ba[4]
word wa[4]
long la[4]
byte r @40000
proc main()
    byte i = 1
    byte ^p = @ba
    word ^w = @wa
    long ^l = @la
    if p[i] && 1
        r = 1
    end
end
