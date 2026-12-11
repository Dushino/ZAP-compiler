byte rb[4] @40000
byte b1 = 200
byte b2 = 100
word w1 = 60000
word w2 = 300
byte kb[2] = {32, 0}
word kw[2] = {20000, 0}
proc main()
    if (b1 * b2) == kb[0]
        rb[0] = 1
    else
        rb[0] = 2
    end
    if (b1 * b2) == kw[0]
        rb[1] = 1
    else
        rb[1] = 2
    end
end
