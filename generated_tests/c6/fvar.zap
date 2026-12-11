; variable step / expression step, continue in each loop kind
byte rb[6] @40000
word rw[2] @40008
proc main()
    byte i, st, n
    word j, wst, ws
    st = 3
    n = 0
    for i = 1 to 20 step st         ; 1,4,7,10,13,16,19
        if i == 10
            continue
        end
        n += 1
    end
    rb[0] = n                       ; 6
    rb[1] = i                       ; 22 = 16
    n = 0
    for i = 0 to 10 step st - 1     ; step expression (temp): 0,2,4,6,8
        n += i
    end
    rb[2] = n                       ; 20 = 14
    wst = 100
    ws = 0
    for j = 0 to 1000 step wst      ; 0..900, continue at 500
        if j == 500
            continue
        end
        ws += j
    end
    rw[0] = ws                      ; 4500 - 500 = 4000 = 0FA0
    n = 0
    i = 0
    while i < 10
        i += 1
        if i & 1 == 0
            continue
        end
        n += i
    end
    rb[3] = n                       ; 1+3+5+7+9 = 25 = 19
    n = 0
    for i = 9 to 0 step -1
        if i == 4
            continue
        end
        n += i
    end
    rb[4] = n                       ; 45 - 4 = 41 = 29
    rb[5] = i                       ; 0
end
