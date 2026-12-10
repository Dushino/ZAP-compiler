; Probe: conditions, word compares, logical ops, switch
byte result @40000 = 0
word wv
byte state

proc fsm(byte c)
    switch state
        case 0
            if c == 'A'
                state = 1
            end
            break
        case 1
            if c >= '0' && c <= '9'
                state = 2
            else
                state = 0
            end
            break
        case 2
            result = result + 1
            state = 0
            break
        default
            state = 0
    end
end

proc main()
    byte i
    wv = 300
    state = 0
    fsm('A')
    fsm('5')
    fsm('x')
    for i = 0 to 10
        if wv > 250 && i != 3
            result = result + 1
        end
        if wv == 300 || i == 5
            result = result + 2
        end
        wv = wv - 7
    end
end
