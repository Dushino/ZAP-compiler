; The initializer of a local is checked like any other expression
proc p()
    byte x
    byte y = x + 10
    POKE(700, y)
end
proc main()
    p()
end
