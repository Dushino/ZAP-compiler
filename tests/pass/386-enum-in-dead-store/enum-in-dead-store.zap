; The result of a call with an enum member is overwritten at once: the call stays, the name of the enum
; is not a variable ("Undefined variable 'CMD'" in fclose() of lib/atari/atari_stdio.zap)
enum Cmd
    Open = 3
    Close = 12
end
byte res[2] @$0600
byte last = 0

func byte io(byte command)
    last += command
    return 99
end

func byte finish()
    byte rv
    rv = io(Cmd.Close)
    rv = Cmd.Open
    return rv
end

proc main()
    res[0] = finish()                   ; 3
    res[1] = last                       ; 12
end
