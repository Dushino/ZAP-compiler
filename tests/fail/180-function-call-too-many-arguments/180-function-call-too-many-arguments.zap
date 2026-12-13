byte n

proc set(byte a)
    n = a
end

func byte f()
    while n
        set(1, 2)
    end
    return 1
end

proc main()
    n = f()
end
