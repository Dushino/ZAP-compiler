; Initializers of multidimensional arrays (nested lists, row-major), BYTE / WORD / LONG,
; global and local, inline (2 values) and copied from data.  Before the fix the nested
; lists were dropped: two bytes of the array got an undefined value.
byte rb[8] @40000
word rw[4] @40008
long rl[2] @40016
byte g2[2][3] = {{1, 2, 3}, {4, 5, -1}}
word w2[2][2] = {{$1234, -2}, {7, $8000}}
long l2[1][2] = {{-1, $10203}}
byte s2[1][2] = {{9, 8}}
proc main()
    byte b3[2][2] = {{$11, $22}, {$33, $44}}
    rb[0] = g2[0][0]
    rb[1] = g2[0][2]
    rb[2] = g2[1][0]
    rb[3] = g2[1][2]                ; FF
    rb[4] = s2[0][1]                ; 08
    rb[5] = b3[0][1]                ; 22
    rb[6] = b3[1][0]                ; 33
    rb[7] = b3[1][1]                ; 44
    rw[0] = w2[0][0]                ; 1234
    rw[1] = w2[0][1]                ; FFFE
    rw[2] = w2[1][0]                ; 0007
    rw[3] = w2[1][1]                ; 8000
    rl[0] = l2[0][0]                ; FFFFFFFF
    rl[1] = l2[0][1]                ; 00010203
end
