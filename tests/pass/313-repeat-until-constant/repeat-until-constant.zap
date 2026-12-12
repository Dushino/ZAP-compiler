; REPEAT ... UNTIL <constant> with BREAK and CONTINUE, alone and inside another loop.
const byte YES = 1
enum E
    OFF
    ON
end
word r[6] @$9C40
proc main()
    byte i = 0
    r[0] = 0
    repeat
        r[0] = r[0] + 1
        if r[0] == 1
            break
        end
        r[0] = 50
    until 1
    r[1] = 0
    repeat
        r[1] = r[1] + 2
        if r[1] == 2
            continue
        end
        r[1] = 50
    until YES
    r[2] = 0
    repeat
        r[2] = r[2] + 1
        if r[2] == 5
            break
        end
    until 0
    r[3] = 0
    for i = 0 to 3
        repeat
            r[3] = r[3] + 1
            if i == 1
                break
            end
            r[3] = r[3] + 10
        until 70000
    end
    r[4] = 0
    repeat
        r[4] = r[4] + 1
        if r[4] == 3
            break
        end
    until E.OFF
    r[5] = 0
    repeat
        r[5] = r[5] + 1
    until $10000
end
