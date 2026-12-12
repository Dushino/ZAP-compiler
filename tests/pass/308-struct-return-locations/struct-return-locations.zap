; Functions returning a struct from an array element, p^ and another function.
struct P
    byte x
    word y
end
P arr[4]
P one = {5, 600}
word r[3] @40000
func P pick(byte i)
    return arr[i]
end
func P through(P ^p)
    return p^
end
func P again(byte i)
    return pick(i)
end
proc main()
    P a
    a = {9, 1000}
    arr[2] = a
    a = one
    a = pick(2)
    r[0] = a.y
    a = through(@one)
    r[1] = a.y + a.x
    r[2] = again(2).y
end
