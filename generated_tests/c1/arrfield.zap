struct Buf
    byte len
    byte data[4]
end
Buf b
byte r @40000
proc main()
    Buf^ p = @b
    byte^ q
    b.data[2] = 7
    q = p^.data
    r = q[2]
end
