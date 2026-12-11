; WORD pointer + BYTE offset >= 128 (offset * 2 needs carry into high byte)
word r @40000
word wa[200]
proc main()
    byte i = 150
    word^ p = @wa
    wa[150] = $BEEF
    r = (p + i)^
end
