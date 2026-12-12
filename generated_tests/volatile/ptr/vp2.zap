volatile byte ^vp
byte ^pp
volatile word ^wp
word ^qp
struct DEV
    byte status
    byte data
end
volatile DEV ^vd
DEV ^pd
volatile byte ^va[2]
byte ^pa[2]
byte r[16] @40000

proc cond_v()
    if vp^ == 1 || vp^ == 2
        r[0] = 1
    end
end
proc cond_p()
    if pp^ == 1 || pp^ == 2
        r[1] = 1
    end
end
proc sum_v()
    r[2] = vp^ + vp^
end
proc sum_p()
    r[3] = pp^ + pp^
end
proc fld_v()
    if vd^.status == 1 || vd^.status == 2
        r[4] = 1
    end
end
proc fld_p()
    if pd^.status == 1 || pd^.status == 2
        r[5] = 1
    end
end
proc off_v()
    if (vp + 1)^ == 1 || (vp + 1)^ == 2
        r[6] = 1
    end
end
proc sub_v(byte i)
    if vp[i] == 1 || vp[i] == 2
        r[7] = 1
    end
end
proc arr_v(byte i)
    if va[i]^ == 1 || va[i]^ == 2
        r[8] = 1
    end
end
proc word_v()
    if wp^ == 1 || wp^ == 2
        r[9] = 1
    end
end
proc word_p()
    if qp^ == 1 || qp^ == 2
        r[10] = 1
    end
end
proc main()
    cond_v()
    cond_p()
    sum_v()
    sum_p()
    fld_v()
    fld_p()
    off_v()
    sub_v(1)
    arr_v(1)
    word_v()
    word_p()
end
