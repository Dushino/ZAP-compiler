; Statements with a constant condition: the ELSE branch of IF 0, ELSEIF after IF 0, constants
; above 16 bits are true.
word r[6] @$9C40
proc main()
    byte i
    r[0] = 1
    if 0
        r[0] = 2
    else
        r[0] = 3
    end
    if 0
        r[1] = 1
    elseif r[0] == 3
        r[1] = 7
    end
    r[2] = 0
    if $10000
        r[2] = 5
    end
    r[3] = 0
    while $20000
        r[3] = r[3] + 1
        if r[3] == 4
            break
        end
    end
    r[4] = 0
    for i = 0 to 5
        repeat
            r[4] = r[4] + 1
            break
        until 1
    end
    r[5] = 9
    if !0
        r[5] = 8
    else
        r[5] = 7
    end
end
