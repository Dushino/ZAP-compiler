; Probe: counters, compound assignment, bit manipulation
byte result @40000 = 0
byte flags
word ticks
long big
byte mask

proc tick()
    ticks = ticks + 1
    big = big + 1
    flags = flags | 4
    flags = flags & $FE
    mask = mask << 1
    if mask == 0
        mask = 1
    end
end

proc main()
    byte i
    flags = 1
    ticks = 0
    big = 0
    mask = 1
    for i = 0 to 20
        tick()
        result += 3
        result -= 1
    end
    result = result + low(ticks) + flags + mask + low(big)
end
