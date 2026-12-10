; address-taken local must not share its slot with a callee's local
byte r @40000
func byte pick(byte v)
    return v + 1
end
proc main()
    byte x = 99
    byte^ p
    p = @x
    r = pick(1)
    r = p^
    main2()
end
proc main2()
    byte y = 5
    byte^ q = @y
    r = pick(3)
    r = q^
end
