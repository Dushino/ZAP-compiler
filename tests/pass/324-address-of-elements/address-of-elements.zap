; @ of any element and field: computed indices, rows, nested arrays, through pointers.
struct P_T
    byte x
    word y
end
struct S_T
    byte h
    word a[4]
    P_T in[3]
end
word r[16] @$9C40
byte arr[10]
word m[4][5]
long big[100]
S_T s
S_T sa[3]
S_T ^sp = @sa[1]
P_T pa[200]
byte i = 2
byte ^p
word wi = 150
func byte f(byte q)
    return q + 1
end
proc main()
    r[0] = @arr[i + 1]
    r[0] = r[0] == @arr[3]
    r[1] = @m[i][i + 1]
    r[1] = r[1] == @m[2][3]
    r[2] = @big[wi / 2]
    r[2] = r[2] == @big[75]
    r[3] = @s.a[i]
    r[3] = r[3] == @s.a[2]
    r[4] = @sa[i].in[1].y
    r[4] = r[4] == @sa[2].in[1].y
    r[5] = @sp^.a[i + 1]
    r[5] = r[5] == @sa[1].a[3]
    r[6] = @pa[wi].y
    r[6] = r[6] == @pa[150].y
    r[7] = @arr[f(i) * 2]
    r[7] = r[7] == @arr[6]
    r[8] = @sp^.in[f(1)].y
    r[8] = r[8] == @sa[1].in[2].y
    r[9] = @arr[3]
    r[10] = @arr
    r[9] = r[9] - r[10]
    r[10] = @m[2][3]
    r[11] = @m
    r[10] = r[10] - r[11]
    r[11] = @sa[2].in[1].y
    r[12] = @sa
    r[11] = r[11] - r[12]
    p = @arr[1]
    r[12] = @p[i]
    r[12] = r[12] == @arr[3]
    r[13] = @m[i]
    r[13] = r[13] == @m[2][0]
    r[14] = @s.in[i].y
    r[14] = r[14] == @s.in[2].y
    r[15] = @sp^.h
    r[15] = r[15] == @sa[1]
end
