; The address of a routine is a word, not a pointer to data
byte b
proc handler()
end
proc main()
    b = (@handler)^
end
