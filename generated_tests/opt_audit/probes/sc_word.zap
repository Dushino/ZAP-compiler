; && / || with a WORD-returning function whose low byte is 0
byte result @40000 = 0
byte r2 @40001 = 0
byte r3 @40002 = 0

func word wf()
    return $0100
end

func byte bf(byte v)
    return v - 1
end

proc main()
    byte x = 1
    if x == 1 && wf()
        result = 1
    end
    if x == 0 || wf()
        r2 = 1
    end
    if x == 1 && bf(1)
        r3 = 7
    else
        r3 = 9
    end
end
