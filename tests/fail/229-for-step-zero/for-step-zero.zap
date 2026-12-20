; A constant step 0 would never reach the end of the loop.
byte n
proc main()
    byte i
    for i = 5 to 9 step 0
        n += 1
    end
end
