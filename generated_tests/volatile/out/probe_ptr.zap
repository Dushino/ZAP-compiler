struct DEV
    byte status
    byte data
end
volatile byte ^vp
volatile word ^wp
volatile DEV ^vd
volatile byte ^va[2]
byte ^pp
word addr = $D400
byte r @40000
proc rd(byte i)
    if vp^ == 1 || vp^ == 2
        r = 1
    end
end
proc sum(byte i)
    r = vp^ + vp^
end
proc off(byte i)
    if (vp + 1)^ == 1 || (vp + 1)^ == 2
        r = 1
    end
end
proc sub(byte i)
    if vp[i] == 1 || vp[i] == 2
        r = 1
    end
end
proc fld(byte i)
    if vd^.status == 1 || vd^.status == 2
        r = 1
    end
end
proc arr(byte i)
    if va[i]^ == 1 || va[i]^ == 2
        r = 1
    end
end
proc wrd(byte i)
    r = LOW(wp^ + wp^)
end
proc st(byte i)
    vp^ = 1
    vp^ = 1
    vp^ = 2
end
proc stf(byte i)
    vd^.data = 5
    vd^.data = 5
end
proc sts(byte i)
    vp[i] = 1
    vp[i] = 1
end
proc dead(byte i)
    i = vp^
end
proc rmw(byte i)
    vp^ += 1
end
proc pk(byte i)
    if PEEK(addr) == 1 || PEEK(addr) == 2
        r = 1
    end
end
proc pko(byte i)
    POKE(addr, 1)
    POKE(addr, 1)
end
proc pkx(byte i)
    r = PEEK(addr + i) + PEEK(addr + i)
end
proc main()
    rd(1)
    sum(1)
    off(1)
    sub(1)
    fld(1)
    arr(1)
    wrd(1)
    st(1)
    stf(1)
    sts(1)
    dead(1)
    rmw(1)
    pk(1)
    pko(1)
    pkx(1)
end
