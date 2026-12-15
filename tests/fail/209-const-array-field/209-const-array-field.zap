struct S
    byte a[2]
end
const S c = { { 1, 2 } }

proc main()
    c.a[1] = 5
end
