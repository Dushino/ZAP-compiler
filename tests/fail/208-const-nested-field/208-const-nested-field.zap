struct Inner
    byte m
end
struct Outer
    Inner in
end
const Outer c = { { 1 } }

proc main()
    c.in.m = 2
end
