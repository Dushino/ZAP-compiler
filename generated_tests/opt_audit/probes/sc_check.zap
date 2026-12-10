; Short-circuit check: f() must NOT be called when x != 1
byte result @40000 = 0
byte calls @40001 = 0

func byte f()
    calls = calls + 1
    return 1
end

proc main()
    byte x = 0
    if x == 1 && f()
        result = 1
    end
    if x == 0 || f()
        result = result + 2
    end
end
