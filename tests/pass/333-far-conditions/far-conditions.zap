; Conditions WORD == 0 and WORD > BYTE with a body longer than the range of a branch
word r[6] @$9C40
word w = 0
word v = 300
byte g = 0
byte five = 5
byte ^p = 0

proc far_if()
    if w == 0
        g = g * 3 + 0
        g = g * 3 + 1
        g = g * 3 + 2
        g = g * 3 + 3
        g = g * 3 + 4
        g = g * 3 + 5
        g = g * 3 + 6
        g = g * 3 + 7
        g = g * 3 + 8
        g = g * 3 + 9
        g = g * 3 + 10
        g = g * 3 + 11
        g = g * 3 + 12
        g = g * 3 + 13
        g = g * 3 + 14
        g = g * 3 + 15
        g = g * 3 + 16
        g = g * 3 + 17
    end
    r[0] = g
    g = 0
    if v == 0
        g = g * 3 + 0
        g = g * 3 + 1
        g = g * 3 + 2
        g = g * 3 + 3
        g = g * 3 + 4
        g = g * 3 + 5
        g = g * 3 + 6
        g = g * 3 + 7
        g = g * 3 + 8
        g = g * 3 + 9
        g = g * 3 + 10
        g = g * 3 + 11
        g = g * 3 + 12
        g = g * 3 + 13
        g = g * 3 + 14
        g = g * 3 + 15
        g = g * 3 + 16
        g = g * 3 + 17
    else
        g = 9
        g = g * 3 + 0
        g = g * 3 + 1
        g = g * 3 + 2
        g = g * 3 + 3
        g = g * 3 + 4
        g = g * 3 + 5
        g = g * 3 + 6
        g = g * 3 + 7
        g = g * 3 + 8
        g = g * 3 + 9
        g = g * 3 + 10
        g = g * 3 + 11
        g = g * 3 + 12
        g = g * 3 + 13
        g = g * 3 + 14
        g = g * 3 + 15
        g = g * 3 + 16
        g = g * 3 + 17
    end
    r[1] = g
end

proc far_greater()
    g = 0
    if v > five
        g = g * 3 + 0
        g = g * 3 + 1
        g = g * 3 + 2
        g = g * 3 + 3
        g = g * 3 + 4
        g = g * 3 + 5
        g = g * 3 + 6
        g = g * 3 + 7
        g = g * 3 + 8
        g = g * 3 + 9
        g = g * 3 + 10
        g = g * 3 + 11
        g = g * 3 + 12
        g = g * 3 + 13
        g = g * 3 + 14
        g = g * 3 + 15
        g = g * 3 + 16
        g = g * 3 + 17
    end
    r[2] = g
    g = 1
    if w > five
        g = g * 3 + 0
        g = g * 3 + 1
        g = g * 3 + 2
        g = g * 3 + 3
        g = g * 3 + 4
        g = g * 3 + 5
        g = g * 3 + 6
        g = g * 3 + 7
        g = g * 3 + 8
        g = g * 3 + 9
        g = g * 3 + 10
        g = g * 3 + 11
        g = g * 3 + 12
        g = g * 3 + 13
        g = g * 3 + 14
        g = g * 3 + 15
        g = g * 3 + 16
        g = g * 3 + 17
    end
    r[3] = g
end

proc far_loops()
    g = 2
    while w == 0
        w = 1
        g = g * 3 + 0
        g = g * 3 + 1
        g = g * 3 + 2
        g = g * 3 + 3
        g = g * 3 + 4
        g = g * 3 + 5
        g = g * 3 + 6
        g = g * 3 + 7
        g = g * 3 + 8
        g = g * 3 + 9
        g = g * 3 + 10
        g = g * 3 + 11
        g = g * 3 + 12
        g = g * 3 + 13
        g = g * 3 + 14
        g = g * 3 + 15
        g = g * 3 + 16
        g = g * 3 + 17
    end
    r[4] = g
    g = 0
    repeat
        v -= 100
        g = g * 3 + 0
        g = g * 3 + 1
        g = g * 3 + 2
        g = g * 3 + 3
        g = g * 3 + 4
        g = g * 3 + 5
        g = g * 3 + 6
        g = g * 3 + 7
        g = g * 3 + 8
        g = g * 3 + 9
        g = g * 3 + 10
        g = g * 3 + 11
        g = g * 3 + 12
        g = g * 3 + 13
        g = g * 3 + 14
        g = g * 3 + 15
        g = g * 3 + 16
        g = g * 3 + 17
    until v == 0 || p != 0
    r[5] = g
end

proc main()
    far_if()
    far_greater()
    far_loops()
end
