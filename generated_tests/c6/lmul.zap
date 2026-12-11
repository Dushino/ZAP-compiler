byte rb[3] @40000
proc main()
    long l2 = 2
    long l3 = 3
    long l6 = 6
    if l2 * l3 == l6
        rb[0] = 1
    end
    if l2 * l3 < l2 * l6
        rb[1] = 1
    end
    if l6 > l2 * l2
        rb[2] = 1
    end
end
