; The warning is printed before the error
word r
; (the error must come later than the analysis of the calls)
func word fac(word n)
    if n < 2
        return 1
    end
    return n * fac(n - 1)
end
proc main()
    r = fac(5)
    pairs[0] = { 1, 2 }     ; an error of the code generation, after the warning
end
struct Pair
    byte a
    byte b
end
Pair pairs[2]
