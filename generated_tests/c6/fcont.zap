byte r[2] @40000
proc main()
    byte i
    byte n = 0
    for i = 0 to 10
        if i == 3
            continue
        end
        n += 1
        if n > 20
            break
        end
    end
    r[0] = n
    r[1] = i
end
