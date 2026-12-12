; Const arrays and structs in ROM: LONG / WORD / pointer fields, nested and array fields,
; arrays of structs and pointers, multi-dimensional arrays, constant expressions.
struct IN
    word a
    byte b[2]
end
struct PT
    byte x
    long z
    IN in
    byte ^p
end
enum E
    A = 5
    B = 200
end
const byte K = 9
const PT cp = {7, 100000, {1000, {1, 2}}, $1234}
const PT ca[2] = {{1, 70000, {3, {4, 5}}, $12}, {K, 80000, {E.B, {K + 1, 7}}, $3456}}
const byte ^pp[3] = {$0012, $1234, $00FF}
const word m[2][3] = {{1, 2, 3}, {400, 500, 0}}
const byte neg[3] = {-1, K, 3 + 4}
const byte str[] = "ab"
word r[24] @40000
proc main()
    byte i = 1
    r[0] = LOWW(cp.z)           ; 34464
    r[1] = cp.in.a              ; 1000
    r[2] = cp.in.b[1]           ; 2
    r[3] = cp.in.b[i]           ; 2
    r[4] = cp.p                 ; 4660
    r[5] = LOWW(ca[i].z)        ; 14464
    r[6] = ca[1].in.a           ; 200
    r[7] = ca[i].in.b[0]        ; 10
    r[8] = ca[0].p              ; 18
    r[9] = ca[i].p              ; 13398
    r[10] = pp[0]               ; 18
    r[11] = pp[i]               ; 4660
    r[12] = m[1][1]             ; 500
    r[13] = m[i][i + 1]         ; 0
    r[14] = m[0][i]             ; 2
    r[15] = neg[0]              ; 255
    r[16] = neg[i]              ; 9
    r[17] = neg[2]              ; 7
    r[18] = neg[i + 1]          ; 7
    r[19] = str[1]              ; 98
    r[20] = str[i + 1]          ; 0
    r[21] = pp[2]               ; 255
end
