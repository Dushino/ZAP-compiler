word r @40000
word r2 @40002
func word wpick(byte v)
    return $1000 + v
end
proc main()
    word w = $1234
    byte b = 2
    r2 = w
    r = wpick(2)
    r2 = w
    r2 = $1000 + b
end
