; A named constant is only a number; a constant array is in memory
const byte K = 5
const byte table[2] = {1, 2}
word w
proc main()
    w = @table[1]
    w = @K
end
