struct P
    byte x
    byte y
end
const P c = { 1, 2 }

proc main()
    (@c + 1)^ = 9
end
