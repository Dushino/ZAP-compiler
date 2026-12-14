; += and -= with a pointer are pointer arithmetic, too
word arr[10]
word ^p = @arr
word w
long l = 2
proc main()
    p += w
    p -= w + l
end
