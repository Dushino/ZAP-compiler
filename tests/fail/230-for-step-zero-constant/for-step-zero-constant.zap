; The same with an expression of named constants, also when the loop can be left by BREAK.
const byte WIDTH = 8
enum Size
    SMALL = 8
end
byte n
proc main()
    word i
    for i = 900 to 5 step WIDTH - Size.SMALL
        n += 1
        if n == 3
            break
        end
    end
end
