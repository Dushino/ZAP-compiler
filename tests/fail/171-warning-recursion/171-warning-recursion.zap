; The warning is printed before the error
word r
const word R0 = 1
func word fac(word n)
    if n < 2
        return 1
    end
    return n * fac(n - 1)
end
proc main()
    r = fac(5)
    R0 = 2
end
