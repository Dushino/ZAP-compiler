; Negative and constant-expression initializers of BYTE / WORD / LONG scalars and arrays
; (short arrays inline, longer ones copied from data, non-constant elements evaluated).
; -1 into a LONG was stored as $000000FF, WORD array data emitted '$-001'.
const byte K = 3
long la[3] = {$10000, -1, 5}
word wa[2] = {-1, -300}
byte ba[2] = {-1, -2}
long lb[4] = {-1, -2, K * 2, -K}
word wb[4] = {-1, -2, $8000, -K}
byte bb[4] = {-1, -2, 7, -K}
long r[6] @40000
word rw[4] @40024
byte rb[4] @40032
long lv = -1
word wv = -K
proc main()
    byte i = 2
    long lx[3] = {i, -i, i * 300}
    r[0] = la[1]
    r[1] = lv
    r[2] = lb[1]
    r[3] = lb[3]
    r[4] = lx[1]
    r[5] = lx[2]
    rw[0] = wa[0]
    rw[1] = wb[3]
    rw[2] = wv
    rw[3] = wb[2]
    rb[0] = ba[0]
    rb[1] = bb[3]
    rb[2] = bb[2]
    rb[3] = lb[2]
end
