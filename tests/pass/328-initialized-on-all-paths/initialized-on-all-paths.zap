; Definite assignment: SWITCH with DEFAULT, fall-through, RETURN / CONTINUE in a branch, REPEAT
word r[6] @$9C40

func byte by_switch(byte n)
    byte x
    switch n
        case 0
        case 1
            x = 10
            break
        case 2
            x = 20
        default
            x = 30
    end
    return x
end

func byte by_return(byte n)
    byte x
    if n == 0
        return 1
    else
        x = n * 2
    end
    return x
end

proc main()
    byte i
    byte last
    r[0] = by_switch(0) + by_switch(1)
    r[1] = by_switch(2)
    r[2] = by_switch(7)
    r[3] = by_return(0) + by_return(4)
    i = 0
    repeat
        i = i + 1
        last = i * 3
        if i == 2
            continue
        end
    until i == 5
    r[4] = last
    for i = 0 to 4
        switch i
            case 3
                last = 7
                break
            default
                continue
        end
        r[5] = last
    end
end
