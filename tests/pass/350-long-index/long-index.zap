; A LONG value as an index (with LOWW), as an offset of a pointer and in an address: only its low 16 bits count.
struct P_T
    byte x
    word y
    long l
end
struct M_T
    byte a[12]
    long l
end
long r[58] @$9C40
byte big[620]
word wb[310]
long lb[310]
P_T pa[310]
byte small[20]
word ws[10]
long ls[10]
P_T ps[10]
byte grid[5][130]
byte wide[256]
long la[2]
long one = 1
word w1, w2
byte k1 = 1
M_T m
byte ^p = @big
word ^q = @wb
P_T ^s = @pa
long ^pl = @one

func byte get(long i)
    return big[loww(i)]
end

proc set(long i, byte v)
    big[loww(i)] = v
end

func long same(long x)
    long t = x * 3
    return t / 3
end

proc init()
    word i
    for i = 0 to 620
        big[i] = i * 7 + 3
    end
    for i = 0 to 310
        wb[i] = i * 321 + 7
        lb[i] = i * 70001 + 9
        pa[i].y = wb[i]
        pa[i].l = lb[i]
    end
    for i = 0 to 10
        small[i] = big[i]
        ws[i] = wb[i]
        ls[i] = lb[i]
        ps[i].y = wb[i]
        m.a[i] = big[i]
        wide[i] = big[i]
    end
    grid[3][7] = 107
    la[1] = 299
    m.l = 299
    pl = @la[1]
end

proc main()
    long i
    init()
    i = 299
    r[0] = big[loww(i)]
    r[1] = big[loww(i + 1)]
    r[2] = big[loww(i - 1)]
    r[3] = big[loww(1 + i)]
    r[4] = wb[loww(i)]
    r[5] = wb[loww(i - one)]
    r[6] = lb[loww(i)]
    r[7] = lb[loww(i / 2)]
    r[8] = lb[loww(i >> 1)]
    r[9] = big[loww(i * 2)]
    r[10] = big[loww(i % 100)]
    r[11] = big[loww(i & $F0)]
    r[12] = p[loww(i)]
    r[13] = (p + loww(i))^
    r[14] = (loww(i) + p)^
    r[15] = q[loww(i)]
    r[16] = (q + loww(i))^
    r[17] = (@wb + loww(i))^
    r[18] = pa[loww(i)].y
    r[19] = pa[loww(i)].l
    r[20] = (s + loww(i))^.y
    r[21] = peek(@big + loww(i))
    r[22] = get(i)
    r[23] = big[loww(same(i))]
    r[24] = big[loww(la[1])]
    r[25] = big[loww(la[k1])]
    r[26] = big[loww(m.l)]
    r[27] = big[loww(pl^)]
    i = $12340000 + 299
    r[28] = big[loww(i)]
    r[29] = wb[loww(i + 1)]
    r[30] = lb[loww(i)]
    r[31] = p[loww(i)]
    r[32] = pa[loww(i)].y
    r[33] = big[loww(i)]
    ; computed in 32 bits: the sum of the two words does not fit into 16 bits
    w1 = 60000
    w2 = 30000
    i = 299 - 45000
    r[34] = big[loww((w1 + w2) / 2 + i)]
    i = 7
    r[35] = small[loww(i)]
    r[36] = small[loww(i + 1)]
    r[37] = ws[loww(i)]
    r[38] = ls[loww(i)]
    r[39] = ls[loww(-(-i))]
    r[40] = ps[loww(i)].y
    r[41] = m.a[loww(i)]
    r[42] = grid[3][loww(i)]
    r[43] = grid[loww(i - 4)][7]
    r[44] = wide[loww(i)]
    ; writing
    i = 299
    big[loww(i)] = 99
    wb[loww(i)] += 5
    lb[loww(i)] = i
    p[loww(i + 1)] = 98
    (q + loww(i) + 1)^ = 4660
    pa[loww(i)].l -= 1
    poke(@big + loww(i) + 2, 97)
    set(i + 3, 96)
    r[45] = big[299]
    r[46] = wb[299]
    r[47] = lb[299]
    r[48] = big[300]
    r[49] = wb[300]
    r[50] = pa[299].l
    r[51] = big[301]
    r[52] = big[302]
    r[53] = big[298]
    r[54] = big[303]
    q = @wb[loww(i)]
    s = @pa[loww(i)]
    p = p + loww(i)
    r[55] = q^
    r[56] = s^.y
    r[57] = p^
end
