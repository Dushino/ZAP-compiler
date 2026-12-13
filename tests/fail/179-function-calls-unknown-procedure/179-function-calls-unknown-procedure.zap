; Calls inside functions are checked like those inside procedures.
byte n

func byte f()
    n = 1
    nosuch(3)
    return 1
end

proc main()
    n = f()
end
