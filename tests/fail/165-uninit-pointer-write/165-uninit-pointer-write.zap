; Writing through a pointer reads the pointer
proc main()
    byte ^p
    p^ = 42
end
