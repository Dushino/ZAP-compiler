; The offset of a pointer is BYTE or WORD like an index
byte arr[10]
byte ^p = @arr
long l = 2
proc main()
    p = p + loww(l)
    arr[0] = (p + l)^
end
