; The index register remembered in a branch must not be used when the branch was skipped
word r[10] @$9C40
byte vb = 5
byte zero = 0
word gw0 = 300
byte ab[16] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16}

proc after_if()
    byte lb0 = 128
    byte i = 0
    byte ^pb = @ab
    for i = 5 to 0 step -1
        if !pb[(lb0 & 15)]
            gw0 = (pb[i] ^ 0)
        end
        pb[i] = (ab[i] - vb)
    end
end

proc after_if_else(byte i)
    byte ^pb = @ab
    if pb[zero] == 99
        gw0 = pb[i]
    else
        gw0 = 7
    end
    r[4] = pb[i]
end

proc after_and(byte i)
    byte ^pb = @ab
    r[5] = 0
    if pb[zero] == 99 && pb[i] == 1
        r[5] = 1
    end
    r[5] += pb[i]
end

proc main()
    after_if()
    r[0] = ab[0]
    r[1] = ab[1]
    r[2] = ab[2]
    r[3] = ab[5]
    after_if_else(8)
    after_and(9)
end
