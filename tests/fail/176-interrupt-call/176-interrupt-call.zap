; A call from a function: RTI takes more from the stack than JSR puts there.
byte n

proc vbi() #interrupt
    n += 1
end

func byte next()
    if n < 5
        vbi()
    end
    return n
end

proc main()
    n = next()
end
