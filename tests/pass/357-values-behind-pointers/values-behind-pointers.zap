; WORD and LONG values behind pointers are moved, computed and compared byte by byte.  That must not
; happen when the destination is the pointer itself, shares its place in memory (a local variable that
; begins where the pointer ends its life) or can overlap with the source.
struct N
    N ^next
    word w
    long l
end
N list[5]
N ^first
byte buf[16] @$9D00
word bw[4] @$9D00
long l1
long l2
word w1
word w2
word r[44] @$9C40
byte at

proc note(word v)
    r[at] = v
    at += 1
end

proc notel(long v)
    note(loww(v))
    note(highw(v))
end

func word sum_local()
    N ^p
    word s
    s = 0
    p = first
    while p != 0
        s += p^.w
        p = p^.next
    end
    return s
end

func word last_value()
    N ^p
    word v
    p = @list[3]
    v = p^.w
    return v
end

func word through(word address)
    word ^q
    word v
    q = address
    v = q^
    return v
end

proc main()
    byte k
    N ^p
    word ^s
    word ^d
    long ^lp
    long ^lq
    word adr
    at = 0
    for k = 0 to 5
        list[k].next = 0
        list[k].w = k * 1000 + 7
        list[k].l = k * 100000 + 65530
    end
    for k = 0 to 4
        list[k].next = @list[k + 1]
    end
    first = @list[0]
    note(sum_local())
    note(last_value())
    note(through(@list[2].w))
    p = first^.next
    p = p^.next
    note(p^.w)
    ; arithmetic and copies in both directions
    l1 = p^.l
    notel(l1)
    l1 = p^.l + l1
    notel(l1)
    p^.l = p^.l - 70000
    notel(p^.l)
    p^.l = l1 & $00FF00FF
    notel(p^.l)
    w1 = p^.w + 300
    note(w1)
    p^.w = w1 ^ p^.w
    note(p^.w)
    l2 = p^.w
    notel(l2)
    p^.l = p^.w
    notel(p^.l)
    ; overlapping places: the whole value is read before it is written
    for k = 0 to 16
        buf[k] = k + 1
    end
    adr = @buf
    s = adr
    d = adr + 1
    d^ = s^
    note(bw[0])
    note(bw[1])
    lp = adr + 4
    lq = adr + 5
    lq^ = lp^
    note(bw[2])
    note(bw[3])
    note(buf[8])
    lq = adr + 9
    lp = adr + 8
    lp^ = lq^
    note(buf[8])
    note(buf[11])
    d = adr + 1
    bw[0] = d^
    note(bw[0])
    s = @w1
    w1 = 4660
    w1 = s^ + 1
    note(w1)
    ; comparisons, the difference in every byte
    lp = @l1
    l2 = $01020304
    w2 = 0
    for k = 0 to 4
        l1 = l2
        if k == 0
            l1 += 1
        end
        if k == 1
            l1 -= $100
        end
        if k == 2
            l1 += $10000
        end
        if k == 3
            l1 -= $1000000
        end
        w2 *= 4
        if lp^ < l2
            w2 += 1
        end
        if lp^ != l2
            w2 += 2
        end
    end
    note(w2)
    l1 = l2
    w2 = 0
    if lp^ == l2
        w2 += 1
    end
    if lp^ >= l2
        w2 += 2
    end
    if lp^ > l2
        w2 += 4
    end
    if lp^ <= $01020304
        w2 += 8
    end
    if lp^
        w2 += 16
    end
    note(w2)
end
