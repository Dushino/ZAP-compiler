; A parameter or a local variable that is a struct hides an enum or a struct of the same name in expressions;
; another one has no members and no size, so E.P and sizeof(Rec) mean the global name
enum E
    P = 7
    Q
end
struct Rec
    byte P
    word w
end
byte res[9] @$0600

proc param(Rec E)
    res[0] = E.P                        ; the parameter: 3
end

proc scalar(byte e, byte ^rec)
    res[6] = e                          ; 9
    res[7] = E.Q                        ; 8
    res[8] = sizeof(Rec)                ; 3
end

func byte width(byte n = sizeof(Rec), byte m = E.Q)     ; default values mean the global names
    return n + m
end

proc main()
    Rec E = {3, 500}
    byte Rec = 5
    param(E)
    scalar(9, @res)
    E.P = 4
    res[1] = E.P                        ; the local variable: 4
    res[2] = low(E.w)                   ; $F4
    res[3] = Rec                        ; 5
    res[4] = width()                    ; 3 + 8
    res[5] = sizeof(E)                  ; 3
end
