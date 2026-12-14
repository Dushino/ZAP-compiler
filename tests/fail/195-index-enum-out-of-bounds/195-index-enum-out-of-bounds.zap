; An enum member as the index of an array in a struct
enum Color
    RED
    GREEN
    BLUE
end
struct S
    word a
    byte count[2]
end
S s
proc main()
    s.count[Color.GREEN] = 1
    s.count[Color.BLUE] = 1
end
