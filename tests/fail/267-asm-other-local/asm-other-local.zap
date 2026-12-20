; A block that names another variable does not help.
func byte get()
    byte u
    byte v
    asm
        LDA #5
        STA _GET$V
    end
    return u
end
proc main()
end
