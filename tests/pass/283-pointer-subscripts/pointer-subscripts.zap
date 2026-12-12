; Element of p[i] through a pointer variable / parameter has the pointed-to type (not a
; pointer): arithmetic, comparisons, BYTE / WORD / LONG, struct fields, arrays of pointers.
struct PT
    byte x
    word y
end
struct H
    byte ^bp
    word ^wp
    long ^lp
    word wf[3]
end
byte ba[4] = {10, 20, 30, 250}
word wa[4] = {1000, 2000, 3000, 65535}
long la[3] = {100000, 200000, 300000}
PT pts[3]
H hh
byte ^pb[2]
long ^pl[2]
byte c @39999
long rl[24] @40000

proc par(byte ^p, word ^w, long ^l, byte i)
    rl[0] = p[i] + 1            ; 15
    rl[1] = w[i] + 1            ; 07D1
    rl[2] = l[i] + 1            ; 00030D41
    if p[i] == 20 && w[i] == 2000 && l[i] == 200000
        rl[3] = 1               ; 1
    end
end

proc main()
    byte i = 1
    byte ^p = @ba
    word ^w = @wa
    long ^l = @la
    PT ^ps = @pts
    H ^h = @hh
    byte ^fb
    word ^fw
    long ^fl
    par(@ba, @wa, @la, 1)
    hh.bp = @ba
    hh.wp = @wa
    hh.lp = @la
    fb = hh.bp
    fw = hh.wp
    fl = hh.lp
    rl[4] = fb[i] + 1        ; 15
    rl[5] = fw[i] + 1        ; 07D1
    rl[6] = fl[i] + 1        ; 00030D41
    rl[7] = h^.wp^ + 1          ; 03E9
    p[i] = 77
    w[i] = 4000
    l[i] = 400000
    rl[8] = ba[1]               ; 4D
    rl[9] = wa[1]               ; 0FA0
    rl[10] = la[1]              ; 00061A80
    p[i] += 1
    w[i] += 1
    l[i] += 1
    rl[11] = p[i]               ; 4E
    rl[12] = w[i]               ; 0FA1
    rl[13] = l[i]               ; 00061A81
    pts[1].y = 5000
    rl[14] = ps[i].y + 1        ; 1389
    pb[1] = @ba
    pl[1] = @la
    rl[15] = pb[i]^ + 1         ; 0B
    rl[16] = pl[i]^ + 1         ; 000186A1
    if pb[i] == @ba
        rl[17] = 1              ; 1
    end
    rl[18] = pb[i]^ + p[i]       ; 4E
    rl[19] = w[i] - w[0]        ; 4001 - 1000 = 3001 = 0BB9
    hh.wf[2] = 7
    rl[20] = hh.wf[i + 1] + 1   ; 8
    rl[21] = p[i] + w[i]        ; 78 + 4001 = 4079 = 0FEF
    rl[22] = l[i] + p[i]        ; 400079 = 00061ACF
end
