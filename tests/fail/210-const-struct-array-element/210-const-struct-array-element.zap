struct S
    byte m
end
const S c[2] = { { 1 }, { 2 } }

proc main()
    c[1].m = 5
end
