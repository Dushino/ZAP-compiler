struct SomePort #PORT
    byte x
end
SomePort P1 @40000 #PORT #WR
proc main()
    P1.x = 1
end
