byte ^pa[2]
byte r @40000
proc t(byte i)
    if pa[i]^ == 1
        r = 1
    end
    if pa[0]^ == 1
        r = 2
    end
    if pa[i]^ > 3
        r = 3
    end
    r = pa[i]^ + 1
end
proc main()
    t(1)
end
