; A LONG value as an index, as an offset of a pointer and in an address: only its low 16 bits count.
struct P
    byte x
    word y
    long l
end
struct M
    byte a[12]
    long l
end
long r[58] @$9C40
byte big[620]
word wb[310]
long lb[310]
P pa[310]
byte small[20]
word ws[10]
long ls[10]
P ps[10]
byte grid[5][130]
byte wide[256]
long la[2]
long one = 1
word w1, w2
byte k1 = 1
M m
byte ^p = @big
word ^q = @wb
P ^s = @pa
long ^pl = @one

func byte get(long i)
    return big[i]
end

proc set(long i, byte v)
    big[i] = v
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
    r[0] = big[i]
    r[1] = big[i + 1]
    r[2] = big[i - 1]
    r[3] = big[1 + i]
    r[4] = wb[i]
    r[5] = wb[i - one]
    r[6] = lb[i]
    r[7] = lb[i / 2]
    r[8] = lb[i >> 1]
    r[9] = big[i * 2]
    r[10] = big[i % 100]
    r[11] = big[i & $F0]
    r[12] = p[i]
    r[13] = (p + i)^
    r[14] = (i + p)^
    r[15] = q[i]
    r[16] = (q + i)^
    r[17] = (@wb + i)^
    r[18] = pa[i].y
    r[19] = pa[i].l
    r[20] = (s + i)^.y
    r[21] = peek(@big + i)
    r[22] = get(i)
    r[23] = big[same(i)]
    r[24] = big[la[1]]
    r[25] = big[la[k1]]
    r[26] = big[m.l]
    r[27] = big[pl^]
    i = $12340000 + 299
    r[28] = big[i]
    r[29] = wb[i + 1]
    r[30] = lb[i]
    r[31] = p[i]
    r[32] = pa[i].y
    r[33] = big[loww(i)]
    ; computed in 32 bits: the sum of the two words does not fit into 16 bits
    w1 = 60000
    w2 = 30000
    i = 299 - 45000
    r[34] = big[(w1 + w2) / 2 + i]
    i = 7
    r[35] = small[i]
    r[36] = small[i + 1]
    r[37] = ws[i]
    r[38] = ls[i]
    r[39] = ls[-(-i)]
    r[40] = ps[i].y
    r[41] = m.a[i]
    r[42] = grid[3][i]
    r[43] = grid[i - 4][7]
    r[44] = wide[i]
    ; writing
    i = 299
    big[i] = 99
    wb[i] += 5
    lb[i] = i
    p[i + 1] = 98
    (q + i + 1)^ = 4660
    pa[i].l -= 1
    poke(@big + i + 2, 97)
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
    q = @wb[i]
    s = @pa[i]
    p = p + i
    r[55] = q^
    r[56] = s^.y
    r[57] = p^
end
