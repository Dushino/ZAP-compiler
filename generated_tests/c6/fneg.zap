word rw[3] @40000
proc main()
    word j
    long l
    word s = 0
    word c = 0
    for j = 300 to 0 step -100      ; 300, 200, 100
        s += j
    end
    rw[0] = s                       ; 600 = 0258
    for l = $10001 to $FFFD step -1 ; 10001, 10000, FFFF, FFFE
        c += 1
    end
    rw[1] = c                       ; 4
    rw[2] = loww(l)                 ; FFFD
end
