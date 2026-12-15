; Writes through constant pointers: the pointer is constant, not the memory behind it.
; The address of a constant struct is the address of its data.
struct P
    byte x
    byte y
end

struct Q
    byte ^p
end

const byte ^S = $0600
const byte ^T[2] = { $0610, $0620 }
const Q q = { $0630 }
const P c = { 11, 22 }
byte r @$0640

func byte second(P ^p)
    return p^.y
end

proc main()
    S[3] = 7
    S^ = 5
    T[1][2] = 9
    T[0]^ = 8
    q.p[1] = 6
    q.p^ = 4
    r = second(@c)
    (S + 5)^ = c.x
end
