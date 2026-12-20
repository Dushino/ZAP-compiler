; Volatile: every access stays in the code, in all variants (the .expect file counts them).
; Variables: flag, fixed (address) and vi are read and written as often as written in the source; g may be
; optimised.  Pointers: every access through a volatile pointer, PEEK and POKE stays.
volatile byte flag
byte g
volatile byte vi
byte arr[8]
byte fixed @40100
byte r[4] @40000
struct DEV_T
    byte status
    byte data
end
volatile byte ^vp
volatile word ^wp
volatile long ^lp
volatile DEV_T ^vd
volatile byte ^va[2]
byte ^pp
word addr = $9000
byte pr @40010
byte dev[16] @ $9000
proc p_rd(byte i)
    if vp^ == 1 || vp^ == 2
        pr += 1
    end
end
proc p_sum(byte i)
    pr = vp^ + vp^
end
proc p_off(byte i)
    if (vp + 1)^ == 1 || (vp + 1)^ == 2
        pr += 1
    end
end
proc p_sub(byte i)
    if vp[i] == 1 || vp[i] == 2
        pr += 1
    end
end
proc p_fld(byte i)
    if vd^.status == 1 || vd^.status == 2
        pr += 1
    end
end
proc p_arr(byte i)
    if va[i]^ == 1 || va[i]^ == 2
        pr += 1
    end
end
proc p_wrd(byte i)
    pr = LOW(wp^ + wp^)
end
proc p_st(byte i)
    vp^ = 1
    vp^ = 1
    vp^ = 2
end
proc p_stf(byte i)
    vd^.data = 5
    vd^.data = 5
end
proc p_sts(byte i)
    vp[i] = 1
    vp[i] = 1
end
proc p_dead(byte i)
    i = vp^
end
proc p_rmw(byte i)
    vp^ += 1
end
proc p_pk(byte i)
    if PEEK(addr) == 1 || PEEK(addr) == 2
        pr += 1
    end
end
proc p_pko(byte i)
    POKE(addr, 1)
    POKE(addr, 1)
end
proc p_pkx(byte i)
    pr = PEEK(addr + i) + PEEK(addr + i)
end
proc p_hi(byte i)
    if HIGH(wp^) == 1 || HIGH(wp^) == 2
        pr += 1
    end
end
proc p_lo(byte i)
    if LOW(wp^) == 1 || LOW(lp^) == 2
        pr += 1
    end
end
proc p_hw(byte i)
    if HIGHW(lp^) == 1 || HIGHW(lp^) == 2
        pr += 1
    end
end
proc p_nar(byte i)
    pr = wp^
    pr = lp^
end
proc main()
    byte a, b
    flag = 1
    flag = 2
    g = 1
    g = 2
    fixed = 1
    fixed = 2
    a = flag
    b = flag
    r[0] = a + b
    a = g
    b = g
    r[1] = a + b
    vi = 3
    arr[vi] = 1
    arr[vi] = 2
    r[2] = arr[3]
    vp = @dev
    wp = @dev
    lp = @dev
    vd = @dev
    va[0] = @dev
    va[1] = @dev
    dev[1] = 2
    p_rd(1)
    p_sum(1)
    p_off(1)
    p_sub(1)
    p_fld(1)
    p_arr(1)
    p_wrd(1)
    p_st(1)
    p_stf(1)
    p_sts(1)
    p_dead(1)
    p_rmw(1)
    p_pk(1)
    p_pko(1)
    p_pkx(1)
    p_hi(1)
    p_lo(1)
    p_hw(1)
    p_nar(1)
end
